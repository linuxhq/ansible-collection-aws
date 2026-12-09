#!/usr/bin/python
# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: notifications_contacts
version_added: '1.9.0'
short_description: Manage AWS Notifications contacts
description:
  - Manages AWS Notifications email contacts.
  - Requires botocore 1.35.67 or later.
author:
  - Taylor Kimball (@tkimball83)
options:
  email_address:
    description:
      - The email address for the notifications contact.
      - AWS accepts 6 to 254 characters that contain C(@).
    required: true
    type: str
  name:
    description:
      - The notifications contact name.
      - AWS accepts 1 to 64 characters that contain at least one ASCII letter,
        ASCII digit, or one of C(_), C(-), C(.), or C(~).
      - Changing the name of an existing contact fails without modifying the contact.
      - This is required when O(state=present).
    type: str
  state:
    description:
      - Whether the notifications contact should exist.
    choices:
      - absent
      - present
    default: present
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
  diff_mode:
    description: Diff mode is not supported.
    support: none
  check_mode:
    description: Predicts contact and tag changes without modifying AWS.
    support: full
"""

EXAMPLES = r"""
- name: Ensure an AWS Notifications contact is present
  linuxhq.aws.notifications_contacts:
    email_address: dummy01@molecule.org
    name: molecule-dummy01
    tags:
      Name: molecule-dummy01

- name: Ensure an AWS Notifications contact is absent
  linuxhq.aws.notifications_contacts:
    email_address: dummy01@molecule.org
    state: absent
"""

RETURN = r"""
email_contact:
  description:
    - The notifications contact.
  returned: when a contact exists after module execution
  type: dict
  contains:
    address:
      description: The contact email address.
      returned: always
      type: str
    arn:
      description: The contact ARN.
      returned: except when check mode predicts contact creation
      type: str
    creation_time:
      description: The date and time when the contact was created.
      returned: except when check mode predicts contact creation, or when a new contact cannot be read back
      type: str
    name:
      description: The contact name.
      returned: always
      type: str
    status:
      description: The contact activation status.
      returned: always
      type: str
    tags:
      description: The contact tags.
      returned: when O(tags) is provided
      type: dict
    update_time:
      description: The date and time when the contact was last updated.
      returned: except when check mode predicts contact creation, or when a new contact cannot be read back
      type: str
state:
  description:
    - The requested state.
  returned: always
  type: str
