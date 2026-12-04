"""Verify that subtitle files and disc graphics use their own presentation clocks."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class ExternalSubtitleClock(unittest.TestCase):

    def test_retained_file_subtitle_has_its_current_stream_index(self):
        player = (TREE / 'xbmc/cores/VideoPlayer/VideoPlayer.cpp').read_text()
        program = r'''
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>
enum class StreamType { NONE, AUDIO, SUBTITLE };
using StreamSource = int;
struct SelectionStream {
  StreamType type;
  int source;
  int64_t demuxerId;
  int id;
  int type_index;
  std::string name;
};
class CSelectionStreams {
public:
  std::vector<SelectionStream> m_Streams;
  SelectionStream m_invalid{};
  void Clear(StreamType type, StreamSource source) CLEAR_STREAMS
  int TypeIndexOf(StreamType type, int source, int64_t demuxerId, int id) const FIND_STREAM
  SelectionStream& Get(StreamType type, int index) GET_STREAM
  int CountType(StreamType type) const {
    return std::count_if(m_Streams.begin(), m_Streams.end(),
                         [type](const auto& stream) { return stream.type == type; });
  }
  void Update(SelectionStream& s) UPDATE_STREAM
};
int main() {
  using enum StreamType;
  CSelectionStreams streams;
  SelectionStream sidecar{SUBTITLE, 1024, -1, 0, 0, "external"};
  streams.m_Streams = {{SUBTITLE, 256, 1, 1, 0, "first"},
                       {AUDIO, 512, 2, 1, 0, "independent audio"},
                       {SUBTITLE, 256, 1, 2, 1, "second"},
                       {SUBTITLE, 1024, -1, 0, 2, "external"}};
  streams.Clear(NONE, 256);
  assert(streams.TypeIndexOf(SUBTITLE, 1024, -1, 0) == 0);
  assert(streams.Get(SUBTITLE, 0).name == "external");
  assert(streams.TypeIndexOf(AUDIO, 512, 2, 1) == 0);

  SelectionStream reopened{SUBTITLE, 256, 3, 10, 0, "reopened"};
  streams.Update(reopened);
  sidecar.name = "renamed external";
  streams.Update(sidecar);
  assert(streams.Get(SUBTITLE, 0).name == "renamed external");
  assert(streams.Get(SUBTITLE, 1).name == "reopened");
  assert(streams.CountType(SUBTITLE) == 2);
}
'''
        for token, signature in {
                'CLEAR_STREAMS': 'void CSelectionStreams::Clear(',
                'FIND_STREAM': 'int CSelectionStreams::TypeIndexOf(',
                'GET_STREAM': 'const SelectionStream& CSelectionStreams::Get(',
                'UPDATE_STREAM': 'void CSelectionStreams::Update(SelectionStream& s)'}.items():
            program = program.replace(token, body(player, signature))
        with tempfile.TemporaryDirectory() as directory:
            probe = Path(directory) / 'probe.cpp'
            executable = probe.with_suffix('')
            probe.write_text(program)
            built = subprocess.run(['c++', '-std=c++20', str(probe), '-o', str(executable)],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)

    def test_external_cues_follow_the_title_when_the_disc_clock_has_an_offset(self):
        player = TREE / 'xbmc/cores/VideoPlayer'
        methods = {
            'SUBTITLE_PROCESS': ('VideoPlayerSubtitle.cpp', 'void CVideoPlayerSubtitle::Process('),
            'VIDEO_OVERLAYS': ('VideoPlayerVideo.cpp', 'void CVideoPlayerVideo::ProcessOverlays('),
            'WEBOS_OVERLAYS': ('MediaPipelineWebOS.cpp', 'void CMediaPipelineWebOS::ProcessOverlays('),
        }
        code = r'''
#include <cassert>
#include <cmath>
#include <mutex>
#include <utility>
#include "DVDCodecs/Overlay/DVDOverlay.h"
#include "Interface/TimingConstants.h"

struct Container : std::recursive_mutex
{
  VecOverlays overlays;
  double offset{};
  void SetSubtitleFileTimeOffset(double value) { offset = value; }
  double GetSubtitleFileTimeOffset() const { return offset; }
  void Clear(DVDOverlaySource source) {
    std::erase_if(overlays, [source](const auto& overlay) { return overlay->GetSource() == source; });
  }
  size_t GetSize(DVDOverlaySource) const { return overlays.size(); }
  void ProcessAndAddOverlayIfValid(std::shared_ptr<CDVDOverlay> overlay) {
    overlays.push_back(std::move(overlay));
  }
  VecOverlays* GetOverlays() { return &overlays; }
  void CleanUp(double) {}
};
struct Parser
{
  bool emitted{};
  void Reset() { emitted = false; }
  std::shared_ptr<CDVDOverlay> Parse(double) {
    if (std::exchange(emitted, true))
      return {};
    auto overlay = std::make_shared<CDVDOverlay>(DVDOVERLAY_TYPE_TEXT);
    overlay->iPTSStopTime = DVD_NOPTS_VALUE;
    return overlay;
  }
};
struct CVideoPlayerSubtitle
{
  Container* m_pOverlayContainer;
  std::mutex m_section;
  std::unique_ptr<Parser> m_pSubtitleFileParser{std::make_unique<Parser>()};
  double m_lastPts{DVD_NOPTS_VALUE};
  void Process(double pts, double offset) SUBTITLE_PROCESS
};
struct VideoPicture {};
struct IDVDStreamPlayer { enum { SYNC_INSYNC }; };
struct CVideoPlayerVideo
{
  Container* m_pOverlayContainer;
  int m_syncState{IDVDStreamPlayer::SYNC_INSYNC};
  double m_iSubtitleDelay{DVD_MSEC_TO_TIME(250)};
  bool m_bRenderSubs{true};
  struct RenderManager
  {
    std::vector<std::pair<DVDOverlaySource, double>> clocks;
    void AddOverlay(const std::shared_ptr<CDVDOverlay>& overlay, double pts)
    {
      clocks.emplace_back(overlay->GetSource(), pts);
    }
  } m_renderManager;
  void ProcessOverlays(const VideoPicture* pSource, double pts) VIDEO_OVERLAYS
};
using CCriticalSection = std::recursive_mutex;
struct CMediaPipelineWebOS
{
  Container& m_overlayContainer;
  double m_subtitleDelay{DVD_MSEC_TO_TIME(250)};
  bool m_subtitle{true};
  mutable CVideoPlayerVideo::RenderManager m_renderManager;
  void ProcessOverlays(double pts) const WEBOS_OVERLAYS
};
void CheckClocks(const CVideoPlayerVideo::RenderManager& renderer, double pts, double titleTime)
{
  const auto& clocks = renderer.clocks;
  assert(clocks.size() == 2);
  assert(clocks[0].first == DVDOverlaySource::MENU && clocks[0].second == pts);
  assert(clocks[1].first == DVDOverlaySource::SUBTITLE);
  assert(clocks[1].second == titleTime && "libass must receive the title clock");
}
int main()
{
  Container container;
  CVideoPlayerSubtitle subtitles{&container};
  CVideoPlayerVideo video{&container};
  CMediaPipelineWebOS webos{container};
  auto graphic = std::make_shared<CDVDOverlay>(DVDOVERLAY_TYPE_IMAGE);
  graphic->bForced = true;
  graphic->SetDiscMenu(true);
  container.ProcessAndAddOverlayIfValid(graphic);

  // The same timeline cue is rendered after a PlayItem clock change.
  for (const double discTime : {605.25, 621.25, 5.25})
  {
    const double pts = DVD_SEC_TO_TIME(discTime);
    const double titleTime = DVD_SEC_TO_TIME(5.0);
    subtitles.Process(titleTime, titleTime - pts + video.m_iSubtitleDelay);
    video.m_renderManager.clocks.clear();
    video.ProcessOverlays(nullptr, pts);

    CheckClocks(video.m_renderManager, pts, titleTime);
    webos.m_renderManager.clocks.clear();
    webos.ProcessOverlays(pts);
    CheckClocks(webos.m_renderManager, pts, titleTime);
  }
}
'''
        for marker, (name, signature) in methods.items():
            code = code.replace(marker, body((player / name).read_text(), signature))

        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / 'subtitle_clock.cpp'
            executable = Path(work) / 'subtitle_clock'
            source.write_text(code)
            subprocess.run(['g++', '-std=c++20', '-I', str(player), str(source),
                            '-o', str(executable)], check=True)
            subprocess.run([executable], check=True)
