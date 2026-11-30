from types import SimpleNamespace
from unittest.mock import ANY, Mock, patch

import pytest
import yaml

from ansible_collections.linuxhq.aws.plugins.module_utils import sdk as sdk_utils
from ansible_collections.linuxhq.aws.plugins.module_utils import tags as tag_utils
from ansible_collections.linuxhq.aws.plugins.modules import ec2_transit_gateway_route_table as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules import utils
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    ModuleExit,
    ModuleFail,
    ModuleInitialized,
    assert_module_contract,
    assert_module_rejects,
    model_mock_client,
)


class FakeModule(utils.FakeModule):
    """Supply the wait bounds that the argument spec always sets, unless a test overrides them."""

    def __init__(self, params, **kwargs):
        super().__init__(dict({"wait_delay": 5, "wait_timeout": 600}, **params), **kwargs)


@pytest.fixture
def attachments_found():
    """Treat every route attachment as an existing attachment of the route table's transit gateway."""
    with patch.object(plugin, "require_route_attachments") as require_attachments:
        yield require_attachments


@pytest.mark.parametrize("code", ["InvalidRoute.NotFound", "InvalidRouteTableID.NotFound"])
def test_route_delete_tolerates_route_disappearing(code):
    client = Mock()
    client.delete_transit_gateway_route.side_effect = plugin.ClientError(
        {"Error": {"Code": code, "Message": "gone"}},
        "DeleteTransitGatewayRoute",
    )
    module = FakeModule({"wait": True})
    with (
        patch.object(plugin, "wait_for_route_absent") as wait,
        patch.object(plugin, "require_client_methods"),
    ):
        changed, route = plugin.ensure_route_absent(
            client, module, "tgw-rtb-1", "10.0.0.0/8", {"State": "active", "Type": "static"}
        )

    assert changed is False
    assert route is None
    wait.assert_not_called()


@pytest.mark.parametrize("wait", [True, False])
def test_absent_tolerates_route_table_disappearing_during_delete(wait):
    client = Mock()
    client.delete_transit_gateway_route_table.side_effect = plugin.ClientError(
        {
            "Error": {
                "Code": "InvalidRouteTableID.NotFound",
                "Message": "gone",
            }
        },
        "DeleteTransitGatewayRouteTable",
    )
    module = FakeModule({"state": "absent", "wait": wait})
    current = {"State": "available", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    with (
        patch.object(plugin, "find_route_tables", return_value=[current]),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "wait_for_route_table") as wait_for_route_table,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is False
    assert "transit_gateway_route_table" not in raised.value.values
    wait_for_route_table.assert_not_called()


def test_module_contract():
    options = assert_module_contract(plugin)
    assert len(options["required_one_of"]) == 2
    assert "default" not in options["argument_spec"]["routes"]["options"]["blackhole"]
    assert options["argument_spec"]["tags"]["aliases"] == ["resource_tags"]
    assert options["argument_spec"]["purge_routes"]["default"] is True


def test_name_is_merged_into_desired_tags():
    module = SimpleNamespace(params={"name": "main", "tags": {"Env": "prod"}})
    assert plugin.desired_tags(module) == {"Env": "prod", "Name": "main"}


def test_tag_count_is_not_checked_before_the_client_is_created():
    module = FakeModule(
        {
            "name": "main",
            "purge_routes": False,
            "routes": None,
            "state": "present",
            "tags": {str(index): "" for index in range(50)},
            "transit_gateway_id": "tgw-1",
            "transit_gateway_route_table_id": None,
        }
    )
    # The tag count is checked against the tags a write would leave, or left to AWS on a create that sends the tags.
    module.client = Mock(side_effect=ModuleInitialized)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_positive_wait_bounds"),
        pytest.raises(ModuleInitialized),
    ):
        plugin.main()


@pytest.mark.parametrize("name", [None, "main"])
def test_tag_keys_may_contain_128_characters_but_not_129(name):
    params = {
        "name": name,
        "purge_routes": False,
        "routes": None,
        "state": "present",
        "tags": {"k" * 128: "v"},
        "transit_gateway_id": "tgw-1" if name else None,
        "transit_gateway_route_table_id": None if name else "tgw-rtb-1",
    }
    module = FakeModule(params, client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_positive_wait_bounds"),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "ensure_present") as ensure_present,
    ):
        plugin.main()

    ensure_present.assert_called_once_with(module.client(), module)

    params["tags"] = {"k" * 129: "v"}
    assert_module_rejects(plugin, params, "tag keys must contain 1 to 128 characters and values at most 256 characters")


def test_absent_does_not_validate_unused_routes():
    module = FakeModule(
        {
            "name": None,
            "purge_routes": True,
            "routes": [{"destination_cidr_block": "not-a-cidr", "state": "present"}],
            "state": "absent",
            "tags": None,
            "transit_gateway_id": None,
            "transit_gateway_route_table_id": "tgw-rtb-1",
        }
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "require_positive_wait_bounds"),
        patch.object(plugin, "ensure_absent") as ensure_absent,
    ):
        plugin.main()

    ensure_absent.assert_called_once_with(None, module)


def test_name_lookup_gates_only_describe_parameters():
    client = Mock()
    module = FakeModule(
        {
            "name": "main",
            "purge_routes": False,
            "purge_tags": True,
            "routes": None,
            "state": "present",
            "tags": None,
            "transit_gateway_id": "tgw-1",
            "transit_gateway_route_table_id": None,
        },
        client=client,
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_positive_wait_bounds"),
        patch.object(plugin, "require_client_methods") as require_methods,
        patch.object(plugin, "ensure_present"),
    ):
        plugin.main()

    require_methods.assert_called_once_with(
        module,
        client,
        "EC2",
        {
            "describe_transit_gateway_route_tables": (
                "Filters",
                "NextToken",
                "TransitGatewayRouteTableIds",
            )
        },
    )


def ec2_client_without_route_search_next_token():
    """Return a mock client with the real EC2 model; without_next_token drops SearchTransitGatewayRoutes NextToken."""
    return model_mock_client("ec2")


def without_next_token(parameters):
    def available(client, method_name):
        names = parameters(client, method_name)
        return [name for name in names if not (method_name == "search_transit_gateway_routes" and name == "NextToken")]

    return available


@pytest.mark.parametrize(
    "overrides, found",
    [
        # A tag change on an existing table would be written before the first route search.
        ({"tags": {"Env": "test"}, "purge_tags": False}, {"TransitGatewayRouteTableId": "tgw-rtb-1"}),
        # A missing table would be created before the first route search.
        ({"name": "main", "transit_gateway_id": "tgw-1", "transit_gateway_route_table_id": None}, None),
    ],
)
def test_unsupported_route_search_fails_before_any_write(overrides, found):
    client = ec2_client_without_route_search_next_token()
    route = {"blackhole": True, "destination_cidr_block": "10.0.0.0/8", "state": "present"}
    module = FakeModule(present_params(purge_routes=False, routes=[route], **overrides), client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(
            sdk_utils,
            "get_boto3_client_method_parameters",
            without_next_token(sdk_utils.get_boto3_client_method_parameters),
        ),
        patch.object(
            plugin,
            "find_route_table",
            return_value=dict(found, State="available", TransitGatewayId="tgw-1") if found else None,
        ),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values == {
        "changed": False,
        "msg": "Installed botocore does not support EC2 search_transit_gateway_routes parameter NextToken",
    }
    client.create_tags.assert_not_called()
    client.create_transit_gateway_route_table.assert_not_called()


@pytest.mark.parametrize(
    "routes, purge_routes, searched",
    [
        (None, True, False),
        ([], False, False),
        ([], True, True),
        ([{"blackhole": True, "destination_cidr_block": "10.0.0.0/8", "state": "present"}], False, True),
    ],
)
def test_route_search_support_is_checked_only_when_routes_will_be_searched(routes, purge_routes, searched):
    client = Mock()
    module = FakeModule(present_params(purge_routes=purge_routes, routes=routes), client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require_methods,
        patch.object(plugin, "ensure_present"),
    ):
        plugin.main()

    require_methods.assert_called_once()
    assert ("search_transit_gateway_routes" in require_methods.call_args.args[3]) is searched


def identifier_params(state, **identifiers):
    """Present every identifier as Ansible does, with None for those the task leaves unset."""
    return present_params(
        state=state,
        **dict({"name": None, "transit_gateway_id": None, "transit_gateway_route_table_id": None}, **identifiers),
    )


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("state", ["absent", "present"])
@pytest.mark.parametrize(
    "identifiers, message",
    [
        ({"transit_gateway_route_table_id": ""}, "transit_gateway_route_table_id must not be empty"),
        (
            {"name": "main", "transit_gateway_id": "tgw-1", "transit_gateway_route_table_id": ""},
            "transit_gateway_route_table_id must not be empty",
        ),
        ({"name": "", "transit_gateway_id": "tgw-1"}, "name must not be empty"),
        ({"name": "", "transit_gateway_route_table_id": "tgw-rtb-1"}, "name must not be empty"),
        ({"name": "main", "transit_gateway_id": ""}, "transit_gateway_id must not be empty"),
        (
            {"transit_gateway_id": "", "transit_gateway_route_table_id": "tgw-rtb-1"},
            "transit_gateway_id must not be empty",
        ),
        ({}, "name and transit_gateway_id are required when transit_gateway_route_table_id is omitted"),
        ({"name": "main"}, "name and transit_gateway_id are required when transit_gateway_route_table_id is omitted"),
        (
            {"transit_gateway_id": "tgw-1"},
            "name and transit_gateway_id are required when transit_gateway_route_table_id is omitted",
        ),
    ],
)
def test_empty_or_null_identifiers_fail_before_any_aws_call(identifiers, message, state, check_mode):
    # required_one_of accepts these explicit nulls and empty strings, and each one would drop a lookup filter
    # so that state=absent, or a route purge, could act on an unrelated route table.
    module = FakeModule(identifier_params(state, **identifiers), check_mode=check_mode)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(module, "client", side_effect=AssertionError("Unexpected client")),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values["msg"] == message


@pytest.mark.parametrize("state", ["absent", "present"])
@pytest.mark.parametrize(
    "identifiers",
    [
        {"transit_gateway_route_table_id": "tgw-rtb-1"},
        {"transit_gateway_id": "tgw-1", "transit_gateway_route_table_id": "tgw-rtb-1"},
        {"name": "main", "transit_gateway_route_table_id": "tgw-rtb-1"},
        {"name": "main", "transit_gateway_id": "tgw-1", "transit_gateway_route_table_id": "tgw-rtb-1"},
        {"name": "main", "transit_gateway_id": "tgw-1"},
    ],
)
def test_supplied_identifiers_reach_the_route_table_lookup(identifiers, state):
    client = Mock()
    module = FakeModule(identifier_params(state, **identifiers), client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, f"ensure_{state}") as ensure,
    ):
        plugin.main()

    ensure.assert_called_once_with(client, module)


