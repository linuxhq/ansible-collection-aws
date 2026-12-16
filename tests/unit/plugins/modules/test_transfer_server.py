from unittest.mock import Mock, patch

import pytest

from ansible_collections.linuxhq.aws.plugins.modules import transfer_server as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    FakeModule,
    ModuleExit,
    ModuleFail,
    assert_documents_shape,
    assert_module_contract,
    documented_returns,
    sdk_error,
)

ARN = "arn:aws:transfer:us-east-1:123456789012:server/s-0123456789abcdef0"
SERVER_ID = "s-0123456789abcdef0"


def params(**overrides):
    values = {
        "certificate": None,
        "domain": None,
        "endpoint_details": None,
        "endpoint_type": None,
        "identity_provider_details": None,
        "identity_provider_type": None,
        "logging_role": None,
        "name": "example",
        "post_authentication_login_banner": None,
        "pre_authentication_login_banner": None,
        "protocols": None,
        "purge_tags": True,
        "security_policy_name": None,
        "server_id": None,
        "state": "present",
        "tags": None,
        "wait": False,
        "wait_delay": 15,
        "wait_timeout": 600,
    }
    values.update(overrides)
    return values


def described(**overrides):
    server = {
        "Arn": ARN,
        "Domain": "S3",
        "EndpointType": "PUBLIC",
        "IdentityProviderType": "SERVICE_MANAGED",
        "Protocols": ["SFTP"],
        "SecurityPolicyName": "TransferSecurityPolicy-2018-11",
        "ServerId": SERVER_ID,
        "State": "ONLINE",
        "Tags": [{"Key": "Name", "Value": "example"}],
    }
    server.update(overrides)
    return server


def run(module, servers=(), listed=None, require_effect=None, waiter_effect=None):
    """Run main with ListServers answering the IDs of servers and DescribeServer answering each server.

    listed overrides the IDs ListServers answers; require_effect is the require_client_methods side effect, and
    waiter_effect the run_waiter side effect.
    """
    by_id = {server["ServerId"]: server for server in servers}
    listed = list(by_id) if listed is None else listed
    module._client = module._client or Mock()
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods", side_effect=require_effect) as require,
        patch.object(plugin, "list_servers", return_value=[{"ServerId": key} for key in listed]),
        patch.object(
            plugin, "describe_server", side_effect=lambda client, module, server_id, changed=False: by_id.get(server_id)
        ),
        patch.object(plugin, "run_waiter", side_effect=waiter_effect) as waiter,
        patch.object(plugin, "custom_waiter"),
        pytest.raises((ModuleExit, ModuleFail)) as raised,
    ):
        plugin.main()

    return raised.value, require, waiter


def eip_client(*addresses):
    """Return a client whose DescribeAddresses answers addresses, by default one unassociated eipalloc-1."""
    client = Mock()
    client.describe_addresses.return_value = {"Addresses": list(addresses) or [{"AllocationId": "eipalloc-1"}]}
    return client


def required_methods(require):
    """Return the service and methods of each require_client_methods call, in order."""
    return [(call.args[2], call.args[3]) for call in require.call_args_list]


def reject_writes(module, client, service, methods, changed=False):
    """A require_client_methods side effect for a botocore that supports the reads but none of the writes."""
    if set(methods) - {"describe_addresses", "describe_server", "list_servers"}:
        raise ModuleFail({"msg": f"Installed botocore does not support {service}"})


def endpoint_groups(*group_ids):
    """Patch the VPC endpoint read to give each VPC server group_ids."""

    def add(module, server, changed=False):
        if server and server.get("EndpointType") == "VPC":
            server["EndpointDetails"]["SecurityGroupIds"] = list(group_ids)

        return server

    return patch.object(plugin, "add_endpoint_security_groups", side_effect=add)


def test_module_contract():
    options = assert_module_contract(plugin)
    spec = options["argument_spec"]
    assert options["mutually_exclusive"] == [["name", "server_id"]]
    assert options["required_one_of"] == [["name", "server_id"]]
    assert spec["purge_tags"]["default"] is True
    assert "default" not in spec["tags"]
    assert spec["wait"]["default"] is True


def test_documented_server_matches_sdk_shape():
    contains = documented_returns(plugin)["server"]["contains"]
    assert_documents_shape(contains, "transfer", "DescribedServer")


def test_explicit_null_identifiers_are_rejected():
    result, _require, _waiter = run(FakeModule(params(name=None)))
    assert result.values["msg"] == "one of the following is required: name, server_id"


def test_tags_name_must_match_name():
    result, _require, _waiter = run(FakeModule(params(tags={"Name": "other"})))
    assert result.values["msg"] == "tags.Name must match name, which owns the Name tag"


def test_creates_server_with_name_tag_and_supplied_options():
    client = Mock()
    client.create_server.return_value = {"ServerId": SERVER_ID}
    module = FakeModule(params(protocols=["SFTP", "SFTP"], endpoint_type="PUBLIC", tags={"Team": "a"}), client=client)
    result, _require, _waiter = run(module)

    client.create_server.assert_called_once_with(
        EndpointType="PUBLIC",
        Protocols=["SFTP"],
        Tags=[{"Key": "Team", "Value": "a"}, {"Key": "Name", "Value": "example"}],
        aws_retry=True,
    )
    assert result.values["changed"] is True


@pytest.mark.parametrize("check_mode", [False, True])
def test_create_tag_limit_counts_the_name_tag(check_mode):
    client = Mock()
    tags = {f"key{index}": "value" for index in range(50)}
    result, _require, _waiter = run(FakeModule(params(tags=tags), check_mode=check_mode, client=client))

    client.create_server.assert_not_called()
    assert result.values["msg"] == "tags must contain at most 50 entries"


