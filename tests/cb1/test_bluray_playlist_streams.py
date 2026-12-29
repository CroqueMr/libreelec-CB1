"""Without a disc menu the player's audio and subtitle choice must survive clips and seeks."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body

VIDEO = TREE / "xbmc/cores/VideoPlayer"


class BlurayPlaylistStreams(unittest.TestCase):
    def compile_run(self, program):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "test.cpp"
            source.write_text(program)
            build = subprocess.run(["c++", "-std=c++20", "-fsanitize=address,undefined", str(source),
                                    "-o", str(source.with_suffix(""))], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            result = subprocess.run([str(source.with_suffix(""))], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_choice_survives_clips_and_follows_the_disc_only_when_needed(self):
        source = (VIDEO / "DVDInputStreams/DVDInputStreamBluray.cpp").read_text()
        audio = source[source.index("  case BD_EVENT_AUDIO_STREAM:"):source.index("  case BD_EVENT_PG_TEXTST_STREAM:")]
        start = source.index("  case BD_EVENT_PG_TEXTST_STREAM:")
        subtitle = source[start:source.index("  case BD_EVENT_MENU:", start)]
        item = source[source.index("      if (!m_navmode && m_preferredAudio && m_preferredAudio <= m_clip->audio_stream_count)\n"):]
        item = item[:item.index("    }\n")]
        number = source[source.index("static unsigned int StreamNumber("):
                        source.index("bool CDVDInputStreamBluray::CanSelectStream()")]
        program = r"""
#include <cassert>
#include <cstdint>
#include <vector>
enum {BD_EVENT_NONE,BD_EVENT_PG_TEXTST,BD_EVENT_AUDIO_STREAM,BD_EVENT_PG_TEXTST_STREAM,HOLD_NONE,HOLD_HELD,
      BLURAY_AUDIO_STREAM,BLURAY_PG_TEXTST_STREAM};
struct BLURAY_STREAM_INFO {uint16_t pid;};
struct Clip {unsigned audio_stream_count;BLURAY_STREAM_INFO* audio_streams;
             unsigned pg_stream_count;BLURAY_STREAM_INFO* pg_streams;};
enum {LOGDEBUG};
struct CLog{static void Log(int,const char*,unsigned){}};
struct Player {int audio=-1,subtitle=-1,visible=-1;
 void OnDiscNavResult(void* pid,int event){(event==BD_EVENT_PG_TEXTST?visible:(event==BD_EVENT_AUDIO_STREAM?audio:subtitle))=*static_cast<int*>(pid);}};
struct Library {int audio=0,subtitle=0,visible=-1;};
void bd_select_stream(Library* bd,int type,unsigned number,unsigned on){
 if(type==BLURAY_AUDIO_STREAM)bd->audio=number;else {bd->subtitle=number;bd->visible=on;}}
