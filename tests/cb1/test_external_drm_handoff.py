"""Exercise the boot-local HDMI ceiling handoff using the shipped Kodi helper."""
from pathlib import Path
import subprocess
import os
import tempfile
import unittest

from test_native_video_source import TREE, body


class ExternalDepthHandoffTests(unittest.TestCase):
    def test_one_shot_handoff_requires_matching_sink_and_valid_ceiling(self):
        code = r"""
#include "DRMDepthHandoff.h"
#include <cassert>
#include <filesystem>
#include <fstream>
using namespace KODI::WINDOWING::GBM;
int main(int argc, char** argv)
{
  const std::filesystem::path f = argv[1];
  const auto returned = f.string() + ".return";
  auto arm = [&] { std::ofstream(f) << "armed invocation\n"; };
  auto claim = [&] { std::filesystem::rename(f, returned); };
  const std::string sink = "gpu0 HDMI-A-1 id=5 EDID=1234";
  auto restore = [&](const std::string& identity, uint64_t current, uint64_t min, uint64_t max) {
    return TakeExternalDepth(f, identity, current, {min, max});
  };
  // Reproduce the external compositor leaving 8 after a valid 12 or 16 ceiling.
  for (uint64_t cap : {10u, 12u, 16u}) {
    arm(); assert(SaveExternalDepth(f, sink, cap)); claim();
    assert(restore(sink, 8, 8, 16) == cap);
    assert(!restore(sink, 8, 8, 16)); // consumed even if the caller fails
  }
  // The same verified external invocation may leave a 10-bit ceiling.
  arm(); assert(SaveExternalDepth(f, sink, 12)); claim();
  assert(restore(sink, 10, 8, 16) == 12);
  // Already restored, higher, or outside the current property range.
  for (uint64_t current : {12u, 16u}) {
    arm(); assert(SaveExternalDepth(f, sink, 12)); claim();
    assert(!restore(sink, current, 8, 16));
    assert(!restore(sink, 8, 8, 16));
  }
  arm(); assert(SaveExternalDepth(f, sink, 12)); claim();
  assert(!restore(sink, 0, 8, 16));
  arm(); assert(SaveExternalDepth(f, sink, 12)); claim();
  assert(!restore(sink, 8, 10, 16));
  arm(); assert(!SaveExternalDepth(f, sink, 8));
  arm(); assert(!SaveExternalDepth(f, "", 12));
  arm(); assert(SaveExternalDepth(f, sink, 16)); claim();
  assert(!restore(sink, 8, 8, 12)); // changed property range
  arm(); assert(SaveExternalDepth(f, sink, 12)); claim();
  assert(!restore("different connector", 8, 8, 16));
  assert(!restore(sink, 8, 8, 16)); // do not retry stale data
  arm(); assert(SaveExternalDepth(f, sink, 12));
  assert(!restore(sink, 8, 8, 16)); // LE must claim the exact invocation
  std::ofstream(returned) << "ready invocation\ninvalid\n";
  assert(!restore(sink, 8, 8, 16));
  assert(!std::filesystem::exists(returned));
}
"""
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "handoff"
            result = subprocess.run(
                ["c++", "-std=c++20", "-I" + str(TREE / "xbmc/windowing/gbm/drm"),
                 "-x", "c++", "-", "-o", str(binary)],
                input=code, text=True, capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            subprocess.run([str(binary), str(Path(directory) / "handoff-state")], check=True)

    def test_capture_and_restore_in_drm_owner_lifecycle(self):
        source = (TREE / "xbmc/windowing/gbm/WinSystemGbm.cpp").read_text()
        init = body(source, "bool CWinSystemGbm::InitWindowSystem()")
        destroy = body(source, "bool CWinSystemGbm::DestroyWindowSystem()")
        self.assertLess(init.index("RestoreExternalMaxBpc("),
                        init.index("m_defaultMaxBpc = connector->GetPropertyValue(MAX_BPC)"))
        self.assertLess(destroy.index("connector->SetProperty(MAX_BPC, *m_defaultMaxBpc)"),
                        destroy.index("SaveExternalMaxBpc("))


    def test_only_the_matching_external_invocation_can_claim(self):
        root = Path(__file__).resolve().parents[2]
        script = root / "packages/mediacenter/kodi/scripts/kodi-drm-handoff"
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            state = directory / "depth"
            returned = directory / "depth.return"
            systemctl = directory / "systemctl"
            systemctl.write_text("#!/bin/sh\n[ \"$1\" != is-active ] || exit \"${TEST_ACTIVE:-0}\"\nprintf '%s\\n' \"$TEST_INVOCATION\"\n")
            systemctl.chmod(0o755)
            environment = dict(os.environ, PATH=f"{directory}:{os.environ['PATH']}",
                               KODI_DRM_HANDOFF_FILE=str(state),
                               INVOCATION_ID="0123456789abcdef0123456789abcdef",
                               KODI_EXTERNAL_SESSION="wayland",
                               TEST_INVOCATION="0123456789abcdef0123456789abcdef")

            def run(action, **changes):
                subprocess.run(["sh", str(script), action],
                               env=dict(environment, **changes), check=True)

            run("arm")
            token = environment["INVOCATION_ID"]
            self.assertEqual(state.read_text(), f"armed {token}\n")
            run("claim")  # Kodi did not leave a verified snapshot
            self.assertFalse(state.exists())
            self.assertFalse(returned.exists())

            run("arm")
            state.write_text(f"ready {token}\nfixture\n")
            run("claim", TEST_INVOCATION="different")
            self.assertFalse(state.exists())
            self.assertFalse(returned.exists())

            run("arm")
            state.write_text(f"ready {token}\nfixture\n")
            run("claim")
            run("disarm")  # the claimed return must survive the launcher exit
            self.assertFalse(state.exists())
            self.assertEqual(returned.read_text(), f"ready {token}\nfixture\n")
            run("claim")  # no replay
            self.assertFalse(returned.exists())

            run("arm")
            state.write_text(f"ready {token}\nfixture\n")
            run("disarm")  # killed launcher: do not leak state to a later start
            self.assertFalse(state.exists())
            run("arm")
            state.write_text(f"ready {token}\nfixture\n")
            run("claim", TEST_ACTIVE="1")
            self.assertFalse(state.exists())
            self.assertFalse(returned.exists())
            run("arm")
            run("disarm")
            self.assertFalse(state.exists())
            run("arm", KODI_EXTERNAL_SESSION="plain")
            self.assertFalse(state.exists())

    def test_actual_connector_io_guards_and_readback(self):
        source = (TREE / "xbmc/windowing/gbm/WinSystemGbm.cpp").read_text()
        save = body(source, "void SaveExternalMaxBpc(")
        restore = body(source, "void RestoreExternalMaxBpc(")
        code = r"""
#include "DRMDepthHandoff.h"
#include <cassert>
#include <string>
using namespace KODI::WINDOWING::GBM;
constexpr const char* MAX_BPC = "max bpc";
constexpr int LOGDEBUG=0, LOGINFO=1, LOGWARNING=2;
struct CLog { template<class... T> static void Log(T&&...) {} };
struct CDRMConnector {
  std::string sink = "gpu HDMI-A-1 EDID-A";
  std::optional<uint64_t> wire = 12;
  uint64_t cache = 12;
  bool immutable=false, rejection=false, loseReadback=false;
  unsigned writes=0;
  auto IsPropertyImmutable(const char*) { return std::optional<bool>{immutable}; }
  auto ReadPropertyValue(const char*) { return wire; }
  auto GetRangePropertyLimits(const char*) {
    return std::optional<std::pair<uint64_t,uint64_t>>{{8,16}};
  }
  int GetPropertyId(const char*) { return 1; }
  bool SetProperty(const char*, uint64_t requested) {
    ++writes;
    if (rejection) return false;
    cache=requested;
    wire=loseReadback ? std::nullopt : std::optional<uint64_t>{requested};
    return true;
  }
  void CachePropertyValue(int, uint64_t actual) { cache=actual; }
};
std::filesystem::path path;
auto ExternalDepthHandoffPath() { return path; }
auto ExternalDepthSink(int, CDRMConnector* connector) {
  return connector ? connector->sink : std::string{};
}
void SaveExternalMaxBpc(int fd, CDRMConnector* connector,
                        std::optional<uint64_t> inherited, const std::string& originalSink) @SAVE@
void RestoreExternalMaxBpc(int fd, CDRMConnector* connector) @RESTORE@
int main(int argc, char** argv) {
  path=argv[1];
  auto arm=[&] { std::ofstream(path) << "armed invocation\n"; };
  auto claim=[&] { std::filesystem::rename(path,path.string()+".return"); };
  const std::string original="gpu HDMI-A-1 EDID-A";
  CDRMConnector c;
  // A change of sink between Kodi startup and shutdown must not bless the old cap.
  arm(); c.sink="gpu HDMI-A-1 EDID-B";
  SaveExternalMaxBpc(1,&c,12,original); claim();
  c.wire=8; c.cache=8; RestoreExternalMaxBpc(1,&c);
  assert(c.writes==0 && c.cache==8);
  // Restore only the actual, verified previous ceiling.
  c.sink=original; c.wire=12; arm();
  SaveExternalMaxBpc(1,&c,12,original); claim();
  c.wire=8; RestoreExternalMaxBpc(1,&c);
  assert(c.writes==1 && c.wire==12 && c.cache==12);
  // A failed readback may not turn the requested high ceiling into Auto state.
  arm(); SaveExternalMaxBpc(1,&c,12,original); claim();
  c.wire=8; c.cache=8; c.loseReadback=true; RestoreExternalMaxBpc(1,&c);
  assert(c.writes==2 && !c.wire && c.cache==8);
  c.loseReadback=false; c.wire=12; arm();
  SaveExternalMaxBpc(1,&c,12,original); claim();
  c.wire=8; c.cache=8; c.rejection=true; RestoreExternalMaxBpc(1,&c);
  assert(c.writes==3 && c.wire==8 && c.cache==8);
}
""".replace("@SAVE@", save).replace("@RESTORE@", restore)
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "connector"
            result = subprocess.run(
                ["c++", "-std=c++20", "-I" + str(TREE / "xbmc/windowing/gbm/drm"),
                 "-x", "c++", "-", "-o", str(binary)],
                input=code, text=True, capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            subprocess.run([str(binary), str(Path(directory) / "handoff-state")], check=True)
