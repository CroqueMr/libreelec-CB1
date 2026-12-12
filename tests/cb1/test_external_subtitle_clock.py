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
            'UPDATE_OVERLAYS': ('VideoRenderers/OverlayRenderer.cpp',
                                'void CRenderer::UpdateOverlays('),
        }
        code = r'''
#include <cassert>
#include <algorithm>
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
using CDVDOverlayContainer = Container;
unsigned dirty = 0;
void MarkDirty() { ++dirty; }
struct CRenderer
{
  struct SElement
  {
    std::shared_ptr<CDVDOverlay> overlay_dvd;
    double pts{};
  };
  bool m_subtitlesEnabled{true};
  double m_subtitleDelay{DVD_MSEC_TO_TIME(250)};
  std::mutex m_section;
  std::vector<SElement> m_buffers[2];
  std::vector<std::weak_ptr<CDVDOverlay>> m_lastOverlaySelection;
  void UpdateOverlays(CDVDOverlayContainer& container, double pts, int index) UPDATE_OVERLAYS
};
void CheckClocks(const std::vector<CRenderer::SElement>& overlays, double pts, double titleTime)
{
  assert(overlays.size() == 2);
  assert(overlays[0].overlay_dvd->GetSource() == DVDOverlaySource::MENU && overlays[0].pts == pts);
  assert(overlays[1].overlay_dvd->GetSource() == DVDOverlaySource::SUBTITLE);
  assert(overlays[1].pts == titleTime && "libass must receive the title clock");
}
int main()
{
  Container container;
  CVideoPlayerSubtitle subtitles{&container};
  CRenderer renderer;
  auto graphic = std::make_shared<CDVDOverlay>(DVDOVERLAY_TYPE_IMAGE);
  graphic->bForced = true;
  graphic->SetDiscMenu(true);
  container.ProcessAndAddOverlayIfValid(graphic);

  // The same timeline cue is rendered after a PlayItem clock change.
  for (const double discTime : {605.25, 621.25, 5.25})
  {
    const double pts = DVD_SEC_TO_TIME(discTime);
    const double titleTime = DVD_SEC_TO_TIME(5.0);
    subtitles.Process(titleTime, titleTime - pts + renderer.m_subtitleDelay);
    renderer.UpdateOverlays(container, pts, 0);
    CheckClocks(renderer.m_buffers[0], pts, titleTime);

    // Every fresh slot can see the same ASS track, including its blank intervals.
    const auto previousDirty = dirty;
    renderer.m_buffers[1].clear();
    renderer.UpdateOverlays(container, pts, 1);
    CheckClocks(renderer.m_buffers[1], pts, titleTime);
    assert(dirty == previousDirty && "a change of frame slot does not change the overlay");
    renderer.m_subtitlesEnabled = false;
    renderer.UpdateOverlays(container, pts, 1);
    assert(renderer.m_buffers[1].size() == 1 && renderer.m_buffers[1][0].overlay_dvd == graphic);
    assert(dirty == previousDirty + 1 && "turning off text removes it while paused");
    renderer.m_subtitlesEnabled = true;
    renderer.UpdateOverlays(container, DVD_NOPTS_VALUE, 1);
    assert(renderer.m_buffers[1].empty() && "discard captions until a post-seek frame is selected");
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
