# Update download progress and speed in the Software panel

Date: 2026-12-25
Branches: dev

## Goal

While `UpdaterState` is `downloading...` the Software panel's download button shows the active
download's percentage and its current transfer rate (for example `downloading... 42% · 5.7 MB/s`)
instead of a constant `downloading...`. When the downloading phase ends, or the update fails, the
button returns to today's texts.

## Background

- Everything that transfers data while `UpdaterState == "downloading..."` is in `fetch_update()` of
  `openpilot/system/updated/updated.py`:
  - `git fetch origin <branch>` in `OVERLAY_MERGED` (the main repository pack)
  - `git submodule update --init --depth 1 -- tinygrad_repo` and
    `git submodule update --init --recursive` (submodule packs)
  - `tools/lfs.sh pull` (LFS objects through the fork's `lfs.py` and the Hugging Face bucket, only
    for `filter=lfs` files such as the `big_*_tinygrad.pkl` weights)
  - In between, local steps that transfer nothing: checkout, reset, clean, submodule reset.
- `git fetch` and `git submodule update` write progress to stderr when `--progress` is passed
  (`stderr` is not a tty in a subprocess, so git stays silent otherwise). The format is
  `Receiving objects:  42% (420/1000), 1.23 MiB | 2.34 MiB/s`, with updates separated by `\r` on
  one logical line. The percentage is by object count and the rate is git's own smoothed throughput
  estimate. At the end git reports `100% ... , done.` and then `Resolving deltas: ...`.
- There is no total byte size known before a fetch starts (`git ls-remote` only returns commit
  hashes, `remote: Total N (delta X), reused Y (delta Z)` carries counts, not bytes) and every
  submodule clone is a separate repository. An overall percentage over the whole update therefore
  cannot be computed honestly; the plan shows the active transfer's own percentage and resets it
  when the next transfer starts. No weighted or made-up total percentage.
- The AGNOS image download (`handle_agnos_update()` -> `extract_compressed_image()`) already prints
  `Installing <partition>: <p>%`, and `uv sync` in `finalize_update()` prints its own progress, but
  both run under `finalizing update...` or later, not under `downloading...`.
- UI: on `tici`/`tizi` `GuiApplication.big_ui()` is true, so the settings SOFTWARE panel is
  `SoftwareLayoutSP` -> `SoftwareLayout` in
  `openpilot/selfdrive/ui/layouts/settings/software.py`. Its `_update_state()` writes
  `STATE_TO_DISPLAY_TEXT[updater_state]` into the download button's value. The mici layout
  (`openpilot/selfdrive/ui/mici/layouts/settings/software.py`) is not used on this device.

## Scope

- Files:
  - `openpilot/system/updated/progress.py` (new): pure-Python git progress parser, speed estimator,
    line-splitting reader and streaming command runner; no `fcntl`, no Params or `swaglog` import,
    so it is unit-testable on the Windows host
  - `openpilot/system/updated/updated.py`: Params-backed progress reporter (`DownloadProgress`),
    wiring in `fetch_update()`
  - `openpilot/common/params_keys.h`: the two new params (`UpdaterDownloadPercent` INT,
    `UpdaterDownloadSpeed` FLOAT, `CLEAR_ON_MANAGER_START`)
  - `openpilot/system/updated/tests/__init__.py` and
    `openpilot/system/updated/tests/test_progress.py` (new)
  - `lfs.py`: optional throttled progress line in `pull()` (only takes effect for updates whose
    candidate checkout already ships this file)
  - `openpilot/selfdrive/ui/layouts/settings/software.py`: percent and speed display while downloading
  - this plan
- Out of scope: AGNOS image download progress, `uv sync` progress, the mici Software layout, PitStop
  update status (`openpilot/pitstop/handlers.py`), any combined overall percentage, git protocol
  changes.

## Steps

- [x] `progress.py`: `ProgressParser.feed(line)` for `Receiving objects:` with and without the
      `| <rate>` part and for the `100% ..., done.` case; unit conversion KiB/MiB/GiB to bytes;
      `SpeedEstimator` (git-reported rate when present, exponential moving average over the
      received-bytes delta otherwise); `iter_lines()` that yields on `\r` and `\n`.
- [x] `progress.py`: `run_streaming(cmd, cwd=None, env=None, timeout=None, on_line=None,
      on_callback_error=None)` using `subprocess.Popen` with `stderr=subprocess.STDOUT`, calling the
      callback per line while the command runs, raising `CalledProcessError` (or `TimeoutExpired`
      after killing the child) with the output. Deviation from the draft: `run_streaming` lives in
      `progress.py` instead of `updated.py`, and it returns the progress-filtered, capped output
      (no raw copy kept) - `updated.py` imports `fcntl` and `swaglog`, neither of which imports on
      the Windows host, so keeping the runner next to the parser is what makes it unit-testable.
      `run()` stays unchanged for all other call sites.
- [x] `updated.py`: `DownloadProgress` reporter with `UpdaterDownloadPercent` (int, -1 unknown) and
      `UpdaterDownloadSpeed` (float bytes/s, -1 unknown), registered in
      `openpilot/common/params_keys.h` (`CLEAR_ON_MANAGER_START`); writes throttled to one per
      second plus the first known percent, `block=False`; guard lock plus `active` flag so lines of
      an abandoned reader thread are ignored; one instance per streamed command. Values are cleared
      by `stop()` after every streamed command and by `set_params()` (which runs right after
      `UpdaterState` goes back to `idle`).
