import json
from unittest.mock import Mock, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.modules import transfer_user as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
    sdk_error,
)

ARN = "arn:aws:transfer:us-east-1:123456789012:user/s-0123456789abcdef0/example"
SERVER_ID = "s-0123456789abcdef0"
ROLE = "arn:aws:iam::123456789012:role/example"
KEY_A = "ssh-ed25519 AAAAKEYA comment-a"
KEY_B = "ssh-ed25519 AAAAKEYB comment-b"
POLICY = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": ["*"]}]}


def params(**overrides):
    values = {
        "home_directory": None,
        "home_directory_mappings": None,
        "home_directory_type": None,
        "policy": None,
        "posix_profile": None,
        "purge_tags": True,
        "role": None,
        "server_id": SERVER_ID,
        "ssh_public_keys": None,
        "state": "present",
        "tags": None,
        "user_name": "example",
    }
    values.update(overrides)
    return values


def described(**overrides):
    user = {
        "Arn": ARN,
        "HomeDirectory": "/bucket/home",
        "HomeDirectoryType": "PATH",
        "Role": ROLE,
        "SshPublicKeys": [{"SshPublicKeyBody": KEY_A, "SshPublicKeyId": "key-a", "DateImported": "2026-01-01"}],
        "Tags": [],
        "UserName": "example",
    }
    user.update(overrides)
    return user


UNCHANGED = object()


def run(module, user=None, after=UNCHANGED):
    """Run main with DescribeUser answering user, or a missing user when it is None.

    after, when given, answers the re-read that follows the writes.
    """
    module._client = module._client or Mock()
    describe = {"return_value": user} if after is UNCHANGED else {"side_effect": [user, after]}
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "describe_user", **describe),
        pytest.raises((ModuleExit, ModuleFail)) as raised,
    ):
        plugin.main()

    return raised.value, require


def test_module_contract():
    options = assert_module_contract(plugin)
    spec = options["argument_spec"]
    assert spec["server_id"]["required"] is True
    assert spec["user_name"]["required"] is True
    assert spec["policy"]["type"] == "json"
    assert spec["purge_tags"]["default"] is True
    assert "default" not in spec["tags"]


def test_documented_user_matches_sdk_shape():
    contains = documented_returns(plugin)["user"]["contains"]
    assert_documents_shape(contains, "transfer", "DescribedUser")


def test_create_requires_role():
    result, _require = run(FakeModule(params()))
    assert result.values["msg"] == "role is required to create Transfer Family user example on server " + SERVER_ID


def test_creates_user_with_the_first_key_then_imports_the_rest():
    client = Mock()
    module = FakeModule(
        params(role=ROLE, home_directory="/bucket/home", ssh_public_keys=[KEY_A, KEY_B], tags={"a": "b"}),
        client=client,
    )
    result, _require = run(module)

    client.create_user.assert_called_once_with(
        HomeDirectory="/bucket/home",
        Role=ROLE,
        ServerId=SERVER_ID,
        SshPublicKeyBody=KEY_A,
        Tags=[{"Key": "a", "Value": "b"}],
        UserName="example",
        aws_retry=True,
    )
    bodies = [call.kwargs["SshPublicKeyBody"] for call in client.import_ssh_public_key.call_args_list]
    assert bodies == [KEY_B]
    assert result.values["changed"] is True


def test_create_with_one_key_imports_nothing_afterwards():
    client = Mock()
    run(FakeModule(params(role=ROLE, ssh_public_keys=[KEY_A]), client=client))

    assert client.create_user.call_args.kwargs["SshPublicKeyBody"] == KEY_A
    client.import_ssh_public_key.assert_not_called()


def test_create_sends_duplicate_key_material_once():
    client = Mock()
    run(FakeModule(params(role=ROLE, ssh_public_keys=[KEY_A, "ssh-ed25519 AAAAKEYA other"]), client=client))

    assert client.create_user.call_args.kwargs["SshPublicKeyBody"] == KEY_A
    client.import_ssh_public_key.assert_not_called()


def test_duplicate_key_material_is_imported_once():
    client = Mock()
    keys = [KEY_B, "ssh-ed25519 AAAAKEYB other"]
    run(FakeModule(params(ssh_public_keys=[KEY_A, *keys]), client=client), described())

    client.import_ssh_public_key.assert_called_once_with(
        ServerId=SERVER_ID, UserName="example", SshPublicKeyBody=KEY_B, aws_retry=True
    )