@NUMBER@
struct CDVDInputStreamBluray {
 struct {unsigned number=0;bool visible=false;} m_pendingPg;
 Library library;Library* m_bd=&library;Player player;Player* m_player=&player;
 bool m_navmode=false;int title=0;int* m_titleInfo=&title;Clip* m_clip=nullptr;int m_hold=HOLD_NONE;
 struct {int event=BD_EVENT_NONE;unsigned param=0;} m_event;
 uint32_t m_audioStreamNumber{0},m_pgStreamNumber{0},m_preferredAudio{0},m_preferredPg{0};
 bool FollowsDiscStream(bool audio) const @FOLLOWS@
 void UpdateSelectedStream(bool audio) @UPDATE@
 bool CanSelectStream() const @CAN@
 bool SetActiveAudioStream(int pid,bool automatic=false) @SETAUDIO@
 bool SetActiveSubtitleStream(int pid,bool visible,bool automatic=false) @SETSUBTITLE@
 void SetSubtitleVisible(bool visible) @VISIBLE@
 void Event(int event,unsigned param){int pid;m_event={event,param};
  switch(event){@AUDIO@ @SUBTITLE@} m_event={};}
 void Item(Clip& clip){m_clip=&clip;@ITEM@}
};
int main(){
 BLURAY_STREAM_INFO a1[]={{0x1100},{0x1101},{0x1102}},a2[]={{0x1100},{0x1111},{0x1112}},p[]={{0x12a0},{0x12a1},{0x12a2}};
 Clip first{3,a1,3,p},second{3,a2,3,p},shortened{1,a1,1,p};
 for(bool audio:{true,false}){
  const int event=audio?BD_EVENT_AUDIO_STREAM:BD_EVENT_PG_TEXTST_STREAM;
  auto set=[&](auto& d,int n){return audio?d.SetActiveAudioStream(d.m_clip->audio_streams[n].pid):
                                           d.SetActiveSubtitleStream(p[n].pid,true);};
  auto pid=[&](auto& d){return audio?d.player.audio:d.player.subtitle;};
  auto want=[&](Clip& c,int n){return audio?int(c.audio_streams[n].pid):int(p[n].pid);};
  CDVDInputStreamBluray d;
  assert(!d.SetActiveAudioStream(0x1100)); // No clip yet.
  d.Item(first);assert(pid(d)==-1);
  d.Event(event,1);assert(pid(d)==want(first,0)); // The disc's default is the starting point.
  assert(set(d,2)&&(audio?d.library.audio:d.library.subtitle)==3);
  d.player={};d.Event(event,1);assert(pid(d)==-1); // A seek reports the default again.
  d.Item(second);assert(pid(d)==want(second,2)); // Same choice, whatever PID the clip uses.
  d.Event(event,1);assert(pid(d)==want(second,2));
  d.Item(shortened);assert(pid(d)==-1);d.Event(event,1);assert(pid(d)==want(shortened,0)); // Not in this clip.
  if(audio)assert(!d.SetActiveAudioStream(a1[0].pid,true));
  else assert(!d.SetActiveSubtitleStream(p[0].pid,true,true));
  d.Item(second);d.Event(event,1);assert(pid(d)==want(second,2));
  d.Item(shortened);d.Event(event,1);assert(set(d,0)); // An explicit choice replaces the old one.
  d.Item(first);d.Event(event,3);assert(pid(d)==want(first,0));
  d.m_hold=HOLD_HELD;assert(!set(d,1));d.m_hold=HOLD_NONE;
  assert(!d.SetActiveAudioStream(0x1fff)&&!d.SetActiveSubtitleStream(0x1fff,true));
  CDVDInputStreamBluray menu;menu.m_navmode=true;menu.Item(first);
  assert(set(menu,2));menu.Event(event,2);assert(pid(menu)==want(first,1)); // The menu stays in charge.
  menu.m_hold=HOLD_HELD;assert(!set(menu,0));
  menu.m_hold=HOLD_NONE;menu.m_event.event=event;assert(!set(menu,0));
 }
 CDVDInputStreamBluray d;d.Item(first);assert(d.SetActiveSubtitleStream(0x12a1,false)&&d.library.visible==0);
 d.library.visible=-1;d.SetSubtitleVisible(true);assert(d.library.visible==-1);
 for(unsigned visible:{0u,1u}){
  d.player.visible=int(visible);
  d.Event(BD_EVENT_PG_TEXTST,!visible);assert(d.player.visible==int(visible));
 }
 d.m_hold=HOLD_HELD;d.m_pendingPg.number=2;d.SetSubtitleVisible(true);
 assert(d.m_pendingPg.visible && d.library.visible==-1);
 d.m_pendingPg.number=0;d.m_hold=HOLD_NONE;
 d.m_navmode=true;d.SetSubtitleVisible(true);assert(d.library.visible==1);
 d.Event(BD_EVENT_PG_TEXTST,0);assert(d.player.visible==0);
 d.Event(BD_EVENT_PG_TEXTST,1);assert(d.player.visible==1);
}
"""
        owner = "CDVDInputStreamBluray::"
        for mark, text in (
                ("@FOLLOWS@", body(source, "bool " + owner + "FollowsDiscStream(bool audio) const")),
                ("@UPDATE@", body(source, "void " + owner + "UpdateSelectedStream(bool audio)")),
                ("@CAN@", body(source, "bool " + owner + "CanSelectStream() const")),
                ("@SETAUDIO@", body(source, "bool " + owner + "SetActiveAudioStream(int pid, bool automatic)")),
                ("@SETSUBTITLE@", body(source, "bool " + owner + "SetActiveSubtitleStream(int pid, bool visible, bool automatic)")),
                ("@VISIBLE@", body(source, "void " + owner + "SetSubtitleVisible(bool visible)")),
                ("@NUMBER@", number), ("@AUDIO@", audio), ("@SUBTITLE@", subtitle), ("@ITEM@", item)):
            program = program.replace(mark, text)
        self.compile_run(program)

    def test_automatic_choice_is_published_for_playlists_only(self):
        source = (VIDEO / "VideoPlayer.cpp").read_text()
        defaults = body(source, "void CVideoPlayer::OpenDefaultStreams(bool reset)")
        final = body(defaults, "if (noBlurayMenu)")
        self.assertLess(defaults.index("OpenDefaultSubtitleStream();"), defaults.index("PublishBlurayStreams();"))
        self.assertIn("PublishBlurayStreams();", final)
        self.compile_run(r"""
