#!/usr/bin/python
# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: transfer_user
version_added: '2.7.0'
short_description: Manage AWS Transfer Family users
description:
  - Creates, updates, and deletes users of AWS Transfer Family servers that use service-managed identities.
  - A user is identified by O(server_id) and O(user_name).
  - Only options that are supplied are compared and updated; omitted options keep their current values.
  - This module maps to the Transfer Family C(CreateUser), C(UpdateUser), C(DeleteUser), C(ImportSshPublicKey),
    and C(DeleteSshPublicKey) APIs, the APIs behind C(aws transfer create-user) and related commands.
author:
  - Taylor Kimball (@tkimball83)
options:
  home_directory:
    description:
      - The landing directory of the user, such as C(/bucket/home/user).
    type: str
  home_directory_mappings:
    description:
      - The logical directory mappings of the user, when O(home_directory_type=LOGICAL).
      - Replaces the current mappings. Compared without regard to order.
    elements: dict
    type: list
    suboptions:
      entry:
        description:
          - The path the user sees, such as C(/).
        required: true
        type: str
      target:
        description:
          - The actual path in Amazon S3 or Amazon EFS, such as C(/bucket/home/user).
        required: true
        type: str
      type:
        description:
          - Whether O(home_directory_mappings[].target) is a file or a directory.
          - When omitted, the type is not compared.
        choices:
          - DIRECTORY
          - FILE
        type: str
  home_directory_type:
    description:
      - Whether the user sees the actual path or logical mappings.
      - AWS defaults to C(PATH) on creation.
    choices:
      - LOGICAL
      - PATH
    type: str
  policy:
    description:
      - A session policy that limits the access O(role) grants.
      - Compared with the current policy without regard to statement or element order.
    type: json
  posix_profile:
    description:
      - The POSIX identity used for Amazon EFS access.
      - Replaces the current user and group IDs.
    type: dict
    suboptions:
      gid:
        description:
          - The POSIX group ID.
        required: true
        type: int
      secondary_gids:
        description:
          - The secondary POSIX group IDs.
          - Compared without regard to order.
          - When omitted, the current secondary group IDs are kept; an empty list removes them.
        elements: int
        type: list
      uid:
        description:
          - The POSIX user ID.
        required: true
        type: int
  role:
    description:
      - The ARN of the IAM role that grants the user access to Amazon S3 or Amazon EFS.
      - Required when creating a user.
    type: str
  server_id:
    description:
      - The ID of the server, such as C(s-1234567890abcdef0).
      - The server must use service-managed identities.
    required: true
    type: str
  ssh_public_keys:
    description:
      - The SSH public keys of the user, in OpenSSH format.
      - Replaces the current keys; an empty list removes every key.
      - Keys are compared by their type and key material, so a different trailing comment does not change a key.
      - New keys are imported before old keys are removed, so a rejected key leaves the current keys in place.
      - When importing first would exceed the default quota of 50 keys per user, old keys are removed first.
    elements: str
    type: list
  state:
    description:
      - Whether the user should exist.
    choices:
      - absent
      - present
    default: present
    type: str
  user_name:
    description:
      - The name of the user.
    required: true
    type: str
notes:
  - O(tags) accepts at most 50 entries.
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
  - amazon.aws.tags
attributes:
  check_mode:
    description: Determines what changes would occur without modifying AWS resources.
    support: full
  diff_mode:
    description: Diff mode is not supported.
    support: none
"""

EXAMPLES = r"""
- name: Create a user with an SSH key
  linuxhq.aws.transfer_user:
    server_id: s-1234567890abcdef0
    user_name: example
    role: arn:aws:iam::123456789012:role/example-transfer
    home_directory: /example-bucket/home/example
    ssh_public_keys:
      - ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIEXAMPLEKEYMATERIAL example@host

- name: Give a user a logical home directory
  linuxhq.aws.transfer_user:
    server_id: s-1234567890abcdef0
    user_name: example
    home_directory_type: LOGICAL
    home_directory_mappings:
      - entry: /
        target: /example-bucket/home/example

