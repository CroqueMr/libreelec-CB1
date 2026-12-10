"""Compatibility explanations must not serialize an already admitted CB1 output."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class AsyncOutputAdmissionTests(unittest.TestCase):
    def test_admitted_policy_is_not_an_internal_render_failure(self):
        source = (TREE / 'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        prepare = body(source, 'CDVBridgeGLES::FrameStatus CDVBridgeGLES::PrepareFrame(')
        start=prepare.index('  auto policy = selected ?')
        selection=prepare[start:prepare.index(';',start)+1]
        start=prepare.index('  const bool fallback =') if '  const bool fallback =' in prepare else prepare.index('  if (!selected &&')
        selection+=prepare[start:prepare.index('  // Capture the proven observation key')]
        program = r'''
#include <cassert>
constexpr int DVBRIDGE_MODE_STANDARD=0,DVBRIDGE_MODE_HDR10_BASIC=2,
 DVBRIDGE_MODE_HDR10_EXPERT=3,DVBRIDGE_MODE_ENHANCED_DV=5,DVBRIDGE_ADAPTIVE_A=0;
namespace DVBRIDGE {enum class OutputMode {Standard,HDR10,MasterReference};}
struct TestPolicy {int mode=6,tv=1,adaptive=1;};
struct Preferences {DVBRIDGE::OutputMode output=DVBRIDGE::OutputMode::HDR10;
 bool allowMasterFallback=false,valid=true;TestPolicy requested;
 TestPolicy Policy()const{return requested;}bool ProfileValid(int=0)const{return valid;}};
struct CDVBridgeGLES {enum class FrameStatus{Ready,Unsupported};};
using FrameStatus=CDVBridgeGLES::FrameStatus;
auto internalFallback(const Preferences& preferences,const TestPolicy* selected){
 BODY
 return CDVBridgeGLES::FrameStatus::Ready;
}
int main(){
 Preferences p;TestPolicy basic;basic.mode=DVBRIDGE_MODE_HDR10_BASIC;
 assert(internalFallback(p,&basic)==CDVBridgeGLES::FrameStatus::Ready);
 p.valid=false;assert(internalFallback(p,&basic)==CDVBridgeGLES::FrameStatus::Ready);
 p.requested.mode=DVBRIDGE_MODE_HDR10_EXPERT;assert(internalFallback(p,nullptr)==CDVBridgeGLES::FrameStatus::Unsupported);
 p.requested.mode=DVBRIDGE_MODE_ENHANCED_DV;assert(internalFallback(p,nullptr)==CDVBridgeGLES::FrameStatus::Unsupported);
 p.valid=true;assert(internalFallback(p,nullptr)==CDVBridgeGLES::FrameStatus::Ready);
}
'''.replace('BODY', selection)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'check.cpp').write_text(program)
            built = subprocess.run(['c++', '-std=c++20', str(root/'check.cpp'), '-o', str(root/'check')],
                capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            run = subprocess.run([str(root/'check')], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_sdr_gui_redraw_keeps_async_scanout(self):
        source = (TREE / 'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        prepare = body(source, 'CDVBridgeGLES::FrameStatus CDVBridgeGLES::PrepareFrame(')
        begin = prepare.index(';', prepare.index('uint64_t revision =')) + 1
        refresh = prepare[begin:prepare.index('  if (m_failedIdentity', begin)]
        begin = prepare.index('  const bool eligible', begin)
        admission = prepare[begin:prepare.index('  if (m_dvPolicyActive)', begin)]
        program = r"""
#include <cassert>
#include <cstdint>
#include <initializer_list>
#include "dvbridge_policy.h"

struct Binding
{
  int stream = 1, picture = 2, revision = 3;
  bool operator==(const Binding&) const = default;
};

namespace DVBRIDGE
{
uint64_t NextRevisionAfter(uint64_t revision) { return revision + 1; }
}

struct State
{
  struct FrameStatus { static constexpr bool Failed = false; };
  bool m_pending = false, m_hasCommitted = true, m_committedPacked = false;
  bool sameGeometry = true, allowPacked = true, allowAsync = true, asyncSetting = true;
  bool m_fallback = false, m_pendingHDR10Fallback = false, m_directUsable = true;
  bool expansion = false;
  bool m_committedOverlayRequiresFullRaster = false, m_overlayRequiresFullRaster = false;
  bool m_pendingOverlayRequiresFullRaster = false;
  int m_nativeOverlayRevision = 0, m_committedOverlayRevision = 0;
  uint64_t m_committedRevision = 10, m_geometryRevision = 10, m_overlayRefreshRevision = 0;
  Binding m_committedBinding, m_pendingBinding;
  void Cancel() { m_pending = false; }
  enum dvbridge_mode m_committedMode = DVBRIDGE_MODE_SDR, mode = DVBRIDGE_MODE_SDR;
  struct { Binding binding; bool lease = true; } base;
  struct Layer { bool lease; };
  const Layer* enhancement = nullptr;
  const dvbridge_curve_config* curve = nullptr;