def test_identity_provider_type_change_sends_only_supplied_details():
    client = Mock()
    current = described(
        IdentityProviderType="AWS_LAMBDA",
        IdentityProviderDetails={"Function": "arn:fn", "SftpAuthenticationMethods": "PASSWORD"},
    )
    details = {
        "directory_id": None,
        "function": None,
        "invocation_role": "arn:role",
        "sftp_authentication_methods": None,
        "url": "https://example.com",
    }
    module = FakeModule(params(identity_provider_details=details, identity_provider_type="API_GATEWAY"), client=client)
    run(module, [current])

    client.update_server.assert_called_once_with(
        ServerId=SERVER_ID,
        IdentityProviderType="API_GATEWAY",
        IdentityProviderDetails={"InvocationRole": "arn:role", "Url": "https://example.com"},
        aws_retry=True,
    )


def test_create_waits_for_the_server_to_come_online():
    client = Mock()
    client.create_server.return_value = {"ServerId": SERVER_ID}
    _result, _require, waiter = run(FakeModule(params(wait=True), client=client))

    assert waiter.call_args.kwargs["ServerId"] == SERVER_ID
    client.get_waiter.assert_called_once_with("server_online")


def test_check_mode_create_predicts_without_writing():
    client = Mock()
    result, _require, _waiter = run(FakeModule(params(protocols=["SFTP"]), check_mode=True, client=client))

    client.create_server.assert_not_called()
    assert result.values["changed"] is True
    assert result.values["server"]["protocols"] == ["SFTP"]
    assert result.values["server"]["tags"] == {"Name": "example"}
    assert "server_id" not in result.values["server"]


def test_missing_server_id_cannot_create():
    result, _require, _waiter = run(FakeModule(params(name=None, server_id=SERVER_ID)))
    assert result.values["msg"] == (
        f"Transfer Family server {SERVER_ID} does not exist; supply name to create a server"
    )


def test_ambiguous_name_fails():
    servers = [described(ServerId="s-1"), described(ServerId="s-2")]
    result, _require, _waiter = run(FakeModule(params()), servers)
    assert result.values["msg"] == "Multiple Transfer Family servers are named example: s-1, s-2"


def test_server_with_another_name_is_not_matched():
    client = Mock()
    client.create_server.return_value = {"ServerId": "s-new"}
    other = described(Tags=[{"Key": "Name", "Value": "other"}])
    run(FakeModule(params(), client=client), [other])
    client.create_server.assert_called_once()


def test_converged_server_is_unchanged():
    client = Mock()
    module = FakeModule(params(protocols=["SFTP"], endpoint_type="PUBLIC"), client=client)
    result, _require, _waiter = run(module, [described()])

    client.update_server.assert_not_called()
    assert result.values["changed"] is False
    assert result.values["server"]["server_id"] == SERVER_ID


def test_only_supplied_options_differing_are_updated():
    client = Mock()
    module = FakeModule(
        params(protocols=["FTPS", "SFTP"], pre_authentication_login_banner="hello", security_policy_name=None),
        client=client,
    )
    result, _require, _waiter = run(module, [described()])

    client.update_server.assert_called_once_with(
        ServerId=SERVER_ID, PreAuthenticationLoginBanner="hello", Protocols=["FTPS", "SFTP"], aws_retry=True
    )
    assert result.values["changed"] is True


def test_empty_string_matches_an_unset_setting():
    client = Mock()
    run(FakeModule(params(logging_role=""), client=client), [described()])
    client.update_server.assert_not_called()


def test_protocols_are_compared_without_order():
    client = Mock()
    run(FakeModule(params(protocols=["SFTP", "FTPS"]), client=client), [described(Protocols=["FTPS", "SFTP"])])
    client.update_server.assert_not_called()


def test_domain_cannot_change():
    result, _require, _waiter = run(FakeModule(params(domain="EFS")), [described()])
    assert result.values["msg"].startswith(f"Unable to change the domain of Transfer Family server {SERVER_ID}")


def test_endpoint_details_send_only_supplied_suboptions():
    client = Mock()
    current = described(
        EndpointDetails={"SubnetIds": ["subnet-1"], "VpcEndpointId": "vpce-1", "VpcId": "vpc-1"}, EndpointType="VPC"
    )
    details = {"address_allocation_ids": None, "security_group_ids": None, "subnet_ids": ["subnet-2"], "vpc_id": None}
    with endpoint_groups():
        run(FakeModule(params(endpoint_details=details), client=client), [current])

    client.update_server.assert_called_once_with(
        ServerId=SERVER_ID, EndpointDetails={"SubnetIds": ["subnet-2"]}, aws_retry=True
    )
    client.modify_vpc_endpoint.assert_not_called()


def test_identity_provider_details_keep_settings_not_supplied():
    client = Mock()
    current = described(IdentityProviderDetails={"Function": "arn:fn", "SftpAuthenticationMethods": "PASSWORD"})
    details = {
        "directory_id": None,
        "function": None,
        "invocation_role": None,
        "sftp_authentication_methods": "PUBLIC_KEY",
        "url": None,
    }
    run(FakeModule(params(identity_provider_details=details), client=client), [current])

    client.update_server.assert_called_once_with(
        ServerId=SERVER_ID,
        IdentityProviderDetails={"Function": "arn:fn", "SftpAuthenticationMethods": "PUBLIC_KEY"},
        aws_retry=True,
    )


def test_name_tag_is_kept_when_tags_are_purged():
    client = Mock()
    current = described(Tags=[{"Key": "Name", "Value": "example"}, {"Key": "old", "Value": "1"}])
    run(FakeModule(params(tags={"new": "2"}), client=client), [current])

    client.untag_resource.assert_called_once_with(Arn=ARN, TagKeys=["old"], aws_retry=True)
    client.tag_resource.assert_called_once_with(Arn=ARN, Tags=[{"Key": "new", "Value": "2"}], aws_retry=True)


