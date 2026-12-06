from unittest.mock import Mock, patch

import pytest
from botocore.exceptions import ClientError

from ansible_collections.linuxhq.aws.plugins.modules import ssm_association as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
)

UPDATE_PARAMETERS = (
    "AssociationId",
    "AssociationName",
    "AssociationVersion",
    "DocumentVersion",
    "Name",
    "Parameters",
    "ScheduleExpression",
    "Targets",
)


def params(**overrides):
    values = {
        "association_name": None,
        "name": "document",
        "purge_tags": True,
        "schedule_expression": "rate(1 hour)",
        "state": "present",
        "tags": None,
        "targets": [{"key": "InstanceIds", "values": ["i-1"]}],
    }
    values.update(overrides)
    return values


def current_association(**overrides):
    values = {
        "AssociationId": "association-1",
        "AssociationVersion": "1",
        "DocumentVersion": "$LATEST",
        "Name": "document",
        "Parameters": {"Mode": ["safe"]},
        "ScheduleExpression": "rate(1 hour)",
        "Targets": [{"Key": "InstanceIds", "Values": ["i-1"]}],
    }
    values.update(overrides)
    return values


@pytest.fixture(autouse=True)
def sleep():
    with patch.object(plugin.time, "sleep") as sleep:
        yield sleep


def read_after_update_is_current(client):
    if client.describe_association.side_effect is None:
        client.describe_association.side_effect = lambda **_kwargs: client.update_association.return_value


def run_present(client, module, current):
    read_after_update_is_current(client)
    with (
        patch.object(plugin, "get_boto3_client_method_parameters", return_value=UPDATE_PARAMETERS),
        pytest.raises((ModuleExit, ModuleFail)) as raised,
    ):
        plugin.ensure_present(client, module, current)

    return raised.value


def run_main(module, associations):
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require_client_methods,
        patch.object(plugin, "query_list", return_value=associations),
        patch.object(
            plugin,
            "describe_association",
            side_effect=lambda client, module, association_id: {"AssociationId": association_id},
        ),
        patch.object(
            plugin, "ensure_present", side_effect=lambda client, module, current: module.exit_json(current=current)
        ),
        patch.object(
            plugin, "ensure_absent", side_effect=lambda client, module, current: module.exit_json(current=current)
        ),
        pytest.raises((ModuleExit, ModuleFail)) as raised,
    ):
        plugin.main()

    return raised.value, require_client_methods


def test_module_contract():
    captured = assert_module_contract(plugin)

    assert "required_if" not in captured
    assert captured["argument_spec"]["association_name"] == {"type": "str"}


@pytest.mark.parametrize("state", ["present", "absent"])
def test_association_listing_is_checked_only_for_the_parameters_sent(state):
    _result, require_client_methods = run_main(FakeModule(params(state=state), client=Mock()), [])

    assert require_client_methods.call_args.args[3]["list_associations"] == ("AssociationFilterList",)


def test_association_deleted_after_the_listing_is_created_again():
    module = FakeModule(params(), client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "query_list", return_value=[current_association()]),
        patch.object(plugin, "describe_association", return_value=None) as describe_association,
        patch.object(plugin, "ensure_present") as ensure_present,
    ):
        plugin.main()

    describe_association.assert_called_once_with(module.client(), module, "association-1")
    ensure_present.assert_called_once_with(module.client(), module, None)


def test_absent_check_mode_predicts_the_delete():
    client = Mock()
    with pytest.raises(ModuleExit) as raised:
        plugin.ensure_absent(
            client, FakeModule(params(state="absent"), check_mode=True), {"AssociationId": "association-1"}
        )

    assert raised.value.values == {
        "association_id": "association-1",
        "changed": True,
        "name": "document",
        "state": "absent",
    }
    client.delete_association.assert_not_called()


def test_documented_returns_cover_the_sdk_shape():
    # The association is returned from CreateAssociation and DescribeAssociation with every member AWS sends.
    assert_documents_shape(documented_returns(plugin)["association"]["contains"], "ssm", "AssociationDescription")


def test_targets_ignore_order():
    left = [
        {"key": "tag:Role", "values": ["web", "api", "web"]},
        {"key": "InstanceIds", "values": ["i-2", "i-1"]},
        {"key": "InstanceIds", "values": ["i-1", "i-2"]},
    ]
    normalized = plugin.comparable_targets(left)

    assert normalized == plugin.comparable_targets(reversed(left))
    assert normalized[1]["values"] == ["api", "web"]


