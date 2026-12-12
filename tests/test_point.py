"""Tests for oBIX.common.point."""

import json

from oBIX.common.data_type import DataType
from oBIX.common.point import Point


def test_to_json_empty_point():
    assert json.loads(Point().to_json()) == {}


def test_to_json_serialises_fields_with_sorted_keys():
    p = Point()
    p.val = "42.0"
    p.name = "TestPoint"
    p.display = "42.0 C"
    p.href = "/config/test/"
    p.data_type = DataType.real
    p.out = "42.0"

    raw = p.to_json()
    parsed = json.loads(raw)

    assert parsed == {
        "data_type": int(DataType.real),
        "display": "42.0 C",
        "href": "/config/test/",
        "name": "TestPoint",
        "out": "42.0",
        "val": "42.0",
    }
    assert list(parsed.keys()) == sorted(parsed.keys())
