# SPDX-License-Identifier: GPL-2.0-only
"""Skin the OSD while reusing Kodi's action lists, seek controls and CB1 panels."""
from xml.etree import ElementTree as ET

from cinema import shift
from layout import GREEN, WHITE, btn, control, group, header_clock, img, label, nav, tab_type, tag, window


SEEK_HOLD = "Skin.TimerIsRunning(abyssseekdelta)"
SEEK_STEP = "Player.Seeking + !String.IsEmpty(Player.SeekStepSize)"


# 54 px for zero or a signed digit, then 64, 74 and 88 for longer jumps.
SEEK_WIDTHS = ((10, 5), (100, 5), (1000, 7))


def seek_delta():
    # Keep the number and its width on the same source, including a cancelled step.
    sources = (
        (SEEK_STEP, "Player.SeekStepSize"),
        (f"{SEEK_HOLD} + String.IsEmpty(Player.SeekStepValue)", None),
        # A literal '+' splits skin conditions. The clock parser accepts either sign.
        ("!String.IsEmpty(Player.SeekOffset) + !Integer.IsEqual(Player.SeekOffset(hh:mm:ss),0)",
         "Player.SeekOffset"),
        (f"{SEEK_HOLD} + !String.IsEmpty(Player.SeekStepValue)", "Player.SeekStepValue"),
    )
    values = ""
    for condition, source in sources:
        text = f"$INFO[{source}(secs)]" if source else "0"
        values += f'<value condition="{condition}">{text}</value>'
    xml = f'<variable name="AbyssSeekDelta">{values}<value>0</value></variable>'
    for limit, _ in SEEK_WIDTHS:
        cases = []
        previous = []
        for condition, source in sources:
            if source:
                # The time parser reads -00:MM:SS as MM:SS. An offset with
                # negative hours always belongs to the widest class.
                clock = f"{source}(hh:mm:ss)"
                match = f"[Integer.IsGreaterOrEqual({clock},{limit}) | Integer.IsLess({clock},0)]"
                cases.append("[" + " + ".join(previous + [condition, match]) + "]")
            previous.append(f"![{condition}]")
        xml += f'<expression name="AbyssSeekAtLeast{limit}">' + " | ".join(cases) + "</expression>"
    return xml


def seek_badge():
    # Keep both ends round and the number still. Only the connecting strip
    # stretches. Kodi reverses the slides when the user steps back.
    left = right = middle = ""
    span = 4
    for limit, step in SEEK_WIDTHS:
        test = f"$EXP[AbyssSeekAtLeast{limit}]"
        left += shift("slide", f"-{step},0", test)
        right += shift("slide", f"{step},0", test)
        middle += shift("zoom", f"{100 * (span + step*2) / span:.4f},100", test, "auto")
        span += step*2
    return (img("pill", 17, 0, 50, 50, "CB1Track", border=24, extra=left)
            + img("pill", 21, 0, 50, 50, "CB1Track", border=24, extra=right)
            + img("colors/white.png", 42, 0, 4, 50, "CB1Track", extra=middle)
            + label("$VAR[AbyssSeekDelta]", 0, 0, 88, 50, 18, "FF07121F", "center"))


def seek_track(x, y, width, focus, show):
    """Kodi moves the cursor and clamps the bubble inside the track."""
    motion = "!Skin.HasSetting(Abyss.Reduce)"
    jumping = (f"[[{SEEK_STEP}] | {SEEK_HOLD} | "
               "[!Player.Seeking + Player.HasPerformedSeek(1) + !String.IsEmpty(Player.SeekOffset)]]")
    track = img("colors/white.png", 0, 22, width, 6, "60FFFFFF")
    track += control("image", 0, 22, 1, 6,
                     '<texture colordiffuse="CB1Track">colors/white.png</texture>', 9871)
    for info in ("Player.Chapters", "Player.SceneMarkers"):
        track += control("ranges", 0, 20, width, 10, '<texturebg colordiffuse="00FFFFFF">colors/white.png</texturebg>'
                         '<righttexture colordiffuse="FF071013">colors/white.png</righttexture>' + tag("info", info))
    track += control("image", 0, 20, 10, 10, '<visible>Player.Seeking</visible>'
                     '<texture colordiffuse="CB1Text">abyss/nub.png</texture>', 9875)
    knob = img("nub", 60, 15, 20, 20, "CB1Text")
    knob += (f'<animation effect="zoom" start="58" end="100" center="70,25" '
             f'time="150" condition="{motion}" tween="cubic" easing="out">VisibleChange</animation>')
    cursor = img("nub", 63, 18, 14, 14, "CB1Track")
    cursor += group(knob, f"{focus} + !{jumping}", w=140, h=50)
    # Kodi zooms in parent space. Follow the moving group's actual centre,
    # including when SeekCursor clamps it to either end of the track.
    bubble = (f'<animation effect="zoom" condition="{motion}" center="auto" '
              'start="18,28" end="100,100" time="160" tween="cubic" easing="out">Visible</animation>'
              f'<animation effect="zoom" condition="{motion}" center="auto" '
              'start="100,100" end="18,28" time="225" tween="cubic" easing="out">Hidden</animation>')
    cursor += group(bubble + seek_badge(), jumping, x=26, w=88, h=50, cid=9873)
    track += group(cursor, x=-70, w=140, h=50, cid=9872)
    return group(track, show, x, y - 25, width, 50, 9870)


