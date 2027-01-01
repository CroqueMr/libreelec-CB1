# SPDX-License-Identifier: GPL-2.0-or-later
"""Use the CB1 palette only when Kodi loads LibreELEC settings under skin.abyss."""
import sys
from pathlib import Path
from xml.etree import ElementTree as ET


def set_fields(node, **fields):
    for name, value in fields.items():
        field = node.find(name)
        if field is None:
            field = ET.SubElement(node, name)
        field.text = str(value)


def item(parent, kind, x, y, w, h, **fields):
    node = ET.SubElement(parent, "control", type=kind)
    set_fields(node, left=x, top=y, width=w, height=h, **fields)
    return node


def art(parent, name, x, y, w, h, color, condition=None):
    texture = f"abyss/{name}.png" if name else "colors/white.png"
    node = item(parent, "image", x, y, w, h, texture=texture)
    node.find("texture").set("colordiffuse", color)
    if condition:
        set_fields(node, visible=condition)
    return node


def text(parent, title, x, y, w, size=21, color="CB1Muted", align="left"):
    item(parent, "label", x, y, w, 60, font=f"abyss{size}", label=title,
         align=align, aligny="center", textcolor=color)


def sidebar(menu):
    # Use the module properties set by oeWindows, never the translated display name.
    icons = {"system": "Cog", "updates": "HardDriveDownload", "services": "SlidersHorizontal",
             "bluetooth": "AudioWaveform", "about": "Info"}
    set_fields(menu, left=116, top=148, width=370, height=660, onup=8320, ondown=1000)
    menu.find("onleft").set("condition", "Control.IsVisible(1500)")
    ET.SubElement(menu, "onleft", condition="!Control.IsVisible(1500)").text = "8320"
    for cid in (1100, 1200, 1300):
        ET.SubElement(menu, "onright", condition=f"Control.IsVisible({cid})").text = str(cid)
    for row in menu.findall("itemlayout") + menu.findall("focusedlayout"):
        row.set("height", "76")
        row.set("width", "353")
        image = row.find("control[@type='image']")
        if row.tag == "itemlayout":
            row.remove(image)
        else:
            set_fields(image, left=0, top=1, width=353, height=72)
            set_fields(image, visible="Control.HasFocus(1000)")
            active = art(row, "corner", 0, 1, 353, 72, "CB1Active", "!Control.HasFocus(1000)")
            active.find("texture").set("border", "15")
            row.remove(active)
            row.insert(0, active)
        set_fields(row.find("control[@type='label']"), left=55, top=0, width=285, height=74,
                   font="abyss21", textcolor="CB1Text" if row.tag == "itemlayout" else "CB1FocusText")
        for module, icon in icons.items():
            art(row, icon, 16, 25, 24, 24, "CB1Muted", f"String.IsEqual(ListItem.Property(modul),{module})")
        for loader, icon in (("menu_loader", "Network"), ("menu_connections", "Monitor")):
            art(row, icon, 16, 25, 24, 24, "CB1Muted", "String.IsEqual(ListItem.Property(modul),connman)"
                f" + String.IsEqual(ListItem.Property(menuLoader),{loader})")


def settings_rows(settings):
    # The add-on still supplies the items, visibility, editors, switches and actions.
    for row in settings.findall("itemlayout") + settings.findall("focusedlayout"):
        focused = row.tag == "focusedlayout"
        for action in row.findall("control[@type='group']"):
            if action.find("control[texture='do.png']") is not None:
                row.remove(action)
        for image in row.findall(".//control[@type='image']"):
            texture = image.find("texture")
            if texture.text == "separator.png":
                texture.text = "abyss/sheet-line.png"
            elif texture.text in ("radio-button-on.png", "radio-button-off.png"):
                on = texture.text == "radio-button-on.png"
                texture.text = "abyss/setting-on.png" if on else "abyss/setting-off.png"
                texture.set("colordiffuse", "CB1Tool" if on else "CB1Muted")
                set_fields(image, left=1186, top=19, width=48, height=26)
        for label in row.findall(".//control[@type='label']"):
            value = label.findtext("align") == "right"
            heading = label.findtext("font") == "font24_title"
            ink = "CB1Muted" if value else "CB1Text"
            set_fields(label, font="abyss20" if heading else "abyss21",
                       textcolor="CB1Tool" if heading else "CB1FocusText" if focused else ink,
                       textoffsetx=0, left=824 if value else 18,
                       width=410 if value else 794, scroll="true" if focused and not heading else "false")


