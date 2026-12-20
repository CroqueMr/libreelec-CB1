"""Exercise native HDR admission against the production GBM code."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import body

TREE = Path(os.environ["KODI_NATIVE_SOURCE_TREE"]) if "KODI_NATIVE_SOURCE_TREE" in os.environ else None


@unittest.skipUnless(TREE, "requires the prepared Kodi source")
class NativeHDRAdmission(unittest.TestCase):
    def test_retry_uses_the_rendered_page_on_both_backends(self):
        gbm = TREE / 'xbmc/windowing/gbm'
        manager = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/RenderManager.cpp").read_text()
        self.assertIn("StageVideoSource(m_pRenderer->HasRenderedFrame(),", manager)
        for backend in ("WinSystemGbmGLContext", "WinSystemGbmGLESContext"):
            with self.subTest(backend=backend):
                header = (gbm / f"{backend}.h").read_text()
                source = (gbm / f"{backend}.cpp").read_text()
                self.assertIn("m_videoFrameRendered = rendered;", body(header, "void StageVideoSource("))
                self.assertIn("m_videoFrameRendered = false;", body(source, f"bool C{backend}::BeginRender("))
                present = body(source, f"void C{backend}::PresentFrame(")
                self.assertIn("const bool committed = accepted && !drm->LastCommitFellBack();", present)
                self.assertIn("OrdinaryOutputAccepted(committed);", present)

    def test_only_auto_retries_once_and_only_before_a_confirmed_frame(self):
        gbm = TREE / 'xbmc/windowing/gbm'
        egl = (gbm / 'WinSystemGbmEGLContext.cpp').read_text()
        complete = body(egl, 'void CWinSystemGbmEGLContext::CompleteNativeHDR10(')
        program = r'''
#include <cassert>
#include <memory>
enum class NativeLink { Off, Auto, Y444, Y422_10, Y422, Packed422_10, Y444_12 };
constexpr int LOGERROR=0, LOGINFO=1, LOGWARNING=2, TMSG_MEDIA_STOP=1;
struct CLog { template<class... T> static void Log(T...) {} };
struct CGUIDialogKaiToast { enum {Warning}; static void QueueNotification(int,int,int) {} };
struct GUI {
  int dirty{},stops{};
  GUI& GetWindowManager(){return *this;}
  void MarkDirty(){++dirty;}
  void PostMsg(int msg){assert(msg==TMSG_MEDIA_STOP);++stops;}
  const GUI& GetLocalizeStrings(){return *this;}
  int Get(int x) const {return x;}
} gui;
namespace CServiceBroker {
GUI* GetGUI(){return &gui;}
GUI* GetAppMessenger(){return &gui;}
GUI& GetResourcesComponent(){return gui;}
}
struct Admission {
  NativeLink m_nativeLink=NativeLink::Auto;
  bool m_nativeLinkPending=true, m_nativeLinkRefused=false;
  bool m_waitForNativeHDR10Frame=false, m_packedHDR10TenBit=false;
  bool NativePacked422()const{return false;}
  void complete(bool accepted,bool retryable) METHOD
};
int main(){
  Admission a;
  a.complete(false,true);
  assert(gui.stops==0 && gui.dirty==1 && a.m_nativeLinkPending && a.m_waitForNativeHDR10Frame);
  a.complete(true,false);
  assert(!a.m_nativeLinkPending && !a.m_waitForNativeHDR10Frame && !gui.stops);
  a.complete(false,true);
  assert(!gui.stops && gui.dirty==1);
  Admission b;
  b.complete(false,true);
  b.complete(false,true);
  b.complete(false,true);
  assert(gui.stops==1 && gui.dirty==2);
  Admission c;
  c.complete(false,false);
  assert(gui.stops==2 && gui.dirty==2);
  Admission d;
  d.m_nativeLink=NativeLink::Y444;
  d.complete(false,true);
  assert(gui.stops==3 && gui.dirty==2);
  Admission e;
  e.m_nativeLink=NativeLink::Off;
  e.complete(false,true);
  assert(gui.stops==3 && gui.dirty==2);
  Admission xv;
  xv.m_nativeLink=NativeLink::Y444_12;
  xv.complete(false,true);
  assert(xv.m_nativeLinkRefused && gui.stops==4 && gui.dirty==2);
}'''.replace('METHOD', complete)
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / 'admission'
            subprocess.run(['c++', '-std=c++20', '-x', 'c++', '-', '-o', str(binary)],
                           input=program, text=True, check=True)
            subprocess.run([binary], check=True)
