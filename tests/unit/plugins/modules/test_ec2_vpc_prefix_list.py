from unittest.mock import ANY, Mock, call, patch

import pytest
from botocore.exceptions import WaiterError
from botocore.loaders import Loader
from botocore.waiter import Waiter, WaiterModel

from ansible_collections.amazon.aws.plugins.module_utils.retries import RetryingBotoClientWrapper

from ansible_collections.linuxhq.aws.plugins.module_utils import wait as wait_utils
from ansible_collections.linuxhq.aws.plugins.modules import ec2_vpc_prefix_list as plugin
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules import utils
from ansible_collections.linuxhq.aws.tests.unit.plugins.modules.utils import (
    ModuleExit,
    ModuleFail,
    assert_module_contract,
    assert_module_rejects,
)

OWNER = "123456789012"


class FakeModule(utils.FakeModule):
    """Supply the wait bounds that the argument spec always sets, unless a test overrides them."""

    def __init__(self, params, **kwargs):
        super().__init__(dict({"wait_delay": 1, "wait_timeout": 60}, **params), **kwargs)


def test_sdk_validation_starts_with_lookup_only():
    module = Mock(
        params={
            "address_family": "IPv4",
            "entries": [{"cidr": "10.0.0.0/8"}],
            "name": "main",
            "purge_tags": True,
            "state": "present",
            "tags": {},
            "wait": False,
            "wait_delay": 1,
            "wait_timeout": 60,
        },
        client=Mock(return_value=Mock()),
    )
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "get_aws_account_id", return_value=OWNER),
        patch.object(plugin, "ensure_present") as ensure_present,
    ):
        plugin.main()

    ensure_present.assert_called_once_with(module.client.return_value, module, OWNER)

    require.assert_called_once_with(
        module,
        module.client.return_value,
        "EC2",
        {
            "describe_managed_prefix_lists": (
                "Filters",
                "NextToken",
            )
        },
    )


def test_delete_tolerates_prefix_list_disappearing():
    client = Mock()
    client.delete_managed_prefix_list.side_effect = plugin.ClientError(
        {"Error": {"Code": "InvalidPrefixListID.NotFound", "Message": "gone"}},
        "DeleteManagedPrefixList",
    )
    module = FakeModule({"name": "main", "wait": True})
    with (
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "wait_for_prefix_list_state") as wait,
    ):
        assert plugin.delete_prefix_list(client, module, "pl-1") is False

    require.assert_called_once_with(
        module,
        client,
        "EC2",
        {"delete_managed_prefix_list": ("PrefixListId",)},
    )
    wait.assert_not_called()


def test_module_contract():
    options = assert_module_contract(plugin)
    assert options["required_if"] == [("state", "present", ["entries"])]


def test_entries_are_normalized_and_sorted():
    assert plugin.comparable_entries(
        [
            {"Cidr": "192.0.2.0/24", "Description": None},
            {"Cidr": "10.0.0.0/8", "Description": "private"},
            {"Cidr": "198.51.100.0/24", "Description": ""},
        ]
    ) == [
        {"cidr": "10.0.0.0/8", "description": "private"},
        {"cidr": "192.0.2.0/24"},
        {"cidr": "198.51.100.0/24"},
    ]


def test_entry_changes_include_current_prefix_list_version():
    client = Mock()
    client.modify_managed_prefix_list.return_value = {
        "PrefixList": {
            "AddressFamily": "IPv4",
            "MaxEntries": 2,
            "OwnerId": "123456789012",
            "PrefixListId": "pl-1",
            "PrefixListName": "main",
            "State": "modify-in-progress",
            "Version": 4,
        }
    }
    module = FakeModule({"name": "main"})
    with patch.object(plugin, "require_client_methods") as require:
        plugin.modify_prefix_list(
            client,
            module,
            {"PrefixListId": "pl-1", "Version": 3},
            add_entries=[{"cidr": "192.0.2.0/24"}],
        )

    require.assert_called_once_with(
        module,
        client,
        "EC2",
        {
            "modify_managed_prefix_list": (
                "PrefixListId",
                "CurrentVersion",
                "AddEntries",
            )
        },
        changed=False,
    )
    client.modify_managed_prefix_list.assert_called_once_with(
        AddEntries=[{"Cidr": "192.0.2.0/24"}],
        CurrentVersion=3,
        PrefixListId="pl-1",
        aws_retry=True,
    )


def test_create_without_wait_returns_the_create_response():
    client = Mock(
        create_managed_prefix_list=Mock(
            return_value={
                "PrefixList": {
                    "AddressFamily": "IPv4",
                    "MaxEntries": 1,
                    "OwnerId": "123456789012",
                    "PrefixListId": "pl-new",
                    "PrefixListName": "main",
                    "State": "create-in-progress",
                    "Version": 1,
                }
            }
        )
    )
    module = FakeModule({"name": "main", "tags": None, "wait": False})
    entries = [{"cidr": "192.0.2.0/24"}]
    with (
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "get_current") as get_current,
    ):
        result = plugin.create_prefix_list(
            client,
            module,
            OWNER,
            {
                "address_family": "IPv4",
                "max_entries": 1,
                "prefix_list_name": "main",
            },
            entries,
        )

    require.assert_called_once_with(
        module,
        client,
        "EC2",
        {
            "create_managed_prefix_list": (
                "AddressFamily",
                "MaxEntries",
                "PrefixListName",
                "Entries",
                "ClientToken",
            )
        },
    )
    assert result == (
        {
            "AddressFamily": "IPv4",
            "MaxEntries": 1,
            "OwnerId": "123456789012",
            "PrefixListId": "pl-new",
            "PrefixListName": "main",
            "State": "create-in-progress",
            "Version": 1,
        },
        entries,
    )
    get_current.assert_not_called()


def test_create_retries_reuse_the_client_token():
    raw_client = Mock()
    raw_client.create_managed_prefix_list.side_effect = [
        plugin.ClientError({"Error": {"Code": "Throttling", "Message": "slow down"}}, "CreateManagedPrefixList"),
        {"PrefixList": prefix_list(State="create-in-progress")},
    ]
    client = RetryingBotoClientWrapper(raw_client, plugin.AWSRetry.jittered_backoff(delay=0))
    module = FakeModule({"name": "main", "tags": None, "wait": False})
    with patch.object(plugin, "require_client_methods"):
        plugin.create_prefix_list(
            client,
            module,
            OWNER,
            {"address_family": "IPv4", "max_entries": 1, "prefix_list_name": "main"},
            [{"cidr": "192.0.2.0/24"}],
        )

    first, second = raw_client.create_managed_prefix_list.call_args_list
    assert first.kwargs["ClientToken"]
    assert first.kwargs["ClientToken"] == second.kwargs["ClientToken"]


def test_additive_check_mode_preserves_unmanaged_tags():
    current = {
        "AddressFamily": "IPv4",
        "MaxEntries": 1,
        "PrefixListId": "pl-1",
        "PrefixListName": "main",
        "Tags": [
            {"Key": "keep", "Value": "yes"},
            {"Key": "managed", "Value": "old"},
        ],
    }
    entries = [{"Cidr": "10.0.0.0/8"}]
    module = FakeModule(
        {
            "address_family": "IPv4",
            "entries": [{"cidr": "10.0.0.0/8"}],
            "name": "main",
            "purge_tags": False,
            "tags": {"managed": "new"},
            "wait": False,
        },
        check_mode=True,
    )
    with (
        patch.object(plugin, "get_current", return_value=(current, entries)),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(Mock(), module, OWNER)

    assert raised.value.values["prefix_list"]["tags"] == {"keep": "yes", "managed": "new"}


def test_entry_replacement_is_one_request_before_shrinking():
    client = Mock()
    module = FakeModule(
        {
            "address_family": "IPv4",
            "entries": [{"cidr": "192.0.2.0/24"}],
            "max_entries": 1,
            "name": "main",
            "purge_tags": True,
            "tags": None,
            "wait": False,
        }
    )
    initial = {
        "AddressFamily": "IPv4",
        "MaxEntries": 2,
        "PrefixListId": "pl-1",
        "PrefixListName": "main",
        "Version": 1,
    }
    replaced = dict(initial, Version=2)
    resized = dict(initial, MaxEntries=1, Version=3)
    with (
        patch.object(
            plugin,
            "get_current",
            return_value=(initial, [{"Cidr": "10.0.0.0/8"}, {"Cidr": "172.16.0.0/12"}]),
        ),
        patch.object(plugin, "describe_prefix_list", return_value=replaced),
        patch.object(plugin, "modify_prefix_list", return_value=resized) as modify,
        patch.object(plugin, "wait_for_ready_state") as wait_for_ready_state,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert raised.value.values["changed"]
    assert modify.call_args_list == [
        call(
            client,
            module,
            initial,
            changed=False,
            add_entries=[{"cidr": "192.0.2.0/24"}],
            remove_entries=[{"cidr": "10.0.0.0/8"}, {"cidr": "172.16.0.0/12"}],
        ),
        call(client, module, replaced, changed=True, max_entries=1),
    ]
    wait_for_ready_state.assert_called_once_with(client, module, "pl-1", changed=True, deadline=ANY)
    assert raised.value.values["prefix_list"]["entries"] == [{"cidr": "192.0.2.0/24"}]


def test_present_entries_must_be_unique_and_fit():
    base = {"address_family": "IPv4", "name": "main", "state": "present", "tags": None}
    cases = [
        (
            dict(base, entries=[{"cidr": "10.0.0.0/8"}, {"cidr": "192.0.2.0/24"}], max_entries=1),
            "max_entries must be at least the number of entries",
        ),
        (
            dict(
                base,
                entries=[{"cidr": "10.0.0.0/8"}, {"cidr": "10.0.0.0/8"}],
            ),
            "entries[].cidr values must be unique",
        ),
        (
            dict(base, entries=[{"cidr": "not-a-cidr"}]),
            "entries[].cidr must be a valid CIDR: not-a-cidr",
        ),
        (
            dict(base, entries=[{"cidr": "2001:db8::/32"}]),
            "entries[].cidr must match address_family IPv4: 2001:db8::/32",
        ),
        (
            dict(
                base,
                entries=[{"cidr": "192.0.2.0/24", "description": "d" * 256}],
            ),
            "entries[].description must contain at most 255 characters",
        ),
    ]
    for params, message in cases:
        assert_module_rejects(plugin, params, message)


@pytest.mark.parametrize("check_mode", [False, True])
def test_empty_entries_reach_ec2(check_mode):
    # Live: EC2 creates a prefix list without entries, and a modify may remove every entry.
    client = Mock()
    module = FakeModule(present_params([], max_entries=1, wait=True), check_mode=check_mode, client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "get_aws_account_id", return_value=OWNER),
        patch.object(plugin, "ensure_present") as ensure_present,
    ):
        plugin.main()

    ensure_present.assert_called_once()


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"entries": None}, "state is present but all of the following are missing: entries"),
        ({"entries": [], "max_entries": 0}, "max_entries must be at least 1"),
    ],
    ids=["null-entries", "zero-size"],
)
def test_inputs_that_would_fail_after_a_write_are_rejected_before_aws(overrides, message):
    # A zero size fails only in the resize, after the entries of an existing prefix list are removed.
    module = FakeModule(dict(present_params(wait=True), **overrides), client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "ensure_present") as ensure_present,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values["msg"] == message
    ensure_present.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
