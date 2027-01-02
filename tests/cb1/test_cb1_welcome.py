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


class BootstrapTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.storage = Path(temp.name)
        self.share = self.storage / "share"
        self.data = self.storage / ".kodi/userdata"
        self.settings = self.data / "guisettings.xml"
        self.stage = self.data / "addon_data/service.cb1.welcome/setup"
        self.pending = self.storage / ".cb1-update/pending"
        self.bootstrap = runpy.run_path(str(WELCOME / "bootstrap.py"))
        self.write(self.share / "kodi/addons/skin.abyss/xml/Home.xml", "<window/>")
        self.write(self.share / "kodi/config/guisettings.xml",
                   '<settings version="2"><setting id="keep">ok</setting>'
                   '<setting id="lookandfeel.skin">skin.estuary</setting></settings>')
        self.write(self.share / "cb1-update/build.json", '{"id":"CB1-R3.0.0"}')

    @staticmethod
    def write(path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def prepare(self):
        self.bootstrap["prepare"](self.storage, self.share)

    def test_new_builds_boot_into_branded_setup_and_resume(self):
        for number in ("3.1.0", "3.5.0", "4.0.0"):
            with self.subTest(version=number), tempfile.TemporaryDirectory() as temp:
                profile = Path(temp)
                tag = "CB1-R" + number
                self.write(self.share / "cb1-update/build.json", json.dumps({"id": tag}))
                self.bootstrap["prepare"](profile, self.share)
                user = profile / ".kodi/userdata"
                doc = ET.parse(user / "guisettings.xml")
                self.assertEqual(doc.findtext("./setting[@id='lookandfeel.skin']"), "skin.abyss")
                stage = user / "addon_data/service.cb1.welcome/setup"
                self.assertEqual(stage.read_text(), tag + " tools")
                stage.write_text(tag + " rows")
                self.bootstrap["prepare"](profile, self.share)
                self.assertEqual(stage.read_text(), tag + " rows")

    def test_seed_only_uninitialised_storage(self):
        self.prepare()
        tree = ET.parse(self.settings)
        self.assertEqual(tree.findtext("setting[@id='keep']"), "ok")
        self.assertEqual(tree.findtext("setting[@id='cb1.palette']"), "1")
        self.assertEqual([x.text for x in tree.findall("setting[@id='lookandfeel.skin']")], ["skin.abyss"])
        self.assertEqual(self.stage.read_text(), "CB1-R3.0.0 tools")
        self.write(self.stage, "CB1-R3.0.0 access")
        self.write(self.settings, "saved")
        self.prepare()
        self.assertEqual(self.settings.read_text(), "saved")
        self.assertEqual(self.stage.read_text(), "CB1-R3.0.0 access")

    def test_missing_settings_is_not_proof_of_fresh_storage(self):
        for file in (self.storage / ".kodi.FAILED/old", self.data / "sources.xml",
                     self.storage / ".cb1-update/last-healthy.json"):
            with self.subTest(path=file):
                self.write(file, "existing")
                self.prepare()
                self.assertFalse(self.stage.exists())
                self.assertFalse(self.settings.exists())
                file.unlink()
                file.parent.rmdir()

    def test_existing_profile_requires_forward_transition(self):
        self.write(self.settings, "unchanged")
        self.prepare()
        self.assertFalse(self.stage.exists())
        self.write(self.pending / "installed.json", '{"id":"CB1-R3.0.0"}')
        for previous in ("unknown", "CB1-R3.0.1", "CB1-R3.0.0"):
            self.write(self.pending / "origin.json", json.dumps({"id": previous}))
            self.prepare()
            self.assertFalse(self.stage.exists())
        self.write(self.pending / "origin.json", '{"id":"CB1-R2.3.2"}')
        restore = self.pending / "restore.json"
        self.write(restore, "{}")
        self.prepare()
        self.assertFalse(self.stage.exists())
        restore.unlink()
        self.prepare()
        self.assertEqual(self.stage.read_text(), "CB1-R3.0.0 invite")
        self.assertEqual(self.settings.read_text(), "unchanged")

    def test_forward_update_without_access_decision_does_not_repeat_skin_offer(self):
        self.write(self.settings, "saved")
        self.write(self.stage.with_name("seen-3.0"), "")
        self.write(self.pending / "installed.json", '{"id":"CB1-R3.0.0"}')
        self.write(self.pending / "origin.json", '{"id":"CB1-R2.3.2"}')
        self.prepare()
        self.assertEqual(self.stage.read_text(), "CB1-R3.0.0 upgrade-access")
        self.assertEqual(self.settings.read_text(), "saved")
        self.stage.unlink()
        self.write(self.stage.with_name("seen-access"), "")
        self.prepare()
        self.assertFalse(self.stage.exists())

    def test_without_signed_identity(self):
        (self.share / "cb1-update/build.json").unlink()
        release = self.share / "os-release"
        self.write(release, 'NAME="LibreELEC"\nVERSION="CB1-R3.0.0"\n')
        self.assertEqual(self.bootstrap["build_id"](self.share, release), "CB1-R3.0.0")


class Dialog:
    presses = []

    def __init__(self, *args):
        self.file = args[0]
        self.setProperty = Mock()
        self.setFocusId = Mock()
        self.close = Mock()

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
        self.kodi.getLocalizedString.side_effect = lambda key: str(key)
        self.kodi.executeJSONRPC.return_value = '{"result":{"value":0}}'
        self.kodi.getSkinDir.return_value = "skin.estuary"
        self.studio = False
        self.home = True
        self.kodi.getCondVisibility.side_effect = lambda key: self.studio if "GetBool" in key else (self.home and "Library." not in key and "Abyss.Scroller" not in key)
        self.kodi.Monitor().abortRequested.return_value = False
        self.kodi.Monitor().waitForAbort.return_value = True
        self.vfs = Mock()
        self.vfs.translatePath.return_value = str(self.root)
        self.pending = self.marker.with_name("setup")
        self.pending.parent.mkdir(parents=True)
        self.pending.write_text("CB1-R3.0.0 invite")
        with patch.dict(sys.modules, {"bootstrap": Mock(build_id=lambda _: "CB1-R3.0.0"),
                                     "xbmc": self.kodi, "xbmcgui": Mock(WindowXMLDialog=Dialog),
                                     "xbmcaddon": Mock(), "xbmcvfs": self.vfs}):
            self.service = runpy.run_path(str(WELCOME / "service.py"))
        self.offer = Mock()
        self.offer.return_value = False
        self.run_once = self.service["run"]
        self.run_once.__globals__["offer_access"] = self.offer
        self.run_once.__globals__["supports_guide"] = lambda: True
        Dialog.last = None

    def choose(self, *buttons):
        Dialog.presses = buttons
        self.run_once()

    def test_release_scope(self):
        for version, eligible in (("CB1-R3.0.0-Abyss-VM", True), ("CB1-R3.0.1", True),
                                  ("CB1-R3.1.0", True), ("CB1-R3.5.0", True),
                                  ("CB1-R4.0.0", True), ("CB1-R3.00.0", False), ("CB1-R2.5.0", False), ("CB1-R2.3.1", False)):
            path = self.root / "os-release"
            path.write_text(f'NAME="LibreELEC"\nVERSION="{version}"\n')
            self.assertEqual(self.service["supports_guide"](path), eligible)

    def test_requires_home_master_and_complete_wizard(self):
        self.home = False
        self.choose(13)
        self.home = True
        self.vfs.translatePath.side_effect = lambda key: key
        self.choose(13)
        self.vfs.translatePath.side_effect = None
        self.wizard.write_text("<partial>")
        self.choose(13)
        self.wizard.unlink()
        self.choose(13)
        self.assertIsNone(Dialog.last)
        self.assertFalse(self.marker.exists())

    def test_dismiss_once_and_preserve_non_default_skin(self):
        self.kodi.getSkinDir.return_value = "skin.thirdparty"
        self.kodi.executeJSONRPC.return_value = '{"result":{"addon":{"name":"My skin"}}}'
        for dismiss in ("back", 12):
            self.choose(dismiss)
            self.assertTrue(self.marker.exists())
            Dialog.last.setFocusId.assert_called_once_with(12)
            Dialog.last.setProperty.assert_called_with("skinname", "My skin")
            Dialog.last = None
            self.choose(13)
            self.assertIsNone(Dialog.last)
            self.marker.unlink()
        for call in self.kodi.executeJSONRPC.call_args_list:
            request = json.loads(call.args[0])
            self.assertEqual(request["method"], "Addons.GetAddonDetails")
            self.assertEqual(request["params"]["properties"], ["name"])
        self.kodi.executebuiltin.assert_not_called()

    def test_interrupted_dialog_can_be_retried(self):
        self.choose()
        self.assertFalse(self.marker.exists())
        self.choose("back")
        self.assertTrue(self.marker.exists())

    def test_no_prompt_if_already_active(self):
        self.kodi.getSkinDir.return_value = "skin.abyss"
        self.choose()
        self.assertIsNone(Dialog.last)
        self.assertTrue(self.marker.exists())
        self.kodi.executeJSONRPC.assert_not_called()

    def test_no_prompt_for_missing_or_stale_stage(self):
        for stage in ("", "CB1-R2.3.2 invite", "CB1-R3.0.0 unknown", "CB1-R3.0.0 rows"):
            self.pending.write_text(stage)
            self.choose(13)
        self.pending.unlink()
        self.choose(13)
        self.assertIsNone(Dialog.last)
        self.kodi.executeJSONRPC.assert_not_called()

    def test_declined_skin_confirmation_preserves_previous_skin(self):
        g = self.run_once.__globals__
        with patch.dict(g, activate_skin=Mock(return_value=True), ready=Mock(return_value=False),
                        personalise=Mock()):
            self.choose(13)
            g["personalise"].assert_not_called()
        self.assertTrue(self.marker.exists())
        self.kodi.executebuiltin.assert_not_called()

    def test_existing_abyss_customisation_is_not_reset(self):
        settings = self.root / "addon_data/skin.abyss/settings.xml"
        settings.parent.mkdir()
        settings.touch()
        g = self.run_once.__globals__
        with patch.dict(g, activate_skin=Mock(return_value=True), ready=Mock(return_value=True),
                        personalise=Mock()):
            self.choose(13)
            g["personalise"].assert_not_called()
        self.assertTrue(self.marker.exists())

    def test_new_skin_install_visits_rows_without_remote(self):
        g = self.run_once.__globals__
        def confirm():
            settings = self.root / "addon_data/skin.abyss/settings.xml"
            settings.parent.mkdir()
            settings.touch()
            return True

        with patch.dict(g, activate_skin=confirm, ready=Mock(return_value=True),
                        personalise=Mock(return_value=True)):
            self.choose(13)
            g["personalise"].assert_called_once()
        self.assertTrue(self.marker.exists())
        self.kodi.executebuiltin.assert_not_called()

    def test_update_tools_requires_switch_and_next(self):
        for keys, expected in (((1500,), False), ((1600, 1500), True),
                               ((1600, 1501), False), ((1600, "back"), False),
                               ((1600, 1600, 1500), False), ((1603, 1500), False)):
            with self.subTest(keys=keys):
                Dialog.presses = keys
                self.assertEqual(self.service["offer_access"](), expected)

    def test_dismissal_survives_future_skin_markers(self):
        self.choose(14)
        self.assertTrue(self.marker.with_name("skip-skin-invites").exists())
        self.marker.unlink()
        Dialog.last = None
        self.choose(13)
        self.assertIsNone(Dialog.last)
        self.assertEqual(self.kodi.executebuiltin.call_count, 0)
        self.assertTrue(self.marker.with_name("seen-access").exists())

    def test_existing_upgrade_only_offers_access_once(self):
        self.marker.touch()
        self.pending.write_text("CB1-R3.0.0 upgrade-access")
        self.offer.return_value = True
        self.choose()
        self.choose()
        self.offer.assert_called_once()
        self.kodi.executebuiltin.assert_called_once_with("CB1.ActivateStudio()", True)
        self.assertIsNone(Dialog.last)

    def test_protected_upgrade_keeps_access(self):
        self.studio = True
        self.choose(12)
        self.offer.assert_not_called()
        self.kodi.executebuiltin.assert_not_called()
        self.assertTrue(self.marker.with_name("seen-access").exists())

    def test_access_requires_explicit_opt_in(self):
        self.kodi.getSkinDir.return_value = "skin.abyss"
        g = self.run_once.__globals__
        with patch.dict(g, ready=Mock(return_value=True), personalise=Mock(return_value=False)):
            self.pending.write_text("CB1-R3.0.0 rows")
            self.choose()
            self.kodi.executebuiltin.assert_not_called()
            self.pending.write_text("CB1-R3.0.0 access")
            self.choose()
            self.kodi.executebuiltin.assert_called_once_with("CB1.ActivateStudio()", True)
            self.assertIsNone(Dialog.last)
            self.assertEqual(self.pending.read_text(), "CB1-R3.0.0 rows")
            self.assertFalse(self.marker.exists())

    def test_authenticated_studio_uses_existing_web_server(self):
        self.studio = True
        self.kodi.getSkinDir.return_value = "skin.abyss"
        self.pending.write_text("CB1-R3.0.0 access")
        with patch.dict(self.run_once.__globals__, ready=Mock(return_value=True),
                        settings=Mock(return_value=1), palette_preview=Mock(),
                        connection_urls=Mock(return_value=("studio", "remote")),
                        personalise=Mock(return_value=True)):
            self.choose(13)
            self.assertEqual(Dialog.last.file, "CB1Access.xml")
            Dialog.last.setProperty.assert_called_with("remote", "remote")
        self.kodi.executebuiltin.assert_not_called()

    def test_first_run_default_does_not_open_or_write_the_editor(self):
        self.kodi.getSkinDir.return_value = "skin.abyss"
        g = self.run_once.__globals__
        for filename in ("InkConfigure.xml","InkStart.xml"):
            (self.root / filename).touch()
        self.vfs.translatePath.side_effect = lambda path: str(self.root / path.split("/")[-1])
        for answer in (None, 0, 80, 81):
            with patch.dict(g, choose=Mock(return_value=answer), configure_skin=Mock(return_value=True)):
                result = g["personalise"](self.kodi.Monitor())
                self.assertEqual(result, answer is not None)
                g["choose"].assert_called_once_with("InkStart.xml",80)
                self.assertEqual(g["configure_skin"].call_count, int(answer==81))
        self.kodi.executebuiltin.assert_not_called()

    def test_shared_editor_replaces_the_whole_guide(self):
        self.kodi.getSkinDir.return_value = "skin.abyss"
        g = self.run_once.__globals__
        stage = self.root / "InkConfigure.xml"
        stage.touch()
        self.vfs.translatePath.side_effect = lambda path: str(stage if path.endswith("InkConfigure.xml") else self.root)
        home = g["xbmcgui"].Window.return_value
        self.pending.write_text("CB1-R3.0.0 rows")
        home.getProperty.side_effect = ["", "", "done"]
        self.kodi.Monitor().waitForAbort.return_value = False
        with patch.dict(g, ready=Mock(return_value=True), choose=Mock(), palette_dialog=Mock()):
            self.run_once()
            g["choose"].assert_not_called()
            g["palette_dialog"].assert_not_called()
        self.kodi.executebuiltin.assert_called_once_with("RunScript(skin.abyss,configure,welcome)", True)
        self.assertTrue(self.marker.exists())
        self.run_once()
        self.assertEqual(self.kodi.executebuiltin.call_count, 1)
        home.clearProperty.assert_any_call("CB1.EditorResult")

    def test_interrupted_shared_editor_can_resume_without_repeating_access(self):
        self.kodi.getSkinDir.return_value = "skin.abyss"
        g = self.run_once.__globals__
        stage = self.root / "InkConfigure.xml"
        stage.touch()
        self.vfs.translatePath.side_effect = lambda path: str(stage if path.endswith("InkConfigure.xml") else self.root)
        self.pending.write_text("CB1-R3.0.0 access")
        g["xbmcgui"].Window.return_value.getProperty.return_value = ""
        with patch.dict(g, ready=Mock(return_value=True), setup_access=Mock()):
            self.run_once()
            g["setup_access"].assert_called_once()
            self.assertEqual(self.pending.read_text(), "CB1-R3.0.0 rows")
            self.assertFalse(self.marker.exists())
            self.run_once()
            g["setup_access"].assert_called_once()
        self.assertEqual(self.kodi.executebuiltin.call_count, 2)

    def test_palette_order_and_back_do_not_commit_partial_choices(self):
        self.assertEqual(self.service["THEME_ORDER"], (1, 0, 2, 3, 4))
        self.kodi.getSkinDir.return_value = "skin.abyss"
        g = self.run_once.__globals__
        with patch.dict(g, choose=Mock(side_effect=[71, 0, 0]),
                        palette_dialog=Mock(side_effect=[2, None])):
            self.assertTrue(g["personalise"](self.kodi.Monitor()))
            self.assertEqual([call.args[0] for call in g["choose"].call_args_list],
                             ["InkRows.xml", "InkTip.xml", "InkRows.xml"])
            self.assertEqual(g["choose"].call_args_list[-1].args[1], 71)
        self.kodi.executebuiltin.assert_not_called()
        self.assertEqual(self.kodi.executeJSONRPC.call_count, 1)

    def test_finish_can_open_the_editor_after_a_palette_change(self):
        self.kodi.getSkinDir.return_value = "skin.abyss"
        g = self.run_once.__globals__
        with patch.dict(g, choose=Mock(side_effect=[71, 80, 83]), ready=Mock(return_value=True),
                        palette_dialog=Mock(return_value=4)):
            self.kodi.getCondVisibility.side_effect = [False, True, True, False]
            self.kodi.Monitor().waitForAbort.return_value = False
            self.assertTrue(g["personalise"](self.kodi.Monitor()))
            self.assertEqual(g["choose"].call_args_list[-1].args[:2], ("InkAdvanced.xml", 83))
        self.kodi.executebuiltin.assert_any_call("Skin.SetBool(Abyss.Scroller)", True)
        self.kodi.executebuiltin.assert_any_call("RunScript(skin.abyss)", True)
        self.assertEqual(json.loads(self.kodi.executeJSONRPC.call_args.args[0])["params"],
                         {"setting": "cb1.palette", "value": 4})

    def test_layout_examples_end_the_guide_without_opening_settings(self):
        self.kodi.getSkinDir.return_value = "skin.abyss"
        g = self.run_once.__globals__
        for last in (0, 83):
            self.kodi.executebuiltin.reset_mock()
            with patch.dict(g, choose=Mock(side_effect=[70, 81, last]), ready=Mock(return_value=True),
                            palette_dialog=Mock(return_value=1), settings=Mock(return_value=1)):
                self.assertTrue(g["personalise"](self.kodi.Monitor()))
                self.assertEqual([c.args[0] for c in g["choose"].call_args_list],
                                 ["InkRows.xml", "InkTip.xml", "InkAdvanced.xml"])
            self.kodi.executebuiltin.assert_not_called()

    def test_aborting_editor_does_not_stack_the_final_dialog(self):
        self.kodi.getSkinDir.return_value = "skin.abyss"
        g = self.run_once.__globals__
        with patch.dict(g, choose=Mock(side_effect=[70, 80]), ready=Mock(return_value=True),
                        palette_dialog=Mock(return_value=1), settings=Mock(return_value=1)):
            self.assertFalse(g["personalise"](self.kodi.Monitor()))
            self.assertEqual(g["choose"].call_count, 2)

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

    def test_local_access_without_general_web_server(self):
        self.kodi.getCondVisibility.side_effect = lambda key: key in (
            self.service["STUDIO"], self.service["LOCAL_ACCESS"])
        self.kodi.executeJSONRPC.return_value = '{"result":{"value":8080}}'
        self.kodi.getIPAddress.return_value = "192.168.10.11"
        base = "http://192.168.10.11:8080/cb1/"
        self.assertEqual(self.service["connection_urls"](), (base, base + "remote/"))

    def test_invite_allows_a_second_line_for_the_localized_skin_name(self):
        xml = ET.parse(WELCOME / "resources/skins/Default/1080i/CB1Welcome.xml")
        def field(number):
            return next(c for c in xml.findall(".//control")
                        if f"service.cb1.welcome {number}]" in c.findtext("label", ""))
        title, copy = field(32034), field(32035)
        self.assertEqual(title.get("type"), "textbox")
        self.assertGreaterEqual(int(title.findtext("height")), 2 * int(title.findtext("font")[4:]))
        self.assertLessEqual(int(title.findtext("top")) + int(title.findtext("height")),
                             int(copy.findtext("top")))

    def test_navigation_targets(self):
        xml = ET.parse(WELCOME / "resources/skins/Default/1080i/CB1Welcome.xml")
        buttons = {int(c.get("id")): c for c in xml.findall(".//control[@type='button']")}
        self.assertEqual(set(buttons), {12, 13, 14})
        never = buttons.pop(14)
        self.assertEqual(never.findtext("ondown"), "12")
        self.assertTrue(all(b.findtext("onup") == "14" for b in buttons.values()))
        self.assertEqual(xml.findtext("defaultcontrol"), "12")
        for key, button in buttons.items():
            for direction in ("onleft", "onright"):
                self.assertEqual(int(button.findtext(direction)), 25 - key)

    def test_preinstall_localisation_and_fallback(self):
        path = WELCOME.parents[7] / "packages/mediacenter/LibreELEC-settings/ink_wizard.py"
        with patch.dict(sys.modules, {"xbmc": self.kodi, "xbmcgui": Mock(WindowXMLDialog=Dialog),
                                     "oe": Mock(), "oeWindows": Mock(StockWizard=Dialog)}):
            wizard = runpy.run_path(str(path))
        messages = wizard["messages"]
        messages.__globals__["GUIDE"] = WELCOME
        english = messages("resource.language.en_gb")
        self.assertEqual(messages("resource.language.unknown"), english)
        self.assertEqual(messages("resource.language.fr_fr")[32019], "Suivant")
        for name in "en_gb de_de es_es es_mx es_ar fr_fr it_it ja_jp ko_kr nl_nl pl_pl pt_br pt_pt ru_ru tr_tr zh_cn zh_tw fr_ca hu_hu".split():
            with self.subTest(name=name):
                self.assertIn(name, wizard["InkWizard"].LANGUAGES)
                source = WELCOME / "resources/language" / ("resource.language." + name) / "strings.po"
                data = source.read_text()
                for key in range(32023, 32074):
                    self.assertIn(f'msgctxt "#{key}"', data)
                self.assertIn("{n}", messages("resource.language." + name)[32042])


if __name__ == "__main__":
    unittest.main()
