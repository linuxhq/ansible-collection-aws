from unittest.mock import ANY, Mock, call, patch

import pytest
from botocore.exceptions import ClientError
from botocore.session import get_session

from ansible.module_utils.common.arg_spec import ArgumentSpecValidator

from ansible_collections.amazon.aws.plugins.module_utils.retries import RetryingBotoClientWrapper

from ansible_collections.linuxhq.aws.plugins.module_utils import route53_resolver as route53_resolver_utils
from ansible_collections.linuxhq.aws.plugins.modules import route53_resolver_rule as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    ModuleInitialized,
    assert_documents_shape,
    assert_module_contract,
    assert_module_rejects,
    documented_returns,
    failing_query,
    failing_waiter,
    sdk_error,
)


@pytest.mark.parametrize("check_mode", [False, True])
def test_equivalent_ipv6_target_is_idempotent(check_mode):
    module = FakeModule(
        {
            "domain_name": "example.com",
            "name": "main",
            "purge_tags": True,
            "resolver_endpoint_id": "rslvr-out-1",
            "rule_type": "FORWARD",
            "tags": None,
            "target_ips": [{"ipv6": "2001:0DB8:0000:0000:0000:0000:0000:0010"}],
            "wait": False,
            "wait_timeout": 300,
        },
        check_mode=check_mode,
    )
    current = {
        "DomainName": "example.com",
        "Id": "rslvr-rr-1",
        "ResolverEndpointId": "rslvr-out-1",
        "RuleType": "FORWARD",
        "TargetIps": [{"Ipv6": "2001:db8::10", "Port": 53, "Protocol": "Do53"}],
    }
    client = Mock()
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=current),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, module)

    assert not raised.value.values["changed"]
    assert raised.value.values["resolver_rule"]["target_ips"][0]["ipv6"] == "2001:db8::10"
    assert not client.mock_calls


def test_absent_waits_for_deleting_rule_without_deleting_again():
    client = Mock()
    module = FakeModule({"name": "rule", "wait": True, "wait_timeout": 300})
    rule = {"Id": "rslvr-rr-1", "RuleType": "FORWARD", "Status": "DELETING"}
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=rule),
        patch.object(plugin, "delete_resolver_rule") as delete,
        patch.object(plugin, "wait_for_resolver_rule_status") as wait,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert not raised.value.values["changed"]
    delete.assert_not_called()
    wait.assert_called_once_with(client, module, "rslvr-rr-1", "deleted", deadline=ANY)


def test_delete_waits_when_requested():
    client = Mock()
    module = FakeModule({"name": "rule", "wait": True, "wait_timeout": 300})
    with patch.object(plugin, "wait_for_resolver_rule_status") as wait:
        plugin.delete_resolver_rule(client, module, {"Id": "rslvr-rr-1"})

    wait.assert_called_once_with(client, module, "rslvr-rr-1", "deleted", changed=True, deadline=ANY)


def test_absent_reports_unchanged_when_rule_is_already_gone():
    client = Mock()
    client.delete_resolver_rule.side_effect = plugin.ClientError(
        {"Error": {"Code": "ResourceNotFoundException", "Message": "gone"}},
        "DeleteResolverRule",
    )
    module = FakeModule({"name": "rule", "wait": True, "wait_timeout": 300})
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value={"Id": "rslvr-rr-1", "RuleType": "FORWARD"}),
        patch.object(plugin, "wait_for_resolver_rule_status") as wait,
    ):
        assert plugin.delete_resolver_rule(client, module, {"Id": "rslvr-rr-1"}) is False
        with pytest.raises(ModuleExit) as raised:
            plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is False
    wait.assert_not_called()


def test_module_contract():
    options = assert_module_contract(plugin)
    assert options["argument_spec"]["rule_type"]["choices"] == ["FORWARD"]
    assert options["argument_spec"]["target_ips"]["required_one_of"] == [["ip", "ipv6"]]


def test_documented_returns_cover_the_forward_rule_fields():
    contains = documented_returns(plugin)["resolver_rule"]["contains"]
    # Only FORWARD rules are managed, so the DELEGATE rule delegation_record is never returned.
    assert {"creator_request_id", "modification_time"} <= set(contains)
    assert_documents_shape(contains["target_ips"]["contains"], "route53resolver", "TargetAddress")


def test_rule_type_choices_are_sdk_values():
    spec = assert_module_contract(plugin)["argument_spec"]
    model = get_session().get_service_model("route53resolver")

    assert set(spec["rule_type"]["choices"]) <= set(model.shape_for("RuleTypeOption").enum)


@pytest.mark.parametrize("rule_type", ["forward", "Forward"])
def test_lowercase_rule_type_is_rejected(rule_type):
    spec = assert_module_contract(plugin)
    spec.pop("supports_check_mode")

    result = ArgumentSpecValidator(**spec).validate(rule_params(rule_type=rule_type))

    assert any("rule_type" in message for message in result.error_messages)


def test_empty_tags_do_not_gate_tag_resource():
    client = Mock()
    module = FakeModule(
        {
            "domain_name": "example.com",
            "name": "rule",
            "purge_tags": True,
            "resolver_endpoint_id": "rslvr-out-1",
            "rule_type": "FORWARD",
            "state": "present",
            "tags": {},
            "target_ips": [{"ip": "192.0.2.1", "port": 53}],
            "wait": False,
        },
        client=client,
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "ensure_present"),
        patch.object(plugin, "require_client_methods") as require_methods,
        patch.object(plugin, "require_positive_wait_bounds"),
    ):
        plugin.main()

    methods = require_methods.call_args.args[3]
    assert "tag_resource" not in methods
    assert "untag_resource" in methods


def test_omitted_tags_do_not_gate_create_tags_parameter():
    client = Mock()
    module = FakeModule(
        {
            "domain_name": "example.com",
            "name": "rule",
            "purge_tags": True,
            "resolver_endpoint_id": "rslvr-out-1",
            "rule_type": "FORWARD",
            "state": "present",
            "tags": None,
            "target_ips": [{"ip": "192.0.2.1", "port": 53}],
            "wait": False,
        },
        client=client,
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "ensure_present"),
        patch.object(plugin, "require_client_methods") as require_methods,
        patch.object(plugin, "require_positive_wait_bounds"),
    ):
        plugin.main()

    methods = require_methods.call_args.args[3]
    assert "Tags" not in methods["create_resolver_rule"]


