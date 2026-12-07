from unittest.mock import Mock, patch

import pytest
from botocore.exceptions import ClientError

from ansible_collections.linuxhq.aws.plugins.modules import service_quota_info as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
)


def run(module):
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    return raised.value.values


def test_module_contract():
    captured = assert_module_contract(plugin)

    assert captured["argument_spec"]["quota_code"]["required"] is True


def test_documented_returns_cover_the_sdk_shape():
    assert_documents_shape(documented_returns(plugin)["quota"]["contains"], "service-quotas", "ServiceQuota")


def test_missing_adjusted_and_default_quota_returns_empty():
    missing = ClientError({"Error": {"Code": "NoSuchResourceException", "Message": "gone"}}, "GetServiceQuota")
    client = Mock()
    client.get_service_quota.side_effect = missing
    client.get_aws_default_service_quota.side_effect = missing
    result = run(FakeModule({"context_id": None, "quota_code": "L-1", "service_code": "ec2"}, client=client))

    assert result["quota"] == {}


def test_empty_context_id_fails_before_any_aws_call():
    # An empty context ID would otherwise return the account-level quota for a resource-level lookup.
    client = Mock()
    module = FakeModule({"context_id": "", "quota_code": "L-1", "service_code": "ec2"}, client=client)
    module.client = Mock(return_value=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require_client_methods,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values == {"msg": "context_id must not be empty"}
    module.client.assert_not_called()
    require_client_methods.assert_not_called()


def test_context_without_applied_value_returns_the_resource_scope_quota():
    missing = ClientError({"Error": {"Code": "NoSuchResourceException", "Message": "gone"}}, "GetServiceQuota")
    fallback = {"Value": 25.0, "QuotaContext": {"ContextScope": "RESOURCE", "ContextId": "*"}}
    client = Mock()
    client.get_service_quota.side_effect = [missing, {"Quota": fallback}]
    result = run(FakeModule({"context_id": "arn:context", "quota_code": "L-1", "service_code": "ec2"}, client=client))

    assert result["quota"] == {"value": 25.0, "quota_context": {"context_scope": "RESOURCE", "context_id": "*"}}
    assert client.get_service_quota.call_args_list[0].kwargs["ContextId"] == "arn:context"
    client.get_aws_default_service_quota.assert_not_called()
