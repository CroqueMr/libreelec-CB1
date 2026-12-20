"""A rejected native modeset must be retried, not mistaken for configured output."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


class AtomicModesetRetry(unittest.TestCase):
    def test_pending_modeset_survives_rejection(self):
        tree = os.environ.get('KODI_NATIVE_SOURCE_TREE')
        if not tree:
            self.skipTest('requires the fully prepared native Kodi tree')
        source = (Path(tree) / 'xbmc/windowing/gbm/drm/DRMAtomic.cpp').read_text()
        body = re.search(r'void CDRMAtomic::FlipPage\(.*?^}', source, re.S | re.M)
        self.assertIsNotNone(body)
        program = r'''
#include <cassert>
#include <cstdint>
#include <optional>
#include <vector>
constexpr int LOGERROR=1,LOGDEBUG=2;
constexpr unsigned DRM_MODE_ATOMIC_NONBLOCK=1,DRM_MODE_ATOMIC_ALLOW_MODESET=2;
struct CLog {template<class... T> static void LogF(T...) {}};
struct gbm_bo {bool usable=true;};
struct drm_fb {int fb_id=12;};
struct CDRMUtils {static drm_fb* DrmFbGetFromBo(gbm_bo* bo) {
 static drm_fb fb;return bo && bo->usable ? &fb : nullptr;}};
struct CDRMAtomic {
 bool m_need_modeset=true,m_lastPageAccepted=false,configured=false,m_commitFellBack=false;
 bool m_lastPageBusy=false;
 bool m_colorRangeTransition=false;
 void FinishRequest(bool accepted){assert(!accepted);m_colorRangeTransition=false;}
 bool permanent=false,rejectNext=true,fallbackNext=false;
 std::optional<int> m_hdr10plusPacket;
 std::vector<unsigned> attempts;
 void ResetCB1PresentationTime() {}
 bool DrmAtomicCommit(int,unsigned flags,bool,bool) {
  attempts.push_back(flags);
  if(permanent || rejectNext) {rejectNext=false;return false;}
  if(fallbackNext) {fallbackNext=false;return true;}
  if(!configured && !(flags & DRM_MODE_ATOMIC_ALLOW_MODESET)) return false;
  configured=true;return true;
 }
 void FlipPage(gbm_bo*,bool,bool,bool);
 bool IsSelectedModeCommitted() const {return configured;}
};
BODY
int main() {
 gbm_bo buffer;
 CDRMAtomic retry;
 retry.FlipPage(&buffer,true,false,true);
 assert(retry.m_need_modeset && !retry.m_lastPageAccepted);
 retry.FlipPage(&buffer,true,false,true);
 assert(retry.m_lastPageAccepted && !retry.m_need_modeset);
 assert(retry.attempts.size()==2 &&
  (retry.attempts[1] & DRM_MODE_ATOMIC_ALLOW_MODESET) &&
  !(retry.attempts[1] & DRM_MODE_ATOMIC_NONBLOCK));
 retry.FlipPage(&buffer,true,false,true);
 assert(retry.m_lastPageAccepted &&
  (retry.attempts.back() & DRM_MODE_ATOMIC_NONBLOCK) &&
  !(retry.attempts.back() & DRM_MODE_ATOMIC_ALLOW_MODESET));
 CDRMAtomic permanent;
 permanent.permanent=true;
 permanent.FlipPage(&buffer,true,false,true);
 permanent.FlipPage(&buffer,true,false,true);
 assert(permanent.m_need_modeset && !permanent.m_lastPageAccepted);
 CDRMAtomic fallback;
 fallback.rejectNext=false;fallback.fallbackNext=true;
 fallback.FlipPage(&buffer,true,false,true);
 assert(fallback.m_lastPageAccepted && fallback.m_need_modeset && !fallback.configured);
 fallback.FlipPage(&buffer,true,false,true);
 assert(fallback.configured && !fallback.m_need_modeset &&
  (fallback.attempts.back() & DRM_MODE_ATOMIC_ALLOW_MODESET));
 CDRMAtomic missing;
 missing.m_colorRangeTransition=true;
 buffer.usable=false;
 missing.FlipPage(&buffer,true,false,true);
 assert(missing.m_need_modeset && missing.attempts.empty() && !missing.m_colorRangeTransition);
}
'''.replace('BODY', body.group())
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / 'check'
            built = subprocess.run(['c++', '-std=c++20', '-x', 'c++', '-', '-o', str(binary)],
                                   input=program, capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            run = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_running_dp_hdr10_recovers_only_after_repeated_atomic_rejection(self):
        tree = os.environ.get('KODI_NATIVE_SOURCE_TREE')
        if not tree:
            self.skipTest('requires the fully prepared native Kodi tree')
        gbm = Path(tree) / 'xbmc/windowing/gbm'
        source = (gbm / 'drm/DRMAtomic.cpp').read_text()
        body = re.search(r'void CDRMAtomic::RecordDPHDR10Rejection\(.*?^}', source, re.S | re.M)
        self.assertIsNotNone(body)
        for api in ('GL', 'GLES'):
            window = (gbm / f'WinSystemGbm{api}Context.cpp').read_text()
            self.assertRegex(window, r'if \(valid && !presented && !nvidiaRestore && !m_sdrConversion &&\s*'
                             r'drm->StableDPHDR10Rejected\(\)\)\s*m_dvActivating = true;')
            self.assertRegex(window, r'if \(drm && drm->StableDPHDR10Rejected\(\)\)\s*'
                             r'm_failedHDR10SetupRestore = true;\s*if \(!EndDVBridge\(\)\)')
        code = r"""
