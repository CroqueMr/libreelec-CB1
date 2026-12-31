# SPDX-License-Identifier: GPL-2.0-only
"""CB1 first-run controls, in the same 1080p units as the film library."""
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from layout import btn, control, divider, group, img, label, nav, tag, window
import preferences

MEDIA = "special://xbmc/addons/service.cb1.welcome/resources/media/"
WHITE = "FFF5F7FC"
MUTED = "FFBBC8DB"
BLANK = "colors/white.png"


def prop(key):
    return f"$INFO[Window.Property({key})]"


def text(i):
    return prop(f"s{32000+i}")


def local(i):
    return f"$ADDON[service.cb1.welcome {32000+i}]"


def title(value, x, y, width, size=55):
    return label(f"[B]{value}[/B]", x, y, width, 84, size, WHITE)


def copy(value, x, y, w, h, size=27):
    return control("textbox", x, y, w, h, tag("label", value) +
                   f"<font>abyss{size}</font><textcolor>{MUTED}</textcolor>"
                   '<autoscroll delay="3600" time="1800" repeat="4200">true</autoscroll>')


def backdrop():
    body = img("abyss/lueur-Ink.jpg", 0, 0, 1920, 1080)
    body += img(BLANK, 0, 0, 1920, 1080, "81030B17")
    body += img("sheet-wash", 0, 0, 1920, 1080, "B90F243D")
    return body


def base():
    body = backdrop()
    body += img("libreelec-cb1-white", 120, 45, 322, 65, aspect="keep")
    for y in (153, 897):
        body += img(BLANK, 120, y, 1680, 1, "24C0DBFF")
    return body


def footer_hint(value):
    return (img("Info", 120, 963, 26, 26, MUTED)
            + label(value, 160, 934, 1115, 83, 21, MUTED))


def button(cid, caption, x, y, width, links, *, height=76, align="center", extra="", surface=True, size=25):
    focus = f"Control.HasFocus({cid})"
    layer = img("corner", x, y, width, height, "CB1Track", focus, border=15)
    layer += img("corner", x+2, y+2, width-4, height-4, "CB1Focus", focus, border=14)
    if surface:
        layer += img("corner", x, y, width, height, "CB1Active", "!" + focus, border=15)
    return layer + btn(cid, caption, x, y, width, height, "", links, extra=extra, size=size,
                       color="CB1Text", focus="CB1FocusText", align=align)


def step(i):
    body = label(prop("step"), 1110, 40, 399, 74, 23, MUTED, "right")
    for j in range(1, 6):
        shade = WHITE if i == j else ("FF8AAACA" if j < i else "30D3DFF7")
        body += img(BLANK, 1538+(j-1)*54, 74, 46, 5, shade)
    if i < 5:
        name = ("summit", "lighthouse", "city", "trees")[i-1]
        body += img(MEDIA + f"guide-{name}.png", 786, 176, 1240, 698,
                    "F7FFFFFF").replace('<texture ', f'<texture diffuse="{MEDIA}mural-mask.png" ')
    return body


def capsule(x, y, w, h, color, extra=""):
    # The two semicircles must keep their native radius. Stretch only
    # the opaque columns in the middle, never the top and bottom edges.
    texture = "tab-active" if h == 48 else f"ink-cap-{h}"
    r = h // 2
    return img(texture, x, y, w, h, color, border=f"{r},0,{r},0", extra=extra)


def toggle(x, y, selected):
    track = capsule(x, y, 72, 38, "FF91AEC9")
    off = capsule(x+2, y+2, 68, 34, "FF10253D") + capsule(x+7, y+7, 24, 24, "FFC9D6E8")
    on = capsule(x+41, y+7, 24, 24, "FF0B1C31")
    return track + group(off, "!" + selected) + group(on, selected)


def preview_edge(x, y, w, h, shape="preview"):
    return img(f"ink-{shape}-rim", x, y, w, h, "505D7592" if shape == "phone" else "554D6686")


def entry(cid, icon, key, y, description=None):
    line = img(icon, 143, y+31, 31, 31, MUTED)
    line += label(text(key) if isinstance(key, int) else key, 195, y+(13 if description else 0),
                  425, 42 if description else 94, 26, "CB1Text")
    if description:
        line += label(text(description), 195, y+53, 518, 40, 21, MUTED)
        line += toggle(761, y+34, f"String.IsEqual(Window.Property(toggle{cid}),1)")
    else:
        line += label(f"$INFO[Control.GetLabel({cid})]", 510, y, 280, 94, 24, MUTED, "right")
        line += img("ChevronRight", 807, y+35, 25, 25, MUTED)
    return line


