# transfer\_user\_info

Gather information about aws transfer family users

## Requirements

None

## Role Variables

    transfer_user_info_server_id: null
    transfer_user_info_user_name: null

## Return Values

    _transfer_user_info_dict
    _transfer_user_info_list

## Dependencies

None

## Example Playbook

    - hosts: aws
      connection: local
      roles:
        - role: linuxhq.aws.transfer_user_info
          transfer_user_info_server_id: s-0123456789abcdef0
