"""Run Kodi's actual packed-output admission with literal geometry cases."""
import pathlib
import re
import subprocess
import tempfile
import unittest
from shipped_kodi import shipped_code

ROOT = pathlib.Path(__file__).resolve().parents[2]

class PackedAdmission(unittest.TestCase):
    def test_borders_require_unscaled_output_or_a_supported_row_fit(self):
        added = shipped_code('xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp')
        fit = re.search(r'geometry\.linear_zoom = preferences\.optimizedDV.*?allowPacked = false;', added, re.S).group(0)
        condition = re.search(r'if \(allowPacked && m_directUsable.*?\n\s*\{', added, re.S).group(0)
        program = '''#include <cassert>
enum { DVBRIDGE_MODE_STANDARD=0, DVBRIDGE_MODE_ENHANCED_DV=1 };
struct Geometry { int source_width,source_height,x,y,width,height; int target_width=3840,target_height=2160; bool linear_zoom=false; };
struct Fit { bool linear=false, eligible=false, composable=true, hasCurve=false, hlg=false; };
enum { VS_SCALINGMETHOD_LINEAR=1 };
bool admits(Geometry geometry,bool allowPacked=true,bool m_directUsable=true,bool m_scanout=true,int mode=0,bool optimized=true,bool m_overlayVisible=false,Fit options={}) {
    struct {int mode;} policy{mode};
    struct {bool optimizedDV;} preferences{optimized};
    struct {int first;} scalingMethod{options.linear ? VS_SCALINGMETHOD_LINEAR : 0};
    struct {bool hlg;} base{options.hlg};
    bool curve=options.hasCurve, allowFittedPacked=options.composable;
    auto m_renderer=nullptr, frame=nullptr;
    auto dvbridge_renderer_can_fit_hdr10_rows = [&](auto,auto,Geometry) { return options.eligible; };
''' + fit + '\n' + condition + '''return true;} return false;}
int main(){
    constexpr Geometry reduced{3840,2080,0,42,3840,2076};
    auto fitted = [=](Fit f) { return admits(reduced,true,true,true,0,true,false,f); };
    assert(fitted({.linear=true,.eligible=true}));
    assert(!fitted({.linear=true}));
    assert(!fitted({.eligible=true}));
    assert(!fitted({.linear=true,.eligible=true,.composable=false}));
    assert(!fitted({.linear=true,.eligible=true,.hasCurve=true}));
    assert(!fitted({.linear=true,.eligible=true,.hlg=true}));
    assert(!admits(reduced,true,true,true,0,false,false,{.linear=true,.eligible=true}));
    assert(!admits({1920,800,0,280,3840,1600},true,true,true,0,true,false,{.linear=true,.eligible=true}));
    assert(admits({3840,1600,0,280,3840,1600}));
    assert(admits({3840,1920,0,120,3840,1920}));
    assert(admits({1920,1080,0,0,3840,2160}));
    assert(!admits({1920,800,0,280,3840,1600}));
    assert(!admits({3840,1600,0,280,3840,1600},false));
    assert(!admits({3840,1600,0,280,3840,1600},true,false));
    assert(!admits({3840,1600,0,280,3840,1600},true,true,false));
    assert(admits({3840,1600,0,280,3840,1600},true,true,true,1));
    assert(admits({1920,800,0,280,3840,1600},true,true,true,1));
    assert(!admits({3840,1600,0,280,3840,1600},true,true,true,1,true,true));
    assert(!admits({3840,1600,0,280,3840,1600},true,true,true,2));
    assert(!admits({3840,1600,0,280,3840,1600},true,true,true,0,false));
}
'''
        with tempfile.TemporaryDirectory() as directory:
            source = pathlib.Path(directory) / 'admission.cpp'
            binary = pathlib.Path(directory) / 'admission'
            source.write_text(program)
            build = subprocess.run(['c++','-std=c++20',str(source),'-o',str(binary)],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            result = subprocess.run([str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