def networks():
    content = nav(1501, 1500, 1200, 1500) + '<scrolltime>190</scrolltime>'
    for kind in ("itemlayout", "focusedlayout"):
        line = img("corner", 0, 0, 740, 92, "CB1Focus", "Control.HasFocus(1200)", border=15) if kind == "focusedlayout" else ""
        wired = "String.IsEqual(ListItem.Property(netType),ethernet)"
        online = "[String.IsEqual(ListItem.Property(State),online) | String.IsEqual(ListItem.Property(State),ready)]"
        for check, icon, name in ((wired, "Network", "Ethernet"), ("!" + wired, "Lock", "$INFO[ListItem.Label]")):
            line += img(icon, 23, 31, 30, 30, MUTED, check)
            line += label(name, 75, 0, 435, 93, 26, "CB1Text", test=check)
        line += label(text(61), 514, 0, 167, 93, 23, MUTED, "right", online)
        line += img("Check", 689, 34, 24, 24, MUTED, online)
        line += img("ChevronRight", 689, 34, 24, 24, MUTED, "!" + online)
        line += divider(0, 93, 740)
        content += f'<{kind} height="94" width="740">{line}</{kind}>'
    return control("list", 120, 497, 740, 282, content, 1200)


def tools():
    body = title("CB1 Studio", 120, 250, 602, 45)
    body += copy(text(23), 120, 329, 586, 144, 26)
    body += title("CB1 Remote", 120, 477, 602, 45)
    body += copy(text(24), 120, 562, 586, 149, 26)
    body += img("corner", 120, 718, 602, 86, "FF8AAACA", border=16)
    body += img("corner", 122, 720, 598, 82, "FF1C4268", border=14)
    body += button(1600, text(25), 120, 718, 602, nav(1501, 1601, 1600, 1500),
                   height=86, surface=False, align="left", extra=tag("textoffsetx", 22), size=25)
    body += toggle(623, 742, "String.IsEqual(Window.Property(studio),1)")
    body += img(MEDIA + "phone-remote.webp", 1546, 247, 254, 551, aspect="keep", mask="ink-phone-mask")
    body += preview_edge(1546, 247, 254, 551, "phone")
    for i, photo in enumerate(("studio-picture.webp", "omniphony-scene-ink.jpg", "omniphony-room-ink.jpg")):
        x, w = ((852, 136), (1002, 148), (1164, 268))[i]
        slide = img(MEDIA + photo, 775, 316, 736, 414, mask="ink-preview-mask")
        badge = img("corner", x, 750, w, 57, "FF1B3C5D", border=12)
        automatic = "String.IsEqual(Window.Property(photo),auto)"
        selected = f"String.IsEqual(Window.Property(photo),{i})"
        # Only the panel artwork cycles. Focus stays on the actual remote
        # control and picking any of the three illustrations stops the cycle.
        transition = motion("fade", 0, 100, i*4500, 11250) if i else ""
        body += group(slide + transition, automatic)
        if i < 2:
            transition += motion("fade", 100, 0, (i+1)*4500, 11250)
        body += group(badge + transition, automatic)
        body += group(slide + badge, selected)
        body += button(1601+i, text(26+i), x, 750, w, nav(1600+i, 1602+i if i < 2 else 1500, 0, 1500),
                       height=57, surface=False, size=22)
    body += preview_edge(775, 316, 736, 414)
    return body + footer_hint(text(57))


def update_tools():
    # An upgrade can still be using Estuary or a third-party skin. Reuse
    # the first-run controls with absolute artwork and standard Kodi fonts.
    content = base() + label(local(58), 1050, 41, 750, 72, 25, MUTED, "right") + tools()
    content += button(1501, local(4), 1322, 938, 254, nav(1600, 1500, 1600, 0), surface=False)
    content += button(1500, local(19), 1596, 938, 204, nav(1501, 0, 1600, 0), size=24,
                      align="left", extra=tag("textoffsetx", 30))
    content += img("ChevronRight", 1753, 963, 24, 25, MUTED)
    for key in (23, 24, 25, 26, 27, 28, 57):
        content = content.replace(text(key), local(key))
    root = ET.fromstring(window(1600, content))
    colours = {"CB1Track": "FF8AAACA", "CB1Focus": "FF29435F", "CB1Active": "FF152F4B",
               "CB1Text": WHITE, "CB1FocusText": WHITE}
    for node in root.iter():
        if node.tag == "texture":
            for key, path in (("path", node.text), ("diffuse", node.get("diffuse"))):
                if not path or path.startswith("special://"):
                    continue
                asset = "special://xbmc/addons/skin.abyss/media/" + path
                if key == "path":
                    node.text = asset
                else:
                    node.set(key, asset)
            colour = node.get("colordiffuse")
            if colour in colours:
                node.set("colordiffuse", colours[colour])
        elif node.tag == "font":
            size = int(node.text[5:])
            node.text = "font45" if size == 45 else "font12" if size >= 24 else "font10"
        elif node.text in colours:
            node.text = colours[node.text]
    return ET.tostring(root, encoding="unicode")


