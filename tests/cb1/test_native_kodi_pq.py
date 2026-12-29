"""Exercise native Kodi Default static-PQ receipts with a simulated connector."""
from test_ai_reentry import execute
from test_native_video_source import TREE, body
import unittest

class NativePQDefaults(unittest.TestCase):
    def test_source_switch_roundtrip_and_transport_refusals(self):
        gbm=TREE/'xbmc/windowing/gbm'
        code=(gbm/'WinSystemGbmGLESContext.cpp').read_text()
        header=(gbm/'WinSystemGbmGLESContext.h').read_text()
        choices=(TREE/'xbmc/cores/VideoPlayer/CB1ToneCurveChoices.h').read_text()
        src=(TREE/'xbmc/cores/VideoSourceSideData.h').read_text()
        capture=(TREE/'xbmc/cores/VideoSourceSideData.cpp').read_text()
        execute(r"""
#include <cassert>
#include <chrono>
#include <memory>
#include <optional>
#include <string>
#include <cstdint>
#include <string_view>
#include <map>
namespace KODI::UTILS {enum class Eotf {TRADITIONAL_SDR,PQ,HLG};}
using Eotf=KODI::UTILS::Eotf;
namespace CB1::ToneCurves {
enum class CurveCircuit {SdrDefault,Hdr10Native,HlgNative,Hdr10PlusKodiDefault,DvKodiDefault,Hdr10PlusNative};
bool IsKodiDefaultPQ(CurveCircuit circuit) ISKODI
}
using Circuit=CB1::ToneCurves::CurveCircuit;
struct Conf {unsigned dv_profile,dv_bl_signal_compatibility_id,bl_present_flag;};
struct Source {
  std::string m_config;bool m_hdr10Base{},dv{},primary{},plus{},base{};int m_rejected{};
  bool HDR10BaseIsPrimary()const{return base;}
  bool HasDolbyVision()const{return dv;} bool HDR10PlusIsPrimary()const{return primary;}
  bool HDR10Plus()const{return plus;}bool StaticPQBase(bool dolby) const SOURCE
  static bool Compatible(const Conf& config) CLASSIFY
};
struct Connector {
  uint32_t id=1;uint64_t edid=17,epoch=9;std::string type="HDMI-A";bool connected=true;
  std::map<std::string,uint64_t> live{{"DVBRIDGE_HDR10_DEEP_COLOR",1},{"CB1_LLDV_FORMAT",0}};
  const uint32_t* GetConnectorId()const{return &id;}
  uint64_t VideoEpoch()const{return epoch;}
  auto GetPropertyValue(std::string_view)const{return std::optional<uint64_t>{edid};}
  bool SupportsProperty(const char* s)const{return live.contains(s);}
  std::optional<uint64_t> ReadPropertyValue(const char* s)const{
    return live.contains(s)?std::optional{live.at(s)}:std::nullopt;}
  bool IsConnected()const{return connected;}std::string GetType()const{return type;}
};
struct DRM {virtual ~DRM()=default; Connector connector; Connector* GetConnector(){return &connector;}};
struct CDRMAtomic : DRM {
  enum class HDR10PlusClear {Unconfirmed,Atomic,Driver};
  bool idle=true;bool StaticHDR10PlusIdle() const{return idle;} HDR10PlusClear proof=HDR10PlusClear::Atomic;int probes{};
  HDR10PlusClear GetHDR10PlusClear(){++probes;return proof;}
};
struct W {
  std::shared_ptr<CDRMAtomic> d=std::make_shared<CDRMAtomic>();std::shared_ptr<DRM> m_DRM=d;
  std::shared_ptr<Source> m_videoSourceSideData=std::make_shared<Source>();
  Eotf signal=Eotf::PQ;unsigned bits=10;bool staticBlob=true;
  struct{bool captured{};bool Captured()const{return captured;}}m_dvState;
  bool m_dvOrdinaryFrame{},m_hdrConversion{},m_dvActivating{};
  Eotf GetEotf()const{return signal;}unsigned GetOutputBitDepth()const{return bits;}
  bool NativePQBlobCommitted(const Connector&)const{return staticBlob;}
  struct {bool packet{};} m_plusTap;
  struct NativeCurveFrame FRAME;
  struct NativeKodiPQReceipt RECEIPT;
  std::optional<NativeCurveFrame> m_nativeCurveDraw;
  NativeKodiPQReceipt m_nativeKodiPQ{};
  bool NativeKodiPQReady(uint64_t generation,Circuit circuit)const READY
  int ReadNativeKodiPQReason()const REASON
  void RecordNativeKodiPQ(NativeCurveFrame& frame) RECORD
  bool NativeCurveSignalMatches()const SIGNAL
};
int main(){
 W w;
 for(auto c : {Circuit::Hdr10PlusKodiDefault,Circuit::DvKodiDefault}){
   const bool dv=c==Circuit::DvKodiDefault;
   *w.m_videoSourceSideData={};auto &s=*w.m_videoSourceSideData;
   s.dv=dv;s.plus=!dv;s.m_hdr10Base=dv;s.m_config=dv?"P8.1":"";
   w.m_nativeKodiPQ={};w.d->proof=CDRMAtomic::HDR10PlusClear::Atomic;
   auto draw=[&](uint64_t generation,uint64_t id) -> W::NativeCurveFrame& {
     w.m_nativeCurveDraw=W::NativeCurveFrame{generation,7,11,id,id?3u:0u,"",c,id!=0,true};
     return *w.m_nativeCurveDraw;
   };
   auto &first=draw(57,90);assert(!w.NativeCurveSignalMatches());
   first=draw(57,0);assert(w.NativeCurveSignalMatches());w.RecordNativeKodiPQ(first);
   assert(w.NativeKodiPQReady(57,c) && !first.reason);
   w.d->idle=false;draw(57,90);assert(!w.NativeCurveSignalMatches());w.d->idle=true;
   const int n=w.d->probes;
   for(auto id:{0,90,0}) { auto &f=draw(57,id);assert(w.NativeCurveSignalMatches());w.RecordNativeKodiPQ(f);
       assert(!f.reason && f.curveAvailable); } // None / B / None on same paused source serial.
   assert(w.d->probes==n); // no DRM read per frame
   draw(58,90);assert(!w.NativeCurveSignalMatches()); // seek replaced source epoch
   auto &a=draw(58,0);w.RecordNativeKodiPQ(a);assert(w.NativeKodiPQReady(58,c));
   ++w.d->connector.id;draw(58,90);assert(!w.NativeCurveSignalMatches());--w.d->connector.id;
   ++w.d->connector.edid;assert(w.NativeCurveSignalMatches()); // Same video, new DRM blob.
   ++w.d->connector.epoch;assert(!w.NativeCurveSignalMatches());--w.d->connector.epoch;
   for(auto e:{Eotf::HLG,Eotf::TRADITIONAL_SDR}){
     w.signal=e;draw(58,90);assert(!w.NativeCurveSignalMatches());
     auto& plain=draw(58,0);assert(w.NativeCurveSignalMatches());w.RecordNativeKodiPQ(plain);
     assert(plain.reason==42638 && !plain.curveAvailable);
   }
   w.signal=Eotf::PQ;w.m_dvState.captured=true;auto& during=draw(59,0);w.RecordNativeKodiPQ(during);
   assert(during.reason==42640);w.m_dvState.captured=false;
   w.d->proof=CDRMAtomic::HDR10PlusClear::Unconfirmed;auto& uncleared=draw(60,0);w.RecordNativeKodiPQ(uncleared);
   assert(uncleared.reason==42640 && !uncleared.curveAvailable && !w.NativeKodiPQReady(60,c));
   w.d->proof=CDRMAtomic::HDR10PlusClear::Atomic;
   w.d->connector.live.erase("DVBRIDGE_HDR10_DEEP_COLOR");
   auto& native=draw(61,0);w.RecordNativeKodiPQ(native);assert(!native.reason); // N100, no optional BPC property.
   w.d->connector.live["DVBRIDGE_HDR10_DEEP_COLOR"]=0;
   auto& unlocked=draw(62,0);w.RecordNativeKodiPQ(unlocked);assert(!unlocked.reason); // A disabled force is not 8 bpc.
   w.bits=8;auto& shallowFb=draw(63,0);w.RecordNativeKodiPQ(shallowFb);assert(shallowFb.reason==42638);w.bits=10;
   for (auto bpc:{0,8,10,12}) {
     w.d->connector.live["CB1_OUTPUT_BPC"]=bpc;
     auto& reported=draw(70+bpc,0);w.RecordNativeKodiPQ(reported);
     assert(reported.reason==(bpc<10?42641:0));
   }
   w.d->connector.live["CB1_OUTPUT_BPC"]=12;w.staticBlob=false;
   auto& stale=draw(62,0);w.RecordNativeKodiPQ(stale);assert(stale.reason==42638);w.staticBlob=true;
   w.d->connector.live["CB1_LLDV_FORMAT"]=2;
   auto& lldv=draw(63,0);w.RecordNativeKodiPQ(lldv);assert(lldv.reason==42640);
   w.d->connector.live["CB1_LLDV_FORMAT"]=0;w.d->connector.type="DP";
   auto& bridge=draw(64,0);w.RecordNativeKodiPQ(bridge);assert(bridge.reason==42640);
   w.d->connector.type="HDMI-A";w.d->proof=CDRMAtomic::HDR10PlusClear::Driver;
   auto& recovered=draw(65,0);w.RecordNativeKodiPQ(recovered);assert(!recovered.reason);
   w.d->connector.live.erase("CB1_OUTPUT_BPC");w.d->connector.live["DVBRIDGE_HDR10_DEEP_COLOR"]=1;
   // A carried RPU has no authority over a separately classified HDR10+ primary.
   s.dv=true;s.primary=false;s.m_hdr10Base=false;s.m_config.clear();
   auto& raw=draw(66,0);w.RecordNativeKodiPQ(raw);
   assert((raw.reason==0)==!dv && raw.curveAvailable==!dv);
   s.m_rejected=1;assert(!s.StaticPQBase(dv));s.m_rejected=0;
   s.base=true;s.m_config="P10";
   assert(s.StaticPQBase(false) && !s.StaticPQBase(true));
   s.base=false;
   s.primary=!dv;s.m_config="P5";
   auto& bad=draw(66,0);w.RecordNativeKodiPQ(bad);assert(bad.reason==42639 && !bad.curveAvailable);
 }
 for(unsigned profile=0;profile<=9;profile++)for(unsigned compatibility=0;compatibility<=7;compatibility++)
   for(unsigned bl=0;bl<=1;bl++) assert(Source::Compatible({profile,compatibility,bl})==
      (bl&&((profile==7&&compatibility==6)||(profile==8&&compatibility==1))));
}
""".replace(' ISKODI',' '+body(choices,'inline constexpr bool IsKodiDefaultPQ('))
   .replace(' SOURCE',' '+body(src,'bool StaticPQBase(bool dolby)'))
   .replace(' CLASSIFY',' '+body(capture,'bool VideoSourceSideData::HDR10CompatibleDolbyBase('))
   .replace(' FRAME',' '+body(header,'struct NativeCurveFrame'))
   .replace(' RECEIPT',' '+body(header,'struct NativeKodiPQReceipt'))
   .replace(' READY',' '+body(code,'bool CWinSystemGbmGLESContext::NativeKodiPQReady('))
   .replace(' REASON',' '+body(code,'int CWinSystemGbmGLESContext::ReadNativeKodiPQReason('))
   .replace(' RECORD',' '+body(code,'void CWinSystemGbmGLESContext::RecordNativeKodiPQ('))
   .replace(' SIGNAL',' '+body(code,'bool CWinSystemGbmGLESContext::NativeCurveSignalMatches(')))
