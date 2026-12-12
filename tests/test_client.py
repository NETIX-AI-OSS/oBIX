"""Unit tests for oBIX.client.client.Client (mocked HTTP)."""

import json
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from oBIX.client.client import Client
from oBIX.common.data_type import DataType

REAL_POINT_XML = (
    '<real name="NumericWritable" href="/obix/config/station/p/" is="obix:NumericPoint obix:Point"'
    ' val="42.0" display="42.0 C">'
    '<real name="out" val="42.0" display="42.0" status="ok"/>'
    '<real name="in1" val="null" display="{null}"/>'
    "</real>"
)
ERR_XML = '<err is="obix:BadUriErr" display="No such object: /bad/path/"/>'
OK_XML = '<obj href="/obix/watchService/watch1/" is="obix:Watch"/>'
WATCH_XML = '<obj href="https://127.0.0.1/obix/watchService/watch1/" is="obix:Watch"/>'


def _resp(status_code: int, text: str = "") -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    return resp


@contextmanager
def _patched_client(*args, **kwargs):
    with (
        patch("oBIX.client.client.BackgroundScheduler") as mock_sched_cls,
        patch("oBIX.client.client.Logger") as mock_logger,
        patch("oBIX.client.client.urllib3"),
        patch("oBIX.client.client.requests") as mock_requests,
    ):
        mock_sched = MagicMock(running=False)
        mock_sched_cls.return_value = mock_sched
        mock_logger.instance.return_value = MagicMock()
        yield Client(*args, **kwargs), mock_requests, mock_sched


@pytest.fixture()
def client_env():
    with _patched_client("127.0.0.1", "admin", "password", port=443) as env:
        yield env


class TestInitUrlAndTransport:
    @pytest.mark.parametrize(
        ("port", "https", "expected_base"),
        [(443, True, "https://host"), (80, True, "http://host"), (8080, False, "http://host:8080"), (8443, True, "https://host:8443")],
    )
    def test_host_url_scheme_and_port(self, port, https, expected_base):
        with _patched_client(" host ", "u", "p", port=port, https=https) as (c, _, _):
            assert c._Client__get_url("/a/") == f"{expected_base}/obix/a/"

    @pytest.mark.parametrize(
        ("path", "op", "expected"),
        [
            ("/config/test/", "", "https://127.0.0.1/obix/config/test/"),
            ("config/test/", "", "https://127.0.0.1/obix/config/test/"),
            ("/config/test", "", "https://127.0.0.1/obix/config/test/"),
            (" /config/test ", "set", "https://127.0.0.1/obix/config/test/set"),
        ],
    )
    def test_get_url_normalizes_slashes(self, client_env, path, op, expected):
        assert client_env[0]._Client__get_url(path, op) == expected

    def test_proxy_and_auth_forwarded_on_get_and_post(self):
        proxies = {"http": "http://proxy:8080", "https": "http://proxy:8080"}
        with _patched_client("127.0.0.1", "admin", "secret", enable_proxy=True, proxy_dict=proxies) as (c, req, _):
            req.get.return_value = _resp(200, REAL_POINT_XML)
            req.post.return_value = _resp(200, OK_XML)
            assert c.read_point("/config/p/") is not None
            assert c.set_point_value("/config/p/", 1.0, DataType.real) == "OK"
            assert req.get.call_args.kwargs == {"auth": ("admin", "secret"), "proxies": proxies, "verify": False}
            assert req.post.call_args.kwargs["auth"] == ("admin", "secret")
            assert req.post.call_args.kwargs["proxies"] == proxies
            assert req.post.call_args.kwargs["verify"] is False

    def test_watch_id_lists_isolated_per_instance(self):
        with _patched_client("1.1.1.1", "u", "p") as (c1, _, _), _patched_client("2.2.2.2", "u", "p") as (c2, _, _):
            c1._Client__watch_id_list.append("watch_a")
            assert "watch_a" not in c2._Client__watch_id_list


