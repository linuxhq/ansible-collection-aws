from unittest.mock import Mock, patch

import pytest
from botocore.exceptions import ClientError

from ansible_collections.linuxhq.aws.plugins.modules import notifications_contacts_info as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    assert_module_contract,
)


def test_module_contract():
    options = assert_module_contract(plugin)
    assert options["argument_spec"]["arn"]["type"] == "str"


def test_arn_uses_get_and_loads_tags():
    client = Mock(
        get_email_contact=Mock(
            return_value={
                "emailContact": {
                    "arn": "arn:contact",
                    "address": "a@example.com",
                    "creationTime": "2026-01-01T00:00:00Z",
                    "name": "Operations",
                    "status": "active",
                    "updateTime": "2026-01-01T00:00:00Z",
                }
            }
        ),
        list_tags_for_resource=Mock(return_value={"tags": {"Env": "test"}}),
    )
    module = FakeModule({"arn": "arn:contact"}, client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert raised.value.values["email_contacts"][0]["tags"] == {"Env": "test"}
    assert [call.args[3] for call in require.call_args_list] == [
        {"get_email_contact": ("arn",)},
        {"list_tags_for_resource": ("arn",)},
    ]


def test_list_requires_pagination_parameters():
    client = Mock()
    module = FakeModule({"arn": None}, client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "paginated_query_with_retries", return_value={"emailContacts": []}) as query,
        patch.object(plugin, "require_client_methods") as require,
        pytest.raises(ModuleExit),
    ):
        plugin.main()

    require.assert_called_once_with(
        module,
        client,
        "NotificationsContacts",
        {"list_email_contacts": ("nextToken",)},
    )
    query.assert_called_once_with(client, "list_email_contacts", retry_decorator=plugin.CONTACTS_RETRY)


def test_list_failure_names_the_operation():
    error = ClientError({"Error": {"Code": "AccessDeniedException", "Message": "denied"}}, "ListEmailContacts")
    module = FakeModule({"arn": None}, client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "paginated_query_with_retries", side_effect=error),
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values["msg"] == "Unable to list AWS Notifications contacts"


def test_client_retry_retries_throttling():
    module = FakeModule({"arn": None})
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "paginated_query_with_retries", return_value={"emailContacts": []}),
        patch.object(plugin, "require_client_methods"),
        patch.object(module, "client", return_value=Mock()) as client,
        pytest.raises(ModuleExit),
    ):
        plugin.main()

    decorator = client.call_args.kwargs["retry_decorator"]
    error = ClientError({"Error": {"Code": "ThrottlingException", "Message": "slow down"}}, "GetEmailContact")
    operation = Mock(side_effect=[error, {}])
    with patch("time.sleep"):
        assert decorator(operation)() == {}

    assert operation.call_count == 2


def test_missing_contact_arn_returns_an_empty_list():
    client = Mock()
    client.get_email_contact.side_effect = ClientError(
        {"Error": {"Code": "ResourceNotFoundException", "Message": "missing"}}, "GetEmailContact"
    )
    module = FakeModule({"arn": "arn:missing"}, client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert raised.value.values["email_contacts"] == []


def test_contact_deleted_before_its_tags_are_listed_is_dropped():
    # Live: ListTagsForResource on a deleted contact's well-formed ARN fails with the unmodeled NotFoundException.
    client = Mock()
    client.list_tags_for_resource.side_effect = ClientError(
        {"Error": {"Code": "NotFoundException", "Message": "Resource was not found"}}, "ListTagsForResource"
    )
    module = FakeModule({"arn": None}, client=client)
    contact = {
        "address": "a@example.com",
        "arn": "arn:contact",
        "creationTime": "2026-01-01T00:00:00Z",
        "name": "Operations",
        "status": "active",
        "updateTime": "2026-01-01T00:00:00Z",
    }
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "paginated_query_with_retries", return_value={"emailContacts": [contact]}),
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert raised.value.values["email_contacts"] == []