def test_static_route_matches_attachment():
    route = {
        "State": "active",
        "Type": "static",
        "TransitGatewayAttachments": [{"TransitGatewayAttachmentId": "tgw-attach-1"}],
    }
    assert plugin.desired_route_matches(route, {"transit_gateway_attachment_id": "tgw-attach-1"})
    assert not plugin.desired_route_matches(route, {"transit_gateway_attachment_id": "tgw-attach-2"})


def test_check_mode_builds_blackhole_route():
    # EC2 returns a blackhole route without TransitGatewayAttachments (live probe).
    assert plugin.check_mode_route({"blackhole": True, "destination_cidr_block": "10.0.0.0/8"}) == {
        "DestinationCidrBlock": "10.0.0.0/8",
        "State": "blackhole",
        "Type": "static",
    }


def test_check_mode_builds_attachment_route():
    desired = {"destination_cidr_block": "10.0.0.0/8", "transit_gateway_attachment_id": "tgw-attach-1"}
    assert plugin.check_mode_route(desired) == {
        "DestinationCidrBlock": "10.0.0.0/8",
        "State": "active",
        "TransitGatewayAttachments": [{"TransitGatewayAttachmentId": "tgw-attach-1"}],
        "Type": "static",
    }


@pytest.mark.parametrize("wait", [True, False])
def test_check_mode_blackhole_route_predicts_the_route_a_real_create_returns(wait):
    # Live probe: CreateTransitGatewayRoute and SearchTransitGatewayRoutes both return a blackhole route
    # without TransitGatewayAttachments.
    created = {"DestinationCidrBlock": "10.0.0.0/8", "State": "blackhole", "Type": "static"}
    table = {"State": "available", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    results = {}
    for check_mode in (False, True):
        client = Mock()
        client.create_transit_gateway_route.return_value = {"Route": created}
        module = FakeModule(
            present_params(
                purge_routes=False,
                routes=[{"blackhole": True, "destination_cidr_block": "10.0.0.0/8", "state": "present"}],
                wait=wait,
            ),
            check_mode=check_mode,
            client=client,
        )
        with (
            patch.object(plugin, "find_route_table", return_value=table),
            patch.object(plugin, "get_route", return_value=None),
            patch.object(plugin, "wait_for_route", return_value=dict(created)) as wait_for_route,
            patch.object(plugin, "require_client_methods"),
            pytest.raises(ModuleExit) as raised,
        ):
            plugin.ensure_present(client, module)

        results[check_mode] = raised.value.values
        assert client.create_transit_gateway_route.call_count == int(not check_mode)
        assert wait_for_route.call_count == int(wait and not check_mode)

    assert results[True] == results[False]
    assert results[True]["routes"] == [{"destination_cidr_block": "10.0.0.0/8", "state": "blackhole", "type": "static"}]


def test_get_route_selects_only_live_static_routes():
    propagated = {"DestinationCidrBlock": "10.0.0.0/8", "State": "active", "Type": "propagated"}
    deleted = {"DestinationCidrBlock": "10.0.0.0/8", "State": "deleted", "Type": "static"}
    deleting = dict(deleted, State="deleting")
    active = dict(deleted, State="active")
    with patch.object(plugin, "search_routes", return_value=[propagated, deleted, deleting, active]):
        assert plugin.get_route(Mock(), FakeModule({}), "tgw-rtb-1", "10.0.0.0/8") is active

    with patch.object(plugin, "search_routes", return_value=[propagated, deleted]):
        assert plugin.get_route(Mock(), FakeModule({}), "tgw-rtb-1", "10.0.0.0/8") is None


def test_get_route_skips_prefix_list_references():
    reference = {"DestinationCidrBlock": "10.0.0.0/8", "PrefixListId": "pl-1", "State": "active", "Type": "static"}
    with patch.object(plugin, "search_routes", return_value=[reference]):
        assert plugin.get_route(Mock(), FakeModule({}), "tgw-rtb-1", "10.0.0.0/8") is None


@pytest.mark.usefixtures("attachments_found")
def test_changed_static_route_is_replaced_in_place():
    client = Mock()
    replacement = {
        "DestinationCidrBlock": "10.0.0.0/8",
        "State": "active",
        "TransitGatewayAttachments": [{"TransitGatewayAttachmentId": "tgw-attach-new"}],
        "Type": "static",
    }
    client.replace_transit_gateway_route.return_value = {"Route": replacement}
    module = FakeModule(
        {
            "name": None,
            "purge_routes": False,
            "purge_tags": True,
            "routes": [
                {
                    "destination_cidr_block": "10.0.0.0/8",
                    "state": "present",
                    "transit_gateway_attachment_id": "tgw-attach-new",
                }
            ],
            "state": "present",
            "tags": None,
            "transit_gateway_id": None,
            "transit_gateway_route_table_id": "tgw-rtb-1",
            "wait": False,
        }
    )
    route_table = {
        "State": "available",
        "TransitGatewayRouteTableId": "tgw-rtb-1",
    }
    current_route = dict(
        replacement,
        TransitGatewayAttachments=[{"TransitGatewayAttachmentId": "tgw-attach-old"}],
    )
    with (
        patch.object(plugin, "find_route_table", return_value=route_table),
        patch.object(plugin, "get_route", return_value=current_route),
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["changed"]
    client.replace_transit_gateway_route.assert_called_once_with(
        DestinationCidrBlock="10.0.0.0/8",
        TransitGatewayAttachmentId="tgw-attach-new",
        TransitGatewayRouteTableId="tgw-rtb-1",
        aws_retry=True,
    )
    client.create_transit_gateway_route.assert_not_called()


def test_new_table_waits_before_routes_when_final_wait_is_disabled():
    client = Mock()
    client.create_transit_gateway_route_table.return_value = {
        "TransitGatewayRouteTable": {
            "State": "pending",
            "TransitGatewayRouteTableId": "tgw-rtb-1",
        }
    }
    route = {
        "DestinationCidrBlock": "10.0.0.0/8",
        "State": "blackhole",
        "TransitGatewayAttachments": [],
        "Type": "static",
    }
    module = FakeModule(
        {
            "name": None,
            "purge_routes": False,
            "purge_tags": True,
            "routes": [
                {
                    "blackhole": True,
                    "destination_cidr_block": "10.0.0.0/8",
                    "state": "present",
                }
            ],
            "state": "present",
            "tags": None,
            "transit_gateway_id": "tgw-1",
            "transit_gateway_route_table_id": None,
            "wait": False,
        }
    )
    available = {
        "State": "available",
        "TransitGatewayRouteTableId": "tgw-rtb-1",
    }
    with (
        patch.object(plugin, "find_route_table", return_value=None),
        patch.object(plugin, "wait_for_route_table", return_value=available) as wait,
        patch.object(plugin, "get_route", return_value=route),
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit),
    ):
        plugin.ensure_present(client, module)

    wait.assert_called_once_with(client, module, "tgw-rtb-1", {"available"}, changed=True, deadline=ANY)


@pytest.mark.parametrize(
    "wait, routes, state", [(True, None, "available"), (False, [], "available"), (False, None, "pending")]
)
def test_check_mode_create_predicts_the_table_a_real_create_returns(wait, routes, state):
    # CreateTransitGatewayRouteTable returns the table as pending, with the tags it was created with and both
    # default route table flags false (live probe).
    created = {
        "CreationTime": "2026-10-26T23:34:55+00:00",
        "DefaultAssociationRouteTable": False,
        "DefaultPropagationRouteTable": False,
        "State": "pending",
        "Tags": [{"Key": "Name", "Value": "main"}],
        "TransitGatewayId": "tgw-1",
        "TransitGatewayRouteTableId": "tgw-rtb-1",
    }
    results = {}
    for check_mode in (False, True):
        client = Mock()
        client.create_transit_gateway_route_table.return_value = {"TransitGatewayRouteTable": created}
        module = FakeModule(
            present_params(
                name="main",
                purge_routes=False,
                routes=routes,
                transit_gateway_id="tgw-1",
                transit_gateway_route_table_id=None,
                wait=wait,
            ),
            check_mode=check_mode,
            client=client,
        )
        with (
            patch.object(plugin, "find_route_table", return_value=None),
            patch.object(plugin, "wait_for_route_table", return_value=dict(created, State="available")),
            patch.object(plugin, "require_client_methods"),
            pytest.raises(ModuleExit) as raised,
        ):
            plugin.ensure_present(client, module)

        results[check_mode] = raised.value.values["transit_gateway_route_table"]
        client.create_tags.assert_not_called()

    real, check = results[False], results[True]
    assert real["state"] == check["state"] == state
    assert real["default_association_route_table"] is check["default_association_route_table"] is False
    assert real["default_propagation_route_table"] is check["default_propagation_route_table"] is False
    # A check-mode create has no creation time or route table ID yet.
    unknown = {"creation_time", "transit_gateway_route_table_id"}
    assert {key: value for key, value in check.items() if key not in unknown} == {
        key: value for key, value in real.items() if key not in unknown
    }
    assert check["transit_gateway_route_table_id"] == ""


def test_absent_waits_for_pending_table_when_final_wait_is_disabled():
    client = Mock(
        delete_transit_gateway_route_table=Mock(
            return_value={
                "TransitGatewayRouteTable": {
                    "State": "deleting",
                    "TransitGatewayRouteTableId": "tgw-rtb-1",
                }
            }
        )
    )
    module = FakeModule({"state": "absent", "wait": False})
    pending = {
        "State": "pending",
        "TransitGatewayRouteTableId": "tgw-rtb-1",
    }
    available = dict(pending, State="available")
    with (
        patch.object(plugin, "find_route_tables", return_value=[pending]),
        patch.object(plugin, "wait_for_route_table", return_value=available) as wait_for_route_table,
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit),
    ):
        plugin.ensure_absent(client, module)

    wait_for_route_table.assert_called_once_with(client, module, "tgw-rtb-1", {"available"}, deadline=ANY)
    client.delete_transit_gateway_route_table.assert_called_once_with(
        TransitGatewayRouteTableId="tgw-rtb-1", aws_retry=True
    )


