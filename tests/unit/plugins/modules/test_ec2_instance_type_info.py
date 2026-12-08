from unittest.mock import Mock, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.modules import ec2_instance_type_info as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
)


def test_module_contract():
    options = assert_module_contract(plugin)
    assert options["argument_spec"]["instance_types"]["elements"] == "str"


def test_documented_returns_cover_the_sdk_shape():
    assert_documents_shape(documented_returns(plugin)["instance_types"]["contains"], "ec2", "InstanceTypeInfo")


def run_info(params):
    module = FakeModule(
        dict({"filters": None, "include_unsupported_in_region": False, "instance_types": None}, **params), client=Mock()
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "query_list", return_value=[]) as query,
        pytest.raises(ModuleExit),
    ):
        plugin.main()

    return require.call_args.args[3]["describe_instance_types"], query.call_args.kwargs


def test_instance_type_filter_is_forwarded():
    methods, request = run_info({"instance_types": ["t3.micro", "t3.micro"]})

    assert methods == (
        "Filters",
        "NextToken",
    )
    # InstanceTypes fails for types not offered in the region; the filter returns no entry.
    assert "InstanceTypes" not in request
    assert request["Filters"] == [{"Name": "instance-type", "Values": ["t3.micro"]}]


def test_instance_types_take_precedence_over_the_instance_type_filter():
    _methods, request = run_info(
        {
            "filters": {"current-generation": True, "instance-type": ["m5.*"]},
            "instance_types": ["hpc7g.16xlarge"],
        }
    )

    assert request["Filters"] == [
        {"Name": "current-generation", "Values": ["true"]},
        {"Name": "instance-type", "Values": ["hpc7g.16xlarge"]},
    ]


def test_unsupported_region_types_are_requested_only_when_enabled():
    methods, request = run_info({"include_unsupported_in_region": True})
    assert request["IncludeUnsupportedInRegion"] is True
    assert "IncludeUnsupportedInRegion" in methods

    methods, request = run_info({"include_unsupported_in_region": False})
    assert "IncludeUnsupportedInRegion" not in request
    assert "IncludeUnsupportedInRegion" not in methods