def indicators(controls):
    # Keep PageUp/PageDown for pointer users. The arrows only appear when
    # there is another page in that direction.
    for arrow in controls.findall("control[@type='button']"):
        if arrow.get("id") == "1999":
            # Move the existing mouse target onto the labelled Back action.
            set_fields(arrow, left=116, top=1000, width=353, height=56,
                       texturefocus="abyss/corner.png", texturenofocus="")
            arrow.find("texturefocus").attrib = {"border": "12", "colordiffuse": "30FFFFFF"}
            continue
        if arrow.get("id") not in ("1090", "1091", "1092", "1093"):
            continue
        up = "HasPrevious" in arrow.findtext("visible")
        for animation in arrow.findall("animation"):
            arrow.remove(animation)
        set_fields(arrow, left=1165, top=121 if up else 927, width=23, height=23)
        for key, role in (("texturefocus", "CB1Tool"), ("texturenofocus", "CB1Muted")):
            texture = arrow.find(key)
            texture.text = "abyss/ChevronUp.png" if up else "abyss/ChevronDown.png"
            texture.attrib = {"colordiffuse": role}


def progress_bar(control):
    for tag, color in (("texturebg", "CB1Rule"), ("midtexture", "CB1Tool")):
        set_fields(control, **{tag: "colors/white.png"})
        control.find(tag).attrib = {"colordiffuse": color}
    set_fields(control, lefttexture="", righttexture="", overlaytexture="", height=6)


def settings_window(window):
    """Match the Kodi settings rail. Preserve native list IDs and page controls."""
    # Kodi asks for focus before WindowXMLDialog.onInit populates list 1000.
    # Start on a real control. The add-on focuses the menu once it has rows.
    set_fields(window, defaultcontrol=8320)
    controls = window.find("controls")
    background, shell = controls.findall("control[@type='group']")[:2]
    base = background.find("control")
    set_fields(base, left=0, top=0, width=1920, height=1080)
    base.find("texture").set("colordiffuse", "CB1Bottom")
    art(background, "sheet-wash", 0, 0, 1920, 1080, "CB1Top")
    set_fields(shell, left=0)
    for decoration in shell.findall("control[@type='image']"):
        shell.remove(decoration)
    art(shell, "kodi-white", 116, 43, 117, 34, "CB1Text")
    art(shell, "ChevronRight", 258, 51, 18, 18, "CB1Muted")
    text(shell, "$LOCALIZE[5] Kodi", 293, 30, 196)
    art(shell, "ChevronRight", 487, 51, 18, 18, "CB1Muted")
    text(shell, "LibreELEC", 531, 30, 500, color="CB1Text")
    for x, y, w, h in ((115, 118, 1690, 1), (498, 147, 1, 795), (115, 977, 1690, 1)):
        art(shell, None, x, y, w, h, "CB1Rule")
    text(shell, "LibreELEC", 130, 840, 338, 23, "CB1Text")
    text(shell, "$INFO[Window.Property(version)]", 130, 884, 342, 18)
    sidebar(shell.find("control[@id='1000']"))
    right = shell.find("control[@type='group']")
    set_fields(right, left=548, top=147, width=1256, height=756)
    for cid, height in ((1100, 756), (1200, 700), (1300, 700)):
        listing = right.find(f"control[@id='{cid}']")
        set_fields(listing, left=0, top=0, height=height, onleft=1000)
        if cid == 1100:
            settings_rows(listing)
    indicators(controls)
    for cid, left in ((1500, 1210), (1501, 1517)):
        set_fields(shell.find(f"control[@id='{cid}']"), left=left, top=997, width=288, height=62,
                   font="abyss21", textcolor="CB1Text", focusedcolor="CB1FocusText", aligny="center")
    back = item(shell, "button", 1580, 32, 225, 56, label="$LOCALIZE[210]", font="abyss21",
                textcolor="CB1Text", focusedcolor="CB1FocusText", align="left", aligny="center",
                textoffsetx=49, ondown=1000, onleft=1000, onright=1000)
    back.set("id", "8320")
    for mode, color in (("focus", "CB1Focus"), ("nofocus", "CB1Active")):
        ET.SubElement(back, "texture" + mode, border="12", colordiffuse=color).text = "abyss/corner.png"
    art(shell, "ArrowLeft", 1593, 47, 26, 26, "CB1Text")
    art(shell, "Info", 545, 1016, 24, 24, "CB1Muted", "!String.IsEmpty(Window.Property(InfoText))")
    help_text = shell.find("control[@id='1400']")
    # Connection editors may supply two additional footer buttons.
    short = ET.SubElement(shell, "control", type="textbox")
    for box, width, test in ((help_text, 1223, "!Control.IsVisible(1500) + !Control.IsVisible(1501)"),
                             (short, 590, "Control.IsVisible(1500) | Control.IsVisible(1501)")):
        set_fields(box, left=582, top=991, width=width, height=74, font="abyss19", aligny="center",
                   textcolor="CB1Muted", shadowcolor="00000000", visible=test, label=help_text.findtext("label"))
        ET.SubElement(box, "autoscroll", time="1400", delay="2200", repeat="3200").text = "true"


