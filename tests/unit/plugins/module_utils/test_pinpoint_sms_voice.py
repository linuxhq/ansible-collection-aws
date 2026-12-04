from unittest.mock import Mock, call, patch

import pytest
from botocore.exceptions import ClientError

from ansible_collections.linuxhq.aws.plugins.module_utils import pinpoint_sms_voice
from ansible_collections.linuxhq.aws.plugins.module_utils.pinpoint_sms_voice import (
    describe_each,
    identity_matches,
    is_last_phone_number,
    is_phone_number_reference,
    last_phone_number_message,
    list_pool_origination_identities,
    list_tags,
    predicted_origination_identity,
    wait_for_active,
)
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import FakeModule, ModuleFail

ARN = "arn:aws:sms-voice:us-east-1:123456789012:pool/pool-1"
MISSING = ClientError({"Error": {"Code": "ResourceNotFoundException", "Message": "gone"}}, "ListTagsForResource")


def test_list_tags_returns_the_tag_list():
    tags = [{"Key": "Name", "Value": "example"}]
    client = Mock(list_tags_for_resource=Mock(return_value={"Tags": tags}))

    assert list_tags(client, FakeModule({}), ARN, "pool") == tags
    client.list_tags_for_resource.assert_called_once_with(ResourceArn=ARN, aws_retry=True)


def test_list_tags_defaults_missing_tags_to_empty():
    client = Mock(list_tags_for_resource=Mock(return_value={}))

    assert list_tags(client, FakeModule({}), ARN, "pool") == []


def test_list_tags_returns_none_for_a_missing_resource_when_allowed():
    client = Mock(list_tags_for_resource=Mock(side_effect=MISSING))

    assert list_tags(client, FakeModule({}), ARN, "pool", missing_ok=True) is None


@pytest.mark.parametrize("changed", [False, True])
def test_list_tags_fails_for_a_missing_resource_by_default(changed):
    client = Mock(list_tags_for_resource=Mock(side_effect=MISSING))

    with pytest.raises(ModuleFail) as raised:
        list_tags(client, FakeModule({}), ARN, "phone number", changed=changed)

    assert raised.value.values == {
        "changed": changed,
        "msg": f"Unable to list tags for Pinpoint SMS Voice V2 phone number {ARN}",
    }


PHONE_ARN = "arn:aws:sms-voice:us-east-1:123456789012:phone-number/phone-1"
SENDER_ARN = "arn:aws:sms-voice:us-east-1:123456789012:sender-id/sender-1/US"
PHONE_ID = "phone-720f0a64a09b4e1ebdcc8273b27bd3fc"
LISTED_PHONE_ARN = f"arn:aws:sms-voice:us-east-1:123456789012:phone-number/{PHONE_ID}"
LISTED_SENDER_ARN = "arn:aws:sms-voice:us-east-1:123456789012:sender-id/AUDITMIXCDB/US"


@pytest.mark.parametrize(
    ("identity", "expected"),
    [
        ("AUDITMIXCDB", True),
        # Live: AWS puts a sender ID requested as AuditMixcdb in its ARN as AUDITMIXCDB.
        ("AuditMixcdb", True),
        ("auditmixcdb", True),
        (LISTED_SENDER_ARN, True),
        (LISTED_SENDER_ARN.replace("AUDITMIXCDB", "AuditMixcdb"), True),
        ("OTHER", False),
    ],
)
def test_sender_ids_match_without_letter_case(identity, expected):
    origination = {"OriginationIdentity": "AUDITMIXCDB", "OriginationIdentityArn": LISTED_SENDER_ARN}

    assert identity_matches(origination, (identity,)) is expected


@pytest.mark.parametrize(
    ("identity", "expected"),
    [(PHONE_ID, True), (LISTED_PHONE_ARN, True), (PHONE_ID.upper(), False), (LISTED_PHONE_ARN.upper(), False)],
)
def test_phone_numbers_match_exactly(identity, expected):
    origination = {"OriginationIdentity": PHONE_ID, "OriginationIdentityArn": LISTED_PHONE_ARN, "PhoneNumber": "+1"}

    assert identity_matches(origination, (identity,)) is expected


