from unittest.mock import Mock, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.modules import ecs_ecr_info as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    assert_module_contract,
    sdk_error,
)


def test_module_contract():
    options = assert_module_contract(plugin)
    assert options["argument_spec"]["repository_names"]["elements"] == "str"


def test_repository_filters_are_sent_to_ecr():
    module = FakeModule(
        {"registry_id": None, "repository_names": ["app", "app"]},
        client=Mock(),
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(
            plugin,
            "paginated_query_with_retries",
            return_value={"repositories": []},
        ) as query,
        pytest.raises(ModuleExit),
    ):
        plugin.main()

    assert require.call_args.args[3] == {
        "describe_repositories": (
            "repositoryNames",
            "nextToken",
        )
    }
    assert query.call_args.kwargs["repositoryNames"] == ["app"]


def repository(name):
    return {"repositoryArn": f"arn:aws:ecr:us-east-1:123456789012:repository/{name}", "repositoryName": name}


@pytest.mark.parametrize("registry_id", [None, "123456789012"])
def test_missing_repository_keeps_the_repositories_that_exist(registry_id):
    module = FakeModule(
        {"registry_id": registry_id, "repository_names": ["app", "missing", "web"]},
        client=Mock(),
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(
            plugin,
            "paginated_query_with_retries",
            side_effect=[
                sdk_error("RepositoryNotFoundException", "DescribeRepositories"),
                {"repositories": [repository("app")]},
                sdk_error("RepositoryNotFoundException", "DescribeRepositories"),
                {"repositories": [repository("web")]},
            ],
        ) as query,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert [repo["repository_name"] for repo in raised.value.values["repositories"]] == ["app", "web"]
    # Every request, including the per-name retries, is sent to the requested registry.
    registry = {"registryId": registry_id} if registry_id else {}
    assert [describe.kwargs for describe in query.call_args_list] == [
        dict(registry, repositoryNames=names) for names in (["app", "missing", "web"], ["app"], ["missing"], ["web"])
    ]
    assert require.call_args.args[3] == {"describe_repositories": (*registry, "repositoryNames", "nextToken")}


def test_single_missing_repository_returns_an_empty_list():
    module = FakeModule(
        {"registry_id": None, "repository_names": ["missing"]},
        client=Mock(),
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(
            plugin,
            "paginated_query_with_retries",
            side_effect=sdk_error("RepositoryNotFoundException", "DescribeRepositories"),
        ) as query,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.main()

    assert raised.value.values["repositories"] == []
    query.assert_called_once()