def seek(root, folder):
    """Keep the native seek dialog open briefly when opposing steps cancel."""
    for gate in root.findall("visible"):
        if gate.text and "Player.HasPerformedSeek(3)" in gate.text:
            gate.text += " | " + SEEK_HOLD
    show = ("Window.IsActive(fullscreenvideo) + !VideoPlayer.Content(LiveTV) + "
            "!Player.HasGame + !Window.IsVisible(playerprocessinfo) + !Player.ShowInfo + "
            f"String.IsEmpty(Player.SeekNumeric) + [Player.Seeking | Player.HasPerformedSeek(3) | Player.Paused | {SEEK_HOLD}]")
    # Estuary's separate top overlay is also listening to the seek window.
    # Retain it for PVR, music and numeric input only when our track is absent.
    overlay = folder / "Custom_1109_TopBarOverlay.xml"
    if overlay.is_file():
        doc = ET.parse(overlay)
        ET.SubElement(doc.getroot(), "visible").text = "![" + show + "]"
        doc.write(overlay, encoding="utf-8", xml_declaration=True)
    controls = root.find("controls")
    for item in controls.findall("control"):
        ET.SubElement(item, "visible").text = "![" + show + "]"
    show += " + !Window.IsVisible(videoosd)"
    body = img("floor", 0, 765, 1920, 315)
    body += seek_track(96, 978, 1728, "true", show)
    body += label("$INFO[Player.SeekTime]", 96, 1000, 380, 44, 21, "CB1Text")
    body += label("−$INFO[Player.TimeRemaining]", 1444, 1000, 380, 44, 21, "CB1Text", "right")
    body = tab_type(body)
    controls.append(ET.fromstring(group(body, show)))


def centre_actions(left, right, gap):
    # The midpoint moves by half the width of each visible side button.
    # Reuse Kodi's visibility rules, including chapter, playlist and PVR controls.
    offsets = {}
    for strip, sign in ((left, 1), (right, -1)):
        for button in ET.fromstring("<strip>" + strip + "</strip>"):
            tests = button.findall("visible")
            condition = " + ".join(f"[{v.text}]" for v in tests) or "true"
            width = int(button.findtext("width")) + gap
            offsets[condition] = offsets.get(condition, 0) + sign * width // 2
    return "".join(f'<animation effect="slide" end="{dx},0" time="0" '
                   f'condition="{test}">Conditional</animation>'
                   for test, dx in offsets.items() if dx)


