# SPDX-License-Identifier: MIT
"""The two preferences preserve native defaults and report only real enlargement."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from test_ai_reentry import execute
from test_native_video_source import TREE, body

REPO = Path(__file__).resolve().parents[2]
VIDEO_RENDERERS = TREE / "xbmc/cores/VideoPlayer/VideoRenderers"
PREFERENCES = ("videoplayer.upscaler1080pandabove", "videoplayer.upscalerbelow1080p")


class UpscalerPreferences(unittest.TestCase):
    def test_output_preference_and_geometry(self):
        header = TREE / "xbmc/cores/VideoPlayer/VideoRenderers/UpscalerSettings.h"
        self.assertTrue(header.is_file())
        source = header.read_text()
        policy = source[source.index("constexpr int Select("):source.index("int Get(")]
        execute("""
#include <cassert>
""" + policy + """
int main()
{
  assert(Select(-1, 1) == 1);
  assert(Select(-1, 8) == 8);
  assert(Select(1, 0) == 1);
  assert(Select(8, 0) == 8);
  assert(IsAtLeast1080p(1920,1080));
  assert(IsAtLeast1080p(1920,800));
  assert(!IsAtLeast1080p(1280,720));
  assert(Enlarges(1920,1080,3840,2160));
  assert(!Enlarges(3840,2160,3840,2160));
  assert(!Enlarges(3840,2160,1920,1080));
  assert(!Enlarges(0,0,1920,1080));
  assert(!Enlarges(1920,1080,1920.1f,1080.1f));
}
""")

    def test_fsr1_is_opt_in_and_uses_kodi_multipass(self):
        self.assertIn("VS_SCALINGMETHOD_FSR1", self.option_filler())
        renderer = TREE / "xbmc/cores/VideoPlayer/VideoRenderers/LinuxRendererGLES.cpp"
        self.assertIn("new FSR1FilterShader", renderer.read_text())
        shader = TREE / "system/shaders/GLES/2.0/gles_fsr1_easu.frag"
        self.assertIn("FsrEasuTap", shader.read_text())

    def test_cnn_presets_are_offered_for_both_output_preferences(self):
        for preset in ("VS_SCALINGMETHOD_FSRCNNX", "VS_SCALINGMETHOD_ANIME4K"):
            self.assertIn(preset, self.option_filler())
        renderer = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/LinuxRendererGLES.cpp").read_text()
        self.assertIn("RenderShaderUpscaler(index, preset)", renderer)

    def test_rcas_is_a_separate_preset(self):
        self.assertIn("VS_SCALINGMETHOD_FSR1_RCAS", self.option_filler())
        shader = TREE / "system/shaders/GLES/2.0/gles_fsr1_rcas.frag"
        self.assertIn("FsrRcas", shader.read_text())

    def option_filler(self):
        settings = (TREE / "xbmc/settings/Settings.cpp").read_text()
        return body(settings, "void KODI::VIDEO::UPSCALER::FillOptions(")

    def test_both_menus_share_dynamic_options_and_kodi_default(self):
        settings = ET.parse(TREE / "system/settings/settings.xml")
        for preference in PREFERENCES:
            node = settings.find(f".//setting[@id='{preference}']")
            self.assertEqual(node.findtext("default"), "-1")
            self.assertEqual(node.findtext("constraints/options"), "cb1upscalers")
        native = (TREE / "xbmc/settings/Settings.cpp").read_text()
        self.assertIn('RegisterSettingOptionsFiller("cb1upscalers", KODI::VIDEO::UPSCALER::FillOptions)', native)
        osd = (TREE / "xbmc/video/dialogs/GUIDialogVideoSettings.cpp").read_text()
        for setting in ("AT_LEAST_1080P", "BELOW_1080P"):
            self.assertIn(f"settings->GetInt({setting}), FillOptions)", osd)

    def test_dynamic_options_preserve_native_presets_and_missing_bundle_falls_back(self):
        video_settings = (TREE / "xbmc/cores/VideoSettings.h").read_text()
        header = (VIDEO_RENDERERS / "UpscalerSettings.h").read_text()
        settings = (TREE / "xbmc/settings/Settings.cpp").read_text()
        external = (VIDEO_RENDERERS / "ExternalUpscaler.cpp").read_text()
        enum = "enum ESCALINGMETHOD " + body(video_settings, "enum ESCALINGMETHOD") + ";"
        label = "constexpr int Label(int method) " + body(header, "constexpr int Label(")
        name = "std::string Name(int method) " + body(settings, "std::string KODI::VIDEO::UPSCALER::Name(")
        external_label = "std::string ExternalLabel(int method) " + body(external, "std::string ExternalLabel(")
        signal = "bool ExternalSupportsSignal(int method, int signal) " + body(external, "bool ExternalSupportsSignal(")
        set_preference = body(settings, "void Set(const std::string& id, int method)")
        # Manifest I/O is the external system-image boundary: simulate its absent
        # and populated results, then run the real label, availability and menu code.
        self.assertIn('if (!Trusted("/usr/share/cb1", true)', external)
        self.assertIn("if (fd < 0)\n    return {};", external)
        execute(f'#include "{(VIDEO_RENDERERS / "ExternalUpscaler.h").as_posix()}"\n' + """