def test_create_without_entries_or_max_entries_fails_before_any_write(check_mode):
    # max_entries defaults to the number of entries, and EC2 rejects a prefix list that holds none.
    client = Mock()
    module = FakeModule(present_params([]), check_mode=check_mode)
    with (
        patch.object(plugin, "get_current", return_value=(None, [])),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert raised.value.values["msg"] == (
        "max_entries is required to create an EC2 VPC managed prefix list without entries"
    )
    client.create_managed_prefix_list.assert_not_called()


def test_empty_entries_remove_every_entry_of_an_existing_prefix_list():
    client = Mock()
    module = FakeModule(present_params([]))
    with (
        patch.object(plugin, "get_current", return_value=(prefix_list(), [{"Cidr": "10.0.0.0/8"}])),
        patch.object(plugin, "modify_prefix_list", return_value=prefix_list(Version=2)) as modify,
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert modify.call_args.kwargs["remove_entries"] == [{"cidr": "10.0.0.0/8"}]
    assert not modify.call_args.kwargs.get("add_entries")
    assert raised.value.values["changed"] is True
    assert raised.value.values["prefix_list"]["entries"] == []


def present_params(entries=None, **overrides):
    return dict(
        {
            "address_family": "IPv4",
            "entries": [{"cidr": "192.0.2.0/24"}] if entries is None else entries,
            "max_entries": None,
            "name": "main",
            "purge_tags": True,
            "state": "present",
            "tags": None,
            "wait": False,
        },
        **overrides,
    )


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("name", ["", " "])
def test_absent_with_a_blank_name_still_looks_up_the_prefix_list(name, check_mode):
    client = Mock()
    module = FakeModule(present_params(name=name, state="absent", wait=True), check_mode=check_mode, client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "get_aws_account_id", return_value=OWNER),
        patch.object(plugin, "ensure_absent") as ensure_absent,
    ):
        plugin.main()

    ensure_absent.assert_called_once_with(client, module, OWNER)


def test_tag_keys_may_contain_128_characters_but_not_129():
    params = {
        "address_family": "IPv4",
        "entries": [{"cidr": "10.0.0.0/8"}],
        "max_entries": None,
        "name": "main",
        "purge_tags": True,
        "state": "present",
        "tags": {"k" * 128: "v"},
        "wait": False,
    }
    module = FakeModule(params, client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "get_aws_account_id", return_value=OWNER),
        patch.object(plugin, "ensure_present") as ensure_present,
    ):
        plugin.main()

    ensure_present.assert_called_once_with(module.client(), module, OWNER)

    params["tags"] = {"k" * 129: "v"}
    assert_module_rejects(plugin, params, "tag keys must contain 1 to 128 characters and values at most 256 characters")


def test_present_waits_for_an_existing_modification_and_rechecks():
    client = Mock()
    module = FakeModule(
        {
            "address_family": "IPv4",
            "entries": [{"cidr": "10.0.0.0/8"}],
            "max_entries": 1,
            "name": "main",
            "purge_tags": True,
            "tags": None,
            "wait": False,
        }
    )
    transitioning = {
        "AddressFamily": "IPv4",
        "MaxEntries": 2,
        "PrefixListId": "pl-1",
        "PrefixListName": "main",
        "State": "modify-in-progress",
    }
    ready = dict(transitioning, MaxEntries=1, State="modify-complete")
    with (
        patch.object(
            plugin,
            "get_current",
            side_effect=[
                (transitioning, [{"Cidr": "10.0.0.0/8"}]),
                (ready, [{"Cidr": "10.0.0.0/8"}]),
            ],
        ),
        patch.object(plugin, "wait_for_ready_state") as wait_for_ready_state,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, module, OWNER)

    wait_for_ready_state.assert_called_once_with(client, module, "pl-1", deadline=ANY)
    assert not raised.value.values["changed"]
    client.modify_managed_prefix_list.assert_not_called()


def test_absent_does_not_repeat_an_in_progress_delete():
    client = Mock()
    module = FakeModule({"name": "main", "wait": False})
    current = {
        "PrefixListId": "pl-1",
        "PrefixListName": "main",
        "State": "delete-in-progress",
    }
    with (
        patch.object(
            plugin,
            "get_customer_managed_prefix_list_by_name",
            return_value=current,
        ),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module, OWNER)

    assert not raised.value.values["changed"]
    client.delete_managed_prefix_list.assert_not_called()


def test_absent_reports_unchanged_when_prefix_list_disappears():
    client = Mock()
    client.delete_managed_prefix_list.side_effect = plugin.ClientError(
        {"Error": {"Code": "InvalidPrefixListID.NotFound", "Message": "gone"}},
        "DeleteManagedPrefixList",
    )
    module = FakeModule({"name": "main", "wait": True})
    current = {
        "PrefixListId": "pl-1",
        "PrefixListName": "main",
        "State": "create-complete",
    }
    with (
        patch.object(
            plugin,
            "get_customer_managed_prefix_list_by_name",
            return_value=current,
        ),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "wait_for_prefix_list_state") as wait,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module, OWNER)

    assert raised.value.values == {
        "changed": False,
        "name": "main",
        "prefix_list_id": "pl-1",
        "state": "absent",
    }
    wait.assert_not_called()


def test_lookup_ignores_delete_complete_tombstones():
    module = FakeModule({"name": "main"})
    active = {
        "AddressFamily": "IPv4",
        "MaxEntries": 1,
        "OwnerId": "123456789012",
        "PrefixListId": "pl-new",
        "PrefixListName": "main",
        "State": "create-complete",
        "Version": 1,
    }
    with patch.object(
        plugin,
        "query_list",
        return_value=[
            {
                "AddressFamily": "IPv4",
                "MaxEntries": 1,
                "OwnerId": "123456789012",
                "PrefixListId": "pl-old",
                "PrefixListName": "main",
                "State": "delete-complete",
                "Version": 1,
            },
            active,
        ],
    ):
        assert plugin.get_customer_managed_prefix_list_by_name(Mock(), module, OWNER) == active


