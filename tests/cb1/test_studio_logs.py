"""Exercise native bounded log reads and local-only paste subprocesses."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE


class StudioLogs(unittest.TestCase):
    def test_native_logs_and_local_paste_stub(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            # Only path translation is replaced; test the real log service and child runner.
            (root / "filesystem").mkdir()
            (root / "filesystem/SpecialProtocol.h").write_text(
                "#include <string>\nstruct CSpecialProtocol { static std::string "
                "TranslatePath(const std::string& p){return p;} };")
            built = subprocess.run([
                "c++", "-std=c++20", "-pthread", "-I" + str(root), "-I" + str(TREE / "xbmc"),
                str(Path(__file__).with_name("studio_logs.cpp")),
                str(TREE / "xbmc/network/httprequesthandler/CB1StudioLogs.cpp"),
                str(TREE / "xbmc/utils/Base64.cpp"),
                "-o", str(root / "test")], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            fixture = root / "logs"
            fixture.mkdir()
            ran = subprocess.run([str(root / "test"), str(fixture)], capture_output=True,
                                 text=True, timeout=15)
            self.assertEqual(ran.returncode, 0, ran.stderr)
