#!/usr/bin/python
# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: acm_certificate_request
version_added: "1.9.0"
short_description: Manage AWS Certificate Manager certificates
description:
  - Requests AWS Certificate Manager certificates using DNS validation.
  - An existing certificate is reused instead of requesting a new one when it
    is C(AMAZON_ISSUED), uses DNS validation, is C(PENDING_VALIDATION) or
    C(ISSUED), and its domain name and subject alternative names match; the
    most recently created certificate is reused when several match.
  - Certificates managed by another AWS service, such as CloudFront, are never
    reused. This requires botocore C(1.38.4) or later; older releases do not
    return C(ManagedBy), so such a certificate can be reused if it otherwise
    matches.
  - ACM permits at most 50 tags on a certificate; tag keys must contain 1 to
    128 characters and tag values may contain at most 256 characters, and both
    may contain only letters, numbers, spaces, C(_), C(.), C(:), C(/), C(=),
    C(+), C(-), and C(@).
  - Existing certificate tags are purged only when O(tags) is provided and
    O(purge_tags=true).
  - After requesting a certificate, the module waits up to about one minute
    for ACM to describe it with a status other than C(PENDING_VALIDATION) or
    with every DNS validation resource record, because ACM can set a new
    certificate to C(FAILED) seconds after the request, for example with
    C(ADDITIONAL_VERIFICATION_REQUIRED). When the certificate is then in a
    status other than C(PENDING_VALIDATION) or C(ISSUED), the module fails with
    C(changed=true), RV(certificate_arn), and the status and failure reason.
  - The module then waits up to about one minute for ACM to list the
    certificate, so an immediate rerun reuses it instead of requesting a
    duplicate.
author:
  - Taylor Kimball (@tkimball83)
options:
  domain_name:
    description:
      - Fully qualified domain name for the certificate.
    required: true
    type: str
  idempotency_token:
    description:
      - Custom ACM idempotency token for the certificate request.
      - When omitted, a unique token is generated for each certificate request, so a request made within the last hour
        for a certificate that has since failed or been deleted is not replayed.
      - A supplied token is sent unchanged; ACM treats requests that repeat a token within one hour as a single request.
      - ACM answers a request that repeats a token and the requested names within one hour with the certificate the
        earlier request created while that certificate exists, even when it is no longer C(PENDING_VALIDATION) or
        C(ISSUED), for example C(FAILED). The module then fails without requesting a certificate; use a new token or
        omit it.
      - A certificate that ACM created during this request is never treated as a replay; an unusable one fails with
        C(changed=true) as described above. The module detects a replay when
        ACM listed the returned certificate, in any status, before the request, or when the certificate was created
        more than a few seconds before the request, so the clocks of the managed node and AWS must agree to within a
        few seconds.
      - ACM accepts a token of 1 to 32 ASCII word characters.
      - This option is only used when requesting a certificate.
    type: str
  subject_alternative_names:
    description:
      - Subject alternative names for the certificate.
      - ACM allows at most 100 domain names per certificate, including O(domain_name).
      - The default ACM quota is 10 domain names per certificate; 100 is the maximum after a quota increase.
    elements: str
    type: list
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
  - amazon.aws.tags
attributes:
  check_mode:
    description: Predicts certificate requests and tag changes without modifying AWS resources.
    support: full
  diff_mode:
    description: Diff mode is not supported.
    support: none
"""

EXAMPLES = r"""
- name: Request an ACM certificate
  linuxhq.aws.acm_certificate_request:
    domain_name: www.example.com
    subject_alternative_names:
      - example.com
    tags:
      Name: www.example.com
"""

RETURN = r"""
certificate_arn:
  description:
    - ARN of the matching or requested certificate.
  returned: except when a new certificate would be requested in check mode
  type: str