@pytest.mark.parametrize("check_mode", [False, True])
def test_address_family_change_preserves_prefix_list(check_mode):
    module = FakeModule(
        {
            "address_family": "IPv6",
            "entries": [{"cidr": "2001:db8::/32"}],
            "name": "main",
            "purge_tags": True,
            "tags": {"new": "value"},
            "wait": False,
        },
        check_mode=check_mode,
    )
    current = {
        "AddressFamily": "IPv4",
        "MaxEntries": 1,
        "PrefixListId": "pl-old",
        "PrefixListName": "main",
        "Version": 1,
    }
    client = Mock()
    with (
        patch.object(plugin, "get_current", return_value=(current, [{"Cidr": "10.0.0.0/8"}])),
        patch.object(plugin, "delete_prefix_list") as delete,
        patch.object(plugin, "create_prefix_list") as create,
        patch.object(plugin, "modify_prefix_list") as modify,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert "address_family cannot be changed" in raised.value.values["msg"]
    delete.assert_not_called()
    create.assert_not_called()
    modify.assert_not_called()
    assert not client.mock_calls


def test_waited_update_fails_when_another_writer_changes_the_prefix_list():
    module = FakeModule(
        {
            "address_family": "IPv4",
            "entries": [{"cidr": "10.0.0.0/8"}, {"cidr": "192.0.2.0/24"}],
            "name": "main",
            "purge_tags": True,
            "tags": None,
            "wait": True,
        }
    )
    current = {
        "AddressFamily": "IPv4",
        "MaxEntries": 1,
        "PrefixListId": "pl-old",
        "PrefixListName": "main",
        "Version": 1,
    }
    grown = dict(current, MaxEntries=2, Version=2)
    # A concurrent writer resized the prefix list before the re-read.
    reread = dict(current, MaxEntries=3, Version=4)
    client = Mock()
    with (
        patch.object(
            plugin,
            "get_current",
            side_effect=[(current, [{"Cidr": "10.0.0.0/8"}]), (reread, [{"Cidr": "10.0.0.0/8"}])],
        ),
        patch.object(plugin, "describe_prefix_list", return_value=grown),
        patch.object(plugin, "wait_for_ready_state"),
        patch.object(plugin, "delete_prefix_list") as delete,
        patch.object(plugin, "create_prefix_list") as create,
        patch.object(plugin, "modify_prefix_list") as modify,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert raised.value.values["changed"] is True
    assert "another writer may have changed it" in raised.value.values["msg"]
    assert raised.value.values["current"]["max_entries"] == 3
    assert modify.call_args_list == [
        call(client, module, current, changed=False, max_entries=2),
        call(client, module, grown, changed=True, add_entries=[{"cidr": "192.0.2.0/24"}], remove_entries=None),
    ]
    delete.assert_not_called()
    create.assert_not_called()


@pytest.mark.parametrize(
    "name,state",
    [("managed_prefix_list_ready", "restore-complete"), ("managed_prefix_list_deleted", "delete-complete")],
)
def test_prefix_list_waiter_accepts_completed_state(name, state):
    config = WaiterModel({"version": 2, "waiters": plugin.EC2_WAITER_MODEL_DATA}).get_waiter(name)
    operation = Mock(return_value={"PrefixLists": [{"State": state}]})
    waiter = Waiter(name, config, operation)
    waiter.wait(PrefixListIds=["pl-1"], WaiterConfig={"Delay": 0, "MaxAttempts": 1})


@pytest.mark.parametrize("state", ["create-in-progress", "modify-in-progress", "restore-in-progress"])
@pytest.mark.parametrize("wait_enabled,check_mode", [(True, False), (False, False), (True, True), (False, True)])
def test_matching_prefix_list_readiness(state, wait_enabled, check_mode):
    module = FakeModule(
        {
            "name": "example",
            "address_family": "IPv4",
            "entries": [{"cidr": "10.0.0.0/8"}],
            "tags": None,
            "purge_tags": True,
            "wait": wait_enabled,
        },
        check_mode=check_mode,
    )
    current = {
        "PrefixListId": "pl-1",
        "PrefixListName": "example",
        "AddressFamily": "IPv4",
        "MaxEntries": 1,
        "Version": 1,
        "State": state,
    }
    entries = [{"Cidr": "10.0.0.0/8"}]
    ready = dict(current, State="modify-complete")
    client = Mock()
    with (
        patch.object(plugin, "get_current", side_effect=[(current, entries), (ready, entries)]),
        patch.object(plugin, "wait_for_ready_state") as wait,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert result.value.values["changed"] is False
    assert client.mock_calls == []
    if wait_enabled:
        # Check mode waits, read-only, like a real run and returns the state it reads afterwards.
        wait.assert_called_once_with(client, module, "pl-1", deadline=ANY)
        assert result.value.values["prefix_list"]["state"] == "modify-complete"
    else:
        wait.assert_not_called()
        assert result.value.values["prefix_list"]["state"] == state


@pytest.mark.parametrize("state", sorted(plugin.IN_PROGRESS_STATES))
def test_check_mode_change_on_an_in_progress_prefix_list_waits_and_predicts_from_the_settled_list(state):
    # A real run waits for the transition before changing tags, even when wait=false.
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}], tags={"Env": "test"}), check_mode=True)
    settled_state = state.replace("-in-progress", "-complete")
    with (
        patch.object(
            plugin,
            "get_current",
            side_effect=[
                (prefix_list(State=state, Tags=[]), [{"Cidr": "10.0.0.0/8"}]),
                (prefix_list(State=settled_state, Tags=[]), [{"Cidr": "10.0.0.0/8"}]),
            ],
        ) as get_current,
        patch.object(plugin, "wait_for_ready_state") as wait,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert result.value.values["changed"] is True
    assert result.value.values["prefix_list"]["state"] == settled_state
    assert result.value.values["prefix_list"]["tags"] == {"Env": "test"}
    wait.assert_called_once_with(client, module, "pl-1", deadline=ANY)
    assert get_current.call_count == 2
    assert client.mock_calls == []


TWO_CIDRS = ["10.0.0.0/8", "172.16.0.0/12"]
THREE_CIDRS = TWO_CIDRS + ["192.0.2.0/24"]


@pytest.mark.parametrize(
    "in_flight_size,in_flight_cidrs,settled_size,settled_cidrs,desired_cidrs,wait_enabled,changed,waits",
    [
        # Live: a grow 2 -> 3 sent without wait stays modify-in-progress for about 5 s and reports size 2 until then.
        (2, TWO_CIDRS, 3, TWO_CIDRS, TWO_CIDRS, False, False, 1),
        (2, TWO_CIDRS, 3, TWO_CIDRS, TWO_CIDRS, True, False, 1),
        # Live: GetManagedPrefixListEntries returns the entries from before an addition until it completes.
        (3, TWO_CIDRS, 3, THREE_CIDRS, THREE_CIDRS, False, False, 1),
        (3, TWO_CIDRS, 3, THREE_CIDRS, THREE_CIDRS, True, False, 1),
        # A shrink 3 -> 2 started elsewhere while the caller wants 3: with wait, the real run waits and grows it back.
        (3, TWO_CIDRS, 2, TWO_CIDRS, TWO_CIDRS, True, True, 1),
        # Without wait and without a change against the described list, neither run waits.
        (3, TWO_CIDRS, 2, TWO_CIDRS, TWO_CIDRS, False, False, 0),
    ],
)
def test_check_mode_waits_for_an_in_flight_change_like_a_real_run(
    in_flight_size, in_flight_cidrs, settled_size, settled_cidrs, desired_cidrs, wait_enabled, changed, waits
):
    in_flight = prefix_list(MaxEntries=in_flight_size, State="modify-in-progress", Tags=[])
    stored = {}
    reads = []

    def get_current(*args, **kwargs):
        # The first read sees the in-flight change; every later read sees the settled, stored list.
        reads.append(True)
        if len(reads) == 1:
            return dict(in_flight), [{"Cidr": cidr} for cidr in in_flight_cidrs]

        return dict(stored["prefix_list"], State="modify-complete"), [{"Cidr": cidr} for cidr in stored["cidrs"]]

    def modify(client, module, current, changed=False, max_entries=None, add_entries=None, remove_entries=None):
        # Live: the response is modify-in-progress, reports the size before the request, and omits Tags.
        response = dict(stored["prefix_list"], State="modify-in-progress")
        del response["Tags"]
        if max_entries is not None:
            stored["prefix_list"]["MaxEntries"] = max_entries

        return response

    def run(check_mode):
        reads.clear()
        stored["prefix_list"] = prefix_list(MaxEntries=settled_size, Tags=[])
        stored["cidrs"] = list(settled_cidrs)
        client = Mock()
        module = FakeModule(
            present_params(
                [{"cidr": cidr} for cidr in desired_cidrs], max_entries=3, state="present", wait=wait_enabled
            ),
            check_mode=check_mode,
        )
        with (
            patch.object(plugin, "get_current", side_effect=get_current),
            patch.object(plugin, "modify_prefix_list", side_effect=modify) as modify_prefix_list,
            patch.object(
                plugin, "describe_prefix_list", side_effect=lambda *args, **kwargs: dict(stored["prefix_list"])
            ),
            patch.object(plugin, "wait_for_ready_state") as wait,
            pytest.raises(ModuleExit) as result,
        ):
            plugin.ensure_present(client, module, OWNER)

        return result.value.values, modify_prefix_list, wait, client, module

    predicted, check_modify, check_wait, check_client, check_module = run(check_mode=True)
    returned, real_modify = run(check_mode=False)[:2]

    check_modify.assert_not_called()
    assert check_client.mock_calls == []
    assert check_wait.call_args_list == [call(check_client, check_module, "pl-1", deadline=ANY)] * waits
    assert real_modify.called is changed
    assert predicted["changed"] is returned["changed"] is changed
    assert returned["prefix_list"]["max_entries"] == 3
    assert returned["prefix_list"]["state"] == ("modify-complete" if waits else "modify-in-progress")
    for key in ("entries", "max_entries", "state"):
        assert predicted["prefix_list"][key] == returned["prefix_list"][key]


@pytest.mark.parametrize("wait_enabled", [True, False])
def test_check_mode_create_without_tags_predicts_empty_tags(wait_enabled):
    # EC2 returns Tags: [] for an untagged prefix list, in the create response and in describes.
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}], wait=wait_enabled), check_mode=True)
    with (
        patch.object(plugin, "get_current", return_value=(None, None)),
        patch.object(plugin, "create_prefix_list") as create,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert result.value.values["changed"] is True
    assert result.value.values["prefix_list"]["tags"] == {}
    create.assert_not_called()
    assert client.mock_calls == []


@pytest.mark.parametrize(
    "params,described_entries,expected_state",
    [
        # Entry change: ModifyManagedPrefixList leaves the list modify-in-progress until it completes.
        ({}, [{"Cidr": "10.0.0.0/8"}, {"Cidr": "192.0.2.0/24"}], None),
        # Resize only.
        ({"max_entries": 1}, [{"Cidr": "10.0.0.0/8"}], None),
        # Tag-only changes do not modify the prefix list itself.
        ({"tags": {"Env": "test"}}, [{"Cidr": "10.0.0.0/8"}], "create-complete"),
    ],
)
@pytest.mark.parametrize("wait_enabled", [True, False])
def test_check_mode_update_predicts_the_modified_state(params, described_entries, expected_state, wait_enabled):
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}], wait=wait_enabled, **params), check_mode=True)
    current = prefix_list(MaxEntries=2, State="create-complete", Tags=[])
    with (
        patch.object(plugin, "get_current", return_value=(current, described_entries)),
        patch.object(plugin, "update_prefix_list") as update,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert result.value.values["changed"] is True
    assert result.value.values["prefix_list"]["state"] == (
        expected_state or ("modify-complete" if wait_enabled else "modify-in-progress")
    )
    # Without wait, the real run returns the shrink response, which still reports the described size.
    assert result.value.values["prefix_list"]["max_entries"] == (params.get("max_entries", 2) if wait_enabled else 2)
    update.assert_not_called()
    assert client.mock_calls == []


@pytest.mark.parametrize(
    "described_size,described_cidrs,max_entries,desired_cidrs,resize_is_last",
    [
        # Grow only.
        (2, ["10.0.0.0/8", "172.16.0.0/12"], 3, ["10.0.0.0/8", "172.16.0.0/12"], True),
        # Shrink only.
        (3, ["10.0.0.0/8", "172.16.0.0/12"], 2, ["10.0.0.0/8", "172.16.0.0/12"], True),
        # Entry change, then shrink.
        (2, ["10.0.0.0/8", "172.16.0.0/12"], 1, ["10.0.0.0/8"], True),
        # Grow, then entry change.
        (1, ["172.16.0.0/12"], 2, ["10.0.0.0/8", "172.16.0.0/12"], False),
        # Entry change only.
        (2, ["172.16.0.0/12"], 2, ["10.0.0.0/8"], False),
    ],
)
def test_check_mode_without_wait_predicts_the_size_a_real_run_returns(
    described_size, described_cidrs, max_entries, desired_cidrs, resize_is_last
):
    described = prefix_list(MaxEntries=described_size, Tags=[])
    stored = {}

    def modify(client, module, current, changed=False, max_entries=None, add_entries=None, remove_entries=None):
        # Live: the response is modify-in-progress, reports the size before the request, and omits Tags.
        response = dict(stored, State="modify-in-progress")
        del response["Tags"]
        if max_entries is None:
            stored["Version"] += 1
        else:
            stored["MaxEntries"] = max_entries

        return response

    def run(check_mode):
        stored.clear()
        stored.update(described)
        module = FakeModule(
            present_params([{"cidr": cidr} for cidr in desired_cidrs], max_entries=max_entries, state="present"),
            check_mode=check_mode,
        )
        with (
            patch.object(plugin, "get_current", return_value=(described, [{"Cidr": cidr} for cidr in described_cidrs])),
            patch.object(plugin, "modify_prefix_list", side_effect=modify) as modify_prefix_list,
            patch.object(plugin, "describe_prefix_list", side_effect=lambda *args, **kwargs: dict(stored)),
            patch.object(plugin, "wait_for_ready_state"),
            pytest.raises(ModuleExit) as result,
        ):
            plugin.ensure_present(Mock(), module, OWNER)

        return result.value.values, modify_prefix_list

    predicted, check_modify = run(check_mode=True)
    returned, real_modify = run(check_mode=False)

    check_modify.assert_not_called()
    assert ("max_entries" in real_modify.call_args.kwargs) is resize_is_last
    assert returned["prefix_list"]["max_entries"] == (described_size if resize_is_last else max_entries)
    assert returned["prefix_list"]["state"] == "modify-in-progress"
    for key in ("max_entries", "state"):
        assert predicted["prefix_list"][key] == returned["prefix_list"][key]

    assert predicted["changed"] is returned["changed"] is True


def test_add_entries_without_wait_returns_modified_version_and_state():
    current = {
        "PrefixListId": "pl-1",
        "PrefixListName": "example",
        "AddressFamily": "IPv4",
        "MaxEntries": 2,
        "OwnerId": "123456789012",
        "Version": 3,
        "State": "modify-complete",
    }
    updated = dict(current, Version=4, State="modify-in-progress")
    client = Mock(modify_managed_prefix_list=Mock(return_value={"PrefixList": updated}))
    module = FakeModule(
        {
            "name": "example",
            "address_family": "IPv4",
            "entries": [{"cidr": "10.0.0.0/8"}, {"cidr": "192.0.2.0/24"}],
            "tags": None,
            "purge_tags": True,
            "wait": False,
        }
    )
    with (
        patch.object(plugin, "get_current", return_value=(current, [{"Cidr": "10.0.0.0/8"}])),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "wait_for_ready_state") as wait,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert result.value.values["changed"] is True
    assert result.value.values["prefix_list"]["version"] == 4
    assert result.value.values["prefix_list"]["state"] == "modify-in-progress"
    client.modify_managed_prefix_list.assert_called_once_with(
        PrefixListId="pl-1", CurrentVersion=3, AddEntries=[{"Cidr": "192.0.2.0/24"}], aws_retry=True
    )
    wait.assert_not_called()


def prefix_list(**overrides):
    return dict(
        {
            "AddressFamily": "IPv4",
            "MaxEntries": 1,
            "OwnerId": OWNER,
            "PrefixListId": "pl-1",
            "PrefixListName": "main",
            "State": "modify-complete",
            "Version": 1,
        },
        **overrides,
    )


def cidrs(start, count):
    return [{"cidr": f"10.{index // 256}.{index % 256}.0/24"} for index in range(start, start + count)]


def test_description_change_is_one_addition_without_removal():
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8", "description": "new"}]))
    current = prefix_list()
    with (
        patch.object(plugin, "get_current", return_value=(current, [{"Cidr": "10.0.0.0/8", "Description": "old"}])),
        patch.object(plugin, "modify_prefix_list", return_value=prefix_list(Version=2)) as modify,
        patch.object(plugin, "wait_for_ready_state") as wait,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert result.value.values["changed"] is True
    modify.assert_called_once_with(
        client,
        module,
        current,
        changed=False,
        add_entries=[{"cidr": "10.0.0.0/8", "description": "new"}],
        remove_entries=None,
    )
    wait.assert_not_called()


def test_max_entries_headroom_avoids_resizing():
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}, {"cidr": "192.0.2.0/24"}], max_entries=10))
    current = prefix_list(MaxEntries=10)
    with (
        patch.object(plugin, "get_current", return_value=(current, [{"Cidr": "10.0.0.0/8"}])),
        patch.object(plugin, "modify_prefix_list", return_value=prefix_list(MaxEntries=10, Version=2)) as modify,
        pytest.raises(ModuleExit),
    ):
        plugin.ensure_present(client, module, OWNER)

    modify.assert_called_once_with(
        client, module, current, changed=False, add_entries=[{"cidr": "192.0.2.0/24"}], remove_entries=None
    )


