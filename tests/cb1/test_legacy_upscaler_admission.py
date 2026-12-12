# SPDX-License-Identifier: MIT
"""Exercise the actual Quick Switch admission against legacy colour tags."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from test_native_video_source import TREE, body

@unittest.skipUnless(os.environ.get("FFMPEG_TEST_PREFIX"), "matched FFmpeg headers required")
class LegacyUpscalerAdmission(unittest.TestCase):
    def test_native_sd_sources_admitted(self):
        renderer = TREE / 'xbmc/cores/VideoPlayer/VideoRenderers'
        menu = body((TREE / 'xbmc/dialogs/DVPlaybackModes.cpp').read_text(), 'int UpscalerUnavailable(')
        policy = body((renderer / 'ExternalUpscaler.cpp').read_text(),
                      'bool ExternalSkipsMinorUpscaling(')
        cnn = body((renderer / 'UpscalerSettings.h').read_text(), 'constexpr bool CnnEnlargement(')
        methods = body((TREE / 'xbmc/cores/VideoSettings.h').read_text(), 'enum ESCALINGMETHOD')
        program = r"""
#include <cassert>
#include <optional>
#include "ExternalUpscaler.h"
extern "C" {
#include <libavutil/pixfmt.h>
}
#include "NativeSpatialSource.h"
namespace KODI::VIDEO::UPSCALER {
constexpr int KODI_DEFAULT=-1;
constexpr bool Enlarges(float w,float h,float tw,float th) { return tw>w || th>h; }
constexpr bool UsesShaderHooks(int) { return true; }
constexpr bool CnnEnlargement(float width, float height, float targetWidth, float targetHeight) @CNN@
bool ExternalSupportsSignal(int,int signal) { return signal>=0; }
struct Slot { std::string label; };
std::array<Slot,2>& Manifest() {
  static std::array<Slot,2> slots{{{"CB1 NScale"}, {"CB1 NScale Fast"}}};
  return slots;
}
bool ExternalSkipsMinorUpscaling(int method) POLICY
}
struct Rect { float w,h; float Width() const { return w; } float Height() const { return h; } };
struct VideoStreamInfo { bool valid=true; int width=704,height=480; Rect SrcRect{704,480}, DestRect{1920,1080}; };
enum class VideoOutputType {SDR,HDR10,HDR10Plus,HLG};
struct VideoProcessingInfo { struct { unsigned flags=0; } output; struct { int transfer=AVCOL_TRC_BT709, primaries=AVCOL_PRI_BT709; bool fullRange=false; } tags; std::optional<VideoOutputType> outputType=VideoOutputType::SDR; int sourceBits=8; };
enum ESCALINGMETHOD METHODS;
struct CApplicationPlayer { bool Supports(ESCALINGMETHOD) const { return true; } };
int UpscalerUnavailable(int method,const VideoStreamInfo& stream,const VideoProcessingInfo& video,const CApplicationPlayer& player) BODY
int main() {
  VideoStreamInfo stream; VideoProcessingInfo video; CApplicationPlayer player;
  for(int m:{23,24,21,22,static_cast<int>(VS_SCALINGMETHOD_ARTCNN)}) {
    video.tags={AVCOL_TRC_SMPTE170M,AVCOL_PRI_SMPTE170M,false}; assert(!UpscalerUnavailable(m,stream,video,player));
    video.tags={AVCOL_TRC_GAMMA28,AVCOL_PRI_BT470BG,false}; assert(!UpscalerUnavailable(m,stream,video,player));
    video.tags={AVCOL_TRC_IEC61966_2_1,AVCOL_PRI_BT709,true}; assert(!UpscalerUnavailable(m,stream,video,player));
    video.tags={AVCOL_TRC_BT709,AVCOL_PRI_BT709,false}; assert(!UpscalerUnavailable(m,stream,video,player));
    video.tags={AVCOL_TRC_LOG,AVCOL_PRI_BT709,false}; assert(UpscalerUnavailable(m,stream,video,player));
  }
  video.tags={AVCOL_TRC_ARIB_STD_B67,AVCOL_PRI_BT2020,false}; video.outputType=VideoOutputType::HLG;
  assert(!UpscalerUnavailable(24,stream,video,player));
  video.tags.transfer=AVCOL_TRC_SMPTE2084; video.outputType=VideoOutputType::HDR10;
  assert(UpscalerUnavailable(24,stream,video,player)); video.sourceBits=10; assert(!UpscalerUnavailable(24,stream,video,player));
  stream.DestRect=stream.SrcRect; assert(UpscalerUnavailable(24,stream,video,player));
  stream.SrcRect={3832,1600}; stream.DestRect={3840,1603};
  assert(UpscalerUnavailable(23,stream,video,player)==41530);
  assert(UpscalerUnavailable(24,stream,video,player)==41530);
  KODI::VIDEO::UPSCALER::Manifest()[1].label="Another external preset";
  assert(!UpscalerUnavailable(24,stream,video,player));
  assert(UpscalerUnavailable(VS_SCALINGMETHOD_ARTCNN,stream,video,player)==41524);
  video.output.flags=1; assert(!UpscalerUnavailable(-1,stream,video,player));
  assert(UpscalerUnavailable(VS_SCALINGMETHOD_ARTCNN,stream,video,player)==41524);
  assert(UpscalerUnavailable(23,stream,video,player)==41530);
}
""".replace('BODY',menu).replace('POLICY',policy).replace('@CNN@',cnn).replace('METHODS',methods)
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'test.cpp'; source.write_text(program)
            binary=Path(tmp)/'test'
            args=['c++','-std=c++20','-I'+str(renderer),str(source),'-o',str(binary)]
            args += ['-I'+str(Path(os.environ['FFMPEG_TEST_PREFIX'])/'include')]
            subprocess.run(args, check=True)
            subprocess.run([binary], check=True)
