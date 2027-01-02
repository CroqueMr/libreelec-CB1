# SPDX-License-Identifier: GPL-2.0-only
"""Integration checks against the Kodi version included in the image."""
import json
import os
import re
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, unquote, urlsplit
from xml.etree import ElementTree as ET


@unittest.skipUnless(os.environ.get("KODI_NATIVE_SOURCE_TREE"), "Set patched Kodi source tree")
class AbyssTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.base = Path(os.environ["KODI_NATIVE_SOURCE_TREE"]) / "addons/skin.estuary"
        cls.skin = Path(temp.name) / "skin.abyss"
        root = Path(__file__).resolve().parents[2]
        recipe = root / "packages/mediacenter/kodi-theme-Estuary/assemble.py"
        subprocess.run([sys.executable, "-B", str(recipe), str(cls.base), str(cls.skin)], check=True)
        cls.genres = runpy.run_path(str(cls.skin / "genres.py"))

    def test_v2_panels_fit_and_keep_an_exit(self):
        for name, first in (("Search", 101), ("Cast", 201), ("Versions", 205),
                            ("Album", 204), ("Collection", 203)):
            root = ET.parse(self.skin / f"resources/skins/Default/1080i/Abyss{name}.xml")
            ids = {int(c.get("id")) for c in root.findall(".//control[@id]")}
            self.assertIn(first, ids, name)
            self.assertTrue(ids.intersection({21, 31}), name)
            for view in root.findall("./controls/control"):
                for start, span, limit in (("left", "width", 1920), ("top", "height", 1080)):
                    dim = view.findtext(span, "")
                    if dim.isdecimal():
                        self.assertLessEqual(int(view.findtext(start, "0")) + int(dim), limit, name)
            for direction in ("onleft", "onright", "onup", "ondown"):
                for link in root.iter(direction):
                    if (link.text or "").isdecimal():
                        self.assertIn(int(link.text), ids, (name, direction, link.text))

    def test_context_inset_and_native_palette_roles(self):
        xml = self.skin / "xml"
        row = ET.parse(xml / "DialogContextMenu.xml").find(".//control[@id='1000']")
        self.assertGreaterEqual(int(row.findtext("textoffsetx")), 20)
        dialog = ET.parse(xml / "DialogContextMenu.xml")
        panel = dialog.find("./controls/control[@type='group']")
        bounds = panel.find("control[@id='999']")
        frames = panel.findall("./control/bordertexture[@colordiffuse='CB1Edge']/..")
        self.assertIsNone(bounds.find("bordertexture"))
        self.assertEqual(len(frames), 12)
        for axis, offset in (("width", "left"), ("height", "top")):
            gap = int(panel.findtext(offset))
            self.assertGreaterEqual(gap, 16)
            self.assertEqual(int(bounds.findtext(axis)), max(int(f.findtext(axis)) for f in frames) + gap*2)
        self.assertEqual(sorted(int(f.findtext("height")) for f in frames),
                         [126 + n*int(row.findtext("height")) for n in range(1, 13)])
        includes = ET.parse(xml / "Includes.xml")
        osd = includes.find(".//include[@name='AbyssNativeDialogSettingButton']/definition")
        self.assertEqual(osd.find("texturefocus").get("colordiffuse"), "CB1Focus")
        self.assertEqual(osd.find("texturenofocus").get("colordiffuse"), "CB1Panel")
        bg = includes.find(".//include[@name='AbyssNativeColoredBackgroundImages']")
        self.assertEqual([i.get("colordiffuse") for i in bg.findall("control/texture")[:2]], ["CB1Bottom", "CB1Top"])
        panel = includes.find(".//include[@name='AbyssNativeListThumbInfoPanel']")
        self.assertTrue(any("String.StartsWith(ListItem.Art(thumb),Default)" in (v.text or "")
                            for v in panel.iter("visible")))

    def test_scroll_includes_resolve_in_windows_and_dialogs(self):
        names = {node.get("name") for node in ET.parse(self.skin / "xml/Includes.xml").iter("include")}
        for path in self.skin.rglob("*.xml"):
            for node in ET.parse(path).iter("include"):
                if (node.text or "").startswith("AbyssTime"):
                    self.assertIn(node.text, names, path)

    def test_motion_and_busy_glyph(self):
        base = ET.parse(self.base / "xml/DialogBusy.xml")
        busy = ET.parse(self.skin / "xml/DialogBusy.xml")
        for doc in (base, busy):
            self.assertEqual(len([a for a in doc.iter("animation") if a.get("effect") == "rotate"]), 2)
        # Abyss 0.4.9 halves the stock 200/600 ms rotation and delay.
        rotations = [a.attrib for a in busy.iter("animation") if a.get("effect") == "rotate"]
        expected = [dict(a.attrib, time="100", delay="300")
                    for a in base.iter("animation") if a.get("effect") == "rotate"]
        self.assertEqual(expected, rotations)
        self.assertEqual(len(busy.findall(".//texture[.='abyss/loading.png']")), 2)
        self.assertTrue((self.skin / "media/abyss/loading.png").is_file())

    def test_ink_is_first_and_default_without_renumbering(self):
        settings = Path(os.environ["KODI_NATIVE_SOURCE_TREE"]) / "system/settings/settings.xml"
        palette = ET.parse(settings).find(".//setting[@id='cb1.palette']")
        self.assertEqual(palette.findtext("default"), "1")
        self.assertEqual([(n.get("label"), n.text) for n in palette.findall("./constraints/options/option")],
                         [("42755", "1"), ("42754", "0"), ("42756", "2"), ("42757", "3"), ("42758", "4")])

        strings = settings.parents[2] / "addons/resource.language.en_gb/resources/strings.po"
        labels = dict(re.findall(r'msgctxt "#(4275[4-8])"\nmsgid "([^"]+)"', strings.read_text()))
        self.assertEqual([labels[n.get("label")] for n in palette.findall("./constraints/options/option")],
                         ["Ink", "Slate", "Altair", "Frost", "Boreal"])

    def test_five_themes_share_one_set_of_roles(self):
        media = Path(__file__).resolve().parents[2] / "projects/Generic/filesystem/usr/share/kodi/media/cb1"
        themes = []
        for name in ("Vert", "Ink", "Altair", "Frost", "Boreal"):
            colours = {c.get("name"): c.text for c in ET.parse(media / (name + ".xml")).iter("color")}
            self.assertTrue({"CB1Focus", "CB1Accent", "CB1Text", "CB1Tool", "CB1Track", "CB1Circuit"} <= colours.keys())
            self.assertNotEqual(colours["CB1Focus"], colours["CB1FocusText"])
            self.assertNotEqual(colours["CB1Panel"], colours["CB1Text"])
            self.assertNotEqual(colours["CB1Top"], colours["CB1Bottom"])
            if name == "Boreal":
                self.assertEqual(colours["CB1Focus"], "FF17546A")
                self.assertEqual(colours["CB1FocusText"], "FFEDF9FF")
            themes.append(colours)
        self.assertEqual(len({t["CB1Accent"] for t in themes}), 5)
        self.assertEqual(len({frozenset(t) for t in themes}), 1)
        for theme, accent in ((themes[2], "FFD9B778"), (themes[4], "FF65E8C9")):
            for role in ("CB1Accent", "CB1Track", "CB1Circuit"):
                self.assertEqual(theme[role], accent)
        controls = ET.parse(self.skin / "xml/VideoOSD.xml")
        middle = controls.find(".//control[@id='203']")
        width = int(middle.findtext("width"))
        self.assertEqual(1920, 2 * int(middle.findtext("left")) + width)
        buttons = middle.findall("control")
        self.assertEqual(["851", "852", "853", "854"], [button.get("id") for button in buttons])
        self.assertEqual(width, sum(int(b.findtext("width")) for b in buttons)
                         + (len(buttons) - 1) * int(middle.findtext("itemgap")))
        for button in buttons[2:]:
            self.assertEqual(button.findtext("visible"), "System.GetBool(dvbridge.enhancedinfo)")
        for button, icon in zip(buttons, ("infotv", "quick", "analyzer", "omniphony")):
            self.assertFalse(button.findtext("texturenofocus"))
            self.assertEqual(f"abyss/cb1-{icon}.png", button.findtext("textureradiooffnofocus"))
            for state in ("on", "off"):
                for focus in ("focus", "nofocus"):
                    icon = button.find(f"textureradio{state}{focus}")
                    self.assertEqual("$VAR[AbyssVideoTool]", icon.get("colordiffuse"))
            self.assertEqual(button.find("texturefocus").get("colordiffuse"), "CB1Focus")
            self.assertEqual(button.findtext("radiowidth"), "30")

    def test_video_ribbon_palette_is_local_to_video(self):
        xml = self.skin / "xml"
        includes = ET.parse(xml / "Includes.xml")
        music = (xml / "MusicOSD.xml").read_text()
        for role, ink in (("Tool", "FFFFFFFF"), ("Track", "CB1Track")):
            name = "AbyssVideo" + role
            variable = includes.find(f"./variable[@name='{name}']")
            values = [(v.get("condition"), v.text) for v in variable.findall("value")]
            self.assertEqual(values, [("String.IsEqual(System.CB1Palette,Ink)", ink),
                                      ("String.IsEqual(System.CB1Palette,Frost)", "CB1Track"),
                                      (None, "CB1Accent")])
            self.assertNotIn(name, music)

    def test_duo_and_compact_ribbons(self):
        xml = self.skin / "xml"
        for name, rect, rail in (("VideoOSD", (62, 902, 1796, 134), (457, 937, 1000)),
                                 ("DialogSeekBar", (155, 964, 1610, 72), (281, 1000, 1358))):
            window = ET.parse(xml / (name + ".xml"))
            def box(item):
                return tuple(int(item.findtext(k)) for k in ("left", "top", "width", "height"))
            bar = window.find(".//control[@id='9870']")
            x, y, w, height = box(bar)
            self.assertEqual((x, y + height//2, w), rail)
            for path in ("control[@id='9871']", "control[@id='9872']/control[@type='image']"):
                self.assertEqual(bar.find(path + "/texture").get("colordiffuse"), "$VAR[AbyssVideoTrack]")
            frame = window.find(".//control[texture='abyss/round-mask.png']")
            self.assertEqual(box(frame), rect)
            self.assertEqual(rect[1] + rect[3], 1036)
            self.assertTrue(rect[1] <= y and y + height <= 1036)
            for tag in ("Player.SeekTime", "Player.Duration"):
                timer = window.find(f".//control[label='$INFO[{tag}]']")
                tx, ty, tw, th = box(timer)
                self.assertEqual(ty + th//2, rail[1])
                self.assertTrue(tx + tw <= x or tx >= x + w)
            if name == "DialogSeekBar":
                self.assertIsNone(window.find(".//control[@id='203']"))
                continue
            logo = window.find(".//control[texture='$INFO[Player.Art(clearlogo)]']")
            text = window.find(".//control[label='[B]$INFO[VideoPlayer.Title][/B]']")
            self.assertEqual(logo.findtext("visible"), "!" + text.findtext("visible"))
            for item in (logo, text):
                tx, ty, tw, th = box(item)
                self.assertEqual(tx, 92)
                self.assertLess(ty + th, rect[1])
            for cid in ("201", "202", "203"):
                bank = window.find(f".//control[@id='{cid}']")
                _, by, _, bh = box(bank)
                self.assertGreater(by, y + height)
                self.assertLess(by + bh, 1036)
            play = window.find(".//control[@id='602']")
            self.assertEqual(play.find("texturefocus").get("colordiffuse"), "FFF3F6FA")

    def test_osd_shortcuts_centre_between_visible_buttons(self):
        tree = ET.parse(self.skin / "xml/VideoOSD.xml")
        left, middle, right = (tree.find(f".//control[@id='{i}']") for i in (201, 203, 202))
        offsets = {a.get("condition"): int(a.get("end").split(",")[0])
                   for a in middle.findall("animation") if a.text == "Conditional"}
        self.assertEqual("center", middle.findtext("align"))
        for side in (left, right):
            for button in side.findall("control"):
                self.assertEqual(button.findtext("width"), button.findtext("height"))
                if button.get("type") == "radiobutton" and button.get("id") != "608":
                    self.assertEqual(["12", "12", "30", "30"], [button.findtext(prop)
                                     for prop in ("radioposx", "radioposy", "radiowidth", "radioheight")])
        film = {"608", "70040", "70041", "804", "70042", "70045", "70047"}
        for hidden in (film, film | {"600", "607"}, film | {"600", "601", "606", "607", "698"},
                       {"601", "606"}, {"608", "70040", "70041", "70045"}):
            enabled = {"true"}
            edges = []
            for side in (left, right):
                buttons = [b for b in side.findall("control") if b.get("id") not in hidden]
                for button in buttons:
                    enabled.add(" + ".join(f"[{v.text}]" for v in button.findall("visible")))
                extent = sum(int(b.findtext("width")) for b in buttons)
                extent += (len(buttons) - 1) * int(side.findtext("itemgap"))
                edges.append(extent)
            shift = sum(value for condition, value in offsets.items() if condition in enabled)
            start = int(middle.findtext("left")) + shift
            end = start + int(middle.findtext("width"))
            self.assertEqual(start - 92 - edges[0], 1828 - edges[1] - end)
            self.assertGreater(start - 92 - edges[0], 0)

    def test_native_overlay(self):
        name = "DialogPlayerProcessInfo.xml"
        self.assertEqual((self.base / "xml" / name).read_bytes(), (self.skin / "xml" / name).read_bytes())

    def test_keyboard_keeps_native_input_and_candidates(self):
        for name in ("DialogKeyboard.xml", "DialogNumeric.xml"):
            before, after = [ET.parse(root / "xml" / name) for root in (self.base, self.skin)]
            for source in before.findall(".//control[@id]"):
                key = after.find(".//control[@id='%s']" % source.get("id"))
                self.assertIsNotNone(key)
                self.assertEqual(source.attrib, key.attrib)
                for tag in ("onleft", "onright", "onup", "ondown", "label", "inputtype", "hinttext"):
                    self.assertEqual(source.findtext(tag), key.findtext(tag), (name, source.get("id"), tag))
            for key in after.findall(".//control[@type='grouplist']/control[@id]"):
                if key.get("type") in ("button", "radiobutton"):
                    self.assertEqual(key.find("texturefocus").get("colordiffuse"), "CB1Focus")
                    self.assertEqual(key.find("texturenofocus").get("colordiffuse"), "CB1Active")

    def test_selection_colours_and_active_marker(self):
        xml = self.skin / "xml"
        fallback = ET.parse(xml / "Defaults.xml")
        self.assertEqual("CB1Tool", fallback.findtext(".//selectedcolor"))
        for path in xml.glob("*.xml"):
            if path.name != "DialogPlayerProcessInfo.xml":
                self.assertNotRegex(path.read_text(encoding="utf-8"),
                                    r'(?:color>|colordiffuse="|\[COLOR[= ])(?:selected|button_(?:alt_)?focus)[<"\]]|FFFFB70F',
                                    path.name)
        templates = ET.parse(xml / "Includes.xml")
        for name in ("AbyssPaletteMenu", "AbyssNativeDefaultSimpleListLayout", "AbyssNativeDefaultDialogSelectLayout"):
            menu = templates.find(f"./include[@name='{name}']")
            for kind in ("itemlayout", "focusedlayout"):
                tick = menu.find(f".//{kind}/control[texture='abyss/Check.png']")
                self.assertIn("ListItem.IsSelected", tick.findtext("visible"), name)
        picker = templates.find("./include[@name='AbyssPaletteMenu']")
        self.assertIsNone(picker.find(".//control[@id='7']"))  # Kodi writes the Cancel label here.
        self.assertEqual("Back", picker.findtext(".//control[@id='9002']/onclick"))

    def test_lldv_details_are_not_duplicated_by_the_generic_extra_action(self):
        templates = ET.parse(self.skin / "xml/Includes.xml")
        layout = templates.find("./include[@name='AbyssNativeDefaultDialogSelectLayout']")
        sidebar = layout.find(".//control[@id='9001']")
        buttons = {b.find("param[@name='id']").get("value"): b for b in sidebar.findall("include")}
        for cid, prefix in (("5", ""), ("9", "!")):
            visible = buttons[cid].find("param[@name='visible']")
            self.assertIsNotNone(visible)
            self.assertEqual(prefix + "String.IsEmpty(Window.Property(CB1.LldvStatus))", visible.get("value"))

    def test_display_details_has_an_inset_close_action(self):
        view = ET.parse(self.skin / "xml/DialogTextViewer.xml")
        panel = view.find(".//control[visible='!String.IsEmpty(Window.Property(CB1.LldvDetailLabels))']")
        action = panel.find("control/include[@content='AbyssNativeDefaultDialogButton']/..")
        values = {v.get("name"): v.get("value") for v in action.findall("include/param")}
        self.assertEqual((values["id"], values["onclick"]), ("9901", "Action(Close)"))
        self.assertEqual(view.findtext("onload"), "SetFocus(9901)")
        self.assertEqual((values["width"], values["height"]), ("168", "58"))
        for axis, offset in (("width", "left"), ("height", "top")):
            self.assertEqual(int(panel.findtext(axis))-int(action.findtext(offset))-int(values[axis]), 30)
        note = panel.find("control[label='$INFO[Window.Property(CB1.LldvDetailNote)]']")
        self.assertGreaterEqual(int(action.findtext("top"))-int(note.findtext("top"))-int(note.findtext("height")), 16)
        self.assertIsNotNone(view.find(".//control[@id='1000']/onclick[.='Action(Close)']"))

    def test_native_dialog_action_size_and_spacing(self):
        xml = self.skin / "xml"
        tpl = ET.parse(xml / "Includes.xml").find("./include[@name='AbyssNativeDefaultDialogButton']")
        self.assertEqual(tpl.findtext("param[@name='height']"), "62")
        self.assertEqual(tpl.findtext("param[@name='font']"), "abyss21")
        for path in xml.glob("*.xml"):
            doc = ET.parse(path)
            for row in doc.findall(".//control[@type='grouplist']"):
                buttons = row.findall("include[@content='AbyssNativeDefaultDialogButton']")
                if not buttons:
                    continue
                self.assertGreaterEqual(int(row.findtext("itemgap", "0")), 8, path.name)
                for button in buttons:
                    height = button.find("param[@name='height']")
                    if height is not None and height.get("value", "").isdigit():
                        self.assertLessEqual(int(height.get("value")), 76, path.name)

    def test_native_action_rails_have_room_on_both_sides(self):
        xml = self.skin / "xml"
        for name in ("DialogVideoManager", "DialogAddonSettings", "DialogColorPicker", "FileBrowser"):
            slot = "control[@type='grouplist']/include[@content='AbyssNativeDefaultDialogButton']"
            panel = ET.parse(xml / f"{name}.xml").find(f".//{slot}/../..")
            rail = panel.find(f"{slot}/..")
            self.assertEqual(int(panel.findtext("width")) - int(rail.findtext("left"))
                             - int(rail.findtext("width")), 20, name)
            for button in rail.findall("include[@content='AbyssNativeDefaultDialogButton']"):
                self.assertEqual(button.find("param[@name='width']").get("value"), rail.findtext("width"))
        marks = ET.parse(xml / "VideoOSDBookmarks.xml")
        buttons = marks.find(".//control[@id='9001']")
        start = int(buttons.findtext("top"))
        self.assertGreaterEqual(start, 8)
        self.assertLessEqual(start + int(buttons.findtext("height")),
                             int(marks.findtext(".//control[@id='11']/top")) - 8)

    def test_player_info_rim_on_popups_and_docked_menus(self):
        media = Path(__file__).resolve().parents[2] / "projects/Generic/filesystem/usr/share/kodi/media/cb1"
        for name, colour in zip(("Vert", "Ink", "Altair", "Frost", "Boreal"),
                                ("FF26343E", "FF17263F", "FF152336", "FF182D47", "FF152B45")):
            palette = ET.parse(media / (name + ".xml"))
            self.assertEqual(palette.findtext("color[@name='CB1Edge']"), colour)
            self.assertTrue((self.skin / "media/abyss" / f"edge-{name}.png").is_file())
        includes = ET.parse(self.skin / "xml/Includes.xml")
        for key in ("AbyssNativeDialogBackground", "AbyssSelectorFrame", "AbyssPaletteMenu",
                    "AbyssSortMenu"):
            template = includes.find(f"include[@name='{key}']")
            role = "CB1SheetEdge" if key == "AbyssSortMenu" else "CB1Edge"
            self.assertIsNotNone(template.find(f".//bordertexture[@colordiffuse='{role}']"), key)
        side = includes.find("include[@name='AbyssNativeMediaMenuCommon']")
        edge = side.find("control/texture[@colordiffuse='1DA0C1EB']/..")
        self.assertEqual((edge.findtext("left"), edge.findtext("width")), ("519", "1"))
        for name in ("DialogButtonMenu", "DialogContextMenu", "DialogKeyboard", "DialogNotification",
                     "Custom_1120_Abyss", "Custom_1121_Sections", "Custom_1122_Reset", "Custom_1123_Options",
                     "Custom_1127_HomeRows"):
            root = ET.parse(self.skin / "xml" / (name + ".xml"))
            if name in ("Custom_1120_Abyss", "DialogButtonMenu"):
                rims = root.findall(".//texture[.='$INFO[System.CB1Palette,abyss/edge-,.png]']")
                self.assertEqual(len(rims), 1 if name == "Custom_1120_Abyss" else 12, name)
                self.assertTrue(all(i.get("infill") == "false" and i.get("border") == "20" for i in rims))
                self.assertIsNone(root.find(".//texture[@colordiffuse='CB1Bottom']/../bordertexture"))
                continue
            frames = root.findall(".//bordertexture[@colordiffuse='CB1Edge']/..")
            frames += root.findall(".//bordertexture[@colordiffuse='CB1SheetEdge']/..")
            self.assertTrue(frames, name)
            for image in frames:
                self.assertEqual(image.findtext("bordersize"), "1")
                self.assertEqual(image.get("type"), "image")

    def test_bottom_seek_and_hardware_card(self):
        xml = self.skin / "xml"
        ribbon = ET.parse(xml / "DialogSeekBar.xml")
        for doc in (ribbon, ET.parse(xml / "VideoOSD.xml")):
            track = doc.find(".//control[@id='9870']")
            self.assertIsNotNone(track)
            self.assertEqual(len(track.findall(".//control[@id='9872']/control[@id='9873']")), 1)
            # 9874 opts into the native "min/s" formatter. The skin supplies
            # a unitless delta and a centred zero on cancellation.
            self.assertIsNone(track.find(".//control[@id='9874']"))
            bubble = track.find(".//control[@id='9873']")
            caption, = bubble.findall("control[@type='label']")
            self.assertEqual("$VAR[AbyssSeekDelta]", caption.findtext("label"))
            self.assertEqual(("abyss18", "center", "0", bubble.findtext("width")),
                             tuple(caption.findtext(k) for k in ("font", "align", "left", "width")))
            self.assertEqual(("26", "88", "50"), tuple(bubble.findtext(k) for k in ("left", "width", "height")))
            # Kodi zooms in parent space. SeekCursor can move this group
            # independently of the playhead at the two ends of the track.
            zooms = bubble.findall("animation[@effect='zoom']")
            self.assertEqual([a.text for a in zooms], ["Visible", "Hidden"])
            for animation in zooms:
                self.assertEqual(animation.get("center"), "auto")
            self.assertFalse(any("Chevron" in (n.text or "") for n in bubble.iter("texture")))
            self.assertFalse(caption.findall("animation"))
            left, right, middle = bubble.findall("control[@type='image']")
            for part in (left, right, middle):
                self.assertEqual("$VAR[AbyssVideoTrack]", part.find("texture").get("colordiffuse"))
            span = float(middle.findtext("width"))
            width = int(right.findtext("left")) + int(right.findtext("width")) - int(left.findtext("left"))
            self.assertEqual(54, width)
            for limit, target in [(10, 64), (100, 74), (1000, 88)]:
                def effect(part, reduced):
                    cond = f"$EXP[AbyssSeekAtLeast{limit}] + " + ("" if reduced else "!") + "Skin.HasSetting(Abyss.Reduce)"
                    anim = part.find(f"animation[@condition='{cond}']")
                    self.assertEqual("Conditional", anim.text)
                    self.assertEqual("0" if reduced else "119", anim.get("time"))
                    return float(anim.get("end").split(",")[0])
                for part in (left, right, middle):
                    self.assertEqual(effect(part, False), effect(part, True))
                self.assertEqual(-effect(left, False), effect(right, False))
                width += 2 * effect(right, False)
                span *= effect(middle, False)/100
                self.assertEqual(target, width)
                self.assertAlmostEqual(width - 50, span, places=3)
            self.assertIn("Player.Seeking", bubble.findtext("visible"))
            self.assertIn("Skin.TimerIsRunning(abyssseekdelta)", bubble.findtext("visible"))
            for cid in (9870, 9871, 9872, 9873, 9875):
                self.assertEqual(len(doc.findall(f".//control[@id='{cid}']")), 1)
        includes = ET.parse(xml / "Includes.xml")
        values = includes.findall("./variable[@name='AbyssSeekDelta']/value")
        self.assertEqual(["$INFO[Player.SeekStepSize(secs)]", "0", "$INFO[Player.SeekOffset(secs)]",
                          "$INFO[Player.SeekStepValue(secs)]", "0"],
                         [value.text for value in values])
        self.assertIn("String.IsEmpty(Player.SeekStepValue)", values[1].get("condition"))
        offset = values[2].get("condition")
        self.assertIn("!Integer.IsEqual(Player.SeekOffset(hh:mm:ss),0)", offset)
        self.assertNotIn(",+0", offset)
        for limit in (10, 100, 1000):
            width = includes.findtext(f"./expression[@name='AbyssSeekAtLeast{limit}']")
            self.assertIn(offset, width)
            self.assertNotIn(",+0", width)
        timer = ET.parse(xml / "Timers.xml").find("./timer[name='abyssseekdelta']")
        self.assertIn("Player.Seeking", timer.findtext("reset"))
        self.assertIn("!Player.HasVideo", timer.findtext("stop"))
        self.assertIn("!Window.IsVisible(videoosd)", ribbon.findtext(".//control[@id='9870']/visible"))
        self.assertIsNotNone(ribbon.find(".//control[info='Player.Chapters']"))
        self.assertIn("Player.Seeking", ET.parse(xml / "Custom_1109_TopBarOverlay.xml").findall("visible")[-1].text)
        osd_actions = [a.text.lower() for a in ET.parse(xml / "VideoOSD.xml").iter("onclick") if a.text]
        self.assertNotIn("activatewindow(videobookmarks)", osd_actions)
        self.assertIn("activatewindow(teletext)", osd_actions)
        compact = ET.parse(xml / "Custom_1128_System.xml")
        self.assertIn("ActivateWindow(SystemInfo)", [c.text for c in compact.findall(".//onclick")])
        self.assertIsNotNone(compact.find(".//control[texture='abyss/kodi-white.png']"))
        # The co-branded logo belongs exclusively to the expanded top-left menu.
        logos = [path for path in self.skin.rglob("*.xml")
                 if b"abyss/libreelec-cb1-white.png" in path.read_bytes()]
        self.assertEqual(logos, [xml / "Custom_1120_Abyss.xml"])
        info = ET.parse(xml / "SettingsSystemInfo.xml")
        self.assertIsNotNone(info.find(".//control[texture='abyss/libreelec-white.png']"))
        self.assertIsNotNone(info.find(".//control[texture='abyss/kodi-white.png']"))
        for cid in (*range(2, 14), *range(94, 103), 30, 104):
            self.assertIsNotNone(info.find(f".//control[@id='{cid}']"))
        self.assertIsNone(info.find(".//control[@id='103']"))
        # Navigation outside the tabs must keep Kodi's last page visible.
        self.assertEqual(info.findtext(".//control[@id='104']/visible"), "ControlGroup(300).HasFocus(95)")
        self.assertEqual(info.findtext(".//control[@id='102']/visible"), "ControlGroup(300).HasFocus(101)")
        self.assertEqual(info.findtext(".//control[@id='30']/visible"), "ControlGroup(300).HasFocus(100)")
        self.assertEqual(info.findtext(".//control[@id='8309']/onclick"), "SetFocus(300)")
        self.assertEqual(info.findtext(".//control[@id='8320']/ondown"), "300")
        for cid in range(2, 14):
            show = info.findtext(f".//control[@id='{cid}']/../visible")
            self.assertEqual(show, f"!ControlGroup(300).HasFocus(95) + !String.IsEmpty(Control.GetLabel({cid}))")
        for key in ("Memory", "Storage"):
            bars = {bar.findtext("visible"): bar.findtext("width")
                    for bar in info.findall(".//control[@type='image']")
                    if f"Abyss.Info.{key}Percent" in bar.findtext("visible", "")}
            self.assertEqual(len(bars), 100)
            self.assertEqual(bars[f"String.IsEqual(Window(Home).Property(Abyss.Info.{key}Percent),100)"], "587")
        self.assertNotIn(".getControl(", (self.skin / "summary.py").read_text())

    def test_appearance_has_five_previews_and_no_motion_switch(self):
        xml = self.skin / "xml"
        panel = ET.parse(xml / "Custom_1125_Appearance.xml")
        self.assertIsNone(panel.find(".//control[@id='25']"))
        self.assertEqual(panel.findtext(".//control[@id='24']/ondown"), "27")
        self.assertEqual(panel.findtext(".//control[@id='27']/onclick"), "RunScript(skin.abyss,sounds)")
        self.assertEqual(panel.findtext(".//control[@id='27']/ondown"), "26")
        self.assertEqual(panel.findtext(".//control[@id='26']/onup"), "27")
        for name in ("Ink", "Slate", "Frost", "Altair", "Boreal"):
            self.assertIsNotNone(panel.find(f".//control[label='[B]{name}[/B]']"))
        self.assertTrue((self.skin/"media/abyss/demo-ring.png").is_file())

    def test_palette_reload_restores_the_appearance_entry_only_from_the_drawer(self):
        drawer = ET.parse(self.skin / "xml/Custom_1120_Abyss.xml")
        entry = drawer.find(".//control[onclick='RunScript(skin.abyss,configure)']").get("id")
        self.assertEqual(entry, "37")
        hooks = Path(__file__).resolve().parents[2] / "packages/mediacenter/kodi-theme-Estuary/theme_hooks.py"
        for appearance, drawer_open in ((False, False), (True, False), (True, True)):
            with self.subTest(appearance=appearance, drawer=drawer_open):
                xbmc, gui = Mock(), Mock()
                gui.Dialog.return_value.select.return_value = 1
                xbmc.getCondVisibility.side_effect = (appearance, drawer_open)
                xbmc.Monitor.return_value.waitForAbort.return_value = False
                xbmc.getInfoLabel.return_value = "Vert"
                rpc = Mock(side_effect=[{"value": 1}, True])
                runpy.run_path(str(hooks), {"xbmc": xbmc, "xbmcgui": gui, "rpc": rpc})["choose_theme"]()
                actions = [c.args[0] for c in xbmc.executebuiltin.call_args_list]
                if drawer_open:
                    self.assertEqual(actions[-3:], ["ActivateWindow(1120)", f"SetFocus({entry})",
                                                    "ActivateWindow(1125)"])
                elif appearance:
                    self.assertEqual(actions, ["Dialog.Close(1125,true)", "ActivateWindow(1125)"])
                else:
                    self.assertEqual(actions, [])

    def test_power_popup_replaces_drawer_and_keeps_native_actions(self):
        before, after = [ET.parse(root / "xml/DialogButtonMenu.xml") for root in (self.base, self.skin)]
        native = before.findall(".//item")
        shutdown = next(item for item in native if item.findtext("onclick") == "Powerdown()")
        native.remove(shutdown)
        blank, screen, off, *others = after.findall(".//item")
        paired = "String.IsEqual(Window(Home).Property(CB1.DisplayReady),1)"
        self.assertEqual(blank.findtext("visible"), "!" + paired)
        self.assertEqual(screen.findtext("visible"), paired)
        self.assertEqual(off.findtext("visible"), shutdown.findtext("visible"))
        self.assertEqual([x.findtext("visible") for x in others],
                         [x.findtext("visible") for x in native])
        self.assertEqual(after.findtext("defaultcontrol"), "9000")
        self.assertEqual(after.findtext(".//control[@id='9001']/onclick"), "Back")
        self.assertEqual(after.findtext(".//control[@id='9000']/onleft"), "9001")
        self.assertFalse(any("DialogPopupOpenClose" in (x.text or "") for x in after.iter("include")))
        self.assertIsNotNone(after.find(".//control[visible='!Window.IsVisible(1120)']"))
        self.assertEqual(after.findtext(".//control[@id='9000']/onup"), "9001")
        self.assertEqual(after.findtext(".//control[@id='9000']/ondown"), "9001")
        self.assertEqual([a.get("effect") for a in after.findall("animation")], ["fade", "fade"])
        self.assertEqual(len(after.findall(".//control[@type='list']")), 1)
        drawer = ET.parse(self.skin / "xml/Custom_1120_Abyss.xml")
        self.assertEqual([a.text for a in drawer.findall(".//control[@id='32']/onclick")],
                         ["ActivateWindow(shutdownmenu)"])

    def test_all_native_power_commands(self):
        def actions(root):
            menu = ET.parse(root / "xml/DialogButtonMenu.xml")
            return [(a.text, a.get("condition")) for a in menu.findall(".//item/onclick")]
        expected = actions(self.base)
        expected.remove(("Powerdown()", None))
        extra = []
        for action in ("blank", "screen", "off"):
            extra.extend([("Dialog.Close(shutdownmenu,true)", None), ("Dialog.Close(1120,true)", None),
                          (f"RunScript(special://xbmc/addons/service.cb1.remote/power.py,{action})", None)])
        self.assertEqual(actions(self.skin), extra + expected)
        power = Path(__file__).resolve().parents[2] / "projects/Generic/filesystem/usr/share/kodi/addons/service.cb1.remote/power.py"
        self.assertIn('xbmc.executebuiltin("Powerdown()")', power.read_text())

    def test_playback_and_timeshift(self):
        osd = ET.parse(self.skin / "xml/VideoOSD.xml")
        actions = {a.text for a in osd.findall(".//onclick")}
        self.assertIn("Action(PlayerProcessInfo)", actions)
        self.assertIn("Action(PlaybackModeMenu)", actions)
        self.assertIn("ActivateWindow(playerprocessinfo,omniphony)", actions)
        for name in ("VideoOSD", "DialogSeekBar"):
            doc = ET.parse(self.skin / f"xml/{name}.xml")
            self.assertFalse(doc.findall(".//texture[@colordiffuse='44A9D2FB']"))
        timeline = osd.find(".//control[@id='6000']")
        cursor = timeline.find("control[@id='87']")
        for bank in (201, 202, 203):
            self.assertEqual("87", osd.findtext(f".//control[@id='{bank}']/onup"))
        self.assertEqual("200", cursor.findtext("ondown"))
        self.assertEqual("StepBack", cursor.findtext("onleft"))
        self.assertEqual("StepForward", cursor.findtext("onright"))
        self.assertIn("!VideoPlayer.Content(LiveTV)", cursor.find("onright").get("condition"))
        native, selected = timeline.findall("control[action='seek']")
        self.assertTrue(selected.findtext("visible").startswith("Control.HasFocus(87)"))
        self.assertGreater(int(selected.findtext("height")), int(native.findtext("height")))
        track = osd.find(".//control[@id='9870']")
        for slider in (native, selected):
            self.assertEqual(slider.findtext("width"), track.findtext("width"))
            self.assertEqual(slider.findtext("left"), track.findtext("left"))
            for tag in ("textureslidernib", "textureslidernibfocus"):
                self.assertEqual(slider.find(tag).get("colordiffuse"), "00FFFFFF")
        self.assertEqual(2, len(timeline.findall(".//action[.='pvr.seek']")))
        self.assertIsNotNone(osd.find(".//info[.='Player.Chapters']"))
        self.assertEqual({"seek", "pvr.seek"}, {a.text for a in timeline.iter("action")})

    def test_native_settings(self):
        controls = ET.parse(self.skin / "xml/SettingsCategory.xml")
        for cid in (2, 3, 5, 6, 7, 8, 9, 10, 11, 13, 14, 15, 20, 60):
            self.assertEqual(1, len(controls.findall(f".//control[@id='{cid}']")))

    def test_category_header_and_level_share_the_settings_rail(self):
        controls = ET.parse(self.skin / "xml/SettingsCategory.xml")
        def find(cid):
            return controls.find(f".//control[@id='{cid}']")
        self.assertEqual(find(830).findtext("left"), find(20).findtext("left"))
        self.assertEqual(find(8300).findtext("width"), find(20).findtext("width"))
        self.assertEqual(find(20).findtext("align"), "center")
        self.assertEqual(find(20).findtext("onclick"), "SettingsLevelChange")
        self.assertEqual(find(10).findtext("alttexturefocus"), "abyss/category-line.png")
        midpoints = {2 * int(find(cid).findtext("top")) + int(find(cid).findtext("height")) for cid in (6, 20)}
        self.assertEqual(len(midpoints), 1)

    def test_art_and_focus_follow_the_empty_panel_not_its_child(self):
        home = ET.parse(self.skin / "xml/Home.xml")
        panel = home.find(".//control[@id='516']/..")
        self.assertIn("!Control.IsVisible(5400)", panel.findtext("visible"))
        condition = f"Control.IsVisible({panel.get('id')})"
        self.assertEqual(home.findtext("./controls/control[2]/visible"), "!" + condition)
        for doc in (home, ET.parse(self.skin / "xml/Timers.xml")):
            xml = ET.tostring(doc.getroot(), encoding="unicode")
            self.assertIn(condition, xml)
            self.assertNotIn("Control.IsVisible(516)", xml)

    def test_empty_home_offers_video_and_music_sources(self):
        home = ET.parse(self.skin / "xml/Home.xml")
        for cid, source in ((516, "video"), (518, "music")):
            button = home.find(f".//control[@id='{cid}']")
            self.assertIn(f"sources://{source}/", button.findtext("onclick"))
            self.assertIn(button.findtext("ondown"), {"518", "517"})
        self.assertEqual(home.findtext(".//control[@id='517']/onup"), "518")

    def test_shelf_views_keep_native_list_navigation(self):
        includes = ET.parse(self.skin / "xml/Includes.xml")
        for view, native, control in (("AbyssPictureStrip", "53_Shift", "53"),
                                      ("AbyssShelfList", "55_WideList", "55")):
            def bindings(name):
                elem = includes.find(f"include[@name='{name}']//control[@id='{control}']")
                return [(x.tag, x.attrib, x.text) for x in elem if x.tag.startswith("on") or x.tag in
                        {"viewtype", "pagecontrol", "focusposition", "movement", "orientation", "visible", "scrolltime"}]
            self.assertEqual(bindings(view), bindings("AbyssNativeView_" + native))
        photos = includes.find("include[@name='AbyssPictureStrip']")
        for control in photos.findall(".//control[texture='$INFO[ListItem.FileNameAndPath]']"):
            self.assertIn("!ListItem.IsFolder", control.findtext("visible"))
            self.assertEqual(control.find("texture").get("background"), "true")
        files = ("MyPlaylist", "MyPics", "MyMusicNav")
        for name in files:
            doc = ET.parse(self.skin / f"xml/{name}.xml")
            self.assertEqual(len(doc.findall(".//include[.='AbyssShelfList']")), 1)

    def test_playback_slider_fits_the_native_track(self):
        settings = ET.parse(self.skin / "xml/DialogSettings.xml")
        slider = settings.find(".//control[@id='13']")
        for suffix in ("", "focus", "disabled"):
            path = self.skin / "media" / slider.findtext("textureslidernib" + suffix)
            self.assertLessEqual(int.from_bytes(path.read_bytes()[20:24], "big"), int(slider.findtext("sliderheight")))

    def test_carousel_and_transitions(self):
        includes = ET.parse(self.skin / "xml/Includes.xml")
        lists = [item for section in includes.findall("./include") if section.get("name", "").startswith("AbyssRow")
                 for item in section.findall("control/control[@type='fixedlist']")]
        self.assertEqual(8 + self.genres["SLOTS"], len(lists))
        for row in lists:
            self.assertEqual("1", row.findtext("focusposition"))
            index = int(row.get("id")) - 5108
            if index < 0:
                self.assertIsNotNone(row.find("content"))
            else:
                check = f"String.IsEqual(Skin.String(Abyss.UserGenre{index}),1)"
                self.assertEqual(f"AbyssHandGenre{index}", row.findtext(f"include[@condition='{check}']"))
                self.assertEqual(f"AbyssAutoGenre{index}", row.findtext(f"include[@condition='!{check}']"))
                hand = includes.find(f"include[@name='AbyssHandGenre{index}']/content")
                self.assertNotIn("sortby",hand.attrib)
                provider = includes.find(f"include[@name='AbyssAutoGenre{index}']/content")
                self.assertEqual(hand.text,provider.text)
                self.assertEqual(f"$INFO[Window(Home).Property(Abyss.Genre{index}Path)]", provider.text)
                self.assertEqual(("dateadded", "descending", "0", "never"),
                                 tuple(provider.get(k) for k in ("sortby", "sortorder", "limit", "browse")))
                group = includes.find(f"include[@name='AbyssRowGenre{index}']/control")
                self.assertEqual(f"!String.IsEmpty(Window(Home).Property(Abyss.Genre{index}))",
                                 group.findtext("visible"))
            if index >= 0 or row.findtext("content") == "special://skin/playlists/abyss_recent_shows.xsp":
                self.assertEqual(["Action(Info)"], [a.text for a in row.findall("onclick")])
                self.assertIn("DBType,tvshow", row.find("onclick").get("condition"))
            else:
                if row.findtext("content") == "musicdb://recentlyaddedalbums/":
                    self.assertIn("RunScript(skin.abyss,album,", row.findtext("onclick"))
                    self.assertIn("DBType,album", row.find("onclick").get("condition"))
                else:
                    self.assertIsNone(row.find("onclick"))
        for ms in (131, 200, 115, 58, 105, 110, 113, 130):
            self.assertEqual(str(ms), includes.findtext(f"include[@name='AbyssTime{ms}']/scrolltime"))
        home = ET.parse(self.skin / "xml/Home.xml")
        self.assertEqual("0", home.findtext(".//control[@id='510']/itemgap"))
        self.assertIsNotNone(home.find(".//control[@id='516']"))

    def test_home_and_details_share_full_width_fanart_without_a_side_mask(self):
        for window, texture in (("Home", "$VAR[AbyssBackdrop]"), ("DialogVideoInfo", "$INFO[ListItem.Art(fanart)]")):
            xml = ET.parse(self.skin / f"xml/{window}.xml")
            images = xml.findall(".//control[@type='image']")
            self.assertFalse(any(x.findtext("texture").endswith("hero-shade.png") for x in images))
            fanart = next(x for x in images if x.findtext("texture") == texture)
            self.assertEqual(["0", "0", "1920", "1080", "scale"],
                             [fanart.findtext(k) for k in ("left", "top", "width", "height", "aspectratio")])
            self.assertTrue(any(x.findtext("texture") == "abyss/floor.png" and x.findtext("width") == "1920"
                                for x in images))

    def test_each_home_hero_moves_as_one_on_horizontal_steps(self):
        home = ET.parse(self.skin / "xml/Home.xml")
        blocks = home.findall(".//control[label='$VAR[AbyssHomePlot]']/..")
        self.assertEqual(len(blocks), 8 + self.genres["SLOTS"])
        # A single parent keeps the poster alive when changing rows.
        self.assertIsNotNone(home.find(".//control[texture='$VAR[AbyssClearLogo]']"))
        parents = home.findall(".//control[label='$VAR[AbyssHomePlot]']/../..")
        self.assertEqual(len(parents), 1)
        seed, enter = parents[0].findall("animation")
        cue = seed.get("condition")
        for cid in range(5100, 5100 + len(blocks)):
            for term in (f"Control.HasFocus({cid})", f"Container({cid}).OnNext",
                         f"Container({cid}).OnPrevious", f"Integer.IsGreater(Container({cid}).NumItems,1)",
                         "!Skin.HasSetting(Abyss.Reduce)"):
                self.assertIn(term, cue)
            self.assertEqual(enter.get("condition"), f"![{cue}]")
            self.assertEqual(enter.get("reversible"), "false")
            slide = enter.find("effect[@type='slide']")
            self.assertEqual(slide.get("start"), seed.find("effect[@type='slide']").get("end"))
            self.assertEqual((slide.get("time"), slide.get("end")), ("238", "0,0"))

    def test_home_cascade_uses_final_timings_and_skips_the_header_from_tabs(self):
        xml = self.skin / "xml"
        home, includes = (ET.parse(xml / name) for name in ("Home.xml", "Includes.xml"))
        for name in ("MyVideoNav", "Custom_1126_Shows", "MyPVRGuide"):
            marker = ET.parse(xml / (name + ".xml")).find("onunload[.='SetProperty(Abyss.QuickHome,1,home)']")
            self.assertIn("Window.Next(home)", marker.get("condition"))
            self.assertIn("Control.IsVisible(", marker.get("condition"))
        self.assertIsNone(ET.parse(xml / "Settings.xml").find("onunload[.='SetProperty(Abyss.QuickHome,1,home)']"))
        self.assertIsNotNone(home.find("onload[.='ClearProperty(Abyss.QuickHome,home)']"))
        self.assertIsNotNone(home.find("onunload[.='ClearProperty(Abyss.Entry,home)']"))
        row = includes.find(".//control[@id='5100']")
        for count in (5, 6, 17, 7, 8):
            spec = row.find(f"include[@content='AbyssList{count}']/param")
            self.assertEqual(spec.get("value"), "5100")
            layout = includes.find(f"include[@name='AbyssArtwork{count}']")
            for kind in ("itemlayout", "focusedlayout"):
                param = layout.find(f"{kind}//include[@content='AbyssTileEntry{count}']/param")
                self.assertEqual(param.get("value"), "$PARAM[rail]")
        for slot in range(10):
            position = includes.findtext(f".//control[@id='5100{slot}']/label")
            self.assertEqual(position, f"$INFO[Container(5100).ListItemPosition({slot}).CurrentItem]")
        for count in (5, 6, 17, 7, 8):
            tiles = includes.find(f"include[@name='AbyssTileEntry{count}']")
            for mode, end in (("full", 692), ("tab", 230)):
                delays = []
                for anim in tiles.findall("animation"):
                    if f"Property(Abyss.Entry),{mode})" not in anim.get("condition"):
                        continue
                    self.assertEqual(anim.get("reversible"), "false")
                    slide = anim.find("effect[@type='slide']")
                    delays.append(int(slide.get("delay")))
                    self.assertIn(f"ListItem.CurrentItem,Control.GetLabel($PARAM[rail]{len(delays)})", anim.get("condition"))
                self.assertEqual(sorted(set(delays)), delays)
                self.assertEqual(len(delays), 7 if count == 17 else count)
                self.assertEqual(delays[-1] + int(slide.get("time")), end)
        drops = home.findall(".//effect[@type='slide'][@start='0,-78']/..")
        self.assertTrue(drops)
        self.assertTrue(all("Abyss.Entry),full)" in a.get("condition") for a in drops))
        timer = ET.parse(xml / "Timers.xml").find("timer[name='abyssentry']")
        self.assertIn("ListItem.CurrentItem", timer.findtext("onstart"))
        self.assertIn("!Integer.IsEqual(ListItem.CurrentItem,Window(Home).Property(Abyss.EntryIndex))",
                      timer.findtext("stop"))
        self.assertEqual(timer.findtext("onstop"), "ClearProperty(Abyss.Entry,home)")

    def test_home_tile_titles_keep_their_weight_when_focus_moves(self):
        xml = ET.parse(self.skin / "xml/Includes.xml")
        for count in (5, 6, 17, 7, 8):
            row = xml.find(f"include[@name='AbyssArtwork{count}']")
            for layout in ("itemlayout", "focusedlayout"):
                title = next(x for x in row.findall(f"{layout}//control[@type='label']")
                             if "ListItem.Label" in x.findtext("label"))
                self.assertEqual(("abyss18", "[B]$INFO[ListItem.Label][/B]"),
                                 (title.findtext("font"), title.findtext("label")))
                self.assertEqual(layout == "focusedlayout", title.findtext("scroll") == "true")

    def test_genre_catalogue_uses_one_provider_for_movies_and_shows(self):
        def directory(path):
            if "movies" in path:
                return [{"label": name, "file": path + "2/"} for name in (" Action ", "Action", "")]
            return [{"label": "ACTION", "file": path + "8/"},
                    {"label": "Science-fiction", "file": path + "4/"}]
        genres = self.genres["catalogue"](directory, "Animation")
        self.assertEqual(["gaction", "gscience-fiction"], list(genres))
        self.assertEqual(("Action", "multipath://videodb%3A%2F%2Fmovies%2Fgenres%2F2%2F/"
                          "videodb%3A%2F%2Ftvshows%2Fgenres%2F8%2F/"), genres["gaction"])
        self.assertEqual("videodb://tvshows/genres/4/", genres["gscience-fiction"][1])
        self.assertEqual({}, self.genres["catalogue"](lambda _: [], "Animation"))

    def test_home_wraps_each_shelf_without_browse_items(self):
        includes = ET.parse(self.skin / "xml/Includes.xml")
        for cid in range(5100, 5108 + self.genres["SLOTS"]):
            rail = includes.find(f".//control[@id='{cid}'][@type='fixedlist']")
            self.assertEqual("8102", rail.findtext("onback"))
            self.assertEqual("8101", rail.findall("onback")[1].text)
            for key in ("onleft", "onright"):
                routes = rail.findall(key)
                self.assertEqual([str(cid)], [r.text for r in routes])
                self.assertIsNone(routes[0].get("condition"))
            self.assertIsNotNone(rail.find("include[.='AbyssTime200']"))
            for source in rail.findall("content"):
                self.assertEqual(("0", "never"), (source.get("limit"), source.get("browse")))
                if source.text.startswith("special://skin/"):
                    playlist = ET.parse(self.skin / source.text.removeprefix("special://skin/"))
                    self.assertIsNone(playlist.find("limit"))
        recently = includes.find(".//control[@id='5102']/content")
        self.assertEqual("videodb://movies/titles/", recently.text)
        self.assertEqual(("dateadded", "descending"), (recently.get("sortby"), recently.get("sortorder")))
        for cid, row in ((5100, "Resume"), (5101, "Episodes")):
            group = includes.find(f"./include[@name='AbyssRow{row}']/control")
            visible = group.findtext("visible")
            self.assertIn(f"Container({cid}).NumItems", visible)
            self.assertIn(f"Container({cid}).IsUpdating", visible)
            self.assertIn(f"Abyss.{row}Reload", visible)
            rail = group.find(f".//control[@id='{cid}']")
            self.assertIsNone(rail.find("onclick"))
            source, = rail.findall("content")
            self.assertEqual(f"$VAR[Abyss{row}URL]", source.text)
            path = includes.find(f"./variable[@name='Abyss{row}URL']/value")
            self.assertIn(f"!Skin.HasSetting(Abyss.Row{row})", path.get("condition"))
            self.assertIn(f"Abyss.{row}Reload),detach", path.get("condition"))
            if row == "Resume":
                self.assertEqual(("lastplayed", "descending"), (source.get("sortby"), source.get("sortorder")))
                values = includes.find("./variable[@name='AbyssResumeURL']")
                self.assertEqual(values[-2].text.count("_12w.xsp"), 2)
                self.assertIsNone(values[-1].text)
                paths = path.text.removeprefix("multipath://").strip("/").split("/")
                self.assertEqual(["special://skin/playlists/inprogress_movies.xsp",
                                  "special://skin/playlists/abyss_resume_episodes.xsp"], list(map(unquote, paths)))
                for playlist in paths:
                    file = self.skin / unquote(playlist).removeprefix("special://skin/")
                    self.assertIsNone(ET.parse(file).find("limit"))
            else:
                self.assertEqual("plugin://skin.abyss/next/", path.text)
                self.assertIsNone(source.get("sortby"))

    def test_next_episode_prefers_resumes_and_limits_unwatched_per_started_series(self):
        shows = [dict(tvshowid=n, episode=7, watchedepisodes=1, lastplayed="2026-01-02")
                 for n in range(1, 45)]
        shows[12]["lastplayed"] = "2026-01-03"
        shows.extend([dict(tvshowid=88, episode=3, watchedepisodes=3, lastplayed="2026-01-04"),
                      dict(tvshowid=89, episode=3, watchedepisodes=0, lastplayed="")])

        def episode(show, number, resume=0):
            return dict(tvshowid=show, episodeid=show*10+number, season=1, episode=number,
                        title="Episode", showtitle="Series", label="Title", playcount=0,
                        lastplayed="2026-01-05" if resume else "", resume=dict(position=resume, total=800),
                        file=f"plugin://plugin.video.jellyfin/{show}/{number}")

        def query(method, **params):
            if method == "VideoLibrary.GetTVShows":
                return {"tvshows": shows}
            self.assertEqual(method, "VideoLibrary.GetEpisodes")
            rules = {r["field"]: (r["operator"], r["value"]) for r in params["filter"]["and"]}
            self.assertEqual(rules["season"], ("greaterthan", "0"))
            if "inprogress" in rules:
                self.assertEqual(rules["inprogress"][0], "true")
                return {"episodes": [episode(3, 5, 283)]}
            self.assertEqual(rules["playcount"], ("lessthan", "1"))
            self.assertEqual(params["limits"], {"end": 1})
            self.assertEqual(params["sort"], {"method": "episode", "order": "ascending"})
            return {"episodes": [episode(params["tvshowid"], 2)]}

        runtime, plugin, gui = Mock(), Mock(), Mock()
        runtime.rpc.side_effect = query
        modules = dict(xbmc=Mock(), xbmcgui=gui, xbmcplugin=plugin, sheets_runtime=runtime)
        with patch.dict(sys.modules, modules):
            runpy.run_path(str(self.skin / "episodes.py"))["listing"](42)
        handle, rows = plugin.addDirectoryItems.call_args.args
        self.assertEqual(handle, 42)
        self.assertEqual(len(rows), 44)
        self.assertEqual([row[0] for row in rows[:2]], [episode(3, 5)["file"], episode(13, 2)["file"]])
        self.assertEqual({row[0] for row in rows[1:]}, {episode(i, 2)["file"] for i in range(1, 45) if i != 3})
        gui.ListItem().getVideoInfoTag().setResumePoint.assert_called_once_with(283, 800)
        plugin.endOfDirectory.assert_called_once_with(42, cacheToDisc=False)

    def test_library_motion_keeps_both_view_buttons_live(self):
        for name in ("Custom_1126_Shows", "MyVideoNav"):
            doc = ET.parse(self.skin / f"xml/{name}.xml")
            wrapper, = doc.findall(".//postermotion/..")
            self.assertIsNone(wrapper.find("visible"))
            enabled = wrapper.findtext("postermotion")
            self.assertIn("!Skin.HasSetting(Abyss.Reduce)", enabled)
            self.assertIn("Control.HasFocus(8372)", enabled)
            self.assertIsNotNone(wrapper.find("control[@id='51']"))
            self.assertIsNone(wrapper.find(".//control[@id='8372']"))
            button, = doc.findall(".//control[@id='8372']")
            self.assertEqual("abyss/LayoutGrid.png", button.findtext("textureradioonfocus"))
            actions = {a.get("condition"): a.text for a in button.findall("onclick")}
            if name == "MyVideoNav":
                self.assertIn("Container.Content(movies) | Container.Content(tvshows)", enabled)
                self.assertIsNotNone(wrapper.find("control[@id='50']"))
                for a, b in ((50, 51), (51, 50)):
                    self.assertEqual(f"Container.SetViewMode({b})", actions[f"Control.IsVisible({a})"])
            else:
                rows = wrapper.findtext("posterrows")
                self.assertEqual(rows, button.findtext("selected"))
                self.assertEqual("SetProperty(Abyss.Rows,1)", actions["!" + rows])
                self.assertEqual("ClearProperty(Abyss.Rows)", actions[rows])
                self.assertIn("videodb://tvshows/titles/", doc.findtext(".//control[@id='8370']/onclick"))

    def test_shows_tab_uses_the_same_hero_and_opens_info_before_seasons(self):
        panel = ET.parse(self.skin / "xml/Custom_1126_Shows.xml").find(".//control[@id='51']")
        native = ET.parse(self.skin / "xml/MyVideoNav.xml").find(".//control[@id='51']")
        for layout in ("itemlayout", "focusedlayout"):
            grid, table = panel.findall(layout)
            rows = "String.IsEqual(Window.Property(Abyss.Rows),1)"
            self.assertEqual("!" + rows, grid.attrib.pop("condition"))
            self.assertEqual(rows, table.get("condition"))
            self.assertEqual(panel.findtext("width"), table.get("width"))
            self.assertEqual("90", table.get("height"))
            self.assertIsNotNone(table.find(".//label[.='$VAR[WatchedStatusVar]']"))
            default, = (node for node in native.findall(layout) if not node.get("condition"))
            for node in (default, grid):
                ET.indent(node, space="")
            self.assertEqual(ET.tostring(default).strip(), ET.tostring(grid).strip())
        self.assertEqual("Action(Info)", panel.findtext("onclick"))
        self.assertEqual("videodb://tvshows/titles/", panel.findtext("content"))
        self.assertEqual("never", panel.find("content").get("browse"))
        info = ET.parse(self.skin / "xml/DialogVideoInfo.xml")
        self.assertIsNotNone(info.find(".//control[@id='5106']/onclick[.='SetProperty(Abyss.OpenEpisodes,1)']"))
        self.assertEqual("episode", info.find(".//control[@id='5104']/content").get("sortby"))
        self.assertIsNone(info.find(".//animation[@type='Hidden']/effect[@type='zoom']"))
        timer = ET.parse(self.skin / "xml/Timers.xml").find("timer[name='AbyssOpenEpisodes']")
        for check in ("Control.HasFocus(5106)", "Abyss.OpenEpisodes", "!Container(5104).IsUpdating",
                      "Integer.IsGreater(Container(5104).ListItem.DBID,0)", "Container(5106).ListItem.Season"):
            self.assertIn(check, timer.findtext("start"))
        self.assertEqual("SetFocus(5104)", timer.findall("onstart")[-1].text)

    def test_editor_keeps_focusable_list_while_moving_or_toggling(self):
        gui = Mock(WindowXMLDialog=object)
        with patch.dict(sys.modules, {"xbmc": Mock(), "xbmcgui": gui, "xbmcaddon": Mock()}):
            dialog = runpy.run_path(str(self.skin / "sections.py"))["Sections"]()
        dialog.zone = "Row"
        dialog.draft = {"Row": [["gaction", "Action", True], ["gdrame", "Drame", True]]}
        listing = Mock()
        listing.getSelectedPosition.return_value = 0
        dialog.getControl = Mock(return_value=listing)
        dialog.getFocusId = Mock(return_value=90)
        dialog.onClick(90)
        dialog.onAction(Mock(getId=lambda: 2))
        self.assertEqual(["gaction", "Action", False], dialog.draft["Row"][1])
        listing.selectItem.assert_called_once_with(1)
        listing.reset.assert_not_called()
        listing.getSelectedPosition.return_value = -1
        dialog.onClick(90)
        self.assertFalse(dialog.draft["Row"][1][2])

    def test_escape_and_menu_focus_are_scoped(self):
        keys = ET.parse(self.skin / "resources/keymaps/abyss-escape.xml")
        self.assertEqual({"Home", "MovieInformation", "Settings", "PlayerSettings", "MediaSettings",
                          "InterfaceSettings", "PVRSettings", "ServiceSettings", "GameSettings",
                          "SystemSettings", "Profiles", "EventLog", "SystemInfo", "Music", "MusicPlaylist"},
                         {node.tag for node in keys.getroot()})
        for node in keys.getroot():
            self.assertEqual("Back", node.findtext("keyboard/escape"))
        for name in ("Custom_1120_Abyss", "Custom_1125_Appearance", "MyVideoNav", "SettingsCategory",
                     "DialogVideoInfo", "SkinSettings", "Settings"):
            self.assertNotIn("FF72E79D", (self.skin / "xml" / (name + ".xml")).read_text(encoding="utf-8"))
        drawer = ET.parse(self.skin / "xml/Custom_1120_Abyss.xml")
        self.assertEqual(["80", "105"], [a.get("time") for a in drawer.findall("animation")])

    def test_animation_has_one_exclusive_row_across_movies_and_shows(self):
        labels = {"movies": ["Animation"], "tvshows": ["Anime", "Animation", "Dessins animés"]}

        def directory(path):
            root, _, query = path.partition("?")
            kind = urlsplit(root).netloc
            names = ["Action"] if query else ["Action", "Family"] + labels[kind]
            return [{"label": name, "file": root + str(i) + "/" + ("?" + query if query else "")}
                    for i, name in enumerate(names, 1)]

        rows = self.genres["catalogue"](directory, "Dessins animés")
        self.assertEqual(["gaction", "ganimation"], list(rows))
        self.assertEqual("Dessins animés", rows["ganimation"][0])
        for key, (_, url) in rows.items():
            parts = [urlsplit(unquote(part)) for part in url.removeprefix("multipath://").strip("/").split("/")]
            self.assertEqual(["movies", "tvshows"], [p.netloc for p in parts])
            for part in parts:
                xsp = json.loads(parse_qs(part.query)["xsp"][0])
                self.assertEqual(part.netloc, xsp["type"])
                if key == "gaction":
                    self.assertEqual("/genres/1/", part.path)
                    self.assertEqual({"type": "genres", "mixed": False}, xsp["group"])
                    join, op = "and", "isnot"
                else:
                    self.assertEqual("/titles/", part.path)
                    self.assertNotIn("group", xsp)
                    join, op = "or", "is"
                self.assertEqual({join: [{"field": "genre", "operator": op, "value": [name]}
                                         for name in sorted(labels[part.netloc])]}, xsp["rules"])
        self.assertEqual([rows["gaction"]], self.genres["bindings"](rows, "!ganimation|gaction"))

    def test_animation_only_in_one_library_leaves_the_other_untouched(self):
        def directory(path):
            if "movies" in path:
                return [{"label": "Animé", "file": path + "4/"}] if "?" not in path else []
            self.assertNotIn("?", path)
            return [{"label": "Anime Expo", "file": path + "5/"}]

        rows = self.genres["catalogue"](directory, "Animation")
        self.assertEqual({"ganimation", "ganime%20expo"}, set(rows))
        self.assertTrue(rows["ganimation"][1].startswith("videodb://movies/titles/?xsp="))
        self.assertEqual("videodb://tvshows/genres/5/", rows["ganime%20expo"][1])

    def test_genre_order_survives_missing_sources_and_new_ids(self):
        pref = "gaction|Resume|!ganimation|gdrame"
        choices = {"gdrame": ("Drame", "videodb://movies/genres/8/"),
                   "ganimation": ("Animation", "videodb://movies/genres/7/")}
        self.assertEqual([None, choices["gdrame"]], self.genres["bindings"](choices, pref))
        choices["gaction"] = ("Action", "videodb://tvshows/genres/92/")
        ordered = self.genres["order"]([["Resume", "Resume", True]], choices, pref)
        self.assertEqual(pref, self.genres["encode"](ordered, ""))
        self.assertEqual(["Genre0", "Resume", "Genre1"], [x[0] for x in self.genres["physical"](ordered)])
        self.assertEqual([choices["gaction"], choices["gdrame"]], self.genres["bindings"](choices, pref))
        names = self.genres["catalogue"](lambda p: [{"label": "Été, hiver | cinéma (TV)", "file": p+"7/"}],
                                         "Animation")
        self.assertNotRegex(next(iter(names)), "[,|() ]")

    def test_genre_shelves_prefetch_and_clear_stale_paths(self):
        kodi = Mock()
        kodi.getInfoLabel.return_value = ""
        props = {"Abyss.Row": "5100"}
        home = Mock()
        home.getProperty.side_effect = lambda key: props.get(key, "")
        home.setProperty.side_effect = props.__setitem__
        home.clearProperty.side_effect = props.pop
        shelves = self.genres["Shelves"](home)
        titles = [{"label": str(i), "file": f"videodb://movies/genres/{i}/"} for i in range(7)]
        kodi.executeJSONRPC.side_effect = lambda _: json.dumps({"result": {"files": titles}})
        with patch.dict(sys.modules, {"xbmc": kodi}):
            shelves.update(5108)
            self.assertIn("Abyss.Genre1Path", props)
            self.assertNotIn("Abyss.Genre2Path", props)
            props["Abyss.Row"] = "5108"
            shelves.update(5108)
            self.assertIn("Abyss.Genre2Path", props)
            self.assertEqual(2, kodi.executeJSONRPC.call_count)
            titles.clear()
            shelves.reload()
            self.assertEqual({"Abyss.Row": "5108"}, props)

    def test_reordering_in_drawer_refreshes_native_navigation(self):
        kodi = Mock()
        gui = Mock(WindowXMLDialog=object)
        gui.getCurrentWindowId.return_value = 10000
        with patch.dict(sys.modules, {"xbmc": kodi, "xbmcgui": gui, "xbmcaddon": Mock()}):
            refresh = runpy.run_path(str(self.skin / "sections.py"))["refresh"]
        refresh(False)
        kodi.executebuiltin.assert_not_called()
        gui.Window.return_value.setProperty.assert_called_once_with("Abyss.RefreshGenres", "1")
        refresh(True)
        kodi.executebuiltin.assert_called_once_with("ReloadSkin()")
        gui.getCurrentWindowId.return_value = 10035
        refresh(True)
        self.assertEqual(1, kodi.executebuiltin.call_count)

    def test_current_profile_and_video_identity(self):
        def read(name):
            return ET.parse(self.skin / "xml" / (name + ".xml"))
        for name in ("Home", "MyVideoNav", "Custom_1126_Shows", "DialogVideoInfo"):
            doc = read(name)
            who = doc.find(".//control[@type='label'][label='$INFO[System.ProfileName]']")
            chip = doc.find(".//control[@type='button'][label='$INFO[System.ProfileName]']")
            self.assertEqual(chip.findtext("enable"), "false")
            layers = doc.findall(".//control[@type='button'][label='$INFO[System.ProfileName]']/texturenofocus")
            self.assertEqual({layer.text for layer in layers}, {"abyss/tab-active.png", "abyss/header-clock.png"})
            self.assertEqual({layer.get("colordiffuse") for layer in layers},
                             {"$VAR[AbyssFlat]", "$VAR[AbyssGlassRight]", "FFFFFFFF"})
            self.assertIn("System.ProfileCount,1", who.findtext("visible"))
            self.assertIn("System.HasLoginScreen", who.findtext("visible"))
            clock = doc.find(".//control[label='[B]$INFO[System.Time][/B]']")
            self.assertLess(int(who.findtext("left")) + int(who.findtext("width")), int(clock.findtext("left")))
        for file in (self.skin/"xml").glob("*.xml"):
            self.assertNotIn("$INFO[System.Time(hh:mm)]", file.read_text(encoding="utf-8"), file.name)
        osd = read("VideoOSD")
        logo = osd.find(".//control[texture='$INFO[Player.Art(clearlogo)]']")
        fallback = osd.find(".//control[label='[B]$INFO[VideoPlayer.Title][/B]']")
        self.assertEqual("keep", logo.findtext("aspectratio"))
        self.assertEqual("!" + fallback.findtext("visible"), logo.findtext("visible"))
        self.assertIn("Player.Art(clearlogo)", fallback.findtext("visible"))

    def test_settings_back_and_restored_focus(self):
        xml = self.skin / "xml"
        for name in ("Settings", "SettingsCategory", "SettingsProfile", "EventLog"):
            doc = ET.parse(xml / f"{name}.xml")
            self.assertNotIn("$INFO[System.Time", ET.tostring(doc.getroot(), encoding="unicode"), name)
            if name in ("Settings", "SettingsCategory"):
                self.assertEqual(doc.find("defaultcontrol").get("always"), "false", name)
                self.assertEqual(doc.findtext(".//control[@id='8312']/onclick"), "ActivateWindow(Profiles)")
                self.assertEqual(doc.findtext(".//control[@id='8311']/onclick"), "ActivateWindow(EventLog)")
            if name == "Settings":
                for cid in (8340, 8341):
                    self.assertEqual(doc.findtext(f".//control[@id='{cid}']/onback"), "830")
        categories = ET.parse(xml / "SettingsCategory.xml")
        sections = ("PlayerSettings", "MediaSettings", "InterfaceSettings", "PVRSettings",
                    "ServiceSettings", "GameSettings", "SystemSettings")
        expected = [(f"Window.IsActive({section})", str(8300+i)) for i, section in enumerate(sections)]
        for cid in (3, 8320):
            links = categories.findall(f".//control[@id='{cid}']/onback")
            self.assertEqual([(link.get("condition"), link.text) for link in links], expected + [(None, "830")])
        level = categories.find(".//control[@id='20']")
        self.assertEqual(level.find("texturefocus").get("colordiffuse"), "CB1Focus")
        self.assertFalse(level.findtext("texturenofocus"))
        self.assertIsNotNone(categories.find(".//control[label='$INFO[Control.GetLabel(20)]']"))
        header = categories.find(".//control[@id='10']")
        self.assertEqual(header.findtext("focusedcolor"), "CB1Accent")
        # Support both the package pin and the local two-tone skin source.
        if (self.skin / "media/abyss/category-Ink.png").is_file():
            for name in ("Ink", "Vert", "Altair", "Frost", "Boreal"):
                face = header.find(f"include[.='AbyssCategoryFocus{name}']")
                self.assertEqual(face.get("condition"), f"String.IsEqual(System.CB1Palette,{name})")
            self.assertEqual(header.find("alttexturefocus").get("colordiffuse"), "CB1Track")
        else:
            self.assertEqual(header.findtext("texturefocus"), "abyss/corner.png")
            self.assertEqual(header.find("texturefocus").get("colordiffuse"), "CB1Focus")
            self.assertEqual(header.find("alttexturefocus").get("colordiffuse"), "CB1Accent")
        self.assertEqual(header.findtext("alttexturefocus"), "abyss/category-line.png")
        rows = categories.find(".//control[@id='5']")
        self.assertEqual(rows.findtext("onback"), "3")
        self.assertIsNone(rows.find("onright"))
        self.assertEqual(rows.findtext("pagecontrol"), "60")
        self.assertEqual(categories.findtext(".//control[@id='60']/onback"), "5")
        self.assertLess(int(categories.find(".//control[@id='6']/autoscroll").get("delay")), 5000)

    def test_select_dialog_close_and_disabled_streams(self):
        definitions = ET.parse(self.skin / "xml/Includes.xml")
        selector = definitions.find("include[@name='AbyssNativeDefaultDialogSelectLayout']")
        for cid in (3, 6, 9001):
            self.assertEqual(selector.findtext(f".//control[@id='{cid}']/onup"), "22003")
        self.assertEqual(selector.find(".//param[@name='close_return']").get("value"), "9001")
        for name in ("AbyssNativeDialogBackground", "AbyssSelectorFrame"):
            buttons = definitions.findall(f"include[@name='{name}']//control[@id='22003']")
            self.assertEqual(len(buttons), 2)
            for button in buttons:
                self.assertEqual(button.findtext("onclick"), "Action(close)")
                self.assertEqual(button.findtext("ondown"), "$PARAM[close_return]")
                self.assertEqual(button.find("texturefocus").get("colordiffuse"), "CB1Focus")
        rows = definitions.find("include[@name='AbyssNativeSettingsDialogLayout']")
        edges = [node for node in rows.findall(".//control[height='208']")
                 if node.findtext("visible", "").startswith("String.IsEqual(Window(Home).Property(settingsdialog_content),streamselection) | ")]
        self.assertEqual(len(edges), 2)
        for file in ("DialogConfirm", "DialogExtendedProgressBar"):
            bar = ET.parse(self.skin / f"xml/{file}.xml").find(".//control[@type='progress']")
            self.assertEqual(bar.find("midtexture").get("colordiffuse"), "CB1Tool")
            self.assertEqual(bar.find("texturebg").get("colordiffuse"), "CB1Rule")

    def test_native_navigation(self):
        def contract(root):
            for node in root.iter():
                if node.tag in ("control", "window") and not (node.get("type") == "image" and not node.get("id")):
                    yield node.tag, node.get("id"), node.get("type")
                if node.tag.startswith("on") or node.tag in ("action", "defaultcontrol", "menucontrol",
                                                             "enable", "content", "viewtype", "views"):
                    yield node.tag, node.attrib, (node.text or "").strip()
                if node.tag == "param" and ("click" in node.get("name", "") or "action" in node.get("name", "")):
                    yield node.tag, node.attrib

        def verify_header(name, themed):
            # Compare the rest of the input graph after checking the new X
            # destinations. A few lists previously wrapped to their own ID.
            if name == "TopBar":
                # Both the filtered base and the reflection are measured
                # by disabled labels. Neither may affect the input graph.
                path = ".//control[@type='button'][label='$INFO[System.ProfileName]']"
                wrapper = themed.find(path + "/../../..")
                layers = wrapper.findall("control/control/control")
                self.assertEqual(len(layers), 3)
                self.assertEqual([g.findtext("visible") for g in wrapper.findall("control")],
                                 ["Skin.HasSetting(Abyss.FlatButtons)", "!Skin.HasSetting(Abyss.FlatButtons)"])
                for measure in layers:
                    self.assertIsNone(measure.get("id"))
                    self.assertEqual(measure.findtext("enable"), "false")
                    self.assertEqual(measure.findtext("label"), "$INFO[System.ProfileName]")
                    self.assertFalse(any(c.tag.startswith("on") for c in measure))
                themed.find(path + "/../../../..").remove(wrapper)
                # Keep the native label and all input nodes in the contract check.
                face = themed.find(".//control[label='[B]$INFO[System.Time][/B]']")
                clocks = themed.findall(".//control[label='[B]$INFO[System.Time][/B]']/..")
                self.assertEqual([c.findtext("width") for c in clocks], ["138", "96"])
                rail = themed.find(".//control[label='[B]$INFO[System.Time][/B]']/../..")
                rail.insert(list(rail).index(clocks[0]), face)
                for wrapper in clocks:
                    self.assertIsNone(wrapper.get("id"))
                    self.assertEqual(wrapper.get("type"), "group")
                    self.assertEqual([c.get("type") for c in wrapper.findall("control")], ["group", "label"])
                    self.assertEqual([t.get("colordiffuse") for t in wrapper.findall("control/control/texture")],
                                     ["$VAR[AbyssFlat]", "$VAR[AbyssGlassRight]", "FFFFFFFF"])
                    rail.remove(wrapper)
            if name == "DialogBackground":
                for close in themed.findall(".//control[@id='22003']"):
                    del close.attrib["id"]
                    for direction in ("ondown", "onleft"):
                        self.assertEqual(close.findtext(direction), "$PARAM[close_return]")
                        close.remove(close.find(direction))
            if name == "DefaultDialogButton":
                button = themed.find("definition/control")
                self.assertEqual(button.findtext("onup"), "$PARAM[header_focus]")
                button.remove(button.find("onup"))
            for direction in ("onup", "onright"):
                for owner in themed.findall(f".//control[{direction}='22003']"):
                    self.assertIsNotNone(themed.find(".//param[@name='close_return']"), name)
                    link = owner.find(f"{direction}[.='22003']")
                    cid = owner.get("id")
                    if (name in ("FileBrowser", "DialogPVRGuideSearch") and cid == "9000"
                            or name.endswith("Layout") and "DialogSelect" in name and cid in ("3", "6")):
                        self.assertEqual(direction, "onup")
                        link.text = cid
                    else:
                        owner.remove(link)
        rebuilt = {"Home", "SkinSettings", "MyVideoNav", "Settings", "SettingsCategory", "VideoOSD",
                   "DialogSeekBar", "SettingsSystemInfo",
                   "DialogVideoInfo", "DialogButtonMenu", "Custom_1107_SearchDialog", "MyPVRGuide"}
        templates = {}
        for file in (self.base / "xml").glob("*.xml"):
            root = ET.parse(file).getroot()
            templates.update({node.get("name"): node for node in root.findall("./include[@name]")})
            if root.tag != "window" or file.stem in rebuilt:
                continue
            themed = ET.parse(self.skin / "xml" / file.name).getroot()
            if file.stem in ("MyPics", "MyGames", "MyPrograms", "MyMusicNav"):
                # The content and ribbon are rebuilt. The native drawer, view
                # IDs and all of Kodi's own menu actions must survive unchanged.
                for tag in ("defaultcontrol", "menucontrol", "views"):
                    self.assertEqual(root.findtext(tag), themed.findtext(tag), file.name)
                drawer = ".//control[@id='9000']"
                self.assertEqual(list(contract(root.find(drawer))), list(contract(themed.find(drawer))), file.name)
                self.assertIsNotNone(themed.find(".//control[@id='8109']//control[@id='8101']"))
                for view, kind in ((50, "list"), (52, "panel")):
                    body, = themed.findall(f".//control[@id='{view}']")
                    self.assertEqual(body.get("type"), kind)
                    if file.stem == "MyMusicNav" and view == 50:
                        self.assertEqual([(n.text, n.get("condition")) for n in body.findall("onleft")],
                                         [("8376", "Control.IsVisible(8376)"), ("9000", "!Control.IsVisible(8376)")])
                        self.assertEqual("9000", themed.findtext(".//control[@id='8376']/onleft"))
                    else:
                        self.assertEqual(body.findtext("onleft"), "9000")
                    self.assertEqual(body.findtext("onup"), "8373")
                    self.assertEqual(len(body.findall("focusedlayout")), 1)
                    self.assertEqual(len(body.findall("itemlayout")), 1)
                continue
            if file.stem in ("MyPVRChannels", "MyPVRRecordings", "MyPVRTimers", "MyPVRSearch"):
                for tag in ("defaultcontrol", "menucontrol"):
                    self.assertEqual(root.findtext(tag), themed.findtext(tag), file.name)
                self.assertIsNotNone(themed.find(".//include[.='AbyssNativePVRSideBar']"))
                for cid in ("29", "30"):
                    self.assertIsNotNone(themed.find(f".//control[@id='{cid}']"))
                views = ["50", "51"] if file.stem in ("MyPVRChannels", "MyPVRRecordings") else ["50"]
                self.assertEqual(themed.findtext("views").split(","), views)
                for cid in views:
                    view, = themed.findall(f".//control[@id='{cid}']")
                    self.assertEqual(view.get("type"), "list" if cid == "50" else "panel")
                    self.assertEqual(view.findtext("onleft"), "9000")
                    self.assertEqual(view.findtext("onup"), "8370")
                    self.assertEqual(len(view.findall("itemlayout")), len(view.findall("focusedlayout")))
                    self.assertIsNotNone(view.find("itemlayout"))
                continue
            if file.stem == "MyWeather":
                self.assertIsNotNone(themed.find(".//include[.='AbyssTabs16']"))
                self.assertIsNotNone(themed.find(".//onclick[.='Weather.Refresh']"))
                for cid in ("15100", "15200", "70000"):
                    view, = themed.findall(f".//control[@id='{cid}']")
                    self.assertEqual(view.findtext("onback"), "8370")
                    self.assertIsNotNone(view.find("content/item"))
                continue
            if file.stem == "DialogPVRChannelGuide":
                self.assertEqual(themed.findtext("defaultcontrol"), root.findtext("defaultcontrol"))
                self.assertEqual(themed.findtext(".//control[@id='11']/pagecontrol"), "60")
                for cid in ("2", "60"):
                    self.assertIsNotNone(themed.find(f".//control[@id='{cid}']"))
                continue
            if file.stem in ("DialogPVRInfo", "DialogAddonInfo"):
                self.assertEqual(themed.findtext("defaultcontrol"), root.findtext("defaultcontrol"))
                for key in ("id", "control_id"):
                    query = f".//param[@name='{key}']"
                    self.assertCountEqual([e.get("value") for e in themed.findall(query)],
                                          [e.get("value") for e in root.findall(query)])
                for item in root.findall(".//control[@id]"):
                    ctrl, = themed.findall(f".//control[@id='{item.get('id')}']")
                    self.assertEqual(list(contract(item)), list(contract(ctrl)), file.name)
                continue
            verify_header(file.stem, themed)
            if file.stem in ("MyFavourites", "AddonBrowser"):
                base = 8100 if file.stem == "MyFavourites" else 8500
                controls = themed.find("controls")
                bar = controls.find(f"control[@id='{base+9}']")
                self.assertIsNotNone(bar.find(f".//control[@id='{base+1}']"))
                self.assertIsNotNone(bar.find(f".//control[@id='{base+3}']"))
                self.assertEqual(bar.findtext(".//control[@id='8374']/onclick"), "Action(Back)")
                for cid in (base+1, 8374):
                    links = bar.findall(f".//control[@id='{cid}']/ondown")
                    self.assertEqual([link.text for link in links], themed.findtext("views").split(","))
                controls.remove(bar)
                for tag, action in (("onload", "RunScript(skin.abyss,glass)"),
                                    ("onunload", "SetProperty(Abyss.QuickHome,1,home)")):
                    hook = themed.find(f"{tag}[.='{action}']")
                    self.assertIsNotNone(hook)
                    themed.remove(hook)
            if file.stem in ("SettingsProfile", "EventLog", "AddonBrowser", "FileManager"):
                back = themed.find(".//control[@id='8320']")
                self.assertEqual(back.findtext("label"), "$LOCALIZE[210]")
                self.assertEqual(back.findtext("onclick"), "PreviousMenu")
                self.assertEqual(back.findtext("ondown"), "20" if file.stem == "FileManager" else "9000")
                themed.find(".//control[@id='8320']/..").remove(back)
                if file.stem in ("SettingsProfile", "EventLog"):
                    for direction in ("onup", "onleft"):
                        link = themed.find(f".//control[@id='9000']/{direction}")
                        self.assertEqual(link.text, "8320")
                        link.text = root.findtext(f".//control[@id='9000']/{direction}")
            if file.stem == "AddonBrowser":
                drawer = ".//control[@id='9000']"
                self.assertEqual(list(contract(root.find(drawer))), list(contract(themed.find(drawer))), file.name)
                self.assertEqual(themed.findtext("views"), "50,52")
                for cid in ("50", "52"):
                    view, = themed.findall(f".//control[@id='{cid}']")
                    self.assertEqual(view.findtext("onleft"), "9000")
                    self.assertEqual(view.findtext("onup"), "8370")
                continue
            if file.stem == "DialogContextMenu":
                header = themed.find("./controls/control[@type='group']")
                decorations = header.findall("./control[@type='label']")
                self.assertEqual(len(decorations), 2)
                for title in decorations:
                    self.assertIsNone(title.get("id"))
                    self.assertFalse(any(c.tag.startswith("on") for c in title))
                    header.remove(title)
            if file.stem in ("SettingsProfile", "EventLog"):
                for cid in ((2, 9001) if file.stem == "SettingsProfile" else (50, 60)):
                    pane = themed.find(f".//control[@id='{cid}']")
                    self.assertEqual(pane.findtext("onback"), "9000")
                    pane.remove(pane.find("onback"))
            if file.stem in ("LoginScreen", "SettingsProfile", "EventLog"):
                # The profile artwork, layout groups and captions change. Compare all
                # native IDs and input actions, including login and power controls.
                def interactive(node):
                    return [entry for entry in contract(node)
                            if entry[0] != "control" or entry[1] or entry[2] not in ("label", "group", "textbox", "multiimage")]
                self.assertEqual(interactive(root), interactive(themed), file.name)
                continue
            if file.stem == "DialogSelect":
                cleanup = themed.find("onunload[.='ClearProperty(Abyss.Sort,Videos)']")
                self.assertIsNotNone(cleanup)
                themed.remove(cleanup)
            if file.stem == "VideoFullScreen":
                extra = [c for c in themed if c.tag in ("onload", "onunload")]
                self.assertEqual([(c.tag, c.text) for c in extra], [
                    ("onunload", "SetProperty(Abyss.Parked,1,home)"), ("onunload", "PlayerControl(Play)"),
                    ("onload", "PlayerControl(Play)"), ("onload", "ClearProperty(Abyss.Parked,home)")])
                self.assertEqual(extra[0].get("condition"), extra[1].get("condition"))
                self.assertIn("Skin.HasSetting(Abyss.PauseOnExit)", extra[0].get("condition"))
                self.assertIn("Player.Paused", extra[2].get("condition"))
                for control in extra:
                    themed.remove(control)
            if file.stem == "MusicVisualisation":
                # A non-interactive sibling keeps the sleeve still as the radio drawer closes.
                controls = themed.find("controls")
                sleeve, = controls.findall("./control[include='AbyssRecord']")
                self.assertEqual(sleeve.attrib, {"type": "group"})
                self.assertEqual([(child.tag, child.text) for child in sleeve],
                                 [("visible", "!MusicPlayer.Content(LiveTV)"), ("include", "AbyssRecord")])
                self.assertFalse(any(len(child) for child in sleeve))
                self.assertEqual(len(themed.findall(".//include[.='AbyssRecord']")), 1)
                controls.remove(sleeve)
            self.assertEqual(list(contract(root)), list(contract(themed)), file.name)
        variants = ET.parse(self.skin / "xml/Includes.xml").findall("./include[@name]")
        checked = 0
        for variant in variants:
            name = variant.get("name")
            if name.startswith("AbyssNative") and name != "AbyssNativeFonts":
                verify_header(name[len("AbyssNative"):], variant)
                if name == "AbyssNativePVRSideBar":
                    shortcuts = variant.find(".//control[@id='6056']")
                    self.assertEqual(shortcuts.findtext("onback"), "50")
                    shortcuts.remove(shortcuts.find("onback"))
                if name == "AbyssNativeFileManagerPanel":
                    up = variant.find("definition/control/onup")
                    self.assertEqual(up.text, "8320")
                    up.text = "$PARAM[list_id]"
                self.assertEqual(list(contract(templates[name[len("AbyssNative"):]])), list(contract(variant)), name)
                checked += 1
        self.assertGreater(checked, 100)

    def test_no_missing_fonts_or_skin_assets(self):
        fonts = ET.parse(self.skin / "xml/Font.xml")
        includes = ET.parse(self.skin / "xml/Includes.xml")
        for fontset in fonts.findall("./fontset"):
            if fontset.get("id") == "Arial":
                self.assertEqual([(i.text, i.get("condition")) for i in fontset.findall("include")],
                                 [("AbyssCJKFonts", None), ("EditorCJK", None)])
                continue
            cases = {node.text for node in fontset.findall("include") if node.get("condition")}
            self.assertTrue({"AbyssNativeFonts", "AbyssCJKFonts"}.issubset(cases))
        common = set.intersection(*[{node.text for node in includes.findall(f"include[@name='{key}']/font/name")}
                                    for key in ("AbyssNativeFonts", "AbyssCJKFonts")])
        for path in (self.skin / "xml").glob("*.xml"):
            doc = ET.parse(path)
            for node in doc.iter():
                if node.tag == "font" and (node.text or "").startswith("abyss"):
                    self.assertIn(node.text, common, path.name + " " + node.text)
                if (node.text or "").startswith("abyss/") and "$" not in node.text:
                    self.assertTrue((self.skin / "media" / node.text).is_file(), node.text)

    def test_details_and_sources(self):
        def metadata(path):
            return [item.get("value") for item in ET.parse(path).findall(
                ".//control[@id='4000']/include/param[@name='control_id']")]
        self.assertGreater(len(metadata(self.base / "xml/DialogVideoInfo.xml")), 10)
        self.assertEqual(metadata(self.base / "xml/DialogVideoInfo.xml"),
                         metadata(self.skin / "xml/DialogVideoInfo.xml"))
        menu = ET.parse(self.skin / "xml/Custom_1121_Sections.xml")
        actions = {node.text for node in menu.iter("onclick")}
        self.assertTrue({"Fullscreen", "ActivateWindow(playercontrols)", "PlayDisc",
                         "PlayPlaylist", "EjectTray()", "RipCD"} <= actions)

    def test_tab_confirmation_and_search_navigation(self):
        for name, base, index in (("Home", 8100, 0), ("MyVideoNav", 8100, 1),
                                  ("Custom_1126_Shows", 8600, 2), ("MyVideoNav", 8700, 7),
                                  ("MyVideoNav", 8800, 8), ("MyVideoNav", 8900, 11),
                                  ("MyPVRGuide", 8100, 9)):
            page = ET.parse(self.skin / "xml" / (name + ".xml"))
            anchor = page.find(f".//control[@id='{base+3}']")
            for direction in ("onleft", "onright"):
                self.assertEqual(anchor.findtext(direction+"[@condition]") if direction=="onleft" else None,
                                 str(base+5) if direction=="onleft" else None)
                self.assertEqual([x.text for x in anchor.findall(direction) if not x.get("condition")], [str(base+10+index)])
            self.assertEqual(anchor.findtext("onclick"), "noop")
            self.assertIsNotNone(anchor.find("ondown"))
            search = page.find(f".//control[@id='{base+1}']")
            self.assertEqual([b.text for b in search.findall("onright")], [str(base+5), str(base+10)])
            self.assertIn("Player.HasAudio", search.find("onright").get("condition"))
            self.assertIn("Player.HasVideo", search.find("onright").get("condition"))
            left = page.findall(f".//control[@id='{base}']/onleft")
            self.assertEqual([int(item.text) for item in left], list(range(base+10, base+32)))
            self.assertIsNone(left[-1].get("condition"))
            self.assertEqual(page.findtext(f".//control[@id='{base+4}']/label"), f"$VAR[AbyssTabPage{index}]")
            if name in ("MyVideoNav", "Custom_1126_Shows"):
                for cid in ((8370, 8375) if name.startswith("Custom") else (8370, 8371, 8372, 8373)):
                    self.assertIn(str(base+1), [n.text for n in page.findall(f".//control[@id='{cid}']/onup")])

    def test_header_and_roll(self):
        doc = ET.parse(self.skin / "xml/Includes.xml")
        names = json.loads((self.skin / "sections.json").read_text())["Tab"]
        for window, active in (("Home", 0), ("MyVideoNav", 1), ("Custom_1126_Shows", 2)):
            page = ET.parse(self.skin / "xml" / (window + ".xml"))
            for layer in ("Tabs", "Shades"):
                row = page.find(f".//control[include='Abyss{layer}{active}']")
                self.assertEqual(row.findtext("measurebuttons"), "true")
        for active in (0, 1, 2, 7, 8, 9, 11):
            tabs = [doc.find(f"./include[@name='AbyssTab{active}{name}']/control") for name in names]
            self.assertTrue(all(node is not None for node in tabs))
            self.assertEqual([node for node in tabs if node.findtext("enable") == "false"], [tabs[active]])
            selected = [node for node in tabs if node.findtext("texturenofocus") == "abyss/tab-active.png"]
            self.assertEqual(selected, [tabs[active]])
            self.assertEqual(tabs[active].findtext("texturefocus"), "abyss/tab-active.png")
            self.assertEqual(tabs[active].findtext("focusedcolor"), tabs[active].findtext("disabledcolor"))
            self.assertFalse(tabs[active].findall("onclick"))
            indicator = doc.find(f"./include[@name='AbyssIndicator{active}']")
            self.assertEqual(indicator.findtext("activetab"), tabs[active].get("id"))
            self.assertEqual(indicator.findtext("texturefocus"), "abyss/tab-active.png")
            for node in tabs:
                if node is not tabs[active]:
                    self.assertEqual(node.findtext("texturefocus"), "abyss/tab-focus.png")
                    self.assertFalse(node.findtext("texturenofocus"))
                self.assertEqual(node.findtext("selectedcolor"), "FF121212")
                self.assertEqual(node.findtext("textcolor"), "E0FFFFFF")
                self.assertEqual(node.findtext("disabledcolor"), "FF121212" if node is tabs[active] else "E0FFFFFF")
                self.assertEqual([x.text for x in node.findall("include")],
                                 ["AbyssTabLatin", "AbyssTabDefault"])
            for index, target in ((0, 8103), (1, 8103), (2, 8603), (7, 50), (8, 50), (9, 8103), (11, 50)):
                if index == active:
                    continue
                actions = tabs[index].findall("onclick")
                self.assertEqual(actions[-1].text, f"SetFocus({target})")
                self.assertNotIn("SetFocus(51)", [a.text for a in actions])
                if index == 1:
                    condition = actions[-1].get("condition")
                    self.assertTrue(condition.endswith("Library.HasContent(movies)"))
                    self.assertIn("Abyss.MoviesView", condition)
                    self.assertEqual([n.text for n in actions if n.get("condition", "").endswith("!Library.HasContent(movies)")][-1],
                                     "SetFocus(50)")
                if index == 9:
                    self.assertEqual(actions[-1].get("condition"), "System.HasPVRAddon")
            for name, tab in zip(names, tabs):
                # The glyph shadow must never be selectable or drift from the real button.
                shade = doc.find(f"./include[@name='AbyssShade{active}{name}']/control")
                self.assertIsNone(shade.get("id"))
                self.assertEqual("false", shade.findtext("enable"))
                self.assertIsNone(shade.find("onfocus"))
                self.assertIsNone(shade.find("onclick"))
                for prop in ("visible", "label", "width", "height", "textoffsetx", "align"):
                    self.assertEqual(tab.findtext(prop), shade.findtext(prop))
                self.assertEqual("auto", tab.findtext("width"))
                self.assertEqual("center", tab.findtext("align"))
                self.assertIn("Abyss.Page", tab.findtext("visible"))
                self.assertTrue(tab.find("visible").get("allowhiddenfocus"))
                self.assertIsNone(tab.find("onfocus"))
                self.assertIn("Control.GetLabel(", tab.findtext("visible"))
        self.assertTrue((self.skin / "fonts/AbyssTabs.ttf").is_file())
        size = 8 + self.genres["SLOTS"]
        for cid in range(5100, 5100 + size):
            rail = doc.find(f".//control[@id='{cid}'][@type='fixedlist']")
            for label in rail.findall(".//control[@type='label']"):
                if "ListItem.Label" in label.findtext("label", ""):
                    self.assertIn("Abyss.Row", label.findtext("visible", ""))
            roll = doc.find(f"./include[@name='AbyssRoll{cid}']")
            moving = [a for a in roll.findall("animation") if a.find("effect[@type='slide']") is not None]
            self.assertEqual(2, len(moving))
            for animation in moving:
                self.assertIn("$PARAM[slot]", animation.get("condition"))
                for effect in ("slide", "zoom"):
                    self.assertEqual("131", animation.find(f"effect[@type='{effect}']").get("time"))
        for cue in ("Previous", "Next"):
            values = doc.findall(f"./variable[@name='AbyssHome{cue}']/value")
            for slot in range(size):
                choices = {int(v.text) for v in values if f"Abyss.RowOrder{slot})" in v.get("condition")}
                expected = set(range(5100, 5108))
                expected.update(5108+i for i in range(self.genres["SLOTS"]) if i <= slot <= i+8)
                self.assertEqual(expected, choices)
        home = ET.parse(self.skin / "xml/Home.xml")
        layout = {n.get("condition"): n.text for n in home.findall("onload[@condition]")}
        self.assertEqual("SetProperty(Abyss.ScrollLayout,true,home)", layout["Skin.HasSetting(Abyss.Scroller)"])
        self.assertEqual("ClearProperty(Abyss.ScrollLayout,home)", layout["!Skin.HasSetting(Abyss.Scroller)"])
        rows = home.find(".//control[@id='510']")
        self.assertEqual(rows.findtext("onup"), "8101")
        modes = [n.text for n in rows.findall("include") if not n.get("content")]
        self.assertEqual([f"AbyssHome{i}Viewport" for i in (5,6,17,7,8)], modes)
        for count, carousel, scroll, ms in [(5, (771, 262), (720, 626), 131),
                                            (6, (804, 229), (753, 560), 131),
                                            (17, (826, 207), (775, 516), 131),
                                            (7, (613, 420), (621, 886), 196),
                                            (8, (655, 378), (663, 802), 196)]:
            refs = doc.findall(f"./include[@name='AbyssHome{count}Viewport']/include")
            self.assertEqual(len(refs), 2)
            for style, bounds in (("Carousel", carousel), ("Scroll", scroll)):
                name = f"AbyssGeometryViewport{count}{style}"
                self.assertIn(name, [ref.text for ref in refs if "Abyss.Scroller" in ref.get("condition", "")])
                viewport = doc.find(f"./include[@name='{name}']")
                self.assertEqual(bounds, tuple(int(viewport.findtext(t)) for t in ("top", "height")))
                if style == "Carousel":
                    self.assertEqual([f"AbyssRowDuration{ms}", "AbyssInstant"],
                                     [i.text for i in viewport.findall("include")])
                else:
                    self.assertGreaterEqual(len(viewport.findall("animation")), 2)
        for cid in range(5100, 5100 + size):
            rail = doc.find(f".//control[@type='fixedlist'][@id='{cid}']")
            # The first populated row depends on user ordering and library content.
            self.assertEqual({"8101"}, {n.text for n in rail.findall("onup")
                if "String.IsEmpty(Control.GetLabel(5190))" in n.get("condition", "")})
            for direction in ("onup", "onback"):
                for action in rail.findall(direction):
                    self.assertNotIn("Abyss.Scroller", action.get("condition", ""))
                    self.assertNotIn("Abyss.ScrollLayout", action.get("condition", ""))
            self.assertEqual({"8101", "8102"}, {n.text for n in rail.findall("onback")})


    def test_guide_previews_fit_all_five_covers(self):
        guide = self.skin / "resources/skins/Default/1080i"
        for screen in (guide / "InkTip.xml", guide / "AbyssSections.xml",
                       self.skin / "xml/Custom_1125_Appearance.xml", self.skin / "xml/SkinSettings.xml"):
            with self.subTest(screen=screen.name):
                strips = 0
                for row in ET.parse(screen).iter("control"):
                    covers = [c for c in row.findall("control")
                              if c.find("texture[@diffuse='abyss/ink-tile-mask.png']") is not None]
                    if not covers:
                        continue
                    strips += 1
                    slots = {(int(c.findtext("left")), int(c.findtext("width"))) for c in covers}
                    self.assertEqual(len(slots), 5)
                    self.assertEqual(len({width for _, width in slots}), 1)
                    margin = int(row.findtext("left"))
                    self.assertGreater(margin, 0)
                    self.assertLessEqual(max(x+w for x, w in slots) + margin, int(row.findtext("width")))
                self.assertGreater(strips, 0)

    def test_display_options_illustrate_the_skin_menu_without_moving_focus(self):
        panel = ET.parse(self.skin / "resources/skins/Default/1080i/InkAdvanced.xml")
        self.assertEqual([c.get("id") for c in panel.findall(".//control[@id]")], ["83"])
        self.assertIsNone(panel.find(".//onclick"))
        self.assertIsNotNone(panel.find(".//texture[.='abyss/Menu.png']"))
        labels = [node.text for node in panel.iter("label")]
        self.assertNotIn("$LOCALIZE[31700]", labels)
        for token in ("$LOCALIZE[31705]", "$LOCALIZE[31707]"):
            self.assertIn(token, labels)
        posters = panel.findall(".//texture[@diffuse='abyss/ink-poster-mask.png']")
        self.assertTrue(posters)
        for mask in ("ink-tile-mask", "ink-poster-mask", "ink-left-mask"):
            self.assertTrue((self.skin / "media/abyss" / (mask + ".png")).is_file())
        clocks = panel.findall(".//animation[@loop='true']")
        self.assertTrue(clocks)
        self.assertTrue(all("Abyss.Reduce" in c.get("condition") for c in clocks))
        periods = {max(int(e.get("delay", 0))+int(e.get("time")) for e in c.iter("effect"))
                   for c in clocks}
        self.assertEqual(len(periods), 1)

    def test_home_rows_picker(self):
        drawer = ET.parse(self.skin / "xml/Custom_1125_Appearance.xml")
        self.assertEqual("ActivateWindow(1127)", drawer.findtext(".//control[@id='23']/onclick"))
        dialog = ET.parse(self.skin / "xml/Custom_1127_HomeRows.xml")
        self.assertEqual("70", dialog.findtext("defaultcontrol"))
        self.assertEqual("SetFocus(71)", dialog.findtext("onload"))
        self.assertEqual("Skin.HasSetting(Abyss.Scroller)", dialog.find("onload").get("condition"))
        for cid, other, condition in ((70, "71", ""), (71, "70", "!")):
            button = dialog.find(f".//control[@id='{cid}']")
            self.assertEqual([other, other], [button.findtext(t) for t in ("onleft", "onright")])
            changes = button.findall("onclick[@condition]")
            self.assertEqual(["Skin.ToggleSetting(Abyss.Scroller)", "ReloadSkin()"], [c.text for c in changes])
            self.assertEqual({condition + "Skin.HasSetting(Abyss.Scroller)"}, {c.get("condition") for c in changes})
        art = [node for node in dialog.findall(".//control[@type='image']")
               if node.findtext("texture", "").startswith("abyss/films/")]
        covers = [i.findtext("texture") for i in art if i.findtext("width") == "120"]
        heroes = [i for i in art if i.findtext("width") == "704"]
        self.assertEqual(len(covers), 2 * 5 * 5)
        self.assertEqual([i.findtext("texture") for i in heroes], covers[::5])
        self.assertEqual(len(set(covers[::5])), 5)
        self.assertEqual(covers[:25], covers[25:])
        for poster in set(covers):
            self.assertTrue((self.skin / "media" / poster).is_file())
        for i, hero in enumerate(heroes):
            fade = hero.find("animation/effect[@type='fade']")
            if i % 5 == 0:
                self.assertIsNone(fade)
            else:
                self.assertEqual(fade.get("delay"), str(900 + 1100 * (i % 5 - 1)))
                self.assertEqual(fade.get("time"), "520")
        pulses = dialog.findall(".//animation[@pulse='true']")
        self.assertTrue(pulses)
        # Both panels must move four times, then pulse back on the same clock.
        for start in ("900", "2000", "3100", "4200"):
            arrivals = dialog.findall(f".//animation[@pulse='true']/effect[@type='fade']"
                                      f"[@start='0'][@end='100'][@delay='{start}']")
            self.assertEqual(len(arrivals), 4)  # Two rows and their two matching backdrops.
        self.assertTrue(all(a.find("effect[@time='5400']") is not None for a in pulses))
        self.assertTrue(all(a.get("condition") == "!Skin.HasSetting(Abyss.Reduce)" for a in pulses))
        held = dialog.findall(".//animation[@condition='Skin.HasSetting(Abyss.Reduce)']")
        self.assertEqual(len(pulses), len(held))
        for animation, still in zip(pulses, held):
            self.assertEqual(still.get("start"), still.get("end"))
            self.assertEqual(still.get("end"), animation.find("effect").get("end"))
            self.assertEqual(still.get("time"), "1")
        self.assertEqual([], dialog.findall(".//content"))
        for lang in ("en_gb", "fr_fr", "de_de", "nl_nl", "es_es", "it_it", "pl_pl", "ru_ru", "hu_hu"):
            po = (self.skin / "language" / ("resource.language." + lang) / "strings.po").read_text("utf-8")
            for key in range(31752, 31759):
                self.assertEqual(1, po.count(f'msgctxt "#{key}"'), (lang, key))

    def test_first_run_labels_cover_studio_languages_without_duplicates(self):
        for locale in ("en_gb", "fr_fr", "fr_ca", "de_de", "es_es", "es_mx", "es_ar",
                       "it_it", "nl_nl", "pl_pl", "ru_ru", "hu_hu", "pt_br", "pt_pt", "tr_tr", "ja_jp",
                       "ko_kr", "zh_cn", "zh_tw"):
            po = (self.skin / "language" / ("resource.language." + locale) / "strings.po").read_text("utf-8")
            for key in (*range(31700, 31708), *range(31713, 31725), *range(31751, 31759)):
                self.assertEqual(1, po.count(f'msgctxt "#{key}"'), (locale, key))

    def test_previews_stop_at_a_sentence_or_use_the_remaining_space(self):
        excerpt = runpy.run_path(str(self.skin / "excerpt.py"))
        fit = excerpt["fit"]
        overflow = "une phrase très longue " * 90
        for view in excerpt["BOXES"]:
            with self.subTest(view=view):
                self.assertEqual("", fit(view, ""))
                self.assertEqual("Sans point", fit(view, "Sans point"))
                first = "À Berlin. Elle répond « Oui. »"
                self.assertEqual(first, fit(view, first + " Dr. Lee part à 5.3 " + overflow))
                self.assertEqual("Et après ?", fit(view, "Et après ?[CR]" + overflow))
                self.assertEqual("Première phrase.", fit(view, "Première phrase. " + overflow + "."))
                result = fit(view, overflow)
                self.assertTrue(result and overflow.startswith(result))
                self.assertLess(len(result), len(overflow))
                self.assertEqual("最初の文。", fit(view, "最初の文。" + "続" * 800))

    def test_synopsis_matches_current_title_and_full_text_is_accessible(self):
        includes = ET.parse(self.skin / "xml/Includes.xml")
        self.assertEqual((936, 52, 19, 2), runpy.run_path(str(self.skin / "excerpt.py"))["BOXES"]["Home"])
        preview = includes.findall("variable[@name='AbyssActivePlot']/value")
        for i in range(8 + self.genres["SLOTS"]):
            self.assertEqual(f"$INFO[Container({5100+i}).ListItem.PlotOutline]", preview[2*i].text)
            self.assertEqual(f"$INFO[Container({5100+i}).ListItem.Plot]", preview[2*i+1].text)
        for view in ("Home", "Table", "Video", "Film", "Story", "Episode"):
            rule = includes.find(f"variable[@name='Abyss{view}Plot']/value")
            self.assertIn(f"Abyss.{view}Source", rule.get("condition"))
            self.assertIn(f"Abyss.{view}Text", rule.text)
        info = ET.parse(self.skin / "xml/DialogVideoInfo.xml")
        for cid in (138, 139):
            self.assertIsNone(info.find(f".//control[@id='{cid}']"))
        detail = includes.findall("variable[@name='AbyssDetailText']/value")
        self.assertIsNotNone(info.find(".//control[@type='textbox']/label[.='$INFO[Container(5104).ListItem.Plot]']"))
        self.assertIn("seriesplot", ET.tostring(info.getroot(), encoding="unicode"))
        self.assertIn("$VAR[VideoInfoPlotVar]", detail[0].text)
        for cid, source, direction in ((5120, 5102, "onup"), (5123, 5000, "ondown")):
            box = info.find(f".//control[@type='textbox'][@id='{cid}']")
            self.assertEqual("$VAR[AbyssDetailText]", box.findtext("label"))
            reader = info.find(f".//control[@id='{cid+2}']")
            self.assertIn(reader.get("id"), [a.text for a in info.findall(f".//control[@id='{source}']/{direction}")])
            self.assertIn("SetFocus(5000)", [a.text for a in reader.findall("onup")])
            self.assertEqual(f"PageDown({box.findtext('pagecontrol')})", reader.findtext("onclick"))

    def test_header_buttons_and_clock_share_the_tab_inset(self):
        for name in ("Home", "MyVideoNav", "DialogVideoInfo", "Custom_1126_Shows"):
            doc = ET.parse(self.skin / "xml" / (name + ".xml"))
            for icon in ("ArrowLeft", "House") if name == "DialogVideoInfo" else ("Menu", "Search"):
                buttons = doc.findall(f".//control[textureradiooffnofocus='abyss/{icon}.png']")
                self.assertTrue(buttons, (name, icon))
                for button in buttons:
                    self.assertEqual(button.findtext("top"), "23")
                    self.assertEqual(button.findtext("width"), "48")
                    self.assertEqual(button.findtext("height"), "48")
                    self.assertEqual(button.find("textureradiooffnofocus").get("colordiffuse"), "E0FFFFFF")
            clocks = doc.findall(".//control[label='[B]$INFO[System.Time][/B]']")
            self.assertTrue(clocks, name)
            self.assertEqual({(clock.findtext("left"), clock.findtext("width")) for clock in clocks},
                             {("1736", "138"), ("1778", "96")})
            for clock in clocks:
                self.assertEqual(clock.findtext("align"), "center")
            parent = "../.." if name == "Home" else ".."
            for block in doc.findall(f".//control[label='[B]$INFO[System.Time][/B]']/{parent}"):
                clock = block.find(".//control[label='[B]$INFO[System.Time][/B]']")
                compact = clock.findtext("width") == "96"
                meridiem = "!String.IsEmpty(System.Time(xx)) + String.Contains(System.Time,System.Time(xx))"
                self.assertEqual(block.findtext("visible"), f"![{meridiem}]" if compact else meridiem)
                avatar = block.find(".//control[texture='abyss/Users.png']")
                self.assertEqual(int(clock.findtext("left")) - int(avatar.findtext("left")), 56)

    def test_library_tools_and_native_clock_follow_the_header(self):
        for name, ids in (("MyVideoNav", (8371, 8372, 8373, 8374)), ("Custom_1126_Shows", (8370,))):
            doc = ET.parse(self.skin / "xml" / (name + ".xml"))
            for cid in ids:
                button = doc.find(f".//control[@id='{cid}']")
                self.assertEqual(button.findtext("height"), "48")
                self.assertEqual(button.find("textureradiooffnofocus").get("colordiffuse"), "E0FFFFFF")
        includes = ET.parse(self.skin / "xml/Includes.xml")
        self.assertIsNone(includes.find("include[@name='AbyssVideoTopBar']"))
        bar = includes.find("include[@name='AbyssNativeTopBar']")
        self.assertIsNotNone(bar.find(".//control[label='[B]$INFO[System.Time][/B]']"))
        self.assertIsNotNone(bar.find(".//control[texture='abyss/header-clock.png']"))
        for name, base in (("MyVideoNav", 8100), ("MyFavourites", 8100), ("AddonBrowser", 8500)):
            page = ET.parse(self.skin / "xml" / (name + ".xml"))
            ribbon = page.find(f".//control[@id='{base+9}']")
            self.assertIsNotNone(ribbon.find(".//control[texture='abyss/header-clock.png']"))

    def test_header_focus_does_not_add_a_ring_to_the_movie_row(self):
        doc = ET.parse(self.skin / "xml/Includes.xml")
        # Only the straight centre pixel can stretch. Both half-circles
        # stay at their native radius for the shortest and longest labels.
        for role, tag in (("active", "texturenofocus"), ("focus", "texturefocus")):
            controls = doc.findall(f".//control[{tag}='abyss/tab-{role}.png']")
            self.assertTrue(controls)
            for item in controls:
                mask = item.find(tag)
                self.assertEqual(mask.get("border"), "24,0,24,0")
                self.assertEqual(item.findtext("height"), "48")
                if item.findtext("label") == "$INFO[System.ProfileName]":
                    self.assertIn(mask.get("colordiffuse"), ("$VAR[AbyssFlat]", "$VAR[AbyssGlassRight]"))
                    self.assertEqual(item.findtext("enable"), "false")
                    continue
                self.assertEqual(item.find("width").get("min"), "80")
                self.assertEqual(item.find("width").get("max"), "220")
                if role == "focus":
                    self.assertEqual(item.findtext("shadowcolor"), "38000000")
                    self.assertEqual(item.findtext("textcolor"), "E0FFFFFF")
                data = (self.skin / "media" / mask.text).read_bytes()
                self.assertEqual(int.from_bytes(data[16:20], "big"), 49)
                self.assertEqual(int.from_bytes(data[20:24], "big"), 48)
        for rail in doc.findall(".//control[@type='fixedlist']"):
            self.assertFalse(any((el.text or "").startswith("abyss/tab-")
                                 for el in rail.iter("texturefocus")))
        nav = ET.parse(self.skin / "xml/MyVideoNav.xml")
        self.assertEqual("SetProperty(Abyss.PosterSlot,list,videos)",
                         nav.findtext(".//control[@id='50']/onfocus"))

    def test_native_select_action_is_initialized_only_once(self):
        kodi = Mock()
        gui = Mock(WindowXMLDialog=object)
        with patch.dict(sys.modules, {"xbmc": kodi, "xbmcgui": gui, "xbmcaddon": Mock()}):
            init = runpy.run_path(str(self.skin / "sections.py"))["default_video_action"]
        for value in (8, 0, 3, 7):
            kodi.reset_mock()
            kodi.getCondVisibility.return_value = False
            kodi.executeJSONRPC.side_effect = [json.dumps({"result": {"value": value}}), '{"result":true}']
            init()
            calls = [json.loads(c.args[0]) for c in kodi.executeJSONRPC.call_args_list]
            self.assertEqual({"setting": "myvideos.selectaction"}, calls[0]["params"])
            if value == 8:
                self.assertEqual({"setting": "myvideos.selectaction", "value": 3}, calls[1]["params"])
            else:
                self.assertEqual(1, len(calls))
            kodi.executebuiltin.assert_called_once_with("Skin.SetBool(Abyss.VideoActionSet)", True)
            kodi.getCondVisibility.return_value = True
            init()
            self.assertEqual(len(calls), kodi.executeJSONRPC.call_count)

    def test_library_does_not_wait_for_hidden_chrome(self):
        doc = ET.parse(self.skin / "xml/MyVideoNav.xml")
        for key in ("DefaultBackground", "CommonScrollbars"):
            wrapper = doc.find(f".//include[.='AbyssNative{key}']/..")
            self.assertEqual(wrapper.findtext("visible"), "!Control.IsVisible(51) + !Control.IsVisible(50)")
        includes = ET.parse(self.skin / "xml/Includes.xml")
        menu = includes.find("include[@name='AbyssVideoMediaMenuCommon']")
        self.assertIsNone(menu.find("include[.='AbyssNativeOpenClose_Left']"))
        self.assertIsNotNone(menu.find("animation[@condition='$EXP[sidebar_visible]']"))
        self.assertIsNotNone(includes.find("include[@name='AbyssNativeMediaMenuCommon']/"
                                           "include[.='AbyssNativeOpenClose_Left']"))

    def test_tab_geometry_survives_switches_and_reflows_on_language_change(self):
        modules = {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs", "excerpt")}
        with patch.dict(sys.modules, modules), patch.object(sys, "path", [str(self.skin), *sys.path]):
            glass = runpy.run_path(str(self.skin / "glass.py"))
        gui, kodi = modules["xbmcgui"], modules["xbmc"]
        gui.getCurrentWindowDialogId.return_value = glass["NO_DIALOG"]
        for window in (10001, 10002, 10502, 10821):
            self.assertEqual(glass["HEADERS"][window], (8100,))
            self.assertEqual(glass["SURFACES"][window], "Abyss.LibraryGlass")
        gui.getCurrentWindowId.side_effect = [glass["VIDEOS"], glass["VIDEOS"], 10004, glass["SHOWS"],
                                              glass["VIDEOS"], glass["SHOWS"], glass["SHOWS"]]
        kodi.getSkinDir.return_value = "skin.abyss"
        kodi.getCondVisibility.return_value = False
        locales = iter(("English", "English", "English", "French"))
        kodi.getInfoLabel.side_effect = lambda name: next(locales) if name == "System.Language" else ""
        home, monitor, frames, clock = Mock(), Mock(), Mock(), Mock()
        props = {"Abyss.Worker": "1"}
        home.getProperty.side_effect = lambda k: props.get(k, "")
        home.setProperty.side_effect = props.__setitem__
        home.clearProperty.side_effect = lambda k: props.pop(k, None)
        monitor.waitForAbort.side_effect = [False] * 8 + [True]
        clock.monotonic.side_effect = iter(range(100))
        arrange = Mock(return_value=([[0, 1, 2]], (360,)))
        with patch.dict(glass["follow"].__globals__, time=clock, arrange=arrange):
            glass["follow"](home, Mock(), monitor, frames, 5100, lambda: [0, 1, 2])
        self.assertEqual([call.args[1] for call in arrange.call_args_list],
                         [glass["VIDEOS"], glass["SHOWS"]])

    def test_switch_while_ribbon_is_pending_keeps_one_measurement_and_publishes_glass_first(self):
        modules = {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs", "excerpt")}
        with patch.dict(sys.modules, modules), patch.object(sys, "path", [str(self.skin), *sys.path]):
            glass = runpy.run_path(str(self.skin / "glass.py"))
        gui = modules["xbmcgui"]
        gui.getCurrentWindowDialogId.return_value = glass["NO_DIALOG"]
        gui.getCurrentWindowId.side_effect = [glass["VIDEOS"], glass["SHOWS"]]
        modules["xbmc"].getInfoLabel.return_value = ""
        modules["xbmc"].getCondVisibility.return_value = False
        home, monitor, frames, clock = Mock(), Mock(), Mock(), Mock()
        home.getProperty.return_value = ""
        monitor.waitForAbort.side_effect = [False, False, True]
        frames.ready = {}
        frames.get.side_effect = [None, "neutral.png", None]
        clock.monotonic.side_effect = (i / 5 for i in range(32))
        arrange = Mock(return_value=([[0, 1, 2]], (360,)))
        with patch.dict(glass["follow"].__globals__, time=clock, arrange=arrange):
            glass["follow"](home, Mock(), monitor, frames, 5100, lambda: [0, 1, 2])
        arrange.assert_called_once()
        published = [c.args for c in home.setProperty.call_args_list if c.args[0].startswith("Abyss.Nav")]
        self.assertEqual(published, [("Abyss.NavGlass", "neutral.png"), ("Abyss.NavReady", "/0/1/2/")])

    def test_library_header_never_reads_selected_art(self):
        modules = {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs", "excerpt")}
        with patch.dict(sys.modules, modules), patch.object(sys, "path", [str(self.skin), *sys.path]):
            glass = runpy.run_path(str(self.skin / "glass.py"))
        # During a transition the home texture can still be cached. No other
        # window may display it while its own tabs are being measured.
        xml = ET.parse(self.skin / "xml/Includes.xml")
        for active in (0, 1, 2, 7, 8, 9, 11, "Shows"):
            levels = xml.findall(f"variable[@name='AbyssRibbon{active}']/value")
            self.assertTrue(levels, active)
            source = {0: "Abyss.Glass", 9: "Abyss.GuideGlass", "Shows": "Abyss.ShowsGlass"}.get(active, "Abyss.LibraryGlass")
            self.assertEqual(len(levels), 16)
            for fallback, level in zip(levels[::2], levels[1::2]):
                self.assertIn(f"String.IsEmpty(Window(Home).Property({source}))", fallback.get("condition"))
                self.assertIn(f"Property({source})", level.text)
                self.assertEqual(fallback.text, level.text.replace(source, "Abyss.NavGlass"))
        gui = modules["xbmcgui"]
        gui.getCurrentWindowDialogId.return_value = glass["NO_DIALOG"]
        gui.Window.return_value.getControl.return_value.getWidth.return_value = 120
        kodi = modules["xbmc"]
        for window in (glass["SHOWS"], glass["VIDEOS"], glass["GUIDE"]):
            gui.getCurrentWindowId.return_value = window
            home, monitor, frames = Mock(), Mock(), Mock()
            palettes = iter(["Ink", "Boreal"])
            kodi.getInfoLabel.side_effect = lambda name: (
                next(palettes, "Boreal") if name == "System.CB1Palette" else "art-of-the-selected-item")
            kodi.getRegion.side_effect = ["h:mm xx", "h:mm xx", "h:mm xx", "HH:mm"]
            meridiem = iter([True, False])
            kodi.getCondVisibility.side_effect = lambda test: (
                test == glass["HAS_MERIDIEM"] and next(meridiem))
            home.getProperty.return_value = ""
            monitor.waitForAbort.side_effect = [False, False, False, False, True]
            frames.get.return_value = "clear.png"
            clock = Mock()
            clock.monotonic.side_effect = iter(range(50))
            with patch.dict(glass["follow"].__globals__, time=clock):
                glass["follow"](home, Mock(), monitor, frames, 5100, lambda: [0, 1, 2])
            prop = {glass["GUIDE"]: "Abyss.GuideGlass", glass["SHOWS"]: "Abyss.ShowsGlass"}.get(window, "Abyss.LibraryGlass")
            home.setProperty.assert_any_call(prop, "clear.png")
            kind = {glass["SHOWS"]: "sheet", glass["VIDEOS"]: "video", glass["GUIDE"]: "guide"}
            self.assertIsNone(frames.get.call_args_list[0].args[2])
            self.assertEqual([call.args[2] for call in frames.get.call_args_list[1:]],
                             [glass["page_backdrop"](name, kind[window]) for name in ("Ink", "Boreal", "Boreal")])
            self.assertEqual([call.args[-1] for call in frames.get.call_args_list], [138, 138, 138, 96])
        for call in kodi.getInfoLabel.call_args_list:
            self.assertNotIn(".Art(", call.args[0])
        kodi.executeJSONRPC.assert_not_called()

    def test_glass_samples_the_visible_home_art(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Kodi Pillow module unavailable")
        modules = {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs", "excerpt")}
        with patch.dict(sys.modules, modules), patch.object(sys, "path", [str(self.skin), *sys.path]):
            module = runpy.run_path(str(self.skin / "glass.py"))
            render = module["render"]

        with tempfile.TemporaryDirectory() as folder:
            src, dst = Path(folder)/"source.png", Path(folder)/"glass.png"
            # Stripes distinguish the visible part of the fanart from its old inset.
            art = Image.new("RGB", (1920, 1080), "black")
            for x in (70, 128, 960, 1824):
                art.paste("white", (x-60, 0, x+60, 60))
            art.save(src)
            def assembled(width):
                with Image.open(dst) as ribbon:
                    glass = ribbon.copy()
                for key, (left, right) in module["home_glass_parts"](width).items():
                    with Image.open(f"{dst}.{key}.png") as piece:
                        self.assertEqual(piece.size, (right-left, 125))
                        self.assertIsNone(glass.crop((left, 0, right, 125)).getbbox())
                        glass.alpha_composite(piece, (left, 0))
                return glass

            def samples(raised):
                render(src, 0, (698, 576), 24 if raised else 0, 138, dst)
                with assembled(138) as glass:
                    self.assertEqual(glass.getpixel((400, 46))[3], 0)
                    points = [glass.getpixel((x, 47)) for x in (70, 128, 960, 1824)]
                    self.assertTrue(all(0 < pixel[3] < 255 for pixel in points))
                    return [pixel[0] for pixel in points]
            normal = samples(False)
            self.assertTrue(115 <= min(normal) <= max(normal) <= 170, normal)
            self.assertLessEqual(max(normal) - min(normal), 3)
            self.assertLess(max(samples(True)), 90)
            with Image.open(dst) as first, Image.open(str(dst)+".1.png") as second:
                self.assertGreater(first.getpixel((654, 47))[3], 210)
                self.assertEqual(second.getpixel((654, 47))[3], 0)
            # Round the half-pixel origin in the same direction as Kodi.
            render(src, 0, (715, 595), 0, 138, dst)
            for name, width in ((dst, 715), (str(dst)+".1.png", 595)):
                with Image.open(name) as glass:
                    left = (1921-width)//2
                    for x in (left, left+width-1):
                        self.assertGreater(glass.getpixel((x, 47))[3], 210)
                    for x in (left-1, left+width):
                        self.assertLess(glass.getpixel((x, 47))[3], 40)

            # Uncached artwork uses the transparent fallback surfaces.
            render(None, 156, (698,), 0, 138, dst)
            with assembled(138) as glass:
                for x in (70, 128, 960, 1646, 1805):
                    self.assertTrue(0 < glass.getpixel((x, 47))[3] < 180)
                for name, x in (("icon", 70), ("clock", 1805)):
                    with Image.open(self.skin / f"media/abyss/header-{name}.png") as fallback:
                        self.assertEqual(fallback.getpixel((fallback.width//2, 39)), glass.getpixel((x, 47)))
                for rgb in ((8, 24, 56), (45, 50, 50)):
                    surface = Image.new("RGBA", glass.size, rgb)
                    surface.alpha_composite(glass)
                    for x in (70, 128, 1646, 1805):
                        for a, b in zip(surface.getpixel((x, 47)), surface.getpixel((960, 47))):
                            self.assertLessEqual(abs(a - b), 3)
            render(None, 156, (698,), 0, 96, dst)
            with assembled(96) as glass:
                # The profile moves with the clock, leaving the same 12 px gap.
                self.assertLess(glass.getpixel((1588, 47))[3], 12)
                self.assertGreater(glass.getpixel((1756, 47))[3], 12)
                self.assertLess(glass.getpixel((1772, 47))[3], 12)
                self.assertGreater(glass.getpixel((1788, 47))[3], 12)
            render(None, 0, (698,), 0, 96, dst)
            with assembled(96) as glass:
                self.assertEqual(glass.getpixel((1646, 47))[3], 0)

    def test_library_background_stays_off_home_details_and_settings(self):
        texture = "$INFO[System.CB1Palette,abyss/lueur-,.jpg]"
        includes = ET.parse(self.skin / "xml/Includes.xml")
        for name in ("AbyssShelfList", "AbyssPictureStrip", "AbyssNoFavourites"):
            layer = includes.find(f"include[@name='{name}']//texture[.='{texture}']")
            self.assertEqual(layer.get("colordiffuse"), "FFB0B0B0")
        transparent = includes.find("variable[@name='AbyssGlassRight']/value")
        self.assertEqual(transparent.text, "00FFFFFF")
        self.assertIn("Window.IsActive(music)", transparent.get("condition"))
        self.assertNotIn("settings", transparent.get("condition"))
        for name in ("MyVideoNav", "Custom_1126_Shows", "Home", "DialogVideoInfo",
                     "Settings", "SettingsCategory", "SkinSettings"):
            xml = ET.parse(self.skin / f"xml/{name}.xml")
            layers = xml.findall(f".//control[texture='{texture}']")
            self.assertEqual(len(layers), int(name in ("MyVideoNav", "Custom_1126_Shows")), name)
            for layer in layers:
                self.assertEqual(layer.find("texture").get("colordiffuse"), "FFB0B0B0")
                self.assertEqual([layer.findtext(key) for key in ("left", "top", "width", "height")],
                                 ["0", "0", "1920", "1080"])

    def test_library_glass_filters_the_page_under_each_control(self):
        try:
            from PIL import Image, ImageFilter
        except ImportError:
            self.skipTest("Kodi Pillow module unavailable")
        modules = {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs", "excerpt")}
        with patch.dict(sys.modules, modules), patch.object(sys, "path", [str(self.skin), *sys.path]):
            glass = runpy.run_path(str(self.skin / "glass.py"))
        # Compare with a full-frame blur, independently of the worker's strip crop.
        def check(name, x, y, pixel):
            self.assertTrue(0 < pixel[3] < 255, (name, x, pixel))
            rgb = page.getpixel((x, y))
            filtered = blurred.getpixel((x, y))
            grey = sum(c*w for c, w in zip(filtered, (.213, .715, .072)))
            for bg, channel, fg in zip(rgb, filtered, pixel):
                saturated = max(0, min(255, grey + 1.65*(channel-grey)))
                target = (.8*saturated + .2*bg)*.9075 + 255*.0925
                actual = bg + (fg-bg)*pixel[3]/255
                self.assertAlmostEqual(actual, target, delta=3, msg=(name, x, rgb, pixel))

        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "rail.png"
            for name in ("Ink", "Frost", "Altair", "Vert", "Boreal"):
                with Image.open(self.skin / f"media/abyss/lueur-{name}.jpg") as img:
                    page = img.resize((1920, 1080), Image.Resampling.BILINEAR).point(lambda c: c * .69)
                blurred = page.filter(ImageFilter.GaussianBlur(16))
                for kind, tools in (("sheet", glass["SHOW_TOOLS"]), ("video", glass["VIDEO_TOOLS"])):
                    panel = glass["page_backdrop"](name, kind)
                    glass["render"](panel, 156, (698, 576), 0, 138, out)
                    for cid, (x, y, width) in tools.items():
                        with Image.open(f"{out}.{cid}.png") as texture:
                            pixel = texture.getpixel((texture.width//2, 39))
                            check(name, x+width//2, y+24, pixel)
                for suffix, xs in ((".sides.png", (70, 128, 1646, 1805)), ("", (960,)), (".1.png", (960,))):
                    with Image.open(str(out) + suffix) as texture:
                        for x in xs:
                            check(name, x, 47, texture.getpixel((x, 47)))

    def test_dynamic_pages_keep_all_entries_in_order_and_fit_their_own_glass(self):
        modules = {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs", "excerpt")}
        with patch.dict(sys.modules, modules), patch.object(sys, "path", [str(self.skin), *sys.path]):
            glass = runpy.run_path(str(self.skin / "glass.py"))
        pack = glass["tab_pages"]
        self.assertEqual(([[0, 2, 1]], (352,)), pack([(0, 100), (2, 120), (1, 110)]))
        ids = (0, 1, 2, 3, 5, 6, 8, 9, 11, 14)
        sizes = (99, 109, 124, 80, 104, 140, 142, 113, 157, 134)
        pages, widths = pack(list(zip(ids, sizes)))
        self.assertEqual(pages, [list(ids[:6]), list(ids[6:])])
        self.assertEqual(widths, (696, 574))
        for sizes in ([80], [219]*17, [80]*17, [80, 120, 191, 170, 144, 84, 105]*2):
            for count in range(1, len(sizes)+1):
                tabs = list(reversed(list(enumerate(sizes[:count]))))
                pages, widths = pack(tabs)
                self.assertLessEqual(len(pages), 6)
                self.assertEqual([i for i, size in tabs], [i for page in pages for i in page])
                for page, width in zip(pages, widths):
                    self.assertLessEqual(width, 830)
                    self.assertEqual(width - sum(sizes[i] for i in page) - (len(page)-1)*6, 10)
        folded = glass["folded"]
        self.assertEqual(folded("My favourite collections"), "My favourite[CR]collections")
        self.assertTrue(folded(folded("A very long translated label for this collection")).endswith("…"))
        self.assertEqual(folded("LongTitleWithoutSpaces").count("[CR]"), 1)

    def test_favourites_tab_uses_the_bundled_provider_and_shared_layouts(self):
        manifest = ET.parse(self.skin / "addon.xml")
        plugin = manifest.find("extension[@point='xbmc.python.pluginsource']")
        self.assertTrue((self.skin / plugin.get("library")).is_file())
        xml = self.skin / "xml"
        includes = ET.parse(xml / "Includes.xml")
        provider = includes.findtext(".//variable[@name='AbyssFavouriteURL']/value")
        self.assertTrue(provider.startswith("plugin://skin.abyss/items/"))
        drawer = ET.parse(xml / "Custom_1120_Abyss.xml")
        for doc in (drawer, includes):
            self.assertIsNotNone(doc.find(".//onclick[.='ActivateWindow(1129)']"))
        tab = ET.parse(xml / "Custom_1129_Favourites.xml")
        self.assertIsNotNone(tab.find(".//include[.='AbyssTabs6']"))
        self.assertEqual(tab.findtext(".//control[@id='8550']/content"), "favourites://")
        self.assertEqual(len(tab.findall(".//control[@id='51']/itemlayout")), 2)
        self.assertTrue((xml / "Custom_1130_FavouriteTypes.xml").is_file())

    def test_sets_and_music_videos_keep_their_own_active_tab(self):
        doc = ET.parse(self.skin / "xml/MyVideoNav.xml")
        for parent, key, title in ((8809, 8, "sets"), (8909, 11, "musicvideos")):
            group = doc.find(f".//control[@id='{parent}']")
            self.assertIn("Container.Content(" + title + ")", group.findtext("visible"))
            self.assertIsNotNone(group.find(f".//include[.='AbyssTabs{key}']"))

    def test_background_jobs_are_bounded_and_reused(self):
        modules = {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs", "excerpt")}
        with patch.dict(sys.modules, modules), patch.object(sys, "path", [str(self.skin), *sys.path]):
            glass = runpy.run_path(str(self.skin / "glass.py"))
        limit = glass["worker_limit"]
        self.assertEqual(1, limit(4, 3840 * 2160, False))
        self.assertEqual(1, limit(12, 3840 * 2160, False))
        self.assertEqual(2, limit(12, 3840 * 2160, True))
        self.assertEqual(2, limit(8, 1920 * 1080, False))
        pool = Mock()
        with tempfile.TemporaryDirectory() as folder:
            frames = glass["Frames"](folder, pool, 1)
            job = pool.submit.return_value
            job.done.return_value = False
            for key in ("first", "first", "skip"):
                self.assertIsNone(frames.get(key, Mock()))
                frames.poll()
            self.assertEqual(1, pool.submit.call_count)
            job.done.return_value = True
            frames.poll()
            self.assertEqual(pool.submit.call_args.args[-1], frames.get("first", Mock()))
            self.assertEqual(1, pool.submit.call_count)
            job.result.side_effect = OSError("missing artwork")
            frames.get("broken", Mock())
            frames.poll()
            self.assertIsNone(frames.get("broken", Mock()))
            self.assertFalse(frames.pending)

            job.result.side_effect = None
            first = frames.get("first", Mock())
            first.touch()
            other_page = Path(str(first) + ".1.png")
            other_page.touch()
            frames.pin("Abyss.Glass", first)
            for i in range(20):
                frames.get(i, Mock())
                frames.poll()
            self.assertEqual(len(frames.ready), 12)
            self.assertTrue(first.exists() and other_page.exists())
            frames.pin("Abyss.Glass", frames.get(19, Mock()))
            frames.get(20, Mock())
            frames.poll()
            self.assertFalse(first.exists() or other_page.exists())

    def test_header_background_has_no_independent_fade(self):
        for name in ("Home", "MyVideoNav", "Custom_1126_Shows", "MyPVRGuide"):
            root = ET.parse(self.skin / f"xml/{name}.xml")
            ribbons = [item for item in root.iter("control")
                       if item.findtext("texture", "").startswith("$VAR[AbyssRibbon")]
            self.assertTrue(ribbons, name)
            for item in ribbons:
                self.assertIsNone(item.find("fadetime"), name)

    def test_top_bar_buttons_and_detail_focus(self):
        def buttons(root, first):
            return [tuple(root.findtext(f".//control[@id='{cid}']/{k}")
                          for k in ("left", "top", "width", "height"))
                    for cid in (first, first+1)]

        home = ET.parse(self.skin / "xml/Home.xml")
        library = ET.parse(self.skin / "xml/MyVideoNav.xml")
        doc = ET.parse(self.skin / "xml/DialogVideoInfo.xml")
        expected = buttons(home, 8100)
        self.assertEqual(expected, [("46", "23", "48", "48"), ("104", "23", "48", "48")])
        for first in (8100, 8600, 8700, 8800, 8900):
            self.assertEqual(buttons(library, first), expected)
        self.assertEqual(buttons(doc, 170), expected)
        for cid in (172, 173):
            self.assertIsNone(doc.find(f".//control[@id='{cid}']"))
        self.assertIsNone(doc.find(".//control[texture='abyss/ribbon.png']"))
        self.assertFalse(any(c.text in ("ActivateWindow(1107)", "ActivateWindow(Settings)")
                             for c in doc.iter("onclick")))
        for cid, other in (("170", "171"), ("171", "170")):
            button = doc.find(f".//control[@id='{cid}']")
            self.assertEqual(other, button.findtext("onleft"))
            self.assertEqual(other, button.findtext("onright"))
            self.assertEqual(["5200","5300","5000","5001"], [x.text for x in button.findall("ondown")])
            self.assertIn("ListItem.DBType,episode", button.find("ondown").get("condition"))
            self.assertEqual("FF101115", button.find("textureradioofffocus").get("colordiffuse"))
            circle = doc.find(f".//control[visible='Control.HasFocus({cid})'][texture='abyss/round.png']")
            self.assertEqual("52", circle.findtext("width"))
            self.assertEqual("FFF5F5F7", circle.find("texture").get("colordiffuse"))

    def test_only_the_focused_action_is_white(self):
        doc = ET.parse(self.skin / "xml/DialogVideoInfo.xml")
        primary = doc.find(".//control[@id='5000']")
        self.assertEqual("170", primary.findtext("onup"))
        self.assertIsNotNone(primary.find("content/item/onclick[.='SendClick(8)']"))
        for condition, ink in (("Control.HasFocus(5000)", "FFF5F5F7"), ("!Control.HasFocus(5000)", "660F1821")):
            group = primary.find(f"focusedlayout/control[visible='{condition}']")
            layers = group.findall(".//texture[.='abyss/tab-active.png']")
            self.assertEqual([layer.get("colordiffuse") for layer in layers],
                             ["$VAR[AbyssFlat]", ink] if ink == "660F1821" else [ink])
            if ink == "660F1821":
                self.assertIn("Abyss.DetailGlass", ET.tostring(group, encoding="unicode"))

    def test_movie_table_keeps_one_native_list_and_a_generic_fallback(self):
        doc = ET.parse(self.skin / "xml/MyVideoNav.xml")
        lists = doc.findall(".//control[@id='50']")
        self.assertEqual(1, len(lists))
        view = lists[0]
        self.assertEqual("list", view.get("type"))
        for kind in ("itemlayout", "focusedlayout"):
            *media, movie, generic = view.findall(kind)
            paths = ("sources://video/", "videodb://movies/sets/", "videodb://musicvideos/titles/")
            self.assertCountEqual([node.get("condition") for node in media],
                                  [f"String.IsEqual(Container.FolderPath,{path})" for path in paths])
            self.assertEqual("[Container.Content(movies) | Container.Content(tvshows)]", movie.get("condition"))
            self.assertEqual(9 * int(movie.get("height")), int(view.findtext("height")))
            self.assertIsNone(generic.get("condition"))
            self.assertIsNotNone(generic.find("control/texture[.='$INFO[ListItem.Icon]']"))
            xml = ET.tostring(movie, encoding="unicode")
            for key in ("Label", "Year", "Rating", "Duration(hh:mm)", "PercentPlayed", "PlayCount"):
                self.assertIn("ListItem." + key, xml)
        self.assertIsNotNone(view.find("focusedlayout/control[visible='Control.HasFocus(50)']"))
        for key in (369, 562, 563, 180):
            self.assertIsNotNone(doc.find(f".//label[.='$LOCALIZE[{key}]']"))
        detail = ET.parse(self.skin / "xml/DialogVideoInfo.xml")
        self.assertIsNone(doc.find(".//texture[@colordiffuse='1D8798DC']"))
        self.assertIsNotNone(detail.find(".//texture[@colordiffuse='CB1Active']"))
        for window in (doc, detail):
            self.assertIsNone(window.find(".//texture[.='abyss/studio.png']"))

    def test_drawer_focus_and_menu_actions(self):
        menu = ET.parse(self.skin / "xml/Custom_1120_Abyss.xml")
        self.assertEqual("32", menu.findtext("defaultcontrol"))
        bounds = []
        for cid, other, target in [(32, 33, "shutdownmenu"), (33, 32, "playersettings")]:
            button = menu.find(f".//control[@id='{cid}']")
            self.assertEqual(str(other), button.findtext("onright"))
            self.assertEqual(str(other), button.findtext("onleft"))
            self.assertEqual("34", button.findtext("ondown"))
            self.assertEqual("31", button.findtext("onup"))
            self.assertEqual("176", button.findtext("top"))
            self.assertEqual(button.find("texturefocus").get("colordiffuse"), "CB1Focus")
            self.assertEqual(button.find("texturenofocus").get("colordiffuse"), "CB1Active")
            bounds.append(tuple(button.findtext(k) for k in ("left", "width", "height")))
            self.assertIn(f"ActivateWindow({target})", [c.text for c in button.findall("onclick")])
            # Measure the translated caption together with its icon in both states.
            rows = menu.findall(f".//control[@type='grouplist'][left='{bounds[-1][0]}'][top='176']")
            self.assertEqual(2, len(rows))
            for row, ink in zip(rows, ("CB1Text", "CB1FocusText")):
                self.assertEqual("horizontal", row.findtext("orientation"))
                self.assertEqual("center", row.findtext("align"))
                self.assertEqual("244", row.findtext("width"))
                self.assertEqual(ink, row.find("control/texture").get("colordiffuse"))
                caption = row.find("control[@type='label']")
                self.assertEqual(ink, caption.findtext("textcolor"))
                self.assertEqual("auto", caption.findtext("width"))
                self.assertEqual(button.findtext("label"), caption.findtext("label"))
        # The same control paints both states across its entire hit area.
        self.assertEqual([("72", "244", "64"), ("328", "244", "64")], bounds)
        self.assertFalse(menu.findall(".//control[@type='image'][top='176']"))
        for cid in range(34, 39):
            self.assertEqual(str(cid+1 if cid < 38 else 32), menu.findtext(f".//control[@id='{cid}']/ondown"))

    def test_info_commands_and_returns(self):
        def actions(folder):
            root = ET.parse(folder / "xml/DialogVideoInfo.xml")
            return sorted((e.text, tuple(e.attrib.items())) for e in root.findall(".//content/item/onclick"))
        self.assertTrue(actions(self.base))
        commands = actions(self.skin)
        extra = [c[0] for c in commands if c[0].startswith("RunScript(skin.abyss,")]
        expected = [f"RunScript(skin.abyss,{view},$INFO[ListItem.{key}])" for view, key in
                    (("cast", "DBID"), ("collection", "SetID"), ("versions", "DBID"))]
        expected += ["RunScript(skin.abyss,favourite)"] * 2
        expected += [f"RunScript(skin.abyss,{action},$INFO[Container(5104).ListItem.DBID])"
                     for action in ("seriesplot", "serieswatched", "serieswatched")]
        self.assertCountEqual(extra, expected)
        self.assertEqual(actions(self.base), [c for c in commands if c[0] not in extra])
        info = ET.parse(self.skin / "xml/DialogVideoInfo.xml")
        for cid, target in [(5010, 5002), (4000, 5002)]:
            routes = info.findall(f".//control[@id='{cid}']/onback")
            self.assertEqual(["5252", "5302", str(target)], [x.text for x in routes])
            self.assertIn("ListItem.DBType,movie", routes[0].get("condition"))
            self.assertIsNone(routes[-1].get("condition"))
        for prop in ("More", "Preview", "Star"):
            self.assertIsNotNone(info.find(f"onload[.='ClearProperty(Abyss.{prop},movieinformation)']"))
        self.assertIsNotNone(info.find(".//control[@id='5104']/content[@target='videos']"))
        self.assertEqual("5100", info.findtext(".//control[@id='50']/onup"))

    def test_media_badges_follow_the_selected_stream(self):
        for file in ("Home", "DialogVideoInfo"):
            xml = ET.parse(self.skin / f"xml/{file}.xml")
            labels = [node.text or "" for node in xml.iter("label")]
            self.assertFalse(any("VideoResolution" in text for text in labels))
            self.assertTrue(any("AudioCodec" in text for text in labels))
            for badge in ("4K", "Dolby Vision", "HDR10", "HDR10+", "HLG"):
                self.assertIn(f"[B]{badge}[/B]", labels)
            tests = [node.text or "" for node in xml.iter("visible")]
            self.assertFalse(any("VideoResolution,480" in test for test in tests))
            self.assertTrue(any("HdrType,hdr10plus" in test for test in tests))
            self.assertTrue(any("HdrType,dolbyvision" in test for test in tests))

    def test_home_and_metadata_use_neutral_ink(self):
        for file in ("Home", "DialogVideoInfo"):
            xml = ET.parse(self.skin / f"xml/{file}.xml")
            if file == "Home":
                self.assertNotIn("FF72E79D", ET.tostring(xml.getroot(), encoding="unicode"))
            ratings = []
            for group in xml.findall(".//control[@type='group']"):
                chip = group.find("control/texture[.='abyss/format.png']")
                if chip is None:
                    continue
                self.assertEqual("1AFFFFFF", chip.get("colordiffuse"))
                star = group.find("control/texture[.='abyss/Star.png']")
                if star is not None:
                    self.assertEqual("FFF5F6F7", star.get("colordiffuse"))
                    self.assertIn(".Rating)", group.findtext("visible"))
                    ratings.append(group.findtext("control/label"))
            self.assertTrue(ratings)
            self.assertTrue(all(".Rating]" in text for text in ratings))

    def test_detail_journey_and_reduced_motion(self):
        doc = ET.parse(self.skin / "xml/DialogVideoInfo.xml")
        self.assertEqual("170", doc.findtext("defaultcontrol[@always='true']"))
        for stage, ms, pos in (("WindowOpen", 230, "start"), ("WindowClose", 165, "end")):
            moves = [a for a in doc.findall(f".//animation[@type='{stage}']")
                     if a.find(f"effect[@type='zoom'][@{pos}='107,478,329,185']") is not None]
            self.assertTrue(moves)
            for anim in moves:
                self.assertIn("!Skin.HasSetting(Abyss.Reduce)", anim.get("condition"))
                self.assertEqual(str(ms), anim.find("effect").get("time"))
        seasons = doc.find(".//control[@id='5106']")
        self.assertIsNotNone(seasons.find("onclick[.='SetFocus(5104)']"))
        self.assertEqual("5106", doc.findtext(".//control[@id='5104']/onback"))
        self.assertIn("$VAR[AbyssSeasonKey]", doc.findtext(".//control[@id='5104']/content"))
        self.assertIn("ClearProperty(Abyss.OpenEpisodes)", seasons.findtext("onunfocus"))
        self.assertEqual("5106", doc.findtext(".//control[@id='5300']/ondown"))
        self.assertEqual("5300", seasons.findtext("onup"))
        self.assertEqual("5300", seasons.findtext("onback"))

    def test_inline_episode_clears_the_previous_season(self):
        doc = ET.parse(self.skin / "xml/DialogVideoInfo.xml")
        timers = ET.parse(self.skin / "xml/Timers.xml")
        change = timers.find("timer[name='AbyssNewVideo']")
        self.assertIn("ListItem.DBType", change.findtext("start"))
        self.assertIn("ListItem.DBID", change.findtext("start"))
        for key in ("Preview", "PreviewSeason", "OpenEpisodes"):
            action = f"ClearProperty(Abyss.{key},movieinformation)"
            self.assertIn(action, [e.text for e in doc.findall("onload")])
            self.assertIn(action, [e.text for e in change.findall("onstart")])
        self.assertNotIn("Abyss.Related", ET.tostring(doc.getroot(), encoding="unicode"))
        lifts = doc.findall(".//animation[@type='Visible']/effect[@type='zoom']")
        self.assertEqual([], lifts)
        self.assertEqual(1, len(doc.findall(".//texture[.='$VAR[AbyssSeasonPoster]']")))
        self.assertNotIn("Abyss.SeasonSlot", ET.tostring(doc.getroot(), encoding="unicode"))

    def test_only_series_and_collections_have_detail_rails(self):
        doc = ET.parse(self.skin / "xml/DialogVideoInfo.xml")
        self.assertEqual("String.IsEqual(ListItem.DBType,set)", doc.findtext(".//control[@id='50']/enable"))
        for cid in (5103, 5105, 5112):
            self.assertIsNone(doc.find(f".//control[@id='{cid}']"))
        self.assertEqual("String.IsEqual(ListItem.DBType,set)", doc.findtext(".//control[@id='50']/visible"))
        self.assertEqual("50", doc.findtext(".//control[@id='5102']/ondown"))
        for cid, target in ((5300, 5106), (5301, 5106), (5302, 5106)):
            self.assertEqual(str(target), doc.findtext(f".//control[@id='{cid}']/ondown"))

    def test_confirmation_keeps_all_answers_inside_the_sheet(self):
        panel = ET.parse(self.skin / "xml/DialogConfirm.xml").find("./controls/control")
        height = int(panel.findtext("height"))
        self.assertEqual(str(height), panel.find("include/param[@name='height']").get("value"))
        row = panel.find("control[@id='9000']")
        self.assertEqual(["11", "10", "12"], [e.get("value") for e in row.findall("include/param[@name='id']")])
        self.assertEqual(3, len(row.findall("include[@content='AbyssConfirmButton']")))
        button = ET.parse(self.skin / "xml/Includes.xml").find("include[@name='AbyssConfirmButton']")
        width = int(button.findtext("param[@name='width']"))
        gap = int(row.findtext("itemgap"))
        self.assertGreaterEqual(gap, 12)
        self.assertLessEqual(3 * width + 2 * gap, int(row.findtext("width")))
        self.assertGreaterEqual(height - int(row.findtext("top")) - int(button.findtext("param[@name='height']")), 24)
        self.assertNotEqual(button.find(".//texturefocus").get("colordiffuse"),
                            button.find(".//texturenofocus").get("colordiffuse"))
        self.assertIsNotNone(panel.find("control[@id='9']/autoscroll"))
        self.assertEqual("System.Progressbar", panel.findtext("control[@id='20']/info"))

    def test_home_type_chip_is_lighter_than_stream_badges(self):
        labels = ET.parse(self.skin / "xml/Home.xml").findall(".//control[@type='label']")
        for key in (20338, 20364, 20359):
            chips = [n for n in labels if f"$LOCALIZE[{key}]" in n.findtext("label", "")]
            self.assertTrue(chips)
            for chip in chips:
                self.assertNotIn("[B]", chip.findtext("label"))
                self.assertEqual("abyss15", chip.findtext("font"))
                self.assertEqual("24", chip.findtext("height"))
                self.assertEqual("11", chip.findtext("top"))

    def test_listing_a_video_folder_does_not_change_settings_or_refresh(self):
        kodi = Mock()
        gui = Mock(WindowXMLDialog=object)
        gui.getCurrentWindowId.return_value = 10025
        with patch.dict(sys.modules, {"xbmc": kodi, "xbmcgui": gui, "xbmcaddon": Mock()}):
            library = runpy.run_path(str(self.skin / "sections.py"))["Library"]()

        kodi.getCondVisibility.return_value = True
        labels = {"Container.NumItems": "2", "Container(51).Position": "0", "Skin.String(Abyss.Folders)": ""}
        kodi.getInfoLabel.side_effect = labels.__getitem__
        for path in ("plugin://plugin.video.example/", "plugin://plugin.video.example/?season=1",
                     "videodb://tvshows/titles/", "sources://video/"):
            with self.subTest(path=path):
                labels["Container.FolderPath"] = path
                library.update("51")
                library.window.setProperty.assert_called_once_with("Abyss.PosterSlot", "0")
                library.window.setProperty.reset_mock()
                kodi.executeJSONRPC.assert_not_called()
                kodi.executebuiltin.assert_not_called()

    def test_library_tools_use_native_windows(self):
        doc = ET.parse(self.skin / "xml/MyVideoNav.xml")
        self.assertIsNotNone(doc.find(".//control[@id='8371']/onclick[.='SendClick(3)']"))
        self.assertIsNotNone(doc.find(".//control[@id='8373']/onclick[.='Filter']"))
        for cid in (50, 51):
            view = doc.find(f".//control[@id='{cid}']")
            self.assertEqual("8370", view.findtext("onup"))
            self.assertFalse(any("Container.HasParent" in a.get("condition", "") for a in view.findall("animation")))
        title = doc.find(".//control[@id='8370']")
        self.assertIn("$VAR[AbyssLibraryTitle]", title.findtext("label"))
        self.assertEqual("Action(Back)", title.findtext("onclick"))
        self.assertEqual({"50", "51"}, {n.text for n in title.findall("ondown")})
        self.assertIn("ChevronLeft", ET.tostring(title, encoding="unicode"))
        timers = ET.parse(self.skin / "xml/Timers.xml")
        parent = timers.find("./timer[name='abysslibraryparent']")
        self.assertIsNone(parent)
        self.assertEqual("true", doc.find("views").get("hideparent"))
        self.assertNotIn("hideparent", (self.skin / "xml/MyMusicNav.xml").read_text())

    def test_video_alternate_views_keep_their_own_way_back(self):
        doc = ET.parse(self.skin / "xml/MyVideoNav.xml")
        title = doc.find(".//control[@id='8374']")
        self.assertEqual("Action(Back)", title.findtext("onclick"))
        ids = set(doc.findtext("views").split(",")) - {"50", "51"}
        self.assertEqual(ids, {n.text for n in title.findall("ondown")})
        includes = ET.parse(self.skin / "xml/Includes.xml")
        views = [n for n in includes.findall("./include") if n.get("name", "").startswith("AbyssVideo")]
        routes = [n for v in views for n in v.iter("control") if n.find("viewtype") is not None]
        self.assertEqual(len(ids), len(routes))
        for route in routes:
            self.assertEqual({"8374"}, {n.text for n in route.findall("onup")})
            self.assertFalse(any("Container.HasParent" in a.get("condition", "") for a in route.findall("animation")))
        sort = ET.parse(self.skin / "xml/DialogSelect.xml")
        self.assertIsNotNone(sort.find(".//include[.='AbyssSortMenu']"))
        self.assertIsNotNone(sort.find(".//include[.='AbyssNativeDefaultDialogSelectLayout']"))