def test_empty_description_matches_an_entry_without_description():
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8", "description": ""}]))
    with (
        patch.object(plugin, "get_current", return_value=(prefix_list(), [{"Cidr": "10.0.0.0/8"}])),
        patch.object(plugin, "modify_prefix_list") as modify,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert result.value.values["changed"] is False
    modify.assert_not_called()


def test_empty_description_clears_a_description_without_sending_it():
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8", "description": ""}]))
    current = prefix_list()
    with (
        patch.object(plugin, "get_current", return_value=(current, [{"Cidr": "10.0.0.0/8", "Description": "old"}])),
        patch.object(plugin, "modify_prefix_list", return_value=prefix_list(Version=2)) as modify,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert result.value.values["changed"] is True
    modify.assert_called_once_with(
        client, module, current, changed=False, add_entries=[{"cidr": "10.0.0.0/8"}], remove_entries=None
    )


# Live: EC2 stores no description, and rejects a tag key, made only of any of these.
BLANK_TEXT = [
    " ",
    "   ",
    "\t\n\r",
    "\N{NEXT LINE}",
    "\N{NO-BREAK SPACE}",
    "\N{FIGURE SPACE}",
    "\N{IDEOGRAPHIC SPACE}",
    " \N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR} ",
]


def run_present_main(params, current, described_entries, check_mode=False, client=None):
    """Run main() through ensure_present for a prefix list that get_current reads; return the result and mocks."""
    module = FakeModule(present_params(**params), check_mode=check_mode, client=client or Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "get_aws_account_id", return_value=OWNER),
        patch.object(plugin, "get_current", return_value=(current, described_entries)),
        patch.object(plugin, "modify_prefix_list", return_value=prefix_list(Version=2)) as modify,
        patch.object(plugin, "reconcile_ec2_tags") as reconcile,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.main()

    return result.value.values, modify, reconcile


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("description", BLANK_TEXT + [" " * 256])
def test_whitespace_description_matches_an_entry_without_description(description, check_mode):
    # Live: EC2 stores no description for one made only of whitespace, and re-adding the CIDR with it is rejected
    # (InvalidPrefixListModification: an entry with the CIDR and description (null) already exists).
    result, modify, _reconcile = run_present_main(
        {"entries": [{"cidr": "10.0.0.0/8", "description": description}]},
        prefix_list(),
        [{"Cidr": "10.0.0.0/8"}],
        check_mode=check_mode,
    )

    assert result["changed"] is False
    assert result["prefix_list"]["entries"] == [{"cidr": "10.0.0.0/8"}]
    modify.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
def test_whitespace_description_clears_a_description_without_sending_it(check_mode):
    current = prefix_list()
    result, modify, _reconcile = run_present_main(
        {"entries": [{"cidr": "10.0.0.0/8", "description": " "}]},
        current,
        [{"Cidr": "10.0.0.0/8", "Description": "old"}],
        check_mode=check_mode,
    )

    assert result["changed"] is True
    assert result["prefix_list"]["entries"] == [{"cidr": "10.0.0.0/8"}]
    if check_mode:
        modify.assert_not_called()
    else:
        modify.assert_called_once_with(
            ANY, ANY, current, changed=False, add_entries=[{"cidr": "10.0.0.0/8"}], remove_entries=None
        )


@pytest.mark.parametrize("check_mode", [False, True])
def test_create_sends_and_predicts_descriptions_and_tag_values_as_ec2_stores_them(check_mode):
    # Live: EC2 drops a whitespace-only description and stores a tag value of only spaces, tabs, and line breaks as "".
    # It stores padded descriptions and values, and other whitespace values, as sent; \x0b is invalid XML it rejects.
    client = Mock()
    client.create_managed_prefix_list.return_value = {
        "PrefixList": prefix_list(MaxEntries=5, State="create-in-progress")
    }
    result, _modify, _reconcile = run_present_main(
        {
            "entries": [
                {"cidr": "10.0.0.0/8", "description": " \t"},
                {"cidr": "172.16.0.0/12", "description": "web "},
                {"cidr": "192.0.2.0/24", "description": "\N{ZERO WIDTH SPACE}"},
                {"cidr": "198.51.100.0/24", "description": "\x0b"},
                {"cidr": "203.0.113.0/24"},
            ],
            "tags": {"Blank": " \t\n\r", "Nbsp": "\N{NO-BREAK SPACE}", "Pad": " x "},
        },
        None,
        None,
        check_mode=check_mode,
        client=client,
    )

    expected_entries = [
        {"cidr": "10.0.0.0/8"},
        {"cidr": "172.16.0.0/12", "description": "web "},
        {"cidr": "192.0.2.0/24", "description": "\N{ZERO WIDTH SPACE}"},
        {"cidr": "198.51.100.0/24", "description": "\x0b"},
        {"cidr": "203.0.113.0/24"},
    ]
    expected_tags = {"Blank": "", "Nbsp": "\N{NO-BREAK SPACE}", "Pad": " x "}
    assert result["changed"] is True
    assert result["prefix_list"]["entries"] == expected_entries
    if check_mode:
        assert result["prefix_list"]["tags"] == expected_tags
        client.create_managed_prefix_list.assert_not_called()
    else:
        request = client.create_managed_prefix_list.call_args.kwargs
        assert request["Entries"] == [
            {"Cidr": entry["cidr"], **({"Description": entry["description"]} if "description" in entry else {})}
            for entry in expected_entries
        ]
        assert request["TagSpecifications"] == [
            {
                "ResourceType": "prefix-list",
                "Tags": [{"Key": key, "Value": value} for key, value in expected_tags.items()],
            }
        ]


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("key", BLANK_TEXT)
def test_blank_tag_keys_are_rejected_before_any_aws_call(key, check_mode):
    # Live: EC2 rejects them (InvalidParameterValue), after any entry or size change of the same run.
    client = Mock()
    module = FakeModule(present_params(tags={key: "x"}, wait=True), check_mode=check_mode, client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(module, "client") as connect,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values == {"msg": "tag keys must not be blank"}
    connect.assert_not_called()
    assert client.mock_calls == []


@pytest.mark.parametrize("check_mode", [False, True])
def test_blank_tag_values_match_the_empty_value_ec2_stores(check_mode):
    result, _modify, reconcile = run_present_main(
        {"tags": {"Env": " ", "Pad": "x "}},
        prefix_list(Tags=[{"Key": "Env", "Value": ""}, {"Key": "Pad", "Value": "x "}]),
        [{"Cidr": "192.0.2.0/24"}],
        check_mode=check_mode,
    )

    assert result["changed"] is False
    assert result["prefix_list"]["tags"] == {"Env": "", "Pad": "x "}
    reconcile.assert_not_called()


def test_omitted_max_entries_never_shrinks_an_existing_prefix_list():
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}]))
    current = prefix_list(MaxEntries=10)
    with (
        patch.object(plugin, "get_current", return_value=(current, [{"Cidr": "10.0.0.0/8"}])),
        patch.object(plugin, "modify_prefix_list") as modify,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert result.value.values["changed"] is False
    assert result.value.values["prefix_list"]["max_entries"] == 10
    modify.assert_not_called()


def test_omitted_max_entries_keeps_headroom_when_entries_change():
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}, {"cidr": "192.0.2.0/24"}]))
    current = prefix_list(MaxEntries=10)
    with (
        patch.object(plugin, "get_current", return_value=(current, [{"Cidr": "10.0.0.0/8"}])),
        patch.object(plugin, "modify_prefix_list", return_value=prefix_list(MaxEntries=10, Version=2)) as modify,
        pytest.raises(ModuleExit),
    ):
        plugin.ensure_present(client, module, OWNER)

    modify.assert_called_once_with(
        client, module, current, changed=False, add_entries=[{"cidr": "192.0.2.0/24"}], remove_entries=None
    )


