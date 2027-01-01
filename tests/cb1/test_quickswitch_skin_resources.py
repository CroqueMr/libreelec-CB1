"""The compact app selector must resolve without an installed skin's assets."""
import copy
from pathlib import Path
import re
import os
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
MEDIA = ROOT / 'projects/Generic/filesystem/usr/share/kodi/media'


PALETTES = {
    key: {node.get("name"): node.text for node in ET.parse(MEDIA / "cb1" / f"{key}.xml").iter("color")}
    for key in ("Vert", "Ink", "Altair", "Frost", "Boreal")
}


class QuickSwitchResources(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("KODI_NATIVE_SOURCE_TREE"), "Set patched Kodi source tree")
    def test_video_settings_button_reuses_quick_switch_title(self):
        tree = Path(os.environ["KODI_NATIVE_SOURCE_TREE"])
        settings = (tree / "xbmc/video/dialogs/GUIDialogVideoSettings.cpp").read_text()
        modes = (tree / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        catalog = (tree / "addons/resource.language.en_gb/resources/strings.po").read_text()
        label = re.search(r'AddButton\(groupSaveAsDefault,\s*"dvbridge.playbackchoice",\s*(\d+)', settings)
        title = re.search(r'SetHeading\(strings.Get\(settingsMenu \? 40811 : (\d+)\)\)', modes)
        self.assertIsNotNone(label)
        self.assertIsNotNone(title)
        self.assertIsNotNone(re.search(r'msgctxt "#' + label[1] + r'"\nmsgid "[^"\n]+"', catalog),
                             f"Missing Quick Switch label #{label[1]}")
        self.assertEqual(label[1], title[1])

    def test_analyzer_reuses_quick_switch_background(self):
        layout = ET.parse(MEDIA / 'cb1/IncludesDVProcessInfo.xml')
        analyzer = layout.find("./include[@name='DVProcessPanel']/control[@type='image']")
        background = layout.find("./include[@name='CB1PlaybackModeLayout']/control[@id='9100']/control[@id='9101']")
        self.assertIsNone(background.find('colordiffuse'))
        self.assertIsNone(analyzer.find('colordiffuse'))
        switch = background.find('texture')
        texture = analyzer.find('texture')
        self.assertEqual((texture.text, texture.attrib), (switch.text, switch.attrib))
        self.assertEqual(texture.get('colordiffuse'), 'FFCCCCCC')
        self.assertEqual(tuple(int(analyzer.findtext(key)) for key in ('left', 'top', 'width', 'height')),
                         (32, 780, 1856, 276))

    def test_header_reserves_space_for_the_title_and_native_cancel_button(self):
        layout = ET.parse(MEDIA / 'cb1/IncludesDVProcessInfo.xml')
        panel = layout.find("./include[@name='CB1PlaybackModeLayout']/control[@id='9100']")
        icon = panel.find("control[texture='special://xbmc/media/cb1-switch-icon.png']")
        self.assertEqual(icon.find('texture').get('colordiffuse'), 'CB1Tool')
        title = panel.find("control[@id='1']")
        cancel = panel.find("control[@type='button'][@id='7']")
        for first, second in ((icon, title), (title, cancel)):
            self.assertLessEqual(int(first.findtext('left')) + int(first.findtext('width')),
                                 int(second.findtext('left')))
        self.assertLessEqual(int(cancel.findtext('left')) + int(cancel.findtext('width')),
                             int(panel.findtext('width')))
        self.assertIsNone(cancel.find('onclick'))
        self.assertEqual(ET.parse(MEDIA / 'cb1/DialogPlaybackModes.xml').findtext('defaultcontrol'), '3')

    def test_input_and_output_align_to_opposite_edges_of_the_tabs(self):
        layout = ET.parse(MEDIA / 'cb1/IncludesDVProcessInfo.xml')
        panel = layout.find("./include[@name='CB1PlaybackModeLayout']/control[@id='9100']")
        tabs = panel.find("control[@id='9110']")
        source = next(c for c in panel if 'CB1.SwitchInput' in c.findtext('label', ''))
        output = next(c for c in panel if 'CB1.SwitchOutput' in c.findtext('label', ''))
        self.assertEqual(source.findtext('align', 'left'), 'left')
        self.assertEqual(output.findtext('align'), 'right')
        self.assertEqual(source.findtext('left'), tabs.findtext('left'))
        self.assertEqual(int(output.findtext('left')) + int(output.findtext('width')),
                         int(tabs.findtext('left')) + int(tabs.findtext('width')))
        self.assertLess(int(source.findtext('left')) + int(source.findtext('width')),
                        int(output.findtext('left')))

    def test_underline_tabs_share_the_full_width_below_input_and_output(self):
        layout = ET.parse(MEDIA / 'cb1/IncludesDVProcessInfo.xml')
        panel = layout.find("./include[@name='CB1PlaybackModeLayout']/control[@id='9100']")
        tabs = panel.find("control[@id='9110']")
        self.assertIsNotNone(tabs)
        self.assertEqual(tabs.findtext('visible'),
                         'String.IsEqual(Window.Property(CB1.SwitchTabs),true) + [String.IsEqual(Window.Property(CB1.SwitchProfiles),true) | String.IsEqual(Window.Property(CB1.SwitchHasUpscalers),true) | String.IsEqual(Window.Property(CB1.SwitchHasAudio),true)]')
        tabs_left = int(tabs.findtext('left'))
        tabs_width = int(tabs.findtext('width'))
        self.assertEqual(2 * tabs_left + tabs_width, int(panel.findtext('width')))
        self.assertGreater(int(tabs.findtext('top')), 61 + 26)
        self.assertLess(int(tabs.findtext('top')) + int(tabs.findtext('height')), 144)

        enabled = 'String.IsEqual(Window.Property(CB1.SwitchProfiles),true)'
        upscale = 'String.IsEqual(Window.Property(CB1.SwitchUpscalers),true)'
        profile = 'String.IsEqual(Window.Property(CB1.PlaybackCurves),true)'
        has_upscalers = 'String.IsEqual(Window.Property(CB1.SwitchHasUpscalers),true)'
        cases = [
            (enabled + ' + ' + has_upscalers, ['$LOCALIZE[41519]', '$LOCALIZE[42750]', '$LOCALIZE[41518]'],
             ['!' + upscale + ' + !' + profile, profile, upscale]),
            ('!' + enabled + ' + ' + has_upscalers, ['$LOCALIZE[41519]', '$LOCALIZE[41518]'],
             ['!' + upscale, upscale]),
            (enabled + ' + !' + has_upscalers, ['$LOCALIZE[41519]', '$LOCALIZE[42750]'],
             ['!' + profile, profile]),
        ]
        has_audio = 'String.IsEqual(Window.Property(CB1.SwitchHasAudio),true)'
        audio = 'String.IsEqual(Window.Property(CB1.SwitchAudio),true)'
        original = cases
        cases = [('!' + has_audio + ' + ' + gate, names, focus)
                 for gate, names, focus in original]
        for gate, names, focus in original + [
                ('!' + enabled + ' + !' + has_upscalers, ['$LOCALIZE[41519]'], [''])]:
            cases.append((has_audio + ' + ' + gate, names + ['Omniphony'],
                          ['!' + audio + ' + !' + upscale + ' + !' + profile] + focus[1:] + [audio]))
        self.assertEqual(len(tabs.findall("control")), len(cases))
        for gate, expected, focus in cases:
            calls = tabs.findall(f"control[visible='{gate}']/include[@content='CB1PlaybackTab']")
            params = [{p.attrib['name']: p.attrib['value'] for p in call.findall('param')} for call in calls]
            self.assertEqual([p['label'] for p in params], expected)
            self.assertEqual([p['active'] for p in params], focus)
            spans = [(int(p['left']), int(p['width'])) for p in params]
            self.assertLessEqual(max(w for _, w in spans) - min(w for _, w in spans), 1)
            edge = 0
            for x, width in spans:
                self.assertEqual(x, edge)
                edge += width
            self.assertEqual(edge, tabs_width)
        entry = layout.find("./include[@name='CB1PlaybackTab']/definition/control")
        underline = entry.find("control[@type='image']")
        self.assertEqual(underline.findtext('height'), '3')
        self.assertEqual(int(underline.findtext('top')) + 3, int(entry.findtext('height')))
        self.assertEqual(underline.findtext('visible'), '$PARAM[active]')
        self.assertEqual(underline.find('texture').get('colordiffuse'), 'CB1Track')
        labels = entry.findall("control[@type='label']")
        self.assertEqual([label.findtext('visible') for label in labels],
                         ['$PARAM[active]', '![$PARAM[active]]'])
        for label in labels:
            self.assertEqual((label.findtext('align'), label.findtext('aligny')), ('center', 'center'))
            self.assertEqual((label.findtext('wrapmultiline'), label.findtext('scroll')), ('false', 'false'))
        for ident in ('3', '6'):
            row = panel.find(f"control[@id='{ident}']")
            self.assertEqual((row.findtext('left'), row.findtext('top'), row.findtext('width')),
                             ('24', '144', '560'))

    def test_player_info_uses_the_presented_circuit_and_profile_in_the_header(self):
        layout = ET.parse(MEDIA / 'cb1/IncludesDVProcessInfo.xml')
        headings = layout.findall("./include[@name='DVProcessLayout']/definition/control/include[@content='DVColumnHeading']")
        values = {p.attrib['name']: p.attrib['value'] for p in headings[1].findall('param')}
        self.assertEqual(values['title'], '$LOCALIZE[41697]')
        self.assertEqual(values['primaryCaption'], '$LOCALIZE[42608]')
        self.assertEqual(values['primary'], '$VAR[DVPanelMode]')
        self.assertEqual(values['secondaryCaption'], '$LOCALIZE[43875]')
        caption = layout.find("./include[@name='DVColumnHeading']//control[label='$PARAM[secondaryCaption]']")
        circuit = layout.find("./include[@name='DVColumnHeading']//control[label='$PARAM[primaryCaption]']")
        for style in ('font', 'fitfont'):
            self.assertIsNotNone(circuit.findtext(style))
            self.assertEqual(caption.findtext(style), circuit.findtext(style))
        self.assertEqual(caption.findtext('aligny'), 'center')
        self.assertEqual(values['secondary'], '$VAR[DVPanelProfile]')
        self.assertEqual(values['valueAlign'], 'right')
        profile = layout.find("./variable[@name='DVPanelProfile']")
        self.assertIn('Property(DV.ToneCurve)', profile.find('value').text)
        self.assertEqual(profile.findall('value')[-1].text, '$LOCALIZE[43844]')
        for field in layout.findall("./include[@name='DVRenderingFields']//param[@name='value']"):
            self.assertNotIn('Property(DV.ToneCurve)', field.attrib['value'])

    def test_footer_is_a_separate_single_line_below_the_panel(self):
        definitions = ET.parse(MEDIA / 'cb1/IncludesDVProcessInfo.xml')
        layout = definitions.find("./include[@name='CB1PlaybackModeLayout']")
        panel = layout.find("control[@id='9100']")
        self.assertIsNone(panel.find(".//control[@id='9103']"))
        footer_group = layout.find("control[@id='9103']")
        rows = panel.find("control[@id='6']")
        self.assertEqual(int(footer_group.findtext('right')) + int(footer_group.findtext('width')),
                         int(panel.findtext('right')) + int(panel.findtext('width')) - int(rows.findtext('left')))
        self.assertEqual(footer_group.findtext('width'), rows.findtext('width'))
        self.assertGreater(int(panel.findtext('bottom')),
                           int(footer_group.findtext('bottom')) + int(footer_group.findtext('height')))
        self.assertEqual(footer_group.findtext('visible'), '!String.IsEmpty(Container(6).ListItem.Label2)')
        background = footer_group.find("control[@type='image']")
        self.assertIsNotNone(background)
        self.assertEqual(background.findtext('width'), footer_group.findtext('width'))
        self.assertEqual(background.findtext('height'), footer_group.findtext('height'))
        self.assertEqual(background.findtext('texture'), 'special://xbmc/media/cb1-chip.png')
        self.assertEqual(background.find('texture').get('colordiffuse'), 'CB1Base')
        footer = footer_group.find("control[@id='9102']")
        self.assertEqual(footer.get('type'), 'label')
        row = definitions.find("./include[@name='CB1PlaybackModeRowContents']")
        tick = row.find("control[@type='image']")
        label = row.find("control[@type='label']")
        icon = footer_group.find("control[label='ⓘ']")
        self.assertIsNotNone(icon)
        for tag in ('left', 'width'):
            self.assertEqual(icon.findtext(tag), tick.findtext(tag))
        self.assertEqual(footer.findtext('left'), label.findtext('left'))
        self.assertEqual(footer.findtext('label'), '$INFO[Container(6).ListItem.Label2]')
        self.assertEqual(footer.findtext('wrapmultiline'), 'false')
        self.assertEqual(footer.findtext('scroll'), 'false')

    def test_app_window_has_a_closed_include_and_asset_graph(self):
        definitions = ET.parse(MEDIA / 'cb1/IncludesDVProcessInfo.xml').getroot()
        includes = {node.attrib['name']: node for node in definitions.findall('include')}
        window = ET.parse(MEDIA / 'cb1/DialogPlaybackModes.xml').getroot()

        def expand(parent):
            for node in list(parent):
                if node.tag != 'include':
                    expand(node)
                    continue
                name = node.attrib.get('content', (node.text or '').strip())
                self.assertNotIn('condition', node.attrib, 'App includes must not retain skin conditions')
                if 'file' in node.attrib:
                    self.assertEqual(node.attrib['file'], 'special://xbmc/media/cb1/IncludesDVProcessInfo.xml')
                self.assertIn(name, includes, 'QuickSwitch depends on a skin include: ' + name)
                definition = includes[name].find('definition')
                children = list(definition if definition is not None else includes[name])
                index = list(parent).index(node)
                parent.remove(node)
                for child in reversed(children):
                    parent.insert(index, copy.deepcopy(child))
            if parent.findall('include'):
                expand(parent)
            for child in list(parent):
                if child.tag != 'include':
                    # Includes inserted above may themselves contain row includes.
                    if child.findall('.//include'):
                        expand(child)

        expand(window)
        self.assertFalse(window.findall('.//include'))
        for node in window.iter():
            if node.tag in ('texture', 'texturefocus', 'texturenofocus') and node.text:
                self.assertTrue(node.text == 'special://xbmc/media/cb1/$INFO[System.CB1PlayerPanel]' or
                                node.text.startswith(('special://xbmc/media/cb1-',
                    'special://xbmc/media/cb1/$INFO[System.CB1Palette]/')), node.text)
                asset = node.text.removeprefix('special://xbmc/media/')
                for key in PALETTES:
                    resolved = asset.replace('$INFO[System.CB1Palette]', key)
                    for style in ('panel', 'flat'):
                        path = MEDIA / resolved.replace('$INFO[System.CB1PlayerPanel]', f'{key}/cb1-switch-{style}.png')
                        self.assertTrue(path.is_file() and path.resolve().is_relative_to(MEDIA.resolve()), path)
            if node.tag == 'font':
                self.assertTrue((node.text or '').startswith('CB1.'), node.text)
            if node.tag in ('textcolor', 'colordiffuse', 'shadowcolor'):
                # Native list-label colors use container context, not row context.
                # Per-item color therefore belongs in item-aware label markup.
                for key, roles in PALETTES.items():
                    self.assertRegex(roles.get(node.text, node.text) or '', '^[0-9A-Fa-f]{8}$', key)
            if 'colordiffuse' in node.attrib:
                colour = node.attrib['colordiffuse']
                for key, roles in PALETTES.items():
                    self.assertRegex(roles.get(colour, colour), '^[0-9A-Fa-f]{8}$', key)
        self.assertRegex(window.findtext('depth', ''), r'^\d+(?:\.\d+)?$')
        for kind in ('itemlayout','focusedlayout'):
            label=window.find('.//'+kind+"/control[@type='label']/label")
            self.assertEqual(label.text,'[COLOR $INFO[ListItem.Property(CB1.TextColor)]]$INFO[ListItem.Label][/COLOR]')

    @unittest.skipUnless(os.environ.get('KODI_NATIVE_SOURCE_TREE'), 'Set patched Kodi tree')
    def test_prepare_routing_and_clone_ownership_only(self):
        import resource
        # Resolver/services are API boundaries here, not proof of native include
        # expansion or theme rendering. Real Kodi profiles qualify those.
        from test_native_video_source import body
        tree = Path(os.environ['KODI_NATIVE_SOURCE_TREE'])
        select = (tree / 'xbmc/dialogs/GUIDialogSelect.cpp').read_text()
        base = (tree / 'xbmc/guilib/GUIWindow.cpp').read_text()
        signature = 'std::unique_ptr<TiXmlElement> CGUIDialogSelect::Prepare('
        owner = body(select, signature) if signature in select else body(base, 'std::unique_ptr<TiXmlElement> CGUIWindow::Prepare(')
        code = r'''
#include <cassert>
#include <memory>
#include <string>
struct TiXmlElement { int value=7; };
struct Skin { void ResolveIncludes(TiXmlElement* p, void*) { p->value=91; } };
struct GUI { Skin skin; Skin* GetSkinInfo(){return &skin;} };
struct CServiceBroker { static GUI* GetGUI(){static GUI g;return &g;} };
struct CGUIIncludes {
 std::string file;
 void Load(const std::string& p){file=p;}
 void Resolve(TiXmlElement* p){p->value=file=="special://xbmc/media/cb1/IncludesDVProcessInfo.xml"?7:99;}
};
struct Property {bool value;bool asBoolean()const{return value;}};
struct Base {
 std::unique_ptr<TiXmlElement> Prepare(const std::unique_ptr<TiXmlElement>& p){
  if(!p)return nullptr;auto copy=std::make_unique<TiXmlElement>(*p);copy->value=91;return copy;}
};
using CGUIDialogBoxBase=Base;
struct Dialog:Base {
 bool playback=false;int m_xmlIncludeConditions=0;
 Property GetProperty(const char*)const{return {playback};}
 std::unique_ptr<TiXmlElement> Prepare(const std::unique_ptr<TiXmlElement>& rootElement) OWNER
};
int main(){
 auto root=std::make_unique<TiXmlElement>();Dialog dialog;
 for(bool playback:{false,true,true,false,true,false}){
  dialog.playback=playback;auto out=dialog.Prepare(root);
  assert(out && out.get()!=root.get() && root->value==7);
  assert(out->value==(playback?7:91));
  std::unique_ptr<TiXmlElement> empty;assert(!dialog.Prepare(empty));
 }
}
'''.replace('OWNER', owner)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / 'test.cpp').write_text(code)
            built = subprocess.run(['c++', '-std=c++20', '-DHAVE_DVBRIDGE', str(path / 'test.cpp'), '-o', str(path / 'test')], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            run = subprocess.run([str(path / 'test')], capture_output=True, text=True,
                                 preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (0, 0)))
            self.assertEqual(run.returncode, 0, run.stderr)

    @unittest.skipUnless(os.environ.get('KODI_NATIVE_SOURCE_TREE'), 'Set patched Kodi tree')
    def test_every_item_derives_explicit_color_from_its_admission_flag(self):
        import resource
        from test_native_video_source import body
        source = (Path(os.environ['KODI_NATIVE_SOURCE_TREE']) / 'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        owner = body(body(source, 'bool CDVPlaybackModes::ShowMenu('), 'const auto makeRow =')
        code = r'''
#include <algorithm>
#include <cassert>
#include <map>
#include <optional>
#include <string>
#include <vector>
constexpr int LOGINFO=1;
namespace DVBRIDGE {
enum class OutputMode{PlayerLed,MasterReference};
template<class... T>void DiagnosticLog(T...) {}
}
struct Value {
 Value(bool enabled=false):flag(enabled){}
 bool flag;std::string text;bool asBoolean()const{return flag;}
};
struct CFileItem {
 explicit CFileItem(const std::string&){}
 std::map<std::string,Value> properties;
 void SetLabel2(const std::string&){}void Select(bool){}
 void SetProperty(const std::string& n,bool v){properties[n].flag=v;}
 void SetProperty(const std::string& n,const Value& v){properties[n]=v;}
 void SetProperty(const std::string& n,const char* v){properties[n].text=v;}
 void SetProperty(const std::string& n,const std::string& v){properties[n].text=v;}
 Value GetProperty(const std::string& n)const{auto i=properties.find(n);return i==properties.end()?Value{}:i->second;}
};
struct Option {int value;std::string label,label2;std::vector<std::pair<std::string,Value>> properties;};
struct Dialog {
 std::vector<CFileItem> items;
 int Add(const CFileItem& i){items.push_back(i);return items.size()-1;}
 void SetSelected(int){}
};
enum class CurveCircuit { DvToLldv, DvToHdr10, Hdr10PlusKodiDefault, DvKodiDefault, Hdr10PlusNative, DvToHdr10Plus };
auto MenuCurve(const auto& choice){return choice.circuit;}
bool adaptiveAvailable(CurveCircuit){return false;}
bool CurveCircuitAvailable(CurveCircuit){return true;}
bool preset=false;
bool PresetOnly(CurveCircuit){return preset;}
int ReadCurveTarget(CurveCircuit,int,bool){return 1;}
struct Profile {int route; bool supports, fits;};
bool FitsMenuProfile(CurveCircuit,const Profile& p,int){return p.fits;}
bool ManagedOnly(CurveCircuit){return false;}
bool CircuitPresented(CurveCircuit,const auto&){return false;}
double CurveTarget(CurveCircuit,int){return 1000;}
namespace CB1::ToneCurves {
constexpr bool AdaptivePresetLab=false;
bool IsKodiDefaultPQ(CurveCircuit c){return c==CurveCircuit::Hdr10PlusKodiDefault||c==CurveCircuit::DvKodiDefault;}
struct Description {int route;};
const Description* Describe(CurveCircuit){static const Description d{3};return &d;}
bool ValidTarget(int,double value){return value>0;}
bool SupportsProcessing(CurveCircuit,const Profile& p){return p.supports;}
}
int main(){
 Dialog d;auto* dialog=&d;
 bool profilesEnabled=true;
 struct {std::vector<Profile> curves;} menuProfiles;
 const bool settingsMenu=false, cb1Active=true, recommendMaster=false, recommendLldv=false, sdrSource=false;
 const int current=2,nativeSource=0,video=0,preferences=0;
 struct {int label,output;std::optional<CurveCircuit> circuit{};bool adaptive{};} choices[]{{10,0},{11,0},{12,0}};
 struct Strings {std::string Get(int id){return std::to_string(id);}} strings;
 std::vector<Option> options{{0,"A","",{}},{1,"B","",{{"disabled",true}}},{2,"C","",{{"disabled",false}}}};
 const std::string pendingReason="pending";
 enum class VideoOutputType { SDR, HDR10, DolbyVision };
 struct {struct {double target{};unsigned flags{1}; int nativeCurveCircuit{-1},nativeCurveReason{}; bool sdrExpanded{};} output; VideoOutputType outputType{};} presented;
 const auto makeRow = [&](const Option& option,const auto& presented) OWNER;
 for(const auto& option:options) d.Add(makeRow(option,presented));
 assert(d.items.size()==3);
 assert(d.items[0].GetProperty("CB1.TextColor").text=="FFF2F5F6");
 assert(d.items[1].GetProperty("CB1.TextColor").text=="FFBEC7CB");
 assert(d.items[2].GetProperty("CB1.TextColor").text=="CB1Accent");
 assert(d.items[0].GetProperty("CB1.SwitchStatus").text.empty());
 assert(d.items[1].GetProperty("CB1.SwitchStatus").text=="40851");
 assert(d.items[2].GetProperty("CB1.SwitchStatus").text=="40878");
 assert(d.items[1].GetProperty("disabled").asBoolean());
 choices[0].circuit=CurveCircuit::DvToLldv;
 const auto has=[&]{return makeRow(options[0],presented).GetProperty("CB1.HasCurves").asBoolean();};
 assert(!has());
 menuProfiles.curves={{2,true,true},{3,false,true},{3,true,false}};
 assert(!has());
 menuProfiles.curves.push_back({3,true,true});
 assert(has());
 profilesEnabled=false;
 assert(!has());
 profilesEnabled=true;
 preset=true;
 assert(!has());
}
'''.replace('OWNER', owner)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/'test.cpp').write_text(code)
            built=subprocess.run(['c++','-std=c++20',str(path/'test.cpp'),'-o',str(path/'test')],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            run=subprocess.run([str(path/'test')],capture_output=True,text=True,
                               preexec_fn=lambda:resource.setrlimit(resource.RLIMIT_CORE,(0,0)))
            self.assertEqual(run.returncode,0,run.stderr)


if __name__ == '__main__':
    unittest.main()
