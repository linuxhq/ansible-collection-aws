from datetime import datetime, timezone
from unittest.mock import Mock, call, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.module_utils import pinpoint_sms_voice
from ansible_collections.linuxhq.aws.plugins.modules import pinpoint_sms_voice_phone_pool as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
    model_mock_client,
)


def run_ensure_present(client, module):
    """Run ensure_present with the tags main() passes, the tags with the Name tag from name."""
    plugin.ensure_present(client, module, dict(module.params.get("tags") or {}, Name=module.params.get("name")))


def test_module_contract():
    options = assert_module_contract(plugin)
    assert options["argument_spec"]["name"] == {"required": True, "type": "str"}
    assert options["required_if"] == [
        ("state", "present", ["message_type"]),
        ("state", "present", ["origination_identity", "pool_id"], True),
    ]
    assert "required_one_of" not in options


@pytest.mark.parametrize("shape_name", ["PoolInformation", "CreatePoolResult", "UpdatePoolResult", "DeletePoolResult"])
def test_documented_returns_cover_the_sdk_shape(shape_name):
    # The pool is a DescribePools item or a create, update or delete response with every member AWS sends.
    assert_documents_shape(documented_returns(plugin)["pool"]["contains"], "pinpoint-sms-voice-v2", shape_name)


def test_optional_create_parameters_are_not_gated_when_omitted():
    client = Mock()
    module = FakeModule(
        {
            "client_token": None,
            "deletion_protection_enabled": None,
            "iso_country_code": None,
            "message_type": "TRANSACTIONAL",
            "name": "main",
            "origination_identity": "sender-1",
            "pool_id": None,
            "purge_tags": True,
            "state": "present",
            "tags": None,
            "wait": False,
            "wait_delay": 5,
            "wait_timeout": 300,
        },
        client=client,
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "ensure_present"),
    ):
        plugin.main()

    methods = require.call_args.args[3]
    assert methods["describe_pools"] == ("PoolIds", "NextToken", "Owner")
    assert methods["list_pool_origination_identities"] == ("PoolId", "NextToken")
    assert methods["create_pool"] == (
        "MessageType",
        "OriginationIdentity",
        "Tags",
    )
    assert "tag_resource" not in methods


def test_module_has_no_deletion_protection_default():
    options = assert_module_contract(plugin)
    assert "default" not in options["argument_spec"]["deletion_protection_enabled"]


def test_omitted_deletion_protection_leaves_an_existing_pool_unchanged():
    client = Mock()
    module = FakeModule(
        {
            "deletion_protection_enabled": None,
            "message_type": "TRANSACTIONAL",
            "name": "primary",
            "purge_tags": True,
            "state": "present",
            "tags": None,
            "wait": False,
        }
    )
    current = {
        "DeletionProtectionEnabled": True,
        "MessageType": "TRANSACTIONAL",
        "PoolId": "pool-1",
        "Status": "ACTIVE",
        "Tags": [{"Key": "Name", "Value": "primary"}],
    }
    with (
        patch.object(plugin, "find_pool", return_value=current),
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    assert not raised.value.values["changed"]
    assert raised.value.values["pool"]["deletion_protection_enabled"]
    client.update_pool.assert_not_called()


def main_params(**overrides):
    params = {
        "client_token": None,
        "deletion_protection_enabled": None,
        "iso_country_code": "US",
        "message_type": "TRANSACTIONAL",
        "name": "main",
        "origination_identity": "phone-1",
        "pool_id": None,
        "purge_tags": True,
        "state": "present",
        "tags": None,
        "wait": False,
        "wait_delay": 5,
        "wait_timeout": 300,
    }
    params.update(overrides)
    return params


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("origination_identity", ["", "  ", None])
def test_present_rejects_empty_origination_identity_before_any_aws_call(origination_identity, check_mode):
    client = Mock()
    module = FakeModule(main_params(origination_identity=origination_identity), check_mode=check_mode, client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(module, "client") as connect,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values["msg"] == "origination_identity must not be empty"
    connect.assert_not_called()
    assert client.mock_calls == []


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("pool_id", [None, "pool-1"])
@pytest.mark.parametrize(
    ("name", "tags"),
    [
        ("main", {"Team": "R&D"}),
        ("main", {"Team": "a,b"}),
        ("main", {"Team#1": "x"}),
        ("main", {"Team": "a\nb"}),
        ("R&D", None),
    ],
    ids=["ampersand", "comma", "hash-key", "newline", "name"],
)
def test_tag_characters_aws_rejects_fail_before_any_aws_call(check_mode, pool_id, name, tags):
    # Pinpoint TagResource rejects these with ValidationException (live), which an existing pool reaches only after
    # UpdatePool and the removal of purged tags. The Name tag comes from name.
    client = Mock()
    module = FakeModule(
        main_params(deletion_protection_enabled=True, name=name, pool_id=pool_id, tags=tags),
        check_mode=check_mode,
        client=client,
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(module, "client") as connect,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values == {
        "msg": "tag keys and values must contain only letters, numbers, spaces, and _ . : / = + - @"
    }
    connect.assert_not_called()
    assert client.mock_calls == []


def test_tags_with_characters_aws_accepts_reach_aws():
    # Pinpoint TagResource accepts these (live).
    tags = {"Team": "a b_.:/=+-@é1", "日本": "٣²", "Sp": "a\u00a0b"}
    client = Mock()
    module = FakeModule(main_params(name="プール é_.:/=+-@1", tags=tags), client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "ensure_present") as ensure_present,
    ):
        plugin.main()

    ensure_present.assert_called_once_with(client, module, dict(tags, Name="プール é_.:/=+-@1"))


@pytest.mark.parametrize("check_mode", [False, True])
def test_name_tag_overridden_by_name_is_not_checked_for_characters(check_mode):
    # name replaces the Name entry in tags, so its rejected characters never reach AWS.
    client = Mock()
    module = FakeModule(
        main_params(name="primary", tags={"Name": "R&D", "Team": "ops"}), check_mode=check_mode, client=client
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "ensure_present") as ensure_present,
    ):
        plugin.main()

    # Tags are validated once, as sent to AWS.
    ensure_present.assert_called_once_with(client, module, {"Name": "primary", "Team": "ops"})


@pytest.mark.parametrize("state", ["absent", "present"])
def test_explicit_pool_id_ignores_an_empty_origination_identity(state):
    module = FakeModule(main_params(origination_identity="", pool_id="pool-1", state=state), client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "ensure_absent") as ensure_absent,
        patch.object(plugin, "ensure_present") as ensure_present,
    ):
        plugin.main()

    assert ensure_present.called is (state == "present")
    assert ensure_absent.called is (state == "absent")


def test_existing_pool_rejects_message_type_change():
    module = FakeModule(
        {
            "deletion_protection_enabled": False,
            "message_type": "TRANSACTIONAL",
            "wait": False,
        }
    )
    with (
        patch.object(
            plugin,
            "find_pool",
            return_value={"MessageType": "PROMOTIONAL", "PoolId": "pool-1"},
        ),
        pytest.raises(ModuleFail) as raised,
    ):
        run_ensure_present(Mock(), module)

    assert "Cannot modify message_type" in raised.value.values["msg"]


def test_missing_explicit_pool_id_is_not_replaced_with_an_unselectable_pool():
    module = FakeModule(
        {
            "deletion_protection_enabled": False,
            "message_type": "TRANSACTIONAL",
            "pool_id": "pool-missing",
            "wait": False,
        }
    )
    with (
        patch.object(plugin, "find_pool", return_value=None),
        pytest.raises(ModuleFail) as raised,
    ):
        run_ensure_present(Mock(), module)

    assert "does not exist" in raised.value.values["msg"]


def test_pool_lookup_uses_name_tag_to_disambiguate_sender_pools():
    module = FakeModule(
        {
            "iso_country_code": None,
            "message_type": "TRANSACTIONAL",
            "name": "second",
            "origination_identity": "sender-1",
            "pool_id": None,
        }
    )
    pools = [
        {"MessageType": "TRANSACTIONAL", "PoolId": "pool-1", "Status": "ACTIVE"},
        {"MessageType": "TRANSACTIONAL", "PoolId": "pool-2", "Status": "ACTIVE"},
    ]

    with (
        patch.object(plugin, "describe_pools", return_value=pools),
        patch.object(
            plugin,
            "pool_with_origination_identities",
            side_effect=lambda client, module, pool, **kwargs: dict(
                pool,
                OriginationIdentities=[
                    {
                        "OriginationIdentity": "sender-1",
                        "OriginationIdentityArn": "arn:aws:sms-voice:us-east-1:123456789012:sender-id/sender-1/US",
                    }
                ],
            ),
        ),
        patch.object(
            plugin,
            "pool_with_tags",
            side_effect=[
                dict(pools[0], Tags=[{"Key": "Name", "Value": "first"}]),
                dict(pools[1], Tags=[{"Key": "Name", "Value": "second"}]),
            ],
        ),
    ):
        result = plugin.find_pool(Mock(), module)

    assert result["PoolId"] == "pool-2"