def test_omitted_max_entries_grows_an_existing_prefix_list_to_fit_entries():
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}, {"cidr": "192.0.2.0/24"}]))
    current = prefix_list(MaxEntries=1)
    grown = prefix_list(MaxEntries=2, Version=2)
    with (
        patch.object(plugin, "get_current", return_value=(current, [{"Cidr": "10.0.0.0/8"}])),
        patch.object(plugin, "describe_prefix_list", return_value=grown),
        patch.object(plugin, "modify_prefix_list", side_effect=[grown, prefix_list(MaxEntries=2, Version=3)]) as modify,
        patch.object(plugin, "wait_for_ready_state"),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert result.value.values["changed"] is True
    assert modify.call_args_list[0] == call(client, module, current, changed=False, max_entries=2)


def test_explicit_max_entries_shrinks_an_existing_prefix_list():
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}], max_entries=1))
    current = prefix_list(MaxEntries=10)
    with (
        patch.object(plugin, "get_current", return_value=(current, [{"Cidr": "10.0.0.0/8"}])),
        patch.object(plugin, "modify_prefix_list", return_value=prefix_list(MaxEntries=1, Version=2)) as modify,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert result.value.values["changed"] is True
    modify.assert_called_once_with(client, module, current, changed=False, max_entries=1)


def test_omitted_max_entries_creates_with_the_number_of_entries():
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}, {"cidr": "192.0.2.0/24"}]))
    created = prefix_list(MaxEntries=2)
    with (
        patch.object(plugin, "get_current", return_value=(None, None)),
        patch.object(plugin, "create_prefix_list", return_value=(created, [])) as create,
        pytest.raises(ModuleExit),
    ):
        plugin.ensure_present(client, module, OWNER)

    assert create.call_args.args[3]["max_entries"] == 2


@pytest.mark.parametrize("max_entries", [None, 400])
def test_large_replacement_never_needs_more_than_max_entries(max_entries):
    current_entries = cidrs(0, 150)
    desired_entries = cidrs(150, 150)
    client = Mock()
    module = FakeModule(present_params(desired_entries, wait=True, max_entries=max_entries))
    current = prefix_list(MaxEntries=150)
    final = prefix_list(MaxEntries=max_entries or 150, Version=7)
    with (
        patch.object(
            plugin,
            "get_current",
            side_effect=[
                (current, [{"Cidr": entry["cidr"]} for entry in current_entries]),
                (final, [{"Cidr": entry["cidr"]} for entry in desired_entries]),
            ],
        ),
        patch.object(plugin, "describe_prefix_list", return_value=current),
        patch.object(plugin, "modify_prefix_list", return_value=final) as modify,
        patch.object(plugin, "wait_for_ready_state"),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    steps = [call.kwargs for call in modify.call_args_list]
    sizes = [step["max_entries"] for step in steps if "max_entries" in step]
    assert max(sizes, default=150) == (max_entries or 150)
    entry_steps = [step for step in steps if "max_entries" not in step]
    assert [len(step.get("remove_entries") or []) for step in entry_steps] == [100, 50, 0, 0]
    assert [len(step.get("add_entries") or []) for step in entry_steps] == [0, 0, 100, 50]
    assert result.value.values["changed"] is True


def test_create_adds_entries_beyond_one_request_in_batches():
    entries = cidrs(0, 150)
    created = prefix_list(MaxEntries=150, State="create-in-progress")
    client = Mock(create_managed_prefix_list=Mock(return_value={"PrefixList": created}))
    module = FakeModule({"name": "main", "tags": None, "wait": False})
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "wait_for_ready_state") as wait,
        patch.object(plugin, "describe_prefix_list", return_value=prefix_list(MaxEntries=150)),
        patch.object(plugin, "modify_prefix_list", return_value=prefix_list(MaxEntries=150, Version=2)) as modify,
    ):
        plugin.create_prefix_list(
            client,
            module,
            OWNER,
            {"address_family": "IPv4", "max_entries": 150, "prefix_list_name": "main"},
            plugin.comparable_entries(entries),
        )

    assert len(client.create_managed_prefix_list.call_args.kwargs["Entries"]) == 100
    assert len(modify.call_args.kwargs["add_entries"]) == 50
    assert modify.call_args.kwargs["changed"] is True
    wait.assert_called_once_with(client, module, "pl-1", changed=True, deadline=ANY)


