from contextlib import ExitStack
from unittest.mock import Mock, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.module_utils import transfer
from ansible_collections.linuxhq.aws.plugins.modules import transfer_server_info as plugin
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


def test_documented_servers_match_sdk_shape():
    assert_documents_shape(documented_returns(plugin)["servers"]["contains"], "transfer", "DescribedServer")


def test_servers_are_listed_then_described_skipping_deleted_ones():
    described = {"s-1": {"ServerId": "s-1", "Arn": "arn:1", "Tags": [{"Key": "Name", "Value": "one"}]}}
    values, require = run(
        plugin,
        FakeModule({"server_id": None}, client=Mock()),
        list_servers={"return_value": [{"ServerId": "s-1"}, {"ServerId": "s-gone"}]},
        describe_server={"side_effect": lambda client, module, server_id: described.get(server_id)},
    )

    assert values == {"changed": False, "servers": [{"server_id": "s-1", "arn": "arn:1", "tags": {"Name": "one"}}]}
    assert require.call_args.args[3] == {"describe_server": ("ServerId",), "list_servers": ("NextToken",)}


def test_server_id_describes_one_server_without_listing():
    list_servers = Mock()
    describe_server = Mock(return_value=None)
    client = Mock()
    module = FakeModule({"server_id": SERVER_ID}, client=client)
    values, require = run(plugin, module, list_servers={"new": list_servers}, describe_server={"new": describe_server})

    list_servers.assert_not_called()
    describe_server.assert_called_once_with(client, module, SERVER_ID)
    assert require.call_args.args[3] == {"describe_server": ("ServerId",)}
    assert values["servers"] == []


def test_vpc_servers_get_their_endpoint_security_groups_and_keep_tag_case():
    described = {
        "s-1": {
            "EndpointDetails": {"VpcEndpointId": "vpce-1"},
            "ServerId": "s-1",
            "Tags": [{"Key": "CostCenter", "Value": "a"}],
        },
        "s-2": {"EndpointType": "PUBLIC", "ServerId": "s-2"},
    }
    endpoints = {"VpcEndpoints": [{"Groups": [{"GroupId": "sg-1"}], "VpcEndpointId": "vpce-1"}]}
    with patch.object(transfer, "paginated_query_with_retries", return_value=endpoints) as query:
        values, _require = run(
            plugin,
            FakeModule({"server_id": None}, client=Mock()),
            list_servers={"return_value": [{"ServerId": "s-1"}, {"ServerId": "s-2"}]},
            describe_server={"side_effect": lambda client, module, server_id: dict(described[server_id])},
        )

    query.assert_called_once()
    assert query.call_args.kwargs["Filters"] == [{"Name": "vpc-endpoint-id", "Values": ["vpce-1"]}]
    assert values["servers"][0]["endpoint_details"] == {"security_group_ids": ["sg-1"], "vpc_endpoint_id": "vpce-1"}
    assert values["servers"][0]["tags"] == {"CostCenter": "a"}
    assert "endpoint_details" not in values["servers"][1]


def test_empty_server_id_is_described_rather_than_listing_every_server():
    list_servers = Mock()
    describe_server = Mock(return_value=None)
    values, require = run(
        plugin,
        FakeModule({"server_id": ""}, client=Mock()),
        list_servers={"new": list_servers},
        describe_server={"new": describe_server},
    )

    list_servers.assert_not_called()
    assert describe_server.call_args.args[2] == ""
    assert require.call_args.args[3] == {"describe_server": ("ServerId",)}
    assert values["servers"] == []