#define HAVE_LIBBLURAY 1
#include <cassert>
#include <memory>
enum {STREAM_SOURCE_NONE=0,STREAM_SOURCE_DEMUX=0x100,STREAM_SOURCE_TEXT=0x300};
#define STREAM_SOURCE_MASK(a) ((a)&0xf00)
struct CDemuxStream {int dvdNavId;};
struct Demuxer {CDemuxStream streams[3]={{10},{11},{12}};
 CDemuxStream* GetStream(long,int id){return id<3?&streams[id]:nullptr;}};
struct CDVDInputStreamBluray {bool accepts=true,shown=false;int audio=-1,subtitle=-1;
 bool SetActiveAudioStream(int pid,bool automatic){assert(automatic);audio=pid;return accepts;}
 bool SetActiveSubtitleStream(int pid,bool visible,bool automatic){assert(automatic);subtitle=pid;shown=visible;return accepts;}};
struct CCurrentStream {int id=-1;long demuxerId=0;int source=STREAM_SOURCE_NONE;};
struct Video {bool IsSubtitleEnabled(){return true;}};
struct CVideoPlayer {
 std::unique_ptr<Demuxer> m_pDemuxer=std::make_unique<Demuxer>();CDVDInputStreamBluray input;
 CDVDInputStreamBluray* m_pInputStream=&input;Video video;Video* m_VideoPlayerVideo=&video;
 CCurrentStream m_CurrentAudio,m_CurrentSubtitle;struct {int iSelectedAudioStream=7,iSelectedSPUStream=8;} m_dvd;
 void PublishBlurayStreams() @PUBLISH@
};
int main(){
 {CVideoPlayer p;p.PublishBlurayStreams();assert(p.input.audio==-1&&p.input.subtitle==-1);}
 {CVideoPlayer p;p.m_CurrentAudio={2,0,STREAM_SOURCE_DEMUX};p.m_CurrentSubtitle={1,0,STREAM_SOURCE_DEMUX};
  p.PublishBlurayStreams();assert(p.input.audio==12&&p.input.subtitle==11&&p.input.shown);
  assert(p.m_dvd.iSelectedAudioStream==12&&p.m_dvd.iSelectedSPUStream==11);}
 {CVideoPlayer p;p.input.accepts=false;p.m_CurrentAudio={2,0,STREAM_SOURCE_DEMUX};
  p.m_CurrentSubtitle={1,0,STREAM_SOURCE_TEXT};p.PublishBlurayStreams();
  assert(p.input.subtitle==-1&&p.m_dvd.iSelectedAudioStream==7&&p.m_dvd.iSelectedSPUStream==8);}
 {CVideoPlayer p;p.m_CurrentAudio={5,0,STREAM_SOURCE_DEMUX};p.PublishBlurayStreams();assert(p.input.audio==-1);}
 {CVideoPlayer p;p.m_pDemuxer.reset();p.m_CurrentAudio={1,0,STREAM_SOURCE_DEMUX};p.PublishBlurayStreams();}
}
""".replace("@PUBLISH@", body(source, "void CVideoPlayer::PublishBlurayStreams()")))


if __name__ == "__main__":
    unittest.main()
