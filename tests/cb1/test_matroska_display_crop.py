"""Check the real Kodi demux geometry with FFmpeg's Matroska side data."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


@unittest.skipUnless(os.environ.get("FFMPEG_TEST_PREFIX"), "matching FFmpeg required")
class MatroskaDisplayCrop(unittest.TestCase):
    def test_authored_aspect_uses_the_cropped_image_dimensions(self):
        demuxers = TREE / "xbmc/cores/VideoPlayer/DVDDemuxers"
        src = (demuxers / "DVDDemuxFFmpeg.cpp").read_text()
        start = src.index("st->iWidth = pStream->codecpar->width;")
        stop = src.index("st->iOrientation", start)
        util = (demuxers / "DVDDemuxUtils.cpp").read_text()
        signature = "CRectInt CDVDDemuxUtils::GetMatroskaCrop("
        crop = (signature + "const AVCodecParameters& codec) " + body(util, signature)
                if signature in util else "")
        program = r'''
#include <cassert>
#include <cmath>
#include <cstring>
#include "utils/Geometry.h"
extern "C" {
#include <libavcodec/codec_par.h>
#include <libavcodec/packet.h>
#include <libavcodec/version.h>
#include <libavformat/avformat.h>
#include <libavutil/intreadwrite.h>
}
struct CDVDDemuxUtils {
 static CRectInt GetMatroskaCrop(const AVCodecParameters&);
};
CROP
struct CDemuxStreamVideo {
 int iWidth{}, iHeight{};
 double fAspect{};
 bool bForcedAspect{};
 CRectInt containerCrop;
};
struct CDVDDemuxFFmpeg {
 bool m_bMatroska = true;
 double SelectAspect(AVStream*, bool&);
 CDemuxStreamVideo Geometry(AVStream* pStream)
 {
   CDemuxStreamVideo video;
   CDemuxStreamVideo* st = &video;
   GEOMETRY
   return video;
 }
};
double CDVDDemuxFFmpeg::SelectAspect(AVStream* st, bool& forced) ASPECT
int main()
{
 CDVDDemuxFFmpeg demux;
 AVCodecParameters* codec = avcodec_parameters_alloc();
 assert(codec);
 AVStream stream{};
 stream.codecpar = codec;
 codec->width = 384;
 codec->height = 216;
 stream.sample_aspect_ratio = {27,32};
 auto geometry = demux.Geometry(&stream);
 assert(geometry.fAspect == 1.5 && geometry.containerCrop.IsEmpty());

 auto* side = av_packet_side_data_new(&codec->coded_side_data, &codec->nb_coded_side_data,
                                      AV_PKT_DATA_FRAME_CROPPING, 16, 0);
 assert(side);
 std::memset(side->data, 0, side->size);
 assert(CDVDDemuxUtils::GetMatroskaCrop(*codec).IsEmpty());
 AV_WL32(side->data + 8, 48);
 AV_WL32(side->data + 12, 48);
 stream.sample_aspect_ratio = {9,8};
 geometry = demux.Geometry(&stream);
 assert(geometry.fAspect == 1.5);
 assert(geometry.containerCrop == CRectInt(48,0,336,216));
 assert(geometry.iWidth == 384 && geometry.iHeight == 216);
 demux.m_bMatroska = false;
 geometry = demux.Geometry(&stream);
 assert(geometry.fAspect == 2 && geometry.containerCrop.IsEmpty());
 demux.m_bMatroska = true;

 // Refuse malformed rectangles without subtracting untrusted 32-bit margins.
 AV_WL32(side->data + 12, UINT32_MAX);
 geometry = demux.Geometry(&stream);
 assert(geometry.fAspect == 2 && geometry.containerCrop.IsEmpty());
 AV_WL32(side->data + 12, 48);
 side->size = 15;
 geometry = demux.Geometry(&stream);
 assert(geometry.fAspect == 2 && geometry.containerCrop.IsEmpty());
 avcodec_parameters_free(&codec);
}
'''.replace("CROP\n", crop + "\n").replace("GEOMETRY\n", src[start:stop] + "\n").replace(
            "ASPECT\n", body(src, "double CDVDDemuxFFmpeg::SelectAspect(") + "\n")
        prefix = Path(os.environ["FFMPEG_TEST_PREFIX"])
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            (path / "crop.cpp").write_text(program)
            comp = subprocess.run(
                ["c++", "-std=c++20", "-I" + str(TREE / "xbmc"), "-I" + str(prefix / "include"),
                 path / "crop.cpp", "-L" + str(prefix / "lib"), "-lavcodec", "-lavutil",
                 "-o", path / "crop"], capture_output=True, text=True)
            self.assertEqual(comp.returncode, 0, comp.stderr)
            check = subprocess.run(
                [path / "crop"], env=dict(os.environ, LD_LIBRARY_PATH=str(prefix / "lib")),
                capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, check.stderr)
