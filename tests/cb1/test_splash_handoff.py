# SPDX-License-Identifier: MIT
"""Exercise the initramfs splash handoff without mounting a boot device."""
from pathlib import Path
import subprocess
import tempfile
import unittest


INIT = (Path(__file__).resolve().parents[2] / "packages/sysutils/busybox/scripts/init").read_text()


def section(start, end):
    pos = INIT.index(start)
    return INIT[pos:INIT.index(end, pos)]


class SplashHandoff(unittest.TestCase):
    def test_only_successful_normal_boot_hands_off_the_splash(self):
        script = "\n".join((
            section("BREAK_TRIPPED=", "# Get a serial number"),
            section("load_splash() {", "do_reboot() {"),
            section("for arg in $(cat /proc/cmdline)", 'if test "$DEBUG"'),
            "load_splash",
            section("# switch to new sysroot", "exec /usr/bin/busybox switch_root"),
        ))
        script = script.replace("/proc/cmdline", "cmdline").replace("/dev/fb0", "fb0")
        script = script.replace("/sysroot/run/", "./").replace("/splash/", "./")
        script = script.replace("ply-image ", "draw ")
        for option, status, expected in (
            ("quiet", 0, True), ("morequiet", 0, True), ("quiet", 1, False),
            ("nosplash", 0, False), ("debugging", 0, False), ("debug", 0, False),
            ("progress", 0, False), ("systemd.debug_shell=1", 0, False),
        ):
            with self.subTest(option=option, status=status), tempfile.TemporaryDirectory() as work:
                root = Path(work)
                (root / "cmdline").write_text(option)
                (root / "fb0").touch()
                (root / "duo.png").touch()
                helpers = """
                    progress() { :; }
                    debug_msg() { :; }
                    draw() { return "$STATUS"; }
                    SPLASHIMAGE=duo.png
                """
                subprocess.run(["sh", "-ec", helpers + script], cwd=root,
                               env={"STATUS": str(status), "PATH": "/usr/bin:/bin"}, check=True)
                self.assertEqual((root / "libreelec-splash").exists(), expected)
