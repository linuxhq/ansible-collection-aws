import json
from unittest.mock import Mock, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.modules import ssm_document_info as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
    sdk_error,
)


def params(**overrides):
    values = {"document_format": "JSON", "document_version": None, "filters": None, "name": None, "version_name": None}
    values.update(overrides)
    return values


def described(document_format="JSON"):
    return {"Document": {"DocumentFormat": document_format, "Name": "example", "Tags": []}}


def run(module, documents=None):
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require_client_methods,
        patch.object(plugin, "query_list", return_value=documents or []) as query_list,
        pytest.raises((ModuleExit, ModuleFail)) as raised,
    ):
        plugin.main()

    return raised.value, require_client_methods, query_list


def test_module_contract():
    captured = assert_module_contract(plugin)

    assert len(captured["mutually_exclusive"]) == 2


@pytest.mark.parametrize("key", ["document", "documents"])
def test_documented_returns_cover_the_sdk_shape(key):
    # Each document is the GetDocument response with every member AWS sends.
    assert_documents_shape(documented_returns(plugin)[key]["contains"], "ssm", "GetDocumentResult")


def test_content_transform_returns_json_unchanged_and_text_as_is():
    assert plugin.content_transform('{"schemaVersion":"2.2"}', "JSON") == {"schemaVersion": "2.2"}
    assert plugin.content_transform("not-json", "JSON") == "not-json"


@pytest.mark.parametrize("document_format", ["TEXT", "YAML"])
def test_yaml_and_text_content_is_returned_as_a_string_even_in_json_syntax(document_format):
    # AWS returns a YAML document written in JSON-compatible syntax exactly as it was stored.
    content = '{"schemaVersion":"2.2","mainSteps":[]}'
    client = Mock()
    client.describe_document.return_value = described(document_format)
    client.get_document.return_value = {"Content": content, "DocumentFormat": document_format, "Name": "example"}
    result, _require, _query = run(FakeModule(params(name="example", document_format=document_format), client=client))

    assert result.values["document"]["content"] == content


def test_empty_name_lists_every_document():
    client = Mock()
    result, require_client_methods, query_list = run(FakeModule(params(name=""), client=client))

    assert result.values == {"changed": False, "document": {}, "documents": []}
    assert "list_documents" in require_client_methods.call_args.args[3]
    query_list.assert_called_once()
    client.describe_document.assert_not_called()


def test_version_name_omits_document_version_and_loads_content_and_tags():
    client = Mock()
    client.describe_document.return_value = {
        "Document": {"DocumentFormat": "JSON", "Name": "example", "Tags": [{"Key": "Name", "Value": "example"}]}
    }
    client.get_document.return_value = {"Content": '{"schemaVersion":"2.2"}', "Name": "example"}
    module = FakeModule(params(name="example", version_name="production"), client=client)
    result, require_client_methods, _query = run(module)

    require_client_methods.assert_called_once_with(
        module,
        client,
        "Systems Manager",
        {
            "describe_document": ("Name", "VersionName"),
            "get_document": ("Name", "DocumentFormat", "VersionName"),
        },
    )
    assert "DocumentVersion" not in client.get_document.call_args.kwargs
    assert client.get_document.call_args.kwargs["VersionName"] == "production"
    assert result.values["document"]["content"] == {"schemaVersion": "2.2"}
    assert result.values["document"]["tags"] == {"Name": "example"}
    client.list_tags_for_resource.assert_not_called()


def test_listed_documents_return_the_tags_listed_with_them():
    client = Mock(
        get_document=Mock(side_effect=[{"Content": "{}", "Name": "first"}, {"Content": "{}", "Name": "second"}])
    )
    identifiers = [
        {"DocumentFormat": "JSON", "Name": "first", "Tags": [{"Key": "Team", "Value": "Blue"}]},
        {"DocumentFormat": "JSON", "Name": "second", "Tags": []},
    ]
    result, _require, _query = run(FakeModule(params(), client=client), identifiers)

    assert [document["tags"] for document in result.values["documents"]] == [{"Team": "Blue"}, {}]
    client.list_tags_for_resource.assert_not_called()


