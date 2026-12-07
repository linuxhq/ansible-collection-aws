from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.module_utils import sdk, wait
from ansible_collections.linuxhq.aws.plugins.modules import ssm_send_command as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    assert_documents_shape,
    assert_module_contract,
    assert_module_rejects,
    documented_returns,
)


def send_params(**overrides):
    params = {
        "comment": None,
        "document_name": "AWS-RunShellScript",
        "instance_ids": ["i-1"],
        "max_concurrency": None,
        "max_errors": None,
        "parameters": {},
        "targets": None,
        "timeout_seconds": None,
        "wait": False,
        "wait_delay": 1,
        "wait_timeout": 10,
    }
    params.update(overrides)
    return params


@contextmanager
def patch_time(*monotonic_values):
    mocked_time = SimpleNamespace(
        monotonic=Mock(side_effect=monotonic_values),
        sleep=Mock(),
    )
    # wait_deadline reads the clock through module_utils.wait, so both share one mocked clock.
    with patch.object(plugin, "time", mocked_time), patch.object(wait, "time", mocked_time):
        yield mocked_time


def run(module, **require_client_methods):
    """Run main() with module; return the module result and the require_client_methods mock."""
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods", **require_client_methods) as require,
        pytest.raises((ModuleExit, ModuleFail)) as raised,
    ):
        plugin.main()

    return raised.value, require


def test_equivalent_targets_are_sent_once():
    client = Mock(send_command=Mock(return_value={"Command": {"CommandId": "command-1", "Status": "Pending"}}))
    module = FakeModule(
        send_params(
            instance_ids=None,
            targets=[{"key": "tag:Role", "values": ["web", "web"]}, {"key": "tag:Role", "values": ["web"]}],
        ),
        client=client,
    )
    result = run(module)[0]

    assert isinstance(result, ModuleExit)
    assert client.send_command.call_args.kwargs["Targets"] == [{"Key": "tag:Role", "Values": ["web"]}]


def test_module_contract():
    options = assert_module_contract(plugin)
    # Modules return provider data unmodified; callers set task-level no_log for secret parameters.
    assert "no_log" not in options["argument_spec"]["parameters"]


def test_documented_returns_cover_the_sdk_shape():
    # The command and its invocations are returned from SendCommand and ListCommandInvocations with every member AWS
    # sends.
    returns = documented_returns(plugin)
    assert_documents_shape(returns["command"]["contains"], "ssm", "Command")
    assert_documents_shape(returns["command_invocations"]["contains"], "ssm", "CommandInvocation")


def test_command_normalization_preserves_compatible_request_keys():
    assert plugin.normalize_command(
        {
            "CommandId": "command-1",
            "Parameters": {"commands": ["echo test"]},
            "Status": "Success",
            "Targets": [{"Key": "InstanceIds", "Values": ["i-1"]}],
        }
    ) == {
        "command_id": "command-1",
        "parameters": {"commands": ["echo test"]},
        "status": "Success",
        "targets": [{"Key": "InstanceIds", "Values": ["i-1"]}],
    }


def test_empty_instance_ids_and_targets_are_rejected():
    assert_module_rejects(
        plugin,
        send_params(instance_ids=[], targets=[]),
        "instance_ids or targets must contain at least one entry",
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"document_name": " "},
        {"instance_ids": [" "]},
        {"instance_ids": [f"i-{index}" for index in range(51)]},
        {"instance_ids": None, "targets": [{"key": " ", "values": ["i-1"]}]},
        {"instance_ids": None, "targets": [{"key": f"tag:Role{index}", "values": ["web"]} for index in range(6)]},
        {"max_concurrency": ""},
        {"max_errors": " "},
        {"parameters": {"commands": "uptime"}},
        {"timeout_seconds": 29},
    ],
    ids=[
        "document-name",
        "instance-id",
        "instance-count",
        "target-key",
        "target-count",
        "concurrency",
        "errors",
        "parameters",
        "timeout",
    ],
)
def test_check_mode_leaves_send_command_validation_to_aws(overrides):
    module = FakeModule(send_params(**overrides), check_mode=True)
    module.client = Mock()
    result = run(module)[0]

    assert isinstance(result, ModuleExit)
    assert result.values == {"changed": True}


def test_wait_returns_terminal_command_and_invocations():
    client = Mock()
    client.send_command.return_value = {"Command": {"CommandId": "command-1", "Status": "Pending"}}
    module = FakeModule(
        send_params(instance_ids=["i-1", "i-1"], parameters={"commands": ["true"]}, wait=True), client=client
    )
    with (
        patch_time(0, 1),
        patch.object(
            sdk,
            "paginated_query_with_retries",
            side_effect=[
                {"Commands": [{"CommandId": "command-1", "Status": "Success", "TargetCount": 1}]},
                {"CommandInvocations": [{"InstanceId": "i-1", "Status": "Success"}]},
            ],
        ),
    ):
        result = run(module)[0]

    assert isinstance(result, ModuleExit)
    assert result.values["status"] == "Success"
    assert result.values["command_invocations"] == [{"instance_id": "i-1", "status": "Success"}]
    assert client.send_command.call_args.kwargs["InstanceIds"] == ["i-1"]
    assert "Targets" not in client.send_command.call_args.kwargs