def test_create_in_batches_without_wait_keeps_the_described_tags():
    tags = [{"Key": "Name", "Value": "x"}]
    entries = cidrs(0, 150)
    created = prefix_list(MaxEntries=150, State="create-in-progress", Tags=tags)
    client = Mock(create_managed_prefix_list=Mock(return_value={"PrefixList": created}))
    module = FakeModule({"name": "main", "tags": {"Name": "x"}, "wait": False})
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "wait_for_ready_state"),
        patch.object(plugin, "describe_prefix_list", return_value=prefix_list(MaxEntries=150, Tags=tags)),
        # ModifyManagedPrefixList may return the prefix list without its tags.
        patch.object(plugin, "modify_prefix_list", return_value=prefix_list(MaxEntries=150, Tags=[], Version=2)),
    ):
        result, result_entries = plugin.create_prefix_list(
            client,
            module,
            OWNER,
            {"address_family": "IPv4", "max_entries": 150, "prefix_list_name": "main"},
            plugin.comparable_entries(entries),
        )

    assert result["Tags"] == tags
    assert result["Version"] == 2
    # Without a wait, every desired entry is reported, not only the first request's.
    assert sorted(entry["cidr"] for entry in result_entries) == sorted(entry["cidr"] for entry in entries)


@pytest.mark.parametrize(
    "name,state",
    [
        ("managed_prefix_list_ready", "create-failed"),
        ("managed_prefix_list_ready", "modify-failed"),
        ("managed_prefix_list_ready", "restore-failed"),
        ("managed_prefix_list_ready", "delete-in-progress"),
        ("managed_prefix_list_ready", "delete-complete"),
        ("managed_prefix_list_ready", "delete-failed"),
        ("managed_prefix_list_deleted", "delete-failed"),
    ],
)
def test_prefix_list_waiter_stops_on_failed_state(name, state):
    config = WaiterModel({"version": 2, "waiters": plugin.EC2_WAITER_MODEL_DATA}).get_waiter(name)
    operation = Mock(return_value={"PrefixLists": [{"State": state}]})
    waiter = Waiter(name, config, operation)
    with pytest.raises(plugin.BotoCoreError, match="terminal failure state"):
        waiter.wait(PrefixListIds=["pl-1"], WaiterConfig={"Delay": 0, "MaxAttempts": 5})

    operation.assert_called_once()


POLLED_STATES = ("create-in-progress", "modify-in-progress", "restore-in-progress")


def test_ready_waiter_handles_every_prefix_list_state():
    shapes = Loader().load_service_model("ec2", "service-2")["shapes"]
    acceptors = plugin.EC2_WAITER_MODEL_DATA["managed_prefix_list_ready"]["acceptors"]

    # Botocore keeps polling a state no acceptor matches, so only the in-progress states being awaited have none.
    assert {acceptor["expected"] for acceptor in acceptors} == set(shapes["PrefixListState"]["enum"]) - set(
        POLLED_STATES
    )


def test_ready_wait_fails_immediately_when_the_prefix_list_is_deleting():
    module = FakeModule({"wait_delay": 1, "wait_timeout": 600})
    client = Mock()
    client.describe_managed_prefix_lists.return_value = {
        "PrefixLists": [{"PrefixListId": "pl-1", "State": "delete-in-progress"}]
    }
    waiter = Waiter(
        "managed_prefix_list_ready",
        WaiterModel({"version": 2, "waiters": plugin.EC2_WAITER_MODEL_DATA}).get_waiter("managed_prefix_list_ready"),
        client.describe_managed_prefix_lists,
    )
    with (
        patch.object(plugin, "require_client_methods"),
        patch("botocore.waiter.time.sleep") as sleep,
        patch.object(plugin, "custom_waiter", return_value=waiter),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_ready_state(client, module, "pl-1", changed=True)

    client.describe_managed_prefix_lists.assert_called_once_with(PrefixListIds=["pl-1"])
    sleep.assert_not_called()
    assert raised.value.values["msg"] == "Unable to wait for EC2 VPC managed prefix list pl-1 to become ready"
    assert raised.value.values["changed"] is True


def test_create_failed_prefix_list_failure_includes_the_state_message():
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}]))
    current = prefix_list(State="create-failed", StateMessage="Unable to create the prefix list.")
    with (
        patch.object(plugin, "get_customer_managed_prefix_list_by_name", return_value=current),
        patch.object(plugin, "require_client_methods") as require,
        patch.object(plugin, "query_list") as query,
        patch.object(plugin, "modify_prefix_list") as modify,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(Mock(), module, OWNER)

    assert raised.value.values["msg"] == (
        "EC2 VPC managed prefix list pl-1 failed to create (Unable to create the prefix list.). "
        "Remove it with state=absent before creating it again."
    )
    # The entries of a list that failed to create are not read.
    require.assert_not_called()
    query.assert_not_called()
    modify.assert_not_called()


def test_lookup_ignores_prefix_lists_owned_by_other_accounts():
    own = prefix_list()
    shared = prefix_list(OwnerId="210987654321", PrefixListId="pl-shared")
    aws_managed = prefix_list(OwnerId="AWS", PrefixListId="pl-aws")
    with patch.object(plugin, "query_list", return_value=[shared, aws_managed, own]):
        assert plugin.get_customer_managed_prefix_list_by_name(Mock(), FakeModule({"name": "main"}), OWNER) == own

    with patch.object(plugin, "query_list", return_value=[shared]):
        assert plugin.get_customer_managed_prefix_list_by_name(Mock(), FakeModule({"name": "main"}), OWNER) is None


@pytest.mark.parametrize(
    ("waiter_name", "target_state"),
    [("managed_prefix_list_ready", "ready"), ("managed_prefix_list_deleted", "deleted")],
)
def test_wait_failure_names_target_state(waiter_name, target_state):
    module = FakeModule({"wait_delay": 1, "wait_timeout": 60})
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "custom_waiter", return_value=failing_waiter()),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_prefix_list_state(Mock(), module, "pl-1", waiter_name)

    assert raised.value.values["msg"] == f"Unable to wait for EC2 VPC managed prefix list pl-1 to become {target_state}"


FAILED_RESIZE_MESSAGE = (
    "Unable to modify maximum entries from (2) to (100). The following VPC Security Group resources do not have "
    "sufficient capacity [sg-1]."
)


@pytest.mark.parametrize("waiter_name", ["managed_prefix_list_ready", "managed_prefix_list_deleted"])
@pytest.mark.parametrize("state", ["create-failed", "modify-failed", "restore-failed", "delete-failed"])
def test_wait_failure_includes_the_state_message(waiter_name, state):
    target_state = plugin.WAITER_TARGET_STATES[waiter_name]
    module = FakeModule({"wait_delay": 1, "wait_timeout": 60})
    # Live: a failed resize names the security groups without capacity only in StateMessage.
    response = {"PrefixLists": [prefix_list(State=state, StateMessage=FAILED_RESIZE_MESSAGE)]}
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "custom_waiter", return_value=failing_waiter(response)),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_prefix_list_state(Mock(), module, "pl-1", waiter_name, changed=True)

    assert raised.value.values["msg"] == (
        f"Unable to wait for EC2 VPC managed prefix list pl-1 to become {target_state} ({FAILED_RESIZE_MESSAGE})"
    )
    assert raised.value.values["changed"] is True


@pytest.mark.parametrize(
    "response",
    [{}, {"Error": {"Code": "InternalError"}}, {"PrefixLists": []}, {"PrefixLists": [{}]}],
)
def test_wait_failure_without_a_state_message_keeps_the_plain_message(response):
    module = FakeModule({"wait_delay": 1, "wait_timeout": 60})
    with (
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "custom_waiter", return_value=failing_waiter(response)),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.wait_for_prefix_list_state(Mock(), module, "pl-1", "managed_prefix_list_ready")

    assert raised.value.values["msg"] == "Unable to wait for EC2 VPC managed prefix list pl-1 to become ready"


