from unittest.mock import Mock, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.modules import global_accelerator_info as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    assert_module_contract,
)


def test_accelerator_disappearing_during_tag_lookup_is_omitted():
    client = Mock()
    client.list_tags_for_resource.side_effect = plugin.ClientError(
        {
            "Error": {
                "Code": "AcceleratorNotFoundException",
                "Message": "gone",
            }
        },
        "ListTagsForResource",
    )
    module = FakeModule(
        {
            "arn": "arn:gone",
            "include_endpoint_groups": False,
            "include_listeners": False,
        },
        client=client,
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "get_accelerator_by_arn", return_value={"AcceleratorArn": "arn:gone"}),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert raised.value.values["accelerators"] == []


def test_module_contract():
    options = assert_module_contract(plugin)
    assert options["argument_spec"]["include_endpoint_groups"]["default"] is False


def test_empty_arn_lists_every_accelerator():
    module = FakeModule({"arn": "", "include_endpoint_groups": False, "include_listeners": False}, client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "list_accelerators", return_value=[]) as list_accelerators,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    list_accelerators.assert_called_once_with(module.client(), module)
    module.client().describe_accelerator.assert_not_called()
    assert raised.value.values["accelerators"] == []


def test_empty_results_require_only_the_accelerator_listing():
    module = FakeModule(
        {"arn": None, "include_endpoint_groups": True, "include_listeners": False},
        client=Mock(),
    )
    require = Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods", require),
        patch.object(plugin, "list_accelerators", return_value=[]),
        pytest.raises(ModuleExit),
    ):
        plugin.main()

    # Listener, endpoint group, and tag methods are checked only when an accelerator is found.
    require.assert_not_called()


def test_endpoint_groups_are_nested_under_their_listener():
    client = Mock()
    client.list_tags_for_resource.return_value = {"Tags": []}
    module = FakeModule(
        {
            "arn": "arn:accelerator",
            "include_endpoint_groups": True,
            "include_listeners": False,
        },
        client=client,
    )
    require = Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods", require),
        patch.object(
            plugin, "get_accelerator_by_arn", return_value={"AcceleratorArn": "arn:accelerator", "Name": "main"}
        ),
        patch.object(
            plugin,
            "paginated_query_with_retries",
            side_effect=[
                {"Listeners": [{"ListenerArn": "arn:listener"}]},
                {"EndpointGroups": [{"EndpointGroupArn": "arn:endpoint-group"}]},
            ],
        ),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    listener = raised.value.values["accelerators"][0]["listeners"][0]
    assert listener["accelerator_arn"] == "arn:accelerator"
    assert listener["endpoint_groups"][0]["endpoint_group_arn"] == "arn:endpoint-group"
    required_methods = {method for call in require.call_args_list for method in call.args[3]}
    assert "list_listeners" in required_methods
    assert "list_endpoint_groups" in required_methods


def test_listing_methods_are_checked_once_for_every_accelerator_and_listener():
    client = Mock()
    client.list_tags_for_resource.return_value = {"Tags": []}
    module = FakeModule({"arn": None, "include_endpoint_groups": True, "include_listeners": False}, client=client)
    require = Mock()
    accelerators = [{"AcceleratorArn": "arn:a", "Name": "a"}, {"AcceleratorArn": "arn:b", "Name": "b"}]
    listeners = {"Listeners": [{"ListenerArn": "arn:l1"}, {"ListenerArn": "arn:l2"}]}
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods", require),
        patch.object(plugin, "list_accelerators", return_value=accelerators),
        patch.object(
            plugin,
            "paginated_query_with_retries",
            side_effect=lambda client, method, **kwargs: (
                listeners if method == "list_listeners" else {"EndpointGroups": []}
            ),
        ),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert len(raised.value.values["accelerators"]) == 2
    checked = [method for call in require.call_args_list for method in call.args[3]]
    assert checked.count("list_listeners") == 1
    assert checked.count("list_endpoint_groups") == 1


