#!/usr/bin/python
# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: iam_oidc_provider
short_description: Manage AWS IAM OIDC providers
version_added: "1.9.0"
description:
  - Manages AWS IAM OpenID Connect (OIDC) identity providers.
  - Supports creating and deleting providers, and updating client IDs, thumbprints, and tags.
author:
  - Taylor Kimball (@tkimball83)
options:
  client_id_list:
    description:
      - The client IDs, also known as audiences, to register with the OIDC provider.
      - Each client ID must be 1 to 255 characters.
      - This must contain at most 100 unique entries.
      - When omitted while creating a provider, AWS registers no client IDs.
      - When omitted while updating a provider, the existing client IDs are left unchanged.
      - An empty list removes all client IDs.
    elements: str
    type: list
  state:
    description:
      - Whether the IAM OIDC provider should exist.
    choices:
      - absent
      - present
    default: present
    type: str
  thumbprint_list:
    description:
      - The certificate thumbprints to register with the OIDC provider.
      - Each thumbprint must be exactly 40 characters.
      - This must contain at most 5 unique entries.
      - When omitted while creating a provider, IAM retrieves the thumbprint of the
        provider's top intermediate certificate authority.
      - When omitted while updating a provider, the existing thumbprints are left unchanged.
      - An empty list is rejected because IAM retrieves a thumbprint when none is supplied, so it cannot converge.
    elements: str
    type: list
  url:
    description:
      - The OIDC provider URL.
      - The URL must begin with C(https://) when O(state=present).
      - The URL must identify a host that is not empty or whitespace-only.
      - AWS accepts at most 255 characters.
      - An existing provider matches only when its URL equals O(url) exactly,
        apart from the C(https://) prefix, whose case is ignored. AWS STS
        matches the C(iss) claim of a token to the provider URL exactly,
        including any trailing slash and the host's case, and IAM keeps URLs
        that differ only in these as separate providers.
      - A new provider is created with the URL exactly as given, apart from a
        lower-case C(https://) prefix. Give the URL exactly as the identity
        provider's tokens state their issuer.
      - A provider whose URL differs from O(url) only in a trailing slash or
        host case is never changed or deleted; O(state=present) creates the
        provider with the exact URL beside it.
    required: true
    type: str
notes:
  - O(tags) accepts at most 50 entries; keys must contain 1 to 128 characters
    and values at most 256 characters, and both may contain only letters,
    numbers, spaces, C(_), C(.), C(:), C(/), C(=), C(+), C(-), and C(@).
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
  - amazon.aws.tags
attributes:
  check_mode:
    description: The module predicts OIDC provider changes without applying them.
    support: full
  diff_mode:
    description: The module does not return diff data.
    support: none
"""

EXAMPLES = r"""
- name: Ensure an IAM OIDC provider is present
  linuxhq.aws.iam_oidc_provider:
    url: https://token.actions.githubusercontent.com
    client_id_list:
      - sts.amazonaws.com
    thumbprint_list:
      - 6938fd4d98bab03faadb97b34396831e3780aea1
    tags:
      Name: github-actions

- name: Ensure an IAM OIDC provider is present with an IAM-retrieved thumbprint
  linuxhq.aws.iam_oidc_provider:
    url: https://token.actions.githubusercontent.com
    client_id_list:
      - sts.amazonaws.com

- name: Ensure an IAM OIDC provider is absent
  linuxhq.aws.iam_oidc_provider:
    url: https://token.actions.githubusercontent.com
    state: absent
"""

RETURN = r"""
open_id_connect_provider:
  description:
    - The current IAM OIDC provider after module execution.
  returned: when state is present
  type: dict
  contains:
    client_id_list:
      description: The client IDs registered with the provider.
      returned: always
      type: list
      elements: str
    context_provider:
      description: The trusted identity propagation context provider configured for the provider.
      returned: when returned by AWS
      type: dict
      contains:
        key_definition_list:
          description: The mappings from keys in the identity provider's assertion or token to trusted context keys.
          returned: when returned by AWS
          type: list
          elements: dict
          contains:
            source_key:
              description: The key in the identity provider's assertion or token to read the value from.
              returned: always
              type: str
            target_key:
              description: The trusted context key to map the source value into.
              returned: when returned by AWS
              type: str
        subject_source_key:
          description: The key in the identity provider's assertion or token that supplies the subject.
          returned: always
          type: str
        subject_type_source_key:
          description: The key in the identity provider's assertion or token that supplies the subject type.
          returned: when returned by AWS
          type: str
        subject_type_value:
          description: The static subject type, such as C(user) or C(workload).
          returned: when returned by AWS
          type: str
    create_date:
      description: The time the provider was created.
      returned: when returned by AWS
      type: str
    identity_center_instance_arn:
      description: The ARN of the IAM Identity Center instance associated with the provider.
      returned: when returned by AWS
      type: str
    identity_store_arn:
      description: The ARN of the identity store resolved from the associated IAM Identity Center instance.
      returned: when returned by AWS
      type: str
    open_id_connect_provider_arn:
      description: The provider ARN.
      returned: when the provider exists; not returned in check mode when a provider would be created
      type: str
    tags:
      description: Tags applied to the provider.
      returned: always
      type: dict
    thumbprint_list:
      description: The certificate thumbprints registered with the provider.
      returned: >-
        when the provider exists, or in check mode when a provider would be created and
        O(thumbprint_list) is specified
      type: list
      elements: str
    url:
      description: The provider URL as stored by IAM, without the C(https://) prefix.
      returned: always
      type: str
open_id_connect_provider_arn:
  description:
    - The IAM OIDC provider ARN.
  returned: when an OIDC provider exists or existed before deletion
  type: str
state:
  description:
    - The requested state.
  returned: always
  type: str
url:
  description:
    - The requested OIDC provider URL.
  returned: always
  type: str
"""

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
    boto3_tag_list_to_ansible_dict,
    compare_aws_tags,
)
from ansible_collections.amazon.aws.plugins.module_utils.transformation import (
    boto3_resource_to_ansible_dict,
)

from ansible_collections.linuxhq.aws.plugins.module_utils.iam_oidc import (
    get_provider_by_arn,
    get_provider_by_url,
    provider_url,
)
from ansible_collections.linuxhq.aws.plugins.module_utils.sdk import require_client_methods
from ansible_collections.linuxhq.aws.plugins.module_utils.tags import (
    apply_tag_deltas,
    require_no_reserved_tag_keys,
    require_resulting_tag_limit,
    require_valid_tags,
)


def ensure_absent(client, module):
    url = module.params["url"]
    current = get_provider_by_url(client, module, url)
    changed = current is not None
    arn = current["OpenIDConnectProviderArn"] if current else None

    if changed and not module.check_mode:
        require_client_methods(
            module,
            client,
            "IAM",
            {"delete_open_id_connect_provider": ("OpenIDConnectProviderArn",)},
        )
        try:
            client.delete_open_id_connect_provider(
                OpenIDConnectProviderArn=arn,
                aws_retry=True,
            )
        except is_boto3_error_code("NoSuchEntity"):
            changed = False
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(e, msg=f"Unable to delete AWS IAM OIDC provider {url}")

    result = {
        "changed": changed,
        "state": "absent",
        "url": url,
    }
    if arn:
        result["open_id_connect_provider_arn"] = arn

    module.exit_json(**result)


def provider_lists(desired, current_comparable=None):
    """Return the desired client ID and thumbprint lists keyed by their IAM field names.

    With current_comparable, return only the lists that differ from the existing provider's, which are the ones written.
    """
    fields = {"client_id_list": "ClientIDList", "thumbprint_list": "ThumbprintList"}
    return {
        field: desired[key]
        for key, field in fields.items()
        if key in desired and (current_comparable is None or current_comparable[key] != desired[key])
    }


def client_id_changes(current, desired):
    """Return the client IDs to remove and to add, each sorted, which is the order they are written in."""
    current_client_ids = set(current["ClientIDList"])
    desired_client_ids = set(desired["client_id_list"])
    return sorted(current_client_ids - desired_client_ids), sorted(desired_client_ids - current_client_ids)


def updated_provider(current, desired, written):
    """Return an existing provider as IAM reports it after the written lists, those that differ, are written.

    IAM keeps a list that is not written. It removes a client ID in place and appends an added one, so the remaining
    client IDs keep their order and the added ones follow in the order they are added.
    """
    written = dict(written)
    if "ClientIDList" in written:
        removed_client_ids, added_client_ids = client_id_changes(current, desired)
        written["ClientIDList"] = [
            client_id for client_id in current["ClientIDList"] if client_id not in removed_client_ids
        ] + added_client_ids

    return dict(current, **written)


def new_provider(created_url, desired, tags):
    """Return a provider being created as IAM reports it: the URL as sent, no client IDs or tags unless requested."""
    return dict(
        {"ClientIDList": [], "Tags": ansible_dict_to_boto3_tag_list(tags or {}), "Url": created_url},
        **provider_lists(desired),
    )


def ensure_present(client, module):
    tags = module.params["tags"]
    url = module.params["url"]
    current = get_provider_by_url(client, module, url)
    desired = {}
    # STS matches a token's issuer to the provider URL exactly, trailing slash included, and IAM stores the URL as sent
    # without its https:// prefix, so a new provider keeps the given URL, which the lookup above matched exactly.
    created_url = provider_url(url)
    if module.params["client_id_list"] is not None:
        desired["client_id_list"] = sorted(set(module.params["client_id_list"]))

    if module.params["thumbprint_list"] is not None:
        desired["thumbprint_list"] = sorted({thumbprint.lower() for thumbprint in module.params["thumbprint_list"]})

    current_comparable = None
    written = {}
    if current is not None:
        current_comparable = {
            "client_id_list": sorted(set(current["ClientIDList"])),
            "thumbprint_list": sorted({thumbprint.lower() for thumbprint in current["ThumbprintList"]}),
        }
        written = provider_lists(desired, current_comparable)

    tags_to_set, tag_keys_to_unset = ({}, [])
    if tags is not None:
        current_tags = boto3_tag_list_to_ansible_dict(current["Tags"] if current is not None else [])
        tags_to_set, tag_keys_to_unset = compare_aws_tags(
            current_tags,
            tags,
            purge_tags=module.params["purge_tags"],
        )
        # Live: IAM rejects these keys, after any client ID, thumbprint, or tag removal of the same run. A create sends
        # its tags in its only write.
        if current is not None:
            require_no_reserved_tag_keys(module, tags_to_set)

        require_resulting_tag_limit(module, current_tags, tags_to_set, tag_keys_to_unset, 50, "OIDC provider")

    resource_changed = current is None or bool(written)
    changed = bool(resource_changed or tags_to_set or tag_keys_to_unset)

    if changed and not module.check_mode:
        if current is None:
            request = {"Url": f"https://{created_url}", **provider_lists(desired)}
            if tags:
                request["Tags"] = ansible_dict_to_boto3_tag_list(tags)

            # The provider is read back after creation, so that call is checked before creating anything.
            require_client_methods(
                module,
                client,
                "IAM",
                {
                    "create_open_id_connect_provider": tuple(request),
                    "get_open_id_connect_provider": ("OpenIDConnectProviderArn",),
                },
            )
            try:
                response = client.create_open_id_connect_provider(
                    **request,
                    aws_retry=True,
                )
            except (BotoCoreError, ClientError) as e:
                module.fail_json_aws(
                    e,
                    msg=f"Unable to create AWS IAM OIDC provider {url}",
                )

            arn = response["OpenIDConnectProviderArn"]

            current = get_provider_by_arn(client, module, arn, changed=True) or dict(
                new_provider(created_url, desired, tags), OpenIDConnectProviderArn=arn
            )
        else:
            arn = current["OpenIDConnectProviderArn"]
            provider_changed = False
            client_ids_changed = "ClientIDList" in written
            thumbprints_changed = "ThumbprintList" in written
            removed_client_ids, added_client_ids = (
                client_id_changes(current, desired) if client_ids_changed else ([], [])
            )

            # Every write is checked before the first one, so an older botocore fails without modifying anything.
            methods = {}
            if removed_client_ids:
                methods["remove_client_id_from_open_id_connect_provider"] = (
                    "ClientID",
                    "OpenIDConnectProviderArn",
                )

            if added_client_ids:
                methods["add_client_id_to_open_id_connect_provider"] = (
                    "ClientID",
                    "OpenIDConnectProviderArn",
                )

            if thumbprints_changed:
                methods["update_open_id_connect_provider_thumbprint"] = (
                    "OpenIDConnectProviderArn",
                    "ThumbprintList",
                )

            if tag_keys_to_unset:
                methods["untag_open_id_connect_provider"] = (
                    "OpenIDConnectProviderArn",
                    "TagKeys",
                )

            if tags_to_set:
                methods["tag_open_id_connect_provider"] = (
                    "OpenIDConnectProviderArn",
                    "Tags",
                )

            require_client_methods(module, client, "IAM", methods)

            if client_ids_changed:
                # Free only the capacity needed before adding replacement audiences.
                remove_first = max(0, len(current_comparable["client_id_list"]) + len(added_client_ids) - 100)
                operations = (
                    [("remove", client_id) for client_id in removed_client_ids[:remove_first]]
                    + [("add", client_id) for client_id in added_client_ids]
                    + [("remove", client_id) for client_id in removed_client_ids[remove_first:]]
                )
                for action, client_id in operations:
                    method = (
                        client.add_client_id_to_open_id_connect_provider
                        if action == "add"
                        else client.remove_client_id_from_open_id_connect_provider
                    )
                    try:
                        method(
                            OpenIDConnectProviderArn=arn,
                            ClientID=client_id,
                            aws_retry=True,
                        )
                    except (BotoCoreError, ClientError) as e:
                        module.fail_json_aws(
                            e,
                            changed=provider_changed,
                            msg=f"Unable to {action} client ID for AWS IAM OIDC provider {url}",
                        )

                    provider_changed = True

            if thumbprints_changed:
                try:
                    client.update_open_id_connect_provider_thumbprint(
                        OpenIDConnectProviderArn=arn,
                        ThumbprintList=desired["thumbprint_list"],
                        aws_retry=True,
                    )
                except (BotoCoreError, ClientError) as e:
                    module.fail_json_aws(
                        e,
                        changed=provider_changed,
                        msg=f"Unable to update thumbprints for AWS IAM OIDC provider {url}",
                    )

                provider_changed = True

            if tag_keys_to_unset:
                try:
                    client.untag_open_id_connect_provider(
                        OpenIDConnectProviderArn=arn,
                        TagKeys=tag_keys_to_unset,
                        aws_retry=True,
                    )
                except (BotoCoreError, ClientError) as e:
                    module.fail_json_aws(
                        e,
                        changed=provider_changed,
                        msg=f"Unable to remove tags from AWS IAM OIDC provider {url}",
                    )

            if tags_to_set:
                try:
                    client.tag_open_id_connect_provider(
                        OpenIDConnectProviderArn=arn,
                        Tags=ansible_dict_to_boto3_tag_list(tags_to_set),
                        aws_retry=True,
                    )
                except (BotoCoreError, ClientError) as e:
                    module.fail_json_aws(
                        e,
                        changed=provider_changed or bool(tag_keys_to_unset),
                        msg=f"Unable to tag AWS IAM OIDC provider {url}",
                    )

            if provider_changed:
                current = updated_provider(current, desired, written)

            current = apply_tag_deltas(current, tags_to_set, tag_keys_to_unset)
    elif changed and module.check_mode:
        # Mirror the real run: an existing provider keeps the URL AWS returned and every list no call would write.
        if current is None:
            current = new_provider(created_url, desired, tags)
        else:
            if resource_changed:
                current = updated_provider(current, desired, written)

            if tags is not None:
                current = apply_tag_deltas(current, tags_to_set, tag_keys_to_unset)

    result = {
        "changed": changed,
        "open_id_connect_provider": boto3_resource_to_ansible_dict(current, transform_tags=True, force_tags=False),
        "state": "present",
        "url": url,
    }
    arn = current.get("OpenIDConnectProviderArn")

    if arn:
        result["open_id_connect_provider_arn"] = arn

    module.exit_json(**result)


def main():
    argument_spec = {
        "client_id_list": {"elements": "str", "type": "list"},
        "purge_tags": {"default": True, "type": "bool"},
        "state": {
            "choices": ["absent", "present"],
            "default": "present",
            "type": "str",
        },
        "tags": {"aliases": ["resource_tags"], "type": "dict"},
        "thumbprint_list": {"elements": "str", "type": "list"},
        "url": {"required": True, "type": "str"},
    }

    module = AnsibleAWSModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )
    state = module.params["state"]

    if state == "present":
        if not module.params["url"].lower().startswith("https://"):
            module.fail_json(msg="url must begin with https://")

        # IAM rejects a whitespace-only host, which identifies no provider either.
        if not provider_url(module.params["url"]).partition("/")[0].strip():
            module.fail_json(msg="url must identify an OIDC provider host")

        if len(set(module.params["client_id_list"] or [])) > 100:
            module.fail_json(msg="client_id_list must contain at most 100 unique entries")

        # IAM retrieves a thumbprint when none is supplied, so an empty list can never converge.
        if module.params["thumbprint_list"] == []:
            module.fail_json(
                msg="thumbprint_list must not be empty; omit it to let IAM retrieve the thumbprint on create "
                "and to leave the existing thumbprints unchanged on update"
            )

        if len({item.lower() for item in module.params["thumbprint_list"] or []}) > 5:
            module.fail_json(msg="thumbprint_list must contain at most 5 unique entries")

        for client_id in module.params["client_id_list"] or []:
            if not 1 <= len(client_id) <= 255:
                module.fail_json(msg=f"client_id_list entries must be 1 to 255 characters: {client_id}")

        # IAM accepts any 40 characters and stores them lowercased (live: also when they are not hexadecimal), but on
        # update it rejects another length only after earlier writes. Both the supplied value and the lowercased value the
        # module sends must have 40 characters.
        for thumbprint in module.params["thumbprint_list"] or []:
            if len(thumbprint) != 40 or len(thumbprint.lower()) != 40:
                module.fail_json(msg=f"thumbprint_list entries must be exactly 40 characters: {thumbprint}")

    require_valid_tags(module, module.params["tags"] if state == "present" else None, restricted_characters=True)
    client = module.client(
        "iam",
        retry_decorator=AWSRetry.jittered_backoff(catch_extra_error_codes=["ConcurrentModification"]),
    )
    require_client_methods(
        module,
        client,
        "IAM",
        {"list_open_id_connect_providers": ()},
    )

    if state == "present":
        ensure_present(client, module)

    if state == "absent":
        ensure_absent(client, module)


if __name__ == "__main__":
    main()