def test_check_mode_create_predicts_without_writing():
    client = Mock()
    module = FakeModule(params(role=ROLE, ssh_public_keys=[KEY_A]), check_mode=True, client=client)
    result, _require = run(module)

    client.create_user.assert_not_called()
    user = result.values["user"]
    assert user["role"] == ROLE
    assert user["server_id"] == SERVER_ID
    assert user["ssh_public_keys"] == [{"ssh_public_key_body": KEY_A}]
    assert user["tags"] == {}


def test_converged_user_is_unchanged():
    client = Mock()
    module = FakeModule(params(role=ROLE, home_directory="/bucket/home", ssh_public_keys=[KEY_A]), client=client)
    result, _require = run(module, described())

    client.update_user.assert_not_called()
    client.import_ssh_public_key.assert_not_called()
    assert result.values["changed"] is False
    assert result.values["user"]["server_id"] == SERVER_ID


def test_key_comment_is_not_compared():
    client = Mock()
    result, _require = run(
        FakeModule(params(ssh_public_keys=["ssh-ed25519 AAAAKEYA other"]), client=client), described()
    )
    assert result.values["changed"] is False


def test_keys_are_replaced_importing_before_deleting():
    client = Mock()
    calls = []
    client.delete_ssh_public_key.side_effect = lambda **kwargs: calls.append("delete")
    client.import_ssh_public_key.side_effect = lambda **kwargs: calls.append("import")
    run(FakeModule(params(ssh_public_keys=[KEY_B]), client=client), described())

    client.delete_ssh_public_key.assert_called_once_with(
        ServerId=SERVER_ID, UserName="example", SshPublicKeyId="key-a", aws_retry=True
    )
    assert calls == ["import", "delete"]


@pytest.mark.parametrize(("kept", "expected"), [(48, ["import", "delete"]), (49, ["delete", "import"])])
def test_keys_are_deleted_first_only_past_the_key_quota(kept, expected):
    current = [
        {"SshPublicKeyBody": f"ssh-ed25519 AAAAKEEP{index}", "SshPublicKeyId": f"key-{index}"} for index in range(kept)
    ]
    current.append({"SshPublicKeyBody": KEY_A, "SshPublicKeyId": "key-a"})
    client = Mock()
    calls = []
    client.delete_ssh_public_key.side_effect = lambda **kwargs: calls.append("delete")
    client.import_ssh_public_key.side_effect = lambda **kwargs: calls.append("import")
    desired = [key["SshPublicKeyBody"] for key in current[:kept]] + [KEY_B]
    run(FakeModule(params(ssh_public_keys=desired), client=client), described(SshPublicKeys=current))

    assert calls == expected


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("exists", [False, True])
def test_policy_that_is_not_json_fails_before_any_write(check_mode, exists):
    client = Mock()
    module = FakeModule(params(policy="not json", role=ROLE), check_mode=check_mode, client=client)
    result, _require = run(module, described() if exists else None)

    assert isinstance(result, ModuleFail)
    assert "is not a JSON document" in result.values["msg"]
    client.create_user.assert_not_called()
    client.update_user.assert_not_called()


def test_user_deleted_during_the_run_fails():
    client = Mock()
    client.delete_ssh_public_key.side_effect = sdk_error("ResourceNotFoundException", "DeleteSshPublicKey")
    result, _require = run(FakeModule(params(ssh_public_keys=[]), client=client), described(), after=None)

    assert isinstance(result, ModuleFail)
    assert result.values == {
        "changed": False,
        "msg": f"Transfer Family user example on server {SERVER_ID} was deleted during the run",
    }


def test_current_keys_that_share_key_material_are_all_removed():
    client = Mock()
    keys = [
        {"SshPublicKeyBody": KEY_A, "SshPublicKeyId": "key-a"},
        {"SshPublicKeyBody": "ssh-ed25519 AAAAKEYA other-comment", "SshPublicKeyId": "key-a2"},
    ]
    run(FakeModule(params(ssh_public_keys=[]), client=client), described(SshPublicKeys=keys))

    assert [call.kwargs["SshPublicKeyId"] for call in client.delete_ssh_public_key.call_args_list] == [
        "key-a",
        "key-a2",
    ]


