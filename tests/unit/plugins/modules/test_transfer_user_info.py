from contextlib import ExitStack
from unittest.mock import Mock, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.modules import transfer_user_info as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
)

SERVER_ID = "s-0123456789abcdef0"


def run(plugin, module, **patches):
    with ExitStack() as stack:
        stack.enter_context(patch.object(plugin, "AnsibleAWSModule", return_value=module))
        require = stack.enter_context(patch.object(plugin, "require_client_methods"))
        for name, value in patches.items():
            stack.enter_context(patch.object(plugin, name, **value))

        raised = stack.enter_context(pytest.raises(ModuleExit))
        plugin.main()

    return raised.value.values, require


def test_module_contract():
    assert_module_contract(plugin)


def test_documented_users_match_sdk_shape():
    assert_documents_shape(documented_returns(plugin)["users"]["contains"], "transfer", "DescribedUser")


def test_users_are_listed_then_described_with_their_server():
    client = Mock()
    module = FakeModule({"server_id": SERVER_ID, "user_name": None}, client=client)
    list_users = Mock(return_value=[{"UserName": "a"}])
    describe_user = Mock(return_value={"UserName": "a", "Arn": "arn:a"})
    values, require = run(plugin, module, list_users={"new": list_users}, describe_user={"new": describe_user})

    list_users.assert_called_once_with(client, module, SERVER_ID)
    describe_user.assert_called_once_with(client, module, SERVER_ID, "a")

    assert values["users"] == [
        {"arn": "arn:a", "server_id": SERVER_ID, "ssh_public_keys": [], "tags": {}, "user_name": "a"}
    ]
    assert require.call_args.args[3] == {
        "describe_user": ("ServerId", "UserName"),
        "list_users": ("NextToken", "ServerId"),
    }


def test_missing_server_returns_no_users():
    values, _require = run(
        plugin,
        FakeModule({"server_id": SERVER_ID, "user_name": None}, client=Mock()),
        list_users={"return_value": None},
    )
    assert values["users"] == []


def test_user_name_describes_one_user_without_listing():
    list_users = Mock()
    values, _require = run(
        plugin,
        FakeModule({"server_id": SERVER_ID, "user_name": "gone"}, client=Mock()),
        list_users={"new": list_users},
        describe_user={"return_value": None},
    )

    list_users.assert_not_called()
    assert values["users"] == []


def test_mixed_case_tag_keys_are_preserved():
    values, _require = run(
        plugin,
        FakeModule({"server_id": SERVER_ID, "user_name": "a"}, client=Mock()),
        describe_user={"return_value": {"UserName": "a", "Tags": [{"Key": "CostCenter", "Value": "a"}]}},
    )
    assert values["users"][0]["tags"] == {"CostCenter": "a"}


def test_user_deleted_after_listing_is_dropped():
    values, _require = run(
        plugin,
        FakeModule({"server_id": SERVER_ID, "user_name": None}, client=Mock()),
        list_users={"return_value": [{"UserName": "a"}, {"UserName": "gone"}, {"UserName": "c"}]},
        describe_user={
            "side_effect": lambda client, module, server_id, name: None if name == "gone" else {"UserName": name}
        },
    )
    assert [user["user_name"] for user in values["users"]] == ["a", "c"]


def test_user_name_lookup_does_not_require_list_users():
    list_users = Mock()
    _values, require = run(
        plugin,
        FakeModule({"server_id": SERVER_ID, "user_name": "a"}, client=Mock()),
        list_users={"new": list_users},
        describe_user={"return_value": {"UserName": "a"}},
    )

    list_users.assert_not_called()
    assert "list_users" not in require.call_args.args[3]


def test_empty_user_name_is_looked_up_rather_than_listing_every_user():
    list_users = Mock()
    describe_user = Mock(return_value=None)
    values, require = run(
        plugin,
        FakeModule({"server_id": SERVER_ID, "user_name": ""}, client=Mock()),
        list_users={"new": list_users},
        describe_user={"new": describe_user},
    )

    list_users.assert_not_called()
    assert describe_user.call_args.args[3] == ""
    assert "list_users" not in require.call_args.args[3]
    assert values["users"] == []