"""

try:
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:
    pass

from ansible_collections.amazon.aws.plugins.module_utils.botocore import (
    is_boto3_error_code,
    paginated_query_with_retries,
)
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.retries import AWSRetry
from ansible_collections.amazon.aws.plugins.module_utils.tagging import compare_aws_tags
from ansible_collections.amazon.aws.plugins.module_utils.transformation import (
    boto3_resource_to_ansible_dict,
)

from ansible_collections.linuxhq.aws.plugins.module_utils.notifications import (
    CONTACTS_RETRY,
    list_contact_tags,
)
from ansible_collections.linuxhq.aws.plugins.module_utils.sdk import require_client_methods
from ansible_collections.linuxhq.aws.plugins.module_utils.tags import (
    require_no_reserved_tag_keys,
    require_resulting_tag_limit,
    require_valid_tags,
    updated_tags,
)

# Of the calls this module makes, only DeleteEmailContact models a transient ConflictException;
# CreateEmailContact raises it for a real conflict, which must not be retried.
DELETE_RETRY = AWSRetry.jittered_backoff(catch_extra_error_codes=["ConflictException", "ThrottlingException"])


def get_contact_by_address(client, module):
    email_address = module.params["email_address"]

    try:
        contacts = paginated_query_with_retries(client, "list_email_contacts", retry_decorator=CONTACTS_RETRY)[
            "emailContacts"
        ]
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg="Unable to list AWS Notifications contacts")

    for contact in contacts:
        if contact["address"] == email_address:
            return contact

    return None


def ensure_absent(client, module):
    contact = get_contact_by_address(client, module)
    changed = contact is not None

    if changed and not module.check_mode:
        require_client_methods(
            module,
            client,
            "NotificationsContacts",
            {"delete_email_contact": ("arn",)},
        )
        try:
            DELETE_RETRY(client.delete_email_contact)(arn=contact["arn"])
        except is_boto3_error_code("ResourceNotFoundException"):
            # The contact was deleted after it was read, so this run changed nothing.
            changed = False
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(
                e,
                msg=f"Unable to delete AWS Notifications contact {module.params['email_address']}",
            )

    module.exit_json(
        changed=changed,
        state="absent",
    )


def ensure_present(client, module):
    email_address = module.params["email_address"]
    name = module.params["name"]
    tags = module.params["tags"]
    contact = get_contact_by_address(client, module)
    # A new contact is inactive until its address is activated.
    desired_contact = {
        "address": email_address,
        "name": name,
        "status": "inactive",
    }
    # The contact is matched by address, so only a missing contact needs creating.
    resource_changed = contact is None

    tags_to_set, tag_keys_to_unset = ({}, [])
    if contact is not None and contact["name"] != name:
        module.fail_json(
            msg=(
                "name cannot be changed for an existing AWS Notifications contact. "
                "The existing contact has not been modified."
            )
        )

    if contact is not None and tags is not None:
        require_client_methods(
            module,
            client,
            "NotificationsContacts",
            {"list_tags_for_resource": ("arn",)},
        )
        contact["tags"] = list_contact_tags(client, module, contact["arn"])

        tags_to_set, tag_keys_to_unset = compare_aws_tags(
            contact["tags"],
            tags,
            purge_tags=module.params["purge_tags"],
        )
        # Live: User Notifications Contacts rejects these keys, after any tag removal of the same run.
        require_no_reserved_tag_keys(module, tags_to_set)
        # Live: TagResource rejects a resulting tag set over 50 user tags with BadRequestException, although the API
        # model allows 200 tags in one request.
        require_resulting_tag_limit(
            module, contact["tags"], tags_to_set, tag_keys_to_unset, 50, "AWS Notifications contact"
        )

    changed = bool(resource_changed or tags_to_set or tag_keys_to_unset)

    if changed and not module.check_mode:
        if resource_changed:
            request = {
                "emailAddress": email_address,
                "name": name,
            }
            if tags:
                request["tags"] = tags

            # The contact is read back after creation, so that call is checked before creating anything.
            require_client_methods(
                module,
                client,
                "NotificationsContacts",
                {"create_email_contact": tuple(request), "get_email_contact": ("arn",)},
            )
            try:
                create_response = client.create_email_contact(**request, aws_retry=True)
            except (BotoCoreError, ClientError) as e:
                module.fail_json_aws(
                    e,
                    msg=f"Unable to create AWS Notifications contact {email_address}",
                )

            contact_arn = create_response["arn"]

            try:
                contact = client.get_email_contact(
                    arn=contact_arn,
                    aws_retry=True,
                )["emailContact"]
            except is_boto3_error_code("ResourceNotFoundException"):
                contact = dict(desired_contact, arn=contact_arn)
            except (BotoCoreError, ClientError) as e:
                module.fail_json_aws(
                    e,
                    changed=True,
                    msg=f"Unable to get AWS Notifications contact {contact_arn}",
                )

            if tags is not None:
                contact["tags"] = tags
        else:
            contact_arn = contact["arn"]
            tag_methods = {}
            if tag_keys_to_unset:
                tag_methods["untag_resource"] = ("arn", "tagKeys")

            if tags_to_set:
                tag_methods["tag_resource"] = ("arn", "tags")

            require_client_methods(module, client, "NotificationsContacts", tag_methods)
            if tag_keys_to_unset:
                try:
                    client.untag_resource(
                        arn=contact_arn,
                        tagKeys=tag_keys_to_unset,
                        aws_retry=True,
                    )
                except (BotoCoreError, ClientError) as e:
                    module.fail_json_aws(
                        e,
                        msg=f"Unable to remove tags from AWS Notifications contact {contact_arn}",
                    )

            if tags_to_set:
                try:
                    client.tag_resource(
                        arn=contact_arn,
                        tags=tags_to_set,
                        aws_retry=True,
                    )
                except (BotoCoreError, ClientError) as e:
                    module.fail_json_aws(
                        e,
                        changed=bool(tag_keys_to_unset),
                        msg=f"Unable to tag AWS Notifications contact {contact_arn}",
                    )

            contact["tags"] = updated_tags(contact["tags"], tags_to_set, tag_keys_to_unset)
    elif changed and module.check_mode:
        if resource_changed:
            contact = dict(desired_contact)
            if tags is not None:
                contact["tags"] = tags
        else:
            contact["tags"] = updated_tags(contact["tags"], tags_to_set, tag_keys_to_unset)

    module.exit_json(
        changed=changed,
        email_contact=boto3_resource_to_ansible_dict(
            contact, transform_tags=False, force_tags=False, ignore_list=["tags"]
        ),
        state="present",
    )


def main():
    module = AnsibleAWSModule(
        argument_spec={
            "email_address": {"required": True, "type": "str"},
            "name": {"type": "str"},
            "purge_tags": {"default": True, "type": "bool"},
            "state": {
                "choices": ["absent", "present"],
                "default": "present",
                "type": "str",
            },
            "tags": {"aliases": ["resource_tags"], "type": "dict"},
        },
        required_if=[("state", "present", ["name"])],
        supports_check_mode=True,
    )
    state = module.params["state"]

    # required_if counts only supplied keys, so an explicit null name passes it.
    if state == "present" and module.params["name"] is None:
        module.fail_json(msg="state is present but all of the following are missing: name")

    require_valid_tags(module, module.params["tags"] if state == "present" else None, 50, restricted_characters=True)
    client = module.client(
        "notificationscontacts",
        retry_decorator=CONTACTS_RETRY,
    )
    require_client_methods(
        module,
        client,
        "NotificationsContacts",
        {"list_email_contacts": ("nextToken",)},
    )

    if state == "present":
        ensure_present(client, module)

    if state == "absent":
        ensure_absent(client, module)


if __name__ == "__main__":
    main()