@pytest.mark.parametrize(
    ("value", "data_type", "param", "expected"),
    [
        (3.14, DataType.real, None, '<real val="3.14"/>'),
        (True, DataType.bool, None, '<bool val="true"/>'),
        (False, DataType.bool, None, '<bool val="false"/>'),
        (42, DataType.int, None, '<int val="42"/>'),
        ("hello", DataType.str, None, '<str val="hello"/>'),
        ("on", DataType.enum, "/range", '<enum range="/range" val="on"/>'),
        (datetime(2025, 1, 2, 3, 4, 5, tzinfo=UTC), DataType.abs_time, None, '<abstime val="2025-01-02T03:04:05UTC"/>'),
        ("PT10S", DataType.rel_time, None, '<reltime val="PT10S"/>'),
        (5, DataType.href, "/x", '<obj href="/x"><int  val="5"/></obj>'),
        (1.5, DataType.href, "/x", '<obj href="/x"><real val="1.5"/></obj>'),
        ("txt", DataType.href, "/x", '<obj href="/x"><obj val="txt"/></obj>'),
        ([1.0, 2.0], DataType.list, DataType.real, '<list of="obix:str">\n  <real val="1.0"/>\n  <real val="2.0"/>\n</list>'),
        ([1, 2], DataType.list, None, ""),
        ("x", DataType.date, None, ""),
        ("not-int", DataType.int, None, ""),
    ],
)
def test_serialize_data(client_env, value, data_type, param, expected):
    assert client_env[0]._Client__serialize_data(value, data_type, param) == expected


class TestReadPoint:
    def test_read_point_value_and_slots(self, client_env):
        c, req, _ = client_env
        req.get.return_value = _resp(200, REAL_POINT_XML)

        point = c.read_point("/config/station/p/")
        assert point is not None and point.data_type == DataType.real
        assert c.read_point_value("/config/station/p/") == pytest.approx(42.0)
        assert c.read_point_slot("/config/station/p/", "in1") is None
        assert c.read_point_slot("/config/station/p/", "nonexistent") is None

    @pytest.mark.parametrize("side_effect", [[_resp(404)], [_resp(200, ERR_XML)], [_resp(200, "<broken")], RuntimeError("down")])
    def test_read_point_value_returns_none_on_failure(self, client_env, side_effect):
        c, req, _ = client_env
        req.get.side_effect = side_effect
        assert c.read_point_value("/bad/path/") is None


class TestWriteAndOverridePoints:
    @pytest.mark.parametrize(
        ("call", "expected_suffix", "expected_xml"),
        [
            (lambda c: c.set_point_value("/p/", 10.0, DataType.real), "/obix/p/set", '<real val="10.0"/>'),
            (lambda c: c.write_point("/p/", 7, DataType.int), "/obix/p/set", '<int val="7"/>'),
            (lambda c: c.set_point_auto("/p/", DataType.real), "/obix/p/auto", '<real val="0.0"/>'),
            (lambda c: c.set_point_custom("/p/", "in8", True, DataType.bool), "/obix/p/in8", '<bool val="true"/>'),
            (lambda c: c.emergency_override_point("/p/", 1, DataType.int), "/obix/p/emergencyOverride", '<int val="1"/>'),
            (lambda c: c.set_point_emergency_auto("/p/", DataType.int), "/obix/p/emergencyAuto", '<int val="0"/>'),
        ],
    )
    def test_point_operations_post_expected_payload(self, client_env, call, expected_suffix, expected_xml):
        c, req, _ = client_env
        req.post.return_value = _resp(200, OK_XML)
        assert call(c) == "OK"
        assert req.post.call_args.args[0].endswith(expected_suffix)
        assert req.post.call_args.kwargs["data"] == expected_xml

    @pytest.mark.parametrize("op", ["set", "override", "override_cmd"])
    @pytest.mark.parametrize(
        ("side_effect", "expected"),
        [([_resp(200, ERR_XML)], "No such object: /bad/path/"), ([_resp(500)], False), (RuntimeError("boom"), False)],
    )
    def test_write_and_override_error_contracts(self, client_env, op, side_effect, expected):
        c, req, _ = client_env
        req.post.side_effect = side_effect
        if op == "set":
            assert c.set_point_value("/p/", 1.0, DataType.real) == expected
        elif op == "override":
            assert c.override_point("/p/", 25.0, DataType.real) == expected
        else:
            assert c.override_point_command("/p/", "auto") == expected

    def test_serialization_failure_skips_http(self, client_env):
        c, req, _ = client_env
        assert c.set_point_value("/p/", [1], DataType.list, parameter=None) is False
        req.post.assert_not_called()

    def test_override_point_and_command_payloads(self, client_env):
        c, req, _ = client_env
        req.post.return_value = _resp(200, OK_XML)

        assert c.override_point("/p/", 25.0, DataType.real, time_delta=timedelta(seconds=60)) == "OK"
        root = ET.fromstring(req.post.call_args.kwargs["data"])
        assert root.find("reltime").attrib == {"name": "duration", "val": "PT60S"}
        assert root.find("real").attrib == {"name": "value", "val": "25.0"}

        assert c.override_point("/p/", None, None) == "OK"
        cmd_root = ET.fromstring(req.post.call_args.kwargs["data"])
        assert [child.tag for child in cmd_root] == ["reltime"]
        assert cmd_root.find("reltime").attrib["val"] == "PT0S"

        assert c.override_point_command("/p/", "auto", time_delta=timedelta(seconds=30)) == "OK"
        assert req.post.call_args.args[0].endswith("/obix/p/auto")
        assert ET.fromstring(req.post.call_args.kwargs["data"]).find("reltime").attrib["val"] == "PT30S"