def test_absent_tolerates_association_disappearing_during_delete():
    client = Mock()
    client.delete_association.side_effect = ClientError(
        {"Error": {"Code": "AssociationDoesNotExist", "Message": "gone"}}, "DeleteAssociation"
    )
    with pytest.raises(ModuleExit) as raised:
        plugin.ensure_absent(client, FakeModule({"name": "document"}), {"AssociationId": "association-1"})

    assert raised.value.values["changed"]


@pytest.mark.parametrize("overrides", [{}, {"association_name": "weekly", "schedule_expression": None}])
def test_check_mode_predicts_a_created_association_as_aws_returns_it(overrides):
    module_params = params(tags={"Env": "test"}, **overrides)
    # CreateAssociation fills these in for an association created without them.
    created = {
        "ApplyOnlyAtCronInterval": False,
        "AssociationId": "association-1",
        "AssociationVersion": "1",
        "Date": "2026-10-26T15:42:09.002000-07:00",
        "DocumentVersion": "$DEFAULT",
        "LastUpdateAssociationDate": "2026-10-26T15:42:09.002000-07:00",
        "Name": "document",
        "Overview": {"DetailedStatus": "Creating", "Status": "Pending"},
        "Targets": [{"Key": "InstanceIds", "Values": ["i-1"]}],
    }
    for option, field in (("association_name", "AssociationName"), ("schedule_expression", "ScheduleExpression")):
        if module_params[option] is not None:
            created[field] = module_params[option]

    client = Mock()
    client.create_association.return_value = {"AssociationDescription": created}
    real = run_present(client, FakeModule(module_params), None)
    check_client = Mock()
    predicted = run_present(check_client, FakeModule(module_params, check_mode=True), None)

    assigned = {"association_id", "date", "last_update_association_date"}
    assert predicted.values["association"] == {
        key: value for key, value in real.values["association"].items() if key not in assigned
    }
    check_client.create_association.assert_not_called()


def test_create_sends_association_name():
    client = Mock()
    client.create_association.return_value = {
        "AssociationDescription": {"AssociationId": "association-1", "Name": "document"}
    }
    result = run_present(client, FakeModule(params(association_name="weekly")), None)

    assert result.values["changed"]
    assert client.create_association.call_args.kwargs["AssociationName"] == "weekly"


def test_create_without_schedule_or_targets_sends_only_the_document():
    client = Mock()
    client.create_association.return_value = {
        "AssociationDescription": {"AssociationId": "association-1", "Name": "document"}
    }
    run_present(client, FakeModule(params(schedule_expression=None, targets=None)), None)

    client.create_association.assert_called_once_with(Name="document", aws_retry=True)


def test_existing_association_updates_schedule_and_sorted_targets():
    client = Mock()
    client.update_association.return_value = {
        "AssociationDescription": current_association(
            ScheduleExpression="rate(2 hours)", Targets=[{"Key": "InstanceIds", "Values": ["i-1", "i-2"]}]
        )
    }
    result = run_present(
        client,
        FakeModule(
            params(schedule_expression="rate(2 hours)", targets=[{"key": "InstanceIds", "values": ["i-2", "i-1"]}])
        ),
        current_association(),
    )

    assert result.values["changed"]
    client.update_association.assert_called_once_with(
        AssociationId="association-1",
        AssociationVersion="1",
        DocumentVersion="$LATEST",
        Name="document",
        Parameters={"Mode": ["safe"]},
        ScheduleExpression="rate(2 hours)",
        Targets=[{"Key": "InstanceIds", "Values": ["i-1", "i-2"]}],
        aws_retry=True,
    )


@pytest.mark.parametrize(
    ("overrides", "kept"),
    [
        ({"schedule_expression": None}, {"ScheduleExpression": "rate(1 hour)"}),
        ({"targets": None}, {"Targets": [{"Key": "InstanceIds", "Values": ["i-1"]}]}),
    ],
)
def test_omitted_option_keeps_the_current_value(overrides, kept):
    client = Mock()
    client.update_association.return_value = {"AssociationDescription": current_association()}
    changes = {"schedule_expression": "rate(2 hours)", "targets": [{"key": "InstanceIds", "values": ["i-2"]}]}
    changes.update(overrides)
    result = run_present(client, FakeModule(params(**changes)), current_association())

    assert result.values["changed"]
    request = client.update_association.call_args.kwargs
    for key, value in kept.items():
        assert request[key] == value


