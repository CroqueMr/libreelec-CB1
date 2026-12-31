# SPDX-License-Identifier: GPL-2.0-only
"""Hardware at a glance and Kodi's full diagnostics with the same navigation."""
import os
from pathlib import Path
import re

from layout import back_button, tab_type, btn, control, divider, group, glass, img, label, nav, tag, visible, window
from preferences import rail

LOAD = "<onload>RunScript(skin.abyss,system)</onload>"


def engine_version():
    # The binary has the linked engine, even on external-source builds.
    path = os.getenv("CB1_SKIN_KODI")
    if not path:
        return "CB1"
    versions = set(re.findall(rb"\x00(CB1 [0-9]+\.[0-9]+)\x00", Path(path).read_bytes()))
    if len(versions) != 1:
        raise ValueError("Missing or ambiguous CB1 version in kodi.bin")
    return versions.pop().decode("ascii")


def val(key):
    return "$INFO[Window(Home).Property(Abyss.Info." + key + ")]"


def pair(x, y, w, name, value):
    size = 20 if w < 520 else 21
    key = 134 if w < 520 else 170
    return (label(name, x, y, key, 53, size, "CB1Muted")
            + label(value, x+key, y, w-key, 53, size, "CB1Text", "right", extra="<scroll>true</scroll>")
            + divider(x, y+52, w))


def compact():
    x, y = 684, 246
    body = glass(x, y, 552, 588)
    body += btn(21, "", x+484, y+19, 47, 47, "Back", nav(22, 22, 22, 22), icon="X", color="CB1Muted")
    body += img("libreelec-cb1-white", x+106, y+43, 340, 50, aspect="keep")
    body += label("[B]" + val("Build") + "[/B]", x+17, y+111, 518, 47, 23, "CB1Text", "center")
    body += label(engine_version() + "  ·  Kodi $INFO[System.BuildVersionShort]", x+17, y+154, 518, 37,
                  19, "CB1Muted", "center")
    for i, (name, key) in enumerate((("CPU", "CPU"), ("GPU", "GPU"), (41680, "Memory"), (154, "Storage"))):
        body += pair(x+35, y+216+57*i, 482, name, val(key))
    body += label("Linux " + val("Kernel"), x+36, y+485, 288, 56, 18, "CB1Muted")
    active = "Control.HasFocus(22)"
    body += img("corner", x+354, y+483, 161, 58, "CB1Focus", active, border=12)
    body += btn(22, 31760, x+354, y+483, 161, 58,
                ["SetProperty(Abyss.ReturnSettings,true,home)", "Dialog.Close(1128,true)", "Dialog.Close(1120,true)", "ActivateWindow(SystemInfo)"],
                nav(21, 21, 21, 21), color="CB1Text", focus="CB1FocusText", align="center", surface="CB1Active")
    return window(22, body, 1128, LOAD + '<animation effect="fade" time="115">WindowOpen</animation>')


def sources(y):
    return (pair(553, y, 587, "LibreELEC", "github.com/CroqueMr/libreelec-CB1")
            + pair(1208, y, 587, "CB1", "github.com/CroqueMr/CB1")
            + label("Charles de Bourqueney (CroqueMr)", 553, y+64, 1242, 45, 21, "CB1Muted"))


def details():
    # Kodi dispatches diagnostics on focus of ids 94..101, populating labels
    # 2..13 and the privacy textbox. Keep this logic in the original window.
    body = rail(False, system_info=True)
    body += label(130, 513, 30, 1060, 60, 21, "CB1Muted")
    body += back_button(300)
    body += img("colors/white.png", 548, 203, 1257, 1, "CB1Rule")
    titles = [(95, 20037), (94, 13277), (96, 13279), (97, 13280), (98, 13281),
              (99, 19191), (100, 12389), (101, 31761)]
    tabs = ""
    for ident, title in titles:
        st = btn(ident, title, 0, 0, "auto", 48, "", nav(0, 0, 8320, 8309) + tag("onback", 8309),
                 size=21, color="CB1Muted", focus="CB1Accent", align="center")
        tabs += tab_type(st).replace("<width>auto</width>", '<width min="74" max="350">auto</width><textoffsetx>16</textoffsetx>').replace(
            "<texturefocus/>", '<texturefocus border="12,0,12,5" colordiffuse="CB1Accent">abyss/category-line.png</texturefocus>')
    body += control("grouplist", 548, 156, 1257, 48, nav(8309, 8320, 8320, 8309) +
                    "<orientation>horizontal</orientation><itemgap>8</itemgap>" + tabs, 300)
    # Retain Kodi's secondary labels for the native network, hardware and disk pages.
    for ident in (40, 52, 53):
        body += control("label", 0, 0, 1, 1, visible("false"), ident)
    # Kodi keeps m_section when the focus moves to the rail or Back.
    # Ask the group which tab it remembers instead of hiding the entire page.
    for i in range(12):
        data = label("", 555, 240+i*56, 1230, 52, 21, "CB1Text",
                     extra="<scroll>true</scroll>").replace('type="label"', f'type="label" id="{2+i}"')
        body += group(data + divider(555, 293+i*56, 1230, 1),
                      f"!ControlGroup(300).HasFocus(95) + !String.IsEmpty(Control.GetLabel({2+i}))")
    body += control("textbox", 555, 243, 1233, 651, visible("ControlGroup(300).HasFocus(100)") +
                    "<font>abyss21</font><textcolor>CB1Text</textcolor><autoscroll delay=\"1700\" time=\"1600\"/>", 30)
    summary = ""
    values = ((19114, val("Build")), (130, val("System")), ("CB1", engine_version()),
              ("Kodi", "$INFO[System.BuildVersionShort]"), ("CPU", val("CPU")), ("GPU", val("GPU")),
              ("Linux", val("Kernel")), (169, "$INFO[System.ScreenResolution]"))
    for i, (name, value) in enumerate(values):
        summary += pair(553+655*(i%2), 244+(i//2)*63, 587, name, value)
    for i, (name, key) in enumerate(((41680, "Memory"), (154, "Storage"))):
        x = 553+655*i
        summary += pair(x, 563, 587, name, val(key))
        # Resolve the current snapshot in the skin. Numeric Kodi progress
        # controls cannot read string window properties or /storage usage.
        summary += img("colors/white.png", x, 615, 587, 6, "CB1Rule")
        percent = f"Window(Home).Property(Abyss.Info.{key}Percent)"
        for value in range(1, 101):
            summary += img("colors/white.png", x, 615, round(587*value/100), 6,
                           "CB1Track", f"String.IsEqual({percent},{value})")
    body += group(summary + sources(741), "ControlGroup(300).HasFocus(95)", cid=104)
    body += group(img("libreelec-cb1-white", 553, 297, 340, 50, aspect="keep") + sources(423)
                  + label("Kodi  ·  kodi.tv", 553, 548, 1150, 54, 22, "CB1Muted"),
                  "ControlGroup(300).HasFocus(101)", cid=102)
    return window(95, body, extra=LOAD)