def back_to_sidebar(source):
    # WindowXML dispatches the same Back action to Python even if an XML
    # onback has already run. Handle it once, before the add-on closes.
    if not source.exists():
        return
    code = source.read_text(encoding="utf-8")
    anchor = "            if actionId in oe.CANCEL:\n                self.visible = False"
    override = """            if (actionId in (1, 9, 10, 92) and focusId in (self.guiList, self.guiNetList, self.guiBtList)
                    and not self.isChild and xbmc.getSkinDir() == 'skin.abyss'):
                self.setFocusId(self.guiMenList)
                return
"""
    if override not in code:
        if code.count(anchor) != 1:
            raise ValueError("Unexpected LibreELEC settings Back handler")
        code = code.replace(anchor, override + anchor)
    # WindowXMLDialog sends button clicks to the add-on, not Kodi builtins.
    click = "    def onClick(self, controlID):\n"
    leave = """        if controlID == 8320 and xbmc.getSkinDir() == 'skin.abyss':
            self.visible = False
            self.close()
            return
"""
    if leave not in code:
        if click not in code:
            raise ValueError("Missing LibreELEC settings click handler")
        code = code.replace(click, click + leave, 1)
    source.write_text(code, encoding="utf-8")


def build_source(skins):
    # Both the fallback layout and Abyss use the add-on's About page.
    language = skins.parent / "language"
    title = "Source code for the custom LibreELEC × CB1 build"
    for locale, translation in (("en_gb", ""), ("fr_fr", "Code source de la version personnalisée LibreELEC × CB1")):
        catalog = language / f"resource.language.{locale}" / "strings.po"
        if catalog.is_file() and 'msgctxt "#611"' not in catalog.read_text(encoding="utf-8"):
            with catalog.open("a", encoding="utf-8") as file:
                file.write(f'\nmsgctxt "#611"\nmsgid "{title}"\nmsgstr "{translation}"\n')

    source = skins / "Default/1080i/service-LibreELEC-Settings-mainWindow.xml"
    doc = ET.parse(source)
    footer = doc.find(".//control[@id='1900']/control[@type='textbox'][top='670']")
    set_fields(footer, label="[B]$ADDON[service.libreelec.settings 611][/B]   ·   Charles de Bourqueney (CroqueMr)[CR]https://github.com/CroqueMr/libreelec-CB1")
    doc.write(source, encoding="utf-8", xml_declaration=True)


def first_run(lib):
    # Use the stock wizard as the fallback for other skins and recovery.
    target = lib / "oeWindows.py"
    if not target.is_file() or "class wizard(" not in target.read_text():
        return
    if "StockWizard = wizard" not in target.read_text():
        with target.open("a", encoding="utf-8") as file:
            file.write("\n\nStockWizard = wizard\nfrom ink_wizard import create as wizard\n")
    source = Path(__file__).with_name("ink_wizard.py")
    (lib / source.name).write_bytes(source.read_bytes())


def defer_release_list(module):
    """Fetch the channel list on demand, never while starting a Kodi profile."""
    if not module.is_file():
        return
    code = module.read_text()
    if "self.update_json = {}  # cb1-lazy" in code:
        return
    # The regular add-on opens tabs on focus. Skip external requests while
    # crossing the Updates row on the way to Network, Services or About.
    start = "        self.update_json = self.build_json()"
    menu = module.parent.parent / "oeWindows.py"
    click = "            strTyp = selectedItem.getProperty('typ')"
    ui = menu.read_text()
    if start not in code or ui.count(click) != 1:
        raise ValueError("Check manual channel selection in " + str(module))
    code = code.replace(start, "        self.update_json = {}  # cb1-lazy", 1)
    if "channels = updates.get_channels()" not in ui:
        ui = ui.replace(click, click + """
            if (selectedMenuItem.getProperty('modul') == 'updates'
                    and selectedItem.getProperty('action') == 'set_channel'):
                updates = oe.dictModules['updates']
                updates.update_json = updates.build_json(notify_error=True)
                channels = updates.get_channels()
                if not channels:
                    return
                updates.struct['update']['settings']['Channel']['values'] = channels
                selectedItem.setProperty('values', '|'.join(channels))""", 1)
        menu.write_text(ui)
    lookup = "        update_json = oe.load_url(url)"
    if lookup not in code:
        raise ValueError("Check LibreELEC notifications in " + str(module))
    code = code.replace(lookup, """        from cb1_catalog import query
        update_json = query(url, oe.xbmcm)""", 1)
    source = Path(__file__).with_name("cb1_catalog.py")
    (module.parent.parent / source.name).write_bytes(source.read_bytes())
    module.write_text(code)


