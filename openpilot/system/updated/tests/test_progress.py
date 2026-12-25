import io
import subprocess
import sys
import unittest

from openpilot.system.updated.progress import (
  LFS_PROGRESS_RE,
  GIT_PROGRESS_RE,
  ProgressParser,
  SpeedEstimator,
  format_download_speed,
  is_progress_line,
  iter_lines,
  run_streaming,
  strip_progress_lines,
)

MIB = 1024 ** 2


def python_cmd(code: str) -> list[str]:
  return [sys.executable, "-c", code]


class TestProgressParser(unittest.TestCase):
  def test_git_line_with_rate(self):
    sample = ProgressParser().feed("Receiving objects:  42% (420/1000), 1.23 MiB | 2.34 MiB/s")
    self.assertIsNotNone(sample)
    self.assertEqual(sample.percent, 42)
    self.assertEqual(sample.received, int(1.23 * MIB))
    self.assertAlmostEqual(sample.rate, 2.34 * MIB)

  def test_git_line_without_size(self):
    sample = ProgressParser().feed("Receiving objects:  42% (420/1000)")
    self.assertIsNotNone(sample)
    self.assertEqual(sample.percent, 42)
    self.assertIsNone(sample.received)
    self.assertIsNone(sample.rate)

  def test_git_done_line(self):
    sample = ProgressParser().feed("Receiving objects: 100% (1000/1000), 5.00 MiB | 2.34 MiB/s, done.")
    self.assertIsNotNone(sample)
    self.assertEqual(sample.percent, 100)
    self.assertAlmostEqual(sample.rate, 2.34 * MIB)

  def test_git_line_without_rate_estimates_speed(self):
    parser = ProgressParser()
    first = parser.feed("Receiving objects:  10% (10/100), 1.00 MiB", now=0.0)
    self.assertEqual(first.percent, 10)
    self.assertIsNone(first.rate)
    second = parser.feed("Receiving objects:  20% (20/100), 2.00 MiB", now=1.0)
    self.assertAlmostEqual(second.rate, MIB)

  def test_new_git_transfer_resets_speed(self):
    parser = ProgressParser()
    parser.feed("Receiving objects:  50% (5/10), 1.00 MiB", now=0.0)
    parser.feed("Receiving objects: 100% (10/10), 2.00 MiB", now=1.0)
    fresh = parser.feed("Receiving objects:   5% (5/100), 1.00 MiB", now=2.0)
    self.assertEqual(fresh.percent, 5)
    self.assertTrue(fresh.restarted)
    self.assertIsNone(fresh.rate)

  def test_new_tree_bytes_restart_after_full_transfer(self):
    parser = ProgressParser()
    first = parser.feed("Receiving objects: 100% (10/10), 2.00 MiB | 2.00 MiB/s", now=0.0)
    self.assertFalse(first.restarted)
    second = parser.feed("Receiving objects: 100% (3/3), 10.00 KiB | 10.00 KiB/s", now=1.0)
    self.assertEqual(second.percent, 100)
    self.assertTrue(second.restarted)
    self.assertAlmostEqual(second.rate, 10 * 1024)

  def test_size_less_restart_line_does_not_compare_old_bytes(self):
    parser = ProgressParser()
    parser.feed("Receiving objects: 100% (10/10), 2.00 MiB | 2.00 MiB/s", now=0.0)
    lazy = parser.feed("Receiving objects:   5% (1/20)", now=1.0)
    self.assertTrue(lazy.restarted)
    self.assertIsNone(lazy.received)
    sized = parser.feed("Receiving objects:  10% (2/20), 100.00 KiB | 1.00 MiB/s", now=2.0)
    self.assertEqual(sized.percent, 10)
    self.assertFalse(sized.restarted)

  def test_byte_units(self):
    sample = ProgressParser().feed("Receiving objects: 100% (3/3), 532 bytes | 0 bytes/s")
    self.assertIsNotNone(sample)
    self.assertEqual(sample.percent, 100)
    self.assertEqual(sample.received, 532)
    self.assertEqual(sample.rate, 0.0)

  def test_byte_size_without_rate_estimates_speed(self):
    parser = ProgressParser()
    first = parser.feed("Receiving objects:  10% (1/10), 10 bytes", now=0.0)
    self.assertEqual(first.received, 10)
    self.assertIsNone(first.rate)
    second = parser.feed("Receiving objects:  20% (2/10), 110 bytes", now=1.0)
    self.assertAlmostEqual(second.rate, 100.0)

  def test_lfs_line(self):
    parser = ProgressParser()
    first = parser.feed("lfs progress: 50 524288 1048576", now=0.0)
    self.assertIsNotNone(first)
    self.assertEqual(first.percent, 50)
    self.assertEqual(first.received, 524288)
    self.assertIsNone(first.rate)
    second = parser.feed("lfs progress: 100 1048576 1048576", now=1.0)
    self.assertEqual(second.percent, 100)
    self.assertAlmostEqual(second.rate, 524288)

  def test_unrelated_lines_ignored(self):
    parser = ProgressParser()
    for line in ("remote: Total 1000 (delta 50), reused 0 (delta 0)", "Cloning into 'tinygrad_repo'...", "", "   "):
      self.assertIsNone(parser.feed(line))

  def test_progress_line_classification(self):
    self.assertTrue(is_progress_line("Receiving objects:  42% (420/1000), 1.23 MiB | 2.34 MiB/s"))
    self.assertTrue(is_progress_line("Receiving objects: 100% (3/3), 532 bytes | 0 bytes/s"))
    self.assertTrue(is_progress_line("lfs progress: 50 524288 1048576"))
    self.assertFalse(is_progress_line("remote: Total 1000 (delta 50)"))
    self.assertFalse(is_progress_line(""))
    self.assertIsNotNone(GIT_PROGRESS_RE.match("Receiving objects:   1% (1/100), 4.00 KiB | 4.00 KiB/s"))
    self.assertIsNotNone(GIT_PROGRESS_RE.match("Receiving objects: 100% (3/3), 532 bytes | 0 bytes/s"))
    self.assertIsNotNone(LFS_PROGRESS_RE.match("lfs progress: 100 1048576 1048576"))