def setup():
    body = base()
    # Optional module callbacks keep their native IDs. Only the presentation changes.
    for cid in (1390, 1391, 1399, 1400, 1403, 1404, 32300, 1000):
        kind = {1400: "textbox", 1000: "list"}.get(cid, "label")
        content = '<itemlayout height="1" width="1"/><focusedlayout height="1" width="1"/>' if cid == 1000 else ""
        body += control(kind, 0, 0, 1, 1, "<visible>false</visible>" + content, cid)
    for cid, y in ((1401, 595), (1402, 642), (1407, 528), (1406, 638)):
        radio = cid in (1406, 1407)
        height = 110 if radio else 94
        content = ('<textcolor>00FFFFFF</textcolor><focusedcolor>00FFFFFF</focusedcolor>'
                   '<texturefocus border="15" colordiffuse="CB1Focus">abyss/corner.png</texturefocus>'
                   '<texturenofocus/><font>abyss23</font>')
        if radio:
            content += "<radiowidth>1</radiowidth><radioheight>1</radioheight>"
            for status in ("on", "off"):
                for focus in ("focus", "nofocus"):
                    content += f"<textureradio{status}{focus}/>"
        body += control("radiobutton" if radio else "button", 120, y, 740, height, content, cid)
    for i in range(1, 6):
        page = step(i)
        if i < 5:
            y = (368, 275, 321, 309)[i-1]
            page += title(text((0, 45, 48, 52)[i-1]), 120, y, 748)
            page += copy(text((43, 46, 49, 53)[i-1]), 120, y+100, 728, 118)
        if i == 1:
            page += entry(1401, "Keyboard", 44, 595)
        elif i == 2:
            page += networks() + footer_hint(text(47))
        elif i == 3:
            page += entry(1401, "Monitor", 50, 548) + entry(1402, "Clock3", 51, 642)
        elif i == 4:
            page += group(entry(1407, "Folder", "Samba", 528, 54), "String.IsEqual(Window.Property(samba),1)")
            page += entry(1406, "Lock", "SSH", 638, 55) + footer_hint(text(56))
        else:
            page += tools()
        body += group(page, f"String.IsEqual(Window.Property(page),{i})")
    body += button(1501, "", 1322, 938, 254, nav(0, 1500, 0, 0), surface=False)
    body += button(1500, "", 1596, 938, 204, nav(1501, 0, 0, 0), size=24,
                   align="left", extra=tag("textoffsetx", 30))
    body += img("ChevronRight", 1753, 963, 24, 25, MUTED)
    return window(1401, body)


def languages():
    body = img(BLANK, 0, 0, 1920, 1080, "C0000309")
    body += img("corner", 564, 184, 792, 712, "FF0B1831", border=24)
    body += label("[B]" + prop("title") + "[/B]", 615, 201, 680, 98, 34, WHITE)
    items = nav(6, 6, 6, 6) + "<scrolltime>145</scrolltime>"
    for kind in ("itemlayout", "focusedlayout"):
        line = img("corner", 0, 0, 710, 80, "CB1Focus", border=15) if kind == "focusedlayout" else ""
        line += label("$INFO[ListItem.Label]", 23, 0, 630, 80, 26, WHITE)
        line += img("Check", 658, 26, 28, 28, MUTED, "String.IsEqual(ListItem.Property(current),1)")
        line += divider(20, 79, 670)
        items += f'<{kind} height="80" width="710">{line}</{kind}>'
    # Languages.onInit focuses the list once populated. Empty lists cannot take focus.
    return window(0, body + control("list", 605, 300, 710, 560, items, 6))