class TestHistoryAndAlarms:
    def test_read_history_parses_types_and_query_params(self, client_env):
        c, req, _ = client_env
        req.get.return_value = _resp(
            200,
            "<obj><list>"
            '<obj><abstime val="2025-01-02T03:04:05.000+00:00"/><real val="12.5"/></obj>'
            '<obj><abstime val="2025-01-02T03:05:05.000+00:00"/><bool val="true"/></obj>'
            '<obj><abstime val="2025-01-02T03:06:05.000+00:00"/><int val="7"/></obj>'
            '<obj><abstime val="2025-01-02T03:07:05.000+00:00"/><str val="ok"/></obj>'
            "</list></obj>",
        )
        start, end = datetime(2025, 1, 2, 0, tzinfo=UTC), datetime(2025, 1, 2, 6, tzinfo=UTC)

        records = c.read_history("stn", "pt", start, end_time=end)
        assert [r["value"] for r in records] == [12.5, True, 7, "ok"]
        assert isinstance(records[0]["timeStamp"], datetime)
        assert "end=2025-01-02T06:00:00.000" in req.get.call_args.args[0]

        c.read_history("stn", "pt", start, limit=5)
        assert "limit=5" in req.get.call_args.args[0] and "end=" not in req.get.call_args.args[0]

    @pytest.mark.parametrize("side_effect", [[_resp(200, ERR_XML)], [_resp(200, '<obj><list name="d"/></obj>')], [_resp(500)], RuntimeError("fail")])
    def test_read_history_returns_none_on_empty_or_error(self, client_env, side_effect):
        c, req, _ = client_env
        req.get.side_effect = side_effect
        assert c.read_history("stn", "pt", datetime(2025, 1, 1, tzinfo=UTC)) is None

    def test_read_alarms_parses_fields_and_filter_payload(self, client_env):
        c, req, _ = client_env
        req.post.return_value = _resp(
            200,
            '<obj><list name="data"><obj href="/alarm/1" is="obix:Alarm" display="High Temp">'
            '<ref name="source" href="/obix/config/p/"/>'
            '<real name="alarmValue" val="99.5"/>'
            '<abstime name="timestamp" val="2025-01-02T03:04:05.000+00:00" tz="UTC"/>'
            '<str name="msg" val="overheat"/><str name="zone" val="A1"/>'
            "</obj></list></obj>",
        )
        start, end = datetime(2025, 1, 1, tzinfo=UTC), datetime(2025, 1, 2, tzinfo=UTC)

        alarms = c.read_alarms(start, end_time=end, limit=10)
        assert alarms[0]["href"] == "/alarm/1" and alarms[0]["source"] == "/obix/config/p/"
        assert alarms[0]["alarmValue"] == pytest.approx(99.5)
        assert (alarms[0]["msg"], alarms[0]["zone"], alarms[0]["timestamp"].tzinfo.zone) == ("overheat", "A1", "UTC")
        sent = ET.fromstring(req.post.call_args.kwargs["data"])
        assert [el.attrib["name"] for el in sent.findall("abstime")] == ["start", "end"]
        assert sent.find("int").attrib == {"name": "limit", "val": "10"}

    def test_read_alarms_empty_and_errors(self, client_env):
        c, req, _ = client_env
        req.post.return_value = _resp(200, '<obj><list name="data"/></obj>')
        assert c.read_alarms(datetime(2025, 1, 1, tzinfo=UTC)) == []

        req.post.return_value = _resp(500)
        assert c.read_alarms(datetime(2025, 1, 1, tzinfo=UTC)) is None

        req.post.side_effect = RuntimeError("fail")
        assert c.read_alarms(datetime(2025, 1, 1, tzinfo=UTC)) is None


