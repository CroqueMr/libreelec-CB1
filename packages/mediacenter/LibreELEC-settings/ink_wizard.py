# SPDX-License-Identifier: GPL-2.0-or-later
"""Ink presentation of the stock first-run modules. Loaded only during setup."""

import json
from pathlib import Path
import re

import xbmc
import xbmcgui

import oe
import oeWindows

ROOT = Path("/usr/share/kodi/addons")
GUIDE = ROOT / "service.cb1.welcome"
STATE = Path("/storage/.kodi/userdata/addon_data/service.cb1.welcome/setup")


def create(*args, **kwargs):
    if (oe.BOOT_STATUS != "SAFE" and xbmc.getSkinDir() == "skin.abyss" and STATE.is_file()
            and STATE.read_text().strip().endswith(" tools")
            and (ROOT / "skin.abyss/resources/skins/Default/1080i/InkSetup.xml").exists()):
        return InkWizard("InkSetup.xml", str(ROOT / "skin.abyss"), "Default", **kwargs)
    return oeWindows.StockWizard(*args, **kwargs)


def messages(locale):
    # The Kodi language add-on may still be downloading. Read the bundled
    # one-line messages in the selected locale until Kodi takes over.
    result = {}
    for folder in dict.fromkeys(("resource.language.en_gb", locale)):
        if not re.fullmatch(r"resource\.language\.[a-z_]+", folder):
            continue
        path = GUIDE / "resources/language" / folder / "strings.po"
        if path.is_file():
            for number, source, value in re.findall(
                    r'msgctxt "#(\d+)"\s+msgid (".*")\s+msgstr (".*")', path.read_text(encoding="utf-8")):
                if folder == "resource.language.en_gb" or value != '""':
                    result[int(number)] = json.loads(value) or json.loads(source)
    return result


class Languages(xbmcgui.WindowXMLDialog):
    index = -1

    def onInit(self):
        self.setProperty("title", self.title)
        listing = self.getControl(6)
        listing.reset()
        for index, name in enumerate(self.labels):
            item = xbmcgui.ListItem(label=name)
            item.setProperty("current", str(int(index == self.active)))
            listing.addItem(item)
        listing.selectItem(self.active)
        self.setFocusId(6)

    def onClick(self, key):
        if key == 6:
            self.index = self.getControl(6).getSelectedPosition()
            self.close()

    def onAction(self, action):
        if action.getId() in (10, 92, 216):
            self.close()