def test_target_without_an_address_is_rejected_before_aws():
    # A target without an address would match any current target on its port, so AWS would never see it.
    module = FakeModule(
        rule_params(
            target_ips=[{"ip": None, "ipv6": None, "port": 53, "protocol": None, "server_name_indication": None}]
        )
    )
    module.client = Mock()
    with patch.object(plugin, "AnsibleAWSModule", return_value=module), pytest.raises(ModuleFail) as raised:
        plugin.main()

    assert raised.value.values["msg"] == "target_ips entries must set ip or ipv6"
    module.client.assert_not_called()


def test_empty_target_ips_are_rejected():
    assert_module_rejects(
        plugin,
        {
            "domain_name": "example.com",
            "name": "rule",
            "resolver_endpoint_id": "rslvr-out-1",
            "state": "present",
            "tags": None,
            "target_ips": [],
        },
        "target_ips must contain at least one entry",
    )


def test_no_wait_present_still_validates_internal_wait_bounds():
    module = FakeModule(
        {
            "domain_name": "example.com",
            "name": "rule",
            "resolver_endpoint_id": "rslvr-out-1",
            "state": "present",
            "tags": None,
            "target_ips": [{"ip": "192.0.2.1", "port": 53}],
            "wait": False,
            "wait_delay": 0,
            "wait_timeout": 300,
        },
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values["msg"] == "wait_delay must be 1 or greater"


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("blank", ["", " "])
def test_blank_resolver_endpoint_id_is_rejected_before_any_aws_call(check_mode, blank):
    # Live: UpdateResolverRule keeps the current endpoint for a whitespace-only one, so that run and every rerun
    # failed after the update.
    module = FakeModule(rule_params(resolver_endpoint_id=blank), check_mode=check_mode)
    module.client = Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "ensure_present") as ensure_present,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values == {"msg": "resolver_endpoint_id must not be empty"}
    module.client.assert_not_called()
    ensure_present.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize(
    "options",
    [("domain_name",), ("resolver_endpoint_id",), ("domain_name", "resolver_endpoint_id"), ("target_ips",)],
    ids=["domain_name", "resolver_endpoint_id", "both", "target_ips"],
)
def test_null_present_inputs_are_rejected_before_any_aws_call(check_mode, options):
    spec = assert_module_contract(plugin)
    spec.pop("supports_check_mode")
    # required_if counts only supplied keys, so ansible-core accepts these explicit nulls and keeps them None.
    result = ArgumentSpecValidator(**spec).validate(
        rule_params(**dict({"target_ips": [{"ip": "192.0.2.1"}]}, **dict.fromkeys(options)))
    )

    assert not result.error_messages
    assert all(result.validated_parameters[option] is None for option in options)

    module = FakeModule(result.validated_parameters, check_mode=check_mode)
    module.client = Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "ensure_present") as ensure_present,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values == {
        "msg": f"state is present but all of the following are missing: {', '.join(options)}"
    }
    module.client.assert_not_called()
    ensure_present.assert_not_called()


def test_absent_ignores_null_present_inputs():
    module = FakeModule(rule_params(domain_name=None, resolver_endpoint_id=None, state="absent"))
    module.client = Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "ensure_absent") as ensure_absent,
    ):
        plugin.main()

    ensure_absent.assert_called_once_with(module.client.return_value, module)


@pytest.mark.parametrize("name", ["123", "r" * 65])
def test_absent_with_a_name_aws_refuses_reaches_the_lookup(name):
    # No rule can have such a name, so the lookup finds nothing and the run converges.
    module = FakeModule(rule_params(name=name, state="absent"))
    module.client = Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "ensure_absent") as ensure_absent,
    ):
        plugin.main()

    ensure_absent.assert_called_once_with(module.client.return_value, module)


def test_rule_comparison_normalizes_domain_without_adding_target_defaults():
    assert plugin.comparable_rule(
        {
            "DomainName": "Example.COM.",
            "ResolverEndpointId": "rslvr-out-1",
            "RuleType": "FORWARD",
            "TargetIps": [{"Ip": "192.0.2.1"}],
        }
    ) == {
        "domain_name": "example.com",
        "resolver_endpoint_id": "rslvr-out-1",
        "rule_type": "FORWARD",
        "target_ips": [{"ip": "192.0.2.1"}],
    }


def test_create_token_is_unique_per_create():
    client = Mock(
        create_resolver_rule=Mock(
            side_effect=[
                {"ResolverRule": {"Id": "rule-1"}},
                {"ResolverRule": {"Id": "rule-2"}},
            ]
        )
    )
    module = FakeModule({"tags": {"Env": "test"}, "wait": False})
    request = {
        "DomainName": "example.com",
        "Name": "main",
        "ResolverEndpointId": "rslvr-out-1",
        "RuleType": "FORWARD",
        "TargetIps": [{"Ip": "192.0.2.1"}],
    }
    plugin.create_resolver_rule(client, module, request)
    plugin.create_resolver_rule(client, module, request)

    calls = client.create_resolver_rule.call_args_list
    assert calls[0].kwargs["CreatorRequestId"] != calls[1].kwargs["CreatorRequestId"]
    assert calls[0].kwargs["Tags"] == [{"Key": "Env", "Value": "test"}]


def test_create_retries_reuse_the_creator_request_id():
    raw_client = Mock()
    raw_client.create_resolver_rule.side_effect = [
        plugin.ClientError({"Error": {"Code": "Throttling", "Message": "slow down"}}, "CreateResolverRule"),
        {"ResolverRule": {"Id": "rule-1"}},
    ]
    client = RetryingBotoClientWrapper(raw_client, plugin.AWSRetry.jittered_backoff(delay=0))
    module = FakeModule({"tags": None, "wait": False})
    plugin.create_resolver_rule(
        client,
        module,
        {
            "DomainName": "example.com",
            "Name": "main",
            "ResolverEndpointId": "rslvr-out-1",
            "RuleType": "FORWARD",
            "TargetIps": [{"Ip": "192.0.2.1"}],
        },
    )

    first, second = raw_client.create_resolver_rule.call_args_list
    assert first.kwargs["CreatorRequestId"]
    assert first.kwargs["CreatorRequestId"] == second.kwargs["CreatorRequestId"]


def test_absent_lookup_does_not_fetch_unused_rule_details():
    client = Mock()
    module = FakeModule({"name": "main", "state": "absent"})
    summary = {"Id": "rslvr-rr-1", "Name": "main"}
    with patch.object(plugin, "query_list", return_value=[summary]):
        assert plugin.get_resolver_rule_by_name(client, module) == summary

    assert client.mock_calls == []


