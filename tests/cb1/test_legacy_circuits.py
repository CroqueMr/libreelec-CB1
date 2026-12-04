"""Legacy circuits retain their raw route and stable option indices."""
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

from test_native_video_source import TREE, body


class LegacyCircuits(unittest.TestCase):
    def test_choice_indices_and_default_normalization(self):
        program = r'''
#include "cores/VideoPlayer/CB1LegacyCircuits.h"
#include "cores/VideoPlayer/CB1ToneCurveChoices.h"
#include <cassert>
using namespace CB1::ToneCurves;
int main() {
  using namespace CB1;
  assert(IsLegacyCircuit("dvbridge.outputmode",3));
  assert(IsLegacyCircuit("dvbridge.outputmode",5));
  assert(IsLegacyCircuit("dvbridge.hdr10source",2));
  assert(!IsLegacyCircuit("dvbridge.outputmode",4));
  assert(!IsLegacyCircuit("dvbridge.hdr10plussource",2));
  assert(NormalizeLegacySelector("dvbridge.outputmode",5,false)==4);
  assert(NormalizeLegacySelector("dvbridge.outputmode",3,false)==4);
  assert(NormalizeLegacySelector("dvbridge.hdr10source",2,false)==0);
  assert(NormalizeLegacySelector("dvbridge.outputmode",5,true)==5);
  assert(NormalizeLegacySelector("dvbridge.hdr10source",2,true)==2);
  assert(NormalizeLegacySelector("dvbridge.outputmode",7,false)==7);
  assert(NormalizeLegacySelector("dvbridge.hdr10source",7,false)==7);
  for (auto source : {CurveSource::Dv,CurveSource::Hdr10,CurveSource::Hdr10Plus,CurveSource::Hlg,CurveSource::Sdr}) {
    for (bool ai : {false,true}) {
      const auto all=PlaybackChoices(source,ai);
      auto on=VisiblePlaybackChoiceIndices(all,true);
      auto off=VisiblePlaybackChoiceIndices(all,false);
      assert(on.size()==all.size());
      size_t legacy=0, row=0;
      for(size_t i=0;i<all.size();++i) {
        assert(on[i]==static_cast<int>(i));
        const auto& choice=all[i];
        if (choice.adaptive) {
          ++legacy;
          assert(!choice.circuit && !PlaybackCurve(source,choice.output,choice.method));
          assert(!LegacyChoiceAllowed(choice,false) && LegacyChoiceAllowed(choice,true));
          assert(IsLegacyCircuit(source==CurveSource::Dv?"dvbridge.outputmode":"dvbridge.hdr10source",choice.output));
        } else {
          assert(off[row++]==static_cast<int>(i));
          assert(LegacyChoiceAllowed(choice,false));
        }
      }
      assert(off.size()==all.size()-legacy && row==off.size());
      assert(legacy==((source==CurveSource::Dv || (source==CurveSource::Hdr10 && ai))?1u:0u));
    }
  }
}
'''
        with tempfile.TemporaryDirectory() as work:
            src=Path(work)/'fixture.cpp'; exe=Path(work)/'fixture'; src.write_text(program)
            result=subprocess.run(['c++','-std=c++20','-I'+str(TREE/'xbmc'),str(src),'-o',str(exe)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            subprocess.run([str(exe)],check=True)

    def test_disabling_resets_defaults_and_studio_rollback_is_atomic(self):
        dialog=(TREE/'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        implementation=body(dialog,'void ResetLegacyDefaults(')
        program = r'''
#include "cores/VideoPlayer/CB1LegacyCircuits.h"
#include "network/httprequesthandler/CB1StudioSettings.h"
#include <cassert>
#include <map>
using namespace CB1::Studio;
struct CSettings {
  std::map<std::string,Json> values{{"dvbridge.legacycircuits",true},{"dvbridge.outputmode",5},
                                  {"dvbridge.hdr10source",2},{"other",7}};
  bool GetBool(const char* key){return values.at(key).get<bool>();}
  int GetInt(const char* key){return values.at(key).get<int>();}
  bool SetInt(const char* key,int value){values.at(key)=value;return true;}
};
void ResetLegacyDefaults(CSettings& settings) BODY
int main(){
  CSettings settings;
  const auto original=settings.values;
  auto get=[&](const std::string& id){return settings.values.at(id);};
  auto set=[&](const std::string& id,const Json& value){
    settings.values.at(id)=value;
    if(id=="dvbridge.legacycircuits")ResetLegacyDefaults(settings);
    return true;
  };
  const std::vector<std::string> companions{"dvbridge.outputmode","dvbridge.hdr10source"};
  assert(PersistSettings({{"dvbridge.legacycircuits",false,true}},companions,get,set,[]{return false;})=="save-failed");
  assert(settings.values==original); // rollback restores both default selectors and the toggle
  assert(PersistSettings({{"dvbridge.legacycircuits",false,true}},companions,get,set,[]{return true;}).empty());
  assert(settings.GetInt("dvbridge.outputmode")==4 && settings.GetInt("dvbridge.hdr10source")==0);
  assert(settings.values.at("other")==7);
  set("dvbridge.legacycircuits",true); // no silent reselect of the old circuit
  assert(settings.GetInt("dvbridge.outputmode")==4 && settings.GetInt("dvbridge.hdr10source")==0);
  settings.values["dvbridge.outputmode"]=3; // older stored Enhanced selector
  set("dvbridge.legacycircuits",false);
  assert(settings.GetInt("dvbridge.outputmode")==4);
}
'''.replace('BODY',implementation)
        with tempfile.TemporaryDirectory() as work:
            src=Path(work)/'fixture.cpp'; exe=Path(work)/'fixture'; src.write_text(program)
            result=subprocess.run(['c++','-std=c++20','-I'+str(TREE/'xbmc'),str(src),'-o',str(exe)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            subprocess.run([str(exe)],check=True)

    def test_native_and_studio_use_same_legacy_gate(self):
        root=ET.parse(TREE/'system/settings/settings.xml')
        setting=root.find(".//setting[@id='dvbridge.legacycircuits']")
        self.assertIsNotNone(setting)
        self.assertEqual(setting.get('type'),'boolean')
        self.assertEqual(setting.findtext('default'),'false')
        self.assertEqual(setting.findtext('level'),'0')
        dialog=(TREE/'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        menu=body(dialog,'bool CDVPlaybackModes::ShowMenu(')
        for expression in ('VisiblePlaybackChoiceIndices(choices,', 'makeRow(options[visible[row]], presented)',
                           'const int selected = visible[selectedRow]', 'LegacyChoiceAllowed(choice,'):
            self.assertIn(expression,menu)
        self.assertIn('ResetLegacyDefaults(*settings)',body(dialog,'void CDVPlaybackModes::OnSettingsLoaded('))
        self.assertIn('ResetLegacyDefaults(*settings)',body(dialog,'void CDVPlaybackModes::OnSettingChanged('))
        self.assertIn('IsLegacyCircuit(',body(dialog,'bool CDVPlaybackModes::OnSettingChanging('))
        default=body(dialog,'StudioJson DefaultItem(')
        self.assertIn('LegacyChoiceAllowed(choice,',default)
        self.assertIn('{"defaults","dvbridge.legacycircuits","next"}',dialog)
        self.assertIn('companions={"dvbridge.outputmode","dvbridge.hdr10source"}',dialog)
        self.assertIn('choice.circuit',default)
        settings=(TREE/'xbmc/settings/Settings.cpp').read_text()
        self.assertIn('"dvbridge.legacycircuits", "dvbridge.outputmode", "dvbridge.hdr10source"',settings)
        controls=(TREE/'xbmc/settings/windows/GUIControlSettings.cpp').read_text()
        self.assertIn('IsLegacyCircuit(setting->GetId(),option.value)',controls)
        selection=(TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h').read_text()
        defaults=body(selection,'inline OutputSelectors ReadDefaultOutputSelectors(')
        self.assertEqual(defaults.count('NormalizeLegacySelector('),2)

if __name__=='__main__': unittest.main()
