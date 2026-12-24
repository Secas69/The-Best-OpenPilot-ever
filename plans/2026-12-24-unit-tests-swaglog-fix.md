# CI unit tests: swaglog broken by TestRestartInPlace

Date: 2026-12-24
Branches: dev

## Goal

Make the `unit tests` job of `.github/workflows/tests.yaml` pass again. On the 2026-12-24 upstream
sync it ends with `18 failed, 598 error`; every failure traces to
`openpilot/common/swaglog.py:94 assert self.sock is not None` in `UnixDomainSocketHandler.emit`.

Root cause: the upstream test `TestRestartInPlace.test_execs_the_manager_launcher` in
`openpilot/pitstop/tests/test_hotspot.py` calls `handlers.restart_in_place()` for real, and that
function calls the real `logging.shutdown()`. `logging.shutdown()` closes cloudlog's
`UnixDomainSocketHandler` (`sock = None`) but leaves its `pid` set, so every later `cloudlog` call
in that test worker process (`os.getpid() == self.pid`, no reconnect) hits the assert. The test
runner reuses worker processes across test batches, so every batch that lands on that worker
afterwards fails (navigation, dashcam runtime, mapd, logreader, athena, plotjuggler, ...). The
upstream repository's own unit tests job fails the same way on its commit.

## Scope

- `openpilot/pitstop/tests/test_hotspot.py`: in `TestRestartInPlace.test_execs_the_manager_launcher`,
  mock `handlers.logging.shutdown` (and assert it was called once) so the real logging shutdown does
  not run in the test process.
- Out of scope: `restart_in_place()` itself (the shutdown is intentional before `os.execv`), the CI
  workflow, other tests.

## Steps

- [x] Write and commit this plan (`c5d3a30778`).
- [x] Patch `test_hotspot.py` as described (`ec30ad3815`).
- [x] Reproduce the poisoning before/after with a small script (cloudlog call, run TestRestartInPlace,
  cloudlog call): failed with AssertionError before, prints OK after; targeted test files pass
  (105 tests: test_hotspot, test_navigation, test_mapd_location, test_runtime).
- [x] Independent review by `deepseek-v4.1-flash` and `glm-5.3-flash`: both APPROVED on the diff
  before commit.
- [x] Commit, push `dev` (`ec30ad3815`), `unit tests` job of run 51476818103 passed.

## Verification

- [x] Cloudlog still works after TestRestartInPlace in the same process; `logging.shutdown` asserted
  patched.
- [x] ruff, py_compile, targeted tests (test_hotspot, test_navigation, dashcam test_runtime, mapd
  location) pass.
- [x] Privacy scan and plan-match check.
- [x] Review verdict recorded; CI `unit tests` green on the pushed commit (run 51476818103: static
  analysis, unit tests and opendbc tests all success).

## Status

- [x] done
