import json
from unittest.mock import ANY, Mock, call, patch

import pytest
from botocore.exceptions import ClientError

from ansible_collections.linuxhq.aws.plugins.module_utils import wait as wait_utils
from ansible_collections.linuxhq.aws.plugins.modules import ssm_document as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    ModuleInitialized,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
)


def params(**overrides):
    values = {
        "content": {"schemaVersion": "2.2"},
        "document_type": "Command",
        "document_version": "$LATEST",
        "force": False,
        "name": "example",
        "purge_tags": True,
        "state": "present",
        "tags": None,
        "wait": True,
        "wait_delay": 5,
        "wait_timeout": 300,
    }
    values.update(overrides)
    return values


def document(content, **overrides):
    values = {"Content": json.dumps(content), "DocumentType": "Command", "DocumentVersion": "1", "Name": "example"}
    values.update(overrides)
    return values


def described(document_format="JSON", **overrides):
    values = {"DocumentFormat": document_format, "Name": "example", "Status": "Active"}
    values.update(overrides)
    return values


def described_document(current, default_version=None):
    """Describe current, as DescribeDocument does, with its tags and the document's default version."""
    return described(
        DefaultVersion=default_version or current["DocumentVersion"],
        DocumentVersion=current["DocumentVersion"],
        Tags=current.get("Tags", []),
    )


def run_present(client, module, documents, description=None):
    """Run ensure_present with get_document returning each document in turn and waits patched out.

    Without a description, the first document read is described as the default version, with its tags.
    """
    if description is None and not callable(documents) and documents[0] is not None:
        description = described_document(documents[0])

    reads = documents if callable(documents) else Mock(side_effect=list(documents))
    with (
        patch.object(
            plugin,
            "describe_ssm_document",
            **({"side_effect": description} if isinstance(description, list) else {"return_value": description}),
        ),
        patch.object(plugin, "get_document", side_effect=reads) as get_document,
        patch.object(plugin, "wait_for_document") as wait_for_document,
        pytest.raises((ModuleExit, ModuleFail)) as raised,
    ):
        plugin.ensure_present(client, module)

    return raised.value, wait_for_document, get_document


def run_absent(client, module, current):
    with (
        patch.object(plugin, "describe_ssm_document", return_value=current),
        patch.object(plugin, "wait_for_document") as wait_for_document,
        pytest.raises((ModuleExit, ModuleFail)) as raised,
    ):
        plugin.ensure_absent(client, module)

    return raised.value, wait_for_document


def test_module_contract():
    captured = assert_module_contract(plugin)

    spec = captured["argument_spec"]
    assert captured["required_if"] == [("state", "present", ["content", "document_type"])]
    assert spec["force"]["default"] is False
    assert spec["wait"]["default"] is True


def test_documented_returns_cover_the_sdk_shape():
    # The document is the GetDocument response with every member AWS sends.
    assert_documents_shape(documented_returns(plugin)["document"]["contains"], "ssm", "GetDocumentResult")


def test_document_content_accepts_json_or_mapping():
    assert plugin.document_content({"Content": '{"schemaVersion":"2.2"}'}) == {"schemaVersion": "2.2"}
    content = {"schemaVersion": "2.2"}
    assert plugin.document_content({"Content": content}) is content


def test_content_is_sent_compared_and_returned_unchanged():
    content = {
        "schemaVersion": "2.2",
        "parameters": {"Message": {"type": "String", "default": "Hi"}, "message": {"type": "String"}},
        "mainSteps": [{"action": "aws:runShellScript", "name": "run", "inputs": {"runCommand": ["echo"]}}],
    }
    client = Mock()
    client.create_document.return_value = {"DocumentDescription": {"DocumentVersion": "1", "Name": "example"}}
    result, _wait, _get = run_present(client, FakeModule(params(content=content)), [None, document(content)])

    assert json.loads(client.create_document.call_args.kwargs["Content"]) == content
    assert result.values["document"]["content"] == content

    result, _wait, _get = run_present(
        Mock(), FakeModule(params(content=content)), [document(content), document(content)]
    )
    assert not result.values["changed"]


@pytest.mark.parametrize("check_mode", [False, True])
def test_create_with_empty_tags_returns_empty_tags(check_mode):
    # CreateDocument may omit Tags, and the module returns tags whenever O(tags) is set.
    content = {"schemaVersion": "2.2"}
    client = Mock()
    client.create_document.return_value = {"DocumentDescription": {"DocumentVersion": "1", "Name": "example"}}
    result, _wait, _get = run_present(
        client, FakeModule(params(content=content, tags={}), check_mode=check_mode), [None, document(content)]
    )

    assert result.values["document"]["tags"] == {}
    client.add_tags_to_resource.assert_not_called()


def test_snake_case_content_is_not_converted():
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "2"}}
    result, _wait, _get = run_present(
        client,
        FakeModule(params(content={"schema_version": "2.2"})),
        [document({"schemaVersion": "2.2"}), document({"schema_version": "2.2"}, DocumentVersion="2")],
    )

    assert result.values["changed"]
    assert client.update_document.call_args.kwargs["Content"] == '{"schema_version":"2.2"}'


def test_content_update_waits_for_the_new_version_before_promoting():
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "2"}}
    calls = Mock()
    client.update_document_default_version.side_effect = calls.promote
    module = FakeModule(params(wait=False))
    with (
        patch.object(plugin, "describe_ssm_document", return_value=None),
        patch.object(
            plugin,
            "get_document",
            side_effect=[document({"schemaVersion": "1.2"}), document({"schemaVersion": "2.2"}, DocumentVersion="2")],
        ),
        patch.object(plugin, "wait_for_document", side_effect=lambda *args, **kwargs: calls.wait(*args[2:])),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, module)

    assert raised.value.values["changed"]
    assert client.update_document.call_args.kwargs["Content"] == '{"schemaVersion":"2.2"}'
    assert calls.mock_calls == [
        call.wait("active", "2"),
        call.promote(DocumentVersion="2", Name="example", aws_retry=True),
    ]


def test_default_version_updates_latest_instead_of_the_older_default():
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "3"}}
    current = document({"schemaVersion": "1.2"})
    latest = dict(current, DocumentVersion="2")
    updated = document({"schemaVersion": "2.2"}, DocumentVersion="3")
    run_present(client, FakeModule(params(document_version="$DEFAULT")), [current, latest, updated])

    assert client.update_document.call_args.kwargs["DocumentVersion"] == "$LATEST"
    client.update_document_default_version.assert_called_once_with(DocumentVersion="3", Name="example", aws_retry=True)


