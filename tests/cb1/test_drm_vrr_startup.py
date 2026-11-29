"""The first active GBM modeset must not inherit another DRM client's VRR."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class VrrStartupTests(unittest.TestCase):
    def test_optional_reset_preserves_the_original_frame_and_accepted_cache(self):
        source = (TREE / "xbmc/windowing/gbm/drm/DRMAtomic.cpp").read_text()
        signature = "bool CDRMAtomic::TryCommitInitialVrr(int flags)"
        self.assertTrue(signature in source, "Initial VRR takeover is missing")
        program = r"""
#include <cassert>
#include <cstdint>
#include <memory>
#include <optional>
#include <string_view>
constexpr int LOGINFO=0, LOGWARNING=1;
constexpr int DRM_MODE_ATOMIC_TEST_ONLY=1, DRM_MODE_ATOMIC_ALLOW_MODESET=2;
struct CLog {
  template<class... T> static void Log(T&&...) {}
};
struct drmModeAtomicReq {
  int properties=4;
  bool vrr=false;
};
static bool rejectAllocation=false, rejectAdd=false, rejectTest=false, rejectCommit=false;
static unsigned tests=0, commits=0;
static drmModeAtomicReq* drmModeAtomicDuplicate(drmModeAtomicReq* original) {
  return rejectAllocation ? nullptr : new drmModeAtomicReq(*original);
}
static void drmModeAtomicFree(drmModeAtomicReq* req) {delete req;}
static int drmModeAtomicAddProperty(drmModeAtomicReq* req, unsigned object,
                                    unsigned property, uint64_t value) {
  assert(object==21 && property==8 && value==0);
  if (rejectAdd) return -1;
  req->vrr=true; return req->properties++;
}
static int drmModeAtomicCommit(int fd, drmModeAtomicReq* req, int flags, void*) {
  assert(fd==3 && req->properties==5 && req->vrr);
  assert(flags & DRM_MODE_ATOMIC_ALLOW_MODESET);
  if (flags & DRM_MODE_ATOMIC_TEST_ONLY) {++tests; return rejectTest ? -1 : 0;}
  ++commits; return rejectCommit ? -1 : 0;
}
struct Crtc {
  std::optional<uint64_t> live=1;
  uint64_t cached=1;
  bool inventory=true;
  unsigned property=8;
  bool HasPropertyInventory() const {return inventory;}
  unsigned GetPropertyId(std::string_view name) const {assert(name=="VRR_ENABLED");return property;}
  unsigned GetId() const {return 21;}
  auto ReadPropertyValue(std::string_view name) const {assert(name=="VRR_ENABLED");return live;}
  bool CachePropertyValue(unsigned id, uint64_t value) {
    assert(id==8); cached=value; return true;
  }
};
struct Request {
  drmModeAtomicReq request;
  auto Get() {return &request;}
};
struct CDRMAtomic {
  int m_fd=3;
  Crtc* m_crtc;
  Request* m_req;
  bool TryCommitInitialVrr(int flags) BODY
};
int main() {
  Crtc crtc; Request req; CDRMAtomic drm{3,&crtc,&req};
  const int mode=DRM_MODE_ATOMIC_ALLOW_MODESET;
  auto intact=[&]{assert(req.request.properties==4 && !req.request.vrr);};
  // No property, unreadable property, incomplete inventory, zero, and invalid values.
  crtc.property=0; assert(!drm.TryCommitInitialVrr(mode)); crtc.property=8;
  crtc.inventory=false; assert(!drm.TryCommitInitialVrr(mode)); crtc.inventory=true;
  crtc.live.reset(); assert(!drm.TryCommitInitialVrr(mode));
  crtc.live=2; assert(!drm.TryCommitInitialVrr(mode));
  crtc.live=0; assert(!drm.TryCommitInitialVrr(mode) && crtc.cached==0);
  assert(tests==0 && commits==0); intact();
  // The live state can differ from the cache after another DRM master.
  crtc.live=1;
  for (bool* reject : {&rejectAllocation,&rejectAdd,&rejectTest,&rejectCommit}) {
    *reject=true;
    assert(!drm.TryCommitInitialVrr(mode) && crtc.cached==1);
    intact(); *reject=false;
  }
  assert(tests==2 && commits==1);
  crtc.cached=1;
  assert(drm.TryCommitInitialVrr(mode) && crtc.cached==0);
  assert(tests==3 && commits==2);
  intact();
}
""".replace("BODY", body(source, signature))
        with tempfile.TemporaryDirectory() as tmp:
            cpp = Path(tmp) / "startup.cpp"
            cpp.write_text(program)
            binary = Path(tmp) / "startup"
            subprocess.run(["c++", "-std=c++20", str(cpp), "-o", str(binary)], check=True)
            subprocess.run([str(binary)], check=True)

    def test_reset_is_limited_to_the_initial_gui_modeset(self):
        source = (TREE / "xbmc/windowing/gbm/drm/DRMAtomic.cpp").read_text()
        commit = body(source, "bool CDRMAtomic::DrmAtomicCommit(")
        self.assertIn("!m_committedMode.clock", commit)
        self.assertEqual(commit.count("TryCommitInitialVrr(flags)"), 1)
        self.assertRegex(commit, r"if \(!m_committedMode\.clock && m_active && rendered && !videoLayer && !strict &&\s+\(flags & DRM_MODE_ATOMIC_ALLOW_MODESET\) &&\s+TryCommitInitialVrr\(flags\)\)")
        self.assertLess(commit.index("TryCommitInitialVrr(flags)"), commit.index("TestAtomicFrame(flags, frameMetadata)"))
        self.assertIn("FinishRequest(true);", commit[commit.index("TryCommitInitialVrr(flags)"):commit.index("TestAtomicFrame(flags, frameMetadata)")])


if __name__ == "__main__":
    unittest.main()