def test_omitted_schedule_and_targets_report_no_change():
    client = Mock()
    result = run_present(client, FakeModule(params(schedule_expression=None, targets=None)), current_association())

    assert not result.values["changed"]
    client.update_association.assert_not_called()


def test_update_waits_until_describe_returns_the_new_version(sleep):
    stale = {"AssociationDescription": current_association()}
    updated = {
        "AssociationDescription": current_association(AssociationVersion="2", ScheduleExpression="rate(2 hours)")
    }
    client = Mock(update_association=Mock(return_value=updated))
    client.describe_association.side_effect = [stale, stale, updated]
    result = run_present(client, FakeModule(params(schedule_expression="rate(2 hours)")), current_association())

    assert result.values["changed"] is True
    assert result.values["association"]["association_version"] == "2"
    assert result.values["association"]["schedule_expression"] == "rate(2 hours)"
    assert client.describe_association.call_count == 3
    client.describe_association.assert_called_with(AssociationId="association-1", aws_retry=True)
    assert sleep.call_count == 2


def test_check_mode_predicts_the_updated_association_version():
    # A real update returns the next association version once DescribeAssociation reports it.
    current = current_association(AssociationVersion="2", ScheduleExpression="cron(0 0 * * ? *)")
    updated = {
        "AssociationDescription": current_association(AssociationVersion="3", ScheduleExpression="cron(0 1 * * ? *)")
    }
    client = Mock(update_association=Mock(return_value=updated))
    module_params = params(schedule_expression="cron(0 1 * * ? *)")
    real = run_present(client, FakeModule(module_params), current)
    check_client = Mock()
    predicted = run_present(check_client, FakeModule(module_params, check_mode=True), current)

    assert real.values["association"]["association_version"] == "3"
    assert predicted.values == real.values
    check_client.update_association.assert_not_called()


def test_update_fails_when_describe_never_returns_the_new_version(sleep):
    client = Mock(
        update_association=Mock(return_value={"AssociationDescription": current_association(AssociationVersion="2")}),
    )
    client.describe_association.side_effect = lambda **_kwargs: {"AssociationDescription": current_association()}
    module = FakeModule(params(schedule_expression="rate(2 hours)"))
    with patch.object(plugin.time, "monotonic", side_effect=[0, 30, plugin.ASSOCIATION_VERSION_TIMEOUT]):
        result = run_present(client, module, current_association())

    assert result.values["changed"] is True
    assert result.values["msg"] == (
        "Timed out waiting for AWS Systems Manager association association-1 to report version 2"
    )
    assert sleep.call_count == 1


def test_update_fails_when_the_association_is_deleted_before_reporting_the_new_version(sleep):
    client = Mock(
        update_association=Mock(return_value={"AssociationDescription": current_association(AssociationVersion="2")}),
    )
    client.describe_association.side_effect = ClientError(
        {"Error": {"Code": "AssociationDoesNotExist", "Message": "gone"}}, "DescribeAssociation"
    )
    result = run_present(client, FakeModule(params(schedule_expression="rate(2 hours)")), current_association())

    assert result.values == {
        "changed": True,
        "msg": "AWS Systems Manager association association-1 was deleted before it reported version 2",
    }
    sleep.assert_not_called()


def test_describe_failure_after_update_reports_changed():
    client = Mock(
        update_association=Mock(return_value={"AssociationDescription": current_association(AssociationVersion="2")})
    )
    client.describe_association.side_effect = ClientError(
        {"Error": {"Code": "InternalServerError", "Message": "no"}}, "DescribeAssociation"
    )
    result = run_present(client, FakeModule(params(schedule_expression="rate(2 hours)")), current_association())

    assert result.values["changed"] is True
    assert result.values["msg"] == "Unable to describe AWS Systems Manager association association-1"


def test_describe_missing_association_returns_none():
    client = Mock()
    client.describe_association.side_effect = ClientError(
        {"Error": {"Code": "AssociationDoesNotExist", "Message": "gone"}}, "DescribeAssociation"
    )

    assert plugin.describe_association(client, FakeModule({}), "a-1") is None