def test_successful_command_without_matched_targets_warns():
    client = Mock(send_command=Mock(return_value={"Command": {"CommandId": "command-1", "Status": "Pending"}}))
    module = FakeModule(send_params(wait=True), client=client)
    module.warn = Mock()
    with (
        patch_time(0, 1),
        patch.object(
            sdk,
            "paginated_query_with_retries",
            side_effect=[
                {"Commands": [{"CommandId": "command-1", "Status": "Success", "TargetCount": 0}]},
                {"CommandInvocations": []},
            ],
        ),
    ):
        result = run(module)[0]

    assert isinstance(result, ModuleExit)
    assert result.values["command"]["target_count"] == 0
    module.warn.assert_called_once()


def test_failed_command_is_not_hidden_by_successful_invocations():
    client = Mock(send_command=Mock(return_value={"Command": {"CommandId": "command-1", "Status": "Pending"}}))
    module = FakeModule(send_params(wait=True), client=client)
    with (
        patch_time(0, 1),
        patch.object(
            sdk,
            "paginated_query_with_retries",
            side_effect=[
                {"Commands": [{"CommandId": "command-1", "Status": "Failed", "TargetCount": 1}]},
                {"CommandInvocations": [{"InstanceId": "i-1", "Status": "Success"}]},
            ],
        ),
    ):
        result = run(module)[0]

    assert isinstance(result, ModuleFail)
    assert result.values["status"] == "Failed"


@pytest.mark.parametrize("status", ["Cancelled", "Failed", "TimedOut"])
def test_unsuccessful_command_without_invocations_fails(status):
    client = Mock(send_command=Mock(return_value={"Command": {"CommandId": "command-1", "Status": "Pending"}}))
    module = FakeModule(send_params(wait=True), client=client)
    with (
        patch_time(0, 1),
        patch.object(
            sdk,
            "paginated_query_with_retries",
            side_effect=[
                {"Commands": [{"CommandId": "command-1", "Status": status, "TargetCount": 0}]},
                {"CommandInvocations": []},
            ],
        ),
    ):
        result = run(module)[0]

    assert isinstance(result, ModuleFail)
    assert result.values == {
        "changed": True,
        "msg": "AWS Systems Manager command command-1 did not complete successfully",
        "command": {"command_id": "command-1", "status": status, "target_count": 0},
        "command_id": "command-1",
        "command_invocations": [],
        "status": status,
    }


def test_check_mode_checks_client_capabilities_without_sending():
    client = Mock()
    module = FakeModule(send_params(), check_mode=True, client=client)
    module.client = Mock(return_value=client)
    result, require = run(module)

    assert isinstance(result, ModuleExit)
    assert result.values["changed"]
    module.client.assert_called_once()
    require.assert_called_once()
    client.send_command.assert_not_called()


def test_client_methods_are_checked_before_sending():
    calls = []
    client = Mock(
        send_command=Mock(
            side_effect=lambda **kwargs: calls.append("send_command")
            or {"Command": {"CommandId": "command-1", "Status": "Pending"}}
        )
    )
    module = FakeModule(send_params(), client=client)
    result = run(module, side_effect=lambda *args, **kwargs: calls.append("require_client_methods"))[0]

    assert isinstance(result, ModuleExit)
    assert calls == ["require_client_methods", "send_command"]


def test_timeout_before_first_poll_returns_empty_invocations():
    client = Mock(send_command=Mock(return_value={"Command": {"CommandId": "command-1", "Status": "Pending"}}))
    module = FakeModule(send_params(wait=True), client=client)
    with patch_time(0, 11):
        result = run(module)[0]

    assert isinstance(result, ModuleFail)
    assert result.values["command_invocations"] == []
    assert result.values["status"] == "Pending"
    assert result.values["msg"] == "Timed out waiting for AWS Systems Manager command command-1"


def test_wait_sleep_is_bounded_by_remaining_timeout():
    client = Mock(send_command=Mock(return_value={"Command": {"CommandId": "command-1", "Status": "Pending"}}))
    module = FakeModule(send_params(wait=True, wait_delay=5, wait_timeout=10), client=client)
    with (
        patch_time(0, 9, 9.75, 10) as mocked_time,
        patch.object(
            sdk,
            "paginated_query_with_retries",
            side_effect=[
                {"Commands": [{"CommandId": "command-1", "Status": "Pending", "TargetCount": 1}]},
                {"CommandInvocations": []},
            ],
        ),
    ):
        result = run(module)[0]

    assert isinstance(result, ModuleFail)
    mocked_time.sleep.assert_called_once_with(0.25)


