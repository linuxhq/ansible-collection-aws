from unittest.mock import Mock, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.modules import ec2_flow_log_info as plugin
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
    assert options["argument_spec"]["resource_ids"]["elements"] == "str"


def test_documented_returns_cover_the_sdk_shape():
    assert_documents_shape(documented_returns(plugin)["flow_logs"]["contains"], "ec2", "FlowLog")


def test_flow_log_ids_are_sent_to_aws():
    module = FakeModule(
        {
            "filters": None,
            "flow_log_ids": ["fl-1", "fl-1"],
            "resource_ids": None,
        },
        client=Mock(),
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "query_list", return_value=[]) as query,
        pytest.raises(ModuleExit),
    ):
        plugin.main()

    assert require.call_args.args[3] == {"describe_flow_logs": ("FlowLogIds", "NextToken")}
    assert query.call_args.kwargs["FlowLogIds"] == ["fl-1"]


def test_flow_log_ids_and_resource_ids_are_batched():
    flow_log_ids = [f"fl-{index}" for index in range(101)]
    resource_ids = [f"vpc-{index}" for index in range(201)]
    module = FakeModule(
        {"filters": {"traffic-type": "ALL"}, "flow_log_ids": flow_log_ids, "resource_ids": resource_ids},
        client=Mock(),
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(
            plugin,
            "query_list",
            # Each request matches a distinct flow log, so every batch's result is returned.
            side_effect=lambda *args, **kwargs: [
                {"FlowLogId": f"{kwargs['FlowLogIds'][0]}-{kwargs['Filter'][1]['Values'][0]}"}
            ],
        ) as query,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert require.call_args.args[3] == {"describe_flow_logs": ("FlowLogIds", "Filter", "NextToken")}
    requests = [call.kwargs for call in query.call_args_list]
    # The traffic-type value counts toward the 200 filter values; flow log IDs do not.
    assert [(len(request["FlowLogIds"]), len(request["Filter"][1]["Values"])) for request in requests] == [
        (100, 199),
        (100, 2),
        (1, 199),
        (1, 2),
    ]
    assert all(request["Filter"][0] == {"Name": "traffic-type", "Values": ["ALL"]} for request in requests)
    assert [flow_log["flow_log_id"] for flow_log in raised.value.values["flow_logs"]] == [
        "fl-0-vpc-0",
        "fl-0-vpc-199",
        "fl-100-vpc-0",
        "fl-100-vpc-199",
    ]


def test_resource_ids_fail_when_filters_leave_no_room():
    module = FakeModule(
        {
            "filters": {"traffic-type": [str(index) for index in range(200)]},
            "flow_log_ids": None,
            "resource_ids": ["vpc-1"],
        },
        client=Mock(),
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "query_list") as query,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert "at most 200 filter values" in raised.value.values["msg"]
    assert "resource_ids" in raised.value.values["msg"]
    query.assert_not_called()