- name: Delete a user
  linuxhq.aws.transfer_user:
    server_id: s-1234567890abcdef0
    user_name: example
    state: absent
"""

RETURN = r"""
state:
  description:
    - The requested state.
  returned: always
  type: str
user:
  description:
    - The created, updated, or deleted user.
    - In check mode, a user to be created has no RV(user.arn).
  returned: when the user exists, is created, or is deleted
  type: dict
  contains:
    arn:
      description: The user ARN.
      returned: when the user exists
      type: str
    home_directory:
      description: The landing directory of the user.
      returned: when set
      type: str
    home_directory_mappings:
      description: The logical directory mappings of the user.
      returned: when set
      type: list
      elements: dict
      contains:
        entry:
          description: The path the user sees.
          returned: always
          type: str
        target:
          description: The actual path.
          returned: always
          type: str
        type:
          description: Whether the target is a file or a directory.
          returned: when returned by AWS
          type: str
    home_directory_type:
      description: Whether the user sees the actual path or logical mappings.
      returned: when returned by AWS
      type: str
    policy:
      description: The session policy as a JSON string.
      returned: when set
      type: str
    posix_profile:
      description: The POSIX identity of the user.
      returned: when set
      type: dict
      contains:
        gid:
          description: The POSIX group ID.
          returned: always
          type: int
        secondary_gids:
          description: The secondary POSIX group IDs.
          returned: when set
          type: list
          elements: int
        uid:
          description: The POSIX user ID.
          returned: always
          type: int
    role:
      description: The ARN of the IAM role of the user.
      returned: when returned by AWS
      type: str
    server_id:
      description: The ID of the server.
      returned: always
      type: str
    ssh_public_keys:
      description: The SSH public keys of the user.
      returned: always
      type: list
      elements: dict
      contains:
        date_imported:
          description: When the key was imported.
          returned: when the key was imported
          type: str
        ssh_public_key_body:
          description: The SSH public key.
          returned: always
          type: str
        ssh_public_key_id:
          description: The ID of the key.
          returned: when the key was imported
          type: str
    tags:
      description: The user tags with key case preserved.
      returned: always
      type: dict
    user_name:
      description: The name of the user.
      returned: always
      type: str
"""

import json

try:
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:
    pass

from ansible_collections.amazon.aws.plugins.module_utils.botocore import is_boto3_error_code
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.policy import compare_policies
from ansible_collections.amazon.aws.plugins.module_utils.tagging import (
    ansible_dict_to_boto3_tag_list,
    boto3_tag_list_to_ansible_dict,
    compare_aws_tags,
)
from ansible_collections.amazon.aws.plugins.module_utils.transformation import scrub_none_parameters

from ansible_collections.linuxhq.aws.plugins.module_utils.sdk import require_client_methods
from ansible_collections.linuxhq.aws.plugins.module_utils.tags import (
    apply_tag_deltas,
    require_no_reserved_tag_keys,
    require_resulting_tag_limit,
    require_valid_tags,
)
from ansible_collections.linuxhq.aws.plugins.module_utils.transfer import (
    SERVICE,
    TRANSFER_RETRY,
    describe_user,
    reconcile_transfer_tags,
    transfer_tag_methods,
    user_result,
)

MAX_TAGS = 50
# The default "SSH keys per Service Managed user" quota.
MAX_SSH_KEYS = 50

# Options sent as they are, keyed by the DescribedUser field they set.
SCALAR_FIELDS = {
    "home_directory": "HomeDirectory",
    "home_directory_type": "HomeDirectoryType",
    "role": "Role",
}


def describe_name(module):
    return f"{SERVICE} user {module.params['user_name']} on server {module.params['server_id']}"


def exit_result(module, changed, user):
    result = {"changed": changed, "state": module.params["state"]}
    if user:
        result["user"] = user_result(user, module.params["server_id"])

    module.exit_json(**result)


def key_material(body):
    """Return a key's type and material, without the comment AWS may keep or drop."""
    return " ".join(body.split()[:2])