@pytest.mark.parametrize(("description", "changed"), [("new", True), ("old", False)])
def test_tag_failure_reports_whether_entries_were_modified(description, changed):
    client = Mock()
    client.create_tags.side_effect = plugin.ClientError(
        {"Error": {"Code": "InternalError", "Message": "failed"}}, "CreateTags"
    )
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8", "description": description}], tags={"Env": "test"}))
    with (
        patch.object(
            plugin, "get_current", return_value=(prefix_list(), [{"Cidr": "10.0.0.0/8", "Description": "old"}])
        ),
        patch.object(plugin, "modify_prefix_list", return_value=prefix_list(Version=2)) as modify,
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert raised.value.values["msg"] == "Unable to tag EC2 VPC managed prefix list pl-1"
    assert raised.value.values["changed"] is changed
    assert modify.called is changed


@pytest.mark.parametrize(
    ("tags", "purge_tags", "missing"),
    [({"Env": "test"}, False, "create_tags"), ({}, True, "delete_tags")],
)
def test_missing_tag_method_fails_before_the_entries_change(tags, purge_tags, missing):
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}], tags=tags, purge_tags=purge_tags))

    def require(module, client, service, methods, changed=False):
        if missing in methods:
            module.fail_json(changed=changed, msg=f"Installed botocore does not support EC2 {missing}")

    with (
        patch.object(
            plugin,
            "get_current",
            return_value=(prefix_list(Tags=[{"Key": "Old", "Value": "x"}]), [{"Cidr": "192.0.2.0/24"}]),
        ),
        patch.object(plugin, "require_client_methods", side_effect=require),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert raised.value.values == {"changed": False, "msg": f"Installed botocore does not support EC2 {missing}"}
    client.modify_managed_prefix_list.assert_not_called()


def failing_waiter(last_response=None):
    """Return a waiter that fails as botocore does on a terminal failure state, always with a response dict."""
    return Mock(wait=Mock(side_effect=WaiterError("waiter", "terminal failure state", last_response or {})))


def test_wait_failure_after_create_reports_changed():
    client = Mock(create_managed_prefix_list=Mock(return_value={"PrefixList": prefix_list(State="create-in-progress")}))
    module = FakeModule(dict(present_params([{"cidr": "10.0.0.0/8"}], wait=True), wait_delay=1, wait_timeout=60))
    with (
        patch.object(plugin, "get_current", return_value=(None, None)),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "custom_waiter", return_value=failing_waiter()),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert raised.value.values["changed"] is True
    assert raised.value.values["msg"] == "Unable to wait for EC2 VPC managed prefix list pl-1 to become ready"


def test_wait_failure_before_any_change_reports_unchanged():
    module = FakeModule(dict(present_params([{"cidr": "10.0.0.0/8"}], wait=True), wait_delay=1, wait_timeout=60))
    with (
        patch.object(plugin, "get_current", return_value=(prefix_list(State="modify-in-progress"), [])),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "custom_waiter", return_value=failing_waiter()),
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(Mock(), module, OWNER)

    assert raised.value.values["changed"] is False


def test_tag_deltas_after_update_without_wait_use_the_described_tags():
    client = Mock()
    tags = [{"Key": "Env", "Value": "test"}, {"Key": "Old", "Value": "x"}]
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}], tags={"Env": "test", "Team": "net"}))
    with (
        patch.object(plugin, "get_current", return_value=(prefix_list(Tags=tags), [{"Cidr": "192.0.2.0/24"}])),
        # ModifyManagedPrefixList may return the prefix list without its tags.
        patch.object(
            plugin, "modify_prefix_list", return_value=prefix_list(State="modify-in-progress", Tags=[], Version=2)
        ),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "reconcile_ec2_tags") as reconcile,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    reconcile.assert_called_once_with(
        module,
        client,
        ["pl-1"],
        {"Team": "net"},
        ["Old"],
        "EC2 VPC managed prefix list",
        changed=True,
    )
    assert result.value.values["prefix_list"]["tags"] == {"Env": "test", "Team": "net"}


def test_untagged_update_without_wait_keeps_the_described_tags():
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}]))
    with (
        patch.object(
            plugin,
            "get_current",
            return_value=(prefix_list(Tags=[{"Key": "Env", "Value": "test"}]), [{"Cidr": "192.0.2.0/24"}]),
        ),
        patch.object(plugin, "modify_prefix_list", return_value=prefix_list(Version=2)),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "reconcile_ec2_tags") as reconcile,
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    reconcile.assert_not_called()
    assert result.value.values["prefix_list"]["tags"] == {"Env": "test"}


@pytest.mark.parametrize("state", sorted(plugin.IN_PROGRESS_STATES))
def test_absent_waits_for_an_in_progress_prefix_list_before_deleting(state):
    client = Mock()
    module = FakeModule({"name": "main", "wait": False})
    with (
        patch.object(plugin, "get_customer_managed_prefix_list_by_name", return_value=prefix_list(State=state)),
        patch.object(plugin, "wait_for_prefix_list_state") as wait,
        patch.object(plugin, "require_client_methods"),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module, OWNER)

    assert raised.value.values["changed"] is True
    wait.assert_called_once_with(client, module, "pl-1", "managed_prefix_list_deletable", deadline=ANY)
    client.delete_managed_prefix_list.assert_called_once_with(PrefixListId="pl-1", aws_retry=True)


@pytest.mark.parametrize("name, escaped", [("web-*", r"web-\*"), ("web-?", r"web-\?")])
def test_lookup_treats_wildcard_characters_literally(name, escaped):
    wildcard_matches = [prefix_list(PrefixListId="pl-a", PrefixListName="web-a")]
    exact = prefix_list(PrefixListId="pl-exact", PrefixListName=name)
    with patch.object(plugin, "query_list", return_value=wildcard_matches + [exact]) as query:
        assert plugin.get_customer_managed_prefix_list_by_name(Mock(), FakeModule({"name": name}), OWNER) == exact

    assert query.call_args.kwargs["Filters"] == [{"Name": "prefix-list-name", "Values": [escaped]}]

    with patch.object(plugin, "query_list", return_value=wildcard_matches):
        assert plugin.get_customer_managed_prefix_list_by_name(Mock(), FakeModule({"name": name}), OWNER) is None


def test_long_escaped_name_is_looked_up_by_prefix_and_matched_exactly():
    # Live, EC2 rejects a filter value over 255 characters, and escaping the * in this 255-character name makes 256.
    name = "a" * 254 + "*"
    exact = prefix_list(PrefixListId="pl-exact", PrefixListName=name)
    other = prefix_list(PrefixListId="pl-a", PrefixListName="a" * 255)
    with patch.object(plugin, "query_list", return_value=[other, exact]) as query:
        assert plugin.get_customer_managed_prefix_list_by_name(Mock(), FakeModule({"name": name}), OWNER) == exact

    assert query.call_args.kwargs["Filters"] == [{"Name": "prefix-list-name", "Values": ["a" * 254 + "*"]}]


@pytest.mark.parametrize("check_mode", [False, True])
def test_resulting_tag_limit_fails_before_modifying_entries(check_mode):
    client = Mock()
    existing_tags = [{"Key": "aws:reserved", "Value": ""}]
    existing_tags += [{"Key": f"old{index}", "Value": ""} for index in range(50)]
    module = FakeModule(
        present_params([{"cidr": "10.0.0.0/8"}, {"cidr": "192.0.2.0/24"}], purge_tags=False, tags={"new": ""}),
        check_mode=check_mode,
    )
    current = prefix_list(Tags=existing_tags)
    with (
        patch.object(plugin, "get_current", return_value=(current, [{"Cidr": "10.0.0.0/8"}])),
        patch.object(plugin, "modify_prefix_list") as modify,
        patch.object(plugin, "update_prefix_list") as update,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert (
        raised.value.values["msg"] == "The resulting EC2 VPC managed prefix list tags must contain at most 50 entries"
    )
    assert raised.value.values.get("changed", False) is False
    modify.assert_not_called()
    update.assert_not_called()
    client.create_tags.assert_not_called()
    client.modify_managed_prefix_list.assert_not_called()


def run_recheck_and_update_waits(monotonic, waiter_results):
    """Run ensure_present for a modifying prefix list that then needs a resize and an entry addition."""
    entries = [{"Cidr": "10.0.0.0/8"}]
    updated_entries = [{"Cidr": "10.0.0.0/8"}, {"Cidr": "192.0.2.0/24"}]
    waiter = Mock()
    waiter.wait.side_effect = waiter_results
    module = FakeModule(
        present_params([{"cidr": "10.0.0.0/8"}, {"cidr": "192.0.2.0/24"}], max_entries=2, wait=True, wait_timeout=60)
    )
    with (
        patch.object(
            plugin,
            "get_current",
            side_effect=[
                (prefix_list(State="modify-in-progress"), entries),
                (prefix_list(), entries),
                (prefix_list(MaxEntries=2, Version=3), updated_entries),
            ],
        ),
        patch.object(plugin, "describe_prefix_list", return_value=prefix_list(MaxEntries=2, Version=2)),
        patch.object(plugin, "modify_prefix_list", return_value=prefix_list(MaxEntries=2, Version=2)),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "custom_waiter", return_value=waiter),
        patch.object(wait_utils.time, "monotonic", side_effect=monotonic),
        pytest.raises(utils.ModuleResult) as raised,
    ):
        plugin.ensure_present(Mock(), module, OWNER)

    return raised.value, waiter


def test_sequential_waits_share_one_wait_timeout_budget():
    # The recheck after a modifying prefix list, the wait between update requests, and the final wait share 60s.
    result, waiter = run_recheck_and_update_waits([100, 100, 120, 150], [None, None, None])

    assert isinstance(result, ModuleExit)
    assert [wait_call.kwargs["WaiterConfig"] for wait_call in waiter.wait.call_args_list] == [
        wait_utils.custom_waiter_config(timeout, default_pause=1) for timeout in (60, 40, 10)
    ]


def test_an_exhausted_wait_timeout_budget_fails_with_the_timeout_message():
    result, waiter = run_recheck_and_update_waits([100, 100, 161], [None])

    waiter.wait.assert_called_once()
    assert isinstance(result, ModuleFail)
    assert result.values == {
        "changed": True,
        "msg": "Unable to wait for EC2 VPC managed prefix list pl-1 to become ready",
    }


