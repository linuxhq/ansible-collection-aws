from unittest.mock import Mock, patch

import pytest
from botocore.exceptions import ClientError

from ansible_collections.linuxhq.aws.plugins.modules import ses_identity_dkim as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
)

EASY = {"SigningAttributesOrigin": "AWS_SES", "SigningEnabled": True, "Status": "SUCCESS", "Tokens": ["a", "b", "c"]}


def params(**overrides):
    values = {"identity": "example.com", "signing_enabled": True}
    values.update(overrides)
    return values


def client_with(*attributes):
    """Return a client whose GetEmailIdentity returns each DKIM attributes dict in turn."""
    return Mock(get_email_identity=Mock(side_effect=[{"DkimAttributes": value} for value in attributes]))


def run(module):
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require_client_methods,
        pytest.raises((ModuleExit, ModuleFail)) as raised,
    ):
        plugin.main()

    return raised.value, require_client_methods


def test_module_contract():
    captured = assert_module_contract(plugin)

    assert captured["argument_spec"]["signing_enabled"] == {"default": True, "type": "bool"}


def test_enabled_easy_dkim_is_unchanged():
    client = client_with(EASY)
    result, _require = run(FakeModule(params(), client=client))

    assert not result.values["changed"]
    assert result.values["dkim_attributes"]["tokens"] == ["a", "b", "c"]
    client.put_email_identity_dkim_signing_attributes.assert_not_called()
    client.put_email_identity_dkim_attributes.assert_not_called()


@pytest.mark.parametrize(
    "current",
    [
        {"SigningEnabled": False, "Status": "NOT_STARTED"},
        {"SigningAttributesOrigin": "EXTERNAL", "SigningEnabled": True, "Tokens": []},
    ],
)
def test_easy_dkim_tokens_are_generated(current):
    client = client_with(current, EASY)
    result, _require = run(FakeModule(params(), client=client))

    assert result.values["changed"]
    assert result.values["dkim_attributes"]["tokens"] == ["a", "b", "c"]
    client.put_email_identity_dkim_signing_attributes.assert_called_once_with(
        EmailIdentity="example.com", SigningAttributesOrigin="AWS_SES", aws_retry=True
    )
    client.put_email_identity_dkim_attributes.assert_not_called()


def test_signing_is_enabled_when_generated_tokens_are_not_signing():
    client = client_with({"Status": "NOT_STARTED"}, dict(EASY, SigningEnabled=False), EASY)
    result, _require = run(FakeModule(params(), client=client))

    assert result.values["changed"]
    client.put_email_identity_dkim_attributes.assert_called_once_with(
        EmailIdentity="example.com", SigningEnabled=True, aws_retry=True
    )
    assert result.values["dkim_attributes"]["signing_enabled"] is True


def test_signing_is_disabled_without_generating_tokens():
    client = client_with(EASY, dict(EASY, SigningEnabled=False))
    result, _require = run(FakeModule(params(signing_enabled=False), client=client))

    assert result.values["changed"]
    client.put_email_identity_dkim_signing_attributes.assert_not_called()
    client.put_email_identity_dkim_attributes.assert_called_once_with(
        EmailIdentity="example.com", SigningEnabled=False, aws_retry=True
    )


def test_check_mode_predicts_generation_without_calling_aws():
    client = client_with({"Status": "NOT_STARTED"})
    result, _require = run(FakeModule(params(), client=client, check_mode=True))

    assert result.values["changed"]
    assert result.values["dkim_attributes"] == {
        "signing_attributes_origin": "AWS_SES",
        "signing_enabled": True,
        "status": "PENDING",
        "tokens": [],
    }
    client.put_email_identity_dkim_signing_attributes.assert_not_called()
    client.put_email_identity_dkim_attributes.assert_not_called()


def test_check_mode_switch_from_failed_supplied_keys_predicts_pending_easy_dkim_without_a_warning():
    # The FAILED status belongs to the supplied keys the run replaces; live, AWS reports PENDING for the new tokens.
    current = {"SigningAttributesOrigin": "EXTERNAL", "SigningEnabled": True, "Status": "FAILED", "Tokens": ["sel"]}
    module = FakeModule(params(), client=client_with(current), check_mode=True)
    result, _require = run(module)

    assert result.values["changed"] is True
    assert result.values["dkim_attributes"] == {
        "signing_attributes_origin": "AWS_SES",
        "signing_enabled": True,
        "status": "PENDING",
        "tokens": [],
    }
    assert module.warnings == []
    module.client().put_email_identity_dkim_signing_attributes.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
def test_failed_status_warns_without_changes(check_mode):
    client = client_with(dict(EASY, Status="FAILED"))
    module = FakeModule(params(), client=client, check_mode=check_mode)
    result, _require = run(module)

    assert result.values["changed"] is False
    assert result.values["dkim_attributes"]["status"] == "FAILED"
    assert module.warnings == [
        (
            "DKIM verification failed for AWS SES identity example.com; "
            "check that the DKIM CNAME records are published and correct"
        )
    ]
    client.put_email_identity_dkim_signing_attributes.assert_not_called()
    client.put_email_identity_dkim_attributes.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
