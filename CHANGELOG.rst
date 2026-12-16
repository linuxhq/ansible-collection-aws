=========================
linuxhq.aws Release Notes
=========================

.. contents:: Topics

v2.7.0
======

Release Summary
---------------

Minor release that adds AWS Transfer Family server and user modules and roles.

Minor Changes
-------------

- transfer_server - add a module and role to create, update, tag, and delete AWS Transfer Family servers, attaching Elastic IPs to a server that has none.
- transfer_server_info - add a module and role to gather information about AWS Transfer Family servers.
- transfer_user - add a module to create, update, tag, and delete AWS Transfer Family users and their SSH public keys, and a role that also manages each user's IAM role, limited to the user's folder in a bucket.
- transfer_user_info - add a module and role to gather information about AWS Transfer Family users.

New Modules
-----------

- transfer_server - Manage AWS Transfer Family servers
- transfer_server_info - Gather information about AWS Transfer Family servers
- transfer_user - Manage AWS Transfer Family users
- transfer_user_info - Gather information about AWS Transfer Family users

v2.6.2
======

Release Summary
---------------

Patch release that fits the ec2_vpc_net Molecule scenarios within the default VPC quota and extends ec2_vpc_vpn Molecule wait timeouts.

v2.6.1
======

Release Summary
---------------

Bugfix release that retries throttled AWS User Notifications Contacts calls.

Bugfixes
--------

- notifications_contacts - retry AWS User Notifications Contacts calls that fail with ThrottlingException.
- notifications_contacts_info - retry AWS User Notifications Contacts calls that fail with ThrottlingException.

v2.6.0
======

Release Summary
---------------

Add SMS sender ID and SES Easy DKIM modules and roles, and fix many module and role bugs. This release contains breaking changes; review the Breaking Changes / Porting Guide and Removed Features sections before upgrading.

Major Changes
-------------

- ses_identity_dkim - new module that enables Easy DKIM for an SES domain identity and returns its DKIM tokens.

Minor Changes
-------------

- Add the ``linuxhq.aws.aws`` action group for every module, extending ``amazon.aws.aws``, so ``module_defaults`` set through ``group/linuxhq.aws.aws`` apply to modules from both collections.
- Update amazon.aws to 11.5.0 and community.aws to 11.2.0.
- account_name - an O(name) that is not 1 to 50 printable ASCII characters except angle brackets is now rejected by AWS Account Management instead of by the module, so check mode no longer reports it as an error.
- account_name - check ``GetAccountInformation`` and ``PutAccountName`` support for ``AccountId`` only with O(account_id), which is the only time the module sends it.
- account_name and aws_account_info - return every field of the AWS Account C(GetAccountInformation) response instead of a fixed list of fields.
- account_name, account_region, and aws_account_info - an O(account_id) that is not 12 digits is now rejected by AWS Account Management instead of by the module.
- account_region - add the ``account_id`` option to manage region opt-in status for a member account in the same organization.
- account_region - document that ``account_id`` requires botocore 1.29.70 or later.
- account_region - document that ``region_opt_status`` is the status after the module runs, or the predicted status in check mode.
- account_region - name the service as ``Account`` in SDK compatibility failures, like the other account modules.
- account_region role - pass ``account_id`` from each region entry.
- acm_certificate role - pass ``validate_certs=true`` to the ``amazon.aws.route53`` validation record tasks and the ``community.aws.acm_certificate`` absent task, like the role's other AWS tasks, so TLS certificate validation cannot be turned off for them through ``module_defaults`` or the environment.
- acm_certificate_request - a blank O(domain_name) or O(subject_alternative_names) entry, an O(idempotency_token) that is not 1 to 32 ASCII word characters, and more than 99 additional O(subject_alternative_names) are now rejected by ACM instead of by the module, so check mode no longer reports them as errors.
- acm_certificate_request - check ``ListCertificates`` support without requiring ``MaxItems``, which the module never sends.
- acm_certificate_request - list certificates once, in every status, when O(idempotency_token) is set, instead of listing the reusable ones and then every status again.
- acm_certificate_request - rule out imported, private, service-managed, and mismatched certificates from the certificate list before describing them, reducing API calls in accounts with many certificates.
- aws_account_info - check ``GetAccountInformation`` support for ``AccountId`` only with O(account_id), which is the only time the module sends it.
- ec2_flow_log - O(tags) are validated once, with O(name) as their C(Name) tag, so a C(Name) value in O(tags) that O(name) replaces is no longer validated.
- ec2_flow_log - add the ``RegionalNatGateway`` resource type; ``traffic_type`` defaults to ``ALL`` for it, as for the VPC, subnet, and network interface resource types.
- ec2_flow_log - check ``DescribeFlowLogs`` support without requiring ``MaxResults``, which the module never sends.
- ec2_flow_log - with ``state=present``, an empty string for ``deliver_cross_account_role`` or ``deliver_logs_permission_arn`` now means no role. It matches only flow logs without that role, and a replacement does not keep the role of the flow log it replaces. The empty value is not sent to EC2. An omitted role is still kept on replacement, and a whitespace-only value still fails. Before, an empty value failed, so a kept role could not be dropped when a replacement moved to a destination that does not use it.
- ec2_flow_log role - pass each item's ``name`` as the module's ``name`` option instead of a ``Name`` tag, so removing or changing one item no longer affects differently named flow logs on the same resources.
- ec2_flow_log_info - check ``DescribeFlowLogs`` support without requiring ``MaxResults``, which the module never sends.
- ec2_instance_metadata - add the ``http_tokens_enforced`` option to require IMDSv2 when instances launch (requires botocore 1.42.56 or later).
- ec2_instance_metadata - an O(http_put_response_hop_limit) outside C(1) to C(64) and other than C(-1) is now rejected by EC2 instead of by the module, so check mode no longer reports it as an error.
- ec2_instance_metadata role - add ``ec2_instance_metadata_http_tokens_enforced``, which leaves the account setting unchanged by default.
- ec2_instance_type_info - add the ``include_unsupported_in_region`` option to also return instance types that are not supported in the current region (requires botocore 1.43.6 or later).
- ec2_instance_type_info - check ``DescribeInstanceTypes`` support without requiring ``MaxResults``, which the module never sends.
- ec2_instance_type_info - document the returned ``fpga_info``, ``inference_accelerator_info``, ``media_accelerator_info``, ``neuron_info``, ``nitro_tpm_info``, ``phc_support``, and ``reboot_migration_support`` fields.
- ec2_instance_type_info - more than 200 values across O(filters) and O(instance_types) are now rejected by EC2 instead of by the module.
- ec2_instance_type_info role - add ``ec2_instance_type_info_include_unsupported_in_region``.
- ec2_placement_group_info - document the returned placement group fields.
- ec2_pricing_info - a missing region is now reported by the AWS client connection instead of by the module.
- ec2_pricing_info - an O(max_results) outside C(1) to C(100) and more than 50 O(filters) entries are now rejected by AWS Pricing instead of by the module.
- ec2_pricing_info - name ``service_code`` in the failure message when AWS Price List products cannot be read.
- ec2_pricing_info role - add ``ec2_pricing_info_region``, which defaults to ``us-east-1``, and skip the query when ``ec2_pricing_info_filters`` is empty.
- ec2_serial_console - document the ``serial_console_access.managed_by`` return value.
- ec2_serial_console_info - document the ``serial_console_access.managed_by`` return value.
- ec2_transit_gateway_route_table - check ``CreateTags`` and ``DeleteTags`` support in the module before the tag writes instead of in the shared tag helper.
- ec2_transit_gateway_route_table - check ``DescribeTransitGatewayRouteTables`` and ``DescribeTransitGatewayAttachments`` support without requiring ``MaxResults``, which the module never sends to them.
- ec2_transit_gateway_route_table - document that ``routes[].destination_cidr_block`` must be a canonical network address without host bits set and unique across ``routes``.
- ec2_transit_gateway_route_table - document that route management requires botocore 1.42.37 or later and the nested return values.
- ec2_transit_gateway_route_table - document that routes with ``state=absent`` do not count as listed for ``purge_routes``.
- ec2_transit_gateway_route_table - remove route type and deleted state checks that the route search already guarantees.
- ec2_transit_gateway_route_table, ec2_vpc_prefix_list, ec2_vpc_vpn - share the EC2 tag botocore support check in the collection tag helpers.
- ec2_transit_gateway_route_table_info - check ``DescribeTransitGatewayRouteTables`` support without requiring ``MaxResults``, which the module never sends to it.
- ec2_transit_gateway_route_table_info - document that route searches require botocore 1.42.37 or later and the nested return values.
- ec2_vpc_prefix_list - a blank O(name) with O(state=present) is now rejected by EC2 instead of by the module before any AWS call, so check mode no longer reports it as an error.
- ec2_vpc_prefix_list - add the ``max_entries`` option to leave headroom so entry changes do not resize the prefix list.
- ec2_vpc_prefix_list - an empty O(entries) list is now sent to EC2, which creates a prefix list without entries or removes every entry of an existing one, instead of being rejected by the module; an O(max_entries) below C(1), and creating a prefix list without entries or O(max_entries), still fail before any change, including in check mode.
- ec2_vpc_prefix_list - check ``CreateTags`` and ``DeleteTags`` support before changing entries or size, so an older botocore fails without modifying the prefix list.
- ec2_vpc_prefix_list - check ``DescribeManagedPrefixLists`` and ``GetManagedPrefixListEntries`` support without requiring ``MaxResults``, which the module never sends.
- ec2_vpc_prefix_list - document that ``entries[].cidr`` must be a canonical network address without host bits set that matches ``address_family``, and that ``entries[].description`` must contain at most 255 characters.
- ec2_vpc_prefix_list - document the returned prefix list fields.
- ec2_vpc_prefix_list - manage more than 100 entries by applying creation and entry changes in batches of 100, removing unrequested entries before adding new ones so the list never needs more than ``max_entries`` entries.
- ec2_vpc_prefix_list - stop reading the entries of a prefix list that failed to create, since the module fails on it.
- ec2_vpc_prefix_list role - pass ``max_entries`` from each prefix list entry.
- ec2_vpc_prefix_list_info - check ``DescribeManagedPrefixLists`` and ``GetManagedPrefixListEntries`` support without requiring ``MaxResults``, which the module never sends.
- ec2_vpc_prefix_list_info - document that AWS-managed prefix lists do not return ``max_entries`` or ``version``.
- ec2_vpc_prefix_list_info - document the returned prefix list fields.
- ec2_vpc_prefix_list_info - pass ``target_version`` to EC2 as given instead of rejecting values below 1 locally; EC2 reports invalid versions for customer-managed prefix lists.
- ec2_vpc_vpn - O(local_ipv6_network_cidr) or O(remote_ipv6_network_cidr) on an IPv4 connection, and a missing or blank O(customer_gateway_id) at creation, are now rejected by EC2 instead of by the module, so check mode no longer reports them as errors.
- ec2_vpc_vpn - add the ``enable_acceleration``, ``outside_ip_address_type``, ``transport_transit_gateway_attachment_id``, and ``vpn_concentrator_id`` options for creating a connection.
- ec2_vpc_vpn - add the ``phase1_lifetime_seconds``, ``phase2_lifetime_seconds``, ``rekey_margin_time_seconds``, ``rekey_fuzz_percentage``, ``replay_window_size``, ``dpd_timeout_seconds``, ``dpd_timeout_action``, ``startup_action``, ``enable_tunnel_lifecycle_control``, and ``log_options`` tunnel options.
- ec2_vpc_vpn - add the ``pre_shared_key_storage`` option to store tunnel pre-shared keys in AWS Secrets Manager.
- ec2_vpc_vpn - add the ``skip_tunnel_replacement`` option to change tunnel endpoint lifecycle control without replacing the tunnel endpoint.
- ec2_vpc_vpn - add the ``tunnel_bandwidth`` option to set the tunnel bandwidth tier on creation and change it on an existing connection attached to a transit gateway or Cloud WAN.
- ec2_vpc_vpn - check that the installed botocore supports each EC2 operation and parameter before calling it.
- ec2_vpc_vpn - creating a connection without O(vpn_gateway_id), O(transit_gateway_id), or O(vpn_concentrator_id) is now left to EC2, which creates a connection attached to no gateway; creating a connection without O(customer_gateway_id) fails before any call, including in check mode.
- ec2_vpc_vpn - creating an IPv6 connection attached to no gateway is now sent to EC2, which accepts it, instead of failing with "IPv6 VPN connections require a transit gateway". Creating one with O(vpn_gateway_id), which EC2 rejects, still fails before any change, including in check mode, now with "IPv6 VPN connections cannot use a virtual private gateway".
- ec2_vpc_vpn - document that the module does not change the customer gateway, virtual private gateway, or transit gateway ID of an existing connection.
- ec2_vpc_vpn - document the returned phase 1 and phase 2 additional key exchange rounds.
- ec2_vpc_vpn - remove the unreachable check-mode prediction for a pending VPN connection without tunnel outside IP addresses; EC2 returns both tunnels with their outside IP addresses from creation on.
- ec2_vpc_vpn - return the VPN connection as EC2 provides it, unmodified, including ``customer_gateway_configuration`` and each tunnel's ``pre_shared_key`` when EC2 returns them. Ansible still masks a key supplied in ``tunnel_options[].pre_shared_key`` wherever it appears in the results; callers should protect other keys and the configuration with task-level ``no_log``.
- ec2_vpc_vpn - validate tags, including the Name tag, before any AWS call.
- ec2_vpc_vpn - with ``state=absent``, a connection on a transit gateway or VPN concentrator is now waited on until EC2 releases its transit gateway attachment. AWS releases it some minutes after the connection is deleted, and refuses to delete the transit gateway until then.
- ec2_vpc_vpn - with ``state=absent``, report no change for a whitespace-only ``name``, which matches no connection, instead of failing. An empty ``name`` still fails for both states.
- ecs_ecr_info - check ``DescribeRepositories`` support without requiring ``maxResults``, which the module never sends.
- ecs_ecr_info - document the fields returned for each repository.
- ecs_ecr_info - more than 100 unique O(repository_names) are now rejected by ECR instead of by the module.
- eks_cluster - a missing O(role_arn) or O(resources_vpc_config.subnet_ids), or fewer than two distinct subnets, when creating a cluster are now rejected by botocore or EKS instead of by the module, so check mode no longer reports them as errors.
- eks_cluster - add O(encryption_config) to an existing cluster that has no encryption configuration with AssociateEncryptionConfig, instead of failing. The module still fails before any change when the requested configuration differs from an existing one. Adding encryption to an existing cluster requires botocore C(1.20.17) or later.
- eks_cluster - add ``deletion_protection`` (requires botocore 1.40.3 or later).
- eks_cluster - add ``remote_network_config`` for EKS hybrid nodes (requires botocore 1.35.72 or later, and 1.37.24 or later to update an existing cluster).
- eks_cluster - an empty O(role_arn) is no longer rejected by the module; EKS rejects it when creating a cluster, and on an existing cluster the module reports that O(role_arn) cannot be modified.
- eks_cluster - build the cluster waiter configuration with the amazon.aws ``custom_waiter_config`` helper, which shortens the poll delay when little of O(wait_timeout) remains, and keep every poll within the remaining timeout.
- eks_cluster - check ``ListUpdates``, ``ListNodegroups``, and ``ListFargateProfiles`` support without requiring ``maxResults``, which the module never sends.
- eks_cluster - check the cluster's update history once before deleting it, polling only in-progress updates under a single ``wait_timeout`` instead of waiting on every historical update with its own timeout.
- eks_cluster - describe the cluster VPC only when remote node or pod networks remain, so removing every remote network no longer needs ``ec2:DescribeVpcs``.
- eks_cluster - document the botocore requirement for ``compute_config`` and ``storage_config`` and the returned cluster fields.
- eks_cluster role - add ``kms_key_info`` as a dependency, so ``encryption_config`` key ARNs can come from ``_kms_key_info_dict``.
- eks_cluster role - pass ``deletion_protection`` and ``remote_network_config`` through to the module.
- eks_cluster_info - check ``ListClusters`` support without requiring ``maxResults``, which the module never sends.
- eks_cluster_info - document the returned cluster fields.
- global_accelerator - an O(name) longer than 64 characters, an O(idempotency_token) longer than 255 characters, and more than 2, duplicate, or invalid O(ip_addresses) are now rejected by Global Accelerator when creating an accelerator instead of by the module, so check mode no longer reports them as errors.
- global_accelerator - check ``ListAccelerators``, ``ListListeners``, and ``ListEndpointGroups`` support without requiring ``MaxResults``, which the module never sends.
- global_accelerator - converge when ``ip_addresses`` repeats an address that an existing accelerator already has, instead of failing as if the addresses had changed.
- global_accelerator - document ``accelerator.status`` as always returned.
- global_accelerator - document the returned accelerator, listener, and endpoint group fields.
- global_accelerator - with ``purge_listeners=true``, listener entries whose ports changed now update existing listeners of their protocol whose ports they overlap, pairing as many entries as possible this way and taking the pairs that share the most ports first, then the lowest listener ARN, then the entry with the lowest ports; the other entries keep the previous pairing by listener ARN.
- global_accelerator_info - an empty O(arn) is now treated as omitted and lists every accelerator instead of failing.
- global_accelerator_info - check ``ListAccelerators``, ``ListListeners``, and ``ListEndpointGroups`` support without requiring ``MaxResults``, which the module never sends.
- global_accelerator_info - document ``accelerators[].status`` as always returned.
- global_accelerator_info - document the returned accelerator, listener, and endpoint group fields.
- glue_connection_info - check ``GetConnections`` support without requiring ``MaxResults``, which the module never sends.
- glue_connection_info - document the returned connection fields.
- glue_connection_info - return the connection properties AWS Glue provides unmodified, including ``KAFKA_SASL_SCRAM_PASSWORD``, which Glue returns even when ``hide_password=true``. ``hide_password`` is still passed to Glue as its ``HidePassword`` request flag. Callers should protect the output with task-level ``no_log``.
- iam_account_alias - an O(name) that IAM does not accept as an account alias, including a 12-digit number, is now rejected by IAM instead of by the module, so check mode no longer reports it as an error.
- iam_account_alias - check ``ListAccountAliases`` support without requiring ``MaxItems``, which the module never sends.
- iam_account_alias - document that ``state=present`` replaces an existing account alias.
- iam_account_alias - list account aliases through the shared paginated query helper used by ``iam_account_alias_info``.
- iam_account_alias_info - check ``ListAccountAliases`` support without requiring ``MaxItems``, which the module never sends.
- iam_oidc_provider - O(thumbprint_list) entries now only need to be 40 characters long; IAM accepts thumbprints that are not hexadecimal.
- iam_oidc_provider - ``client_id_list`` and ``thumbprint_list`` are optional, as in the IAM API; omitting them uses the AWS behavior on creation and leaves an existing provider unchanged.
- iam_oidc_provider - an O(url) longer than 255 characters is now rejected by IAM instead of by the module, so check mode no longer reports it as an error.
- iam_oidc_provider - an empty ``client_id_list`` removes all client IDs.
- iam_oidc_provider - document the returned ``create_date``.
- iam_oidc_provider role - ``client_id_list`` and ``thumbprint_list`` are optional for list items.
- iam_oidc_provider_info - document the returned ``create_date``.
- iam_policy_info - add ``role_name`` and return ``role_policies`` for IAM role inline policies.
- iam_policy_info - an O(path_prefix) that IAM does not accept is now rejected by IAM instead of by the module.
- iam_policy_info - check the IAM entity and inline policy listing support without requiring ``MaxItems``, which the module never sends.
- iam_policy_info - warn that ``path_prefix`` is ignored when ``group_name``, ``role_name``, or ``user_name`` is given.
- iam_policy_info role - add ``iam_policy_info_role_name`` and publish ``_iam_policy_info_role_list`` and ``_iam_policy_info_role_dict``.
- notifications_contacts - an O(email_address) or O(name) that User Notifications Contacts does not accept is now rejected by AWS instead of by the module, so check mode no longer reports it as an error.
- notifications_contacts - check ``ListEmailContacts`` support without requiring ``maxResults``, which the module never sends.
- notifications_contacts - validate ``email_address`` with the ``CreateEmailContact`` pattern instead of a stricter local check, so AWS validates the address itself.
- notifications_contacts_info - check ``ListEmailContacts`` support without requiring ``maxResults``, which the module never sends.
- notifications_hub - an O(region) that is not an AWS region name is now rejected by AWS User Notifications instead of by the module, so check mode no longer reports it as an error, and O(state=absent) reports no change.
- notifications_hub - check ``ListNotificationHubs`` support without requiring ``maxResults``, which the module never sends.
- notifications_hub_info - check ``ListNotificationHubs`` support without requiring ``maxResults``, which the module never sends.
- pinpoint_sms_voice_phone_number - ``state=absent`` without ``phone_number_id`` now releases the phone number whose ``Name`` tag equals ``name``, and fails without changes when several phone numbers have that tag.
- pinpoint_sms_voice_phone_number - a real run with ``state=absent`` no longer lists the pool before disassociating the phone number; the last phone number in a pool still fails with the same message, from the AWS conflict.
- pinpoint_sms_voice_phone_number - an empty O(number_capabilities) list is now left to botocore, which rejects the phone number search in both modes before any change, instead of being rejected by the module.
- pinpoint_sms_voice_phone_number - check ``DescribePhoneNumbers`` support without requiring ``MaxResults``, which the module never sends.
- pinpoint_sms_voice_phone_number - document the returned phone number fields.
- pinpoint_sms_voice_phone_number - name the O(phone_number_id) in the failure when that phone number is not found or does not match the requested attributes.
- pinpoint_sms_voice_phone_number - name the service in the failure message when tagging a phone number fails.
- pinpoint_sms_voice_phone_number role - an item with ``state=absent`` now needs only ``name``. The fields used to request a number are passed only when set, and the module requires them when ``state=present``.
- pinpoint_sms_voice_phone_number, pinpoint_sms_voice_phone_number_info, pinpoint_sms_voice_phone_pool, pinpoint_sms_voice_phone_pool_info - validate listed tags with the shared tag list helper.
- pinpoint_sms_voice_phone_number, pinpoint_sms_voice_phone_pool - document when the modules wait regardless of ``wait`` and that ``wait_delay`` and ``wait_timeout`` are always validated.
- pinpoint_sms_voice_phone_number_info - check ``DescribePhoneNumbers`` support for ``MaxResults`` only with O(max_results), which is the only time the module sends it.
- pinpoint_sms_voice_phone_number_info - document the returned phone number fields.
- pinpoint_sms_voice_phone_number_info, pinpoint_sms_voice_phone_pool_info, and pinpoint_sms_voice_sender_id_info - an O(max_results) outside C(1) to C(100) and more than 20 O(filters) are now rejected by AWS instead of by the module.
- pinpoint_sms_voice_phone_pool - ``state=absent`` without ``pool_id`` now deletes the pool whose ``Name`` tag equals ``name``, and fails without changes when several pools have that tag.
- pinpoint_sms_voice_phone_pool - an O(iso_country_code) other than two uppercase letters is now rejected by AWS when creating a pool instead of by the module, so check mode no longer reports it as an error.
- pinpoint_sms_voice_phone_pool - check ``CreatePool`` support only without O(pool_id), ``UpdatePool`` support only with O(deletion_protection_enabled) when present, and the delete writes only when a real run deletes a pool.
- pinpoint_sms_voice_phone_pool - check ``DescribePools`` and ``ListPoolOriginationIdentities`` support without requiring ``MaxResults``, which the module never sends.
- pinpoint_sms_voice_phone_pool - document the returned pool fields.
- pinpoint_sms_voice_phone_pool - require ``origination_identity`` with ``state=present`` only when ``pool_id`` is not provided, because ``origination_identity`` and ``iso_country_code`` are used only to find or create a pool.
- pinpoint_sms_voice_phone_pool role - an item with ``state=absent`` now needs only ``name``. ``message_type`` and ``origination_identity`` are passed only when set, and the module requires them when ``state=present``.
- pinpoint_sms_voice_phone_pool_associate - O(iso_country_code) is checked for two uppercase letters only with O(state=present). With O(state=absent), another value matches no association, so the run reports no change.
- pinpoint_sms_voice_phone_pool_associate - check ``DescribePools`` support only when it is about to describe the pool of a last origination identity.
- pinpoint_sms_voice_phone_pool_associate - check ``ListPoolOriginationIdentities`` support without requiring ``MaxResults``, which the module never sends.
- pinpoint_sms_voice_phone_pool_associate - document the returned association fields.
- pinpoint_sms_voice_phone_pool_info - check ``DescribePools`` support for ``MaxResults`` only with O(max_results), and ``ListPoolOriginationIdentities`` support without requiring ``MaxResults``, which the module never sends to it.
- pinpoint_sms_voice_phone_pool_info - document the returned pool fields.
- pinpoint_sms_voice_sender_id - add a module and role to request, update, tag, and release AWS End User Messaging SMS sender IDs.
- pinpoint_sms_voice_sender_id - check ``DescribeSenderIds`` support without requiring ``MaxResults``, which the module never sends.
- pinpoint_sms_voice_sender_id_info - add a module and role to gather information about AWS End User Messaging SMS sender IDs.
- pinpoint_sms_voice_sender_id_info - an empty or null O(sender_ids[].sender_id) or O(sender_ids[].iso_country_code) is now rejected by AWS instead of by the module.
- pinpoint_sms_voice_sender_id_info - check ``DescribeSenderIds`` support for ``MaxResults`` only with O(max_results), which is the only time the module sends it.
- rds_subnet_group_info - check ``DescribeDBSubnetGroups`` support without requiring ``MaxRecords``, which the module never sends.
- rds_subnet_group_info - document the returned subnet group fields.
- rds_subnet_group_info - return each subnet group's ``tags`` from ``ListTagsForResource``.
- route53_delegation_set - an empty O(name) or one longer than 128 characters with O(state=present) is now rejected by Route 53 instead of by the module, so check mode no longer reports it as an error.
- route53_delegation_set - check ``ListReusableDelegationSets`` support without requiring ``MaxItems``, which the module never sends.
- route53_delegation_set - document that Route53 permanently reserves a delegation set name and the returned fields.
- route53_delegation_set_info - check ``ListReusableDelegationSets`` support without requiring ``MaxItems``, which the module never sends.
- route53_delegation_set_info - document the returned delegation set fields.
- route53_delegation_set_info - stop checking that AWS returned the requested reusable delegation set.
- route53_resolver - accept ``INBOUND_DELEGATION`` for ``direction``, which requires botocore 1.38.43 or later.
- route53_resolver - an invalid O(name), O(protocols) with more than 2 entries, and blank or overlong O(security_group_ids) entries are now rejected by Route 53 Resolver instead of by the module, so check mode no longer reports them as errors, and O(state=absent) with such a name reports no change instead of failing.
- route53_resolver - avoid rereading an endpoint and its tags when IP addresses or tags do not change.
- route53_resolver - check the listing support without requiring ``MaxResults``, which the module never sends, and check ``CreateResolverEndpoint`` and ``UpdateResolverEndpoint`` support for ``Protocols`` and ``ResolverEndpointType`` only with O(protocols) and O(resolver_endpoint_type), which is the only time the module sends them.
- route53_resolver - document the returned endpoint fields.
- route53_resolver - reword the post-update configuration mismatch failure, which an unapplied update or another writer can cause, and drop its reference to a removed delete-and-recreate path.
- route53_resolver - stop checking that AWS returned the requested resolver endpoint ID and name.
- route53_resolver role - raise ``route53_resolver_async`` to ``3600`` and ``route53_resolver_retries`` to ``720`` so jobs that replace several IP addresses are not stopped early.
- route53_resolver_info - check SDK support for IP address and tag lookups only when endpoints are found.
- route53_resolver_info - check the listing support without requiring ``MaxResults``, which the module never sends.
- route53_resolver_info - document the returned endpoint fields.
- route53_resolver_rule - a O(target_ips) entry that sets O(target_ips[].ip) and O(target_ips[].ipv6) explicitly to null no longer fails when O(state=absent), which does not use the targets.
- route53_resolver_rule - an invalid O(name), a blank or overlong O(domain_name), an overlong O(resolver_endpoint_id), and an O(target_ips[].port), O(target_ips[].server_name_indication), O(target_ips[].ip), or O(target_ips[].ipv6) that Route 53 Resolver does not accept are now rejected by Route 53 Resolver instead of by the module, so check mode no longer reports them as errors, and O(state=absent) with such a name reports no change instead of failing.
- route53_resolver_rule - check ``ListResolverRules`` and ``ListTagsForResource`` support without requiring ``MaxResults``, which the module never sends.
- route53_resolver_rule - document ``resolver_rule.name`` as always returned.
- route53_resolver_rule - document the returned rule fields.
- route53_resolver_rule - name the rule in the post-update configuration mismatch failure, reword it, and drop its reference to a removed delete-and-recreate path.
- route53_resolver_rule - stop checking that AWS returned the requested resolver rule ID and name.
- route53_resolver_rule - use the rule returned by ``ListResolverRules`` instead of calling ``GetResolverRule``, and reuse the tags read at the start after an update.
- route53_resolver_rule role - add ``route53_resolver_rule_timeout`` and per-item ``wait_timeout``, and raise ``route53_resolver_rule_async`` to ``1200`` and ``route53_resolver_rule_retries`` to ``400``.
- route53_resolver_rule_associate - ``name`` is optional, as in the ``AssociateResolverRule`` API; omitting it keeps the name of an existing association.
- route53_resolver_rule_associate - a blank O(resolver_rule_id) or O(vpc_id) with O(state=present) is now rejected by Route 53 Resolver instead of by the module, so check mode no longer reports it as an error.
- route53_resolver_rule_associate - check ``ListResolverRuleAssociations`` support without requiring ``MaxResults``, which the module never sends.
- route53_resolver_rule_associate - document the returned association fields, and that ``wait_delay`` and ``wait_timeout`` also apply while an association is replaced.
- route53_resolver_rule_associate - stop checking that AWS returned the requested rule association ID, rule, and VPC.
- route53_resolver_rule_associate role - add ``route53_resolver_rule_associate_timeout`` and per-item ``wait_timeout``.
- route53_resolver_rule_info - check SDK support for association and tag lookups only when rules are found.
- route53_resolver_rule_info - check the listing support without requiring ``MaxResults``, which the module never sends.
- route53_resolver_rule_info - document the returned rule and association fields.
- route53_zone_associate - O(vpc_id) is checked for an empty value only with O(state=present). With O(state=absent), an empty value matches no association, so the run reports no change, also for a hosted zone owned by another account.
- route53_zone_associate - add ``wait``, ``wait_delay``, and ``wait_timeout`` to wait for the change to propagate to all Route53 DNS servers.
- route53_zone_associate - an invalid O(vpc_region) is now rejected by Route 53 instead of by the module; with O(state=absent) it matches no association and reports no change.
- route53_zone_associate - check ``ListHostedZonesByVPC`` support without requiring ``MaxItems``, which the module never sends.
- route53_zone_associate - with ``state=absent``, report no change for a whitespace-only ``hosted_zone_id``, which Route 53 reports as a missing hosted zone, instead of failing.
- s3_bucket_info role - pass ``validate_certs=true`` to the ``amazon.aws.s3_bucket_info`` task, so TLS certificate validation cannot be turned off for it through ``module_defaults`` or the environment.
- service_quota - add ``context_id`` to request resource-level quota increases.
- service_quota - an O(value) outside C(0) to C(10000000000) is now rejected by Service Quotas instead of by the module, so check mode no longer reports it as an error; a non-finite O(value) still fails before any AWS call.
- service_quota - check ``ListRequestedServiceQuotaChangeHistoryByQuota`` support without requiring ``MaxResults``, which the module never sends.
- service_quota - document the returned quota and request fields.
- service_quota - failure messages for a missing quota value name the O(context_id) when it is set.
- service_quota - warn when an open or pending request asks for less than ``value``.
- service_quota role - pass ``context_id`` when a quota sets it.
- service_quota, service_quota_info - failure messages for a mismatched quota context name the O(context_id).
- service_quota_info - document the returned quota fields.
- ses_credential lookup - document that the returned SMTP password must be protected with ``no_log``.
- ses_identity role - pass ``validate_certs=true`` to the ``amazon.aws.route53`` DMARC, DKIM, and SPF record tasks, like the role's other AWS tasks, so TLS certificate validation cannot be turned off for them through ``module_defaults`` or the environment.
- ses_identity_dkim - an empty O(identity) or an email address identity is now rejected by botocore or SES instead of by the module, so check mode no longer reports it as an error.
- ses_identity_dkim - check the DKIM write methods only when a real run writes, before the first write.
- ses_identity_dkim - warn when the identity's DKIM verification status is ``FAILED``, including in check mode, so unpublished or incorrect DKIM CNAME records are not reported as OK silently.
- ses_identity_info - an empty O(name) is now treated as omitted and lists every identity instead of failing, as other info modules do.
- ses_identity_info - check ``ListIdentities`` support only for the parameters the module sends, so botocore support for ``MaxItems`` is no longer required, and ``IdentityType`` is required only with O(identity_type).
- ses_identity_info - return each domain identity's SES v1 ``verification_token`` alongside its DKIM tokens, so both verification methods are covered, and document the DKIM and verification fields.
- ses_identity_tokens_info - add a tombstone for the removed module, so a task that still uses it fails with a message naming its replacements, ``linuxhq.aws.ses_identity_info`` and ``linuxhq.aws.ses_identity_dkim``.
- ses_sandbox - accept the API spellings ``EN``, ``JA``, ``MARKETING``, and ``TRANSACTIONAL`` that the module returns for O(contact_language) and O(mail_type).
- ses_sandbox - blank ``website_url`` and ``use_case_description`` values now fail with ``must not be empty`` instead of ``must be a non-empty string``, the wording the other blank-value checks use.
- ses_sandbox - check ``PutAccountDetails`` support only for the details the module sends, so ``AdditionalContactEmailAddresses`` and ``UseCaseDescription`` are no longer required when they are not sent.
- ses_sandbox - more than 4 O(additional_contact_email_addresses), a blank address, and a blank O(website_url) are now rejected by botocore or SES instead of by the module, so check mode no longer reports them as errors; a blank O(use_case_description) is treated as unset.
- ses_sandbox role - stop registering the unused ``_ses_sandbox_request`` result.
- ses_sandbox, ses_sandbox_info - document the returned ``account.delivery_attributes.shared_pool_delivery_mode``.
- sns_sms_attributes - an O(delivery_status_success_sampling_rate) outside C(0) to C(100) is now rejected by SNS instead of by the module, so check mode no longer reports it as an error.
- sns_sms_attributes - send only the attributes that differ from the current values.
- sqs_queue_info - an empty O(name) is now treated as omitted and lists every queue instead of failing, as other info modules do; O(queue_owner_aws_account_id) is then ignored.
- sqs_queue_info - check ``ListQueues`` support for ``NextToken``, which later pages send.
- sqs_queue_info - return each queue's ``tags`` from ``ListQueueTags``, keeping the tag keys' case.
- ssm_association - add ``association_name`` to manage one of several associations of the same document; without it, any association of the document matches, including one created by another tool.
- ssm_association - an O(association_name) that is not 3 to 128 letters, numbers, underscores, hyphens, or periods, a blank O(name), a blank or longer than 256 character O(schedule_expression), more than 5 O(targets), and a blank or too long O(targets[].key) or an empty or too long O(targets[].values) are now rejected by Systems Manager instead of by the module, so check mode no longer reports them as errors.
- ssm_association - check ``ListAssociations`` support without requiring ``MaxResults`` and ``NextToken``, as ssm_association_info does.
- ssm_association - check ``ScheduleExpression`` and ``Targets`` support only when O(schedule_expression) or O(targets) is supplied.
- ssm_association - document the returned association fields.
- ssm_association - reuse the tags read before an update instead of listing them again after ``UpdateAssociation``.
- ssm_association role - pass ``association_name`` when an item sets it.
- ssm_association, ssm_association_info, ssm_document, ssm_document_info - read SSM tags through a shared ``list_ssm_tags`` helper in ``module_utils/ssm.py``.
- ssm_association, ssm_association_info, ssm_document, ssm_document_info, ssm_instance_info - share the SSM resource type constants and filter list construction in ``module_utils/ssm.py``.
- ssm_association_info - a O(filters) key with more than one value now sends one filter entry per value, and Systems Manager rejects the repeated key instead of the module; empty and null values are still rejected by the module.
- ssm_association_info role - key ``_ssm_association_info_dict`` by association name when one is set, falling back to the document name, so associations of the same document no longer overwrite each other.
- ssm_document - a blank O(document_type), and a whitespace-only O(tags) key when creating a document, are now rejected by Systems Manager instead of by the module, so check mode no longer reports them as errors.
- ssm_document - a failed delete of a document that associations use reports the AWS error with the generic delete message.
- ssm_document - add ``force`` to delete document types that require it, such as ``ApplicationConfigurationSchema``.
- ssm_document - add ``wait``, ``wait_delay``, and ``wait_timeout``.
- ssm_document - changing O(document_type) on an existing document fails naming the current and requested types.
- ssm_document - do not read the document again after only promoting a version to the default version; the version that was read before the promotion is returned.
- ssm_document - read the document tags and default version from ``DescribeDocument`` instead of separate ``ListTagsForResource`` and ``GetDocument`` calls.
- ssm_document - reuse the tags read before an update or promotion instead of listing them again.
- ssm_document_info - an empty O(name) is now treated as omitted and lists every document instead of failing, as other info modules do.
- ssm_document_info - read document tags directly from the ``DescribeDocument`` response.
- ssm_document_info - read document tags from the ``ListDocuments`` or ``DescribeDocument`` response instead of calling ``ListTagsForResource`` for each document, so the module no longer needs ``ssm:ListTagsForResource``.
- ssm_document_info role - pass ``ssm_document_info_filters`` only when ``ssm_document_info_name`` is not set.
- ssm_instance_info - add the ``connection_status`` option to return each instance's Session Manager connection status from ``GetConnectionStatus``.
- ssm_instance_info - document that an empty ``instance_ids`` list adds no filter, so an ``InstanceIds`` key in ``filters`` then applies.
- ssm_instance_info - more than 100 or blank O(instance_ids) are now rejected by Systems Manager instead of by the module.
- ssm_instance_info - use the shared ``association_overview`` helper in ``module_utils/ssm.py``.
- ssm_instance_info role - add the ``ssm_instance_info_connection_status`` variable to pass ``connection_status`` to the module.
- ssm_proxy - depend on the ``ec2_instance_info`` role so its instance facts are available to the proxy.
- ssm_proxy role - pass ``validate_certs=true`` to the ``amazon.aws.ec2_instance_info`` task, like the role's other AWS task, so TLS certificate validation cannot be turned off for it through ``module_defaults`` or the environment.
- ssm_send_command - a blank O(document_name), O(max_concurrency), or O(max_errors), a O(timeout_seconds) outside C(30) to C(2592000), more than 50 O(instance_ids) or blank entries, more than 5 O(targets), an invalid O(targets[].key) or O(targets[].values), and O(parameters) values that are not lists of strings are now rejected by botocore or Systems Manager instead of by the module, so check mode no longer reports them as errors.
- ssm_send_command - list command invocations only once the command is visible.
- wafv2_ip_set_info - an empty O(id) or O(name) is now treated as omitted instead of failing.
- wafv2_ip_set_info - get the IP set directly when both ``id`` and ``name`` are specified instead of listing every IP set in the scope.
- wafv2_ip_set_info - return each IP set's ``tags`` from ``ListTagsForResource``, keeping the tag keys' case.
- wafv2_ip_set_info and wafv2_web_acl_info - O(scope=cloudfront) outside the C(us-east-1) region is now rejected by AWS WAFv2 instead of by the module.
- wafv2_ip_set_info, wafv2_web_acl_info - share option validation and summary lookup in ``module_utils/wafv2.py``.
- wafv2_web_acl role - pass ``validate_certs=true`` to the ``amazon.aws.cloudwatchlogs_log_group`` tasks and the ``community.aws.wafv2_web_acl`` absent task, like the role's other AWS tasks, so TLS certificate validation cannot be turned off for them through ``module_defaults`` or the environment.
- wafv2_web_acl_info - an empty O(id) or O(name) is now treated as omitted instead of failing.
- wafv2_web_acl_info - document the returned analytics and connected account monetization settings.
- wafv2_web_acl_info - get the web ACL directly when both ``id`` and ``name`` are specified instead of listing every web ACL in the scope.
- wafv2_web_acl_info - return each web ACL's ``tags`` from ``ListTagsForResource``, keeping the tag keys' case.
- wafv2_web_acl_logging - a web ACL ARN from another region is now rejected by AWS WAFv2 on the first read instead of by the module.
- wafv2_web_acl_logging - an empty O(resource_arn) now fails as an ARN that is not a WAFv2 web ACL ARN, and a O(log_destination_configs) with other than one entry or with an empty entry is now rejected by AWS WAFv2 instead of by the module, so check mode no longer reports it as an error.
- wafv2_web_acl_logging - retry ``WAFOptimisticLockException`` errors when putting or deleting the logging configuration.