def requested_mappings(mappings):
    return [scrub_none_parameters({"Entry": m["entry"], "Target": m["target"], "Type": m["type"]}) for m in mappings]


def mappings_differ(current, desired):
    """Compare mappings by entry; a type is compared only when it is supplied."""
    current_by_entry = {mapping["Entry"]: mapping for mapping in current}
    if len(current_by_entry) != len(current) or set(current_by_entry) != {mapping["Entry"] for mapping in desired}:
        return True

    for mapping in desired:
        found = current_by_entry[mapping["Entry"]]
        if found["Target"] != mapping["Target"]:
            return True

        if "Type" in mapping and found.get("Type") != mapping["Type"]:
            return True

    return False


def requested_posix_profile(profile):
    return scrub_none_parameters(
        {"Gid": profile["gid"], "SecondaryGids": profile["secondary_gids"], "Uid": profile["uid"]}
    )


def posix_profile_differs(current, desired):
    return (
        current is None
        or current["Uid"] != desired["Uid"]
        or current["Gid"] != desired["Gid"]
        # Live: UpdateUser keeps the current SecondaryGids when they are omitted, so they are compared only when
        # supplied.
        or (
            "SecondaryGids" in desired
            and sorted(set(current.get("SecondaryGids", []))) != sorted(set(desired["SecondaryGids"]))
        )
    )


def requested_policy(module):
    """Return the parsed policy; type="json" does not parse it, so a string that is not JSON fails cleanly."""
    try:
        return json.loads(module.params["policy"])
    except ValueError as e:
        module.fail_json(msg=f"policy of {describe_name(module)} is not a JSON document: {e}")


def user_changes(module, current):
    """Return the UpdateUser fields that differ from the current user."""
    params = module.params
    changes = {}
    for option, key in SCALAR_FIELDS.items():
        if params[option] is not None and current.get(key) != params[option]:
            changes[key] = params[option]

    if params["home_directory_mappings"] is not None:
        mappings = requested_mappings(params["home_directory_mappings"])
        if mappings_differ(current.get("HomeDirectoryMappings", []), mappings):
            changes["HomeDirectoryMappings"] = mappings

    if params["policy"] is not None:
        current_policy = json.loads(current["Policy"]) if current.get("Policy") else {}
        if compare_policies(current_policy, requested_policy(module)):
            changes["Policy"] = params["policy"]

    if params["posix_profile"] is not None:
        profile = requested_posix_profile(params["posix_profile"])
        if posix_profile_differs(current.get("PosixProfile"), profile):
            changes["PosixProfile"] = profile

    return changes


def key_changes(module, current_keys):
    """Return the key bodies to import and the key IDs to delete."""
    desired = module.params["ssh_public_keys"]
    if desired is None:
        return [], []

    current_materials = {key_material(key["SshPublicKeyBody"]) for key in current_keys}
    desired_by_material = {}
    for body in desired:
        desired_by_material.setdefault(key_material(body), body.strip())

    to_import = [body for material, body in desired_by_material.items() if material not in current_materials]
    # Every current key is checked, so keys that share key material are all removed.
    to_delete = [
        key["SshPublicKeyId"]
        for key in current_keys
        if key_material(key["SshPublicKeyBody"]) not in desired_by_material
    ]
    return to_import, to_delete


def import_keys(client, module, bodies, changed):
    for body in bodies:
        try:
            client.import_ssh_public_key(
                ServerId=module.params["server_id"],
                UserName=module.params["user_name"],
                SshPublicKeyBody=body,
                aws_retry=True,
            )
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(
                e, changed=changed, msg=f"Unable to import an SSH public key for {describe_name(module)}"
            )

        changed = True

    return changed


def delete_keys(client, module, key_ids, changed):
    for key_id in key_ids:
        try:
            client.delete_ssh_public_key(
                ServerId=module.params["server_id"],
                UserName=module.params["user_name"],
                SshPublicKeyId=key_id,
                aws_retry=True,
            )
        except is_boto3_error_code("ResourceNotFoundException"):
            # Deleted elsewhere since the user was described.
            continue
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(
                e, changed=changed, msg=f"Unable to delete SSH public key {key_id} of {describe_name(module)}"
            )

        changed = True

    return changed