def test_omitted_tags_leave_other_tags():
    client = Mock()
    current = described(Tags=[{"Key": "Name", "Value": "example"}, {"Key": "old", "Value": "1"}])
    result, _require, _waiter = run(FakeModule(params(), client=client), [current])

    client.untag_resource.assert_not_called()
    assert result.values["changed"] is False


def test_server_id_without_name_does_not_manage_the_name_tag():
    client = Mock()
    module = FakeModule(params(name=None, server_id=SERVER_ID, tags={"Team": "a"}), client=client)
    run(module, [described(Tags=[])])
    client.tag_resource.assert_called_once_with(Arn=ARN, Tags=[{"Key": "Team", "Value": "a"}], aws_retry=True)


def test_check_mode_update_predicts_without_writing():
    client = Mock()
    module = FakeModule(params(protocols=["FTP"], tags={"a": "b"}), check_mode=True, client=client)
    result, _require, _waiter = run(module, [described()])

    client.update_server.assert_not_called()
    client.tag_resource.assert_not_called()
    assert result.values["changed"] is True
    assert result.values["server"]["protocols"] == ["FTP"]
    assert result.values["server"]["tags"] == {"Name": "example", "a": "b"}


@pytest.mark.parametrize(("state", "waits"), [("ONLINE", True), ("STARTING", True), ("OFFLINE", False)])
def test_update_waits_only_for_a_server_that_was_running(state, waits):
    client = Mock()
    module = FakeModule(params(protocols=["FTP"], wait=True), client=client)
    _result, _require, waiter = run(module, [described(State=state)])
    assert waiter.called is waits


def test_tag_failure_reports_the_earlier_update():
    client = Mock()
    client.tag_resource.side_effect = sdk_error("InvalidRequestException", "TagResource")
    module = FakeModule(params(protocols=["FTP"], tags={"a": "b"}), client=client)
    result, _require, _waiter = run(module, [described()])

    assert result.values["changed"] is True
    assert result.values["msg"] == f"Unable to tag Transfer Family server {SERVER_ID}"


def test_absent_deletes_and_waits():
    client = Mock()
    module = FakeModule(params(state="absent", wait=True), client=client)
    result, _require, waiter = run(module, [described()])

    client.delete_server.assert_called_once_with(ServerId=SERVER_ID, aws_retry=True)
    assert waiter.call_args.kwargs["ServerId"] == SERVER_ID
    assert result.values["changed"] is True


@pytest.mark.parametrize("check_mode", [False, True])
def test_absent_missing_server_is_unchanged(check_mode):
    client = Mock()
    result, _require, _waiter = run(FakeModule(params(state="absent"), check_mode=check_mode, client=client))

    client.delete_server.assert_not_called()
    assert result.values == {"changed": False, "state": "absent"}


def test_absent_check_mode_does_not_delete():
    client = Mock()
    result, _require, _waiter = run(FakeModule(params(state="absent"), check_mode=True, client=client), [described()])

    client.delete_server.assert_not_called()
    assert result.values["changed"] is True


def test_server_deleted_elsewhere_is_unchanged():
    client = Mock()
    client.delete_server.side_effect = sdk_error("ResourceNotFoundException", "DeleteServer")
    result, _require, _waiter = run(FakeModule(params(state="absent"), client=client), [described()])
    assert result.values == {"changed": False, "state": "absent"}


def test_deleted_waiter_succeeds_when_the_server_is_gone():
    acceptors = plugin.TRANSFER_WAITER_MODEL_DATA["server_deleted"]["acceptors"]
    assert acceptors == [{"expected": "ResourceNotFoundException", "matcher": "error", "state": "success"}]


VPC_DETAILS = {"SubnetIds": ["subnet-a"], "VpcId": "vpc-1"}


def vpc_params(**overrides):
    details = {
        "address_allocation_ids": ["eipalloc-1"],
        "security_group_ids": None,
        "subnet_ids": ["subnet-a"],
        "vpc_id": "vpc-1",
    }
    return params(endpoint_details=details, endpoint_type="VPC", **overrides)


def test_create_attaches_elastic_ips_after_creating():
    client = eip_client()
    client.create_server.return_value = {"ServerId": SERVER_ID}
    result, _require, waiter = run(FakeModule(vpc_params(), client=client))

    # CreateServer rejects AddressAllocationIds, so they are sent only to the stopped server.
    assert client.create_server.call_args.kwargs["EndpointDetails"] == VPC_DETAILS
    client.stop_server.assert_called_once_with(ServerId=SERVER_ID, aws_retry=True)
    client.update_server.assert_called_once_with(
        ServerId=SERVER_ID, EndpointDetails={"AddressAllocationIds": ["eipalloc-1"]}, aws_retry=True
    )
    client.start_server.assert_called_once_with(ServerId=SERVER_ID, aws_retry=True)
    assert [call.args[0] for call in client.get_waiter.call_args_list] == [
        "server_online",
        "server_offline",
        "server_online",
    ]
    assert waiter.call_count == 3
    assert result.values["changed"] is True


def test_attached_elastic_ips_do_not_stop_the_server():
    client = Mock()
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS, AddressAllocationIds=["eipalloc-1"]))
    result, _require, _waiter = run(FakeModule(vpc_params(), client=client), [current])

    client.stop_server.assert_not_called()
    client.update_server.assert_not_called()
    assert result.values["changed"] is False