@pytest.mark.parametrize(
    "origination_identity",
    ["AuP2Mix", "aup2mix", "AUP2MIX", "arn:aws:sms-voice:us-east-1:123456789012:sender-id/AuP2Mix/DE"],
)
def test_pool_lookup_finds_a_sender_id_without_letter_case(origination_identity):
    # Live: a pool lists a sender ID in the case it was associated with and puts it in the ARN in uppercase.
    module = FakeModule(
        {
            "iso_country_code": "DE",
            "message_type": "TRANSACTIONAL",
            "name": "main",
            "origination_identity": origination_identity,
            "pool_id": None,
        }
    )
    pool = {"MessageType": "TRANSACTIONAL", "PoolId": "pool-1", "Status": "ACTIVE"}
    listed = {
        "IsoCountryCode": "DE",
        "OriginationIdentity": "AuP2Mix",
        "OriginationIdentityArn": "arn:aws:sms-voice:us-east-1:123456789012:sender-id/AUP2MIX/DE",
    }

    with (
        patch.object(plugin, "describe_pools", return_value=[pool]),
        patch.object(
            plugin,
            "pool_with_origination_identities",
            side_effect=lambda client, module, pool, **kwargs: dict(pool, OriginationIdentities=[listed]),
        ),
        patch.object(
            plugin,
            "pool_with_tags",
            side_effect=lambda client, module, pool, **kwargs: dict(pool, Tags=[{"Key": "Name", "Value": "main"}]),
        ),
    ):
        result = plugin.find_pool(Mock(), module)

    assert result["PoolId"] == "pool-1"


PHONE_ORIGINATION = {
    "IsoCountryCode": "US",
    "OriginationIdentity": "phone-1",
    "OriginationIdentityArn": "arn:aws:sms-voice:us-east-1:123456789012:phone-number/phone-1",
    "PhoneNumber": "+12065550100",
}
SENDER_ORIGINATION = {
    "IsoCountryCode": "US",
    "OriginationIdentity": "sender-1",
    "OriginationIdentityArn": "arn:aws:sms-voice:us-east-1:123456789012:sender-id/sender-1/US",
}


def create_params(origination_identity, check_mode=False, iso_country_code=None):
    return FakeModule(
        {
            "client_token": None,
            "deletion_protection_enabled": None,
            "iso_country_code": iso_country_code,
            "message_type": "TRANSACTIONAL",
            "name": "second",
            "origination_identity": origination_identity,
            "pool_id": None,
            "purge_tags": True,
            "state": "present",
            "tags": None,
            "wait": False,
        },
        check_mode=check_mode,
    )


def patch_held_pool(pool, origination):
    return (
        patch.object(plugin, "describe_pools", return_value=[pool]),
        patch.object(
            plugin,
            "pool_with_origination_identities",
            return_value=dict(pool, OriginationIdentities=[origination]),
        ),
        patch.object(
            plugin,
            "pool_with_tags",
            side_effect=lambda client, module, pool, **kwargs: dict(pool, Tags=[{"Key": "Name", "Value": "first"}]),
        ),
    )


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize(
    ("pool", "iso_country_code"),
    [
        ({"MessageType": "TRANSACTIONAL", "PoolId": "pool-1", "Status": "ACTIVE"}, None),
        ({"MessageType": "PROMOTIONAL", "PoolId": "pool-1", "Status": "ACTIVE"}, None),
        ({"MessageType": "TRANSACTIONAL", "PoolId": "pool-1", "Status": "ACTIVE"}, "CA"),
    ],
    ids=["other-name", "other-message-type", "other-country"],
)
def test_phone_number_in_a_non_matching_pool_fails_before_create(check_mode, pool, iso_country_code):
    client = Mock()
    module = create_params("phone-1", check_mode=check_mode, iso_country_code=iso_country_code)
    describe, originations, tags = patch_held_pool(pool, PHONE_ORIGINATION)

    with originations, tags, describe as describe_pools, pytest.raises(ModuleFail) as raised:
        run_ensure_present(client, module)

    assert "pool-1" in raised.value.values["msg"]
    assert "pool_id" in raised.value.values["msg"]
    assert not raised.value.values.get("changed")
    assert "Filters" not in describe_pools.call_args.kwargs
    client.create_pool.assert_not_called()


@pytest.mark.parametrize("message_type", ["TRANSACTIONAL", "PROMOTIONAL"])
def test_sender_id_in_another_pool_does_not_conflict_and_creates_pool(message_type):
    client = Mock()
    client.create_pool.return_value = {"PoolId": "pool-2", "Status": "ACTIVE"}
    module = create_params("sender-1")
    pool = {"MessageType": message_type, "PoolId": "pool-1", "Status": "ACTIVE"}
    describe, originations, tags = patch_held_pool(pool, SENDER_ORIGINATION)

    with describe, originations, tags, pytest.raises(ModuleExit) as raised:
        run_ensure_present(client, module)

    assert raised.value.values["changed"] is True
    assert raised.value.values["pool_id"] == "pool-2"
    assert client.create_pool.call_args.kwargs["OriginationIdentity"] == "sender-1"


def test_identity_in_another_country_pool_does_not_conflict():
    module = FakeModule(
        {
            "iso_country_code": "US",
            "message_type": "TRANSACTIONAL",
            "name": "second",
            "origination_identity": "sender-1",
            "pool_id": None,
        }
    )
    pool = {"MessageType": "TRANSACTIONAL", "PoolId": "pool-1", "Status": "ACTIVE"}

    with (
        patch.object(plugin, "describe_pools", return_value=[pool]),
        patch.object(
            plugin,
            "pool_with_origination_identities",
            return_value=dict(
                pool,
                OriginationIdentities=[
                    {
                        "IsoCountryCode": "CA",
                        "OriginationIdentity": "sender-1",
                        "OriginationIdentityArn": "arn:aws:sms-voice:us-east-1:123456789012:sender-id/sender-1/CA",
                    }
                ],
            ),
        ),
        patch.object(plugin, "pool_with_tags") as pool_with_tags,
    ):
        assert plugin.find_pool(Mock(), module) is None

    pool_with_tags.assert_not_called()


