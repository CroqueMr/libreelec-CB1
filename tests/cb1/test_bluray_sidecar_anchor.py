"""Exercise the Blu-ray subtitle clock across read-ahead, play items and seeks."""

from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class BluraySidecarAnchor(unittest.TestCase):
    def test_read_ahead_seek_and_playlist_clocks(self):
        tree = TREE / "xbmc/cores/VideoPlayer"
        player = (tree / "VideoPlayer.cpp").read_text()
        demuxer = (tree / "DVDDemuxers/DVDDemuxFFmpeg.cpp").read_text()
        flush = body(player, "void CVideoPlayer::FlushBuffers(")
        reset_current = flush[flush.index("  m_CurrentAudio.dts "):
                              flush.index("  m_CurrentSubtitle.dts ")]
        flush_demux = body(demuxer, "void CDVDDemuxFFmpeg::Flush()")
        reset_display = flush_demux[flush_demux.index("  m_displayTime = "):
                                    flush_demux.index("  m_seekToKeyFrame = ")]
        source = r"""
#include <algorithm>
#include <cassert>
#include <map>
#include <optional>
#include <vector>
#include "BlurayClipClock.h"

constexpr int64_t AV_NOPTS_VALUE = INT64_MIN;
constexpr int AVMEDIA_TYPE_VIDEO = 0, AVMEDIA_TYPE_AUDIO = 1;
constexpr double DVD_SEC_TO_TIME(double sec) { return sec * 1000000.0; }
struct AVPacket { int64_t pos, pts, dts; int stream_index{0}; };
struct Codec { int codec_type{AVMEDIA_TYPE_VIDEO}; };
struct AVStream { Codec* codecpar; struct { int num{1}, den{90000}; } time_base{}; };
constexpr double DVD_NOPTS_VALUE = -9007199254740992.0;
constexpr double DVD_MSEC_TO_TIME(int ms) { return ms * 1000.0; }
#define HAVE_LIBBLURAY
constexpr int STREAM_SOURCE_TEXT = 1;
constexpr int STREAM_SOURCE_MASK(int source) { return source; }

struct DemuxPacket
{
  double dts;
  double pts{DVD_NOPTS_VALUE};
  double duration{1};
  int dispTime{0};
  double bluraySubtitleTime{DVD_NOPTS_VALUE};
  double blurayTitlePts{DVD_NOPTS_VALUE};
  uint64_t blurayPlaylistGeneration{0};
};

struct CDVDInputStreamBluray
{
  bool stereo{false};
  bool navigation{true};
  bool IsStereoscopic() const { return stereo; }
  bool IsNavigationPlayback() const { return navigation; }
  uint64_t generation{1};
  uint64_t GetPlaylistGeneration() const { return generation; }
  struct Clip { unsigned playlist, item; int64_t in, start; };
  std::optional<Clip> clip;
  auto GetClipTime() const { return clip; }
};

struct CDVDDemuxFFmpeg
{
  CDVDInputStreamBluray bd;
  CDVDInputStreamBluray* m_pInput{&bd};
  struct ClipSpan SPAN;
  std::vector<ClipSpan> m_blurayClips;
  std::map<int, int64_t> m_blurayPacketPositions;
  int64_t m_blurayBytes{0};
  std::optional<int64_t> m_blurayNavigationIn;
  struct { AVPacket pkt; } m_pkt{};
  double ConvertTimestamp(int64_t pts, int den, int num)
  {
    return pts == AV_NOPTS_VALUE ? DVD_NOPTS_VALUE : DVD_SEC_TO_TIME(double(pts) * num / den);
  }
  void CaptureBlurayClip(int bytes) CAPTURE
  void TranslateBlurayTimestamps(DemuxPacket& packet, const AVStream& stream) TRANSLATE
  int m_bluraySubtitleDisplayTime{-1};
  double m_bluraySubtitleDts{DVD_NOPTS_VALUE};
  void StampBluraySubtitleTime(DemuxPacket& packet, int displayTime) STAMP
  void FlushDisplay()
  {
    [[maybe_unused]] int m_displayTime;
    [[maybe_unused]] double m_dtsAtDisplayTime;
    RESET_DISPLAY
  }
};

struct CCurrentStream
{
  double dts{DVD_NOPTS_VALUE};
  double dur{1};
  int dispTime{0};
  bool replaying{false};
  double startpts{DVD_NOPTS_VALUE};
  int packets{0};
  struct SubtitleFileAnchor ANCHOR;
  std::optional<SubtitleFileAnchor> subtitleFileOffset;
  int source{STREAM_SOURCE_TEXT};
};

struct Clock
{
  double time{0};
  double GetClock() const { return time; }
};

struct Subtitle
{
  double time{DVD_NOPTS_VALUE};
  void Process(double pts, double) { time = pts; }
};

struct Video
{
  double GetSubtitleDelay() const { return 250000.0; }
};

struct CVideoPlayer
{
  CCurrentStream m_CurrentAudio, m_CurrentVideo, m_CurrentSubtitle;
  struct { double time_offset{}; } m_State;
  std::optional<uint64_t> m_bluraySubtitlePlaylist{1};
  bool IsBlurayInput() const { return true; }
  bool KeepBluraySubtitleFile() const KEEP
  Clock m_clock;
  CDVDInputStreamBluray input;
  CDVDInputStreamBluray* m_pInputStream{&input};
  Subtitle subtitle;
  Subtitle* m_VideoPlayerSubtitle{&subtitle};
  Video video;
  Video* m_VideoPlayerVideo{&video};

  void UpdateTimestamps(CCurrentStream& current, DemuxPacket* pPacket) UPDATE
  void ProcessSubtitleFile() PROCESS
  void FlushForSeek()
  {
    [[maybe_unused]] const double startpts = 100000000.0;
    RESET
  }
};

int main()
{
  CVideoPlayer player;
  CDVDDemuxFFmpeg demux;
  DemuxPacket oldVideo{147000000.0};
  oldVideo.dispTime = 81000;
  demux.StampBluraySubtitleTime(oldVideo, 81000);
  player.UpdateTimestamps(player.m_CurrentVideo, &oldVideo);
  player.FlushForSeek();

  // The reader can report the same position again across Flush().
  DemuxPacket buffered{148000000.0};
  demux.StampBluraySubtitleTime(buffered, 15000);
  demux.FlushDisplay();
  DemuxPacket firstAudio{100000000.0};
  demux.StampBluraySubtitleTime(firstAudio, 15000);
  player.UpdateTimestamps(player.m_CurrentAudio, &firstAudio);
  player.m_clock.time = firstAudio.dts;
  // Legacy UpdatePlayState combines the video display time with the audio DTS.
  player.m_State.time_offset = DVD_MSEC_TO_TIME(player.m_CurrentVideo.dispTime) - firstAudio.dts;
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == 14750000.0 && "SRT jumped ahead after an audio-first seek");

  DemuxPacket firstVideo{100040000.0};
  demux.StampBluraySubtitleTime(firstVideo, 15000);
  player.UpdateTimestamps(player.m_CurrentVideo, &firstVideo);
  player.m_clock.time = firstVideo.dts;
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == 14790000.0);

  DemuxPacket noDts{DVD_NOPTS_VALUE};
  demux.StampBluraySubtitleTime(noDts, 8500);
  assert(noDts.bluraySubtitleTime == DVD_NOPTS_VALUE);
  player.UpdateTimestamps(player.m_CurrentVideo, &noDts);
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == 14790000.0);
  DemuxPacket afterMissingDts{102000000.0};
  demux.StampBluraySubtitleTime(afterMissingDts, 8500);
  assert(afterMissingDts.bluraySubtitleTime == 8500000.0);

  CDVDDemuxFFmpeg opening;
  DemuxPacket zero{192000000.0};
  opening.StampBluraySubtitleTime(zero, 0);
  assert(zero.bluraySubtitleTime == 0.0);
  DemuxPacket unknown{192040000.0};
  opening.StampBluraySubtitleTime(unknown, -1);
  assert(unknown.bluraySubtitleTime == DVD_NOPTS_VALUE);

  player.FlushForSeek();
  player.subtitle.time = DVD_NOPTS_VALUE;
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == DVD_NOPTS_VALUE);

  // The reader has reached the second clip but FFmpeg is still draining the first.
  CDVDDemuxFFmpeg nav;
  nav.bd.clip = {{7, 0, 9000000, 0}};
  nav.CaptureBlurayClip(6144);
  nav.bd.clip = {{7, 1, 450000, 900000}};
  nav.CaptureBlurayClip(6144);
  Codec video;
  AVStream stream{&video};
  nav.m_pkt.pkt = {5952, 9810000, 9806400};
  DemuxPacket last{108960000.0, 109000000.0};
  nav.TranslateBlurayTimestamps(last, stream);
  nav.StampBluraySubtitleTime(last, 10000);
  assert(last.pts == 109000000.0 && last.dts == 108960000.0);
  // Player continuity has shifted both timestamps by 2 seconds.
  last.pts -= 2000000;
  last.dts -= 2000000;
  player.UpdateTimestamps(player.m_CurrentVideo, &last);
  player.m_clock.time = last.pts;
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == 8750000.0 && "read-ahead moved the SRT into the next clip");

  nav.m_pkt.pkt = {6144, 450000, 446400};
  DemuxPacket next{4960000.0, 5000000.0};
  nav.TranslateBlurayTimestamps(next, stream);
  nav.StampBluraySubtitleTime(next, 11500);
  assert(next.pts == 110000000.0 && next.dts == 109960000.0);
  player.UpdateTimestamps(player.m_CurrentVideo, &next);
  player.m_clock.time = next.pts;
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == 9750000.0);

  // A packet without its own byte position cannot establish a different origin.
  nav.m_pkt.pkt = {-1, 9900000, 9896400};
  DemuxPacket unknownPosition{110000000.0, 110040000.0};
  nav.TranslateBlurayTimestamps(unknownPosition, stream);
  nav.StampBluraySubtitleTime(unknownPosition, 13000);
  player.UpdateTimestamps(player.m_CurrentVideo, &unknownPosition);
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == 9750000.0);

  nav.bd.clip.reset();
  nav.CaptureBlurayClip(6144);
  nav.m_pkt.pkt = {12288, 123000, 119400};
  DemuxPacket invalidSpan{110040000.0, 110080000.0};
  nav.TranslateBlurayTimestamps(invalidSpan, stream);
  nav.StampBluraySubtitleTime(invalidSpan, 14000);
  player.UpdateTimestamps(player.m_CurrentVideo, &invalidSpan);
  assert(invalidSpan.blurayTitlePts == DVD_NOPTS_VALUE);
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == 9750000.0);

  // No authored video clock for audio or for direct main-title playback.
  CDVDDemuxFFmpeg other;
  other.bd.clip = {{7, 0, 9000000, 0}};
  other.CaptureBlurayClip(6144);
  other.m_pkt.pkt = {0, 9000000, 8996400};
  Codec audio{AVMEDIA_TYPE_AUDIO};
  DemuxPacket audioPacket{99960000.0, 100000000.0};
  other.TranslateBlurayTimestamps(audioPacket, AVStream{&audio});
  assert(audioPacket.blurayTitlePts == DVD_NOPTS_VALUE);
  other.bd.navigation = false;
  DemuxPacket direct{99960000.0, 100000000.0};
  other.TranslateBlurayTimestamps(direct, stream);
  assert(direct.blurayTitlePts == DVD_NOPTS_VALUE && direct.pts == 0.0);

  player.FlushForSeek();
  player.subtitle.time = DVD_NOPTS_VALUE;
  // Same MPLS, new playback. Reject a buffered packet from the old generation.
  player.input.generation++;
  player.UpdateTimestamps(player.m_CurrentVideo, &last);
  assert(!player.m_CurrentVideo.subtitleFileOffset);
  player.UpdateTimestamps(player.m_CurrentVideo, &zero);
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == DVD_NOPTS_VALUE);

  // The text-file clock is separate from direct playback, PGS and the MVC demuxer.
  const double legacy = player.m_clock.time + player.m_State.time_offset - 250000.0;
  player.m_CurrentSubtitle.source = 2;
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == legacy);
  player.m_CurrentSubtitle.source = STREAM_SOURCE_TEXT;
  player.input.generation = 1;
  player.input.stereo = true;
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == legacy);
  player.input.stereo = false;
  player.m_bluraySubtitlePlaylist.reset();
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == legacy);
}
"""
        for marker, code in {
            "KEEP": body(player, "bool CVideoPlayer::KeepBluraySubtitleFile() const"),
            "ANCHOR": body((tree / "VideoPlayer.h").read_text(), "struct SubtitleFileAnchor"),
            "SPAN": body((tree / "DVDDemuxers/DVDDemuxFFmpeg.h").read_text(), "struct ClipSpan"),
            "CAPTURE": body(demuxer, "void CDVDDemuxFFmpeg::CaptureBlurayClip("),
            "TRANSLATE": body(demuxer, "void CDVDDemuxFFmpeg::TranslateBlurayTimestamps("),
            "STAMP": body(demuxer, "void CDVDDemuxFFmpeg::StampBluraySubtitleTime("),
            "RESET_DISPLAY": reset_display,
            "UPDATE": body(player, "void CVideoPlayer::UpdateTimestamps("),
            "PROCESS": body(player, "void CVideoPlayer::ProcessSubtitleFile("),
            "RESET": reset_current,
        }.items():
            source = source.replace(marker, code)

        with tempfile.TemporaryDirectory() as path:
            cpp = Path(path) / "probe.cpp"
            exe = cpp.with_suffix("")
            cpp.write_text(source)
            build = subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", "-I", str(tree / "DVDInputStreams"),
                 str(cpp), "-o", str(exe)],
                capture_output=True, text=True,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)
