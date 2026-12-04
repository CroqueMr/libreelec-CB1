"""Exercise the real native Studio volatile playback session."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE

class LiveEditTests(unittest.TestCase):
    def test_latest_wins_receipt_restore_owner_and_expiry(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "studio-live"
            result = subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 "-I", str(TREE / "xbmc"), str(Path(__file__).with_name("studio_live_edit.cpp")),
                 "-o", str(exe)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

if __name__ == "__main__":
    unittest.main()