def test_association_name_selects_one_of_several_associations():
    associations = [
        {"AssociationId": "a-1", "Name": "document", "AssociationName": "quick-setup"},
        {"AssociationId": "a-2", "Name": "document", "AssociationName": "weekly"},
    ]
    result, _require = run_main(
        FakeModule(params(association_name="weekly", state="absent"), client=Mock()), associations
    )

    assert result.values["current"]["AssociationId"] == "a-2"


def test_association_name_ignores_associations_with_another_name():
    associations = [{"AssociationId": "a-1", "Name": "document", "AssociationName": "quick-setup"}]
    result, _require = run_main(
        FakeModule(params(association_name="weekly", state="absent"), client=Mock()), associations
    )

    assert result.values["current"] is None


@pytest.mark.parametrize(
    "association_name, msg",
    [
        (
            None,
            (
                "Multiple AWS Systems Manager associations exist for document document: a-1, a-2; "
                "set association_name to select one"
            ),
        ),
        # Live: CreateAssociation accepts a second association with the same Name and AssociationName.
        ("weekly", "Multiple AWS Systems Manager associations named weekly exist for document document: a-1, a-2"),
    ],
)
def test_multiple_associations_suggest_association_name_only_when_unset(association_name, msg):
    associations = [
        {"AssociationId": "a-2", "Name": "document", "AssociationName": "weekly"},
        {"AssociationId": "a-1", "Name": "document", "AssociationName": "weekly"},
    ]
    result, _require = run_main(
        FakeModule(params(association_name=association_name, state="absent"), client=Mock()), associations
    )

    assert result.values["msg"] == msg


@pytest.mark.parametrize(
    ("overrides", "created", "sent"),
    [
        ({}, (), ("ScheduleExpression", "Targets")),
        ({"schedule_expression": None}, (), ("Targets",)),
        ({"targets": None}, (), ("ScheduleExpression",)),
        ({"schedule_expression": None, "targets": None}, (), ()),
        # Only a create sends AssociationName.
        ({"association_name": "weekly"}, ("AssociationName",), ("ScheduleExpression", "Targets")),
    ],
)
def test_create_and_update_check_only_the_options_they_send(overrides, created, sent):
    _result, require_client_methods = run_main(FakeModule(params(**overrides), client=Mock()), [])

    methods = require_client_methods.call_args.args[3]
    assert methods["create_association"] == ("Name",) + created + sent
    assert methods["update_association"] == ("AssociationId",) + sent


@pytest.mark.parametrize(
    "overrides",
    [
        {"association_name": "ab"},
        {"name": " "},
        {"schedule_expression": " "},
        {"schedule_expression": "x" * 257},
        {"targets": [{"key": f"tag:Role{index}", "values": ["web"]} for index in range(6)]},
        {"targets": [{"key": " ", "values": ["web"]}]},
        {"targets": [{"key": "tag:Role", "values": []}]},
    ],
    ids=[
        "association-name",
        "name",
        "schedule",
        "long-schedule",
        "target-count",
        "target-key",
        "target-values",
    ],
)
def test_values_aws_validates_reach_the_association_lookup(overrides):
    # AWS rejects these on the create or update, the run's first write, so the module does not validate them.
    result, _require_client_methods = run_main(FakeModule(params(**overrides), client=Mock(), check_mode=True), [])

    assert isinstance(result, ModuleExit)


@pytest.mark.parametrize("check_mode", [False, True])
def test_empty_targets_are_rejected_before_aws(check_mode):
    # An empty list compares equal to an association that uses TargetMaps, so SSM would never see it.
    module = FakeModule(params(targets=[]), check_mode=check_mode)
    module.client = Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values == {
        "changed": False,
        "msg": "targets must contain at least one entry; omit targets to keep the current targets",
    }
    module.client.assert_not_called()


def test_absent_with_a_blank_name_still_looks_up_associations():
    module = FakeModule(params(name=" ", state="absent"), client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "query_list", return_value=[]) as query_list,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert query_list.call_args.kwargs["AssociationFilterList"] == [{"key": "Name", "value": " "}]
    assert raised.value.values == {"changed": False, "name": " ", "state": "absent"}


@pytest.mark.parametrize("check_mode", [False, True])
def test_more_than_50_tags_are_rejected_before_the_create(check_mode):
    # AWS rejects a 51st association tag with InvalidTag on create and TooManyTagsError when tagging.
    module = FakeModule(params(tags={f"key{index}": "" for index in range(51)}), check_mode=check_mode)
    client = Mock()
    with pytest.raises(ModuleFail) as raised:
        plugin.ensure_present(client, module, None)

    assert raised.value.values["msg"] == (
        "The resulting AWS Systems Manager association tags must contain at most 50 entries"
    )
    client.create_association.assert_not_called()


