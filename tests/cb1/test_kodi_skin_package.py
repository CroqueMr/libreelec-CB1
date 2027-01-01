"""Exercise native recipe cache invalidation and whole-skin installation."""
from pathlib import Path
import ast
import shutil
import subprocess
import xml.etree.ElementTree as ET
import tempfile
import unittest

REPO=Path(__file__).resolve().parents[2]


class KodiSkinPackage(unittest.TestCase):
    def test_welcome_languages_are_available_before_the_network(self):
        package = REPO / "packages/mediacenter/kodi-theme-Estuary"
        guide = REPO / "projects/Generic/filesystem/usr/share/kodi/addons/service.cb1.welcome"
        wizard = ast.parse((package.parent / "LibreELEC-settings/ink_wizard.py").read_text())
        codes = next(ast.literal_eval(n.value) for n in ast.walk(wizard)
                     if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == "LANGUAGES")
        expected = {"resource.language." + code for code in codes}
        self.assertTrue({p.name for p in (guide / "resources/language").glob("resource.language.*")} <= expected)
        expected.remove("resource.language.en_gb")  # part of Kodi
        self.assertIn("locales/install.py", (package / "package.mk").read_text())
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(["python3", "-B", package / "locales/install.py", temp], check=True)
            self.assertEqual(expected, {p.name for p in Path(temp).iterdir()})
            for name in sorted(expected):
                root = Path(temp) / name
                addon = ET.parse(root / "addon.xml").getroot()
                self.assertEqual(addon.get("id"), name)
                self.assertTrue((root / "resources/strings.po").stat().st_size > 10000)
                self.assertTrue((root / "resources/langinfo.xml").is_file())

    def test_generic_navigation_sounds_default_off(self):
        kodi = REPO / "packages/mediacenter/kodi"
        settings = ET.fromstring(subprocess.check_output([
            "python3", kodi / "scripts/xml_merge.py", kodi / "config/appliance.xml",
            kodi / "config/appliance-gbm-generic.xml", REPO / "projects/Generic/kodi/appliance.xml"
        ]))
        audio = settings.find("./section[@id='system']/category[@id='audio']")
        mode, = audio.findall("./group[@id='2']/setting[@id='audiooutput.guisoundmode']")
        self.assertEqual("0", mode.findtext("default"))
        self.assertIsNone(mode.find("visible"))
        self.assertIsNone(audio.find(".//setting[@id='audiooutput.guisoundvolume']"))
        self.assertIsNotNone(audio.find("./group[@id='1']/setting[@id='audiooutput.volumesteps']"))

    def test_kodi_skin_consumer_tracks_its_parent_inputs(self):
        functions=(REPO/'config/functions').read_text(encoding='utf-8')
        build=(REPO/'scripts/build').read_text(encoding='utf-8')
        start=functions.index('calculate_stamp() {')
        calculate=functions[start:functions.index('\n}\n',start)+3]
        start=functions.index('    if [ -n "${PKG_DEPENDS_UNPACK}" ]; then',functions.index('source_package() {'))
        depend=functions[start:functions.index('\n    fi',start)+7]
        start=build.index('STAMP=${STAMPS}/${PKG_NAME}/build_${TARGET}')
        guard=build[start:build.index('\n${SCRIPTS}/unpack',start)]
        start=build.rindex('PKG_DEEPHASH=$(calculate_stamp)')
        stamp=build[start:build.index('\npkg_lock_status',start)]
        theme=REPO/'packages/mediacenter/kodi-theme-Estuary'
        cases=['project-patch','device-patch','project-create','device-create',
               'project-versioned','device-versioned','parent-package','project-package',
               'unrelated-package','without-device','unchanged']
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary)
                pkg=root/'packages/mediacenter/kodi-theme-Estuary'
                shutil.copytree(theme,pkg)
                colors = Path("projects/Generic/filesystem/usr/share/kodi/media/cb1")
                (root/colors).mkdir(parents=True)
                for name in ("Ink", "Vert", "Altair", "Frost", "Boreal"):
                    shutil.copy(REPO/colors/(name+".xml"), root/colors)
                parent=root/'packages/mediacenter/kodi';parent.mkdir()
                (parent/'package.mk').write_text('parent package inputs\n')
                project=root/'projects/Generic/patches/kodi';project.mkdir(parents=True)
                device=root/'projects/Generic/devices/Fixture/patches/kodi';device.mkdir(parents=True)
                for folder in (project,device):(folder/'kodi.patch').write_text('old patch\n')
                if case=='project-create':(project/'kodi.patch').unlink();project.rmdir()
                if case=='device-create':(device/'kodi.patch').unlink();device.rmdir()
                if case in ('project-versioned','device-versioned'):
                    versioned=(project if case=='project-versioned' else device)/'1.0/x86'
                    versioned.mkdir(parents=True);(versioned/'kodi.patch').write_text('old patch\n')
                project_pkg=root/'projects/Generic/packages/kodi';project_pkg.mkdir(parents=True)
                (project_pkg/'hook').write_text('old hook\n')
                unrelated=root/'packages/unrelated';unrelated.mkdir()
                (unrelated/'package.mk').write_text('old unrelated input\n')
                producer=root/'producer/.noinstall/skin.estuary';(producer/'xml').mkdir(parents=True)
                (producer/'xml/layout.xml').write_text('<theme revision="old"/>')
                (producer/'second-asset').write_text('old asset')
                # Exercise the actual assembly step with a minimal native layout.
                (producer/'playlists').mkdir()
                (producer/'playlists/inprogress_movies.xsp').write_text(
                    '<smartplaylist type="movies"><name>Resume</name><rule field="inprogress" operator="true"/></smartplaylist>')
                native = {
                    "SkinSettings": '<window><controls>'
                                    + ''.join(f'<control type="button" id="{cid}"/>' for cid in (701,702,703,704,705,706,707,708,605,623,624))
                                    + '</controls></window>',
                    "Timers": "<timers/>",
                    "VideoFullScreen": "<window><controls/></window>",
                    "DialogButtonMenu": '<window><controls><control id="9000"><content/></control></controls></window>',
                    "Custom_1107_SearchDialog": '<window><controls><control id="9000"><content/></control></controls></window>',
                    "Font": "<fonts><fontset/></fonts>",
                    "Includes": '<includes><include name="DefaultDialogSelectLayout"><control>'
                                '<include content="DialogBackgroundCommons"/>'
                                '<control type="image"/><control type="label"><visible>true</visible></control>'
                                '<control id="9001"><control id="9010"/></control><control id="61"/>'
                                '<control id="3"><include><param name="fontcolor"/></include></control>'
                                '<control id="6"><itemlayout/><focusedlayout/></control></control></include>'
                                '<include name="DialogBackgroundCommons"><include content="DialogBackground"/></include>'
                                '<include name="DialogBackground"><control>'
                                '<control type="image"><texture/></control>'
                                '<control type="image"><bottom/><texture/></control>'
                                '<control type="label"/><control type="radiobutton"><texturefocus/></control>'
                                '<control type="button"><visible>Skin.HasSetting(touchmode)</visible>'
                                '<texturefocus/></control>'
                                '</control></include></includes>',
                    "MyFavourites": '<window><views>50</views><controls><control>'
                                    '<include content="AbyssNativeTopBar"/></control>'
                                    '<control><visible>Integer.IsEqual(Container.NumItems,0)</visible>'
                                    '<include content="AbyssNativeTopBar"/><control type="textbox"><bottom>0</bottom>'
                                    '</control></control></controls></window>',
                    "AddonBrowser": '<window><views>50,52,55</views><controls>'
                                    '<include>AbyssNativeDefaultBackground</include><control>'
                                    '<include content="AbyssNativeTopBar"/><control><include>AbyssNativeMediaMenuCommon</include>'
                                    '<control id="9000"/></control><control><include content="LeftAlignedInfo"/></control>'
                                    '</control></controls></window>',
                    "MyVideoNav": '<window><views>50,51</views><controls><control><include content="TopBar"/><include>View_50_List</include>'
                                  '<include>View_51_Poster</include><control><include>MediaMenuCommon</include>'
                                  '<control id="9000"><top>0</top></control></control></control></controls></window>',
                    "MusicVisualisation": '<window><controls><control><bottom>0</bottom><height>300</height>'
                                          '</control></controls></window>',
                    "MusicOSD": '<window><controls><control id="200"><bottom>0</bottom><control type="label"/>'
                                '<control id="201"><itemgap>8</itemgap><left>0</left><width>456</width></control>'
                                '<control id="202"><itemgap>8</itemgap><right>0</right><width>456</width></control>'
                                '</control><control type="group"><bottom>0</bottom><height>120</height>'
                                + ''.join(
                                    '<control type="slider"><action>seek</action><left>0</left><top>-5</top>'
                                    '<width>100%</width><height>26</height><texturesliderbar/><textureslidernib/>'
                                    f'<visible>Player.SeekEnabled + {focus}Control.HasFocus(87) + '
                                    '!MusicPlayer.Content(LiveTV)</visible></control>'
                                    for focus in ("!", ""))
                                + '</control></controls></window>',
                    "MyPVRGuide": '<window><controls><control><control><control><control id="63">'
                                  '<include><param name="control_id" value="50"/></include></control>'
                                  '</control><control/></control></control></controls></window>',
                    "DialogVideoInfo": '<window><controls><control type="group"><control id="138"/><control type="grouplist" id="4000"><left/><top/><height/><onleft/><onright/><onup/><ondown/></control><control id="5000"><content/></control></control></controls></window>',
                    "Includes_MediaMenu": '<includes><include name="MediaMenuItemsCommon"><texturefocus/><alttexturefocus/></include></includes>',
                    "DialogSelect": '<window><controls><include condition="true">DefaultDialogSelectLayout</include></controls></window>',
                    "DialogSeekBar": "<window><controls/></window>",
                    "VideoOSD": '<window><controls><control><control id="200"/><control id="6000"><top>60</top>'
                                  '<control type="button" id="87"><onleft>StepBack</onleft>'
                                  '<onright condition="!Player.Paused">StepForward</onright>'
                                  '<onright condition="Player.Paused">PlayerControl(FrameAdvance(1))</onright></control></control>'
                                + ''.join(f'<control id="{i}"/>' for i in [600,601,603,606,607,804,*range(70040,70049)])
                                + '<control id="608" type="radiobutton"><width>76</width><height>76</height>'
                                  '<radiowidth>74</radiowidth><radioheight>74</radioheight><radioposx>1</radioposx><radioposy>0</radioposy>'
                                  '<animation center="38,38">Focus</animation><texturenofocus/></control>'
                                + '</control></controls></window>',
                    "LoginScreen": '<window><controls><control id="52"><top/><focusposition/></control>'
                                   '<control id="20"><height/><bottom/><width/></control></controls></window>',
                    "SettingsProfile": '<window><controls><control type="group"><control id="2"/>'
                                       '<control id="9001"/></control><control type="group">'
                                       '<include content="ContentPanel"/><control id="9000"/></control></controls></window>',
                    "DialogKeyboard": '<window><controls><control>'
                                      + '<control type="image"><texture/></control>' * 4
                                      + '<control id="311"><centerleft/></control><control id="312"/>'
                                      '<control id="78500"/><control id="95200"/>'
                                      '<control id="9010"><itemlayout/><focusedlayout/></control>'
                                      '</control></controls></window>',
                    "DialogPlayerProcessInfo": "<window/>",
                }
                for name, xml in native.items():
                    (producer/'xml'/(name+'.xml')).write_text(xml)
                script=root/'run.sh'
                script.write_text('''#!/bin/bash
set -e
ROOT="$1";cd "$ROOT"
PROJECT_DIR="$ROOT/projects";PROJECT=Generic;DEVICE="$2"
PKG_DIR="$ROOT/packages/mediacenter/kodi-theme-Estuary"
PKG_BUILD="${CB1_ABYSS_SOURCE:?set CB1_ABYSS_SOURCE to the extracted Abyss source}"
STAMPS="$ROOT/stamps";INSTALL="$ROOT/consumer";TARGET=target;BUILD_WITH_DEBUG=no
PKG_NEED_UNPACK=
get_pkg_directory() { printf '%s\\n' "$ROOT/packages/mediacenter/$1"; }
get_install_dir() { printf '%s\\n' "$ROOT/producer"; }
pkg_lock_status() { printf '%s\\n' "$4"; }
. "$PKG_DIR/package.mk"
'''+depend+'\n'+calculate+'''
mkdir -p "$STAMPS/$PKG_NAME"
calculate_stamp > "$ROOT/calculated-hash"
'''+guard+'\nmakeinstall_target\n'+stamp+'\n',encoding='utf-8')
                def run():
                    result=subprocess.run(['bash',str(script),str(root),'' if case=='without-device' else 'Fixture'],capture_output=True,text=True)
                    self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                    return result
                run();old_hash=(root/'calculated-hash').read_text()
                if case in ('project-patch','device-patch','without-device'):
                    folder=project if case=='project-patch' else device
                    (folder/'kodi.patch').write_text('new patch\n')
                if case in ('project-create','device-create'):
                    folder=project if case=='project-create' else device
                    folder.mkdir();(folder/'kodi.patch').write_text('new patch\n')
                if case in ('project-versioned','device-versioned'):(versioned/'kodi.patch').write_text('new patch\n')
                if case=='parent-package':(parent/'package.mk').write_text('new parent input\n')
                if case=='project-package':(project_pkg/'hook').write_text('new hook\n')
                if case=='unrelated-package':(unrelated/'package.mk').write_text('new unrelated input\n')
                changed=case not in ('unrelated-package','without-device','unchanged')
                if changed:
                    (producer/'xml/layout.xml').write_text('<theme revision="new"/>')
                    (producer/'second-asset').write_text('new asset')
                    (producer/'new-asset').write_text('new whole-skin member')
                result=run();new_hash=(root/'calculated-hash').read_text()
                consumer=root/'consumer/usr/share/kodi/addons/skin.estuary'
                abyss=consumer.with_name("skin.abyss")
                palettes = root / "consumer/usr/share/kodi/system/cb1/palettes"
                for source in (root / colors).glob("*.xml"):
                    fallback = palettes / source.name
                    self.assertFalse(fallback.is_symlink())
                    self.assertEqual(fallback.read_bytes(), source.read_bytes())
                self.assertEqual(ET.parse(abyss/"addon.xml").getroot().get("name"), "CB1 Skins")
                music = ET.parse(abyss/"xml/MusicOSD.xml")
                sliders = music.findall(".//control[@type='slider'][action='seek']")
                self.assertEqual(len(sliders), 2)
                for slider in sliders:
                    centre = 1080 - 120 + int(slider.findtext("top")) + int(slider.findtext("height")) / 2
                    self.assertEqual(centre, 594)  # MusicVisualisation track at y=591, height=6.
                self.assertEqual((consumer/'xml/layout.xml').read_bytes(), (abyss/'xml/layout.xml').read_bytes())
                for name in ("LoginScreen", "SettingsProfile", "DialogKeyboard"):
                    self.assertEqual((consumer/'xml'/(name+'.xml')).read_text(), native[name])
                    self.assertNotEqual((abyss/'xml'/(name+'.xml')).read_text(), native[name])
                panel = 'xml/DialogPlayerProcessInfo.xml'
                self.assertEqual((consumer/panel).read_bytes(), (abyss/panel).read_bytes())
                self.assertFalse((consumer/'sections.py').exists())
                self.assertTrue((abyss/'sections.py').exists())
                self.assertTrue((abyss/'xml/Custom_1127_HomeRows.xml').is_file())
                self.assertFalse((consumer/'xml/Custom_1127_HomeRows.xml').exists())
                self.assertEqual(old_hash!=new_hash,changed)
                self.assertEqual('already built' in result.stdout,not changed)
                self.assertEqual((consumer/'xml/layout.xml').read_text(),'<theme revision="new"/>' if changed else '<theme revision="old"/>')
                self.assertEqual((consumer/'second-asset').read_text(),'new asset' if changed else 'old asset')
                self.assertEqual((consumer/'new-asset').exists(),changed)