def test_default_version_promotes_matching_latest_without_duplicate_update():
    client = Mock()
    current = document({"schemaVersion": "1.2"})
    latest = document({"schemaVersion": "2.2"}, DocumentVersion="2")
    run_present(client, FakeModule(params(document_version="$DEFAULT")), [current, latest, latest])

    client.update_document.assert_not_called()
    client.update_document_default_version.assert_called_once_with(DocumentVersion="2", Name="example", aws_retry=True)


def automation_content(flag):
    return {"schemaVersion": "0.3", "mainSteps": [{"inputs": {"InputPayload": {"flag": flag}}, "name": "run"}]}


@pytest.mark.parametrize(("stored", "requested"), [(1, True), (True, 1), (0, False), (False, 0)])
def test_boolean_and_number_content_values_differ(stored, requested):
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "2"}}
    current = document(automation_content(stored), DocumentType="Automation")
    updated = document(automation_content(requested), DocumentType="Automation", DocumentVersion="2")
    module = FakeModule(params(content=automation_content(requested), document_type="Automation"))
    result, _wait, _get = run_present(client, module, [current, updated])

    assert result.values["changed"]
    client.update_document.assert_called_once()
    assert json.loads(client.update_document.call_args.kwargs["Content"]) == automation_content(requested)
    assert result.values["document"]["content"]["mainSteps"][0]["inputs"]["InputPayload"]["flag"] is requested


@pytest.mark.parametrize("flag", [True, 1, 1.5])
def test_identical_boolean_and_number_content_is_unchanged(flag):
    client = Mock()
    current = document(automation_content(flag), DocumentType="Automation")
    module = FakeModule(params(content=automation_content(flag), document_type="Automation"))
    result, _wait, _get = run_present(client, module, [current, current])

    assert not result.values["changed"]
    client.update_document.assert_not_called()
    client.update_document_default_version.assert_not_called()


def test_integer_and_float_content_values_stay_equal():
    assert plugin.same_json({"a": [1, {"b": 2}]}, {"a": [1.0, {"b": 2.0}]})
    assert not plugin.same_json({"a": [1]}, {"a": [True]})
    assert not plugin.same_json({"a": 1}, {"a": 1, "b": 2})
    assert not plugin.same_json([1], [1, 2])


def test_default_version_does_not_promote_latest_differing_only_by_boolean_or_number():
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "3"}}
    current = document(automation_content(0), DocumentType="Automation")
    latest = document(automation_content(1), DocumentType="Automation", DocumentVersion="2")
    updated = document(automation_content(True), DocumentType="Automation", DocumentVersion="3")
    module = FakeModule(
        params(content=automation_content(True), document_type="Automation", document_version="$DEFAULT")
    )
    result, _wait, _get = run_present(client, module, [current, latest, updated])

    assert result.values["changed"]
    client.update_document.assert_called_once()
    assert client.update_document.call_args.kwargs["DocumentVersion"] == "$LATEST"
    client.update_document_default_version.assert_called_once_with(DocumentVersion="3", Name="example", aws_retry=True)


def test_default_version_waits_for_a_transitional_latest_before_promoting():
    client = Mock()
    current = document({"schemaVersion": "1.2"})
    creating = document({"schemaVersion": "2.2"}, DocumentVersion="2", Status="Creating")
    active = dict(creating, Status="Active")
    module = FakeModule(params(document_version="$DEFAULT"))
    _result, wait_for_document, get_document = run_present(client, module, [current, creating, active, active])

    wait_for_document.assert_called_once_with(client, module, "active", "2", fail_on_failed=False, deadline=ANY)
    assert get_document.call_args_list[2].kwargs["document_version"] == "$LATEST"
    client.update_document.assert_not_called()
    client.update_document_default_version.assert_called_once_with(DocumentVersion="2", Name="example", aws_retry=True)


def test_default_version_fails_on_a_failed_latest_with_the_requested_content():
    client = Mock()
    current = document({"schemaVersion": "1.2"})
    failed = document({"schemaVersion": "2.2"}, DocumentVersion="2", Status="Failed", StatusInformation="bad step")
    result, _wait, _get = run_present(client, FakeModule(params(document_version="$DEFAULT")), [current, failed])

    assert result.values["msg"] == "AWS Systems Manager document example failed: bad step"
    assert result.values["changed"] is False
    client.update_document.assert_not_called()
    client.update_document_default_version.assert_not_called()


def test_default_version_promotion_purges_tags_after_a_stale_refresh():
    client = Mock()
    current = document({"schemaVersion": "1.2"}, Tags=[{"Key": "Old", "Value": "1"}])
    latest = document({"schemaVersion": "2.2"}, DocumentVersion="2")
    result, _wait, _get = run_present(
        client,
        FakeModule(params(document_version="$DEFAULT", tags={"Name": "example"})),
        [current, latest, current],
    )

    client.update_document_default_version.assert_called_once_with(DocumentVersion="2", Name="example", aws_retry=True)
    client.remove_tags_from_resource.assert_called_once_with(
        ResourceType="Document", ResourceId="example", TagKeys=["Old"], aws_retry=True
    )
    assert result.values["document"]["tags"] == {"Name": "example"}


def test_get_document_reads_json():
    client = Mock()
    client.get_document.return_value = document({"schemaVersion": "2.2"}, ResponseMetadata={"RequestId": "1"})

    assert plugin.get_document(client, FakeModule(params())) == document({"schemaVersion": "2.2"})
    client.get_document.assert_called_once_with(
        DocumentFormat="JSON", DocumentVersion="$LATEST", Name="example", aws_retry=True
    )


def test_get_document_returns_none_for_a_missing_document():
    client = Mock()
    client.get_document.side_effect = ClientError(
        {"Error": {"Code": "InvalidDocument", "Message": "missing"}}, "GetDocument"
    )

    assert plugin.get_document(client, FakeModule(params())) is None


def test_update_refresh_reuses_tags_read_before_the_update():
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "2"}}
    current = document({"schemaVersion": "1.2"}, Tags=[{"Key": "Name", "Value": "example"}])
    updated = document({"schemaVersion": "2.2"}, DocumentVersion="2")
    result, _wait, _get = run_present(client, FakeModule(params(tags={"Name": "example"})), [current, updated])

    # The tags are read once, with the description, and the refreshed document keeps them.
    client.list_tags_for_resource.assert_not_called()
    assert result.values["document"]["tags"] == {"Name": "example"}
    client.add_tags_to_resource.assert_not_called()
    client.remove_tags_from_resource.assert_not_called()


