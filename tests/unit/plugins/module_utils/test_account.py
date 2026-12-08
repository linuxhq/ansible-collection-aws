from datetime import datetime, timezone
from unittest.mock import Mock

from ansible_collections.linuxhq.aws.plugins.module_utils import account
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import FakeModule


def test_complete_account_information():
    client = Mock()
    created = datetime(2020, 1, 2, tzinfo=timezone.utc)
    client.get_account_information.return_value = {
        "AccountName": "Production",
        "AccountId": "123456789012",
        "AccountCreatedDate": created,
        "AccountState": "ACTIVE",
        "AdditionalField": "value",
        "ResponseMetadata": {"RequestId": "ignored"},
    }
    assert account.get_account(FakeModule({}), client, {}) == {
        "account_name": "Production",
        "account_id": "123456789012",
        "account_created_date": "2020-01-02T00:00:00+00:00",
        "account_state": "ACTIVE",
        "additional_field": "value",
    }