def motion(effect, start, end, delay, duration=7200, *, center="", loop=False, reduced=True):
    # All parts of one sample share a clock. Pulse restores the initial
    # order before repeating. The remote focus never enters this group.
    pivot = f' center="{center}"' if center else ""
    repeat = "loop" if loop else "pulse"
    condition = "!Skin.HasSetting(Abyss.Reduce)"
    if loop:
        # The dialog supplies its summary on init. Start at the first frame
        # even when Kodi is still within its first animation period.
        condition += " + !String.IsEmpty(Window.Property(summary))"
    animation = (f'<animation type="Conditional" condition="{condition}" {repeat}="true">'
                 f'<effect type="{effect}" start="{start}" end="{end}"{pivot} delay="{delay}" time="560" '
                 'tween="cubic" easing="inout"/>'
                 f'<effect type="slide" start="0,0" end="0,0" time="{duration}"/></animation>')
    if reduced:
        animation += (f'<animation effect="{effect}" condition="Skin.HasSetting(Abyss.Reduce)" '
                      f'start="{end}" end="{end}"{pivot} time="1">Conditional</animation>')
    return animation


# Keep the preview in the same proportions as Ink, including the settings
# thumbnail. These are illustrated examples, never focusable Kodi controls.
TILES = (
    ("summit", "racing", "orbit", "detective", "sail"),
    ("balloon", "city", "flight", "lighthouse", "stage"),
    ("trees", "moon", "waves", "valley", "arch"),
    ("lighthouse", "sail", "racing", "orbit", "city"),
    ("flight", "stage", "trees", "city", "arch"),
)