#include <cassert>
#include <atomic>
#include <memory>
#include <utility>
""" + enum + """
class CSetting {};
using IntegerSettingOptions = std::vector<std::pair<std::string, int>>;
struct CServiceBroker {
  struct Resources {
    Resources GetLocalizeStrings() const { return {}; }
    std::string Get(int label) const { return std::to_string(label); }
  };
  static Resources GetResourcesComponent() { return {}; }
};
namespace KODI::VIDEO::UPSCALER {
constexpr int KODI_DEFAULT = -1;
constexpr auto AT_LEAST_1080P = "videoplayer.upscaler1080pandabove";
struct Slot { std::string label; unsigned signals{}; };
std::array<Slot, 2> slots{};
const auto& Manifest() { return slots; }
""" + label + external_label + signal + name + """
void FillOptions(const std::shared_ptr<const CSetting>&, IntegerSettingOptions& options, int& current)
""" + self.option_filler() + """
}
struct Preferences {
  std::atomic<int> atLeast1080pMethod{-1}, below1080pMethod{-1};
  void Set(const std::string& id, int method)
""" + set_preference + """
};
int main() {
  using namespace KODI::VIDEO::UPSCALER;
  const std::array<int, 18> nativeIds{-1,16,0,1,2,3,4,5,6,7,8,9,17,18,19,22,20,21};
  const std::array<int, 18> nativeLabels{41301,16316,16301,16302,16303,16314,16321,16326,
      16330,16304,16315,16305,16323,16322,41306,41309,41307,41308};
  IntegerSettingOptions options;
  int stored=EXTERNAL_FIRST;
  FillOptions({}, options, stored);
  assert(stored == KODI_DEFAULT && options.size() == nativeIds.size());
  for (size_t i=0; i<options.size(); ++i) {
    assert(options[i].second == nativeIds[i]);
    assert(options[i].first == std::to_string(nativeLabels[i]));
  }
  assert(Name(EXTERNAL_FIRST).empty() && !ExternalSupportsSignal(EXTERNAL_FIRST, 0));
  Preferences preferences;
  preferences.Set(AT_LEAST_1080P, EXTERNAL_FIRST);
  preferences.Set("videoplayer.upscalerbelow1080p", EXTERNAL_LAST);
  assert(preferences.atLeast1080pMethod == KODI_DEFAULT && preferences.below1080pMethod == KODI_DEFAULT);
  preferences.Set(AT_LEAST_1080P, VS_SCALINGMETHOD_FSR1);
  assert(preferences.atLeast1080pMethod == VS_SCALINGMETHOD_FSR1);
  const auto native = options;
  slots[0] = {"Example A", 1};
  stored = EXTERNAL_FIRST; options.clear(); FillOptions({}, options, stored);
  assert(stored == EXTERNAL_FIRST && options.size() == native.size()+1);
  assert((options.back() == std::pair<std::string,int>{"Example A", EXTERNAL_FIRST}));
  assert(std::equal(native.begin(), native.end(), options.begin()));
  assert(ExternalSupportsSignal(EXTERNAL_FIRST,0) && !ExternalSupportsSignal(EXTERNAL_FIRST,1));
  assert(Name(EXTERNAL_LAST).empty());
  slots[1] = {"Example B", 3};
  stored = EXTERNAL_LAST; options.clear(); FillOptions({}, options, stored);
  assert(stored == EXTERNAL_LAST && options.size() == native.size()+2);
  assert((options.back() == std::pair<std::string,int>{"Example B", EXTERNAL_LAST}));
  assert(ExternalSupportsSignal(EXTERNAL_LAST,0) && ExternalSupportsSignal(EXTERNAL_LAST,1));
  preferences.Set(AT_LEAST_1080P, EXTERNAL_FIRST);
  preferences.Set("videoplayer.upscalerbelow1080p", EXTERNAL_LAST);
  assert(preferences.atLeast1080pMethod == EXTERNAL_FIRST && preferences.below1080pMethod == EXTERNAL_LAST);
}
""")

    def test_master_reference_keeps_requested_shader_filter(self):
        renderer = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        start = renderer.index("ESCALINGMETHOD OutputScalingMethod(")
        end = renderer.index("} // namespace", start)
        header = (VIDEO_RENDERERS / "UpscalerSettings.h").read_text()
        route = "constexpr bool SupportsCB1Route(int method, bool masterReference) " + body(header, "constexpr bool SupportsCB1Route(")
        execute(f'#include "{(VIDEO_RENDERERS / "ExternalUpscaler.h").as_posix()}"\n' + """
#include <cassert>