class TestWatches:
    def test_create_watch_deduplicates_and_handles_errors(self, client_env):
        c, req, _ = client_env
        req.post.return_value = _resp(200, WATCH_XML)
        assert c.create_new_watch() == "watch1"
        assert c.create_new_watch() == "watch1"
        assert c._Client__watch_id_list == ["watch1"]

        req.post.return_value = _resp(500)
        assert c.create_new_watch() is None
        req.post.side_effect = RuntimeError("fail")
        assert c.create_new_watch() is None

    def test_add_and_remove_watch_auto_creates_normalizes_and_reports_errors(self, client_env):
        c, req, _ = client_env
        req.post.side_effect = [
            _resp(200, WATCH_XML), _resp(200, OK_XML), _resp(200, OK_XML),
            _resp(200, f"<obj><list>{ERR_XML}</list></obj>"), _resp(500),
        ]
        assert c.add_watch_points(["config/a", "/config/b/"]) == "OK"
        add_body = req.post.call_args_list[1].kwargs["data"]
        assert "/obix/config/a/" in add_body and "/obix/config/b/" in add_body
        assert c.remove_watch_points(["/config/a/"]) == "OK"
        assert req.post.call_args_list[2].args[0].endswith("/watch1/remove/")
        assert c.add_watch_points(["/bad/"], watch_id="watch1") == "No such object: /bad/path/"
        assert c.add_watch_points(["/bad/"], watch_id="watch1") is None

    def test_poll_watch_refresh_and_change_callback(self, client_env):
        c, req, _ = client_env
        req.post.return_value = _resp(200, f"<obj><list>{REAL_POINT_XML}</list></obj>")
        assert [p.name for p in c.poll_watch_refresh(watch_id="watch1")] == ["p"]

        received = []
        c.watch_changed_handler.on_change += received.append
        try:
            c._Client__poll_watch_changes(watch_id="watch1")
            req.post.return_value = _resp(200, '<obj><list name="values"/></obj>')
            c._Client__poll_watch_changes(watch_id="watch1")
        finally:
            c.watch_changed_handler.on_change -= received.append
        assert len(received) == 1 and received[0][0].name == "p"

    def test_start_and_stop_watch_lifecycle(self, client_env):
        c, _, sched = client_env
        sched.running = False
        c.start_watch()
        c.stop_watch()
        sched.start.assert_called_once()
        sched.shutdown.assert_not_called()

        sched.running = True
        c.start_watch()
        c.stop_watch()
        sched.start.assert_called_once()
        sched.shutdown.assert_called_once()


class TestExportPoints:
    def test_export_points_nested_flat_and_urls(self, client_env, tmp_path):
        c, req, _ = client_env
        ns = 'xmlns="http://obix.org/ns/schema/1.0"'
        pages = {
            "https://127.0.0.1/obix/config/": _resp(
                200,
                f'<obj {ns}><ref name="StationA" href="/obix/config/StationA/" is="baja:Station"/>'
                '<ref name="FolderB" href="FolderB/" is="baja:Folder"/></obj>',
            ),
            "https://127.0.0.1/obix/config/StationA/": _resp(
                200,
                f'<obj {ns}><ref name="NumPt" href="NumPt/" is="obix:Point NumericPoint"/>'
                '<ref name="BoolPt" href="/obix/config/StationA/BoolPt/" is="obix:Point BooleanPoint"/></obj>',
            ),
            "https://127.0.0.1/obix/config/FolderB/": _resp(
                200,
                f'<obj {ns}><ref name="StrPt" href="StrPt/" is="obix:Point StringPoint"/>'
                '<ref name="EnumPt" href="EnumPt/" is="obix:Point EnumPoint"/>'
                '<ref name="OtherPt" href="OtherPt/" is="obix:Point CustomPoint"/></obj>',
            ),
        }
        req.get.side_effect = lambda url, **_: pages[url]

        nested_file, flat_file, url_file = tmp_path / "nested.json", tmp_path / "flat.json", tmp_path / "urls.txt"
        nested = c.export_points("/config/", str(nested_file), export_type=0)
        assert [n["type"] for n in nested] == ["Station", "Folder"]
        assert json.loads(nested_file.read_text()) == nested

        flat = c.export_points("/config/", str(flat_file), export_type=1)
        by_name = {p["name"]: p for p in flat}
        assert {k: by_name[k]["dataType"] for k in ("NumPt", "BoolPt", "StrPt", "EnumPt")} == {
            "NumPt": "real", "BoolPt": "bool", "StrPt": "str", "EnumPt": "enum",
        }
        assert by_name["OtherPt"]["enable"] is False
        assert json.loads(flat_file.read_text()) == flat

        urls = c.export_points("/config/", str(url_file), export_type=2)
        assert urls == sorted(p["href"] for p in flat)
        assert url_file.read_text(encoding="utf-8-sig").splitlines() == urls

    def test_export_points_returns_none_without_refs_or_on_http_error(self, client_env, tmp_path):
        c, req, _ = client_env
        req.get.return_value = _resp(200, '<obj xmlns="http://obix.org/ns/schema/1.0"/>')
        assert c.export_points("/config/", str(tmp_path / "x.json")) is None
        req.get.return_value = _resp(500)
        assert c.export_points("/config/", str(tmp_path / "x.json")) is None
