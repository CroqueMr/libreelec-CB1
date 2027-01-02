# SPDX-License-Identifier: GPL-2.0-only
"""Remote navigation and text rendering for the Abyss video screens."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET


SKIN = Path(os.environ["CB1_ABYSS_SOURCE"])
with patch.object(sys, "path", [str(SKIN), *sys.path]), patch.dict(sys.modules):
    import cinema
    import library
    import scene
    import series_view
    from abyss.excerpt import episode_cast


class VideoNavigationTests(unittest.TestCase):
    def test_pcm_stream_aliases_have_one_compact_badge(self):
        for item in ("ListItem", "Container(5100).ListItem", "Container(203).ListItem"):
            badges = ET.fromstring("<controls>" + cinema.format_badges(item) + "</controls>")
            for codec in ("pcm", "pcm_s16le", "pcm_s24le", "pcm_bluray", "mp3float", "aac_latm"):
                key = f"String.IsEqual({item}.AudioCodec,{codec})"
                widths = [b.findtext("width") for b in badges if key in b.findtext("visible")]
                self.assertEqual(["58", "235"], widths)
                self.assertIn(" + ![", badges[-1].findtext("visible"))
            self.assertIn("truehd_atmos", badges[-2].findtext("visible"))

    def test_short_rows_keep_their_real_cards_and_focus_ring(self):
        definitions = {}
        with patch.object(sys, "path", [str(SKIN), *sys.path]):
            cinema.home(definitions)
        for name, *_ in cinema.ROWS:
            row = ET.fromstring(definitions["Row" + name])
            rail = row.find(".//control[@type='fixedlist']")
            self.assertEqual("top", rail.findtext("aligny"))
            self.assertEqual("1", rail.findtext("focusposition"))
            for count, (w, h, step) in cinema.FORMATS.items():
                layout = ("FavouriteList" if name == "Favourites" else "List") + str(count)
                self.assertIsNotNone(rail.find(f"include[@content='Abyss{layout}']"))
                shape = ET.fromstring("<slot>" + definitions[layout] + "</slot>")
                visible = {5:5, 6:6, 17:7, 7:7, 8:8}[count]
                self.assertEqual(visible-1, int(shape.findtext("endmovement")))
                left = int(shape.findtext("left"))
                edges = ET.fromstring("<slot>" + cinema.edges(rail.get("id"), count) + "</slot>")
                self.assertEqual(visible, len(edges))
                for position, ring in enumerate(edges, 1):
                    self.assertIn(f".Position({position})", ring.findtext("visible"))
                    self.assertEqual(left + position*step - 7, int(ring.findtext("left")))
                    self.assertEqual(w + 14, int(ring.findtext("width")))
                    self.assertLessEqual(int(ring.findtext("left")) + int(ring.findtext("width")), 1920)
            for direction in ("onleft", "onright"):
                self.assertEqual([rail.get("id")], [e.text for e in rail.findall(direction)])

    def test_detail_rows_frame_only_the_focused_artwork(self):
        root = ET.fromstring("<controls>" + scene.lower() + series_view.episodes() + "</controls>")
        for cid in (5104, 50):
            row = root.find(f".//control[@id='{cid}']")
            normal, active = row.find("itemlayout"), row.find("focusedlayout")
            self.assertEqual(normal.attrib, active.attrib)
            self.assertEqual(0, int(row.findtext("width")) % int(active.get("width")))
            selector = "control[texture='abyss/episode-ring.png']"
            self.assertIsNone(normal.find(selector))
            ring, = active.findall(selector)
            self.assertEqual(f"Control.HasFocus({cid})", ring.findtext("visible"))
            ink = scene.PAPER if cid == 5104 else "CB1Accent"
            self.assertEqual(ink, ring.find("texture").get("colordiffuse"))
            self.assertLessEqual(int(ring.findtext("width")), int(active.get("width")))
            title = active.find("control[@type='label']")
            self.assertEqual("FFF5F6F7" if cid == 5104 else ink, title.findtext("textcolor"))
            self.assertGreaterEqual(int(title.findtext("top")), int(ring.findtext("height")))
            for label in active.findall("control[@type='label']"):
                self.assertLessEqual(int(label.findtext("top")) + int(label.findtext("height")),
                                     int(row.findtext("height")))

    def test_sets_use_film_art_without_changing_non_set_cast(self):
        root = ET.fromstring("<controls>" + scene.lower() + "</controls>")
        group = root.find(".//control[@id='5100']")
        tab = group.find(".//control[@id='5102']/..")
        self.assertLessEqual(int(tab.findtext("left")) + int(tab.findtext("width")), int(group.findtext("width")))
        self.assertGreaterEqual(int(tab.findtext("width")), 160)
        art = ET.fromstring("<controls>" + scene.artwork() + "</controls>")
        poster = art.find(".//control[texture='$INFO[Container(50).ListItem.Art(poster)]']/..")
        self.assertIn(scene.HAS_FILMS, poster.findtext("visible"))
        self.assertIn("String.IsEmpty(ListItem.Art(poster))", poster.findtext("visible"))
        for icon in art.findall(".//control[texture='$INFO[ListItem.Icon]'][width='254']"):
            self.assertIn("!" + scene.SET, icon.findtext("visible"))
        self.assertIn("Container(50).ListItem.Art(fanart)", scene.backdrop())
        self.assertIn("Container(50).ListItem.Plot", scene.variables())

    def test_season_labels_and_episode_row_share_one_sheet(self):
        root = ET.fromstring("<controls>" + series_view.seasons() + series_view.episodes() + "</controls>")
        seasons = root.find(".//control[@id='5106']")
        episode = root.find(".//control[@id='5104']")
        self.assertIn("videodb://tvshows/titles/", seasons.findtext("content"))
        self.assertEqual(seasons.find("itemlayout").attrib, seasons.find("focusedlayout").attrib)
        self.assertFalse(seasons.findall(".//texture[.='abyss/season-ring.png']"))
        self.assertEqual("center", seasons.findtext("itemlayout/control/align"))
        self.assertEqual("5300", seasons.findtext("onup"))
        self.assertEqual("5300", seasons.findtext("onback"))
        for direction in ("onclick", "ondown"):
            jump, pending = seasons.findall(direction)
            self.assertEqual(jump.text, "SetFocus(5104)")
            self.assertIn("!Container(5104).IsUpdating", jump.get("condition"))
            self.assertIn("Abyss.OpenEpisodes", pending.text)
        self.assertEqual("5106", episode.findtext("onup"))
        self.assertEqual("5106", episode.findtext("onback"))
        self.assertIn("Abyss.Preview", scene.PREVIEW)
        self.assertNotIn("HasFocus", scene.PREVIEW)
        self.assertIn("Container(5106).ListItem.Art(poster)", scene.variables())
        self.assertEqual(scene.artwork().count("$VAR[AbyssSeasonPoster]"), 1)
        self.assertNotIn("Container(5104).ListItem.Art(thumb)", scene.artwork())

    def test_text_paging_and_credits(self):
        for compact in (True, False):
            root = ET.fromstring("<controls>" + scene.story(compact) + "</controls>")
            text = root.find("control[@type='textbox']")
            self.assertEqual("$VAR[AbyssDetailText]", text.findtext("label"))
            page = text.findtext("pagecontrol")
            self.assertIsNotNone(root.find(f"control[@type='scrollbar'][@id='{page}']"))
            reader = root.find("control[@type='button']")
            self.assertEqual(f"PageUp({page})", reader.findtext("onup"))
            self.assertEqual(f"PageDown({page})", reader.findtext("ondown"))
            self.assertEqual(f"PageDown({page})", reader.findtext("onclick"))
            self.assertEqual("5100" if compact else "5000", reader.findtext("onback"))
            self.assertLessEqual(int(text.findtext("top")) + int(text.findtext("height")),
                                 734 if compact else 1080)
        variables = ET.fromstring("<includes>" + scene.variables() + "</includes>")
        values = variables.find("variable[@name='AbyssDetailText']").findall("value")
        self.assertIn("Container(5104).ListItem.Plot", series_view.description())
        self.assertIn("AbyssEpisodeCast", series_view.description())
        self.assertIn("VideoInfoPlotVar", values[0].text)
        self.assertIn("ListItem.Cast(comma)", values[0].text)

    def test_episode_cast_tracks_the_episode_id_and_caches_revisits(self):
        xbmc = Mock()
        names = [{"name": "Jo"}, {"name": "Lou"}, {"name": "Jo"}]
        xbmc.executeJSONRPC.side_effect = [json.dumps({"result": {"episodedetails": {"cast": names}}}),
                                           '{"error": {"code": -32602}}']
        episode_cast.cache_clear()
        self.addCleanup(episode_cast.cache_clear)
        with patch.dict(sys.modules, {"xbmc": xbmc}):
            self.assertEqual("Jo, Lou", episode_cast("2"))
            self.assertEqual("", episode_cast("3"))
            self.assertEqual("Jo, Lou", episode_cast("2"))
        self.assertEqual([2, 3], [json.loads(c.args[0])["params"]["episodeid"]
                                  for c in xbmc.executeJSONRPC.call_args_list])

    @unittest.skipUnless(os.environ.get("KODI_NATIVE_SOURCE_TREE"), "Set patched Kodi source tree")
    def test_library_headings_and_sort_rows(self):
        base = Path(os.environ["KODI_NATIVE_SOURCE_TREE"]) / "addons/skin.estuary/xml"
        video = library.gallery(base)
        back = ET.fromstring(video).find(".//control[@id='8370']")
        self.assertIn("videodb://movies/titles/", back.findtext("visible"))
        self.assertIn("videodb://tvshows/titles/", back.findtext("visible"))
        self.assertNotIn("Container.HasParent", back.findtext("visible"))
        shows = ET.fromstring(library.show_gallery(video))
        button = shows.find(".//control[label='$LOCALIZE[14022]']")
        self.assertGreaterEqual(int(button.findtext("radioposx")), 18)
        self.assertEqual("51", button.findtext("ondown"))
        menu = ET.fromstring(library.sort_menu()).find(".//control[@type='list']")
        for child in menu.findall("focusedlayout/control"):
            self.assertGreaterEqual(int(child.findtext("left")), 0)
            self.assertLessEqual(int(child.findtext("left")) + int(child.findtext("width")),
                                 int(menu.findtext("width")))