- [x] `updated.py` `fetch_update()`: `run_download()` wraps `progress.start()/stop()` around
      `run_streaming` for `git fetch --progress`, both `git submodule update ... --progress` calls
      and `tools/lfs.sh pull` (with `LFS_PROGRESS=1`); local steps keep `run()`. Progress lines are
      dropped from everything that is logged or put into `LastUpdateException`.
- [x] `lfs.py` `pull()`: `LfsProgressReporter` prints a throttled `lfs progress: <percent>
      <downloaded_bytes> <total_bytes>` line to stderr when `LFS_PROGRESS` is set. Percent counts
      bytes of all objects including ones already in the store (so it reaches 100), the byte
      counter carries only freshly downloaded bytes (rate source) with a per-span high-water mark so
      retries do not count bytes twice. Older candidates print nothing, so the UI just shows plain
      `downloading...` there.
- [x] UI `openpilot/selfdrive/ui/layouts/settings/software.py`: in `_update_state()`, when
      `updater_state == "downloading..."`, `download_state_text()` builds the value from
      `tr("downloading...")`, the percent and ` · <speed>`; otherwise the existing mapping.
      `format_download_speed()` lives in `progress.py` (testable on the host) and formats decimal
      units (`MB/s` above 1 MB/s, `kB/s` below) so the label matches the math; the draft said
      1024-based. `ButtonAction.get_width_hint()` sizes the value area to the text, so the line
      fits without eliding (33 characters at font size 50 on the 2160-wide tici UI).
- [x] Tests: `openpilot/system/updated/tests/test_progress.py` with plain `unittest.TestCase`
      (not `OpenpilotTestCase`, whose `manager`/`hardware` import needs `fcntl`): parser cases
      (rate/no rate, byte units, `done.`, restart on percent and received-byte drops, unrelated
      lines), speed estimator, `iter_lines`, `strip_progress_lines`, `run_streaming` with a Python
      child emitting `\r`-separated progress lines (success, non-zero exit, timeout, failing
      callback), and `format_download_speed`. The reporter is exercised through the
      parser/estimator; there is no separate put-callback stub because `DownloadProgress` itself
      needs the native Params.
- [x] Lint (`uvx ruff check`), `scripts/lint/check_indentation.py` and `py_compile` on the changed
      Python files.
- [x] Commit the plan first (`plan: update download progress`), then implement, then mandatory
      independent review by both `glm-5.3-flash` and `deepseek-v4.1-flash` in rounds until both
      report no bugs; record the verdict in this plan.

## Verification

- [x] Unit tests on the Windows host:
      `.venv/Scripts/python.exe -m pytest openpilot/system/updated/tests/test_progress.py`:
      28 passed.
- [x] `uvx ruff check` on `progress.py`, `updated.py`, `test_progress.py`, `software.py`, `lfs.py`:
      All checks passed. `scripts/lint/check_indentation.py`: exit 0. `py_compile`: OK.
- [x] Static check of the UI file (`raylib_nb` is not available on the host).
- [x] Plan-match check against this file before the commits.
- [x] Independent subagent review (`glm-5.3-flash` and `deepseek-v4.1-flash`, round verdicts
      recorded here).
      Round 1 verdict: both found bugs. Fixed: (1) lfs.py counted retried bytes twice -> per-span
      high-water mark in `download_http`; (2) LFS percent from raw received bytes could exceed 100
      and stored objects spiked the rate -> reporter emits percent plus downloaded-only bytes,
      parser clamps to 100 and feeds only downloaded bytes to the speed estimator; (3)
      `run_streaming` could leave its reader thread behind after a timeout (stale `feed` after
      `stop`) -> guarded `on_callback_error`, OSError-tolerant reader, per-command
      `DownloadProgress` with lock and `active` flag, snapshot of the collected lines; (4) rate was
      not cleared when a new transfer started without a percent drop (consecutive `100%` submodule
      clones) -> parser reports `restarted` on percent or received-byte drops and the reporter
      clears the rate; (5) git byte units (`532 bytes | 0 bytes/s`) were not parsed -> regex accepts
      `bytes?`; (6) `format_download_speed` showed `0 kB/s` and `1000 kB/s` -> promotes to `B/s`/
      `MB/s`. Plan-match points taken: scope lists `params_keys.h`, param clearing described as
      implemented.
      Round 2 verdict: `glm-5.3-flash` no bugs; `deepseek-v4.1-flash` found four edge cases. Fixed:
      (1) after a percent-drop restart a size-less line kept the old received-byte baseline, so the
      next sized line reported a second restart -> restart now resets the baseline; (2) speeds below
      0.5 B/s formatted as `0 B/s` -> empty instead; (3) lfs.py `print` to a closed stderr raised
      `BrokenPipeError` inside the retryable `ConnectionError` clause of `download_http` and could
      double-count a chunk -> reporter disables itself on `OSError` and `reported` advances before
      `add_bytes`; (4) git translates the progress title and wraps it to `COLUMNS` -> streamed
      commands run with `LC_ALL=C` and `COLUMNS=200`. Tests 28 passed.
      Round 3 verdict: no bugs from either reviewer (`deepseek-v4.1-flash`, `glm-5.3-flash`); all
      four fixes verified, 28 tests pass, ruff/indentation/py_compile clean.
- [ ] On-device check (user): the Software panel shows a growing percentage and a plausible MB/s
      while downloading, plain `downloading...` during the local steps, and the normal texts again
      after the download finishes or fails.

## Status

- [x] in progress
- [x] done

Note: the on-device check above is left for the user; the host tests, lint and the three review
rounds are done and clean.
