# SPDX-License-Identifier: MIT
"""Exercise the shipped CB1 reset action with native setting declarations."""
import json
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from test_native_video_source import TREE, body


TV_PROFILE = {
    'dvbridge.tvpeak', 'dvbridge.tvpanel', 'dvbridge.tvgamut', 'dvbridge.expertpeak',
    'dvbridge.expertgamut', 'dvbridge.expertblack', 'dvbridge.expertblackcustom',
    'dvbridge.expertblackcustomset', 'dvbridge.displaytargetpeak',
    'dvbridge.displaytargetblack', 'dvbridge.displaytargetgamut',
    'dvbridge.displaytargetlldv', 'dvbridge.tvprofilemigrated',
}
# Remote access is an independent user opt-in, not a playback tuning.
PRESERVED_ACCESS = {'dvbridge.studio'}
OWNED_EXTRAS = {
    'videoplayer.upscalingrule', 'videoplayer.upscalerdefault', 'videoplayer.upscaler1080pandabove',
    'videoplayer.upscalerbelow1080p', 'videoplayer.upscalerupto30fps', 'videoplayer.upscalerabove30fps',
    'videoplayer.upscalerfolderpath', 'videoplayer.upscalerfoldermethod', 'videoplayer.upscalerfolderrule',
    'subtitles.bitmapauthoring', 'subtitles.bitmapplacement', 'subtitles.bitmapoffset',
    'subtitles.bitmapzoom', 'subtitles.bitmapsdrbrightness', 'subtitles.bitmapsdrsaturation',
    'subtitles.bitmaphdrbrightness', 'subtitles.bitmaphdrsaturation',
    'audiooutput.dolbydialnorm', 'audiooutput.atmosdialnorm', 'audiooutput.truehddialnorm', 'audiooutput.dtsdialnorm',
    'videoscreen.colorrange', 'videoscreen.colorformat', 'videoscreen.maxbpc', 'debug.cb1logdetail',
}


