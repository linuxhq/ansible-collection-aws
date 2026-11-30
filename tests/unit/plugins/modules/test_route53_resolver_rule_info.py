from unittest.mock import Mock, patch

import pytest
from botocore.exceptions import ClientError

from ansible_collections.linuxhq.aws.plugins.modules import route53_resolver_rule_info as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
)


def test_module_contract():
    options = assert_module_contract(plugin)
    assert options["argument_spec"]["filters"]["type"] == "dict"


def test_documented_returns_cover_the_sdk_shapes():
    contains = documented_returns(plugin)["resolver_rules"]["contains"]
    assert_documents_shape(contains, "route53resolver", "ResolverRule")
    assert_documents_shape(contains["target_ips"]["contains"], "route53resolver", "TargetAddress")
    assert_documents_shape(contains["associations"]["contains"], "route53resolver", "ResolverRuleAssociation")


@pytest.mark.parametrize(
    "filters, request_kwargs",
    [
        (None, {}),
        ({"name": ["missing"]}, {"Filters": [{"Name": "name", "Values": ["missing"]}]}),
    ],
)
def test_empty_rules_skip_association_query(filters, request_kwargs):
    client = Mock()
    module = FakeModule({"filters": filters}, client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "query_list", return_value=[]) as query,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    # With no rules, only the listing call is made and checked; filters are sent as Filters.
    query.assert_called_once_with(
        module,
        client,
        "list_resolver_rules",
        "ResolverRules",
        "Unable to list AWS Route53 Resolver rules",
        **request_kwargs,
    )
    require.assert_called_once_with(
        module, client, "Route53 Resolver", {"list_resolver_rules": ("Filters", "NextToken")}
    )
    assert raised.value.values == {"changed": False, "resolver_rules": []}


@pytest.mark.parametrize(
    "filters, association_kwargs",
    [
        (None, {}),
        # A filtered listing reads only the associations of the rules it found.
        ({"name": ["main"]}, {"Filters": [{"Name": "ResolverRuleId", "Values": ["rule-1", "rule-2"]}]}),
    ],
)
def test_associations_are_listed_for_the_found_rules(filters, association_kwargs):
    client = Mock()
    module = FakeModule({"filters": filters}, client=client)
    rules = [{"Arn": "arn:rule-1", "Id": "rule-1"}, {"Arn": "arn:rule-2", "Id": "rule-2"}]
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "query_list", side_effect=[rules, []]) as query,
        patch.object(plugin, "paginated_query_with_retries", return_value={"Tags": []}),
        pytest.raises(ModuleExit),
    ):
        plugin.main()

    assert query.call_args_list[1].args[2] == "list_resolver_rule_associations"
    assert query.call_args_list[1].kwargs == association_kwargs


def test_rule_deleted_during_listing_is_dropped():
    module = FakeModule({"filters": None}, client=Mock())
    rules = [{"Arn": "arn:rule-1", "Id": "rule-1"}, {"Arn": "arn:rule-2", "Id": "rule-2"}]
    missing = ClientError({"Error": {"Code": "ResourceNotFoundException", "Message": "gone"}}, "ListTagsForResource")
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "query_list", side_effect=[rules, []]),
        patch.object(plugin, "paginated_query_with_retries", side_effect=[missing, {"Tags": []}]),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert [rule["id"] for rule in raised.value.values["resolver_rules"]] == ["rule-2"]


def test_associations_are_grouped_by_rule_and_expose_vpc_ids():
    module = FakeModule({"filters": None}, client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(
            plugin,
            "query_list",
            side_effect=[
                [
                    {"Arn": "arn:rule-1", "Id": "rule-1"},
                    {"Arn": "arn:rule-2", "Id": "rule-2"},
                ],
                [
                    {"ResolverRuleId": "rule-1", "Status": "COMPLETE", "VPCId": "vpc-1"},
                    {"ResolverRuleId": "rule-1", "Status": "FAILED", "VPCId": "vpc-3"},
                    {"ResolverRuleId": "rule-2", "Status": "OVERRIDDEN", "VPCId": "vpc-2"},
                    {"ResolverRuleId": "rule-2", "Status": "DELETING", "VPCId": "vpc-4"},
                ],
            ],
        ),
        patch.object(
            plugin,
            "paginated_query_with_retries",
            return_value={"Tags": [{"Key": "Name", "Value": "main"}]},
        ),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    rules = raised.value.values["resolver_rules"]
    # Failed and deleting associations stay in associations but not in vpc_ids.
    assert len(rules[0]["associations"]) == 2
    assert rules[0]["vpc_ids"] == ["vpc-1"]
    assert rules[0]["tags"] == {"Name": "main"}
    assert rules[1]["vpc_ids"] == ["vpc-2"]


def test_detail_methods_are_checked_only_when_rules_exist():
    module = FakeModule({"filters": None}, client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "query_list", side_effect=[[{"Arn": "arn:rule-1", "Id": "rule-1"}], []]),
        patch.object(plugin, "paginated_query_with_retries", return_value={"Tags": []}),
        pytest.raises(ModuleExit),
    ):
        plugin.main()

    assert [sorted(call.args[3]) for call in require.call_args_list] == [
        ["list_resolver_rules"],
        ["list_resolver_rule_associations", "list_tags_for_resource"],
    ]


