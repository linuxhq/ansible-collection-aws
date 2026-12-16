# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from unittest.mock import Mock, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.module_utils import transfer
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import FakeModule, ModuleFail, sdk_error


@pytest.mark.parametrize("code", ["ServiceUnavailableException", "ThrottlingException"])
def test_retry_retries_transient_errors(code):
    operation = Mock(side_effect=[sdk_error(code, "DescribeServer"), {}])
    with patch("time.sleep"):
        assert transfer.TRANSFER_RETRY(operation)() == {}

    assert operation.call_count == 2


@pytest.mark.parametrize(("method", "args"), [("list_servers", ()), ("list_users", ("s-1",))])
def test_paginators_use_the_transfer_retry(method, args):
    result_key = "Servers" if method == "list_servers" else "Users"
    with patch.object(transfer, "paginated_query_with_retries", return_value={result_key: [1]}) as query:
        assert getattr(transfer, method)(Mock(), FakeModule({}), *args) == [1]

    assert query.call_args.kwargs["retry_decorator"] is transfer.TRANSFER_RETRY


@pytest.mark.parametrize(
    ("method", "args", "msg"),
    [
        ("list_servers", (), "Unable to list Transfer Family servers"),
        ("list_users", ("s-1",), "Unable to list users of Transfer Family server s-1"),
    ],
)
def test_list_failure_names_the_operation(method, args, msg):
    error = sdk_error("AccessDeniedException", method)
    with patch.object(transfer, "paginated_query_with_retries", side_effect=error), pytest.raises(ModuleFail) as raised:
        getattr(transfer, method)(Mock(), FakeModule({}), *args)

    assert raised.value.values == {"msg": msg}


def test_list_users_of_a_missing_server_returns_none():
    error = sdk_error("ResourceNotFoundException", "ListUsers")
    with patch.object(transfer, "paginated_query_with_retries", side_effect=error):
        assert transfer.list_users(Mock(), FakeModule({}), "s-1") is None


@pytest.mark.parametrize(
    ("function", "method", "args"),
    [
        (transfer.describe_server, "describe_server", ("s-1",)),
        (transfer.describe_user, "describe_user", ("s-1", "user")),
    ],
)
def test_describe_returns_none_for_missing_resources(function, method, args):
    client = Mock()
    getattr(client, method).side_effect = sdk_error("ResourceNotFoundException", method)
    assert function(client, FakeModule({}), *args) is None


@pytest.mark.parametrize(
    ("function", "method", "args", "msg"),
    [
        (transfer.describe_server, "describe_server", ("s-1",), "Unable to describe Transfer Family server s-1"),
        (
            transfer.describe_user,
            "describe_user",
            ("s-1", "user"),
            "Unable to describe Transfer Family user user on server s-1",
        ),
    ],
)
def test_describe_failure_reports_changed(function, method, args, msg):
    client = Mock()
    getattr(client, method).side_effect = sdk_error("InternalServiceError", method)
    with pytest.raises(ModuleFail) as raised:
        function(client, FakeModule({}), *args, changed=True)

    assert raised.value.values == {"changed": True, "msg": msg}


def test_describe_server_does_not_read_the_vpc_endpoint():
    client = Mock()
    server = {"EndpointDetails": {"VpcEndpointId": "vpce-1"}, "ServerId": "s-1"}
    client.describe_server.return_value = {"Server": server}
    ec2 = Mock()
    assert transfer.describe_server(client, FakeModule({}, client=ec2), "s-1") == server
    ec2.describe_vpc_endpoints.assert_not_called()


def vpc_server(server_id, endpoint_id):
    return {"EndpointDetails": {"VpcEndpointId": endpoint_id}, "ServerId": server_id}


def query_endpoints(*endpoints, **kwargs):
    return patch.object(
        transfer, "paginated_query_with_retries", return_value={"VpcEndpoints": list(endpoints)}, **kwargs
    )


def test_endpoint_security_groups_are_added_from_the_vpc_endpoint_in_ec2_order():
    ec2 = Mock()
    endpoint = {"Groups": [{"GroupId": "sg-2"}, {"GroupId": "sg-1"}], "VpcEndpointId": "vpce-1"}
    with query_endpoints(endpoint) as query:
        result = transfer.add_endpoint_security_groups(FakeModule({}, client=ec2), vpc_server("s-1", "vpce-1"))

    assert query.call_args.args == (ec2, "describe_vpc_endpoints")
    assert query.call_args.kwargs["Filters"] == [{"Name": "vpc-endpoint-id", "Values": ["vpce-1"]}]
    # paginated_query_with_retries retries each page itself, so the call takes a decorator, not aws_retry.
    assert query.call_args.kwargs["retry_decorator"] is not None
    assert "aws_retry" not in query.call_args.kwargs
    assert result["EndpointDetails"]["SecurityGroupIds"] == ["sg-2", "sg-1"]