"""

import time
import uuid
from datetime import datetime, timedelta, timezone

try:
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:
    pass

from ansible_collections.amazon.aws.plugins.module_utils.botocore import (
    is_boto3_error_code,
)
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.retries import AWSRetry
from ansible_collections.amazon.aws.plugins.module_utils.tagging import (
    ansible_dict_to_boto3_tag_list,
    compare_aws_tags,
)
from ansible_collections.amazon.aws.plugins.module_utils.transformation import (
    scrub_none_parameters,
)

from ansible_collections.linuxhq.aws.plugins.module_utils.sdk import (
    query_list,
    require_client_methods,
)
from ansible_collections.linuxhq.aws.plugins.module_utils.tags import (
    require_no_reserved_tag_keys,
    require_resulting_tag_limit,
    require_valid_tags,
)

# Every ACM CertificateStatus, so a certificate in any status is listed.
CERTIFICATE_STATUSES = [
    "PENDING_VALIDATION",
    "ISSUED",
    "INACTIVE",
    "EXPIRED",
    "VALIDATION_TIMED_OUT",
    "REVOKED",
    "FAILED",
]

# The statuses of a certificate this module can reuse.
REUSABLE_CERTIFICATE_STATUSES = ["PENDING_VALIDATION", "ISSUED"]

# Keep this list synchronized with ACM's KeyAlgorithm model so
# list_certificates does not omit certificates that use non-default key types.
CERTIFICATE_KEY_TYPES = [
    "RSA_1024",
    "RSA_2048",
    "RSA_3072",
    "RSA_4096",
    "EC_prime256v1",
    "EC_secp384r1",
    "EC_secp521r1",
]

# ListCertificates lags RequestCertificate by a few seconds.
CERTIFICATE_LIST_ATTEMPTS = 30
CERTIFICATE_LIST_DELAY = 2

# A certificate created later than this before the request is the one the request created.
REQUEST_CLOCK_SKEW = timedelta(seconds=5)


def summary_can_match(summary, desired_names):
    """Return False when the list summary already rules a certificate out."""
    if summary.get("Type", "AMAZON_ISSUED") != "AMAZON_ISSUED" or summary.get("ManagedBy"):
        return False

    # Status is optional in the summary; the description is rechecked when it is missing.
    if summary.get("Status", "ISSUED") not in REUSABLE_CERTIFICATE_STATUSES:
        return False

    if summary.get("HasAdditionalSubjectAlternativeNames") is False and "SubjectAlternativeNameSummaries" in summary:
        return {name.lower() for name in summary["SubjectAlternativeNameSummaries"]} == desired_names

    return True


def list_domain_certificates(module, client, normalized_domain_name, certificate_statuses):
    """Return the summaries of the listed certificates for the domain name in the given statuses."""
    summaries = query_list(
        module,
        client,
        "list_certificates",
        "CertificateSummaryList",
        "Unable to list AWS Certificate Manager certificates",
        CertificateStatuses=certificate_statuses,
        Includes={"keyTypes": CERTIFICATE_KEY_TYPES},
    )

    # The key-type filter also lists certificates without a domain name, such as
    # imported ones with no common name or DNS name; they cannot match.
    return [
        summary
        for summary in summaries
        if "DomainName" in summary and summary["DomainName"].lower() == normalized_domain_name
    ]


def find_matching_certificate(module, client, summaries, desired_names):
    """Return the ARN of the newest reusable DNS-validated certificate among the summaries, or None."""
    # Only describe certificates the summary cannot rule out; the details are rechecked below.
    candidate_summaries = [summary for summary in summaries if summary_can_match(summary, desired_names)]

    if candidate_summaries:
        require_client_methods(
            module,
            client,
            "AWS Certificate Manager",
            {"describe_certificate": ("CertificateArn",)},
        )

    matched = None
    for summary in candidate_summaries:
        certificate_arn = summary["CertificateArn"]

        try:
            response = client.describe_certificate(
                CertificateArn=certificate_arn,
                aws_retry=True,
            )
        except is_boto3_error_code("ResourceNotFoundException"):
            continue
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(
                e,
                msg=f"Unable to describe AWS Certificate Manager certificate {certificate_arn}",
            )

        certificate = response["Certificate"]
        if certificate["Status"] not in REUSABLE_CERTIFICATE_STATUSES:
            continue

        if certificate.get("Type") != "AMAZON_ISSUED" or certificate.get("ManagedBy"):
            continue

        validation_methods = {
            option.get("ValidationMethod") for option in certificate.get("DomainValidationOptions", [])
        }
        if validation_methods != {"DNS"}:
            continue

        certificate_names = {name.lower() for name in certificate.get("SubjectAlternativeNames", [])}
        if certificate_names != desired_names:
            continue

        created_at = certificate["CreatedAt"]
        if matched is None or created_at > matched["CreatedAt"]:
            matched = {
                "CertificateArn": certificate_arn,
                "CreatedAt": created_at,
            }

    return matched["CertificateArn"] if matched is not None else None


def request_certificate(module, client, domain_name, idempotency_token, subject_alternative_names, tags):
    """Request a DNS-validated certificate and return its ARN."""
    if idempotency_token is None:
        idempotency_token = uuid.uuid4().hex

    request = scrub_none_parameters(
        {
            "DomainName": domain_name,
            "IdempotencyToken": idempotency_token,
            "SubjectAlternativeNames": subject_alternative_names or None,
            "Tags": ansible_dict_to_boto3_tag_list(tags) if tags else None,
            "ValidationMethod": "DNS",
        }
    )
    require_client_methods(
        module,
        client,
        "AWS Certificate Manager",
        {"describe_certificate": ("CertificateArn",), "request_certificate": tuple(request)},
    )

    try:
        response = client.request_certificate(**request, aws_retry=True)
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(
            e,
            msg=f"Unable to request AWS Certificate Manager certificate {domain_name}",
        )

    return response["CertificateArn"]


def describe_requested_certificate(module, client, certificate_arn):
    """Return a requested certificate once ACM has settled its status, or None when ACM never describes it.

    Live: a new certificate is described as PENDING_VALIDATION about 2 seconds after the request. ACM then either adds
    its DNS validation resource records (about 5 seconds) or sets it to FAILED without them, for example with
    ADDITIONAL_VERIFICATION_REQUIRED (about 4.5 seconds), so a PENDING_VALIDATION certificate without every resource
    record is described again. A new certificate can take a few seconds to be described at all.
    """
    certificate = None
    for attempt in range(CERTIFICATE_LIST_ATTEMPTS):
        if attempt:
            time.sleep(CERTIFICATE_LIST_DELAY)

        try:
            response = client.describe_certificate(CertificateArn=certificate_arn, aws_retry=True)
        except is_boto3_error_code("ResourceNotFoundException"):
            continue
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(
                e,
                changed=True,
                msg=f"Unable to describe AWS Certificate Manager certificate {certificate_arn}",
                certificate_arn=certificate_arn,
            )

        certificate = response["Certificate"]
        options = certificate.get("DomainValidationOptions", [])
        if certificate["Status"] != "PENDING_VALIDATION" or (
            options and all("ResourceRecord" in option for option in options)
        ):
            break

    return certificate


def require_requested_certificate(
    module, certificate_arn, certificate, idempotency_token, desired_names, listed_arns, requested_at
):
    """Fail when a requested certificate is unusable, or when a supplied token replayed one the module would not reuse.

    Live: ACM answers a request that repeats a token and the requested names within one hour with the certificate the
    earlier request created while it exists, even after it FAILED; it requests a new certificate after a delete, or
    for other names. A generated token is never repeated, so only a supplied token can replay a certificate.
    Live: a new certificate can already be FAILED seconds after the request, so its status cannot tell a new
    certificate from a replayed one; a certificate listed before the request, or created before it, is replayed.
    """
    if certificate is None:
        # The listing wait that follows warns when ACM never shows the certificate.
        return

    status = certificate["Status"]
    failure_reason = certificate.get("FailureReason")
    detail = status + (f" ({failure_reason})" if failure_reason else "")
    if idempotency_token is None:
        if status in ("PENDING_VALIDATION", "ISSUED"):
            return

        module.fail_json(
            changed=True,
            msg=f"AWS Certificate Manager certificate {certificate_arn} is {detail}",
            certificate_arn=certificate_arn,
        )

    created_at = certificate["CreatedAt"]
    names = {name.lower() for name in certificate.get("SubjectAlternativeNames", [])}
    if status in ("PENDING_VALIDATION", "ISSUED") and names == desired_names:
        return

    if certificate_arn not in listed_arns and created_at >= requested_at - REQUEST_CLOCK_SKEW:
        # This request, or a concurrent one with the same token, created the certificate.
        module.fail_json(
            changed=True,
            msg=(
                f"AWS Certificate Manager certificate {certificate_arn} requested with idempotency_token "
                f"{idempotency_token} is {detail}"
            ),
            certificate_arn=certificate_arn,
        )

    reason = "which has other domain names" if names != desired_names else f"which is {status}"
    module.fail_json(
        msg=(
            f"idempotency_token {idempotency_token} was already used to request AWS Certificate Manager certificate "
            f"{certificate_arn}, {reason}; use a new idempotency_token or omit it"
        ),
        certificate_arn=certificate_arn,
    )


def wait_for_certificate_listing(module, client, certificate_arn):
    """Wait until ListCertificates returns a requested certificate, so an immediate rerun reuses it."""
    for attempt in range(CERTIFICATE_LIST_ATTEMPTS):
        if attempt:
            time.sleep(CERTIFICATE_LIST_DELAY)

        summaries = query_list(
            module,
            client,
            "list_certificates",
            "CertificateSummaryList",
            f"Unable to list AWS Certificate Manager certificates after requesting certificate {certificate_arn}",
            changed=True,
        )
        if any(summary["CertificateArn"] == certificate_arn for summary in summaries):
            return

    module.warn(
        f"AWS Certificate Manager did not list certificate {certificate_arn} after it was requested; "
        "a rerun before it is listed can request another certificate"
    )


def ensure_certificate_tags(module, client, certificate_arn, tags, purge_tags):
    """Converge the tags on an existing certificate and return whether they changed."""
    require_client_methods(
        module,
        client,
        "AWS Certificate Manager",
        {"list_tags_for_certificate": ("CertificateArn",)},
    )
    try:
        response = client.list_tags_for_certificate(
            CertificateArn=certificate_arn,
            aws_retry=True,
        )
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(
            e,
            msg=f"Unable to list tags for AWS Certificate Manager certificate {certificate_arn}",
        )

    # ACM tags may omit Value, which is equivalent to an empty value.
    current_tags = {tag["Key"]: tag.get("Value", "") for tag in response.get("Tags", [])}

    tags_to_set, tag_keys_to_unset = compare_aws_tags(
        current_tags,
        tags,
        purge_tags=purge_tags,
    )
    # Live: ACM rejects these keys, after any tag removal of the same run.
    require_no_reserved_tag_keys(module, tags_to_set)
    require_resulting_tag_limit(module, current_tags, tags_to_set, tag_keys_to_unset, 50, "certificate")

    if module.check_mode:
        return bool(tags_to_set or tag_keys_to_unset)

    tag_methods = {}
    if tag_keys_to_unset:
        tag_methods["remove_tags_from_certificate"] = ("CertificateArn", "Tags")

    if tags_to_set:
        tag_methods["add_tags_to_certificate"] = ("CertificateArn", "Tags")

    if tag_methods:
        require_client_methods(
            module,
            client,
            "AWS Certificate Manager",
            tag_methods,
        )

    if tag_keys_to_unset:
        try:
            client.remove_tags_from_certificate(
                CertificateArn=certificate_arn,
                Tags=[{"Key": key} for key in tag_keys_to_unset],
                aws_retry=True,
            )
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(
                e,
                msg=f"Unable to remove tags from AWS Certificate Manager certificate {certificate_arn}",
            )

    if tags_to_set:
        try:
            client.add_tags_to_certificate(
                CertificateArn=certificate_arn,
                Tags=ansible_dict_to_boto3_tag_list(tags_to_set),
                aws_retry=True,
            )
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(
                e,
                changed=bool(tag_keys_to_unset),
                msg=f"Unable to tag AWS Certificate Manager certificate {certificate_arn}",
            )

    return bool(tags_to_set or tag_keys_to_unset)


def main():
    module = AnsibleAWSModule(
        argument_spec={
            "domain_name": {"required": True, "type": "str"},
            "idempotency_token": {"no_log": False, "type": "str"},
            "purge_tags": {"default": True, "type": "bool"},
            "subject_alternative_names": {"elements": "str", "type": "list"},
            "tags": {"aliases": ["resource_tags"], "type": "dict"},
        },
        supports_check_mode=True,
    )

    domain_name = module.params["domain_name"]
    normalized_domain_name = domain_name.lower()
    idempotency_token = module.params["idempotency_token"]
    purge_tags = module.params["purge_tags"]
    subject_alternative_names = list(
        dict.fromkeys(
            name.lower()
            for name in module.params["subject_alternative_names"] or []
            if name.lower() != normalized_domain_name
        )
    )
    tags = module.params["tags"]

    require_valid_tags(module, tags, 50, restricted_characters=True)

    client = module.client("acm", retry_decorator=AWSRetry.jittered_backoff())

    require_client_methods(
        module,
        client,
        "AWS Certificate Manager",
        {
            "list_certificates": (
                "CertificateStatuses",
                "Includes",
                "NextToken",
            )
        },
    )

    desired_names = {normalized_domain_name, *subject_alternative_names}
    # A supplied token can replay a certificate in any status, so list every status once.
    summaries = list_domain_certificates(
        module,
        client,
        normalized_domain_name,
        REUSABLE_CERTIFICATE_STATUSES if idempotency_token is None else CERTIFICATE_STATUSES,
    )
    certificate_arn = find_matching_certificate(module, client, summaries, desired_names)

    if certificate_arn is None:
        if module.check_mode:
            module.exit_json(changed=True)

        listed_arns = None
        if idempotency_token is not None:
            listed_arns = {summary["CertificateArn"] for summary in summaries}

        requested_at = datetime.now(timezone.utc)
        certificate_arn = request_certificate(
            module, client, domain_name, idempotency_token, subject_alternative_names, tags
        )
        certificate = describe_requested_certificate(module, client, certificate_arn)
        require_requested_certificate(
            module, certificate_arn, certificate, idempotency_token, desired_names, listed_arns, requested_at
        )

        wait_for_certificate_listing(module, client, certificate_arn)
        changed = True
    elif tags is not None:
        changed = ensure_certificate_tags(module, client, certificate_arn, tags, purge_tags)
    else:
        changed = False

    module.exit_json(
        changed=changed,
        certificate_arn=certificate_arn,
    )


if __name__ == "__main__":
    main()