def private_bus(module):
    """Do not leave a previous Kodi interpreter's callbacks on libdbus' shared bus."""
    if not module.is_file():
        return
    code = module.read_text()
    if "private=True" in code and "BUS.connection.close()" in code:
        return
    connect = "BUS = ravel.system_bus()"
    disconnect = "        self.loop.close()"
    if connect not in code or disconnect not in code:
        raise ValueError("Check settings D-Bus lifecycle in " + str(module))
    code = code.replace(connect, """_bus = dbussy.Connection.bus_get(dbussy.DBUS.BUS_SYSTEM, private=True)
_bus.set_exit_on_disconnect(False)
BUS = ravel.Connection(_bus, False).register_additional_standard()""", 1)
    code = code.replace(disconnect, """        BUS.connection.close()
        self.loop.close()""", 1)
    # Wake the loop as soon as the profile stops instead of waiting a whole second.
    code = code.replace("        self.is_stopped = False", "        self.done = asyncio.Event()", 1)
    code = code.replace("        while not self.is_stopped:\n            await asyncio.sleep(1)",
                        "        await self.done.wait()", 1)
    code = code.replace("        self.is_stopped = True", "        self.loop.call_soon_threadsafe(self.done.set)", 1)
    module.write_text(code)


def release_controls(service):
    if not service.is_file():
        return
    code = service.read_text()
    if "# Release native controls" in code:
        return
    stop = "        dbus_utils.LOOP_THREAD.stop()"
    if stop not in code:
        raise ValueError("Check settings monitor in " + str(service))
    code = code.replace(stop, stop + """
        # Release native controls before Kodi tears down this interpreter.
        # D-Bus listeners can retain the Python modules across finalization.
        import sys
        for name, fields in (
            ("oe", ("xbmcm", "winOeMain", "xbmcDialog", "__addon__")),
            ("oeWindows", ("xbmcDialog", "__addon__")),
            ("ui_tools", ("ADDON",)),
            ("system", ("xbmcDialog",)),
            ("services", ("xbmcDialog",)),
        ):
            module = sys.modules.get(name)
            if module is not None:
                for attr in fields:
                    if hasattr(module, attr):
                        delattr(module, attr)""", 1)
    service.write_text(code)


def install(skins):
    release_controls(skins.parent.parent / "service.py")
    private_bus(skins.parent / "lib/dbus_utils.py")
    first_run(skins.parent / "lib")
    defer_release_list(skins.parent / "lib/modules/updates.py")
    build_source(skins)
    back_to_sidebar(skins.parent / "lib/oeWindows.py")
    target = skins / "skin.abyss"
    (target / "xml").mkdir(exist_ok=True, parents=True)
    media = target / "media"
    if not media.is_symlink():
        media.symlink_to("../Default/media", target_is_directory=True)
    # The source add-on uses 1080i, while all resolutions of Abyss use xml.
    for source in (skins / "Default/1080i").glob("*.xml"):
        doc = ET.parse(source)
        for node in doc.iter():
            if node.text == "bg.jpg":
                node.text = "colors/white.png"
                node.set("colordiffuse", "CB1Base")
            elif node.text in ("dialog-bg.png", "dialog-bg-solid.png"):
                node.text = "abyss/corner.png"
                node.set("colordiffuse", "CB1Panel")
            elif node.text in ("focus.png", "button-fo.png", "button-nofo.png"):
                role = "CB1Active" if node.text == "button-nofo.png" else "CB1Focus"
                node.text = "abyss/corner.png"
                node.set("border", "15")
                node.set("colordiffuse", role)
            elif node.get("colordiffuse") in ("FF12A0C7", "FF12B2E7"):
                node.set("colordiffuse", "CB1Rule" if node.text == "separator-grey.png" else "CB1Tool")
            elif node.tag == "textcolor" and node.text in ("blue", "white"):
                node.text = "CB1Tool" if node.text == "blue" else "CB1Text"
        for label in doc.findall(".//focusedlayout//textcolor"):
            label.text = "CB1FocusText"
        for bar in doc.findall(".//control[@type='progress']"):
            progress_bar(bar)
        if source.name.endswith("-mainWindow.xml"):
            settings_window(doc.getroot())
        doc.write(target / "xml" / source.name, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    install(Path(sys.argv[1]))