def test_deleting_route_waits_before_recreation_when_final_wait_is_disabled():
    client = Mock()
    client.create_transit_gateway_route.return_value = {
        "Route": {
            "DestinationCidrBlock": "10.0.0.0/8",
            "State": "blackhole",
            "Type": "static",
        }
    }
    module = FakeModule(
        {
            "name": None,
            "purge_routes": False,
            "purge_tags": True,
            "routes": [
                {
                    "blackhole": True,
                    "destination_cidr_block": "10.0.0.0/8",
                    "state": "present",
                }
            ],
            "state": "present",
            "tags": None,
            "transit_gateway_id": None,
            "transit_gateway_route_table_id": "tgw-rtb-1",
            "wait": False,
        }
    )
    route_table = {
        "State": "available",
        "TransitGatewayRouteTableId": "tgw-rtb-1",
    }
    deleting = {
        "DestinationCidrBlock": "10.0.0.0/8",
        "State": "deleting",
        "Type": "static",
    }
    with (
        patch.object(plugin, "find_route_table", return_value=route_table),
        patch.object(plugin, "get_route", return_value=deleting),
        patch.object(plugin, "wait_for_route_absent", return_value=None) as wait,
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit),
    ):
        plugin.ensure_present(client, module)

    wait.assert_called_once_with(client, module, "tgw-rtb-1", "10.0.0.0/8", changed=False, deadline=ANY)
    client.create_transit_gateway_route.assert_called_once()


def test_routes_require_unique_destinations_and_a_target():
    base = {
        "name": None,
        "purge_routes": False,
        "state": "present",
        "transit_gateway_id": None,
        "transit_gateway_route_table_id": "tgw-rtb-1",
    }
    cases = [
        (
            dict(
                base,
                routes=[
                    {
                        "blackhole": True,
                        "destination_cidr_block": "not-a-cidr",
                        "state": "present",
                    }
                ],
            ),
            "routes[].destination_cidr_block must be a valid CIDR: not-a-cidr",
        ),
        (
            dict(
                base,
                routes=[
                    {
                        "blackhole": True,
                        "destination_cidr_block": "10.0.0.0/8",
                        "state": "present",
                    },
                    {
                        "blackhole": True,
                        "destination_cidr_block": "10.0.0.0/8",
                        "state": "present",
                    },
                ],
            ),
            "routes[].destination_cidr_block values must be unique",
        ),
        (
            dict(
                base,
                routes=[
                    {
                        "blackhole": False,
                        "destination_cidr_block": "10.0.0.0/8",
                        "state": "present",
                    }
                ],
            ),
            "routes[].transit_gateway_attachment_id is required when routes[].state=present and routes[].blackhole is not true",
        ),
        (
            dict(
                base,
                routes=[
                    {
                        "blackhole": True,
                        "destination_cidr_block": "10.0.0.0/8",
                        "state": "present",
                        "transit_gateway_attachment_id": "tgw-attach-1",
                    }
                ],
            ),
            "routes[].blackhole and routes[].transit_gateway_attachment_id are mutually exclusive",
        ),
    ]
    for params, message in cases:
        assert_module_rejects(plugin, params, message)


def test_false_blackhole_allows_attachment():
    module = FakeModule(
        {
            "name": None,
            "purge_routes": False,
            "routes": [
                {
                    "blackhole": False,
                    "destination_cidr_block": "10.0.0.0/8",
                    "state": "present",
                    "transit_gateway_attachment_id": "tgw-attach-1",
                }
            ],
            "state": "present",
            "tags": None,
            "transit_gateway_id": None,
            "transit_gateway_route_table_id": "tgw-rtb-1",
        }
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_positive_wait_bounds"),
        patch.object(plugin, "require_valid_tags"),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "ensure_present") as ensure_present,
    ):
        plugin.main()

    ensure_present.assert_called_once()


def test_route_search_delegates_to_query_list():
    client = Mock()
    routes = [{"DestinationCidrBlock": "10.0.0.0/8", "State": "active", "Type": "static"}]
    with patch.object(plugin, "query_list", return_value=routes) as query:
        result = plugin.search_routes(
            client,
            FakeModule({}),
            "tgw-rtb-1",
            {"type": ["static"]},
        )

    assert result == routes
    assert query.call_args.args[2:4] == ("search_transit_gateway_routes", "Routes")
    # MaxResults is sent, so its SDK support stays gated.
    assert query.call_args.kwargs == {
        "changed": False,
        "TransitGatewayRouteTableId": "tgw-rtb-1",
        "Filters": [{"Name": "type", "Values": ["static"]}],
        "MaxResults": 1000,
    }