def test_rejected_key_import_keeps_the_current_keys():
    client = Mock()
    client.import_ssh_public_key.side_effect = sdk_error("InvalidRequestException", "ImportSshPublicKey")
    result, _require = run(FakeModule(params(ssh_public_keys=[KEY_B]), client=client), described())

    assert isinstance(result, ModuleFail)
    assert result.values["changed"] is False
    client.delete_ssh_public_key.assert_not_called()


def test_empty_key_list_removes_every_key():
    client = Mock()
    run(FakeModule(params(ssh_public_keys=[]), client=client), described())
    client.delete_ssh_public_key.assert_called_once()
    client.import_ssh_public_key.assert_not_called()


def test_omitted_keys_are_left_alone():
    client = Mock()
    run(FakeModule(params(home_directory="/other"), client=client), described())
    client.delete_ssh_public_key.assert_not_called()


def test_only_differing_fields_are_updated():
    client = Mock()
    run(FakeModule(params(role=ROLE, home_directory="/other"), client=client), described())
    client.update_user.assert_called_once_with(
        ServerId=SERVER_ID, UserName="example", HomeDirectory="/other", aws_retry=True
    )


def test_policy_is_compared_without_order():
    client = Mock()
    reordered = {"Statement": [{"Resource": "*", "Action": "s3:GetObject", "Effect": "Allow"}], "Version": "2012-10-17"}
    current = described(Policy=json.dumps(POLICY))
    result, _require = run(FakeModule(params(policy=json.dumps(reordered)), client=client), current)

    client.update_user.assert_not_called()
    assert result.values["changed"] is False


def test_changed_policy_is_sent():
    client = Mock()
    run(FakeModule(params(policy=json.dumps(POLICY)), client=client), described())
    assert client.update_user.call_args.kwargs["Policy"] == json.dumps(POLICY)


def test_mappings_are_compared_by_entry_and_supplied_type():
    client = Mock()
    current = described(
        HomeDirectoryMappings=[
            {"Entry": "/b", "Target": "/bucket/b", "Type": "DIRECTORY"},
            {"Entry": "/a", "Target": "/bucket/a", "Type": "DIRECTORY"},
        ]
    )
    mappings = [
        {"entry": "/a", "target": "/bucket/a", "type": None},
        {"entry": "/b", "target": "/bucket/b", "type": "DIRECTORY"},
    ]
    result, _require = run(FakeModule(params(home_directory_mappings=mappings), client=client), current)
    assert result.values["changed"] is False


@pytest.mark.parametrize(
    ("current", "desired"),
    [
        pytest.param(
            [{"Entry": "/a", "Target": "/bucket/a"}],
            [{"Entry": "/b", "Target": "/bucket/a"}],
            id="entry-set-differs",
        ),
        pytest.param(
            [{"Entry": "/a", "Target": "/bucket/a"}, {"Entry": "/a", "Target": "/bucket/a"}],
            [{"Entry": "/a", "Target": "/bucket/a"}],
            id="duplicate-current-entries",
        ),
        pytest.param(
            [{"Entry": "/a", "Target": "/bucket/a", "Type": "DIRECTORY"}],
            [{"Entry": "/a", "Target": "/bucket/a", "Type": "FILE"}],
            id="supplied-type-differs",
        ),
        pytest.param(
            [{"Entry": "/a", "Target": "/bucket/a"}],
            [{"Entry": "/a", "Target": "/bucket/b"}],
            id="target-differs",
        ),
    ],
)
def test_mappings_differ(current, desired):
    assert plugin.mappings_differ(current, desired) is True


def test_changed_mappings_are_sent_whole():
    client = Mock()
    mappings = [{"entry": "/", "target": "/bucket/home", "type": None}]
    run(FakeModule(params(home_directory_mappings=mappings), client=client), described())
    assert client.update_user.call_args.kwargs["HomeDirectoryMappings"] == [{"Entry": "/", "Target": "/bucket/home"}]