@pytest.mark.parametrize(
    ("state", "waiters"),
    [
        ("ONLINE", ["server_offline", "server_online"]),
        ("STARTING", ["server_online", "server_offline", "server_online"]),
        ("OFFLINE", []),
        ("STOPPING", ["server_offline"]),
    ],
)
def test_server_without_elastic_ips_has_them_attached_and_its_state_restored(state, waiters):
    client = eip_client()
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS), State=state)
    result, _require, _waiter = run(FakeModule(vpc_params(), client=client), [current])

    restarts = state in ("ONLINE", "STARTING")
    assert client.stop_server.called is restarts
    assert client.start_server.called is restarts
    assert [call.args[0] for call in client.get_waiter.call_args_list] == waiters
    client.update_server.assert_called_once_with(
        ServerId=SERVER_ID, EndpointDetails={"AddressAllocationIds": ["eipalloc-1"]}, aws_retry=True
    )
    assert result.values["changed"] is True


@pytest.mark.parametrize("state", ["START_FAILED", "STOP_FAILED"])
def test_failed_server_state_fails_before_attaching(state):
    client = Mock()
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS), State=state)
    result, _require, _waiter = run(FakeModule(vpc_params(protocols=["FTPS"]), client=client), [current])

    client.update_server.assert_not_called()
    client.stop_server.assert_not_called()
    assert "changed" not in result.values
    assert result.values["msg"] == (
        f"Unable to attach Elastic IPs to Transfer Family server {SERVER_ID}: the server is {state}"
    )


def test_other_attached_elastic_ips_fail_without_changes():
    client = Mock()
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS, AddressAllocationIds=["eipalloc-old"]))
    result, _require, _waiter = run(FakeModule(vpc_params(), client=client), [current])

    client.stop_server.assert_not_called()
    client.update_server.assert_not_called()
    assert "changed" not in result.values
    assert result.values["msg"].startswith("Unable to change the Elastic IPs of Transfer Family server")


@pytest.mark.parametrize(
    ("state", "predicted"),
    [("ONLINE", "ONLINE"), ("STARTING", "ONLINE"), ("OFFLINE", "OFFLINE"), ("STOPPING", "OFFLINE")],
)
def test_check_mode_predicts_attached_elastic_ips(state, predicted):
    client = eip_client()
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS), State=state)
    result, _require, _waiter = run(FakeModule(vpc_params(), check_mode=True, client=client), [current])

    client.stop_server.assert_not_called()
    assert result.values["changed"] is True
    assert result.values["server"]["endpoint_details"]["address_allocation_ids"] == ["eipalloc-1"]
    assert result.values["server"]["state"] == predicted


def test_stop_failure_reports_change_context():
    client = eip_client()
    client.stop_server.side_effect = sdk_error("InvalidRequestException", "StopServer")
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS))
    result, _require, _waiter = run(FakeModule(vpc_params(), client=client), [current])

    client.update_server.assert_not_called()
    assert result.values["msg"] == f"Unable to stop Transfer Family server {SERVER_ID} to attach Elastic IPs"


@pytest.mark.parametrize(
    ("failing", "message"),
    [
        ("update_server", "Unable to attach Elastic IPs to"),
        ("start_server", "Unable to start"),
    ],
)
def test_failure_after_stopping_reports_the_server_left_stopped(failing, message):
    client = eip_client()
    getattr(client, failing).side_effect = sdk_error("InvalidRequestException", "Operation")
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS))
    result, _require, _waiter = run(FakeModule(vpc_params(), client=client), [current])

    client.stop_server.assert_called_once()
    assert result.values["changed"] is True
    assert result.values["msg"].startswith(message)
    assert result.values["msg"].endswith("; the server was left stopped (OFFLINE)")


def test_failure_on_a_server_that_was_offline_does_not_report_a_stop():
    client = eip_client()
    client.update_server.side_effect = sdk_error("InvalidRequestException", "UpdateServer")
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS), State="OFFLINE")
    result, _require, _waiter = run(FakeModule(vpc_params(), client=client), [current])

    assert result.values["msg"] == f"Unable to attach Elastic IPs to Transfer Family server {SERVER_ID}"


@pytest.mark.parametrize(
    ("overrides", "current_overrides", "reason"),
    [
        (
            {"address_allocation_ids": ["eipalloc-1", "eipalloc-1"], "subnet_ids": ["subnet-a", "subnet-b"]},
            {},
            "the allocation IDs must not contain duplicates",
        ),
        (
            {"address_allocation_ids": ["eipalloc-1", "eipalloc-2"]},
            {},
            "2 allocation IDs were given for 1 subnets; AWS requires one each",
        ),
        ({}, {"Protocols": ["FTP", "SFTP"]}, "AWS does not allow Elastic IPs when the protocols include FTP"),
        ({}, {"IpAddressType": "DUALSTACK"}, "AWS does not allow Elastic IPs when the IP address type is DUALSTACK"),
    ],
)
@pytest.mark.parametrize("check_mode", [False, True])
def test_invalid_elastic_ips_fail_before_any_write(overrides, current_overrides, reason, check_mode):
    client = Mock()
    details = dict(vpc_params()["endpoint_details"], **overrides)
    module = FakeModule(
        params(endpoint_details=details, endpoint_type="VPC", pre_authentication_login_banner="hi"),
        check_mode=check_mode,
        client=client,
    )
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS), **current_overrides)
    result, _require, _waiter = run(module, [current])

    client.update_server.assert_not_called()
    client.stop_server.assert_not_called()
    assert result.values["msg"] == f"Unable to attach Elastic IPs to Transfer Family server {SERVER_ID}: {reason}"


def test_elastic_ips_use_the_requested_values_of_this_run():
    client = eip_client()
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS), Protocols=["FTP"])
    module = FakeModule(vpc_params(protocols=["SFTP"]), check_mode=True, client=client)
    result, _require, _waiter = run(module, [current])

    assert result.values["changed"] is True
    assert result.values["server"]["protocols"] == ["SFTP"]


