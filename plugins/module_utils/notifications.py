# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

try:
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:
    pass

from ansible_collections.amazon.aws.plugins.module_utils.botocore import is_boto3_error_code
from ansible_collections.amazon.aws.plugins.module_utils.retries import AWSRetry

# Every User Notifications Contacts operation reports throttling as ThrottlingException, which AWSRetry does not
# retry by default.
CONTACTS_RETRY = AWSRetry.jittered_backoff(catch_extra_error_codes=["ThrottlingException"])


def list_contact_tags(client, module, contact_arn, missing_ok=False):
    """Return a contact's tag dictionary, or None when missing_ok and it was deleted."""
    msg = f"Unable to list tags for AWS Notifications contact {contact_arn}"
    try:
        response = client.list_tags_for_resource(arn=contact_arn, aws_retry=True)
    # Live: ListTagsForResource reports a missing contact with the unmodeled NotFoundException.
    except is_boto3_error_code(["NotFoundException", "ResourceNotFoundException"]) as e:
        if missing_ok:
            return None

        module.fail_json_aws(e, msg=msg)
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg=msg)

    return response.get("tags", {})