def predicted_keys(current_keys, to_import, to_delete):
    kept = [key for key in current_keys if key["SshPublicKeyId"] not in to_delete]
    return kept + [{"SshPublicKeyBody": body} for body in to_import]


def describe_written_user(client, module, changed):
    """Re-read the user after the writes; a user deleted during the run fails instead of returning no user."""
    user = describe_user(client, module, module.params["server_id"], module.params["user_name"], changed=changed)
    if user is None:
        module.fail_json(changed=changed, msg=f"{describe_name(module)} was deleted during the run")

    return user


def create_user(client, module):
    params = module.params
    if params["role"] is None:
        module.fail_json(msg=f"role is required to create {describe_name(module)}")

    tags = params["tags"] or {}
    require_no_reserved_tag_keys(module, tags)
    # CreateUser accepts one key, so the first key is sent with it and the rest are imported afterwards.
    to_import, _to_delete = key_changes(module, [])
    request = scrub_none_parameters(
        {
            "HomeDirectoryMappings": (
                requested_mappings(params["home_directory_mappings"])
                if params["home_directory_mappings"] is not None
                else None
            ),
            "Policy": params["policy"],
            "PosixProfile": requested_posix_profile(params["posix_profile"]) if params["posix_profile"] else None,
            "ServerId": params["server_id"],
            "SshPublicKeyBody": to_import[0] if to_import else None,
            "Tags": ansible_dict_to_boto3_tag_list(tags) if tags else None,
            "UserName": params["user_name"],
            **{key: params[option] for option, key in SCALAR_FIELDS.items()},
        }
    )
    methods = {"create_user": tuple(request), "describe_user": ("ServerId", "UserName")}
    if to_import[1:]:
        methods["import_ssh_public_key"] = ("ServerId", "SshPublicKeyBody", "UserName")

    require_client_methods(module, client, SERVICE, methods)
    if module.check_mode:
        predicted = {key: value for key, value in request.items() if key not in ("ServerId", "SshPublicKeyBody")}
        predicted["SshPublicKeys"] = predicted_keys([], to_import, [])
        # AWS sets PATH when HomeDirectoryType is omitted.
        predicted.setdefault("HomeDirectoryType", "PATH")
        predicted.setdefault("Tags", [])
        exit_result(module, True, predicted)

    try:
        client.create_user(**request, aws_retry=True)
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg=f"Unable to create {describe_name(module)}")

    import_keys(client, module, to_import[1:], changed=True)
    exit_result(module, True, describe_written_user(client, module, changed=True))