@pytest.mark.parametrize("check_mode", [False, True])
@pytest.mark.parametrize("key", ["aws:owner", "AWS:owner"])
def test_reserved_tag_keys_fail_before_any_write(key, check_mode):
    # Live: EC2 rejects them in any letter case (InvalidParameterValue), after any entry or size change of the same run.
    module = FakeModule(present_params(tags={key: "me"}), check_mode=check_mode, client=Mock())
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "get_aws_account_id", return_value=OWNER),
        patch.object(plugin, "get_current", return_value=(prefix_list(), [{"Cidr": "10.0.0.0/8"}])),
        patch.object(plugin, "modify_prefix_list") as modify,
        patch.object(plugin, "reconcile_ec2_tags") as reconcile,
        pytest.raises(ModuleFail) as raised,
    ):
        plugin.main()

    assert raised.value.values == {"msg": "tag keys beginning with aws: are reserved and cannot be set"}
    modify.assert_not_called()
    reconcile.assert_not_called()


@pytest.mark.parametrize("check_mode", [False, True])
def test_unchanged_reserved_tag_key_keeps_working(check_mode):
    result, _modify, reconcile = run_present_main(
        {"tags": {"aws:owner": "me"}},
        prefix_list(Tags=[{"Key": "aws:owner", "Value": "me"}]),
        [{"Cidr": "192.0.2.0/24"}],
        check_mode=check_mode,
    )

    assert result["changed"] is False
    assert result["prefix_list"]["tags"] == {"aws:owner": "me"}
    reconcile.assert_not_called()


@pytest.mark.parametrize("branch", ["create", "update"])
def test_waited_write_returns_entries_in_the_sorted_order_of_every_other_path(branch):
    # Live: GetManagedPrefixListEntries returned EC2's own order, not this module's string sort.
    entries = [{"cidr": "192.0.2.0/24"}, {"cidr": "9.0.0.0/8"}, {"cidr": "10.0.0.0/8"}]
    raw_entries = [{"Cidr": entry["cidr"]} for entry in entries]
    sorted_entries = [{"cidr": "10.0.0.0/8"}, {"cidr": "192.0.2.0/24"}, {"cidr": "9.0.0.0/8"}]
    client = Mock()
    module = FakeModule(present_params(entries, wait=True))
    current = None if branch == "create" else prefix_list()
    after_write = prefix_list(MaxEntries=3, State="create-complete" if branch == "create" else "modify-complete")
    with (
        patch.object(
            plugin, "get_current", return_value=(current, None if current is None else [{"Cidr": "192.0.2.0/24"}])
        ),
        patch.object(plugin, "create_prefix_list", return_value=(after_write, raw_entries)),
        patch.object(plugin, "update_prefix_list", return_value=(after_write, raw_entries)),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert result.value.values["prefix_list"]["entries"] == sorted_entries


@pytest.mark.parametrize(
    ("in_progress", "failed"),
    [
        ("create-in-progress", "create-failed"),
        ("modify-in-progress", "modify-failed"),
        ("restore-in-progress", "restore-failed"),
    ],
)
def test_absent_deletes_an_in_progress_prefix_list_whose_operation_fails(in_progress, failed):
    client = Mock()
    client.describe_managed_prefix_lists.side_effect = [
        {"PrefixLists": [{"PrefixListId": "pl-1", "State": in_progress}]},
        {"PrefixLists": [{"PrefixListId": "pl-1", "State": failed}]},
    ]
    module = FakeModule({"name": "main", "wait": False, "wait_delay": 1, "wait_timeout": 600})

    def custom_waiter(waiter_client, model_data, waiter_name):
        model = WaiterModel({"version": 2, "waiters": model_data}).get_waiter(waiter_name)
        return Waiter(waiter_name, model, waiter_client.describe_managed_prefix_lists)

    with (
        patch.object(plugin, "get_customer_managed_prefix_list_by_name", return_value=prefix_list(State=in_progress)),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "custom_waiter", side_effect=custom_waiter),
        patch("botocore.waiter.time.sleep"),
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module, OWNER)

    assert raised.value.values["changed"] is True
    client.delete_managed_prefix_list.assert_called_once_with(PrefixListId="pl-1", aws_retry=True)


def test_deletable_waiter_handles_every_prefix_list_state():
    shapes = Loader().load_service_model("ec2", "service-2")["shapes"]
    acceptors = plugin.EC2_WAITER_MODEL_DATA["managed_prefix_list_deletable"]["acceptors"]

    assert {acceptor["expected"] for acceptor in acceptors} == (
        set(shapes["PrefixListState"]["enum"]) - set(POLLED_STATES)
    ) | {"InvalidPrefixListID.NotFound"}


@pytest.mark.parametrize(
    "response",
    [
        {"PrefixLists": [{"State": "delete-in-progress"}]},
        {"PrefixLists": [{"State": "delete-complete"}]},
        {"Error": {"Code": "InvalidPrefixListID.NotFound", "Message": "The prefix list does not exist."}},
    ],
)
def test_deletable_waiter_ends_when_another_actor_deletes_the_prefix_list(response):
    name = "managed_prefix_list_deletable"
    config = WaiterModel({"version": 2, "waiters": plugin.EC2_WAITER_MODEL_DATA}).get_waiter(name)
    operation = Mock(return_value=response)
    Waiter(name, config, operation).wait(PrefixListIds=["pl-1"], WaiterConfig={"Delay": 0, "MaxAttempts": 1})

    operation.assert_called_once()


def test_name_with_backslash_is_found_by_its_escaped_filter_and_not_recreated():
    # Live, the prefix-list-name filter treats \ as an escape: edge\? matches only edge?, and the prefix
    # list named edge\? is found only by the escaped value edge\\\?.
    name = r"edge\?"
    current = prefix_list(PrefixListName=name)

    def query(module, client, method, key, msg, changed=False, **kwargs):
        if method == "get_managed_prefix_list_entries":
            return [{"Cidr": "192.0.2.0/24"}]

        matched = kwargs["Filters"] == [{"Name": "prefix-list-name", "Values": [r"edge\\\?"]}]
        return [current] if matched else []

    client = Mock()
    module = FakeModule(present_params(name=name), client=client)
    with (
        patch.object(plugin, "AnsibleAWSModule", return_value=module),
        patch.object(plugin, "require_client_methods"),
        patch.object(plugin, "get_aws_account_id", return_value=OWNER),
        patch.object(plugin, "query_list", side_effect=query),
        pytest.raises(ModuleExit) as result,
    ):
        plugin.main()

    assert result.value.values["changed"] is False
    assert result.value.values["prefix_list"]["prefix_list_id"] == "pl-1"
    client.create_managed_prefix_list.assert_not_called()


def test_name_lookup_fails_on_several_owned_prefix_lists():
    module = FakeModule({"name": "main"})
    listed = [prefix_list(PrefixListId="pl-1"), prefix_list(PrefixListId="pl-2")]
    with patch.object(plugin, "query_list", return_value=listed), pytest.raises(ModuleFail) as raised:
        plugin.get_customer_managed_prefix_list_by_name(Mock(), module, OWNER)

    assert raised.value.values == {
        "changed": False,
        "msg": "More than one EC2 VPC managed prefix list matched name main",
        "prefix_list_ids": ["pl-1", "pl-2"],
    }


@pytest.mark.parametrize("check_mode", [True, False])
def test_present_recreates_a_prefix_list_that_is_being_deleted(check_mode):
    client = Mock()
    module = FakeModule(present_params([{"cidr": "10.0.0.0/8"}]), check_mode=check_mode)
    deleting = prefix_list(State="delete-in-progress")
    created = prefix_list(PrefixListId="pl-2", State="create-in-progress", Tags=[])
    with (
        patch.object(plugin, "get_current", side_effect=[(deleting, []), (None, None)]),
        patch.object(plugin, "wait_for_prefix_list_state") as wait,
        patch.object(plugin, "create_prefix_list", return_value=(created, [{"cidr": "10.0.0.0/8"}])) as create,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_present(client, module, OWNER)

    assert raised.value.values["changed"] is True
    if check_mode:
        # Check mode predicts the create that follows a real run's wait.
        wait.assert_not_called()
        create.assert_not_called()
    else:
        wait.assert_called_once_with(client, module, "pl-1", "managed_prefix_list_deleted", deadline=ANY)
        create.assert_called_once()
        assert raised.value.values["prefix_list"]["prefix_list_id"] == "pl-2"


@pytest.mark.parametrize("check_mode", [True, False])
def test_absent_waits_for_an_in_progress_delete_when_wait_is_set(check_mode):
    client = Mock()
    module = FakeModule({"name": "main", "wait": True}, check_mode=check_mode)
    with (
        patch.object(
            plugin,
            "get_customer_managed_prefix_list_by_name",
            return_value=prefix_list(State="delete-in-progress"),
        ),
        patch.object(plugin, "wait_for_prefix_list_state") as wait,
        pytest.raises(ModuleExit) as raised,
    ):
        plugin.ensure_absent(client, module, OWNER)

    assert raised.value.values == {"changed": False, "name": "main", "prefix_list_id": "pl-1", "state": "absent"}
    if check_mode:
        wait.assert_not_called()
    else:
        wait.assert_called_once_with(client, module, "pl-1", "managed_prefix_list_deleted", deadline=ANY)

    client.delete_managed_prefix_list.assert_not_called()
