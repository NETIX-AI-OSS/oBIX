# Review guide: oBIX

## What this is
Public (MIT) Python client for the oBIX protocol, used against Niagara stations: read points, history and alarms, write, override and auto points, and poll watches. One class, `Client` in `oBIX/client/client.py`, plus `DataType`, `Point` and `Util` in `oBIX/common/`. No server, no tenant model. NETIX services install it from a git tag and use it to write setpoints to building plant, so the worst failures are a write that sends the wrong value or type, a changed return value that a caller reads as success, or a credential leak.

## Map
- `oBIX/client/client.py` `Client`: HTTP helpers `__do_get`/`__do_post`, XML builders `__serialize_one_data`/`__serialize_data`, `__get_url`, point ops (`read_point*`, `set_point_*`, `override_point*`, `emergency_*`, `write_point`), `read_history`, `read_alarms`, watches (`create_new_watch`, `add_watch_points`, `start_watch`), `export_points`
- `oBIX/common/data_type.py` `DataType` (`IntEnum`); `oBIX/common/util.py` type mapping and `parse_point`; `oBIX/common/point.py` `Point`
- `oBIX/__version__.py` `VERSION` tuple (the package version, read by `pyproject.toml`)
- Tests: `tests/test_client.py` (mocked `requests`), `tests/test_client_e2e.py` (local HTTP server), `tests/test_util.py`, `tests/test_point.py`, `tests/test_data_type.py`
- Never review: `uv.lock`, `.idea/`

## Invariants
- INV-1 The public surface stays importable and callable as today: `from oBIX import Client`, `from oBIX.common import DataType, Point, Util`, the `Client(host, user_name, password, port=443, https=True, enable_proxy=False, proxy_dict=None)` signature, and the method names and positional order of `read_point_value`, `write_point`, `set_point_value`, `set_point_auto`, `override_point`, `override_point_command`. Why: consumers call these positionally and pin a git tag. Check: `git diff <base> -- oBIX/__init__.py oBIX/common/__init__.py` and every changed `def` line in `oBIX/client/client.py`.
- INV-2 Return conventions are a contract: reads return the value or `None` on any failure; write, override and auto ops return `"OK"` on success, the oBIX `err` display string on a protocol error, and `False` on HTTP or serialization failure. No new path may return `"OK"` or a truthy value without a 200 response that is not an `err` element. Why: callers branch on these to decide whether a setpoint reached the plant. Check: each `return` added in `__operate_point`, `override_point`, `override_point_command` and the watch ops.
- INV-3 `DataType` member values never change and new members are appended. The `DataType` to XML element mapping in `__serialize_one_data` and the string to type map in `oBIX/common/util.py` change together. Why: callers persist and pass the integer values, and a mismatch writes a `real` as `int` or sends an empty body. Check: `git diff <base> -- oBIX/common/data_type.py oBIX/common/util.py`.
- INV-4 The password and the `Authorization` header are never logged, printed or placed in a URL; requests send credentials only through `auth=` in `__do_get`/`__do_post`. Error logs carry the point path and the station's display text only. Why: `Logger` writes `oBIX.log` in the working directory of a service. Check: `rg -n "Logger.instance\(\)|print\(" oBIX/client/client.py` adds nothing that formats `self.__password`, `auth` or a full request.
- INV-5 All HTTP goes through `__do_get`/`__do_post` so proxy handling stays in one place; no new `requests.get(`/`requests.post(` elsewhere. Why: a direct call skips `proxy_dict` and auth. Check: `rg -n "requests\.(get|post|put)\(" oBIX`.
- INV-6 Per-instance state stays per instance: watch ids live in `self.__watch_id_list` and the scheduler in `self.__scheduler`, created in `__init__`. No new mutable class attribute (the existing class-level `watch_changed_handler = Events()` is already shared by every instance; do not add handlers that assume otherwise). Why: two clients for two stations would share watch ids and poll the wrong station. Check: new assignments at class level in `Client`.
- INV-7 `__get_url` builds every URL as host plus `/obix` plus a path with exactly one leading and trailing slash. Why: Niagara answers a different object (or an `err`) for a path without the trailing slash, and watch operations append to it. Check: changes to `__get_url` keep `tests/test_client.py` URL assertions unchanged.
- INV-8 A release bumps `VERSION` in `oBIX/__version__.py` and is published as a new git tag; an existing tag is never moved. Why: consumers pin `@<tag>` in their dependency spec and resolve it by commit. Check: `rg -n "VERSION" oBIX/__version__.py`.

## Quality checks
- Q-1 New XML built from caller values escapes them (`xml.sax.saxutils.quoteattr` or `escape`); do not add more f-string interpolation of raw strings into attributes.
- Q-2 Do not add new `verify=False` call sites or widen the existing ones; a TLS option belongs on `Client.__init__` with a safe default.
- Q-3 New behaviour gets a test in `tests/test_client.py` and, for anything on the wire, in `tests/test_client_e2e.py` against the local server.
- Q-4 New dependencies go in `pyproject.toml` `dependencies` and `uv.lock` together; CI runs `uv lock --check`.
- Q-5 Comments are single line.
- Q-6 `requires-python` stays `>=3.13` while the CI matrix tests 3.13 and 3.14; raising it is a breaking change for consumers.

## Cross-repo contracts
- NETIX backend services install this package from a git tag of this repository (not from PyPI), call `Client(host, username, password)` and use `read_point_value`, `write_point`, `set_point_auto`, `override_point`, `override_point_command` with `DataType.real` by default. Changes reach them only through a new tag, so a breaking change needs a new tag and a coordinated consumer bump.

## Verify
- `uv sync --locked --group dev`
- `uv run pytest -q tests/test_client.py tests/test_client_e2e.py` client and wire behaviour
- `uv run pytest -q` all; `uv run ruff check .`
- `uv lock --check` after any dependency change; `uv build` packaging

## Do not flag
- The package name `oBIX` and `N999`, and broad `except Exception` blocks (`BLE001`): both ignored on purpose in `pyproject.toml`; the client logs and returns `None` or `False` instead of raising.
- Existing `verify=False` and `urllib3.disable_warnings()`: Niagara stations commonly use self-signed certificates. Flag only new instances (Q-2).
- `build-backend = "setuptools.build_meta:__legacy__"` and pinned `setuptools`/`wheel` build requirements.
- `requirements.txt` lagging `pyproject.toml`; `pyproject.toml` is the source of truth.
- Name-mangled `__` private methods in `Client`; tests reach them through the mangled names.
- The cnblogs tutorial link and Chinese-origin naming in `README.md`: upstream history.