def update_user(client, module, current):
    params = module.params
    changes = user_changes(module, current)
    to_import, to_delete = key_changes(module, current.get("SshPublicKeys", []))

    tags_to_set, tag_keys_to_unset = ({}, [])
    if params["tags"] is not None:
        current_tags = boto3_tag_list_to_ansible_dict(current.get("Tags", []))
        tags_to_set, tag_keys_to_unset = compare_aws_tags(current_tags, params["tags"], purge_tags=params["purge_tags"])
        require_no_reserved_tag_keys(module, tags_to_set)
        require_resulting_tag_limit(
            module, current_tags, tags_to_set, tag_keys_to_unset, MAX_TAGS, describe_name(module)
        )

    tags_changed = bool(tags_to_set or tag_keys_to_unset)
    changed = bool(changes or to_import or to_delete or tags_changed)
    if not changed:
        exit_result(module, False, current)

    # Every write is checked before the first one and before check mode exits, so an older botocore fails without
    # modifying anything, in check mode as in a real run.
    methods = transfer_tag_methods(tags_to_set, tag_keys_to_unset)
    if changes:
        methods["update_user"] = ("ServerId", "UserName") + tuple(changes)

    if to_import:
        methods["import_ssh_public_key"] = ("ServerId", "SshPublicKeyBody", "UserName")

    if to_delete:
        methods["delete_ssh_public_key"] = ("ServerId", "SshPublicKeyId", "UserName")

    require_client_methods(module, client, SERVICE, methods)
    if module.check_mode:
        predicted = dict(current, **changes)
        if "PosixProfile" in changes and "SecondaryGids" not in changes["PosixProfile"]:
            secondary_gids = current.get("PosixProfile", {}).get("SecondaryGids")
            if secondary_gids is not None:
                predicted["PosixProfile"] = dict(changes["PosixProfile"], SecondaryGids=secondary_gids)

        predicted["SshPublicKeys"] = predicted_keys(current.get("SshPublicKeys", []), to_import, to_delete)
        exit_result(module, True, apply_tag_deltas(predicted, tags_to_set, tag_keys_to_unset))

    written = False
    if changes:
        try:
            client.update_user(ServerId=params["server_id"], UserName=params["user_name"], **changes, aws_retry=True)
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(e, msg=f"Unable to update {describe_name(module)}")

        written = True

    # A rejected key leaves the current keys in place, unless importing first would exceed the key quota.
    if len(current.get("SshPublicKeys", [])) + len(to_import) > MAX_SSH_KEYS:
        written = delete_keys(client, module, to_delete, written)
        written = import_keys(client, module, to_import, written)
    else:
        written = import_keys(client, module, to_import, written)
        written = delete_keys(client, module, to_delete, written)

    if tags_changed:
        reconcile_transfer_tags(
            module, client, current["Arn"], tags_to_set, tag_keys_to_unset, describe_name(module), changed=written
        )
        written = True

    # Re-read the user, because AWS can normalize what was sent.
    exit_result(module, written, describe_written_user(client, module, changed=written))


def ensure_absent(client, module, current):
    if current is None:
        exit_result(module, False, None)

    if module.check_mode:
        exit_result(module, True, current)

    require_client_methods(module, client, SERVICE, {"delete_user": ("ServerId", "UserName")})
    try:
        client.delete_user(ServerId=module.params["server_id"], UserName=module.params["user_name"], aws_retry=True)
    except is_boto3_error_code("ResourceNotFoundException"):
        # Deleted elsewhere since it was described.
        exit_result(module, False, None)
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg=f"Unable to delete {describe_name(module)}")

    exit_result(module, True, current)


def main():
    argument_spec = {
        "home_directory": {"type": "str"},
        "home_directory_mappings": {
            "elements": "dict",
            "options": {
                "entry": {"required": True, "type": "str"},
                "target": {"required": True, "type": "str"},
                "type": {"choices": ["DIRECTORY", "FILE"], "type": "str"},
            },
            "type": "list",
        },
        "home_directory_type": {"choices": ["LOGICAL", "PATH"], "type": "str"},
        "policy": {"type": "json"},
        "posix_profile": {
            "options": {
                "gid": {"required": True, "type": "int"},
                "secondary_gids": {"elements": "int", "type": "list"},
                "uid": {"required": True, "type": "int"},
            },
            "type": "dict",
        },
        "purge_tags": {"default": True, "type": "bool"},
        "role": {"type": "str"},
        "server_id": {"required": True, "type": "str"},
        "ssh_public_keys": {"elements": "str", "no_log": False, "type": "list"},
        "state": {"choices": ["absent", "present"], "default": "present", "type": "str"},
        "tags": {"aliases": ["resource_tags"], "type": "dict"},
        "user_name": {"required": True, "type": "str"},
    }

    module = AnsibleAWSModule(argument_spec=argument_spec, supports_check_mode=True)
    if module.params["state"] == "present":
        require_valid_tags(module, module.params["tags"], MAX_TAGS)
        if module.params["policy"] is not None:
            requested_policy(module)

    client = module.client("transfer", retry_decorator=TRANSFER_RETRY)
    require_client_methods(module, client, SERVICE, {"describe_user": ("ServerId", "UserName")})
    current = describe_user(client, module, module.params["server_id"], module.params["user_name"])

    if module.params["state"] == "absent":
        ensure_absent(client, module, current)

    if current is None:
        create_user(client, module)

    update_user(client, module, current)


if __name__ == "__main__":
    main()