Breaking Changes / Porting Guide
--------------------------------

- ec2_flow_log - the new ``name`` option is required. It is managed as the ``Name`` tag and identifies one flow log on each of ``resource_ids``. Only flow logs with that ``Name`` tag are matched or deleted, and flow logs with another ``Name`` tag or none are never changed or deleted. A flow log with that name and other settings is replaced; the replacement is created first, and the old flow log is deleted only after the replacement exists, is active, and is not reporting failed delivery. The replacement gets the replaced flow log's tags, changed by ``tags`` and ``purge_tags`` as for a kept flow log. The replaced flow log IDs are returned in ``deleted_flow_log_ids``, and each returned flow log includes its ``name``. The value of ``name`` overrides a ``Name`` key in ``tags``. Tasks that omitted ``name`` must now set it, and should tag an existing flow log with that name first, because EC2 rejects a new flow log with the same settings and destination as another flow log on the resource.
- ec2_flow_log - when ``traffic_type`` is omitted, a flow log with any traffic type now matches, and a replacement keeps the traffic type of the flow log it replaces, as omitted ``log_format`` and ``max_aggregation_interval`` already do. A new flow log on a ``VPC``, ``Subnet``, ``NetworkInterface``, or ``RegionalNatGateway`` resource still logs ``ALL`` traffic. Before, an omitted ``traffic_type`` meant ``ALL``, so an existing ``ACCEPT`` or ``REJECT`` flow log was replaced with an ``ALL`` one. Set ``traffic_type=ALL`` to keep that behavior.
- ec2_pricing_info - omitted or empty ``filters`` now return every product for ``service_code``, as the Pricing API does, instead of returning an empty list without calling AWS.
- ec2_pricing_info - return ``terms`` keys in snake_case, such as ``on_demand``, ``price_dimensions``, and ``price_per_unit``, with values unchanged; offer term codes, rate codes, and currency codes used as keys keep the case returned by the Price List API.
- ec2_pricing_info - the module now requires a region and queries the Pricing API endpoint in that region instead of always using ``us-east-1``. The Pricing API is served from ``us-east-1``, ``eu-central-1``, and ``ap-south-1``.
- ec2_transit_gateway_route_table - ``purge_routes`` is ignored unless ``routes`` is supplied.
- ec2_transit_gateway_route_table - ``purge_routes`` now defaults to ``true`` to match ``amazon.aws.ec2_vpc_route_table``; static routes not listed in ``routes`` are removed when ``routes`` is supplied.
- ec2_transit_gateway_route_table - fail with ``tags.Name must match name`` before calling AWS when ``tags`` contains a ``Name`` tag that differs from ``name``, like ``ec2_vpc_vpn``, instead of silently using ``name``.
- ec2_transit_gateway_route_table role - list items now default ``purge_routes`` to ``true``; routes are purged only when the item supplies ``routes``.
- ec2_vpc_prefix_list - when ``max_entries`` is omitted, an existing prefix list now grows to fit ``entries`` but never shrinks, instead of being resized to the number of ``entries`` on every entry-count change. New prefix lists still hold exactly the number of ``entries``, and an explicit ``max_entries`` still resizes the prefix list in either direction.
- eks_cluster - ``access_config`` and ``access_config.authentication_mode`` no longer default to ``API_AND_CONFIG_MAP``; omitting them uses the AWS default (``CONFIG_MAP``) on creation and leaves existing clusters unchanged.
- eks_cluster - ``upgrade_policy`` and ``upgrade_policy.support_type`` no longer default to ``EXTENDED``; omitting them uses the AWS default on creation and leaves existing clusters unchanged.
- eks_cluster_info - remove the client-side ``filters`` option, which the EKS API does not provide.
- eks_cluster_info role - remove ``eks_cluster_info_filters``.
- global_accelerator - ``enabled`` no longer defaults to ``true``; omitting it enables a new accelerator, as AWS does, and leaves an existing accelerator unchanged instead of re-enabling it.
- global_accelerator - ``ip_address_type`` no longer defaults to ``IPV4``; omitting it uses ``IPV4`` for a new accelerator, as AWS does, and leaves an existing accelerator unchanged instead of converting ``DUAL_STACK`` to ``IPV4``.
- global_accelerator - ``listeners[].client_affinity`` no longer defaults to ``NONE``; omitting it uses ``NONE`` for a new listener, as AWS does, and leaves an existing listener unchanged.
- global_accelerator - ``listeners[].endpoint_groups[].endpoint_configurations[].weight`` no longer defaults to ``128``. When omitted, a new endpoint gets the AWS default weight of ``128`` and an existing endpoint keeps its current weight, instead of being reset to ``128`` on every run. Set ``weight`` explicitly to keep enforcing a value.
- global_accelerator role - pass ``enabled`` only when the list item sets it.
- glue_connection_info - pass ``filters`` unchanged to the ``GetConnections`` API as ``Filter``, so keys must use the API field names ``ConnectionType``, ``ConnectionSchemaVersion``, and ``MatchCriteria``; snake_case keys are no longer converted.
- iam_oidc_provider - ``url`` now matches only the provider whose URL equals it exactly, apart from the ``https://`` prefix. A provider whose URL differs only in a trailing slash or host case, which IAM keeps as a separate provider and STS does not match to a token's issuer, is no longer managed; ``state=present`` creates the provider with the exact URL beside it.
- iam_oidc_provider - reject an empty ``thumbprint_list`` before any AWS call, because IAM retrieves a thumbprint when none is supplied and the empty list could never converge; omit ``thumbprint_list`` instead.
- iam_oidc_provider_info - ``url`` now returns only the provider whose URL equals it exactly, apart from the ``https://`` prefix; a provider whose URL differs only in a trailing slash or host case is not returned.
- iam_policy_info - when any of ``group_name``, ``role_name``, or ``user_name`` is provided, only the named entities are queried instead of also returning the inline policies of every entity of the other types.
- pinpoint_sms_voice_phone_number - ``name`` is now required for every state. The module always manages it as the ``Name`` tag, overriding any ``Name`` entry in ``tags``, and it identifies the phone number when ``phone_number_id`` is omitted. Before, a ``Name`` entry in ``tags`` identified the number, and a request without one adopted any phone number with the requested attributes.
- pinpoint_sms_voice_phone_number - ``wait_delay`` and ``wait_timeout`` are now validated when ``wait=false`` with ``state=present``, because changes to a matched number that is not ``ACTIVE`` always wait.
- pinpoint_sms_voice_phone_number - without ``phone_number_id``, an existing number is now matched on its fixed request attributes and only the ``Name`` tag from ``tags``, and the remaining tags are converged on it according to ``purge_tags``. Previously every requested tag had to match, so changing or adding a tag requested and leased another number and left the original unmanaged. Numbers whose ``Name`` tag matches but whose other tags differ are now adopted and retagged, and multiple numbers matching the same ``Name`` now fail. When ``tags`` has no ``Name`` key, a single number matching the fixed attributes is adopted and retagged, and several matching numbers fail instead of an arbitrary one being retagged.
- pinpoint_sms_voice_phone_pool - ``name`` is now required for every state, including ``state=absent``.
- rds_subnet_group_info - remove ``filters``; the RDS API documents its ``Filters`` parameter as not supported.
- rds_subnet_group_info role - remove ``rds_subnet_group_info_filters``.
- route53_resolver - ``direction``, ``protocols``, and ``resolver_endpoint_type`` now accept the AWS values ``INBOUND``, ``OUTBOUND``, ``Do53``, ``DoH``, ``DoH-FIPS``, ``DUALSTACK``, ``IPV4``, and ``IPV6`` and send them unchanged, matching ``route53_resolver_rule``; the lowercase values are no longer accepted.
- route53_resolver role - list items in ``route53_resolver_list`` must use the AWS values for ``direction``, ``protocols``, and ``resolver_endpoint_type``, such as ``OUTBOUND`` and ``Do53``.
- route53_resolver_rule - ``rule_type`` accepts the AWS value ``FORWARD`` instead of ``forward`` and sends it unchanged; playbooks and role variables that pass ``rule_type=forward`` must use ``FORWARD``.
- ses_identity role - stop managing the ``_amazonses`` TXT verification record; domains are verified by their DKIM CNAME records. Existing TXT records are no longer updated or removed.
- ssm_document - ``content`` is sent and compared exactly as provided and must use the AWS document schema field names, for example ``schemaVersion`` and ``mainSteps``; snake_case keys are no longer converted. The returned ``content`` is the document exactly as AWS stores it.
- ssm_document_info - ``content`` is returned exactly as AWS stores it instead of with snake_case schema fields.
- ssm_document_info role - ``ssm_document_info_filters`` defaults to the ``Owner`` filter ``Self`` instead of listing every document visible to the account, including several hundred AWS-owned documents.

Removed Features
----------------

- ses_identity_tokens_info - remove the module. It called ``VerifyDomainDkim`` and ``VerifyDomainIdentity``, which create or re-verify the SES identity, while reporting no change. Use ``linuxhq.aws.ses_identity_info`` to read DKIM tokens and ``linuxhq.aws.ses_identity_dkim`` to enable Easy DKIM.

Security Fixes
--------------

- ssm_send_command - mark ``parameters`` as ``no_log``, because AWS treats Run Command parameter values as sensitive; Ansible now masks them in the module's output and logs, including the returned ``command.parameters``.

Bugfixes
--------

