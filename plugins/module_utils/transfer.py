# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

try:
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:
    pass

from ansible_collections.amazon.aws.plugins.module_utils.botocore import (
    is_boto3_error_code,
    paginated_query_with_retries,
)
from ansible_collections.amazon.aws.plugins.module_utils.retries import AWSRetry
from ansible_collections.amazon.aws.plugins.module_utils.tagging import ansible_dict_to_boto3_tag_list
from ansible_collections.amazon.aws.plugins.module_utils.transformation import boto3_resource_to_ansible_dict

SERVICE = "Transfer Family"

# Transfer Family reports throttling as ThrottlingException and outages as ServiceUnavailableException; AWSRetry
# retries neither by default.
TRANSFER_RETRY = AWSRetry.jittered_backoff(
    catch_extra_error_codes=["ServiceUnavailableException", "ThrottlingException"]
)


def list_servers(client, module):
    """Return every ListedServer; the paginator does not use the client's retry decorator, so it is passed here."""
    try:
        return paginated_query_with_retries(client, "list_servers", retry_decorator=TRANSFER_RETRY)["Servers"]
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg=f"Unable to list {SERVICE} servers")


def list_users(client, module, server_id):
    """Return every ListedUser of a server, or None when the server does not exist."""
    try:
        return paginated_query_with_retries(client, "list_users", retry_decorator=TRANSFER_RETRY, ServerId=server_id)[
            "Users"
        ]
    except is_boto3_error_code("ResourceNotFoundException"):
        return None
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg=f"Unable to list users of {SERVICE} server {server_id}")


def describe_server(client, module, server_id, changed=False):
    """Return a DescribedServer, or None when it does not exist; changed is reported on failure."""
    try:
        return client.describe_server(ServerId=server_id, aws_retry=True)["Server"]
    except is_boto3_error_code("ResourceNotFoundException"):
        return None
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, changed=changed, msg=f"Unable to describe {SERVICE} server {server_id}")


def add_endpoint_security_groups(module, server, changed=False):
    """Add EndpointDetails.SecurityGroupIds to a DescribedServer with a VPC endpoint, and return the server."""
    if server is not None:
        add_endpoints_security_groups(module, [server], changed)

    return server


def add_endpoints_security_groups(module, servers, changed=False):
    """Add EndpointDetails.SecurityGroupIds to each DescribedServer with a VPC endpoint, and return the servers.

    Live: DescribeServer omits them, because they belong to the server's VPC endpoint, which EC2 describes. Only
    servers that are returned or compared are passed, so EC2 access is needed only for those. The endpoints are
    read in one filtered query, so an endpoint deleted mid-run leaves its server without SecurityGroupIds instead
    of failing.
    """
    endpoint_ids = sorted(
        {
            server["EndpointDetails"]["VpcEndpointId"]
            for server in servers
            if server.get("EndpointDetails", {}).get("VpcEndpointId")
        }
    )
    if not endpoint_ids:
        return servers

    groups = describe_endpoint_security_groups(module, endpoint_ids, changed)
    for server in servers:
        endpoint_id = server.get("EndpointDetails", {}).get("VpcEndpointId")
        if endpoint_id in groups:
            server["EndpointDetails"]["SecurityGroupIds"] = groups[endpoint_id]

    return servers


def ec2_client(module):
    """Return an EC2 client that retries throttling."""
    return module.client("ec2", retry_decorator=AWSRetry.jittered_backoff())


def describe_endpoint_security_groups(module, endpoint_ids, changed=False):
    """Return the security group IDs of each VPC endpoint that exists, by endpoint ID, in EC2's order."""
    ec2 = ec2_client(module)
    try:
        endpoints = paginated_query_with_retries(
            ec2,
            "describe_vpc_endpoints",
            retry_decorator=AWSRetry.jittered_backoff(),
            Filters=[{"Name": "vpc-endpoint-id", "Values": endpoint_ids}],
        )["VpcEndpoints"]
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(
            e,
            changed=changed,
            msg=f"Unable to describe VPC endpoints {', '.join(endpoint_ids)} of {SERVICE} servers",
        )

    return {
        endpoint["VpcEndpointId"]: [group["GroupId"] for group in endpoint.get("Groups", [])] for endpoint in endpoints
    }


def user_result(user, server_id):
    """Return a DescribedUser in the shape both user modules document; DescribeUser returns ServerId alongside it."""
    user = dict(user, ServerId=server_id)
    user.setdefault("SshPublicKeys", [])
    return boto3_resource_to_ansible_dict(user, transform_tags=True, force_tags=True)


def describe_user(client, module, server_id, user_name, changed=False):
    """Return a DescribedUser, or None when it or its server does not exist; changed is reported on failure."""
    try:
        return client.describe_user(ServerId=server_id, UserName=user_name, aws_retry=True)["User"]
    except is_boto3_error_code("ResourceNotFoundException"):
        return None
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(
            e, changed=changed, msg=f"Unable to describe {SERVICE} user {user_name} on server {server_id}"
        )


def transfer_tag_methods(tags_to_set, tag_keys_to_unset):
    """Return the tag methods reconcile_transfer_tags calls, in the form require_client_methods accepts."""
    methods = {}
    if tag_keys_to_unset:
        methods["untag_resource"] = ("Arn", "TagKeys")

    if tags_to_set:
        methods["tag_resource"] = ("Arn", "Tags")

    return methods


def reconcile_transfer_tags(module, client, arn, tags_to_set, tag_keys_to_unset, description, changed=False):
    """Reconcile tags; changed reports whether the resource was already modified, for failure results."""
    if tag_keys_to_unset:
        try:
            client.untag_resource(Arn=arn, TagKeys=tag_keys_to_unset, aws_retry=True)
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(e, changed=changed, msg=f"Unable to remove tags from {description}")

        changed = True

    if tags_to_set:
        try:
            client.tag_resource(Arn=arn, Tags=ansible_dict_to_boto3_tag_list(tags_to_set), aws_retry=True)
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(e, changed=changed, msg=f"Unable to tag {description}")
