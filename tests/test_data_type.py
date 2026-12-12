"""Contract tests for oBIX.common.data_type."""

from oBIX.common.data_type import DataType


def test_datatype_enum_values_are_stable():
    """Persisted integer values and complete member set must remain stable."""
    expected = {
        "bool": 1,
        "int": 2,
        "real": 3,
        "str": 4,
        "enum": 5,
        "abs_time": 6,
        "rel_time": 7,
        "date": 8,
        "time": 9,
        "list": 10,
        "href": 11,
    }
    assert {m.name: m.value for m in DataType} == expected
    assert isinstance(DataType.real, int)
