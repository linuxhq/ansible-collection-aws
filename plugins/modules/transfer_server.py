#!/usr/bin/python
# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: transfer_server
version_added: '2.7.0'
short_description: Manage AWS Transfer Family servers
description:
  - Creates, updates, and deletes AWS Transfer Family servers.
  - A server is identified by O(name), its C(Name) tag, or by O(server_id).
  - Only options that are supplied are compared and updated; omitted options keep their current values.
  - This module maps to the Transfer Family C(CreateServer), C(UpdateServer), and C(DeleteServer) APIs,
    the APIs behind C(aws transfer create-server), C(aws transfer update-server), and
    C(aws transfer delete-server).
  - When O(state=present) and the managed server has a VPC endpoint, the endpoint's security groups are read with
    the EC2 C(DescribeVpcEndpoints) API, which requires the C(ec2:DescribeVpcEndpoints) permission. Other servers
    examined to find O(name), and O(state=absent), do not.
  - Changing the security groups of a server that already has a VPC endpoint uses the EC2 C(ModifyVpcEndpoint)
    API, which requires the C(ec2:ModifyVpcEndpoint) permission.
  - Attaching Elastic IPs reads them with the EC2 C(DescribeAddresses) API, which requires the
    C(ec2:DescribeAddresses) permission.
author:
  - Taylor Kimball (@tkimball83)
options:
  certificate:
    description:
      - The ARN of the AWS Certificate Manager certificate for FTPS.
      - Required by AWS when O(protocols) includes C(FTPS).
      - An empty string removes the certificate.
    type: str
  domain:
    description:
      - The storage service the server uses.
      - AWS defaults to C(S3) on creation.
      - AWS cannot change the domain of an existing server, so the module fails without changes when it differs.
    choices:
      - EFS
      - S3
    type: str
  endpoint_details:
    description:
      - The virtual private cloud (VPC) endpoint settings.
      - Applies when O(endpoint_type=VPC).
      - Only the suboptions that are supplied are compared and sent.
    type: dict
    suboptions:
      address_allocation_ids:
        description:
          - The Elastic IP allocation IDs that make the endpoint internet-facing, one for each subnet in
            O(endpoint_details.subnet_ids), in the same order.
          - AWS attaches Elastic IPs only to a stopped server and not in C(CreateServer). When the server has
            no Elastic IPs attached, the module attaches them and restores the server's running state, waiting
            for each step regardless of O(wait), so O(wait_delay) and O(wait_timeout) must be 1 or greater.
          - An C(ONLINE) or C(STARTING) server, including a server this run creates, is stopped, has the Elastic
            IPs attached, and is started again. An C(OFFLINE) or C(STOPPING) server has them attached once it is
            C(OFFLINE) and stays C(OFFLINE).
          - A server in C(START_FAILED) or C(STOP_FAILED) fails without changes.
          - If a step fails after the module stopped the server, the server is left stopped (C(OFFLINE)).
          - AWS requires one allocation ID for each subnet, no duplicates, O(endpoint_type=VPC), no C(FTP) in
            O(protocols), and an C(IPV4) IP address type; the module checks these against the server as this
            run would leave it and fails without changes when they do not hold.
          - Before any change and in check mode, the module reads the Elastic IPs with the EC2
            C(DescribeAddresses) API, which requires the C(ec2:DescribeAddresses) permission, and fails without
            changes when an allocation ID does not exist or is already associated.
          - When the server already has these Elastic IPs, it is not stopped.
          - When the server has other Elastic IPs attached, the module fails without changes.
        elements: str
        type: list
      security_group_ids:
        description:
          - The security groups attached to the endpoint.
          - Compared without regard to order.
          - AWS sets them with C(UpdateServer) only when O(endpoint_type) changes the server to C(VPC). On a server
            that already has a VPC endpoint, the module changes the endpoint's security groups with the EC2
            C(ModifyVpcEndpoint) API, which requires the C(ec2:ModifyVpcEndpoint) permission.
        elements: str
        type: list
      subnet_ids:
        description:
          - The subnets the endpoint is placed in.
        elements: str
        type: list
      vpc_id:
        description:
          - The VPC the endpoint is placed in.
        type: str
  endpoint_type:
    description:
      - The type of endpoint the server is reachable through.
      - AWS defaults to C(PUBLIC) on creation.
    choices:
      - PUBLIC
      - VPC
    type: str
  identity_provider_details:
    description:
      - The settings of the identity provider.
      - Only the suboptions that are supplied are compared.
      - When the identity provider type stays the same, the supplied suboptions are sent together with the current
        settings; when O(identity_provider_type) changes it, only the supplied suboptions are sent.
    type: dict
    suboptions:
      directory_id:
        description:
          - The AWS Directory Service directory ID, with O(identity_provider_type=AWS_DIRECTORY_SERVICE).
        type: str
      function:
        description:
          - The ARN of the AWS Lambda function, with O(identity_provider_type=AWS_LAMBDA).
        type: str
      invocation_role:
        description:
          - The ARN of the IAM role that invokes the Amazon API Gateway, with O(identity_provider_type=API_GATEWAY).
        type: str
      sftp_authentication_methods:
        description:
          - How SFTP users authenticate with a custom identity provider.
        choices:
          - PASSWORD
          - PUBLIC_KEY
          - PUBLIC_KEY_AND_PASSWORD
          - PUBLIC_KEY_OR_PASSWORD
        type: str
      url:
        description:
          - The Amazon API Gateway URL, with O(identity_provider_type=API_GATEWAY).
        type: str
  identity_provider_type:
    description:
      - How users are authenticated.
      - AWS defaults to C(SERVICE_MANAGED) on creation.
      - Changing it on an existing server requires botocore 1.40.42 or later.
    choices:
      - API_GATEWAY
      - AWS_DIRECTORY_SERVICE
      - AWS_LAMBDA
      - SERVICE_MANAGED
    type: str
  logging_role:
    description:
      - The ARN of the IAM role that writes to Amazon CloudWatch Logs.
      - An empty string removes the logging role.
    type: str
  name:
    description:
      - The C(Name) tag that identifies the server. Required when creating a server.
      - O(name) owns the C(Name) tag even when O(tags) is omitted or empty.
      - The module fails when more than one server has this name.
      - Mutually exclusive with O(server_id).
    type: str
  post_authentication_login_banner:
    description:
      - The message shown to users after they authenticate.
      - An empty string removes the banner.
    type: str
  pre_authentication_login_banner:
    description:
      - The message shown to users before they authenticate.
      - An empty string removes the banner.
    type: str
  protocols:
    description:
      - The file transfer protocols the server accepts.
      - AWS defaults to C(SFTP) on creation.
      - Compared without regard to order.
    choices:
      - AS2
      - FTP
      - FTPS
      - SFTP
    elements: str
    type: list
  security_policy_name:
    description:
      - The name of the security policy for the server.
    type: str
  server_id:
    description:
      - The ID of the server, such as C(s-1234567890abcdef0).
      - A server identified by O(server_id) must exist when O(state=present); use O(name) to create one.
      - Mutually exclusive with O(name).
    type: str
  state:
    description:
      - Whether the server should exist.
      - Deleting a server also deletes its users.
    choices:
      - absent
      - present
    default: present
    type: str
  wait:
    description:
      - Whether to wait for a created server, or an updated server that was C(ONLINE) or C(STARTING), to come
        online, and for a deleted server to be removed.
    default: true
    type: bool
  wait_delay:
    description:
      - Seconds between checks while waiting.
      - This must be 1 or greater.
    default: 15
    type: int
  wait_timeout:
    description:
      - Maximum seconds to wait during one run.
      - Attaching Elastic IPs waits within this time for the server to stop and, when it was running, to start
        again.
      - This must be 1 or greater.
    default: 1800
    type: int
