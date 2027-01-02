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
                self.assertIn("RefreshVideoSink(!m_dvStopPending && !m_dvOrdinaryFrame && !m_dvState.Captured()", loop)
                egl = (TREE / "xbmc/windowing/gbm/WinSystemGbmEGLContext.cpp").read_text()
                poll = body(egl, "bool CWinSystemGbmEGLContext::RefreshVideoSink(")
                self.assertIn("canCheckStop && CheckStoppedTVLedLink()", poll)
                self.assertIn("RefreshDisplayInfoForVideo()", poll)
                admission = body(source, f"bool C{name}::WaitForCommittedTVLedEdid(")
                self.assertIn("GetVideoProcessingGeneration()", admission)
                self.assertIn("BeginHandoff(owner,", admission)
                self.assertLess(admission.index("DeferStaleHandoff("), admission.index("!m_tvLedEdidRecovery.Matches(owner)"))
                self.assertIn("player->IsPausedPlayback()", admission)
                self.assertLess(admission.index("UpdatePause(owner,"), admission.index("PollTVLedEdid()"))
                self.assertIn("m_dvSelection.route != DVBRIDGE::OutputRoute::NativeDV", admission)
                # The waiting picture has to see what the returned sink can do.
                self.assertLess(admission.index('"resumed"'), admission.index("RefreshDVOutputCapabilities();"))
                # A lost interrupt is looked for even when another poll took this turn of the timer.
                polling = body(source, f"CTVLedEdidRecovery::Result C{name}::PollTVLedEdid(")
                self.assertLess(polling.index("TakeProbe("), polling.index("IsTimePast()"))
                self.assertIn('connector->GetType() == "DP"', polling)
                # HDR10 and HDR10+ shown as Dolby Vision are admitted here first.
                queue = body(source, f"bool C{name}::PrepareHDR10AIQueue(")
                self.assertLess(queue.index("WaitForCommittedTVLedEdid(picture)"), queue.index("GetDVOutputCapabilities(&picture"))
        source = (TREE / "xbmc/windowing/gbm/WinSystemGbm.cpp").read_text()
        refresh = body(source, "bool CWinSystemGbm::RefreshDisplayInfoForVideo(")
        self.assertIn("m_publishedEdidBlob != UINT64_MAX && !publishedBlob", refresh)
        self.assertLess(refresh.index("PublishedLoss("), refresh.index("m_displayEdid ="))

    def test_paused_tvled_follows_the_presented_page_across_two_edid_losses(self):
        for name in ('WinSystemGbmGLContext', 'WinSystemGbmGLESContext'):
            with self.subTest(backend=name), tempfile.TemporaryDirectory() as tmp:
                source = (TREE / "xbmc/windowing/gbm" / f"{name}.cpp").read_text()
                present = body(source, f"void C{name}::PresentFrame(")
                start = present.index("if (presented && (m_dvActivating || m_tvLedEdidRecovery.NeedsFirstFrame())")
                accepted = present[start:present.index(';', start) + 1]
                gate = body(source, f"bool C{name}::WaitForCommittedTVLedEdid(")
                changed = body(gate, "if (result == Recovery::Result::Failed && !handoff")
                program = r'''
#include "windowing/gbm/TVLedEdidRecovery.h"
#include <cassert>
#include <optional>
using Recovery = KODI::WINDOWING::GBM::CTVLedEdidRecovery;
namespace DVBRIDGE {
enum class OutputRoute { NativeDV, PlayerLed };
uint64_t DiagnosticNowMs() { return 1000; }
}
int main()
{
  Recovery m_tvLedEdidRecovery;
  auto& link = m_tvLedEdidRecovery;
  const Recovery::Owner first{3,5,7}, current{3,5,8};
  const std::vector<uint8_t> good{1,2}, other{3,4};
  link.Track(first,534,30,good,100);
  link.FirstPresented(first,110);
  link.Track(current,534,30,good,900);
  const bool m_dvActivating = false;
  struct { DVBRIDGE::OutputRoute route; } m_dvSelection{DVBRIDGE::OutputRoute::NativeDV};
  auto flip = [&](Recovery::Owner page, bool presented) {
    struct { struct { uint64_t stream; } identity; uint64_t selectionRevision, informationGeneration; }
      submitted{{page.stream},page.policy,page.generation};
    ACCEPTED
  };
  flip(first,true);
  flip(current,false);
  assert(!link.UpdatePause(current,true,950));
  flip(current,true);
  for (uint64_t loss : {100000,133650})
  {
    assert(link.PublishedLoss(534,good,loss));
    assert(!link.BeginHandoff(current,loss+33));
    assert(link.UpdatePause(current,true,loss+45));
    assert(link.Inspect(534,0,{},false,loss+46)==Recovery::Result::Waiting);
    const uint64_t delay = loss == 100000 ? 492 : 3004;
    assert(link.Inspect(534,31,good,true,loss+delay)==Recovery::Result::Ready);
    link.Finish();
  }
  assert(link.UpdatePause(current,true,140000));
  assert(link.Inspect(534,32,other,true,140500)==Recovery::Result::Failed);
  link.Finish();
  bool m_dvEndPending = false;
  std::optional<int> m_dvConfiguredOutput{1};
  auto reject = [&]() CHANGED;
  assert(reject() && m_dvEndPending && !m_dvConfiguredOutput && !link.Matches(current));
  link.Track(current,534,32,other,141000);
  assert(!link.UpdatePause(current,true,141010));
  link.FirstPresented(current,141020);
  assert(link.PublishedLoss(534,other,150000));
}
'''.replace('ACCEPTED', accepted).replace('CHANGED', changed)
                binary = Path(tmp) / 'standby'
                subprocess.run(['c++', '-std=c++20', '-Wall', '-Wextra', '-Werror',
                                '-I', str(TREE / 'xbmc'), '-x', 'c++', '-', '-o', str(binary)],
                               input=program, text=True, check=True)
                subprocess.run([binary], check=True)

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

    def test_vaapi_timeout_needs_a_fresh_committed_wait(self):
        src = (TREE / "xbmc/cores/VideoPlayer/DVDCodecs/Video/VAAPI.cpp").read_text()
        end = src.index('  CLog::Log(LOGERROR,\n            "VAAPI::{} - timed out waiting for output message')
        wait = src.index('m_inMsgEvent.Wait(2000ms)', src.index('CDecoder::Decode('))
        start = src.rindex('\n    }\n', 0, wait) + len('\n    }\n')
        program = r'''
#include "windowing/gbm/TVLedEdidRecovery.h"
#include <cassert>
#include <chrono>
using namespace std::chrono_literals;
using Link = KODI::WINDOWING::GBM::CTVLedEdidRecovery;
constexpr int LOGINFO=0;
struct CLog { static void Log(int, const char*) {} };
struct Event {
  Link link;
  unsigned pollAt{};
  bool Wait(std::chrono::milliseconds delay) {
    assert(delay == 2000ms);
    if (pollAt) link.Inspect(534, 0, {}, false, pollAt);
    return false;
  }
} m_inMsgEvent;
bool retry(unsigned pollAt) {
  m_inMsgEvent.pollAt = pollAt;
  for (int n=0; n<2; ++n) {
    if (n) return true;
    WATCHDOG
  return false;
}
int main() {
  auto& link = m_inMsgEvent.link;
  const Link::Owner owner{3,5,7};
  link.Track(owner,534,30,{1,2},1000);
  link.FirstPresented(owner,1010);
  assert(!retry(0));
  assert(link.Begin(Link::Cause::Committed,owner,1100));
  assert(retry(3000));
  assert(retry(5000));
  assert(!retry(6100));
  assert(!retry(0));
  link.Finish();
  assert(!retry(6500));
  link.Track({4,5,8},534,30,{1,2},7000);
  assert(link.Begin(Link::Cause::RejectedTest,{4,5,8},7100));
  assert(!retry(7600));
}
'''.replace('WATCHDOG', src[start:end])
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / 'watchdog'
            subprocess.run(['c++', '-std=c++20', '-DHAVE_DVBRIDGE', '-I', str(TREE / 'xbmc'),
                            '-x', 'c++', '-', '-o', str(binary)], input=program, text=True, check=True)
            subprocess.run([binary], check=True)
