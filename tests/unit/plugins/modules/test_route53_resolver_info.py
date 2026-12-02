from unittest.mock import Mock, patch

import pytest
from botocore.exceptions import ClientError

from ansible_collections.linuxhq.aws.plugins.modules import route53_resolver_info as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
)


def test_module_contract():
    options = assert_module_contract(plugin)
    assert options["argument_spec"]["filters"]["type"] == "dict"


def test_documented_returns_cover_the_sdk_shapes():
    contains = documented_returns(plugin)["resolver_endpoints"]["contains"]
    assert_documents_shape(contains, "route53resolver", "ResolverEndpoint")
    assert_documents_shape(contains["ip_addresses"]["contains"], "route53resolver", "IpAddressResponse")


@pytest.mark.parametrize(
    "filters, request_kwargs",
    [
        (None, {}),
        ({"name": ["main"]}, {"Filters": [{"Name": "name", "Values": ["main"]}]}),
    ],
)
def test_empty_endpoint_list_skips_detail_calls(filters, request_kwargs):
    client = Mock()
    module = FakeModule({"filters": filters}, client=client)
    details = Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require_methods,
        patch.object(plugin, "query_list", return_value=[]) as query,
        patch.object(plugin, "paginated_query_with_retries", details),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    query.assert_called_once_with(
        module,
        client,
        "list_resolver_endpoints",
        "ResolverEndpoints",
        "Unable to list AWS Route53 Resolver endpoints",
        **request_kwargs,
    )
    details.assert_not_called()
    # Filters is checked only when it is sent.
    require_methods.assert_called_once_with(
        module, client, "Route53 Resolver", {"list_resolver_endpoints": ("NextToken", *request_kwargs)}
    )
    assert raised.value.values["resolver_endpoints"] == []


def test_endpoints_are_enriched_with_ip_addresses_and_tags():
    module = FakeModule({"filters": None}, client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(
            plugin,
            "query_list",
            return_value=[{"Arn": "arn:endpoint", "Id": "rslvr-1"}],
        ),
        patch.object(
            plugin,
            "paginated_query_with_retries",
            side_effect=[
                {"IpAddresses": [{"Ip": "192.0.2.1", "SubnetId": "subnet-1"}]},
                {"Tags": [{"Key": "Name", "Value": "main"}]},
            ],
        ),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    endpoint = raised.value.values["resolver_endpoints"][0]
    assert endpoint["ip_addresses"][0]["ip"] == "192.0.2.1"
    assert endpoint["tags"] == {"Name": "main"}


def test_unnamed_endpoint_result_omits_name_as_documented():
    returned = documented_returns(plugin)["resolver_endpoints"]["contains"]["name"]["returned"]
    assert returned != "always"

    module = FakeModule({"filters": None}, client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(
            plugin,
            "query_list",
            return_value=[{"Arn": "arn:endpoint", "Id": "rslvr-in-1", "Status": "OPERATIONAL"}],
        ),
        patch.object(
            plugin,
            "paginated_query_with_retries",
            side_effect=[{"IpAddresses": [{"SubnetId": "subnet-1"}]}, {"Tags": []}],
        ),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    endpoint = raised.value.values["resolver_endpoints"][0]
    assert endpoint["id"] == "rslvr-in-1"
    assert "name" not in endpoint


@pytest.mark.parametrize("missing_call", [0, 1])
def test_endpoint_deleted_during_listing_is_dropped(missing_call):
    module = FakeModule({"filters": None}, client=Mock())
    missing = ClientError({"Error": {"Code": "ResourceNotFoundException", "Message": "gone"}}, "ListResolverEndpoint")
    # The first endpoint disappears before its IP addresses (0) or its tags (1) are listed.
    first = [{"IpAddresses": []}, {"Tags": []}]
    first[missing_call] = missing
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(
            plugin,
            "query_list",
            return_value=[{"Arn": "arn:endpoint-1", "Id": "rslvr-1"}, {"Arn": "arn:endpoint-2", "Id": "rslvr-2"}],
        ),
        patch.object(
            plugin,
            "paginated_query_with_retries",
            side_effect=first[: missing_call + 1] + [{"IpAddresses": []}, {"Tags": []}],
        ),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert [endpoint["id"] for endpoint in raised.value.values["resolver_endpoints"]] == ["rslvr-2"]
