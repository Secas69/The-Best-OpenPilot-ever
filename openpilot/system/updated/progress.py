"""Progress helpers for the updater's download steps.

Kept free of fcntl and the Params library so the parsing, speed estimation and line reading
are unit-testable on any host, not only on the device.
"""
import contextlib
import dataclasses
import math
import os
import re
import subprocess
import threading
import time
from collections.abc import Iterator
from typing import IO

# git writes progress updates to stderr as one logical line per update, separated by '\r':
#   Receiving objects:  42% (420/1000), 1.23 MiB | 2.34 MiB/s
#   Receiving objects: 100% (1000/1000), 5.00 MiB | 2.34 MiB/s, done.
# small transfers and stalls use byte units: '532 bytes | 0 bytes/s'
GIT_PROGRESS_RE = re.compile(
  r"^Receiving objects:\s+(?P<percent>\d+)% \(\d+/\d+\)"
  + r"(?:,\s*(?P<size>[\d.]+)\s*(?P<size_unit>KiB|MiB|GiB|bytes?))?"
  + r"(?:\s*\|\s*(?P<rate>[\d.]+)\s*(?P<rate_unit>KiB|MiB|GiB|bytes?)/s)?"
)

# lfs.py pull() progress line, emitted when LFS_PROGRESS is set in the environment:
# percent of all objects (stored ones included), freshly downloaded bytes, total bytes
LFS_PROGRESS_RE = re.compile(
  r"^lfs progress:\s+(?P<percent>\d+)\s+(?P<downloaded>\d+)\s+(?P<total>\d+)$"
)

BYTES_PER_UNIT = {"byte": 1, "bytes": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}

# chars of non-progress command output kept for logs and error messages
MAX_COMMAND_OUTPUT = 5000
# time constant of the fallback rate estimate (seconds)
SPEED_TAU = 3.0
# minimum time between two received-byte samples of the fallback rate estimate (seconds)
SPEED_MIN_SAMPLE = 0.2
# a rate reported by the tool or estimated from its byte counts wins over the process I/O meter
# for this many seconds after its last update
PARSER_RATE_TTL = 2.5
# the process I/O meter's rate is only trusted this long after its last sample, so it disappears
# when the transfer stops (local steps like resolving deltas or hashing)
METER_RATE_TTL = 1.0
# the meter stops publishing once the process tree's read bytes did not grow for this long
METER_STALL_TIMEOUT = 0.75
# seconds between two /proc samples of the process speed meter
PROCESS_SAMPLE_INTERVAL = 0.25


@dataclasses.dataclass(frozen=True)
class ProgressSample:
  percent: int | None = None
  received: int | None = None  # cumulative bytes of this transfer, when known
  rate: float | None = None  # bytes/s reported by the tool itself, when known
  restarted: bool = False  # this line starts a new transfer, its rate is not known yet


class SpeedEstimator:
  """Fallback transfer rate from cumulative received bytes when the tool reports none."""

  def __init__(self, tau: float = SPEED_TAU):
    self._tau = tau
    self._last: tuple[float, int] | None = None
    self._rate: float | None = None

  def reset(self) -> None:
    self._last = None
    self._rate = None

  def update(self, received: int, now: float | None = None) -> float | None:
    now = time.monotonic() if now is None else now
    if self._last is None:
      self._last = (now, received)
      return self._rate
    last_now, last_received = self._last
    if received < last_received:  # a new transfer started
      self.reset()
      self._last = (now, received)
      return self._rate
    elapsed = now - last_now
    if elapsed < SPEED_MIN_SAMPLE:
      return self._rate
    self._last = (now, received)
    instant = (received - last_received) / elapsed
    if self._rate is None:
      self._rate = instant
    else:
      alpha = 1.0 - math.exp(-elapsed / self._tau)
      self._rate += alpha * (instant - self._rate)
    return self._rate


def _bytes(value: str, unit: str) -> float:
  return float(value) * BYTES_PER_UNIT[unit]