def test_deleting_rule_waits_before_recreation_with_final_wait_disabled():
    client = Mock()
    module = FakeModule(
        {
            "domain_name": "example.com",
            "name": "main",
            "purge_tags": True,
            "resolver_endpoint_id": "rslvr-out-1",
            "rule_type": "FORWARD",
            "tags": None,
            "target_ips": [{"ip": "192.0.2.1"}],
            "wait": False,
            "wait_timeout": 300,
        }
    )
    deleting = {"Id": "rslvr-rr-old", "Name": "main", "Status": "DELETING"}
    replacement = {
        "DomainName": "example.com",
        "Id": "rslvr-rr-new",
        "ResolverEndpointId": "rslvr-out-1",
        "RuleType": "FORWARD",
        "TargetIps": [{"Ip": "192.0.2.1"}],
    }
    with (
        patch.object(plugin, "get_resolver_rule_by_name", side_effect=[deleting, None]),
        patch.object(plugin, "wait_for_resolver_rule_status") as wait_for_status,
        patch.object(plugin, "create_resolver_rule", return_value=replacement) as create,
        pytest.raises(ModuleExit),
    ):
        plugin.ensure_present(client, module)

    wait_for_status.assert_called_once_with(client, module, "rslvr-rr-old", "deleted", deadline=ANY)
    create.assert_called_once()


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize(
    "field,current",
    [
        (
            "domain_name",
            {
                "Arn": "arn:rule",
                "DomainName": "old.example.com",
                "Id": "rslvr-rr-1",
                "ResolverEndpointId": "rslvr-out-1",
                "RuleType": "FORWARD",
                "TargetIps": [{"Ip": "192.0.2.1"}],
            },
        ),
        # A non-FORWARD rule has no endpoint or targets; rule_type choices only accept FORWARD.
        (
            "rule_type",
            {
                "Arn": "arn:rule",
                "DomainName": "example.com",
                "Id": "rslvr-rr-1",
                "Name": "main",
                "RuleType": "SYSTEM",
            },
        ),
    ],
)
def test_immutable_changes_preserve_rule(check_mode, field, current):
    module = FakeModule(
        {
            "domain_name": "example.com",
            "name": "main",
            "purge_tags": True,
            "resolver_endpoint_id": "rslvr-out-1",
            "rule_type": "FORWARD",
            "state": "present",
            "tags": {"new": "value"},
            "target_ips": [{"ip": "192.0.2.1"}],
            "wait": False,
            "wait_timeout": 300,
        },
        check_mode=check_mode,
    )
    client = Mock()
    if field == "rule_type":
        # Exercise the real name lookup so the non-FORWARD rule is not rejected as incomplete.
        lookup = patch.object(plugin, "query_list", return_value=[current])
    else:
        lookup = patch.object(plugin, "get_resolver_rule_by_name", return_value=current)

    with (
        lookup,
        patch.object(route53_resolver_utils, "query_list", return_value=[]),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["msg"].startswith(f"{field} cannot be changed")
    assert not client.mock_calls


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("rule_type", ["DELEGATE", "RECURSIVE", "SYSTEM"])
def test_absent_rejects_same_named_non_forward_rule(check_mode, rule_type):
    module = FakeModule({"name": "corp", "state": "absent", "wait": True, "wait_timeout": 300}, check_mode=check_mode)
    current = {"DomainName": "corp.example.com", "Id": "rslvr-rr-1", "Name": "corp", "RuleType": rule_type}
    client = Mock()
    with (
        patch.object(plugin, "query_list", return_value=[current]),
        patch.object(plugin, "delete_resolver_rule") as delete,
        patch.object(plugin, "wait_for_resolver_rule_status") as wait,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is False
    assert raised.value.values["msg"] == (
        f"AWS Route53 Resolver rule corp (rslvr-rr-1) is a {rule_type} rule; "
        "only FORWARD rules can be managed. The existing rule has not been modified."
    )
    delete.assert_not_called()
    wait.assert_not_called()
    assert not client.mock_calls


@pytest.mark.parametrize("server_name_indication, gated", [("dns.example.com", True), (None, False)])
def test_server_name_indication_requires_a_supporting_botocore(server_name_indication, gated):
    target_ip = {
        "ip": "192.0.2.1",
        "ipv6": None,
        "port": None,
        "protocol": "DoH",
        "server_name_indication": server_name_indication,
    }
    module = FakeModule(rule_params(target_ips=[target_ip]))
    module.require_botocore_at_least = Mock(side_effect=ModuleFail({"msg": "botocore"}))

    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods", side_effect=ModuleExit({})),
        pytest.raises(ModuleFail if gated else ModuleExit),
    ):
        plugin.main()

    if gated:
        module.require_botocore_at_least.assert_called_once_with(
            "1.35.38", reason="for target_ips[].server_name_indication"
        )
    else:
        module.require_botocore_at_least.assert_not_called()


def test_server_name_indication_does_not_gate_deletion():
    target_ip = {"ip": "192.0.2.1", "protocol": "DoH", "server_name_indication": "dns.example.com"}
    module = FakeModule(rule_params(state="absent", target_ips=[target_ip]))
    module.require_botocore_at_least = Mock(side_effect=ModuleFail({"msg": "botocore"}))

    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods", side_effect=ModuleExit({})),
        pytest.raises(ModuleExit),
    ):
        plugin.main()

    module.require_botocore_at_least.assert_not_called()


@pytest.mark.parametrize("wait", [False, True])
def test_update_mismatch_preserves_rule(wait):
    module = FakeModule(
        {
            "domain_name": "example.com",
            "name": "main",
            "purge_tags": True,
            "resolver_endpoint_id": "rslvr-out-2",
            "rule_type": "FORWARD",
            "tags": None,
            "target_ips": [{"ip": "192.0.2.1"}],
            "wait": wait,
            "wait_timeout": 300,
        }
    )
    current = {
        "DomainName": "example.com",
        "Id": "rslvr-rr-1",
        "ResolverEndpointId": "rslvr-out-1",
        "RuleType": "FORWARD",
        "TargetIps": [{"Ip": "192.0.2.1"}],
    }
    client = Mock(update_resolver_rule=Mock(return_value={"ResolverRule": current}))
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=current),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        patch.object(plugin, "wait_for_resolver_rule_status", return_value=current),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["msg"] == (
        "AWS Route53 Resolver rule main does not match the requested configuration after updating; AWS did not apply "
        "the change or another writer changed it. Inspect the current configuration before retrying."
    )
    assert raised.value.values["changed"] is True
    # The update is the only write; the rule is never deleted or recreated.
    assert [call[0] for call in client.method_calls] == ["update_resolver_rule"]


