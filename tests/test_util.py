"""Tests for oBIX.common.util."""

from unittest.mock import patch

import pytest

from oBIX.common.data_type import DataType
from oBIX.common.point import Point
from oBIX.common.util import Util


def _make_point_dict(tag="real", is_attr="obix:NumericPoint obix:Point", href="/obix/config/station/numeric/", val="42.0", slots=None):
    slots = slots if slots is not None else [
        {"@name": "out", "@display": val, "@val": val},
        {"@name": "in1", "@display": "{null}", "@val": "null"},
    ]
    return {"@is": is_attr, "@val": val, "@href": href, "@display": f"{val} units", tag: slots}


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("real", DataType.real), ("bool", DataType.bool), ("int", DataType.int),
        ("str", DataType.str), ("enum", DataType.enum), ("abstime", DataType.abs_time),
        ("reltime", DataType.rel_time), ("REAL", DataType.real), ("Bool", DataType.bool),
        ("unknown_tag", DataType.str), ("", DataType.str),
    ],
)
def test_parse_data_type(tag, expected):
    assert Util.parse_data_type(tag) == expected


@pytest.mark.parametrize(
    ("data_type", "expected"),
    [
        (DataType.real, "real"), (DataType.bool, "bool"), (DataType.int, "int"),
        (DataType.str, "str"), (DataType.enum, "enum"), (DataType.abs_time, "abstime"),
        (DataType.rel_time, "reltime"), (DataType.list, "str"), (DataType.href, "str"),
        (DataType.date, "str"), (DataType.time, "str"),
    ],
)
def test_get_data_type_str(data_type, expected):
    assert Util.get_data_type_str(data_type) == expected


def test_data_type_tag_round_trip():
    for tag in ("real", "bool", "int", "str", "enum", "abstime", "reltime"):
        assert Util.get_data_type_str(Util.parse_data_type(tag)) == tag


@pytest.mark.parametrize(
    ("raw", "data_type", "expected"),
    [
        ("3.14", DataType.real, pytest.approx(3.14)),
        ("42", DataType.int, 42),
        ("true", DataType.bool, True),
        (" True ", DataType.bool, True),
        ("false", DataType.bool, False),
        ("1", DataType.bool, False),
        ("hello", DataType.str, "hello"),
        ("active", DataType.enum, "active"),
    ],
)
def test_convert_to_type(raw, data_type, expected):
    assert Util.convert_to_type(raw, data_type) == expected


def test_convert_to_type_invalid_numeric_raises():
    with pytest.raises(ValueError):
        Util.convert_to_type("not-a-number", DataType.real)
    with pytest.raises(ValueError):
        Util.convert_to_type("3.14", DataType.int)


class TestParsePoint:
    def test_parses_point_slots_and_skips_displayless_entries(self):
        slots = [
            {"@name": "out", "@display": "42.0", "@val": "42.0"},
            {"@name": "in1", "@display": "{null}", "@val": "null"},
            {"@name": "in2", "@val": "99.0"},
        ]
        point = Util.parse_point(_make_point_dict(slots=slots), "real")
        assert isinstance(point, Point)
        assert (point.data_type, point.name, point.val, point.display, point.out, point.in1) == (
            DataType.real, "numeric", "42.0", "42.0 units", "42.0", None
        )
        assert not hasattr(point, "in2")

    def test_strips_namespace_prefix_from_tag(self):
        point = Util.parse_point(_make_point_dict(tag="obix:real"), "obix:real")
        assert point is not None and point.data_type == DataType.real

    @pytest.mark.parametrize(
        "bad_dict",
        [
            {"@val": "1", "@href": "/x/", "@display": "1"},
            {"@is": "obix:Folder", "@val": "", "@href": "/x/", "@display": ""},
            {"@is": "obix:Point", "@href": "/x/"},
        ],
    )
    def test_returns_none_for_invalid_or_malformed_dict(self, bad_dict):
        with patch("oBIX.common.util.Logger"):
            assert Util.parse_point(bad_dict, "real") is None


def test_parse_points_handles_single_dict_and_filters_invalid_items():
    p1 = _make_point_dict(tag="bool", is_attr="obix:BooleanPoint obix:Point", href="/obix/config/s/p1/", val="true")
    p2 = _make_point_dict(tag="bool", is_attr="obix:BooleanPoint obix:Point", href="/obix/config/s/p2/", val="false")

    assert [p.name for p in Util.parse_points(p1, "bool")] == ["p1"]
    assert [(p.name, p.val) for p in Util.parse_points([p1, {"@is": "obix:Folder"}, p2], "bool")] == [
        ("p1", "true"), ("p2", "false")
    ]
