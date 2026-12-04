# SPDX-License-Identifier: MIT
"""Every renderer uses the same upscaler selection, including the shared menu."""
import re
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET
from test_native_video_source import TREE, body

REPO = Path(__file__).resolve().parents[2]


class IndependentUpscalerContract(unittest.TestCase):
    def test_external_models_are_first_after_kodi(self):
        src = (TREE / "xbmc/settings/Settings.cpp").read_text()
        fill = body(src, "void KODI::VIDEO::UPSCALER::FillOptions(")
        values = re.search(r"methods\[\] = \{([^}]+)\}", fill, re.S)[1]
        self.assertEqual([x.strip() for x in values.split(",")][:3],
                         ["KODI_DEFAULT", "EXTERNAL_FIRST", "EXTERNAL_LAST"])

    def test_upscaler_tabs_share_the_active_underline(self):
        root = ET.parse(REPO / "projects/Generic/filesystem/usr/share/kodi/media/cb1/IncludesDVProcessInfo.xml")
        tabs = root.find(".//include[@name='CB1PlaybackModeLayout']//control[@id='9110']")
        upscalers = [tab for tab in tabs.findall(".//include[@content='CB1PlaybackTab']")
                     if tab.find("param[@name='label']").get("value") == "$LOCALIZE[41518]"]
        self.assertEqual(len(upscalers), 2)
        for tab in upscalers:
            self.assertIn("CB1.SwitchUpscalers", tab.find("param[@name='active']").get("value"))
        underline = root.find(".//include[@name='CB1PlaybackTab']//control[@type='image']")
        self.assertEqual(underline.findtext("visible"), "$PARAM[active]")
        self.assertEqual(underline.find("texture").get("colordiffuse"), "FF65E18D")

    def test_renderer_selection_not_circuit_conditioned(self):
        source = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        fit = body(source, "OutputScalingMethod(")
        self.assertNotIn("SupportsCB1Route(", fit)
        menu = body((TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text(), "int UpscalerUnavailable(")
        self.assertNotIn("DVBRIDGE_MODE_MASTER_REFERENCE", menu)

    def test_external_default_depends_on_bundle(self):
        src = (TREE / "xbmc/settings/Settings.cpp").read_text()
        defaults = body(src, "void CSettings::InitializeDefaults()")
        self.assertIn("!ExternalLabel(EXTERNAL_LAST).empty()", defaults)
        self.assertIn("{AT_LEAST_1080P, BELOW_1080P, DEFAULT_FILTER}", defaults)
        self.assertIn("SetDefault(EXTERNAL_LAST)", defaults)

    def test_external_compute_does_not_change_engine_context(self):
        src = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        context = body(src, "bool ExternalContext()")
        self.assertIn("pl_opengl_create_with_gles_compute", context)
        self.assertIn("pl_opengl_create(m_state->log, &params)", src)
        self.assertIn("BorrowTexture(gpu, image.planes[0].texture)", src)
