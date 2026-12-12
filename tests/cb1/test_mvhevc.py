# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the software MV-HEVC packer with FFmpeg frames."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class MVHEVCTests(unittest.TestCase):
    def test_only_complete_two_view_streams_reach_the_decoder(self):
        kodi = os.environ.get("KODI_NATIVE_SOURCE_TREE")
        if not kodi:
            self.skipTest("Requires matched Kodi source")
        root = Path(kodi) / "xbmc/cores/VideoPlayer/DVDDemuxers"
        with tempfile.TemporaryDirectory() as work:
            binary = Path(work) / "demux"
            built = subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 "-I" + str(root), str(Path(__file__).with_name("mvhevc_demux.cpp")),
                 "-o", str(binary)], text=True, capture_output=True,
            )
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(binary)], text=True, capture_output=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)

    def test_packed_views_keep_base_properties_and_never_cross_timestamps(self):
        kodi = os.environ.get("KODI_NATIVE_SOURCE_TREE")
        ffmpeg = os.environ.get("FFMPEG_TEST_PREFIX")
        if not kodi or not ffmpeg:
            self.skipTest("Requires matched Kodi and FFmpeg sources")
        root = Path(kodi) / "xbmc/cores/VideoPlayer/DVDCodecs/Video"
        prefix = Path(ffmpeg)
        program = r'''
#include "MVHEVCFramePacker.h"

#include <cassert>
#include <cstring>

extern "C"
{
#include <libavutil/dict.h>
#include <libavutil/stereo3d.h>
}

static void Fill(AVFrame* frame, int view, int64_t pts, uint8_t sample, AVStereo3DView eye)
{
  av_frame_unref(frame);
  frame->width = 4;
  frame->height = 4;
  frame->format = AV_PIX_FMT_YUV420P10LE;
  frame->pts = pts;
  frame->sample_aspect_ratio = {1, 1};
  assert(av_frame_get_buffer(frame, 0) == 0);
  std::memset(frame->data[0], sample, 8);
  std::memset(frame->data[1], sample + 1, 4);
  std::memset(frame->data[2], sample + 2, 4);
  auto* id = av_frame_new_side_data(frame, AV_FRAME_DATA_VIEW_ID, sizeof(view));
  assert(id);
  std::memcpy(id->data, &view, sizeof(view));
  auto* stereo = av_stereo3d_create_side_data(frame);
  assert(stereo);
  stereo->type = AV_STEREO3D_FRAMESEQUENCE;
  stereo->view = eye;
}

static void Check(const AVFrame* packed, int64_t pts, uint8_t left, uint8_t right)
{
  assert(packed->width == 8 && packed->height == 4 && packed->pts == pts);
  assert(packed->sample_aspect_ratio.num == 1 && packed->sample_aspect_ratio.den == 2);
  assert(!av_frame_get_side_data(packed, AV_FRAME_DATA_VIEW_ID));
  assert(!av_frame_get_side_data(packed, AV_FRAME_DATA_STEREO3D));
  assert(std::strcmp(av_dict_get(packed->metadata, "stereo_mode", nullptr, 0)->value,
                     "left_right") == 0);
  for (int plane = 0; plane < 3; ++plane)
  {
    const int bytes = plane ? 4 : 8;
    for (int x = 0; x < bytes; ++x)
    {
      assert(packed->data[plane][x] == left + plane);
      assert(packed->data[plane][x + bytes] == right + plane);
    }
  }
}

int main()
{
  CMVHEVCFramePacker packer;
  auto* decoded = av_frame_alloc();
  auto* output = av_frame_alloc();
  assert(decoded && output);

  // The decoder's base is the right eye even when the container says left.
  Fill(decoded, 7, 100, 0x11, AV_STEREO3D_VIEW_LEFT);
  assert(packer.Push(decoded, output, 9, false) == 0); // seek starts with orphaned other view
  Fill(decoded, 9, 100, 0x22, AV_STEREO3D_VIEW_RIGHT);
  auto* rpu = av_frame_new_side_data(decoded, AV_FRAME_DATA_DOVI_RPU_BUFFER, 1);
  assert(rpu);
  rpu->data[0] = 0x42;
  assert(packer.Push(decoded, output, 9, false) == 0);
  Fill(decoded, 7, 100, 0x11, AV_STEREO3D_VIEW_LEFT);
  assert(packer.Push(decoded, output, 9, false) == 1);
  Check(output, 100, 0x11, 0x22);
  const auto* packedRpu = av_frame_get_side_data(output, AV_FRAME_DATA_DOVI_RPU_BUFFER);
  assert(packedRpu && packedRpu->size == 1 && packedRpu->data[0] == 0x42);

  Fill(decoded, 9, 101, 0x44, AV_STEREO3D_VIEW_UNSPEC);
  assert(packer.Push(decoded, output, 9, false) == 0);
  Fill(decoded, 7, 102, 0x66, AV_STEREO3D_VIEW_UNSPEC);
  assert(packer.Push(decoded, output, 9, false) == 0); // no pairing across timestamps
  Fill(decoded, 9, 102, 0x77, AV_STEREO3D_VIEW_UNSPEC);
  assert(packer.Push(decoded, output, 9, false) == 1);
  Check(output, 101, 0x44, 0x44);
  assert(packer.Drain(output, false) == 1);
  Check(output, 102, 0x77, 0x77);
  assert(packer.Drain(output, false) == 0);

  // The renderer may retain a packed frame across another pack and a seek.
  auto* held = av_frame_clone(output);
  assert(held);
  Fill(decoded, 9, 103, 0x88, AV_STEREO3D_VIEW_LEFT);
  assert(packer.Push(decoded, output, 9, false) == 0);
  assert(packer.Drain(output, false) == 1);
  Check(output, 103, 0x88, 0x88);
  assert(held->buf[0]->data != output->buf[0]->data);
  Check(held, 102, 0x77, 0x77);
  const auto* recyclable = output->buf[0]->data;

  Fill(decoded, 9, 104, 0x99, AV_STEREO3D_VIEW_LEFT);
  assert(packer.Push(decoded, output, 9, false) == 0);
  assert(packer.Drain(output, false) == 1);
  Check(output, 104, 0x99, 0x99);
  assert(output->buf[0]->data == recyclable);

  Fill(decoded, 9, 105, 0x88, AV_STEREO3D_VIEW_LEFT);
  assert(packer.Push(decoded, output, 9, false) == 0);
  packer.Reset();
  assert(packer.Drain(output, false) == 0); // seek discards the previous epoch
  Check(held, 102, 0x77, 0x77);
  av_frame_free(&held);
  av_frame_free(&output);
  av_frame_free(&decoded);
}
'''
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / "pack.cpp"
            binary = Path(work) / "pack"
            source.write_text(program)
            built = subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 "-I" + str(root.parents[3]), "-I" + str(root), "-I" + str(prefix / "include"), str(source),
                 str(root / "MVHEVCFramePacker.cpp"), "-L" + str(prefix / "lib"),
                 "-Wl,-rpath," + str(prefix / "lib"), "-lavutil", "-o", str(binary)],
                text=True, capture_output=True,
            )
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(binary)], text=True, capture_output=True,
                                 env=dict(os.environ, LD_LIBRARY_PATH=str(prefix / "lib")))
            self.assertEqual(ran.returncode, 0, ran.stderr)
