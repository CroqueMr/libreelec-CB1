# SPDX-License-Identifier: MIT
"""Folder upscaling uses native Kodi controls and stays scoped to one playback."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from test_ai_reentry import execute
from test_native_video_source import TREE, body

RENDERERS = TREE / "xbmc/cores/VideoPlayer/VideoRenderers"
ROOT = Path(__file__).resolve().parents[2]


class FolderUpscalerTests(unittest.TestCase):
    def test_native_setting_and_preset(self):
        tree = ET.parse(TREE / "system/settings/settings.xml")
        folder = tree.find(".//setting[@id='videoplayer.upscalerfolderpath']")
        self.assertIsNotNone(folder)
        self.assertEqual(folder.findtext("level"), "0")
        self.assertEqual(folder.find("control").attrib["format"], "path")
        settings = (TREE / "xbmc/settings/Settings.cpp").read_text()
        self.assertEqual(folder.findtext("constraints/sources/source"), "videos")
        self.assertEqual(tree.findtext(".//setting[@id='videoplayer.upscalerfoldermethod']/constraints/options"),
                         "cb1upscalers")
        self.assertIn("VS_SCALINGMETHOD_ANIME4K_HQ", body(settings, "void KODI::VIDEO::UPSCALER::FillOptions("))
        shader = (RENDERERS / "ShaderUpscalerPresets.h").read_text()
        shader_dir = ROOT / "projects/Generic/filesystem/usr/share/kodi/system/shaders/cb1"
        for name in ("Anime4K_Restore_CNN_VL.glsl", "Anime4K_Upscale_CNN_x2_VL.glsl"):
            self.assertIn(name, shader)
            self.assertTrue((shader_dir / name).is_file())

    def test_native_shader_priority_and_fallback(self):
        header = (RENDERERS / "UpscalerSettings.h").read_text()
        start = header.index("template<typename Supports, typename Draw>")
        end = header.index("struct ShaderSourceLayout", start)
        execute("""
#include <cassert>
#include <optional>
#include <utility>
#include <vector>

constexpr int KODI_DEFAULT = -1;
constexpr int ANIME = 25;
constexpr int FAST = 21;
constexpr int NATIVE = 1;
constexpr int FSR = 19;
int Select(int method, int kodi) { return method == KODI_DEFAULT ? kodi : method; }
bool UsesShaderHooks(int method) { return method == ANIME || method == FAST; }
""" + header[start:end] + """
int main()
{
  using Attempt = std::pair<int, bool>;
  std::vector<Attempt> attempts;
  const auto supports = [](int method) { return method == NATIVE; };
  const auto draw = [&](int method, bool folder)
  {
    attempts.emplace_back(method, folder);
    return method == FAST;
  };

  assert(DrawPreferredShader(FAST, ANIME, NATIVE, supports, draw) == FAST);
  assert((attempts == std::vector<Attempt>{{ANIME, true}, {FAST, false}}));
  attempts.clear();
  assert(DrawPreferredShader(ANIME, ANIME, NATIVE, supports, draw) == KODI_DEFAULT);
  assert((attempts == std::vector<Attempt>{{ANIME, true}}));
  attempts.clear();
  assert(DrawPreferredShader(FAST, NATIVE, NATIVE, supports, draw) == KODI_DEFAULT);
  assert(DrawPreferredShader(FAST, KODI_DEFAULT, NATIVE, supports, draw) == KODI_DEFAULT);
  assert(attempts.empty());
  assert(DrawPreferredShader(FAST, FSR, NATIVE, supports, draw) == FAST);
  assert((attempts == std::vector<Attempt>{{FAST, false}}));
  attempts.clear();
  assert(DrawPreferredShader(FAST, std::nullopt, NATIVE, supports, draw) == FAST);
  assert((attempts == std::vector<Attempt>{{FAST, false}}));
}
""")

    def test_folder_method_is_reset_and_manual_selection_takes_priority(self):
        header = (RENDERERS / "UpscalerPlaybackSelection.h").as_posix()
        execute(f'#include "{header}"\n' + """
#include <cassert>
int main()
{
  using namespace KODI::VIDEO::UPSCALER;
  PlaybackSelection playback;
  assert(!playback.Preferred(false));
  const auto anime = playback.BeginPolicy({Rule::Folder, 6, 25, std::nullopt});
  assert(playback.Preferred(false) == 25);
  assert(playback.Set(anime, -1));
  assert(!playback.Preferred(false));
  assert(playback.Fallback() == -1);
  const auto outside = playback.BeginPolicy({Rule::Folder, 6, std::nullopt, std::nullopt});
  assert(!playback.Preferred(false));
  assert(playback.Fallback() == 6);
  assert(!playback.Set(anime, 8));
  playback.End(anime);
  assert(playback.Token() == outside);
  const auto defaultInFolder = playback.BeginPolicy({Rule::Folder, 6, -1, std::nullopt});
  assert(playback.Preferred(false) == -1);
  playback.End(defaultInFolder);
  assert(!playback.Preferred(false));
}
""")


if __name__ == "__main__":
    unittest.main()
