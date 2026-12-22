#include <cassert>
#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <vector>
#include "windowing/gbm/SDROutputGamut.h"
using KODI::WINDOWING::GBM::SDR_BT2020_DEEP_COLOR;
using KODI::WINDOWING::GBM::SDR_HDMI_FORMAT;
using KODI::WINDOWING::GBM::SDRHDMIAMDGuard;
using KODI::WINDOWING::GBM::SDRHDMIColorFormatName;
using KODI::WINDOWING::GBM::SDRHDMIExactDepth;
using KODI::WINDOWING::GBM::SDRHDMIYcbcr;
inline constexpr int DVBRIDGE_GAMUT_BT2020=3;
struct CDRMPropertyBlob {
 CDRMPropertyBlob()=default;CDRMPropertyBlob(int,void*,int){}
 bool IsValid() const {return true;}uint64_t Get() const {return 1;}
};
struct CDRMObject {
 std::map<std::string,uint64_t> cache;
 std::map<std::string,std::map<std::string,uint64_t>> enums;
 std::optional<uint64_t> GetPropertyValue(const char* name) const {
  auto it=cache.find(name);if(it==cache.end())return {};return it->second;}
 std::optional<bool> IsPropertyImmutable(const char*) const {return false;}
 std::optional<uint64_t> GetPropertyEnumValue(const char* name,const char* label) const {
  auto p=enums.find(name);if(p==enums.end())return {};auto it=p->second.find(label);
  if(it==p->second.end())return {};return it->second;}
};
struct CDRMConnector:CDRMObject {
 std::string type="HDMI-A";
 std::string GetType() const{return type;}
 bool SupportsProperty(const char* name) const{return cache.contains(name);}
};
enum class ColorRange {AUTO, FULL, LIMITED};
inline constexpr int QUIRK_AMD_HDR10_HDMI_AUTO_FORMAT = 4;
struct CDRMUtils {virtual ~CDRMUtils()=default;};
struct CDRMAtomic : CDRMUtils {
 CDRMConnector connector;std::map<std::string,uint64_t> pending;bool addSuccess=true;
 CDRMConnector* GetConnector(){return &connector;}
 std::optional<uint64_t> GuiHDRBaseline(const CDRMObject*,std::string_view)const{return {};}
 int GetFileDescriptor(){return 1;}
 bool amd=false;
 bool HasQuirk(int quirk) const{return amd && quirk==QUIRK_AMD_HDR10_HDMI_AUTO_FORMAT;}
 bool pendingPage=false;bool HasPendingCB1Page() const{return pendingPage;}
 bool AddProperty(CDRMObject*,const char* name,uint64_t value){
  if(!addSuccess)return false;pending[name]=value;return true;}
 void Commit(bool accepted){if(accepted)for(auto [n,v]:pending)connector.cache[n]=v;pending.clear();}
};
struct Blob {void* data=nullptr;int length=0;};
Blob* drmModeGetPropertyBlob(int,uint64_t){return nullptr;}void drmModeFreePropertyBlob(Blob*){}
// NATIVE_DECLARATION
// NATIVE_METHODS
struct CWinSystemGbmGLESContext {
 std::shared_ptr<CDRMUtils> m_DRM=std::make_shared<CDRMAtomic>();
 CDVBridgeState m_dvState,m_cb1ConnectorState;
 struct{struct{struct{int gamut=1;}sdr;}policy;unsigned hdr10Reference42212=0;bool hdr10Reference44412{};}m_dvSelection;
 unsigned exactSdrDepth=0;
 unsigned SDRHDMIOutputFormat(bool = false) const {return exactSdrDepth;}
 uint64_t NativeSDRHDMIFormatGuard(unsigned) const {return 0;}
 bool SDRBT2020DeepColorSupported() const {
  const auto drm=std::dynamic_pointer_cast<CDRMAtomic>(m_DRM);
  return drm->connector.SupportsProperty(SDR_BT2020_DEEP_COLOR);
 }
 std::optional<uint64_t> SDRBT2020MaxBpc()const{return 10;}
 bool m_convertedSDRYuv422=false,wideYuv422=false;
 std::optional<uint64_t> ConvertedSDRBT2020Yuv422()const{return wideYuv422?std::optional<uint64_t>{3}:std::nullopt;}
 uint64_t GetEffectiveMaxBpc(std::optional<uint64_t> restored)const{return restored.value_or(8);}
 bool m_dvStopPending=false;
 bool m_cb1RestoringPreferences=false,m_hdrConversion=false,m_sdrConversion=false,m_dvOrdinaryFrame=false,m_dvEndPending=false;
 bool pendingRestore=false,m_dvOutputSurface=false,pendingSurface=false;
 bool requestedLimited=false,ordinaryLimited=false;int deferred=0,colorSpaceRefreshes=0;
 std::shared_ptr<void> m_nativeDVProperties;
 std::optional<bool> m_cb1LimitedRange,m_cb1OrdinaryLimitedRange;
 std::optional<uint64_t> m_cb1BroadcastRange,m_hdr10AutoColorFormat;
 bool HasPendingDVBridgeRestore() const {return pendingRestore;}
 bool HasPendingDVOutputSurface() const {return pendingSurface;}
 bool automaticRange=false;
 ColorRange GetColorRange() const {
  return requestedLimited ? ColorRange::LIMITED : automaticRange ? ColorRange::AUTO : ColorRange::FULL;
 }
 bool OrdinaryShaderLimitedColor(){return ordinaryLimited;}
 std::optional<uint64_t> DefaultMaxBpc() const{return 12;}
 void DeferConnectorPreferences(){++deferred;}
 void ApplyColorspace(){++colorSpaceRefreshes;}
 void SetHDR(std::nullptr_t){assert(false);}
 bool CaptureCB1ConnectorPreferences();bool StageCB1ConnectorPreferences(bool);
 bool StageTransportPreferences();bool ConnectorPreferencesAllowed() const;
 bool GuiDolbyOwnsOutput()const{return false;}
 bool GuiDolbyLimited()const{return false;}
 std::optional<bool> TransportLimitedColor() const;
 std::optional<uint64_t> RestoredConnectorProperty(const char*) const;
 void CompleteCB1ConnectorRestore();
};
// NATIVE_CONTROLLER
int main(){
 CDRMAtomic drm;drm.connector.cache={{"Broadcast RGB",2},{"color format",3},{"max bpc",8}};
 drm.connector.enums={{"Broadcast RGB",{{"Full",1},{"Limited 16:235",2}}},
                      {"color format",{{"AUTO",0},{"RGB",1},{"YUV 4:2:2",3}}}};
 CDVBridgeState state;assert(state.CaptureColorPreferences(drm,12));
 assert(state.Before("Broadcast RGB")==2 && state.Before("color format")==3);
 assert(state.Stage(drm,false));
 assert(drm.pending.at("Broadcast RGB")==1 && drm.pending.at("color format")==1 && drm.pending.at("max bpc")==12);
 drm.Commit(false);assert(drm.connector.cache.at("color format")==3 && state.Captured());
 assert(state.Stage(drm,false));drm.Commit(true);
 assert(drm.connector.cache.at("color format")==1 && state.Before("color format")==3);
 assert(state.CaptureColorPreferences(drm,10)); // an active route change retains original before-values
 assert(state.Stage(drm,true));
 assert(drm.pending.at("Broadcast RGB")==2 && drm.pending.at("color format")==3 && drm.pending.at("max bpc")==8);
 drm.Commit(false);assert(state.Captured() && drm.connector.cache.at("color format")==1);
 assert(state.Stage(drm,true));drm.Commit(true);state.Restored();
 assert(!state.Captured() && drm.connector.cache.at("color format")==3);
 // Wide SDR must stage both its ceiling and guard, and restore them together.
 CDRMAtomic wide;wide.connector.cache["max bpc"]=8;wide.connector.cache[SDR_BT2020_DEEP_COLOR]=0;
 assert(state.CaptureColorPreferences(wide,8));
 assert(state.Stage(wide,false,{}, {},10));
 assert(wide.pending.at("max bpc")==10 && wide.pending.at(SDR_BT2020_DEEP_COLOR)==1);
 wide.Commit(true);assert(state.Stage(wide,true));
 assert(wide.pending.at("max bpc")==8 && wide.pending.at(SDR_BT2020_DEEP_COLOR)==0);
 state.Restored();wide.Commit(true);
 // A transport captured on wide SDR must remember its ownership for depth
 // admission, while the ordinary restore must never reactivate the guard.
 wide.connector.cache["max bpc"]=10;wide.connector.cache[SDR_BT2020_DEEP_COLOR]=1;
 assert(state.CaptureColorPreferences(wide,8));
 assert(state.Before(SDR_BT2020_DEEP_COLOR)==1);
 assert(state.Stage(wide,true));
 assert(wide.pending.at("max bpc")==8 && wide.pending.at(SDR_BT2020_DEEP_COLOR)==0);
 state.Restored();wide.Commit(true);wide.connector.cache.erase(SDR_BT2020_DEEP_COLOR);
 assert(state.CaptureColorPreferences(wide,8) && !state.Stage(wide,false,{}, {},10));
 assert(wide.pending.empty());state.Restored();
 CDRMAtomic other;assert(!state.Stage(other,true));
 CDRMAtomic absent;assert(state.CaptureColorPreferences(absent,{}));
 assert(!state.Captured() && absent.pending.empty());
 CDRMAtomic unsupported;unsupported.connector.cache["color format"]=3;
 assert(!state.CaptureColorPreferences(unsupported,{}));assert(!state.Captured());
 CDRMAtomic missingFormat;missingFormat.connector.cache={{"Broadcast RGB",2},{"max bpc",10}};
 missingFormat.connector.enums={{"Broadcast RGB",{{"Full",1}}}};
 assert(state.CaptureColorPreferences(missingFormat,12));assert(state.Stage(missingFormat,false));
 assert(missingFormat.pending.size()==2 && missingFormat.pending.at("max bpc")==12);
 state.Restored();
 CWinSystemGbmGLESContext w;auto output=std::dynamic_pointer_cast<CDRMAtomic>(w.m_DRM);
 output->connector=drm.connector; // original accepted YUV, Limited, 8bpc
 w.requestedLimited=true;w.ordinaryLimited=false;
 assert(w.CaptureCB1ConnectorPreferences() && !w.ConnectorPreferencesAllowed());
 w.requestedLimited=false;w.ordinaryLimited=true;
 assert(w.CaptureCB1ConnectorPreferences());assert(w.TransportLimitedColor()==true);
 assert(w.StageCB1ConnectorPreferences(false));assert(output->pending.at("max bpc")==12);
 w.m_sdrConversion=true;
 assert(w.TransportLimitedColor()==false); // The driver compresses full-range rendered pixels.
 assert(w.StageCB1ConnectorPreferences(false) && output->pending.at("Broadcast RGB")==2);
 assert(w.StageCB1ConnectorPreferences(true) && output->pending.at("Broadcast RGB")==2);
 assert(w.StageCB1ConnectorPreferences(false));
 w.m_sdrConversion=false;
 assert(w.TransportLimitedColor()==true);
 assert(w.StageCB1ConnectorPreferences(false) && output->pending.at("Broadcast RGB")==1);
 assert(w.m_dvState.CaptureColorPreferences(*output,8));assert(w.m_dvState.Stage(*output,false));
 assert(output->pending.at("max bpc")==8);assert(w.StageTransportPreferences());
 assert(output->pending.at("max bpc")==8); // native DV owner wins over baseline 12bpc
 w.m_hdrConversion=true;assert(w.StageTransportPreferences());assert(output->pending.at("max bpc")==12);
 assert(output->pending.at("color format")==1); // Other DRM drivers retain RGB.
 assert(w.StageCB1ConnectorPreferences(true));
 assert(w.TransportLimitedColor()==false && w.RestoredConnectorProperty("color format")==3);
 assert(w.StageTransportPreferences() && w.colorSpaceRefreshes==1);
 output->Commit(false);assert(w.m_cb1ConnectorState.Captured());
 assert(w.StageCB1ConnectorPreferences(true));output->Commit(true);w.CompleteCB1ConnectorRestore();
 assert(!w.m_cb1ConnectorState.Captured() && !w.m_cb1LimitedRange && !w.m_cb1OrdinaryLimitedRange);
 assert(!w.m_cb1BroadcastRange && !w.m_hdr10AutoColorFormat);
 for (auto range : {ColorRange::AUTO,ColorRange::FULL,ColorRange::LIMITED}) {
  const bool limited=range==ColorRange::LIMITED;
  for (int device : {0,1,2,3,4,5,6}) {
   CWinSystemGbmGLESContext hdr;
   auto native=std::dynamic_pointer_cast<CDRMAtomic>(hdr.m_DRM);
   native->amd=device!=1;
   native->connector=drm.connector;
   native->connector.type=device==2 || device==6 ? "DP" : "HDMI-A";
   if (device!=3 && device!=6) native->connector.cache["DVBRIDGE_HDR10_DEEP_COLOR"]=0;
   if (device==4) native->connector.enums["color format"].erase("AUTO");
   if (device==5) native->connector.cache.erase("Broadcast RGB");
   native->connector.enums["Broadcast RGB"]["Automatic"]=0;
   hdr.requestedLimited=limited;
   hdr.automaticRange=range==ColorRange::AUTO;
   assert(hdr.CaptureCB1ConnectorPreferences());
   assert(hdr.m_dvState.CaptureColorPreferences(*native,8));
   assert(hdr.m_dvState.Stage(*native,false) && hdr.StageTransportPreferences());
   assert(native->pending.at("color format")==1);
   native->Commit(true);
   hdr.m_hdrConversion=true;
   assert(hdr.StageTransportPreferences());
   const bool automatic=device==0 || device==2;
   assert(hdr.TransportLimitedColor()==(limited && device==5));
   assert(native->pending.at("color format")==uint64_t(automatic ? 0 : 1));
   assert(native->pending.at("max bpc")==12);
   if (device!=5)
     assert(native->pending.at("Broadcast RGB")==static_cast<uint64_t>(range));
   native->Commit(false);
   assert(native->connector.cache.at("color format")==1 && hdr.m_dvState.Captured());
   assert(hdr.StageTransportPreferences());
   native->Commit(true);
   assert(native->connector.cache.at("color format")==uint64_t(automatic ? 0 : 1));
   hdr.m_dvSelection.hdr10Reference42212=8;
   assert(hdr.StageTransportPreferences() && hdr.TransportLimitedColor()==false);
   if (device!=5) assert(native->pending.at("Broadcast RGB")==1);
   hdr.m_dvSelection.hdr10Reference42212=0;bool hdr10Reference44412{};
   hdr.m_sdrConversion=true; // SDR also uses the HDR conversion compositor.
   assert(hdr.StageTransportPreferences() && native->pending.at("color format")==1);
   hdr.m_sdrConversion=false;
   assert(hdr.StageCB1ConnectorPreferences(true));
   assert(native->pending.at("color format")==3);
  }
 }
 for (bool hasRange : {false,true}) {
  CWinSystemGbmGLESContext sdr;
  auto native=std::dynamic_pointer_cast<CDRMAtomic>(sdr.m_DRM);
  native->connector.cache["max bpc"]=8;
  if(hasRange) {
   native->connector.cache["Broadcast RGB"]=0;
   native->connector.enums["Broadcast RGB"]={{"Full",1}};
  }
  sdr.requestedLimited=true;
  sdr.m_sdrConversion=true;
  assert(sdr.CaptureCB1ConnectorPreferences() && sdr.StageCB1ConnectorPreferences(false));
  assert(sdr.TransportLimitedColor()==!hasRange);
  assert(native->pending.contains("Broadcast RGB")==hasRange);
  if(hasRange) assert(native->pending.at("Broadcast RGB")==1);
 }
 // The wide SDR fallback owns the guard, depth and format of the same request.
 CWinSystemGbmGLESContext wide422;
 auto wire=std::dynamic_pointer_cast<CDRMAtomic>(wide422.m_DRM);
 wire->connector=drm.connector;wire->connector.cache["color format"]=0;
 wire->connector.cache["max bpc"]=8;wire->connector.cache[SDR_BT2020_DEEP_COLOR]=0;
 wide422.wideYuv422=true;wide422.m_hdrConversion=wide422.m_sdrConversion=true;
 wide422.m_dvSelection.policy.sdr.gamut=DVBRIDGE_GAMUT_BT2020;
 assert(wide422.CaptureCB1ConnectorPreferences());
 assert(wide422.StageCB1ConnectorPreferences(false) && wide422.m_convertedSDRYuv422);
 assert(wire->pending.at("color format")==3 && wire->pending.at("max bpc")==10 &&
        wire->pending.at(SDR_BT2020_DEEP_COLOR)==1 && wide422.TransportLimitedColor()==false);
 wire->Commit(false);assert(wire->connector.cache.at("color format")==0);
 assert(wide422.StageCB1ConnectorPreferences(false));wire->Commit(true);
 assert(wire->connector.cache.at("color format")==3);
 wide422.wideYuv422=false;
 assert(wide422.StageCB1ConnectorPreferences(false) && !wide422.m_convertedSDRYuv422);
 assert(wire->pending.at("color format")==1);wire->Commit(false);
 wide422.wideYuv422=true;assert(wide422.StageCB1ConnectorPreferences(false));wire->Commit(true);
 wire->addSuccess=false;
 assert(!wide422.StageCB1ConnectorPreferences(true) && !wide422.m_convertedSDRYuv422);
 wire->addSuccess=true;
 assert(wide422.StageCB1ConnectorPreferences(true) && !wide422.m_convertedSDRYuv422);
 assert(wire->pending.at("color format")==0 && wire->pending.at("max bpc")==8 &&
        wire->pending.at(SDR_BT2020_DEEP_COLOR)==0);
 wire->Commit(false);assert(wide422.m_cb1ConnectorState.Captured());
 assert(wide422.StageCB1ConnectorPreferences(true));wire->Commit(true);wide422.CompleteCB1ConnectorRestore();
 assert(wire->connector.cache.at("color format")==0 && !wide422.m_convertedSDRYuv422);
 // Exact converted SDR depth selects RGB and overrides the wide-SDR guard.
 CWinSystemGbmGLESContext exact;
 auto exactDrm=std::dynamic_pointer_cast<CDRMAtomic>(exact.m_DRM);
 exactDrm->connector=drm.connector;
 exactDrm->connector.cache[SDR_BT2020_DEEP_COLOR]=0;
 exact.m_sdrConversion=true;
 exact.m_dvSelection.policy.sdr.gamut=DVBRIDGE_GAMUT_BT2020;
 exact.wideYuv422=true;
 assert(exact.CaptureCB1ConnectorPreferences());
 for (unsigned depth : {8,10}) {
  exact.exactSdrDepth=depth;
  assert(exact.StageCB1ConnectorPreferences(false) && !exact.m_convertedSDRYuv422);
  assert(exactDrm->pending.at("color format")==1 && exactDrm->pending.at("max bpc")==depth);
  assert(exactDrm->pending.at(SDR_BT2020_DEEP_COLOR)==(depth==8 ? 2 : 3));
  exactDrm->Commit(true);
 }
 assert(exact.StageCB1ConnectorPreferences(true));
 assert(exactDrm->pending.at("color format")==3 && exactDrm->pending.at("max bpc")==8 &&
        exactDrm->pending.at(SDR_BT2020_DEEP_COLOR)==0);
 exactDrm->Commit(true);
 // Packed and non-packed HDR10 reserve different carrier depths.
 exact.m_sdrConversion=false;
 exact.m_hdrConversion=true;
 for (unsigned carrier : {8,10,16}) {
  exact.m_dvSelection.hdr10Reference42212=carrier;
  assert(exact.StageCB1ConnectorPreferences(false) && exact.TransportLimitedColor()==false);
  assert(exactDrm->pending.at("color format")==uint64_t(carrier==8 ? 1 : 3));
  assert(exactDrm->pending.at("max bpc")==uint64_t(carrier==8 ? 8 : carrier==10 ? 10 : 12));
  exactDrm->Commit(false);
 }
 // A DV circuit must own its transport even if an earlier converted frame was staged.
 assert(wide422.m_dvState.CaptureColorPreferences(*wire,8));
 wide422.m_hdrConversion=wide422.m_sdrConversion=false;
 wide422.m_convertedSDRYuv422=true;
 assert(wide422.StageTransportPreferences() && !wide422.m_convertedSDRYuv422);
 w.m_dvState.Restored();w.m_hdrConversion=false;assert(w.ConnectorPreferencesAllowed());
 for(int flag=0;flag<7;++flag){
  w.pendingRestore=flag==0;w.m_dvOutputSurface=flag==1;w.pendingSurface=flag==2;
  w.m_dvOrdinaryFrame=flag==3;w.m_dvEndPending=flag==4;output->pendingPage=flag==5;
  w.m_nativeDVProperties=flag==6?std::make_shared<int>(1):nullptr;
  assert(!w.ConnectorPreferencesAllowed());
 }
}
