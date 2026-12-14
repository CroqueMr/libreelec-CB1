"""Exercise the Blu-ray subtitle clock across a seek and missing timestamps."""

from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class BluraySidecarAnchor(unittest.TestCase):
    def test_seek_audio_first_never_reuses_the_old_video_time(self):
        tree = TREE / "xbmc/cores/VideoPlayer"
        player = (tree / "VideoPlayer.cpp").read_text()
        demuxer = (tree / "DVDDemuxers/DVDDemuxFFmpeg.cpp").read_text()
        flush = body(player, "void CVideoPlayer::FlushBuffers(")
        reset_current = flush[flush.index("  m_CurrentAudio.dts "):
                              flush.index("  m_CurrentSubtitle.dts ")]
        stamp = (
            body(demuxer, "void CDVDDemuxFFmpeg::StampBluraySubtitleTime(")
            if "void CDVDDemuxFFmpeg::StampBluraySubtitleTime(" in demuxer else "{}"
        )
        if "void CVideoPlayer::ProcessSubtitleFile(" in player:
            process = body(player, "void CVideoPlayer::ProcessSubtitleFile(")
        else:
            process = "{" + re.search(
                r"m_VideoPlayerSubtitle->Process\(m_clock\.GetClock\(\).*?;",
                player,
            )[0] + "}"

        source = r"""
#include <cassert>
#include <optional>

using uint64_t = unsigned long long;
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
};

struct CDVDDemuxFFmpeg
{
  int m_bluraySubtitleDisplayTime{-1};
  double m_bluraySubtitleDts{DVD_NOPTS_VALUE};
  void StampBluraySubtitleTime(DemuxPacket& packet, int displayTime) STAMP
};

struct CDVDInputStreamBluray
{
  bool stereo{false};
  bool IsStereoscopic() const { return stereo; }
};

struct CCurrentStream
{
  double dts{DVD_NOPTS_VALUE};
  double dur{1};
  int dispTime{0};
  bool replaying{false};
  double startpts{DVD_NOPTS_VALUE};
  int packets{0};
  std::optional<double> subtitleFileOffset;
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
  bool keepSubtitle{true};
  bool KeepBluraySubtitleFile() const { return keepSubtitle; }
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
  CDVDDemuxFFmpeg oldDemux;
  DemuxPacket oldVideo{147000000.0};
  oldVideo.dispTime = 81000;
  oldDemux.StampBluraySubtitleTime(oldVideo, 81000);
  player.UpdateTimestamps(player.m_CurrentVideo, &oldVideo);
  player.FlushForSeek();

  CDVDDemuxFFmpeg afterSeek;
  DemuxPacket firstAudio{100000000.0};
  afterSeek.StampBluraySubtitleTime(firstAudio, 15000);
  player.UpdateTimestamps(player.m_CurrentAudio, &firstAudio);
  player.m_clock.time = firstAudio.dts;
  // Legacy UpdatePlayState combines the video display time with the audio DTS.
  player.m_State.time_offset = DVD_MSEC_TO_TIME(player.m_CurrentVideo.dispTime) - firstAudio.dts;
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == 14750000.0 && "SRT jumped ahead after an audio-first seek");

  DemuxPacket firstVideo{100040000.0};
  afterSeek.StampBluraySubtitleTime(firstVideo, 15000);
  player.UpdateTimestamps(player.m_CurrentVideo, &firstVideo);
  player.m_clock.time = firstVideo.dts;
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == 14790000.0);

  DemuxPacket noDts{DVD_NOPTS_VALUE};
  afterSeek.StampBluraySubtitleTime(noDts, 8500);
  assert(noDts.bluraySubtitleTime == DVD_NOPTS_VALUE);
  player.UpdateTimestamps(player.m_CurrentVideo, &noDts);
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == 14790000.0);
  DemuxPacket afterMissingDts{102000000.0};
  afterSeek.StampBluraySubtitleTime(afterMissingDts, 8500);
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

  player.keepSubtitle = false;
  player.UpdateTimestamps(player.m_CurrentVideo, &zero);
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == DVD_NOPTS_VALUE);

  // The text-file clock is separate from direct playback, PGS and the MVC demuxer.
  const double legacy = player.m_clock.time + player.m_State.time_offset - 250000.0;
  player.m_CurrentSubtitle.source = 2;
  player.ProcessSubtitleFile();
  assert(player.subtitle.time == legacy);
  player.m_CurrentSubtitle.source = STREAM_SOURCE_TEXT;
  player.keepSubtitle = true;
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
            "STAMP": stamp,
            "UPDATE": body(player, "void CVideoPlayer::UpdateTimestamps("),
            "PROCESS": process,
            "RESET": reset_current,
        }.items():
            source = source.replace(marker, code)

        with tempfile.TemporaryDirectory() as path:
            cpp = Path(path) / "probe.cpp"
            exe = cpp.with_suffix("")
            cpp.write_text(source)
            build = subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", str(cpp), "-o", str(exe)],
                capture_output=True, text=True,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)
