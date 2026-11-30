# SPDX-License-Identifier: MIT
"""Quick Switch upscaling must remain playback-scoped and use the existing renderer."""
import unittest
from test_ai_reentry import execute
from test_native_video_source import TREE, body


class QuickSwitchUpscalers(unittest.TestCase):
    def test_playback_lifetime_and_stale_selection(self):
        header = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/UpscalerPlaybackSelection.h").read_text()
        execute(header.replace("#pragma once", "") + r"""
#include <cassert>
using KODI::VIDEO::UPSCALER::PlaybackSelection;
int main()
{
  PlaybackSelection selection;
  assert(!selection.Token() && selection.Resolve(20) == 20);
  assert(!selection.Set(0, 23));
  auto first = selection.Begin();
  assert(selection.Set(first, 23));
  assert(selection.Resolve(20) == 23 && selection.Resolve(21) == 23);
  assert(selection.Set(first, -1) && selection.Resolve(20) == -1);
  assert(!selection.Set(first, -2));
  auto second = selection.Begin();
  assert(first != second && selection.Resolve(21) == 21);
  assert(!selection.Set(first, 24));
  selection.End(first);
  assert(selection.Token() == second && selection.Set(second, 24));
  assert(selection.Resolve(21) == 24);
  selection.End(second);
  assert(!selection.Token() && selection.Resolve(21) == 21);
  assert(!selection.Set(second, 23));
}
""")

    def test_left_right_swaps_in_place_and_preserves_focus(self):
        source = (TREE / "xbmc/dialogs/GUIDialogSelect.cpp").read_text()
        action = body(source, "bool CGUIDialogSelect::OnAction(")
        page = body(source, "void CGUIDialogSelect::SwitchPlaybackPage(")
        self.assertIn("ACTION_MOVE_LEFT || action.GetID() == ACTION_MOVE_RIGHT", action)
        self.assertIn("SwitchPlaybackPage(action.GetID() == ACTION_MOVE_LEFT)", action)
        self.assertIn("m_vecList.swap(m_cb1OtherItems)", page)
        self.assertIn("m_viewControl.GetSelectedItem()", page)
        self.assertIn("m_viewControl.SetSelectedItem(", page)
        self.assertNotIn("Open(", page)
        self.assertNotIn("Close(", page)
        self.assertIn("m_cb1ShowingUpscalers = false", body(source, "void CGUIDialogSelect::Reset()"))

    def test_selection_uses_current_admission_and_not_persistent_settings(self):
        source = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        fill = body(source, "void FillPlaybackUpscalers(")
        self.assertIn("FillOptions({}, options, selectedMethod)", fill)
        self.assertIn("UpscalerUnavailable(option.value", fill)
        apply = body(source, "if (!settingsMenu && upscalePage)")
        self.assertIn("PlaybackToken() != upscalerToken", apply)
        self.assertIn("SourceType() != nativeSource", apply)
        self.assertIn("UpscalerUnavailable(method", apply)
        self.assertIn("SetPlaybackMethod(upscalerToken, method)", apply)
        self.assertNotIn("SetInt(", apply)
        self.assertNotIn("Save(", apply)
        admission = body(source, "int UpscalerUnavailable(")
        self.assertIn("!Enlarges(", admission)
        self.assertNotIn("SupportsCB1Route(", admission)
        self.assertIn("ExternalSupportsSignal(", admission)