@pytest.mark.parametrize("check_mode", [False, True])
def test_create_with_elastic_ips_fails_before_creating_a_public_server(check_mode):
    client = Mock()
    module = FakeModule(params(endpoint_details=vpc_params()["endpoint_details"]), check_mode=check_mode, client=client)
    result, _require, _waiter = run(module)

    client.create_server.assert_not_called()
    assert result.values["msg"] == (
        "Unable to attach Elastic IPs to Transfer Family server example: AWS requires the endpoint type VPC"
    )


def test_elastic_ips_require_wait_bounds_without_wait():
    client = Mock()
    result, _require, _waiter = run(FakeModule(vpc_params(wait=False, wait_timeout=0), client=client))

    client.create_server.assert_not_called()
    assert result.values["msg"] == "wait_timeout must be 1 or greater"


def test_endpoint_security_groups_are_compared_without_order():
    client = Mock()
    details = dict(VPC_DETAILS, AddressAllocationIds=["eipalloc-1"], SecurityGroupIds=["sg-1", "sg-2"])
    module = FakeModule(
        params(
            endpoint_details={
                "address_allocation_ids": None,
                "security_group_ids": ["sg-2", "sg-1"],
                "subnet_ids": None,
                "vpc_id": None,
            },
            endpoint_type="VPC",
        ),
        client=client,
    )
    result, _require, _waiter = run(module, [described(EndpointType="VPC", EndpointDetails=details)])

    client.update_server.assert_not_called()
    assert result.values["changed"] is False


def test_name_search_reads_no_vpc_endpoint_of_another_server():
    client = Mock()
    other = described(
        EndpointDetails={"VpcEndpointId": "vpce-other"},
        EndpointType="VPC",
        ServerId="s-other",
        Tags=[{"Key": "Name", "Value": "other"}],
    )
    result, _require, _waiter = run(FakeModule(params(protocols=["SFTP"]), client=client), [other, described()])

    client.describe_vpc_endpoints.assert_not_called()
    assert result.values["changed"] is False


def test_attach_retries_while_the_vpc_endpoint_settles():
    client = eip_client()
    client.update_server.side_effect = [sdk_error("ConflictException", "UpdateServer"), {}]
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS), State="OFFLINE")
    with patch.object(plugin, "sleep_until_next_poll") as sleep:
        result, _require, _waiter = run(FakeModule(vpc_params(), client=client), [current])

    assert client.update_server.call_count == 2
    assert sleep.call_count == 1
    # A server that was offline stays offline.
    client.start_server.assert_not_called()
    assert result.values["changed"] is True


@pytest.mark.parametrize(("state", "suffix"), [("OFFLINE", ""), ("ONLINE", "; the server was left stopped (OFFLINE)")])
def test_attach_retries_stop_at_the_wait_timeout_and_keep_the_aws_error(state, suffix):
    # Only a server this run stopped was changed; UpdateServer never succeeded.
    changed = state == "ONLINE"
    client = eip_client()
    error = sdk_error("ConflictException", "UpdateServer")
    client.update_server.side_effect = error
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS), State=state)
    module = FakeModule(vpc_params(), client=client)
    module.fail_json_aws = Mock(side_effect=lambda exception, **values: FakeModule.fail_json(module, **values))
    with (
        patch.object(plugin, "wait_deadline", return_value=0),
        patch.object(plugin, "sleep_until_next_poll") as sleep,
    ):
        result, _require, _waiter = run(module, [current])

    # The update is not retried after the sleep that reaches the deadline.
    assert client.update_server.call_count == 1
    sleep.assert_called_once()
    client.start_server.assert_not_called()
    assert module.fail_json_aws.call_args.args == (error,)
    assert result.values == {
        "changed": changed,
        "msg": (
            f"Timed out waiting for the VPC endpoint of Transfer Family server {SERVER_ID} "
            f"to accept Elastic IPs{suffix}"
        ),
    }


VPC_SERVER_DETAILS = {"SubnetIds": ["subnet-a"], "VpcEndpointId": "vpce-1", "VpcId": "vpc-1"}


def group_params(group_ids, **overrides):
    details = {"address_allocation_ids": None, "security_group_ids": group_ids, "subnet_ids": None, "vpc_id": None}
    return params(endpoint_details=details, **overrides)


def vpc_server(**overrides):
    return described(EndpointDetails=dict(VPC_SERVER_DETAILS), EndpointType="VPC", **overrides)


def test_vpc_server_security_groups_change_through_the_vpc_endpoint():
    client = Mock()
    with endpoint_groups("sg-1", "sg-2"):
        result, require, _waiter = run(FakeModule(group_params(["sg-3", "sg-2"]), client=client), [vpc_server()])

    # SDK model: UpdateServer sets SecurityGroupIds only when it changes the endpoint type to VPC.
    client.update_server.assert_not_called()
    client.modify_vpc_endpoint.assert_called_once_with(
        VpcEndpointId="vpce-1", AddSecurityGroupIds=["sg-3"], RemoveSecurityGroupIds=["sg-1"], aws_retry=True
    )
    assert required_methods(require)[-1] == (
        "EC2",
        {"modify_vpc_endpoint": ("AddSecurityGroupIds", "RemoveSecurityGroupIds", "VpcEndpointId")},
    )
    assert result.values["changed"] is True


def test_vpc_endpoint_sends_only_the_group_changes_it_needs():
    client = Mock()
    with endpoint_groups("sg-1"):
        run(FakeModule(group_params(["sg-1", "sg-2"]), client=client), [vpc_server()])

    client.modify_vpc_endpoint.assert_called_once_with(
        VpcEndpointId="vpce-1", AddSecurityGroupIds=["sg-2"], aws_retry=True
    )


