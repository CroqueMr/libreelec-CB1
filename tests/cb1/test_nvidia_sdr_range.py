"""Check the same SDR request at the NVKMS, ProcAmp and HDMI boundaries."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class NvidiaSdrRange(unittest.TestCase):
    def test_exact_rgb_is_encoded_once(self):
        for env, pascal in (("CB1_PASCAL_SOURCE", True), ("CB1_NVIDIA_SOURCE", False)):
            with self.subTest(stack=env):
                if not os.getenv(env):
                    self.skipTest("requires patched NVIDIA sources")
                root = Path(os.environ[env])
                src = root / "src/nvidia-modeset/src"
                header = "nvkms-cb1-vsif.h" if pascal else "nvkms-cb1-hdr.h"
                mode = (src / "nvkms-modeset.c").read_text()
                evo = (src / "nvkms-evo.c").read_text()
                hdmi = (src / "nvkms-hdmi.c").read_text()
                kapi = (src.parent / "kapi/src/nvkms-kapi.c").read_text()
                if pascal:
                    start = kapi.index("if (ycbcr", kapi.index("if (vsif->sdrFormat)"))
                else:
                    start = kapi.index("if (nvCb1SdrYcbcr(headModeSetConfig")
                request = kapi[start:kapi.index("}", start) + 1]
                start = mode.index("pHeadState->cb1PreencodedRgb =")
                select = mode[start:mode.index(";", start) + 1]
                start = evo.index("switch (pDpyColor->range)")
                proc = evo[start:evo.index("\n        }", start) + 10]
                start = hdmi.index("switch (pDpyColor->range)")
                avi = hdmi[start:hdmi.index("\n    }", start) + 6]
                program = r'''
#include <cassert>
#include "HEADER"
#define nvAssert assert
enum { NVT_COLOR_RANGE_FULL=10, NVT_COLOR_RANGE_LIMITED=11, TRUE=1,
       NV_KMS_DPY_ATTRIBUTE_COLOR_RANGE_FULL=1, NV_KMS_DPY_ATTRIBUTE_COLOR_RANGE_LIMITED=2,
       NVT_VIDEO_INFOFRAME_BYTE3_Q1Q0_FULL_RANGE=2, NVT_VIDEO_INFOFRAME_BYTE3_Q1Q0_LIMITED_RANGE=1,
       NVT_COLOR_FORMAT_RGB=1 };
struct Intent { NvU8 sdrFormat; };
struct Proposed { Intent cb1Hdr, hdmiVsifMetadata; };
struct Head { NvBool cb1PreencodedRgb; struct {int colorFormat,colorRange;} procAmp; };
struct Request { int colorRangeSpecified, colorRange; };
struct Color { int range; };
struct Avi { int rgb_quantization_range; };
int main() {
  Head state{}; auto pHeadState=&state;
  for (int id : {0, 7, 8, 2, 3, 5, 6, 8, 0}) {
    Intent intent{(NvU8)id}; auto vsif=&intent;
    Proposed proposal{intent,intent}; auto pProposedApiHead=&proposal;
    auto headModeSetConfig=&proposal;
    const bool ycbcr=nvCb1SdrYcbcr(id);
    const bool encoded=id==7 || id==8;
    assert(ycbcr==(id==2 || id==3));
    if (encoded) assert(nvCb1SdrBpc(id)==(id==7?8:10));
    Request req{}; auto request=&req; auto paramsHead=&req;
    REQUEST
    assert(req.colorRangeSpecified==(ycbcr || encoded));
    SELECT
    assert(state.cb1PreencodedRgb==encoded);
    for (int automatic : {1,2}) {
      Color c{req.colorRangeSpecified ? req.colorRange : automatic}; auto pDpyColor=&c;
      state.procAmp.colorFormat=ycbcr?2:NVT_COLOR_FORMAT_RGB;
      PROC
      Avi info{}; auto pCtrl=&info;
      AVI
      assert(info.rgb_quantization_range==(encoded || ycbcr || automatic==2 ? 1:2));
      assert(state.procAmp.colorRange==((ycbcr || (!encoded && automatic==2)) ? 11:10));
    }
  }
}
'''
                for token, value in (("HEADER", header), ("REQUEST", request), ("SELECT", select),
                                     ("PROC", proc), ("AVI", avi)):
                    program = program.replace(token, value)
                with tempfile.TemporaryDirectory() as work:
                    binary = Path(work) / "check"
                    subprocess.run(["c++", "-std=c++17", "-include", "initializer_list", "-I",
                                    str(root / "src/common/inc"), "-I", str(root / "src/common/sdk/nvidia/inc"),
                                    "-x", "c++", "-", "-o", binary],
                                   input=program, text=True, check=True)
                    subprocess.run([binary], check=True)
