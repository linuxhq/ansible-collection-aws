# transfer\_server

Manage aws transfer family servers

## Requirements

None

## Role Variables

    transfer_server_async: 2400
    transfer_server_batch: 10
    transfer_server_delay: 3
    transfer_server_list: []
    transfer_server_poll: 0
    transfer_server_retries: 800

## Return Values

None

## Dependencies

* [ec2\_eip\_info](../ec2_eip_info)
* [ec2\_security\_group\_info](../ec2_security_group_info)
* [ec2\_vpc\_net\_info](../ec2_vpc_net_info)
* [ec2\_vpc\_subnet\_info](../ec2_vpc_subnet_info)

## Example Playbook

    - hosts: aws
      connection: local
      roles:
        - role: linuxhq.aws.transfer_server
          transfer_server_list:
            - name: sftp
              endpoint_details:
                address_allocation_ids:
                  - "{{ _ec2_eip_info_dict['sftp-a'].allocation_id }}"
                security_group_ids:
                  - "{{ _ec2_security_group_info_dict['sftp'].group_id }}"
                subnet_ids:
                  - "{{ _ec2_vpc_subnet_info_dict['public-a'].id }}"
                vpc_id: "{{ _ec2_vpc_net_info_dict['main'].id | d(omit) }}"
              endpoint_type: VPC
              identity_provider_type: SERVICE_MANAGED
              protocols:
                - SFTP