def test_50_tags_and_aws_reserved_tags_are_accepted():
    tags = {f"key{index}": "" for index in range(50)}
    tags["aws:reserved"] = ""
    client = Mock()
    client.create_association.return_value = {
        "AssociationDescription": {"AssociationId": "association-1", "Name": "document"}
    }
    result = run_present(client, FakeModule(params(tags=tags)), None)

    assert isinstance(result, ModuleExit)
    sent = client.create_association.call_args.kwargs["Tags"]
    assert {tag["Key"]: tag["Value"] for tag in sent} == tags
    assert len(sent) == 51
    # A create sends its tags in its only write, so they are neither looked up nor added afterwards.
    client.list_tags_for_resource.assert_not_called()
    client.add_tags_to_resource.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize(
    "tags", [{"Team": "R&D"}, {"Team": "a,b"}, {"Team#1": "x"}], ids=["ampersand", "comma", "hash-key"]
)
def test_tag_characters_aws_rejects_fail_before_aws(check_mode, tags):
    # AWS rejects these with ValidationException on create and when tagging, which an update reaches only after
    # UpdateAssociation has changed and run the association.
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
    result, _require_client_methods = run_main(FakeModule(params(tags={"Team": "a b_.:/=+-@é1", "日本": ""})), [])

    assert isinstance(result, ModuleExit)
    assert result.values == {"current": None}


def test_association_result_preserves_parameter_and_status_names():
    parameters = {"Message": ["Hello"], "message": ["World"]}
    overview = {"AssociationStatusAggregatedCount": {"InProgress": 1, "Success": 2}, "DetailedStatus": "Success"}
    result = run_present(Mock(), FakeModule(params()), current_association(Overview=overview, Parameters=parameters))

    assert result.values["changed"] is False
    assert result.values["association"]["parameters"] == parameters
    assert result.values["association"]["overview"] == {
        "association_status_aggregated_count": {"InProgress": 1, "Success": 2},
        "detailed_status": "Success",
    }


def test_tag_failure_after_update_reports_changed():
    client = Mock(
        list_tags_for_resource=Mock(return_value={"TagList": []}),
        update_association=Mock(return_value={"AssociationDescription": current_association(AssociationVersion="2")}),
    )
    client.add_tags_to_resource.side_effect = ClientError(
        {"Error": {"Code": "InvalidResourceId", "Message": "no"}}, "AddTagsToResource"
    )
    module = FakeModule(params(schedule_expression="rate(2 hours)", tags={"Name": "example"}))
    result = run_present(client, module, current_association())

    assert result.values["changed"] is True
    assert result.values["msg"] == "Unable to tag AWS Systems Manager association association-1"


def test_update_reuses_tags_read_before_the_update():
    client = Mock(
        list_tags_for_resource=Mock(return_value={"TagList": [{"Key": "Old", "Value": "1"}]}),
        update_association=Mock(return_value={"AssociationDescription": current_association(AssociationVersion="2")}),
    )
    module = FakeModule(params(schedule_expression="rate(2 hours)", tags={"Name": "example"}))
    result = run_present(client, module, current_association())

    assert result.values["changed"] is True
    assert result.values["association"]["tags"] == {"Name": "example"}
    client.list_tags_for_resource.assert_called_once()
    client.remove_tags_from_resource.assert_called_once_with(
        ResourceType="Association", ResourceId="association-1", TagKeys=["Old"], aws_retry=True
    )
    client.add_tags_to_resource.assert_called_once_with(
        ResourceType="Association",
        ResourceId="association-1",
        Tags=[{"Key": "Name", "Value": "example"}],
        aws_retry=True,
    )