class ProgressParser:
  """Turns progress lines of the download tools into ProgressSamples."""

  def __init__(self, estimator: SpeedEstimator | None = None):
    self._estimator = estimator if estimator is not None else SpeedEstimator()
    self._percent: int | None = None
    self._received: int | None = None

  def reset(self) -> None:
    self._estimator.reset()
    self._percent = None
    self._received = None

  def _restarted(self, percent: int, received: int | None) -> bool:
    # every git fetch/clone and every lfs pull prints its own progress block starting from the
    # beginning; a drop in percent or in received bytes means a new transfer started, so its
    # rate must not be mixed with the rate of the previous one
    percent_drop = self._percent is not None and percent < self._percent
    received_drop = self._received is not None and received is not None and received < self._received
    restarted = percent_drop or received_drop
    if restarted:
      self._estimator.reset()
      # the new transfer's baseline: a line without size leaves no received bytes to compare to
      self._received = received
    elif received is not None:
      self._received = received
    self._percent = percent
    return restarted

  def feed(self, line: str, now: float | None = None) -> ProgressSample | None:
    line = line.strip()
    if not line:
      return None

    match = GIT_PROGRESS_RE.match(line)
    if match is not None:
      percent = min(100, int(match.group("percent")))
      size, size_unit = match.group("size"), match.group("size_unit")
      received = int(_bytes(size, size_unit)) if size is not None and size_unit is not None else None
      restarted = self._restarted(percent, received)
      rate_text, rate_unit = match.group("rate"), match.group("rate_unit")
      rate = _bytes(rate_text, rate_unit) if rate_text is not None and rate_unit is not None else None
      if received is not None:
        estimate = self._estimator.update(received, now)
        if rate is None:
          rate = estimate
      return ProgressSample(percent=percent, received=received, rate=rate, restarted=restarted)

    match = LFS_PROGRESS_RE.match(line)
    if match is not None:
      percent = min(100, int(match.group("percent")))
      received = int(match.group("downloaded"))
      restarted = self._restarted(percent, received)
      rate = self._estimator.update(received, now)
      return ProgressSample(percent=percent, received=received, rate=rate, restarted=restarted)

    return None


def is_progress_line(line: str) -> bool:
  line = line.strip()
  return bool(line) and (GIT_PROGRESS_RE.match(line) is not None or LFS_PROGRESS_RE.match(line) is not None)


def pick_download_rate(parser_rate: float | None, parser_rate_ts: float, meter_rate: float | None,
                       meter_rate_ts: float, now: float, parser_ttl: float = PARSER_RATE_TTL,
                       meter_ttl: float = METER_RATE_TTL) -> float | None:
  """Effective rate: the fresh tool-reported/estimated rate first, a fresh meter rate otherwise."""
  if parser_rate is not None and now - parser_rate_ts <= parser_ttl:
    return parser_rate
  if meter_rate is not None and now - meter_rate_ts <= meter_ttl:
    return meter_rate
  return None


def read_process_tree_bytes(root_pid: int, proc_root: str = "/proc") -> int | None:
  """Largest 'rchar' of root_pid and its descendants, or None when /proc is not available.

  Every stage of a transfer pipeline reads the same stream (remote helper, fetch-pack, index-pack),
  so the stages are not summed - that would count the download two or three times. The largest
  value is the best estimate of the bytes transferred so far. Linux only."""
  try:
    entries = os.listdir(proc_root)
  except OSError:
    return None

  parents: dict[int, int] = {}
  for name in entries:
    if not name.isdigit():
      continue
    try:
      with open(os.path.join(proc_root, name, "stat"), "rb") as f:
        stat = f.read()
    except OSError:
      continue  # the process exited meanwhile
    # 'pid (comm) state ppid ...': comm can contain spaces and parentheses, so split after the last ')'
    rest = stat[stat.rfind(b")") + 1:].split()
    if len(rest) < 2:
      continue
    try:
      parents[int(name)] = int(rest[1])
    except ValueError:
      continue
  if root_pid not in parents:
    return None

  children: dict[int, list[int]] = {}
  for pid, ppid in parents.items():
    children.setdefault(ppid, []).append(pid)
  tree: list[int] = []
  seen: set[int] = {root_pid}
  stack = [root_pid]
  while stack:
    pid = stack.pop()
    tree.append(pid)
    for child in children.get(pid, ()):
      # seen guards against a parent cycle from a pid-reuse race while /proc was scanned
      if child not in seen:
        seen.add(child)
        stack.append(child)

  largest: int | None = None
  for pid in tree:
    try:
      with open(os.path.join(proc_root, str(pid), "io"), "rb") as f:
        first = f.readline()
    except OSError:
      continue
    if not first.startswith(b"rchar:"):
      continue
    try:
      rchar = int(first.split()[1])
    except (IndexError, ValueError):
      continue
    largest = rchar if largest is None else max(largest, rchar)
  return largest


class ProcessSpeedMeter:
  """Transfer rate of a running command from the bytes its process tree reads (Linux /proc).

  git only adds its byte count and rate to a progress line once its throughput estimate has run
  for about half a second, and small packs get no rate before the final "done." line - until
  then the lines are percent-only. Sampling /proc/<pid>/io 'rchar' gives a rate from the start,
  independently of what the tool prints. rchar counts every byte read, not only network data, so
  this is only used for network-dominated commands (git fetch and submodule updates), where local
  reads are negligible; the LFS pull has exact byte counts in its own progress lines and keeps
  the meter off."""

  def __init__(self, root_pid: int, on_rate, sampler=None, interval: float = PROCESS_SAMPLE_INTERVAL):
    self._root_pid = root_pid
    self._on_rate = on_rate
    self._sampler = sampler if sampler is not None else read_process_tree_bytes
    self._interval = interval
    self._stop_event = threading.Event()
    self._thread: threading.Thread | None = None

  def start(self) -> None:
    thread = threading.Thread(target=self._run, daemon=True)
    thread.start()
    # only assigned once running, so stop() never joins a thread that was never started
    self._thread = thread

  def stop(self) -> None:
    self._stop_event.set()
    thread, self._thread = self._thread, None
    if thread is not None:
      with contextlib.suppress(RuntimeError):
        thread.join(timeout=1.0)

  def _run(self) -> None:
    estimator = SpeedEstimator()
    last_total: int | None = None
    last_progress = time.monotonic()
    while True:
      now = time.monotonic()
      try:
        total = self._sampler(self._root_pid)
      except Exception:
        total = None
      if total is not None:
        if total != last_total:
          last_total = total
          last_progress = now
        rate = estimator.update(total, now)
        # while the tree reads nothing (resolving deltas, hashing), the decaying rate would be a
        # lie: stop publishing it so the consumer's meter rate ages out
        if rate is not None and rate >= 0 and now - last_progress <= METER_STALL_TIMEOUT:
          try:
            self._on_rate(rate)
          except Exception:
            return  # the consumer is gone or broken: stop reporting, never break the update
      if self._stop_event.wait(self._interval):
        return


