"""Verify the TV-led HDMI recovery budget with the shipped GBM code."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import body

TREE = Path(os.environ["KODI_NATIVE_SOURCE_TREE"]) if "KODI_NATIVE_SOURCE_TREE" in os.environ else None


@unittest.skipUnless(TREE, "requires the prepared Kodi source")
class TVLedEdidRecovery(unittest.TestCase):
    def test_sink_identity_recovery_budget_and_deadline(self):
        with tempfile.TemporaryDirectory() as temporary:
            binary = Path(temporary) / "check"
            fixture = Path(__file__).with_name("tvled_edid_recovery.cpp")
            subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 "-I", str(TREE / "xbmc"), str(fixture), "-o", str(binary)],
                check=True,
            )
            subprocess.run([str(binary)], check=True)

    def test_both_gbm_paths_gate_admission_and_preserve_transaction_owners(self):
        for renderer in ("GL", "GLES"):
            with self.subTest(renderer=renderer):
                name = f"WinSystemGbm{renderer}Context"
                source = (TREE / "xbmc/windowing/gbm" / f"{name}.cpp").read_text()
                prepare = body(source, f"bool C{name}::PrepareDVOutputFrame(")
                setup = body(source, f"bool C{name}::SetVideoOutput(")
                recover = body(source, f"bool C{name}::RecoverDVActivation(")
                present = body(source, f"void C{name}::PresentFrame(")
                stop = body(source, f"bool C{name}::StopDVBridgePlayback(")
                self.assertLess(prepare.index("WaitForCommittedTVLedEdid("),
                                prepare.index("m_dvSelection = selection;"))
                self.assertLess(setup.index("WaitForCommittedTVLedEdid("),
                                setup.index("m_dvSelection = SelectedDVOutput("))
                self.assertIn("TrackTVLedEdid(TVLedEdidOwner(", prepare)
                self.assertIn("m_tvLedEdidRecovery.FirstPresented(", present)
                self.assertIn("if (presented && (m_dvActivating || m_tvLedEdidRecovery.NeedsFirstFrame())", present)
                self.assertLess(recover.index("PollRejectedDVSurface()"), recover.index("PollTVLedEdid()"))
                self.assertLess(recover.index("PollTVLedEdid()"), recover.index("EndDVBridge()"))
                self.assertIn("superseded = !current;", recover)
                self.assertIn("drm->DVActivationFailures() == 1", recover)
                self.assertIn("m_tvLedEdidRecovery.Stop(m_dvState.Captured() && m_dvBridge && !m_dvBridge->PlayerLed());", stop)
                self.assertIn("m_tvLedEdidRecovery.CancelStopCheck();", setup)
                loop = body(source, f"void C{name}::PresentRender(")
                self.assertIn("!m_dvStopPending && !m_dvOrdinaryFrame && !m_dvState.Captured() && CheckStoppedTVLedLink()", loop)
                admission = body(source, f"bool C{name}::WaitForCommittedTVLedEdid(")
                self.assertIn("GetVideoProcessingGeneration()", admission)
                self.assertIn("BeginHandoff(owner,", admission)
                self.assertLess(admission.index("DeferStaleHandoff("), admission.index("!m_tvLedEdidRecovery.Matches(owner)"))
                self.assertIn("player->IsPausedPlayback()", admission)
                self.assertLess(admission.index("UpdatePause(owner,"), admission.index("PollTVLedEdid()"))
                self.assertIn("m_dvSelection.route != DVBRIDGE::OutputRoute::NativeDV", admission)
        source = (TREE / "xbmc/windowing/gbm/WinSystemGbm.cpp").read_text()
        refresh = body(source, "bool CWinSystemGbm::RefreshDisplayInfoForVideo(")
        self.assertIn("m_publishedEdidBlob != UINT64_MAX && !publishedBlob", refresh)
        self.assertLess(refresh.index("PublishedLoss("), refresh.index("m_displayEdid ="))

    def test_seek_during_edid_read_never_admits_the_stale_picture(self):
        for name in ('WinSystemGbmGLContext', 'WinSystemGbmGLESContext'):
            with self.subTest(backend=name), tempfile.TemporaryDirectory() as tmp:
                source = (TREE / "xbmc/windowing/gbm" / f"{name}.cpp").read_text()
                gate = body(source, f"bool C{name}::WaitForCommittedTVLedEdid(")
                start = gate.index('const auto result = PollTVLedEdid();')
                end = gate.index('if (result == Recovery::Result::Waiting)', start)
                program = r'''
#include <cassert>
struct Recovery {
  enum class Result { Waiting, Ready, Failed };
  struct Owner {int generation;bool operator==(const Owner&) const=default;};
  bool finished{};
  void Finish(){finished=true;}
} m_tvLedEdidRecovery;
struct Cache {int generation=1;int GetVideoProcessingGeneration(){return generation;}} cache;
struct CServiceBroker {static Cache& GetDataCacheCore(){return cache;}};
Recovery::Owner TVLedEdidOwner(int picture){return {picture};}
bool defer(bool handoff, Recovery::Result reply){
  const int picture=cache.generation;
  const auto owner=TVLedEdidOwner(picture);
  auto PollTVLedEdid=[&](){++cache.generation;return reply;};
  CHECK
  assert(false);
  return false;
}
int main(){
  using Result=Recovery::Result;
  assert(defer(true, Result::Waiting) && !m_tvLedEdidRecovery.finished);
  assert(defer(true, Result::Ready) && !m_tvLedEdidRecovery.finished);
  assert(!defer(true, Result::Failed) && m_tvLedEdidRecovery.finished);
  m_tvLedEdidRecovery.finished=false;
  assert(!defer(false, Result::Waiting) && m_tvLedEdidRecovery.finished);
}
'''.replace('CHECK', gate[start:end])
                binary = Path(tmp) / 'poll'
                subprocess.run(['c++', '-std=c++20', '-x', 'c++', '-', '-o', str(binary)],
                               input=program, text=True, check=True)
                subprocess.run([binary], check=True)

    def test_stop_probe_requires_a_confirmed_disconnection(self):
        src = (TREE / "xbmc/windowing/gbm/drm/DRMConnector.cpp").read_text()
        method = body(src, 'bool CDRMConnector::ReprobeIfDisconnected(')
        program = r'''
#include <cassert>
#include <memory>
enum { DRM_MODE_CONNECTED, DRM_MODE_DISCONNECTED, DRM_MODE_UNKNOWNCONNECTION };
struct drmModeConnector { int connection; };
using DrmModeConnectorDeleter = std::default_delete<drmModeConnector>;
int status, finalStatus, probes;
drmModeConnector* drmModeGetConnectorCurrent(int, int id) {
  assert(id==534);
  return status < 0 ? nullptr : new drmModeConnector{status};
}
drmModeConnector* drmModeGetConnector(int, int id) {
  assert(id==534); ++probes;
  return finalStatus < 0 ? nullptr : new drmModeConnector{finalStatus};
}
constexpr int LOGINFO=0;
struct CLog { template<class... T> static void Log(T...) {} };
struct CDRMConnector {
  int m_fd=10;
  int GetId() const { return 534; }
  bool ReprobeIfDisconnected() const METHOD
};
int main(){
  CDRMConnector c;
  status=DRM_MODE_CONNECTED;assert(!c.ReprobeIfDisconnected());
  status=DRM_MODE_UNKNOWNCONNECTION;assert(!c.ReprobeIfDisconnected());
  status=-1;assert(!c.ReprobeIfDisconnected() && probes==0);
  status=DRM_MODE_DISCONNECTED;
  finalStatus=DRM_MODE_DISCONNECTED;assert(!c.ReprobeIfDisconnected() && probes==1);
  finalStatus=-1;assert(!c.ReprobeIfDisconnected() && probes==2);
  finalStatus=DRM_MODE_CONNECTED;assert(c.ReprobeIfDisconnected() && probes==3);
}'''.replace('METHOD', method)
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / 'probe'
            subprocess.run(['c++', '-std=c++20', '-x', 'c++', '-', '-o', str(binary)],
                           input=program, text=True, check=True)
            subprocess.run([binary], check=True)