@pytest.mark.parametrize("check_mode", [False, True])
def test_tag_only_change_tags_the_association_without_updating_it(check_mode):
    client = Mock(list_tags_for_resource=Mock(return_value={"TagList": [{"Key": "Old", "Value": "1"}]}))
    module = FakeModule(params(tags={"Name": "example"}), check_mode=check_mode)
    result = run_present(client, module, current_association())

    assert result.values["changed"] is True
    assert result.values["association"]["tags"] == {"Name": "example"}
    client.update_association.assert_not_called()
    if check_mode:
        client.remove_tags_from_resource.assert_not_called()
        client.add_tags_to_resource.assert_not_called()
    else:
        client.remove_tags_from_resource.assert_called_once_with(
            ResourceType="Association", ResourceId="association-1", TagKeys=["Old"], aws_retry=True
        )
        client.add_tags_to_resource.assert_called_once_with(
            ResourceType="Association",
            ResourceId="association-1",
            Tags=[{"Key": "Name", "Value": "example"}],
            aws_retry=True,
        )


def test_tag_failure_without_update_reports_unchanged():
    client = Mock(list_tags_for_resource=Mock(return_value={"TagList": []}))
    client.add_tags_to_resource.side_effect = ClientError(
        {"Error": {"Code": "InvalidResourceId", "Message": "no"}}, "AddTagsToResource"
    )
    result = run_present(client, FakeModule(params(tags={"Name": "example"})), current_association())

    assert result.values["changed"] is False
    client.update_association.assert_not_called()


def run_update(current, **overrides):
    client = Mock()
    client.update_association.return_value = {"AssociationDescription": current_association()}
    read_after_update_is_current(client)
    with (
        patch.object(
            plugin,
            "get_boto3_client_method_parameters",
            return_value=UPDATE_PARAMETERS
            + (
                "ApplyOnlyAtCronInterval",
                "CalendarNames",
                "Duration",
                "ScheduleOffset",
                "TargetLocations",
                "TargetMaps",
            ),
        ),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, FakeModule(params(**overrides)), current)

    assert raised.value.values["changed"]
    return client.update_association.call_args.kwargs


def test_update_omits_empty_lists_copied_from_the_association():
    request = run_update(
        current_association(CalendarNames=[], TargetLocations=[], TargetMaps=[]),
        schedule_expression="rate(2 hours)",
        targets=None,
    )

    assert request["Targets"] == [{"Key": "InstanceIds", "Values": ["i-1"]}]
    assert not {"CalendarNames", "TargetLocations", "TargetMaps"} & set(request)


def test_update_omits_target_maps_when_sending_targets():
    target_maps = [{"Source": ["i-1"]}]
    request = run_update(
        current_association(Targets=[], TargetMaps=target_maps),
        targets=[{"key": "InstanceIds", "values": ["i-2"]}],
    )

    assert request["Targets"] == [{"Key": "InstanceIds", "Values": ["i-2"]}]
    assert "TargetMaps" not in request


def test_update_keeps_target_maps_without_targets():
    target_maps = [{"Source": ["i-1"]}]
    request = run_update(
        current_association(Targets=[], TargetMaps=target_maps),
        schedule_expression="rate(2 hours)",
        targets=None,
    )

    assert request["TargetMaps"] == target_maps
    assert "Targets" not in request


def test_check_mode_predicts_target_maps_replaced_by_targets():
    client = Mock()
    result = run_present(
        client,
        FakeModule(params(targets=[{"key": "InstanceIds", "values": ["i-2"]}]), check_mode=True),
        current_association(Targets=[], TargetMaps=[{"Source": ["i-1"]}]),
    )

    assert result.values["changed"]
    assert result.values["association"]["targets"] == [{"key": "InstanceIds", "values": ["i-2"]}]
    assert "target_maps" not in result.values["association"]
    client.update_association.assert_not_called()


def test_check_mode_keeps_target_maps_without_targets():
    client = Mock()
    target_maps = [{"Source": ["i-1"]}]
    result = run_present(
        client,
        FakeModule(params(schedule_expression="rate(2 hours)", targets=None), check_mode=True),
        current_association(Targets=[], TargetMaps=target_maps),
    )

    assert result.values["changed"]
    assert result.values["association"]["target_maps"] == target_maps
    client.update_association.assert_not_called()


CRON_ONLY_FIELDS = {"ApplyOnlyAtCronInterval": True, "Duration": 2, "ScheduleOffset": 3}


def test_update_to_rate_schedule_drops_cron_only_fields():
    request = run_update(
        current_association(ScheduleExpression="cron(0 0 * * ? *)", **CRON_ONLY_FIELDS),
        schedule_expression="rate(2 hours)",
    )

    assert request["ScheduleExpression"] == "rate(2 hours)"
    assert not set(CRON_ONLY_FIELDS) & set(request)