- Roles with ``<role>_async`` and ``<role>_poll`` - report a change when ``<role>_async`` is ``0``, and wait only for unfinished jobs so a ``<role>_poll`` above ``0`` no longer fails with "could not find job". The defaults and check mode behave as before.
- account_name - return the name that was set instead of re-reading the account, which can still report the previous name immediately after the update.
- account_region - document that a pending opposite transition is always awaited, bounded by ``wait_timeout``, even when ``wait=false``.
- account_region - in check mode with O(wait=true), a region already C(ENABLING) with O(state=present), or C(DISABLING) with O(state=absent), now predicts the steady status (C(ENABLED) or C(DISABLED)) that the real run returns after waiting, instead of the observed pending status.
- account_region - predict the ``ENABLING`` or ``DISABLING`` status in check mode when ``wait=false``, matching the status a real run returns, instead of the settled ``ENABLED`` or ``DISABLED`` status.
- account_region - report ``changed`` when waiting or reading the region status fails after the region was enabled or disabled.
- account_region - share one ``wait_timeout`` budget between waiting out a pending opposite transition and waiting for the requested state, so the total wait no longer reaches twice ``wait_timeout``.
- acm_certificate role - Amazon-issued certificates are now always passed to ``linuxhq.aws.acm_certificate_request``, and the validation record and wait tasks use the ``certificate_arn`` it returns. Before, the role skipped the request whenever any certificate for the domain name existed, so a changed ``subject_alternative_names`` list or a failed, expired, or timed-out certificate never converged, and the records came from an arbitrary certificate for that domain name. The fixed 10-second pause after the request is removed; the module waits for ACM to list a new certificate and the role already retries until the validation records are available.
- acm_certificate role - delete the certificate before its Route 53 DNS validation records. Before, the validation records were deleted first, so when ACM refused the certificate delete (for example, while the certificate was still in use by a load balancer) the certificate stayed in service without the records ACM managed renewal needs.
- acm_certificate role - remove the DNS validation records of an absent entry that omits ``type``, instead of leaving them in the Route 53 zone.
- acm_certificate role - wait until ACM publishes the DNS validation record of every domain on the certificate before creating the Route 53 records. Before, the role waited only for the first domain's record, and ACM can publish the records of some domains first, so the record task could fail on a domain without one.
- acm_certificate_request - O(tags) keys and values may now contain only letters, numbers, spaces, C(_), C(.), C(:), C(/), C(=), C(+), C(-), and C(@), the characters ACM accepts. Other characters now fail before any change, in check mode too. Previously check mode reported success, and a real run either had the certificate request rejected or removed an existing certificate's purged tags before ACM rejected the new ones.
- acm_certificate_request - a certificate without a domain name in the region, such as an imported certificate with no common name and no DNS subject alternative name, no longer fails every run with "AWS Certificate Manager returned an invalid certificate summary". The module lists certificates of every key type, and ACM then lists such a certificate without a domain name. The module now skips it, because it cannot match O(domain_name).
- acm_certificate_request - an empty or blank O(domain_name) or O(subject_alternative_names) entry now fails before any AWS call, in check mode too. ACM rejects these names, but check mode predicted a new certificate request.
- acm_certificate_request - check the resulting tag count of a reused certificate against the 50-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of predicting a change in check mode and then failing on the tag call when ``purge_tags=false`` would exceed the limit.
- acm_certificate_request - check the status of every newly requested certificate, not only when ``idempotency_token`` is supplied. ACM can set a new certificate to ``FAILED`` seconds after the request, for example with ``ADDITIONAL_VERIFICATION_REQUIRED``, so the module now describes the certificate until it is no longer ``PENDING_VALIDATION`` or has every DNS validation resource record (up to about one minute), and fails with ``changed=true``, ``certificate_arn``, and the status and failure reason when it is not ``PENDING_VALIDATION`` or ``ISSUED``. Before, with the token omitted, the module reported success with the ARN of a ``FAILED`` certificate.
- acm_certificate_request - document that excluding certificates managed by another AWS service requires botocore 1.38.4 or later, because older releases do not return ``ManagedBy``.
- acm_certificate_request - fail before any write when ``tags`` sets a key beginning with ``aws:`` on an existing certificate, in any letter case, which ACM rejects after a tag removal of the same run.
- acm_certificate_request - generate a unique idempotency token for each certificate request when O(idempotency_token) is omitted, so a rerun within an hour of a request whose certificate has since failed or been deleted requests a new certificate instead of replaying the earlier request.
- acm_certificate_request - never reuse or retag a certificate managed by another AWS service, such as CloudFront.
- acm_certificate_request - report ``changed`` when the requested certificate returns no ARN or tagging fails after tags were removed.
- acm_certificate_request - tolerate certificate tags without a value instead of failing, treating them as empty values when comparing tags, and fail clearly when ACM returns malformed tags.
- acm_certificate_request - wait for a newly requested certificate to appear in the ACM certificate list before returning, because the list lags the request by several seconds and an immediate rerun otherwise missed the certificate and requested a duplicate.
- acm_certificate_request - when a supplied ``idempotency_token`` makes ACM return a certificate that the module would not reuse, such as the earlier request's certificate that has since ``FAILED``, the module now fails with ``changed=false`` and names the token. Before, it reported a new certificate on every run within the hour without converging.
- acm_certificate_request - with a supplied ``idempotency_token``, a certificate that ACM created for the request is no longer reported as a reused token with ``changed=false`` when ACM sets it to another status within seconds, such as ``FAILED`` with ``ADDITIONAL_VERIFICATION_REQUIRED``. The module now fails with ``changed=true``, the ``certificate_arn``, and the status and failure reason. It treats the returned certificate as a replayed earlier request only when ACM listed it, in any status, before the request, or when it was created more than a few seconds before the request.
- acm_certificate_request, ec2_flow_log, ec2_transit_gateway_route_table, ec2_vpc_prefix_list, ec2_vpc_vpn, eks_cluster, global_accelerator, iam_oidc_provider, notifications_contacts, pinpoint_sms_voice_phone_number, pinpoint_sms_voice_phone_pool, route53_resolver, route53_resolver_rule, ssm_association, ssm_document - fail with a clear message when a tag key or value is null instead of applying the literal string ``None``.
- ec2_eip role - associate addresses with ``device_id`` again. The association task read ``public_ip`` from a name-to-address map whose values are the public IP strings, so every association was skipped.
- ec2_eip role - release an address with ``state=absent`` when the entry has a ``device_id``. The address was only disassociated, so an instance address stayed allocated, and a network interface address failed every run because ``in_vpc`` was not passed. ``release_on_disassociation`` now defaults to ``true`` for absent entries, and an address that is already detached from its ``device_id`` is released as well.
- ec2_flow_log - a flow log create that EC2 rejects now fails before any AWS change and in check mode, instead of being predicted in check mode. This covers a create to CloudWatch Logs without O(deliver_logs_permission_arn) or without O(log_group_name) or O(log_destination), and a create to S3 or Kinesis Data Firehose without O(log_destination). Flow logs that already match are still left unchanged without these options.
- ec2_flow_log - a flow log replaced because a setting changed now keeps the ``log_format`` and ``max_aggregation_interval`` of the flow log it replaces when these options are omitted, and its ``destination_options`` when both flow logs deliver to S3, instead of taking the EC2 defaults; supplied options, including each ``destination_options`` suboption, still win.
- ec2_flow_log - a replacement flow log now keeps the ``deliver_cross_account_role`` and ``deliver_logs_permission_arn`` of the flow log it replaces when the task omits them and both deliver to the same ``log_destination_type`` (``cloud-watch-logs`` or ``kinesis-data-firehose``); before, the replacement was created without them. A kept ``deliver_logs_permission_arn`` also satisfies the CloudWatch Logs create requirement.
- ec2_flow_log - a replacement flow log that keeps the log format of the flow log it replaces now also keeps its tag field specifications, which EC2 requires when the format contains EC2 tag fields such as ``${instance-tag}``; such replacements previously failed on every run while check mode predicted success.
- ec2_flow_log - accept tag keys of up to 128 characters, the EC2 limit, instead of failing a valid 128-character key before any AWS call.
- ec2_flow_log - add and remove tags in batches of at most 100 flow logs, because EC2 ``CreateTags`` and ``DeleteTags`` return ``InternalError`` for more than 100 flow log IDs, so retagging more than 100 flow logs no longer fails, and report ``changed=true`` when a later tag batch fails after an earlier batch succeeded.
- ec2_flow_log - an O(log_format) with more than one space or a tab between fields now matches the flow log EC2 stored. EC2 stores each run of spaces and tabs as one space, so every later run predicted a new flow log, then failed with C(FlowLogAlreadyExists), and O(state=absent) never removed that flow log. The module now matches, creates, and predicts the format as EC2 stores it.
- ec2_flow_log - check SDK support for later tag and delete operations before creating flow logs.
- ec2_flow_log - check the resulting tag count of each matched flow log against the 50-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of creating flow logs and then failing on the tag call when ``purge_tags=false`` would exceed the limit.
- ec2_flow_log - default ``traffic_type`` to ``ALL`` for the ``RegionalNatGateway`` resource type, as for every other resource type that EC2 requires it for, instead of omitting ``TrafficType`` from the request.
- ec2_flow_log - delete flow logs and describe newly created flow logs in batches of at most 100 flow log IDs, because EC2 ``DeleteFlowLogs`` and ``DescribeFlowLogs`` return ``InternalError`` for more than 100 IDs even though the API documents 1000, so removing, replacing, or creating more than 100 flow logs no longer fails; report ``changed=true`` when a later delete batch fails after an earlier batch deleted flow logs; and when EC2 rejects a delete request because a flow log is already gone, delete only the flow logs that still exist instead of failing.
- ec2_flow_log - fail before any write when ``tags`` sets a key beginning with ``aws:``, in any letter case, which EC2 rejects after the earlier writes of the same run.
- ec2_flow_log - in check mode, a predicted create now returns the C(max_aggregation_interval) that EC2 stores when it is omitted (C(600), or C(60) for transit gateway resource types), as a real run does.
- ec2_flow_log - in check mode, a predicted create now returns the C(tags) the new flow log is created with, including its C(Name) tag, as a real run does.
- ec2_flow_log - in check mode, a predicted create to Amazon S3 now returns all three C(destination_options), filling the values EC2 stores for omitted options (C(plain-text), C(false), C(false)), as a real run does.
- ec2_flow_log - in check mode, a predicted create to CloudWatch Logs given as an O(log_destination) log group ARN now returns the C(log_group_name) that EC2 derives from the ARN, as a real run does.
- ec2_flow_log - omit ``resource_type`` from flow logs predicted in check mode, since EC2 flow logs never return it.
- ec2_flow_log - reject ``max_aggregation_interval=600`` for transit gateway resource types before calling AWS, which requires ``60``.
- ec2_flow_log - report ``changed=false`` for ``state=absent`` when every matching flow log was already deleted before the module removed it.
- ec2_flow_log - report ``changed=true`` when a failure follows a successful mutation, including partial create or delete failures, describing created flow logs, tag updates, and replacement delivery checks.
- ec2_flow_log - report only the flow logs that were actually deleted in ``deleted_flow_log_ids``, and report ``changed=false`` when every superseded flow log was already gone and nothing else changed.
- ec2_flow_log - send a client token with ``CreateFlowLogs`` so SDK retries of a request that already succeeded do not create duplicate flow logs.
- ec2_flow_log - split resource ID filters into describe requests of at most 200 values, which EC2 requires, and create flow logs in requests of at most 25 transit gateway resources or 300 other resources, each with its own client token.
- ec2_flow_log - with O(state=present), an empty or blank O(deliver_cross_account_role), O(deliver_logs_permission_arn), O(log_destination), O(log_format), or O(log_group_name) now fails before any AWS call, in check mode too. EC2 rejects these values, or accepts a whitespace-only value without storing it so that every later run fails with C(FlowLogAlreadyExists), but check mode predicted a new flow log.
- ec2_flow_log - with ``state=absent``, an empty string for ``deliver_cross_account_role`` or ``deliver_logs_permission_arn`` now matches flow logs without that role, as it does with ``state=present``. Before, the empty value matched no flow log, so an item switched to ``state=absent`` kept its flow log.
- ec2_flow_log - with botocore older than 1.43.26, which does not return tag field specifications, a replacement no longer keeps a log format with EC2 tag fields, which EC2 rejected without them; it uses EC2's default format and warns, as before the log format was kept.
- ec2_flow_log, ec2_flow_log_info, ec2_instance_metadata, ec2_instance_metadata_info, ec2_instance_type_info - document the fields of nested return values.
- ec2_flow_log, ec2_transit_gateway_route_table, ec2_vpc_prefix_list, ec2_vpc_vpn - an O(tags) key made only of whitespace now fails with "tag keys must not be blank" before any AWS call, in check mode too. EC2 rejects such a key, so check mode predicted success and a real run failed at the tag write, after any earlier change of that run.
- ec2_flow_log, ec2_transit_gateway_route_table, ec2_vpc_prefix_list, ec2_vpc_vpn - an O(tags) value made only of spaces, tabs, carriage returns, and line feeds is now sent, compared, and returned as an empty value, which is what EC2 stores. Previously every run reported a tag change, and check mode predicted the value as written.
- ec2_flow_log_info - describe flow logs in batches of at most 100 ``flow_log_ids``, and split ``resource_ids`` so each request has at most 200 filter values across all filters, the EC2 limit, so requesting more flow log IDs or resource IDs than EC2 accepts in one call no longer fails. The module fails before calling AWS when ``filters`` leaves no room for ``resource_ids``.
- ec2_flow_log_info - replace the unsupported ``flow-log-status`` filter in the examples with ``deliver-log-status``.
- ec2_flow_log_info, ec2_placement_group_info, pinpoint_sms_voice_phone_number_info, pinpoint_sms_voice_phone_pool_info, route53_resolver_info, route53_resolver_rule_info - convert Boolean and numeric entries in ``filters`` lists to strings instead of failing SDK parameter validation.
- ec2_instance_metadata - check botocore support for ``http_tokens_enforced`` before reading the current defaults, so older botocore fails clearly instead of silently reporting no change or a false check-mode change.
- ec2_instance_metadata - fail when EC2 does not confirm the defaults change instead of reporting success.
- ec2_instance_metadata - fail with the policy's message before calling EC2 when a declarative policy manages the defaults that would change, including in check mode.
- ec2_instance_metadata - report ``changed`` when EC2 does not confirm a submitted defaults change.
- ec2_instance_type_info - allow up to 200 values across ``instance_types`` and ``filters``, the EC2 limit per call, instead of capping ``instance_types`` at 100 and letting larger combined filters fail with ``FilterLimitExceeded``.
- ec2_instance_type_info - convert boolean and numeric values in list filters to strings, which EC2 requires, instead of failing parameter validation.
- ec2_instance_type_info - convert scalar float filter values to strings, which EC2 requires, instead of failing parameter validation.
- ec2_instance_type_info - document that an ``instance_types`` entry not offered in the region is still returned when ``include_unsupported_in_region=true``, instead of stating that it never produces an entry.
- ec2_instance_type_info - send ``instance_types`` as the ``instance-type`` filter so instance types not offered in the region return no entry instead of failing with ``InvalidInstanceType``; ``instance_types`` takes precedence over an ``instance-type`` key in ``filters``.
- ec2_placement_group_info - describe each requested ``group_ids`` entry that the account-wide query did not return by its ID, so placement groups shared with the account are returned, because EC2 describes shared placement groups only by ID. An ID that does not exist still results in no entry.
- ec2_placement_group_info - return a placement group once when more than 200 ``group_names`` are split into several requests and wildcards match the same group in more than one request.
- ec2_placement_group_info - return an empty list for a ``group_names`` or ``group_ids`` entry that does not exist, like ``amazon.aws.ec2_placement_group_info``, instead of failing with ``InvalidPlacementGroup.Unknown`` or ``InvalidParameterValue``. Names are sent as the ``group-name`` filter and IDs are matched locally.
- ec2_placement_group_info - split ``group_names`` so each request has at most 200 filter values across all filters, the EC2 limit, so requesting more than 200 placement group names no longer fails. The module fails before calling AWS when ``filters`` leaves no room for ``group_names``.
- ec2_pricing_info - return the price list ``format_version`` from the AWS response, falling back to the requested format version when AWS omits it.
- ec2_pricing_info - stop requiring botocore 1.39.5 for O(filters[].type) values other than C(TERM_MATCH); botocore sends the filter type unchanged and the Pricing API validates it.
- ec2_serial_console - fail before changing serial console access when a declarative policy manages it, including in check mode.
- ec2_serial_console - keep ``serial_console_access.managed_by`` in the result after enabling or disabling access instead of returning only the mutation response.
- ec2_serial_console - report ``changed`` when EC2 returns an invalid status after enabling or disabling access.
- ec2_transit_gateway_route_table - a blackhole route predicted in check mode no longer returns ``transit_gateway_attachments`` as an empty list. EC2 returns a blackhole route without attachments, both when it creates the route and when it lists it.
- ec2_transit_gateway_route_table - a route table create predicted in check mode now returns ``default_association_route_table`` and ``default_propagation_route_table`` as ``false``, as every real create returns them. CreateTransitGatewayRouteTable cannot make the new table a default.
- ec2_transit_gateway_route_table - accept tag keys of up to 128 characters, the EC2 limit, instead of failing a valid 128-character key before any AWS call.
- ec2_transit_gateway_route_table - always return the routes for the destinations in ``routes`` instead of every static route in the table after a purge.
- ec2_transit_gateway_route_table - check mode now predicts the settled result a waited run returns. A pending route table is returned as ``available`` when ``wait=true`` or ``routes`` is set, a matching pending route as ``active`` when ``wait=true``, and a ``routes[].state=absent`` route that is already deleting is left out of ``routes`` when ``wait=true``. Before, check mode returned the pending or deleting objects.
- ec2_transit_gateway_route_table - check that the installed botocore supports searching transit gateway routes before creating the route table or changing its tags when ``routes`` will be reconciled, so an older botocore fails with nothing changed instead of partway through the run.
- ec2_transit_gateway_route_table - check the resulting tag count, including the ``Name`` tag, against the 50-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of failing on the tag call when ``purge_tags=false`` would exceed the limit.
- ec2_transit_gateway_route_table - document in the ``wait`` option the prerequisite waits that happen even when ``wait=false``, and that ``wait_delay`` and ``wait_timeout`` also apply to them.
- ec2_transit_gateway_route_table - document that O(routes) is ignored and the ``routes`` result is not returned when O(state=absent).
- ec2_transit_gateway_route_table - document that O(transit_gateway_route_table_id) is required when either O(transit_gateway_id) or O(name) is omitted, matching the module's validation.
- ec2_transit_gateway_route_table - document that ``transit_gateway_route_table.creation_time``, ``default_association_route_table``, and ``default_propagation_route_table`` are not returned for a create predicted in check mode.
- ec2_transit_gateway_route_table - document that ``transit_gateway_route_table.tags`` is returned only when EC2 returns tags or the module applies or predicts tag changes, rather than always.
- ec2_transit_gateway_route_table - document that ``transit_gateway_route_table.transit_gateway_route_table_id`` is empty and ``transit_gateway_route_table_id`` is omitted when check mode predicts a new route table, and that routes predicted in check mode return ``transit_gateway_attachments`` without ``resource_id`` or ``resource_type``, and an empty list for a blackhole route.
- ec2_transit_gateway_route_table - escape C(\), C(*) and C(?) in the O(name) lookup filter, so a route table whose name contains a backslash is found instead of being created again on every run.
- ec2_transit_gateway_route_table - fail before any AWS call when O(name), O(transit_gateway_id), or O(transit_gateway_route_table_id) is an empty string, or when O(transit_gateway_route_table_id) is omitted or null and O(name) or O(transit_gateway_id) is null. These values passed the required options check but dropped a lookup filter, so O(state=absent) could delete, and a route purge could change, an unrelated route table.
- ec2_transit_gateway_route_table - fail before any change, including in check mode, when O(routes[].transit_gateway_attachment_id) names an attachment that does not exist, is deleting or deleted, or belongs to a different transit gateway than the route table. Before, EC2 rejected the route only after the route table had been created, its tags written, and earlier routes in the list applied.
- ec2_transit_gateway_route_table - fail before any change, including in check mode, when O(routes[].transit_gateway_attachment_id) names an attachment that is not C(available) or C(modifying), such as a VPC attachment that is still C(pending) or a peering attachment that is C(pendingAcceptance) or C(rejected). EC2 rejects routes to these attachments with C(IncorrectState). Before, only deleting and deleted attachments were caught, so the route table could be created, tagged, and given earlier routes before the run failed.
- ec2_transit_gateway_route_table - fail before any write when ``tags`` sets a key beginning with ``aws:``, in any letter case, which EC2 rejects after a tag removal of the same run.
- ec2_transit_gateway_route_table - fail immediately when a route table being waited on is deleting, deleted, or disappears, and when a route being waited on is deleting, deleted, or disappears, instead of waiting until the timeout.
- ec2_transit_gateway_route_table - fail on a route table that is ``deleting`` or ``deleted`` before looking up route attachments, so the failure names the route table state instead of an attachment error.
- ec2_transit_gateway_route_table - fail when ``transit_gateway_route_table_id`` belongs to a transit gateway other than ``transit_gateway_id`` instead of managing that route table.
- ec2_transit_gateway_route_table - in check mode with O(state=absent), predict the result a real run returns. With O(wait=true), return no ``transit_gateway_route_table`` or ``transit_gateway_route_table_id``, because EC2 stops returning the deleted table, including for a table that is already ``deleting``. With O(wait=false), predict the table as ``deleting`` without its tags, as DeleteTransitGatewayRouteTable returns it, instead of ``deleted``.
- ec2_transit_gateway_route_table - in check mode, predict ``routes`` for an existing route table that is still ``pending`` instead of searching its routes, which AWS rejects with ``IncorrectState`` until the table is ``available``.
- ec2_transit_gateway_route_table - in check mode, predict ``transit_gateway_route_table.state`` as ``pending`` for a create with O(wait=false) and no O(routes), as EC2 returns a new route table, instead of ``available``.
- ec2_transit_gateway_route_table - look up route attachments in batches of at most 100 IDs. Before, 101 to 200 distinct O(routes[].transit_gateway_attachment_id) values failed with C(FilterLimitExceeded).
- ec2_transit_gateway_route_table - match O(name) exactly against the C(Name) tag, so C(*) and C(?) no longer select or purge routes in a different route table.
- ec2_transit_gateway_route_table - name the target state in route table and route wait timeout messages.
- ec2_transit_gateway_route_table - never select or purge a prefix list reference route, even when it reports a destination CIDR block; such routes are not managed by this module.
- ec2_transit_gateway_route_table - normalize ``tags`` keys and values to strings before comparing them with the current tags, so non-string tag keys or values no longer re-tag the route table on every run.
- ec2_transit_gateway_route_table - remove purged static routes using the routes already found, without searching for each route again.
- ec2_transit_gateway_route_table - report ``changed`` when a wait, read, route, or tag failure follows a successful create, tag, or route change.
- ec2_transit_gateway_route_table - report no change when a route or route table was already deleted before the module removed it.
- ec2_transit_gateway_route_table - return the route as EC2 reports it after deletion when ``wait=false``, instead of the route from before the deletion.
- ec2_transit_gateway_route_table - set ``purge_routes=false`` in the example that removes one static route, which otherwise removed every other static route in the route table.
- ec2_transit_gateway_route_table - share one ``wait_timeout`` budget across every route table and route wait in a run, so the total wait no longer grows with the number of routes.
- ec2_transit_gateway_route_table - with O(state=present), an O(name) made only of spaces, tabs, carriage returns, and line feeds now fails with "name must not be empty" before any AWS call. EC2 stores such a C(Name) tag as an empty value, so the route table could never be found by its name again and every run created another one.
- ec2_transit_gateway_route_table - with ``state=absent`` and ``wait=true``, a ``name`` lookup now also finds route tables that are still ``deleting``, preferring any other route table with the name, and waits by ID until each is deleted. Before, the module returned ``changed=false`` at once while EC2 still reported the route table as ``deleting``.
- ec2_transit_gateway_route_table - with ``state=present``, reject a ``name`` made only of whitespace, including Unicode whitespace such as a no-break space. EC2 stores it, but the ``tag:Name`` filter cannot find it, so every run created another route table.
- ec2_transit_gateway_route_table role - pass ``name`` and ``transit_gateway_id`` to the module instead of looking up route table IDs with ``ec2_transit_gateway_route_table_info``. The lookup required botocore 1.42.37 even for items without ``routes`` and searched the routes of every route table in the region.
- ec2_transit_gateway_route_table_info - convert Boolean and numeric ``filters`` values, including list entries, to strings instead of failing parameter validation.
- ec2_transit_gateway_route_table_info - document that ``tags`` is returned only when EC2 returns tags for a route table, rather than always.
- ec2_transit_gateway_route_table_info - omit a route table deleted before its routes are searched instead of failing.
- ec2_transit_gateway_route_table_info - return an empty list for a ``transit_gateway_route_table_ids`` entry that does not exist instead of failing with ``InvalidRouteTableID.NotFound``. IDs are sent as the ``transit-gateway-route-table-id`` filter.
- ec2_transit_gateway_route_table_info - return routes of the ``system`` route type alongside static and propagated routes.
- ec2_transit_gateway_route_table_info - split ``transit_gateway_route_table_ids`` so each request has at most 100 filter values across all filters, because ``DescribeTransitGatewayRouteTables`` returns ``FilterLimitExceeded`` above 100, so requesting more than 100 route tables no longer fails. The module fails before calling AWS when ``filters`` leaves no room for ``transit_gateway_route_table_ids``.
- ec2_vpc_dhcp_option role - removing an option set that does not exist now succeeds. Before, ``amazon.aws.ec2_vpc_dhcp_option`` failed with ``Unable to describe VPC associations for dhcp option id None``.
- ec2_vpc_endpoint_info role - keep a tag whose value is empty as ``''`` instead of ``null``. An endpoint whose ``Name`` tag was empty also shifted every later key in the dict onto the wrong resource.
- ec2_vpc_endpoint_info, pinpoint_sms_voice_phone_number_info, pinpoint_sms_voice_phone_pool_info, route53_resolver_info, route53_resolver_rule_info and ssm_instance_info roles - leave resources without the dict key (a ``Name`` tag, a ``name`` or an ``instance_id``) out of the published list and dict. Before, one such resource shifted every later key in the dict onto the wrong resource.
- ec2_vpc_nat_gateway role - removing a NAT gateway that does not exist now succeeds. Before, ``amazon.aws.ec2_vpc_nat_gateway`` failed for want of ``nat_gateway_id`` when the gateway's subnet existed.
- ec2_vpc_prefix_list - a check-mode create without O(tags) now returns C(prefix_list.tags={}), as the real run does, because EC2 returns an empty tag list for an untagged prefix list.
- ec2_vpc_prefix_list - accept tag keys of up to 128 characters, the EC2 limit, instead of failing a valid 128-character key before any AWS call.
- ec2_vpc_prefix_list - an O(entries[].description) made only of whitespace is now the same as omitting it, as EC2 stores no such description. Previously a rerun failed with InvalidPrefixListModification, and check mode predicted the description as written.
- ec2_vpc_prefix_list - an empty or blank O(name) with O(state=present) now fails before any AWS call, in check mode too. Previously check mode predicted a new prefix list, and the real run failed when EC2 rejected the name at CreateManagedPrefixList.
- ec2_vpc_prefix_list - apply entry additions, removals, description changes, and resizing without temporarily removing requested CIDRs; changes that fit in one EC2 request are applied atomically.
- ec2_vpc_prefix_list - apply the tag changes computed from the described prefix list after an update with ``wait=false``, and keep its tags in the result, instead of recomputing them from the modify response, which may omit tags.
- ec2_vpc_prefix_list - check mode now predicts C(modify-complete), or C(modify-in-progress) when O(wait=false), for an entry or O(max_entries) change, instead of the state before the change.
- ec2_vpc_prefix_list - check mode now predicts the C(*-complete) state for a prefix list in a C(*-in-progress) state when the real run waits for it, that is when O(wait=true) or a change is predicted.
- ec2_vpc_prefix_list - check mode with O(state=present) now waits, read-only and within O(wait_timeout), for a prefix list in an in-progress state whenever a real run would wait for it, and predicts from the settled prefix list. EC2 reports the entries and size from before an in-flight change until it completes, so check mode right after a change made with O(wait=false) (for example a grow, which stays C(modify-in-progress) for several seconds) reported C(changed=true) while the real run waited and reported C(changed=false).
- ec2_vpc_prefix_list - check mode with O(wait=false) now predicts the C(prefix_list.max_entries) that the real run returns when a resize is its last request (a shrink, or a grow without entry changes). The ModifyManagedPrefixList response still reports the size it replaces, while check mode reported the requested O(max_entries).
- ec2_vpc_prefix_list - check the resulting tag count against the 50-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of modifying entries and then failing on the tag call when ``purge_tags=false`` would exceed the limit.
- ec2_vpc_prefix_list - document that ``prefix_list_id`` is returned when a matching prefix list was found or created.
- ec2_vpc_prefix_list - escape C(\), C(*) and C(?) in the O(name) lookup filter, so a prefix list whose name contains a backslash is found instead of being created again on every run.
- ec2_vpc_prefix_list - fail before any write when ``tags`` sets a key beginning with ``aws:``, in any letter case, which EC2 rejects after an entry or size change of the same run.
- ec2_vpc_prefix_list - fail immediately when a prefix list being waited on to become ready is being deleted, has been deleted, or failed to delete, instead of waiting until the timeout.
- ec2_vpc_prefix_list - fail with a clear message when the matching prefix list failed to create instead of attempting to modify it.
- ec2_vpc_prefix_list - ignore prefix lists shared from other accounts, which cannot be modified, when looking up a prefix list by name.
- ec2_vpc_prefix_list - include EC2's C(StateMessage), which names the resources that block a change, when a wait ends in a failed state and when an existing prefix list failed to create. A failed wait previously reported only the waiter's terminal state.
- ec2_vpc_prefix_list - match O(name) exactly, so C(*) and C(?) no longer select and rewrite a different prefix list.
- ec2_vpc_prefix_list - name the target state in waiter failure messages.
- ec2_vpc_prefix_list - no longer fail on an O(entries[].description) over 255 characters made only of whitespace; EC2 stores no such description, so the module already omits it from the request.
- ec2_vpc_prefix_list - report ``changed=false`` when ``state=absent`` finds that the prefix list was deleted elsewhere while deleting it.
- ec2_vpc_prefix_list - report ``changed`` when a wait, read, comparison, or tag failure follows a successful create, modify, or delete.
- ec2_vpc_prefix_list - return ``prefix_list.entries`` in the same sorted order on every path, instead of EC2's order after a waited create or update.
- ec2_vpc_prefix_list - return the prefix list tags when creating a prefix list with more than 100 entries and ``wait=false``.
- ec2_vpc_prefix_list - send one ``ClientToken`` per run when creating a managed prefix list so SDK retries of a request that already succeeded cannot create a duplicate prefix list with the same name.
- ec2_vpc_prefix_list - share one ``wait_timeout`` budget across every wait in a run, including the waits before the module checks a changing or deleting prefix list again and between batched requests, and document the waits that happen even when ``wait=false``.
- ec2_vpc_prefix_list - skip AWS-managed prefix lists and prefix lists owned by other accounts before validating the name lookup result, instead of failing because AWS-managed prefix lists have no ``MaxEntries`` or ``Version``.
- ec2_vpc_prefix_list - stop waiting as soon as a prefix list reaches a failed state instead of waiting until ``wait_timeout`` expires.
- ec2_vpc_prefix_list - treat an empty ``entries[].description`` as no description. EC2 does not store empty descriptions, so the entry never converged and every run created a new prefix list version. The empty description is no longer sent.
- ec2_vpc_prefix_list - with O(state=absent), a prefix list that another actor deletes while the module waits for an in-progress create, modify, or restore to finish no longer fails the run.
- ec2_vpc_prefix_list - with ``state=absent``, a prefix list whose create, modify, or restore fails while the module waits for it is now deleted in the same run instead of failing the wait.
- ec2_vpc_prefix_list_info - convert Boolean and numeric ``filters`` values, including list entries, to strings instead of failing parameter validation.
- ec2_vpc_prefix_list_info - omit ``TargetVersion`` for AWS-managed prefix lists, which EC2 rejects with ``UnsupportedOperation``, and return their current entries.
- ec2_vpc_prefix_list_info - omit customer-managed prefix lists that lack the requested ``target_version`` instead of failing the whole query with ``PrefixListVersionNotFound``.
- ec2_vpc_prefix_list_info - return a prefix list once when ``prefix_list_ids`` values in different 200-value batches, such as a wildcard and an exact ID, match the same list.
- ec2_vpc_prefix_list_info - return an empty list for a ``prefix_list_ids`` entry that does not exist instead of failing with ``InvalidPrefixListID.NotFound``. IDs are sent as the ``prefix-list-id`` filter.
- ec2_vpc_prefix_list_info - split ``prefix_list_ids`` so each request has at most 200 filter values across all filters, the EC2 limit, so requesting more than 200 prefix lists no longer fails. The module fails before calling AWS when ``filters`` leaves no room for ``prefix_list_ids``.
- ec2_vpc_vpn - O(local_ipv6_network_cidr) and O(remote_ipv6_network_cidr) now fail before any AWS call on an IPv4 VPN connection, in check mode too. EC2 rejects them for such a connection, so check mode reported a change that every real run failed to make.
- ec2_vpc_vpn - a lookup by O(name) now ignores a C(deleting) connection when a connection with the same name that is not deleting exists, instead of failing with multiple matches. A deleting connection that is the only match still fails.
- ec2_vpc_vpn - accept Diffie-Hellman group 35 in ``tunnel_options[].phase1_dh_group_numbers`` and groups 35, 36, and 37 in ``tunnel_options[].phase2_dh_group_numbers``, which EC2 supports. A tunnel that never set these options still matches the earlier full group lists without a change.
- ec2_vpc_vpn - accept ``tunnel_options[].tunnel_inside_cidr`` on an IPv6 VPN connection, where EC2 stores an IPv4 inside CIDR on each tunnel beside the IPv6 one.
- ec2_vpc_vpn - accept a ``tags.Name`` value that matches ``name`` once converted to a string, such as ``123``, instead of failing with ``tags.Name must match name``.
- ec2_vpc_vpn - accept tag keys of up to 128 characters, the EC2 limit, instead of failing a valid 128-character key before any AWS call.
- ec2_vpc_vpn - an empty ``log_group_arn`` or ``bgp_log_group_arn`` now matches a tunnel without a log group, which EC2 omits, so it no longer reports a change and modifies the tunnel.
- ec2_vpc_vpn - an empty or whitespace-only O(tunnel_options[].outside_ip_address) now fails before any AWS call, in check mode too. On an existing connection, a single entry with an empty selector counted as omitted and was applied to both tunnels instead of one, and a whitespace-only selector failed only after the connection lookup. During creation, an empty selector was silently ignored; it now fails the same way. To apply one entry to both tunnels, omit the option.
- ec2_vpc_vpn - an existing IPv6 VPN connection attached to neither a transit gateway nor a VPN concentrator, such as one attached to Cloud WAN, no longer fails every O(state=present) run with "IPv6 VPN connections require a transit gateway", including check mode and runs that change only tags. EC2 accepts such a connection, so the module now checks for a transit gateway only when it creates an IPv6 connection.
- ec2_vpc_vpn - an existing tunnel update whose resulting O(tunnel_options[].startup_action) is C(start) while its resulting O(tunnel_options[].ike_versions) exclude C(ikev2), each supplied or already set on the tunnel, now fails before any change, in check mode too. EC2 rejects that tunnel update ("Initiator mode is only supported for IKEv2"), which a real run reached only after modifying the connection options or another tunnel, while check mode predicted success. Both options document the rule; creation is unchanged.
- ec2_vpc_vpn - an explicit null O(name), O(vpn_connection_id) or O(filters), given as the only selector, now fails with the message ansible-core gives when all three are omitted, before any AWS call and in check mode too. ansible-core's required_one_of check counts only supplied keys, so the null passed it and the module failed with a Python traceback.
- ec2_vpc_vpn - check every write before the first change, and report ``changed`` when a wait, read, tunnel, route, or tag failure follows a successful create or modification.
- ec2_vpc_vpn - check mode now runs the SDK support checks of the writes it predicts, so an installed botocore that cannot change O(tunnel_bandwidth) on an existing connection fails in check mode as the real run does, instead of reporting a change.
- ec2_vpc_vpn - check the resulting tag count, including the ``Name`` tag, against the 50-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of modifying options, tunnels, and routes and then failing on the tag call when ``purge_tags=false`` would exceed the limit.
- ec2_vpc_vpn - compare a tunnel list option that EC2 omits, because it was never set, against its AWS default of every permitted value, so passing the defaults explicitly (for example O(tunnel_options[].ike_versions=[ikev1, ikev2])) no longer reports a change or modifies the tunnel on the first run.
- ec2_vpc_vpn - convert Boolean and numeric ``filters`` values, including list entries, to strings instead of failing parameter validation.
- ec2_vpc_vpn - creating a connection with a whitespace-only O(customer_gateway_id), O(vpn_gateway_id), or O(transit_gateway_id) now fails before any write, in check mode too, as an empty one already did. Check mode predicted a new connection, and EC2 treats a whitespace-only gateway ID as omitted. A whitespace-only O(customer_gateway_id) was rejected, but a whitespace-only O(vpn_gateway_id) or O(transit_gateway_id) created a connection attached to no gateway, and the run then failed, as every later run did.
- ec2_vpc_vpn - creating a connection with an empty or whitespace-only O(vpn_gateway_id) or O(transit_gateway_id) next to O(vpn_concentrator_id) now fails before any write, in check mode too. Check mode predicted a new connection. EC2 rejected an empty ID, but treated a whitespace-only ID as omitted and created a concentrator connection, after which the run failed with "Cannot change", as every later run did.
- ec2_vpc_vpn - document that IPv6 requires ``transit_gateway_id`` or ``vpn_concentrator_id`` when creating a connection, as the module enforces, instead of ``transit_gateway_id`` alone.
- ec2_vpc_vpn - document that O(wait_delay) and O(wait_timeout) must be 1 or greater, matching the module's validation.
- ec2_vpc_vpn - document the tunnel option fields returned under ``vpn_connection.options.tunnel_options``.
- ec2_vpc_vpn - escape C(\), C(*) and C(?) in the O(name) lookup filter, so a VPN connection whose name contains a backslash is found instead of being created again on every run.
- ec2_vpc_vpn - fail before any write when ``tags`` sets a key beginning with ``aws:``, in any letter case, which EC2 rejects after the option and tunnel changes of the same run.
- ec2_vpc_vpn - fail without changing anything, in check mode too, when a virtual private gateway connection would have more than 100 static routes, counting routes kept by O(purge_routes=false). EC2 rejected the 101st route only after the connection was created or its options, tunnels, and other routes were changed.
- ec2_vpc_vpn - match O(name) exactly against the C(Name) tag, so C(*) and C(?) no longer select a different VPN connection.
- ec2_vpc_vpn - on an existing tunnel, a non-empty O(tunnel_options[].log_options.cloud_watch_log_options.log_group_arn) or O(tunnel_options[].log_options.cloud_watch_log_options.bgp_log_group_arn) is no longer compared or sent while that logging stays disabled, in check mode too. EC2 accepts such an ARN but keeps the stored log group, so every run reported a change and modified the tunnel again. An empty string is still compared and sent, which clears the stored log group; an enabled tunnel's log group and creation are unchanged.
- ec2_vpc_vpn - treat ``InvalidVpnConnectionID.NotFound`` as deleted while waiting for a deleted VPN connection, instead of failing once EC2 no longer reports the connection.
- ec2_vpc_vpn - wait for a pending VPN connection to become available before deleting it, since the deletion waiter fails while a connection is pending.
- ec2_vpc_vpn - with ``state=absent``, when every VPN connection with ``name`` is still ``deleting``, the module now waits for each of them to be deleted and returns ``changed=false``. Before, it failed with ``Multiple VPN connections matched`` when two or more such connections were deleting.
- ec2_vpc_vpn role - stop passing ``filters`` and ``vpn_connection_id``, which the module rejects alongside the required ``name``.
- ecs_ecr_info - describe each name in ``repository_names`` separately when any of them does not exist, returning the repositories that exist instead of an empty list.
- eks_cluster - IPv6 CIDR blocks in O(resources_vpc_config.public_access_cidrs) for an existing IPv4 cluster now fail before any AWS call, in check mode too. EKS rejects them, but check mode predicted success, and the endpoint update was sent only after other updates in the same run had been applied.
- eks_cluster - O(resources_vpc_config.subnet_ids) with fewer than two distinct subnets now fails before any AWS call when it would create a cluster or change its subnets, in check mode too. EKS rejects it, but check mode predicted success, and on an existing cluster the subnet change was sent only after other updates in the same run had been applied.
- eks_cluster - O(state=absent) no longer fails on an invalid O(resources_vpc_config.public_access_cidrs) entry, which deleting a cluster does not use.
- eks_cluster - O(state=absent) now fails at once, naming them, when EKS rejects the deletion because the cluster has managed node groups or Fargate profiles that are not being deleted, instead of retrying until O(wait_timeout) runs out; a deletion rejected while an update is in progress or while that compute is being deleted is still retried.
- eks_cluster - O(tags) keys and values with characters other than letters, numbers, spaces, and C(_.:/=+-@), which EKS rejects, now fail before any AWS call, in check mode too. Previously check mode predicted success, and a real update applied its configuration and version updates before EKS rejected the tag.
- eks_cluster - a O(remote_network_config) change on an existing cluster whose authentication mode is C(CONFIG_MAP) now fails before any AWS call, in check mode too, unless the same task changes O(access_config.authentication_mode) to C(API_AND_CONFIG_MAP) or C(API). EKS rejects remote networks on a C(CONFIG_MAP) cluster, but check mode predicted success, and the remote network update was sent only after the deletion protection or logging updates in the same run had been applied.
- eks_cluster - a O(remote_network_config.remote_node_networks[].cidrs) or O(remote_network_config.remote_pod_networks[].cidrs) list that is empty or contains an empty entry now fails before any AWS call, in check mode too. EKS rejects it, but check mode predicted success, and on an existing cluster the remote network update was sent only after other updates in the same run had been applied.
- eks_cluster - a O(resources_vpc_config.public_access_cidrs) block that is repeated, including after conversion to canonical form, is now sent once. EKS counts every entry against its limit of 40, so 40 distinct blocks with a repeat were rejected, after any earlier update to an existing cluster.
- eks_cluster - a new cluster no longer sends an O(remote_network_config) without remote node or pod networks, which CreateCluster rejects; such a configuration is now treated the same as omitting the option when creating a cluster, as it already was when updating one, and check mode predicts the create without it.
- eks_cluster - allow ``compute_config.node_role_arn`` on a cluster with EKS Auto Mode compute enabled and no node role, as EKS accepts a node role together with node pools in that state.
- eks_cluster - an empty O(resources_vpc_config.public_access_cidrs) list now fails before any AWS call, in check mode too. EKS rejects it, but check mode predicted success, and on an existing cluster the endpoint update was sent only after other updates in the same run had been applied.
- eks_cluster - an empty O(role_arn), or an empty entry in O(resources_vpc_config.subnet_ids) or O(resources_vpc_config.security_group_ids), now fails before any AWS call, in check mode too. Previously check mode predicted success, and on an existing cluster a blank network entry was sent only after the other updates in the same run had been applied.
- eks_cluster - an empty O(version) now fails before any AWS call, in check mode too. EKS rejects it, but check mode predicted success, and on an existing cluster it was sent only after the configuration updates in the same run had been applied.
- eks_cluster - an update that would leave both O(resources_vpc_config.endpoint_public_access) and O(resources_vpc_config.endpoint_private_access) disabled now fails before any AWS call, in check mode too. EKS rejects it, but check mode predicted success, and the endpoint update was sent only after other updates in the same run had been applied.
- eks_cluster - carry the existing Auto Mode node pools and node role into an enabled C(computeConfig) update when O(compute_config.node_pools) or O(compute_config.node_role_arn) is omitted, because EKS otherwise clears the cluster's node pools.
- eks_cluster - check mode and O(wait=false) results of a O(remote_network_config) update now omit empty remote node and pod network lists, and the whole configuration once both are removed, as EKS returns the cluster.
- eks_cluster - check mode now fails like a real run for a ``FAILED`` cluster when the real run would wait for it, that is with ``wait=true`` or when anything changes. Before, check mode predicted success.
- eks_cluster - check mode now runs the botocore capability checks for the create or update it predicts, so it fails where the real run fails. Before, check mode reported a change that the installed botocore could not make, for example O(deletion_protection) or O(zonal_shift_config) on a botocore older than those options require.
- eks_cluster - check mode, and a real run with O(wait=false) that changes the cluster configuration or version, now return the values EKS stores for settings the run does not change, instead of the supplied values (for example the stored subnet order, or no C(zonal_shift_config) for a cluster that never set it).
- eks_cluster - check update wait support before the first update.
- eks_cluster - convert ``resources_vpc_config.public_access_cidrs`` to canonical CIDR form before comparing and sending it, as EKS stores it, instead of re-sending a CIDR with host bits set, such as ``52.94.76.5/24``, on every run and failing because EKS reports the cluster is already at the desired configuration.
- eks_cluster - creating a cluster with O(remote_network_config.remote_pod_networks) set to an empty list next to remote node networks no longer fails. CreateCluster rejects an empty remote pod network list, so the module now omits it, and check mode predicts the configuration EKS returns.
- eks_cluster - delete a cluster with ``state=absent`` when it becomes ``FAILED`` while the module waits for it to finish creating or updating, instead of failing.
- eks_cluster - document in the ``wait`` option the prerequisite waits that happen even when ``wait=false``, and that ``wait_delay`` and ``wait_timeout`` also apply to them.
- eks_cluster - document that ``encryption_config`` and ``role_arn`` can only be set when creating a cluster and that the module fails if they differ from the existing cluster.
- eks_cluster - document that ``wait_delay`` also sets the cluster status polling delay and applies when ``wait=false``.
- eks_cluster - document that ``zonal_shift_config`` requires botocore 1.35.45 or later.
- eks_cluster - exclude C(aws:) prefixed tags from the 50-tag limit check, because EKS does not count AWS-reserved tags against the per-resource tag limit.
- eks_cluster - fail before any AWS change, also in check mode, when a ``remote_network_config`` node or pod network CIDR block is not in canonical form, instead of applying earlier updates before EKS rejects the remote network configuration.
- eks_cluster - fail before any change, also in check mode, when ``compute_config.node_role_arn`` differs from the node role of a cluster whose EKS Auto Mode compute is enabled and stays enabled, because EKS rejects that change. Previously other updates in the same run were applied before the run failed.
- eks_cluster - fail before any change, also in check mode, when ``compute_config.node_role_arn`` is set while EKS Auto Mode compute is enabled and the requested or existing node pools are empty, because EKS rejects that request. Previously other updates in the same run were applied before the run failed.
- eks_cluster - fail before any change, and in check mode, when EKS Auto Mode would be enabled on an existing cluster whose authentication mode stays ``CONFIG_MAP``, since EKS Auto Mode requires access entries. Before, the Auto Mode update was rejected after the other updates of the same run had been applied.
- eks_cluster - fail before any change, and in check mode, when ``access_config.authentication_mode`` requests a change EKS refuses. EKS only allows ``CONFIG_MAP`` to ``API_AND_CONFIG_MAP`` or ``API``, and ``API_AND_CONFIG_MAP`` to ``API``. Before, check mode predicted the change, and a real run could apply an ``upgrade_policy`` update before EKS rejected the access change. The option documentation now lists ``CONFIG_MAP`` to ``API`` as allowed.
- eks_cluster - fail before any change, including in check mode, when ``compute_config.node_pools`` or ``compute_config.node_role_arn`` is set for a cluster that neither has nor gets EKS Auto Mode compute. EKS rejects these, and on an update the request was sent after the task's other updates, so the run failed after changing the cluster while check mode predicted success.
- eks_cluster - fail before any change, including in check mode, when ``version`` has the major version of an ``ACTIVE`` cluster and is more than one minor version above it. EKS updates a cluster only one minor version at a time, so the configuration updates were applied before the version update was rejected.
- eks_cluster - fail before any change, including in check mode, when ``version`` has the major version of an ``ACTIVE`` cluster and is more than one minor version below it. EKS rolls a cluster back only to the previous minor version, so the configuration updates were applied before the version update was rejected.
- eks_cluster - fail before any write when ``tags`` sets a key beginning with ``aws:`` on an existing cluster, in any letter case, which EKS rejects after the configuration, version, and tag removal writes of the same run.
- eks_cluster - fail with a clear message before making any change when ``kubernetes_network_config.ip_family`` or ``kubernetes_network_config.service_ipv4_cidr`` differs from an existing cluster, since EKS only accepts them at creation.
- eks_cluster - fail without changes when O(state=absent) targets a cluster with deletion protection enabled, instead of predicting a delete in check mode or waiting for the cluster before AWS rejects the delete.
- eks_cluster - fail without changing anything, in check mode too, when EKS Auto Mode compute would be enabled with node pools while neither O(compute_config.node_role_arn) nor the cluster's node role is set. EKS rejected the Auto Mode request, which the module sends after its other updates of the same run.
- eks_cluster - fail without changing anything, in check mode too, when O(resources_vpc_config.public_access_cidrs) contains an IPv6 CIDR block for an IPv6 cluster made before October 2024, identified by its C(eks.amazonaws.com) or C(eks.amazonaws.com.cn) endpoint. EKS rejects these blocks for such clusters, and the module sent them only after its other updates of the same run.
- eks_cluster - fail without changing anything, in check mode too, when a remote node or pod network CIDR block is not an IPv4 block within C(10.0.0.0/8), C(172.16.0.0/12), C(192.168.0.0/16), or C(100.64.0.0/10), overlaps another remote node or pod network block, including those an update keeps for an omitted list, or overlaps the cluster's service CIDR block. EKS rejected these only after the module's other updates of the same run. An exact repeat within one list is still sent once.
- eks_cluster - in check mode, a predicted create now returns C(cluster.status) as C(ACTIVE) with O(wait=true) or C(CREATING) with O(wait=false), and empty C(cluster.tags) when O(tags) is not set, as a real run does. With O(wait=true) it no longer returns C(cluster.access_config.bootstrap_cluster_creator_admin_permissions), which DescribeCluster omits.
- eks_cluster - in check mode, an existing cluster in C(CREATING), C(PENDING), or C(UPDATING) status is now returned as C(ACTIVE) when the real run would wait for it, that is with O(wait=true) or when the cluster would change.
- eks_cluster - keep C(aws:) prefixed tags in the check mode and no-wait cluster prediction when O(purge_tags=true), matching the tags the module actually leaves on the cluster.
- eks_cluster - more than 15 distinct O(remote_network_config.remote_node_networks[].cidrs) or O(remote_network_config.remote_pod_networks[].cidrs) blocks now fail before any AWS call, in check mode too. EKS accepts at most 15 of each per cluster ("remoteNodeNetworks CIDRs limit exceeded. Allowed: 15, Provided: 16."), but check mode predicted success, and on an existing cluster the real run sent them only after an earlier access, deletion protection or logging update, so it could fail with changed=true.
- eks_cluster - more than 40 distinct O(resources_vpc_config.public_access_cidrs) blocks now fail before any AWS call, in check mode too. EKS accepts at most 40 per cluster, on create and update ("The publicAccessCidrs list should not be larger than 40."), but check mode predicted success, and on an existing cluster the real run sent them only after an earlier access, deletion protection, logging or remote network update, so it could fail with changed=true.
- eks_cluster - remote networks for an existing IPv6 cluster now fail before any update, in check mode too. EKS rejects them ("remoteNetworkConfig is not supported for IPv6 clusters."), but check mode predicted success, and the real run sent them only after an earlier update, so it could fail with changed=true.
- eks_cluster - remove an unreachable tagging check and a repeated update support check; update support is still checked before the first update.
- eks_cluster - report ``changed=false`` when ``state=absent`` finds that the cluster was deleted elsewhere while listing its updates or deleting it.
- eks_cluster - report ``changed=true`` when a failure follows a successful create, update, tag, or delete call, and check every required SDK method before the first update so an unsupported later call cannot fail midway.
- eks_cluster - report the cluster as absent without changes when it disappears while ``state=absent`` waits for a creating or updating cluster, instead of failing to list its updates.
- eks_cluster - report waiter failures as being unable to wait for the cluster to become active or deleted, instead of always reporting a timeout, since the waiter also stops on terminal cluster states.
- eks_cluster - restrict O(logging.cluster_logging[].types) to the EKS log types (V(api), V(audit), V(authenticator), V(controllerManager), V(scheduler)), and fail before any change when a log type is listed as both enabled and disabled. Before, EKS rejected an unknown log type only after the encryption, authentication mode, or deletion protection updates of the same task had been applied, check mode predicted success, and a log type listed as both enabled and disabled was sent to EKS on every run.
- eks_cluster - retry a cluster update or deletion that EKS rejects with ``ResourceInUseException`` every ``wait_delay`` seconds within ``wait_timeout``. EKS can run internal updates, which ``ListUpdates`` does not return, for several minutes after a cluster becomes active, longer than the module previously retried updates. Deletion was not retried.
- eks_cluster - retry cluster configuration and version updates while EKS reports that another update is in progress, which can happen right after a cluster is created.
- eks_cluster - return an empty ``cluster`` once ``state=absent`` deletes the cluster instead of the description from before the deletion, and return the cluster in ``DELETING`` status when ``wait=false``.
- eks_cluster - send a CIDR block repeated in a ``remote_network_config`` node or pod network list once, as EKS rejects repeated blocks.
- eks_cluster - send the compute, load balancing, and block storage Auto Mode settings together whenever any Auto Mode setting changes, filling omitted enabled flags from the cluster, instead of only the changed values.
- eks_cluster - share one ``wait_timeout`` budget across every cluster and update wait in a run, including the wait for a deleting cluster before it is recreated and the waits before a cluster is deleted, so a multi-step update no longer waits several times ``wait_timeout``.
- eks_cluster - stop predicting ``bootstrap_self_managed_addons`` in the check mode result for a new cluster, because AWS never returns it.
- eks_cluster - stop predicting the node role in the check mode and no-wait cluster result when a run empties the node pools of a cluster whose EKS Auto Mode compute is enabled, because EKS removes the node role.
- eks_cluster - stop sending the cluster's node role with an empty ``compute_config.node_pools`` list while EKS Auto Mode compute is enabled, because EKS rejects a node role without node pools; disabling the built-in node pools now succeeds.
- eks_cluster - stop waiting as soon as a cluster reaches a state that rules out the requested one, such as ``FAILED`` while waiting for ``ACTIVE``, instead of waiting until ``wait_timeout`` expires.
- eks_cluster - the C(cluster) return documentation now states which keys a create predicted in check mode omits.
- eks_cluster - treat a cluster that has never configured zonal shift as having zonal shift disabled, so O(zonal_shift_config.enabled=false) no longer reports a change or sends a no-op update on the first run.
- eks_cluster - treat an omitted or empty ``encryption_config[].resources`` as ``secrets``, the value EKS stores, so a task that leaves it out converges instead of failing with ``Cannot modify encryption_config``, and check mode predicts what EKS returns.
- eks_cluster - treat node pools that EKS omits from a cluster without Auto Mode as empty, so O(compute_config.enabled=false) with an empty O(compute_config.node_pools) no longer reports a change or sends a no-op update that EKS rejects.
- eks_cluster - treat remote node and pod networks that EKS omits from a cluster without hybrid nodes as empty, so empty O(remote_network_config.remote_node_networks) and O(remote_network_config.remote_pod_networks) no longer report a change or send a no-op update that EKS rejects.
- eks_cluster - treat the Auto Mode blocks that EKS omits on a standard cluster as disabled, so explicitly setting ``compute_config.enabled``, ``kubernetes_network_config.elastic_load_balancing.enabled``, or ``storage_config.block_storage.enabled`` to ``false`` converges instead of sending an Auto Mode update that EKS rejects on every run.
- eks_cluster - updating O(remote_network_config) so that remote pod networks are not an empty list while no remote node networks remain now fails before any AWS call, in check mode too. EKS rejects such an update, but check mode predicted success and a real run could fail after other updates had been applied.
- eks_cluster - wait for in-progress cluster updates, including ones EKS starts itself, before deleting a cluster instead of failing with ``ResourceInUseException``.
- eks_cluster - when ``version`` and ``upgrade_policy.support_type`` both change, the support type is now updated after the version update completes. EKS changes the support type only while the cluster runs a Kubernetes version in standard support, so before, a cluster in extended support could not move to a newer version and ``STANDARD`` in one task, and every rerun failed before the version update.
- eks_cluster - when ``version`` does not change, the ``upgrade_policy`` update is now sent before the other cluster configuration updates. EKS rejects a support type change for a cluster in extended support, so before, that rejection came after earlier updates had applied, and every rerun failed the same way.
- eks_cluster - when an existing cluster's EKS Auto Mode settings change, the module now fails before any change, including in check mode, when the compute, load balancing, and block storage ``enabled`` values would differ, which EKS rejects; before, EKS rejected the request after the run's other updates were applied.
- eks_cluster - when updating the remote networks of an existing cluster, a remote node or pod CIDR block that overlaps an associated CIDR block of the cluster's VPC now fails before any change, including in check mode, instead of being rejected by EKS after earlier configuration updates were applied. This reads the VPC with C(ec2:DescribeVpcs).
- eks_cluster - with O(state=absent), a creating or updating cluster that another actor starts deleting while the module waits for it to become C(ACTIVE) is now reported unchanged and, with O(wait=true), waited on until deleted, instead of failing.
- eks_cluster_info - document ``access_config``, ``logging``, the ``resources_vpc_config`` fields, and ``upgrade_policy.support_type`` as returned only for EKS-managed clusters, and document ``connector_config``, because ``DescribeCluster`` returns only the name, ARN, creation time, status, tags, and connector configuration for an EKS Connector cluster.
- eks_cluster_info - document that ``tags`` is returned only when AWS returns it, and that ``certificate_authority``, ``kubernetes_network_config``, ``platform_version``, ``resources_vpc_config``, ``role_arn``, and ``version`` are not returned for EKS Connector clusters.
- elb_target_group role - removing a target group no longer passes ``target_type``, so it no longer needs ``protocol``, ``port`` and ``vpc_id``, for example after its VPC is gone.
- global_accelerator - O(listeners[].endpoint_groups[].endpoint_configurations[].client_ip_preservation_enabled=false) on an EC2 instance endpoint, given by instance ID or by ARN, now fails before any AWS call, in check mode too. AWS rejects it on the endpoint group create or update, which a real run reached only after creating or updating the accelerator and its listeners, while check mode predicted success. The option documents that internal Application Load Balancer endpoints also always preserve client IP addresses.
- global_accelerator - O(listeners[].endpoint_groups[].endpoint_configurations[].client_ip_preservation_enabled=true) on an Elastic IP address endpoint, given by allocation ID or by ARN, now fails before any AWS call, in check mode too. AWS rejects it on the endpoint group create or update, which a real run reached only after creating or updating the accelerator and its listeners, while check mode predicted success.
- global_accelerator - O(state=absent) with an O(name) longer than 64 characters, alone or with O(arn), now reports the accelerator absent instead of failing before any AWS call.
- global_accelerator - O(tags) keys and values with characters other than letters, numbers, spaces, and C(_.:/=+-@), which Global Accelerator rejects, now fail before any AWS call, in check mode too. Previously check mode predicted success, and a real update applied its accelerator, listener, and endpoint group changes and removed purged tags before Global Accelerator rejected the tag.
- global_accelerator - ``name`` now must contain at most 64 characters, the limit Global Accelerator enforces. Before, the module allowed 255 characters, so check mode predicted a creation or rename AWS rejects.
- global_accelerator - a blank O(listeners[].endpoint_groups[].endpoint_group_region) or O(listeners[].endpoint_groups[].endpoint_configurations[].endpoint_id) now fails before any AWS call, in check mode too, as an empty one already did. AWS rejects it only on the endpoint group write, which a real run reached after its accelerator and listener writes, while check mode predicted success.
- global_accelerator - a listener entry whose ports changed no longer updates whichever listener of its protocol has the lowest random ARN when another listener shares its ports. That pairing could fail with circular port dependencies, for example for ``80`` to ``80-81`` with ``443`` to ``443-444``, or leave the endpoint groups of an entry without ``endpoint_groups`` behind another entry's ports.
- global_accelerator - a port override endpoint port can now move between listeners' endpoint groups in one region in one run; endpoint groups that release the port are updated or deleted before those that take it. Before, AWS rejected the endpoint group that took the port when it came first, and every rerun failed the same way. Ports that would move between listeners in both directions now fail before any listener change.
- global_accelerator - a port override whose O(listeners[].endpoint_groups[].port_overrides[].endpoint_port) is within any listener's port ranges, of either protocol, or repeats the endpoint port of another port override in an endpoint group of the same region, on any listener, now fails before any AWS call, in check mode too. AWS rejects it on the endpoint group create or update, which a real run reached only after creating or updating the accelerator and its listeners, while check mode predicted success.
- global_accelerator - an endpoint group that names one Elastic IP address or EC2 instance both by ID and by ARN now fails before any AWS call as a duplicate endpoint, in check mode too. AWS keeps one endpoint with the weight of the last entry, so check mode predicted two endpoints and differing weights never converged.
- global_accelerator - an endpoint group whose Elastic IP address or EC2 instance endpoint is given by ARN now converges. AWS lists such an endpoint in the accelerator's account under its allocation ID or instance ID, so every run, in check mode too, reported a change and a real run sent an endpoint group update. The ID is still sent to AWS as given, and check mode now predicts the ID AWS lists.
- global_accelerator - check circular listener port updates and port override endpoint ports swapped between listeners before updating the accelerator, so a run that also changes O(enabled), O(name), or O(ip_address_type) fails without changing anything. Previously the accelerator was updated (for example disabled) before the run failed. Endpoint groups listed for these checks are reused for the reconciliation instead of being listed again.
- global_accelerator - check endpoint group and tag writes before the first change, and report ``changed`` when a listing, listener, endpoint group, or tag failure follows a successful change.
- global_accelerator - check listener create, update, and delete support before the first change, so an older botocore fails without modifying the accelerator.
- global_accelerator - check mode now fails, as a real run does, when the installed botocore lacks a Global Accelerator operation or parameter the run needs, instead of predicting a change the real run cannot make.
- global_accelerator - check mode now keeps the stored client IP preservation setting of an existing endpoint when O(listeners[].endpoint_groups[].endpoint_configurations[].client_ip_preservation_enabled) is omitted, as the real UpdateEndpointGroup does. Before, the predicted endpoint description dropped it.
- global_accelerator - correct the description of when endpoint groups are updated and created.
- global_accelerator - document in the ``wait`` option the prerequisite waits that happen even when ``wait=false``, and that ``wait_delay`` and ``wait_timeout`` also apply to them.
- global_accelerator - document that ``wait_delay`` and ``wait_timeout`` also apply when ``wait=false``.
- global_accelerator - document that ``wait`` controls only the final accelerator deletion wait when ``state=absent``; listener and endpoint group deletions and disabling the accelerator are always waited on.
- global_accelerator - document that the ``accelerator.accelerator_arn`` and ``accelerator_arn`` return values are omitted when check mode predicts a new accelerator.
- global_accelerator - document the ``accelerator.events`` and ``accelerator.ip_sets[].ip_family`` return values.
- global_accelerator - exit unchanged with O(state=absent) when another actor deletes the accelerator while the module waits for it to finish deploying, instead of failing with a misleading timeout.
- global_accelerator - fail before any AWS call when O(name) or O(arn) is explicitly null and the identifiers they satisfy are then missing, instead of crashing with a traceback or matching no accelerator.
- global_accelerator - fail before any AWS call when an endpoint group's O(listeners[].endpoint_groups[].endpoint_group_region) or an endpoint's O(listeners[].endpoint_groups[].endpoint_configurations[].endpoint_id) is empty or null, instead of creating the accelerator and listener before AWS rejects the endpoint group.
- global_accelerator - fail before any change when a O(listeners[].endpoint_groups[].port_overrides[].listener_port) is outside its listener's O(listeners[].port_ranges). AWS rejects such an endpoint group create or update, which a real run reached only after creating or updating the accelerator and its listeners, while check mode predicted success.
- global_accelerator - fail before any write for an Elastic IP address endpoint, or ``client_ip_preservation_enabled`` set to ``false`` on an Application Load Balancer endpoint, of a ``DUAL_STACK`` accelerator, which AWS rejects after the accelerator and listener writes.
- global_accelerator - fail before any write when ``tags`` sets a key beginning with ``aws:`` on an existing accelerator, in any letter case, which AWS rejects after the accelerator, listener, and endpoint group writes.
- global_accelerator - fail before creating or updating the accelerator, listeners, or endpoint groups when the resulting accelerator tags would exceed the 50-tag limit, such as when ``purge_tags=false`` adds tags to an accelerator that already has some. Tags with the reserved ``aws:`` prefix do not count toward the limit.
- global_accelerator - generate a unique idempotency token for each listener, endpoint group, and accelerator creation instead of deriving it from the requested settings, so a create after an in-place listener modification no longer returns the modified listener instead of creating the requested one.
- global_accelerator - in check mode, a change from C(DUAL_STACK) to C(IPV4) now returns the accelerator without C(dual_stack_dns_name) and its IPv6 C(ip_sets) entry, as a real run returns it with or without O(wait).
- global_accelerator - in check mode, an endpoint group created without O(listeners[].endpoint_groups[].health_check_port) on an unchanged listener with several port ranges now predicts the health check port, the first port of the ranges in the order AWS stores and lists them.
- global_accelerator - in check mode, an existing accelerator that is still deploying now returns the C(DEPLOYED) status that the real run returns after its wait, when the real run would wait first, that is with O(wait=true), with O(listeners), or when a change is predicted. A predicted accelerator update with O(wait=false) still returns C(IN_PROGRESS).
- global_accelerator - never send ``ip_addresses`` when updating an existing accelerator because AWS only accepts static IP addresses at creation; fail before modifying the accelerator when its addresses do not include every requested address.
- global_accelerator - port overrides that the run removes, endpoint groups that ``purge_endpoint_groups`` deletes, and listeners that ``purge_listeners`` deletes are now released before the listener changes that conflict with their port overrides. AWS rejects listener port ranges that include the endpoint port of a stored override or that leave out the listener port of one, so before, a run that turned an override endpoint port into a listener port, or moved an overridden listener port, failed after earlier writes, and every rerun failed the same way.
- global_accelerator - predict a check-mode accelerator update with O(wait=false) as ``IN_PROGRESS``, the status the UpdateAccelerator response returns in a real run.
- global_accelerator - predict a check-mode create with O(wait=true) as ``DEPLOYED``, the status a real run returns after waiting, instead of ``IN_PROGRESS``.
- global_accelerator - predict a check-mode endpoint group create with the health check interval, protocol, threshold, traffic dial, single-range listener health check port, C(HTTP) and C(HTTPS) default path, and empty endpoint list that AWS stores, and drop a path AWS does not store for C(TCP) health checks.
- global_accelerator - predict the health check port of a check-mode endpoint group create on a listener with several port ranges that the run creates or updates, because the module sends those ranges sorted and AWS checks health on the first port sent.
- global_accelerator - report ``changed=true`` when a failure follows a successful accelerator, listener, or endpoint group change.
- global_accelerator - report no change when the accelerator disappears while ``state=absent`` waits for it to finish deploying.
- global_accelerator - retry ``TransactionInProgressException`` instead of ``ConflictException``, which AWS returns for invalid ``UpdateAccelerator`` option combinations rather than for concurrent changes.
- global_accelerator - return the accelerator status that listener and endpoint group changes leave, in real runs and check mode, when ``wait`` is false, ``IN_PROGRESS`` after a write the module did not wait for, instead of the status read before the change.
- global_accelerator - reuse an existing listener for other ports only when ``purge_listeners=true``; with ``purge_listeners=false``, new listeners are created and unlisted listeners are left unchanged, and the module fails before any listener change when a new listener overlaps one of them.
- global_accelerator - send the current ``ClientAffinity`` when updating a listener without ``client_affinity``, because AWS documents ``NONE`` as its default, and return the listener from the update response.
- global_accelerator - share one ``wait_timeout`` budget across every accelerator wait in a run, including the wait before the module checks a deploying accelerator again and the waits between listener and endpoint group changes.
- global_accelerator - stop comparing O(listeners[].endpoint_groups[].health_check_path) for C(TCP) health checks, because AWS does not store a path for them and every run reported a change and updated the endpoint group.
- global_accelerator - stop predicting ``attachment_arn`` in check mode endpoint descriptions, because AWS never returns it.
- global_accelerator - whatever O(purge_listeners) is, fail without changing anything, in check mode too, when a stored port override the run leaves unmanaged conflicts with the run's writes. That is an override of a kept listener listed without O(listeners[].endpoint_groups), of an endpoint group listed without O(listeners[].endpoint_groups[].port_overrides), or of an endpoint group O(purge_endpoint_groups=false) keeps, whose endpoint port a written listener's ports include, whose listener port an updated listener's ports leave out, or whose endpoint port a requested override uses in the same region. AWS rejected these only after earlier changes in the same run.
- global_accelerator - when CreateAccelerator answers a reused ``idempotency_token`` with an accelerator whose name differs from ``name`` (Global Accelerator replays the earlier creation, even after a rename), the module now fails without changing anything and names the token and the returned accelerator. Before, it managed the renamed accelerator's listeners as if it had just created it, and every rerun did the same.
- global_accelerator - with O(purge_listeners=false), fail before any change when a requested O(listeners[].endpoint_groups[].port_overrides[].endpoint_port) is within the port ranges of an existing listener the module keeps, or when a requested listener overlaps one. AWS rejects that endpoint port, and the module previously reached the rejection only after updating the accelerator and its listeners.
- global_accelerator - with O(purge_listeners=false), fail without changing anything, in check mode too, when a requested listener's ports include the endpoint port of a port override stored on a retained listener, or when a requested port override uses an endpoint port that a retained listener's port override uses in the same region. AWS rejected these only after earlier changes in the same run.
- global_accelerator - with ``state=absent``, report ``changed=false`` when another writer deletes the accelerator before this run modifies it, and stop waiting for the deletion of an accelerator that is already gone.
- global_accelerator and global_accelerator_info - validate listed tags with the shared tag list helper.
- global_accelerator_info - document that ``accelerators[].tags`` is always returned.
- global_accelerator_info - document the ``accelerators[].events`` and ``accelerators[].ip_sets[].ip_family`` return values.
- glue_connection role - removing a connection no longer passes ``connection_type``, so a ``NETWORK`` connection no longer needs ``availability_zone``, ``security_groups`` and ``subnet_id``.
- glue_connection_info - document that ``apply_override_for_compute_environment`` and the ``ConnectionSchemaVersion`` filter key require botocore 1.35.74 or later.
- glue_connection_info - require botocore 1.35.74 or later when ``filters`` contains ``ConnectionSchemaVersion``, as documented, instead of sending a filter key that older botocore rejects.
- glue_connection_info - return ``authentication_configuration.o_auth2_properties.token_url_parameters_map`` keys as provided by the Glue API instead of converting them to snake_case.
- glue_connection_info, iam_account_alias_info, iam_oidc_provider_info, iam_policy_info - describe the ``diff_mode`` attribute as unsupported instead of repeating the check mode description.
- iam_account_alias - O(name) as a 12-digit number now fails before any AWS call when O(state=present), in check mode too. AWS documents that an account alias cannot be a 12-digit number and rejects every one with C(EntityAlreadyExists), while the module's own name check accepted it and check mode predicted success.
- iam_account_alias - report ``changed=false`` when ``state=absent`` finds that the alias was deleted elsewhere.
- iam_oidc_provider - O(tags) keys and values may now contain only letters, numbers, spaces, C(_), C(.), C(:), C(/), C(=), C(+), C(-), and C(@), the characters IAM accepts. Other characters now fail before any change, in check mode too. Previously check mode reported success, and an update changed the client IDs, thumbprints, and old tags before IAM rejected the tags.
- iam_oidc_provider - ``state=absent`` now deletes only the provider with the exact URL and leaves providers whose URL differs only in a trailing slash or host case alone, so a second run reports no change. Before, each run deleted another such provider.
- iam_oidc_provider - a new provider is now created with O(url) exactly as given, apart from a lower-case C(https://) prefix. The module used to strip a trailing slash and lower-case the host, so C(https://sts.windows.net/<tenant>/) created C(sts.windows.net/<tenant>), which AWS STS never uses for tokens whose C(iss) ends in a slash (it matches the issuer exactly), while every rerun reported no change. Lookups still ignore a trailing slash and host case, so an existing provider created by earlier versions keeps being managed; delete it to recreate it with the exact URL.
- iam_oidc_provider - after adding or removing client IDs, return ``client_id_list`` in the order IAM keeps it, the remaining client IDs in their existing order followed by the added ones, instead of the sorted requested list, in both check mode and a real run.
- iam_oidc_provider - check every write before the first change, and report ``changed`` when a read, client ID, thumbprint, or tag failure follows a successful change.
- iam_oidc_provider - check the resulting tag count against the 50-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of updating client IDs or thumbprints and then failing on the tag call when ``purge_tags=false`` would exceed the limit.
- iam_oidc_provider - document that the provider ARN and unspecified lists are not returned when check mode predicts a create.
- iam_oidc_provider - fail before any write when ``tags`` sets a key beginning with ``aws:`` on an existing provider, in any letter case, which IAM rejects after the client ID, thumbprint, and tag removal writes of the same run.
- iam_oidc_provider - in check mode, return ``client_id_list`` and ``tags`` for a provider that would be created as empty when ``client_id_list`` or ``tags`` is omitted, as IAM reports a new provider, and use the same shape when a just-created provider cannot be read back yet.
- iam_oidc_provider - in check mode, return an existing provider's URL, client IDs, and thumbprints as AWS stores them when only tags would change, as a real run does, instead of the normalized requested values.
- iam_oidc_provider - report ``changed=false`` when ``state=absent`` finds that the provider was deleted elsewhere.
- iam_oidc_provider - when two existing providers differ only in a trailing slash or host case, the provider whose URL equals O(url) exactly is now managed. IAM keeps both forms as separate providers and lists the slash-less one first, so C(url=https://sts.windows.net/<tenant>/) updated, returned and deleted the slash-less provider that AWS STS never uses for that issuer.
- iam_oidc_provider - when updating a provider, return a client ID or thumbprint list that the run does not change as IAM keeps it, including its order, instead of the sorted requested list.
- iam_oidc_provider - with O(state=present), a O(url) whose host is whitespace-only, such as C(https:// ), now fails with "url must identify an OIDC provider host" before any AWS call, in check mode too, as an empty host already did. Check mode predicted a new provider that IAM rejects on create.
- iam_oidc_provider and iam_oidc_provider_info - accept a provider without client IDs or thumbprints when AWS omits the lists, and validate provider tags with the shared tag list helper.
- iam_oidc_provider, iam_oidc_provider_info - document ``url`` as the provider URL as IAM stores it, which keeps the case and any trailing slash of the URL the provider was created with, instead of a normalized URL.
- iam_oidc_provider_info - document that ``url`` matches the host case-insensitively.
- iam_oidc_provider_info - when two providers differ only in a trailing slash or host case, O(url) now returns the provider whose URL equals it exactly instead of the first one listed.
- iam_policy role - removing an inline policy now succeeds when the user, group or role that owns it does not exist.
- iam_policy_info - accept any ``path_prefix`` allowed by the IAM API, such as ``/aws-serv``, instead of requiring it to end with a slash.
- iam_policy_info - describe ``policy_names`` as all inline policy names when ``policy_name`` is omitted.
- iam_policy_info - drop an inline policy deleted between listing and reading it from ``all_policy_names`` and ``policy_names``, so the names match the returned ``policies``.
- kms_key_info role - omit ``filters`` when ``kms_key_info_filters`` is empty, so the ``kms_key_info_alias`` and ``kms_key_info_key_id`` inputs no longer fail because ``filters`` was always passed.
- lambda_event role - wait until the event source mappings of each function stop changing state. Before, the role returned while a new mapping was still ``Creating``, and an immediate second run failed with ``ResourceInUseException`` because ``amazon.aws.lambda_event`` tried to enable it.
- module_utils.tags - do not count C(aws:) prefixed keys in a module's C(tags) option against its tag limit, because AWS does not count AWS-reserved tags against the per-resource limit.
- notifications_contacts - O(tags) keys and values may now contain only letters, numbers, spaces, C(_), C(.), C(:), C(/), C(=), C(+), C(-), and C(@), the characters AWS Notifications Contacts accepts. Other characters now fail before any AWS call, in check mode too. Previously check mode predicted success, and a real run on an existing contact removed its purged tags before AWS rejected the new ones.
- notifications_contacts - check the read-back and tag writes before the first change, and report ``changed`` when a read or tag failure follows a successful create or untag.
- notifications_contacts - check the resulting tag count against the 200-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of predicting a change in check mode and then failing on the tag call when ``purge_tags=false`` would exceed the limit.
- notifications_contacts - fail before any write when ``tags`` sets a key beginning with ``aws:`` on an existing contact, in any letter case, which AWS rejects after a tag removal of the same run.
- notifications_contacts - fail with a parameter error instead of a Python traceback when ``name`` is explicitly null with ``state=present``.
- notifications_contacts - in check mode, a predicted contact creation now returns the C(inactive) C(status) that AWS gives a new contact, as a real run does. A real run that cannot read the new contact back also returns it.
- notifications_contacts - limit ``tags`` to 50 entries, the limit AWS enforces on a contact, instead of 200.
- notifications_contacts - reject a ``name`` whose only letters or digits are non-ASCII, such as ``山田``, before any AWS call, because AWS accepts only ASCII letters and digits for the required word character. Check mode no longer predicts a create that CreateEmailContact rejects.
- notifications_contacts - report ``changed=false`` when the contact is already gone at deletion.
- notifications_contacts - retry ``ConflictException`` only when deleting a contact instead of on every call, so a contact creation conflict is reported without a long backoff.
- notifications_contacts and notifications_contacts_info - validate listed contact tags with a shared helper.
- notifications_contacts, notifications_contacts_info, notifications_hub, notifications_hub_info - document that the modules require botocore 1.35.67 or later, the first release with the AWS User Notifications and User Notifications Contacts services.
- notifications_contacts_info - drop a contact deleted while its tags are listed. ListTagsForResource reports such a contact with C(NotFoundException) rather than C(ResourceNotFoundException), so the module failed instead.
- notifications_contacts_info - use a well-formed contact ARN in the example; the previous example ARN made ``GetEmailContact`` fail with ``ValidationException``. Document that only a well-formed ARN that does not exist results in an empty list.
- notifications_hub - accept any non-empty hub status instead of failing on a status the module does not know, treating an unknown status as an existing hub that is not ``ACTIVE``.
- notifications_hub - accept region names with a prefix of up to four letters, such as ``eusc-de-east-1``, matching the AWS User Notifications region pattern.
- notifications_hub - fail immediately without changes, including in check mode, when ``state=absent`` targets the last ``ACTIVE`` hub, which AWS does not allow to be deregistered.
- notifications_hub - in check mode, a predicted hub registration now returns C(status_summary) with the C(ACTIVE) status and empty reason that RegisterNotificationHub returns, as a real run does.
- notifications_hub - read ``region`` from the ``AWS_REGION`` or ``AWS_DEFAULT_REGION`` environment variable when it is not set, as for other AWS modules.
- notifications_hub - report ``changed=false`` when the hub is already gone at deregistration.
- notifications_hub - report ``changed`` when AWS returns an invalid hub after registering it.
- notifications_hub - retry ``ConflictException`` only when registering a hub instead of on every call, so a deregistration conflict is reported without a long backoff.
- notifications_hub_info - accept any non-empty hub status instead of failing on a status the module does not know.
- notifications_hub_info - document that the ``region`` option is ignored.
- pinpoint_sms_voice_phone_number - O(tags) keys and values may now contain only letters, numbers, spaces, C(_), C(.), C(:), C(/), C(=), C(+), C(-), and C(@), the characters Pinpoint SMS Voice V2 accepts. Other characters now fail before any AWS call, in check mode too. Previously check mode predicted success, and a real run on an existing number applied its setting updates and removed its purged tags before AWS rejected the new ones.
- pinpoint_sms_voice_phone_number - ``deletion_protection_enabled`` no longer defaults to ``false``; omitting it leaves an existing number unchanged and uses the AWS default when requesting a number.
- pinpoint_sms_voice_phone_number - ``state=absent`` now fails without changes, including in check mode, when the number is the last phone number in its pool, and names the pool to delete with ``linuxhq.aws.pinpoint_sms_voice_phone_pool`` first; a ``LAST_PHONE_NUMBER`` conflict from AWS reports the same message.
- pinpoint_sms_voice_phone_number - accept a phone number ARN in O(phone_number_id) instead of failing with "AWS returned the wrong Pinpoint SMS Voice V2 phone number", because AWS describes the number by ARN but returns its ID.
- pinpoint_sms_voice_phone_number - allow releasing a phone number that shares its pool with a sender ID, and refuse only when the number is the pool's sole origination identity, because AWS accepts the former.
- pinpoint_sms_voice_phone_number - check every release and tag write before the first change, and report ``changed`` when a wait, read, or tag failure follows a successful request, update, or disassociation.
- pinpoint_sms_voice_phone_number - check mode now predicts C(ACTIVE) for an existing number that is not C(ACTIVE) when a real run waits for it, with O(wait=true) or any change, instead of the observed status.
- pinpoint_sms_voice_phone_number - check mode now predicts a newly requested number as a real run returns it, with C(status) V(ACTIVE) when O(wait=true) or V(PENDING) when O(wait=false), and with the settings AWS gives a new number when the request omits them, C(deletion_protection_enabled) and C(international_sending_enabled) false (the latter only where the installed botocore models it). Without O(pool_id) it also predicts C(two_way_enabled) and C(self_managed_opt_outs_enabled) false and C(opt_out_list_name) C(Default); a number requested into a pool takes those from the pool, so they are not predicted there.
- pinpoint_sms_voice_phone_number - check mode now runs the SDK capability checks for the request and update it predicts, so it fails where the real run fails, for example with ``international_sending_enabled`` on botocore older than 1.40.14.
- pinpoint_sms_voice_phone_number - check that the SDK supports describing phone numbers by ``PhoneNumberIds`` before searching, since the later waits and re-reads describe by ID.
- pinpoint_sms_voice_phone_number - check the resulting tag count against the 200-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of updating settings and then failing on the tag call when ``purge_tags=false`` would exceed the limit.
- pinpoint_sms_voice_phone_number - derive the check-mode ``state=absent`` result from the installed ``ReleasePhoneNumber`` response model, so it no longer returns ``pricing_tier`` that the real run does not.
- pinpoint_sms_voice_phone_number - document that the ``tags`` return value is returned only when ``tags`` is provided with ``state=present``.
- pinpoint_sms_voice_phone_number - document the ``messaging_limits``, ``two_way_channel_arn``, and ``two_way_channel_role`` fields of the returned ``phone_number``, and that ``messaging_limits`` map keys are returned in snake_case.
- pinpoint_sms_voice_phone_number - fail before any change, including in check mode, when ``deletion_protection_enabled``, ``international_sending_enabled``, or ``opt_out_list_name`` would change on a number associated with a pool, since AWS rejects ``UpdatePhoneNumber`` for pooled numbers.
- pinpoint_sms_voice_phone_number - fail before any write when ``tags`` sets a key beginning with ``aws:`` on an existing number, in any letter case, which AWS rejects after the settings and tag removal writes of the same run.
- pinpoint_sms_voice_phone_number - fail immediately when the phone number is released while waiting for it to become active instead of waiting until ``wait_timeout``.
- pinpoint_sms_voice_phone_number - list the tags of a matched phone number once instead of up to three times.
- pinpoint_sms_voice_phone_number - match an existing phone number when ``registration_id`` is given as an ARN instead of requesting a new number on every run, or failing when ``phone_number_id`` is set.
- pinpoint_sms_voice_phone_number - match existing numbers only on attributes fixed by ``RequestPhoneNumber`` and update ``deletion_protection_enabled``, ``international_sending_enabled``, and ``opt_out_list_name`` in place with ``UpdatePhoneNumber``, instead of requesting another phone number or failing when those settings differ.
- pinpoint_sms_voice_phone_number - name the phone number when AWS returns no phone number ARN for tagging.
- pinpoint_sms_voice_phone_number - project the ``OptOutListName`` name rather than the supplied ARN in check mode, matching the value returned after a real update.
- pinpoint_sms_voice_phone_number - report ``changed=false`` when the phone number is released elsewhere before this run disassociates it or disables deletion protection.
- pinpoint_sms_voice_phone_number - report the module's not-found message when ``phone_number_id`` does not exist with ``state=present``, instead of a generic describe failure.
- pinpoint_sms_voice_phone_number - return the pool ID, registration ID, and opt-out list name rather than the requested ARNs when check mode predicts a new phone number.
- pinpoint_sms_voice_phone_number - skip a candidate phone number released elsewhere before its tags are listed instead of failing while matching existing phone numbers by ``Name`` tag.
- pinpoint_sms_voice_phone_number - wait for a matched number that is ``PENDING``, ``ASSOCIATING``, or ``DISASSOCIATING`` to become ``ACTIVE`` before updating its settings or tags, even when ``wait=false``.
- pinpoint_sms_voice_phone_number - wait for and update a phone number given by ARN using that ARN, which AWS requires for a shared phone number.
- pinpoint_sms_voice_phone_number - wait for the number to become active after removing it from its pool and before disabling deletion protection or releasing it.
- pinpoint_sms_voice_phone_number - when RequestPhoneNumber answers a reused ``client_token`` with a number that still exists but no longer matches the requested attributes, ``pool_id``, or ``Name`` tag, the module now fails with ``changed=false`` and names the token. Before, it reported a new number on every run without converging the existing one.
- pinpoint_sms_voice_phone_number - when RequestPhoneNumber answers a reused ``client_token`` with a number that was since released, the module now fails with ``changed=false`` and names the token. Before, it reported a new PENDING number that AWS no longer has, or waited for it until ``wait_timeout``. The example no longer uses a fixed token.
- pinpoint_sms_voice_phone_number - with O(state=absent), check mode now returns the number as the ReleasePhoneNumber response does, C(DELETED) and without C(deletion_protection_enabled), C(international_sending_enabled), C(messaging_limits), or C(pool_id), instead of the described number.
- pinpoint_sms_voice_phone_number - with O(state=absent), send the phone number's ``IsoCountryCode`` when disassociating it from its pool. AWS rejects DisassociateOriginationIdentity for a phone number without it, and older botocore requires it, so releasing a phone number that was in an existing pool failed.
- pinpoint_sms_voice_phone_number - with O(state=present), an empty or blank O(registration_id) or O(opt_out_list_name) now fails before any AWS call. AWS rejects both, so check mode no longer predicts a request or an update that a real run can never make.
- pinpoint_sms_voice_phone_number - with O(state=present), an explicit null O(iso_country_code) now fails with the message ansible-core gives when the option is omitted, before any AWS call and in check mode too. ansible-core's required_if check counts only supplied keys, so the null passed it and the module failed with a Python traceback.
- pinpoint_sms_voice_phone_number - with O(state=present), fail before any AWS call when O(pool_id) is empty, which AWS rejects, instead of predicting a new phone number request in check mode.
- pinpoint_sms_voice_phone_number - with ``state=absent``, exit with ``changed=false`` when the number is released elsewhere while waiting for it to become active, instead of trying to disassociate, update, or release it.
- pinpoint_sms_voice_phone_number, pinpoint_sms_voice_phone_pool - document that ``state=present`` without ``phone_number_id`` or ``pool_id`` requires botocore 1.35.26 or later, because the search for an existing number or pool sends the ``Owner`` parameter.
- pinpoint_sms_voice_phone_number_info - describe a phone number given as both an ID and an ARN only once.
- pinpoint_sms_voice_phone_number_info - document that ``phone_number_ids`` accepts IDs or ARNs, and that an ARN is required for a phone number shared from another account.
- pinpoint_sms_voice_phone_number_info - document the ``messaging_limits``, ``two_way_channel_arn``, and ``two_way_channel_role`` fields of the returned ``phone_numbers``, and that ``messaging_limits`` map keys are returned in snake_case.
- pinpoint_sms_voice_phone_number_info - fail with a clear message when AWS returns malformed phone number data for a ``phone_number_ids`` lookup, instead of raising a Python error.
- pinpoint_sms_voice_phone_number_info - omit ``phone_number_ids`` entries that do not exist instead of failing, and still return the IDs that do exist.
- pinpoint_sms_voice_phone_number_info, pinpoint_sms_voice_phone_pool_info - document that ``owner``, and every query without ``phone_number_ids`` or ``pool_ids``, requires botocore 1.35.26 or later.
- pinpoint_sms_voice_phone_number_info, pinpoint_sms_voice_phone_pool_info, and pinpoint_sms_voice_sender_id_info - accept more than five entries in O(phone_number_ids), O(pool_ids), and O(sender_ids); each entry is described in its own request, so six or more valid entries were refused for no reason.
- pinpoint_sms_voice_phone_pool - O(tags) keys and values, and O(name), which is used as the C(Name) tag, may now contain only letters, numbers, spaces, C(_), C(.), C(:), C(/), C(=), C(+), C(-), and C(@), the characters Pinpoint SMS Voice V2 accepts. Other characters now fail before any AWS call, in check mode too. Previously check mode predicted success, and a real run on an existing pool applied its setting updates and removed its purged tags before AWS rejected the new ones.
- pinpoint_sms_voice_phone_pool - ``deletion_protection_enabled`` no longer defaults to ``false``; omitting it leaves deletion protection unchanged on an existing pool instead of disabling it, and uses the AWS default when creating a pool.
- pinpoint_sms_voice_phone_pool - a sender ID ``origination_identity`` now matches a pool's identity in any letter case, as ``pinpoint_sms_voice_sender_id`` matches sender IDs. AWS treats sender IDs without letter case and puts them in their ARNs in uppercase, so before, a sender ID given in another case than the pool holds created another pool on every run.
- pinpoint_sms_voice_phone_pool - check mode now predicts C(ACTIVE) for an existing pool that is not C(ACTIVE) when a real run waits for it, with O(wait=true) or any change, instead of the observed status.
- pinpoint_sms_voice_phone_pool - check mode now predicts C(shared_routes_enabled) false for a new pool, as a real create returns it. A new pool inherits its other settings from the origination identity, but not shared routes.
- pinpoint_sms_voice_phone_pool - check that the SDK supports describing pools by ``PoolIds`` before searching, since the later waits and re-reads describe by ID.
- pinpoint_sms_voice_phone_pool - check the resulting tag count, including the ``Name`` tag, against the 200-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of updating the pool and then failing on the tag call when ``purge_tags=false`` would exceed the limit.
- pinpoint_sms_voice_phone_pool - creating a pool without ``iso_country_code`` now fails before any change, including in check mode, with botocore older than 1.42.80, which requires the country; the documented minimum is enforced.
- pinpoint_sms_voice_phone_pool - document in the ``wait`` option that, even when ``wait=false``, the module waits for an updated pool to become ``ACTIVE`` before changing its tags.
- pinpoint_sms_voice_phone_pool - document that the ``pool_id`` and ``pool.pool_id`` return values are omitted for a pool predicted in check mode.
- pinpoint_sms_voice_phone_pool - document the ``two_way_channel_arn`` and ``two_way_channel_role`` fields of the returned ``pool``.
- pinpoint_sms_voice_phone_pool - fail before any change, including in check mode, when ``origination_identity`` already belongs to a pool with a different ``Name`` tag, naming that pool and suggesting ``pool_id``, instead of calling ``CreatePool``.
- pinpoint_sms_voice_phone_pool - fail before any write when ``tags`` sets a key beginning with ``aws:`` on an existing pool, in any letter case, which AWS rejects after the pool and tag removal writes of the same run.
- pinpoint_sms_voice_phone_pool - fail immediately when the pool is deleted while waiting for it to become active instead of waiting until ``wait_timeout``.
- pinpoint_sms_voice_phone_pool - in check mode, predict a new pool's ``status`` as ``CREATING`` with O(wait=false), the CreatePool status a real run returns, and as ``ACTIVE`` only with O(wait=true).
- pinpoint_sms_voice_phone_pool - list origination identities with the pool ARN when AWS returns one, as AWS requires for shared pools.
- pinpoint_sms_voice_phone_pool - name the pool and the reason (AWS returned no pool ARN) when tags cannot be changed. Before, the failure said only that the pool could not be tagged.
- pinpoint_sms_voice_phone_pool - report ``changed=false`` when the pool is deleted elsewhere before this run disables deletion protection.
- pinpoint_sms_voice_phone_pool - report ``changed`` when a wait, read, or tag failure follows a successful create or update, or deletion fails after deletion protection was disabled.
- pinpoint_sms_voice_phone_pool - return a sender ID ARN's sender ID, ARN, and country in the predicted ``pool.origination_identities`` as AWS returns them.
- pinpoint_sms_voice_phone_pool - return the phone number ID and ARN in ``origination_identities`` for a new pool created from a phone number ARN without waiting or in check mode, as AWS lists them.
- pinpoint_sms_voice_phone_pool - skip a pool that another actor deletes while the module searches pools by O(origination_identity), instead of failing when listing that pool's origination identities or tags.
- pinpoint_sms_voice_phone_pool - treat a pool given by ``pool_id`` that is being deleted as missing, so ``state=present`` fails with the same message whether or not ``wait`` is set.
- pinpoint_sms_voice_phone_pool - wait for, update, and re-read a pool given by ARN using that ARN, which AWS requires for a shared pool.
- pinpoint_sms_voice_phone_pool - when CreatePool answers a reused ``client_token`` with a pool that still exists but no longer holds ``origination_identity`` or has another ``Name`` tag, the module now fails with ``changed=false`` and names the token. Before, it reported a new pool on every run without converging the existing one.
- pinpoint_sms_voice_phone_pool - when CreatePool answers a reused ``client_token`` with a pool that was since deleted, the module now fails with ``changed=false`` and names the token. Before, it reported a new pool that AWS no longer has, or waited for it until ``wait_timeout``.
- pinpoint_sms_voice_phone_pool - with O(state=absent), check mode now returns the pool as the DeletePool response does, C(DELETING) and without C(deletion_protection_enabled), instead of the described pool.
- pinpoint_sms_voice_phone_pool - with O(state=absent), fail without changes, including in check mode, when the pool has deletion protection enabled and a notify configuration uses it as its default pool, and name those notify configurations. Before, the module disabled deletion protection and then AWS refused to delete the pool (C(POOL_ASSOCIATED_TO_NOTIFY_CONFIGURATION)), leaving it unprotected. The check requires botocore 1.42.80 or later and is skipped with older botocore.
- pinpoint_sms_voice_phone_pool - with O(state=present) and no O(pool_id), fail before any AWS call when O(origination_identity) is empty, blank, or null, which AWS rejects, instead of predicting a new pool in check mode.
- pinpoint_sms_voice_phone_pool - with O(state=present), fail before creating a pool from a phone number ID or ARN when O(iso_country_code) is omitted, which AWS rejects, instead of predicting the new pool in check mode.
- pinpoint_sms_voice_phone_pool - with ``state=absent``, exit with ``changed=false`` when the pool is deleted elsewhere while waiting for it to become active, instead of reporting a change or trying to update or delete it.
- pinpoint_sms_voice_phone_pool - without ``pool_id``, a phone number that already belongs to a pool with a different ``message_type`` or country now fails with the module's clear conflict message, including in check mode, instead of predicting a create that AWS rejects.
- pinpoint_sms_voice_phone_pool - without ``pool_id``, a sender ID that already belongs to another pool no longer fails as a conflict, because a sender ID can belong to several pools; a new pool is created instead.
- pinpoint_sms_voice_phone_pool, pinpoint_sms_voice_phone_pool_associate - document that omitting ``iso_country_code`` when the module creates a pool, associates an origination identity, or disassociates one that is not a phone number requires botocore 1.42.80 or later; older releases require ``IsoCountryCode``.
- pinpoint_sms_voice_phone_pool_associate - ``state=absent`` now fails without changes, including in check mode, when the origination identity is the last phone number in the pool, and names the pool to delete with ``linuxhq.aws.pinpoint_sms_voice_phone_pool`` first; a ``LAST_PHONE_NUMBER`` conflict from AWS reports the same message.
- pinpoint_sms_voice_phone_pool_associate - a sender ID ``origination_identity`` now matches an association in any letter case, so a sender ID given in another case than the pool holds is no longer associated again on every run or reported absent while it is associated. Check mode predicts a new sender ID association in uppercase, as AWS returns it.
- pinpoint_sms_voice_phone_pool_associate - allow disassociating a phone number while a sender ID remains in the pool, because AWS accepts it.
- pinpoint_sms_voice_phone_pool_associate - associating, or disassociating, an origination identity without ``iso_country_code`` now fails before any change, including in check mode, with botocore older than 1.42.80, which requires the country; the documented minimum is enforced.
- pinpoint_sms_voice_phone_pool_associate - describe a pool given by ARN using that ARN before refusing to disassociate its last phone number, so a shared pool is no longer mistaken for a deleted pool.
- pinpoint_sms_voice_phone_pool_associate - do not send O(client_token) to DisassociateOriginationIdentity with O(state=absent). AWS answered a disassociation that reused a token with the earlier result, even after the origination identity was associated again, so the module reported a change while the identity stayed in the pool.
- pinpoint_sms_voice_phone_pool_associate - fail with a clear message, including in check mode, when ``pool_id`` does not exist and ``state=present``.
- pinpoint_sms_voice_phone_pool_associate - in check mode, predict ``association.origination_identity`` as the phone number ID and ``association.origination_identity_arn`` as the ARN when ``origination_identity`` is a phone number ARN, as AWS returns them, instead of the ARN as given.
- pinpoint_sms_voice_phone_pool_associate - in check mode, return ``association.pool_arn`` for a new association from the pool ARN that ListPoolOriginationIdentities reports, as the unchanged and real runs return it.
- pinpoint_sms_voice_phone_pool_associate - predict a sender ID ARN's association as AWS returns it, with the sender ID in ``origination_identity`` and the ARN in ``origination_identity_arn``.
- pinpoint_sms_voice_phone_pool_associate - refuse to disassociate a pool's sole origination identity in every mode, including a sender ID, with wording that does not call a sender ID a phone number.
- pinpoint_sms_voice_phone_pool_associate - report ``changed=false`` instead of failing when ``state=absent`` removes the last phone number of a pool that is being deleted, as ``pinpoint_sms_voice_phone_number`` does.
- pinpoint_sms_voice_phone_pool_associate - report ``changed=false`` when the association is removed elsewhere before this run disassociates it, and document that ``association`` is empty when nothing is associated.
- pinpoint_sms_voice_phone_pool_associate - report ``changed`` when AWS returns an invalid association after associating or disassociating.
- pinpoint_sms_voice_phone_pool_associate - return ``association.pool_id`` and ``association.pool_arn`` when the association already exists, as when it is created.
- pinpoint_sms_voice_phone_pool_associate - return the pool ID rather than the requested ARN when check mode predicts a new association.
- pinpoint_sms_voice_phone_pool_associate - when AssociateOriginationIdentity answers a reused ``client_token`` with the earlier association of an identity that was since disassociated, the module now fails with ``changed=false`` and names the token. Before, it reported the identity as associated although AWS did not associate it again, and every rerun did the same.
- pinpoint_sms_voice_phone_pool_associate - with O(state=absent) and no O(iso_country_code), send the country that ListPoolOriginationIdentities lists for a phone number when disassociating it. AWS rejects DisassociateOriginationIdentity for a phone number without it, and older botocore requires it, so the run always failed while check mode predicted the removal. Sender IDs are unchanged.
- pinpoint_sms_voice_phone_pool_associate - with O(state=absent), check mode now returns the association as the DisassociateOriginationIdentity response does, without C(number_capabilities) and C(phone_number), instead of the listed association.
- pinpoint_sms_voice_phone_pool_associate - with O(state=present), fail before any AWS call when O(origination_identity) is empty or blank, which AWS rejects, instead of predicting a new association in check mode.
- pinpoint_sms_voice_phone_pool_associate - with O(state=present), fail before associating a phone number ID or ARN that is not already in the pool when O(iso_country_code) is omitted, which AWS rejects, instead of predicting the association in check mode.
- pinpoint_sms_voice_phone_pool_associate role - read ``client_token`` from each ``associations[]`` item and document it, so each association request can use its own token. The role no longer reads the undocumented pool-level ``client_token`` key, which it sent with every association of the pool, so a second association failed with a ``ConflictException`` for a reused token.
- pinpoint_sms_voice_phone_pool_info - describe a pool given as both an ID and an ARN only once.
- pinpoint_sms_voice_phone_pool_info - document that ``pool_ids`` accepts IDs or ARNs, and that an ARN is required for a pool shared from another account.
- pinpoint_sms_voice_phone_pool_info - document the ``two_way_channel_arn`` and ``two_way_channel_role`` fields of the returned ``pools``.
- pinpoint_sms_voice_phone_pool_info - fail with a clear message when AWS returns malformed pool data for a ``pool_ids`` lookup, instead of raising a Python error.
- pinpoint_sms_voice_phone_pool_info - list origination identities with the pool ARN when AWS returns one, as AWS requires for shared pools, so shared pools are no longer silently omitted from ``pools``.
- pinpoint_sms_voice_phone_pool_info - omit ``pool_ids`` entries that do not exist instead of failing, and still return the IDs that do exist.
- pinpoint_sms_voice_phone_pool_info - require the origination identity and tag operations only when pools are returned.
- pinpoint_sms_voice_sender_id - for an existing sender ID, reject only C(aws:) tag keys the module would write, as pinpoint_sms_voice_phone_number and pinpoint_sms_voice_phone_pool do, so a stored C(aws:) tag passed back with its stored value no longer fails. The check still runs before any change.
- pinpoint_sms_voice_sender_id - return ``message_types`` in upper case in check mode when updating or releasing a sender ID, as the real ``UpdateSenderId`` and ``ReleaseSenderId`` responses do, instead of the title case that ``DescribeSenderIds`` returns.
- pinpoint_sms_voice_sender_id - return the sender ID in upper case when check mode predicts a new sender ID, as ``RequestSenderId`` returns it, so a sender ID requested as ``Example`` is predicted as ``EXAMPLE``.
- rds_option_group_info role - pass ``rds_option_group_info_major_engine_version`` to the module as ``major_engine_version``. Before, the role passed it as ``engine_version``, which ``amazon.aws.rds_option_group_info`` rejects as an unsupported parameter.
- rds_subnet_group_info - describe the ``diff_mode`` attribute as returning no diff output.
- route53_delegation_set - O(state=absent) with an empty O(name) or one longer than 128 characters now reports the delegation set absent instead of failing before any AWS call.
- route53_delegation_set - explain that a name cannot be reused after its delegation set is deleted when Route53 reports ``DelegationSetAlreadyCreated``, instead of passing the bare AWS error through.
- route53_delegation_set - list more than one page of reusable delegation sets instead of failing with a repeated pagination marker.
- route53_delegation_set - report ``changed=false`` when AWS reports the reusable delegation set was already deleted after it was read.
- route53_delegation_set - report ``changed=true`` when listing reusable delegation sets fails after a create.
- route53_delegation_set - report ``changed`` when the created reusable delegation set cannot be read back.
- route53_delegation_set - use a delegation set that a concurrent run or a retried create made when Route53 reports C(DelegationSetAlreadyCreated), and only report the name as used by a deleted delegation set when no set with that caller reference is listed.
- route53_delegation_set_info - fail with a clear message instead of a traceback when ``id`` has no delegation set ID after its last ``/``, such as ``/delegationset/``.
- route53_delegation_set_info - list more than one page of reusable delegation sets instead of failing with a repeated pagination marker.
- route53_record role - removing a record now succeeds when its hosted zone does not exist.
- route53_resolver - ``ip_addresses`` entries that set the same ``ip`` or the same ``ipv6`` address (compared in canonical form) now fail as not unique before any change. Before, only fully identical entries were refused, so a repeated address in entries that differed in another field failed after earlier changes, on every run.
- route53_resolver - ``protocols`` and ``resolver_endpoint_type`` no longer default to ``Do53`` and ``IPV4``; omitting them leaves an existing endpoint unchanged instead of reverting DoH or dual-stack settings, and uses the AWS defaults when creating an endpoint.
- route53_resolver - a whitespace-only O(security_group_ids) entry or O(ip_addresses[].subnet_id) now fails the existing length checks before any AWS call, in check mode too, as an empty one already did. AWS reads these IDs as empty and refuses them, but check mode predicted success, and on an existing endpoint a real run first added the addresses requested before the blank subnet and then failed with them in place.
- route53_resolver - accept several subnet-only ``ip_addresses`` entries in the same subnet; entries must be unique only when they set ``ip`` or ``ipv6``.
- route53_resolver - allow protocol changes on inbound endpoints and fail before modifying the endpoint only when the protocols would change directly from only ``Do53`` to only ``DoH`` or ``DoH-FIPS``.
- route53_resolver - an entry that keeps the IPv4 or IPv6 address of a current endpoint address but changes the other one is now added after that current address is removed, because AWS refuses an address another address of the endpoint holds. When that removal would leave the endpoint with fewer than 2 addresses, which AWS refuses, the module fails before modifying the endpoint. Before, the addition was sent first and failed after earlier changes, on every run.
- route53_resolver - check mode now predicts C(dns64_enabled) and C(rni_enhanced_metrics_enabled) as V(false) for a new V(INBOUND_DELEGATION) endpoint, as AWS returns them on create.
- route53_resolver - check mode now predicts status ``OPERATIONAL`` when ``wait=true`` and the run updates the endpoint or its addresses, including the removal of failed addresses from an ``ACTION_NEEDED`` endpoint, as the real run returns.
- route53_resolver - check the resulting tag count against the 200-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of updating the endpoint and then failing on the tag call when ``purge_tags=false`` would exceed the limit.
- route53_resolver - do not wait for the endpoint to settle after an update with ``wait=false`` when the existing IP addresses already satisfy the requested subnet-only entries.
- route53_resolver - document every change that fails without modifying the endpoint, including ``resolver_endpoint_type`` changes to or from ``IPV6`` and direct ``Do53`` to ``DoH`` protocol switches on ``INBOUND`` endpoints.
- route53_resolver - document in the ``wait`` option the prerequisite waits that happen even when ``wait=false``, and that ``wait_delay`` and ``wait_timeout`` also apply to them.
- route53_resolver - document that ``arn``, ``host_vpc_id``, ``id``, ``ip_address_count``, and ``status`` in ``resolver_endpoint`` are not returned when check mode predicts creation.
- route53_resolver - document that ``resolver_endpoint.ip_addresses[].ip_id`` and ``status`` are absent after a create or IP address change that does not wait.
- route53_resolver - document that the IP address C(ip_id) and C(status) return values are also absent when check mode predicts a create or an IP address change.
- route53_resolver - explain that resolver rules may still use an endpoint when AWS rejects its deletion.
- route53_resolver - fail before any change, including in check mode, when an ``ip_addresses`` entry has an address family that the requested ``resolver_endpoint_type``, or the current type of an existing endpoint when it is omitted, cannot hold. AWS refuses an IPv6 address on an ``IPV4`` endpoint only after the protocol update and the earlier addresses were written.
- route53_resolver - fail before any write when ``tags`` sets a key beginning with ``aws:`` on an existing endpoint, in any letter case, which Route 53 Resolver rejects after the endpoint, address, and tag removal writes of the same run.
- route53_resolver - fail before modifying an endpoint when a change AWS does not support is requested, such as converting to or from ``IPV6`` or changing an inbound endpoint directly from only ``Do53`` to only ``DoH`` or ``DoH-FIPS``.
- route53_resolver - fail cleanly with ``changed=true`` instead of a traceback when the created endpoint is gone after waiting.
- route53_resolver - generate a unique creator request ID for each endpoint create instead of deriving it from the arguments, so re-creating a deleted endpoint with identical arguments is not rejected or replayed.
- route53_resolver - in check mode with O(wait=false), a O(protocols) or O(resolver_endpoint_type) update that no IP address change follows now predicts the C(UPDATING) status that UpdateResolverEndpoint returns.
- route53_resolver - in check mode with O(wait=false), an existing endpoint whose failed IP addresses would be removed while its other addresses already match now returns the requested IP addresses, as the real run does, instead of the listed addresses.
- route53_resolver - in check mode with O(wait=true), a conversion from C(DUALSTACK) to C(IPV4) now returns the IP addresses without their released IPv6 addresses, as the real run does after waiting.
- route53_resolver - in check mode with O(wait=true), an existing endpoint whose IP addresses change or include failed addresses now returns the C(ip_address_count) that the real run re-reads after the change.
- route53_resolver - in check mode, a predicted C(INBOUND) or C(OUTBOUND) endpoint creation now returns the disabled C(dns64_enabled), C(ipv6_internet_access_enabled), C(rni_enhanced_metrics_enabled), and C(target_name_server_metrics_enabled) settings that AWS returns for the direction, when the installed botocore models them.
- route53_resolver - in check mode, a predicted create with O(wait=true) and no O(tags) now returns an empty C(resolver_endpoint.tags), as a real run does.
- route53_resolver - in check mode, a predicted endpoint creation now returns C(ip_address_count) (the number of requested IP addresses) and C(status), C(OPERATIONAL) with O(wait=true) or C(CREATING) with O(wait=false), as the real run does.
- route53_resolver - in check mode, an endpoint that is still updating now returns the IP addresses and count of the settled endpoint without departing addresses or the IPv6 addresses of a conversion to C(IPV4), when the real run would wait for it to settle first.
- route53_resolver - in check mode, an existing endpoint's predicted result now keeps the security group IDs, direction, and unchanged protocols and endpoint type that AWS returned, as a real run does, instead of the sorted comparison values.
- route53_resolver - no longer require botocore 1.38.43 or later for O(direction=INBOUND_DELEGATION).
- route53_resolver - pair desired endpoint IP addresses with current ones using a maximum matching instead of a greedy one, so a valid pairing is always found.
- route53_resolver - pair the requested O(ip_addresses) with the current endpoint addresses the same way the configuration comparison does, so a subnet-only entry no longer causes the replacement of an address that another entry requests explicitly.
- route53_resolver - remove failed endpoint IP addresses that are no longer requested, so an endpoint in the ``ACTION_NEEDED`` status is repaired; check mode now predicts this change.
- route53_resolver - replace IP addresses that failed to create or lost their network interface, which also repairs endpoints in ``ACTION_NEEDED``, and ignore addresses that are already being removed.
- route53_resolver - report C(changed=false) and skip the wait when the endpoint is already gone at deletion.
- route53_resolver - report ``changed`` when a failure follows a successful create, update, IP address change, or delete, including an endpoint that needs action after an update.
- route53_resolver - report ``changed`` when listing addresses or tags, or tagging, fails after a successful create or update.
- route53_resolver - report waits that end in a failure state without calling them timeouts, and fail with the AWS status message when an endpoint still needs action after a run that waits.
- route53_resolver - send the requested IPv6 addresses with ``UpdateResolverEndpoint`` when converting an endpoint to dual-stack instead of replacing its IP addresses afterward.
- route53_resolver - share one ``wait_timeout`` budget across every wait in a run, including the waits before the module checks a changing or deleting endpoint again, so the total wait no longer exceeds ``wait_timeout``.
- route53_resolver - stop waiting as soon as an endpoint that should become operational starts deleting.
- route53_resolver - when a waited create, update, or IP address change leaves the endpoint C(ACTION_NEEDED), fail with C(changed=true), the endpoint's status message, and the endpoint with its IP addresses. Before, the module failed with only the waiter's generic terminal-state error, without the reason AWS gave.
- route53_resolver - when replacing IP addresses, an added address that fails (for example C(FAILED_CREATION)) now stops the run with C(changed=true), the address status, and its status message before later changes remove working addresses. Failed addresses that the run replaces are still repaired.
- route53_resolver - with O(wait=false), an IP address change now returns the endpoint from the last AssociateResolverEndpointIpAddress or DisassociateResolverEndpointIpAddress response, which is V(UPDATING) and still counts an address being removed, instead of the endpoint status and address count read before the change. Check mode predicts the same status and count.
- route53_resolver - with O(wait=true), a delete that Route 53 Resolver does not complete, leaving the endpoint C(OPERATIONAL) or C(ACTION_NEEDED), now fails with the endpoint status and status message instead of waiting until O(wait_timeout).
- route53_resolver - with O(wait=true), check mode now fails like a real run when an endpoint that needs no endpoint or address change, or only a tag change, has the status C(ACTION_NEEDED). Check mode previously reported success.
- route53_resolver role - pass ``protocols`` and ``resolver_endpoint_type`` only when the list item sets them.
- route53_resolver, route53_resolver_info - document the C(creator_request_id), C(dns64_enabled), C(ipv6_internet_access_enabled), C(modification_time), C(outpost_arn), C(preferred_instance_type), C(rni_enhanced_metrics_enabled), and C(target_name_server_metrics_enabled) endpoint return values and the C(creation_time), C(modification_time), and C(status_message) IP address return values.
- route53_resolver, route53_resolver_rule - O(tags) keys and values with characters other than letters, numbers, spaces, and C(_.:/=+-@), which Route 53 Resolver rejects, now fail before any AWS call, in check mode too. Previously check mode predicted success, and a real update applied its endpoint, address or rule changes and removed purged tags before the tag write was rejected.
- route53_resolver, route53_resolver_rule - document when ``wait_delay`` and ``wait_timeout`` apply regardless of ``wait``.
- route53_resolver, route53_resolver_rule, route53_resolver_rule_associate - in check mode, a resource that is still being created or updated now returns the settled status (C(OPERATIONAL) or C(COMPLETE)) when the real run would wait for it to settle first, that is with O(wait=true) or when a change is predicted.
- route53_resolver_info - document ``ip_addresses`` and ``tags`` as always returned.
- route53_resolver_info - document that the ``name`` of a returned endpoint is returned only when the endpoint has a name. AWS lists an endpoint created without a name without a ``Name`` field, so the module returns it without ``name``.
- route53_resolver_rule - a whitespace-only O(domain_name) or O(resolver_endpoint_id) now fails the existing length checks before any AWS call, in check mode too, as an empty one already did. AWS refuses these values when creating a rule, and when updating one it keeps the current endpoint for a whitespace-only O(resolver_endpoint_id), so the run and every rerun failed after the update, while check mode predicted success.
- route53_resolver_rule - check mode now predicts status ``COMPLETE`` when ``wait=true`` and the run updates the rule, as the real run returns. For a ``FAILED`` rule it no longer predicts the failure message.
- route53_resolver_rule - check the resulting tag count against the 200-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of updating the rule and then failing on the tag call when ``purge_tags=false`` would exceed the limit.
- route53_resolver_rule - document in the ``wait`` option the prerequisite waits that happen even when ``wait=false``, and that ``wait_delay`` and ``wait_timeout`` also apply to them.
- route53_resolver_rule - document that ``arn``, ``id``, ``owner_id``, ``share_status``, and ``status`` in ``resolver_rule`` are not returned when check mode predicts creation.
- route53_resolver_rule - document that updating a rule with botocore older than 1.35.38 removes the server name indication of its targets, because such a botocore cannot read the current value to keep it.
- route53_resolver_rule - explain that VPC associations must be removed when AWS rejects deleting a rule that is in use.
- route53_resolver_rule - fail before any write when ``tags`` sets a key beginning with ``aws:`` on an existing rule, in any letter case, which Route 53 Resolver rejects after the rule and tag removal writes of the same run.
- route53_resolver_rule - fail cleanly with ``changed=true`` instead of a traceback when the created rule is gone after waiting.
- route53_resolver_rule - fail with a clear message instead of an SDK parameter validation error when ``target_ips[].server_name_indication`` is set with botocore older than 1.35.38.
- route53_resolver_rule - fail with a clear message when a O(target_ips) entry sets neither O(target_ips[].ip) nor O(target_ips[].ipv6), for example an explicit null that ansible-core's C(required_one_of) accepts, instead of treating the entry as matching any current target, predicting a create, or sending a target without an address.
- route53_resolver_rule - fail without deleting a same-named ``SYSTEM``, ``RECURSIVE``, or ``DELEGATE`` rule with ``state=absent``; only ``FORWARD`` rules are managed.
- route53_resolver_rule - generate a unique creator request ID for each rule create instead of deriving it from the arguments, so re-creating a deleted rule with identical arguments is not rejected or replayed.
- route53_resolver_rule - ignore rules shared from other accounts and rules owned by Route 53 Resolver when looking up a rule by name.
- route53_resolver_rule - in check mode, a C(DoH) target without O(target_ips[].port) now predicts port C(443), which is the port AWS stores for it.
- route53_resolver_rule - in check mode, a predicted create now returns the domain name as AWS stores it, lowercased with a trailing dot, as a real run does.
- route53_resolver_rule - in check mode, a predicted create or update now returns the port C(53) and protocol C(Do53) that AWS stores for a target that omits them, as a real run does.
- route53_resolver_rule - in check mode, a predicted create with O(wait=true) and no O(tags) now returns an empty C(resolver_rule.tags), as a real run does.
- route53_resolver_rule - in check mode, a predicted rule creation now returns C(status=COMPLETE) and C(share_status=NOT_SHARED), as the real run does.
- route53_resolver_rule - in check mode, a predicted update of an existing rule now applies only the name, resolver endpoint ID, and target IPs that UpdateResolverRule changes, so the result keeps the domain name and rule type that AWS stored, as a real run does.
- route53_resolver_rule - keep the current port, protocol, and server name indication of a matched target when an update omits them, instead of letting AWS reset them to its defaults.
- route53_resolver_rule - pair desired target IPs with current ones using a maximum matching instead of a greedy one, so rules whose targets need a non-greedy pairing converge instead of reporting a change on every run and then failing because the updated rule does not match.
- route53_resolver_rule - reject duplicate ``target_ips`` entries instead of merging them.
- route53_resolver_rule - repair a rule in ``FAILED`` status by sending the desired configuration again, and fail with the AWS status message when a change leaves a rule ``FAILED``.
- route53_resolver_rule - report C(changed=false) and skip the wait when the rule is already gone at deletion.
- route53_resolver_rule - report ``changed`` when a failure follows a successful create, update, or delete, including a rule that ends in the ``FAILED`` status.
- route53_resolver_rule - report ``changed`` when listing or tagging fails after a successful create or update.
- route53_resolver_rule - report that ``rule_type`` cannot be changed instead of an incomplete rule error when a same-named ``SYSTEM``, ``RECURSIVE``, or ``DELEGATE`` rule exists with ``state=present``.
- route53_resolver_rule - report waits without calling every failure a timeout.
- route53_resolver_rule - require the botocore version that supports O(target_ips[].server_name_indication) only when O(state=present), so deleting a rule no longer fails on an older botocore.
- route53_resolver_rule - send ``domain_name`` and ``target_ips`` as supplied instead of the forms used for comparison, so omitted target ports and protocols are no longer sent as ``53`` and ``Do53`` and ``domain_name='.'`` is no longer sent empty.
- route53_resolver_rule - share one ``wait_timeout`` budget across every wait in a run, including the waits before the module checks a changing or deleting rule again, so the total wait no longer exceeds ``wait_timeout``.
- route53_resolver_rule - stop waiting for a rule to become complete once it starts deleting; waiting for deletion is unchanged.
- route53_resolver_rule - treat an empty O(target_ips[].server_name_indication) as no server name indication, which is how AWS stores it, so the rule converges instead of being updated and failing the post-update check on every run, an empty value clears a stored server name indication, and check mode no longer predicts an empty value.
- route53_resolver_rule - with O(state=present), an explicit null O(domain_name) or O(resolver_endpoint_id) now fails with the message ansible-core gives when the option is omitted, before any AWS call and in check mode too. ansible-core's required_if check counts only supplied keys, so the null passed it and the module failed with a Python traceback.
- route53_resolver_rule - with O(wait=true), a delete that leaves the rule C(FAILED) now fails with the rule status message instead of waiting until O(wait_timeout).
- route53_resolver_rule, route53_resolver_rule_info - document the C(creator_request_id) and C(modification_time) return values, and the C(delegation_record) return value of route53_resolver_rule_info.
- route53_resolver_rule_associate - document in the ``wait`` option the prerequisite waits that happen even when ``wait=false``, and that ``wait_delay`` and ``wait_timeout`` also apply to them.
- route53_resolver_rule_associate - in check mode, a predicted association creation or replacement now returns C(status), C(COMPLETE) with O(wait=true) or C(CREATING) with O(wait=false), as the real run does.
- route53_resolver_rule_associate - replace an association in ``FAILED`` status, keeping its name when ``name`` is omitted, and fail with the AWS status message when a new association fails.
- route53_resolver_rule_associate - report C(changed=false) and skip the wait when the association is already gone at disassociation.
- route53_resolver_rule_associate - report ``changed`` when a failure follows a successful association or disassociation, including an association that ends in the ``FAILED`` status.
- route53_resolver_rule_associate - report ``changed`` when the lookup after a successful association fails.
- route53_resolver_rule_associate - report waits without calling every failure a timeout.
- route53_resolver_rule_associate - share one ``wait_timeout`` budget across every wait in a run, including the waits before the module checks a changing or deleting association again, so the total wait no longer exceeds ``wait_timeout``.
- route53_resolver_rule_associate - stop waiting for an association to become complete once it starts deleting, and stop waiting for a deletion once the association fails; both waited for the full timeout.
- route53_resolver_rule_associate - with O(state=present), an empty or whitespace-only O(resolver_rule_id) or O(vpc_id) now fails before any AWS call, in check mode too. The association lookup matches nothing for a whitespace-only ID and AWS refuses to associate it, but check mode predicted a new association.
- route53_resolver_rule_associate role - raise ``route53_resolver_rule_associate_async`` to ``1200`` and ``route53_resolver_rule_associate_retries`` to ``400`` so renames, which wait for a deletion and a creation, are not stopped early.
- route53_resolver_rule_info - a rule that another account shares with this account through AWS RAM (C(share_status=SHARED_WITH_ME)) is now returned with empty C(tags) and without a C(ListTagsForResource) call. Only the account that created a Route 53 Resolver rule can see its tags, so the call could fail the module with "Unable to list tags for AWS Route53 Resolver rule", or drop the shared rule from C(resolver_rules) when AWS reported it as not found. Rules this account owns, including rules it shares with other accounts, still return their tags.
- route53_resolver_rule_info - document ``tags`` as always returned.
- route53_resolver_rule_info - include only VPCs with a ``COMPLETE`` or ``OVERRIDDEN`` association in ``vpc_ids``.
- route53_resolver_rule_info - no longer fails when Route 53 Resolver returns a rule target without an IPv4 or IPv6 address, which its API model allows.
- route53_resolver_rule_info - skip the tag lookup for AWS-owned rules such as the Internet Resolver rule, which cannot be tagged, and fail on other ``InvalidRequestException`` errors instead of returning empty tags.
- route53_zone_associate - a whitespace-only O(hosted_zone_id) (bare or after C(/hostedzone/)) or O(vpc_id) now fails before any AWS call, in check mode too and with either O(state), as an empty one already did. Check mode predicted an association with the blank VPC that AWS rejects in the real run, and O(state=absent) reported no change instead of failing.
- route53_zone_associate - accept every region AWS accepts for ``vpc_region``, such as ``eusc-de-east-1``.
- route53_zone_associate - document that ``hosted_zone_id`` is returned without the ``/hostedzone/`` prefix.
- route53_zone_associate - fail before associating a VPC with a hosted zone that does not exist or is public, including in check mode, instead of predicting a change that AWS rejects.
- route53_zone_associate - fail before removing the last VPC from a private hosted zone, including in check mode, and explain the AWS rejection.
- route53_zone_associate - manage associations with hosted zones owned by another AWS account by looking them up with ``ListHostedZonesByVPC`` when ``GetHostedZone`` is denied.
- route53_zone_associate - reject an empty or null ``hosted_zone_id`` or ``vpc_id`` before any AWS call instead of sending an empty ID to AWS, predicting a change in check mode, or reporting an empty VPC as already absent.
- route53_zone_associate - report ``changed=false`` and skip waiting when AWS reports the VPC association was already removed after it was read.
- route53_zone_associate - report ``changed`` when waiting for an association change fails.
- route53_zone_associate - retry ``PriorRequestNotComplete`` while another change to the hosted zone is in progress.
- s3_lifecycle role - removing a lifecycle rule now succeeds when its bucket does not exist.
- s3_website role - removing a website configuration now succeeds when its bucket does not exist.
- service_quota - document the ``global_quota`` and ``request_type`` request fields.
- service_quota - fail before any AWS call when ``context_id`` is an empty string, instead of treating it as omitted and requesting an account-level increase.
- service_quota - fail before requesting an increase for a quota that is not adjustable, including in check mode, instead of predicting a change that AWS rejects.
- service_quota - fail when AWS returns a quota for a different ``context_id``, matching ``service_quota_info``.
- service_quota - include the ``ErrorReason`` code and message Service Quotas returns with a quota that has no valid value in the failure message, so a missing permission on the owning service can be told apart from throttling or an outage.
- service_quota - predict ``quota_requested_at_level`` in check mode so the result matches a submitted request.
- service_quota - report ``changed`` when AWS returns an invalid response to a submitted increase request.
- service_quota - report a quota with neither an applied nor a default value as missing.
- service_quota - with ``context_id`` for a resource that has no applied value of its own, compare ``value`` with the quota that applies to every resource in the scope, or the AWS default quota, and request the increase for ``context_id`` instead of failing because the quota does not exist.
- service_quota_info - fail with C(context_id must not be empty) for an empty O(context_id), like service_quota, instead of returning the account-level quota.
- service_quota_info - with ``context_id`` for a resource that has no applied value of its own, return the quota that applies to every resource in the scope (``quota_context.context_id`` is ``*``), or the AWS default quota, instead of an empty ``quota``. ``quota`` is still empty when the quota has neither an applied nor a default value.
- service_quota_info role - leave quotas that do not exist out of ``_service_quota_info_list`` and ``_service_quota_info_dict``; a missing quota shifted the remaining keys onto the wrong quotas.
- ses_credential lookup - fail when ``aws_secret_access_key`` contains whitespace instead of returning an SMTP password that SES rejects; the error does not include the key.
- ses_credential lookup - fail when ``region`` is not a valid AWS region name instead of returning an SMTP password that SES rejects.
- ses_credential lookup - report an O(aws_secret_access_key) made only of whitespace as containing whitespace, instead of as empty.
- ses_identity role - DKIM CNAME records now point to the signing hosted zone that SES returns for each identity, instead of a domain derived from a fixed list of regions, which missed regions such as ap-southeast-4. An existing DKIM CNAME record that points elsewhere is replaced, and ``state=absent`` deletes the DKIM CNAME records whatever they point to. The role now requires botocore 1.42.8 or later, which returns the signing hosted zone.
- ses_identity role - removing an identity now succeeds when the hosted zone for its DNS records does not exist.
- ses_identity role - replace a DMARC or SPF TXT record that holds another value instead of failing with ``Record already exists with different value``, and delete the stored DMARC and SPF TXT records with ``state=absent`` whatever their value, as the DKIM record task does.
- ses_identity role - stop recreating the identity when ``state=absent``; the identity is read with ``ses_identity_info`` and deleted after its DNS records.
- ses_identity_dkim - document every returned DKIM attribute.
- ses_identity_dkim - for an identity with keys you supplied (``EXTERNAL`` signing attributes origin), the ``FAILED`` DKIM status warning now names the TXT record at ``<selector>._domainkey.<domain>`` instead of DKIM CNAME records.
- ses_identity_dkim - report ``changed`` when reading or updating DKIM signing fails after tokens were generated.
- ses_identity_dkim - treat the regional ``AWS_SES_<REGION>`` signing origins (deterministic Easy DKIM) as Easy DKIM so existing tokens are no longer regenerated, which broke published DKIM CNAME records.
- ses_identity_dkim - when check mode predicts new Easy DKIM tokens, predict the ``PENDING`` status AWS reports for them, and do not warn about the ``FAILED`` status of the keys they replace. Before, switching an identity with failed supplied keys to Easy DKIM in check mode kept ``FAILED`` and warned about DKIM CNAME records that did not exist yet.
- ses_identity_info - document every returned identity field.
- ses_identity_info - request SES verification tokens only for domain identities.
- ses_sandbox - an empty or blank O(additional_contact_email_addresses) entry now fails before any AWS call, in check mode too. AWS rejects it, but check mode predicted the submitted account details.
- ses_sandbox - keep the account's contact language and mail type when ``contact_language`` or ``mail_type`` is omitted, instead of reverting them to ``EN`` and ``TRANSACTIONAL``.
- ses_sandbox - keep the current additional contact email addresses when ``additional_contact_email_addresses`` is empty and other account details change, as documented.
- ses_sandbox - keep the stored ``use_case_description`` in the check mode result instead of the requested value, and document that ``review_details`` is not predicted in check mode.
- ses_sandbox - make ``use_case_description`` optional, as in the ``PutAccountDetails`` API, which deprecates it; ``website_url`` alone submits a request. The use case description is sent but not compared, because AWS does not return it as submitted.
- ses_sandbox - report ``changed`` when reading the account fails after the account details were submitted.
- ses_sandbox - send a blank ``website_url`` to AWS, which rejects it, instead of ignoring it or omitting ``WebsiteURL`` from the request.
- ses_sandbox - stop resubmitting a production access request with unchanged details on every run while it is pending, denied, or failed; a denied or failed request now produces a warning instead.
- ses_sandbox - treat review details that contain only a case ID and no status as an existing production access request, so check mode no longer predicts a change and unchanged details are not submitted again on every run.
- ses_sandbox and ses_sandbox_info - fail clearly when AWS returns an invalid account response.
- ses_sandbox role - skip the production access request whenever review details exist, including review details with only a case ID and no status, instead of only when a status is present.
- sns_sms_attributes - compare unset SMS attributes as empty strings so an empty string option converges.
- sns_sms_attributes - omit attributes cleared with an empty string from the check mode result, matching ``GetSMSAttributes`` after a real run.
- sns_sms_attributes - read the SMS attributes again after ``SetSMSAttributes`` instead of merging the requested values, and report ``changed=true`` when that read fails.
- sns_sms_attributes and sns_sms_attributes_info - retry the SNS ``Throttled`` error.
- sns_sms_attributes role - an empty string or zero in a role variable is now passed to the module, so an empty string clears the attribute, instead of being omitted.
- sns_sms_attributes role - pass a ``sns_sms_attributes_delivery_status_success_sampling_rate`` of ``0`` instead of omitting it; ``0`` logs only failed deliveries.
- sns_topic_attributes - document the topic attributes returned in ``attributes``.
- sns_topic_attributes - name the topic before the reason in the missing topic failure message.
- sns_topic_attributes - omit ``kms_master_key_id`` from the check mode result when ``kms_master_key_id=""`` disables encryption, matching the attributes AWS returns after a real run.
- sns_topic_attributes - read the topic attributes again after ``SetTopicAttributes`` and report ``changed=true`` when that read fails.
- sqs_queue_info - a queue owned by another account (O(queue_owner_aws_account_id)) is now returned without C(tags) instead of failing every run with "Unable to list AWS SQS queue tags". SQS does not apply cross-account permissions to C(ListQueueTags), so only the owner's account can read a queue's tags. When O(queue_owner_aws_account_id) is set, the module compares it with the caller's account from C(GetCallerIdentity) and still returns tags for the caller's own queue, or when the caller's account cannot be looked up.
- sqs_queue_info - document the queue attributes returned in ``queues``.
- sqs_queue_info role - tag every task with ``sqs_queue_info`` instead of ``sqs_queue``, so running with ``--tags sqs_queue_info`` gathers the queues before publishing them.
- ssm_association - O(tags) and the resulting association tags now accept at most 50 entries, the AWS limit per association, instead of 1000. More tags now fail before any change, in check mode too. Previously an update with 51 or more tags changed the association and removed the old tags before AWS rejected the new tags.
- ssm_association - O(tags) keys and values may now contain only letters, numbers, spaces, C(_), C(.), C(:), C(/), C(=), C(+), C(-), and C(@), the characters AWS accepts. Other characters now fail before any change, in check mode too. Previously check mode reported success, and an update changed the association and removed old tags before AWS rejected the tags.
- ssm_association - a check-mode create now predicts the C(association_version), C(document_version), C(apply_only_at_cron_interval), and C(overview) values that AWS returns for a new association.
- ssm_association - a check-mode switch from a cron schedule to another schedule now predicts C(apply_only_at_cron_interval=false), as AWS reports it after the update, instead of omitting it.
- ssm_association - after updating an association, wait up to 60 seconds for ``DescribeAssociation`` to return the new association version, so the result reflects the update and an immediate rerun reports no change instead of failing with ``InvalidAssociationVersion`` after reading the previous version.
- ssm_association - check the resulting tag count against the 1000-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of updating the association and then failing on the tag call when ``purge_tags=false`` would exceed the limit.
- ssm_association - describe the top-level ``name`` return value as the SSM document name, and document the ``values`` list of each returned association target.
- ssm_association - document that updating an association with a botocore older than 1.42.54 clears its ``AssociationDispatchAssumeRole``, because those versions do not model the field.
- ssm_association - document that updating an association with botocore older than 1.35.21 clears the ``ExcludeAccounts``, ``IncludeChildOrganizationUnits``, ``Targets``, ``TargetsMaxConcurrency``, and ``TargetsMaxErrors`` fields of its ``TargetLocations``.
- ssm_association - document the ``alarm_configuration``, ``apply_only_at_cron_interval``, ``association_dispatch_assume_role``, ``automation_target_parameter_name``, ``calendar_names``, ``compliance_severity``, ``duration``, ``instance_id``, ``last_successful_execution_date``, ``max_concurrency``, ``max_errors``, ``output_location``, ``schedule_offset``, ``status``, ``sync_compliance``, ``target_locations``, ``target_maps``, and ``triggered_alarms`` fields of the returned ``association``.
- ssm_association - drop the existing association's ``ApplyOnlyAtCronInterval``, ``ScheduleOffset``, and ``Duration`` from the update when ``schedule_expression`` is not a cron expression, instead of failing with a ``ValidationException`` when changing a cron schedule to a rate schedule.
- ssm_association - fail at once, naming the association, when it is deleted while waiting for its updated version instead of waiting until the timeout.
- ssm_association - fail before any write when ``tags`` sets a key beginning with ``aws:`` on an existing association, in any letter case, which AWS rejects after the association and tag removal writes of the same run.
- ssm_association - in check mode, predict the next association version for an update, as the real run returns it, instead of the current version.
- ssm_association - make ``schedule_expression`` and ``targets`` optional, as in the ``CreateAssociation`` API; an omitted option keeps the existing association's value.
- ssm_association - omit ``association.target_maps`` from the check mode prediction when ``targets`` replaces them, matching the update the module makes.
- ssm_association - omit empty lists copied from the current association, and omit ``TargetMaps`` when ``Targets`` is sent, so that ``UpdateAssociation`` no longer rejects the request.
- ssm_association - reject an empty ``targets`` list before calling AWS, which SSM does not accept.
- ssm_association - remove the leading parameter-name sentence from the module description; the ``parameters`` return value documents it.
- ssm_association - report ``changed`` when a failure follows a successful create, update, or tag change.
- ssm_association - return the association status names in ``association.overview.association_status_aggregated_count`` as AWS returns them, such as ``Success`` and ``InProgress``, instead of converting them to snake_case.
- ssm_association - when several associations match ``name`` and a supplied ``association_name``, the failure now names the association name instead of suggesting to set ``association_name``.
- ssm_association - with O(state=present), an empty or blank O(name), or a blank O(schedule_expression) or O(targets[].key), now fails before any AWS call, in check mode too. Previously check mode predicted a new or updated association that AWS refuses, and an empty O(name) failed only at the association lookup.
- ssm_association, ssm_association_info, ssm_document - name the resource consistently as an AWS Systems Manager association or document in tag listing failures.
- ssm_association_info - document ``overview`` and the ``values`` list of each target in the returned associations.
- ssm_association_info - document the ``association_name``, ``association_version``, ``document_version``, ``duration``, ``instance_id``, ``last_execution_date``, ``schedule_offset``, and ``target_maps`` return values.
- ssm_association_info - fail with a clear message when a filter has more than one value, because ``ListAssociations`` rejects a repeated filter key, instead of returning the raw AWS validation error.
- ssm_association_info - reject a filter with an empty list or a null value before calling ``ListAssociations``, instead of silently dropping the filter or sending the string ``None``.
- ssm_association_info - return the association status names in ``overview.association_status_aggregated_count`` as AWS returns them, such as ``Success`` and ``InProgress``, instead of converting them to snake_case.
- ssm_document - O(tags) and the resulting document tags now accept at most 50 entries, the AWS limit per document, instead of 1000. More tags now fail before any change, in check mode too. Previously a content update with 51 or more tags promoted the new version and removed the old tags before AWS rejected the new tags.
- ssm_document - O(tags) keys and values may now contain only letters, numbers, spaces, C(_), C(.), C(:), C(/), C(=), C(+), C(-), and C(@), the characters AWS accepts. Other characters now fail before any change, in check mode too. Previously check mode reported success, and a content update promoted the new version and removed old tags before AWS rejected the tags.
- ssm_document - a check-mode create now predicts C(document_version) C(1) and C(document_format) C(JSON), plus C(status) C(Active) when O(wait=true), as a real create returns them.
- ssm_document - check the resulting tag count against the 1000-tag limit before any change, ignoring ``aws:`` prefixed tags, instead of updating the document and then failing on the tag call when ``purge_tags=false`` would exceed the limit.
- ssm_document - compare a numbered ``document_version`` without updating it, and fail before any change when its content differs because AWS document versions are immutable; previously every run after the first update failed with ``InvalidDocumentVersion``.
- ssm_document - creating a document with an O(tags) key made only of whitespace (no-break spaces count as text) now fails before any AWS write, in check mode too, as AWS CreateDocument rejects such a key. Tagging an existing document still accepts it, as AddTagsToResource does.
- ssm_document - detect a content change between a boolean and a number, such as ``true`` and ``1``, which the comparison treated as equal; the document is now updated, and ``document_version=$DEFAULT`` no longer promotes a ``$LATEST`` version that differs only in that way.
- ssm_document - detect whether a document exists with ``DescribeDocument`` when ``state=absent``, so a ``TEXT`` format document, such as a ``ChangeCalendar`` document, can be deleted instead of failing with ``Invalid document format JSON``.
- ssm_document - document in the ``wait`` option the prerequisite waits that happen even when ``wait=false``, and that ``wait_delay`` and ``wait_timeout`` also apply to them.
- ssm_document - document the ``attachments_content``, ``created_date``, ``display_name``, ``requires``, ``review_status``, and ``version_name`` fields of the returned ``document``, and that a result built from the create or update response can contain other document description fields.
- ssm_document - explain that associations must be deleted when AWS rejects deleting a document that is in use.
- ssm_document - fail before any write when ``tags`` sets a key beginning with ``aws:`` on an existing document, in any letter case, which AWS rejects after the document, promotion, and tag removal writes of the same run.
- ssm_document - fail clearly before any change, including in check mode, when ``state=present`` names an existing ``TEXT`` format document, because the module manages only JSON-content documents.
- ssm_document - fail with a clear message naming the document and version when a numbered ``document_version`` does not exist, including before creating a missing document for a version other than ``1``, instead of creating the document and then failing on the next run with a raw ``InvalidDocumentVersion`` error.
- ssm_document - ignore ``document_version`` when ``state=absent`` and read the ``$LATEST`` version, so a missing numbered version no longer fails the deletion.
- ssm_document - in check mode, predict a content update as the real run returns it, the version after the latest one, Active, without the old version's name, status information, or creation date, instead of the version read before the update.
- ssm_document - keep the tags read before ``UpdateDocument`` instead of the tags in its response, so a content update reconciles and returns the tags actually applied.
- ssm_document - leave ``tags`` out of the result of a run that creates a document without ``tags``, as on later runs, instead of returning the empty tag list that ``CreateDocument`` includes in its response.
- ssm_document - report ``changed`` when a failure follows a successful create, update, promotion, tag change, or delete.
- ssm_document - share one ``wait_timeout`` budget across every wait in a run, so waiting out a deleting or transitional document and then a new version no longer reaches several times ``wait_timeout``.
- ssm_document - update a document that was being created or updated and ended in the ``Failed`` status when the requested content differs, instead of failing with the AWS status information.
- ssm_document - wait for a ``TEXT`` format document that is already being deleted and then create the requested document with ``state=present``, instead of failing because the existing document is ``TEXT`` format.
- ssm_document - wait for a created or updated document version to become active before promoting it, fail with the AWS status information when a document version fails, wait for a document that is being deleted before creating it again, and wait for deletion when ``state=absent``.
- ssm_document - with O(document_version=$DEFAULT), fail cleanly before any change when the document is deleted between the default and latest version reads, instead of failing with a traceback in check mode or at the UpdateDocument call in a real run.
- ssm_document - with O(state=present), an explicit null O(content) or O(document_type), or an empty or blank O(document_type), now fails before any AWS call, in check mode too. Previously check mode predicted a new or updated document, and the real run failed when AWS refused the content or document type.
- ssm_document - with ``document_version=$DEFAULT``, keep the document tags when promoting a matching ``$LATEST`` version so that tags are still purged when the refreshed default version is stale.
- ssm_document - with ``document_version=$DEFAULT``, return the promoted ``$LATEST`` version in check mode, as a real run does.
- ssm_document - with ``document_version=$DEFAULT``, wait for a ``$LATEST`` version that is being created or updated before promoting it, and fail with the AWS status information when the matching ``$LATEST`` version is ``Failed``.
- ssm_document_info - content requested as C(YAML) or C(TEXT) is now always returned as a string, including YAML written in JSON-compatible syntax, which was previously parsed into a dictionary.
- ssm_document_info - describe that documents are retrieved in ``document_format`` and parsed as JSON when possible.
- ssm_document_info - document the ``attachments_content``, ``created_date``, ``display_name``, ``requires``, ``review_status``, ``status``, ``status_information``, and ``version_name`` fields of the returned ``document`` and ``documents``.
- ssm_document_info - fail with a clear message when a ``filters`` value is null instead of silently listing documents that match the literal string ``None``.
- ssm_document_info - omit documents that cannot be returned in ``document_format``, such as JSON and YAML documents requested as ``TEXT``, instead of failing with AWS's ``ValidationException``.
- ssm_document_info - omit documents that do not have the requested ``document_version`` or ``version_name`` instead of failing, and return an empty result for a named document without that version.
- ssm_instance_info - document ``source_location`` as a string, as AWS returns it.
- ssm_instance_info - document that ``is_latest_version`` reports whether the latest SSM Agent is running, and that AWS does not use it to indicate the installed version on Windows Server instances.
- ssm_instance_info - fail with a clear message when a ``filters`` value is null instead of silently describing instances that match the literal string ``None``.
- ssm_instance_info - return the association status names in ``association_overview.instance_association_status_aggregated_count`` as AWS returns them, such as ``Success`` and ``Failed``, instead of converting them to snake_case.
- ssm_instance_info role - also leave instances whose ``instance_id`` is ``null`` out of the published list and dict.
- ssm_parameter_info role - start ``_ssm_parameter_info_list`` from an empty list on every call. Before, a second call in the same play added its parameters to the previous call's list, so ``_ssm_parameter_info_list`` and ``_ssm_parameter_info_dict`` also published parameters the second call did not request.
- ssm_proxy - wait until the instance's Session Manager connection status is ``connected`` instead of waiting only for an ``Online`` ping status, because SSM Agent reports ``Online`` before it accepts sessions and the session could fail with ``TargetNotConnected``.
- ssm_send_command - a blank O(document_name), O(instance_ids) entry or O(targets[].key) now fails before any AWS call, as an empty one already did. Previously check mode reported a command that AWS refuses to send.
- ssm_send_command - a null O(parameters) value or list entry, or an empty or blank O(max_concurrency) or O(max_errors), now fails before any AWS call, in check mode too. Previously check mode reported a command that botocore or AWS refuses to send.
- ssm_send_command - document ``timeout_seconds`` and the returned ``command.timeout_seconds`` as the time AWS Systems Manager waits for the command to start running on a target, not an execution timeout, and point to the document's execution timeout parameter, such as ``executionTimeout``, for limiting run time.
- ssm_send_command - document that ``command.completed_count`` counts every invocation that reached a terminal state, including failed, timed out, cancelled, and undeliverable ones.
- ssm_send_command - document that ``command.expires_after`` is when AWS marks unfinished invocations as Delivery Timed Out, based on ``timeout_seconds`` plus the document's execution timeout.
- ssm_send_command - document that ``command_invocations[].instance_name`` is the managed instance's fully qualified host name, not the EC2 ``Name`` tag.
- ssm_send_command - document that each ``parameters`` value must be a list of strings.
- ssm_send_command - fail before sending the command, including in check mode, unless every ``parameters`` value is a list of strings. Before, only null values were refused, so check mode predicted a send for a plain string value or a non-string list entry that botocore then rejected.
- ssm_send_command - stop treating ``parameters`` as ``no_log``. Ansible masked every occurrence of a parameter value across the whole result, so returned values such as ``command_id`` and ``timeout_seconds`` were partially masked. Parameter values are now returned and logged as AWS reports them; playbooks that pass secret values in ``parameters`` must set ``no_log`` on the task.
- ssm_session role - trim ``ssm_session_shell_profile_linux`` and ``ssm_session_shell_profile_windows`` before storing them in the ``SSM-SessionManagerRunShell`` document. Before, the ``trim`` filter applied only to the empty fallback, so a profile written as a YAML block scalar was stored with its trailing newline. An existing document whose profile has surrounding whitespace is updated once.
- wafv2_ip_set_info - fail before calling AWS when ``scope=cloudfront`` is used outside the ``us-east-1`` region, instead of reporting AWS's "The scope is not valid" error.
- wafv2_web_acl role - delete the web ACL before its ``aws-waf-logs-`` log group. Before, the log group was deleted first, so when AWS refused the web ACL delete (for example, while the web ACL was still associated with a resource) the logs were already gone and the web ACL kept a logging configuration for a deleted log group.
- wafv2_web_acl_info - document that the ``web_acls[].visibility_config`` members are always returned.
- wafv2_web_acl_info - fail before calling AWS when ``scope=cloudfront`` is used outside the ``us-east-1`` region, instead of reporting AWS's "The scope is not valid" error.
- wafv2_web_acl_info - keep the resource-type keys of ``association_config.challenge_javascript_sdk_injection``, such as ``CLOUDFRONT``, as AWS returns them, and document the member.
- wafv2_web_acl_info - replace the bytes of a byte match ``search_string`` that are not valid UTF-8 with U+FFFD instead of returning lone surrogates, which made the controller fail the task.
- wafv2_web_acl_info - return the associated resource types in ``association_config.request_body`` as AWS returns them, such as ``CLOUDFRONT`` and ``API_GATEWAY``, instead of converting them to snake_case.
- wafv2_web_acl_logging - C(WAFServiceLinkedRoleErrorException) is now retried with the module's bounded backoff. AWS documents it as a transient lock on the logging service-linked role that a recent C(PutLoggingConfiguration) request can hold for about 20 seconds, and asks callers to try again.
- wafv2_web_acl_logging - fail before calling AWS when ``resource_arn`` is not a WAFv2 web ACL ARN, or when the web ACL is in another region or a CloudFront web ACL is used outside ``us-east-1``, instead of reporting AWS's "The ARN isn't valid" error.
- wafv2_web_acl_logging - fail when the web ACL does not exist with ``state=present``, including in check mode, instead of predicting a change that AWS rejects.
- wafv2_web_acl_logging - in check mode, return the ``log_scope``, ``log_type``, and ``managed_by_firewall_manager`` fields that a real run returns, from the current configuration or the AWS defaults for a new one.
- wafv2_web_acl_logging - report ``changed=false`` when the logging configuration is deleted elsewhere after it is read.

New Modules
-----------

- pinpoint_sms_voice_sender_id - Manage AWS End User Messaging SMS sender IDs
- pinpoint_sms_voice_sender_id_info - Gather information about AWS End User Messaging SMS sender IDs
- ses_identity_dkim - Manage Easy DKIM for an AWS Simple Email Service domain identity

v2.5.0
======

Release Summary
---------------

Add account name management and account information modules and roles.

Minor Changes
-------------

- account_name - add an idempotent module and role to manage AWS account names.
- aws_account_info - add a module and role to retrieve the AWS account name, ID, creation date, and state.

New Modules
-----------

- account_name - Manage the AWS account name
- aws_account_info - Gather AWS account information

v2.4.4
======

Bugfixes
--------

- ec2_transit_gateway_route_table - skip resource transition waits in check mode while predicting route changes.
- ec2_vpc_prefix_list - honor wait=true for unchanged prefix lists with creation, modification, or restoration in progress.
- ec2_vpc_prefix_list - return the AWS modification response when adding entries without waiting, preserving the updated version and state.
- ec2_vpc_vpn - wait for routes already being deleted when purging omitted destinations, and return the refreshed route list without repeating deletion.
- eks_cluster - preserve unmanaged nested configuration and log types in results for partial updates in check mode and when wait is false.
- eks_cluster - skip cluster readiness waits in check mode.
- global_accelerator - avoid repeated endpoint group updates when attachment_arn is supplied, since AWS does not return attachment ARNs in endpoint descriptions; continue sending the ARN with create and update requests.
- global_accelerator - avoid repeated updates when requested IPv4 addresses are already assigned alongside additional AWS-assigned IPv4 or IPv6 addresses.
- global_accelerator - delete obsolete listeners holding conflicting ports before updating or creating their replacements.
- global_accelerator - preserve existing IP sets and their metadata in check mode when changing accelerator settings with already-matching requested addresses.
- global_accelerator - reject circular port dependencies before listener mutations.
- global_accelerator - treat an empty ip_addresses list as omitted instead of attempting to clear static addresses that remain assigned for the lifetime of an accelerator.
- global_accelerator - validate listener writes before deleting conflicting listeners and order updates by port dependencies.
- global_accelerator - wait for an unchanged accelerator to finish deploying when wait is true.
- glue_connection_info - preserve property keys for Spark, Athena, and Python compute environments.
- iam_account_alias - replace existing aliases directly so failed creation preserves the working alias.
- iam_account_alias - retry concurrent modification failures using the AWS error code ConcurrentModification.
- iam_oidc_provider - retry concurrent modification failures using the AWS error code ConcurrentModification.
- pinpoint_sms_voice_phone_number - normalize opt-out list ARNs to names when filtering existing numbers to avoid requesting duplicate numbers.
- route53_resolver - accept explicit IPv4 and IPv6 address pairs for dual-stack endpoints.
- route53_resolver - compare equivalent IPv6 address spellings consistently to avoid replacing existing addresses.
- route53_resolver - honor wait=true for unchanged endpoints that are still becoming operational.
- route53_resolver - match explicit IP addresses before automatically assigned addresses in the same subnet, avoiding unnecessary endpoint address replacements.
- route53_resolver_rule - avoid unnecessary updates when the requested IPv6 targets use an equivalent address spelling.
- route53_resolver_rule - honor wait=true for unchanged rules with an operation in progress.
- route53_resolver_rule_associate - honor wait=true for unchanged associations that are still being created.
- service_quota and service_quota_info - preserve CloudWatch metric dimension identifiers in returned quota details.
- ses_sandbox - avoid repeated account updates when contact addresses are omitted and the account already has additional contacts.
- ses_sandbox - report observed production access after submitting a request and in check mode.
- ssm_association - preserve parameter names in returned association data.
- ssm_document - preserve ApplicationConfiguration and ApplicationConfigurationSchema content during comparison, creation, updates, and result conversion.
- ssm_document - preserve Distributor package platform, release, and architecture keys in requests and results.
- ssm_document - preserve lower-camel input field names for executeStateMachine and restore StringEquals casing for Command preconditions.
- ssm_document - recover failed default-version promotion when matching latest content is retried.
- ssm_document - restore AWS field casing for executeScript and updateVariable Automation steps when using snake_case content.
- ssm_document - restore AWS schema field casing for all supported Automation actions, their step outputs, nested loops, and branch conditions.
- ssm_document and ssm_document_info - preserve CloudFormation template content unchanged.
- ssm_document and ssm_document_info - preserve document parameter names during content normalization.
- ssm_document and ssm_document_info - preserve embedded AWS API parameter keys, document parameter maps, payloads, and attachment names when normalizing Automation content.
- ssm_document and ssm_document_info - preserve map-valued parameter defaults without changing or merging their keys.
- ssm_document and ssm_document_info - preserve parameter names and values in composite aws:runDocument documentParameters instead of converting or merging their keys.
- ssm_document and ssm_document_info - preserve variable identifiers, defaults, and updateVariable values during content normalization.
- ssm_document and ssm_document_info - restrict action detection to document steps so parameters and variables named action and inputs do not crash normalization.
- ssm_document_info - preserve Distributor package manifest identifiers in returned content.
- ssm_document_info - preserve application configuration data and JSON schemas in returned content.
- ssm_document_info - preserve case-sensitive script InputPayload keys when transforming document content.
- wafv2_web_acl_info - preserve custom response body names while normalizing body fields, keeping references valid and preventing name collisions.

v2.4.3
======

Bugfixes
--------

- ec2_transit_gateway_route_table - wait for deleting static routes to disappear before recreating them.
- ec2_vpc_prefix_list - recognize completed restoration and deletion in waiters.
- eks_cluster - compare only explicitly requested control plane logging states.
- eks_cluster - preserve case-sensitive tag keys in returned cluster data.
- eks_cluster - preserve user tag keys when creating clusters.
- eks_cluster - send related Auto Mode configuration updates in one request.
- glue_connection_info - accept SPARK, ATHENA, or PYTHON strings for the compute environment override.
- iam_oidc_provider - free audience capacity before adding replacements at the 100-audience limit.
- roles - align Molecule regional fixtures and README examples, preserve multi-region test coverage, and use the molecule AWS profile in the profile scenario.
- sqs_queue_info - request a page size so discovery includes queues beyond the first 1000 results.
- ssm_document - preserve arbitrary keys inside script InputPayload objects when comparing, submitting, and returning content.
- ssm_send_command - retry temporarily invisible commands until the configured wait deadline.
- ssm_send_command - wait for invocation results for every reported target before declaring success.

v2.4.2
======

Release Summary
---------------

Preserve existing AWS resources during updates, align shared tag documentation and phone number tag reconciliation, and simplify Molecule configuration and CI triggers.

Minor Changes
-------------

- pinpoint_sms_voice_phone_number - support purge_tags and use phone_number_id with state=present to reconcile tags on an existing number.
- pinpoint_sms_voice_phone_number, pinpoint_sms_voice_phone_pool, route53_resolver, route53_resolver_rule, ssm_association, ssm_document - use the amazon.aws.tags documentation fragment and accept resource_tags as an alias for tags.

Bugfixes
--------

- ec2_vpc_prefix_list - Reject address family changes and report update mismatches without deleting existing prefix lists.
- notifications_contacts - Reject contact name changes without deleting existing contacts or requiring email reactivation.
- route53_resolver - never delete or replace endpoints with state=present; reject immutable changes and report unresolved update mismatches while preserving the endpoint.
- route53_resolver - omit unchanged endpoint type from protocol updates so AWS applies the requested protocols.
- route53_resolver_rule - Reject domain name and rule type changes and report update mismatches without deleting existing rules.

v2.4.1
======

Release Summary
---------------

Maintenance release aligning agent setup guidance, correcting role dependency documentation and metadata, and cleaning up Molecule environment settings.

v2.4.0
======

Release Summary
---------------

Harden AWS module response handling and validation, rewrite EC2 VPN management, and align development tooling and release automation. The EC2 VPN rewrite includes breaking interface and default changes; review the porting notes before upgrading.

Minor Changes
-------------

- acm_certificate_request - add resource_tags as an alias for tags.
- ec2_flow_log - add resource_tags as an alias for tags.
- ec2_transit_gateway_route_table - add C(resource_tags) as an alias for O(tags).
- ec2_vpc_prefix_list - add C(resource_tags) as an alias for O(tags).
- ec2_vpc_vpn - add offline regression tests and Molecule encryption-update coverage; update the VPN role for the new interface.
- ec2_vpc_vpn - apply a single shared tunnel settings entry to both tunnels, discovering their outside IPs internally for updates.
- ec2_vpc_vpn - reconcile encryption, integrity, IKE versions, DH groups, pre-shared keys, tunnel CIDRs, and connection CIDRs on existing VPN connections.
- ec2_vpc_vpn - validate configuration before mutation, compare supplied pre-shared keys safely, and wait for requested routes to become available and route deletions to complete.
- eks_cluster - add C(resource_tags) as an alias for O(tags).
- global_accelerator - add C(resource_tags) as an alias for O(tags).
- iam_oidc_provider - accept ``resource_tags`` as an alias for ``tags``.
- ses_credential - accept C(aws_region) as an alias for the required C(region) option.
- ses_credential - report a missing C(aws_secret_access_key) through Ansible's required-option handling instead of the lookup's validation error.

Breaking Changes / Porting Guide
--------------------------------

- ec2_vpc_vpn - default purge_routes to true; omitted routes, tags, routing mode, and CIDRs are preserved during updates.
- ec2_vpc_vpn - reject CIDRs with host bits set; supply canonical network addresses.
- ec2_vpc_vpn - replace the upstream-derived module with a collection-native implementation; select connections with mutually exclusive name, vpn_connection_id, or native EC2 filters.
- ec2_vpc_vpn - restrict connection_type to ipsec.1, the only supported EC2 VPN connection type.
- ec2_vpc_vpn - use snake_case tunnel options with scalar algorithm and DH group lists; return connection data under vpn_connection and omit customer gateway XML and pre-shared keys.
- ec2_vpc_vpn role - align purge_routes with the module default of true; explicitly supplied route lists replace existing routes unless purge_routes=false.

Bugfixes
--------

- account_region - fail safely when AWS returns a missing or unknown region opt-in status.
- acm_certificate_request - list all ACM certificate key types so existing EC and RSA 3072/4096 certificates can be reused, validate AWS responses, and recheck described certificate status to avoid raw failures, duplicate requests, or returning a certificate that is no longer pending validation or issued.
- ec2_flow_log - fail clearly when EC2 returns matching or newly created flow logs without usable flow log IDs.
- ec2_flow_log_info - fail clearly when EC2 returns a malformed flow log.
- ec2_instance_metadata and ec2_instance_metadata_info - fail clearly instead of treating a malformed EC2 account-level metadata-default response as empty defaults.
- ec2_instance_type_info - fail clearly when EC2 returns malformed instance type information.
- ec2_placement_group_info - fail clearly when EC2 returns malformed placement group information.
- ec2_pricing_info - fail clearly when AWS Pricing returns a malformed price list or product document.
- ec2_serial_console - fail without changing access when EC2 returns a malformed serial console status.
- ec2_serial_console_info - fail clearly when EC2 returns a malformed serial console status.
- ec2_transit_gateway_route_table - fail safely when EC2 returns malformed transit gateway route-table or route data.
- ec2_transit_gateway_route_table_info - fail safely when EC2 returns malformed transit gateway route-table or route data.
- ec2_vpc_prefix_list - fail safely when EC2 returns malformed managed prefix-list or entry data.
- ec2_vpc_prefix_list_info - fail safely when EC2 returns malformed managed prefix-list or entry data.
- ec2_vpc_vpn - fail route waits promptly when the VPN is deleting, deleted, or missing; predict tunnel updates in check mode while pending VPN endpoints are unallocated.
- ec2_vpc_vpn - reject tunnel inside-CIDR updates that collide with another tunnel before modifying the VPN.
- ec2_vpc_vpn - report unmatched ID and filter selectors without suggesting conflicting creation parameters.
- ec2_vpc_vpn - tolerate stale deleted route entries while waiting for recreated routes to become available.
- ec2_vpc_vpn - treat a null StaticRoutesOnly response as dynamic routing, matching an omitted value.
- ec2_vpc_vpn - validate route CIDRs when reconciling or waiting on routes without blocking unrelated VPN deletion or updates.
- ec2_vpc_vpn role - increase default async and polling budgets to one hour for sequential connection and tunnel updates.
- ec2_vpc_vpn role - omit unspecified static_only, routes, and tunnel_options to preserve existing configuration during updates.
- ecs_ecr_info - fail safely when ECR returns malformed repository data.
- eks_cluster - fail safely when EKS returns malformed cluster or update data.
- eks_cluster_info - fail safely when EKS returns malformed cluster list or cluster data.
- global_accelerator - fail safely when Global Accelerator returns malformed accelerator, listener, endpoint group, or tag data.
- global_accelerator_info - fail safely when Global Accelerator returns malformed accelerator, listener, endpoint group, or tag data.
- glue_connection_info - validate AWS responses before transforming connection data.
- iam_account_alias - fail cleanly when AWS returns malformed account alias data.
- iam_account_alias_info - fail cleanly when AWS returns malformed account alias data.
- iam_oidc_provider - add replacement client IDs before removing obsolete IDs.
- iam_oidc_provider and iam_oidc_provider_info - fail cleanly when AWS returns a malformed provider response.
- iam_policy_info - validate IAM entity, inline policy, and policy document responses before returning them.
- notifications_contacts - Preserve existing tags when replacing a contact whose tags were omitted, and validate AWS responses before using required fields.
- notifications_contacts_info - Validate AWS contact and tag responses before returning them.
- notifications_hub - Validate AWS hub responses before making state decisions or returning created resources.
- notifications_hub_info - Validate AWS hub responses before returning them.
- pinpoint_sms_voice_phone_number, pinpoint_sms_voice_phone_number_info, pinpoint_sms_voice_phone_pool, pinpoint_sms_voice_phone_pool_associate, and pinpoint_sms_voice_phone_pool_info - validate AWS responses, avoid waits after resources disappear, prevent stale deletion results, and avoid waiting for existing resources in check mode.
- rds_subnet_group_info - fail cleanly when AWS returns malformed subnet group data.
- route53_delegation_set and route53_delegation_set_info - validate AWS responses and fail cleanly for malformed data.
- route53_resolver - validate endpoint, IP address, tag, and mutation responses and fail clearly instead of raising raw exceptions or reporting unapplied tag changes.
- route53_resolver_info - validate endpoint and paginated detail responses before transforming them.
- route53_resolver_rule - validate rule, target IP, tag, and mutation responses; recover lean create and update responses; reject ambiguous matches; and avoid stale IDs in check-mode replacement results.
- route53_resolver_rule_associate - validate association responses, safely recover lean create responses, reject ambiguous matches, and avoid stale IDs in check-mode replacement results.
- route53_resolver_rule_info - validate rule, association, and tag responses before transforming them and skip association queries when no rules exist.
- route53_zone_associate - validate hosted-zone and VPC-association responses before transforming them.
- service_quota - reject non-finite desired values and validate quota, history, and increase-request responses before using them.
- service_quota_info - validate quota responses and reject mismatched quota and context identifiers.
- ses_identity_info - validate identity names, details, tags, and policies returned by AWS before transforming them.
- ses_identity_tokens_info - validate DKIM and verification token responses while preserving token prepopulation for identities that do not yet exist.
- sns_sms_attributes - fail cleanly when AWS returns malformed SMS attributes.
- sns_topic_attributes - fail cleanly when AWS returns malformed topic attributes.
- sqs_queue_info - fail cleanly when AWS returns malformed queue information.
- ssm_association - fail cleanly when AWS returns malformed association data.
- ssm_association_info - fail cleanly when AWS returns malformed association data, including missing identifiers.
- ssm_document - fail cleanly when AWS returns malformed document data or content.
- ssm_document_info - fail cleanly when AWS returns malformed document data.
- ssm_instance_info - fail cleanly when AWS returns malformed managed instance data. A null instance list or an entry that was not a dictionary previously raised an unhandled traceback.
- ssm_instance_info - warn when a managed instance lacks a valid instance ID, preserve the record in C(instances), and omit the invalid value from C(instance_ids).
- ssm_send_command - clarify that target keys are passed to AWS unchanged and correct the documented example to use the C(InstanceIds) target key, which AWS rejected as C(instanceids).
- ssm_send_command - fail cleanly when AWS returns malformed command or command invocation data instead of raising an unhandled traceback.
- ssm_send_command - fail with a message naming the command ID when AWS returns an invalid command or invocation status value.
- ssm_send_command - reject an empty O(document_name) locally instead of sending an invalid request to AWS.
- ssm_send_command - report C(changed=true) on failures after AWS accepts the command.
- ssm_send_command - return an empty C(command_invocations) list instead of raising an unhandled C(UnboundLocalError) when C(wait=true) and the wait timeout expires before the first poll.
- wafv2_ip_set_info - fail cleanly when AWS returns malformed IP set summary data, and fail instead of returning an empty entry for malformed detail data.
- wafv2_web_acl_info - fail cleanly when AWS returns malformed web ACL summary data, and fail instead of returning an empty entry for malformed detail data.
- wafv2_web_acl_logging - validate AWS SDK response shapes and preserve changed status when post-update validation fails.

Known Issues
------------

- ec2_vpc_vpn - asymmetric tunnel settings may reconfigure both tunnels on the first update after creation because updates use numeric outside-IP order rather than creation list order; this may interrupt connectivity.
- ec2_vpc_vpn - supplying pre_shared_key fails if EC2 withholds the current key because it cannot be compared safely; omit pre_shared_key to preserve it.
- ec2_vpc_vpn role - use the name selector; supplying filters or vpn_connection_id conflicts with the name argument required by the role. Use the module directly when selecting an existing connection by ID or filters.

v2.3.0
======

Minor Changes
-------------

- ec2_vpc_prefix_list - recreate immediately when address_family changes instead of attempting an unsupported modify first.
- ec2_vpc_prefix_list - validate and normalize replacement CIDRs before deleting an existing prefix list.
- ec2_vpc_prefix_list - wait between dependent modifications and replacements, project final no-wait entry updates, and preserve unmanaged tags in additive check mode.
- pinpoint_sms_voice_phone_number - allow all four capabilities accepted by the AWS API.

Bugfixes
--------

- AWS manager modules - fail when mutation responses omit required resource identifiers instead of reporting unusable successful state.
- AWS manager modules - normalize non-string tag keys before validating and sending tags.
- AWS manager modules - normalize tag values and validate service-specific tag counts and key/value lengths before performing mutations.
- AWS manager modules - treat modeled not-found errors during deletion as successful absent-state convergence.
- EC2 info modules - deduplicate flow-log, transit-gateway route-table, placement-group, and managed-prefix-list identifier filters before requests.
- EC2 instance type and ECR repository info modules - deduplicate identifier filters and reject requests above provider limits before calling AWS.
- EC2 transit gateway route tables and Pinpoint SMS Voice pools - validate provider limits after adding managed Name tags.
- EKS cluster and SNS SMS attribute info modules - deduplicate set-like list filters before requests.
- Pinpoint SMS Voice info modules - deduplicate ID filters before provider-limit validation and requests.
- Preserve Resolver endpoint IP details after waiting for an endpoint update.
- Route53 Resolver endpoint and rule modules - treat deletion already in progress as idempotent instead of issuing duplicate delete requests.
- Route53 Resolver manager modules - reject IP address values whose syntax or address family does not match their option.
- Route53 Resolver manager modules - wait for lifecycle prerequisites before recreating or mutating transitioning resources, including when final waiting is disabled.
- Route53 delegation set and WAFv2 info modules - manually follow response markers when Botocore does not provide paginators for list operations.
- Route53 delegation set and WAFv2 info modules - use shared pagination that rejects repeated provider tokens instead of potentially looping forever.
- account_region - wait for an opposite in-progress transition before reversing the requested region state.
- acm_certificate_request - normalize and deduplicate DNS subject alternative names before validation and creation.
- acm_certificate_request - replace certificates that disappear between discovery and detail lookup.
- acm_certificate_request and ssm_association - validate provider list limits before calling AWS, including ACM's 100-name certificate limit.
- ec2_flow_log - preserve successfully created flow-log IDs when the immediate describe response is eventually consistent.
- ec2_flow_log - reject unsupported max_aggregation_interval values before calling AWS.
- ec2_instance_metadata - project updated account defaults instead of returning a stale immediate refresh.
- ec2_pricing_info - reject filter lists above the provider limit before calling AWS.
- ec2_transit_gateway_route_table - allow attachment-backed routes by avoiding a false default that conflicts with the attachment option.
- ec2_transit_gateway_route_table - paginate route searches so route reconciliation covers every matching route.
- ec2_transit_gateway_route_table - validate and normalize every desired route CIDR before applying route changes.
- ec2_transit_gateway_route_table - wait for a deleting route before recreating it, including when final waiting is disabled.
- ec2_transit_gateway_route_table - wait for a pending table before deletion even when final waiting is disabled.
- ec2_transit_gateway_route_table - wait for a pending table before dependent route reconciliation when the final wait is disabled.
- ec2_transit_gateway_route_table_info - paginate route searches instead of failing when more than 1000 routes match.
- ec2_vpc_prefix_list - return the created prefix list directly when wait is disabled instead of immediately querying eventually consistent state.
- ec2_vpc_prefix_list - wait for pre-existing transitions before dependent mutations and avoid repeating an in-progress delete.
- ec2_vpc_prefix_list, global_accelerator, and route53_resolver_rule - validate provider list and port limits before calling AWS.
- ec2_vpc_prefix_list_info - omit prefix lists that disappear while their entries are being gathered.
- eks_cluster - handle deleting clusters as in-flight absence and wait for transition prerequisites before deletion.
- eks_cluster - honor wait_delay when using EKS waiters.
- eks_cluster - ignore duplicate entries when comparing set-like cluster configuration lists.
- eks_cluster - normalize tag values and validate the final tag set before applying multi-step updates.
- eks_cluster - predict no-wait updates without eventually consistent reads and preserve unmanaged tags in additive check mode.
- eks_cluster - reject multiple encryption configurations before calling AWS.
- eks_cluster - wait for a transitioning cluster before applying another requested mutation, including when final waiting is disabled.
- eks_cluster_info - preserve case-sensitive tag keys in returned clusters and tag filters.
- global_accelerator - allow an explicit empty ip_addresses list to clear existing addresses and validate address and listener limits before calling AWS.
- global_accelerator - avoid a Python 3.10-only helper in managed-node module code.
- global_accelerator - fail a missing explicit ARN instead of creating a replacement that the same selector cannot manage.
- global_accelerator - reconcile cross-account endpoint attachment ARN changes and include them in check mode results.
- global_accelerator - reject desired configurations above the fixed 42-endpoint-group accelerator quota before calling AWS.
- global_accelerator - reject duplicate BYOIP addresses before calling AWS.
- global_accelerator - reject overlapping listener ranges and duplicate listener-port overrides before calling AWS.
- global_accelerator - retry listener replacements after freeing a listener when the accelerator is at its listener quota.
- global_accelerator - retry modeled concurrent update conflicts.
- global_accelerator - validate duplicate listeners, endpoint group regions, and endpoints before creating any dependent resources.
- global_accelerator - validate modeled string limits before creating dependent resources.
- global_accelerator - wait for an existing in-progress accelerator before further reconciliation or deletion.
- global_accelerator - wait for parent creation and prerequisite endpoint group and listener removal before dependent operations, even when the final wait is disabled.
- global_accelerator_info - omit accelerators that disappear while their details are being gathered.
- iam_account_alias - replace an existing account alias before creating a new alias.
- iam_account_alias and iam_oidc_provider - retry modeled concurrent IAM mutations during reconciliation.
- iam_oidc_provider - compare hexadecimal certificate thumbprints case-insensitively.
- iam_oidc_provider - compare the case-insensitive issuer host without changing case-sensitive path components.
- iam_oidc_provider - normalize the case-insensitive HTTPS scheme when matching providers by URL.
- iam_oidc_provider - project successful client ID and thumbprint updates instead of returning an eventually consistent refresh.
- iam_oidc_provider - reject non-hexadecimal certificate thumbprints before calling AWS.
- iam_oidc_provider - reject provider creation URLs without the required HTTPS scheme.
- iam_oidc_provider and Pinpoint SMS Voice info modules - validate remaining provider list limits before calling AWS.
- iam_oidc_provider and ssm_document - preserve successful mutation results when immediate eventually consistent reads do not find the resource.
- iam_oidc_provider_info - match provider ARN hostnames case-insensitively when filtering by URL.
- notifications_contacts - retry modeled replacement conflicts while contact deletion propagates.
- notifications_contacts_info - validate required ARN parameter support before calling contact detail and tag APIs.
- notifications_hub - use lifecycle status for idempotence and retry modeled registration conflicts.
- pinpoint_sms_voice_phone_number - match pool and opt-out-list ARN inputs against the IDs and names returned by AWS.
- pinpoint_sms_voice_phone_number - remove pool associations and disable deletion protection before releasing a phone number.
- pinpoint_sms_voice_phone_number - tolerate resources disappearing while removing release prerequisites.
- pinpoint_sms_voice_phone_number_info - report unsupported tag lookup SDKs before querying phone numbers.
- pinpoint_sms_voice_phone_number_info and pinpoint_sms_voice_phone_pool_info - allow ID queries by applying the default owner only after mutually exclusive argument validation.
- pinpoint_sms_voice_phone_pool - avoid redundant create-time tagging, wait before tags that depend on a pool update, and preserve accurate no-wait results.
- pinpoint_sms_voice_phone_pool - disable pool deletion protection before deleting a protected pool.
- pinpoint_sms_voice_phone_pool - do not fabricate an origination identity for existing pools in check mode.
- pinpoint_sms_voice_phone_pool - fail a missing explicit pool ID instead of repeatedly creating pools with different IDs.
- pinpoint_sms_voice_phone_pool - match discovered pools by their managed Name tag when sender identities belong to multiple pools.
- pinpoint_sms_voice_phone_pool - wait for transitioning pools before update or deletion mutations, including when final waiting is disabled.
- pinpoint_sms_voice_phone_pool_associate - allow country-neutral origination identities without an ISO country code.
- pinpoint_sms_voice_phone_pool_info - report unsupported identity and tag lookup SDKs before querying pools.
- plugins - cap custom polling sleeps at their configured timeout deadlines.
- plugins - validate wait bounds on no-wait operations that still require internal dependency waits.
- route53_resolver - interleave endpoint IP replacements to stay within the provider's 2-to-20 address bounds.
- route53_resolver - reject duplicate endpoint IP address definitions before calling AWS.
- route53_resolver - treat provider-assigned addresses as satisfying subnet-only endpoint IP definitions.
- route53_resolver - validate endpoint IP address, protocol, and security group list bounds before calling AWS.
- route53_resolver - validate replacement-sensitive name, subnet, security-group, and tag constraints before deleting an existing endpoint.
- route53_resolver - wait between dependent endpoint IP mutations and predict final IP state when the final wait is disabled.
- route53_resolver and route53_resolver_rule - avoid eventually consistent IP and tag lookups immediately after no-wait creation.
- route53_resolver and route53_resolver_rule - derive create idempotency tokens from desired resource state so replacements do not reuse the original request token.
- route53_resolver and route53_resolver_rule - wait for asynchronous deletion before replacement creation even when final waiting is disabled.
- route53_resolver and ses_sandbox - count and compare set-like inputs after deduplication.
- route53_resolver_rule - avoid unsupported and unnecessary detail and tag lookups when deleting a rule.
- route53_resolver_rule - compare DNS domain names case-insensitively.
- route53_resolver_rule - deduplicate equivalent target IP entries before comparison and requests.
- route53_resolver_rule - reject unsupported rule types and invalid target IP definitions before calling AWS.
- route53_resolver_rule - validate replacement-sensitive name, domain, endpoint, target, and tag constraints before deleting an existing rule.
- route53_resolver_rule - validate wait bounds used by prerequisite waits even when final waiting is disabled.
- route53_resolver_rule_associate - accept overridden rule associations as a terminal state instead of waiting indefinitely.
- route53_resolver_rule_associate - allow associations to be removed without an unused name.
- route53_resolver_rule_associate - avoid disassociating an association again while deletion is already in progress.
- route53_resolver_rule_associate - validate replacement names before deleting an existing association.
- route53_resolver_rule_associate - wait for prerequisite disassociation before replacing a rule association when the final wait is disabled.
- service_quota_info - return an empty result when neither an adjusted nor default quota exists.
- ses_credential - trim surrounding region whitespace before deriving the SMTP password.
- ses_credential - validate that region and secret inputs are non-empty strings.
- ses_identity_tokens_info - fail when SES omits the requested domain tokens.
- ses_sandbox - project successful account detail requests instead of returning an eventually consistent refresh.
- ses_sandbox - reject blank production-access use case and website details before calling AWS.
- sns_topic_attributes - fail check mode when the target topic does not exist instead of predicting an impossible update.
- sqs_queue_info - accept both current JSON and legacy query-protocol missing-queue error codes.
- ssm_association - avoid an eventually consistent tag lookup immediately after creation.
- ssm_association - preserve unmanaged association settings when updating schedule and targets.
- ssm_association - reject empty target values and deduplicate equivalent targets and set-like target values before comparison, validation, and requests.
- ssm_association and ssm_document - retry modeled concurrent Systems Manager mutations.
- ssm_document - preserve the successful update result when the immediate default-version refresh is stale.
- ssm_document - reconcile the default document version through the latest version, as required by Systems Manager.
- ssm_instance_info - deduplicate instance ID filters before provider-limit validation and requests.
- ssm_send_command - do not report a failed command as successful when its returned invocations succeeded.
- ssm_send_command - keep polling until the terminal target count is known and every returned invocation has a terminal status.
- ssm_send_command - keep polling when invocation results lag behind a completed command that reports matched targets.
- ssm_send_command - reject empty targeting and target values, omit empty target requests, and deduplicate equivalent targets, instance IDs, and target values before provider-limit validation and requests.
- ssm_send_command - validate timeout_seconds and all target list bounds before calling AWS.
- wafv2_web_acl_logging - preserve unmanaged redaction and filter settings when changing the logging destination.
- wafv2_web_acl_logging - reject invalid logging destination counts before calling AWS.

v2.2.1
======

Release Summary
---------------

Simplify EKS and Global Accelerator internals and align Global Accelerator validation with external security group management.

v2.2.0
======

Release Summary
---------------

Add Lambda target group and resource policy management.

Minor Changes
-------------

- elb_target_group - Add support for Lambda target groups and target registration.
- lambda_policy - Add a role for managing Lambda resource policy statements.

v2.1.9
======

Release Summary
---------------

This release adds NAT gateway discovery to the ec2_security_group role for inventory-driven traffic hairpinning rules.

Minor Changes
-------------

- ec2_security_group - Add ec2_vpc_nat_gateway_info as a role dependency.

v2.1.8
======

Release Summary
---------------

This release updates the amazon.aws and community.aws dependencies, improves RDS role flexibility and dependency discovery, and makes WAFv2 resource associations resilient to AWS propagation delays.

Minor Changes
-------------

- Update amazon.aws to 11.4.0 and community.aws to 11.1.0.
- rds_instance_param_group - Allow creating parameter groups without params.
- rds_option_group - Add ec2_security_group_info as a role dependency.

Bugfixes
--------

- wafv2_resources - Retry web ACL associations during AWS WAF propagation.

v2.1.7
======

Release Summary
---------------

This release narrows the exception handling in the modules so that only botocore errors are reported as AWS failures, leaving unrelated errors to surface as tracebacks instead of being masked. It also adopts ruff 0.16.0, whose new default rule set replaces the narrow selection the collection had been linting against, drops the now-redundant module shebangs and the ruff per-file-ignores they required, and picks up the latest AWS SDK and toolchain updates.

Minor Changes
-------------

- account_region, acm_certificate_request, ec2_flow_log, ec2_instance_metadata, ec2_placement_group_info, ec2_pricing_info, ec2_serial_console, ec2_serial_console_info, ec2_transit_gateway_route_table, ec2_transit_gateway_route_table_info, ec2_vpc_prefix_list, ec2_vpc_prefix_list_info, ecs_ecr_info, eks_cluster, eks_cluster_info, global_accelerator, global_accelerator_info, glue_connection_info, iam_account_alias, iam_oidc_provider, iam_oidc_provider_info, iam_policy_info, notifications_contacts, notifications_contacts_info, notifications_hub, pinpoint_sms_voice_phone_number, pinpoint_sms_voice_phone_number_info, pinpoint_sms_voice_phone_pool, pinpoint_sms_voice_phone_pool_associate, pinpoint_sms_voice_phone_pool_info, rds_subnet_group_info, route53_delegation_set, route53_delegation_set_info, route53_resolver, route53_resolver_info, route53_resolver_rule, route53_resolver_rule_associate, route53_resolver_rule_info, route53_zone_associate, service_quota, service_quota_info, ses_identity_info, ses_identity_tokens_info, ses_sandbox, sns_sms_attributes, sns_sms_attributes_info, sns_topic_attributes, sqs_queue_info, ssm_association, ssm_association_info, ssm_document, ssm_document_info, ssm_send_command, wafv2_ip_set_info, wafv2_web_acl_info, wafv2_web_acl_logging - catch only C(BotoCoreError) and C(ClientError) around AWS API calls instead of every exception, so unrelated errors surface as tracebacks rather than being reported as AWS failures.

v2.1.6
======

Minor Changes
-------------

- efs - add a role dependency on ec2_security_group_info.
- efs - manage filesystems asynchronously in batches like the other manager roles.
- elb_application_lb - add a role dependency on ec2_security_group_info.
- elb_application_lb - manage load balancers asynchronously in batches like the other manager roles.
- elb_application_lb - the per-item C(wait) key now defaults to V(true) so deletions complete before dependent resources are removed.
- rds_instance - support the per-item C(iam_roles) and C(purge_iam_roles) keys for associating IAM roles with an instance.

Breaking Changes / Porting Guide
--------------------------------

- efs - the role no longer creates security groups; the per-item C(vpc_id), C(rules), and C(rules_egress) keys are removed. Manage groups with the ec2_security_group role and set C(security_groups) on each target instead.
- elb_application_lb - items always require C(name), C(listeners), and C(subnets), including when C(state=absent); append C(state) to the existing item instead of listing only the name.
- elb_application_lb - the role no longer creates security groups; the per-item C(vpc_id), C(rules), and C(rules_egress) keys are removed. Manage groups with the ec2_security_group role and pass C(security_groups) instead.

v2.1.5
======

Release Summary
---------------

This release reworks the rds_instance role to manage instances asynchronously in batches and drops its built-in security group management in favor of the ec2_security_group role, which now creates all groups before populating rules so rules can cross-reference any group managed in the same run. It also prunes unused Python dependencies and picks up the latest AWS SDK and toolchain updates.

Minor Changes
-------------

- ec2_security_group - create all groups before populating rules so rules can reference any group managed in the same run, including groups in later batches.
- ec2_security_group - strip rules from groups being removed before deleting them so cross-referenced groups delete cleanly.
- rds_instance - add a role dependency on ec2_security_group_info.
- rds_instance - manage instances asynchronously in batches like the other manager roles.

Breaking Changes / Porting Guide
--------------------------------

- rds_instance - the role no longer creates security groups; the per-item C(vpc_id), C(rules), and C(rules_egress) keys are removed. Manage groups with the ec2_security_group role and pass C(vpc_security_group_ids) instead.

v2.1.4
======

Release Summary
---------------

Shared module_utils helpers, botocore support gating across all modules, and a region override for the s3_bucket role.

Minor Changes
-------------

- ec2_flow_log_info, ec2_instance_type_info, ec2_placement_group_info, ec2_pricing_info, ec2_serial_console_info, ec2_transit_gateway_route_table_info, ec2_vpc_prefix_list_info, ecs_ecr_info, eks_cluster_info, glue_connection_info, iam_account_alias_info, iam_policy_info, rds_subnet_group_info, route53_delegation_set_info, route53_resolver_rule_info, ses_identity_info, ses_identity_tokens_info, ses_sandbox_info, sns_sms_attributes_info, sqs_queue_info, ssm_association_info, ssm_document_info, ssm_instance_info, wafv2_ip_set_info, wafv2_web_acl_info - verify the required botocore client methods and parameters are available and fail with a clear message when the installed botocore is too old.
- modules - refactor shared logic into module_utils helpers for SDK gating, paginated queries, waiters, and tag reconciliation.
- notifications_hub, route53_zone_associate - rely on AWS to validate region names instead of a client-side pattern.
- s3_bucket - support a per-bucket region override in the role.

v2.1.3
======

Release Summary
---------------

Initial release of the global accelerator modules and roles, plus an optimization pass across all modules.

Minor Changes
-------------

- global_accelerator - initial commit of the manager and info roles.
- modules - optimization pass across all modules.

New Modules
-----------

- global_accelerator - Manage aws global accelerators
- global_accelerator_info - Gather information about aws global accelerators

v2.1.2
======

Release Summary
---------------

Add scheme support to the elb_application_lb role.

Minor Changes
-------------

- elb_application_lb - add scheme support to the role.

v2.1.1
======

Release Summary
---------------

Additional permissions added to the splunk_addon role.

Minor Changes
-------------

- splunk_addon - add additional permissions to the role.

v2.1.0
======

Release Summary
---------------

Bugfix for wafv2_web_acl_info result serialization.

Bugfixes
--------

- wafv2_web_acl_info - normalize bytes and timestamp values in returned web ACLs so results serialize cleanly.

v2.0.9
======

Release Summary
---------------

Module optimization pass.

Minor Changes
-------------

- modules - optimization pass across the ec2, eks, pinpoint, route53, ses, sns, and wafv2 modules.

v2.0.8
======

Release Summary
---------------

License header cleanup across every plugin and molecule tagging coverage for the roles.

Minor Changes
-------------

- plugins - update the license header on every module and lookup plugin.
- roles - extend molecule scenarios with tagging tests.

v2.0.7
======

Release Summary
---------------

Update splunk_addon kms key principals.

Minor Changes
-------------

- splunk_addon - update the KMS key principals.

v2.0.6
======

Release Summary
---------------

Update splunk_addon iam and kms policies.

Minor Changes
-------------

- splunk_addon - update the IAM and KMS policies.

v2.0.5
======

Release Summary
---------------

Addition of the splunk_addon role and a check mode fix in sns_topic_attributes.

Minor Changes
-------------

- roles - sort defaults alphabetically and sync README sections.
- splunk_addon - initial commit.

Bugfixes
--------

- sns_topic_attributes - fix check mode when the topic does not exist.

v2.0.4
======

Release Summary
---------------

Follow-up standardization pass across the manager modules.

Minor Changes
-------------

- modules - follow-up standardization pass across the manager modules.

v2.0.3
======

Release Summary
---------------

Bring the remaining manager modules up to the collection standards.

Minor Changes
-------------

- modules - align the eks, iam, notifications, pinpoint, route53, service quota, ses, sns, ssm, and wafv2 managers with the collection authoring standards, including botocore method checks.

v2.0.2
======

Release Summary
---------------

Bring the account, acm, and ec2 manager modules up to the collection standards.

Minor Changes
-------------

- modules - align the account_region, acm_certificate_request, and ec2 manager modules with the collection authoring standards.

v2.0.1
======

Release Summary
---------------

Standardization pass across the info modules and info roles.

Minor Changes
-------------

- modules - align twenty-eight info modules with the collection authoring standards.
- roles - align twelve info roles with the role authoring standards.

v2.0.0
======

Release Summary
---------------

Initial release that includes a changelog.

Minor Changes
-------------

- collection - add agent workflow rules for module and role authoring.
- roles - add absent state support to the manager roles.
- roles - add async support to applicable roles.
- roles - add batch operation support to applicable roles.
- roles - add molecule scenarios to all roles.
