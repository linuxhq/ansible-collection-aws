from copy import deepcopy
from unittest.mock import Mock, call, patch

import pytest
from botocore.exceptions import ClientError

from ansible_collections.linuxhq.aws.plugins.modules import ses_sandbox as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
)

DETAILS = {
    "additional_contact_email_addresses": ["existing@example.com"],
    "contact_language": "EN",
    "mail_type": "TRANSACTIONAL",
    "use_case_description": "Production email",
    "website_url": "https://example.com",
}


def params(**overrides):
    values = {
        "additional_contact_email_addresses": [],
        "contact_language": None,
        "mail_type": None,
        "use_case_description": "Production email",
        "website_url": "https://example.com",
    }
    values.update(overrides)
    return values


def run(module, *accounts):
    """Run main() with get_account returning each account in turn."""
    module.warn = Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require_client_methods,
        patch.object(plugin, "get_account", side_effect=list(accounts)) as get_account,
        pytest.raises((ModuleExit, ModuleFail)) as raised,
    ):
        plugin.main()

    return raised.value, require_client_methods, get_account


def test_module_contract():
    captured = assert_module_contract(plugin)

    spec = captured["argument_spec"]
    assert "required_together" not in captured
    assert "default" not in spec["contact_language"]
    assert "default" not in spec["mail_type"]
    # The API spellings the module returns are accepted as well.
    assert spec["contact_language"]["choices"] == ["en", "ja", "EN", "JA"]
    assert spec["mail_type"]["choices"] == ["marketing", "transactional", "MARKETING", "TRANSACTIONAL"]


def test_account_details_are_deduplicated_and_sorted():
    assert plugin.comparable_details(
        {
            "additional_contact_email_addresses": ["b@example.com", "a@example.com", "b@example.com"],
            "contact_language": "en",
            "ignored": "value",
        }
    ) == {"additional_contact_email_addresses": ["a@example.com", "b@example.com"], "contact_language": "en"}


@pytest.mark.parametrize("check_mode", [False, True])
def test_omitted_contacts_preserve_existing_addresses_without_update(check_mode):
    client = Mock()
    account = {"details": DETAILS, "production_access_enabled": True}
    expected = deepcopy(account)
    result, _require, _get = run(FakeModule(params(), client=client, check_mode=check_mode), account)

    assert not result.values["changed"]
    assert result.values["account"] == expected
    client.put_account_details.assert_not_called()


def test_omitted_website_only_reads_account_state():
    client = Mock()
    result, require_client_methods, _get = run(
        FakeModule(params(use_case_description=None, website_url=None), client=client),
        {"details": {}, "production_access_enabled": False},
    )

    assert not result.values["changed"]
    assert [item.args[3] for item in require_client_methods.call_args_list] == [{"get_account": ()}]
    client.put_account_details.assert_not_called()


def test_website_url_alone_submits_a_request():
    client = Mock()
    module = FakeModule(params(use_case_description=None), client=client)
    result, require_client_methods, _get = run(
        module,
        {"details": {}, "production_access_enabled": False},
        {"details": {"review_details": {"status": "PENDING"}}, "production_access_enabled": False},
    )

    assert result.values["changed"]
    client.put_account_details.assert_called_once_with(
        ProductionAccessEnabled=True,
        ContactLanguage="EN",
        MailType="TRANSACTIONAL",
        WebsiteURL="https://example.com",
        aws_retry=True,
    )
    # Contacts and a use case description are not sent, so they are not gated.
    assert require_client_methods.call_args_list == [
        call(module, client, "SESv2", {"get_account": ()}),
        call(
            module,
            client,
            "SESv2",
            {"put_account_details": ("ProductionAccessEnabled", "ContactLanguage", "MailType", "WebsiteURL")},
        ),
    ]


def test_blank_website_url_is_sent_for_aws_to_validate():
    # A blank website is not dropped as unchanged; botocore rejects WebsiteURL shorter than one character.
    client = Mock()
    account = {"details": DETAILS, "production_access_enabled": True}
    module = FakeModule(params(website_url=""), client=client)
    result, require_client_methods, _get = run(module, account, account)

    assert result.values["changed"]
    assert client.put_account_details.call_args.kwargs["WebsiteURL"] == ""
    assert "WebsiteURL" in require_client_methods.call_args.args[3]["put_account_details"]