@pytest.mark.parametrize("refreshed_content", [{"schemaVersion": "2.2"}, {"schemaVersion": "1.2"}])
def test_update_response_tags_do_not_replace_tags_read_before_the_update(refreshed_content):
    client = Mock()
    client.update_document.return_value = {
        "DocumentDescription": {"DocumentVersion": "2", "Name": "example", "Tags": [{"Key": "Stale", "Value": "1"}]}
    }
    current = document({"schemaVersion": "1.2"}, Tags=[{"Key": "Old", "Value": "1"}])
    refreshed = document(refreshed_content, DocumentVersion="2")
    result, _wait, _get = run_present(client, FakeModule(params(tags={"Name": "example"})), [current, refreshed])

    client.remove_tags_from_resource.assert_called_once_with(
        ResourceType="Document", ResourceId="example", TagKeys=["Old"], aws_retry=True
    )
    client.add_tags_to_resource.assert_called_once_with(
        ResourceType="Document", ResourceId="example", Tags=[{"Key": "Name", "Value": "example"}], aws_retry=True
    )
    assert result.values["document"]["tags"] == {"Name": "example"}


def test_update_response_tags_are_not_returned_when_tags_are_omitted():
    client = Mock()
    client.update_document.return_value = {
        "DocumentDescription": {"DocumentVersion": "2", "Name": "example", "Tags": [{"Key": "Stale", "Value": "1"}]}
    }
    current = document({"schemaVersion": "1.2"})
    refreshed = document({"schemaVersion": "2.2"}, DocumentVersion="2")
    result, _wait, _get = run_present(client, FakeModule(params()), [current, refreshed])

    assert "tags" not in result.values["document"]
    client.add_tags_to_resource.assert_not_called()
    client.remove_tags_from_resource.assert_not_called()


def test_update_result_ignores_stale_default_version_refresh():
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "2", "Name": "example"}}
    current = document({"schemaVersion": "1.2"})
    result, _wait, _get = run_present(
        client, FakeModule(params(document_version="$DEFAULT")), [current, current, current]
    )

    assert result.values["document"]["content"] == {"schemaVersion": "2.2"}
    assert result.values["document"]["document_version"] == "2"


def test_existing_document_type_is_immutable():
    client = Mock()
    result, _wait, _get = run_present(
        client, FakeModule(params(document_type="Session")), [document({"schemaVersion": "2.2"})]
    )

    assert result.values["msg"] == (
        "Unable to update AWS Systems Manager document example: document_type cannot be changed from Command to Session"
    )
    client.update_document.assert_not_called()


def test_new_document_serializes_content_and_tags_for_aws():
    client = Mock()
    client.create_document.return_value = {"DocumentDescription": {"DocumentVersion": "1", "Name": "example"}}
    result, wait_for_document, _get = run_present(client, FakeModule(params(tags={"Name": "example"})), [None, None])

    assert result.values["changed"]
    assert result.values["document"] == {
        "content": {"schemaVersion": "2.2"},
        "document_version": "1",
        "name": "example",
        "tags": {"Name": "example"},
    }
    client.create_document.assert_called_once_with(
        Content='{"schemaVersion":"2.2"}',
        DocumentFormat="JSON",
        DocumentType="Command",
        Name="example",
        Tags=[{"Key": "Name", "Value": "example"}],
        aws_retry=True,
    )
    assert wait_for_document.call_args.args[2:] == ("active", "1")


def test_new_document_does_not_wait_when_wait_is_disabled():
    client = Mock()
    client.create_document.return_value = {"DocumentDescription": {"DocumentVersion": "1", "Name": "example"}}
    _result, wait_for_document, _get = run_present(client, FakeModule(params(wait=False)), [None, None])

    wait_for_document.assert_not_called()


def test_deleting_document_is_waited_on_and_created_again():
    client = Mock()
    client.create_document.return_value = {"DocumentDescription": {"DocumentVersion": "1", "Name": "example"}}
    deleting = document({"schemaVersion": "2.2"}, Status="Deleting")
    result, wait_for_document, _get = run_present(client, FakeModule(params()), [deleting, None, None])

    assert result.values["changed"]
    assert wait_for_document.call_args_list[0].args[2:] == ("deleted",)
    client.create_document.assert_called_once()


@pytest.mark.parametrize("deleting", [False, True])
@pytest.mark.parametrize("wait", [False, True])
def test_check_mode_predicts_a_created_document_as_a_real_create_returns_it(wait, deleting):
    existing = [document({"schemaVersion": "2.2"}, Status="Deleting")] if deleting else []
    client = Mock()
    client.create_document.return_value = {"DocumentDescription": {"DocumentVersion": "1", "Name": "example"}}
    created = document({"schemaVersion": "2.2"}, DocumentFormat="JSON", Status="Active")
    real, _wait, _get = run_present(client, FakeModule(params(wait=wait)), existing + [None, created])
    check_client = Mock()
    predicted, check_wait, _get = run_present(
        check_client, FakeModule(params(wait=wait), check_mode=True), existing or [None]
    )

    expected = dict(real.values["document"])
    if not wait:
        # Without a wait, a real create returns whatever status AWS reports right after CreateDocument.
        del expected["status"]

    assert predicted.values == dict(real.values, document=expected)
    assert predicted.values["document"]["document_format"] == "JSON"
    assert predicted.values["document"]["document_version"] == "1"
    assert predicted.values["document"].get("status") == ("Active" if wait else None)
    # Check mode does not wait for a deleting document to be deleted.
    check_wait.assert_not_called()
    check_client.create_document.assert_not_called()


@pytest.mark.parametrize("status", ["Creating", "Updating"])
def test_transitional_document_is_waited_on_before_comparing(status):
    settling = document({"schemaVersion": "2.2"}, Status=status)
    active = document({"schemaVersion": "2.2"}, Status="Active")
    # The settled document is described again, for the tags and default version it has once it settles.
    descriptions = [
        described(DefaultVersion="1", DocumentVersion="1", Status=status, Tags=[]),
        described(DefaultVersion="1", DocumentVersion="1", Tags=[{"Key": "Name", "Value": "example"}]),
    ]
    result, wait_for_document, _get = run_present(
        Mock(), FakeModule(params(tags={"Name": "example"})), [settling, active, active], description=descriptions
    )

    assert not result.values["changed"]
    assert result.values["document"]["tags"] == {"Name": "example"}
    assert wait_for_document.call_args_list[0].args[2:] == ("active", "1")


def test_failed_document_with_the_requested_content_fails_with_status_information():
    failed = document({"schemaVersion": "2.2"}, Status="Failed", StatusInformation="Invalid step")
    result, _wait, _get = run_present(Mock(), FakeModule(params()), [failed])

    assert result.values["msg"] == "AWS Systems Manager document example failed: Invalid step"


