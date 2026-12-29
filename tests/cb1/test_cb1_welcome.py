# SPDX-License-Identifier: GPL-2.0-or-later
"""The first run invitation never grants network access by itself."""

import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET


WELCOME = (Path(__file__).resolve().parents[2] /
           "projects/Generic/filesystem/usr/share/kodi/addons/service.cb1.welcome")


class Dialog:
    presses = []

    def __init__(self, *args):
        self.controls = {i: Mock() for i in range(10, 17)}
        self.setProperty = Mock()
        self.setFocusId = Mock()
        self.close = Mock()

    def getControl(self, key):
        return self.controls[key]

    def doModal(self):
        Dialog.last = self
        self.onInit()
        for key in self.presses:
            if key == "back":
                self.onAction(Mock(getId=lambda: 92))
            else:
                self.onClick(key)


class WelcomeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.wizard = self.root / "addon_data/service.libreelec.settings/oe_settings.xml"
        self.wizard.parent.mkdir(parents=True)
        self.wizard.write_text("<libreelec><settings><libreelec><wizard_completed>True</wizard_completed>"
                               "</libreelec></settings></libreelec>")
        self.marker = self.root / "addon_data/service.cb1.welcome/seen-3.0"
        self.kodi = Mock()
        self.kodi.executeJSONRPC.return_value = '{"result":{"value":0}}'
        self.kodi.getSkinDir.return_value = "skin.estuary"
        self.studio = False
        self.home = True
        self.kodi.getCondVisibility.side_effect = lambda key: self.studio if "GetBool" in key else (self.home and "Library." not in key)
        self.kodi.Monitor().abortRequested.return_value = False
        self.kodi.Monitor().waitForAbort.return_value = True
        self.vfs = Mock()
        self.vfs.translatePath.return_value = str(self.root)
        with patch.dict(sys.modules, {"xbmc": self.kodi, "xbmcgui": Mock(WindowXMLDialog=Dialog),
                                     "xbmcaddon": Mock(), "xbmcvfs": self.vfs}):
            self.service = runpy.run_path(str(WELCOME / "service.py"))
        self.run_once = self.service["run"]
        self.run_once.__globals__["is_30"] = lambda: True
        Dialog.last = None

    def choose(self, *buttons):
        Dialog.presses = buttons
        self.run_once()

    def test_release_scope(self):
        for version, eligible in (("CB1-R3.0.0-Abyss-VM", True), ("CB1-R3.0.1", True),
                                  ("CB1-R3.00.0", False), ("CB1-R2.5.0", False), ("CB1-R2.3.1", False)):
            path = self.root / "os-release"
            path.write_text(f'NAME="LibreELEC"\nVERSION="{version}"\n')
            self.assertEqual(self.service["is_30"](path), eligible)

    def test_requires_home_master_and_complete_wizard(self):
        self.home = False
        self.choose(10, 13)
        self.home = True
        self.vfs.translatePath.side_effect = lambda key: key
        self.choose(10, 13)
        self.vfs.translatePath.side_effect = None
        self.wizard.write_text("<partial>")
        self.choose(11, 13)
        self.wizard.unlink()
        self.choose(10, 13)
        self.assertIsNone(Dialog.last)
        self.assertFalse(self.marker.exists())

    def test_dismiss_once_and_do_not_change_settings(self):
        for dismiss in ("back", 12):
            self.choose(10, 11, dismiss)
            self.assertTrue(self.marker.exists())
            Dialog.last = None
            self.choose(11, 13)
            self.assertIsNone(Dialog.last)
            self.marker.unlink()
        self.kodi.executebuiltin.assert_not_called()
        self.assertFalse(any(json.loads(call.args[0])["method"] != "Settings.GetSettingValue"
                             for call in self.kodi.executeJSONRPC.call_args_list))

    def test_ink_preview_never_selects_the_skin_on_fresh_storage(self):
        self.choose(14, 12)
        self.assertFalse(any(json.loads(call.args[0])["method"] != "Settings.GetSettingValue"
                             for call in self.kodi.executeJSONRPC.call_args_list))
        self.kodi.executebuiltin.assert_not_called()

    def test_interrupted_dialog_can_be_retried(self):
        self.choose(10)
        self.assertFalse(self.marker.exists())
        self.choose(10, 10, 11, 13)
        self.kodi.executebuiltin.assert_called_once_with("CB1.ActivateStudio()", True)
        self.assertFalse(any(json.loads(call.args[0])["method"] != "Settings.GetSettingValue"
                             for call in self.kodi.executeJSONRPC.call_args_list))

    def test_skin_only_keeps_existing_access(self):
        self.studio = True
        self.kodi.executeJSONRPC.side_effect = ['{"result":{"value":0}}', '{"result":{"addon":{"enabled":false}}}',
                                               '{"result":"OK"}', '{"result":true}']
        self.choose(10, 13)
        self.kodi.executebuiltin.assert_not_called()
        Dialog.last.controls[11].setEnabled.assert_called_once_with(False)
        calls = [json.loads(c.args[0]) for c in self.kodi.executeJSONRPC.call_args_list[1:]]
        self.assertEqual([c["method"] for c in calls],
                         ["Addons.GetAddonDetails", "Addons.SetAddonEnabled", "Settings.SetSettingValue"])
        self.assertEqual(calls[-1]["params"], {"setting": "lookandfeel.skin", "value": "skin.abyss"})

    def test_both_explicit_choices(self):
        self.kodi.executeJSONRPC.side_effect = ['{"result":{"value":0}}', '{"result":{"addon":{"enabled":true}}}', '{"result":true}']
        self.choose(10, 11, 13)
        self.kodi.executebuiltin.assert_called_once_with("CB1.ActivateStudio()", True)
        self.assertEqual(self.kodi.executeJSONRPC.call_count, 3)

    def test_no_prompt_if_already_active(self):
        self.kodi.getSkinDir.return_value = "skin.abyss"
        self.studio = True
        self.choose()
        self.assertIsNone(Dialog.last)
        self.assertTrue(self.marker.exists())

    def test_confirmation_tracks_the_requested_options(self):
        self.choose(10, 11, 10, 11, 12)
        dialog = Dialog.last
        self.assertEqual([("theme", "0"), ("paletteName", "Slate"),
                          ("selected10", "no"), ("selected11", "no"),
                          ("selected10", "yes"), ("selected11", "yes"),
                          ("selected10", "no"), ("selected11", "no")],
                         [c.args for c in dialog.setProperty.call_args_list])
        self.assertEqual([False, False, True, True, True, False],
                         [c.args[0] for c in dialog.controls[13].setEnabled.call_args_list])
        self.assertFalse(any(json.loads(call.args[0])["method"] != "Settings.GetSettingValue"
                             for call in self.kodi.executeJSONRPC.call_args_list))
        self.kodi.executebuiltin.assert_not_called()

    def test_palette_does_not_activate_the_remote(self):
        self.choose(14, 16, 13)
        self.kodi.executebuiltin.assert_not_called()
        write = json.loads(self.kodi.executeJSONRPC.call_args.args[0])
        self.assertEqual(write["params"], {"setting": "cb1.palette", "value": 2})

    def test_palette_then_home_rows_without_enabling_studio(self):
        self.kodi.getSkinDir.return_value = "skin.abyss"
        self.kodi.Monitor().waitForAbort.return_value = False
        self.choose(14, 13)
        self.assertEqual(json.loads(self.kodi.executeJSONRPC.call_args.args[0])["params"],
                         {"setting": "cb1.palette", "value": 1})
        self.kodi.executebuiltin.assert_called_once_with("ActivateWindow(1127)")
        self.run_once()
        self.assertEqual(1, self.kodi.executebuiltin.call_count)

    def test_wait_for_skin_confirmation_before_opening_picker(self):
        self.kodi.Monitor().waitForAbort.return_value = False
        self.kodi.getSkinDir.side_effect = ["skin.estuary", "skin.abyss", "skin.abyss", "skin.abyss"]
        self.kodi.getCondVisibility.side_effect = [False, True, True]
        self.service["choose_rows"](self.kodi.Monitor())
        self.assertEqual(4, self.kodi.Monitor().waitForAbort.call_count)
        self.kodi.executebuiltin.assert_called_once_with("ActivateWindow(1127)")

    def test_cancelling_skin_cannot_launch_an_abyss_window(self):
        self.kodi.Monitor().waitForAbort.return_value = False
        self.service["choose_rows"](self.kodi.Monitor())
        self.kodi.executebuiltin.assert_not_called()
        self.kodi.getSkinDir.return_value = "skin.abyss"
        self.choose(16, "back")
        self.kodi.executebuiltin.assert_not_called()

    def test_skip_discards_palette(self):
        self.choose(14, 12)
        self.assertEqual(self.kodi.executeJSONRPC.call_count, 1)
        self.kodi.executebuiltin.assert_not_called()

    def test_ink_fallback_and_previous_choice(self):
        for result, expected in ((None, 1), (-1, 1), (0, 0), (1, 1), (2, 2), (3, 3), (4, 4), (5, 1)):
            self.kodi.executeJSONRPC.return_value = json.dumps({"result": {"value": result}})
            self.choose(12)
            self.assertEqual(Dialog.last.saved_palette, expected)
            self.marker.unlink()

    def test_first_row_is_ink_but_palette_numbers_are_unchanged(self):
        for key, palette in ((14, 1), (15, 0), (16, 2), (17, 3), (18, 4)):
            self.choose(key, 13)
            self.assertEqual(Dialog.last.pending_palette, palette)
            self.marker.unlink()
        doc = ET.parse(WELCOME / "resources/skins/Default/1080i/CB1Welcome.xml")
        names = ["Ink", "Slate", "Altair", "Frost", "Boreal"]
        self.assertEqual([x.text for x in doc.iter("label") if x.text in names], names)
        dots = [node for node in doc.iter("control") if node.findtext("texture", "").endswith("/round.png")
                and node.findtext("width") == "34"]
        self.assertEqual(len(dots), 3 * len(names))
        widths = {doc.findtext(f".//control[@id='{key}']/width") for key in range(14, 19)}
        self.assertEqual(1, len(widths))

    def test_addresses_only_when_enabled_and_routable(self):
        urls = self.service["connection_urls"]
        self.assertIsNone(urls())
        self.kodi.getCondVisibility.side_effect = lambda key: "webserverssl" not in key
        self.kodi.executeJSONRPC.return_value = '{"result":{"value":18080}}'
        for ip in ("", "127.0.0.1", "::", "0.0.0.0", "fe80::1"):
            self.kodi.getIPAddress.return_value = ip
            self.assertIsNone(urls())
        self.kodi.getIPAddress.return_value = "192.168.1.15"
        host = "http://192.168.1.15:18080/cb1/"
        self.assertEqual(urls(), (host, host + "remote/"))
        self.kodi.getIPAddress.return_value = "fd01::11"
        self.kodi.getCondVisibility.side_effect = None
        self.kodi.getCondVisibility.return_value = True
        self.assertEqual(urls()[1], "https://[fd01::11]:18080/cb1/remote/")
        self.kodi.executeJSONRPC.return_value = '{"result":{"value":0}}'
        self.assertIsNone(urls())
        for call in self.kodi.executeJSONRPC.call_args_list:
            self.assertEqual(json.loads(call.args[0])["params"]["setting"], "services.webserverport")

    def test_no_access_window_after_cancel(self):
        self.choose(11, 13)
        self.assertIsInstance(Dialog.last, self.service["Welcome"])
        self.assertFalse(any("password" in call.args[0] for call in self.kodi.executeJSONRPC.call_args_list))

    def test_access_window_after_confirmation(self):
        self.kodi.executebuiltin.side_effect = lambda *args: setattr(self, "studio", True)
        self.kodi.getIPAddress.return_value = "10.0.2.15"
        self.kodi.executeJSONRPC.side_effect = ['{"result":{"value":1}}', '{"result":{"value":8080}}']
        self.choose(11, 13)
        self.assertIsInstance(Dialog.last, self.service["Access"])
        self.assertEqual(Dialog.last.setProperty.call_args.args, ("remote", "https://10.0.2.15:8080/cb1/remote/"))

    def test_navigation_targets(self):
        xml = ET.parse(WELCOME / "resources/skins/Default/1080i/CB1Welcome.xml")
        buttons = {int(c.get("id")): c for c in xml.findall(".//control[@type='button']")}
        self.assertEqual(set(buttons), set(range(10, 19)))
        for key in range(14, 19):
            self.assertEqual("11", buttons[key].findtext("onup"))
            self.assertEqual(["13", "12"], [n.text for n in buttons[key].findall("ondown")])
            for step, direction in ((1, "onright"), (-1, "onleft")):
                self.assertEqual(str(14 + (key - 14 + step) % 5), buttons[key].findtext(direction))
        for key in (12, 13):
            self.assertEqual(["15", "16", "17", "18", "14"], [n.text for n in buttons[key].findall("onup")])
        for button in buttons.values():
            for direction in ("onleft", "onright", "onup", "ondown"):
                self.assertIn(int(button.findtext(direction)), buttons)


if __name__ == "__main__":
    unittest.main()
