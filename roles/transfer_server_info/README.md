# transfer\_server\_info

Gather information about aws transfer family servers

## Requirements

None

## Role Variables

    transfer_server_info_server_id: null

## Return Values

    _transfer_server_info_dict
    _transfer_server_info_list

## Dependencies

None

## Example Playbook

    - hosts: aws
      connection: local
      roles:
        - linuxhq.aws.transfer_server_info
