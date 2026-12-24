# AGENTS.md

Guidance for coding agents and people working in this repository.

## What this is

Python client for the oBIX protocol, used against Niagara stations: reads points, history and
alarms, and writes, overrides and releases points. Services install it from a git tag and use it to
write setpoints to building plant, so a wrong value or a misread result can move real equipment.

## Before you change anything

Read `REVIEWER.md`: it holds the rules a reviewer applies here. Treat every `INV-n` as a
constraint.

## Commands

- `uv sync --locked --group dev` installs the locked dependencies.
- `uv run pytest -q tests/test_client.py` one focused file; `uv run pytest -q` runs everything,
  including `tests/test_client_e2e.py` against a local HTTP server.
- `uv run ruff check .` lints.
- `uv lock --check` proves the lock file matches `pyproject.toml`; `uv build` proves the package
  builds.

## Delivery workflow

- Read `REVIEWER.md` before changing anything: it holds the rules a reviewer applies here.
- Every pull request body has three sections: Summary (what changed and why), Evidence (output
  from running something, not reasoning) and Merge danger (can it be undone by reverting, and
  who is affected if it is wrong).
- This repository is public. Put no customer name, host name, internal repository name or
  internal reasoning in code, commits, issues or pull requests.
- Automated agents never merge, enable auto-merge, push to the default branch or create
  release tags.

## Traps

- The default branch is `master`, not `main`. Branch from it and open pull requests against it.
- Write, override and auto methods report failure by return value and do not raise: `"OK"` on
  success, the station's error text on a protocol error, `False` on an HTTP or serialization
  failure. The error text is truthy, so compare with `"OK"`.
- Reads return `None` on any failure.
- Pass a `DataType` member, not a string. `override_point` sends any type it does not recognise as
  `str`, without an error.
- `DataType` integer values are stored by callers. Never renumber them.
