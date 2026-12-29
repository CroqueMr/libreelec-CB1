# SPDX-License-Identifier: MIT
"""The active upscaler rule owns the selection in Kodi and Studio."""
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

from test_ai_reentry import execute
from test_native_video_source import TREE, body

VIDEO = TREE / 'xbmc/cores/VideoPlayer/VideoRenderers'
RULE = 'videoplayer.upscalingrule'


class UpscalerPolicyTests(unittest.TestCase):
    def test_native_group_and_visibility(self):
        tree = ET.parse(TREE / 'system/settings/settings.xml')
        group = next((node for node in tree.findall(".//group")
                      if node.find(f"setting[@id='{RULE}']") is not None), None)
        self.assertIsNotNone(group)
        self.assertEqual(group.attrib['label'], '41518')
        rows = {node.attrib['id'].removeprefix('videoplayer.'): node for node in group.findall('setting')}
        self.assertEqual(rows['upscalingrule'].findtext('level'), '0')
        options = rows['upscalingrule'].findall('constraints/options/option')
        self.assertEqual([o.text for o in options], ['0', '1', '2', '3'])
        for suffix, mode in {'upscaler1080pandabove': '1', 'upscalerbelow1080p': '1',
                             'upscalerupto30fps': '2', 'upscalerabove30fps': '2',
                             'upscalerfolderpath': '3', 'upscalerfoldermethod': '3'}.items():
            dependency = rows[suffix].find(f"dependencies/dependency[@setting='{RULE}']")
            self.assertEqual(dependency.get('type'), 'visible')
            self.assertEqual(dependency.text, mode)
        self.assertIsNone(rows['upscalerdefault'].find('dependencies'))
        self.assertEqual(rows['upscalerfolderpath'].find('control').attrib['format'], 'path')

    def test_one_active_rule_and_30fps_boundary(self):
        header = (VIDEO / 'UpscalerPlaybackSelection.h').as_posix()
        execute(f'#include "{header}"\n' + """
#include <cassert>
using namespace KODI::VIDEO::UPSCALER;

int main()
{
  PlaybackSelection player;
  const auto same = player.BeginPolicy({Rule::Same, 16, 21, 25});
  assert(player.Fallback() == 16);
  assert(!player.Preferred(false));
  const auto resolution = player.BeginPolicy({Rule::Resolution, 16, 21, 25});
  assert(!player.Set(same, 4));
  assert(player.SetSourceRate(resolution, 60000, 1001));
  assert(player.Preferred(false) == 21 && player.Preferred(true) == 25);
  const auto rate = player.BeginPolicy({Rule::FrameRate, 16, 21, 25});
  assert(!player.Preferred(true));
  assert(!player.SetSourceRate(resolution, 60000, 1001));
  assert(player.SetSourceRate(rate, 29970, 1000));
  assert(player.Preferred(true) == 21);
  assert(player.SetSourceRate(rate, 30, 1));
  assert(player.Preferred(true) == 21);
  assert(player.SetSourceRate(rate, 30001, 1000));
  assert(player.Preferred(false) == 25);
  assert(player.SetSourceRate(rate, 60000, 1001));
  assert(player.Preferred(false) == 25);
  assert(player.SetSourceRate(rate, 0, 0));
  assert(!player.Preferred(true));
  const auto folder = player.BeginPolicy({Rule::Folder, 16, -1, 25});
  assert(player.Preferred(true) == -1);
  assert(player.Set(folder, -1));
  assert(!player.Preferred(false) && player.Fallback() == -1);
  const auto outside = player.BeginPolicy({Rule::Folder, 16, std::nullopt, 25});
  assert(!player.Preferred(false) && player.Fallback() == 16);
  player.End(folder);
  assert(player.Token() == outside);
  player.End(outside);
  assert(!player.Preferred(true));
}
""")


    def test_upscaler_cadence_follows_queued_output(self):
        header = (VIDEO / 'UpscalerPlaybackSelection.h').as_posix()
        execute(f'#include "{header}"\n' + """
#include <cassert>
using namespace KODI::VIDEO::UPSCALER;

int main()
{
  PlaybackSelection player;
  const auto token = player.BeginPolicy({Rule::FrameRate, 16, 23, 24});
  assert(player.SetSourceRate(token, 25, 1));
  OutputCadence cadence;
  double pts = 0;
  auto feed = [&](int count, double interval, bool bob = false) {
    for (int i = 0; i < count; ++i)
    {
      pts += interval;
      if (const auto above = cadence.Observe(pts, bob))
        player.SetOutputCadence(token, *above);
    }
  };

  feed(12, 0.040);
  assert(player.Preferred(false) == 23);
  feed(1, 0.020); // One short interval cannot change the active rule.
  assert(player.Preferred(false) == 23);
  feed(12, 0.020); // Two post-processed pictures per source picture.
  assert(player.Preferred(false) == 24);
  feed(12, 0.040); // The next progressive section or half-rate deinterlacing.
  assert(player.Preferred(false) == 23);
  feed(12, 0.040, true); // Renderer BOB puts two fields on screen per queued picture.
  assert(player.Preferred(false) == 24);
  cadence.Reset();
  pts += 500; // Seek discards the timing history without changing the chosen scaler.
  feed(1, 0.040);
  assert(player.Preferred(false) == 24);
  feed(12, 0.040);
  assert(player.Preferred(false) == 23);
  feed(12, 1001.0 / 60000);
  assert(player.Preferred(false) == 24);
  feed(12, 1.0 / 30);
  assert(player.Preferred(false) == 23);
  feed(12, 1000.0 / 30001);
  assert(player.Preferred(false) == 24);
  for (const double fps : {30.0, 30000.0 / 1001})
  {
    for (int i = 0; i < 80; ++i)
    {
      pts += 1.0 / fps;
      if (const auto above = cadence.Observe(std::round(pts * 1000) / 1000, false))
        player.SetOutputCadence(token, *above);
      if (i > 12)
        assert(player.Preferred(false) == 23);
    }
  }

  assert(player.Set(token, 27));
  feed(12, 0.040);
  assert(!player.Preferred(false) && player.Fallback() == 27);
  const auto next = player.BeginPolicy({Rule::FrameRate, 16, 23, 24});
  assert(player.SetSourceRate(next, 50000, 1000)); // PVR rate hint after fallback.
  player.SetOutputCadence(token, false);
  assert(player.Preferred(false) == 24);
}
""")


    def test_upscaler_does_not_demote_when_fields_are_dropped_under_load(self):
        header = (VIDEO / 'UpscalerPlaybackSelection.h').as_posix()
        execute(f'#include "{header}"\n' + """
#include <cassert>
using namespace KODI::VIDEO::UPSCALER;

int main()
{
  PlaybackSelection player;
  const auto token = player.BeginPolicy({Rule::FrameRate, 16, 23, 24});
  assert(player.SetSourceRate(token, 25, 1));
  OutputCadence cadence;
  double pts = 0;
  auto feed = [&](int count, double interval, bool dropRequested = false) {
    for (int i = 0; i < count; ++i)
    {
      pts += interval;
      if (const auto above = cadence.Observe(pts, false, dropRequested))
        player.SetOutputCadence(token, *above);
    }
  };

  feed(20, 0.020, true); // The measured rate stays high even with drop requests.
  assert(player.Preferred(false) == 24);
  for (int i = 0; i < 3; ++i)
  {
    feed(15, 0.040, true); // Missing second fields do not select the costly scaler.
    assert(player.Preferred(false) == 24);
    feed(15, 0.020);
    assert(player.Preferred(false) == 24);
  }
  feed(20, 0.040); // A sustained progressive section still selects the lower bucket.
  assert(player.Preferred(false) == 23);

  // The field following the last flagged picture is missing from the next window.
  OutputCadence boundary;
  assert(!boundary.Observe(0.0, false));
  for (int i = 1; i < 9; ++i)
    assert(!boundary.Observe(i * 0.020, false));
  assert(boundary.Observe(0.18, false, true) == true);
  for (int i = 1; i <= 9; ++i)
    assert(!boundary.Observe(0.18 + i * 0.040, false));
  for (int i = 10; i < 18; ++i)
    assert(!boundary.Observe(0.18 + i * 0.040, false));
  assert(boundary.Observe(0.90, false) == false);
}
""")


    def test_interlaced_source_rate_seeds_above_30fps(self):
        header = (VIDEO / 'UpscalerPlaybackSelection.h').as_posix()
        settings_h = (VIDEO / 'UpscalerSettings.h').read_text()
        vpv = (TREE / 'xbmc/cores/VideoPlayer/VideoPlayerVideo.cpp').read_text()
        rm = (VIDEO / 'RenderManager.cpp').read_text()
        self.assertIn('DoubleRateDeinterlace', vpv)
        self.assertIn('hint.interlaced', vpv)
        self.assertIn('StartUpscalerCadence(hint.fpsrate, hint.fpsscale, doubleRate)', vpv)
        self.assertIn('SetSourceRate(m_upscalerToken, rate, scale, doubleRate)', rm)
        execute(f'#include "{header}"\n' + """
#include <cassert>
#include <climits>

enum EINTERLACEMETHOD
{
  VS_INTERLACEMETHOD_NONE = 0,
  VS_INTERLACEMETHOD_AUTO = 1,
  VS_INTERLACEMETHOD_RENDER_BLEND = 2,
  VS_INTERLACEMETHOD_RENDER_WEAVE = 4,
  VS_INTERLACEMETHOD_RENDER_BOB = 6,
  VS_INTERLACEMETHOD_DEINTERLACE = 7,
  VS_INTERLACEMETHOD_VDPAU_BOB = 8,
  VS_INTERLACEMETHOD_VDPAU_INVERSE_TELECINE = 11,
  VS_INTERLACEMETHOD_VDPAU_TEMPORAL = 12,
  VS_INTERLACEMETHOD_VDPAU_TEMPORAL_HALF = 13,
  VS_INTERLACEMETHOD_VDPAU_TEMPORAL_SPATIAL = 14,
  VS_INTERLACEMETHOD_VDPAU_TEMPORAL_SPATIAL_HALF = 15,
  VS_INTERLACEMETHOD_DEINTERLACE_HALF = 16,
  VS_INTERLACEMETHOD_VAAPI_BOB = 22,
  VS_INTERLACEMETHOD_VAAPI_MADI = 23,
  VS_INTERLACEMETHOD_VAAPI_MACI = 24,
  VS_INTERLACEMETHOD_DXVA_AUTO = 32,
};

namespace KODI::VIDEO::UPSCALER
{
constexpr bool DoubleRateDeinterlace(EINTERLACEMETHOD method)
""" + body(settings_h, "constexpr bool DoubleRateDeinterlace(") + """
}
using namespace KODI::VIDEO::UPSCALER;

int main()
{
  PlaybackSelection player;
  const auto token = player.BeginPolicy({Rule::FrameRate, 16, 23, 24});
  assert(player.SetSourceRate(token, 25, 1, false));
  assert(player.Preferred(false) == 23);
  assert(player.SetSourceRate(token, 25, 1, true));
  assert(player.Preferred(false) == 24);
  assert(player.SetSourceRate(token, 30000, 1001, true));
  assert(player.Preferred(false) == 24);
  assert(player.SetSourceRate(token, 15, 1, true));
  assert(player.Preferred(false) == 23);
  assert(player.SetSourceRate(token, 15001, 1000, true));
  assert(player.Preferred(false) == 24);
  assert(player.SetSourceRate(token, 0, 1, true));
  assert(!player.Preferred(false));
  assert(player.SetSourceRate(token, INT_MAX / 2 + 100, 1000, true));
  assert(player.Preferred(false) == 24);

  assert(!DoubleRateDeinterlace(VS_INTERLACEMETHOD_NONE));
  assert(!DoubleRateDeinterlace(VS_INTERLACEMETHOD_RENDER_BLEND));
  assert(!DoubleRateDeinterlace(VS_INTERLACEMETHOD_RENDER_WEAVE));
  assert(!DoubleRateDeinterlace(VS_INTERLACEMETHOD_VDPAU_INVERSE_TELECINE));
  assert(!DoubleRateDeinterlace(VS_INTERLACEMETHOD_VDPAU_TEMPORAL_HALF));
  assert(!DoubleRateDeinterlace(VS_INTERLACEMETHOD_VDPAU_TEMPORAL_SPATIAL_HALF));
  assert(!DoubleRateDeinterlace(VS_INTERLACEMETHOD_DEINTERLACE_HALF));
  assert(DoubleRateDeinterlace(VS_INTERLACEMETHOD_AUTO));
  assert(DoubleRateDeinterlace(VS_INTERLACEMETHOD_RENDER_BOB));
  assert(DoubleRateDeinterlace(VS_INTERLACEMETHOD_DEINTERLACE));
  assert(DoubleRateDeinterlace(VS_INTERLACEMETHOD_VAAPI_BOB));
  assert(DoubleRateDeinterlace(VS_INTERLACEMETHOD_VAAPI_MADI));
  assert(DoubleRateDeinterlace(VS_INTERLACEMETHOD_VAAPI_MACI));
  assert(DoubleRateDeinterlace(VS_INTERLACEMETHOD_DXVA_AUTO));

  // True 50i stays in 24 with zero transitions; progressive 25p still drops to 23.
  assert(player.SetSourceRate(token, 25, 1, true));
  OutputCadence cadence;
  double pts = 0.0;
  for (int i = 0; i < 20; ++i)
  {
    pts += 0.020;
    if (const auto above = cadence.Observe(pts, false))
      player.SetOutputCadence(token, *above);
    assert(player.Preferred(false) == 24);
  }
  for (int i = 0; i < 12; ++i)
  {
    pts += 0.040;
    if (const auto above = cadence.Observe(pts, false))
      player.SetOutputCadence(token, *above);
  }
  assert(player.Preferred(false) == 23);
}
""")

    def test_existing_settings_migrate_once(self):
        flags = subprocess.run(['pkg-config', '--cflags', '--libs', 'tinyxml'],
                               capture_output=True, text=True)
        if flags.returncode:
            self.skipTest('TinyXML development library required')
        source = (TREE / 'xbmc/settings/Settings.cpp').read_text()
        header = (VIDEO / 'UpscalerPlaybackSelection.h').as_posix()
        program = f'#include "{header}"\n' + r"""
#include <cassert>
#include <charconv>
#include <memory>
#include <string>
#include <string_view>
#include <tinyxml.h>

namespace KODI::VIDEO::UPSCALER
{
constexpr int KODI_DEFAULT = -1;
constexpr auto RULE = "videoplayer.upscalingrule";
constexpr auto DEFAULT_FILTER = "videoplayer.upscalerdefault";
constexpr auto AT_LEAST_1080P = "videoplayer.upscaler1080pandabove";
constexpr auto BELOW_1080P = "videoplayer.upscalerbelow1080p";
constexpr auto FOLDER_RULE = "videoplayer.upscalerfolderrule";
constexpr auto FOLDER_PATH = "videoplayer.upscalerfolderpath";
constexpr auto FOLDER_FILTER = "videoplayer.upscalerfoldermethod";
constexpr auto UPSCALING_MIGRATED = "videoplayer.upscalingmigrated";
std::optional<std::string> FolderPathForSettings(const std::string& path)
{
  if (path == "smb://user:pass@nas/anime") return "smb://nas/anime";
  if (path.empty()) return std::string{};
  return std::nullopt;
}
}
using namespace KODI::VIDEO::UPSCALER;
void MigrateUpscaling(const TiXmlElement& root, std::unique_ptr<TiXmlElement>& migrated)
""" + body(source, "void MigrateUpscaling(") + r"""
int main()
{
  const auto migrate = [](const char* body) {
    TiXmlDocument doc;
    doc.Parse((std::string{"<settings>"} + body + "</settings>").c_str());
    assert(!doc.Error());
    std::unique_ptr<TiXmlElement> result;
    MigrateUpscaling(*doc.RootElement(),result);
    return result;
  };
  const auto value = [](const TiXmlElement& tree, std::string_view id) -> std::string_view {
    for (const auto* row=tree.FirstChildElement("setting");row;row=row->NextSiblingElement("setting"))
      if (row->Attribute("id")==id && row->GetText()) return row->GetText();
    return {};
  };
  const auto empty=migrate("");
  assert(value(*empty,RULE).empty() && value(*empty,DEFAULT_FILTER).empty());
  assert(value(*empty,UPSCALING_MIGRATED)=="true");
  const auto resolution=migrate(R"(
    <setting id="videoplayer.upscaler1080pandabove">25</setting>
    <setting id="videoplayer.upscalerbelow1080p">21</setting>
  )");
  assert(value(*resolution,RULE)=="1" && value(*resolution,DEFAULT_FILTER)=="-1");
  const auto same=migrate(R"(
    <setting id="videoplayer.upscaler1080pandabove">25</setting>
    <setting id="videoplayer.upscalerbelow1080p">25</setting>
  )");
  assert(value(*same,DEFAULT_FILTER)=="25");
  auto folder=migrate(R"(
    <setting id="videoplayer.upscalingrule" default="true">0</setting>
    <setting id="videoplayer.upscalerfolderrule">25:smb://user:pass@nas/anime</setting>
    <setting id="videoplayer.upscaler1080pandabove" default="true">-1</setting>
  )");
  assert(value(*folder,FOLDER_PATH)=="smb://nas/anime" && value(*folder,FOLDER_FILTER)=="25");
  assert(value(*folder,RULE)=="3" && value(*folder,DEFAULT_FILTER).empty());
  std::unique_ptr<TiXmlElement> second;
  MigrateUpscaling(*folder,second);
  assert(!second);
  assert(!migrate(R"(
    <setting id="videoplayer.upscalingmigrated">true</setting>
    <setting id="videoplayer.upscalingrule" default="true">0</setting>
    <setting id="videoplayer.upscalerfolderrule">25:smb://user:pass@nas/anime</setting>
  )"));
}
"""
        with tempfile.TemporaryDirectory() as temp:
            cpp = Path(temp) / 'migration.cpp'
            binary = Path(temp) / 'migration'
            cpp.write_text(program)
            built = subprocess.run(['c++', '-std=c++20', str(cpp), '-o', str(binary),
                                    *shlex.split(flags.stdout)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([binary], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)