@pytest.mark.parametrize(
    ("use_case_description", "sent"),
    [("  New use case  ", "New use case"), ("   ", None)],
)
def test_use_case_description_is_sent_trimmed_and_blank_is_omitted(use_case_description, sent):
    client = Mock()
    module = FakeModule(
        params(additional_contact_email_addresses=["new@example.com"], use_case_description=use_case_description),
        client=client,
    )
    result, require_client_methods, _get = run(
        module,
        {"details": {}, "production_access_enabled": False},
        {"details": {"review_details": {"status": "PENDING"}}, "production_access_enabled": False},
    )

    assert result.values["changed"]
    request = client.put_account_details.call_args.kwargs
    assert request.get("UseCaseDescription") == sent
    expected = ("ProductionAccessEnabled", "AdditionalContactEmailAddresses", "ContactLanguage", "MailType")
    if sent:
        expected += ("UseCaseDescription",)

    assert require_client_methods.call_args.args[3] == {"put_account_details": expected + ("WebsiteURL",)}


def test_successful_request_returns_refreshed_account_status():
    client = Mock()
    refreshed = {
        "details": {"review_details": {"status": "PENDING"}},
        "production_access_enabled": False,
        "sending_enabled": True,
    }
    result, _require, get_account = run(
        FakeModule(params(), client=client), {"details": {}, "production_access_enabled": False}, refreshed
    )

    assert result.values["changed"]
    assert result.values["account"] == refreshed
    assert get_account.call_count == 2
    assert get_account.call_args_list[0].kwargs == {}
    assert get_account.call_args_list[1].kwargs == {"changed": True}


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("status", ["PENDING", "DENIED", "FAILED"])
def test_reviewed_request_with_same_details_is_not_resubmitted(status, check_mode):
    client = Mock()
    details = dict(DETAILS, review_details={"status": status})
    module = FakeModule(params(), client=client, check_mode=check_mode)
    result, _require, _get = run(module, {"details": details, "production_access_enabled": False})

    assert not result.values["changed"]
    client.put_account_details.assert_not_called()
    if status == "PENDING":
        module.warn.assert_not_called()
    else:
        module.warn.assert_called_once_with(
            f"AWS Simple Email Service production access request was {status}; "
            "change the account details to submit a new request"
        )


@pytest.mark.parametrize("check_mode", [False, True])
def test_review_details_with_only_a_case_id_are_not_resubmitted(check_mode):
    client = Mock()
    details = dict(DETAILS, review_details={"case_id": "177395777700734"})
    account = {"details": details, "production_access_enabled": False}
    expected = deepcopy(account)
    module = FakeModule(params(), client=client, check_mode=check_mode)
    result, _require, _get = run(module, account)

    assert not result.values["changed"]
    assert result.values["account"] == expected
    client.put_account_details.assert_not_called()
    module.warn.assert_not_called()


@pytest.mark.parametrize("details", [DETAILS, dict(DETAILS, review_details={})])
def test_matching_details_without_review_details_are_submitted(details):
    client = Mock()
    result, _require, _get = run(
        FakeModule(params(), client=client),
        {"details": details, "production_access_enabled": False},
        {"details": dict(DETAILS, review_details={"status": "PENDING"}), "production_access_enabled": False},
    )

    assert result.values["changed"]
    client.put_account_details.assert_called_once()


def test_changed_details_with_a_case_id_are_submitted():
    client = Mock()
    details = dict(DETAILS, review_details={"case_id": "177395777700734"})
    result, _require, _get = run(
        FakeModule(params(website_url="https://example.org"), client=client),
        {"details": details, "production_access_enabled": False},
        {"details": details, "production_access_enabled": False},
    )

    assert result.values["changed"]
    request = client.put_account_details.call_args.kwargs
    assert request["WebsiteURL"] == "https://example.org"
    assert request["AdditionalContactEmailAddresses"] == ["existing@example.com"]


@pytest.mark.parametrize("check_mode", [False, True])
def test_omitted_contacts_are_kept_when_other_details_change(check_mode):
    client = Mock()
    account = {"details": DETAILS, "production_access_enabled": True}
    result, _require, _get = run(
        FakeModule(params(mail_type="marketing"), client=client, check_mode=check_mode), account, account
    )

    assert result.values["changed"]
    if check_mode:
        client.put_account_details.assert_not_called()
    else:
        request = client.put_account_details.call_args.kwargs
        assert request["MailType"] == "MARKETING"
        assert request["AdditionalContactEmailAddresses"] == ["existing@example.com"]


