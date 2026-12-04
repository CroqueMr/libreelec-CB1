"""Studio settings wire validation, concurrency and checked persistence."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class StudioSettings(unittest.TestCase):
    def test_typed_values_and_transaction(self):
        program = r'''
#include "network/httprequesthandler/CB1StudioSettings.h"
#include <cassert>
#include <map>
using namespace CB1::Studio;
int main()
{
  Json request={{"version",1},{"op","settingsApply"},{"id","dvbridge.disablel2"},
                {"value",true},{"expected",false},{"context","1"}};
  assert(AllowedOperation("settingsRead") && AllowedOperation("settingsApply"));
  assert(DecodeRequestIdentifiers(request) && request["id"]=="dvbridge.disablel2");
  Json profile={{"op","update"},{"id","dvbridge.disablel2"}};
  assert(!DecodeRequestIdentifiers(profile));

  Json row={{"kind","boolean"},{"value",false},{"enabled",true},{"visible",true}};
  assert(ValidSettingValue(row,true) && !ValidSettingValue(row,1));
  row={{"kind","choice"},{"options",Json::array({
    {{"value",0},{"enabled",true}},{{"value",1},{"enabled",false}}})}};
  assert(ValidSettingValue(row,0) && !ValidSettingValue(row,0.0));
  assert(!ValidSettingValue(row,1) && !ValidSettingValue(row,2));
  row={{"kind","number"},{"minimum",-1.0},{"maximum",2.0},{"step",0.1},
       {"value",0.0}};
  assert(ValidSettingValue(row,1.3) && !ValidSettingValue(row,1.34));
  assert(!ValidSettingValue(row,-1.1) && !ValidSettingValue(row,2.1));
  assert(!ValidSettingValue(row,"1.3"));
  row={{"kind","path"}};
  assert(ValidSettingValue(row,"") && ValidSettingValue(row,"smb://nas/anime"));
  assert(!ValidSettingValue(row,7) && !ValidSettingValue(row,std::string(4097,'a')));


  std::map<std::string,Json> values{{"one",0},{"two",2},{"hidden",false},{"other",7}};
  auto get=[&](const std::string& id){return values.at(id);};
  bool failSet=false, failSave=false;
  int saves=0;
  auto set=[&](const std::string& id,const Json& value){
    if(failSet && id=="two" && value==4)return false;
    values.at(id)=value;
    if(id=="one")values["hidden"]=true;
    return true;
  };
  auto save=[&]{++saves;return !failSave;};
  const std::vector<SettingWrite> changes{{"one",1},{"two",4}};
  const std::vector<std::string> companions{"hidden"};
  failSet=true;
  assert(PersistSettings(changes,companions,get,set,save)=="setting-refused");
  assert(values["one"]==0 && values["two"]==2 && values["hidden"]==false && saves==0);
  failSet=false;failSave=true;
  assert(PersistSettings(changes,companions,get,set,save)=="save-failed");
  assert(values["one"]==0 && values["two"]==2 && values["hidden"]==false && saves==1);
  failSave=false;
  assert(PersistSettings(changes,companions,get,set,save).empty());
  assert(values["one"]==1 && values["two"]==4 && values["hidden"]==true && values["other"]==7 && saves==2);
  const std::vector<SettingWrite> stale{{"one",2,0}};
  assert(PersistSettings(stale,companions,get,set,save)=="stale-value");
  assert(values["one"]==1 && saves==2);
  values={{"one",20},{"two",2},{"hidden",false},{"other",7}};
  const auto concurrentSave=[&]{values["one"]=30;return false;};
  assert(PersistSettings({{"one",25,20}},companions,get,set,concurrentSave)=="rollback-conflict");
  assert(values["one"]==30 && values["hidden"]==true && values["other"]==7);
  values={{"one",20},{"two",2},{"hidden",false},{"other",7}};
  const auto companionSave=[&]{values["hidden"]=false;return false;};
  assert(PersistSettings({{"one",25,20}},companions,get,set,companionSave)=="rollback-conflict");
  assert(values["one"]==25 && values["hidden"]==false);
}
'''
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            src = root / "fixture.cpp"
            src.write_text(program)
            binary = root / "fixture"
            build = subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 "-I" + str(TREE / "xbmc"), "-I" + str(TREE / "lib/nlohmann-json"),
                 str(src), "-o", str(binary)], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            subprocess.run([str(binary)], check=True)

    def test_studio_dolby_preferences_do_not_depend_on_the_active_circuit(self):
        native = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        item = body(native, "StudioJson NativeItem(")
        self.assertIn('if (std::string_view(entry.group)=="dolby")', item)
        self.assertIn('if (id=="dvbridge.cmv40trigger") visible=settings.GetInt("dvbridge.cmv40")==3;', item)
        self.assertIn('else if (id=="dvbridge.cmv40headroom") visible=settings.GetInt("dvbridge.cmv40")==4;', item)
        self.assertIn("else visible=true;", item)
        self.assertIn("setting->IsEnabled() && visible && blocked.empty()", item)

    def test_native_owner_and_positive_inventory(self):
        handler = (TREE / "xbmc/network/httprequesthandler/HTTPStudioHandler.cpp").read_text()
        self.assertIn('op=="settingsRead" || op=="settingsApply"', handler)
        self.assertIn("CDVPlaybackModes::StudioSettingsRequest(request)", handler)
        self.assertIn("OnNativeOwner", handler)
        native = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        self.assertIn("StudioSettingsRequest(", native)
        self.assertIn("studioEdit.Active()", native)
        self.assertIn("PersistSettings(", native)
        self.assertIn("GetCurrentProfileId()", native)
        self.assertIn("request[\"expected\"]", native)
        self.assertIn("request[\"context\"]", native)
        self.assertIn("SettingsContext(profile,freshDisplay)!=context", native)
        self.assertIn("preference==0 && freshDisplay.active==LldvFormat::Auto", native)
        self.assertIn("active-lldv-use-kodi", native)
        conditions = (TREE / "xbmc/settings/SettingConditions.cpp").read_text()
        self.assertIn("inPlayback ? DVBRIDGE::FrameOutputSettings() : DVBRIDGE::DefaultOutputSettings()", conditions)
        self.assertIn("GetDVOutputCapabilities(nullptr, preferences, true)", conditions)


if __name__ == "__main__":
    unittest.main()
