"""Verify the TV-led HDMI recovery budget with the shipped GBM code."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import body

TREE = Path(os.environ["KODI_NATIVE_SOURCE_TREE"]) if "KODI_NATIVE_SOURCE_TREE" in os.environ else None


@unittest.skipUnless(TREE, "requires the prepared Kodi source")
class TVLedEdidRecovery(unittest.TestCase):
    def test_sink_identity_recovery_budget_and_deadline(self):
        with tempfile.TemporaryDirectory() as temporary:
            binary = Path(temporary) / "check"
            fixture = Path(__file__).with_name("tvled_edid_recovery.cpp")
            subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 "-I", str(TREE / "xbmc"), str(fixture), "-o", str(binary)],
                check=True,
            )
            subprocess.run([str(binary)], check=True)

    def test_both_gbm_paths_gate_admission_and_preserve_transaction_owners(self):
        for renderer in ("GL", "GLES"):
            with self.subTest(renderer=renderer):
                name = f"WinSystemGbm{renderer}Context"
                source = (TREE / "xbmc/windowing/gbm" / f"{name}.cpp").read_text()
                prepare = body(source, f"bool C{name}::PrepareDVOutputFrame(")
                setup = body(source, f"bool C{name}::SetVideoOutput(")
                recover = body(source, f"bool C{name}::RecoverDVActivation(")
                present = body(source, f"void C{name}::PresentFrame(")
                stop = body(source, f"bool C{name}::StopDVBridgePlayback(")
                self.assertLess(prepare.index("WaitForCommittedTVLedEdid("),
                                prepare.index("m_dvSelection = selection;"))
                self.assertLess(setup.index("WaitForCommittedTVLedEdid("),
                                setup.index("m_dvSelection = SelectedDVOutput("))
                self.assertIn("TrackTVLedEdid(TVLedEdidOwner(", prepare)
                self.assertIn("m_tvLedEdidRecovery.FirstPresented(", present)
                self.assertIn("if (presented && m_dvActivating", present)
                self.assertLess(recover.index("PollRejectedDVSurface()"), recover.index("PollTVLedEdid()"))
                self.assertLess(recover.index("PollTVLedEdid()"), recover.index("EndDVBridge()"))
                self.assertIn("superseded = !current;", recover)
                self.assertIn("drm->DVActivationFailures() == 1", recover)
                self.assertIn("m_tvLedEdidRecovery.Stop();", stop)
                admission = body(source, f"bool C{name}::WaitForCommittedTVLedEdid(")
                self.assertIn("GetVideoProcessingGeneration()", admission)
                self.assertIn("BeginHandoff(owner,", admission)
                self.assertIn("player->IsPausedPlayback()", admission)
                self.assertLess(admission.index("UpdatePause(owner,"), admission.index("PollTVLedEdid()"))
                self.assertIn("m_dvSelection.route != DVBRIDGE::OutputRoute::NativeDV", admission)
        source = (TREE / "xbmc/windowing/gbm/WinSystemGbm.cpp").read_text()
        refresh = body(source, "bool CWinSystemGbm::RefreshDisplayInfoForVideo(")
        self.assertIn("m_publishedEdidBlob != UINT64_MAX && !publishedBlob", refresh)
        self.assertLess(refresh.index("PublishedLoss("), refresh.index("m_displayEdid ="))