notes:
  - O(tags) accepts at most 50 entries, including the C(Name) tag O(name) sets.
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
  - amazon.aws.tags
attributes:
  check_mode:
    description: Determines what changes would occur without modifying AWS resources.
    support: full
  diff_mode:
    description: Diff mode is not supported.
    support: none
"""

EXAMPLES = r"""
- name: Create a public SFTP server with service-managed users
  linuxhq.aws.transfer_server:
    name: example-sftp
    protocols:
      - SFTP
    endpoint_type: PUBLIC
    identity_provider_type: SERVICE_MANAGED
    tags:
      Team: storage

- name: Create a VPC SFTP server with an Elastic IP and a security group
  linuxhq.aws.transfer_server:
    name: example-sftp-vpc
    protocols:
      - SFTP
    endpoint_type: VPC
    endpoint_details:
      address_allocation_ids:
        - eipalloc-0123456789abcdef0
      security_group_ids:
        - sg-0123456789abcdef0
      subnet_ids:
        - subnet-0123456789abcdef0
      vpc_id: vpc-0123456789abcdef0
    identity_provider_type: SERVICE_MANAGED

- name: Change the login banner of a server
  linuxhq.aws.transfer_server:
    name: example-sftp
    pre_authentication_login_banner: Authorized use only.

- name: Delete a server and its users
  linuxhq.aws.transfer_server:
    name: example-sftp
    state: absent
