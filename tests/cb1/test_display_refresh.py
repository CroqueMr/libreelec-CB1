"""Display capability refresh follows the current connector EDID."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class DisplayRefreshTests(unittest.TestCase):
    def test_playback_refreshes_the_sink_before_starting_the_input_worker(self):
        source = (TREE / 'xbmc/cores/VideoPlayer/VideoPlayer.cpp').read_text()
        opening = body(source, 'bool CVideoPlayer::OpenFile(')
        input_stream = body(source, 'bool CVideoPlayer::OpenInputStream(')
        self.assertIn('RefreshDisplayInfoForVideo()', opening)
        self.assertLess(opening.index('RefreshDisplayInfoForVideo()'), opening.index('IsRunning()'))
        self.assertNotIn('RefreshDisplayInfoForVideo()', input_stream)

    def test_live_edid_lookup_does_not_force_another_hardware_probe(self):
        source=(TREE/'xbmc/windowing/gbm/drm/DRMConnector.cpp').read_text()
        method=body(source,'std::vector<uint8_t> CDRMConnector::GetEDID(')
        readback=body(source,'std::optional<CDRMConnector::OutputProperties> CDRMConnector::ReadOutputProperties(')
        program=r'''
#include <cassert>
#include <string_view>
#include <cstdint>
#include <memory>
#include <optional>
#include <vector>
constexpr int LOGDEBUG=0, DRM_MODE_CONNECTED=1, DRM_MODE_DISCONNECTED=2;
struct CLog {template<class... T> static void LogF(T&&...) {}};
struct drmModeConnector {uint32_t connector_id=7;int count_props=2;
 struct Mode {uint32_t clock;} available[2]={{148500},{594000}},*modes=available;
 int count_modes=2,connection=DRM_MODE_CONNECTED;
 uint32_t props[2]={19,42};uint64_t prop_values[2]={0,22};};
struct Blob {uint32_t length;void* data;};using drmModePropertyBlobPtr=Blob*;
static unsigned probes,queries,freed_connectors,freed_blobs;
static bool kernel_dv=true,query_fails,blob_fails;
static uint32_t blob_length=2;static bool null_data;
static uint8_t old_data[]={1,2},new_data[]={3,4};
static drmModeConnector live;
constexpr int DRM_MODE_OBJECT_CONNECTOR=1;
struct drmModeObjectProperties {uint32_t count_props=4;
 uint32_t props[4]={19,42,12,17};uint64_t prop_values[4]={2,22,123,4};} values;
static auto* drmModeObjectGetProperties(int,int,int){return &values;}
struct DrmModeObjectPropertiesDeleter {void operator()(drmModeObjectProperties*)const{}};
static Blob blob;
static drmModeConnector* drmModeGetConnector(int,uint32_t){
 ++probes;kernel_dv=false;live.prop_values[1]=0;return &live;
}
static drmModeConnector* drmModeGetConnectorCurrent(int,uint32_t){
 ++queries;return query_fails?nullptr:&live;
}
static void drmModeFreeConnector(drmModeConnector*){++freed_connectors;}
static Blob* drmModeGetPropertyBlob(int,uint64_t id){
 if(blob_fails)return nullptr;
 blob={blob_length,null_data?nullptr:id==11?old_data:new_data};return &blob;
}
static void drmModeFreePropertyBlob(Blob*){++freed_blobs;}
struct CDRMConnector {
 int m_fd=5;std::unique_ptr<drmModeConnector> m_connector=std::make_unique<drmModeConnector>();
 uint64_t observed=22;
 std::optional<uint64_t> ReadPropertyValue(const char*) const{return observed;}
 uint32_t GetId() const{return 7;}
 uint32_t GetPropertyId(std::string_view key) const {
  return key=="EDID"?42:key=="CRTC_ID"?19:key=="CB1_OUTPUT_STATE"?12:key=="CB1_HDR10_422"?17:0;
 }
 std::optional<uint64_t> GetPropertyEnumValue(const char*,const char*) const{return {};}
 const char* HDR10Property(uint64_t guard=0) const GUARD_NAME
 uint64_t EdidBlob() const {return observed;}
 struct OutputProperties{uint64_t signal{},hdr{},sdr{},wideSDR{};unsigned requestedColour{};};
 std::optional<OutputProperties> ReadOutputProperties(uint32_t crtcId) const READBACK
 std::vector<uint8_t> GetEDID(uint64_t* publishedBlob=nullptr,uint32_t* maxClock=nullptr)const METHOD
};
int main(){
 CDRMConnector c;
 uint32_t clock=0;
 uint64_t version=0;
 c.observed=11;
 assert(c.GetEDID(&version).empty() && version==UINT64_MAX && !probes);
 c.observed=22;
 assert((c.GetEDID(&version,&clock)==std::vector<uint8_t>{3,4}));
 assert(version==22 && clock==594000);
 assert(c.ReadOutputProperties(2)->hdr==4);
 assert(c.ReadOutputProperties(2)->signal==123 && !c.ReadOutputProperties(3));
 values.prop_values[1]=24;
 assert(!c.ReadOutputProperties(2));
 c.observed=24;
 assert(c.ReadOutputProperties(2)->signal==123);
 c.observed=values.prop_values[1]=0;
 assert(!c.ReadOutputProperties(2));
 c.observed=values.prop_values[1]=22;
 assert(!probes && queries==2 && kernel_dv);
 assert(freed_connectors==2 && freed_blobs==2);
 uint64_t published=~0ull;
 live.prop_values[1]=0;assert(c.GetEDID(&published).empty() && !published);
 assert(!probes && freed_connectors==3 && freed_blobs==2);
 live.count_props=0;live.prop_values[1]=22;
 assert(c.GetEDID(&published).empty() && published==UINT64_MAX);
 assert(freed_connectors==4 && freed_blobs==2);
 query_fails=true;assert(c.GetEDID(&published).empty() && published==UINT64_MAX);
 assert(freed_connectors==4 && freed_blobs==2);
 query_fails=false;live.count_props=2;blob_fails=true;assert(c.GetEDID(&published).empty() && published==UINT64_MAX);
 assert(freed_connectors==5 && freed_blobs==2 && !probes && kernel_dv);
 blob_fails=false;null_data=true;assert(c.GetEDID().empty());
 null_data=false;blob_length=0;assert(c.GetEDID().empty());
 blob_length=32769;assert(c.GetEDID().empty());
 assert(freed_connectors==8 && freed_blobs==5 && !probes && kernel_dv);
 live.connection=DRM_MODE_DISCONNECTED;
 blob_length=2;assert(c.GetEDID().empty());
 assert(freed_connectors==9 && freed_blobs==5 && !probes);
 live.connection=DRM_MODE_CONNECTED;
 assert((c.GetEDID()==std::vector<uint8_t>{3,4}));
 assert(c.m_connector->connector_id==7); // Native connector/mode ownership is untouched.
}
'''.replace('METHOD',method).replace('READBACK',readback).replace(
            'GUARD_NAME',body(source,'const char* CDRMConnector::HDR10Property('))
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'test.cpp').write_text(program)
            build=subprocess.run(['c++','-std=c++20','-fsanitize=address,undefined','-no-pie',
                str(root/'test.cpp'),'-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_actual_refresh_invalidates_and_reacquires_display_information(self):
        source = (TREE / 'xbmc/windowing/gbm/WinSystemGbm.cpp').read_text()
        self.assertIn('bool CWinSystemGbm::RefreshDisplayInfoForVideo()', source,
                      'video-start display refresh is missing')
        method = body(source, 'bool CWinSystemGbm::RefreshDisplayInfoForVideo()')
        model = body(source, 'std::string CWinSystemGbm::GetStudioDisplayModel(')
        program = r'''
#include <array>
#include <cassert>
#include <cstdint>
#include <memory>
#include <mutex>
#include <string>
#include <vector>
constexpr int LOGINFO=0, LOGDEBUG=1;
namespace DVBRIDGE {
template<class... T> void DiagnosticLog(T&&...) {}
uint64_t DiagnosticNowMs(){return 100;}
struct LldvDisplay {};
LldvDisplay ReadLldvDisplay(const uint8_t*,size_t) {return {};}
}
namespace UTILS {struct CDisplayInfo {
 int value;
 std::string Model() const {return std::to_string(value);}
 static std::unique_ptr<CDisplayInfo> Create(const std::vector<uint8_t>& bytes) {
  return bytes.empty() || bytes[0]==255 ? nullptr : std::make_unique<CDisplayInfo>(bytes[0]);
 }
};}
#include "windowing/gbm/TVLedEdidRecovery.h"
using KODI::WINDOWING::GBM::SameVideoSink;
struct Connector {
 std::vector<uint8_t> next; int reads{},errors{}; uint64_t publication=22;
 uint64_t actual{},epoch{};
 uint32_t clock=148500;
 void PublishEdid(uint64_t blob,uint64_t generation){actual=blob;epoch=generation;}
 std::vector<uint8_t> GetEDID(uint64_t* blob,uint32_t* maxClock) {*maxClock=clock; ++reads; if(errors){--errors; *blob=UINT64_MAX;return {};}
 *blob=next.empty()?0:publication; return next;}
 unsigned GetId() const {return 7;}
 unsigned id=7;
 unsigned* GetConnectorId() {return &id;}
 bool IsConnected() const {return true;}
};
struct DRM {Connector connector; Connector* GetConnector() {return &connector;}};
struct CWinSystemGbm {
 std::unique_ptr<DRM> m_DRM=std::make_unique<DRM>();
 std::unique_ptr<UTILS::CDisplayInfo> m_info=std::make_unique<UTILS::CDisplayInfo>(1);
 std::vector<uint8_t> m_displayEdid{1};
 mutable std::mutex m_lldvEdidMutex;
 uint32_t m_maxModeClock{};
 std::string m_lldvModel;
 DVBRIDGE::LldvDisplay m_lldvDisplay;
 uint32_t m_lldvEdidConnector{};
 uint64_t m_lldvEdidGeneration{};
 uint64_t m_publishedEdidBlob{};
 std::string m_currentModeId,m_tvLedEdidMode;
 struct {bool PublishedLoss(uint32_t,const std::vector<uint8_t>&,uint64_t){return false;}}
   m_tvLedEdidRecovery;
 std::array<unsigned,10> m_lldvRejectedTimings{};
 bool RefreshDisplayInfoForVideo() METHOD
 std::string GetStudioDisplayModel(uint32_t connector,uint64_t generation) const MODEL
};
int main() {
 CWinSystemGbm window;
 assert(window.RefreshDisplayInfoForVideo() && !window.m_info && window.m_displayEdid.empty());
 assert(!window.RefreshDisplayInfoForVideo());
 window.m_DRM->connector.next={255};
 assert(window.RefreshDisplayInfoForVideo() && !window.m_info);
 assert(!window.RefreshDisplayInfoForVideo());
 window.m_DRM->connector.next={1};
 assert(window.RefreshDisplayInfoForVideo() && window.m_info->value==1);
 const auto old=window.m_lldvEdidGeneration;
 assert(window.GetStudioDisplayModel(7,old)=="1");
 assert(window.GetStudioDisplayModel(8,old).empty());
 window.m_lldvRejectedTimings[1]=1;
 auto& port=window.m_DRM->connector;
 port.errors=1;
 port.publication=24;
 const auto before=port.reads;
 assert(!window.RefreshDisplayInfoForVideo());
 assert(port.reads==before+2 && window.m_publishedEdidBlob==24);
 assert(port.actual==24 && port.epoch==old);
 assert(window.m_lldvEdidGeneration==old && window.GetStudioDisplayModel(7,old)=="1");
 assert(!window.RefreshDisplayInfoForVideo() && window.m_lldvRejectedTimings[1]==1);
 window.m_DRM->connector.next={255};
 assert(window.RefreshDisplayInfoForVideo() && !window.m_info && !port.actual && !port.epoch);
 assert(window.m_lldvRejectedTimings[1]==0);
 window.m_DRM->connector.next={2};
 assert(window.RefreshDisplayInfoForVideo() && window.m_info->value==2);
 assert(window.GetStudioDisplayModel(7,old).empty());
 assert(window.GetStudioDisplayModel(7,window.m_lldvEdidGeneration)=="2");
 assert(window.m_displayEdid==std::vector<uint8_t>{2});
 const auto current=port.epoch;
 port.clock=594000;
 assert(window.RefreshDisplayInfoForVideo() && port.epoch==current+1);
 port.id=8;
 assert(window.RefreshDisplayInfoForVideo() && port.epoch==current+2);
 port.errors=2;
 assert(window.RefreshDisplayInfoForVideo() && !window.m_info && !port.actual);
 assert(window.m_publishedEdidBlob==UINT64_MAX);
 assert(window.RefreshDisplayInfoForVideo() && port.epoch==current+4);
 window.m_lldvRejectedTimings[0]=1;
 window.m_DRM.reset();
 assert(window.RefreshDisplayInfoForVideo() && !window.m_info && window.m_displayEdid.empty());
 assert(window.m_lldvEdidGeneration==current+5);
 assert(window.m_lldvRejectedTimings[0]==0);
}
'''.replace('METHOD', method).replace('MODEL', model)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            (root/'test.cpp').write_text(program)
            build=subprocess.run(['c++','-std=c++20','-I',str(TREE/'xbmc'),str(root/'test.cpp'),'-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)


if __name__=='__main__': unittest.main()