enum ESCALINGMETHOD
{
  VS_SCALINGMETHOD_AUTO, VS_SCALINGMETHOD_LINEAR, VS_SCALINGMETHOD_LANCZOS3,
  VS_SCALINGMETHOD_FSRCNNX, VS_SCALINGMETHOD_ANIME4K, VS_SCALINGMETHOD_FSR1_RCAS
};
enum dvbridge_mode { DVBRIDGE_MODE_SDR, DVBRIDGE_MODE_MASTER_REFERENCE };
struct dvbridge_geometry { unsigned source_width,source_height; float crop[4]; float placement[4]; };
struct CDVBridgeGLES { struct Layer { ESCALINGMETHOD scalingMethod, autoScalingMethod; }; };
namespace KODI::VIDEO::UPSCALER
{
int selected, selectedBelow=VS_SCALINGMETHOD_FSR1_RCAS;
int Get(unsigned width, unsigned height, ESCALINGMETHOD)
{
  return width >= 1920 || height >= 1080 ? selected : selectedBelow;
}
bool Enlarges(float fromW, float fromH, float toW, float toH)
{
  return toW > fromW || toH > fromH;
}
bool UsesShaderHooks(int method)
{
  return method == VS_SCALINGMETHOD_FSRCNNX || method == VS_SCALINGMETHOD_ANIME4K || UsesExternalHooks(method);
}
""" + route + """
}
""" + renderer[start:end] + """
int main()
{
  using namespace KODI::VIDEO::UPSCALER;
  CDVBridgeGLES::Layer layer{VS_SCALINGMETHOD_LINEAR, VS_SCALINGMETHOD_LANCZOS3};
  dvbridge_geometry scaled{1920,1080,{0,0,1920,1080}, {0,0,3840,2160}};
  dvbridge_geometry unscaled{3840,2160,{0,0,3840,2160}, {0,0,3840,2160}};
  const ESCALINGMETHOD presets[] = {
    VS_SCALINGMETHOD_FSRCNNX, VS_SCALINGMETHOD_ANIME4K, VS_SCALINGMETHOD_FSR1_RCAS
  };
  for (const auto preset : presets)
  {
    selected = preset;
    assert(OutputScalingMethod(layer, scaled, DVBRIDGE_MODE_MASTER_REFERENCE) == preset);
    assert(OutputScalingMethod(layer, unscaled, DVBRIDGE_MODE_MASTER_REFERENCE) ==
           VS_SCALINGMETHOD_LINEAR);
    assert(OutputScalingMethod(layer, scaled, DVBRIDGE_MODE_SDR) == VS_SCALINGMETHOD_LINEAR);
  }
  dvbridge_geometry below{1280,720,{0,0,1280,720}, {0,0,3840,2160}};
  assert(OutputScalingMethod(layer, below, DVBRIDGE_MODE_MASTER_REFERENCE) == VS_SCALINGMETHOD_FSR1_RCAS);
  for (const int external : {EXTERNAL_FIRST, EXTERNAL_LAST})
  {
    selected=selectedBelow=external;
    assert(OutputScalingMethod(layer, scaled, DVBRIDGE_MODE_MASTER_REFERENCE) == VS_SCALINGMETHOD_LINEAR);
    assert(OutputScalingMethod(layer, below, DVBRIDGE_MODE_MASTER_REFERENCE) == VS_SCALINGMETHOD_LINEAR);
    assert(OutputScalingMethod(layer, scaled, DVBRIDGE_MODE_SDR) == VS_SCALINGMETHOD_LINEAR);
    assert(OutputScalingMethod(layer, below, DVBRIDGE_MODE_SDR) == VS_SCALINGMETHOD_LINEAR);
    assert(OutputScalingMethod(layer, unscaled, DVBRIDGE_MODE_MASTER_REFERENCE) == VS_SCALINGMETHOD_LINEAR);
  }
  selected = VS_SCALINGMETHOD_AUTO;
  assert(OutputScalingMethod(layer, scaled, DVBRIDGE_MODE_MASTER_REFERENCE) ==
         VS_SCALINGMETHOD_LANCZOS3);
}
""")

    def test_settings_and_conditional_information_row(self):
        settings = ET.parse(TREE / "system/settings/settings.xml")
        for setting in ("videoplayer.upscaler1080pandabove", "videoplayer.upscalerbelow1080p"):
            self.assertEqual(settings.find(f".//setting[@id='{setting}']/default").text, "-1")
        panel = ET.parse(REPO / "projects/Generic/filesystem/usr/share/kodi/media/cb1/IncludesDVProcessInfo.xml")
        row = next(node for node in panel.iter("include")
                   if any("Property(DV.VideoUpscaler)" in value for item in node.findall("param")
                          for value in item.attrib.values()))
        self.assertEqual(row.find("param[@name='visible']").get("value"),
                         "!String.IsEmpty(Window(playerprocessinfo).Property(DV.VideoUpscaler))")
        label = row.find("param[@name='label']").get("value")
        strings = (TREE / "addons/resource.language.en_gb/resources/strings.po").read_text(encoding="utf-8")
        label_id = label.removeprefix("$LOCALIZE[").removesuffix("]")
        self.assertIn(f'msgctxt "#{label_id}"\nmsgid "Upscaler"', strings)