def format_download_speed(bytes_per_second: float | None) -> str:
  """Transfer rate for the UI, decimal units and promoted when rounding reaches the next unit."""
  if not bytes_per_second or bytes_per_second <= 0:
    return ""
  if bytes_per_second >= 999_500:  # rounds to 1000 kB/s, so show MB/s
    return f"{bytes_per_second / 1_000_000:.1f} MB/s"
  if bytes_per_second >= 999.5:  # rounds to 0 kB/s below 500 B/s, so show B/s
    return f"{bytes_per_second / 1000:.0f} kB/s"
  text = f"{bytes_per_second:.0f} B/s"
  return "" if text == "0 B/s" else text


def strip_progress_lines(text: str, limit: int = MAX_COMMAND_OUTPUT) -> str:
  """Drop progress updates and empty fragments from captured command output for logging."""
  lines = [line for line in re.split(r"[\r\n]+", text) if line.strip() and not is_progress_line(line)]
  output = "\n".join(lines)
  if len(output) > limit:
    output = "[truncated]\n" + output[-limit:]
  return output


def iter_lines(stream: IO[bytes], chunk_size: int = 4096) -> Iterator[str]:
  """Yield lines split on both '\\r' and '\\n', without waiting for a newline.

  Progress updates end in '\\r' on a single line, and a pipe only becomes readable once it has
  data, so a single read syscall per chunk is enough. Streams without a file descriptor fall
  back to a plain read.
  """
  fd = None
  try:
    fd = stream.fileno()
  except (AttributeError, OSError, ValueError):
    fd = None

  buffer = b""
  while True:
    data = os.read(fd, chunk_size) if fd is not None else stream.read(chunk_size)
    if not data:
      break
    buffer += data
    while True:
      indexes = [index for index in (buffer.find(b"\r"), buffer.find(b"\n")) if index >= 0]
      if not indexes:
        break
      index = min(indexes)
      line, buffer = buffer[:index], buffer[index + 1:]
      yield line.decode("utf-8", "replace")
  if buffer:
    yield buffer.decode("utf-8", "replace")


def run_streaming(cmd: list[str], cwd: str | None = None, env: dict[str, str] | None = None,
                  timeout: float | None = None, on_line=None, on_callback_error=None, on_started=None) -> str:
  """Like subprocess check_output, but hands every output line to on_line while it runs.

  Progress lines are dropped from the returned output (which is also capped), so logs and error
  messages stay readable. A failing on_line callback is reported once through on_callback_error
  and does not stop the command: progress reporting must never break an update. on_started gets
  the child's pid right after it was spawned."""
  proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
  assert proc.stdout is not None
  stdout = proc.stdout
  lines: list[str] = []
  callback_failed = False
  if on_started is not None:
    with contextlib.suppress(Exception):
      on_started(proc.pid)

  def reader() -> None:
    nonlocal callback_failed
    try:
      for line in iter_lines(stdout):
        lines.append(line)
        if on_line is not None and not callback_failed:
          try:
            on_line(line)
          except Exception:
            callback_failed = True
            if on_callback_error is not None:
              with contextlib.suppress(Exception):
                on_callback_error()
    except OSError:
      # the pipe was closed under the reader (a grandchild kept it open past the kill): stop here
      pass
    finally:
      with contextlib.suppress(OSError):
        stdout.close()

  thread = threading.Thread(target=reader, daemon=True)
  thread.start()
  timed_out = False
  try:
    returncode = proc.wait(timeout=timeout)
  except subprocess.TimeoutExpired:
    timed_out = True
    proc.kill()
    returncode = proc.wait()
  thread.join(timeout=5)

  # a child that outlived the kill and kept the pipe open leaves the daemon reader blocked; the
  # callback owner ignores stale lines, and a snapshot of the lines keeps this read safe
  output = strip_progress_lines("\n".join(lines.copy()))
  if timed_out:
    raise subprocess.TimeoutExpired(cmd, timeout, output=output)
  if returncode != 0:
    raise subprocess.CalledProcessError(returncode, cmd, output=output)
  return output