class TestSpeedEstimator(unittest.TestCase):
  def test_ignores_samples_below_minimum_interval(self):
    estimator = SpeedEstimator()
    self.assertIsNone(estimator.update(0, now=0.0))
    self.assertIsNone(estimator.update(100, now=0.1))
    self.assertAlmostEqual(estimator.update(100, now=1.0), 100.0)

  def test_received_drop_resets(self):
    estimator = SpeedEstimator()
    estimator.update(500, now=0.0)
    self.assertIsNone(estimator.update(100, now=1.0))

  def test_smoothing(self):
    estimator = SpeedEstimator(tau=1.0)
    estimator.update(0, now=0.0)
    self.assertAlmostEqual(estimator.update(1000, now=1.0), 1000.0)
    # next second only 2000 bytes arrive: the average moves towards 2000 B/s but not by the full step
    rate = estimator.update(3000, now=2.0)
    self.assertGreater(rate, 1000.0)
    self.assertLess(rate, 2000.0)
    self.assertAlmostEqual(rate, 1000.0 + (1 - 0.36787944117144233) * (2000.0 - 1000.0), places=4)


class TestLineSplitting(unittest.TestCase):
  def test_iter_lines_splits_carriage_return_and_newline(self):
    stream = io.BytesIO(b"a\rb\nc\r\n\nd")
    self.assertEqual(list(iter_lines(stream)), ["a", "b", "c", "", "", "d"])

  def test_iter_lines_trailing_text(self):
    self.assertEqual(list(iter_lines(io.BytesIO(b"one\rtwo"))), ["one", "two"])


