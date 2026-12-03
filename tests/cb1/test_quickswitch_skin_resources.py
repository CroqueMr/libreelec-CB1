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

    def test_tabs_are_optional_and_highlight_exactly_the_current_page(self):
        panel = ET.parse(MEDIA / 'cb1/IncludesDVProcessInfo.xml').find(
            "./include[@name='CB1PlaybackModeLayout']/control[@id='9100']")
        gate = 'String.IsEqual(Window.Property(CB1.SwitchTabs),true)'
        page = 'String.IsEqual(Window.Property(CB1.SwitchUpscalers),true)'
        tabs = panel.find("control[@type='group'][visible='" + gate + "']")
        self.assertIsNotNone(tabs, 'The two-page switch needs a conditional tab header')
        labels = tabs.findall("control[@type='label']")
        for name, active in (('$LOCALIZE[41518]', page), ('$LOCALIZE[41519]', '!' + page)):
            with self.subTest(name=name):
                choices = [label for label in labels if label.findtext('label') == name]
                self.assertEqual({label.findtext('visible'): label.findtext('textcolor')
                                  for label in choices},
                                 {active: 'FF65E18D',
                                  page if active.startswith('!') else '!' + page: 'FFC2CCCF'})
                self.assertEqual(len(choices), 2)
                self.assertEqual([choices[0].findtext(tag) for tag in ('left', 'top', 'width', 'height')],
                                 [choices[1].findtext(tag) for tag in ('left', 'top', 'width', 'height')])
                for label in choices:
                    self.assertEqual(label.findtext('wrapmultiline'), 'false')
                    self.assertEqual(label.findtext('scroll'), 'false')
        self.assertEqual({label.findtext('label') for label in labels if label.find('visible') is None},
                         {'\u2039', '\u203a'})
        self.assertFalse(tabs.findall(".//control[@type='button']"), 'Navigation belongs to the list')

    def test_tab_header_stays_inside_title_line_and_panel_padding(self):
        panel = ET.parse(MEDIA / 'cb1/IncludesDVProcessInfo.xml').find(
            "./include[@name='CB1PlaybackModeLayout']/control[@id='9100']")
        tabs = panel.find("control[@type='group'][visible='String.IsEqual(Window.Property(CB1.SwitchTabs),true)']")
        self.assertIsNotNone(tabs)
        def size(node, tag):
            return int(node.findtext(tag, '0'))
        title = panel.find("control[@id='1']")
        self.assertGreaterEqual(size(tabs, 'left'), size(title, 'left') + size(title, 'width'))
        self.assertEqual(size(tabs, 'top'), size(title, 'top'))
        self.assertEqual(size(tabs, 'height'), size(title, 'height'))
        self.assertEqual(size(tabs, 'left') + size(tabs, 'width'), size(panel, 'width') - 24)
        for child in tabs.findall('control'):
            self.assertGreaterEqual(size(child, 'left'), 0)
            self.assertLessEqual(size(child, 'left') + size(child, 'width'), size(tabs, 'width'))
            self.assertGreaterEqual(size(child, 'top'), 0)
            self.assertLessEqual(size(child, 'top') + size(child, 'height'), size(tabs, 'height'))
        upscalers = tabs.find("control[label='$LOCALIZE[41518]']")
        circuits = tabs.find("control[label='$LOCALIZE[41519]']")
        self.assertLessEqual(size(upscalers, 'left') + size(upscalers, 'width'), size(circuits, 'left'))
        for ident in ('3', '6'):
            rows = panel.find("control[@id='" + ident + "']")
            self.assertEqual([size(rows, tag) for tag in ('left', 'top', 'width', 'height')],
                             [24, 104, 560, 342])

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
        self.assertEqual(background.find('texture').get('colordiffuse'), 'FF2C3438')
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
                self.assertTrue(node.text.startswith('special://xbmc/media/cb1-'), node.text)
                self.assertTrue((MEDIA / node.text.removeprefix('special://xbmc/media/')).is_file())
            if node.tag == 'font':
                self.assertTrue((node.text or '').startswith('CB1.'), node.text)
            if node.tag in ('textcolor', 'colordiffuse', 'shadowcolor'):
                # Native list-label colors use container context, not row context.
                # Per-item color therefore belongs in item-aware label markup.
                self.assertRegex(node.text or '', '^[0-9A-Fa-f]{8}$')
            if 'colordiffuse' in node.attrib:
                self.assertRegex(node.attrib['colordiffuse'], '^[0-9A-Fa-f]{8}$')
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
        owner = body(body(source, 'bool CDVPlaybackModes::ShowMenu('), 'for(const auto& option : options)')
        code = r'''
#include <algorithm>
#include <cassert>
#include <map>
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
 void SetLabel2(const std::string&){}
 void SetProperty(const std::string& n,bool v){properties[n].flag=v;}
 void SetProperty(const std::string& n,const Value& v){properties[n]=v;}
 void SetProperty(const std::string& n,const char* v){properties[n].text=v;}
 void SetProperty(const std::string& n,const std::string& v){properties[n].text=v;}
 Value GetProperty(const std::string& n)const{auto i=properties.find(n);return i==properties.end()?Value{}:i->second;}
};
struct Option {int value;std::string label,label2;std::vector<std::pair<std::string,Value>> properties;};
struct Dialog {std::vector<CFileItem> items;void Add(const CFileItem& i){items.push_back(i);}};
int main(){
 Dialog d;auto* dialog=&d;
 const bool settingsMenu=false, cb1Active=true, recommendMaster=false, recommendLldv=false;
 const int current=2;
 struct {int label,output;} choices[]{{10,0},{11,0},{12,0}};
 struct Strings {std::string Get(int id){return std::to_string(id);}} strings;
 std::vector<Option> options{{0,"A","",{}},{1,"B","",{{"disabled",true}}},{2,"C","",{{"disabled",false}}}};
 for(const auto& option:options) OWNER
 assert(d.items.size()==3);
 assert(d.items[0].GetProperty("CB1.TextColor").text=="FFF2F5F6");
 assert(d.items[1].GetProperty("CB1.TextColor").text=="FFBEC7CB");
 assert(d.items[2].GetProperty("CB1.TextColor").text=="FF65E18D");
 assert(d.items[0].GetProperty("CB1.SwitchStatus").text.empty());
 assert(d.items[1].GetProperty("CB1.SwitchStatus").text=="40851");
 assert(d.items[2].GetProperty("CB1.SwitchStatus").text=="40878");
 assert(d.items[1].GetProperty("disabled").asBoolean());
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