"""

RETURN = r"""
server:
  description:
    - The created, updated, or deleted server.
    - In check mode, a server to be created has no RV(server.server_id) or RV(server.arn).
  returned: when the server exists, is created, or is deleted
  type: dict
  contains:
    arn:
      description: The server ARN.
      returned: when the server exists
      type: str
    as2_service_managed_egress_ip_addresses:
      description: The IPv4 addresses AWS uses for outbound AS2 messages.
      returned: when returned by AWS
      type: list
      elements: str
    certificate:
      description: The ARN of the certificate for FTPS.
      returned: when set
      type: str
    domain:
      description: The storage service the server uses.
      returned: when returned by AWS
      type: str
    endpoint_details:
      description: The VPC endpoint settings.
      returned: when the server has a VPC endpoint
      type: dict
      contains:
        address_allocation_ids:
          description: The Elastic IP allocation IDs.
          returned: when set
          type: list
          elements: str
        security_group_ids:
          description:
            - The security groups attached to the endpoint, read from the VPC endpoint because C(DescribeServer)
              does not return them.
          returned: when the server's VPC endpoint exists and O(state=present)
          type: list
          elements: str
        subnet_ids:
          description: The subnets of the endpoint.
          returned: when set
          type: list
          elements: str
        vpc_endpoint_id:
          description: The ID of the VPC endpoint.
          returned: when set
          type: str
        vpc_id:
          description: The VPC of the endpoint.
          returned: when set
          type: str
    endpoint_type:
      description: The type of endpoint.
      returned: when returned by AWS
      type: str
    host_key_fingerprint:
      description: The fingerprint of the server host key.
      returned: when returned by AWS
      type: str
    identity_provider_details:
      description: The identity provider settings.
      returned: when set
      type: dict
      contains:
        directory_id:
          description: The AWS Directory Service directory ID.
          returned: when set
          type: str
        function:
          description: The ARN of the AWS Lambda function.
          returned: when set
          type: str
        invocation_role:
          description: The ARN of the role that invokes the Amazon API Gateway.
          returned: when set
          type: str
        sftp_authentication_methods:
          description: How SFTP users authenticate.
          returned: when set
          type: str
        url:
          description: The Amazon API Gateway URL.
          returned: when set
          type: str
    identity_provider_type:
      description: How users are authenticated.
      returned: when returned by AWS
      type: str
    ip_address_type:
      description: The IP address type of the endpoint.
      returned: when returned by AWS
      type: str
    logging_role:
      description: The ARN of the CloudWatch Logs role.
      returned: when set
      type: str
    post_authentication_login_banner:
      description: The message shown after authentication.
      returned: when set
      type: str
    pre_authentication_login_banner:
      description: The message shown before authentication.
      returned: when set
      type: str
    protocol_details:
      description: Protocol settings, as AWS returns them.
      returned: when returned by AWS
      type: dict
      contains:
        as2_transports:
          description: The transports for AS2 messages.
          returned: when returned by AWS
          type: list
          elements: str
        passive_ip:
          description: The passive mode IP address for FTP and FTPS.
          returned: when returned by AWS
          type: str
        proxy_config:
          description: The proxy settings for SFTP.
          returned: when returned by AWS
          type: dict
          contains:
            sftp_mode:
              description: The SFTP proxy mode.
              returned: when returned by AWS
              type: str
        set_stat_option:
          description: How SETSTAT commands are handled.
          returned: when returned by AWS
          type: str
        sftp_ports:
          description: The SFTP ports and their communication modes.
          returned: when returned by AWS
          type: list
          elements: dict
          contains:
            communication_mode:
              description: The communication mode of the port.
              returned: when returned by AWS
              type: str
            sftp_port:
              description: The port number.
              returned: when returned by AWS
              type: int
        tls_session_resumption_mode:
          description: The TLS session resumption mode for FTPS.
          returned: when returned by AWS
          type: str
    protocols:
      description: The file transfer protocols the server accepts.
      returned: when returned by AWS
      type: list
      elements: str
    s3_storage_options:
      description: Amazon S3 storage settings, as AWS returns them.
      returned: when returned by AWS
      type: dict
      contains:
        directory_listing_optimization:
          description: Whether directory listing optimization is enabled.
          returned: when returned by AWS
          type: str
    security_policy_name:
      description: The name of the security policy.
      returned: when returned by AWS
      type: str
    server_id:
      description: The server ID.
      returned: when the server exists
      type: str
    state:
      description: The server state, such as C(ONLINE) or C(STARTING).
      returned: when returned by AWS
      type: str
    structured_log_destinations:
      description: The ARNs of CloudWatch log groups for structured logs.
      returned: when returned by AWS
      type: list
      elements: str
    tags:
      description: The server tags with key case preserved.
      returned: always
      type: dict
    user_count:
      description: The number of users of the server.
      returned: when returned by AWS
      type: int
    workflow_details:
      description: The workflows run on upload.
      returned: when set
      type: dict
      contains:
        on_partial_upload:
          description: The workflows run when an upload is interrupted.
          returned: when set
          type: list
          elements: dict
          contains:
            execution_role:
              description: The ARN of the role the workflow runs as.
              returned: always
              type: str
            workflow_id:
              description: The workflow ID.
              returned: always
              type: str
        on_upload:
          description: The workflows run when an upload completes.
          returned: when set
          type: list
          elements: dict
          contains:
            execution_role:
              description: The ARN of the role the workflow runs as.
              returned: always
              type: str
            workflow_id:
              description: The workflow ID.
              returned: always
              type: str
state:
  description:
    - The requested state.
  returned: always
  type: str