def test_failed_document_with_new_content_is_updated():
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "2"}}
    failed = document({"schemaVersion": "1.2"}, Status="Failed")
    result, _wait, _get = run_present(
        client, FakeModule(params()), [failed, document({"schemaVersion": "2.2"}, DocumentVersion="2")]
    )

    assert result.values["changed"]
    client.update_document.assert_called_once()


@pytest.mark.parametrize("state", ["active", "deleted"])
def test_wait_message_names_the_target_state(state):
    module = FakeModule(params())
    with (
        patch.object(plugin, "custom_waiter") as custom_waiter,
        patch.object(plugin, "run_waiter", side_effect=ModuleFail({})) as run_waiter,
        pytest.raises(ModuleFail),
    ):
        plugin.wait_for_document(Mock(), module, state, "2" if state == "active" else None)

    assert custom_waiter.call_args.args[2] == f"document_{state}"
    assert run_waiter.call_args.args[2] == f"Unable to wait for AWS Systems Manager document example to become {state}"


def test_wait_fails_when_the_document_version_failed():
    client = Mock(describe_document=Mock(return_value={"Document": {"Status": "Failed", "StatusInformation": "Bad"}}))
    with patch.object(plugin, "custom_waiter"), patch.object(plugin, "run_waiter"), pytest.raises(ModuleFail) as raised:
        plugin.wait_for_document(client, FakeModule(params()), "active", "2")

    assert raised.value.values["msg"] == "AWS Systems Manager document example failed: Bad"
    client.describe_document.assert_called_once_with(Name="example", DocumentVersion="2", aws_retry=True)


def test_waiters_stop_on_terminal_states():
    active = {
        acceptor["expected"]: acceptor["state"]
        for acceptor in plugin.SSM_DOCUMENT_WAITER_MODEL_DATA["document_active"]["acceptors"]
    }
    deleted = {
        acceptor["expected"]: acceptor["state"]
        for acceptor in plugin.SSM_DOCUMENT_WAITER_MODEL_DATA["document_deleted"]["acceptors"]
    }

    # Botocore keeps polling a response no acceptor matches, so transitional statuses need no acceptor.
    assert active == {"Active": "success", "Failed": "success", "Deleting": "failure"}
    assert deleted == {"InvalidDocument": "success"}


@pytest.mark.parametrize("check_mode", [False, True])
def test_retry_recovers_failed_default_promotion(check_mode):
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "2"}}
    client.update_document_default_version.side_effect = [
        ClientError({"Error": {"Code": "InternalServerError", "Message": "failed"}}, "UpdateDocumentDefaultVersion"),
        {},
    ]
    module = FakeModule(params())
    old = document({"schemaVersion": "1.2"})
    latest = document({"schemaVersion": "2.2"}, DocumentVersion="2")
    run_present(client, module, lambda *args, **kwargs: old)

    module.check_mode = check_mode

    # The update of version 2 succeeded, but version 1 is still the default.
    result, _wait, _get = run_present(
        client, module, lambda *args, **kwargs: latest, description=described_document(latest, default_version="1")
    )

    assert client.update_document.call_count == 1
    assert client.update_document_default_version.call_count == (1 if check_mode else 2)
    assert result.values["changed"] is True
    if not check_mode:
        result, _wait, _get = run_present(
            client, module, lambda *args, **kwargs: latest, description=described_document(latest)
        )

        assert result.values["changed"] is False
        assert client.update_document_default_version.call_count == 2


def test_absent_tolerates_document_disappearing_during_delete():
    client = Mock()
    client.delete_document.side_effect = ClientError(
        {"Error": {"Code": "InvalidDocument", "Message": "gone"}}, "DeleteDocument"
    )
    result, _wait = run_absent(client, FakeModule(params(state="absent")), {"Name": "example"})

    assert result.values["changed"]


def test_absent_waits_for_deletion():
    client = Mock()
    result, wait_for_document = run_absent(client, FakeModule(params(state="absent")), {"Name": "example"})

    assert result.values["changed"]
    client.delete_document.assert_called_once_with(Name="example", aws_retry=True)
    assert wait_for_document.call_args.args[2:] == ("deleted",)


def test_absent_sends_force_when_requested():
    client = Mock()
    run_absent(client, FakeModule(params(state="absent", force=True, wait=False)), {"Name": "example"})

    client.delete_document.assert_called_once_with(Name="example", Force=True, aws_retry=True)


def test_absent_waits_on_a_document_already_deleting_without_deleting_again():
    client = Mock()
    result, wait_for_document = run_absent(
        client, FakeModule(params(state="absent")), {"Name": "example", "Status": "Deleting"}
    )

    assert not result.values["changed"]
    client.delete_document.assert_not_called()
    wait_for_document.assert_called_once()


def test_present_validates_bounds_for_internal_promotion_wait():
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=FakeModule(params(wait=False, wait_delay=0))),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert "wait_delay" in raised.value.values["msg"]


def test_transitional_document_that_ends_failed_is_replaced_with_new_content():
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "2"}}
    creating = document({"schemaVersion": "1.2"}, Status="Creating")
    failed = document({"schemaVersion": "1.2"}, Status="Failed", StatusInformation="Invalid step")
    updated = document({"schemaVersion": "2.2"}, DocumentVersion="2")
    result, wait_for_document, _get = run_present(client, FakeModule(params()), [creating, failed, updated])

    assert result.values["changed"]
    assert wait_for_document.call_args_list[0].args[2:] == ("active", "1")
    assert wait_for_document.call_args_list[0].kwargs["fail_on_failed"] is False
    client.update_document.assert_called_once()


def test_wait_without_fail_on_failed_does_not_inspect_the_status():
    client = Mock()
    with patch.object(plugin, "custom_waiter"), patch.object(plugin, "run_waiter"):
        plugin.wait_for_document(client, FakeModule(params()), "active", "2", fail_on_failed=False)

    client.describe_document.assert_not_called()


