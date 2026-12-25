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
    line-splitting reader; no `fcntl`, no Params import, so it is unit-testable on the Windows host
  - `openpilot/system/updated/updated.py`: streaming command runner, Params-backed progress reporter,
    wiring in `fetch_update()`, param lifecycle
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

- [ ] `progress.py`: `parse_git_progress(line)` for `Receiving objects:` with and without the
      `| <rate>` part and for the `100% ..., done.` case; unit conversion KiB/MiB/GiB to bytes;
      a speed estimator (git-reported rate when present, exponential moving average over the
      received-bytes delta otherwise); a line reader that yields on `\r` and `\n`.
- [ ] `updated.py`: add `run_streaming(cmd, cwd=None, env=None, timeout=None, on_line=None)` using
      `subprocess.Popen` with `stderr=subprocess.STDOUT`, capturing the full output, calling the
      callback per progress line, raising `CalledProcessError` with the output on a non-zero exit
      code and killing the child on timeout. `run()` stays unchanged for all other call sites.
- [ ] `updated.py`: add a Params-backed progress reporter with `UpdaterDownloadPercent` (int,
      -1 unknown) and `UpdaterDownloadSpeed` (float bytes/s, -1 unknown), writes throttled to at
      most one per second or on percent change, `block=False`; reset on start, end and in a
      `finally` on failure. Clear both params in `set_params()` and before `UpdaterState` goes to
      `idle`.
- [ ] `updated.py` `fetch_update()`: run `git fetch --progress`, both `git submodule update`
      commands with `--progress` (verify the device git accepts it) and `tools/lfs.sh pull` through
      `run_streaming`, feeding the parser/reporter from the callback. Progress lines must not be
      logged raw: the returned output that is logged and used in error messages keeps only
      non-progress lines, capped in length, while the full raw text stays internal.
- [ ] `lfs.py` `pull()`: while objects finish downloading, print a throttled progress line to stderr
      (done/total objects and received bytes); parse that line in `updated.py` as a third progress
      source. Older candidates print nothing, so the UI just shows plain `downloading...` there.
- [ ] UI `openpilot/selfdrive/ui/layouts/settings/software.py`: in `_update_state()`, when
      `updater_state == "downloading..."` and `UpdaterDownloadPercent >= 0`, build the value as
      `tr("downloading...")` plus ` <pct>%` plus ` · <speed>` when the speed is > 0, formatted
      1024-based with one decimal (`MB/s`); otherwise keep the existing mapping. Check the text fits
      the tici list item value area and shorten the label if it is truncated.
- [ ] Tests: parser cases (with and without rate, 100%/done, unrelated lines), speed estimator,
      `run_streaming` with a Python child emitting `\r`-separated progress lines (success, non-zero
      exit carrying output, timeout), reporter throttle and reset with a put-callback stub, UI
      formatting helper.
- [ ] Lint (`uvx ruff check`, `scripts/lint/check_indentation.py`) on the changed Python files and
      `py_compile` of the changed files.
- [ ] Commit the plan first (`plan: update download progress`), then implement, then mandatory
      independent review by both `glm-5.3-flash` and `deepseek-v4.1-flash` in rounds until both
      report no bugs; record the verdict in this plan.

## Verification

- [ ] Unit tests on the Windows host:
      `.venv/Scripts/python.exe -m pytest openpilot/system/updated/tests/test_progress.py`.
      Everything these tests import must not import `fcntl` or the native Params library; the
      reporter is tested through a plain put-callback.
- [ ] Lint and indentation checks on the changed files.
- [ ] Static check of the UI file (`raylib_nb` is not available on the host).
- [ ] Plan-match check against this file before the commits.
- [ ] Independent subagent review (`glm-5.3-flash` and `deepseek-v4.1-flash`, round verdicts
      recorded here).
- [ ] On-device check (user): the Software panel shows a growing percentage and a plausible MB/s
      while downloading, plain `downloading...` during the local steps, and the normal texts again
      after the download finishes or fails.

## Status

- [ ] in progress
- [ ] done