def test_security_groups_are_sent_to_update_server_when_changing_to_vpc():
    client = Mock()
    details = {
        "address_allocation_ids": None,
        "security_group_ids": ["sg-1"],
        "subnet_ids": ["subnet-a"],
        "vpc_id": "vpc-1",
    }
    with endpoint_groups():
        run(FakeModule(params(endpoint_details=details, endpoint_type="VPC"), client=client), [described()])

    client.update_server.assert_called_once_with(
        ServerId=SERVER_ID,
        EndpointType="VPC",
        EndpointDetails={"SecurityGroupIds": ["sg-1"], "SubnetIds": ["subnet-a"], "VpcId": "vpc-1"},
        aws_retry=True,
    )
    client.modify_vpc_endpoint.assert_not_called()


def test_vpc_server_changing_to_public_does_not_modify_its_endpoint():
    client = Mock()
    with endpoint_groups("sg-1"):
        run(FakeModule(group_params(["sg-2"], endpoint_type="PUBLIC"), client=client), [vpc_server()])

    client.update_server.assert_called_once_with(ServerId=SERVER_ID, EndpointType="PUBLIC", aws_retry=True)
    client.modify_vpc_endpoint.assert_not_called()


def test_check_mode_predicts_vpc_endpoint_security_groups():
    client = Mock()
    with endpoint_groups("sg-1"):
        result, require, _waiter = run(
            FakeModule(group_params(["sg-2"]), check_mode=True, client=client), [vpc_server()]
        )

    client.modify_vpc_endpoint.assert_not_called()
    assert ("EC2", {"modify_vpc_endpoint": ("AddSecurityGroupIds", "RemoveSecurityGroupIds", "VpcEndpointId")}) in (
        required_methods(require)
    )
    assert result.values["changed"] is True
    assert result.values["server"]["endpoint_details"]["security_group_ids"] == ["sg-2"]


@pytest.mark.parametrize(("overrides", "changed"), [({}, False), ({"protocols": ["FTPS"]}, True)])
def test_vpc_endpoint_failure_names_the_endpoint_and_server(overrides, changed):
    client = Mock()
    client.modify_vpc_endpoint.side_effect = sdk_error("InvalidGroup.NotFound", "ModifyVpcEndpoint")
    with endpoint_groups("sg-1"):
        result, _require, _waiter = run(FakeModule(group_params(["sg-2"], **overrides), client=client), [vpc_server()])

    assert result.values == {
        "changed": changed,
        "msg": f"Unable to change the security groups of VPC endpoint vpce-1 of Transfer Family server {SERVER_ID}",
    }


@pytest.mark.parametrize("check_mode", [False, True])
def test_vpc_endpoint_gate_precedes_every_write(check_mode):
    client = Mock()
    module = FakeModule(
        group_params(["sg-2"], protocols=["FTPS"], tags={"a": "b"}), check_mode=check_mode, client=client
    )
    with endpoint_groups("sg-1"):
        result, _require, _waiter = run(module, [vpc_server()], require_effect=reject_writes)

    client.update_server.assert_not_called()
    client.modify_vpc_endpoint.assert_not_called()
    client.tag_resource.assert_not_called()
    assert result.values["msg"] == "Installed botocore does not support Transfer Family"


@pytest.mark.parametrize(
    ("addresses", "error", "reason"),
    [
        ([], None, "allocation IDs eipalloc-1 do not exist"),
        (
            [{"AllocationId": "eipalloc-1", "AssociationId": "eipassoc-1"}],
            None,
            "allocation IDs eipalloc-1 are already associated",
        ),
        (None, "InvalidAllocationID.NotFound", "not every allocation ID of eipalloc-1 exists"),
    ],
)
@pytest.mark.parametrize("check_mode", [False, True])
def test_unusable_elastic_ips_fail_before_any_write(addresses, error, reason, check_mode):
    client = Mock()
    if error:
        client.describe_addresses.side_effect = sdk_error(error, "DescribeAddresses")
    else:
        client.describe_addresses.return_value = {"Addresses": addresses}

    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS))
    module = FakeModule(vpc_params(protocols=["FTPS"]), check_mode=check_mode, client=client)
    result, _require, _waiter = run(module, [current])

    client.describe_addresses.assert_called_once_with(AllocationIds=["eipalloc-1"], aws_retry=True)
    client.update_server.assert_not_called()
    client.stop_server.assert_not_called()
    assert "changed" not in result.values
    assert result.values["msg"] == f"Unable to attach Elastic IPs to Transfer Family server {SERVER_ID}: {reason}"


@pytest.mark.parametrize("check_mode", [False, True])
def test_create_with_unusable_elastic_ips_creates_nothing(check_mode):
    client = eip_client({"AllocationId": "eipalloc-1", "AssociationId": "eipassoc-1"})
    result, _require, _waiter = run(FakeModule(vpc_params(), check_mode=check_mode, client=client))

    client.create_server.assert_not_called()
    assert result.values["msg"].endswith("allocation IDs eipalloc-1 are already associated")


@pytest.mark.parametrize("check_mode", [False, True])
def test_create_checks_every_operation_before_writing(check_mode):
    client = eip_client()
    client.create_server.return_value = {"ServerId": SERVER_ID}
    result, require, _waiter = run(FakeModule(vpc_params(), check_mode=check_mode, client=client))

    assert required_methods(require) == [
        ("Transfer Family", {"describe_server": ("ServerId",), "list_servers": ("NextToken",)}),
        (
            "Transfer Family",
            {
                "create_server": ("EndpointDetails", "Tags", "EndpointType"),
                "start_server": ("ServerId",),
                "stop_server": ("ServerId",),
                "update_server": ("EndpointDetails", "ServerId"),
            },
        ),
        ("EC2", {"describe_addresses": ("AllocationIds",)}),
    ]
    assert result.values["changed"] is True