@pytest.mark.parametrize("changed", [False, True])
def test_wait_failures_report_whether_the_document_changed(changed):
    client = Mock(describe_document=Mock(return_value={"Document": {"Status": "Failed"}}))
    with (
        patch.object(plugin, "custom_waiter"),
        patch.object(plugin, "run_waiter") as run_waiter,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_document(client, FakeModule(params()), "active", "2", changed=changed)

    assert run_waiter.call_args.kwargs["changed"] is changed
    assert raised.value.values["changed"] is changed


def test_failure_after_create_reports_changed():
    client = Mock()
    client.create_document.return_value = {"DocumentDescription": {"DocumentVersion": "1"}}
    with (
        patch.object(plugin, "describe_ssm_document", return_value=None),
        patch.object(plugin, "get_document", return_value=None),
        patch.object(plugin, "custom_waiter"),
        patch.object(plugin, "run_waiter", side_effect=ModuleFail({})) as run_waiter,
        pytest.raises(ModuleFail),
    ):
        plugin.ensure_present(client, FakeModule(params()))

    assert run_waiter.call_args.kwargs["changed"] is True


def test_promotion_failure_after_update_reports_changed():
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "2"}}
    client.update_document_default_version.side_effect = ClientError(
        {"Error": {"Code": "InvalidDocumentOperation", "Message": "no"}}, "UpdateDocumentDefaultVersion"
    )
    result, _wait, _get = run_present(client, FakeModule(params()), [document({"schemaVersion": "1.2"})])

    assert result.values["changed"] is True
    assert result.values["msg"] == "Unable to set the default version of AWS Systems Manager document example"


def test_promotion_failure_without_update_reports_unchanged():
    client = Mock()
    client.update_document_default_version.side_effect = ClientError(
        {"Error": {"Code": "InvalidDocumentOperation", "Message": "no"}}, "UpdateDocumentDefaultVersion"
    )
    latest = document({"schemaVersion": "2.2"}, DocumentVersion="2")
    result, _wait, _get = run_present(
        client, FakeModule(params()), [latest], description=described_document(latest, default_version="1")
    )

    assert isinstance(result, ModuleFail)
    assert result.values["changed"] is False
    client.update_document_default_version.assert_called_once_with(DocumentVersion="2", Name="example", aws_retry=True)
    client.update_document.assert_not_called()


def test_tag_failure_after_update_reports_changed():
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "2"}}
    client.add_tags_to_resource.side_effect = ClientError(
        {"Error": {"Code": "InvalidResourceId", "Message": "no"}}, "AddTagsToResource"
    )
    current = document({"schemaVersion": "1.2"}, Tags=[])
    updated = document({"schemaVersion": "2.2"}, DocumentVersion="2", Tags=[])
    result, _wait, _get = run_present(client, FakeModule(params(tags={"Name": "example"})), [current, updated])

    assert result.values["changed"] is True
    assert result.values["msg"] == "Unable to tag AWS Systems Manager document example"


def test_absent_wait_failure_after_delete_reports_changed():
    client = Mock()
    with (
        patch.object(plugin, "describe_ssm_document", return_value=described()),
        patch.object(plugin, "custom_waiter"),
        patch.object(plugin, "run_waiter", side_effect=ModuleFail({})) as run_waiter,
        pytest.raises(ModuleFail),
    ):
        plugin.ensure_absent(client, FakeModule(params(state="absent")))

    assert run_waiter.call_args.kwargs["changed"] is True


@pytest.mark.parametrize("check_mode", [False, True])
def test_numbered_version_with_different_content_fails_before_any_change(check_mode):
    client = Mock()
    result, _wait, get_document = run_present(
        client,
        FakeModule(params(document_version="2"), check_mode=check_mode),
        [document({"schemaVersion": "1.2"}, DocumentVersion="2")],
    )

    assert isinstance(result, ModuleFail)
    assert not result.values.get("changed")
    assert result.values["msg"] == (
        "Unable to update AWS Systems Manager document example version 2: "
        "numbered document versions cannot be updated; use $LATEST or $DEFAULT"
    )
    assert get_document.call_count == 1
    client.update_document.assert_not_called()
    client.update_document_default_version.assert_not_called()


def test_numbered_version_with_matching_content_is_unchanged_without_promotion():
    client = Mock()
    result, _wait, get_document = run_present(
        client,
        FakeModule(params(document_version="2")),
        [document({"schemaVersion": "2.2"}, DocumentVersion="2")],
    )

    assert result.values["changed"] is False
    assert result.values["document"]["document_version"] == "2"
    assert get_document.call_count == 1
    client.update_document.assert_not_called()
    client.update_document_default_version.assert_not_called()


def test_first_version_refreshes_the_created_version():
    client = Mock()
    client.create_document.return_value = {"DocumentDescription": {"DocumentVersion": "1"}}
    result, _wait, get_document = run_present(
        client, FakeModule(params(document_version="1")), [None, document({"schemaVersion": "2.2"})]
    )

    assert result.values["changed"] is True
    assert get_document.call_args_list[1].kwargs.get("document_version") is None


@pytest.mark.parametrize("check_mode", [False, True])
def test_later_numbered_version_of_a_missing_document_fails_before_create(check_mode):
    client = Mock()
    result, _wait, get_document = run_present(
        client, FakeModule(params(document_version="3"), check_mode=check_mode), [None]
    )

    assert isinstance(result, ModuleFail)
    assert result.values["changed"] is False
    assert result.values["msg"] == "AWS Systems Manager document example has no version 3"
    assert get_document.call_count == 1
    client.create_document.assert_not_called()


def test_get_document_reports_a_missing_document_version():
    client = Mock(
        get_document=Mock(
            side_effect=ClientError(
                {"Error": {"Code": "InvalidDocumentVersion", "Message": "missing"}},
                "GetDocument",
            )
        )
    )
    with pytest.raises(ModuleFail) as raised:
        plugin.get_document(client, FakeModule(params(document_version="2")))

    assert raised.value.values["msg"] == "AWS Systems Manager document example has no version 2"
    assert client.get_document.call_args.kwargs["DocumentVersion"] == "2"


@pytest.mark.parametrize("document_version", ["$DEFAULT", "$LATEST", "2"])
def test_absent_ignores_document_version(document_version):
    client = Mock(describe_document=Mock(return_value={"Document": described()}))
    with pytest.raises(ModuleExit) as raised:
        plugin.ensure_absent(client, FakeModule(params(state="absent", document_version=document_version, wait=False)))

    assert raised.value.values["changed"] is True
    client.describe_document.assert_called_once_with(DocumentVersion="$LATEST", Name="example", aws_retry=True)
    client.get_document.assert_not_called()
    client.delete_document.assert_called_once_with(Name="example", aws_retry=True)


def test_default_version_check_mode_predicts_the_promoted_latest_version():
    current = document({"schemaVersion": "1.2"})
    latest = document({"schemaVersion": "2.2"}, DocumentVersion="2")
    real, _wait, _get = run_present(Mock(), FakeModule(params(document_version="$DEFAULT")), [current, latest, latest])
    client = Mock()
    predicted, _wait, _get = run_present(
        client, FakeModule(params(document_version="$DEFAULT"), check_mode=True), [current, latest]
    )

    assert predicted.values == real.values
    assert predicted.values["document"]["document_version"] == "2"
    client.update_document_default_version.assert_not_called()


