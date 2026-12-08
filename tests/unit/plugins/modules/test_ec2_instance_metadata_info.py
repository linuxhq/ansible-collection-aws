from unittest.mock import Mock, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.modules import ec2_instance_metadata_info as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
)


def test_module_contract():
    options = assert_module_contract(plugin)
    assert options["argument_spec"] == {}


def test_documented_returns_cover_the_sdk_shape():
    assert_documents_shape(
        documented_returns(plugin)["account_level"]["contains"], "ec2", "InstanceMetadataDefaultsResponse"
    )


def test_returns_account_defaults_and_region():
    module = FakeModule({}, client=Mock(), region="us-west-2")
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(
            plugin,
            "get_instance_metadata_defaults",
            return_value={"http_tokens": "required"},
        ),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert raised.value.values["region"] == "us-west-2"
    assert raised.value.values["account_level"] == {"http_tokens": "required"}
