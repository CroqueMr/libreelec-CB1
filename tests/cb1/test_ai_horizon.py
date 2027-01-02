# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the pinned engine and Kodi at the 23.976 fps lookahead boundary."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE


@unittest.skipUnless(os.environ.get("CB1_TEST_ENGINE"), "Requires the pinned CB1 engine")
class HorizonTests(unittest.TestCase):
    def test_presentation_at_the_lookahead_boundary(self):
        src = Path(os.environ["CB1_TEST_ENGINE"]) / "src"
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(
                ["cc", "-std=c11", "-I", src, "-c", src / "cb1_hdr10_temporal.c",
                 src / "cb1_hdr10_features.c"], cwd=temp, check=True,
            )
            subprocess.run(
                ["c++", "-std=c++20", "-I", src, "-I", TREE / "xbmc",
                 Path(__file__).with_name("ai_horizon.cpp").resolve(),
                 "cb1_hdr10_temporal.o", "cb1_hdr10_features.o", "-lm", "-o", "horizon"],
                cwd=temp, check=True,
            )
            subprocess.run(["./horizon"], cwd=temp, check=True)