@pytest.mark.parametrize(
    ("current", "changed"),
    [
        ({"Uid": 1, "Gid": 2, "SecondaryGids": [4, 3]}, False),
        ({"Uid": 1, "Gid": 2}, True),
        (None, True),
    ],
)
def test_posix_profile_secondary_gids_are_compared_as_a_set(current, changed):
    client = Mock()
    profile = {"uid": 1, "gid": 2, "secondary_gids": [3, 4]}
    user = described(PosixProfile=current) if current else described()
    result, _require = run(FakeModule(params(posix_profile=profile), client=client), user)
    assert result.values["changed"] is changed


def test_check_mode_update_predicts_without_writing():
    client = Mock()
    module = FakeModule(
        params(home_directory="/other", ssh_public_keys=[KEY_B], tags={"a": "b"}), check_mode=True, client=client
    )
    result, _require = run(module, described())

    client.update_user.assert_not_called()
    client.import_ssh_public_key.assert_not_called()
    user = result.values["user"]
    assert user["home_directory"] == "/other"
    assert user["ssh_public_keys"] == [{"ssh_public_key_body": KEY_B}]
    assert user["tags"] == {"a": "b"}


def test_check_mode_update_predicts_tag_removal():
    client = Mock()
    current = described(Tags=[{"Key": "old", "Value": "x"}, {"Key": "keep", "Value": "y"}])
    module = FakeModule(params(tags={"keep": "y"}), check_mode=True, client=client)
    result, _require = run(module, current)

    client.untag_resource.assert_not_called()
    assert result.values["changed"] is True
    assert result.values["user"]["tags"] == {"keep": "y"}


def test_import_failure_reports_the_earlier_update():
    client = Mock()
    client.import_ssh_public_key.side_effect = sdk_error("InvalidRequestException", "ImportSshPublicKey")
    module = FakeModule(params(home_directory="/other", ssh_public_keys=[KEY_A, KEY_B]), client=client)
    result, _require = run(module, described())

    assert result.values["changed"] is True
    assert result.values["msg"].startswith("Unable to import an SSH public key")


def test_absent_deletes_the_user():
    client = Mock()
    result, _require = run(FakeModule(params(state="absent"), client=client), described())

    client.delete_user.assert_called_once_with(ServerId=SERVER_ID, UserName="example", aws_retry=True)
    assert result.values["changed"] is True


@pytest.mark.parametrize("check_mode", [False, True])
def test_absent_missing_user_is_unchanged(check_mode):
    client = Mock()
    result, _require = run(FakeModule(params(state="absent"), check_mode=check_mode, client=client))

    client.delete_user.assert_not_called()
    assert result.values == {"changed": False, "state": "absent"}


def test_delete_failure_is_reported():
    client = Mock()
    client.delete_user.side_effect = sdk_error("AccessDeniedException", "DeleteUser")
    result, _require = run(FakeModule(params(state="absent"), client=client), described())

    assert isinstance(result, ModuleFail)
    assert result.values.get("changed", False) is False
    assert result.values["msg"].startswith("Unable to delete Transfer Family user example")


def test_user_deleted_elsewhere_is_unchanged():
    client = Mock()
    client.delete_user.side_effect = sdk_error("ResourceNotFoundException", "DeleteUser")
    result, _require = run(FakeModule(params(state="absent"), client=client), described())
    assert result.values == {"changed": False, "state": "absent"}


def write_methods(require):
    """Return the methods of the last require_client_methods call, the one that gates the writes."""
    return require.call_args.args[3]


def test_create_gates_the_request_fields_and_key_import():
    module = FakeModule(
        params(role=ROLE, home_directory="/bucket/home", ssh_public_keys=[KEY_A], tags={"a": "b"}), client=Mock()
    )
    _result, require = run(module)

    methods = write_methods(require)
    assert set(methods) == {"create_user", "describe_user"}
    assert set(methods["create_user"]) == {"HomeDirectory", "Role", "ServerId", "SshPublicKeyBody", "Tags", "UserName"}


def test_create_gates_key_import_for_additional_keys():
    _result, require = run(FakeModule(params(role=ROLE, ssh_public_keys=[KEY_A, KEY_B]), client=Mock()))
    assert write_methods(require)["import_ssh_public_key"] == ("ServerId", "SshPublicKeyBody", "UserName")