def test_content_keys_are_returned_unchanged():
    content = {
        "schemaVersion": "2.2",
        "parameters": {"Message": {"type": "String"}},
        "mainSteps": [{"action": "aws:executeScript", "inputs": {"InputPayload": {"Key_Name": 1}}}],
    }
    client = Mock()
    client.describe_document.return_value = described()
    client.get_document.return_value = {"Content": json.dumps(content), "Name": "example"}
    result, _require, _query = run(FakeModule(params(name="example"), client=client))

    assert result.values["documents"][0]["content"] == content


def test_filter_values_are_converted_to_strings():
    _result, _require, query_list = run(FakeModule(params(filters={"Owner": [123]}), client=Mock()))

    assert query_list.call_args.kwargs["Filters"] == [{"Key": "Owner", "Values": ["123"]}]


def test_null_filter_value_is_rejected_before_listing():
    result, _require, query_list = run(FakeModule(params(filters={"tag:team": None}), client=Mock()))

    assert result.values["msg"] == "filters.tag:team must not contain a null value"
    query_list.assert_not_called()


@pytest.mark.parametrize("version", [{"document_version": "3"}, {"version_name": "production"}])
def test_listed_documents_without_the_requested_version_are_omitted(version):
    client = Mock(
        get_document=Mock(
            side_effect=[sdk_error("InvalidDocumentVersion", "GetDocument"), {"Content": "{}", "Name": "second"}]
        ),
    )
    module = FakeModule(params(**version), client=client)
    result, _require, _query = run(
        module,
        [
            {"DocumentFormat": "JSON", "Name": "first", "Tags": []},
            {"DocumentFormat": "JSON", "Name": "second", "Tags": []},
        ],
    )

    assert [document["name"] for document in result.values["documents"]] == ["second"]


def test_named_document_without_the_requested_version_returns_empty():
    client = Mock(describe_document=Mock(side_effect=sdk_error("InvalidDocumentVersion", "DescribeDocument")))
    result, _require, _query = run(FakeModule(params(name="example", version_name="production"), client=client))

    assert result.values["document"] == {}
    assert result.values["documents"] == []
    client.describe_document.assert_called_once_with(Name="example", VersionName="production", aws_retry=True)
    client.get_document.assert_not_called()


@pytest.mark.parametrize(
    ("document_format", "requested", "available"),
    [
        ("JSON", "JSON", True),
        ("JSON", "YAML", True),
        ("YAML", "JSON", True),
        ("JSON", "TEXT", False),
        ("YAML", "TEXT", False),
        ("TEXT", "TEXT", True),
        ("TEXT", "JSON", False),
        ("TEXT", "YAML", False),
    ],
)
def test_format_available_only_converts_between_json_and_yaml(document_format, requested, available):
    assert plugin.format_available(document_format, requested) is available


def test_listed_documents_that_cannot_be_served_in_the_requested_format_are_skipped():
    client = Mock(
        get_document=Mock(return_value={"Content": "echo", "DocumentFormat": "TEXT", "Name": "text"}),
    )
    identifiers = [
        {"DocumentFormat": "JSON", "Name": "json", "Tags": []},
        {"DocumentFormat": "YAML", "Name": "yaml", "Tags": []},
        {"DocumentFormat": "TEXT", "Name": "text", "Tags": []},
    ]
    result, _require, _query = run(FakeModule(params(document_format="TEXT"), client=client), identifiers)

    assert [document["name"] for document in result.values["documents"]] == ["text"]
    client.get_document.assert_called_once_with(
        DocumentFormat="TEXT", DocumentVersion="$LATEST", Name="text", aws_retry=True
    )


def test_named_document_that_cannot_be_served_in_the_requested_format_returns_empty():
    client = Mock(describe_document=Mock(return_value=described("JSON")))
    result, _require, _query = run(FakeModule(params(name="example", document_format="TEXT"), client=client))

    assert result.values["document"] == {}
    assert result.values["documents"] == []
    client.describe_document.assert_called_once_with(DocumentVersion="$LATEST", Name="example", aws_retry=True)
    client.get_document.assert_not_called()