def test_supplied_contacts_replace_existing_addresses():
    client = Mock()
    account = {"details": DETAILS, "production_access_enabled": True}
    result, _require, _get = run(
        FakeModule(params(additional_contact_email_addresses=["new@example.com"]), client=client), account, account
    )

    assert result.values["changed"]
    assert client.put_account_details.call_args.kwargs["AdditionalContactEmailAddresses"] == ["new@example.com"]


def test_denied_request_with_new_details_is_resubmitted():
    client = Mock()
    details = dict(DETAILS, review_details={"status": "DENIED"})
    module = FakeModule(params(website_url="https://example.org"), client=client)
    result, _require, _get = run(
        module,
        {"details": details, "production_access_enabled": False},
        {"details": details, "production_access_enabled": False},
    )

    assert result.values["changed"]
    assert client.put_account_details.call_args.kwargs["WebsiteURL"] == "https://example.org"
    # The DENIED warning is only for a request that would not be resubmitted.
    module.warn.assert_not_called()


def test_use_case_description_does_not_trigger_a_request():
    client = Mock()
    details = dict(DETAILS, use_case_description='"Production email"', review_details={"status": "DENIED"})
    result, _require, _get = run(
        FakeModule(params(), client=client), {"details": details, "production_access_enabled": False}
    )

    assert not result.values["changed"]
    client.put_account_details.assert_not_called()


def test_omitted_choices_keep_current_values():
    client = Mock()
    details = dict(DETAILS, contact_language="JA", mail_type="MARKETING")
    result, _require, _get = run(
        FakeModule(params(website_url="https://example.org"), client=client),
        {"details": details, "production_access_enabled": True},
        {"details": details, "production_access_enabled": True},
    )

    assert result.values["changed"]
    request = client.put_account_details.call_args.kwargs
    assert request["ContactLanguage"] == "JA"
    assert request["MailType"] == "MARKETING"


@pytest.mark.parametrize(("contact_language", "mail_type"), [("ja", "marketing"), ("JA", "MARKETING")])
def test_supplied_choices_are_converged(contact_language, mail_type):
    client = Mock()
    result, _require, _get = run(
        FakeModule(params(contact_language=contact_language, mail_type=mail_type), client=client),
        {"details": DETAILS, "production_access_enabled": True},
        {"details": DETAILS, "production_access_enabled": True},
    )

    assert result.values["changed"]
    request = client.put_account_details.call_args.kwargs
    assert request["ContactLanguage"] == "JA"
    assert request["MailType"] == "MARKETING"


def test_conflict_is_reported_as_unchanged():
    client = Mock()
    client.put_account_details.side_effect = ClientError(
        {"Error": {"Code": "ConflictException", "Message": "busy"}}, "PutAccountDetails"
    )
    module = FakeModule(params(), client=client)
    result, _require, _get = run(module, {"details": {}, "production_access_enabled": False})

    assert not result.values["changed"]
    module.warn.assert_called_once_with("AWS Simple Email Service account details request is already in progress")


def test_check_mode_preserves_observed_production_access():
    client = Mock()
    account = {"details": {}, "production_access_enabled": False}
    result, _require, _get = run(FakeModule(params(), client=client, check_mode=True), account)

    assert result.values["changed"] is True
    assert result.values["account"]["production_access_enabled"] is False
    assert result.values["account"]["details"]["website_url"] == "https://example.com"
    assert "use_case_description" not in result.values["account"]["details"]
    client.put_account_details.assert_not_called()


def test_check_mode_keeps_stored_use_case_description_and_review_status():
    client = Mock()
    account = {
        "details": {
            "contact_language": "EN",
            "mail_type": "TRANSACTIONAL",
            "review_details": {"case_id": "1", "status": "DENIED"},
            "use_case_description": '"Old use case"',
            "website_url": "https://old.example.com",
        },
        "production_access_enabled": False,
    }
    result, _require, _get = run(
        FakeModule(params(use_case_description="  New use case  "), client=client, check_mode=True),
        account,
    )

    details = result.values["account"]["details"]
    assert result.values["changed"] is True
    assert details["website_url"] == "https://example.com"
    assert details["use_case_description"] == '"Old use case"'
    assert details["review_details"] == {"case_id": "1", "status": "DENIED"}
    client.put_account_details.assert_not_called()


def test_return_documents_every_get_account_field():
    assert_documents_shape(documented_returns(plugin)["account"]["contains"], "sesv2", "GetAccountResponse")
