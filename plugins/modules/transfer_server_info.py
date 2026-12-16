#!/usr/bin/python
# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r"""
---
module: transfer_server_info
version_added: '2.7.0'
short_description: Gather information about AWS Transfer Family servers
description:
  - Gathers information about AWS Transfer Family servers.
  - Each server is described, so the results include its tags and settings.
  - This module maps to the Transfer Family C(ListServers) and C(DescribeServer) APIs,
    the APIs behind C(aws transfer list-servers) and C(aws transfer describe-server).
  - For a server with a VPC endpoint, the endpoint's security groups are read with the EC2
    C(DescribeVpcEndpoints) API, so that server also requires the C(ec2:DescribeVpcEndpoints) permission.
author:
  - Taylor Kimball (@tkimball83)
options:
  server_id:
    description:
      - The ID of the server to describe, such as C(s-1234567890abcdef0).
      - When omitted, every server in the region is returned.
      - A server that does not exist returns an empty list.
    type: str
extends_documentation_fragment:
  - amazon.aws.common.modules
  - amazon.aws.region.modules
  - amazon.aws.boto3
attributes:
  check_mode:
    description: This module does not modify state.
    support: full
  diff_mode:
    description: Diff mode is not supported.
    support: none
"""

EXAMPLES = r"""
- name: Gather information about every Transfer Family server
  linuxhq.aws.transfer_server_info:

- name: Gather information about one Transfer Family server
  linuxhq.aws.transfer_server_info:
    server_id: s-1234567890abcdef0
"""

RETURN = r"""
servers:
  description:
    - The servers found.
    - An empty list is returned when no server matches.
  returned: always
  type: list
  elements: dict
  contains:
    arn:
      description: The server ARN.
      returned: always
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
          returned: when the server's VPC endpoint exists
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
      returned: always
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
"""

from ansible_collections.amazon.aws.plugins.module_utils.modules import AnsibleAWSModule
from ansible_collections.amazon.aws.plugins.module_utils.transformation import boto3_resource_list_to_ansible_dict

from ansible_collections.linuxhq.aws.plugins.module_utils.sdk import require_client_methods
from ansible_collections.linuxhq.aws.plugins.module_utils.transfer import (
    SERVICE,
    TRANSFER_RETRY,
    add_endpoints_security_groups,
    describe_server,
    list_servers,
)


def main():
    module = AnsibleAWSModule(
        argument_spec={"server_id": {"type": "str"}},
        supports_check_mode=True,
    )
    server_id = module.params["server_id"]

    client = module.client("transfer", retry_decorator=TRANSFER_RETRY)
    methods = {"describe_server": ("ServerId",)}
    if server_id is None:
        methods["list_servers"] = ("NextToken",)

    require_client_methods(module, client, SERVICE, methods)

    if server_id is not None:
        server_ids = [server_id]
    else:
        # ListServers returns no tags or settings, so each server is described.
        server_ids = [listed["ServerId"] for listed in list_servers(client, module)]

    # A server deleted since it was listed is skipped.
    servers = [server for server in (describe_server(client, module, found_id) for found_id in server_ids) if server]
    add_endpoints_security_groups(module, servers)
    module.exit_json(
        changed=False, servers=boto3_resource_list_to_ansible_dict(servers, transform_tags=True, force_tags=True)
    )


if __name__ == "__main__":
    main()
