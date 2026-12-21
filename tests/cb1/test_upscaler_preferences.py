# SPDX-License-Identifier: MIT
"""The two preferences preserve native defaults and report only real enlargement."""
from pathlib import Path
import os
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

    def test_native_kodi_video_settings_do_not_depend_on_profile_master_switch(self):
        source = (VIDEO_RENDERERS / "BaseRenderer.cpp").read_text()
        getters = "\n".join("auto " + signature + " " + body(source, signature)
                            for signature in ("CBaseRenderer::EffectiveBrightness() const",
                                              "CBaseRenderer::EffectiveContrast() const",
                                              "CBaseRenderer::EffectiveScalingMethod() const"))
        execute(r"""
#include <cassert>
#define HAVE_DVBRIDGE
enum ESCALINGMETHOD {VS_SCALINGMETHOD_AUTO, VS_SCALINGMETHOD_LINEAR};
struct CBaseRenderer {
  struct {float m_Brightness=37.0f,m_Contrast=61.0f;ESCALINGMETHOD m_ScalingMethod=VS_SCALINGMETHOD_LINEAR;} m_videoSettings;
  bool tweaks=true;
  bool ProcessingTweaksActive() const {return tweaks;}
  auto EffectiveBrightness() const;
  auto EffectiveContrast() const;
  auto EffectiveScalingMethod() const;
};
""" + getters + r"""
int main()
{
  CBaseRenderer renderer;
  for (int enabled=0; enabled<2; ++enabled) {
    renderer.tweaks=enabled;
    assert(renderer.EffectiveBrightness()==37.0f);
    assert(renderer.EffectiveContrast()==61.0f);
    assert(renderer.EffectiveScalingMethod()==VS_SCALINGMETHOD_LINEAR);
  }
}
""")

    def test_native_upscaler_dispatch_does_not_depend_on_profile_master_switch(self):
        for backend, index in (("GL", "renderBuffer"), ("GLES", "index")):
            with self.subTest(backend=backend):
                renderer=(VIDEO_RENDERERS / f"LinuxRenderer{backend}.cpp").read_text()
                filters=body(renderer, f"void CLinuxRenderer{backend}::UpdateVideoFilter()")
                render=body(renderer, f"bool CLinuxRenderer{backend}::Render(")
                # Both admission of the requested spatial filter, and the shader-hook
                # dispatch must remain R1.3 native behavior while V2 profiles are bypassed.
                self.assertIn("!m_dvRequested && KODI::VIDEO::UPSCALER::Enlarges(", filters)
                self.assertIn("KODI::VIDEO::UPSCALER::Get(requested)", filters)
                self.assertIn("!KODI::VIDEO::UPSCALER::UseKodiZoom(srcRect, dstRect)", filters)
                self.assertIn("UseKodiZoom(m_sourceRect, m_destRect)", render)
                self.assertIn("kodiZoom ? std::nullopt", render)
                hook_start=render.index("const int preset =")
                call_args = ", rejected" if backend == "GLES" else ""
                hook_end=render.index(f"RenderShaderUpscaler({index}, method, rule{call_args})", hook_start)
                dispatch=render[hook_start:hook_end]
                self.assertNotIn("ProcessingTweaksActive()", dispatch)
                self.assertIn("KODI::VIDEO::UPSCALER::Get(", dispatch)
                self.assertIn("KODI::VIDEO::UPSCALER::DrawPreferredShader(preset,", dispatch)
                filter_start=filters.index("if (", filters.index("auto requested = EffectiveScalingMethod();"))
                filter_override=body(filters,filters[filter_start:filters.index("{",filter_start)])
                self.assertNotIn("ProcessingTweaksActive()", filters[filter_start:filters.index("{",filter_start)] + filter_override)
                self.assertIn("Supports(override)", filter_override)

    def test_zoom_keeps_auto_shader_until_the_filter_changes(self):
        for backend in ("GL", "GLES"):
            with self.subTest(backend=backend):
                renderer = (VIDEO_RENDERERS / f"LinuxRenderer{backend}.cpp").read_text()
                filters = body(renderer, f"void CLinuxRenderer{backend}::UpdateVideoFilter()")
                flag = "m_reloadShaders = true;"
                selection = filters.index(flag, filters.index("m_scalingMethodGui == requested"))
                resolved = filters.index(flag, filters.index("const ESCALINGMETHOD previousMethod"))
                # Exercise the two renderer decisions without creating a graphics context.
                def check(end):
                    return filters[filters.rindex("if (", 0, end):end + len(flag)]
                execute(r"""
#include <cassert>
enum Filter { Auto, Linear, Nearest };
bool reload(Filter requested, Filter effective, bool cmsChanged=false, bool m_nonLinStretch=false) {
  Filter m_scalingMethodGui=Auto, m_scalingMethod=Linear;
  bool m_reloadShaders=false, nonLinStretchChanged=false;
  SELECTION
  const auto previousMethod=m_scalingMethod;
  m_scalingMethod=effective;
  RESOLVED
  return m_reloadShaders;
}
int main() {
  assert(!reload(Auto, Linear));
  assert(reload(Linear, Linear));
  assert(reload(Auto, Nearest));
  CHECK_GL
}
""".replace("SELECTION", check(selection)).replace("RESOLVED", check(resolved))
   .replace("CHECK_GL", "assert(reload(Auto, Linear, true)); assert(reload(Auto, Linear, false, true));"
            if backend == "GL" else ""))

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
        self.assertIn("RenderShaderUpscaler(index, method, rule, rejected)", renderer)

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
        for setting in ("AT_LEAST_1080P", "BELOW_1080P", "AT_MOST_30_FPS", "ABOVE_30_FPS",
                        "FOLDER_FILTER", "DEFAULT_FILTER"):
            self.assertIn(f"addUpscaler({setting},", osd)
        self.assertIn("settings->GetInt(id), FillOptions)", osd)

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
        configured = body(settings, "std::optional<int> ConfiguredFilter(")
        # Manifest I/O is the external system-image boundary: simulate its absent
        # and populated results, then run the real label, availability and menu code.
        self.assertIn('if (!Trusted("/usr/share/cb1", true)', external)
        self.assertIn("if (fd < 0)\n    return {};", external)
        execute(f'#include "{(VIDEO_RENDERERS / "ExternalUpscaler.h").as_posix()}"\n' + """
#include <cassert>
#include <optional>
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
struct CSettings {
  int value{-1};
  int GetInt(const char*) const { return value; }
};
std::optional<int> ConfiguredFilter(const CSettings& settings, const char* id)
""" + configured + """
}
int main() {
  using namespace KODI::VIDEO::UPSCALER;
  const std::array<int, 20> nativeIds{-1,16,0,1,2,3,4,5,6,7,8,9,17,18,19,22,20,21,25,26};
  const std::array<int, 20> nativeLabels{41301,16316,16301,16302,16303,16314,16321,16326,
      16330,16304,16315,16305,16323,16322,41306,41309,41307,41308,41314,41370};
  IntegerSettingOptions options;
  int stored=EXTERNAL_FIRST;
  FillOptions({}, options, stored);
  assert(stored == EXTERNAL_FIRST && options.size() == nativeIds.size());
  for (size_t i=0; i<options.size(); ++i) {
    assert(options[i].second == nativeIds[i]);
    assert(options[i].first == std::to_string(nativeLabels[i]));
  }
  assert(Name(EXTERNAL_FIRST).empty() && !ExternalSupportsSignal(EXTERNAL_FIRST, 0));
  assert(!ConfiguredFilter({EXTERNAL_FIRST}, AT_LEAST_1080P));
  assert(!ConfiguredFilter({EXTERNAL_LAST}, AT_LEAST_1080P));
  assert(ConfiguredFilter({KODI_DEFAULT}, AT_LEAST_1080P) == KODI_DEFAULT);
  assert(ConfiguredFilter({VS_SCALINGMETHOD_FSR1}, AT_LEAST_1080P) == VS_SCALINGMETHOD_FSR1);
  assert(ConfiguredFilter({VS_SCALINGMETHOD_ARTCNN}, AT_LEAST_1080P) == VS_SCALINGMETHOD_ARTCNN);
  const auto native = options;
  slots[0] = {"Example A", 1};
  stored = EXTERNAL_FIRST; options.clear(); FillOptions({}, options, stored);
  assert(stored == EXTERNAL_FIRST && options.size() == native.size()+1);
  assert((options[1] == std::pair<std::string,int>{"Example A", EXTERNAL_FIRST}));
  assert(native[0] == options[0]);
  assert(std::equal(native.begin()+1, native.end(), options.begin()+2));
  assert(ExternalSupportsSignal(EXTERNAL_FIRST,0) && !ExternalSupportsSignal(EXTERNAL_FIRST,1));
  assert(Name(EXTERNAL_LAST).empty());
  slots[1] = {"Example B", 3};
  stored = EXTERNAL_LAST; options.clear(); FillOptions({}, options, stored);
  assert(stored == EXTERNAL_LAST && options.size() == native.size()+2);
  assert((options[2] == std::pair<std::string,int>{"Example B", EXTERNAL_LAST}));
  assert(ExternalSupportsSignal(EXTERNAL_LAST,0) && ExternalSupportsSignal(EXTERNAL_LAST,1));
  assert(ConfiguredFilter({EXTERNAL_FIRST}, AT_LEAST_1080P) == EXTERNAL_FIRST);
  assert(ConfiguredFilter({EXTERNAL_LAST}, AT_LEAST_1080P) == EXTERNAL_LAST);
}
""")

    def test_all_routes_keep_requested_shader_filter(self):
        renderer = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        for entry in ("PrepareFrame", "PrepareHDR10AIFrame", "PrepareCurveFrame"):
            prepare = body(renderer, f"CDVBridgeGLES::FrameStatus CDVBridgeGLES::{entry}(")
            self.assertIn("OutputScalingMethod(base, geometry)", prepare)
            self.assertIn("m_context->SetSpatialMethod(", prepare)
        start = renderer.index("std::pair<ESCALINGMETHOD, ESCALINGMETHOD> OutputScalingMethod(")
        end = renderer.index("} // namespace", start)
        header = (VIDEO_RENDERERS / "UpscalerSettings.h").read_text()
        execute(f'#include "{(VIDEO_RENDERERS / "ExternalUpscaler.h").as_posix()}"\n' + """
#include <cassert>
#include <optional>
#include <utility>

enum ESCALINGMETHOD
{
  VS_SCALINGMETHOD_AUTO, VS_SCALINGMETHOD_LINEAR, VS_SCALINGMETHOD_LANCZOS3,
  VS_SCALINGMETHOD_FSRCNNX, VS_SCALINGMETHOD_ANIME4K, VS_SCALINGMETHOD_FSR1_RCAS,
  VS_SCALINGMETHOD_ANIME4K_HQ, VS_SCALINGMETHOD_MAX
};
""" + f'#include "{(Path(os.environ.get("CB1_TEST_ENGINE", str(REPO / "CB1"))) / "src/dvbridge_policy.h").as_posix()}"\n' + """
struct dvbridge_geometry { unsigned source_width,source_height; float crop[4]; float placement[4]; };
struct CDVBridgeGLES { struct Layer { ESCALINGMETHOD scalingMethod, autoScalingMethod; }; };
namespace KODI::VIDEO::UPSCALER
{
int selected, selectedBelow=VS_SCALINGMETHOD_FSR1_RCAS, fallback=-1;
bool byFolder=false;
float zoom = 1.0f;
bool manual = false;
bool UseKodiZoom(float width, float height, float targetWidth, float targetHeight)
{
  return ZoomOnly(width, height, targetWidth, targetHeight, zoom) && !manual;
}
bool ExternalSkipsMinorUpscaling(int method) { return method == EXTERNAL_FIRST; }
std::optional<int> folder;
std::optional<int> RuleMethod(unsigned width, unsigned height)
{
  if (byFolder) return folder;
  return width >= 1920 || height >= 1080 ? selected : selectedBelow;
}
int Select(int method, int kodi) { return method == -1 ? kodi : method; }
int Get(ESCALINGMETHOD kodi) { return Select(fallback, kodi); }
bool Enlarges(float fromW, float fromH, float toW, float toH)
{
  return toW > fromW || toH > fromH;
}
bool UsesShaderHooks(int method)
{
  return method == VS_SCALINGMETHOD_FSRCNNX || method == VS_SCALINGMETHOD_ANIME4K || UsesExternalHooks(method);
}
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
    assert(OutputScalingMethod(layer, scaled).first == preset);
    assert(OutputScalingMethod(layer, unscaled).first ==
           VS_SCALINGMETHOD_LINEAR);
  }
  dvbridge_geometry below{1280,720,{0,0,1280,720}, {0,0,3840,2160}};
  assert(OutputScalingMethod(layer, below).first == VS_SCALINGMETHOD_FSR1_RCAS);
  for (const int external : {EXTERNAL_FIRST, EXTERNAL_LAST})
  {
    selected=selectedBelow=external;
    assert(OutputScalingMethod(layer, scaled).first == external);
    assert(OutputScalingMethod(layer, below).first == external);
    assert(OutputScalingMethod(layer, unscaled).first == VS_SCALINGMETHOD_LINEAR);
  }
  // Same cropped picture in native UHD and in a genuine 1080p to UHD upscale.
  dvbridge_geometry crop{3840,2160,{498,280,3342,1880}, {0,0,3840,2160}};
  dvbridge_geometry hdCrop{1920,1080,{249,140,1671,940}, {0,0,3840,2160}};
  for (int automatic : {EXTERNAL_FIRST, EXTERNAL_LAST, int(VS_SCALINGMETHOD_FSRCNNX)})
  {
    selected = automatic;
    zoom = 1.35f;
    assert((OutputScalingMethod(layer, crop) == std::pair{VS_SCALINGMETHOD_LINEAR, VS_SCALINGMETHOD_MAX}));
    assert(OutputScalingMethod(layer, hdCrop).first == automatic);
    manual = true;
    assert(OutputScalingMethod(layer, crop).first == automatic);
    manual = false;
    zoom = 1.0f;
    assert(OutputScalingMethod(layer, crop).first == automatic);
  }
  auto minor = scaled;
  minor.placement[2] = 1924;
  minor.placement[3] = 1084;
  selected = EXTERNAL_FIRST;
  assert(OutputScalingMethod(layer, minor).first == VS_SCALINGMETHOD_LINEAR);
  selected = EXTERNAL_LAST;
  assert(OutputScalingMethod(layer, minor).first == EXTERNAL_LAST);
  selected = VS_SCALINGMETHOD_AUTO;
  assert(OutputScalingMethod(layer, scaled).first ==
         VS_SCALINGMETHOD_LANCZOS3);

  byFolder = true;
  folder = VS_SCALINGMETHOD_ANIME4K_HQ;
  fallback = VS_SCALINGMETHOD_AUTO;
  assert((OutputScalingMethod(layer, scaled) ==
          std::pair{VS_SCALINGMETHOD_ANIME4K_HQ, VS_SCALINGMETHOD_LANCZOS3}));
  assert((OutputScalingMethod(layer, below) ==
          std::pair{VS_SCALINGMETHOD_ANIME4K_HQ, VS_SCALINGMETHOD_LANCZOS3}));
  fallback = VS_SCALINGMETHOD_FSR1_RCAS;
  assert((OutputScalingMethod(layer, unscaled) ==
          std::pair{VS_SCALINGMETHOD_LINEAR, VS_SCALINGMETHOD_MAX}));
  folder = -1;
  assert((OutputScalingMethod(layer, below) ==
          std::pair{VS_SCALINGMETHOD_LINEAR, VS_SCALINGMETHOD_FSR1_RCAS}));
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