def test_rate_controls_and_empty_parameter_lists_are_sent_unchanged():
    client = Mock(send_command=Mock(return_value={"Command": {"CommandId": "command-1", "Status": "Pending"}}))
    module = FakeModule(
        send_params(max_concurrency="10%", max_errors="0", parameters={"commands": [], "workingDirectory": [""]}),
        client=client,
    )
    result = run(module)[0]

    assert isinstance(result, ModuleExit)
    assert result.values["changed"]
    client.send_command.assert_called_once_with(
        DocumentName="AWS-RunShellScript",
        InstanceIds=["i-1"],
        MaxConcurrency="10%",
        MaxErrors="0",
        Parameters={"commands": [], "workingDirectory": [""]},
        aws_retry=True,
    )


def test_ssm_wait_tolerates_initially_invisible_command():
    client = Mock()
    client.send_command.return_value = {"Command": {"CommandId": "command-1", "Status": "Pending"}}
    module = FakeModule(send_params(wait=True), client=client)
    responses = [
        {"Commands": []},
        {"Commands": [{"CommandId": "command-1", "Status": "Success", "TargetCount": 1}]},
        {"CommandInvocations": [{"InstanceId": "i-1", "Status": "Success"}]},
    ]
    with (
        patch.object(sdk, "paginated_query_with_retries", side_effect=responses) as query,
        patch_time(0, 1, 2, 3) as mocked_time,
    ):
        result = run(module)[0]

    assert isinstance(result, ModuleExit)
    client.send_command.assert_called_once()
    # Invocations are listed only once the command is visible; the first poll finds no command and sleeps once.
    assert [call.args[1] for call in query.call_args_list] == [
        "list_commands",
        "list_commands",
        "list_command_invocations",
    ]
    mocked_time.sleep.assert_called_once()


def test_ssm_invisible_command_still_times_out():
    client = Mock()
    client.send_command.return_value = {"Command": {"CommandId": "command-1", "Status": "Pending"}}
    module = FakeModule(send_params(wait=True), client=client)
    with (
        patch.object(
            sdk,
            "paginated_query_with_retries",
            side_effect=[{"Commands": []}],
        ) as query,
        patch_time(0, 1, 2, 11),
    ):
        result = run(module)[0]

    assert isinstance(result, ModuleFail)
    # Invocations of a command that never became visible are not listed.
    assert [call.args[1] for call in query.call_args_list] == ["list_commands"]

    assert result.values["msg"] == "Timed out waiting for AWS Systems Manager command command-1"
    assert result.values["changed"] is True
    client.send_command.assert_called_once()


SUCCESS_1 = {"CommandId": "command-1", "InstanceId": "i-1", "Status": "Success"}
SUCCESS_2 = {"CommandId": "command-1", "InstanceId": "i-2", "Status": "Success"}
FAILED_2 = {"CommandId": "command-1", "InstanceId": "i-2", "Status": "Failed"}


@pytest.mark.parametrize(
    ("first_invocations", "final_invocations", "max_errors", "outcome"),
    [
        # Run Command can list no invocations yet while targets exist.
        ([], [SUCCESS_1, SUCCESS_2], None, ModuleExit),
        # AWS can expose an invocation before populating its status.
        ([SUCCESS_1, {"CommandId": "command-1", "InstanceId": "i-2"}], [SUCCESS_1, SUCCESS_2], None, ModuleExit),
        # Invocations for fewer instances than the target count, even repeated, are polled again; max_errors does not
        # hide the failed invocation.
        ([SUCCESS_1], [SUCCESS_1, FAILED_2], "2", ModuleFail),
        ([SUCCESS_1, SUCCESS_1], [SUCCESS_1, FAILED_2], "2", ModuleFail),
    ],
    ids=["no-invocations", "invocation-without-status", "one-target-reported", "one-target-reported-twice"],
)
def test_wait_polls_again_until_every_target_invocation_is_terminal(
    first_invocations, final_invocations, max_errors, outcome
):
    command = {
        "CommandId": "command-1",
        "Status": "Success",
        "TargetCount": 2,
        "CompletedCount": 2,
        "ErrorCount": 1 if outcome is ModuleFail else 0,
    }
    client = Mock(send_command=Mock(return_value={"Command": {"CommandId": "command-1", "Status": "Pending"}}))
    module = FakeModule(send_params(instance_ids=["i-1", "i-2"], max_errors=max_errors, wait=True), client=client)
    with (
        patch_time(0, 1, 2, 3),
        patch.object(
            sdk,
            "paginated_query_with_retries",
            side_effect=[
                {"Commands": [command]},
                {"CommandInvocations": first_invocations},
                {"Commands": [command]},
                {"CommandInvocations": final_invocations},
            ],
        ) as query,
    ):
        result = run(module)[0]

    assert isinstance(result, outcome)
    assert query.call_count == 4
    assert len(result.values["command_invocations"]) == 2
    if outcome is ModuleFail:
        assert "did not complete successfully" in result.values["msg"]
    else:
        assert result.values["command_invocations"] == [
            {"command_id": "command-1", "instance_id": "i-1", "status": "Success"},
            {"command_id": "command-1", "instance_id": "i-2", "status": "Success"},
        ]