@pytest.mark.parametrize(("user", "method"), [(None, "create_user"), (described(), "update_user")])
def test_check_mode_gates_writes_before_exiting(user, method):
    module = FakeModule(params(role=ROLE, home_directory="/other"), check_mode=True, client=Mock())
    result, require = run(module, user)

    assert isinstance(result, ModuleExit)
    assert method in write_methods(require)


def test_create_without_keys_does_not_gate_key_import():
    _result, require = run(FakeModule(params(role=ROLE), client=Mock()))

    methods = write_methods(require)
    assert "import_ssh_public_key" not in methods
    assert set(methods["create_user"]) == {"Role", "ServerId", "UserName"}


def test_update_gates_only_the_needed_writes():
    current = described(Tags=[{"Key": "old", "Value": "x"}])
    module = FakeModule(params(role=ROLE, home_directory="/other", ssh_public_keys=[KEY_B], tags={"a": "b"}))
    _result, require = run(module, current)

    assert write_methods(require) == {
        "delete_ssh_public_key": ("ServerId", "SshPublicKeyId", "UserName"),
        "import_ssh_public_key": ("ServerId", "SshPublicKeyBody", "UserName"),
        "tag_resource": ("Arn", "Tags"),
        "untag_resource": ("Arn", "TagKeys"),
        "update_user": ("ServerId", "UserName", "HomeDirectory"),
    }


def test_update_of_fields_alone_gates_only_update_user():
    _result, require = run(FakeModule(params(home_directory="/other")), described())
    assert write_methods(require) == {"update_user": ("ServerId", "UserName", "HomeDirectory")}


def test_changed_tags_are_reconciled_on_the_user_arn():
    client = Mock()
    current = described(Tags=[{"Key": "old", "Value": "x"}])
    with patch.object(plugin, "reconcile_transfer_tags") as reconcile:
        result, _require = run(FakeModule(params(tags={"a": "b"}), client=client), current)

    client.update_user.assert_not_called()
    assert reconcile.call_args.args[2:5] == (ARN, {"a": "b"}, ["old"])
    assert result.values["changed"] is True


def test_tags_without_purge_keep_other_tags():
    client = Mock()
    current = described(Tags=[{"Key": "old", "Value": "x"}])
    run(FakeModule(params(tags={"a": "b"}, purge_tags=False), client=client), current)

    client.untag_resource.assert_not_called()
    client.tag_resource.assert_called_once_with(Arn=ARN, Tags=[{"Key": "a", "Value": "b"}], aws_retry=True)


def test_reserved_tag_key_fails_before_any_write():
    client = Mock()
    result, _require = run(FakeModule(params(home_directory="/other", tags={"aws:x": "y"}), client=client), described())

    assert result.values["msg"] == "tag keys beginning with aws: are reserved and cannot be set"
    client.update_user.assert_not_called()
    client.tag_resource.assert_not_called()


def test_key_already_deleted_is_skipped():
    client = Mock()
    client.delete_ssh_public_key.side_effect = sdk_error("ResourceNotFoundException", "DeleteSshPublicKey")
    result, _require = run(FakeModule(params(ssh_public_keys=[]), client=client), described())

    assert isinstance(result, ModuleExit)
    assert result.values["changed"] is False


def test_resulting_tag_limit_fails_before_any_write():
    client = Mock()
    current = described(Tags=[{"Key": f"k{index}", "Value": "v"} for index in range(50)])
    module = FakeModule(params(home_directory="/other", tags={"extra": "v"}, purge_tags=False), client=client)
    result, _require = run(module, current)

    assert isinstance(result, ModuleFail)
    assert "at most 50 entries" in result.values["msg"]
    client.update_user.assert_not_called()
    client.tag_resource.assert_not_called()


def test_tag_failure_after_update_reports_changed():
    client = Mock()
    client.tag_resource.side_effect = sdk_error("InvalidRequestException", "TagResource")
    result, _require = run(FakeModule(params(home_directory="/other", tags={"a": "b"}), client=client), described())

    assert isinstance(result, ModuleFail)
    assert result.values["changed"] is True
    assert result.values["msg"].startswith("Unable to tag")


