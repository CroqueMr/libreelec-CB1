"""Run the selection and curve operations from the packaged Kodi sources."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET


def section(text, first, last):
    return text[text.index(first):text.index(last, text.index(first))]


class DtmSessionTest(unittest.TestCase):
    def test_quick_switch_updates_profile_availability_without_changing_page(self):
        native = os.environ.get("KODI_NATIVE_SOURCE_TREE")
        if not native:
            self.skipTest("requires unpacked and patched Kodi")
        kodi = Path(native) / "xbmc"
        dialog = (kodi / "dialogs/GUIDialogSelect.cpp").read_text()
        move = section(dialog, "void CGUIDialogSelect::FrameMove()", "  const int received")
        navigate = section(dialog, "bool CGUIDialogSelect::CanSwitchPlaybackProfiles()",
                           "void CGUIDialogSelect::FrameMove()")
        action = section(dialog, "bool CGUIDialogSelect::OnAction(",
                         "\n#ifdef HAVE_DVBRIDGE\nbool CGUIDialogSelect::CanSwitchPlaybackProfiles()")
        program = r"""
#include "dialogs/DVPlaybackCurveMenu.h"
#include <cassert>
#include <functional>
#include <memory>
#include <string_view>

using CB1::ToneCurves::QuickSwitchPage;
namespace DVBRIDGE {
bool tweaks = true;
bool ProcessingTweaksEnabled() { return tweaks; }
}
struct CAction { int id; int GetID() const { return id; } };
struct Property { bool value; bool asBoolean() const { return value; } };
struct Item {
  bool available{}, pending{};
  Property GetProperty(std::string_view key) const {
    return {key == "CB1.HasCurves" ? available : pending};
  }
};
struct Items {
  Item rows[2];
  int Size() const { return 2; }
  bool IsEmpty() const { return false; }
  const Item* Get(int row) const { return &rows[row]; }
};
struct CGUIDialogBoxBase {
  bool OnAction(const CAction&) { return false; }
  void FrameMove() {}
};
struct CGUIDialogSelect : CGUIDialogBoxBase {
  std::unique_ptr<Items> m_vecList{std::make_unique<Items>()}, m_cb1OtherItems;
  struct { int row{}; int GetSelectedItem() const { return row; } } m_viewControl;
  std::unique_ptr<Items> m_audioCircuits;
  int m_audioFocus{};
  bool audioAvailable{}, switchTabs{true};
  int audioRefreshes{};
  void ShowPlaybackAudio(bool show) {
    if (show) {
      m_audioFocus = m_viewControl.row;
      m_audioCircuits = std::move(m_vecList);
      m_vecList = std::make_unique<Items>();
      m_viewControl.row = 0;
    } else {
      m_vecList = std::move(m_audioCircuits);
      m_viewControl.row = m_audioFocus;
    }
  }
  void RefreshPlaybackAudio() { ++audioRefreshes; }
  int m_cb1OtherFocus{}, m_playbackFocus{-1};
  bool m_bConfirmed{}, closed{}, profilesVisible{}, m_cb1ShowingUpscalers{};
  bool HasPlaybackUpscalers() const { return bool(m_cb1OtherItems); }
  void SwitchPlaybackPage(bool upscalers) {
    if (m_cb1ShowingUpscalers == upscalers)
      return;
    std::swap(m_viewControl.row, m_cb1OtherFocus);
    m_vecList.swap(m_cb1OtherItems);
    m_cb1ShowingUpscalers = upscalers;
  }
  QuickSwitchPage m_playbackPage{QuickSwitchPage::None};
  std::function<int()> m_playbackReceipt;
  std::function<bool(Items&)> m_playbackRefresh;
  Property GetProperty(std::string_view key) const {
    return {key == "CB1.PlaybackModes" || (key == "CB1.SwitchTabs" && switchTabs) ||
            (key == "CB1.SwitchHasAudio" && audioAvailable) ||
            (key == "CB1.SwitchProfiles" && profilesVisible)};
  }
  void SetProperty(std::string_view key, bool value) {
    assert(key == "CB1.SwitchProfiles");
    profilesVisible = value;
  }
  void Close(bool) { closed = true; }
  bool OnAction(const CAction& action);
  bool CanSwitchPlaybackProfiles() const;
  bool NavigatePlaybackModes(int action);
  void FrameMove();
};
""" + action + navigate + move + r"""
}
int main()
{
  for (bool moveFocus : {false, true})
  {
    CGUIDialogSelect menu;
    menu.m_vecList->rows[0].pending = true;
    bool ready = false;
    menu.m_playbackRefresh = [&](Items& list) {
      list.rows[0].available = ready;
      return ready;
    };
    assert(!menu.OnAction({ACTION_MOVE_RIGHT}));
    menu.FrameMove();
    assert(!menu.closed && !menu.profilesVisible);
    if (moveFocus)
      menu.m_viewControl.row = 1;
    ready = true;
    menu.FrameMove();
    assert(!menu.closed && menu.profilesVisible == !moveFocus);
    assert(menu.OnAction({ACTION_MOVE_RIGHT}) == !moveFocus);
    assert(menu.closed == !moveFocus);
    if (!moveFocus)
      assert(menu.m_playbackFocus == 0 && menu.m_playbackPage == QuickSwitchPage::Curves);
  }
  CGUIDialogSelect audio;
  audio.audioAvailable = true;
  audio.m_viewControl.row = 1;
  audio.m_vecList->rows[1].available = true;
  assert(audio.OnAction({ACTION_MOVE_LEFT}) && audio.m_audioCircuits);
  audio.FrameMove();
  assert(audio.audioRefreshes == 1 && audio.profilesVisible);
  assert(audio.OnAction({ACTION_MOVE_RIGHT}) && !audio.m_audioCircuits);
  assert(audio.m_viewControl.row == 1 && audio.CanSwitchPlaybackProfiles());
  CGUIDialogSelect music;
  music.switchTabs = false;
  music.audioAvailable = true;
  music.ShowPlaybackAudio(true);
  for (int action : {ACTION_MOVE_LEFT, ACTION_MOVE_RIGHT})
  {
    assert(!music.OnAction({action}));
    assert(music.m_audioCircuits && !music.closed);
  }
  music.FrameMove();
  assert(music.audioRefreshes == 1 && !music.profilesVisible);
  CGUIDialogSelect rejected;
  rejected.m_playbackRefresh = [](Items&) { return false; };
  assert(!rejected.OnAction({ACTION_MOVE_RIGHT}));
  CGUIDialogSelect combined;
  combined.m_cb1OtherItems = std::make_unique<Items>();
  combined.m_vecList->rows[0].available = true;
  int refreshes = 0;
  combined.m_playbackRefresh = [&](Items&) { ++refreshes; return false; };
  assert(combined.OnAction({ACTION_MOVE_LEFT}) && combined.m_cb1ShowingUpscalers && !combined.closed);
  combined.FrameMove();
  assert(refreshes==0);
  assert(combined.OnAction({ACTION_MOVE_RIGHT}) && !combined.m_cb1ShowingUpscalers && !combined.closed);
  combined.FrameMove();
  assert(refreshes==1);
  assert(combined.OnAction({ACTION_MOVE_RIGHT}) && combined.closed &&
         combined.m_playbackPage==QuickSwitchPage::Curves);
  CGUIDialogSelect ordinary;
  ordinary.m_cb1OtherItems = std::make_unique<Items>();
  ordinary.m_vecList->rows[0].available = true;
  DVBRIDGE::tweaks = false;
  ordinary.FrameMove();
  assert(!ordinary.profilesVisible);
  assert(ordinary.OnAction({ACTION_MOVE_RIGHT}) && ordinary.m_cb1ShowingUpscalers && !ordinary.closed);
  assert(ordinary.OnAction({ACTION_MOVE_RIGHT}) && !ordinary.m_cb1ShowingUpscalers && !ordinary.closed);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "quick-switch"
            subprocess.run(
                ["g++", "-DHAVE_DVBRIDGE", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 "-I", str(kodi), "-x", "c++", "-", "-o", str(binary)],
                input=program, text=True, check=True,
            )
            ran = subprocess.run([str(binary)], text=True, capture_output=True)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_lldv_depth_refusal_resumes_the_last_confirmed_format(self):
        native = os.environ.get("KODI_NATIVE_SOURCE_TREE")
        if not native:
            self.skipTest("requires unpacked and patched Kodi")
        kodi = Path(native) / "xbmc"
        settings = (kodi / "cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h").read_text()
        window = (kodi / "windowing/gbm/WinSystemGbmGLESContext.cpp").read_text()
        defs = section(settings, "inline std::atomic_bool processingTweaksEnabled", "inline std::atomic<OutputMode> playbackMode")
        defs += section(settings, "struct OutputSelectors\n", "// Caller holds OutputSettingsMutex; no selector-setting callbacks take this lock.")
        recovery = section(window, "bool CWinSystemGbmGLESContext::RecoverPlayerLedSwitch()",
                           "bool CWinSystemGbmGLESContext::ValidatePlayerLedSwitch(") if (
            "bool CWinSystemGbmGLESContext::RecoverPlayerLedSwitch()" in window
        ) else "bool CWinSystemGbmGLESContext::RecoverPlayerLedSwitch() { return false; }"
        program = r"""
#include "utils/DVBridgeLldv.h"
#include "cores/VideoPlayer/DVDCodecs/Video/DVOutputTransport.h"
#include "cores/VideoPlayer/CB1StudioLiveEdit.h"
#include <atomic>
#include <cstdio>
#include <memory>
#include <mutex>
#include <optional>
#include <string_view>

namespace DVBRIDGE {
enum class HDR10SourceMode { Native };
enum class HLGSourceMode { Native };
enum class SDRSourceMode { Native };
using CurveChoices = std::array<uint64_t, 8>;
FIXED_TONE_PEAK
struct OutputPreferences {
    OutputMode output{};
    OutputTransport transport{};
    HDR10SourceMode hdr10Source{}, hdr10PlusSource{};
    HLGSourceMode hlgSource{};
    SDRSourceMode sdrSource{};
    int method{}, lldvFormat{};
    uint64_t revision{1};
    bool hdr10TransportFallback{}, processingTweaks{true};
    CurveChoices curveChoices{};
};
std::mutex& OutputSettingsMutex() { static std::mutex lock; return lock; }
""" + defs + r"""
int savedFormat;
OutputPreferences FrameOutputSettings()
{
    OutputPreferences preferences;
    preferences.lldvFormat = savedFormat;
    activeOutputSelectors->Apply(preferences);
    return preferences;
}
}

struct CDRMAtomic
{
    bool pending{true};
    void SetDVActivationPending(bool value) { pending = value; }
};
struct CWinSystemGbmGLESContext
{
    bool m_dvResumePlayerLed{true}, m_dvStopPending{}, m_dvRecoveryPending{true};
    bool m_dvSuperseded{true}, m_dvActivating{true};
    std::optional<DVBRIDGE::LldvTransport> m_confirmedPlayerLedTransport;
    DVBRIDGE::LldvConnectorStatus caps;
    auto GetLldvConnectorStatus() const { return caps; }
    struct State { bool Captured() const { return true; } } m_dvState;
    struct Bridge { bool PlayerLed() const { return true; } } bridge, *m_dvBridge{&bridge};
    std::shared_ptr<CDRMAtomic> m_DRM{std::make_shared<CDRMAtomic>()};
    bool RecoverPlayerLedSwitch();
};
""" + recovery + r"""

// Model the setting store when the format has no per-playback selector.
template<class Selectors>
static void choose(Selectors& active, int& saved, int format)
{
    if constexpr (requires { active.lldvFormat = format; })
        active.lldvFormat = format;
    else
        saved = format;
}

int main()
{
    using namespace DVBRIDGE;
    LldvConnectorStatus caps;
    caps.connectorId = 42;
    caps.edidGeneration = 8;
    caps.currentTiming = true;
    caps.rgb10Scanout = caps.rgb16Scanout = true;
    caps.display.status = LldvEdidStatus::Ready;
    caps.sink.status = DV_EDID_STANDARD;
    caps.sink.lldv_422 = caps.sink.lldv_422_12 = true;
    caps.driverFormats = LLDV_422;
    bool passed = true;
    for (const auto original : {LldvFormat::Y422_10, LldvFormat::Y422_12})
    {
        const auto destination = original == LldvFormat::Y422_10 ?
            LldvFormat::Y422_12 : LldvFormat::Y422_10;
        for (const auto fault : {"TEST_ONLY", "COMMIT", "READBACK"})
        {
            const auto failure = std::string_view(fault);
            savedFormat = int(original);
            auto& active = activeOutputSelectors.emplace();
            active.output = OutputMode::PlayerLed;
            choose(active, savedFormat, int(original));
            const auto request = [&] {
                return SelectLldvTransport(caps, FrameOutputSettings().lldvFormat);
            };
            caps.currentRejected = 0;
            const auto before = request();
            BeginCurveSwitch(5);
            choose(active, savedFormat, int(destination));
            ArmCurveSwitch(80);
            const auto candidate = request();
            if (candidate.format != destination || !candidate.connectorId) return 2;
            auto scanout = before;
            if (failure == "TEST_ONLY") caps.currentRejected = LldvTransportBit(candidate);
            if (failure == "READBACK") scanout = candidate;
            if (FinishCurveSwitch(5, 79, true) || !FinishCurveSwitch(5, 80, false)) return 3;
            const auto restored = request();
            CWinSystemGbmGLESContext window;
            window.caps = caps;
            window.m_confirmedPlayerLedTransport = before;
            if (restored != before || savedFormat != int(original) || !window.RecoverPlayerLedSwitch())
            {
                std::printf("refused %d -> %d (%s): previous format %d, next format %d, saved %d\n",
                            int(original), int(destination), fault,
                            int(before.format), int(restored.format), savedFormat);
                passed = false;
                continue;
            }
            if (window.m_dvRecoveryPending || window.m_DRM->pending) return 4;
            // Model the next three accepted atomic pages with the restored selection.
            for (const int pts : {104, 108, 112})
            {
                const auto next = request();
                if (!next.connectorId) return 5;
                scanout = next;
                if (scanout != before || pts <= 100) return 6;
            }
            window.m_dvResumePlayerLed = true;
            ++window.caps.edidGeneration;
            if (window.RecoverPlayerLedSwitch()) return 7;
        }
    }
    return passed ? 0 : 1;
}
"""
        from test_native_video_source import fixed_tone_peak

        program = program.replace("FIXED_TONE_PEAK", fixed_tone_peak(settings))
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "lldv-switch"
            subprocess.run(
                ["g++", "-std=c++20", "-Wall", "-Wextra", "-Werror", "-I", str(kodi),
                 "-x", "c++", "-", "-o", str(binary)],
                input=program, text=True, check=True,
            )
            ran = subprocess.run([str(binary)], text=True, capture_output=True)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_dynamic_sources_keep_their_own_conversion(self):
        native = os.environ.get("KODI_NATIVE_SOURCE_TREE")
        if not native:
            self.skipTest("requires unpacked and patched Kodi")
        source = Path(native)
        window = (source / "xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp").read_text()
        admission = section(window, "static bool AcceptsBaseToneCurve(", "static_assert(")
        program = r"""
#include <cassert>
enum class StreamHdrType {
  HDR_TYPE_NONE, HDR_TYPE_HDR10, HDR_TYPE_HDR10PLUS, HDR_TYPE_HLG, HDR_TYPE_DOLBYVISION
};
struct VideoPicture {
  StreamHdrType hdrType;
  struct { unsigned profile; } doviSourceInfo;
};
namespace DVBRIDGE {
struct OutputCapabilities {bool isDV{},isHLG{},hdr10PlusSource{};};
}
""" + admission + r"""
int main()
{
  using enum StreamHdrType;
  assert(AcceptsBaseToneCurve({HDR_TYPE_NONE, {0}}, {}));
  assert(AcceptsBaseToneCurve({HDR_TYPE_HDR10, {0}}, {}));
  assert(!AcceptsBaseToneCurve({HDR_TYPE_HDR10PLUS, {0}}, {}));
  assert(!AcceptsBaseToneCurve({HDR_TYPE_HLG, {0}}, {}));
  assert(!AcceptsBaseToneCurve({HDR_TYPE_DOLBYVISION, {5}}, {}));
  assert(!AcceptsBaseToneCurve({HDR_TYPE_HDR10, {8}}, {}));
  assert(!AcceptsBaseToneCurve({HDR_TYPE_HDR10, {0}}, {.hdr10PlusSource=true}));
}
"""
        with tempfile.TemporaryDirectory() as temporary:
            binary = Path(temporary) / "admission"
            subprocess.run(
                ["g++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 "-x", "c++", "-", "-o", str(binary)],
                input=program, text=True, check=True,
            )
            subprocess.run([str(binary)], check=True)
        settings = ET.parse(source / "system/settings/settings.xml")
        for family, expected in {
            "hdr10": ["1", "2", "0", "4", "9"],
            "hdr10plus": ["3", "5", "0", "4", "10"],
            "hlg": ["1", "0", "2", "11"],
        }.items():
            entries = settings.findall(
                f".//setting[@id='dvbridge.{family}source']/constraints/options/option"
            )
            self.assertEqual([option.text for option in entries], expected)

    def test_native_switch_transaction_and_calibration(self):
        native = os.environ.get("KODI_NATIVE_SOURCE_TREE")
        if not native:
            self.skipTest("requires unpacked and patched Kodi")
        player = Path(native) / "xbmc/cores/VideoPlayer"
        settings = (player / "DVDCodecs/Video/DVOutputSettings.h").read_text()
        runtime = (player / "CB1ToneCurveRuntime.h").read_text()
        defs = section(settings, "inline std::atomic_bool processingTweaksEnabled", "inline std::atomic<OutputMode> playbackMode")
        defs += section(settings, "struct OutputSelectors\n", "// Caller holds OutputSettingsMutex; no selector-setting callbacks take this lock.")
        render_route = section(runtime, "inline Route RenderRoute(", "inline std::optional<CurveCircuit> GeneratedDVCircuit(")
        processing = section(runtime, "inline Processing::Capabilities ProcessingCapabilities(", "inline CB1::Processing::Config BaseCurveConfig(")
        apply_points = section(runtime, "inline bool ApplyCurvePoints(", "// The editor may")
        program = r"""
#include "CB1ToneCurveChoices.h"
#include "DVDCodecs/Video/DVOutputTransport.h"
#include "CB1StudioLiveEdit.h"
#include "CB1ProcessingConfig.h"
#include "CB1AdvancedTone.h"

#include <atomic>
#include <cassert>
#include <mutex>
#include <optional>

namespace DVBRIDGE {
enum class HDR10SourceMode { Native, HDR10 };
enum class HLGSourceMode { Native };
enum class SDRSourceMode { Native };
using CurveChoices = std::array<uint64_t, 8>;
FIXED_TONE_PEAK
struct OutputPreferences {
    OutputMode output{};
    OutputTransport transport{};
    HDR10SourceMode hdr10Source{}, hdr10PlusSource{};
    HLGSourceMode hlgSource{};
    SDRSourceMode sdrSource{};
    int method{};
    uint64_t revision{1};
    int lldvFormat{};
    bool hdr10TransportFallback{}, processingTweaks{true};
    CurveChoices curveChoices{};
};
std::mutex& OutputSettingsMutex() { static std::mutex lock; return lock; }
""" + defs + r"""
}
namespace CB1::ToneCurves {
""" + render_route + processing + apply_points + r"""
}
int main()
{
    using namespace DVBRIDGE;
    using namespace CB1::ToneCurves;
    activeOutputSelectors.emplace();
    activeOutputSelectors->curveChoices[3] = 11;
    {
        std::lock_guard lock(OutputSettingsMutex());
        BeginCurveSwitch(5, 33, 4);
        activeOutputSelectors->curveChoices[3] = 22;
        activeOutputSelectors->method = 1;
        ArmCurveSwitch(16);
        BeginCurveSwitch(5, 33, 4);
        activeOutputSelectors->curveChoices[3] = 33;
        ArmCurveSwitch(17);
    }
    assert(AwaitingCurveSwitch(17));
    assert(!CurveSwitchMatches(4, 17, 33, 4));
    assert(!CurveSwitchMatches(5, 17, 33, 3));
    assert(!CurveSwitchMatches(5, 17, 0, 0));
    assert(CurveSwitchMatches(6, 17, 33, 4));
    assert(!FinishCurveSwitch(5, 16, true));
    assert(!FinishCurveSwitch(4, 17, true));
    assert(FinishCurveSwitch(5, 17, false));
    assert(activeOutputSelectors->curveChoices[3] == 11 && activeOutputSelectors->method == 0);

    // A deferred default may exceed the current basic HDR10 target. Only an
    // inherited assignment can downgrade its expected receipt to None.
    {
        std::lock_guard lock(OutputSettingsMutex());
        activeOutputSelectors->curveChoices[5] = 33;
        BeginCurveSwitch(5, 33, 0, false, 0, 0, true);
        ArmCurveSwitch(171);
    }
    assert(!PermitInheritedCurveRefusal(4,171,33));
    assert(!PermitInheritedCurveRefusal(5,170,33));
    assert(!PermitInheritedCurveRefusal(5,171,22));
    assert(!CurveSwitchMatches(5,171,0,0));
    assert(PermitInheritedCurveRefusal(5,171,33));
    assert(CurveSwitchMatches(5,171,0,0));
    assert(FinishCurveSwitch(5,171,true));
    assert(activeOutputSelectors->curveChoices[5] == 33);
    {
        std::lock_guard lock(OutputSettingsMutex());
        BeginCurveSwitch(5, 33, 4);
        ArmCurveSwitch(172);
    }
    assert(!PermitInheritedCurveRefusal(5,172,33));
    assert(!CurveSwitchMatches(5,172,0,0));
    assert(FinishCurveSwitch(5,172,false));
    {
        std::lock_guard lock(OutputSettingsMutex());
        BeginCurveSwitch(5, 0);
        activeOutputSelectors->curveChoices[3] = 0;
        ArmCurveSwitch(18);
    }
    assert(CurveSwitchMatches(5, 18, 0, 0));
    assert(FinishCurveSwitch(5, 18, true));
    assert(activeOutputSelectors->curveChoices[3] == 0 && !pendingCurveSwitch);
    {
        std::lock_guard lock(OutputSettingsMutex());
        BeginCurveSwitch(6, 44, 2);
        ArmCurveSwitch(19);
        CancelCurveSwitch(); // User chose the native circuit before the receipt.
    }
    assert(!AwaitingCurveSwitch(19) && !FinishCurveSwitch(6, 19, false));
    activeOutputSelectors->lldvFormat = 1;
    {
        std::lock_guard lock(OutputSettingsMutex());
        BeginCurveSwitch(6, 0, 0, true, 42, 7);
        activeOutputSelectors->lldvFormat = 2;
        ArmCurveSwitch(20);
        BeginCurveSwitch(7, 0, 0, true, 42, 7);
        ArmCurveSwitch(21);
    }
    assert(LldvSwitchMatches(21, 42, 7));
    assert(!LldvSwitchMatches(21, 42, 8) && !LldvSwitchMatches(21, 43, 7));
    assert(!FinishCurveSwitch(6, 21, false) && !FinishCurveSwitch(7, 20, true));
    assert(FinishCurveSwitch(7, 21, false));
    assert(activeOutputSelectors->lldvFormat == 1 && !confirmedLldvDefault);
    {
        std::lock_guard lock(OutputSettingsMutex());
        BeginCurveSwitch(7, 0, 0, true);
        activeOutputSelectors->lldvFormat = 2;
        ArmCurveSwitch(22);
        CancelLldvDefaultSave();
    }
    bool saveDefault = false;
    assert(FinishCurveSwitch(8, 22, true, &saveDefault));
    assert(activeOutputSelectors->lldvFormat == 2 && !saveDefault && !confirmedLldvDefault);
    {
        std::lock_guard lock(OutputSettingsMutex());
        BeginCurveSwitch(8, 0, 0, true);
        activeOutputSelectors->lldvFormat = 1;
        ArmCurveSwitch(23);
    }
    assert(FinishCurveSwitch(8, 23, true, &saveDefault));
    assert(saveDefault && confirmedLldvDefault == 1);
    // Same connector/EDID is not sufficient to acknowledge a switch to a
    // specific packed transport. A superseded request must not carry that key.
    {
        std::lock_guard lock(OutputSettingsMutex());
        BeginCurveSwitch(8,42,7,false,17,11,false,CurveRecipe::Unspecified,32);
        ArmCurveSwitch(24);
    }
    assert(LldvSwitchMatches(24,17,11,32));
    assert(!LldvSwitchMatches(24,17,11,64));
    assert(!LldvSwitchMatches(24,17,12,32));
    assert(!LldvSwitchMatches(24,17,11));
    assert(!CurveSwitchMatches(7,24,42,7));
    {
        std::lock_guard lock(OutputSettingsMutex());
        BeginCurveSwitch(8,0,0);
        ArmCurveSwitch(25);
    }
    assert(LldvSwitchMatches(25,18,12,64));
    assert(FinishCurveSwitch(8,25,false));

    // Incompatible inherited profile is allowed to fall back to the raw
    // circuit without replacing the persisted choice or bypassing its link.
    {
        std::lock_guard lock(OutputSettingsMutex());
        activeOutputSelectors->curveChoices[5]=42;
        BeginCurveSwitch(8,42,0,false,17,11,true,CurveRecipe::Unspecified,32);
        ArmCurveSwitch(26);
    }
    assert(PermitInheritedCurveRefusal(8,26,42));
    assert(CurveSwitchMatches(8,26,0,0));
    assert(!LldvSwitchMatches(26,17,12,32));
    assert(LldvSwitchMatches(26,17,11,32));
    assert(FinishCurveSwitch(8,26,true));
    assert(activeOutputSelectors->curveChoices[5]==42);

    // A Studio A/B update changes the selection before the prior presented
    // picture retires. Transport stability must not be confused with the
    // new selection receipt.
    studioEdit.SetAccess(true);
    studioLldvTarget={17,11,32};
    const auto now=CB1::Studio::LiveEdit::Clock::now();
    assert(studioEdit.Begin(500,studioOwnerEpoch,8,5,0,0,std::make_shared<Curve>(),now));
    studioFrameRevision.store(500);
    assert(studioEdit.Compare(500,1,501,false,now));
    assert(LldvSwitchMatches(500,17,11,32));
    assert(!studioEdit.Presented(8,1,500,0,0,1) && !studioEdit.presented);
    assert(!LldvSwitchMatches(500,17,12,32));
    assert(studioEdit.Active());
    studioFrameRevision.store(501);
    assert(LldvSwitchMatches(501,17,11,32));
    assert(studioEdit.Presented(8,1,501,0,0,2));
    assert(studioEdit.Restore(500,2,502,now));
    studioFrameRevision.store(502);
    assert(studioEdit.Presented(8,1,502,0,0,3));
    assert(!studioEdit.Active());
    // The accepted original can still be in the physical page pipeline.
    assert(LldvSwitchMatches(502,17,11,32));
    assert(!studioEdit.Presented(8,1,502,0,0,4));
    assert(!LldvSwitchMatches(502,17,11,64));
    assert(studioEdit.Begin(600,studioOwnerEpoch,8,5,0,0,std::make_shared<Curve>(),now));
    studioFrameRevision.store(600);
    assert(!LldvSwitchMatches(600,17,11,64));
    assert(!studioEdit.Active());
    assert(studioEdit.Begin(601,studioOwnerEpoch,8,5,0,0,std::make_shared<Curve>(),now));
    studioFrameRevision.store(601);
    assert(studioEdit.SetAccess(false));
    assert(!studioEdit.Frame().profile && !studioEdit.FreezeSave(601,0).profile);
    assert(LldvSwitchMatches(601,17,11,32));
    assert(!studioEdit.Presented(8,1,601,0,601,5));
    studioFrameRevision.store(0);
    studioLldvTarget={};

    Curve curve;
    curve.id = 19;
    curve.revision = 4;
    curve.route = Route::HdrToHdr10;
    curve.targetNits = 1000;
    curve.blackNits = .005f;
    curve.gamut = 1;
    curve.points = {{0,0}, {50, 25}, {10000, 1000}};
    CB1::Processing::Config first{};
    first.revision = 14;
    first.source_hdr = first.output_hdr10 = true;
    first.target_nits = 1200;
    first.sdr_white_nits = 203;
    first.black_nits = .03f;
    first.sdr_gamma = 2.4f;
    first.gamut = DVBRIDGE_GAMUT_BT2020;
    auto second = first;
    second.target_nits = 2300;
    second.gamut = DVBRIDGE_GAMUT_P3_D65;
    assert(ApplyCurvePoints(first, curve, false));
    assert(first.target_nits == 1200 && first.black_nits == .03f && first.gamut == 3);
    assert(ApplyCurvePoints(first, curve, true) && first.num_points == 3);
    assert(first.target_nits == 1200 && first.black_nits == .03f && first.gamut == 3);
    assert(ApplyCurvePoints(second, curve, true) && second.num_points == 3 &&
           second.target_nits == 2300 && second.gamut == 2);
    assert(second.points[1].output_nits == 25 && second.profile_id == 19 && second.profile_revision == 4);
    auto tooDark = first;
    tooDark.target_nits = 700;
    assert(!ApplyCurvePoints(tooDark, curve, true) && tooDark.num_points == 0);
    assert(!dvbridge_curve_active(&tooDark));

    using namespace CB1::Processing;
    Curve optional;
    optional.id = 33;
    optional.revision = 8;
    optional.route = Route::HdrToHdr10;
    optional.targetNits = 1200;
    optional.curveEnabled = false;
    assert(!SupportsProcessing(CurveCircuit::Hdr10Rendering, optional));
    assert(!ApplyCurvePoints(first, optional, true) && !dvbridge_curve_active(&first));
    assert(!first.profile_id && !first.processing.mask && !first.lutOwner);

    assert(optional.tweaks.Set(Tweak::Exposure, 1.25f));
    const auto exposure = static_cast<size_t>(Tweak::Exposure);
    assert(ApplyCurvePoints(first, optional, false) && !dvbridge_curve_active(&first));
    first.revision = 81; // Runtime generation is distinct from the saved revision.
    assert(ApplyCurvePoints(first, optional, true) && dvbridge_curve_active(&first));
    assert(first.num_points == 0 && first.processing.mask == (uint64_t{1} << exposure));
    assert(first.processing.values[exposure] == 1.25f);
    assert(first.profile_id == 33 && first.profile_revision == 8);
    assert(first.processing.profile_id == 33 && first.processing.profile_revision == 81);
    first.revision = 82;
    assert(ApplyCurvePoints(first, optional, true) && first.processing.profile_revision == 82);
    assert(first.profile_revision == 8);
    for (auto circuit : {CurveCircuit::Hdr10Native, CurveCircuit::DvToDvReference,
                         CurveCircuit::DvToDvMaster, CurveCircuit::DvToLldv})
    {
      assert(ApplyCurvePoints(first, optional, true, circuit));
      assert(dvbridge_curve_active(&first) && first.profile_id == 33 && !first.lutOwner);
      assert(first.processing.profile_id == 33 && first.processing.profile_revision == 82);
    }
    assert(!ApplyCurvePoints(first, optional, true, static_cast<CurveCircuit>(CIRCUITS.size())));
    assert(!dvbridge_curve_active(&first) && !first.profile_id && !first.lutOwner);

    // Authored peak distinct from carrier and invalid profile rollback.
    Curve quick = optional;
    quick.targetNits=1000;
    quick.tweaks={};
    quick.advanced=AdvancedSettings{};
    quick.advanced->referenceWhiteNits=203;
    quick.advanced->highlightPreset=HighlightPreset::Soft;
    quick.advanced->highlightStrength=.7f;
    first.target_nits=10000;
    assert(ApplyCurvePoints(first,quick,true,CurveCircuit::Hdr10Native));
    assert(first.processing.quick.peak_nits==1000 && first.processing.quick.domain_nits==10000);
    first.lldvPrimaries={.68,.32,.25,.70,.15,.05};
    assert(ApplyCurvePoints(first,quick,true,CurveCircuit::DvToLldv));
    first.lldvPrimaries={};
    assert(ApplyCurvePoints(first,quick,true,CurveCircuit::DvToHdr10Calibrated));
    assert(first.profile_id && dvbridge_curve_active(&first));
    quick.advanced->shadowPreset=ShadowPreset::Open;
    quick.advanced->shadowStrength=.5f;
    quick.advanced->shadowRelative=false;
    quick.advanced->shadowTransition=250;
    assert(quick.tweaks.Set(Tweak::RedGain,.75f));
    assert(ValidProfile(quick));
    assert(!ApplyCurvePoints(first,quick,true,CurveCircuit::Hdr10Native));
    assert(!first.profile_id && !first.processing.mask && !dvbridge_curve_active(&first));
    first.target_nits=1200;

    // Exercise the actual processing capability and configuration owners for
    // every registry entry, independently of private render-path admission.
    for (const auto& entry : CIRCUITS)
    {
      const auto caps = ProcessingCapabilities(entry.circuit);
      assert(caps.curve && caps.lut && caps.advanced);
      for (const auto& descriptor : DESCRIPTORS)
        if (descriptor.id != Tweak::Mapping)
          assert(caps.tweaks.test(static_cast<size_t>(descriptor.id)));
      const bool hdrInput = entry.route == Route::HdrToHdr10 || entry.route == Route::HdrToSdr;
      const bool hdrOutput = entry.route == Route::HdrToHdr10 || entry.route == Route::SdrToHdr10;
      Curve profile;
      profile.id = 42;
      profile.revision = 7;
      profile.route = entry.route;
      profile.targetNits = entry.circuit == CurveCircuit::SdrExpansionDv ? 600 :
          hdrOutput ? 1000 : 100;
      profile.curveEnabled = false;
      assert(!SupportsProcessing(entry.circuit, profile));
      assert(profile.tweaks.Set(Tweak::Exposure, .25f));
      assert(SupportsProcessing(entry.circuit, profile));
      CB1::Processing::Config config{};
      config.revision = 90;
      config.target_nits = profile.targetNits;
      config.source_hdr = hdrInput;
      config.output_hdr10 = hdrOutput;
      config.gamut = hdrOutput ? DVBRIDGE_GAMUT_BT2020 : DVBRIDGE_GAMUT_BT709;
      assert(ApplyCurvePoints(config, profile, true, entry.circuit));
      assert(config.profile_id == 42 && config.profile_revision == 7);
      assert(config.processing.profile_id == 42 && config.processing.profile_revision == 90);
      assert(ApplyCurvePoints(config, profile, false, entry.circuit));
      assert(!dvbridge_curve_active(&config) && !config.processing.mask);
    }
    for (auto circuit : {CurveCircuit::SdrExpansionHdr10, CurveCircuit::SdrExpansionDv})
    {
      assert(!ProcessingCapabilities(circuit).tweaks.test(static_cast<size_t>(Tweak::Mapping)));
    }

      assert(ProcessingCapabilities(CurveCircuit::Hdr10Native).tweaks.test(static_cast<size_t>(Tweak::Mapping)));

    const LutContract contract{Route::HdrToHdr10, LutPrimaries::Bt2020, LutTransfer::Linear, 1200};
    std::istringstream cube("LUT_1D_SIZE 2\n0 .1 0\n1 .9 1");
    optional.lut = Lut1D::ParseCube(cube, contract);
    optional.tweaks = {}; // LUT-only profiles must remain active without a tone curve or scalar controls.
    assert(optional.lut && !optional.lut->Identity());
    const std::weak_ptr<const Lut1D> lifetime = optional.lut;
    assert(ApplyCurvePoints(first, optional, true, CurveCircuit::Hdr10Rendering));
    assert(first.processing.lut_count == 2 && first.lutOwner == optional.lut);
    assert(!first.num_points && !first.processing.mask && dvbridge_curve_active(&first));
    auto wrongTarget = first;
    wrongTarget.target_nits = 1300;
    assert(!ApplyCurvePoints(wrongTarget, optional, true) && !dvbridge_curve_active(&wrongTarget));
    assert(!wrongTarget.lutOwner);
    assert(first.processing.lut == optional.lut->Samples().front().data());
    assert(first.processing.lut_min[0] == 0 && first.processing.lut_max[2] == 1);
    auto queued = first;
    auto retained = std::move(queued);
    first = {};
    optional.lut.reset();
    assert(!lifetime.expired() && retained.lutOwner && dvbridge_curve_active(&retained));
    assert(retained.processing.lut == retained.lutOwner->Samples().front().data());
    assert(retained.processing.lut[1] == .1f);
    assert(retained.lutOwner->Sample({1,1,1}) == (LutRGB{1,.9f,1}));
    retained = {};
    assert(lifetime.expired());

    auto raw = second;
    raw.target_nits = 1200;
    raw.gamut = DVBRIDGE_GAMUT_BT2020;
    optional.tweaks = {};
    std::istringstream identity("LUT_1D_SIZE 2\n0 0 0\n1 1 1");
    optional.lut = Lut1D::ParseCube(identity, contract);
    assert(optional.lut && optional.lut->Identity());
    assert(!SupportsProcessing(CurveCircuit::Hdr10Rendering, optional));
    assert(!ApplyCurvePoints(raw, optional, true) && !dvbridge_curve_active(&raw) && !raw.lutOwner);
    assert(optional.tweaks.Set(Tweak::Exposure, .25f));
    assert(ApplyCurvePoints(raw, optional, true) && dvbridge_curve_active(&raw));
    assert(!raw.lutOwner && !raw.processing.lut_count && !raw.processing.lut);
    optional.lut.reset();
    optional.tweaks = {};
    assert(optional.tweaks.Set(Tweak::Mapping, 1));
    assert(ApplyCurvePoints(raw, optional, true, CurveCircuit::Hdr10Rendering));
    assert(!raw.num_points && dvbridge_curve_active(&raw));
    assert(!ApplyCurvePoints(raw, optional, true, CurveCircuit::DvToHdr10) && !dvbridge_curve_active(&raw));

    assert(curve.tweaks.Set(Tweak::Mapping, 1));
    assert(!SupportsProcessing(CurveCircuit::Hdr10Rendering, curve));
    assert(!ApplyCurvePoints(raw, curve, true) && !dvbridge_curve_active(&raw));
}
"""
        from test_native_video_source import fixed_tone_peak

        program = program.replace("FIXED_TONE_PEAK", fixed_tone_peak(settings))
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "probe.cpp"
            binary = Path(tmp) / "probe"
            source.write_text(program)
            engine = Path(os.environ.get("CB1_TEST_ENGINE", str(Path(__file__).resolve().parents[2] / "CB1")))
            subprocess.run(
                ["g++", "-std=c++20", "-Wall", "-Wextra", "-Werror", "-I", str(player),
                 "-I", str(engine / "src"), str(source), "-lpcre2-8", "-ltinyxml2", "-o", str(binary)], check=True)
            subprocess.run([str(binary)], check=True)