@pytest.mark.usefixtures("attachments_found")
def test_purge_removes_only_undesired_static_routes():
    client = Mock()
    desired_route = {
        "DestinationCidrBlock": "10.0.0.0/8",
        "State": "active",
        "TransitGatewayAttachments": [{"TransitGatewayAttachmentId": "tgw-attach-1"}],
        "Type": "static",
    }
    stale_route = dict(desired_route, DestinationCidrBlock="192.0.2.0/24")
    module = FakeModule(
        {
            "name": None,
            "purge_routes": True,
            "purge_tags": True,
            "routes": [
                {
                    "destination_cidr_block": "10.0.0.0/8",
                    "state": "present",
                    "transit_gateway_attachment_id": "tgw-attach-1",
                }
            ],
            "state": "present",
            "tags": None,
            "transit_gateway_id": None,
            "transit_gateway_route_table_id": "tgw-rtb-1",
            "wait": False,
        }
    )
    route_table = {
        "State": "available",
        "TransitGatewayRouteTableId": "tgw-rtb-1",
    }
    with (
        patch.object(plugin, "find_route_table", return_value=route_table),
        patch.object(plugin, "get_route", return_value=desired_route),
        patch.object(plugin, "static_routes", return_value=[desired_route, stale_route]) as static_routes,
        patch.object(plugin, "ensure_route_absent", return_value=(True, None)) as remove,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["changed"]
    remove.assert_called_once_with(
        client, module, "tgw-rtb-1", "192.0.2.0/24", stale_route, changed=False, deadline=ANY
    )
    static_routes.assert_called_once()
    assert [route["destination_cidr_block"] for route in raised.value.values["routes"]] == ["10.0.0.0/8"]


def test_purge_skips_prefix_list_references():
    client = Mock()
    stale_route = {
        "DestinationCidrBlock": "192.0.2.0/24",
        "State": "active",
        "TransitGatewayAttachments": [{"TransitGatewayAttachmentId": "tgw-attach-1"}],
        "Type": "static",
    }
    reference = dict(stale_route, DestinationCidrBlock="198.51.100.0/24", PrefixListId="pl-1")
    module = FakeModule(
        {
            "name": None,
            "purge_routes": True,
            "purge_tags": True,
            "routes": [],
            "state": "present",
            "tags": None,
            "transit_gateway_id": None,
            "transit_gateway_route_table_id": "tgw-rtb-1",
            "wait": False,
        }
    )
    route_table = {
        "State": "available",
        "TransitGatewayRouteTableId": "tgw-rtb-1",
    }
    with (
        patch.object(plugin, "find_route_table", return_value=route_table),
        patch.object(plugin, "static_routes", return_value=[stale_route, reference]),
        patch.object(plugin, "ensure_route_absent", return_value=(True, None)) as remove,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["changed"]
    remove.assert_called_once_with(
        client, module, "tgw-rtb-1", "192.0.2.0/24", stale_route, changed=False, deadline=ANY
    )


def test_tgw_absence_waits_until_deleting_route_disappears():
    route = {"Type": "static", "State": "deleting", "DestinationCidrBlock": "10.0.0.0/24"}
    with patch.object(plugin, "get_route", side_effect=[route, None]) as get, patch.object(plugin.time, "sleep"):
        result = plugin.wait_for_route_absent(
            Mock(), FakeModule({"wait_timeout": 10, "wait_delay": 1}), "tgw-rtb-1", "10.0.0.0/24"
        )

    assert result is None
    assert get.call_count == 2


def run_present_transition(case, check_mode):
    desired = {
        "destination_cidr_block": "10.0.0.0/8",
        "state": "present",
        "transit_gateway_attachment_id": "tgw-attach-1",
    }
    module = FakeModule(
        {
            "state": "present",
            "transit_gateway_route_table_id": "tgw-rtb-1",
            "transit_gateway_id": None,
            "name": None,
            "tags": None,
            "purge_tags": True,
            "routes": [desired] if case in ("pending_route", "deleting_route") else [],
            "purge_routes": case == "purge_pending_table",
            "wait": case != "purge_pending_table",
        },
        check_mode=check_mode,
    )
    table = {"TransitGatewayRouteTableId": "tgw-rtb-1", "State": "pending" if "table" in case else "available"}
    route = {
        "Type": "static",
        "State": "deleting" if case == "deleting_route" else "pending",
        "DestinationCidrBlock": "10.0.0.0/8",
        "TransitGatewayAttachments": [{"TransitGatewayAttachmentId": "tgw-attach-1"}],
    }
    client = Mock()
    client.create_transit_gateway_route.return_value = {"Route": dict(route, State="pending")}
    if check_mode:
        waits = {
            "wait_for_route_table": {"side_effect": AssertionError("Unexpected table wait")},
            "wait_for_route": {"side_effect": AssertionError("Unexpected route wait")},
            "wait_for_route_absent": {"side_effect": AssertionError("Unexpected deletion wait")},
        }
    else:
        # The real waits end on the settled table and route.
        waits = {
            "wait_for_route_table": {"return_value": dict(table, State="available")},
            "wait_for_route": {"return_value": dict(route, State="active")},
            "wait_for_route_absent": {"return_value": None},
        }

    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "get_route", return_value=route),
        patch.object(plugin, "static_routes", return_value=[]),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "wait_for_route_table", **waits["wait_for_route_table"]),
        patch.object(plugin, "wait_for_route", **waits["wait_for_route"]),
        patch.object(plugin, "wait_for_route_absent", **waits["wait_for_route_absent"]),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    return result.value.values, client


@pytest.mark.parametrize("case", ["pending_table", "pending_route", "deleting_route", "purge_pending_table"])
@pytest.mark.usefixtures("attachments_found")
def test_present_check_mode_skips_transition_waits(case):
    check, check_client = run_present_transition(case, check_mode=True)
    real, _real_client = run_present_transition(case, check_mode=False)

    # Check mode predicts the settled table and routes that the real run's waits return.
    assert check == real
    assert check["changed"] is (case == "deleting_route")
    assert check["transit_gateway_route_table"]["state"] == "available"
    if case in ("pending_route", "deleting_route"):
        assert check["routes"][0]["state"] == "active"

    assert check_client.mock_calls == []


@pytest.mark.parametrize("purge_routes", [True, False])
@pytest.mark.usefixtures("attachments_found")
def test_check_mode_predicts_routes_on_pending_table_without_searching(purge_routes):
    module = FakeModule(
        present_params(
            purge_routes=purge_routes,
            routes=[
                {
                    "destination_cidr_block": "10.0.0.0/8",
                    "state": "present",
                    "transit_gateway_attachment_id": "tgw-attach-1",
                },
                {"blackhole": True, "destination_cidr_block": "10.1.0.0/16", "state": "present"},
                {"destination_cidr_block": "10.2.0.0/16", "state": "absent"},
            ],
            wait=True,
        ),
        check_mode=True,
    )
    table = {"State": "pending", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    client = Mock()
    client.search_transit_gateway_routes.side_effect = AssertionError("Unexpected route search")
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "wait_for_route_table", side_effect=AssertionError("Unexpected table wait")),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    assert result.value.values["changed"] is True
    assert [(route["destination_cidr_block"], route["state"]) for route in result.value.values["routes"]] == [
        ("10.0.0.0/8", "active"),
        ("10.1.0.0/16", "blackhole"),
    ]
    assert client.mock_calls == []