class TestStripProgressLines(unittest.TestCase):
  def test_drops_progress_and_keeps_rest(self):
    text = (
      "Receiving objects:  42% (420/1000), 1.23 MiB | 2.34 MiB/s\r"
      + "Receiving objects: 100% (1000/1000), 5.00 MiB | 2.34 MiB/s, done.\n"
      + "remote: Total 1000 (delta 50), reused 0 (delta 0)\n"
      + "fatal: boom \r\n"
    )
    output = strip_progress_lines(text)
    self.assertIn("remote: Total 1000", output)
    self.assertIn("fatal: boom", output)
    self.assertNotIn("Receiving objects", output)

  def test_caps_length(self):
    output = strip_progress_lines("\n".join(f"line {index} " + "x" * 50 for index in range(500)), limit=100)
    self.assertTrue(output.startswith("[truncated]\n"))
    self.assertEqual(len(output), len("[truncated]\n") + 100)


class TestRunStreaming(unittest.TestCase):
  def test_streams_lines_and_drops_progress(self):
    lines = []
    code = (
      "import sys\n"
      + "sys.stdout.write('Receiving objects:  42% (420/1000), 1.23 MiB | 2.34 MiB/s\\r')\n"
      + "sys.stdout.flush()\n"
      + "sys.stdout.write('hello\\n')\n"
      + "sys.stdout.flush()\n"
      + "sys.stdout.write('world\\n')\n"
      + "sys.stdout.flush()\n"
    )
    output = run_streaming(python_cmd(code), on_line=lines.append)
    self.assertIn("hello", output)
    self.assertIn("world", output)
    self.assertNotIn("Receiving objects", output)
    self.assertIn("Receiving objects:  42% (420/1000), 1.23 MiB | 2.34 MiB/s", lines)

  def test_nonzero_exit_carries_stripped_output(self):
    code = (
      "import sys\n"
      + "sys.stdout.write('Receiving objects:  50% (5/10), 1.00 MiB | 1.00 MiB/s\\r')\n"
      + "sys.stdout.write('fatal: nope\\n')\n"
      + "sys.stdout.flush()\n"
      + "sys.exit(3)\n"
    )
    with self.assertRaises(subprocess.CalledProcessError) as context:
      run_streaming(python_cmd(code))
    self.assertEqual(context.exception.returncode, 3)
    self.assertIn("fatal: nope", context.exception.output)
    self.assertNotIn("Receiving objects", context.exception.output)

  def test_timeout_kills_the_child(self):
    code = "import time\nprint('started', flush=True)\ntime.sleep(30)\n"
    with self.assertRaises(subprocess.TimeoutExpired) as context:
      run_streaming(python_cmd(code), timeout=1.0)
    self.assertEqual(context.exception.timeout, 1.0)
    self.assertIn("started", context.exception.output)

  def test_failing_callback_is_reported_once_and_ignored(self):
    calls = []
    failures = []

    def on_line(line):
      calls.append(line)
      raise ValueError("broken callback")

    output = run_streaming(python_cmd("print('a\\nb\\nc', flush=True)"), on_line=on_line,
                           on_callback_error=lambda: failures.append(1))
    self.assertEqual(len(calls), 1)
    self.assertEqual(len(failures), 1)
    self.assertIn("a", output)
    self.assertIn("c", output)


class TestSpeedFormatting(unittest.TestCase):
  def test_unknown_or_zero_speed_is_empty(self):
    for value in (None, 0, 0.0, -5.0):
      self.assertEqual(format_download_speed(value), "")

  def test_kilobytes(self):
    self.assertEqual(format_download_speed(5_000), "5 kB/s")
    self.assertEqual(format_download_speed(500_000), "500 kB/s")

  def test_bytes(self):
    self.assertEqual(format_download_speed(1), "1 B/s")
    self.assertEqual(format_download_speed(999), "999 B/s")

  def test_sub_byte_per_second_is_empty(self):
    self.assertEqual(format_download_speed(0.4), "")
    self.assertEqual(format_download_speed(0.9), "1 B/s")

  def test_megabytes(self):
    self.assertEqual(format_download_speed(2_500_000), "2.5 MB/s")
    self.assertEqual(format_download_speed(999_999), "1.0 MB/s")


if __name__ == "__main__":
  unittest.main()
