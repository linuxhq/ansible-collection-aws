# transfer\_user

Manage aws transfer family users

## Requirements

None

## Role Variables

    transfer_user_list: []

## Return Values

None

## Dependencies

* [s3\_bucket\_info](../s3_bucket_info)
* [transfer\_server\_info](../transfer_server_info)

## Example Playbook

    - hosts: aws
      connection: local
      roles:
        - role: linuxhq.aws.transfer_user
          transfer_user_list:
            - bucket: "{{ _s3_bucket_info_dict['sftp'].name | d(omit) }}"
              path: /sftp/alice/
              server_id: "{{ _transfer_server_info_dict['sftp'].server_id | d(omit) }}"
              user_name: alice
              ssh_public_keys:
                - ssh-ed25519 EXAMPLE alice