@pytest.mark.parametrize(
    ("origination_identity", "iso_country_code", "expected"),
    [
        (
            PHONE_ARN,
            "US",
            {"IsoCountryCode": "US", "OriginationIdentity": "phone-1", "OriginationIdentityArn": PHONE_ARN},
        ),
        (
            SENDER_ARN,
            "US",
            {"IsoCountryCode": "US", "OriginationIdentity": "sender-1", "OriginationIdentityArn": SENDER_ARN},
        ),
        (
            SENDER_ARN,
            None,
            {"IsoCountryCode": "US", "OriginationIdentity": "sender-1", "OriginationIdentityArn": SENDER_ARN},
        ),
        # An ARN without the sender-id/<SenderId>/<country> form is left for AWS to reject.
        (
            "arn:aws:sms-voice:us-east-1:123456789012:sender-id/sender-1",
            None,
            {"OriginationIdentity": "arn:aws:sms-voice:us-east-1:123456789012:sender-id/sender-1"},
        ),
        ("phone-1", "US", {"IsoCountryCode": "US", "OriginationIdentity": "phone-1"}),
        ("sender-1", None, {"OriginationIdentity": "sender-1"}),
    ],
)
def test_predicted_origination_identity_matches_the_associated_identity(
    origination_identity, iso_country_code, expected
):
    assert predicted_origination_identity(origination_identity, iso_country_code) == expected


@pytest.mark.parametrize(
    ("origination_identity", "expected"),
    [
        ("phone-720f0a64a09b4e1ebdcc8273b27bd3fc", True),
        (PHONE_ARN, True),
        # A sender ID has at most 11 characters, so even one that starts with "phone-" is not a phone number ID.
        ("phone-1", False),
        ("phone-12345", False),
        ("sender-1", False),
        (SENDER_ARN, False),
        ("phone-720F0A64A09B4E1EBDCC8273B27BD3FC", False),
        ("arn:aws:sms-voice:us-east-1:123456789012:phone-number", False),
    ],
)
def test_phone_number_reference_matches_only_phone_number_ids_and_arns(origination_identity, expected):
    assert is_phone_number_reference(origination_identity) is expected


PHONE_ITEM = {"OriginationIdentity": "phone-1", "OriginationIdentityArn": PHONE_ARN, "PhoneNumber": "+12065550100"}
SENDER_ITEM = {"OriginationIdentity": "sender-1", "OriginationIdentityArn": SENDER_ARN}
OTHER_SENDER_ITEM = {
    "IsoCountryCode": "US",
    "OriginationIdentity": "sender-2",
    "OriginationIdentityArn": "arn:aws:sms-voice:us-east-1:123456789012:sender-id/sender-2/US",
}


@pytest.mark.parametrize(
    ("originations", "identities", "expected"),
    [
        ([PHONE_ITEM], ("phone-1",), True),
        ([PHONE_ITEM], (PHONE_ARN,), True),
        ([PHONE_ITEM], ("phone-2",), False),
        ([SENDER_ITEM], ("sender-1",), True),
        ([SENDER_ITEM], (SENDER_ARN,), True),
        ([SENDER_ITEM, OTHER_SENDER_ITEM], ("sender-1",), False),
        # Live: AWS accepts removing a phone number while a sender ID remains in the pool.
        ([PHONE_ITEM, SENDER_ITEM], ("phone-1",), False),
        ([PHONE_ITEM, SENDER_ITEM], ("sender-1",), False),
        ([], ("phone-1",), False),
    ],
)
def test_is_last_phone_number_matches_only_a_pools_sole_identity(originations, identities, expected):
    assert is_last_phone_number(originations, identities) is expected


def test_last_phone_number_message_names_the_identity_type():
    assert last_phone_number_message("phone-1", "pool-1").startswith(
        "Phone number phone-1 is the last phone number in Pinpoint SMS Voice V2 pool pool-1, "
    )
    assert last_phone_number_message("sender-1", "pool-1", False).startswith(
        "Origination identity sender-1 is the last origination identity in Pinpoint SMS Voice V2 pool pool-1, "
    )


def test_list_pool_origination_identities_returns_the_response():
    response = {"OriginationIdentities": [], "PoolArn": ARN}
    with patch.object(pinpoint_sms_voice, "paginated_query_with_retries", return_value=response) as query:
        assert list_pool_origination_identities(Mock(), FakeModule({}), ARN) == response

    assert query.call_args.kwargs == {"PoolId": ARN}


@pytest.mark.parametrize("missing_ok", [False, True])
def test_list_pool_origination_identities_fails_for_a_missing_pool_unless_allowed(missing_ok):
    with patch.object(pinpoint_sms_voice, "paginated_query_with_retries", side_effect=MISSING):
        if missing_ok:
            assert list_pool_origination_identities(Mock(), FakeModule({}), ARN, missing_ok=True) is None
            return

        with pytest.raises(ModuleFail) as raised:
            list_pool_origination_identities(Mock(), FakeModule({}), ARN, changed=True)

    assert raised.value.values == {
        "changed": True,
        "msg": f"Unable to list origination identities for Pinpoint SMS Voice V2 pool {ARN}",
    }