@pytest.mark.parametrize(
    "overrides",
    [
        {"schedule_expression": "cron(0 1 * * ? *)"},
        {"schedule_expression": None, "targets": [{"key": "InstanceIds", "values": ["i-2"]}]},
    ],
)
def test_update_keeps_cron_only_fields_without_a_rate_schedule(overrides):
    request = run_update(
        current_association(ScheduleExpression="cron(0 0 * * ? *)", **CRON_ONLY_FIELDS),
        **overrides,
    )

    assert {key: request[key] for key in CRON_ONLY_FIELDS} == CRON_ONLY_FIELDS


def test_check_mode_rate_schedule_predicts_cleared_cron_only_fields():
    client = Mock()
    result = run_present(
        client,
        FakeModule(params(schedule_expression="rate(2 hours)"), check_mode=True),
        current_association(ScheduleExpression="cron(0 0 * * ? *)", **CRON_ONLY_FIELDS),
    )

    assert result.values["changed"]
    # DescribeAssociation returns a cleared ApplyOnlyAtCronInterval as false and omits a cleared Duration and offset.
    assert result.values["association"]["apply_only_at_cron_interval"] is False
    assert not {"duration", "schedule_offset"} & set(result.values["association"])
    client.update_association.assert_not_called()


def test_rate_schedule_is_unchanged_after_cron_only_fields_are_cleared():
    client = Mock()
    result = run_present(
        client,
        FakeModule(params(schedule_expression="rate(2 hours)")),
        current_association(ScheduleExpression="rate(2 hours)"),
    )

    assert not result.values["changed"]
    client.update_association.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
def test_resulting_tag_limit_fails_before_updating_the_association(check_mode):
    client = Mock()
    existing_tags = [{"Key": "aws:reserved", "Value": ""}]
    existing_tags += [{"Key": f"old{index}", "Value": ""} for index in range(50)]
    module = FakeModule(
        params(purge_tags=False, schedule_expression="rate(2 hours)", tags={"new": ""}),
        check_mode=check_mode,
    )
    with patch.object(plugin, "association_with_tags", side_effect=lambda *args: dict(args[2], Tags=existing_tags)):
        result = run_present(client, module, current_association())

    assert isinstance(result, ModuleFail)
    assert result.values["msg"] == "The resulting AWS Systems Manager association tags must contain at most 50 entries"
    assert result.values.get("changed", False) is False
    client.update_association.assert_not_called()
    client.add_tags_to_resource.assert_not_called()


def test_resulting_50_tags_update_the_association():
    client = Mock(
        update_association=Mock(return_value={"AssociationDescription": current_association(AssociationVersion="2")}),
    )
    existing_tags = [{"Key": "aws:reserved", "Value": ""}]
    existing_tags += [{"Key": f"old{index}", "Value": ""} for index in range(49)]
    module = FakeModule(params(purge_tags=False, schedule_expression="rate(2 hours)", tags={"new": ""}))
    with patch.object(plugin, "association_with_tags", side_effect=lambda *args: dict(args[2], Tags=existing_tags)):
        result = run_present(client, module, current_association())

    assert isinstance(result, ModuleExit)
    assert result.values["changed"] is True
    client.update_association.assert_called_once()
    client.add_tags_to_resource.assert_called_once_with(
        ResourceType="Association",
        ResourceId="association-1",
        Tags=[{"Key": "new", "Value": ""}],
        aws_retry=True,
    )
    client.remove_tags_from_resource.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("key", ["aws:owner", "AWS:owner", "Aws:owner"])
def test_reserved_tag_key_fails_before_updating_the_association(key, check_mode):
    client = Mock()
    module = FakeModule(
        params(purge_tags=True, schedule_expression="rate(2 hours)", tags={key: "me"}),
        check_mode=check_mode,
    )
    existing_tags = [{"Key": "old", "Value": "x"}]
    with patch.object(plugin, "association_with_tags", side_effect=lambda *args: dict(args[2], Tags=existing_tags)):
        result = run_present(client, module, current_association())

    assert isinstance(result, ModuleFail)
    assert result.values["msg"] == "tag keys beginning with aws: are reserved and cannot be set"
    assert result.values.get("changed", False) is False
    client.update_association.assert_not_called()
    client.add_tags_to_resource.assert_not_called()
    client.remove_tags_from_resource.assert_not_called()
