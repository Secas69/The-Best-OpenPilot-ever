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

- [ ] Write and commit this plan.
- [ ] Patch `test_hotspot.py` as described.
- [ ] Reproduce the poisoning before/after with a small script (cloudlog call, run TestRestartInPlace,
  cloudlog call) and run the affected test files with `tools/test_runner.py`.
- [ ] Independent review by `deepseek-v4.1-flash` and `glm-5.3-flash`; fix findings and re-review
  until both approve.
- [ ] Commit, push `dev`, confirm the `unit tests` job passes.

## Verification

- [ ] Cloudlog still works after TestRestartInPlace in the same process; `logging.shutdown` asserted
  patched.
- [ ] ruff, py_compile, targeted tests (test_hotspot, test_navigation, dashcam test_runtime, mapd
  location) pass.
- [ ] Privacy scan and plan-match check.
- [ ] Review verdict recorded; CI `unit tests` green on the pushed commit.

## Status

- [ ] in progress
- [ ] done
