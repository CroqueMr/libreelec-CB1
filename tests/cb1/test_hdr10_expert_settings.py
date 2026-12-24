# SPDX-License-Identifier: MIT
"""Exercise the shared TV profile migration and rendering policies."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from test_native_video_source import body

TREE=Path(os.environ.get('KODI_NATIVE_SOURCE_TREE','/unavailable'))
REPO=Path(__file__).resolve().parents[2]

@unittest.skipUnless(os.environ.get('KODI_NATIVE_SOURCE_TREE'),'Set matched Kodi source tree')
class ExpertSettings(unittest.TestCase):
    def test_legacy_calibration_migrates_once_to_shared_profile(self):
        owner=(TREE/'xbmc/settings/Settings.cpp').read_text()
        code=body(owner,'bool CSettings::Load(const TiXmlElement* root, bool& updated)')
        migrate=body(owner,'void MigrateTVProfile(')
        program=r'''
#include <tinyxml.h>
#include <charconv>
#include <cmath>
#include <limits>
#include <cassert>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#define HAVE_DVBRIDGE
struct CSettingsBase {
 inline static std::map<std::string,std::string> values;
 static bool LoadValuesFromXml(const TiXmlElement* root,bool&){
  values.clear();for(auto* e=root->FirstChildElement("setting");e;e=e->NextSiblingElement("setting"))
   values[e->Attribute("id")]=e->GetText();return true;
 }
};
struct Settings:CSettingsBase {
 static void MigrateTVProfile(const TiXmlElement& root,std::unique_ptr<TiXmlElement>& migrated) MIGRATE
 static void MigrateUpscaling(const TiXmlElement&,std::unique_ptr<TiXmlElement>&){}
 bool Load(const TiXmlNode*){return true;}
 bool Load(const TiXmlElement* root,bool& updated) BODY
};
int main(){
 const auto load=[](std::string xml){
  xml="<settings><setting id='dvbridge.processingtweaks'>false</setting>"+xml+"</settings>";
  TiXmlDocument doc;doc.Parse(xml.c_str());assert(!doc.Error());
  TiXmlPrinter before;doc.Accept(&before);
  Settings settings;bool updated=false;assert(settings.Load(doc.RootElement(),updated));
  TiXmlPrinter after;doc.Accept(&after);assert(std::string(before.CStr())==after.CStr());
  assert(settings.values["dvbridge.processingtweaks"]=="false");
  return settings.values;
 };
 const std::string oldTv="<setting id='dvbridge.tvpeak'>1234.5</setting>"
    "<setting id='dvbridge.tvgamut'>3</setting><setting id='dvbridge.tvpanel'>2</setting>";
 const std::string oldExpert="<setting id='dvbridge.expertpeak'>900.1</setting>"
    "<setting id='dvbridge.expertgamut'>1</setting><setting id='dvbridge.expertblack'>3</setting>"
    "<setting id='dvbridge.expertblackcustom'>0.0042</setting>";
 auto stored=load(oldTv);
 assert(stored["dvbridge.displaytargetpeak"]=="1234.5");
 assert(stored["dvbridge.displaytargetblack"]=="0.005");
 assert(stored["dvbridge.displaytargetgamut"]=="3");
 assert(stored["dvbridge.displaytargetlldv"]=="false");
 stored=load(oldTv+oldExpert);
 assert(stored["dvbridge.displaytargetpeak"]=="900.1");
 assert(stored["dvbridge.displaytargetblack"]=="0.0042");
 assert(stored["dvbridge.displaytargetgamut"]=="1");
 assert(stored["dvbridge.displaytargetlldv"]=="false");
 stored=load(oldTv+"<setting id='dvbridge.expertpeak'>broken</setting>");
 assert(stored["dvbridge.displaytargetpeak"]=="1234.5");
 assert(stored["dvbridge.displaytargetlldv"]=="false");
 stored=load(oldTv+oldExpert+
   "<setting id='dvbridge.displaytargetpeak'>325.125</setting>"
   "<setting id='dvbridge.displaytargetblack'>0.015</setting>"
   "<setting id='dvbridge.displaytargetgamut'>2</setting>");
 assert(stored["dvbridge.displaytargetpeak"]=="325.125");
 assert(stored["dvbridge.displaytargetblack"]=="0.015");
 assert(stored["dvbridge.displaytargetgamut"]=="2");
 assert(stored["dvbridge.displaytargetlldv"]=="true");
 assert(stored["dvbridge.tvprofilemigrated"]=="true");
 // Keep the user's cleared or edited profile on subsequent starts.
 stored=load(oldTv+oldExpert+
   "<setting id='dvbridge.tvprofilemigrated'>true</setting>"
   "<setting id='dvbridge.displaytargetpeak'>0</setting>"
   "<setting id='dvbridge.displaytargetlldv'>false</setting>");
 assert(stored["dvbridge.displaytargetpeak"]=="0");
 assert(stored["dvbridge.displaytargetlldv"]=="false");
 stored=load("<setting id='dvbridge.tvpeak'>25</setting>");
 assert(stored["dvbridge.displaytargetpeak"]=="25");
 assert(stored["dvbridge.displaytargetlldv"]=="false");
 stored=load("<setting id='dvbridge.tvpeak' default='true'>1000</setting>");
 assert(!stored.contains("dvbridge.displaytargetpeak"));
}
'''.replace('BODY',code).replace('MIGRATE',migrate)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'test.cpp').write_text(program)
            result=subprocess.run(['c++','-std=c++20',str(root/'test.cpp'),'-ltinyxml',
                                   '-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_snapshot_admission_and_shared_profile(self):
        header=(TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h').read_text()
        header='\n'.join(v for v in header.splitlines() if not v.startswith('#include'))
        program=r'''
#include <array>
#include <atomic>
#include <bit>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include "cores/VideoPlayer/CB1LegacyCircuits.h"
#include "utils/SDROutputGamut.h"
#include "dvbridge_policy.h"
#include "cb1_cmv40.h"
#define HAVE_DVBRIDGE
struct Settings {
 std::map<std::string,int> ints;
 std::map<std::string,double> numbers;
 int GetInt(const char* k){return ints[k];}
 double GetNumber(const char* k){return numbers[k];}
 bool GetBool(const char* k){return ints[k];}
 bool SetBool(const char* k,bool v){ints[k]=v;return true;}
 bool SetInt(const char* k,int v){ints[k]=v;return true;}
 bool SetNumber(const char* k,double v){numbers[k]=v;return true;}
};
auto stored=std::make_shared<Settings>();
struct Component {auto GetSettings(){return stored;}} component;
struct CServiceBroker {static auto& GetDataCacheCore(){struct Cache{uint64_t GetVideoProcessingGeneration(){return 0;}};static Cache cache;return cache;}
static auto GetSettingsComponent(){return &component;}};
namespace DVBRIDGE {uint64_t NextRevision(){static uint64_t n=1;return ++n;}}
#include "cores/VideoPlayer/DVDCodecs/Video/DVOutputTransport.h"
#include "utils/DVBridgeLldv.h"
#include "cores/VideoPlayer/CB1StudioLiveEdit.h"
HEADER
int main(){
 using namespace DVBRIDGE;
 stored->ints["dvbridge.legacycircuits"]=1;
 stored->ints["dvbridge.outputmode"]=1;stored->ints["dvbridge.hdr10method"]=1;
 stored->ints["dvbridge.displaytargetgamut"]=2;stored->numbers["dvbridge.displaytargetpeak"]=1234.5;
 stored->numbers["dvbridge.displaytargetblack"]=.0042;
 stored->numbers["dvbridge.curvehdrpeak"]=700;
 stored->numbers["dvbridge.tvpeak"]=500;stored->numbers["dvbridge.expertpeak"]=800;
 auto p=FrameOutputSettings();
 assert(p.ExpertProfileValid() && p.ProfileValid());
 assert(p.ProfileValid(DVBRIDGE_MODE_HDR10_EXPERT));
 assert(p.peak==1234.5 && p.expertPeak==1234.5 && p.gamut==p.expertGamut);
 assert(!p.ManualLldvTarget().Valid());
 assert(p.CMv40Options(DVBRIDGE_MODE_HDR10_EXPERT).tv_peak==1234.5);
 auto policy=p.Policy();assert(policy.tv.peak_nits==1234.5 && policy.tv.gamut==DVBRIDGE_GAMUT_P3_D65);
 assert(policy.expert_black_nits==.0042 && policy.mode==DVBRIDGE_MODE_HDR10_EXPERT);
 assert(p.curveHdrPeak==700);
 stored->ints["dvbridge.displaytargetlldv"]=1;
 auto manual=FrameOutputSettings();
 assert(manual.ManualLldvTarget().Valid() && manual.ManualLldvTarget().peak==1234.5);
 stored->ints["dvbridge.hdr10method"]=0;
 assert(FrameOutputSettings().Policy().tv.peak_nits==0);
 stored->ints["dvbridge.outputmode"]=0;
 assert(FrameOutputSettings().Policy().tv.peak_nits==0);
 stored->numbers["dvbridge.displaytargetpeak"]=25;
 p=FrameOutputSettings();
 assert(p.ProfileValid() && !p.ExpertProfileValid() && !p.ManualLldvTarget().Valid());
 stored->numbers["dvbridge.displaytargetpeak"]=2000;
 stored->ints["dvbridge.hdr10source"]=2;
 auto ai=FrameOutputSettings().HDR10Policy();
 assert(ai.mode==DVBRIDGE_MODE_ENHANCED_DV && ai.tv.peak_nits==2000);
 stored->numbers["dvbridge.displaytargetpeak"]=0;
 p=FrameOutputSettings();
 assert(!p.ProfileValid() && !p.ExpertProfileValid() && !p.ManualLldvTarget().Valid());
 assert(p.peak==0 && p.expertPeak==0);
}
'''.replace('HEADER',header)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'test.cpp').write_text(program)
            result=subprocess.run(['c++','-std=c++20','-I'+str(Path(os.environ.get('CB1_TEST_ENGINE', str(REPO/'CB1')))/'src'),'-I'+str(TREE/'xbmc'),str(root/'test.cpp'),
                                   '-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_decimal_controls_are_only_in_the_shared_dialog(self):
        settings=ET.parse(TREE/'system/settings/settings.xml')
        for key in ('dvbridge.expertpeak','dvbridge.expertblackcustom','dvbridge.displaytargetpeak',
                    'dvbridge.displaytargetblack'):
            node=settings.find(f".//setting[@id='{key}']")
            self.assertEqual(node.findtext('visible'),'false')
        source=(TREE/'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        self.assertIn('edit(peak, 43880, 1, 10000)',source)
        self.assertIn('edit(black, 43881, 0, .5)',source)
        self.assertIn('ShowDisplayTarget(*dialog, snapshot);',source)

if __name__=='__main__':unittest.main()
