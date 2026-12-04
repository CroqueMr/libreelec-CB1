# SPDX-License-Identifier: MIT
"""Quick Switch applies an upscaler for the active playback only."""
import unittest
from test_ai_reentry import execute
from test_native_video_source import TREE, body


class QuickSwitchUpscalers(unittest.TestCase):
    def test_playback_lifetime_and_stale_selection(self):
        header = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/UpscalerPlaybackSelection.h").read_text()
        execute(header.replace("#pragma once", "") + r"""
#include <cassert>
using namespace KODI::VIDEO::UPSCALER;
int main()
{
  PlaybackSelection selection;
  assert(!selection.Token() && selection.Fallback() == -1);
  assert(!selection.Set(0, 23));
  auto first = selection.BeginPolicy({Rule::Same, 21, {}, {}});
  assert(selection.Set(first, 23));
  assert(selection.Fallback() == 23);
  assert(selection.Set(first, -1) && selection.Fallback() == -1);
  assert(!selection.Set(first, -2));
  auto second = selection.BeginPolicy({Rule::Same, 21, {}, {}});
  assert(first != second && selection.Fallback() == 21);
  assert(!selection.Set(first, 24));
  selection.End(first);
  assert(selection.Token() == second && selection.Set(second, 24));
  assert(selection.Fallback() == 24);
  selection.End(second);
  assert(!selection.Token() && selection.Fallback() == -1);
  assert(!selection.Set(second, 23));
}
""")

    def test_left_right_swaps_in_place_and_preserves_focus(self):
        source = (TREE / "xbmc/dialogs/GUIDialogSelect.cpp").read_text()
        action = body(source, "bool CGUIDialogSelect::OnAction(")
        page = body(source, "void CGUIDialogSelect::SwitchPlaybackPage(")
        self.assertIn("NavigatePlaybackModes(action.GetID())", action)
        profiles = body(source, "bool CGUIDialogSelect::CanSwitchPlaybackProfiles()")
        self.assertIn("!DVBRIDGE::ProcessingTweaksEnabled()", profiles)
        self.assertIn("m_cb1ShowingUpscalers ? m_cb1OtherFocus : m_viewControl.GetSelectedItem()", profiles)
        navigation = body(source, "bool CGUIDialogSelect::NavigatePlaybackModes(")
        self.assertIn("QuickSwitchNavigation(page, CanSwitchPlaybackProfiles(),", navigation)
        self.assertIn("if (!inProfiles && (next == Circuits || next == Upscalers))", navigation)
        self.assertLess(navigation.index("SwitchPlaybackPage(next == Upscalers)"),
                        navigation.index("Close(true)"))
        self.assertIn("if (m_cb1ShowingUpscalers ||", body(source, "void CGUIDialogSelect::FrameMove()"))
        self.assertIn("m_vecList.swap(m_cb1OtherItems)", page)
        self.assertIn("m_viewControl.GetSelectedItem()", page)
        self.assertIn("m_viewControl.SetSelectedItem(", page)
        self.assertNotIn("Open(", page)
        self.assertNotIn("Close(", page)
        self.assertIn("m_cb1ShowingUpscalers = false", body(source, "void CGUIDialogSelect::Reset()"))

    def test_upscaler_selection_refreshes_the_open_page(self):
        source = (TREE / "xbmc/dialogs/GUIDialogSelect.cpp").read_text()
        message = body(source, "bool CGUIDialogSelect::OnMessage(")
        click = body(message, "if (m_cb1ShowingUpscalers && m_cb1SelectUpscaler)")
        self.assertIn('item->GetProperty("CB1.UpscalerMethod")', click)
        self.assertIn("return true;", click)
        self.assertNotIn("OnSelect(", click)
        self.assertNotIn("Close(", click)

        fill = body(source, "void CGUIDialogSelect::SetPlaybackUpscalers(")
        refresh = body(fill, "if (m_cb1ShowingUpscalers)")
        self.assertIn("SetItems(items)", refresh)
        self.assertIn("m_viewControl.SetSelectedItem(focus)", refresh)
        self.assertNotIn("m_cb1SelectUpscaler =", refresh)
        self.assertNotIn("Close(", refresh)

    def test_selection_is_temporary_after_current_playback_admission(self):
        source = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        fill = body(source, "void FillPlaybackUpscalers(")
        self.assertIn("FillOptions({}, options, selectedMethod)", fill)
        self.assertIn("UpscalerUnavailable(option.value", fill)
        apply = body(source, "const auto selectUpscaler =")
        self.assertIn("PlaybackToken() != upscalerToken", apply)
        self.assertIn("SourceType() != nativeSource", apply)
        self.assertIn("UpscalerUnavailable(method", apply)
        self.assertIn("SetPlaybackMethod(upscalerToken, method)", apply)
        self.assertNotIn("SetInt(", apply)
        self.assertNotIn("Save()", apply)
        self.assertNotIn("IsAtLeast1080p", fill)
        self.assertNotIn("41520", fill)
        admission = body(source, "int UpscalerUnavailable(")
        self.assertIn("!Enlarges(", admission)
        self.assertNotIn("SupportsCB1Route(", admission)
        self.assertIn("ExternalSupportsSignal(", admission)