@pytest.mark.parametrize("check_mode", [False, True])
def test_create_gate_precedes_the_create(check_mode):
    client = Mock()
    result, _require, _waiter = run(
        FakeModule(params(), check_mode=check_mode, client=client), require_effect=reject_writes
    )

    client.create_server.assert_not_called()
    assert result.values["msg"] == "Installed botocore does not support Transfer Family"


@pytest.mark.parametrize("check_mode", [False, True])
def test_update_checks_every_operation_before_writing(check_mode):
    client = Mock()
    module = FakeModule(
        params(
            identity_provider_details={
                "directory_id": None,
                "function": "arn:fn",
                "invocation_role": None,
                "sftp_authentication_methods": None,
                "url": None,
            },
            identity_provider_type="AWS_LAMBDA",
            protocols=["FTPS"],
            tags={"a": "b"},
        ),
        check_mode=check_mode,
        client=client,
    )
    result, require, _waiter = run(module, [described()])

    # UpdateServer IdentityProviderType needs botocore 1.40.42, so it is checked with the other parameters sent.
    assert required_methods(require)[1:] == [
        (
            "Transfer Family",
            {
                "tag_resource": ("Arn", "Tags"),
                "update_server": ("IdentityProviderDetails", "IdentityProviderType", "Protocols", "ServerId"),
            },
        )
    ]
    assert result.values["changed"] is True


@pytest.mark.parametrize("check_mode", [False, True])
def test_update_gate_precedes_the_first_write(check_mode):
    client = Mock()
    module = FakeModule(params(identity_provider_type="AWS_LAMBDA"), check_mode=check_mode, client=client)
    result, _require, _waiter = run(module, [described()], require_effect=reject_writes)

    client.update_server.assert_not_called()
    assert result.values["msg"] == "Installed botocore does not support Transfer Family"


def test_update_with_elastic_ips_checks_the_addresses_with_ec2():
    client = eip_client()
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS), State="OFFLINE")
    _result, require, _waiter = run(FakeModule(vpc_params(), client=client), [current])

    assert required_methods(require)[1:] == [
        ("Transfer Family", dict(plugin.address_methods())),
        ("EC2", {"describe_addresses": ("AllocationIds",)}),
    ]


@pytest.mark.parametrize(
    ("state", "wait", "predicted"),
    [("STARTING", True, "ONLINE"), ("STARTING", False, "STARTING"), ("OFFLINE", True, "OFFLINE")],
)
def test_check_mode_predicts_the_state_the_update_waits_for(state, wait, predicted):
    module = FakeModule(params(protocols=["FTPS"], wait=wait), check_mode=True, client=Mock())
    result, _require, _waiter = run(module, [described(State=state)])
    assert result.values["server"]["state"] == predicted


def test_server_listed_but_deleted_before_it_is_described_is_created():
    client = Mock()
    client.create_server.return_value = {"ServerId": "s-new"}
    result, _require, _waiter = run(FakeModule(params(), client=client), listed=["s-gone"])

    client.create_server.assert_called_once()
    assert result.values["changed"] is True


def test_server_listed_but_deleted_before_it_is_described_is_absent():
    client = Mock()
    result, _require, _waiter = run(FakeModule(params(state="absent"), client=client), listed=["s-gone"])

    client.delete_server.assert_not_called()
    assert result.values == {"changed": False, "state": "absent"}


def test_absent_does_not_read_the_vpc_endpoint():
    client = Mock()
    with patch.object(plugin, "add_endpoint_security_groups") as add:
        result, _require, _waiter = run(FakeModule(params(state="absent"), client=client), [vpc_server()])

    add.assert_not_called()
    client.delete_server.assert_called_once_with(ServerId=SERVER_ID, aws_retry=True)
    assert result.values["changed"] is True


def fail_waiter(module, waiter, msg, changed, **kwargs):
    """A run_waiter side effect for a wait that ends in a failure state."""
    raise ModuleFail({"changed": changed, "msg": msg})


@pytest.mark.parametrize(("state", "message"), [("STARTING", "to come online"), ("STOPPING", "to stop")])
def test_failed_wait_before_attaching_reports_unchanged(state, message):
    client = eip_client()
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS), State=state)
    result, _require, _waiter = run(FakeModule(vpc_params(), client=client), [current], waiter_effect=fail_waiter)

    client.stop_server.assert_not_called()
    client.update_server.assert_not_called()
    assert result.values == {
        "changed": False,
        "msg": f"Unable to wait for Transfer Family server {SERVER_ID} {message}",
    }


def test_failed_stop_wait_after_stopping_does_not_claim_offline():
    client = eip_client()
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS), State="ONLINE")
    result, _require, _waiter = run(FakeModule(vpc_params(), client=client), [current], waiter_effect=fail_waiter)

    client.stop_server.assert_called_once_with(ServerId=SERVER_ID, aws_retry=True)
    client.update_server.assert_not_called()
    assert result.values == {
        "changed": True,
        "msg": f"Unable to wait for Transfer Family server {SERVER_ID} to stop",
    }


def test_failed_wait_after_an_earlier_write_reports_changed():
    client = eip_client()
    current = described(EndpointType="VPC", EndpointDetails=dict(VPC_DETAILS), State="STARTING")
    module = FakeModule(vpc_params(protocols=["SFTP", "FTPS"]), client=client)
    result, _require, _waiter = run(module, [current], waiter_effect=fail_waiter)

    client.update_server.assert_called_once_with(ServerId=SERVER_ID, Protocols=["FTPS", "SFTP"], aws_retry=True)
    client.stop_server.assert_not_called()
    assert result.values["changed"] is True