def rule_params(**overrides):
    params = {
        "domain_name": "example.com",
        "name": "main",
        "purge_tags": True,
        "resolver_endpoint_id": "rslvr-out-1",
        "rule_type": "FORWARD",
        "state": "present",
        "tags": None,
        "target_ips": [
            {"ip": "192.0.2.1", "ipv6": None, "port": None, "protocol": None, "server_name_indication": None}
        ],
        "wait": False,
        "wait_delay": 5,
        "wait_timeout": 300,
    }
    params.update(overrides)
    return params


def existing_rule(**overrides):
    rule = {
        "Arn": "arn:rule",
        "DomainName": "example.com.",
        "Id": "rslvr-rr-1",
        "Name": "main",
        "OwnerId": "123456789012",
        "ResolverEndpointId": "rslvr-out-1",
        "RuleType": "FORWARD",
        "ShareStatus": "NOT_SHARED",
        "Status": "COMPLETE",
        "Tags": [],
        "TargetIps": [{"Ip": "192.0.2.1", "Port": 53, "Protocol": "Do53"}],
    }
    rule.update(overrides)
    return rule


def test_requests_send_supplied_values_without_comparison_defaults():
    module = FakeModule(
        rule_params(
            domain_name=".",
            target_ips=[
                {
                    "ip": "192.0.2.1",
                    "ipv6": None,
                    "port": None,
                    "protocol": "DoH",
                    "server_name_indication": "dns.example.com",
                }
            ],
        )
    )
    assert plugin.desired_request(module) == {
        "DomainName": ".",
        "Name": "main",
        "ResolverEndpointId": "rslvr-out-1",
        "RuleType": "FORWARD",
        "TargetIps": [{"Ip": "192.0.2.1", "Protocol": "DoH", "ServerNameIndication": "dns.example.com"}],
    }


def test_omitted_target_fields_match_the_values_aws_stored():
    module = FakeModule(rule_params())
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=existing_rule()),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(Mock(), module)

    assert result.value.values["changed"] is False


def test_a_supplied_target_field_that_differs_is_a_change():
    current = plugin.comparable_rule(existing_rule())
    desired = plugin.comparable_rule(dict(existing_rule(), TargetIps=[{"Ip": "192.0.2.1", "Port": 5353}]))
    assert not plugin.rules_match(current, desired)


def test_waiting_for_a_complete_rule_stops_when_it_is_deleting():
    model = plugin.ROUTE53_RESOLVER_RULE_WAITER_MODEL_DATA
    complete = {a["expected"]: a["state"] for a in model["resolver_rule_complete"]["acceptors"]}
    deleted = {a["expected"]: a["state"] for a in model["resolver_rule_deleted"]["acceptors"]}
    assert complete == {"COMPLETE": "success", "DELETING": "failure", "FAILED": "success"}
    # A failed delete stops the wait, which then reports the rule's status message.
    assert deleted == {"ResourceNotFoundException": "success", "FAILED": "success"}


def test_a_completed_delete_returns_no_rule():
    with (
        patch.object(plugin, "custom_waiter"),
        patch.object(plugin, "run_waiter"),
        patch.object(plugin, "get_resolver_rule", return_value=None),
    ):
        assert plugin.wait_for_resolver_rule_status(Mock(), FakeModule(rule_params()), "rslvr-rr-1", "deleted") is None


def test_a_failed_delete_reports_the_rule_status_message():
    rule = {"Id": "rslvr-rr-1", "Status": "FAILED", "StatusMessage": "Rule is in use"}
    with (
        patch.object(plugin, "custom_waiter"),
        patch.object(plugin, "run_waiter"),
        patch.object(plugin, "get_resolver_rule", return_value=rule),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_resolver_rule_status(Mock(), FakeModule(rule_params()), "rslvr-rr-1", "deleted", changed=True)

    assert raised.value.values["changed"] is True
    assert raised.value.values["msg"] == "AWS Route53 Resolver rule main was not deleted; it is FAILED: Rule is in use"
    assert raised.value.values["resolver_rule"]["status"] == "FAILED"


def test_lookup_skips_shared_and_aws_owned_rules():
    owned = existing_rule()
    shared = existing_rule(Id="rslvr-rr-shared", ShareStatus="SHARED_WITH_ME", OwnerId="210987654321")
    aws_owned = existing_rule(Id="rslvr-autodefined-rr-1", OwnerId="Route 53 Resolver")
    with patch.object(plugin, "query_list", return_value=[shared, owned, aws_owned]):
        assert plugin.get_resolver_rule_by_name(Mock(), FakeModule(rule_params()))["Id"] == "rslvr-rr-1"


def test_present_lookup_returns_the_listed_rule_without_further_calls():
    client = Mock()
    listed = existing_rule()
    with patch.object(plugin, "query_list", return_value=[listed]):
        assert plugin.get_resolver_rule_by_name(client, FakeModule(rule_params())) == listed

    assert client.mock_calls == []


def test_check_mode_present_does_not_list_tags_of_a_deleting_rule():
    # The lookup no longer lists tags, so a rule that is being deleted is never read again.
    client = Mock()
    with (
        patch.object(plugin, "query_list", return_value=[existing_rule(Status="DELETING")]),
        patch.object(plugin, "resolver_resource_with_tags") as with_tags,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, FakeModule(rule_params(), check_mode=True))

    with_tags.assert_not_called()
    assert result.value.values["changed"] is True
    assert client.mock_calls == []


def test_present_waits_for_a_deleting_rule_without_listing_its_tags():
    client = Mock()
    with (
        patch.object(plugin, "query_list", side_effect=[[existing_rule(Status="DELETING")], []]),
        patch.object(plugin, "wait_for_resolver_rule_status") as wait,
        patch.object(plugin, "resolver_resource_with_tags") as with_tags,
        patch.object(plugin, "create_resolver_rule", return_value=existing_rule()) as create,
        pytest.raises(ModuleExit),
    ):
        plugin.ensure_present(client, FakeModule(rule_params(wait=False)))

    wait.assert_called_once_with(client, ANY, "rslvr-rr-1", "deleted", deadline=ANY)
    create.assert_called_once()
    with_tags.assert_not_called()


def test_failed_rule_is_repaired_by_sending_the_desired_configuration():
    client = Mock()
    client.update_resolver_rule.return_value = {"ResolverRule": existing_rule(Status="UPDATING")}
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=existing_rule(Status="FAILED")),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, FakeModule(rule_params()))

    assert result.value.values["changed"] is True
    client.update_resolver_rule.assert_called_once_with(
        Config={
            "Name": "main",
            "ResolverEndpointId": "rslvr-out-1",
            "TargetIps": [{"Ip": "192.0.2.1", "Port": 53, "Protocol": "Do53"}],
        },
        ResolverRuleId="rslvr-rr-1",
        aws_retry=True,
    )


