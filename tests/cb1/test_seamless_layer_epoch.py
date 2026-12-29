"""A seamless join must show the end of the old clip before both decoders restart."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class SeamlessLayerEpoch(unittest.TestCase):
    def build_and_run(self, program, *options):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "test.cpp"
            source.write_text(program)
            build = subprocess.run(["c++", "-std=c++20", "-fsanitize=address,undefined", str(source),
                                    *options, "-o", str(source.with_suffix(""))],
                                   capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            result = subprocess.run([str(source.with_suffix(""))], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_seek_and_reopen_cancel_the_previous_drain(self):
        source = (TREE / "xbmc/cores/VideoPlayer/DVDCodecs/Video/DVDVideoCodecFFmpeg.cpp").read_text()
        for method in ("Reset", "Dispose"):
            with self.subTest(method=method):
                cleanup = body(source, f"void CDVDVideoCodecFFmpeg::{method}()")
                self.assertIn("m_dvEpochDrain = false;", cleanup)
                self.assertIn("m_dvLayerEpoch = 0;", cleanup)

    def test_drain_hands_over_every_picture_and_is_not_end_of_stream(self):
        source = (TREE / "xbmc/cores/VideoPlayer/DVDCodecs/Video/DVDVideoCodecFFmpeg.cpp").read_text()
        picture = body(source, "CDVDVideoCodec::VCReturn CDVDVideoCodecFFmpeg::GetPicture(")
        self.build_and_run(r"""
#define HAVE_DVBRIDGE 1
#include <cassert>
#include <deque>
enum VCReturn {VC_NONE,VC_ERROR,VC_BUFFER,VC_EOF,VC_PICTURE,VC_FATAL,VC_NOBUFFER,VC_FEL_BASE_RETRY,VC_REOPEN,VC_FLUSHED};
enum {LOGDEBUG,LOGWARNING};
constexpr int DVD_CODEC_CTRL_DRAIN=1,DVD_CODEC_CTRL_POLL=2,DVD_CODEC_CTRL_DROP=4,DVD_CODEC_CTRL_DROP_ANY=8;
struct VideoPicture{};
int warnings=0;
struct CLog{static void Log(int level,const char*){warnings+=level==LOGWARNING;}};
struct Codec {
 bool m_dvEpochDrain=false,m_eof=false;int m_codecControlFlags=0,flags=-1;std::deque<VCReturn> next;
 void SetCodecControl(int flags){m_codecControlFlags=flags;}
 VCReturn GetPairedPicture(VideoPicture*){flags=m_codecControlFlags;auto r=next.front();next.pop_front();return r;}
 VCReturn GetPicture(VideoPicture* pVideoPicture) @PICTURE@
};
int main(){
 VideoPicture p;
 {Codec c;c.next={VC_EOF};assert(c.GetPicture(&p)==VC_EOF&&!c.m_eof&&c.flags==0);} // Ordinary playback.
 {
  Codec c;c.m_dvEpochDrain=true;c.next={VC_PICTURE,VC_NONE,VC_PICTURE,VC_EOF,VC_BUFFER};
  c.m_codecControlFlags=DVD_CODEC_CTRL_DROP|DVD_CODEC_CTRL_DROP_ANY;
  for(auto expected:{VC_PICTURE,VC_NONE,VC_PICTURE}){
   assert(c.GetPicture(&p)==expected&&c.m_dvEpochDrain&&!c.m_eof);
   assert(c.flags==DVD_CODEC_CTRL_DRAIN);
   assert(c.m_codecControlFlags==(DVD_CODEC_CTRL_DROP|DVD_CODEC_CTRL_DROP_ANY));
  }
  assert(c.GetPicture(&p)==VC_BUFFER&&!c.m_dvEpochDrain&&c.m_eof&&warnings==0);
  c.m_codecControlFlags=0;assert(c.GetPicture(&p)==VC_BUFFER&&c.flags==0);
 }
 for(auto failure:{VC_FATAL,VC_ERROR,VC_BUFFER,VC_NOBUFFER,VC_FEL_BASE_RETRY}){
  Codec c;c.m_dvEpochDrain=true;c.next={failure};warnings=0;
  assert(c.GetPicture(&p)==(failure==VC_ERROR?VC_FATAL:failure)&&c.m_dvEpochDrain&&!c.m_eof&&c.m_codecControlFlags==0);
 }
 for(auto replay:{VC_REOPEN,VC_FLUSHED}){
  Codec c;c.m_dvEpochDrain=true;c.next={replay};
  assert(c.GetPicture(&p)==replay&&c.m_dvEpochDrain&&!c.m_eof);
 }
 {Codec c;c.m_dvEpochDrain=true;c.m_codecControlFlags=DVD_CODEC_CTRL_POLL;c.next={VC_BUFFER};
  assert(c.GetPicture(&p)==VC_BUFFER&&c.flags==DVD_CODEC_CTRL_POLL&&c.m_dvEpochDrain&&!c.m_eof);}
}
""".replace("@PICTURE@", picture))

    def test_restart_delivers_enhancement_for_pictures_already_decoding(self):
        prefix = os.environ.get("FFMPEG_TEST_PREFIX")
        if not prefix:
            self.skipTest("Matched FFmpeg required")
        self.build_and_run(r"""
