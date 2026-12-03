# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

import re
import time

try:
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:
    pass

from ansible_collections.amazon.aws.plugins.module_utils.botocore import (
    is_boto3_error_code,
    paginated_query_with_retries,
)
from ansible_collections.amazon.aws.plugins.module_utils.transformation import (
    boto3_resource_to_ansible_dict,
    scrub_none_parameters,
)

from ansible_collections.linuxhq.aws.plugins.module_utils.wait import (
    sleep_until_next_poll,
    wait_deadline,
)

# Bounded checks that a resource a creation with a caller client token returned exists.
REPLAY_CHECKS = 3
REPLAY_CHECK_DELAY = 5


def is_replayed_deleted_resource(lookup, deleted_status):
    """Return whether a creation answered a reused client token with a resource that was since deleted.

    Live: a request that reuses a client token after its resource was released or deleted returns that resource,
    although AWS no longer describes it; a new resource is described at once. lookup returns the described resource
    or None, and is retried a bounded number of times in case the new resource is not visible yet.
    """
    for attempt in range(REPLAY_CHECKS):
        found = lookup()
        if found is not None:
            return found.get("Status") == deleted_status

        if attempt < REPLAY_CHECKS - 1:
            time.sleep(REPLAY_CHECK_DELAY)

    return True


def wait_for_active(module, lookup, resource_id, noun, result_key, deleted_status, missing_verb, changed=False):
    """Wait for a resource to become ACTIVE and return it, or fail.

    lookup returns the described resource or None. noun names it in messages, such as "phone pool", and result_key
    names it in failure results, such as "pool", beside a <result_key>_id key. A resource reaching deleted_status, or
    missing after it was seen, fails as missing_verb, such as "deleted". With state=absent, a missing resource returns
    {} and one in deleted_status is returned. changed reports whether the resource was already modified, for failure
    results.
    """
    deadline = wait_deadline(module)
    resource = {}
    seen = False
    id_key = f"{result_key}_id"

    while time.monotonic() < deadline:
        found = lookup()
        if found is None and module.params["state"] == "absent":
            return {}

        # A resource missing before it is first seen may not be visible yet, so only a later absence counts.
        if found is None and seen:
            module.fail_json(
                changed=changed,
                msg=(
                    f"AWS End User Messaging SMS {noun} {resource_id} "
                    f"was {missing_verb} while waiting for it to become active"
                ),
                **{id_key: resource_id},
            )

        seen = seen or found is not None
        resource = found or {}
        status = resource.get("Status")

        if status == "ACTIVE":
            return resource

        if status == deleted_status:
            if module.params["state"] == "absent":
                return resource

            module.fail_json(
                changed=changed,
                msg=f"AWS End User Messaging SMS {noun} {resource_id} was deleted before becoming active",
                status=status,
                **{
                    result_key: boto3_resource_to_ansible_dict(resource, transform_tags=False, force_tags=False),
                    id_key: resource_id,
                },
            )

        sleep_until_next_poll(module, deadline)

    module.fail_json(
        changed=changed,
        msg=f"Timed out waiting for AWS End User Messaging SMS {noun} {resource_id} to become active",
        status=resource.get("Status"),
        **{
            result_key: boto3_resource_to_ansible_dict(resource, transform_tags=False, force_tags=False),
            id_key: resource_id,
        },
    )


def unique_resource_ids(identifiers):
    """Return identifiers without repeats of one resource given as an ID and an ARN.

    The ARN form is kept because a resource shared from another account can only be described by its ARN.
    """
    unique = {}
    for identifier in identifiers:
        resource_id = identifier.rsplit("/", 1)[-1]
        if resource_id not in unique or identifier.startswith("arn:"):
            unique[resource_id] = identifier

    return list(unique.values())


def is_phone_number_identity(origination):
    """Return whether a ListPoolOriginationIdentities item is a phone number rather than a sender ID."""
    return ":phone-number/" in origination["OriginationIdentityArn"]


def is_phone_number_reference(origination_identity):
    """Return whether a requested origination identity is a phone number ARN or an ID of the form AWS assigns them.

    A sender ID has at most 11 characters, so it never matches the 38-character phone number ID form.
    """
    if origination_identity.startswith("arn:"):
        return ":phone-number/" in origination_identity

    return re.fullmatch(r"phone-[0-9a-f]{32}", origination_identity) is not None


def identity_matches(origination, identities):
    """Return whether an origination item's ID or ARN is one of identities.

    Phone number IDs and ARNs match exactly. Live: AWS treats sender IDs without letter case; it describes a sender ID
    requested as AuP2Mix in uppercase, puts AUP2MIX in its ARN, and lists the ID in a pool in the case it was associated
    with. So a sender ID and its ARN match without letter case, as pinpoint_sms_voice_sender_id compares them.
    """
    keys = ("OriginationIdentity", "OriginationIdentityArn")
    if is_phone_number_identity(origination):
        return any(origination[key] in identities for key in keys)

    wanted = {identity.upper() for identity in identities}
    return any(origination[key].upper() in wanted for key in keys)