def test_check_mode_predicts_the_complete_rule_a_waited_repair_returns():
    failed = existing_rule(Status="FAILED", StatusMessage="Target 192.0.2.1 is unreachable")
    results = {}
    for check_mode in (False, True):
        client = Mock()
        client.update_resolver_rule.return_value = {"ResolverRule": existing_rule(Status="UPDATING")}
        with (
            patch.object(plugin, "get_resolver_rule_by_name", return_value=failed),
            patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
            # The waiter returns the rule only once it is COMPLETE and fails on FAILED.
            patch.object(plugin, "wait_for_resolver_rule_status", return_value=existing_rule()),
            pytest.raises(ModuleExit) as result,
        ):
            plugin.ensure_present(client, FakeModule(rule_params(wait=True), check_mode=check_mode))

        results[check_mode] = result.value.values
        if check_mode:
            assert client.mock_calls == []

    assert results[True] == results[False]
    assert results[True]["changed"] is True
    assert results[True]["resolver_rule"]["status"] == "COMPLETE"
    assert "status_message" not in results[True]["resolver_rule"]


def test_rule_that_fails_after_a_change_reports_the_aws_status_message():
    module = FakeModule(rule_params())
    failed = existing_rule(Status="FAILED", StatusMessage="Target 192.0.2.1 is unreachable")
    with (
        patch.object(plugin, "custom_waiter"),
        patch.object(plugin, "run_waiter") as run_waiter,
        patch.object(plugin, "get_resolver_rule", return_value=failed),
        pytest.raises(ModuleFail) as result,
    ):
        plugin.wait_for_resolver_rule_status(Mock(), module, "rslvr-rr-1", "complete")

    assert run_waiter.call_args.args[2] == "Unable to wait for AWS Route53 Resolver rule main to become complete"
    assert result.value.values["msg"] == "AWS Route53 Resolver rule main failed: Target 192.0.2.1 is unreachable"


def test_delete_of_an_associated_rule_says_to_remove_associations():
    client = Mock()
    client.delete_resolver_rule.side_effect = plugin.ClientError(
        {"Error": {"Code": "ResourceInUseException", "Message": "in use"}}, "DeleteResolverRule"
    )
    with pytest.raises(ModuleFail) as result:
        plugin.delete_resolver_rule(client, FakeModule(rule_params()), existing_rule())

    assert result.value.values["msg"] == (
        "Unable to delete AWS Route53 Resolver rule main: it is still associated with VPCs; remove its associations first"
    )


def test_duplicate_target_ips_are_rejected():
    target = {"ip": "192.0.2.1", "ipv6": None, "port": 53, "protocol": None, "server_name_indication": None}
    module = FakeModule(rule_params(target_ips=[target, dict(target)]))
    with patch.object(plugin, "AnsibleAWSModule", return_value=module), pytest.raises(ModuleFail) as result:
        plugin.main()

    assert result.value.values["msg"] == "target_ips entries must be unique"


@pytest.mark.parametrize("tags", [None, {"Name": "main"}])
def test_update_reuses_tags_read_at_the_start(tags):
    client = Mock()
    updated = existing_rule(ResolverEndpointId="rslvr-out-2")
    updated.pop("Tags")
    client.update_resolver_rule.return_value = {"ResolverRule": updated}
    start = existing_rule(Tags=[{"Key": "Name", "Value": "main"}])
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=start),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]) as with_tags,
        pytest.raises(ModuleExit) as result,
    ):
        module = FakeModule(rule_params(resolver_endpoint_id="rslvr-out-2", tags=tags))
        plugin.ensure_present(client, module)

    with_tags.assert_called_once_with(client, module, start, "rule")
    assert result.value.values["resolver_rule"]["tags"] == {"Name": "main"}
    client.tag_resource.assert_not_called()


def test_check_mode_tag_change_keeps_the_stored_target_values():
    module = FakeModule(rule_params(tags={"Env": "test"}), check_mode=True)
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=existing_rule()),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(Mock(), module)

    assert result.value.values["changed"] is True
    assert result.value.values["resolver_rule"]["target_ips"] == [{"ip": "192.0.2.1", "port": 53, "protocol": "Do53"}]
    assert result.value.values["resolver_rule"]["tags"] == {"Env": "test"}


def test_rule_that_fails_after_an_update_reports_changed():
    client = Mock()
    client.update_resolver_rule.return_value = {"ResolverRule": existing_rule(Status="UPDATING")}
    failed = existing_rule(Status="FAILED", StatusMessage="Target is unreachable")
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=existing_rule(TargetIps=[{"Ip": "192.0.2.9"}])),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        patch.object(plugin, "custom_waiter"),
        patch.object(plugin, "run_waiter"),
        patch.object(plugin, "get_resolver_rule", return_value=failed),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, FakeModule(rule_params(wait=True)))

    assert raised.value.values["changed"] is True
    assert raised.value.values["msg"] == "AWS Route53 Resolver rule main failed: Target is unreachable"


def test_create_wait_failure_reports_changed():
    client = Mock(create_resolver_rule=Mock(return_value={"ResolverRule": existing_rule(Status="UPDATING")}))
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=None),
        patch.object(plugin, "custom_waiter"),
        patch.object(plugin, "run_waiter", side_effect=failing_waiter),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, FakeModule(rule_params(wait=True)))

    assert raised.value.values["changed"] is True
    assert raised.value.values["msg"] == "Unable to wait for AWS Route53 Resolver rule main to become complete"


def test_delete_wait_failure_reports_changed():
    with (
        patch.object(plugin, "custom_waiter"),
        patch.object(plugin, "run_waiter", side_effect=failing_waiter),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.delete_resolver_rule(Mock(), FakeModule(rule_params(wait=True)), existing_rule())

    assert raised.value.values["changed"] is True


@pytest.mark.parametrize(("endpoint", "changed"), [("rslvr-out-2", True), ("rslvr-out-1", False)])
def test_tag_failure_reports_whether_the_rule_was_updated(endpoint, changed):
    client = Mock(tag_resource=Mock(side_effect=sdk_error()))
    client.update_resolver_rule.return_value = {"ResolverRule": existing_rule(ResolverEndpointId=endpoint)}
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=existing_rule()),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, FakeModule(rule_params(resolver_endpoint_id=endpoint, tags={"Env": "test"})))

    assert raised.value.values["changed"] is changed
    assert client.update_resolver_rule.called is changed