def test_aws_owned_rule_skips_the_tag_lookup():
    module = FakeModule({"filters": None}, client=Mock())
    rule = {
        "Arn": "arn:aws:route53resolver:us-east-1::autodefined-rule/rslvr-autodefined-rr-internet-resolver",
        "DomainName": ".",
        "Id": "rslvr-autodefined-rr-internet-resolver",
        "OwnerId": "Route 53 Resolver",
        "RuleType": "RECURSIVE",
    }
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "query_list", side_effect=[[rule], []]),
        patch.object(plugin, "paginated_query_with_retries") as list_tags,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    list_tags.assert_not_called()
    assert raised.value.values["resolver_rules"][0]["tags"] == {}


def test_rule_shared_with_this_account_skips_the_tag_lookup():
    module = FakeModule({"filters": None}, client=Mock())
    rules = [
        {
            "Arn": "arn:aws:route53resolver:us-west-2:111111111111:resolver-rule/rule-own",
            "Id": "rule-own",
            "OwnerId": "111111111111",
            "ShareStatus": "NOT_SHARED",
        },
        {
            "Arn": "arn:aws:route53resolver:us-west-2:111111111111:resolver-rule/rule-shared-by-me",
            "Id": "rule-shared-by-me",
            "OwnerId": "111111111111",
            "ShareStatus": "SHARED_BY_ME",
        },
        {
            "Arn": "arn:aws:route53resolver:us-west-2:222222222222:resolver-rule/rule-shared-with-me",
            "Id": "rule-shared-with-me",
            "OwnerId": "222222222222",
            "ShareStatus": "SHARED_WITH_ME",
        },
        {
            "Arn": "arn:aws:route53resolver:us-west-2::autodefined-rule/rslvr-autodefined-rr-internet-resolver",
            "Id": "rslvr-autodefined-rr-internet-resolver",
            "OwnerId": "Route 53 Resolver",
            "ShareStatus": "NOT_SHARED",
        },
    ]
    associations = [{"ResolverRuleId": "rule-shared-with-me", "Status": "COMPLETE", "VPCId": "vpc-1"}]
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "query_list", side_effect=[rules, associations]),
        patch.object(
            plugin,
            "paginated_query_with_retries",
            return_value={"Tags": [{"Key": "Name", "Value": "own"}]},
        ) as list_tags,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    # Only the account that created a rule can see its tags, so the shared rule is not looked up.
    assert [call.kwargs["ResourceArn"] for call in list_tags.call_args_list] == [rules[0]["Arn"], rules[1]["Arn"]]
    results = raised.value.values["resolver_rules"]
    assert [rule["id"] for rule in results] == [rule["Id"] for rule in rules]
    assert results[0]["tags"] == {"Name": "own"}
    assert results[1]["tags"] == {"Name": "own"}
    assert results[2]["tags"] == {}
    assert results[2]["share_status"] == "SHARED_WITH_ME"
    assert results[2]["vpc_ids"] == ["vpc-1"]
    assert results[3]["tags"] == {}


def test_invalid_tag_request_fails():
    module = FakeModule({"filters": None}, client=Mock())
    error = ClientError(
        {"Error": {"Code": "InvalidRequestException", "Message": "invalid"}},
        "ListTagsForResource",
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "query_list", side_effect=[[{"Arn": "arn:rule", "Id": "rule-1"}], []]),
        patch.object(plugin, "paginated_query_with_retries", side_effect=error),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values["msg"] == "Unable to list tags for AWS Route53 Resolver rule arn:rule"


def test_rule_target_without_an_ip_address_is_returned():
    # TargetAddress.Ip and Ipv6 are both optional in the Route 53 Resolver model.
    module = FakeModule({"filters": None}, client=Mock())
    rule = {"Arn": "arn:rule", "Id": "rule-1", "TargetIps": [{"Port": 53}]}
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "query_list", side_effect=[[rule], []]),
        patch.object(plugin, "paginated_query_with_retries", return_value={"Tags": []}),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert raised.value.values["resolver_rules"][0]["target_ips"] == [{"port": 53}]