def test_check_mode_absent_routes_on_pending_table_report_no_change():
    module = FakeModule(
        present_params(routes=[{"destination_cidr_block": "10.2.0.0/16", "state": "absent"}]),
        check_mode=True,
    )
    table = {"State": "pending", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    client = Mock()
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    assert result.value.values["changed"] is False
    assert result.value.values["routes"] == []
    assert client.mock_calls == []


@pytest.mark.usefixtures("attachments_found")
def test_check_mode_searches_routes_on_available_table():
    module = FakeModule(
        present_params(
            purge_routes=False,
            routes=[
                {
                    "destination_cidr_block": "10.0.0.0/8",
                    "state": "present",
                    "transit_gateway_attachment_id": "tgw-attach-1",
                }
            ],
        ),
        check_mode=True,
    )
    table = {"State": "available", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    client = Mock()
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "get_route", return_value=None) as get_route,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    get_route.assert_called_once_with(client, module, "tgw-rtb-1", "10.0.0.0/8", changed=False)
    assert result.value.values["changed"] is True
    assert result.value.values["routes"][0]["destination_cidr_block"] == "10.0.0.0/8"
    assert client.mock_calls == []


def run_absent(found, wait, check_mode):
    # Live probe: DeleteTransitGatewayRouteTable returns the table as deleting without its tags, and
    # DescribeTransitGatewayRouteTables goes from deleting straight to InvalidRouteTableID.NotFound.
    client = Mock()
    client.delete_transit_gateway_route_table.return_value = {
        "TransitGatewayRouteTable": {
            "CreationTime": "2026-10-27T15:56:56+00:00",
            "DefaultAssociationRouteTable": False,
            "DefaultPropagationRouteTable": False,
            "State": "deleting",
            "TransitGatewayId": "tgw-1",
            "TransitGatewayRouteTableId": "tgw-rtb-1",
        }
    }
    module = FakeModule(
        present_params(
            routes=[{"destination_cidr_block": "10.0.0.0/8", "state": "present"}],
            state="absent",
            wait=wait,
        ),
        check_mode=check_mode,
        client=client,
    )
    with (
        patch.object(plugin, "find_route_tables", return_value=[found]),
        patch.object(plugin, "get_route_table_by_id", return_value=None) as describe,
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    return raised.value.values, client, describe


@pytest.mark.parametrize("state", ["available", "deleting"])
@pytest.mark.parametrize("wait", [True, False])
def test_check_mode_absent_predicts_the_result_a_real_delete_returns(wait, state):
    found = {
        "CreationTime": "2026-10-27T15:56:56+00:00",
        "DefaultAssociationRouteTable": False,
        "DefaultPropagationRouteTable": False,
        "State": state,
        "Tags": [{"Key": "Name", "Value": "main"}],
        "TransitGatewayId": "tgw-1",
        "TransitGatewayRouteTableId": "tgw-rtb-1",
    }

    real, real_client, real_describe = run_absent(found, wait, check_mode=False)
    check, check_client, check_describe = run_absent(found, wait, check_mode=True)

    assert check == real
    assert real["changed"] is check["changed"] is (state == "available")
    assert real_client.delete_transit_gateway_route_table.call_count == int(state == "available")
    assert real_describe.call_count == int(wait)
    assert check_client.mock_calls == []
    check_describe.assert_not_called()
    # A waited delete finds no table; otherwise the result is the table as EC2 returned it.
    assert ("transit_gateway_route_table_id" in real) is not wait
    # routes are ignored when state=absent.
    assert "routes" not in real


@pytest.mark.parametrize("wait", [True, False])
def test_absent_check_mode_skips_deleting_route_wait(wait):
    route = {"Type": "static", "State": "deleting", "DestinationCidrBlock": "10.0.0.0/8"}
    client = Mock()
    with patch.object(plugin, "wait_for_route_absent", side_effect=AssertionError("Unexpected route wait")):
        check = plugin.ensure_route_absent(
            client, FakeModule({"wait": wait}, check_mode=True), "tgw-rtb-1", "10.0.0.0/8", route
        )

    with patch.object(plugin, "wait_for_route_absent", return_value=None) as wait_for_route_absent:
        real = plugin.ensure_route_absent(Mock(), FakeModule({"wait": wait}), "tgw-rtb-1", "10.0.0.0/8", route)

    # A waited real run finds no route once EC2 stops returning it; check mode predicts the same.
    assert check == real == (False, None if wait else route)
    assert wait_for_route_absent.call_count == int(wait)
    assert client.mock_calls == []


def present_params(**overrides):
    return dict(
        {
            "name": None,
            "purge_routes": True,
            "purge_tags": True,
            "routes": None,
            "state": "present",
            "tags": None,
            "transit_gateway_id": None,
            "transit_gateway_route_table_id": "tgw-rtb-1",
            "wait": False,
        },
        **overrides,
    )


def test_purge_routes_is_ignored_without_routes():
    module = FakeModule(present_params())
    table = {"State": "available", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "static_routes", side_effect=AssertionError("Unexpected route search")),
        patch.object(plugin, "get_route", side_effect=AssertionError("Unexpected route search")),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(Mock(), module)

    assert result.value.values["changed"] is False
    assert "routes" not in result.value.values


def test_empty_routes_purge_every_static_route():
    module = FakeModule(present_params(routes=[]))
    table = {"State": "available", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    stale = {"DestinationCidrBlock": "192.0.2.0/24", "State": "active", "Type": "static"}
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "static_routes", return_value=[stale]),
        patch.object(plugin, "ensure_route_absent", return_value=(True, None)) as remove,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(Mock(), module)

    assert result.value.values["changed"] is True
    assert result.value.values["routes"] == []
    remove.assert_called_once_with(ANY, module, "tgw-rtb-1", "192.0.2.0/24", stale, changed=False, deadline=ANY)


def test_route_table_id_must_belong_to_transit_gateway():
    module = FakeModule(present_params(name="main", transit_gateway_id="tgw-1"))
    table = {"State": "available", "TransitGatewayId": "tgw-2", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    with (
        patch.object(plugin, "get_route_table_by_id", return_value=table),
        pytest.raises(ModuleFail) as result,
    ):
        plugin.find_route_table(Mock(), module)

    assert result.value.values["msg"] == (
        "EC2 transit gateway route table tgw-rtb-1 belongs to transit gateway tgw-2, not tgw-1"
    )


def test_route_table_id_matching_transit_gateway_is_returned():
    module = FakeModule(present_params(transit_gateway_id="tgw-1"))
    table = {"State": "available", "TransitGatewayId": "tgw-1", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    with patch.object(plugin, "get_route_table_by_id", return_value=table):
        assert plugin.find_route_table(Mock(), module) is table


def test_absent_route_example_disables_purge():
    examples = yaml.safe_load(plugin.EXAMPLES)
    task = next(task for task in examples if task["name"] == "Ensure a static route is absent")
    params = task["linuxhq.aws.ec2_transit_gateway_route_table"]

    assert params["purge_routes"] is False
    assert all(route["state"] == "absent" for route in params["routes"])


@pytest.mark.parametrize(
    ("purge_routes", "removed"),
    [
        (False, ["10.10.0.0/16"]),
        (True, ["10.10.0.0/16", "192.0.2.0/24"]),
    ],
)
def test_absent_only_routes_purge_other_static_routes_only_when_purging(purge_routes, removed):
    module = FakeModule(
        present_params(
            purge_routes=purge_routes,
            routes=[{"destination_cidr_block": "10.10.0.0/16", "state": "absent"}],
        )
    )
    table = {"State": "available", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    other = {"DestinationCidrBlock": "192.0.2.0/24", "State": "active", "Type": "static"}
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "get_route", return_value=None),
        patch.object(plugin, "static_routes", return_value=[other]),
        patch.object(plugin, "ensure_route_absent", return_value=(True, None)) as remove,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(Mock(), module)

    assert result.value.values["changed"] is True
    assert [call.args[3] for call in remove.call_args_list] == removed


def test_missing_route_is_created():
    client = Mock()
    client.create_transit_gateway_route.return_value = {
        "Route": {"DestinationCidrBlock": "10.0.0.0/8", "State": "blackhole", "Type": "static"}
    }
    module = FakeModule(
        present_params(
            purge_routes=False,
            routes=[{"blackhole": True, "destination_cidr_block": "10.0.0.0/8", "state": "present"}],
        )
    )
    table = {"State": "available", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "get_route", return_value=None),
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    assert result.value.values["changed"] is True
    client.create_transit_gateway_route.assert_called_once_with(
        DestinationCidrBlock="10.0.0.0/8",
        TransitGatewayRouteTableId="tgw-rtb-1",
        Blackhole=True,
        aws_retry=True,
    )
    client.replace_transit_gateway_route.assert_not_called()


def test_purge_passes_each_found_route_without_searching_again():
    client = Mock()
    client.delete_transit_gateway_route.return_value = {
        "Route": {"DestinationCidrBlock": "192.0.2.0/24", "State": "deleted", "Type": "static"}
    }
    module = FakeModule(present_params(routes=[]))
    table = {"State": "available", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    deleting = {"DestinationCidrBlock": "192.0.2.0/24", "State": "deleting", "Type": "static"}
    active = dict(deleting, State="active")
    deleted = {"DestinationCidrBlock": "198.51.100.0/24", "State": "deleted", "Type": "static"}
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "static_routes", return_value=[deleting, active, deleted]),
        patch.object(plugin, "get_route", side_effect=AssertionError("Unexpected route search")),
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    assert result.value.values["changed"] is True
    client.delete_transit_gateway_route.assert_called_once_with(
        DestinationCidrBlock="192.0.2.0/24",
        TransitGatewayRouteTableId="tgw-rtb-1",
        aws_retry=True,
    )


def test_integer_tag_keys_are_normalized_before_comparison():
    client = Mock()
    module = FakeModule(present_params(name="main", tags={1: 2}), client=client)
    table = {
        "State": "available",
        "Tags": [{"Key": "1", "Value": "2"}, {"Key": "Name", "Value": "main"}],
        "TransitGatewayRouteTableId": "tgw-rtb-1",
    }
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_positive_wait_bounds"),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "find_route_table", return_value=table),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.main()

    assert module.params["tags"] == {"1": "2"}
    assert result.value.values["changed"] is False
    client.create_tags.assert_not_called()
    client.delete_tags.assert_not_called()


def test_name_tag_must_match_name():
    module = FakeModule(present_params(name="main", tags={"Name": "other"}))
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_positive_wait_bounds"),
        patch.object(module, "client", side_effect=AssertionError("Unexpected client")),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values["msg"] == "tags.Name must match name"


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("key", [" ", "\t", "\N{IDEOGRAPHIC SPACE}"])
def test_blank_tag_keys_fail_before_any_aws_call(key, check_mode):
    # Live: EC2 rejects them (InvalidParameterValue), after any route table create of the same run.
    module = FakeModule(present_params(name="main", tags={key: "x"}), check_mode=check_mode)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_positive_wait_bounds"),
        patch.object(module, "client", side_effect=AssertionError("Unexpected client")),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values == {"msg": "tag keys must not be blank"}


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("name", [" ", "\t\n\r", "\N{NO-BREAK SPACE}", "\N{IDEOGRAPHIC SPACE}"])
@pytest.mark.parametrize(
    "identifiers",
    [{"transit_gateway_id": "tgw-1", "transit_gateway_route_table_id": None}, {}],
    ids=["by-name", "by-id"],
)
def test_present_rejects_a_name_ec2_stores_as_an_empty_tag(identifiers, name, check_mode):
    # Live: EC2 stores a tag value made only of spaces, tabs, and line breaks as "", and the tag:Name filter cannot
    # find a stored U+00A0 or U+3000 value, so this name could never be found again and every run would create another
    # route table.
    module = FakeModule(present_params(name=name, **identifiers), check_mode=check_mode)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_positive_wait_bounds"),
        patch.object(module, "client", side_effect=AssertionError("Unexpected client")),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values == {"msg": "name must not be empty"}


@pytest.mark.parametrize("name", [" ", "\N{NO-BREAK SPACE}"])
def test_absent_blank_names_reach_the_route_table_lookup(name):
    # Absent only looks the name up.
    client = Mock()
    module = FakeModule(present_params(name=name, state="absent"), client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_positive_wait_bounds"),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "ensure_absent") as ensure,
    ):
        plugin.main()

    ensure.assert_called_once_with(client, module)


@pytest.mark.parametrize("check_mode", [False, True])
def test_blank_tag_values_match_the_empty_value_ec2_stores(check_mode):
    # Live: EC2 stores a tag value made only of spaces, tabs, and line breaks as "", and padded values as sent.
    client = Mock()
    module = FakeModule(
        present_params(name="main", tags={"Blank": " ", "Pad": "x "}), check_mode=check_mode, client=client
    )
    table = {
        "State": "available",
        "Tags": [{"Key": "Blank", "Value": ""}, {"Key": "Name", "Value": "main"}, {"Key": "Pad", "Value": "x "}],
        "TransitGatewayRouteTableId": "tgw-rtb-1",
    }
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_positive_wait_bounds"),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "find_route_table", return_value=table),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.main()

    assert result.value.values["changed"] is False
    client.create_tags.assert_not_called()
    client.delete_tags.assert_not_called()


def test_route_table_wait_timeout_names_target_state():
    module = FakeModule({"wait_delay": 1, "wait_timeout": 1})
    with (
        patch.object(plugin, "get_route_table_by_id", return_value={"State": "deleting"}),
        patch.object(plugin.time, "monotonic", side_effect=[0, 0, 0, 2]),
        patch.object(plugin.time, "sleep"),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_route_table(Mock(), module, "tgw-rtb-1", {"deleted"}, absent_is_success=True)

    assert (
        raised.value.values["msg"]
        == "Timed out waiting for EC2 transit gateway route table tgw-rtb-1 to become deleted"
    )


def client_error(operation):
    return plugin.ClientError({"Error": {"Code": "InternalError", "Message": "failed"}}, operation)


@pytest.mark.parametrize(("tags", "changed"), [({"Env": "test"}, True), (None, False)])
def test_route_failure_reports_whether_tags_were_changed(tags, changed):
    client = Mock()
    client.create_transit_gateway_route.side_effect = client_error("CreateTransitGatewayRoute")
    module = FakeModule(
        present_params(
            purge_routes=False,
            routes=[{"blackhole": True, "destination_cidr_block": "10.0.0.0/8", "state": "present"}],
            tags=tags,
        )
    )
    table = {"State": "available", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "get_route", return_value=None),
        patch.object(plugin, "require_client_methods"),
        patch.object(tag_utils, "require_client_methods") as require_tag_methods,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["msg"] == "Unable to create EC2 transit gateway route 10.0.0.0/8"
    assert raised.value.values["changed"] is changed
    assert client.create_tags.called is changed
    # Tag writes are checked against the installed botocore before they are made.
    assert [call.args[3] for call in require_tag_methods.call_args_list] == (
        [{"create_tags": ("Resources", "Tags")}] if changed else []
    )


def test_wait_timeout_after_create_reports_changed():
    client = Mock()
    client.create_transit_gateway_route_table.return_value = {
        "TransitGatewayRouteTable": {"State": "pending", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    }
    module = FakeModule(
        dict(
            present_params(transit_gateway_id="tgw-1", transit_gateway_route_table_id=None, wait=True),
            wait_delay=1,
            wait_timeout=1,
        )
    )
    with (
        patch.object(plugin, "find_route_table", return_value=None),
        patch.object(
            plugin,
            "get_route_table_by_id",
            return_value={"State": "pending", "TransitGatewayRouteTableId": "tgw-rtb-1"},
        ),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin.time, "sleep"),
        patch.object(plugin.time, "monotonic", side_effect=[0, 0, 0, 2]),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["changed"] is True
    assert raised.value.values["msg"].startswith("Timed out waiting for EC2 transit gateway route table tgw-rtb-1")


@pytest.mark.parametrize("changed", [True, False])
def test_route_wait_timeout_reports_earlier_changes(changed):
    module = FakeModule({"wait_delay": 1, "wait_timeout": 1})
    desired = {"blackhole": True, "destination_cidr_block": "10.0.0.0/8"}
    with (
        patch.object(plugin, "get_route", return_value=None),
        patch.object(plugin.time, "sleep"),
        patch.object(plugin.time, "monotonic", side_effect=[0, 0, 0, 2]),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_route(Mock(), module, "tgw-rtb-1", desired, changed=changed)

    assert raised.value.values["changed"] is changed


@pytest.mark.parametrize(("state", "returned"), [("deleting", True), ("deleted", False)])
def test_route_delete_without_wait_returns_the_route_as_deleted(state, returned):
    client = Mock()
    deleted_route = {"DestinationCidrBlock": "10.0.0.0/8", "State": state, "Type": "static"}
    client.delete_transit_gateway_route.return_value = {"Route": deleted_route}
    with (
        patch.object(plugin, "wait_for_route_absent") as wait,
        patch.object(plugin, "require_client_methods"),
    ):
        changed, route = plugin.ensure_route_absent(
            client,
            FakeModule({"wait": False}),
            "tgw-rtb-1",
            "10.0.0.0/8",
            {"DestinationCidrBlock": "10.0.0.0/8", "State": "active", "Type": "static"},
        )

    assert changed
    # The route from before the delete is never returned as the final state.
    assert route == (deleted_route if returned else None)
    wait.assert_not_called()


@pytest.mark.parametrize(
    "route_tables",
    [
        [{"State": "deleting", "TransitGatewayRouteTableId": "tgw-rtb-1"}],
        [{"State": "deleted", "TransitGatewayRouteTableId": "tgw-rtb-1"}],
        [{"State": "pending", "TransitGatewayRouteTableId": "tgw-rtb-1"}, None],
    ],
)
@pytest.mark.parametrize("changed", [True, False])
def test_route_table_wait_stops_when_available_is_unreachable(route_tables, changed):
    module = FakeModule({"wait_delay": 1, "wait_timeout": 600})
    with (
        patch.object(plugin, "get_route_table_by_id", side_effect=route_tables),
        patch.object(plugin.time, "sleep") as sleep,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_route_table(Mock(), module, "tgw-rtb-1", {"available"}, changed=changed)

    assert (
        raised.value.values["msg"] == "Unable to wait for EC2 transit gateway route table tgw-rtb-1 to become available"
    )
    assert raised.value.values["changed"] is changed
    assert sleep.call_count == len(route_tables) - 1


def test_route_table_wait_retries_a_route_table_not_yet_visible():
    available = {"State": "available", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    module = FakeModule({"wait_delay": 1, "wait_timeout": 600})
    with (
        patch.object(plugin, "get_route_table_by_id", side_effect=[None, available]),
        patch.object(plugin.time, "sleep") as sleep,
    ):
        assert plugin.wait_for_route_table(Mock(), module, "tgw-rtb-1", {"available"}) == available

    sleep.assert_called_once_with(1)


@pytest.mark.parametrize(
    "routes",
    [
        [{"DestinationCidrBlock": "10.0.0.0/8", "State": "deleting", "Type": "static"}],
        [{"DestinationCidrBlock": "10.0.0.0/8", "State": "pending", "Type": "static"}, None],
    ],
)
@pytest.mark.parametrize("blackhole", [True, False])
def test_route_wait_stops_when_the_route_is_removed(routes, blackhole):
    module = FakeModule({"wait_delay": 1, "wait_timeout": 600})
    desired = {"blackhole": blackhole, "destination_cidr_block": "10.0.0.0/8", "transit_gateway_attachment_id": None}
    with (
        patch.object(plugin, "get_route", side_effect=routes),
        patch.object(plugin.time, "sleep") as sleep,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_route(Mock(), module, "tgw-rtb-1", desired, changed=True)

    target = "blackhole" if blackhole else "active"
    assert raised.value.values["msg"] == f"Unable to wait for EC2 transit gateway route 10.0.0.0/8 to become {target}"
    assert raised.value.values["changed"] is True
    assert sleep.call_count == len(routes) - 1


def test_route_wait_retries_a_route_not_yet_visible():
    route = {"DestinationCidrBlock": "10.0.0.0/8", "State": "blackhole", "Type": "static"}
    module = FakeModule({"wait_delay": 1, "wait_timeout": 600})
    desired = {"blackhole": True, "destination_cidr_block": "10.0.0.0/8"}
    with (
        patch.object(plugin, "get_route", side_effect=[None, route]),
        patch.object(plugin.time, "sleep") as sleep,
    ):
        assert plugin.wait_for_route(Mock(), module, "tgw-rtb-1", desired) == route

    sleep.assert_called_once_with(1)


def test_absent_route_table_wait_still_treats_absence_as_success():
    module = FakeModule({"wait_delay": 1, "wait_timeout": 600})
    with (
        patch.object(
            plugin,
            "get_route_table_by_id",
            side_effect=[{"State": "deleting", "TransitGatewayRouteTableId": "tgw-rtb-1"}, None],
        ),
        patch.object(plugin.time, "sleep"),
    ):
        assert plugin.wait_for_route_table(Mock(), module, "tgw-rtb-1", {"deleted"}, absent_is_success=True) is None


def listed_by_state(route_tables):
    """Fake query_list that applies the state filter, as DescribeTransitGatewayRouteTables does."""

    def query(*args, **kwargs):
        states = next(item["Values"] for item in kwargs["Filters"] if item["Name"] == "state")
        return [route_table for route_table in route_tables if route_table["State"] in states]

    return query


def named_table(table_id, state):
    return {"State": state, "Tags": [{"Key": "Name", "Value": "main"}], "TransitGatewayRouteTableId": table_id}


@pytest.mark.parametrize(
    "listed, found, present",
    [
        ([named_table("tgw-rtb-old", "deleting")], ["tgw-rtb-old"], None),
        # A replacement with the same name is the match, not the table that is still deleting.
        (
            [named_table("tgw-rtb-old", "deleting"), named_table("tgw-rtb-new", "available")],
            ["tgw-rtb-new"],
            "tgw-rtb-new",
        ),
        (
            [named_table("tgw-rtb-old", "deleting"), named_table("tgw-rtb-older", "deleting")],
            ["tgw-rtb-old", "tgw-rtb-older"],
            None,
        ),
    ],
)
def test_absent_name_lookup_also_finds_deleting_route_tables(listed, found, present):
    module = FakeModule({"transit_gateway_route_table_id": None, "transit_gateway_id": "tgw-1", "name": "main"})
    with patch.object(plugin, "query_list", side_effect=listed_by_state(listed)):
        tables = plugin.find_route_tables(Mock(), module, include_deleting=True)
        # state=present never matches a deleting route table by name.
        assert plugin.route_table_id(plugin.find_route_table(Mock(), module)) == present

    assert [plugin.route_table_id(table) for table in tables] == found


@pytest.mark.parametrize("wait", [True, False])
@pytest.mark.parametrize("table_ids", [["tgw-rtb-old"], ["tgw-rtb-old", "tgw-rtb-older"]])
def test_absent_by_name_waits_by_id_for_deleting_route_tables(table_ids, wait):
    # Live, EC2 kept listing a deleted route table by tag:Name as deleting after describing it by ID
    # returned InvalidRouteTableID.NotFound, so each wait describes the table by ID, and without a wait
    # such a listing is not returned.
    module = FakeModule(
        {
            "name": "main",
            "state": "absent",
            "transit_gateway_id": "tgw-1",
            "transit_gateway_route_table_id": None,
            "wait": wait,
            "wait_delay": 1,
        }
    )
    client = Mock()
    described = []

    def describe(client, module, table_id, changed=False):
        described.append(table_id)
        # Each table is still deleting on its first describe, then gone.
        return named_table(table_id, "deleting") if described.count(table_id) == 1 else None

    listed = [named_table(table_id, "deleting") for table_id in table_ids]
    with (
        patch.object(plugin, "query_list", side_effect=listed_by_state(listed)),
        patch.object(plugin, "get_route_table_by_id", side_effect=describe),
        patch.object(plugin.time, "sleep"),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values == {"changed": False, "state": "absent"}
    assert described == ([table_id for table_id in table_ids for describe in ("deleting", "gone")] if wait else [])
    client.delete_transit_gateway_route_table.assert_not_called()


def test_untagged_route_table_result_omits_tags_as_documented():
    returned = yaml.safe_load(plugin.RETURN)["transit_gateway_route_table"]["contains"]["tags"]["returned"]
    assert returned != "always"

    with pytest.raises(ModuleExit) as raised:
        plugin.exit_module(
            FakeModule({"state": "present"}), False, {"State": "available", "TransitGatewayRouteTableId": "tgw-rtb-1"}
        )

    assert "tags" not in raised.value.values["transit_gateway_route_table"]


@pytest.mark.parametrize("name, escaped", [("web-*", r"web-\*"), ("web-?", r"web-\?")])
def test_name_lookup_treats_wildcard_characters_literally(name, escaped):
    def table(table_id, table_name):
        return {
            "TransitGatewayRouteTableId": table_id,
            "State": "available",
            "Tags": [{"Key": "Name", "Value": table_name}],
        }

    wildcard_matches = [table("tgw-rtb-a", "web-a"), table("tgw-rtb-b", "web-b")]
    exact = table("tgw-rtb-exact", name)
    module = FakeModule({"transit_gateway_route_table_id": None, "transit_gateway_id": None, "name": name})
    with patch.object(plugin, "query_list", return_value=wildcard_matches + [exact]) as query:
        assert plugin.find_route_table(Mock(), module) == exact

    assert {"Name": "tag:Name", "Values": [escaped]} in query.call_args.kwargs["Filters"]

    with patch.object(plugin, "query_list", return_value=wildcard_matches):
        assert plugin.find_route_table(Mock(), module) is None


def test_long_escaped_name_is_looked_up_by_prefix_and_matched_exactly():
    # Live, EC2 rejects a filter value over 255 characters, and escaping the * makes this name 256.
    name = "a" * 254 + "*"

    def table(table_id, table_name):
        return {
            "TransitGatewayRouteTableId": table_id,
            "State": "available",
            "Tags": [{"Key": "Name", "Value": table_name}],
        }

    exact = table("tgw-rtb-exact", name)
    module = FakeModule({"transit_gateway_route_table_id": None, "transit_gateway_id": None, "name": name})
    with patch.object(plugin, "query_list", return_value=[table("tgw-rtb-a", "a" * 255), exact]) as query:
        assert plugin.find_route_table(Mock(), module) == exact

    assert {"Name": "tag:Name", "Values": ["a" * 254 + "*"]} in query.call_args.kwargs["Filters"]


@pytest.mark.parametrize("check_mode", [False, True])
def test_resulting_tag_limit_counts_the_name_tag_before_any_write(check_mode):
    client = Mock()
    existing_tags = [{"Key": "aws:reserved", "Value": ""}]
    existing_tags += [{"Key": f"old{index}", "Value": ""} for index in range(49)]
    table = {"State": "available", "Tags": existing_tags, "TransitGatewayRouteTableId": "tgw-rtb-1"}
    module = FakeModule(
        present_params(
            name="main",
            purge_routes=False,
            purge_tags=False,
            routes=[{"blackhole": True, "destination_cidr_block": "10.0.0.0/8", "state": "present"}],
            tags={"Env": "test"},
        ),
        check_mode=check_mode,
    )
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "get_route", return_value=None),
        patch.object(plugin, "require_client_methods"),
        patch.object(tag_utils, "require_client_methods"),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["msg"] == (
        "The resulting EC2 transit gateway route table tags must contain at most 50 entries"
    )
    assert raised.value.values.get("changed", False) is False
    client.create_tags.assert_not_called()
    client.delete_tags.assert_not_called()
    client.create_transit_gateway_route.assert_not_called()


@pytest.mark.usefixtures("attachments_found")
def test_route_waits_share_one_wait_timeout_budget():
    # The first route settles after 8 of 10 seconds, so the second route has only 2 seconds left.
    clock = {"now": 0}

    def sleep(seconds):
        clock["now"] += seconds

    def get_route(client, module, transit_gateway_route_table_id, destination_cidr_block, changed=False):
        settled = destination_cidr_block == "10.0.0.0/24" and clock["now"] >= 8
        return {
            "DestinationCidrBlock": destination_cidr_block,
            "State": "active" if settled else "pending",
            "TransitGatewayAttachments": [{"TransitGatewayAttachmentId": "tgw-attach-1"}],
            "Type": "static",
        }

    routes = [
        {"destination_cidr_block": cidr, "state": "present", "transit_gateway_attachment_id": "tgw-attach-1"}
        for cidr in ("10.0.0.0/24", "10.0.1.0/24")
    ]
    module = FakeModule(
        dict(present_params(purge_routes=False, routes=routes, wait=True), wait_delay=1, wait_timeout=10)
    )
    table = {"State": "available", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "get_route", side_effect=get_route),
        patch.object(plugin.time, "monotonic", side_effect=lambda: clock["now"]),
        patch.object(plugin.time, "sleep", side_effect=sleep),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(Mock(), module)

    assert raised.value.values["msg"] == "Timed out waiting for EC2 transit gateway route 10.0.1.0/24 to become active"
    assert raised.value.values["changed"] is False
    assert clock["now"] == 10


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("key", ["aws:owner", "AWS:owner"])
def test_reserved_tag_keys_fail_before_any_write(key, check_mode):
    # Live: EC2 rejects them in any letter case, after the DeleteTags of the same reconcile.
    client = Mock()
    table = {
        "State": "available",
        "Tags": [{"Key": "old", "Value": ""}],
        "TransitGatewayRouteTableId": "tgw-rtb-1",
    }
    module = FakeModule(present_params(name="main", purge_tags=True, tags={key: "x"}), check_mode=check_mode)
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "require_client_methods"),
        patch.object(tag_utils, "require_client_methods"),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["msg"] == "tag keys beginning with aws: are reserved and cannot be set"
    assert raised.value.values.get("changed", False) is False
    client.create_tags.assert_not_called()
    client.delete_tags.assert_not_called()


def attachment_route(cidr, attachment_id):
    return {"destination_cidr_block": cidr, "state": "present", "transit_gateway_attachment_id": attachment_id}


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize(
    "overrides, found",
    [
        # A missing table would be created and tagged before the first route write.
        ({"name": "main", "transit_gateway_id": "tgw-1", "transit_gateway_route_table_id": None}, None),
        # A tag change on an existing table would be written before the first route write.
        (
            {"tags": {"Env": "test"}, "purge_tags": False},
            {"State": "available", "TransitGatewayId": "tgw-1", "TransitGatewayRouteTableId": "tgw-rtb-1"},
        ),
    ],
)
@pytest.mark.parametrize(
    "attachments, message, attachment_ids",
    [
        # Live: EC2 rejects a missing (InvalidTransitGatewayAttachmentID.NotFound) or malformed
        # (InvalidTransitGatewayAttachmentID.Malformed) ID only on the route write; the filter matches neither.
        (
            [{"TransitGatewayAttachmentId": "tgw-attach-1", "TransitGatewayId": "tgw-1"}],
            "EC2 transit gateway attachments do not exist: tgw-attach-bad, tgw-attach-missing",
            ["tgw-attach-bad", "tgw-attach-missing"],
        ),
        (
            [
                {"State": "available", "TransitGatewayAttachmentId": "tgw-attach-1", "TransitGatewayId": "tgw-1"},
                {"State": "available", "TransitGatewayAttachmentId": "tgw-attach-bad", "TransitGatewayId": "tgw-2"},
                {"State": "modifying", "TransitGatewayAttachmentId": "tgw-attach-missing", "TransitGatewayId": "tgw-1"},
            ],
            "EC2 transit gateway attachments do not belong to transit gateway tgw-1: tgw-attach-bad",
            ["tgw-attach-bad"],
        ),
        # Live: EC2 keeps listing deleting and deleted attachments but rejects routes to them (IncorrectState).
        (
            [
                {"State": "available", "TransitGatewayAttachmentId": "tgw-attach-1", "TransitGatewayId": "tgw-1"},
                {"State": "deleted", "TransitGatewayAttachmentId": "tgw-attach-bad", "TransitGatewayId": "tgw-1"},
                {"State": "deleting", "TransitGatewayAttachmentId": "tgw-attach-missing", "TransitGatewayId": "tgw-1"},
            ],
            (
                "EC2 transit gateway attachments are not available or modifying: "
                "tgw-attach-bad (deleted), tgw-attach-missing (deleting)"
            ),
            ["tgw-attach-bad", "tgw-attach-missing"],
        ),
        # Live: EC2 also rejects routes to pending, pendingAcceptance, and rejected attachments (IncorrectState).
        (
            [
                {"State": "modifying", "TransitGatewayAttachmentId": "tgw-attach-1", "TransitGatewayId": "tgw-1"},
                {"State": "pending", "TransitGatewayAttachmentId": "tgw-attach-bad", "TransitGatewayId": "tgw-1"},
                {
                    "State": "pendingAcceptance",
                    "TransitGatewayAttachmentId": "tgw-attach-missing",
                    "TransitGatewayId": "tgw-1",
                },
            ],
            (
                "EC2 transit gateway attachments are not available or modifying: "
                "tgw-attach-bad (pending), tgw-attach-missing (pendingAcceptance)"
            ),
            ["tgw-attach-bad", "tgw-attach-missing"],
        ),
        (
            [
                {"State": "available", "TransitGatewayAttachmentId": "tgw-attach-1", "TransitGatewayId": "tgw-1"},
                {"State": "rejected", "TransitGatewayAttachmentId": "tgw-attach-bad", "TransitGatewayId": "tgw-1"},
                {"State": "failed", "TransitGatewayAttachmentId": "tgw-attach-missing", "TransitGatewayId": "tgw-1"},
            ],
            (
                "EC2 transit gateway attachments are not available or modifying: "
                "tgw-attach-bad (rejected), tgw-attach-missing (failed)"
            ),
            ["tgw-attach-bad", "tgw-attach-missing"],
        ),
    ],
)
def test_unusable_route_attachments_fail_before_any_write(
    overrides, found, attachments, message, attachment_ids, check_mode
):
    client = Mock()
    routes = [
        attachment_route("10.0.0.0/16", "tgw-attach-1"),
        attachment_route("10.1.0.0/16", "tgw-attach-missing"),
        attachment_route("10.2.0.0/16", "tgw-attach-bad"),
        # An absent route's attachment is never written, so it is not checked.
        dict(attachment_route("10.3.0.0/16", "tgw-attach-gone"), state="absent"),
    ]
    module = FakeModule(present_params(purge_routes=False, routes=routes, **overrides), check_mode=check_mode)
    with (
        patch.object(plugin, "find_route_table", return_value=found),
        patch.object(plugin, "query_list", return_value=attachments) as query,
        patch.object(plugin, "get_route", side_effect=AssertionError("Unexpected route search")),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["msg"] == message
    assert raised.value.values["transit_gateway_attachment_ids"] == attachment_ids
    assert raised.value.values.get("changed", False) is False
    query.assert_called_once_with(
        module,
        client,
        "describe_transit_gateway_attachments",
        "TransitGatewayAttachments",
        "Unable to describe EC2 transit gateway attachments",
        Filters=[
            {
                "Name": "transit-gateway-attachment-id",
                "Values": ["tgw-attach-1", "tgw-attach-bad", "tgw-attach-missing"],
            }
        ],
    )
    assert client.mock_calls == []


def test_route_attachments_of_the_table_transit_gateway_are_written():
    client = Mock()
    client.create_transit_gateway_route.return_value = {
        "Route": {
            "DestinationCidrBlock": "10.0.0.0/16",
            "State": "active",
            "TransitGatewayAttachments": [{"TransitGatewayAttachmentId": "tgw-attach-1"}],
            "Type": "static",
        }
    }
    module = FakeModule(present_params(purge_routes=False, routes=[attachment_route("10.0.0.0/16", "tgw-attach-1")]))
    # The table's transit gateway is used, since transit_gateway_id may be omitted with a route table ID.
    table = {"State": "available", "TransitGatewayId": "tgw-1", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    attachment = {"State": "available", "TransitGatewayAttachmentId": "tgw-attach-1", "TransitGatewayId": "tgw-1"}
    with (
        patch.object(plugin, "find_route_table", return_value=table),
        patch.object(plugin, "query_list", return_value=[attachment]),
        patch.object(plugin, "get_route", return_value=None),
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    assert result.value.values["changed"] is True
    client.create_transit_gateway_route.assert_called_once_with(
        DestinationCidrBlock="10.0.0.0/16",
        TransitGatewayRouteTableId="tgw-rtb-1",
        TransitGatewayAttachmentId="tgw-attach-1",
        aws_retry=True,
    )


def test_route_attachment_lookup_is_batched_by_filter_value_limit():
    attachment_ids = sorted(f"tgw-attach-{index:03d}" for index in range(201))

    def query(*args, **kwargs):
        return [
            {"State": "available", "TransitGatewayAttachmentId": value, "TransitGatewayId": "tgw-1"}
            for value in kwargs["Filters"][0]["Values"]
        ]

    with patch.object(plugin, "query_list", side_effect=query) as queried:
        plugin.require_route_attachments(Mock(), FakeModule({}), "tgw-1", attachment_ids)

    # Live: DescribeTransitGatewayAttachments returns FilterLimitExceeded for 101 filter values.
    assert [len(call.kwargs["Filters"][0]["Values"]) for call in queried.call_args_list] == [100, 100, 1]


@pytest.mark.parametrize(
    "routes, checked",
    [
        (None, False),
        ([{"blackhole": True, "destination_cidr_block": "10.0.0.0/8", "state": "present"}], False),
        ([dict(attachment_route("10.0.0.0/8", "tgw-attach-1"), state="absent")], False),
        ([attachment_route("10.0.0.0/8", "tgw-attach-1")], True),
    ],
)
def test_attachment_lookup_support_is_checked_only_when_routes_name_attachments(routes, checked):
    client = Mock()
    module = FakeModule(present_params(purge_routes=False, routes=routes), client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require_methods,
        patch.object(plugin, "ensure_present"),
    ):
        plugin.main()

    methods = require_methods.call_args.args[3]
    assert ("describe_transit_gateway_attachments" in methods) is checked
    if checked:
        assert methods["describe_transit_gateway_attachments"] == ("Filters", "NextToken")


def test_name_with_backslash_is_found_by_its_escaped_filter_and_not_recreated():
    # Live, EC2 filters treat \ as an escape: tag:Name=edge\? matches only edge?, and the route table
    # tagged edge\? is found only by the escaped value edge\\\?.
    name = r"edge\?"
    table = {
        "State": "available",
        "Tags": [{"Key": "Name", "Value": name}],
        "TransitGatewayId": "tgw-1",
        "TransitGatewayRouteTableId": "tgw-rtb-1",
    }

    def describe(module, client, method, key, msg, Filters):
        return [table] if {"Name": "tag:Name", "Values": [r"edge\\\?"]} in Filters else []

    client = Mock()
    module = FakeModule(
        present_params(name=name, transit_gateway_id="tgw-1", transit_gateway_route_table_id=None), client=client
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "query_list", side_effect=describe),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.main()

    assert result.value.values["changed"] is False
    assert result.value.values["transit_gateway_route_table"]["transit_gateway_route_table_id"] == "tgw-rtb-1"
    client.create_transit_gateway_route_table.assert_not_called()


def test_name_lookup_fails_on_several_matching_route_tables():
    module = FakeModule({"transit_gateway_route_table_id": None, "transit_gateway_id": "tgw-1", "name": "main"})
    listed = [named_table("tgw-rtb-1", "available"), named_table("tgw-rtb-2", "pending")]
    with (
        patch.object(plugin, "query_list", side_effect=listed_by_state(listed)),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.find_route_tables(Mock(), module)

    assert raised.value.values == {
        "msg": "More than one matching EC2 transit gateway route table was found",
        "transit_gateway_route_table_ids": ["tgw-rtb-1", "tgw-rtb-2"],
    }


def test_route_table_missing_by_id_is_none():
    error = plugin.ClientError(
        {"Error": {"Code": "InvalidRouteTableID.NotFound", "Message": "gone"}}, "DescribeTransitGatewayRouteTables"
    )
    with patch.object(plugin, "paginated_query_with_retries", side_effect=error):
        assert plugin.get_route_table_by_id(Mock(), FakeModule({}), "tgw-rtb-1") is None


@pytest.mark.parametrize("state", ["deleting", "deleted"])
@pytest.mark.parametrize("check_mode", [True, False])
def test_present_fails_on_a_deleted_route_table_by_id(state, check_mode):
    client = Mock()
    module = FakeModule(present_params(), check_mode=check_mode)
    with (
        patch.object(
            plugin, "find_route_table", return_value={"State": state, "TransitGatewayRouteTableId": "tgw-rtb-1"}
        ),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["msg"] == f"EC2 transit gateway route table tgw-rtb-1 is {state}"
    assert raised.value.values["transit_gateway_route_table_id"] == "tgw-rtb-1"
    assert raised.value.values.get("changed", False) is False
    assert client.mock_calls == []


@pytest.mark.parametrize("check_mode", [True, False])
def test_absent_leaves_a_deleted_route_table_by_id_unchanged(check_mode):
    client = Mock()
    module = FakeModule(present_params(state="absent", wait=True), check_mode=check_mode)
    deleted = {"State": "deleted", "TransitGatewayRouteTableId": "tgw-rtb-1"}
    with (
        patch.object(plugin, "find_route_tables", return_value=[deleted]),
        patch.object(plugin, "wait_for_route_table") as wait,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is False
    assert raised.value.values["transit_gateway_route_table_id"] == "tgw-rtb-1"
    wait.assert_not_called()
    assert client.mock_calls == []