def test_missing_accelerator_arn_returns_an_empty_list():
    client = Mock()
    module = FakeModule(
        {"arn": "arn:missing", "include_endpoint_groups": False, "include_listeners": False},
        client=client,
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "get_accelerator_by_arn", return_value=None) as get_accelerator_by_arn,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert raised.value.values["accelerators"] == []
    get_accelerator_by_arn.assert_called_once_with(client, module, "arn:missing")
    client.list_tags_for_resource.assert_not_called()


def not_found(code, operation):
    return plugin.ClientError({"Error": {"Code": code, "Message": "gone"}}, operation)


def run_listing(params, accelerators, listing):
    """Run main() over listed accelerators; listing is the paginated_query_with_retries side effect."""
    client = Mock()
    client.list_tags_for_resource.return_value = {"Tags": [{"Key": "Env", "Value": "Prod"}]}
    module = FakeModule(dict({"arn": None}, **params), client=client)
    require = Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods", require),
        patch.object(plugin, "list_accelerators", return_value=accelerators),
        patch.object(plugin, "paginated_query_with_retries", side_effect=listing) as query,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    return raised.value.values, client, require, query


def test_accelerator_disappearing_before_its_listeners_are_listed_is_omitted():
    def listing(client, method, **kwargs):
        if kwargs["AcceleratorArn"] == "arn:gone":
            raise not_found("AcceleratorNotFoundException", "ListListeners")

        return {"Listeners": []}

    accelerators = [{"AcceleratorArn": "arn:gone", "Name": "gone"}, {"AcceleratorArn": "arn:kept", "Name": "kept"}]
    result, _client, _require, _query = run_listing(
        {"include_endpoint_groups": False, "include_listeners": True}, accelerators, listing
    )

    assert result["accelerator_arns"] == ["arn:kept"]


def test_listener_disappearing_before_its_endpoint_groups_are_listed_is_omitted():
    def listing(client, method, **kwargs):
        if method == "list_listeners":
            return {"Listeners": [{"ListenerArn": "arn:gone"}, {"ListenerArn": "arn:kept"}]}

        if kwargs["ListenerArn"] == "arn:gone":
            raise not_found("ListenerNotFoundException", "ListEndpointGroups")

        return {"EndpointGroups": []}

    result, _client, _require, _query = run_listing(
        {"include_endpoint_groups": True, "include_listeners": False},
        [{"AcceleratorArn": "arn:accelerator", "Name": "main"}],
        listing,
    )

    assert [listener["listener_arn"] for listener in result["accelerators"][0]["listeners"]] == ["arn:kept"]


def test_listeners_without_endpoint_groups_are_not_described_further():
    result, client, require, query = run_listing(
        {"include_endpoint_groups": False, "include_listeners": True},
        [{"AcceleratorArn": "arn:accelerator", "Name": "main"}],
        [{"Listeners": [{"ListenerArn": "arn:listener", "Protocol": "TCP"}]}],
    )

    assert result["accelerators"][0]["listeners"] == [
        {"accelerator_arn": "arn:accelerator", "listener_arn": "arn:listener", "protocol": "TCP"}
    ]
    query.assert_called_once_with(client, "list_listeners", AcceleratorArn="arn:accelerator")
    assert require.call_args.args[3] == {
        "list_tags_for_resource": ("ResourceArn",),
        "list_listeners": ("AcceleratorArn", "NextToken"),
    }


def test_tags_are_returned_as_a_dictionary_without_listeners():
    result, _client, _require, query = run_listing(
        {"include_endpoint_groups": False, "include_listeners": False},
        [{"AcceleratorArn": "arn:accelerator", "Name": "main"}],
        [],
    )

    assert result == {
        "accelerator_arns": ["arn:accelerator"],
        "accelerators": [{"accelerator_arn": "arn:accelerator", "name": "main", "tags": {"Env": "Prod"}}],
        "changed": False,
    }
    query.assert_not_called()
