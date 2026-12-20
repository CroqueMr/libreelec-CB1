"""Execute EGL format choice without a GPU; rejected deep formats stay rejected."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from shipped_kodi import shipped_code


class NvidiaHDRSurface(unittest.TestCase):
    def test_float_requires_nvidia_capability_and_never_admits_eight_bit(self):
        path='xbmc/windowing/gbm/WinSystemGbmEGLContext.cpp'
        tree = os.environ.get('CB1_DRM_STATE_SOURCE') or os.environ.get('KODI_NATIVE_SOURCE_TREE')
        if not tree:
            self.skipTest('Requires the fully patched Kodi source tree')
        source = (Path(tree) / path).read_text()
        method=re.search(r'bool CWinSystemGbmEGLContext::ChooseEGLConfig.*?^}',source,re.S|re.M).group()
        probe=re.search(r'bool CWinSystemGbmEGLContext::GuiHDRFloatUsable.*?^}',source,re.S|re.M).group()
        program=r'''
#include <algorithm>
#include <cassert>
#include <functional>
#include <vector>
#include <iterator>
using EGLint=int;
constexpr unsigned DRM_FORMAT_ABGR16161616F=4, DRM_FORMAT_ABGR16161616=5;
struct outputformat {unsigned drm; int bpp,alpha; bool active;};
struct DRM {
  std::vector<outputformat> formats={{1,8,8,true},{2,10,2,true},{4,16,16,true}};
  auto GetOutputFormats() {return formats;}
  bool fp16=true;
  const DRM* GetGuiPlane() const {return this;}
  bool SupportsFormat(unsigned id) const {return fp16 && id==DRM_FORMAT_ABGR16161616F;}
};
struct EGL {
  unsigned accepted=4, selected=0;
  bool preserveOnError=false;
  bool ChooseConfig(int,unsigned format,bool,int,bool=false,bool=false,bool preserveSurface=false) {
    preserveOnError=preserveSurface;
    if(format!=accepted) return false;
    selected=format; return true;
  }
};
struct CWinSystemGbmEGLContext {
  DRM drm; DRM* m_DRM=&drm; EGL m_eglContext; bool nvidia=false;
  bool m_floatOutputBlocked=false;
  bool FloatOutputUsable() const {return nvidia && !m_floatOutputBlocked;}
  bool m_guiFloatVisual=false;
  bool GuiHDRFloatUsable() const;
  bool UsesNvidiaGbm() const {return nvidia;}
  bool m_dvOutputSurface{};
  bool HasLldvRgb16Scanout() const {return false;}
  bool ChooseEGLConfig(EGLint,int);
};
METHOD
int main() {
  CWinSystemGbmEGLContext window;
  assert(!window.ChooseEGLConfig(1,10));
  window.nvidia=true;
  assert(!window.GuiHDRFloatUsable());
  window.m_guiFloatVisual=true;
  assert(window.GuiHDRFloatUsable());
  window.drm.fp16=false;
  assert(!window.GuiHDRFloatUsable());
  window.drm.fp16=true;
  window.m_floatOutputBlocked=true;
  assert(!window.GuiHDRFloatUsable());
  window.m_floatOutputBlocked=false;
  assert(window.ChooseEGLConfig(1,10));
  assert(window.m_eglContext.selected==4);
  window.m_eglContext.accepted=1;
  assert(!window.ChooseEGLConfig(1,10));
  assert(window.ChooseEGLConfig(1,8));
  assert(window.m_eglContext.selected==1 && window.m_eglContext.preserveOnError);
  window.m_eglContext.accepted=2;
  assert(window.ChooseEGLConfig(1,10));
  assert(window.m_eglContext.selected==2 && window.m_eglContext.preserveOnError);
  window.nvidia=false;
  assert(!window.GuiHDRFloatUsable());
  assert(window.ChooseEGLConfig(1,10));
  assert(window.m_eglContext.selected==2 && !window.m_eglContext.preserveOnError);
}
'''.replace('METHOD',method+'\n'+probe)
        with tempfile.TemporaryDirectory() as directory:
            code=Path(directory)/'check.cpp'; code.write_text(program)
            binary=Path(directory)/'check'
            result=subprocess.run(['c++','-std=c++20','-Wall','-Wextra','-Werror',str(code),'-o',str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

            result=subprocess.run([str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_pascal_native_pq_scanout_accepts_only_compatible_dolby_bases(self):
        tree = os.environ.get('CB1_DRM_STATE_SOURCE') or os.environ.get('KODI_NATIVE_SOURCE_TREE')
        if not tree:
            self.skipTest('Requires the fully patched Kodi source tree')
        path = 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp'
        source = (Path(tree) / path).read_text()
        compatible = re.search(r'bool HasDolbyVisionHDR10Base.*?^}', source, re.S | re.M)
        self.assertIsNotNone(compatible)
        native = re.search(r'const bool native = m_dvSelection[\s\S]*?;', source)
        self.assertIsNotNone(native)
        program = r'''
#include <cassert>
#include <initializer_list>
namespace DVBRIDGE { enum class OutputRoute { Vanilla, NativeDV, HDR10 }; }
using DVBRIDGE::OutputRoute;
enum class StreamHdrType { HDR_TYPE_NONE, HDR_TYPE_HDR10, HDR_TYPE_HDR10PLUS, HDR_TYPE_DOLBYVISION };
using enum StreamHdrType;
enum { AVCOL_TRC_SMPTE2084, SDR, HLG };
struct VideoPicture {
  StreamHdrType hdrType;
  int color_transfer;
  struct { unsigned profile, compatibility; bool bl; } doviSourceInfo;
};
COMPATIBLE
bool Admits(OutputRoute route, const VideoPicture* picture)
{
  const struct { OutputRoute route; } m_dvSelection{route};
NATIVE
  return native;
}
int main()
{
  const VideoPicture p7{HDR_TYPE_DOLBYVISION, AVCOL_TRC_SMPTE2084, {7, 6, true}};
  const VideoPicture p81{HDR_TYPE_DOLBYVISION, AVCOL_TRC_SMPTE2084, {8, 1, true}};
  assert(Admits(OutputRoute::Vanilla, &p7));
  assert(Admits(OutputRoute::Vanilla, &p81));
  assert(!Admits(OutputRoute::NativeDV, &p7));
  assert(!Admits(OutputRoute::HDR10, &p7)); // Conversion uses its separate route.
  assert(!Admits(OutputRoute::Vanilla, nullptr));
  for (const auto& rejected : {
      VideoPicture{HDR_TYPE_DOLBYVISION, AVCOL_TRC_SMPTE2084, {5, 0, true}},
      VideoPicture{HDR_TYPE_DOLBYVISION, AVCOL_TRC_SMPTE2084, {7, 6, false}},
      VideoPicture{HDR_TYPE_DOLBYVISION, AVCOL_TRC_SMPTE2084, {8, 4, true}},
      VideoPicture{HDR_TYPE_DOLBYVISION, HLG, {8, 1, true}},
      VideoPicture{HDR_TYPE_NONE, SDR, {0, 0, false}}})
    assert(!Admits(OutputRoute::Vanilla, &rejected));
  const VideoPicture hdr10{HDR_TYPE_HDR10, AVCOL_TRC_SMPTE2084, {}};
  const VideoPicture hdr10plus{HDR_TYPE_HDR10PLUS, AVCOL_TRC_SMPTE2084, {}};
  assert(Admits(OutputRoute::Vanilla, &hdr10));
  assert(Admits(OutputRoute::Vanilla, &hdr10plus));
}
'''.replace('COMPATIBLE', compatible.group()).replace('NATIVE', native.group())
        with tempfile.TemporaryDirectory() as directory:
            code = Path(directory) / 'check.cpp'
            code.write_text(program)
            binary = Path(directory) / 'check'
            subprocess.run(['c++', '-std=c++20', '-Wall', '-Wextra', '-Werror',
                            str(code), '-o', str(binary)], check=True)
            subprocess.run([str(binary)], check=True)

    def test_refused_float_output_restores_ordinary_surface_and_signal(self):
        path='xbmc/windowing/gbm/WinSystemGbmEGLContext.cpp'
        override=os.environ.get('CB1_DRM_STATE_SOURCE')
        source=(Path(override)/path).read_text() if override else shipped_code(path)
        found=re.search(r'void CWinSystemGbmEGLContext::CheckFloatOutput.*?^}',source,re.S|re.M)
        self.assertIsNotNone(found, 'float rejection recovery is missing')
        program=r'''
#include <cassert>
#include <memory>
#define HAVE_DVBRIDGE
struct VideoPicture {};
struct CWinSystemGbmEGLContext {
  bool m_nativeLinkPending=false;
  bool m_floatOutputBlocked=false, floating=true, restore=true;
  unsigned rebuilds=0,requeues=0;
  std::unique_ptr<VideoPicture> m_floatOutputPicture=std::make_unique<VideoPicture>();
  bool HasFloatOutput() const {return floating;}
  bool SetVideoOutput(VideoPicture*) {++rebuilds; if(restore) floating=false; return restore;}
  bool RequeueOutputProperties() {++requeues;return true;}
  void CheckFloatOutput(bool);
};
METHOD
int main() {
  CWinSystemGbmEGLContext window;
  window.CheckFloatOutput(true); assert(!window.m_floatOutputBlocked && !window.rebuilds);
  window.m_nativeLinkPending=true;
  window.CheckFloatOutput(false); assert(!window.m_floatOutputBlocked && !window.rebuilds);
  window.m_nativeLinkPending=false;
  window.CheckFloatOutput(false);
  assert(window.m_floatOutputBlocked && window.rebuilds==1 && window.requeues==1);
  window.CheckFloatOutput(false); assert(window.rebuilds==1);
  window.floating=true;window.restore=false;window.CheckFloatOutput(false);
  assert(window.rebuilds==2 && window.requeues==1);
}
'''.replace('METHOD',found.group())
        with tempfile.TemporaryDirectory() as directory:
            code=Path(directory)/'check.cpp';code.write_text(program)
            binary=Path(directory)/'check'
            result=subprocess.run(['c++','-std=c++20',str(code),'-o',str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run([str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