class InkWizard(oeWindows.StockWizard):
    page = 1
    studio = False
    photo = "auto"

    def onInit(self):
        super().onInit()
        if xbmc.getCondVisibility("Skin.HasSetting(Abyss.Reduce)"):
            self.photo = 0
        self.studio = xbmc.getCondVisibility("System.GetBool(dvbridge.studio)")
        self.visited = set()
        self.page = 1
        self.localise()
        self.display(1)

    def localise(self):
        language = oeWindows.lang_new or oe.read_setting("system", "language") or "resource.language.en_gb"
        self.locale = language
        wide = language.rsplit(".", 1)[-1][:2] in ("ja", "ko", "zh")
        self.setProperty("wideScript", "1" if wide else "0")
        self.strings = messages(language)
        for key, value in self.strings.items():
            self.setProperty("s" + str(key), value)

    def display(self, page):
        if self.last_wizard == "connman":
            network = oe.dictModules["connman"]
            network.exit()
            if hasattr(network, "is_wizard"):
                del network.is_wizard
            if page == 3:
                xbmc.executebuiltin("UpdateAddonRepos")
        self.page = page
        self.last_wizard = ("", "connman", "system", "services", "about")[page-1]
        self.setProperty("page", str(page))
        self.setProperty("step", self.strings[32042].replace("{n}", str(page)))
        self.setProperty("studio", str(int(self.studio)))
        self.setProperty("photo", str(self.photo))
        self.getControl(1500).setVisible(True)
        self.getControl(1501).setVisible(page > 1)
        for cid in (1401, 1402, 1406, 1407):
            self.getControl(cid).setVisible(False)
        if page == 1:
            self.set_wizard_button_1(self.language_name, self, "wizard_set_language")
        elif page in (2, 3, 4):
            module = oe.dictModules[self.last_wizard]
            if hasattr(module, "do_init"):
                module.do_init()
            if page == 4 and page in self.visited:
                module.set_wizard_buttons()
            else:
                module.do_wizard()
            self.visited.add(page)
        self.getControl(1401).setPosition(120, 595 if page == 1 else 548)
        self.navigation()

    def navigation(self):
        # The stock horizontal button handlers are installed again after
        # each service toggle. Restore the vertical layout after that call.
        order = ((1401,), (1200,), (1401, 1402), (1407, 1406), (1600,))[self.page-1]
        self.setProperty("samba", str(int("hidden" not in oe.dictModules["services"].struct["samba"])))
        for cid in (1406, 1407):
            self.setProperty(f"toggle{cid}", str(int(self.getControl(cid).isSelected())))
        fields = [self.getControl(i) for i in order if i != 1407 or "hidden" not in oe.dictModules["services"].struct["samba"]]
        next_btn, back = self.getControl(1500), self.getControl(1501)
        next_btn.setLabel(self.strings[32019])
        back.setLabel(self.strings[32041])
        for i, control in enumerate(fields):
            control.controlUp(fields[max(0, i-1)])
            control.controlDown(fields[i+1] if i+1 < len(fields) else next_btn)
            control.controlRight(self.getControl(1601) if self.page == 5 else next_btn)
            control.controlLeft(back if self.page > 1 else control)
        next_btn.controlLeft(back if self.page > 1 else fields[0])
        back.controlRight(next_btn)
        for button in (back, next_btn):
            button.controlUp(fields[-1] if fields else button)
        self.setFocus(fields[0] if self.page in (1, 3, 5) else next_btn)

    # Include the languages in the stock chooser and all CB1 Studio locales.
    LANGUAGES = {
        "bg_bg": "Български", "cs_cz": "Čeština", "de_de": "Deutsch", "en_gb": "English",
        "es_es": "Español", "es_ar": "Español (Argentina)", "es_mx": "Español (México)",
        "eu_es": "Euskara", "fi_fi": "Suomi", "fr_fr": "Français", "fr_ca": "Français (Canada)",
        "he_il": "עברית", "hu_hu": "Magyar", "it_it": "Italiano", "lt_lt": "Lietuvių",
        "lv_lv": "Latviešu", "nb_no": "Norsk", "nl_nl": "Nederlands", "pl_pl": "Polski",
        "pt_br": "Português (Brasil)", "pt_pt": "Português", "ro_ro": "Română",
        "ru_ru": "Русский", "sk_sk": "Slovenčina", "sl_si": "Slovenščina", "sv_se": "Svenska",
        "tr_tr": "Türkçe", "uk_ua": "Українська", "ja_jp": "日本語", "ko_kr": "한국어",
        "zh_cn": "简体中文", "zh_tw": "繁體中文",
    }

    @property
    def language_name(self):
        return self.LANGUAGES.get(self.locale.rsplit(".", 1)[-1], xbmc.getLanguage())

    def wizard_set_language(self):
        codes = sorted(self.LANGUAGES, key=self.LANGUAGES.get)
        labels = [self.LANGUAGES[c] for c in codes]
        active = labels.index(self.language_name) if self.language_name in labels else 0
        picker = Languages("InkLanguages.xml", str(ROOT / "skin.abyss"), "Default", "1080i")
        picker.title, picker.labels, picker.active = self.strings[32044], labels, active
        picker.doModal()
        index = picker.index
        del picker
        if index < 0:
            return
        locale = "resource.language." + codes[index]
        # Installation and SetGUILanguage remain part of LibreELEC's finaliser.
        oeWindows.lang_new = locale
        oe.write_setting("system", "language", "" if codes[index] == "en_gb" else locale)
        self.localise()
        self.display(1)

    def onFocus(self, key):
        if self.page == 5 and 1601 <= key <= 1603:
            self.photo = key - 1601
            self.setProperty("photo", str(self.photo))

    def onClick(self, key):
        if key == 1501:
            self.display(max(1, self.page - 1))
        elif key == 1500 and self.page < 5:
            self.display(self.page + 1)
        elif key == 1500:
            # Let the original finaliser install the language, close the
            # dialog and write wizard_completed exactly once.
            stage = "access" if self.studio else "rows"
            state = STATE.read_text().split()[0]
            self.wizards = ["connman", "system", "services", "about"]
            for name in self.wizards:
                oe.write_setting(name, "wizard_completed", "True")
            temp = STATE.with_suffix(".tmp")
            temp.write_text(state + " " + stage)
            temp.replace(STATE)
            super().onClick(1500)
        elif key == 1600:
            self.studio = not self.studio
            self.setProperty("studio", str(int(self.studio)))
        elif 1601 <= key <= 1603:
            self.onFocus(key)
        elif key != 1200 or self.getControl(1200).size():
            super().onClick(key)
            if key in (1406, 1407):
                self.navigation()
                self.setFocusId(key)

    def onAction(self, action):
        if self.page == 2 and self.getFocusId() == 1200 and not self.getControl(1200).size():
            self.setFocusId(1500)
        if action.getId() in (10, 92, 216) and self.page > 1:
            self.onClick(1501)
