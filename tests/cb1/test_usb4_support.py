# SPDX-License-Identifier: GPL-2.0-only
"""Check Generic USB4 module selection with the pinned kernel's dependencies."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.environ.get("CB1_KERNEL_SOURCE"), "matched kernel required")
class GenericUSB4(unittest.TestCase):
    def test_controller_driver_is_modular(self):
        version = json.loads((ROOT / "config/cb1-versions.json").read_text())["Linux"]["version"]
        configs = ROOT / "projects/Generic/linux"
        for directory in (configs, configs / version):
            with self.subTest(directory=directory), tempfile.TemporaryDirectory() as output:
                config = Path(output) / ".config"
                shutil.copyfile(directory / "linux.x86_64.conf", config)
                subprocess.run(["make", "-s", "-C", os.environ["CB1_KERNEL_SOURCE"],
                                "O=" + output, "ARCH=x86_64", "olddefconfig"], check=True)
                enabled = dict(line.split("=", 1) for line in config.read_text().splitlines()
                               if line.startswith("CONFIG_") and "=" in line)
                self.assertEqual(enabled.get("CONFIG_USB4"), "m")
                # USB4 would otherwise switch on Intel display tunnelling by default.
                for option in ("DRM_I915_DP_TUNNEL", "DRM_XE_DP_TUNNEL", "USB4_DEBUGFS_WRITE"):
                    self.assertNotIn("CONFIG_" + option, enabled)