@pytest.mark.parametrize("check_mode", [False, True])
def test_security_groups_of_a_vpc_endpoint_that_does_not_exist_yet_fail_before_any_write(check_mode):
    client = Mock()
    current = described(
        EndpointType="VPC", EndpointDetails={"SubnetIds": ["subnet-a"], "VpcId": "vpc-1"}, State="STARTING"
    )
    module = FakeModule(
        group_params(["sg-2"], protocols=["FTPS"], tags={"a": "b"}), check_mode=check_mode, client=client
    )
    with patch.object(plugin, "add_endpoint_security_groups", side_effect=lambda module, server, changed=False: server):
        result, _require, _waiter = run(module, [current])

    client.update_server.assert_not_called()
    client.modify_vpc_endpoint.assert_not_called()
    client.tag_resource.assert_not_called()
    assert result.values == {
        "changed": False,
        "msg": (
            f"Unable to change the security groups of Transfer Family server {SERVER_ID}: the server's VPC endpoint "
            "does not exist yet; the server is STARTING"
        ),
    }


def endpoint_groups_by_id(groups):
    """Patch the VPC endpoint read to give each VPC server the groups of its endpoint ID."""

    def add(module, server, changed=False):
        details = server.get("EndpointDetails", {}) if server else {}
        if details.get("VpcEndpointId") in groups:
            details["SecurityGroupIds"] = list(groups[details["VpcEndpointId"]])

        return server

    return patch.object(plugin, "add_endpoint_security_groups", side_effect=add)


@pytest.mark.parametrize("check_mode", [False, True])
def test_vpc_change_compares_security_groups_with_the_new_vpc_endpoint(check_mode):
    client = Mock()
    current = vpc_server()

    def move_endpoint(**kwargs):
        # The new VPC gets a new endpoint with its own security groups.
        current["EndpointDetails"] = {"SubnetIds": ["subnet-b"], "VpcEndpointId": "vpce-2", "VpcId": "vpc-2"}

    client.update_server.side_effect = move_endpoint
    details = {
        "address_allocation_ids": None,
        "security_group_ids": ["sg-2"],
        "subnet_ids": ["subnet-b"],
        "vpc_id": "vpc-2",
    }
    module = FakeModule(params(endpoint_details=details), check_mode=check_mode, client=client)
    with endpoint_groups_by_id({"vpce-1": ["sg-1"], "vpce-2": ["sg-default"]}):
        result, require, _waiter = run(module, [current])

    assert ("EC2", {"modify_vpc_endpoint": ("AddSecurityGroupIds", "RemoveSecurityGroupIds", "VpcEndpointId")}) in (
        required_methods(require)
    )
    assert result.values["changed"] is True
    if check_mode:
        client.update_server.assert_not_called()
        client.modify_vpc_endpoint.assert_not_called()
        assert result.values["server"]["endpoint_details"]["security_group_ids"] == ["sg-2"]
        return

    client.update_server.assert_called_once_with(
        ServerId=SERVER_ID, EndpointDetails={"SubnetIds": ["subnet-b"], "VpcId": "vpc-2"}, aws_retry=True
    )
    client.modify_vpc_endpoint.assert_called_once_with(
        VpcEndpointId="vpce-2", AddSecurityGroupIds=["sg-2"], RemoveSecurityGroupIds=["sg-default"], aws_retry=True
    )


def test_server_deleted_during_a_vpc_change_fails_naming_the_server():
    client = Mock()
    client.update_server.side_effect = lambda **kwargs: setattr(plugin, "describe_server", lambda *args, **kw: None)
    details = {
        "address_allocation_ids": None,
        "security_group_ids": ["sg-2"],
        "subnet_ids": ["subnet-b"],
        "vpc_id": "vpc-2",
    }
    module = FakeModule(params(endpoint_details=details), client=client)
    with endpoint_groups_by_id({"vpce-1": ["sg-1"]}):
        result, _require, _waiter = run(module, [vpc_server()])

    client.modify_vpc_endpoint.assert_not_called()
    assert result.values == {
        "changed": True,
        "msg": f"Transfer Family server {SERVER_ID} was deleted during the update",
    }


def test_vpc_change_waits_for_a_running_server_before_reading_the_new_vpc_endpoint():
    client = Mock()
    current = vpc_server(State="ONLINE")
    calls = []

    def move_endpoint(**kwargs):
        current["EndpointDetails"] = {"SubnetIds": ["subnet-b"], "VpcEndpointId": "vpce-2", "VpcId": "vpc-2"}

    client.update_server.side_effect = move_endpoint
    client.modify_vpc_endpoint.side_effect = lambda **kwargs: calls.append("modify")
    details = {
        "address_allocation_ids": None,
        "security_group_ids": ["sg-2"],
        "subnet_ids": ["subnet-b"],
        "vpc_id": "vpc-2",
    }
    module = FakeModule(params(endpoint_details=details, wait=True), client=client)
    with endpoint_groups_by_id({"vpce-1": ["sg-1"], "vpce-2": ["sg-default"]}):
        result, _require, _waiter = run(module, [current], waiter_effect=lambda *args, **kwargs: calls.append("wait"))

    assert result.values["changed"] is True
    assert calls == ["wait", "modify"]


def test_check_mode_predicts_a_server_changing_to_public_without_endpoint_details():
    client = Mock()
    module = FakeModule(params(endpoint_type="PUBLIC"), check_mode=True, client=client)
    with endpoint_groups("sg-1"):
        result, _require, _waiter = run(module, [vpc_server()])

    client.update_server.assert_not_called()
    assert result.values["server"]["endpoint_type"] == "PUBLIC"
    assert "endpoint_details" not in result.values["server"]