#include "cores/VideoPlayer/DVDDemuxers/BlurayDovi.h"
#include <cassert>
int main(){
 AVPacket *b=av_packet_alloc(),*e=av_packet_alloc(),*out=av_packet_alloc();
 assert(b&&e&&out&&av_new_packet(b,6)==0&&av_new_packet(e,13)==0);
 const uint8_t base[]={0,0,1,0x26,1,0xaa},el[]={0,0,0,1,0x26,1,0xbb,0,0,1,0x7c,1,0xcc};
 memcpy(b->data,base,6);memcpy(e->data,el,13);
 auto push=[&](int pts,bool enhancement){auto*p=enhancement?e:b;p->pts=p->dts=pts;return enhancement?
  (e->data[6]=e->data[12]=uint8_t(pts),e):b;};
 // After a seek the enhancement can run one unit ahead of the base until the clip ends.
 CBlurayDovi join;
 assert(join.Push(push(99,true),true));
 for(int pts:{100,101}){
  assert(join.Push(push(pts,true),true)&&join.Push(push(pts,false),false));
  assert(join.Take(out)==0&&out->pts==pts&&join.Timing().enhancementPts==pts-1);av_packet_unref(out);
 }
 const auto old=join.Timing().epoch;
 assert(join.Push(push(10,false),false)&&join.TakeDiscontinuity()&&join.Pending());
 assert(join.Take(out)==0&&!out->data&&join.Timing().basePts==AV_NOPTS_VALUE);
 assert(join.Timing().enhancementPts==101&&join.Timing().epoch==old&&join.Timing().enhancement->data[6]==101);
 assert(join.Take(out)==AVERROR(EAGAIN));
 assert(join.Push(push(10,true),true)&&join.Take(out)==0&&out->pts==10);
 assert(join.Timing().epoch>old&&join.Timing().enhancementPts==10);av_packet_unref(out);
 // The EL for a later PTS can precede a required picture in decode order.
 CBlurayDovi reorder;
 assert(reorder.Push(push(99,true),true));
 auto* ref=push(103,true);ref->dts=100;assert(reorder.Push(ref,true));
 assert(reorder.Push(push(101,true),true)&&reorder.Push(push(101,false),false));
 assert(reorder.Take(out)==0&&reorder.Timing().enhancementPts==99);av_packet_unref(out);
 assert(reorder.Push(push(104,true),true)&&reorder.Push(push(10,false),false));
 for(int pts:{103,101})assert(reorder.Take(out)==0&&reorder.Timing().enhancementPts==pts);
 assert(reorder.Take(out)==AVERROR(EAGAIN));
 // A unit whose base never arrived has no picture to finish, and a seek discards all of it.
 for(bool seek:{false,true}){
  CBlurayDovi next;
  assert(next.Push(push(100,true),true)&&next.Push(push(100,false),false)&&next.Take(out)==0);av_packet_unref(out);
  if(seek){
   assert(next.Push(push(101,true),true)&&next.Push(push(102,true),true));
   assert(next.Push(push(101,false),false)&&next.Take(out)==0);av_packet_unref(out);
   next.Reset(true);
  } else {
   assert(next.Push(push(101,true),true)&&next.Push(push(10,false),false));
  }
  assert(next.Take(out)==AVERROR(EAGAIN));
 }
 av_packet_free(&b);av_packet_free(&e);av_packet_free(&out);
}
""", "-I" + str(TREE / "xbmc"), "-I" + prefix + "/include", "-L" + prefix + "/lib", "-lavcodec", "-lavutil")


if __name__ == "__main__":
    unittest.main()