def test_tag_listing_failure_after_create_reports_changed():
    client = Mock(create_resolver_rule=Mock(return_value={"ResolverRule": existing_rule(Status="UPDATING")}))
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=None),
        patch.object(plugin, "custom_waiter"),
        patch.object(plugin, "run_waiter"),
        patch.object(plugin, "get_resolver_rule", return_value=existing_rule()),
        patch.object(route53_resolver_utils, "query_list", side_effect=failing_query),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, FakeModule(rule_params(wait=True)))

    assert raised.value.values["changed"] is True
    assert raised.value.values["msg"] == "Unable to list tags for AWS Route53 Resolver rule arn:rule"


def test_lookup_failure_before_create_reports_unchanged():
    client = Mock()
    with (
        patch.object(plugin, "query_list", side_effect=failing_query),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, FakeModule(rule_params()))

    assert raised.value.values["changed"] is False


@pytest.mark.parametrize("check_mode", [False, True])
def test_update_keeps_the_current_values_of_omitted_target_fields(check_mode):
    client = Mock()
    current = existing_rule(TargetIps=[{"Ip": "192.0.2.1", "Port": 5353, "Protocol": "DoH"}])
    client.update_resolver_rule.return_value = {
        "ResolverRule": dict(current, ResolverEndpointId="rslvr-out-2"),
    }
    module = FakeModule(rule_params(resolver_endpoint_id="rslvr-out-2"), check_mode=check_mode)
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=current),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    assert result.value.values["changed"] is True
    assert result.value.values["resolver_rule"]["target_ips"] == [{"ip": "192.0.2.1", "port": 5353, "protocol": "DoH"}]
    if check_mode:
        client.update_resolver_rule.assert_not_called()
    else:
        client.update_resolver_rule.assert_called_once_with(
            Config={
                "Name": "main",
                "ResolverEndpointId": "rslvr-out-2",
                "TargetIps": [{"Ip": "192.0.2.1", "Port": 5353, "Protocol": "DoH"}],
            },
            ResolverRuleId="rslvr-rr-1",
            aws_retry=True,
        )


def test_target_fields_are_filled_only_from_the_matched_target():
    current = [
        {"Ip": "192.0.2.1", "Port": 5353, "Protocol": "DoH", "ServerNameIndication": "dns.example.com"},
        {"Ip": "192.0.2.2", "Port": 53, "Protocol": "Do53"},
    ]
    desired = [{"Ip": "192.0.2.2", "Port": 8053}, {"Ip": "192.0.2.1"}, {"Ip": "192.0.2.3"}]
    assert plugin.target_ips_with_current_fields(current, desired) == [
        {"Ip": "192.0.2.2", "Port": 8053},
        {"Ip": "192.0.2.1", "Port": 5353, "Protocol": "DoH", "ServerNameIndication": "dns.example.com"},
        {"Ip": "192.0.2.3"},
    ]


def test_targets_that_need_a_non_greedy_pairing_converge():
    current_targets = [
        {"Ip": "1.1.1.1", "Port": 443, "Protocol": "DoH", "ServerNameIndication": "a"},
        {"Ip": "1.1.1.1", "Port": 443, "Protocol": "DoH", "ServerNameIndication": "b"},
    ]
    desired_targets = [{"Ip": "1.1.1.1", "Protocol": "DoH"}, {"Ip": "1.1.1.1", "ServerNameIndication": "a"}]
    assert plugin.target_ips_with_current_fields(current_targets, desired_targets) == [
        {"Ip": "1.1.1.1", "Port": 443, "Protocol": "DoH", "ServerNameIndication": "b"},
        {"Ip": "1.1.1.1", "Port": 443, "Protocol": "DoH", "ServerNameIndication": "a"},
    ]
    current = plugin.comparable_rule(dict(existing_rule(), TargetIps=current_targets))
    desired = plugin.comparable_rule(dict(existing_rule(), TargetIps=desired_targets))
    assert plugin.rules_match(current, desired)


@pytest.mark.parametrize("check_mode", [False, True])
def test_resulting_tag_limit_fails_before_updating_the_rule(check_mode):
    client = Mock()
    existing_tags = [{"Key": "aws:reserved", "Value": ""}]
    existing_tags += [{"Key": f"old{index}", "Value": ""} for index in range(200)]
    module = FakeModule(
        rule_params(
            purge_tags=False,
            tags={"new": ""},
            target_ips=[
                {"ip": "192.0.2.2", "ipv6": None, "port": None, "protocol": None, "server_name_indication": None}
            ],
        ),
        check_mode=check_mode,
    )
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=existing_rule(Tags=existing_tags)),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["msg"] == "The resulting AWS Route53 Resolver rule tags must contain at most 200 entries"
    assert raised.value.values.get("changed", False) is False
    client.update_resolver_rule.assert_not_called()
    client.tag_resource.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
def test_update_returns_the_stored_domain_name(check_mode):
    client = Mock()
    client.update_resolver_rule.return_value = {"ResolverRule": existing_rule(ResolverEndpointId="rslvr-out-2")}
    module = FakeModule(
        rule_params(domain_name="Example.com", resolver_endpoint_id="rslvr-out-2"), check_mode=check_mode
    )
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=existing_rule()),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    assert result.value.values["changed"] is True
    assert result.value.values["resolver_rule"]["domain_name"] == "example.com."
    assert result.value.values["resolver_rule"]["resolver_endpoint_id"] == "rslvr-out-2"
    assert client.update_resolver_rule.call_count == (0 if check_mode else 1)


def created_rule():
    rule = existing_rule()
    rule.pop("Tags")
    return rule


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("domain_name", ["example.com", "Example.COM", "example.com."])
def test_create_returns_the_stored_domain_name_and_target_defaults(check_mode, domain_name):
    client = Mock()
    client.create_resolver_rule.return_value = {"ResolverRule": created_rule()}
    module = FakeModule(rule_params(domain_name=domain_name), check_mode=check_mode)
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=None),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    rule = result.value.values["resolver_rule"]
    assert result.value.values["changed"] is True
    assert rule["domain_name"] == "example.com."
    assert rule["target_ips"] == [{"ip": "192.0.2.1", "port": 53, "protocol": "Do53"}]
    assert client.create_resolver_rule.call_count == (0 if check_mode else 1)