def test_check_mode_projects_new_pool_identity_and_name_tag():
    client = Mock()
    module = FakeModule(
        {
            "deletion_protection_enabled": True,
            "iso_country_code": "US",
            "message_type": "TRANSACTIONAL",
            "name": "primary",
            "origination_identity": "phone-1",
            "pool_id": None,
            "purge_tags": True,
            "state": "present",
            "tags": {"Environment": "test"},
            "wait": False,
        },
        check_mode=True,
    )
    with (
        patch.object(plugin, "find_pool", return_value=None),
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    pool = raised.value.values["pool"]
    assert raised.value.values["changed"]
    assert pool["origination_identities"] == [{"iso_country_code": "US", "origination_identity": "phone-1"}]
    assert pool["tags"] == {"Environment": "test", "Name": "primary"}
    client.create_pool.assert_not_called()


PHONE_ARN = "arn:aws:sms-voice:us-east-1:123456789012:phone-number/phone-1"
SENDER_ARN = "arn:aws:sms-voice:us-east-1:123456789012:sender-id/sender-1/US"


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize(
    ("origination_identity", "iso_country_code", "expected"),
    [
        # AWS requires a phone number's country to create a pool from it.
        (
            PHONE_ARN,
            "US",
            {"iso_country_code": "US", "origination_identity": "phone-1", "origination_identity_arn": PHONE_ARN},
        ),
        (
            SENDER_ARN,
            None,
            {"iso_country_code": "US", "origination_identity": "sender-1", "origination_identity_arn": SENDER_ARN},
        ),
        ("phone-1", None, {"origination_identity": "phone-1"}),
    ],
    ids=["phone-number-arn", "sender-id-arn", "id"],
)
def test_new_pool_predicts_listed_origination_identity(check_mode, origination_identity, iso_country_code, expected):
    client = Mock()
    client.create_pool.return_value = {"MessageType": "TRANSACTIONAL", "PoolId": "pool-2", "Status": "CREATING"}
    module = create_params(origination_identity, check_mode=check_mode, iso_country_code=iso_country_code)
    with (
        patch.object(plugin, "find_pool", return_value=None),
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    assert raised.value.values["changed"]
    assert raised.value.values["pool"]["origination_identities"] == [expected]
    assert client.create_pool.called is not check_mode


@pytest.mark.parametrize("wait, expected", [(False, "CREATING"), (True, "ACTIVE")])
def test_new_pool_check_mode_predicts_the_status_a_real_run_returns(wait, expected):
    module = create_params("phone-1", check_mode=True)
    module.params["wait"] = wait
    client = Mock()
    with (
        patch.object(plugin, "find_pool", return_value=None),
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    client.create_pool.assert_not_called()
    assert raised.value.values["changed"] is True
    assert raised.value.values["pool"]["status"] == expected


def test_check_mode_preserves_existing_empty_pool_identities():
    current = {
        "DeletionProtectionEnabled": False,
        "MessageType": "TRANSACTIONAL",
        "OriginationIdentities": [],
        "PoolArn": "arn:pool",
        "PoolId": "pool-1",
        "Status": "ACTIVE",
        "Tags": [{"Key": "Name", "Value": "primary"}],
    }
    module = FakeModule(
        {
            "deletion_protection_enabled": True,
            "iso_country_code": "US",
            "message_type": "TRANSACTIONAL",
            "name": "primary",
            "origination_identity": "phone-1",
            "pool_id": "pool-1",
            "purge_tags": True,
            "state": "present",
            "tags": None,
            "wait": False,
        },
        check_mode=True,
    )
    with (
        patch.object(plugin, "find_pool", return_value=current),
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(Mock(), module)

    assert raised.value.values["pool"]["origination_identities"] == []


def test_no_wait_creation_uses_create_result_without_retagging():
    client = Mock()
    client.create_pool.return_value = {
        "PoolArn": "arn:pool",
        "PoolId": "pool-1",
        "Status": "CREATING",
    }
    module = FakeModule(
        {
            "client_token": None,
            "deletion_protection_enabled": False,
            "iso_country_code": "US",
            "message_type": "TRANSACTIONAL",
            "name": "primary",
            "origination_identity": "phone-1",
            "pool_id": None,
            "purge_tags": True,
            "state": "present",
            "tags": {"Environment": "test"},
            "wait": False,
        }
    )
    with (
        patch.object(plugin, "find_pool", return_value=None),
        patch.object(plugin, "get_pool_by_id") as get_pool_by_id,
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    assert raised.value.values["pool"]["tags"] == {"Environment": "test", "Name": "primary"}
    get_pool_by_id.assert_not_called()
    client.tag_resource.assert_not_called()


def test_no_wait_update_waits_for_transition_and_rechecks_state():
    client = Mock()
    module = FakeModule(
        {
            "deletion_protection_enabled": True,
            "message_type": "TRANSACTIONAL",
            "name": "primary",
            "pool_id": None,
            "purge_tags": True,
            "state": "present",
            "tags": None,
            "wait": False,
        }
    )
    transitioning = {
        "DeletionProtectionEnabled": False,
        "MessageType": "TRANSACTIONAL",
        "PoolId": "pool-1",
        "Status": "CREATING",
        "Tags": [{"Key": "Name", "Value": "primary"}],
    }
    active = dict(
        transitioning,
        DeletionProtectionEnabled=True,
        Status="ACTIVE",
    )
    with (
        patch.object(plugin, "find_pool", return_value=transitioning),
        patch.object(plugin, "wait_for_pool_active", return_value=active) as wait_for_pool_active,
        patch.object(plugin, "pool_with_details", side_effect=lambda client, module, pool: pool),
        patch.object(plugin, "get_pool_by_id") as get_pool_by_id,
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    wait_for_pool_active.assert_called_once_with(client, module, "pool-1")
    get_pool_by_id.assert_not_called()
    client.update_pool.assert_not_called()
    assert not raised.value.values["changed"]


def test_deleting_pool_stops_activation_wait():
    module = FakeModule({"state": "present", "wait_delay": 1, "wait_timeout": 10})
    with (
        patch.object(plugin.time, "monotonic", side_effect=[0, 1]),
        patch.object(
            plugin,
            "describe_pools",
            return_value=[{"PoolId": "pool-1", "Status": "DELETING"}],
        ),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_pool_active(Mock(), module, "pool-1")

    assert raised.value.values["status"] == "DELETING"


@pytest.mark.parametrize("changed", [False, True])
def test_present_activation_wait_fails_when_a_seen_pool_disappears(changed):
    module = FakeModule({"state": "present", "wait_delay": 1, "wait_timeout": 10})
    with (
        patch.object(plugin.time, "monotonic", side_effect=[0, 1, 1, 1]),
        patch.object(plugin.time, "sleep") as sleep,
        patch.object(plugin, "describe_pools", side_effect=[[{"PoolId": "pool-1", "Status": "CREATING"}], []]),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_pool_active(Mock(), module, "pool-1", changed=changed)

    assert raised.value.values["changed"] is changed
    assert raised.value.values["msg"] == (
        "AWS End User Messaging SMS phone pool pool-1 was deleted while waiting for it to become active"
    )
    sleep.assert_called_once()


def test_present_activation_wait_polls_until_a_new_pool_is_visible():
    module = FakeModule({"state": "present", "tags": None, "wait_delay": 1, "wait_timeout": 10})
    with (
        patch.object(plugin.time, "monotonic", side_effect=[0, 1, 1, 1]),
        patch.object(plugin.time, "sleep"),
        patch.object(plugin, "describe_pools", side_effect=[[], [{"PoolId": "pool-1", "Status": "ACTIVE"}]]),
    ):
        result = plugin.wait_for_pool_active(Mock(), module, "pool-1")

    assert result["Status"] == "ACTIVE"


def test_absent_activation_wait_accepts_external_deletion():
    module = FakeModule({"state": "absent", "wait_delay": 1, "wait_timeout": 10})
    deleting = {"PoolId": "pool-1", "Status": "DELETING"}
    with (
        patch.object(plugin.time, "monotonic", side_effect=[0, 1]),
        patch.object(plugin, "describe_pools", return_value=[deleting]),
    ):
        result = plugin.wait_for_pool_active(Mock(), module, "pool-1")

    assert result == deleting


def test_absent_activation_wait_accepts_disappearing_pool():
    module = FakeModule({"state": "absent", "wait_delay": 1, "wait_timeout": 10})
    with (
        patch.object(plugin.time, "monotonic", side_effect=[0, 1]),
        patch.object(plugin, "describe_pools", return_value=[]),
    ):
        result = plugin.wait_for_pool_active(Mock(), module, "pool-1")

    assert result == {}


def test_wait_checks_tag_changes_against_the_settled_pool():
    # The tag limit is checked against the tags the pool has once ACTIVE, not those it had while transitioning.
    client = Mock()
    module = FakeModule(
        {
            "deletion_protection_enabled": None,
            "message_type": "TRANSACTIONAL",
            "name": "primary",
            "pool_id": None,
            "purge_tags": False,
            "state": "present",
            "tags": {"new": "tag"},
            "wait": True,
        }
    )
    transitioning = {
        "MessageType": "TRANSACTIONAL",
        "PoolArn": "arn:aws:sms-voice:us-east-1:123456789012:pool/pool-1",
        "PoolId": "pool-1",
        "Status": "CREATING",
        "Tags": [{"Key": "Name", "Value": "primary"}] + [{"Key": f"key{index}", "Value": "v"} for index in range(199)],
    }
    active = dict(transitioning, Status="ACTIVE", Tags=[{"Key": "Name", "Value": "primary"}])
    with (
        patch.object(plugin, "find_pool", return_value=transitioning),
        patch.object(plugin, "wait_for_pool_active", return_value=active) as wait_for_pool_active,
        patch.object(plugin, "pool_with_details", side_effect=lambda client, module, pool: pool),
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    wait_for_pool_active.assert_called_once_with(client, module, "pool-1")
    assert raised.value.values["changed"] is True
    client.tag_resource.assert_called_once()


@pytest.mark.parametrize("waited", [{}, {"PoolId": "pool-1", "Status": "DELETING"}])
def test_absent_stops_when_wait_observes_external_deletion(waited):
    client = Mock()
    module = FakeModule({"pool_id": "pool-1", "state": "absent"})
    with (
        patch.object(
            plugin,
            "describe_pools",
            return_value=[
                {
                    "DeletionProtectionEnabled": True,
                    "PoolId": "pool-1",
                    "Status": "CREATING",
                }
            ],
        ),
        patch.object(plugin, "wait_for_pool_active", return_value=waited),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is False
    assert "pool" not in raised.value.values
    client.update_pool.assert_not_called()
    client.delete_pool.assert_not_called()


def test_absent_reports_changed_when_pool_is_deleted_elsewhere_after_disabling_protection():
    client = notify_client(supported=False)
    client.update_pool.return_value = active_pool(DeletionProtectionEnabled=False, Status="UPDATING")
    module = FakeModule(main_params(pool_id="pool-1", state="absent"))
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "describe_pools", return_value=[active_pool(DeletionProtectionEnabled=True)]),
        patch.object(
            plugin, "wait_for_pool_active", return_value={"PoolId": "pool-1", "Status": "DELETING"}
        ) as wait_for_pool_active,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    # Deletion protection was already disabled, so the run changed the pool even though another actor deleted it.
    assert raised.value.values["changed"] is True
    wait_for_pool_active.assert_called_once_with(client, module, "pool-1", changed=True)
    client.update_pool.assert_called_once_with(PoolId="pool-1", DeletionProtectionEnabled=False, aws_retry=True)
    client.delete_pool.assert_not_called()


def test_check_mode_absent_treats_deleting_pool_as_absent():
    client = Mock()
    module = FakeModule({"pool_id": "pool-1", "state": "absent"}, check_mode=True)
    with (
        patch.object(
            plugin,
            "describe_pools",
            return_value=[{"PoolId": "pool-1", "Status": "DELETING"}],
        ),
        patch.object(plugin, "wait_for_pool_active") as wait_for_pool_active,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is False
    assert "pool" not in raised.value.values
    wait_for_pool_active.assert_not_called()
    client.update_pool.assert_not_called()
    client.delete_pool.assert_not_called()


def test_absent_tolerates_disappearing_deletion_protection_update():
    client = Mock()
    client.update_pool.side_effect = plugin.ClientError(
        {"Error": {"Code": "ResourceNotFoundException", "Message": "gone"}},
        "UpdatePool",
    )
    module = FakeModule({"pool_id": "pool-1", "state": "absent"})
    with (
        patch.object(plugin, "require_client_methods"),
        # No notify configuration uses the pool.
        patch.object(plugin, "require_no_notify_configurations"),
        patch.object(
            plugin,
            "describe_pools",
            return_value=[
                {
                    "DeletionProtectionEnabled": True,
                    "PoolId": "pool-1",
                    "Status": "ACTIVE",
                }
            ],
        ),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is False
    client.delete_pool.assert_not_called()


def test_absent_disables_deletion_protection_before_deleting():
    client = Mock()
    client.update_pool.return_value = {
        "DeletionProtectionEnabled": False,
        "PoolId": "pool-1",
        "Status": "CREATING",
    }
    client.delete_pool.return_value = {"PoolId": "pool-1", "Status": "DELETING"}
    module = FakeModule({"pool_id": "pool-1", "state": "absent"})

    with (
        patch.object(plugin, "require_client_methods"),
        # No notify configuration uses the pool.
        patch.object(plugin, "require_no_notify_configurations"),
        patch.object(
            plugin,
            "describe_pools",
            return_value=[
                {
                    "DeletionProtectionEnabled": True,
                    "PoolId": "pool-1",
                    "Status": "ACTIVE",
                }
            ],
        ),
        patch.object(plugin, "wait_for_pool_active") as wait_for_pool_active,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    client.update_pool.assert_called_once_with(
        PoolId="pool-1",
        DeletionProtectionEnabled=False,
        aws_retry=True,
    )
    wait_for_pool_active.assert_called_once_with(client, module, "pool-1", changed=True)
    client.delete_pool.assert_called_once_with(PoolId="pool-1", aws_retry=True)
    assert raised.value.values["changed"]


def test_describe_pool_returns_the_described_pool_without_comparing_its_id():
    pool = {"PoolId": "pool-2", "Status": "ACTIVE"}
    with patch.object(plugin, "describe_pools", return_value=[pool]) as describe:
        result = plugin.describe_pool(Mock(), FakeModule({}), "arn:aws:sms-voice:us-east-1:1:pool/pool-1")

    assert result == pool
    assert describe.call_args.kwargs == {"changed": False, "PoolIds": ["arn:aws:sms-voice:us-east-1:1:pool/pool-1"]}


def test_absent_does_not_return_stale_data_when_delete_races():
    missing = plugin.ClientError(
        {"Error": {"Code": "ResourceNotFoundException", "Message": "gone"}},
        "DeletePool",
    )
    client = Mock()
    client.delete_pool.side_effect = missing
    module = FakeModule({"pool_id": "pool-1", "state": "absent"})
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(
            plugin,
            "describe_pools",
            return_value=[active_pool(DeletionProtectionEnabled=False)],
        ),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is False
    assert "pool" not in raised.value.values


def test_absent_delete_race_after_disabling_deletion_protection_reports_changed():
    client = Mock()
    client.update_pool.return_value = active_pool(DeletionProtectionEnabled=False)
    client.delete_pool.side_effect = not_found()
    module = FakeModule({"pool_id": "pool-1", "state": "absent"})
    with (
        patch.object(plugin, "require_client_methods"),
        # No notify configuration uses the pool.
        patch.object(plugin, "require_no_notify_configurations"),
        patch.object(plugin, "describe_pools", return_value=[active_pool(DeletionProtectionEnabled=True)]),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is True
    assert "pool" not in raised.value.values


def test_wait_reuses_the_described_pool_after_update():
    client = Mock()
    client.update_pool.return_value = {
        "DeletionProtectionEnabled": True,
        "MessageType": "TRANSACTIONAL",
        "PoolArn": "arn:pool",
        "PoolId": "pool-1",
        "Status": "CREATING",
    }
    module = FakeModule(
        {
            "deletion_protection_enabled": True,
            "message_type": "TRANSACTIONAL",
            "name": "primary",
            "pool_id": None,
            "purge_tags": True,
            "state": "present",
            "tags": None,
            "wait": True,
        }
    )
    current = {
        "DeletionProtectionEnabled": False,
        "MessageType": "TRANSACTIONAL",
        "OriginationIdentities": [],
        "PoolArn": "arn:pool",
        "PoolId": "pool-1",
        "Status": "ACTIVE",
        "Tags": [{"Key": "Name", "Value": "primary"}],
    }
    active = dict(client.update_pool.return_value, Status="ACTIVE")
    detailed = dict(active, OriginationIdentities=[], Tags=current["Tags"])
    with (
        patch.object(plugin, "find_pool", return_value=current),
        patch.object(plugin, "wait_for_pool_active", return_value=active) as wait_for_pool_active,
        patch.object(plugin, "pool_with_details", return_value=detailed) as pool_with_details,
        patch.object(plugin, "get_pool_by_id") as get_pool_by_id,
        patch.object(plugin, "reconcile_arn_tags"),
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    wait_for_pool_active.assert_called_once_with(client, module, "pool-1", changed=True)
    pool_with_details.assert_called_once_with(client, module, active, changed=True)
    get_pool_by_id.assert_not_called()
    assert raised.value.values["changed"]
    assert raised.value.values["pool"]["deletion_protection_enabled"] is True
    assert raised.value.values["pool"]["status"] == "ACTIVE"


def test_get_pool_by_id_adds_details_to_the_described_pool():
    pool = {"PoolId": "pool-1", "Status": "ACTIVE"}
    with (
        patch.object(plugin, "describe_pools", return_value=[pool]),
        patch.object(plugin, "pool_with_details", return_value="detailed") as pool_with_details,
    ):
        assert plugin.get_pool_by_id("client", "module", "pool-1") == "detailed"

    pool_with_details.assert_called_once_with("client", "module", pool, changed=False)


@pytest.mark.parametrize("wait", [False, True])
def test_present_reports_a_deleting_pool_id_as_missing(wait):
    client = Mock()
    module = FakeModule(
        {
            "deletion_protection_enabled": None,
            "iso_country_code": None,
            "message_type": "TRANSACTIONAL",
            "name": "primary",
            "origination_identity": None,
            "pool_id": "pool-1",
            "purge_tags": True,
            "state": "present",
            "tags": None,
            "wait": wait,
            "wait_delay": 1,
            "wait_timeout": 60,
        }
    )
    with (
        patch.object(plugin, "describe_pools", return_value=[{"PoolId": "pool-1", "Status": "DELETING"}]),
        patch.object(plugin, "pool_with_details") as pool_with_details,
        pytest.raises(ModuleFail) as raised,
    ):
        run_ensure_present(client, module)

    pool_with_details.assert_not_called()
    assert raised.value.values["msg"] == "Pinpoint SMS Voice V2 pool pool-1 does not exist"
    client.create_pool.assert_not_called()
    client.delete_pool.assert_not_called()


def test_explicit_pool_id_does_not_require_origination_identity():
    client = Mock()
    module = FakeModule(
        {
            "deletion_protection_enabled": None,
            "iso_country_code": None,
            "message_type": "TRANSACTIONAL",
            "name": "primary",
            "origination_identity": None,
            "pool_id": "pool-1",
            "purge_tags": True,
            "state": "present",
            "tags": None,
            "wait": False,
        }
    )
    current = {
        "MessageType": "TRANSACTIONAL",
        "PoolId": "pool-1",
        "Status": "ACTIVE",
        "Tags": [{"Key": "Name", "Value": "primary"}],
    }
    with (
        patch.object(plugin, "get_pool_by_id", return_value=current) as get_pool,
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    get_pool.assert_called_once_with(client, module, "pool-1")
    assert raised.value.values["changed"] is False
    assert raised.value.values["pool_id"] == "pool-1"
    client.create_pool.assert_not_called()


def active_pool(**overrides):
    pool = {
        "DeletionProtectionEnabled": False,
        "MessageType": "TRANSACTIONAL",
        "OriginationIdentities": [],
        "PoolArn": "arn:pool",
        "PoolId": "pool-1",
        "Status": "ACTIVE",
        "Tags": [{"Key": "Name", "Value": "primary"}],
    }
    pool.update(overrides)
    return pool


def present_params(**overrides):
    params = {
        "deletion_protection_enabled": None,
        "message_type": "TRANSACTIONAL",
        "name": "primary",
        "pool_id": None,
        "purge_tags": True,
        "state": "present",
        "tags": {"Env": "test"},
        "wait": False,
        "wait_delay": 1,
        "wait_timeout": 1,
    }
    params.update(overrides)
    return params


@pytest.mark.parametrize(("deletion_protection_enabled", "changed"), [(True, True), (None, False)])
def test_tag_failure_reports_whether_the_pool_was_updated(deletion_protection_enabled, changed):
    client = Mock()
    client.update_pool.return_value = active_pool(DeletionProtectionEnabled=True)
    client.tag_resource.side_effect = plugin.ClientError(
        {"Error": {"Code": "InternalServerException", "Message": "failed"}}, "TagResource"
    )
    module = FakeModule(present_params(deletion_protection_enabled=deletion_protection_enabled))
    with (
        patch.object(plugin, "find_pool", return_value=active_pool()),
        pytest.raises(ModuleFail) as raised,
    ):
        run_ensure_present(client, module)

    assert raised.value.values["msg"] == "Unable to tag Pinpoint SMS Voice V2 pool arn:pool"
    assert raised.value.values["changed"] is changed
    assert client.update_pool.called is changed


def test_wait_timeout_after_create_reports_changed():
    client = Mock()
    client.create_pool.return_value = active_pool(Status="CREATING")
    module = FakeModule(present_params(origination_identity="phone-1", iso_country_code="US", wait=True))
    module.params["client_token"] = None
    with (
        patch.object(plugin, "find_pool", return_value=None),
        patch.object(plugin, "describe_pools", return_value=[active_pool(Status="CREATING")]),
        patch.object(plugin.time, "sleep"),
        patch.object(plugin.time, "monotonic", side_effect=[0, 0, 0, 2]),
        pytest.raises(ModuleFail) as raised,
    ):
        run_ensure_present(client, module)

    assert raised.value.values["changed"] is True
    assert raised.value.values["msg"].startswith("Timed out waiting for AWS End User Messaging SMS phone pool pool-1")


def test_wait_timeout_before_any_change_reports_unchanged():
    module = FakeModule(present_params(tags=None, wait=True))
    with (
        patch.object(plugin, "describe_pools", return_value=[active_pool(Status="CREATING")]),
        patch.object(plugin.time, "sleep"),
        patch.object(plugin.time, "monotonic", side_effect=[0, 0, 0, 2]),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_pool_active(Mock(), module, "pool-1")

    assert raised.value.values["changed"] is False


def test_delete_failure_after_disabling_deletion_protection_reports_changed():
    client = Mock()
    client.update_pool.return_value = active_pool(DeletionProtectionEnabled=False)
    client.delete_pool.side_effect = plugin.ClientError(
        {"Error": {"Code": "InternalServerException", "Message": "failed"}}, "DeletePool"
    )
    module = FakeModule({"pool_id": "pool-1", "state": "absent", "wait_delay": 1, "wait_timeout": 1})
    with (
        patch.object(plugin, "require_client_methods"),
        # No notify configuration uses the pool.
        patch.object(plugin, "require_no_notify_configurations"),
        patch.object(plugin, "describe_pools", return_value=[active_pool(DeletionProtectionEnabled=True)]),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is True


def test_delete_failure_without_earlier_changes_reports_unchanged():
    client = Mock()
    client.delete_pool.side_effect = plugin.ClientError(
        {"Error": {"Code": "InternalServerException", "Message": "failed"}}, "DeletePool"
    )
    module = FakeModule({"pool_id": "pool-1", "state": "absent", "wait_delay": 1, "wait_timeout": 1})
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "describe_pools", return_value=[active_pool()]),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is False
    client.update_pool.assert_not_called()


def test_pool_id_search_paths_gate_describe_by_pool_ids():
    client = Mock()
    module = FakeModule(
        {
            "client_token": None,
            "deletion_protection_enabled": None,
            "iso_country_code": None,
            "message_type": "TRANSACTIONAL",
            "name": "main",
            "origination_identity": None,
            "pool_id": "pool-1",
            "purge_tags": True,
            "state": "present",
            "tags": None,
            "wait": False,
            "wait_delay": 5,
            "wait_timeout": 300,
        },
        client=client,
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "ensure_present"),
    ):
        plugin.main()

    assert require.call_args.args[3]["describe_pools"] == ("PoolIds", "NextToken")


POOL_ARN = "arn:aws:sms-voice:us-east-1:111111111111:pool/pool-1"


def test_origination_identities_use_the_pool_arn():
    response = {"OriginationIdentities": [{"OriginationIdentity": "phone-1"}]}
    with patch.object(pinpoint_sms_voice, "paginated_query_with_retries", return_value=response) as query:
        result = plugin.pool_with_origination_identities(
            Mock(), FakeModule({}), {"PoolArn": POOL_ARN, "PoolId": "pool-1"}
        )

    assert query.call_args.kwargs["PoolId"] == POOL_ARN
    assert result["OriginationIdentities"] == [{"OriginationIdentity": "phone-1"}]


def not_found():
    return plugin.ClientError({"Error": {"Code": "ResourceNotFoundException"}}, "operation")


@pytest.mark.parametrize("deleted_by", ["list_pool_origination_identities", "list_tags_for_resource"])
def test_find_pool_skips_a_pool_deleted_during_the_scan(deleted_by):
    deleted = {"MessageType": "TRANSACTIONAL", "PoolArn": "arn:pool-1", "PoolId": "pool-1", "Status": "ACTIVE"}
    kept = {"MessageType": "TRANSACTIONAL", "PoolArn": "arn:pool-2", "PoolId": "pool-2", "Status": "ACTIVE"}
    module = create_params("phone-1")
    module.params["name"] = "first"

    def list_identities(client, method_name, PoolId):
        if deleted_by == "list_pool_origination_identities" and PoolId == "arn:pool-1":
            raise not_found()

        return {"OriginationIdentities": [PHONE_ORIGINATION]}

    def list_tags(ResourceArn, aws_retry):
        if deleted_by == "list_tags_for_resource" and ResourceArn == "arn:pool-1":
            raise not_found()

        return {"Tags": [{"Key": "Name", "Value": "first"}]}

    client = Mock()
    client.list_tags_for_resource.side_effect = list_tags
    with (
        patch.object(plugin, "describe_pools", return_value=[deleted, kept]),
        patch.object(pinpoint_sms_voice, "paginated_query_with_retries", side_effect=list_identities),
    ):
        result = plugin.find_pool(client, module)

    assert result["PoolId"] == "pool-2"


@pytest.mark.parametrize("helper", ["pool_with_origination_identities", "pool_with_tags"])
def test_pool_detail_reads_fail_when_the_pool_is_missing_by_default(helper):
    client = Mock()
    client.list_tags_for_resource.side_effect = not_found()
    with (
        patch.object(pinpoint_sms_voice, "paginated_query_with_retries", side_effect=not_found()),
        pytest.raises(ModuleFail) as raised,
    ):
        getattr(plugin, helper)(client, FakeModule({}), {"PoolArn": "arn:pool-1", "PoolId": "pool-1"})

    assert "pool-1" in raised.value.values["msg"]


@pytest.mark.parametrize("check_mode", [False, True])
def test_resulting_tag_limit_fails_before_updating_the_pool(check_mode):
    client = Mock()
    existing_tags = [{"Key": "Name", "Value": "primary"}, {"Key": "aws:reserved", "Value": ""}]
    existing_tags += [{"Key": f"old{index}", "Value": ""} for index in range(199)]
    module = FakeModule(
        present_params(deletion_protection_enabled=True, purge_tags=False, tags={"Env": "test"}),
        check_mode=check_mode,
    )
    with (
        patch.object(plugin, "find_pool", return_value=active_pool(Tags=existing_tags)),
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleFail) as raised,
    ):
        run_ensure_present(client, module)

    assert (
        raised.value.values["msg"] == "The resulting Pinpoint SMS Voice V2 pool tags must contain at most 200 entries"
    )
    assert raised.value.values.get("changed", False) is False
    client.update_pool.assert_not_called()
    client.tag_resource.assert_not_called()


@pytest.mark.parametrize("update_status", ["CREATING", "ACTIVE"])
def test_present_addresses_a_pool_given_by_arn_by_that_arn(update_status):
    client = Mock()
    client.update_pool.return_value = active_pool(
        DeletionProtectionEnabled=True, PoolArn=POOL_ARN, Status=update_status
    )
    module = FakeModule(present_params(deletion_protection_enabled=True, pool_id=POOL_ARN, tags=None, wait=True))
    settled = active_pool(DeletionProtectionEnabled=True, PoolArn=POOL_ARN)
    with (
        patch.object(plugin, "find_pool", return_value=active_pool(PoolArn=POOL_ARN, Status="CREATING")),
        patch.object(
            plugin, "wait_for_pool_active", side_effect=[active_pool(PoolArn=POOL_ARN), settled]
        ) as wait_for_pool_active,
        patch.object(plugin, "pool_with_details", side_effect=lambda client, module, pool, changed=False: pool),
        patch.object(plugin, "get_pool_by_id", return_value=settled) as get_pool_by_id,
        patch.object(plugin, "reconcile_arn_tags"),
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    client.update_pool.assert_called_once_with(PoolId=POOL_ARN, DeletionProtectionEnabled=True, aws_retry=True)
    expected_waits = [call(client, module, POOL_ARN)]
    if update_status == "ACTIVE":
        get_pool_by_id.assert_called_once_with(client, module, POOL_ARN, changed=True)
    else:
        expected_waits.append(call(client, module, POOL_ARN, changed=True))
        get_pool_by_id.assert_not_called()

    assert wait_for_pool_active.call_args_list == expected_waits
    assert raised.value.values["changed"] is True
    assert raised.value.values["pool"]["deletion_protection_enabled"] is True


def run_present_on_creating_pool(check_mode, **overrides):
    """Run ensure_present on an existing CREATING pool that becomes ACTIVE whenever a real run waits for it."""
    client = Mock()
    client.update_pool.return_value = active_pool(DeletionProtectionEnabled=True)
    module = FakeModule(main_params(name="primary", pool_id="pool-1", **overrides), check_mode=check_mode)
    with (
        patch.object(plugin, "find_pool", return_value=active_pool(Status="CREATING")),
        patch.object(plugin, "wait_for_pool_active", return_value=active_pool()) as wait_for_pool_active,
        patch.object(plugin, "pool_with_details", side_effect=lambda client, module, pool, changed=False: pool),
        patch.object(plugin, "get_pool_by_id", return_value=active_pool(DeletionProtectionEnabled=True)),
        patch.object(plugin, "reconcile_arn_tags"),
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    return raised.value.values, wait_for_pool_active.called


@pytest.mark.parametrize(
    "overrides",
    [
        {"wait": True},
        {"tags": {"Env": "test"}, "wait": False},
        {"tags": {"Env": "test"}, "wait": True},
        {"deletion_protection_enabled": True, "wait": False},
        {"deletion_protection_enabled": True, "wait": True},
    ],
    ids=["unchanged-wait", "tags-no-wait", "tags-wait", "update-no-wait", "update-wait"],
)
def test_check_mode_predicts_the_active_status_a_real_run_waits_for(overrides):
    real, real_waited = run_present_on_creating_pool(False, **overrides)
    check, check_waited = run_present_on_creating_pool(True, **overrides)

    assert real_waited is True
    assert check_waited is False
    assert real["pool"]["status"] == "ACTIVE"
    assert check["pool"]["status"] == real["pool"]["status"]
    assert check["changed"] is real["changed"]


def test_unchanged_creating_pool_without_wait_keeps_the_observed_status():
    # Without a change, wait=false does not wait, so both modes return the observed status.
    for check_mode in (False, True):
        result, waited = run_present_on_creating_pool(check_mode, wait=False)
        assert waited is False
        assert result["changed"] is False
        assert result["pool"]["status"] == "CREATING"


DESCRIBED_POOL = {
    "CreatedTimestamp": "2026-10-27T12:16:56-07:00",
    "DeletionProtectionEnabled": False,
    "MessageType": "TRANSACTIONAL",
    "OptOutListName": "Default",
    "PoolArn": POOL_ARN,
    "PoolId": "pool-1",
    "SelfManagedOptOutsEnabled": False,
    "SharedRoutesEnabled": False,
    "Status": "ACTIVE",
    "TwoWayEnabled": False,
}


@pytest.mark.parametrize("wait", [False, True])
@pytest.mark.parametrize("deletion_protection_enabled", [False, True])
def test_absent_check_mode_predicts_the_delete_pool_response(deletion_protection_enabled, wait):
    described = dict(DESCRIBED_POOL, DeletionProtectionEnabled=deletion_protection_enabled)
    # Live, DeletePool returns DELETING and every DescribePools field except DeletionProtectionEnabled.
    deleted = {key: value for key, value in DESCRIBED_POOL.items() if key != "DeletionProtectionEnabled"}
    results = {}
    for check_mode in (False, True):
        client = model_mock_client("pinpoint-sms-voice-v2")
        client.update_pool.return_value = dict(DESCRIBED_POOL)
        client.delete_pool.return_value = dict(deleted, Status="DELETING")
        module = FakeModule(main_params(pool_id="pool-1", state="absent", wait=wait), check_mode=check_mode)
        with (
            patch.object(plugin, "require_client_methods"),
            # No notify configuration uses the pool.
            patch.object(plugin, "require_no_notify_configurations"),
            patch.object(plugin, "describe_pools", return_value=[dict(described)]),
            pytest.raises(ModuleExit) as raised,
        ):
            plugin.ensure_absent(client, module)

        assert client.delete_pool.called is not check_mode
        assert client.update_pool.called is (deletion_protection_enabled and not check_mode)
        results[check_mode] = raised.value.values

    assert results[True] == results[False]
    assert results[True]["pool"]["status"] == "DELETING"
    assert "deletion_protection_enabled" not in results[True]["pool"]


PHONE_NUMBER_ID = "phone-720f0a64a09b4e1ebdcc8273b27bd3fc"


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize(
    "origination_identity",
    [PHONE_NUMBER_ID, f"arn:aws:sms-voice:us-east-1:123456789012:phone-number/{PHONE_NUMBER_ID}"],
    ids=["id", "arn"],
)
def test_new_pool_from_a_phone_number_requires_a_country_before_any_write(origination_identity, check_mode):
    client = Mock()
    module = FakeModule(
        main_params(iso_country_code=None, origination_identity=origination_identity), check_mode=check_mode
    )
    with (
        patch.object(plugin, "find_pool", return_value=None),
        pytest.raises(ModuleFail) as raised,
    ):
        run_ensure_present(client, module)

    assert raised.value.values == {
        "msg": (
            "iso_country_code is required to create a Pinpoint SMS Voice V2 pool from phone number "
            f"{origination_identity}"
        )
    }
    assert client.mock_calls == []


def test_existing_pool_holding_a_phone_number_is_adopted_without_a_country():
    client = Mock()
    module = FakeModule(main_params(iso_country_code=None, name="primary", origination_identity=PHONE_NUMBER_ID))
    with (
        patch.object(plugin, "find_pool", return_value=active_pool()),
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    assert raised.value.values["changed"] is False
    assert raised.value.values["pool_id"] == "pool-1"
    client.create_pool.assert_not_called()


# Settings a new pool inherits from its origination identity, and values AWS assigns, which check mode cannot predict.
UNPREDICTED_NEW_POOL_FIELDS = {
    "created_timestamp",
    "opt_out_list_name",
    "pool_arn",
    "pool_id",
    "self_managed_opt_outs_enabled",
    "two_way_enabled",
}


def create_new_pool(check_mode, wait):
    """Create a pool from a phone number; a real run gets the live CreatePool response and, waiting, DescribePools."""
    client = Mock()
    # Live, CreatePool returned CREATING with every DescribePools field and the requested tags.
    client.create_pool.return_value = dict(DESCRIBED_POOL, Status="CREATING", Tags=[{"Key": "Name", "Value": "main"}])
    module = FakeModule(main_params(origination_identity=PHONE_NUMBER_ID, wait=wait), check_mode=check_mode)
    with (
        patch.object(plugin, "find_pool", return_value=None),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "wait_for_pool_active", return_value=dict(DESCRIBED_POOL)) as wait_for_pool_active,
        patch.object(
            plugin,
            "pool_with_details",
            side_effect=lambda client, module, pool, changed=False: dict(pool, Tags=[{"Key": "Name", "Value": "main"}]),
        ),
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    assert raised.value.values["changed"] is True
    assert client.create_pool.called is not check_mode
    assert wait_for_pool_active.called is (wait and not check_mode)
    return raised.value.values["pool"]


@pytest.mark.parametrize("wait", [False, True])
def test_new_pool_check_mode_predicts_the_settings_a_real_create_returns(wait):
    real = create_new_pool(False, wait)
    predicted = create_new_pool(True, wait)

    # test_new_pool_predicts_listed_origination_identity covers the predicted origination identity.
    predicted.pop("origination_identities")
    real.pop("origination_identities", None)
    assert {key: real.get(key) for key in predicted} == predicted
    assert set(real) - set(predicted) == UNPREDICTED_NEW_POOL_FIELDS
    # Shared routes are not inherited from the origination identity, and AWS disables them on a new pool.
    assert predicted["shared_routes_enabled"] is False


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("key", ["aws:owner", "AWS:owner", "Aws:owner"])
def test_reserved_tag_key_fails_before_updating_the_pool(key, check_mode):
    client = Mock()
    module = FakeModule(
        present_params(deletion_protection_enabled=True, purge_tags=True, tags={key: "me"}),
        check_mode=check_mode,
    )
    existing_tags = [{"Key": "Name", "Value": "primary"}, {"Key": "old", "Value": "x"}]
    with (
        patch.object(plugin, "find_pool", return_value=active_pool(Tags=existing_tags)),
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleFail) as raised,
    ):
        run_ensure_present(client, module)

    assert raised.value.values["msg"] == "tag keys beginning with aws: are reserved and cannot be set"
    assert raised.value.values.get("changed", False) is False
    client.update_pool.assert_not_called()
    client.untag_resource.assert_not_called()
    client.tag_resource.assert_not_called()


def test_reserved_tag_key_is_left_to_aws_on_a_new_pool():
    client = Mock()
    module = create_params("phone-1", check_mode=True)
    module.params["tags"] = {"aws:owner": "me"}
    with (
        patch.object(plugin, "find_pool", return_value=None),
        pytest.raises(ModuleExit) as raised,
    ):
        run_ensure_present(client, module)

    assert raised.value.values["changed"] is True


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize(
    ("iso_country_code", "existing", "required"),
    [(None, False, True), ("US", False, False), (None, True, False)],
    ids=["create-without-country", "create-with-country", "existing-without-country"],
)
def test_new_pool_without_a_country_requires_botocore_1_42_80_before_any_write(
    iso_country_code, existing, required, check_mode
):
    # botocore before 1.42.80 requires IsoCountryCode in CreatePool and refuses the request without it.
    old_botocore = ModuleFail({"msg": "botocore 1.42.80 required"})
    client = Mock()
    client.create_pool.return_value = active_pool()
    module = FakeModule(
        main_params(iso_country_code=iso_country_code, origination_identity="MYSENDER"), check_mode=check_mode
    )
    module.require_botocore_at_least = Mock(side_effect=old_botocore)
    with (
        patch.object(plugin, "find_pool", return_value=active_pool() if existing else None),
        pytest.raises((ModuleExit, ModuleFail)) as raised,
    ):
        run_ensure_present(client, module)

    if required:
        assert raised.value is old_botocore
        module.require_botocore_at_least.assert_called_once_with(
            "1.42.80", reason="to create a Pinpoint SMS Voice V2 pool without iso_country_code"
        )
        client.create_pool.assert_not_called()
    else:
        module.require_botocore_at_least.assert_not_called()


# Live: CreatePool with a token reused after a delete returns the deleted pool, CREATING, with its original
# CreatedTimestamp, and DescribePools then reports it as not found. A new pool is described at once.
LATER_THAN_THE_CONTROLLER = datetime(2099, 1, 1, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "described, describes",
    [([[], [], []], 3), ([[{"PoolId": "pool-1", "Status": "DELETING"}]], 1)],
)
@pytest.mark.parametrize("wait", [True, False])
def test_client_token_reused_after_a_delete_fails_naming_the_token(wait, described, describes):
    # The check does not depend on the controller clock: the replayed pool may look newer than the request.
    client = Mock()
    client.create_pool.return_value = active_pool(CreatedTimestamp=LATER_THAN_THE_CONTROLLER, Status="CREATING")
    module = FakeModule(
        present_params(client_token="token-1", iso_country_code="US", origination_identity="phone-1", wait=wait)
    )
    with (
        patch.object(plugin, "find_pool", return_value=None),
        patch.object(pinpoint_sms_voice.time, "sleep") as sleep,
        patch.object(plugin, "describe_pools", side_effect=described) as describe_pools,
        pytest.raises(ModuleFail) as raised,
    ):
        run_ensure_present(client, module)

    assert raised.value.values == {
        "msg": (
            "client_token token-1 was already used to create AWS End User Messaging SMS phone pool pool-1, "
            "which has since been deleted; use a new client_token or omit it"
        ),
        "pool_id": "pool-1",
    }
    assert describe_pools.call_args_list == [call(client, module, changed=True, PoolIds=["pool-1"])] * describes
    assert sleep.call_count == describes - 1
    client.tag_resource.assert_not_called()


def test_new_pool_with_a_client_token_is_described_until_visible():
    client = Mock()
    client.create_pool.return_value = active_pool(Status="CREATING")
    module = FakeModule(present_params(client_token="token-1", iso_country_code="US", origination_identity="phone-1"))
    with (
        patch.object(plugin, "find_pool", return_value=None),
        patch.object(pinpoint_sms_voice.time, "sleep") as sleep,
        patch.object(plugin, "describe_pools", side_effect=[[], [active_pool(Status="CREATING")]]),
        pytest.raises(ModuleExit) as result,
    ):
        run_ensure_present(client, module)

    assert result.value.values["changed"] is True
    sleep.assert_called_once_with(pinpoint_sms_voice.REPLAY_CHECK_DELAY)


def test_new_pool_without_a_client_token_is_not_described():
    client = Mock()
    client.create_pool.return_value = active_pool(Status="CREATING")
    module = FakeModule(present_params(client_token=None, iso_country_code="US", origination_identity="phone-1"))
    with (
        patch.object(plugin, "find_pool", return_value=None),
        patch.object(plugin, "describe_pools", side_effect=AssertionError("Unexpected describe")),
        pytest.raises(ModuleExit) as result,
    ):
        run_ensure_present(client, module)

    assert result.value.values["changed"] is True


# Live: CreatePool with a token reused after the pool's Name tag changed returns that pool, CREATING, with the tags of
# the earlier request, and creates no pool.
@pytest.mark.parametrize(
    "identities, name",
    [([SENDER_ORIGINATION], "renamed"), ([], "primary")],
    ids=["renamed", "identity-removed"],
)
def test_client_token_reused_for_a_pool_that_no_longer_matches_fails_without_changes(identities, name):
    listed = {"MessageType": "TRANSACTIONAL", "PoolArn": "arn:pool", "PoolId": "pool-1", "Status": "ACTIVE"}
    client = Mock()
    client.create_pool.return_value = active_pool(Status="CREATING")
    client.list_tags_for_resource.return_value = {"Tags": [{"Key": "Name", "Value": name}]}
    module = FakeModule(
        present_params(client_token="token-1", iso_country_code="US", origination_identity="sender-1", pool_id=None)
    )
    with (
        patch.object(plugin, "describe_pools", side_effect=[[listed], [active_pool()]]),
        patch.object(
            pinpoint_sms_voice, "paginated_query_with_retries", return_value={"OriginationIdentities": identities}
        ),
        pytest.raises(ModuleFail) as raised,
    ):
        run_ensure_present(client, module)

    assert raised.value.values == {
        "msg": (
            "client_token token-1 was already used to create AWS End User Messaging SMS phone pool pool-1, which no "
            "longer holds origination identity sender-1 or has another Name tag; use a new client_token or omit it, "
            "or set pool_id to manage that pool"
        ),
        "pool_id": "pool-1",
    }
    client.create_pool.assert_called_once()
    client.tag_resource.assert_not_called()
    client.associate_origination_identity.assert_not_called()


def notify_client(supported=True):
    """Return a client whose botocore has DescribeNotifyConfigurations when supported."""
    client = Mock()
    client.meta.method_to_api_mapping = (
        {"describe_notify_configurations": "DescribeNotifyConfigurations"} if supported else {}
    )
    client.update_pool.return_value = active_pool(DeletionProtectionEnabled=False)
    client.delete_pool.return_value = {"PoolId": "pool-1", "Status": "DELETING"}
    return client


@pytest.mark.parametrize("check_mode", [False, True])
def test_absent_fails_before_disabling_protection_of_a_pool_that_notify_configurations_use(check_mode):
    # Live: DeletePool fails with ConflictException POOL_ASSOCIATED_TO_NOTIFY_CONFIGURATION after UpdatePool has
    # already disabled deletion protection.
    client = notify_client()
    configurations = [
        {"NotifyConfigurationId": "notify-2", "PoolId": "pool-1"},
        {"NotifyConfigurationId": "notify-1", "PoolId": "pool-1"},
    ]
    module = FakeModule(main_params(pool_id="pool-1", state="absent"), check_mode=check_mode)
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "describe_pools", return_value=[active_pool(DeletionProtectionEnabled=True)]),
        patch.object(
            plugin, "paginated_query_with_retries", return_value={"NotifyConfigurations": configurations}
        ) as query,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values == {
        "msg": (
            "Cannot delete Pinpoint SMS Voice V2 pool pool-1: notify configurations use it as their default pool: "
            "notify-1, notify-2. Delete those notify configurations or change their default pool first. "
            "The pool has not been modified."
        ),
        "notify_configuration_ids": ["notify-1", "notify-2"],
        "pool_id": "pool-1",
    }
    query.assert_called_once_with(
        client, "describe_notify_configurations", Filters=[{"Name": "default-pool", "Values": ["pool-1"]}]
    )
    client.update_pool.assert_not_called()
    client.delete_pool.assert_not_called()


@pytest.mark.parametrize("supported", [True, False], ids=["unused", "old-botocore"])
def test_absent_deletes_a_protected_pool_without_notify_configurations(supported):
    client = notify_client(supported=supported)
    module = FakeModule(main_params(pool_id="pool-1", state="absent"))
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "describe_pools", return_value=[active_pool(DeletionProtectionEnabled=True)]),
        patch.object(plugin, "paginated_query_with_retries", return_value={"NotifyConfigurations": []}) as query,
        patch.object(plugin, "wait_for_pool_active", return_value=active_pool(DeletionProtectionEnabled=False)),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is True
    # Old botocore cannot describe notify configurations, so the delete proceeds without the check.
    assert query.called is supported
    client.update_pool.assert_called_once_with(PoolId="pool-1", DeletionProtectionEnabled=False, aws_retry=True)
    client.delete_pool.assert_called_once_with(PoolId="pool-1", aws_retry=True)


def test_absent_leaves_the_notify_configuration_conflict_of_an_unprotected_pool_to_aws():
    # Without deletion protection, DeletePool is the first write, so AWS's refusal changes nothing.
    client = notify_client()
    module = FakeModule(main_params(pool_id="pool-1", state="absent"))
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "describe_pools", return_value=[active_pool(DeletionProtectionEnabled=False)]),
        patch.object(
            plugin,
            "paginated_query_with_retries",
            return_value={"NotifyConfigurations": [{"NotifyConfigurationId": "notify-1", "PoolId": "pool-1"}]},
        ) as query,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["changed"] is True
    query.assert_not_called()
    client.update_pool.assert_not_called()
    client.delete_pool.assert_called_once_with(PoolId="pool-1", aws_retry=True)


def test_notify_configuration_lookup_failure_names_the_pool():
    client = notify_client()
    denied = plugin.ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "denied"}}, "DescribeNotifyConfigurations"
    )
    module = FakeModule(main_params(pool_id="pool-1", state="absent"))
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "describe_pools", return_value=[active_pool(DeletionProtectionEnabled=True)]),
        patch.object(plugin, "paginated_query_with_retries", side_effect=denied),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert (
        raised.value.values["msg"] == "Unable to describe Pinpoint SMS Voice V2 notify configurations for pool pool-1"
    )
    assert raised.value.values.get("changed", False) is False
    client.update_pool.assert_not_called()


def described_pool(pool_id, **overrides):
    """A DescribePools item, which has neither tags nor origination identities."""
    return dict(
        {
            "DeletionProtectionEnabled": False,
            "MessageType": "TRANSACTIONAL",
            "PoolArn": f"arn:{pool_id}",
            "PoolId": pool_id,
            "Status": "ACTIVE",
        },
        **overrides,
    )


def named_pools_client(names):
    """Return a client whose ListTagsForResource gives each pool ARN its Name tag, or not found for None."""
    client = model_mock_client("pinpoint-sms-voice-v2")

    def list_tags(ResourceArn, aws_retry):
        if names[ResourceArn] is None:
            raise not_found()

        return {"Tags": [{"Key": "Name", "Value": names[ResourceArn]}]}

    client.list_tags_for_resource.side_effect = list_tags
    return client


@pytest.mark.parametrize("check_mode", [False, True])
def test_absent_without_pool_id_deletes_the_pool_with_the_name_tag(check_mode):
    client = named_pools_client({"arn:pool-1": "other", "arn:pool-2": "main"})
    client.update_pool.return_value = described_pool("pool-2", Status="ACTIVE")
    client.delete_pool.return_value = described_pool("pool-2", Status="DELETING")
    module = FakeModule(main_params(state="absent"), check_mode=check_mode)
    pools = [described_pool("pool-1"), described_pool("pool-2", DeletionProtectionEnabled=True)]
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "describe_pools", return_value=pools) as describe,
        patch.object(plugin, "require_no_notify_configurations") as require_no_notify_configurations,
        patch.object(plugin, "wait_for_pool_active", return_value=described_pool("pool-2")) as wait,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert describe.call_args_list == [call(client, module, Owner="SELF")]
    assert require_no_notify_configurations.call_args.args[2]["PoolId"] == "pool-2"
    assert raised.value.values["changed"] is True
    assert raised.value.values["pool_id"] == "pool-2"
    # DeletePool does not return tags, so neither does the prediction.
    assert "tags" not in raised.value.values["pool"]
    if check_mode:
        client.update_pool.assert_not_called()
        client.delete_pool.assert_not_called()
    else:
        client.update_pool.assert_called_once_with(PoolId="pool-2", DeletionProtectionEnabled=False, aws_retry=True)
        # UpdatePool returns the ACTIVE, unprotected pool, so DeletePool follows without a wait.
        wait.assert_not_called()
        client.delete_pool.assert_called_once_with(PoolId="pool-2", aws_retry=True)


@pytest.mark.parametrize("check_mode", [False, True])
def test_absent_without_a_pool_named_name_changes_nothing(check_mode):
    client = named_pools_client({"arn:pool-1": "other"})
    module = FakeModule(main_params(state="absent"), check_mode=check_mode)
    with (
        patch.object(plugin, "describe_pools", return_value=[described_pool("pool-1")]),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values == {"changed": False, "state": "absent"}
    client.update_pool.assert_not_called()
    client.delete_pool.assert_not_called()


def test_absent_fails_when_several_pools_have_the_name_tag():
    client = named_pools_client({"arn:pool-1": "main", "arn:pool-2": "main"})
    module = FakeModule(main_params(state="absent"))
    with (
        patch.object(plugin, "describe_pools", return_value=[described_pool("pool-2"), described_pool("pool-1")]),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert raised.value.values["msg"] == "Multiple Pinpoint SMS Voice V2 pools matched name main: pool-1, pool-2"
    client.update_pool.assert_not_called()
    client.delete_pool.assert_not_called()


def test_absent_by_name_skips_deleting_pools_and_pools_deleted_before_their_tags_are_listed():
    client = named_pools_client({"arn:pool-1": "main", "arn:pool-3": None})
    client.delete_pool.return_value = described_pool("pool-1", Status="DELETING")
    module = FakeModule(main_params(state="absent"))
    pools = [described_pool("pool-1"), described_pool("pool-2", Status="DELETING"), described_pool("pool-3")]
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "describe_pools", return_value=pools),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert [kwargs["ResourceArn"] for args, kwargs in client.list_tags_for_resource.call_args_list] == [
        "arn:pool-1",
        "arn:pool-3",
    ]
    client.delete_pool.assert_called_once_with(PoolId="pool-1", aws_retry=True)
    assert raised.value.values["changed"] is True


def test_absent_with_pool_id_does_not_look_up_the_name():
    client = Mock()
    client.delete_pool.return_value = described_pool("pool-1", Status="DELETING")
    module = FakeModule(main_params(pool_id="pool-1", state="absent"))
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "describe_pools", return_value=[described_pool("pool-1")]) as describe,
        patch.object(plugin, "find_pool_by_name") as find_pool_by_name,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module)

    assert describe.call_args_list == [call(client, module, changed=False, PoolIds=["pool-1"])]
    find_pool_by_name.assert_not_called()
    client.list_tags_for_resource.assert_not_called()
    client.delete_pool.assert_called_once_with(PoolId="pool-1", aws_retry=True)
    assert raised.value.values["changed"] is True


@pytest.mark.parametrize("pool_id", [None, "pool-1"])
def test_absent_checks_the_sdk_methods_of_its_lookup(pool_id):
    client = Mock()
    module = FakeModule(main_params(origination_identity=None, pool_id=pool_id, state="absent"), client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "ensure_absent") as ensure_absent,
    ):
        plugin.main()

    # The writes are checked by ensure_absent once it knows the pool, before the first write.
    expected = {"describe_pools": ("PoolIds", "NextToken")}
    if pool_id is None:
        expected["describe_pools"] += ("Owner",)
        expected["list_tags_for_resource"] = ("ResourceArn",)

    assert require.call_args.args[3] == expected
    ensure_absent.assert_called_once_with(client, module)


@pytest.mark.parametrize("deletion_protection_enabled", [False, True])
@pytest.mark.parametrize("pool_id", [None, "pool-1"])
def test_present_checks_only_the_pool_writes_it_can_send(pool_id, deletion_protection_enabled):
    module = FakeModule(main_params(pool_id=pool_id, deletion_protection_enabled=deletion_protection_enabled or None))
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "ensure_present"),
    ):
        plugin.main()

    methods = require.call_args.args[3]
    # An existing pool given by pool_id is never created, and only deletion_protection_enabled updates a pool.
    assert ("create_pool" in methods) is (pool_id is None)
    assert ("update_pool" in methods) is deletion_protection_enabled


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("deletion_protection_enabled", [False, True])
def test_absent_checks_its_writes_before_the_first_write(deletion_protection_enabled, check_mode):
    client = model_mock_client("pinpoint-sms-voice-v2")
    client.update_pool.return_value = dict(DESCRIBED_POOL)
    client.delete_pool.return_value = dict(DESCRIBED_POOL, Status="DELETING")
    module = FakeModule(main_params(pool_id="pool-1", state="absent"), check_mode=check_mode)
    with (
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "require_no_notify_configurations"),
        patch.object(
            plugin,
            "describe_pools",
            return_value=[dict(DESCRIBED_POOL, DeletionProtectionEnabled=deletion_protection_enabled)],
        ),
        pytest.raises(ModuleExit),
    ):
        calls = Mock()
        calls.attach_mock(require, "require_client_methods")
        calls.attach_mock(client, "client")
        plugin.ensure_absent(client, module)

    expected = []
    if not check_mode:
        methods = {"delete_pool": ("PoolId",)}
        if deletion_protection_enabled:
            methods["update_pool"] = ("DeletionProtectionEnabled", "PoolId")

        expected.append(call.require_client_methods(module, client, "Pinpoint SMS Voice V2", methods))
        if deletion_protection_enabled:
            expected.append(call.client.update_pool(PoolId="pool-1", DeletionProtectionEnabled=False, aws_retry=True))

        expected.append(call.client.delete_pool(PoolId="pool-1", aws_retry=True))

    assert calls.mock_calls == expected


def run_main_with_pool(client, module, pool):
    """Run main(), which replaces any Name entry of tags with name, with find_pool returning pool."""
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "find_pool", return_value=pool),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    return raised


@pytest.mark.parametrize("check_mode", [False, True])
def test_name_overrides_a_name_entry_in_tags_when_creating(check_mode):
    client = Mock()
    client.create_pool.return_value = described_pool("pool-1", Status="CREATING")
    module = FakeModule(
        main_params(name="real", tags={"Env": "test", "Name": "other"}), check_mode=check_mode, client=client
    )
    raised = run_main_with_pool(client, module, None)

    assert raised.value.values["pool"]["tags"] == {"Env": "test", "Name": "real"}
    if not check_mode:
        assert client.create_pool.call_args.kwargs["Tags"] == [
            {"Key": "Env", "Value": "test"},
            {"Key": "Name", "Value": "real"},
        ]


@pytest.mark.parametrize("check_mode", [False, True])
def test_name_overrides_a_name_entry_in_tags_when_updating(check_mode):
    client = Mock()
    module = FakeModule(
        main_params(name="real", pool_id="pool-1", tags={"Env": "test", "Name": "other"}),
        check_mode=check_mode,
        client=client,
    )
    with patch.object(plugin, "reconcile_arn_tags") as reconcile:
        raised = run_main_with_pool(client, module, active_pool())

    assert raised.value.values["changed"] is True
    assert raised.value.values["pool"]["tags"] == {"Env": "test", "Name": "real"}
    if check_mode:
        reconcile.assert_not_called()
    else:
        reconcile.assert_called_once_with(
            module, client, "arn:pool", {"Env": "test", "Name": "real"}, [], "Pinpoint SMS Voice V2 pool", changed=False
        )