"""

try:
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:
    pass

import time

from ansible.module_utils.common.dict_transformations import snake_dict_to_camel_dict

from ansible_collections.amazon.aws.plugins.module_utils.botocore import is_boto3_error_code
from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.tagging import (
    ansible_dict_to_boto3_tag_list,
    boto3_tag_list_to_ansible_dict,
    compare_aws_tags,
)
from ansible_collections.amazon.aws.plugins.module_utils.transformation import (
    boto3_resource_to_ansible_dict,
    scrub_none_parameters,
)

from ansible_collections.linuxhq.aws.plugins.module_utils.sdk import require_client_methods
from ansible_collections.linuxhq.aws.plugins.module_utils.tags import (
    apply_tag_deltas,
    require_no_reserved_tag_keys,
    require_resulting_tag_limit,
    require_valid_tags,
)
from ansible_collections.linuxhq.aws.plugins.module_utils.transfer import (
    SERVICE,
    TRANSFER_RETRY,
    add_endpoint_security_groups,
    describe_server,
    ec2_client,
    list_servers,
    reconcile_transfer_tags,
    transfer_tag_methods,
)
from ansible_collections.linuxhq.aws.plugins.module_utils.wait import (
    custom_waiter,
    require_positive_wait_bounds,
    run_waiter,
    sleep_until_next_poll,
    wait_deadline,
)

MAX_TAGS = 50

# Options sent as they are, keyed by the DescribedServer field they set.
SCALAR_FIELDS = {
    "certificate": "Certificate",
    "endpoint_type": "EndpointType",
    "identity_provider_type": "IdentityProviderType",
    "logging_role": "LoggingRole",
    "post_authentication_login_banner": "PostAuthenticationLoginBanner",
    "pre_authentication_login_banner": "PreAuthenticationLoginBanner",
    "security_policy_name": "SecurityPolicyName",
}

# botocore has no deletion waiter; DescribeServer answers ResourceNotFoundException once the server is gone.
TRANSFER_WAITER_MODEL_DATA = {
    "server_deleted": {
        "delay": 15,
        "maxAttempts": 40,
        "operation": "DescribeServer",
        "acceptors": [
            {
                "expected": "ResourceNotFoundException",
                "matcher": "error",
                "state": "success",
            },
        ],
    },
}


def describe_name(module, server_id=None):
    server_id = server_id or module.params["server_id"]
    if server_id:
        return f"{SERVICE} server {server_id}"

    return f"{SERVICE} server {module.params['name']}"


def exit_result(module, changed, server):
    result = {"changed": changed, "state": module.params["state"]}
    if server:
        result["server"] = boto3_resource_to_ansible_dict(server, transform_tags=True, force_tags=True)

    module.exit_json(**result)


def requested_details(details):
    """Return a nested option as its SDK structure, without the suboptions that are not supplied."""
    if details is None:
        return None

    return snake_dict_to_camel_dict(scrub_none_parameters(details), capitalize_first=True)


def details_differ(current, desired):
    """Return whether any supplied SDK field differs from current; list fields are compared as sets."""
    for key, value in desired.items():
        if isinstance(value, list):
            if sorted(set(current.get(key, []))) != sorted(set(value)):
                return True
        elif current.get(key) != value:
            return True

    return False


def requested_endpoint_details(module):
    """Return the requested endpoint details without the Elastic IPs, and the Elastic IPs, or None for each."""
    details = requested_details(module.params["endpoint_details"])
    if details is None:
        return None, None

    allocation_ids = details.pop("AddressAllocationIds", None)
    return details or None, allocation_ids


def wait_for_offline(client, module, server_id, deadline, changed):
    run_waiter(
        module,
        client.get_waiter("server_offline"),
        f"Unable to wait for {describe_name(module, server_id)} to stop",
        changed=changed,
        deadline=deadline,
        ServerId=server_id,
    )


def require_attachable_addresses(module, description, allocation_ids, server):
    """Fail before any write unless AWS can attach allocation_ids to server, as this run would leave it."""
    subnet_ids = server.get("EndpointDetails", {}).get("SubnetIds", [])
    if server.get("State") in ("START_FAILED", "STOP_FAILED"):
        reason = f"the server is {server['State']}"
    elif len(set(allocation_ids)) != len(allocation_ids):
        reason = "the allocation IDs must not contain duplicates"
    elif len(allocation_ids) != len(subnet_ids):
        reason = f"{len(allocation_ids)} allocation IDs were given for {len(subnet_ids)} subnets; AWS requires one each"
    elif "FTP" in server.get("Protocols", []):
        reason = "AWS does not allow Elastic IPs when the protocols include FTP"
    elif server.get("EndpointType") != "VPC":
        reason = "AWS requires the endpoint type VPC"
    elif server.get("IpAddressType") == "DUALSTACK":
        reason = "AWS does not allow Elastic IPs when the IP address type is DUALSTACK"
    else:
        return

    module.fail_json(msg=f"Unable to attach Elastic IPs to {description}: {reason}")


def require_unassociated_addresses(ec2, module, description, allocation_ids):
    """Fail before any write unless every Elastic IP exists and is not associated."""
    try:
        addresses = ec2.describe_addresses(AllocationIds=allocation_ids, aws_retry=True)["Addresses"]
    except is_boto3_error_code("InvalidAllocationID.NotFound") as e:
        module.fail_json_aws(
            e,
            msg=f"Unable to attach Elastic IPs to {description}: not every allocation ID "
            f"of {', '.join(allocation_ids)} exists",
        )
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg=f"Unable to describe Elastic IPs {', '.join(allocation_ids)} for {description}")

    found = {address["AllocationId"] for address in addresses}
    missing = [allocation_id for allocation_id in allocation_ids if allocation_id not in found]
    if missing:
        module.fail_json(
            msg=f"Unable to attach Elastic IPs to {description}: allocation IDs {', '.join(missing)} do not exist"
        )

    associated = [address["AllocationId"] for address in addresses if address.get("AssociationId")]
    if associated:
        module.fail_json(
            msg=f"Unable to attach Elastic IPs to {description}: allocation IDs {', '.join(associated)} are already "
            "associated"
        )


def attach_addresses(client, module, server_id, state, allocation_ids, deadline, changed):
    """Attach Elastic IPs, which AWS accepts only on a stopped server, and restore the server's running state.

    An ONLINE or STARTING server is stopped and started again; an OFFLINE or STOPPING server is left OFFLINE.
    changed reports whether this run already modified the server, for failure results.
    """
    description = describe_name(module, server_id)
    restart = state in ("ONLINE", "STARTING")
    left_stopped = "; the server was left stopped (OFFLINE)" if restart else ""
    if state == "STARTING":
        wait_for_online(client, module, server_id, deadline, changed=changed)

    if restart:
        try:
            client.stop_server(ServerId=server_id, aws_retry=True)
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(e, changed=changed, msg=f"Unable to stop {description} to attach Elastic IPs")

        changed = True

    if state != "OFFLINE":
        wait_for_offline(client, module, server_id, deadline, changed)

    # Live: an offline server can still reject UpdateServer with ConflictException "VPC Endpoint state is not yet
    # available" while its VPC endpoint settles, so the update is retried within the run's wait budget.
    while True:
        try:
            client.update_server(
                ServerId=server_id, EndpointDetails={"AddressAllocationIds": allocation_ids}, aws_retry=True
            )
            break
        except is_boto3_error_code("ConflictException") as e:
            # The budget is checked after sleeping, so no retry starts once wait_timeout has passed.
            sleep_until_next_poll(module, deadline)
            if int(deadline - time.monotonic()) < 1:
                module.fail_json_aws(
                    e,
                    changed=changed,
                    msg=f"Timed out waiting for the VPC endpoint of {description} to accept Elastic IPs{left_stopped}",
                )
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(e, changed=changed, msg=f"Unable to attach Elastic IPs to {description}{left_stopped}")

    if not restart:
        return

    try:
        client.start_server(ServerId=server_id, aws_retry=True)
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(
            e, changed=True, msg=f"Unable to start {description} after attaching Elastic IPs{left_stopped}"
        )

    wait_for_online(client, module, server_id, deadline, changed=True)


def address_methods():
    return {
        "start_server": ("ServerId",),
        "stop_server": ("ServerId",),
        "update_server": ("EndpointDetails", "ServerId"),
    }


def endpoint_group_changes(module, description, server, security_group_ids, changed=False):
    """Return the ModifyVpcEndpoint request that gives the server's VPC endpoint security_group_ids, or {}.

    Fails when the groups differ but the endpoint does not exist yet, such as on a server that is still starting;
    changed reports whether this run already modified the server, for the failure result.
    """
    endpoint = server.get("EndpointDetails", {})
    current_group_ids = endpoint.get("SecurityGroupIds", [])
    request = scrub_none_parameters(
        {
            "AddSecurityGroupIds": sorted(set(security_group_ids) - set(current_group_ids)) or None,
            "RemoveSecurityGroupIds": sorted(set(current_group_ids) - set(security_group_ids)) or None,
        }
    )
    if not request:
        return request

    if not endpoint.get("VpcEndpointId"):
        module.fail_json(
            changed=changed,
            msg=(
                f"Unable to change the security groups of {description}: the server's VPC endpoint does not exist "
                f"yet; the server is {server.get('State')}"
            ),
        )

    request["VpcEndpointId"] = endpoint["VpcEndpointId"]
    return request


def get_server(client, module):
    if module.params["server_id"]:
        return describe_server(client, module, module.params["server_id"])

    # ListServers returns no tags, so each server is described to read its Name tag.
    name = module.params["name"]
    matches = []
    for listed in list_servers(client, module):
        server = describe_server(client, module, listed["ServerId"])
        if server and boto3_tag_list_to_ansible_dict(server.get("Tags", [])).get("Name") == name:
            matches.append(server)

    if len(matches) > 1:
        server_ids = ", ".join(sorted(server["ServerId"] for server in matches))
        module.fail_json(msg=f"Multiple {SERVICE} servers are named {name}: {server_ids}")

    return matches[0] if matches else None


def desired_tags(module):
    """Return the tags to converge to, with the Name tag O(name) owns, and whether absent tags are purged."""
    tags = module.params["tags"]
    name = module.params["name"]
    if name is None:
        return tags, module.params["purge_tags"]

    if tags is None:
        return {"Name": name}, False

    return dict(tags, Name=name), module.params["purge_tags"]


def wait_for_online(client, module, server_id, deadline, changed):
    run_waiter(
        module,
        client.get_waiter("server_online"),
        f"Unable to wait for {describe_name(module, server_id)} to come online",
        changed=changed,
        deadline=deadline,
        ServerId=server_id,
    )


def create_server(client, module, deadline):
    if module.params["server_id"]:
        module.fail_json(msg=f"{describe_name(module)} does not exist; supply name to create a server")

    params = module.params
    tags, _purge_tags = desired_tags(module)
    require_no_reserved_tag_keys(module, tags)
    # The limit counts the Name tag that name adds, as CreateServer does.
    require_valid_tags(module, tags, MAX_TAGS)
    endpoint_details, allocation_ids = requested_endpoint_details(module)
    request = scrub_none_parameters(
        {
            "Domain": params["domain"],
            # Live: CreateServer rejects AddressAllocationIds, so they are attached after the server is created.
            "EndpointDetails": endpoint_details,
            "IdentityProviderDetails": requested_details(params["identity_provider_details"]),
            "Protocols": sorted(set(params["protocols"])) if params["protocols"] is not None else None,
            "Tags": ansible_dict_to_boto3_tag_list(tags),
            **{key: params[option] for option, key in SCALAR_FIELDS.items()},
        }
    )

    if allocation_ids:
        # Defaults AWS applies when the request omits them.
        server = dict({"EndpointType": "PUBLIC", "IpAddressType": "IPV4", "Protocols": ["SFTP"]}, **request)
        require_attachable_addresses(module, describe_name(module), allocation_ids, server)

    # Every operation is checked before the first write and in check mode, so both fail on an older botocore.
    methods = {"create_server": tuple(request)}
    if allocation_ids:
        methods.update(address_methods())

    require_client_methods(module, client, SERVICE, methods)
    if allocation_ids:
        ec2 = ec2_client(module)
        require_client_methods(module, ec2, "EC2", {"describe_addresses": ("AllocationIds",)})
        require_unassociated_addresses(ec2, module, describe_name(module), allocation_ids)

    if module.check_mode:
        # Predict only what the request determines; AWS assigns the ID, ARN, and defaults.
        predicted = dict(request, State="ONLINE" if params["wait"] or allocation_ids else "STARTING")
        if allocation_ids:
            predicted["EndpointDetails"] = dict(endpoint_details or {}, AddressAllocationIds=allocation_ids)

        exit_result(module, True, predicted)

    try:
        server_id = client.create_server(**request, aws_retry=True)["ServerId"]
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg=f"Unable to create {describe_name(module)}")

    if allocation_ids:
        attach_addresses(client, module, server_id, "STARTING", allocation_ids, deadline, changed=True)
    elif params["wait"]:
        wait_for_online(client, module, server_id, deadline, changed=True)

    exit_result(
        module,
        True,
        add_endpoint_security_groups(module, describe_server(client, module, server_id, changed=True), changed=True),
    )


def update_server(client, module, current, deadline):
    params = module.params
    server_id = current["ServerId"]

    domain = params["domain"]
    if domain is not None and current.get("Domain") != domain:
        module.fail_json(
            msg=(
                f"Unable to change the domain of {describe_name(module, server_id)} from {current.get('Domain')} to "
                f"{domain}; AWS does not allow the domain to change, so delete the server and create it again"
            )
        )

    changes = {}
    for option, key in SCALAR_FIELDS.items():
        # An empty string removes an optional setting, which DescribeServer then omits.
        if params[option] is not None and current.get(key, "") != params[option]:
            changes[key] = params[option]

    protocols = params["protocols"]
    if protocols is not None and sorted(set(current.get("Protocols", []))) != sorted(set(protocols)):
        changes["Protocols"] = sorted(set(protocols))

    current_endpoint = current.get("EndpointDetails", {})
    endpoint_details, allocation_ids = requested_endpoint_details(module)
    security_group_ids = None
    if endpoint_details and current.get("EndpointType") == "VPC":
        # SDK model: UpdateServer sets SecurityGroupIds only when it changes the endpoint type to VPC; afterwards
        # they belong to the VPC endpoint, which EC2 ModifyVpcEndpoint changes.
        security_group_ids = endpoint_details.pop("SecurityGroupIds", None)

    if endpoint_details and details_differ(current_endpoint, endpoint_details):
        changes["EndpointDetails"] = endpoint_details

    description = describe_name(module, server_id)
    # A server that changes from VPC to PUBLIC loses its VPC endpoint, so its security groups are not changed. A
    # server that changes VPC gets a new endpoint, whose groups are compared after UpdateServer.
    modify_endpoint = {}
    new_vpc_id = changes.get("EndpointDetails", {}).get("VpcId")
    replace_endpoint = False
    if security_group_ids is not None and "EndpointType" not in changes:
        if new_vpc_id is not None and new_vpc_id != current_endpoint.get("VpcId"):
            replace_endpoint = True
        else:
            modify_endpoint = endpoint_group_changes(module, description, current, security_group_ids)

    # Elastic IPs are attached only when the server has none, because that stops and starts it.
    attach = False
    current_allocation_ids = current_endpoint.get("AddressAllocationIds", [])
    if allocation_ids is not None and sorted(current_allocation_ids) != sorted(allocation_ids):
        if current_allocation_ids:
            module.fail_json(
                msg=(
                    f"Unable to change the Elastic IPs of {describe_name(module, server_id)} from "
                    f"{', '.join(sorted(current_allocation_ids))} to {', '.join(sorted(allocation_ids)) or 'none'}; "
                    "AWS changes them only on a stopped server, so the module does not stop a server that already "
                    "has Elastic IPs"
                )
            )

        attach = True

    identity_provider_details = requested_details(params["identity_provider_details"])
    current_identity_provider_details = current.get("IdentityProviderDetails", {})
    if "IdentityProviderType" in changes:
        # Settings of the previous identity provider do not apply to the new one, so only those supplied are sent.
        if identity_provider_details:
            changes["IdentityProviderDetails"] = identity_provider_details
    elif identity_provider_details and details_differ(current_identity_provider_details, identity_provider_details):
        # The current settings are sent too, so suboptions that are not supplied keep their values.
        changes["IdentityProviderDetails"] = dict(current_identity_provider_details, **identity_provider_details)

    tags, purge_tags = desired_tags(module)
    tags_to_set, tag_keys_to_unset = ({}, [])
    if tags is not None:
        current_tags = boto3_tag_list_to_ansible_dict(current.get("Tags", []))
        tags_to_set, tag_keys_to_unset = compare_aws_tags(current_tags, tags, purge_tags=purge_tags)
        # Live: Transfer Family rejects keys with the reserved aws: prefix.
        require_no_reserved_tag_keys(module, tags_to_set)
        require_resulting_tag_limit(
            module, current_tags, tags_to_set, tag_keys_to_unset, MAX_TAGS, describe_name(module, server_id)
        )

    # The server as the update would leave it, before any Elastic IPs are attached.
    predicted = dict(current, **changes)
    if "EndpointDetails" in changes or attach or modify_endpoint:
        predicted["EndpointDetails"] = dict(current_endpoint, **changes.get("EndpointDetails", {}))

    if modify_endpoint or replace_endpoint:
        predicted["EndpointDetails"]["SecurityGroupIds"] = security_group_ids

    # Live: a PUBLIC server has no EndpointDetails, so a server changing to PUBLIC is predicted without them.
    if changes.get("EndpointType") == "PUBLIC":
        predicted.pop("EndpointDetails", None)

    if attach:
        require_attachable_addresses(module, description, allocation_ids, predicted)

    tags_changed = bool(tags_to_set or tag_keys_to_unset)
    changed = bool(changes) or tags_changed or attach or bool(modify_endpoint)

    # Every operation is checked before the first write and in check mode, so both fail on an older botocore.
    methods = transfer_tag_methods(tags_to_set, tag_keys_to_unset)
    if attach:
        methods.update(address_methods())

    if changes:
        methods["update_server"] = tuple(sorted(set(methods.get("update_server", ())) | {"ServerId", *changes}))

    require_client_methods(module, client, SERVICE, methods)

    ec2_methods = {}
    if attach:
        ec2_methods["describe_addresses"] = ("AllocationIds",)

    if modify_endpoint:
        ec2_methods["modify_vpc_endpoint"] = tuple(sorted(modify_endpoint))
    elif replace_endpoint:
        # The groups the new endpoint needs are known only after UpdateServer, so every parameter is checked.
        ec2_methods["modify_vpc_endpoint"] = ("AddSecurityGroupIds", "RemoveSecurityGroupIds", "VpcEndpointId")

    if ec2_methods:
        ec2 = ec2_client(module)
        require_client_methods(module, ec2, "EC2", ec2_methods)

    if attach:
        require_unassociated_addresses(ec2, module, description, allocation_ids)

    if module.check_mode:
        if attach:
            predicted["EndpointDetails"]["AddressAllocationIds"] = allocation_ids
            # Attaching restores the running state: a running server is started again, a stopped one stays OFFLINE.
            predicted["State"] = "ONLINE" if current.get("State") in ("ONLINE", "STARTING") else "OFFLINE"
        elif changes and params["wait"] and current.get("State") == "STARTING":
            # The real run waits for the server it updated to come online.
            predicted["State"] = "ONLINE"

        exit_result(module, changed, apply_tag_deltas(predicted, tags_to_set, tag_keys_to_unset))

    if not changed:
        exit_result(module, False, current)

    if changes:
        try:
            client.update_server(ServerId=server_id, **changes, aws_retry=True)
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(e, msg=f"Unable to update {description}")

    if replace_endpoint:
        # The new VPC endpoint can take time to settle, so a running server is waited for before it is read.
        if params["wait"] and current.get("State") in ("ONLINE", "STARTING"):
            wait_for_online(client, module, server_id, deadline, changed=True)

        updated = describe_server(client, module, server_id, changed=True)
        if updated is None:
            module.fail_json(changed=True, msg=f"{description} was deleted during the update")

        updated = add_endpoint_security_groups(module, updated, changed=True)
        modify_endpoint = endpoint_group_changes(module, description, updated, security_group_ids, changed=True)

    if modify_endpoint:
        try:
            ec2.modify_vpc_endpoint(**modify_endpoint, aws_retry=True)
        except (BotoCoreError, ClientError) as e:
            module.fail_json_aws(
                e,
                changed=bool(changes),
                msg=f"Unable to change the security groups of VPC endpoint {modify_endpoint['VpcEndpointId']} of "
                f"{description}",
            )

    if tags_changed:
        reconcile_transfer_tags(
            module,
            client,
            current["Arn"],
            tags_to_set,
            tag_keys_to_unset,
            description,
            changed=bool(changes or modify_endpoint),
        )

    if attach:
        written = bool(changes or modify_endpoint or tags_changed)
        attach_addresses(client, module, server_id, current.get("State"), allocation_ids, deadline, written)
    # UpdateServer does not start a stopped server, so only a server that was running is waited for, once.
    elif changes and params["wait"] and not replace_endpoint and current.get("State") in ("ONLINE", "STARTING"):
        wait_for_online(client, module, server_id, deadline, changed=True)

    # Re-read the server, because AWS can normalize what was sent.
    exit_result(
        module,
        True,
        add_endpoint_security_groups(module, describe_server(client, module, server_id, changed=True), changed=True),
    )


def ensure_absent(client, module, current, deadline):
    if current is None:
        exit_result(module, False, None)

    server_id = current["ServerId"]
    if module.check_mode:
        exit_result(module, True, current)

    require_client_methods(module, client, SERVICE, {"delete_server": ("ServerId",)})
    try:
        client.delete_server(ServerId=server_id, aws_retry=True)
    except is_boto3_error_code("ResourceNotFoundException"):
        # Deleted elsewhere since it was described.
        exit_result(module, False, None)
    except (BotoCoreError, ClientError) as e:
        module.fail_json_aws(e, msg=f"Unable to delete {describe_name(module, server_id)}")

    if module.params["wait"]:
        run_waiter(
            module,
            custom_waiter(client, TRANSFER_WAITER_MODEL_DATA, "server_deleted"),
            f"Unable to wait for {describe_name(module, server_id)} to be deleted",
            changed=True,
            deadline=deadline,
            ServerId=server_id,
        )

    exit_result(module, True, current)


def main():
    argument_spec = {
        "certificate": {"type": "str"},
        "domain": {"choices": ["EFS", "S3"], "type": "str"},
        "endpoint_details": {
            "options": {
                "address_allocation_ids": {"elements": "str", "type": "list"},
                "security_group_ids": {"elements": "str", "type": "list"},
                "subnet_ids": {"elements": "str", "type": "list"},
                "vpc_id": {"type": "str"},
            },
            "type": "dict",
        },
        "endpoint_type": {"choices": ["PUBLIC", "VPC"], "type": "str"},
        "identity_provider_details": {
            "options": {
                "directory_id": {"type": "str"},
                "function": {"type": "str"},
                "invocation_role": {"type": "str"},
                "sftp_authentication_methods": {
                    "choices": ["PASSWORD", "PUBLIC_KEY", "PUBLIC_KEY_AND_PASSWORD", "PUBLIC_KEY_OR_PASSWORD"],
                    "type": "str",
                },
                "url": {"type": "str"},
            },
            "type": "dict",
        },
        "identity_provider_type": {
            "choices": ["API_GATEWAY", "AWS_DIRECTORY_SERVICE", "AWS_LAMBDA", "SERVICE_MANAGED"],
            "type": "str",
        },
        "logging_role": {"type": "str"},
        "name": {"type": "str"},
        "post_authentication_login_banner": {"type": "str"},
        "pre_authentication_login_banner": {"type": "str"},
        "protocols": {"choices": ["AS2", "FTP", "FTPS", "SFTP"], "elements": "str", "type": "list"},
        "purge_tags": {"default": True, "type": "bool"},
        "security_policy_name": {"type": "str"},
        "server_id": {"type": "str"},
        "state": {"choices": ["absent", "present"], "default": "present", "type": "str"},
        "tags": {"aliases": ["resource_tags"], "type": "dict"},
        "wait": {"default": True, "type": "bool"},
        "wait_delay": {"default": 15, "type": "int"},
        "wait_timeout": {"default": 1800, "type": "int"},
    }

    module = AnsibleAWSModule(
        argument_spec=argument_spec,
        mutually_exclusive=[["name", "server_id"]],
        required_one_of=[["name", "server_id"]],
        supports_check_mode=True,
    )

    # required_one_of counts only supplied keys, so an explicit null passes it.
    if module.params["name"] is None and module.params["server_id"] is None:
        module.fail_json(msg="one of the following is required: name, server_id")

    # Attaching Elastic IPs waits regardless of wait.
    endpoint_details = module.params["endpoint_details"] or {}
    require_positive_wait_bounds(module, always=endpoint_details.get("address_allocation_ids") is not None)
    if module.params["state"] == "present":
        # create_server checks the limit with the Name tag; an update checks the tags it would leave.
        require_valid_tags(module, module.params["tags"])
        tags = module.params["tags"] or {}
        if module.params["name"] is not None and tags.get("Name", module.params["name"]) != module.params["name"]:
            module.fail_json(msg="tags.Name must match name, which owns the Name tag")

    deadline = wait_deadline(module)
    client = module.client("transfer", retry_decorator=TRANSFER_RETRY)
    methods = {"describe_server": ("ServerId",)}
    if module.params["name"] is not None:
        methods["list_servers"] = ("NextToken",)

    require_client_methods(module, client, SERVICE, methods)
    current = get_server(client, module)

    # Deleting needs no security groups, so state=absent does not read the VPC endpoint.
    if module.params["state"] == "absent":
        ensure_absent(client, module, current, deadline)

    if current is None:
        create_server(client, module, deadline)

    update_server(client, module, add_endpoint_security_groups(module, current), deadline)


if __name__ == "__main__":
    main()