@pytest.mark.parametrize("status", ["Active", "Failed"])
@pytest.mark.parametrize("document_version", ["$LATEST", "$DEFAULT"])
@pytest.mark.parametrize("wait", [False, True])
def test_check_mode_predicts_an_updated_document_as_a_real_update_returns_it(wait, document_version, status):
    # A real update creates the version after the latest one, waits for it to become Active whatever wait is, promotes
    # it, and returns it without the old version's name, status information, or creation date.
    old = {"CreatedDate": "2026-01-01T00:00:00+00:00", "DocumentFormat": "JSON", "VersionName": "old"}
    latest = document({"schemaVersion": "1.2"}, DocumentVersion="2", Status=status, **old)
    if status == "Failed":
        latest["StatusInformation"] = "Invalid step"

    reads = [latest]
    if document_version == "$DEFAULT":
        reads = [document({"schemaVersion": "0.3"}, Status="Active", **old), latest]

    updated = document(
        {"schemaVersion": "2.2"},
        CreatedDate="2026-02-01T00:00:00+00:00",
        DocumentFormat="JSON",
        DocumentVersion="3",
        Status="Active",
    )
    client = Mock()
    client.update_document.return_value = {
        "DocumentDescription": {"DocumentVersion": "3", "Name": "example", "Status": "Updating"}
    }
    module_params = params(document_version=document_version, wait=wait)
    real, _wait, _get = run_present(client, FakeModule(module_params), reads + [updated])
    check_client = Mock()
    predicted, _wait, _get = run_present(check_client, FakeModule(module_params, check_mode=True), reads)

    # Live, the creation date returned is the new version's, which check mode cannot know.
    expected = dict(real.values["document"])
    del expected["created_date"]
    assert real.values["document"]["document_version"] == "3"
    assert predicted.values == dict(real.values, document=expected)
    check_client.update_document.assert_not_called()
    check_client.update_document_default_version.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("latest_status", [None, "Deleting"], ids=["missing", "deleting"])
def test_default_version_update_fails_when_the_document_is_deleted_after_the_default_read(check_mode, latest_status):
    # The document is deleted between the $DEFAULT and $LATEST reads: GetDocument returns InvalidDocument, or the latest
    # version is Deleting (waited on outside check mode). A real run's UpdateDocument would fail, so both modes fail
    # before any write.
    reads = [document({"schemaVersion": "1.2"}, Status="Active")]
    if latest_status is None:
        reads.append(None)
    else:
        reads.append(document({"schemaVersion": "1.2"}, DocumentVersion="2", Status=latest_status))
        if not check_mode:
            reads.append(None)

    client = Mock()
    result, _wait, get_document = run_present(
        client, FakeModule(params(document_version="$DEFAULT"), check_mode=check_mode), reads
    )

    assert isinstance(result, ModuleFail)
    assert result.values == {
        "changed": False,
        "msg": "Unable to update AWS Systems Manager document example: the document no longer exists",
    }
    assert get_document.call_count == len(reads)
    assert client.mock_calls == []


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("document_format", ["JSON", "TEXT", "YAML"])
def test_absent_deletes_documents_of_every_format(document_format, check_mode):
    client = Mock(describe_document=Mock(return_value={"Document": described(document_format)}))
    module = FakeModule(params(state="absent", content=None, document_type=None, wait=False), check_mode=check_mode)
    with pytest.raises(ModuleExit) as raised:
        plugin.ensure_absent(client, module)

    assert raised.value.values == {"changed": True, "name": "example", "state": "absent"}
    client.get_document.assert_not_called()
    if check_mode:
        client.delete_document.assert_not_called()
    else:
        client.delete_document.assert_called_once_with(Name="example", aws_retry=True)


@pytest.mark.parametrize("check_mode", [False, True])
def test_absent_is_unchanged_when_the_document_is_missing(check_mode):
    client = Mock(
        describe_document=Mock(
            side_effect=ClientError({"Error": {"Code": "InvalidDocument", "Message": "gone"}}, "DescribeDocument")
        )
    )
    with pytest.raises(ModuleExit) as raised:
        plugin.ensure_absent(client, FakeModule(params(state="absent"), check_mode=check_mode))

    assert raised.value.values["changed"] is False
    client.delete_document.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
def test_present_fails_before_any_change_for_a_text_document(check_mode):
    client = Mock(describe_document=Mock(return_value={"Document": described("TEXT", DocumentType="ChangeCalendar")}))
    module = FakeModule(params(tags={"Name": "example"}), check_mode=check_mode)
    with pytest.raises(ModuleFail) as raised:
        plugin.ensure_present(client, module)

    assert raised.value.values["changed"] is False
    assert raised.value.values["msg"] == (
        "Unable to manage AWS Systems Manager document example: the existing document is TEXT format, "
        "and this module manages only JSON-content documents"
    )
    client.describe_document.assert_called_once_with(DocumentVersion="$LATEST", Name="example", aws_retry=True)
    for method in (
        "add_tags_to_resource",
        "create_document",
        "get_document",
        "remove_tags_from_resource",
        "update_document",
        "update_document_default_version",
    ):
        getattr(client, method).assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
def test_present_replaces_a_text_document_that_is_being_deleted(check_mode):
    client = Mock(
        describe_document=Mock(
            return_value={"Document": described("TEXT", DocumentType="ChangeCalendar", Status="Deleting")}
        )
    )
    client.create_document.return_value = {"DocumentDescription": {"DocumentVersion": "1", "Name": "example"}}
    with (
        patch.object(plugin, "get_document", return_value=document({"schemaVersion": "2.2"})) as get_document,
        patch.object(plugin, "wait_for_document") as wait_for_document,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, FakeModule(params(), check_mode=check_mode))

    assert raised.value.values["changed"] is True
    if check_mode:
        wait_for_document.assert_not_called()
        get_document.assert_not_called()
        client.create_document.assert_not_called()
    else:
        assert wait_for_document.call_args_list[0] == call(client, ANY, "deleted", deadline=ANY)
        client.create_document.assert_called_once()


