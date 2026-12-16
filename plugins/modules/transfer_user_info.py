#!/usr/bin/python
# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: transfer_user_info
version_added: '2.7.0'
short_description: Gather information about AWS Transfer Family users
description:
  - Gathers information about the users of an AWS Transfer Family server.
  - Each user is described, so the results include its tags, policy, and SSH public keys.
  - This module maps to the Transfer Family C(ListUsers) and C(DescribeUser) APIs,
    the APIs behind C(aws transfer list-users) and C(aws transfer describe-user).
author:
  - Taylor Kimball (@tkimball83)
options:
  server_id:
    description:
      - The ID of the server, such as C(s-1234567890abcdef0).
    required: true
    type: str
  user_name:
    description:
      - The name of the user to describe.
      - When omitted, every user of the server is returned.
      - A user that does not exist returns an empty list.
    type: str
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
attributes:
  check_mode:
    description: This module does not modify state.
    support: full
  diff_mode:
    description: Diff mode is not supported.
    support: none
"""

EXAMPLES = r"""
- name: Gather information about every user of a Transfer Family server
  linuxhq.aws.transfer_user_info:
    server_id: s-1234567890abcdef0

- name: Gather information about one user
  linuxhq.aws.transfer_user_info:
    server_id: s-1234567890abcdef0
    user_name: example
"""

RETURN = r"""
users:
  description:
    - The users found.
    - An empty list is returned when no user matches or the server does not exist.
  returned: always
  type: list
  elements: dict
  contains:
    arn:
      description: The user ARN.
      returned: always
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
          returned: always
          type: str
        ssh_public_key_body:
          description: The SSH public key.
          returned: always
          type: str
        ssh_public_key_id:
          description: The ID of the key.
          returned: always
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

from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule

from ansible_collections.linuxhq.aws.plugins.module_utils.sdk import require_client_methods
from ansible_collections.linuxhq.aws.plugins.module_utils.transfer import (
    SERVICE,
    TRANSFER_RETRY,
    describe_user,
    list_users,
    user_result,
)


def main():
    module = AnsibleAWSModule(
        argument_spec={
            "server_id": {"required": True, "type": "str"},
            "user_name": {"type": "str"},
        },
        supports_check_mode=True,
    )
    server_id = module.params["server_id"]
    user_name = module.params["user_name"]

    client = module.client("transfer", retry_decorator=TRANSFER_RETRY)
    methods = {"describe_user": ("ServerId", "UserName")}
    if user_name is None:
        methods["list_users"] = ("NextToken", "ServerId")

    require_client_methods(module, client, SERVICE, methods)

    if user_name is not None:
        user_names = [user_name]
    else:
        # ListUsers returns no tags, policy, or keys, so each user is described.
        user_names = [listed["UserName"] for listed in list_users(client, module, server_id) or []]

    users = []
    for found_name in user_names:
        # A user deleted since it was listed is skipped.
        user = describe_user(client, module, server_id, found_name)
        if user:
            users.append(user_result(user, server_id))

    module.exit_json(changed=False, users=users)


if __name__ == "__main__":
    main()