#include <cassert>
#include <cerrno>
#include <optional>
#include <string_view>

struct Connector {
  std::string_view type{"DP"};
  unsigned guard{1};
  std::string_view GetType() const { return type; }
  std::optional<unsigned> GetPropertyValue(std::string_view name) const {
    assert(name == "DVBRIDGE_HDR10_DEEP_COLOR"); return guard;
  }
};
struct Request { bool sdrRestore{}; };
struct CDRMAtomic {
  Connector* m_connector;
  Request* m_req;
  bool m_dvActivating{}, m_dvRestoring{};
  unsigned m_dpHDR10Failures{};
  int lastError{};
  bool StableDPHDR10Rejected() const { return m_dpHDR10Failures >= 2; }
  void FailDVActivation(int error) { lastError=error; }
  void RecordDPHDR10Rejection(int error);
};
@@BODY@@
int main() {
  Connector sink;
  Request request;
  CDRMAtomic drm{&sink, &request};
  drm.RecordDPHDR10Rejection(EINVAL);
  assert(!drm.StableDPHDR10Rejected() && !drm.lastError);
  drm.RecordDPHDR10Rejection(EBUSY);
  drm.RecordDPHDR10Rejection(EINVAL);
  assert(!drm.StableDPHDR10Rejected());
  drm.RecordDPHDR10Rejection(EOPNOTSUPP);
  assert(drm.StableDPHDR10Rejected() && drm.lastError == EOPNOTSUPP);
  drm.RecordDPHDR10Rejection(0);
  assert(!drm.StableDPHDR10Rejected());
  for (int scenario=0; scenario<5; ++scenario) {
    sink.type = scenario==0 ? "HDMI-A" : "DP";
    sink.guard = scenario==1 ? 0 : 1;
    drm.m_dvActivating = scenario==2;
    drm.m_dvRestoring = scenario==3;
    request.sdrRestore = scenario==4;
    drm.RecordDPHDR10Rejection(EINVAL);
    drm.RecordDPHDR10Rejection(EINVAL);
    assert(!drm.StableDPHDR10Rejected());
  }
}
""".replace('@@BODY@@', body.group())
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / 'check'
            built = subprocess.run(['c++', '-std=c++20', '-x', 'c++', '-', '-o', str(binary)],
                                   input=code, capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)