def home_art(rows, width, editing=False, animated=False):
    h = width * 9 // 16
    compact = width < 800
    def scale(v):
        return round(v * width / 816)

    art = "preview-rows.png" if rows else "preview-tabs.png"
    screen = img(MEDIA + art, 0, 0, width, h, mask="ink-preview-mask")
    bar, active, clock, font = {
        562: (32, 26, 24, 15),
        816: (48, 40, 32, 18),
        1152: (64, 56, 40, 24),
    }[width]
    mid = scale(41)
    clock_x = width - scale(96)
    screen += capsule(clock_x, mid-clock//2, scale(75), clock, "B0122540")
    screen += label("16:34", clock_x, mid-clock//2, scale(75), clock,
                    15 if compact else font-2, WHITE, "center")
    slots = [scale(n) for n in (92, 96, 114, 62, 90)]
    left = (width-sum(slots))//2
    pad = (bar-active)//2
    top = mid-bar//2
    # Move the end caps with the tabs as TV disappears. The two opaque
    # halves overlap in the centre and never scale during the transition.
    if animated:
        half = slots[3]//2
        span = width//2 - left + pad + bar
        for sign in (1, -1):
            x = left-pad if sign == 1 else width//2-bar
            screen += capsule(x, top, span, bar, "FF102036",
                              motion("slide", "0,0", f"{sign*half},0", 1350))
    else:
        screen += capsule(left-pad, top, sum(slots)+2*pad, bar, "EB0D1D33")
    x = left
    for i, caption in enumerate(("Home", "Movies", "TV shows", "TV", "Music")):
        slot = slots[i]
        if editing and not rows:
            caption = prop("preview" + str(i))
        layer = capsule(0, 0, slot, active, "FFF4F6FB") if i == 0 else ""
        name = label(caption, 0, 0, slot, active, font, "FF142031" if i == 0 else WHITE, "center")
        if not (editing and not rows) and width == 816:
            name = name.replace("abyss18", "abyssTab")
        layer += name
        if animated and i in (1, 2):
            # Leave both labels visible as they trade places inside the bar.
            travel = slots[2] if i == 1 else -slots[1]
            lift = 11 if i == 1 else -11
            layer += motion("slide", "0,0", f"0,{lift}", 4590)
            layer += motion("slide", "0,0", f"{travel},0", 4880)
            layer += motion("slide", "0,0", f"0,{-lift}", 5170)
        if animated:
            if i == 3:
                layer += motion("fade", 100, 0, 1160)
            else:
                layer += motion("slide", "0,0", f"{half if i < 3 else -half},0", 1350)
        screen += group(layer, x=x, y=top+pad, w=slot, h=active)
        x += slot
    return screen


def sample_bar(x, y, width, extra=""):
    # Use the same proportions as the abstract title in the Scroller sample.
    return img(BLANK, x, y, round(79*width/704), round(6*width/704), "DEFFFFFF", extra=extra)


def preview(rows, width, editing=False, *, animate=True):
    animate = animate and not editing
    screen = home_art(rows, width, editing, animate and not rows)
    compact = width < 800

    def scale(v):
        return round(v * width / 816)

    gap = scale(9)
    # Fit all five complete covers between the two equal margins.
    tile = (width-2*scale(37)-4*gap)//5
    lines = 1 if not rows else (3 if animate else 2)
    for k in range(lines):
        dynamic = editing and rows
        if k == 0 and not dynamic:
            strip = sample_bar(0, scale(12), width)
        else:
            name = prop(f"preview{k}") if dynamic else 31700 + k
            strip = label(name, 0, 0, width-scale(74), scale(31), 15 if compact else 19, WHITE)
        for index in (range(len(TILES)) if dynamic else (k,)):
            show = f"String.IsEqual(Window.Property(art{k}),{index})" if dynamic else ""
            for j, scene in enumerate(TILES[index]):
                strip += img(f"abyss/films/{scene}.png", j*(tile+gap), scale(35), tile, round(tile*9/16),
                             test=show, mask="ink-tile-mask")
        y = scale((148, 297, 297)[k] if rows else 285)
        if animate:
            if k == 1:
                strip += motion("fade", 100, 0, 3260)
            elif k == 2:
                strip += motion("slide", f"0,{scale(54)}", "0,0", 3550)
                strip += motion("fade", 0, 100, 3550)
        visible = f"!String.IsEmpty(Window.Property(preview{k}))" if dynamic else ""
        screen += group(strip, visible, scale(37), y, width-scale(37), scale(140))
    return screen + preview_edge(0, 0, width, width*9//16)


def card(i, width=816):
    h = width * 9 // 16
    demo = preview(i, width)
    demo += img("corner", 0, h+19, width, 70, "CB1Active", border=13)
    demo += label(f"[B]$LOCALIZE[{31714+i}][/B]", 22, h+19, width//2+6, 70, 24)
    demo += label(31701 if i else "TV", width//2+35, h+19, width//2-56, 70, 20, MUTED, "right")
    for glyph, start, end in (("CircleCheck", 100, 0), ("Circle", 0, 100)):
        demo += img(glyph, width-(246 if i else 79), h+42, 24, 24, MUTED,
                    extra=motion("fade", start, end, 3260 if i else 1150))
    demo += label(local(30+i), 0, h+95, width, 48, 21, MUTED, "center")
    return demo


def tip():
    body = base()
    body += label(prop("summary"), 840, 41, 960, 72, 24, WHITE, "right")
    body += title("$LOCALIZE[31707]", 120, 166, 1070, 46)
    body += label(local(39), 1170, 171, 630, 67, 21, MUTED, "right")
    for i in range(2):
        body += group(card(i), x=120+864*i, y=273, w=816, h=604)
    body += label(local(60) + "   [B]" + local(40) + "  ›  $LOCALIZE[31705][/B]", 120, 933, 984, 86, 21, MUTED)
    body += button(80, local(32), 1110, 938, 415, nav(81, 81, 0, 0))
    body += button(81, local(19), 1547, 938, 253, nav(80, 80, 0, 0))
    return window(81, body)


def guide_menu():
    # Mirror the real path without instantiating any of the menu's actions.
    body = img("corner", 0, 0, 452, 487, "FF101F34", border=17)
    body += img("kodi-white", 26, 22, 111, 32, aspect="keep")
    body += img("X", 402, 25, 22, 22, MUTED)
    for i, (icon, caption) in enumerate((("Power", 31725), ("Settings", 5))):
        x = 20 + i*210
        body += img("corner", x, 74, 202, 56, "FF1B334D", border=12)
        body += img(icon, x+12, 91, 22, 22)
        body += label(caption, x+44, 74, 151, 56, 19)
    for y in (146, 335):
        body += img(BLANK, 20, y, 412, 1, "24C0DBFF")
    for y, icon, caption in ((157, "Heart", 10134), (215, "ListVideo", 31726),
                             (273, "Grid3X3", 31706), (349, "Palette", 31705), (408, "Info", 31727)):
        if caption == 31705:
            body += img("corner", 20, y, 412, 56, "FF285179", border=12)
        body += img(icon, 34, y+16, 24, 24)
        body += label(caption, 72, y, 318, 56, 21)
        body += img("ChevronRight", 396, y+20, 16, 16, MUTED)
    return body


def guide_appearance():
    body = img(BLANK, 0, 0, 1152, 648, "FF050E1D", mask="ink-preview-mask")
    body += img("sheet-wash", 0, 0, 440, 648, "FF162C45", mask="ink-left-mask")
    body += img("ArrowLeft", 26, 42, 24, 24)
    body += label("[B]$LOCALIZE[31705][/B]", 62, 18, 365, 72, 24)
    for y in (100, 550):
        body += img(BLANK, 24, y, 392, 1, "30C0DBFF")
    for y, icon, caption in ((121, "Palette", 31751), (184, "Rows3", 31752),
                             (247, "Grid3X3", 31707), (310, "AudioWaveform", 34120),
                             (561, "RotateCcw", 31711)):
        if caption == 31707:
            body += img("corner", 22, y, 396, 62, "FF285179", border=12)
        body += img(icon, 34, y+20, 22, 22)
        if caption == 34120:
            body += label(caption, 68, y, 345, 62, 17)
        else:
            body += label(caption, 68, y, 312, 62, 19)
            body += img("ChevronRight", 386, y+23, 16, 16, MUTED)
    for i in range(2):
        x = 462+i*342
        sample = preview(i, 562, animate=False)
        sample += f'<animation effect="zoom" start="58" end="58" center="{x},195" time="1">WindowOpen</animation>'
        body += group(sample, x=x, y=195, w=562, h=316)
        body += label(31714+i, x, 388, 326, 50, 19, WHITE, "center")
    return body


def cue(effect, start, end, delay, *, center="", reduced=True):
    return motion(effect, start, end, delay, 14400, center=center, loop=True, reduced=reduced)


def guide_path():
    def during(start, end):
        return cue("fade", 0, 100, start) + cue("fade", 100, 0, end)

    body = img(BLANK, 0, 0, 1152, 648, "90000713", mask="ink-preview-mask",
               extra=during(5560, 9050))
    button = capsule(0, 0, 56, 56, WHITE) + img("Menu", 14, 14, 28, 28, "FF12263E")
    body += group(button + during(5560, 9040), x=31, y=29, w=56, h=56)
    menu = guide_menu() + during(6720, 9070) + cue("slide", "-22,0", "0,0", 6720)
    body += group(menu, x=30, y=99, w=452, h=508)
    body += group(guide_appearance() + during(9050, 13100), w=1152, h=648)
    return group(body, "!Skin.HasSetting(Abyss.Reduce)", w=1152, h=648)


def artwork_demo():
    # Keep the landscape tiles on the same baseline as the sixth one arrives.
    # Crop the posters separately so that the artwork never gets stretched.
    screen = home_art(False, 1152)
    tiles = ""
    for i, scene in enumerate(TILES[0]):
        tiles += img(f"abyss/films/{scene}.png", 57+i*210, 479, 198, 111, mask="ink-tile-mask")
    landscape = group(tiles + cue("zoom", 100, 83, 1500, center="57,590"), w=1152, h=648)
    enter = cue("slide", "45,0", "0,0", 1590) + cue("fade", 0, 100, 1590)
    landscape += img(MEDIA + "guide-city.png", 931, 498, 164, 92, mask="ink-tile-mask", extra=enter)
    landscape += sample_bar(57, 444, 1152, extra=cue("slide", "0,0", "0,19", 1500))
    landscape += cue("fade", 100, 0, 3900) + cue("slide", "0,0", "0,24", 3900)
    screen += group(landscape, w=1152, h=648)
    posters = sample_bar(57, 366, 1152, extra=cue("fade", 0, 100, 3910))
    for i, scene in enumerate((*TILES[0], "city", "lighthouse")):
        delay = 4010 + 55*i
        appear = cue("slide", "0,38", "0,0", delay) + cue("fade", 0, 100, delay)
        path = (f"abyss/films/{scene}.png" if i < 5 else MEDIA + f"guide-{scene}.png")
        posters += img(path, 57+150*i, 398, 138, 207, mask="ink-poster-mask", aspect="scale",
                       extra=appear).replace('align="left"', 'align="center"')
    reset = cue("fade", 100, 0, 11000, reduced=False)
    screen += group(posters + reset, w=1152, h=648)
    # Reset under the opaque drawer so the next cycle starts without a jump.
    first = tiles + sample_bar(57, 444, 1152)
    screen += group(first + cue("fade", 0, 100, 11000), "!Skin.HasSetting(Abyss.Reduce)",
                    w=1152, h=648)
    return screen + guide_path() + preview_edge(0, 0, 1152, 648)


def advanced():
    body = base()
    body += label(prop("summary"), 840, 41, 960, 72, 24, WHITE, "right")
    body += group(artwork_demo(), x=648, y=201, w=1152, h=648)
    body += title(local(69), 120, 283, 510, 39)
    body += copy(local(70), 120, 385, 472, 132, 26)
    for i, icon in enumerate(("wide", "tall")):
        y = 536 + i*90
        body += img(f"ink-{icon}", 120, y+17, 54, 30, "FF98B5D2")
        body += label(local(71+i), 196, y, 428, 64, 25, WHITE)
    body += footer_hint(local(73) + "   [B]" + local(40) + "  ›  $LOCALIZE[31705][/B]")
    body += button(83, local(33), 1547, 938, 253, "")
    return window(83, body)


def guide_strings(dest):
    # Classic supplies the original English and French labels, plus some
    # row translations. Only fill missing IDs in the native skin.
    from generate import STRINGS
    labels = json.loads(Path(__file__).with_name("guide-language.json").read_text(encoding="utf-8"))
    for variant in ("es_ar", "es_mx"):
        labels[variant] = labels["es_es"]
    for locale, entries in labels.items():
        path = dest / "language" / ("resource.language." + locale) / "strings.po"
        if not path.is_file():
            continue
        content = path.read_text(encoding="utf-8")
        with path.open("a", encoding="utf-8") as file:
            for number, translation in entries.items():
                context = f'msgctxt "#{number}"'
                if context not in content:
                    original = STRINGS[int(number) - 31700][0]
                    file.write(f'\n{context}\nmsgid {json.dumps(original, ensure_ascii=False)}\n'
                               f'msgstr {json.dumps(translation, ensure_ascii=False)}\n')


def install(dest):
    from generate import write
    guide_strings(dest)
    folder = dest / "resources/skins/Default/1080i"
    editor(folder, write)
    home = ET.parse(dest / "xml/Home.xml")
    home.getroot().find("controls").append(ET.fromstring(
        group(backdrop(), "String.IsEqual(Window(Home).Property(CB1.FirstRun),1)")))
    home.write(dest / "xml/Home.xml", encoding="utf-8", xml_declaration=True)
    script = dest / "sections.py"
    source = script.read_text()
    hook = 'dialog = Sections("AbyssSections.xml"'
    if source.count(hook) != 1:
        raise ValueError("Missing sections editor")
    script.write_text(source.replace(hook, hook.replace("Sections(", "PreviewSections(")))
    # The first-run language changes before Kodi installs a language pack.
    # Bind only these two windows to the bundled Unicode font.
    fonts = ET.parse(dest / "xml/Font.xml")
    sizes = set()
    for name, body in (("InkSetup", setup()), ("InkLanguages", languages())):
        for node in ET.fromstring(body).iter("font"):
            if node.text and node.text.startswith("abyss"):
                sizes.add(int(node.text[5:]))
        xml = ET.fromstring(body.replace("<font>abyss", "<font>inkGuide"))
        if name == "InkSetup":
            for parent in list(xml.iter()):
                for el in parent.findall("control"):
                    if el.get("id") or el.get("type") not in ("label", "textbox"):
                        continue
                    face = el.find("font")
                    if face is None or face.text == "inkGuide45":
                        continue
                    # Keep multilingual names and dynamic network labels readable.
                    if "s320" not in el.findtext("label", ""):
                        continue
                    latin = ET.fromstring(ET.tostring(el))
                    latin.find("font").text = face.text.replace("inkGuide", "inkText")
                    wide = "String.IsEqual(Window.Property(wideScript),1)"
                    ET.SubElement(latin, "visible").text = "!" + wide
                    ET.SubElement(el, "visible").text = wide
                    parent.append(latin)
        write(folder, name, ET.tostring(xml, encoding="unicode"))
    for fontset in fonts.getroot().findall("fontset"):
        for size in sorted(sizes):
            node = ET.SubElement(fontset, "font")
            ET.SubElement(node, "name").text = "inkGuide" + str(size)
            # Only the fixed product names can use the skin font before
            # Kodi finishes installing the requested language pack.
            ET.SubElement(node, "filename").text = "NotoSans-Regular.ttf" if size == 45 else "arial.ttf"
            ET.SubElement(node, "size").text = str(size)
            if size in (26, 27):
                ET.SubElement(node, "linespacing").text = "1.16"
                ET.SubElement(node, "aspect").text = "0.96"
            if size != 45:
                latin = ET.SubElement(fontset, "font")
                ET.SubElement(latin, "name").text = "inkText" + str(size)
                ET.SubElement(latin, "filename").text = "NotoSans-Regular.ttf"
                ET.SubElement(latin, "size").text = str(60 if size == 55 else size)
                if size in (26, 27):
                    ET.SubElement(latin, "linespacing").text = "1.12"
    fonts.write(dest / "xml/Font.xml", encoding="utf-8", xml_declaration=True)
    write(folder, "InkTools", update_tools())
    write(folder, "InkTip", tip())
    write(folder, "InkAdvanced", advanced())
    # The layout chooser is reused in Settings and on first run.
    sample = ET.parse(dest / "xml/Custom_1127_HomeRows.xml").getroot()
    for texture in sample.findall(".//texture[.='abyss/pill.png']"):
        texture.text = "abyss/ink-cap-22.png"
        texture.set("border", "11,0,11,0")
    write(dest / "xml", "Custom_1127_HomeRows", ET.tostring(sample, encoding="unicode"))
    chooser = sample
    chooser.attrib.clear()
    # Reflect the temporary choice when the user backs out of the palette.
    for node in chooser.iter("visible"):
        if node.text in (preferences.SCROLL_SETTING, "!" + preferences.SCROLL_SETTING):
            node.text = "Control.HasFocus(70)" if node.text.startswith("!") else "Control.HasFocus(71)"
    for hook in list(chooser.findall("onload")):
        chooser.remove(hook)
    for node in chooser.iter("control"):
        for click in node.findall("onclick"):
            node.remove(click)
    chooser.find("controls").insert(0, ET.fromstring(img("abyss/lueur-Ink.jpg", 0, 0, 1920, 1080)))
    write(folder, "InkRows", ET.tostring(chooser, encoding="unicode"))

    for name in ("Custom_1125_Appearance", "SkinSettings"):
        root = ET.parse(dest / "xml" / (name + ".xml")).getroot()
        for i in range(2):
            demo = group(card(i, 562), "Control.HasFocus(24)", 710+598*i, 294, 562, 500)
            root.find("controls").append(ET.fromstring(demo))
        write(dest / "xml", name, ET.tostring(root, encoding="unicode"))


def editor(folder, write):
    doc = ET.parse(folder / "AbyssSections.xml").getroot()
    controls = doc.find("controls")
    # Keep the original tabs, button IDs, keyboard/remote navigation and save logic.
    for node in controls.findall("control"):
        x = int(node.findtext("left"))
        if x == 0:
            node.find("texture").text = "$INFO[System.CB1Palette,abyss/lueur-,.jpg]"
            node.find("texture").set("colordiffuse", "FFFFFFFF")
            continue
        node.find("left").text = str(x + 230 if x > 1100 else x - 235)
        if node.findtext("top") in ("158", "205", "206", "225"):
            node.find("top").text = str(int(node.findtext("top"))+52)
        if node.findtext("width") == "1210":
            node.find("width").text = "790" if node.get("id") == "90" else "1680"
    listing = controls.find("control[@id='90']")
    listing.find("height").text = "630"
    for layout in ("itemlayout", "focusedlayout"):
        row = listing.find(layout)
        row.set("height", "70")
        row.set("width", "790")
        for field in row.findall("control"):
            x, width = field.find("left"), field.find("width")
            if field.findtext("top") == "62":
                field.find("top").text = "69"
            elif field.findtext("top") is not None:
                field.find("top").text = str(int(field.findtext("top")) + 3)
            if int(x.text) > 900:
                x.text = str(int(x.text)-420)
            elif int(width.text) > 900:
                width.text = str(int(width.text)-420)
    tab = "String.IsEqual(Window.Property(zone),Tab)"
    for i in range(2):
        visuals = preview(i, 816, editing=True)
        for mark, key in (("CircleCheck", 62), ("Circle", 63)):
            status = f"String.IsEqual(Container(90).ListItem.Property(mark),{mark})"
            caption = "[B]$INFO[Container(90).ListItem.Label] · " + local(key) + "[/B]"
            visuals += label(caption, 0, 483, 816, 72, 29, test=status)
        visuals += copy(local(64+i), 0, 560, 800, 115, 24)
        controls.append(ET.fromstring(group(visuals, "!"*i + tab, 984, 234, 816, 683)))
    write(folder, "AbyssSections", ET.tostring(doc, encoding="unicode"))