def test_endpoints_of_several_servers_are_read_in_one_paginated_query():
    endpoints = [
        {"Groups": [{"GroupId": "sg-1"}], "VpcEndpointId": "vpce-1"},
        {"Groups": [{"GroupId": "sg-2"}], "VpcEndpointId": "vpce-2"},
    ]
    servers = [vpc_server("s-1", "vpce-1"), vpc_server("s-2", "vpce-2"), vpc_server("s-3", "vpce-1")]
    with query_endpoints(*endpoints) as query:
        transfer.add_endpoints_security_groups(FakeModule({}, client=Mock()), servers)

    query.assert_called_once()
    assert query.call_args.kwargs["Filters"] == [{"Name": "vpc-endpoint-id", "Values": ["vpce-1", "vpce-2"]}]
    assert [server["EndpointDetails"]["SecurityGroupIds"] for server in servers] == [["sg-1"], ["sg-2"], ["sg-1"]]


def test_a_deleted_vpc_endpoint_leaves_its_server_without_security_groups():
    with query_endpoints():
        server = transfer.add_endpoint_security_groups(FakeModule({}, client=Mock()), vpc_server("s-1", "vpce-gone"))

    assert server["EndpointDetails"] == {"VpcEndpointId": "vpce-gone"}


@pytest.mark.parametrize("server", [None, {"EndpointType": "PUBLIC", "ServerId": "s-1"}])
def test_servers_without_a_vpc_endpoint_read_no_endpoint(server):
    with query_endpoints() as query:
        assert transfer.add_endpoint_security_groups(FakeModule({}, client=Mock()), server) == server

    query.assert_not_called()


def test_vpc_endpoint_failure_names_the_endpoints():
    error = sdk_error("UnauthorizedOperation", "DescribeVpcEndpoints")
    with query_endpoints(side_effect=error), pytest.raises(ModuleFail) as raised:
        transfer.add_endpoint_security_groups(FakeModule({}, client=Mock()), vpc_server("s-1", "vpce-1"), changed=True)

    assert raised.value.values == {
        "changed": True,
        "msg": "Unable to describe VPC endpoints vpce-1 of Transfer Family servers",
    }


def test_user_result_adds_server_id_and_keys_and_keeps_tag_case():
    user = {"Arn": "arn:u", "Tags": [{"Key": "CostCenter", "Value": "a"}], "UserName": "alice"}
    assert transfer.user_result(user, "s-1") == {
        "arn": "arn:u",
        "server_id": "s-1",
        "ssh_public_keys": [],
        "tags": {"CostCenter": "a"},
        "user_name": "alice",
    }
    assert "ServerId" not in user


def test_tag_methods_name_the_arn_parameter():
    assert transfer.transfer_tag_methods({"a": "b"}, ["c"]) == {
        "tag_resource": ("Arn", "Tags"),
        "untag_resource": ("Arn", "TagKeys"),
    }
    assert transfer.transfer_tag_methods({}, []) == {}


def test_untag_failure_after_no_write_reports_unchanged():
    client = Mock()
    client.untag_resource.side_effect = sdk_error("InvalidRequestException", "UntagResource")
    with pytest.raises(ModuleFail) as raised:
        transfer.reconcile_transfer_tags(FakeModule({}), client, "arn", {}, ["a"], "server s-1")

    assert raised.value.values == {"changed": False, "msg": "Unable to remove tags from server s-1"}


def test_tag_failure_after_untag_reports_changed():
    client = Mock()
    client.tag_resource.side_effect = sdk_error("InvalidRequestException", "TagResource")
    with pytest.raises(ModuleFail) as raised:
        transfer.reconcile_transfer_tags(FakeModule({}), client, "arn", {"b": "c"}, ["a"], "server s-1")

    assert raised.value.values == {"changed": True, "msg": "Unable to tag server s-1"}
    client.untag_resource.assert_called_once_with(Arn="arn", TagKeys=["a"], aws_retry=True)