def test_describe_each_describes_one_identifier_per_call_and_skips_missing_ones():
    client = Mock()
    with patch.object(
        pinpoint_sms_voice, "paginated_query_with_retries", side_effect=[MISSING, {"Pools": [{"PoolId": "pool-2"}]}]
    ) as query:
        found = describe_each(
            client,
            FakeModule({}),
            "describe_pools",
            "Pools",
            {"MaxResults": 5, "PoolIds": ["pool-1", "pool-2"]},
            "PoolIds",
            lambda pool_id: f"pool {pool_id}",
        )

    assert found == [{"PoolId": "pool-2"}]
    assert query.call_args_list == [
        call(client, "describe_pools", MaxResults=5, PoolIds=["pool-1"]),
        call(client, "describe_pools", MaxResults=5, PoolIds=["pool-2"]),
    ]


def test_describe_each_names_the_identifier_in_failures():
    denied = ClientError({"Error": {"Code": "AccessDeniedException", "Message": "no"}}, "DescribePools")
    with (
        patch.object(pinpoint_sms_voice, "paginated_query_with_retries", side_effect=denied),
        pytest.raises(ModuleFail) as raised,
    ):
        describe_each(
            Mock(), FakeModule({}), "describe_pools", "Pools", {"PoolIds": ["pool-1"]}, "PoolIds", lambda i: f"pool {i}"
        )

    assert raised.value.values == {"msg": "Unable to describe Pinpoint SMS Voice V2 pool pool-1"}


# The arguments each wrapper passes: (resource ID, noun, result key, deleted status, missing verb).
WAITS = {
    "pool": ("pool-1", "phone pool", "pool", "DELETING", "deleted"),
    "phone_number": ("phone-1", "phone number", "phone_number", "DELETED", "released"),
}


def run_wait(kind, state, found, monotonic, changed=False):
    """Run wait_for_active with a wrapper's arguments; found lists the lookup results in order."""
    module = FakeModule({"state": state, "wait_delay": 1, "wait_timeout": 10})
    with (
        patch.object(pinpoint_sms_voice.time, "monotonic", side_effect=monotonic),
        patch.object(pinpoint_sms_voice.time, "sleep") as sleep,
    ):
        result = wait_for_active(module, Mock(side_effect=found), *WAITS[kind], changed=changed)

    return result, sleep


@pytest.mark.parametrize("kind", sorted(WAITS))
def test_present_wait_stops_at_the_deleted_status(kind):
    resource_id, noun, result_key, deleted_status = WAITS[kind][:4]
    with pytest.raises(ModuleFail) as raised:
        run_wait(kind, "present", [{"Status": deleted_status}], [0, 1])

    assert raised.value.values["status"] == deleted_status
    assert raised.value.values[f"{result_key}_id"] == resource_id
    assert raised.value.values["msg"] == (
        f"AWS End User Messaging SMS {noun} {resource_id} was deleted before becoming active"
    )


@pytest.mark.parametrize("changed", [False, True])
@pytest.mark.parametrize("kind", sorted(WAITS))
def test_present_wait_fails_when_a_seen_resource_disappears(kind, changed):
    resource_id, noun, missing_verb = WAITS[kind][0], WAITS[kind][1], WAITS[kind][4]
    with pytest.raises(ModuleFail) as raised:
        run_wait(kind, "present", [{"Status": "CREATING"}, None], [0, 1, 1, 1], changed=changed)

    assert raised.value.values["changed"] is changed
    assert raised.value.values["msg"] == (
        f"AWS End User Messaging SMS {noun} {resource_id} was {missing_verb} while waiting for it to become active"
    )


@pytest.mark.parametrize("kind", sorted(WAITS))
def test_present_wait_polls_until_a_new_resource_is_visible(kind):
    result, sleep = run_wait(kind, "present", [None, {"Status": "ACTIVE"}], [0, 1, 1, 1])

    assert result == {"Status": "ACTIVE"}
    sleep.assert_called_once()


@pytest.mark.parametrize("kind", sorted(WAITS))
def test_absent_wait_accepts_external_deletion(kind):
    deleted = {"Status": WAITS[kind][3]}
    assert run_wait(kind, "absent", [deleted], [0, 1])[0] == deleted


@pytest.mark.parametrize("kind", sorted(WAITS))
def test_absent_wait_accepts_a_missing_resource(kind):
    assert run_wait(kind, "absent", [None], [0, 1])[0] == {}


@pytest.mark.parametrize("changed", [False, True])
@pytest.mark.parametrize("kind", sorted(WAITS))
def test_wait_timeout_reports_whether_anything_changed(kind, changed):
    resource_id, noun = WAITS[kind][:2]
    with pytest.raises(ModuleFail) as raised:
        run_wait(kind, "present", [{"Status": "CREATING"}], [0, 0, 0, 11], changed=changed)

    assert raised.value.values["changed"] is changed
    assert raised.value.values["msg"] == (
        f"Timed out waiting for AWS End User Messaging SMS {noun} {resource_id} to become active"
    )