def test_failed_status_with_supplied_keys_names_the_selector_txt_record(check_mode):
    current = {"SigningAttributesOrigin": "EXTERNAL", "SigningEnabled": True, "Status": "FAILED", "Tokens": ["sel"]}
    client = client_with(current, dict(current, SigningEnabled=False))
    module = FakeModule(params(signing_enabled=False), client=client, check_mode=check_mode)
    result, _require = run(module)

    assert result.values["changed"] is True
    assert result.values["dkim_attributes"]["signing_attributes_origin"] == "EXTERNAL"
    assert module.warnings == [
        (
            "DKIM verification failed for AWS SES identity example.com; "
            "check that the DKIM TXT record at sel._domainkey.example.com is published and correct"
        )
    ]
    client.put_email_identity_dkim_signing_attributes.assert_not_called()


@pytest.mark.parametrize("status", ["PENDING", "SUCCESS", "TEMPORARY_FAILURE", "NOT_STARTED"])
def test_other_statuses_do_not_warn(status):
    module = FakeModule(params(), client=client_with(dict(EASY, Status=status)))
    run(module)

    assert module.warnings == []


def test_missing_identity_fails():
    client = Mock(
        get_email_identity=Mock(
            side_effect=ClientError({"Error": {"Code": "NotFoundException", "Message": "gone"}}, "GetEmailIdentity")
        )
    )
    result, _require = run(FakeModule(params(), client=client))

    assert result.values["msg"] == "AWS SES identity example.com does not exist"


def test_regional_easy_dkim_with_tokens_is_not_regenerated():
    regional = dict(EASY, SigningAttributesOrigin="AWS_SES_US_EAST_1")
    client = client_with(regional)
    result, _require = run(FakeModule(params(), client=client))

    assert not result.values["changed"]
    assert result.values["dkim_attributes"]["signing_attributes_origin"] == "AWS_SES_US_EAST_1"
    assert result.values["dkim_attributes"]["tokens"] == ["a", "b", "c"]
    client.put_email_identity_dkim_signing_attributes.assert_not_called()
    client.put_email_identity_dkim_attributes.assert_not_called()


def test_regional_easy_dkim_without_tokens_is_generated():
    client = client_with({"SigningAttributesOrigin": "AWS_SES_US_EAST_1", "SigningEnabled": True, "Tokens": []}, EASY)
    result, _require = run(FakeModule(params(), client=client))

    assert result.values["changed"]
    client.put_email_identity_dkim_signing_attributes.assert_called_once_with(
        EmailIdentity="example.com", SigningAttributesOrigin="AWS_SES", aws_retry=True
    )


def test_return_documents_every_dkim_attribute():
    assert_documents_shape(documented_returns(plugin)["dkim_attributes"]["contains"], "sesv2", "DkimAttributes")


def test_reread_failure_after_generating_tokens_reports_changed():
    client = Mock(
        get_email_identity=Mock(
            side_effect=[
                {"DkimAttributes": {"Status": "NOT_STARTED"}},
                ClientError({"Error": {"Code": "TooManyRequestsException", "Message": "failed"}}, "GetEmailIdentity"),
            ]
        )
    )
    result, _require = run(FakeModule(params(), client=client))

    assert result.values["msg"] == "Unable to get AWS SES identity example.com"
    assert result.values["changed"] is True


@pytest.mark.parametrize(
    ("current", "changed"), [({"Status": "NOT_STARTED"}, True), (dict(EASY, SigningEnabled=False), False)]
)
def test_signing_failure_reports_whether_tokens_were_generated(current, changed):
    client = client_with(current, dict(EASY, SigningEnabled=False))
    client.put_email_identity_dkim_attributes.side_effect = ClientError(
        {"Error": {"Code": "TooManyRequestsException", "Message": "failed"}}, "PutEmailIdentityDkimAttributes"
    )
    result, _require = run(FakeModule(params(), client=client))

    assert result.values["msg"] == "Unable to update DKIM signing for AWS SES identity example.com"
    assert result.values["changed"] is changed


GET_METHODS = {"get_email_identity": ("EmailIdentity",)}
SIGNING_METHODS = {"put_email_identity_dkim_attributes": ("EmailIdentity", "SigningEnabled")}
TOKEN_METHODS = {"put_email_identity_dkim_signing_attributes": ("EmailIdentity", "SigningAttributesOrigin")}


@pytest.mark.parametrize(
    ("attributes", "check_mode", "signing_enabled", "gated"),
    [
        # Runs that write nothing do not need the write methods.
        ((EASY,), False, True, []),
        (({"Status": "NOT_STARTED"},), True, True, []),
        ((EASY,), True, False, []),
        ((EASY, dict(EASY, SigningEnabled=False)), False, False, [SIGNING_METHODS]),
        (({"Status": "NOT_STARTED"}, EASY), False, True, [dict(SIGNING_METHODS, **TOKEN_METHODS)]),
    ],
    ids=["unchanged", "check-mode-generate", "check-mode-disable", "disable", "generate"],
)
def test_write_methods_are_checked_only_when_written_and_before_the_first_write(
    attributes, check_mode, signing_enabled, gated
):
    client = client_with(*attributes)
    module = FakeModule(params(signing_enabled=signing_enabled), client=client, check_mode=check_mode)
    writes_before_gate = []

    def require(module, client, service, methods):
        writes_before_gate.extend(name for name, _args, _kwargs in client.mock_calls if name.startswith("put_"))

    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods", side_effect=require) as require_client_methods,
        pytest.raises(ModuleExit),
    ):
        plugin.main()

    assert [call.args[3] for call in require_client_methods.call_args_list] == [GET_METHODS, *gated]
    assert writes_before_gate == []