@pytest.mark.parametrize("check_mode", [False, True])
def test_update_returns_the_target_defaults_of_a_new_target(check_mode):
    client = Mock()
    updated_targets = [
        {"Ip": "192.0.2.2", "Port": 53, "Protocol": "Do53"},
        {"Ip": "192.0.2.3", "Port": 5353, "Protocol": "Do53"},
    ]
    client.update_resolver_rule.return_value = {"ResolverRule": existing_rule(TargetIps=updated_targets)}
    module = FakeModule(
        rule_params(
            target_ips=[
                {"ip": "192.0.2.2", "ipv6": None, "port": None, "protocol": None, "server_name_indication": None},
                {"ip": "192.0.2.3", "ipv6": None, "port": 5353, "protocol": None, "server_name_indication": None},
            ]
        ),
        check_mode=check_mode,
    )
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=existing_rule()),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    assert result.value.values["changed"] is True
    assert result.value.values["resolver_rule"]["target_ips"] == [
        {"ip": "192.0.2.2", "port": 53, "protocol": "Do53"},
        {"ip": "192.0.2.3", "port": 5353, "protocol": "Do53"},
    ]
    assert client.update_resolver_rule.call_count == (0 if check_mode else 1)


def test_target_defaults_fill_the_port_aws_stores_for_an_omitted_one():
    # Live, AWS stores port 53 for a Do53 target and port 443 for a DoH target sent without a port.
    assert plugin.target_ips_with_aws_defaults(
        [
            {"Ip": "192.0.2.1"},
            {"Ip": "192.0.2.2", "Protocol": "DoH"},
            {"Ip": "192.0.2.3", "Port": 0},
            {"Ip": "192.0.2.4", "Port": 8443, "Protocol": "DoH"},
        ]
    ) == [
        {"Ip": "192.0.2.1", "Port": 53, "Protocol": "Do53"},
        {"Ip": "192.0.2.2", "Port": 443, "Protocol": "DoH"},
        {"Ip": "192.0.2.3", "Port": 0, "Protocol": "Do53"},
        {"Ip": "192.0.2.4", "Port": 8443, "Protocol": "DoH"},
    ]


@pytest.mark.parametrize("check_mode", [False, True])
def test_updating_rule_with_a_target_change_returns_the_complete_update_response(check_mode):
    # Live, UpdateResolverRule returns the rule COMPLETE, so a real run returns COMPLETE even without a wait.
    client = Mock()
    updated = existing_rule(TargetIps=[{"Ip": "192.0.2.2", "Port": 53, "Protocol": "Do53"}])
    client.update_resolver_rule.return_value = {"ResolverRule": updated}
    target = {"ip": "192.0.2.2", "ipv6": None, "port": None, "protocol": None, "server_name_indication": None}
    with (
        patch.object(
            plugin, "get_resolver_rule_by_name", side_effect=[existing_rule(Status="UPDATING"), existing_rule()]
        ),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        patch.object(plugin, "wait_for_resolver_rule_status") as wait,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, FakeModule(rule_params(target_ips=[target]), check_mode=check_mode))

    assert result.value.values["changed"] is True
    assert result.value.values["resolver_rule"]["status"] == "COMPLETE"
    assert result.value.values["resolver_rule"]["target_ips"] == [{"ip": "192.0.2.2", "port": 53, "protocol": "Do53"}]
    assert wait.call_count == (0 if check_mode else 1)
    assert client.update_resolver_rule.call_count == (0 if check_mode else 1)


def doh_target(ip):
    return {"ip": ip, "ipv6": None, "port": None, "protocol": "DoH", "server_name_indication": None}


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("current", [None, existing_rule()])
def test_doh_target_without_a_port_returns_the_port_aws_stores(check_mode, current):
    client = Mock()
    stored = dict(created_rule(), TargetIps=[{"Ip": "192.0.2.2", "Port": 443, "Protocol": "DoH"}])
    client.create_resolver_rule.return_value = {"ResolverRule": stored}
    client.update_resolver_rule.return_value = {"ResolverRule": stored}
    module = FakeModule(rule_params(target_ips=[doh_target("192.0.2.2")]), check_mode=check_mode)
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=current),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    assert result.value.values["changed"] is True
    assert result.value.values["resolver_rule"]["target_ips"] == [{"ip": "192.0.2.2", "port": 443, "protocol": "DoH"}]
    if check_mode:
        assert client.mock_calls == []
    else:
        request = client.create_resolver_rule if current is None else client.update_resolver_rule
        request.assert_called_once()


def empty_sni_target(**overrides):
    target = {"ip": "192.0.2.1", "ipv6": None, "port": None, "protocol": None, "server_name_indication": ""}
    target.update(overrides)
    return target


@pytest.mark.parametrize("check_mode", [False, True])
def test_empty_server_name_indication_matches_a_target_without_one(check_mode):
    # AWS stores an empty server name indication as no value.
    client = Mock()
    module = FakeModule(rule_params(target_ips=[empty_sni_target()]), check_mode=check_mode)
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=existing_rule()),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    assert result.value.values["changed"] is False
    assert result.value.values["resolver_rule"]["target_ips"] == [{"ip": "192.0.2.1", "port": 53, "protocol": "Do53"}]
    assert not client.mock_calls


@pytest.mark.parametrize("check_mode", [False, True])
def test_empty_server_name_indication_clears_a_stored_one(check_mode):
    client = Mock()
    stored = {"Ip": "192.0.2.1", "Port": 443, "Protocol": "DoH", "ServerNameIndication": "dns.example.com"}
    cleared = {"Ip": "192.0.2.1", "Port": 443, "Protocol": "DoH"}
    client.update_resolver_rule.return_value = {"ResolverRule": existing_rule(TargetIps=[cleared])}
    module = FakeModule(rule_params(target_ips=[empty_sni_target(port=443, protocol="DoH")]), check_mode=check_mode)
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=existing_rule(TargetIps=[stored])),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    assert result.value.values["changed"] is True
    assert result.value.values["resolver_rule"]["target_ips"] == [{"ip": "192.0.2.1", "port": 443, "protocol": "DoH"}]
    if check_mode:
        client.update_resolver_rule.assert_not_called()
    else:
        client.update_resolver_rule.assert_called_once_with(
            Config={
                "Name": "main",
                "ResolverEndpointId": "rslvr-out-1",
                "TargetIps": [dict(cleared, ServerNameIndication="")],
            },
            ResolverRuleId="rslvr-rr-1",
            aws_retry=True,
        )