  bool prepare(uint64_t revision = 10)
  {
    const auto policy = dvbridge_policy{.mode = mode};
    REFRESH
    ADMISSION
    return eligible;
  }
};

int main()
{
  State redraw;
  assert(redraw.prepare() && redraw.m_geometryRevision == 11);
  assert(!State{}.prepare(11)); // real settings revision
  State geometry;
  geometry.sameGeometry = false;
  assert(!geometry.prepare());
  State mode;
  mode.m_committedMode = DVBRIDGE_MODE_STANDARD;
  assert(!mode.prepare());
  State lease;
  lease.base.lease = false;
  assert(!lease.prepare());
  State unavailable;
  unavailable.allowAsync = false;
  assert(!unavailable.prepare());
  State blocked;
  blocked.asyncSetting = false;
  assert(!blocked.prepare());
  State capture;
  capture.allowPacked = false;
  assert(!capture.prepare());
  State hdr10;
  hdr10.mode = hdr10.m_committedMode = DVBRIDGE_MODE_HDR10_EXPERT;
  assert(hdr10.prepare() && hdr10.m_geometryRevision == 11);
  State expandedHdr;
  expandedHdr.mode = expandedHdr.m_committedMode = DVBRIDGE_MODE_HDR10_BASIC;
  expandedHdr.expansion = true;
  assert(expandedHdr.prepare() && expandedHdr.m_geometryRevision == 11);
  assert(expandedHdr.prepare(11) && expandedHdr.m_overlayRefreshRevision == 11);
  assert(expandedHdr.prepare(11));
  State hdrNewSource = expandedHdr;
  ++hdrNewSource.base.binding.picture;
  assert(!hdrNewSource.prepare(11));
  State hdrNewPolicy = expandedHdr;
  assert(!hdrNewPolicy.prepare(12));
  State hdrCapture = expandedHdr;
  hdrCapture.allowAsync = false;
  assert(!hdrCapture.prepare(11));
  State hdrResize = expandedHdr;
  hdrResize.sameGeometry = false;
  assert(!hdrResize.prepare(11));
  State ordinaryHdr;
  ordinaryHdr.mode = ordinaryHdr.m_committedMode = DVBRIDGE_MODE_HDR10_BASIC;
  assert(!ordinaryHdr.prepare());
  for (int guard = 0; guard < 6; ++guard)
  {
    State blockedHdr;
    blockedHdr.mode = blockedHdr.m_committedMode = DVBRIDGE_MODE_HDR10_BASIC;
    blockedHdr.expansion = true;
    if (guard == 0) blockedHdr.sameGeometry = false;
    if (guard == 1) blockedHdr.allowPacked = false;
    if (guard == 2) blockedHdr.allowAsync = false;
    if (guard == 3) blockedHdr.base.lease = false;
    if (guard == 4) blockedHdr.m_fallback = true;
    if (guard == 5) blockedHdr.m_committedMode = DVBRIDGE_MODE_STANDARD;
    assert(!blockedHdr.prepare());
  }
  State expandedDV;
  expandedDV.mode = expandedDV.m_committedMode = DVBRIDGE_MODE_STANDARD;
  expandedDV.expansion = true;
  expandedDV.m_committedPacked = true;
  expandedDV.m_nativeOverlayRevision = 1;
  assert(expandedDV.prepare() && expandedDV.m_geometryRevision == 11);
  assert(expandedDV.m_overlayRefreshRevision == 11);
  // Re-enter the exact rekey after retirement and again after L1 Busy.
  assert(expandedDV.prepare(11) && expandedDV.m_geometryRevision == 11);
  assert(expandedDV.prepare(11) && expandedDV.m_geometryRevision == 11);
  assert(expandedDV.m_overlayRefreshRevision == 11);
  // A scaled/placed SDR frame uses the external RGB GUI pass even when the
  // native overlay is available. Its real overlay revision still owns a rekey.
  State rgb;
  rgb.mode = rgb.m_committedMode = DVBRIDGE_MODE_STANDARD;
  rgb.expansion = true;
  rgb.m_committedPacked = false;
  rgb.m_nativeOverlayRevision = 1;
  assert(rgb.prepare() && rgb.m_overlayRefreshRevision == 11);
  assert(rgb.prepare(11));
  State rgbUnchanged;
  rgbUnchanged.mode = rgbUnchanged.m_committedMode = DVBRIDGE_MODE_STANDARD;
  rgbUnchanged.expansion = true;
  assert(!rgbUnchanged.prepare()); // no actual GUI revision, do not admit async
  State rgbCapture = rgb;
  rgbCapture.allowAsync = false;
  assert(!rgbCapture.prepare(11));
  State rgbNewSource = rgb;
  ++rgbNewSource.base.binding.picture;
  assert(!rgbNewSource.prepare(11));
  State rgbSettings = rgb;
  assert(!rgbSettings.prepare(12));
  State superseded = expandedDV;
  superseded.base.binding.picture++;
  assert(!superseded.prepare(11));
  assert(superseded.m_overlayRefreshRevision == 0);
  State settings = expandedDV;
  assert(!settings.prepare(12));
  assert(settings.m_overlayRefreshRevision == 0);
  State resized = expandedDV;
  resized.sameGeometry = false;
  assert(!resized.prepare(11));
  assert(resized.m_overlayRefreshRevision == 0);
  State capturing = expandedDV;
  capturing.allowPacked = false;
  assert(!capturing.prepare(11));
  assert(capturing.m_overlayRefreshRevision == 0);
  State unleased = expandedDV;
  unleased.base.lease = false;
  assert(!unleased.prepare(11));
  State notExpanded = expandedDV;
  notExpanded.expansion = false;
  assert(!notExpanded.prepare(11));
  assert(notExpanded.m_overlayRefreshRevision == 0);
  State fallback = expandedDV;
  fallback.m_fallback = true;
  assert(!fallback.prepare(11));
  State ordinary;
  ordinary.mode = ordinary.m_committedMode = DVBRIDGE_MODE_STANDARD;
  assert(!ordinary.prepare());
  for (auto nativeMode : {DVBRIDGE_MODE_MASTER_REFERENCE, DVBRIDGE_MODE_REFERENCE_COMPACT})
  {
    State master;
    master.mode = master.m_committedMode = nativeMode;
    master.m_committedPacked = true;
    master.m_nativeOverlayRevision = 1;
    assert(master.prepare() && master.m_geometryRevision == 11);
    // The native overlay refresh was admitted before the old GPU work retired.
    // Retrying it must retain that admission and not allocate another revision.
    assert(master.prepare(11) && master.m_geometryRevision == 11);
    assert(master.prepare(11) && master.m_geometryRevision == 11);
    assert(master.m_overlayRefreshRevision == 11);
    State masterUnchanged;
    masterUnchanged.mode = masterUnchanged.m_committedMode = nativeMode;
    masterUnchanged.m_committedPacked = true;
    assert(masterUnchanged.prepare() && masterUnchanged.m_geometryRevision == 10);
    assert(masterUnchanged.m_overlayRefreshRevision == 0);
    State masterExternal = masterUnchanged;
    masterExternal.m_committedPacked = false;
    masterExternal.m_nativeOverlayRevision = 1;
    assert(!masterExternal.prepare() && masterExternal.m_overlayRefreshRevision == 0);
    for (int guard = 0; guard < 8; ++guard)
    {
      State retry = master;
      uint64_t revision = 11;
      if (guard == 0) ++retry.base.binding.picture;
      if (guard == 1) revision = 12;
      if (guard == 2) retry.sameGeometry = false;
      if (guard == 3) retry.allowAsync = false;
      if (guard == 4) retry.allowPacked = false;
      if (guard == 5) retry.base.lease = false;
      if (guard == 6) retry.m_fallback = true;
      if (guard == 7) retry.asyncSetting = false;
      assert(!retry.prepare(revision));
    }
    // A later overlay update has a distinct identity, including its disappearance.
    master.m_committedRevision = master.m_geometryRevision;
    master.m_committedOverlayRevision = 1;
    master.m_overlayRefreshRevision = 0;
    master.m_nativeOverlayRevision = 2;
    assert(master.prepare(11) && master.m_geometryRevision == 12);
    assert(master.prepare(12) && master.m_geometryRevision == 12);
  }
  // STANDARD retains the separate generated/regraded path. Without a curve
  // it must not admit this native packed-overlay rekey.
  State standard;
  standard.mode = standard.m_committedMode = DVBRIDGE_MODE_STANDARD;
  standard.m_committedPacked = true;
  standard.m_nativeOverlayRevision = 1;
  assert(!standard.prepare());
  dvbridge_curve_config curve{};
  State graded;
  graded.mode = graded.m_committedMode = DVBRIDGE_MODE_STANDARD;
  graded.m_committedPacked = true;
  graded.m_nativeOverlayRevision = 1;
  graded.curve = &curve;
  assert(graded.prepare() && graded.m_overlayRefreshRevision == 11);
}
""".replace('REFRESH', refresh).replace('ADMISSION', admission)
        repo = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'check.cpp').write_text(program)
            built = subprocess.run(['c++', '-std=c++20', '-I' + str(Path(os.environ.get('CB1_TEST_ENGINE', str(repo / 'CB1'))) / 'src'),
                                    str(root / 'check.cpp'), '-o', str(root / 'check')],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            run = subprocess.run([str(root / 'check')], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_effective_route_keeps_fences_and_all_safety_guards(self):
        source = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        implementation = body(source, 'bool CWinSystemGbmGLESContext::CB1AsyncAvailable() const')
        program = r'''
#include <cassert>
#include <memory>
namespace DVBRIDGE {
enum class OutputRoute { Vanilla, NativeDV, HDR10, SDR };
enum class OutputReason { None, NoHDR10PlusTransport, NoDVTransport, NoGPUProcessing };
}
struct DRM {virtual ~DRM()=default;};
struct CDRMAtomic:DRM {bool available=true;bool CanAsyncDVBridge(){return available;}};
struct Bridge {bool fallback=false;bool Fallback(){return fallback;}};
struct State {bool captured=true;bool Captured()const{return captured;}};
struct Context {
 std::shared_ptr<DRM> m_DRM=std::make_shared<CDRMAtomic>();
 std::shared_ptr<Bridge> m_dvBridge=std::make_shared<Bridge>();
 bool m_eglFence=true,m_dvFallbackActive=false,m_dvActivating=false;
 bool m_dvRecoveryPending=false,m_dvRejectedSurface=false,m_dvRollbackFailed=false;
 bool m_dvOutputRetiring=false,m_dvShutdownFence=false,m_dvStopPending=false;
 bool pending=false,m_hdrConversion=false;State m_dvState;
 struct {DVBRIDGE::OutputRoute route=DVBRIDGE::OutputRoute::NativeDV;
 DVBRIDGE::OutputReason reason=DVBRIDGE::OutputReason::None;}m_dvSelection;
 bool HasPendingDVOutputSurface()const{return pending;}
 bool available()const BODY
};
int main(){
 using namespace DVBRIDGE;
 for(auto reason:{OutputReason::None,OutputReason::NoHDR10PlusTransport,OutputReason::NoDVTransport}){
  Context c;c.m_hdrConversion=true;c.m_dvState.captured=false;
  c.m_dvSelection={OutputRoute::HDR10,reason};assert(c.available());
 }
 for(int guard=0;guard<15;++guard){
  Context c;c.m_hdrConversion=true;c.m_dvSelection={OutputRoute::HDR10,OutputReason::NoHDR10PlusTransport};
  switch(guard){
   case 0:c.m_eglFence=false;break;
   case 1:c.m_DRM.reset();break;
   case 2:std::dynamic_pointer_cast<CDRMAtomic>(c.m_DRM)->available=false;break;
   case 3:c.m_dvBridge.reset();break;
   case 4:c.m_dvBridge->fallback=true;break;
   case 5:c.m_dvFallbackActive=true;break;
   case 6:c.m_dvActivating=true;break;
   case 7:c.m_dvRecoveryPending=true;break;
   case 8:c.m_dvRejectedSurface=true;break;
   case 9:c.m_dvRollbackFailed=true;break;
   case 10:c.m_dvOutputRetiring=true;break;
   case 11:c.m_dvShutdownFence=true;break;
   case 12:c.m_dvStopPending=true;break;
   case 13:c.pending=true;break;
   case 14:c.m_dvSelection.route=OutputRoute::Vanilla;break;
  }
  assert(!c.available());
 }
 Context c;c.m_dvState.captured=false;assert(!c.available());
 c.m_dvState.captured=true;assert(c.available());
 c.m_DRM=std::make_shared<DRM>();assert(!c.available());
}
'''.replace('BODY', implementation)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'check.cpp').write_text(program)
            built = subprocess.run(['c++', '-std=c++20', '-Wall', '-Wextra', '-Werror',
                '-fsanitize=address,undefined', str(root/'check.cpp'), '-o', str(root/'check')],
                capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            run = subprocess.run([str(root/'check')], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == '__main__':
    unittest.main()