@pytest.mark.parametrize(("default_version", "promoted"), [("2", False), ("1", True)])
def test_present_reads_tags_and_default_version_from_the_description(default_version, promoted):
    # Live: DescribeDocument returns the document's tags and default version whatever version it describes.
    content = {"schemaVersion": "2.2"}
    tags = [{"Key": "Name", "Value": "example"}]
    latest = document(content, DocumentVersion="2")
    client = Mock(
        describe_document=Mock(
            return_value={"Document": described(DefaultVersion=default_version, DocumentVersion="2", Tags=tags)}
        ),
        get_document=Mock(return_value=latest),
    )
    with patch.object(plugin, "wait_for_document"), pytest.raises(ModuleExit) as raised:
        plugin.ensure_present(client, FakeModule(params(content=content, tags={"Name": "example"})))

    assert raised.value.values["changed"] is promoted
    assert raised.value.values["document"]["tags"] == {"Name": "example"}
    client.describe_document.assert_called_once_with(DocumentVersion="$LATEST", Name="example", aws_retry=True)
    # The tags and the default version need no ListTagsForResource or GetDocument($DEFAULT) call.
    client.list_tags_for_resource.assert_not_called()
    assert [read.kwargs["DocumentVersion"] for read in client.get_document.call_args_list] == ["$LATEST"] * (
        2 if promoted else 1
    )
    if promoted:
        client.update_document_default_version.assert_called_once_with(
            DocumentVersion="2", Name="example", aws_retry=True
        )
    else:
        client.update_document_default_version.assert_not_called()


def test_a_version_published_between_the_reads_is_described_again():
    # Another writer publishes and promotes version 2 after version 1 is described and before the document is read.
    content = {"schemaVersion": "2.2"}
    latest = document(content, DocumentVersion="2")
    descriptions = [
        described(DefaultVersion="1", DocumentVersion="1", Tags=[]),
        described(DefaultVersion="2", DocumentVersion="2", Tags=[]),
    ]
    client = Mock()
    result, _wait, _get = run_present(client, FakeModule(params(content=content)), [latest], description=descriptions)

    assert result.values["changed"] is False
    client.update_document_default_version.assert_not_called()


@pytest.mark.parametrize("document_format", ["JSON", "YAML"])
def test_present_reads_json_and_yaml_documents_as_json(document_format):
    content = {"schemaVersion": "2.2"}
    client = Mock(
        describe_document=Mock(
            return_value={"Document": described(document_format, DefaultVersion="1", DocumentVersion="1")}
        ),
        get_document=Mock(return_value=document(content)),
    )
    with pytest.raises(ModuleExit) as raised:
        plugin.ensure_present(client, FakeModule(params(content=content)))

    assert raised.value.values["changed"] is False
    assert raised.value.values["document"]["content"] == content
    assert all(read.kwargs["DocumentFormat"] == "JSON" for read in client.get_document.call_args_list)
    client.update_document.assert_not_called()


@pytest.mark.parametrize(("tags", "expected"), [(None, None), ({}, {})])
def test_create_returns_tags_only_when_tags_are_supplied(tags, expected):
    client = Mock(
        describe_document=Mock(
            side_effect=ClientError({"Error": {"Code": "InvalidDocument", "Message": "gone"}}, "DescribeDocument")
        )
    )
    # CreateDocument returns an empty tag list even when the request has no tags.
    client.create_document.return_value = {
        "DocumentDescription": {"DocumentVersion": "1", "Name": "example", "Tags": []}
    }
    with (
        patch.object(plugin, "get_document", side_effect=[None, document({"schemaVersion": "2.2"})]),
        patch.object(plugin, "wait_for_document"),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, FakeModule(params(tags=tags)))

    assert raised.value.values["changed"] is True
    assert raised.value.values["document"].get("tags") == expected


@pytest.mark.parametrize("check_mode", [False, True])
def test_resulting_tag_limit_fails_before_updating_the_document(check_mode):
    client = Mock()
    existing_tags = [{"Key": "aws:reserved", "Value": ""}]
    existing_tags += [{"Key": f"old{index}", "Value": ""} for index in range(50)]
    current = document({"schemaVersion": "1.2"}, Tags=existing_tags)
    result, _wait, _get = run_present(
        client,
        FakeModule(params(purge_tags=False, tags={"new": ""}), check_mode=check_mode),
        [current],
    )

    assert isinstance(result, ModuleFail)
    assert result.values["msg"] == "The resulting AWS Systems Manager document tags must contain at most 50 entries"
    assert result.values.get("changed", False) is False
    client.update_document.assert_not_called()
    client.add_tags_to_resource.assert_not_called()


def test_resulting_50_tags_update_the_document():
    client = Mock()
    client.update_document.return_value = {"DocumentDescription": {"DocumentVersion": "2"}}
    existing_tags = [{"Key": "aws:reserved", "Value": ""}]
    existing_tags += [{"Key": f"old{index}", "Value": ""} for index in range(49)]
    current = document({"schemaVersion": "1.2"}, Tags=existing_tags)
    updated = document({"schemaVersion": "2.2"}, DocumentVersion="2")
    result, _wait, _get = run_present(
        client,
        FakeModule(params(purge_tags=False, tags={"new": ""})),
        [current, updated],
    )

    assert isinstance(result, ModuleExit)
    assert result.values["changed"] is True
    client.update_document.assert_called_once()
    client.add_tags_to_resource.assert_called_once_with(
        ResourceType="Document", ResourceId="example", Tags=[{"Key": "new", "Value": ""}], aws_retry=True
    )
    client.remove_tags_from_resource.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
def test_more_than_50_tags_are_rejected_before_the_create(check_mode):
    # AWS rejects a 51st document tag with ValidationException on create and TooManyTagsError when tagging.
    client = Mock()
    result, _wait, _get = run_present(
        client,
        FakeModule(params(tags={f"key{index}": "" for index in range(51)}), check_mode=check_mode),
        [None],
        description=None,
    )

    assert result.values["msg"] == "The resulting AWS Systems Manager document tags must contain at most 50 entries"
    client.create_document.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"content": None}, "state is present but all of the following are missing: content"),
        ({"document_type": None}, "state is present but all of the following are missing: document_type"),
        (
            {"content": None, "document_type": None},
            "state is present but all of the following are missing: content, document_type",
        ),
    ],
    ids=["null-content", "null-type", "null-both"],
)
def test_null_present_inputs_are_rejected_before_aws(overrides, message, check_mode):
    # required_if passes an explicit null, which CreateDocument would receive as Content "null" or no DocumentType.
    module = FakeModule(params(**overrides), check_mode=check_mode)
    module.client = Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values == {"msg": message}
    module.client.assert_not_called()


@pytest.mark.parametrize("document_type", ["", " "])
def test_blank_document_type_reaches_aws(document_type):
    # CreateDocument, the run's first write, rejects a blank DocumentType, so the module does not validate it.
    module = FakeModule(params(document_type=document_type), check_mode=True)
    module.client = Mock(side_effect=ModuleInitialized)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        pytest.raises(ModuleInitialized),
    ):
        plugin.main()

    module.client.assert_called_once()