def test_create_failure_reports_unchanged():
    client = Mock()
    client.create_user.side_effect = sdk_error("InvalidRequestException", "CreateUser")
    result, _require = run(FakeModule(params(role=ROLE, ssh_public_keys=[KEY_A]), client=client))

    assert isinstance(result, ModuleFail)
    assert result.values.get("changed", False) is False
    assert result.values["msg"].startswith("Unable to create")
    client.import_ssh_public_key.assert_not_called()


def test_import_failure_after_create_reports_changed():
    client = Mock()
    client.import_ssh_public_key.side_effect = sdk_error("InvalidRequestException", "ImportSshPublicKey")
    result, _require = run(FakeModule(params(role=ROLE, ssh_public_keys=[KEY_A, KEY_B]), client=client))

    assert isinstance(result, ModuleFail)
    assert result.values["changed"] is True
    assert result.values["msg"].startswith("Unable to import an SSH public key")


def test_update_failure_reports_unchanged():
    client = Mock()
    client.update_user.side_effect = sdk_error("InvalidRequestException", "UpdateUser")
    result, _require = run(FakeModule(params(home_directory="/other"), client=client), described())

    assert isinstance(result, ModuleFail)
    assert result.values.get("changed", False) is False
    assert result.values["msg"].startswith("Unable to update")


def test_create_sends_posix_profile_and_mappings():
    client = Mock()
    module = FakeModule(
        params(
            role=ROLE,
            home_directory_type="LOGICAL",
            home_directory_mappings=[{"entry": "/", "target": "/bucket/home", "type": "DIRECTORY"}],
            posix_profile={"uid": 1, "gid": 2, "secondary_gids": [3]},
        ),
        client=client,
    )
    run(module)

    kwargs = client.create_user.call_args.kwargs
    assert kwargs["HomeDirectoryMappings"] == [{"Entry": "/", "Target": "/bucket/home", "Type": "DIRECTORY"}]
    assert kwargs["PosixProfile"] == {"Gid": 2, "SecondaryGids": [3], "Uid": 1}


def test_posix_profile_without_secondary_gids_keeps_current_ones():
    client = Mock()
    current = described(PosixProfile={"Uid": 1, "Gid": 2, "SecondaryGids": [3, 4]})
    profile = {"uid": 1, "gid": 2, "secondary_gids": None}
    result, _require = run(FakeModule(params(posix_profile=profile), client=client), current)

    client.update_user.assert_not_called()
    assert result.values["changed"] is False


def test_empty_secondary_gids_clear_current_ones():
    client = Mock()
    current = described(PosixProfile={"Uid": 1, "Gid": 2, "SecondaryGids": [3, 4]})
    profile = {"uid": 1, "gid": 2, "secondary_gids": []}
    run(FakeModule(params(posix_profile=profile), client=client), current)

    assert client.update_user.call_args.kwargs["PosixProfile"] == {"Gid": 2, "SecondaryGids": [], "Uid": 1}


@pytest.mark.parametrize("check_mode", [False, True])
def test_uid_change_without_secondary_gids_keeps_current_ones(check_mode):
    client = Mock()
    current = described(PosixProfile={"Uid": 1, "Gid": 2, "SecondaryGids": [3, 4]})
    profile = {"uid": 5, "gid": 2, "secondary_gids": None}
    result, _require = run(FakeModule(params(posix_profile=profile), check_mode=check_mode, client=client), current)

    assert result.values["changed"] is True
    if check_mode:
        client.update_user.assert_not_called()
        assert result.values["user"]["posix_profile"] == {"gid": 2, "secondary_gids": [3, 4], "uid": 5}
    else:
        assert client.update_user.call_args.kwargs["PosixProfile"] == {"Gid": 2, "Uid": 5}


@pytest.mark.parametrize(("home_directory_type", "predicted"), [(None, "PATH"), ("LOGICAL", "LOGICAL")])
def test_check_mode_create_predicts_home_directory_type(home_directory_type, predicted):
    module = FakeModule(params(role=ROLE, home_directory_type=home_directory_type), check_mode=True, client=Mock())
    result, _require = run(module)
    assert result.values["user"]["home_directory_type"] == predicted


def test_check_mode_absent_predicts_delete_without_writing():
    client = Mock()
    result, _require = run(FakeModule(params(state="absent"), check_mode=True, client=client), described())

    client.delete_user.assert_not_called()
    assert result.values["changed"] is True
    assert result.values["user"]["arn"] == ARN