def predicted_origination_identity(origination_identity, iso_country_code):
    """Project an origination identity as AWS returns it once associated with a pool."""
    identity = {
        "IsoCountryCode": iso_country_code,
        "OriginationIdentity": origination_identity,
    }
    # Live: AWS returns a phone number or sender ID by its ID, with the ARN beside it.
    sender_id_arn = re.fullmatch(r"arn:.*:sender-id/([^/]+)/([^/]+)", origination_identity)
    if origination_identity.startswith("arn:") and ":phone-number/" in origination_identity:
        identity["OriginationIdentity"] = origination_identity.rsplit("/", 1)[-1]
        identity["OriginationIdentityArn"] = origination_identity
    elif sender_id_arn:
        identity["IsoCountryCode"] = iso_country_code or sender_id_arn.group(2)
        identity["OriginationIdentity"] = sender_id_arn.group(1)
        identity["OriginationIdentityArn"] = origination_identity

    return scrub_none_parameters(identity)


def is_last_phone_number(originations, identities):
    """Return whether identities name a pool's only origination identity, which AWS refuses to disassociate.

    Live: AWS answers LAST_PHONE_NUMBER for a sole phone number or sender ID alike, and accepts removing a phone
    number while a sender ID remains in the pool.
    """
    return len(originations) == 1 and identity_matches(originations[0], identities)


def last_phone_number_message(identity, pool_id, phone_number=True):
    """Return the failure message for a pool's last identity; phone_number is False when it may be a sender ID."""
    subject = (
        f"Phone number {identity} is the last phone number"
        if phone_number
        else f"Origination identity {identity} is the last origination identity"
    )
    return (
        f"{subject} in Pinpoint SMS Voice V2 pool {pool_id}, "
        "which AWS does not allow to be disassociated; delete the pool with "
        "linuxhq.aws.pinpoint_sms_voice_phone_pool first"
    )


def is_last_phone_number_conflict(error):
    """Return whether a ConflictException ClientError has the LAST_PHONE_NUMBER reason."""
    # botocore adds modeled error members, such as Reason, beside Error in the parsed response.
    return error.response.get("Reason") == "LAST_PHONE_NUMBER"


def pool_is_deleting(client, module, pool_id):
    """Return whether a pool is gone or DELETING, which this collection treats as missing."""
    try:
        response = paginated_query_with_retries(client, "describe_pools", PoolIds=[pool_id])
    except is_boto3_error_code("ResourceNotFoundException"):
        return True
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg=f"Unable to describe Pinpoint SMS Voice V2 pool {pool_id}")

    pools = response.get("Pools", [])
    return not pools or pools[0]["Status"] == "DELETING"


def describe_each(client, module, operation, result_key, request, id_key, describe):
    """Describe the identifiers in request[id_key] one per call, so a missing one skips only itself.

    describe names an identifier in failure messages, such as "pool pool-1".
    """
    found = []
    for identifier in request[id_key]:
        try:
            response = paginated_query_with_retries(client, operation, **dict(request, **{id_key: [identifier]}))
        except is_boto3_error_code("ResourceNotFoundException"):
            continue
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(e, msg=f"Unable to describe Pinpoint SMS Voice V2 {describe(identifier)}")

        found.extend(response.get(result_key, []))

    return found


def list_pool_origination_identities(client, module, pool_id, changed=False, missing_ok=False):
    """Return a pool's ListPoolOriginationIdentities response; a shared pool must be given by its ARN.

    changed reports whether a resource was already modified, for failure results. With missing_ok, a missing pool
    returns None instead of failing.
    """
    msg = f"Unable to list origination identities for Pinpoint SMS Voice V2 pool {pool_id}"
    try:
        return paginated_query_with_retries(client, "list_pool_origination_identities", PoolId=pool_id)
    except is_boto3_error_code("ResourceNotFoundException") as e:
        if missing_ok:
            return None

        module.fail_json_aws(e, changed=changed, msg=msg)
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, changed=changed, msg=msg)


def list_tags(client, module, arn, resource, changed=False, missing_ok=False):
    """Return a resource's tag list; resource names it in messages, such as "pool".

    changed reports whether the resource was already modified, for failure results. With missing_ok, a resource
    deleted since it was described returns None instead of failing.
    """
    msg = f"Unable to list tags for Pinpoint SMS Voice V2 {resource} {arn}"
    try:
        response = client.list_tags_for_resource(
            ResourceArn=arn,
            aws_retry=True,
        )
    except is_boto3_error_code("ResourceNotFoundException") as e:
        if missing_ok:
            return None

        module.fail_json_aws(e, changed=changed, msg=msg)
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, changed=changed, msg=msg)

    return response.get("Tags", [])
