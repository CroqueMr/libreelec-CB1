"""Exercise the Linux display-wake jobs without suspending the build host."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_native_video_source import TREE, body


class ResumeScreensaverTests(unittest.TestCase):
    def test_linux_wake_dismisses_dim_and_preserves_display_power_and_locked_savers(self):
        manager = (TREE / "xbmc/powermanagement/PowerManager.cpp").read_text()
        wake = body(manager, "void CPowerManager::OnWake()")
        # Run the display jobs between closing Busy and restoring the audio engine.
        display = wake.split("dialog->Close(true);", 1)[1]
        display = display.split("CServiceBroker::GetActiveAE()", 1)[0]
        program = r'''
#include <cassert>
#include <string>
struct Power {
  bool active, dpms;
  std::string id;
  bool timer = false;
  bool IsInScreenSaver() const { return active; }
  bool IsDPMSActive() const { return dpms; }
  const std::string& ScreensaverIdInUse() const { return id; }
  void WakeUpScreenSaverAndDPMS() { active = false; dpms = false; }
  void ResetScreenSaver() { if (!active && !dpms) timer = true; }
};
void resume(Power* appPower) { DISPLAY }
int main() {
  for (const char* id : {"screensaver.xbmc.builtin.dim", "screensaver.xbmc.builtin.black"}) {
    Power saver{true, false, id};
    resume(&saver);
    assert(!saver.active && saver.timer);
  }
  Power awake{false, false, ""};
  resume(&awake);
  assert(!awake.active && awake.timer);
  Power displayOff{true, true, "screensaver.xbmc.builtin.dim"};
  resume(&displayOff);
  assert(displayOff.active && displayOff.dpms);
  Power addon{true, false, "screensaver.password-protected"};
  resume(&addon);
  assert(addon.active);
}
'''.replace("DISPLAY", "\n" + display + "\n")
        with tempfile.TemporaryDirectory() as tmp:
            executable = Path(tmp) / "resume"
            subprocess.run(["c++", "-std=c++17", "-DTARGET_LINUX", "-x", "c++", "-",
                            "-o", str(executable)], input=program, text=True, check=True)
            result = subprocess.run([executable], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
