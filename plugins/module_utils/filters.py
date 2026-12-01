# Copyright: Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from ansible_collections.amazon.aws.plugins.module_utils.iterators import chunks
from ansible_collections.amazon.aws.plugins.module_utils.transformation import (
    ansible_dict_to_boto3_filter_list,
)

# EC2 counts values across all filters in a request and rejects more than this.
MAX_FILTER_VALUES_PER_REQUEST = 200
# Live, EC2 rejects a filter value longer than this.
MAX_FILTER_VALUE_LENGTH = 255
# The EC2 model documents 1000 IDs, but DeleteFlowLogs and DescribeFlowLogs return InternalError above 100.
MAX_FLOW_LOG_IDS_PER_REQUEST = 100


def filter_value(value):
    # AWS filter values are strings, and boolean values only match in lowercase.
    if isinstance(value, bool):
        return str(value).lower()

    if isinstance(value, (int, float)):
        return str(value)

    return value


def escape_filter_value(value):
    """Escape a literal EC2 filter value; EC2 treats \\ as an escape and * and ? as wildcards.

    EC2 rejects filter values over MAX_FILTER_VALUE_LENGTH characters, so a longer escaped value becomes an escaped
    prefix followed by *; callers keep only exact matches.
    """
    escaped = [f"\\{character}" if character in "\\*?" else character for character in value]
    if sum(len(character) for character in escaped) <= MAX_FILTER_VALUE_LENGTH:
        return "".join(escaped)

    prefix = ""
    for character in escaped:
        if len(prefix) + len(character) > MAX_FILTER_VALUE_LENGTH - 1:
            break

        prefix += character

    return prefix + "*"


def ansible_dict_to_string_filter_list(filters):
    """Build boto3 Filters, converting Boolean and numeric values, including list entries, to strings."""
    return ansible_dict_to_boto3_filter_list(
        {
            name: [filter_value(item) for item in value] if isinstance(value, list) else filter_value(value)
            for name, value in filters.items()
        }
    )


def filter_value_batches(module, filters, name, values, option, max_values=MAX_FILTER_VALUES_PER_REQUEST):
    """Return copies of filters with values split across them under name, so no request exceeds max_values.

    Without values, filters are returned unchanged and EC2 validates them.
    """
    if not values:
        return [filters]

    other_value_count = sum(
        len(value) if isinstance(value, list) else 1 for key, value in filters.items() if key != name
    )
    batch_size = max_values - other_value_count
    if batch_size < 1:
        module.fail_json(
            msg=(
                f"EC2 accepts at most {max_values} filter values in each request, so filters "
                f"must contain fewer than {max_values} values when {option} is set"
            )
        )

    batches = []
    for batch in chunks(values, batch_size):
        batch_filters = dict(filters)
        batch_filters[name] = batch
        batches.append(batch_filters)

    return batches
