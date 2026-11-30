"""Verify active NVIDIA output depth from replayed vendor sources."""
import os
from pathlib import Path
import subprocess
import sys
import unittest


class NvidiaOutputBpc(unittest.TestCase):
    def check(self, environment, fixture):
        root = os.environ.get(environment)
        if not root:
            self.skipTest("requires replayed NVIDIA source: " + environment)
        result = subprocess.run([sys.executable, str(Path(__file__).with_name(fixture)), root],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_r620(self):
        self.check("CB1_NVIDIA_SOURCE", "nvidia_r620_output_bpc.py")

    def test_r580(self):
        self.check("CB1_PASCAL_SOURCE", "nvidia_r580_output_bpc.py")