class CB1SettingsReset(unittest.TestCase):
    def test_native_action_registration(self):
        root = ET.parse(TREE / 'system/settings/settings.xml')
        action = root.find("./section[@id='player']/category[@id='cb1playback']/group[@id='1']/"
                           "setting[@id='dvbridge.resetsettings']")
        self.assertIsNotNone(action)
        self.assertEqual(action.get('type'), 'action')
        self.assertEqual(action.findtext('level'), '0')
        self.assertEqual(action.findtext('requirement'), 'HAVE_DVBRIDGE')
        self.assertEqual(action.find('control').attrib, {'type': 'button', 'format': 'action'})
        settings = (TREE / 'xbmc/settings/Settings.cpp').read_text()
        self.assertIn('"dvbridge.resetsettings"',
                      body(settings, 'void CSettings::InitializeISettingCallbacks()'))
        playback = (TREE / 'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        self.assertIn('"dvbridge.resetsettings") ResetCB1Settings();',
                      body(playback, 'void CDVPlaybackModes::OnSettingAction('))
        labels = (TREE / 'addons/resource.language.en_gb/resources/strings.po').read_text(encoding='utf-8')
        self.assertIn(f'msgctxt "#{action.get("label")}"\nmsgid "Reset CB1 settings to defaults"', labels)

    def test_reset_uses_declared_defaults_and_preserves_profile(self):
        definitions = {}
        for name in ('settings.xml', 'linux.xml'):
            for node in ET.parse(TREE / 'system/settings' / name).findall('.//setting'):
                if node.get('id') and node.get('type'):
                    definitions[node.get('id')] = node
        self.assertTrue((OWNED_EXTRAS | TV_PROFILE | PRESERVED_ACCESS) <= definitions.keys())
        cases = []
        for setting_id, node in sorted(definitions.items()):
            setting_type = node.get('type')
            reset = setting_type != 'action' and (
                setting_id in OWNED_EXTRAS or
                (setting_id.startswith('dvbridge.') and setting_id not in (TV_PROFILE | PRESERVED_ACCESS)))
            if reset:
                self.assertIsNotNone(node.find('default'), setting_id)
            kind = {'integer': 'Integer', 'number': 'Number', 'boolean': 'Boolean',
                    'string': 'String', 'path': 'String', 'action': 'Action'}.get(
                        setting_type, 'List' if setting_type.startswith('list[') else 'Unknown')
            default = node.findtext('default', '')
            cases.append(f'add({json.dumps(setting_id)}, {json.dumps(default)}, '
                         f'SettingType::{kind}, {str(reset).lower()});')
        action = body((TREE / 'xbmc/dialogs/DVPlaybackModes.cpp').read_text(), 'void ResetCB1Settings()')
        program = r'''
#include "settings/CB1SettingsReset.h"
#include <cassert>
#include <memory>
#include <string>
#include <utility>
#include <vector>
struct CVariant {int id;};
struct CApplicationPlayer {bool playing=false; bool IsPlaying() const {return playing;}};
static auto player=std::make_shared<CApplicationPlayer>();
static int confirmations=0, alerts=0, lastAlert=0;
static bool confirm=true, startsWhileConfirming=false;
struct CGUIDialogOK {static void ShowAndGetInput(CVariant,CVariant text){++alerts;lastAlert=text.id;}};
struct CGUIDialogYesNo {static bool ShowAndGetInput(CVariant,CVariant){++confirmations;if(startsWhileConfirming)player->playing=true;return confirm;}};
struct Setting {
 std::string id, value, def; SettingType type; bool owned, reference=false, reject=false; int resets=0;
 const std::string& GetId() const {return id;} SettingType GetType() const {return type;}
 bool IsDefault() const {return value==def;} bool IsReference() const {return reference;}
 std::string ToString() const {return value;}
 void Reset(){++resets;if(!reject)value=def;} bool FromString(std::string v){value=v;return true;}
};
using SettingPtr=std::shared_ptr<Setting>;
struct Group {std::vector<SettingPtr> children; auto& GetSettings(){return children;}};
struct Category {std::vector<std::shared_ptr<Group>> children; auto& GetGroups(){return children;}};
struct Section {std::vector<std::shared_ptr<Category>> children; auto& GetCategories(){return children;}};
struct Settings {std::vector<std::shared_ptr<Section>> children; auto& GetSections(){return children;}
 bool saveOK=true; int saves=0; bool Save(){++saves;return saveOK;}};
static auto settings=std::make_shared<Settings>();
struct SettingsComponent {auto GetSettings(){return settings;}};
struct AppComponents {template<typename T> auto GetComponent(){return player;}};
struct CServiceBroker {static auto GetAppComponents(){return AppComponents{};}static auto GetSettingsComponent(){return std::make_shared<SettingsComponent>();}};
constexpr int LOGERROR=1;
struct CLog {template<class... Args> static void Log(Args&&...){assert(false);}};
void ResetCB1Settings() ACTION
int main() {
 auto group=std::make_shared<Group>();
 auto category=std::make_shared<Category>(); category->children={group};
 auto section=std::make_shared<Section>(); section->children={category}; settings->children={section};
 auto add=[&](const char* id,const char* def,SettingType type,bool owned){
   auto s=std::make_shared<Setting>(); s->id=id;s->def=def;s->value=s->def+"-user";s->type=type;s->owned=owned;
   assert(CB1::IsResettableSetting(id,type)==owned);group->children.push_back(s);return s;
 };
 CASES
 auto ref=add("dvbridge.reference","0",SettingType::Integer,true);ref->reference=true;
 auto verify=[&](bool reset){for(const auto& s:group->children)
    assert(s->value==s->def+((reset&&s->owned&&!s->reference)?"":"-user"));};
 player->playing=true;ResetCB1Settings();verify(false);assert(confirmations==0&&alerts==1&&settings->saves==0);
 player->playing=false;confirm=false;ResetCB1Settings();verify(false);assert(confirmations==1&&settings->saves==0);
 confirm=true;startsWhileConfirming=true;ResetCB1Settings();verify(false);assert(alerts==2&&lastAlert==41516);
 startsWhileConfirming=false;player->playing=false;
 auto rejected=*std::ranges::find_if(group->children,[](const auto& s){return s->owned&&!s->reference;});
 rejected->reject=true;ResetCB1Settings();verify(false);assert(alerts==3&&lastAlert==41517&&settings->saves==0);
 rejected->reject=false;settings->saveOK=false;ResetCB1Settings();verify(false);assert(alerts==4&&settings->saves==1);
 settings->saveOK=true;ResetCB1Settings();verify(true);assert(alerts==4&&settings->saves==2);
 for(const auto& s:group->children)if(!s->owned||s->reference)assert(s->resets==0);
 ResetCB1Settings();verify(true);assert(settings->saves==2);
}
'''.replace('ACTION', action).replace('CASES', '\n'.join(cases))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            code, executable = root / 'probe.cpp', root / 'probe'
            code.write_text(program)
            build = subprocess.run(['c++', '-std=c++20', '-I' + str(TREE / 'xbmc'),
                                    str(code), '-o', str(executable)], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == '__main__':
    unittest.main()