def osd(base):
    src = ET.parse(base / "VideoOSD.xml")
    bar = src.find(".//control[@id='200']/..")
    timeline = bar.find("control[@id='6000']")
    # Native timeshift uses the full-width track defined by DialogSeekBar.
    timeline.find("top").text = "960"
    # Estuary sends focus to its hidden step button, not to the mouse slider.
    # Keep timeshift actions intact. In a paused film Right still seeks forward.
    cursor = timeline.find("control[@id='87']")
    forward, advance = cursor.findall("onright")
    forward.set("condition", "!Player.Paused | !VideoPlayer.Content(LiveTV)")
    advance.set("condition", "Player.Paused + VideoPlayer.Content(LiveTV)")
    # The complete overlay now enters as a unit. Retain the native PVR actions.
    for animation in timeline.findall("animation"):
        timeline.remove(animation)
    for slider in timeline.findall("control[@type='slider']"):
        if slider.findtext("action") != "seek":
            continue
        slider.find("left").text = "211"
        slider.find("width").text = "1498"
        selected = slider.findtext("visible").startswith("Control.HasFocus(87)")
        slider.find("top").text = "-53" if selected else "-47"
        slider.find("height").text = "38" if selected else "26"
        # Preserve the native pointer hit area without painting a second handle.
        for key in ("textureslidernib", "textureslidernibfocus"):
            slider.find(key).set("colordiffuse", "00FFFFFF")
            slider.find(key).text = "abyss/nub.png"
    body = img("floor", 0, 478, 1920, 602)
    meta = "[B]$INFO[VideoPlayer.Title][/B]"
    has_logo = "!String.IsEmpty(Player.Art(clearlogo))"
    caption = img("$INFO[Player.Art(clearlogo)]", 0, 0, 296, 80, test=has_logo, aspect="keep")
    caption += label(meta, 0, 0, "auto", 72, 45, test="String.IsEmpty(Player.Art(clearlogo))",
                     extra="<scroll>true</scroll>")
    caption += label("$LOCALIZE[21396] $INFO[Player.Chapter] / $INFO[Player.ChapterCount]",
                     0,10,430,72,21,"CB1Muted",test="Player.ChapterCount")
    body += control("grouplist",86,831,1210,86,"<orientation>horizontal</orientation><itemgap>22</itemgap>"+caption)
    body += img("Pause",86,57,28,28,"CB1Text","Player.Paused")
    body += label(112,127,45,732,53,23,"CB1Text",test="Player.Paused")
    body += label("$INFO[Player.FinishTime(hh:mm),$LOCALIZE[31080] ]",1310,846,522,67,22,
                  "CB1Muted","right",test="!VideoPlayer.Content(livetv)")
    body += label("$INFO[Player.SeekTime]", 86, 900, 118, 52, 21, "CB1Text")
    body += label("$INFO[Player.Duration]", 1716, 900, 118, 52, 21, "CB1Text", "right")
    body += seek_track(211, 926, 1498, "Control.HasFocus(87)",
                       "Player.SeekEnabled + !VideoPlayer.Content(livetv)")
    body = group(body, "!VideoPlayer.Content(livetv)") + ET.tostring(timeline, encoding="unicode")
    icons = {600: "SkipBack", 601: "RotateCcw", 603: "Square", 606: "RotateCw", 607: "SkipForward",
             804: "Grid3X3", 70040: "Tv", 70041: "Calendar", 70042: "ListVideo", 70043: "Info",
             70045: "BookOpen", 70046: "Captions", 70047: "Images", 70048: "Settings"}

    def transport(*args, **kwargs):
        button = ET.fromstring(btn(*args, **kwargs, surface="CB1Active"))
        button.find("texturefocus").set("colordiffuse", "CB1Track")
        button.find("focusedcolor").text = "FF07121F"
        if button.get("type") == "radiobutton":
            button.find("radiowidth").text = button.find("radioheight").text = "30"
            button.find("radioposy").text = "16"
            if not button.findtext("label"):
                button.find("radioposx").text = str((int(button.findtext("width")) - 30) // 2)
            for state in ("on", "off"):
                button.find(f"textureradio{state}focus").set("colordiffuse", "FF07121F")
        button.append(ET.fromstring('<animation effect="zoom" start="100" end="105" '
                                    'center="auto" time="135" tween="cubic" easing="out" '
                                    'condition="!Skin.HasSetting(Abyss.Reduce)">Focus</animation>'))
        return ET.tostring(button, encoding="unicode")

    def native(cid):
        item = src.find(f".//control[@id='{cid}']")
        actions = "".join(ET.tostring(elem, encoding="unicode") for elem in item
                          if elem.tag in ("onclick", "visible", "enable"))
        return transport(cid, "", 0, 0, 62, 62, "", "", icon=icons[cid], extra=actions)

    play = transport(602, "", 0, 0, 62, 62, "PlayerControl(Play)", nav(601, 606, 87, 0))
    for condition, icon in (("Player.Paused | Player.Forwarding | Player.Rewinding", "Play"),
                            ("!Player.Paused + !Player.Forwarding + !Player.Rewinding", "Pause")):
        play += img(icon, 16, 16, 30, 30, "FF07121F", f"[{condition}] + Control.HasFocus(602)")
        play += img(icon, 16, 16, 30, 30, "CB1Text", f"[{condition}] + !Control.HasFocus(602)")
    left = native(600) + native(601) + group(play, "Player.PauseEnabled", w=62, h=62, cid=698)
    left += native(606) + native(607) + native(603)
    record = src.find(".//control[@id='608']")
    for key, value in (("width", "62"), ("height", "62"), ("radiowidth", "54"),
                       ("radioheight", "54"), ("radioposx", "4"), ("radioposy", "4")):
        record.find(key).text = value
    record.find("animation").set("center", "31,31")
    record.find("texturenofocus").attrib.update(border="12", colordiffuse="CB1Active")
    record.find("texturenofocus").text = "abyss/corner.png"
    left += ET.tostring(record, encoding="unicode")
    right = "".join(native(i) for i in [804, 70040, 70041, 70042, 70043, 70045, 70046, 70047, 70048])
    close = "Dialog.Close(videoosd,true)"
    info = "Action(PlayerProcessInfo)"
    tools = (
        (851, "Player Info", "cb1-infotv", 188, [close, info]),
        (852, "Quick Switch", "cb1-quick", 204, [close, "Action(PlaybackModeMenu)"]),
        (853, "Signal Analyzer", "cb1-analyzer", 222, [close, "SetProperty(Abyss.Analysis,1,home)", info]),
        (854, "Omniphony", "cb1-omniphony", 190, [close, "ActivateWindow(playerprocessinfo,omniphony)"]),
    )
    middle = "".join(transport(cid, name, 0, 0, width, 62, actions, "", icon=icon, size=21,
                               test="System.GetBool(dvbridge.enhancedinfo)" if cid in (853, 854) else "",
                               align="right", icon_x=12, offset=15)
                     for cid, name, icon, width, actions in tools)
    # Each visible action owns its background. Kodi removes hidden items and their gaps.
    strips = ""
    side_gap = 4
    for cid, x, w, prev, nxt, items, align, gap in (
            (201, 86, 458, 70048, 851, left, "left", side_gap),
            (203, 546, 828, 608, 804, middle, "center", 8),
            (202, 1244, 590, 854, 600, right, "right", side_gap)):
        links = nav(prev, nxt, 87, 0)
        if cid == 203:
            links += centre_actions(left, right, side_gap)
        if cid == 202:
            links = ('<onleft condition="System.GetBool(dvbridge.enhancedinfo)">854</onleft>'
                     '<onleft condition="!System.GetBool(dvbridge.enhancedinfo)">852</onleft>'
                     + nav(0, nxt, 87, 0))
        strips += control("grouplist", x, 985, w, 62, links +
                          f"<orientation>horizontal</orientation><align>{align}</align><itemgap>{gap}</itemgap>" + items, cid)
    body += group(strips, cid=200)
    motion = ('<animation type="WindowOpen" condition="!Skin.HasSetting(Abyss.Reduce)">'
              '<effect type="slide" start="0,15" end="0,0" time="152" tween="cubic" easing="out"/>'
              '<effect type="fade" start="0" end="100" time="152"/></animation>'
              '<animation type="WindowClose" condition="!Skin.HasSetting(Abyss.Reduce)">'
              '<effect type="slide" start="0,0" end="0,10" time="123"/>'
              '<effect type="fade" start="100" end="0" time="123"/></animation>')
    body = group(motion + tab_type(body), bar.findtext("visible"))
    return window(602, ET.tostring(src.find("controls/control"), encoding="unicode") +
                  '<include condition="Skin.HasSetting(touchmode)">TouchBackOSDButton</include>' + body,
                  extra='<onload condition="!Player.PauseEnabled">SetFocus(603)</onload><depth>DepthOSD</depth>')


def analyzer():
    # Wait for the real CB1 dialog. Never dispatch an unscoped Select to playback.
    return """<window type="dialog" id="1124">
      <visible>String.IsEqual(Window(Home).Property(Abyss.Analysis),1) + Window.IsActive(playerprocessinfo)</visible>
      <onload>ClearProperty(Abyss.Analysis,home)</onload>
      <onload condition="String.IsEqual(Window(playerprocessinfo).Property(DV.Enhanced),true) + !String.IsEqual(Window(playerprocessinfo).Property(DV.Analyzer),true)">Action(Select,playerprocessinfo)</onload>
      <controls><control type="label"><visible>false</visible></control></controls>
    </window>"""