def test_absent_ignores_null_content_and_document_type():
    module = FakeModule(params(content=None, document_type=None, state="absent"))
    module.client = Mock(side_effect=ModuleInitialized)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        pytest.raises(ModuleInitialized),
    ):
        plugin.main()

    module.client.assert_called_once()


def test_50_tags_and_aws_reserved_tags_reach_aws():
    tags = {f"key{index}": "" for index in range(50)}
    tags["aws:reserved"] = ""
    client = Mock()
    client.create_document.return_value = {"DocumentDescription": {"DocumentVersion": "1", "Name": "example"}}
    result, _wait, _get = run_present(client, FakeModule(params(tags=tags)), [None, None], description=None)

    assert isinstance(result, ModuleExit)
    sent = client.create_document.call_args.kwargs["Tags"]
    assert {tag["Key"]: tag["Value"] for tag in sent} == tags
    assert len(sent) == 51


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize(
    "tags", [{"Team": "R&D"}, {"Team": "a,b"}, {"Team#1": "x"}], ids=["ampersand", "comma", "hash-key"]
)
def test_tag_characters_aws_rejects_fail_before_aws(check_mode, tags):
    # AWS rejects these with ValidationException on create and when tagging, which an update reaches only after the
    # new version is promoted.
    module = FakeModule(params(tags=tags), check_mode=check_mode)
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
    module = FakeModule(params(tags={"Team": "a b_.:/=+-@é1", "日本": ""}))
    module.client = Mock(side_effect=ModuleInitialized)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        pytest.raises(ModuleInitialized),
    ):
        plugin.main()

    module.client.assert_called_once()


@pytest.mark.parametrize("key", [" ", "\N{IDEOGRAPHIC SPACE}"])
def test_create_sends_blank_tag_keys_for_aws_to_validate(key):
    # CreateDocument, the run's only write, rejects a whitespace-only key, so the module does not validate it.
    client = Mock()
    client.create_document.return_value = {"DocumentDescription": {"DocumentVersion": "1", "Name": "example"}}
    result, _wait, _get = run_present(client, FakeModule(params(tags={key: "x"})), [None, None])

    assert result.values["changed"] is True
    assert client.create_document.call_args.kwargs["Tags"] == [{"Key": key, "Value": "x"}]


@pytest.mark.parametrize(
    "key", ["\N{NO-BREAK SPACE}", "\N{FIGURE SPACE}", "\N{NARROW NO-BREAK SPACE}", " \N{NO-BREAK SPACE} "]
)
def test_create_sends_tag_keys_with_no_break_spaces(key):
    # Live: CreateDocument counts no-break spaces as text and stores these keys as sent.
    client = Mock()
    client.create_document.return_value = {"DocumentDescription": {"DocumentVersion": "1", "Name": "example"}}
    result, _wait, _get = run_present(client, FakeModule(params(tags={key: "x"})), [None, None])

    assert result.values["changed"] is True
    assert client.create_document.call_args.kwargs["Tags"] == [{"Key": key, "Value": "x"}]


@pytest.mark.parametrize("check_mode", [False, True])
def test_existing_document_still_accepts_blank_tag_keys(check_mode):
    # Live: AddTagsToResource accepts a whitespace-only key, and ListTagsForResource returns it as sent.
    client = Mock()
    current = document({"schemaVersion": "2.2"}, Tags=[])
    result, _wait, _get = run_present(
        client, FakeModule(params(tags={" ": "x"}), check_mode=check_mode), [current, current]
    )

    assert result.values["changed"] is True
    assert result.values["document"]["tags"] == {" ": "x"}
    if check_mode:
        client.add_tags_to_resource.assert_not_called()
    else:
        client.add_tags_to_resource.assert_called_once_with(
            ResourceType="Document", ResourceId="example", Tags=[{"Key": " ", "Value": "x"}], aws_retry=True
        )

    client.create_document.assert_not_called()


def waiter_configs(waiter):
    """Return the WaiterConfig that reached each wait, for comparing with the expected remaining budgets."""
    return [wait_call.kwargs["WaiterConfig"] for wait_call in waiter.wait.call_args_list]


def budget_configs(*timeouts):
    return [wait_utils.custom_waiter_config(timeout, default_pause=5) for timeout in timeouts]


def sdk_error():
    return plugin.ClientError({"Error": {"Code": "Failed", "Message": "no"}}, "Wait")


def run_default_version_waits(monotonic, waiter_results):
    """Run ensure_present for $DEFAULT while both the default and the latest version are still being created."""
    documents = [
        document({"schemaVersion": "1.2"}, Status="Creating"),
        document({"schemaVersion": "1.2"}, Status="Active"),
        document({"schemaVersion": "2.2"}, DocumentVersion="2", Status="Creating"),
    ]
    waiter = Mock()
    waiter.wait.side_effect = waiter_results
    with (
        patch.object(plugin, "describe_ssm_document", return_value=None),
        patch.object(plugin, "get_document", side_effect=documents),
        patch.object(plugin, "custom_waiter", return_value=waiter),
        patch.object(wait_utils.time, "monotonic", side_effect=monotonic),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(Mock(), FakeModule(params(document_version="$DEFAULT", wait_timeout=1800)))

    return raised.value, waiter


def test_sequential_waits_share_one_wait_timeout_budget():
    _result, waiter = run_default_version_waits([100, 100, 700], [None, sdk_error()])

    assert waiter_configs(waiter) == budget_configs(1800, 1200)


def test_an_exhausted_wait_timeout_budget_fails_with_the_timeout_message():
    result, waiter = run_default_version_waits([100, 100, 1901], [None])

    waiter.wait.assert_called_once()
    assert result.values == {
        "changed": False,
        "msg": "Unable to wait for AWS Systems Manager document example to become active",
    }


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("key", ["aws:owner", "AWS:owner", "Aws:owner"])
def test_reserved_tag_key_fails_before_updating_the_document(key, check_mode):
    client = Mock()
    current = document({"schemaVersion": "1.2"}, Tags=[{"Key": "old", "Value": "x"}])
    result, _wait, _get = run_present(
        client,
        FakeModule(params(purge_tags=True, tags={key: "me"}), check_mode=check_mode),
        [current],
    )

    assert isinstance(result, ModuleFail)
    assert result.values["msg"] == "tag keys beginning with aws: are reserved and cannot be set"
    assert result.values.get("changed", False) is False
    client.update_document.assert_not_called()
    client.add_tags_to_resource.assert_not_called()
    client.remove_tags_from_resource.assert_not_called()