@pytest.mark.parametrize("check_mode", [False, True])
def test_create_with_an_empty_server_name_indication_returns_the_stored_target(check_mode):
    client = Mock()
    client.create_resolver_rule.return_value = {"ResolverRule": created_rule()}
    module = FakeModule(rule_params(target_ips=[empty_sni_target()]), check_mode=check_mode)
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=None),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    assert result.value.values["changed"] is True
    assert result.value.values["resolver_rule"]["target_ips"] == [{"ip": "192.0.2.1", "port": 53, "protocol": "Do53"}]
    if check_mode:
        client.create_resolver_rule.assert_not_called()
    else:
        assert client.create_resolver_rule.call_args.kwargs["TargetIps"] == [
            {"Ip": "192.0.2.1", "ServerNameIndication": ""}
        ]


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("wait", [False, True])
def test_create_without_tags_returns_tags_only_when_waiting(check_mode, wait):
    client = Mock()
    client.create_resolver_rule.return_value = {"ResolverRule": created_rule()}
    module = FakeModule(rule_params(wait=wait), check_mode=check_mode)
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=None),
        patch.object(plugin, "wait_for_resolver_rule_status", return_value=created_rule()),
        patch.object(route53_resolver_utils, "query_list", return_value=[]),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module)

    rule = result.value.values["resolver_rule"]
    assert result.value.values["changed"] is True
    assert client.create_resolver_rule.call_count == (0 if check_mode else 1)
    if wait:
        assert rule["tags"] == {}
    else:
        assert "tags" not in rule


@pytest.mark.parametrize("wait", [False, True])
def test_check_mode_create_predicts_the_status_a_real_run_returns(wait):
    # Live, CreateResolverRule returns the new rule COMPLETE and NOT_SHARED, and a waited create reads the same.
    results = {}
    for check_mode in (False, True):
        client = Mock()
        client.create_resolver_rule.return_value = {"ResolverRule": created_rule()}
        with (
            patch.object(plugin, "get_resolver_rule_by_name", return_value=None),
            patch.object(plugin, "wait_for_resolver_rule_status", return_value=created_rule()) as wait_for_status,
            patch.object(route53_resolver_utils, "query_list", return_value=[]),
            pytest.raises(ModuleExit) as result,
        ):
            plugin.ensure_present(client, FakeModule(rule_params(wait=wait), check_mode=check_mode))

        assert result.value.values["changed"] is True
        assert client.create_resolver_rule.call_count == (0 if check_mode else 1)
        assert wait_for_status.call_count == (1 if wait and not check_mode else 0)
        results[check_mode] = result.value.values["resolver_rule"]

    for field, expected in (("share_status", "NOT_SHARED"), ("status", "COMPLETE")):
        assert results[True][field] == results[False][field] == expected


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize(
    "tags", [{"Team": "R&D"}, {"Team": "a,b"}, {"Team#1": "x"}], ids=["ampersand", "comma", "hash-key"]
)
def test_tag_characters_aws_rejects_fail_before_aws(check_mode, tags):
    # Route 53 Resolver TagResource rejects these with InvalidParameterException (live), which an update reaches only
    # after UpdateResolverRule and the removal of purged tags.
    module = FakeModule(rule_params(tags=tags), check_mode=check_mode)
    module.client = Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values == {
        "msg": "tag keys and values must contain only letters, numbers, spaces, and _ . : / = + - @"
    }
    module.client.assert_not_called()


def test_tags_with_characters_aws_accepts_reach_aws():
    # Route 53 Resolver TagResource accepts these (live).
    module = FakeModule(rule_params(tags={"Team": "a b_.:/=+-@é1", "日本": "٣²"}))
    module.client = Mock(side_effect=ModuleInitialized)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        pytest.raises(ModuleInitialized),
    ):
        plugin.main()

    module.client.assert_called_once()


def test_create_fails_cleanly_when_the_rule_is_gone_after_waiting():
    client = Mock(
        create_resolver_rule=Mock(return_value={"ResolverRule": existing_rule(Status="UPDATING")}),
        get_resolver_rule=Mock(
            side_effect=ClientError(
                {"Error": {"Code": "ResourceNotFoundException", "Message": "gone"}}, "GetResolverRule"
            )
        ),
    )
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=None),
        patch.object(plugin, "custom_waiter"),
        patch.object(plugin, "run_waiter"),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, FakeModule(rule_params(wait=True)))

    assert raised.value.values["changed"] is True
    assert raised.value.values["msg"] == "AWS Route53 Resolver did not return the created rule main"


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("key", ["aws:owner", "AWS:owner", "Aws:owner"])
def test_reserved_tag_key_fails_before_updating_the_rule(key, check_mode):
    client = Mock()
    module = FakeModule(
        rule_params(
            purge_tags=True,
            tags={key: "me"},
            target_ips=[
                {"ip": "192.0.2.2", "ipv6": None, "port": None, "protocol": None, "server_name_indication": None}
            ],
        ),
        check_mode=check_mode,
    )
    with (
        patch.object(
            plugin, "get_resolver_rule_by_name", return_value=existing_rule(Tags=[{"Key": "old", "Value": "x"}])
        ),
        patch.object(plugin, "resolver_resource_with_tags", side_effect=lambda *args, **kwargs: args[2]),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["msg"] == "tag keys beginning with aws: are reserved and cannot be set"
    assert raised.value.values.get("changed", False) is False
    client.update_resolver_rule.assert_not_called()
    client.untag_resource.assert_not_called()
    client.tag_resource.assert_not_called()


def test_reserved_tag_key_is_left_to_aws_on_a_new_rule():
    client = Mock()
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=None),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, FakeModule(rule_params(tags={"aws:owner": "me"}), check_mode=True))

    assert raised.value.values["changed"] is True


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("found", [True, False])
def test_absent_deletes_an_existing_rule_only_in_a_real_run(found, check_mode):
    client = Mock()
    module = FakeModule(rule_params(state="absent"), check_mode=check_mode)
    with (
        patch.object(plugin, "get_resolver_rule_by_name", return_value=existing_rule() if found else None),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values == {"changed": found, "name": "main", "state": "absent"}
    if found and not check_mode:
        assert client.mock_calls == [call.delete_resolver_rule(ResolverRuleId="rslvr-rr-1", aws_retry=True)]
    else:
        assert client.mock_calls == []


def test_rule_lookup_filters_by_name_and_fails_on_duplicates():
    client = Mock()
    module = FakeModule(rule_params(state="absent"))
    listed = [existing_rule(Id="rslvr-rr-1-b"), existing_rule(Id="rslvr-rr-1-a")]
    with (
        patch.object(plugin, "query_list", return_value=listed) as query,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.get_resolver_rule_by_name(client, module)

    query.assert_called_once_with(
        module,
        client,
        "list_resolver_rules",
        "ResolverRules",
        "Unable to list AWS Route53 Resolver rules",
        Filters=[{"Name": "Name", "Values": ["main"]}],
    )
    assert raised.value.values == {
        "msg": "Multiple AWS Route53 Resolver rules are named main: rslvr-rr-1-a, rslvr-rr-1-b",
    }
