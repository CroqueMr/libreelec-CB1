#include <cassert>
#include <memory>
#include <mutex>
#include <queue>
#include <optional>
#include <string>
#include <string_view>
#include <tuple>
#include <utility>
#include "utils/DVBridgeLldv.h"
#include "windowing/gbm/SDROutputGamut.h"
using KODI::WINDOWING::GBM::SDRHDMIColorFormatName;
using KODI::WINDOWING::GBM::SDR_LIMITED_RGB8;
using KODI::WINDOWING::GBM::SDRHDMIExactDepth;
constexpr uint32_t DRM_FORMAT_XRGB8888=1, DRM_FORMAT_ARGB8888=2;
constexpr uint32_t DRM_FORMAT_XRGB2101010=3, DRM_FORMAT_ARGB2101010=4;
constexpr uint32_t DRM_FORMAT_XBGR2101010=5, DRM_FORMAT_ABGR2101010=6;
constexpr uint32_t DRM_FORMAT_ABGR16161616=7;
constexpr int LOGDEBUG=0, LOGWARNING=1;
struct Mode{int clock=296703,htotal=5500;};
int LldvTimingIndex(const Mode* mode,bool){return mode ? 1 : -1;}
struct CLog {template<class... T>static void Log(T...) {}};
struct gbm_bo {bool locked=false;};
unsigned gbm_bo_get_width(gbm_bo*) {return 3840;}
unsigned gbm_bo_get_height(gbm_bo*) {return 2160;}
uint32_t gbm_bo_get_format(gbm_bo*) {return DRM_FORMAT_XRGB8888;}
struct gbm_surface {gbm_bo pool[4];};
gbm_bo* displayed=nullptr;
gbm_bo* gbm_surface_lock_front_buffer(gbm_surface* surface) {
  for(auto& bo:surface->pool)if(!bo.locked){bo.locked=true;return &bo;}
  assert(false && "rejected frames must not exhaust the GBM pool");return nullptr;
}
bool gbm_surface_has_free_buffers(gbm_surface* surface) {
  for(auto& bo:surface->pool)if(!bo.locked)return true;return false;
}
void gbm_surface_release_buffer(gbm_surface*,gbm_bo* bo) {
  assert(bo!=displayed && "the accepted scanout must stay locked until replacement");
  assert(bo->locked);bo->locked=false;
}
std::once_flag flag;
struct Surface {
  struct CGBMSurfaceBuffer {
    gbm_surface* surface;gbm_bo* buffer;std::shared_ptr<void> lease;
    explicit CGBMSurfaceBuffer(gbm_surface* s):surface(s),buffer(gbm_surface_lock_front_buffer(s)){}
    CGBMSurfaceBuffer(gbm_bo* bo,std::shared_ptr<void> owner):surface(nullptr),buffer(bo),lease(std::move(owner)){}
    ~CGBMSurfaceBuffer(){if(surface && buffer)gbm_surface_release_buffer(surface,buffer);}
    gbm_bo* Get(){return buffer;}
  };
  gbm_surface pool;gbm_surface* m_surface=&pool;
  std::queue<std::unique_ptr<CGBMSurfaceBuffer>> m_buffers;
  std::unique_ptr<CGBMSurfaceBuffer> m_scanoutBuffer,m_pendingBuffer;
  Surface& GetDevice(){return *this;}Surface& GetSurface(){return *this;}
  CGBMSurfaceBuffer& LockFrontBuffer() @LOCK@
  gbm_bo* LockTransactionalBuffer() @PENDING@
  gbm_bo* AdoptTransactionalBuffer(gbm_bo* buffer,std::shared_ptr<void> lease) @ADOPT@
  void CompleteTransactionalBuffer(bool presented) @COMPLETE@
  void EndTransactionalMode() @END@
};
struct DRM {
  virtual ~DRM()=default;
  virtual void FlipPage(gbm_bo*,bool,bool,bool)=0;
  void ReleaseVideoPlane(){assert(false);}
  struct Plane{int GetFormat(){return 0;}int GetModifier(){return 0;}};
  Plane* GetGuiPlane(){assert(false);return nullptr;}
  void FindGuiPlane(int,int){assert(false);}
};
struct CDRMAtomic:DRM {
  bool range=false,accept=true,lastAccepted=false,lastAsync=false;
  bool stageHDR=true, guiHDR=false;uint32_t stagedBlob=0;
  bool StageFrameHDRMetadata(uint32_t blob){if(!stageHDR)return false;stagedBlob=blob;range=true;return true;}
  void SetColorRangeTransition(){range=true;}
  int calls=0, discardedColorRequests=0;
  bool clearHDR10Plus=false, modeset=false, pending=false;
  bool fenceReady=false;
  gbm_bo* queued=nullptr;
  uint64_t requested=0, active=0;
  struct Connector {
    std::optional<uint64_t> GetPropertyEnumValue(std::string_view key,std::string_view name) const
    {
      assert(key=="CB1_LLDV_FORMAT");
      if(name=="YCbCr 4:2:2 10 useful bits") return 1;
      if(name=="YCbCr 4:2:2 12 bits") return 2;
      if(name=="YCbCr 4:2:2 10 bits forced") return 3;
      return {};
    }
  } connector;
  Connector* GetConnector() {return &connector;}
  std::optional<uint64_t> GuiHDRBaseline(Connector*,std::string_view property) const {
    if (!guiHDR) return {};
    return property=="Colorspace" ? 7 : 0;
  }
  std::optional<uint64_t> stagedColorspace;
  bool AddProperty(Connector*,std::string_view property,uint64_t value) {
    if (property!="Colorspace") return false;
    stagedColorspace=value;
    return true;
  }
  bool IsSDRRestorePending() const {return false;}
  void AllowModeset() {modeset=true;}
  void StageHDR10Plus(std::nullopt_t,uint64_t) {clearHDR10Plus=true;}
  bool testReject=false;
  Mode mode;
  const Mode* GetSelectedMode() const{return &mode;}
  bool FlipPageTransactional(gbm_bo* bo,bool restore=false,bool async=false,bool* formatRejected=nullptr)
  {
    assert(!restore);
    ++calls;
    const bool cleared=std::exchange(clearHDR10Plus,false);
    if(bo) assert(cleared);
    if(formatRejected)*formatRejected=testReject;
    if(!bo || !accept) {requested=active;return false;}
    assert(bo->locked);
    if(async)
    {
      assert(requested==active && !modeset);
      pending=true;queued=bo;return true;
    }
    if(requested!=active) assert(modeset);
    modeset=false;
    active=requested;
    displayed=bo;
    return true;
  }
  bool HasPendingCB1Page()const{return pending;}
  bool CompleteCB1Page(int)
  {
    if(!fenceReady)return false;
    assert(queued&&queued->locked);
    displayed=std::exchange(queued,nullptr);pending=false;return true;
  }
  void DiscardPendingColorRequest(){++discardedColorRequests;range=false;}
  bool HasColorRangeTransition()const{return range;}
  bool LastCommitFellBack()const{return false;}
  bool busy=false;
  bool LastPageBusy()const{return busy;}
  bool LastPageAccepted()const{return lastAccepted;}
  void FlipPage(gbm_bo* bo,bool rendered,bool,bool async)override {
    ++calls;lastAsync=async;lastAccepted=accept;range=false;
    if(accept&&rendered){assert(bo&&bo->locked);displayed=bo;}
  }
};
struct CDVBridgeState {
  bool captured=false;
  bool Captured() const {return captured;}
  bool CapturePlayerLed(CDRMAtomic&) {captured=true;return true;}
  bool StagePlayerLed(CDRMAtomic& drm,uint64_t format,uint64_t bpc) {
    assert(bpc==8);drm.requested=format;return true;
  }
};
struct Manager {int dirty=0;Manager& GetWindowManager(){return *this;}void MarkDirty(){++dirty;}};
struct CServiceBroker {static Manager* GetGUI(){static Manager value;return &value;}};
struct Bridge{void Disable(){assert(false);}};
namespace KODI::UTILS {enum class Eotf {PQ, SDR};}
struct Window {
  std::mutex m_lldvEdidMutex;
  std::array<unsigned,10> m_lldvRejectedTimings{};
  uint32_t m_lldvEdidConnector=17;
  uint64_t m_lldvEdidGeneration=0;
  std::shared_ptr<DRM> m_DRM=std::make_shared<CDRMAtomic>();
  std::shared_ptr<Surface> m_GBM=std::make_shared<Surface>();
  std::shared_ptr<Bridge> m_videoLayerBridge;
  bool m_nativeSDRActive=false,m_nativeSDRSubmitted=false,m_nativeSDRRejected=false,nativeStageOK=true;
  unsigned m_nativeSDRFormat{},m_nativeSDRFormatSubmitted{};
  bool m_nativeSDRRetryAuto=false;
  std::optional<uint64_t> m_nativeSDRColorFormatBefore;
  std::optional<std::tuple<uint64_t,std::string,unsigned>> m_sdrHDMIRejected;
  std::pair<uint64_t,std::string> SDRBT2020OutputKey() const {return {m_lldvEdidGeneration,"mode"};}
  bool RejectSDRHDMIFormat(unsigned format) @REJECT_FORMAT@
  std::optional<uint64_t> m_queuedColorspace,m_queuedHdrMetadata;
  bool hdrStageOK=true;
  bool StageNativeHDR10(){return hdrStageOK;}
  bool m_waitForNativeHDR10Frame=false, m_videoFrameRendered=false;
  bool m_nativeSourceStaged=false;
  double m_nativeSourcePts=0;
  std::shared_ptr<int> m_videoSourceSideData;
  void StageVideoSource(bool rendered,std::shared_ptr<int> source,double pts) @STAGE_SOURCE@
  bool pq=true;
  KODI::UTILS::Eotf GetEotf()const{return pq ? KODI::UTILS::Eotf::PQ : KODI::UTILS::Eotf::SDR;}
  void CompleteNativeHDR10(bool accepted,bool retryable){
    m_waitForNativeHDR10Frame=retryable;
    assert(accepted==(hdrStageOK && static_cast<CDRMAtomic&>(*m_DRM).LastPageAccepted()));
  }
  bool StageNativeSDRSignal(bool rendered, bool& wideTransition) {
    wideTransition=rendered && (m_nativeSDRActive || m_nativeSDRFormat) &&
        static_cast<CDRMAtomic&>(*m_DRM).range;
    return nativeStageOK;
  }
  bool ConnectorPreferencesAllowed(){return true;}
  void DeferConnectorPreferences(){assert(false);}
  void UpdateDriverLimitedRange(){}void RetryConnectorProperties(){}
  void FlipPage(bool rendered,bool videoLayer,bool async) @FLIP@
  bool FlipPage(bool rendered,bool videoLayer,bool async,
                const std::shared_ptr<gbm_bo>& carrier,bool guardFrame=false,uint32_t hdrBlob=0) @FLIP_CARRIER@
  bool CompleteDVBridgePage(int timeoutMs=0) @PAGE@
  bool StageTransportPreferences() {return true;}
  DVBRIDGE::LldvConnectorStatus GetLldvConnectorStatus() const
  {
    using namespace DVBRIDGE;
    const auto& drm=static_cast<const CDRMAtomic&>(*m_DRM);
    LldvConnectorStatus status;
    status.connectorId=17;status.currentTiming=true;status.timingCommitted=true;
    status.sink.status=DV_EDID_LLDV_ONLY;status.sink.lldv_422=true;
    status.display.status=LldvEdidStatus::Ready;
    status.driverFormats=LLDV_422;
    status.output42212=true;
    status.currentRejected=m_lldvRejectedTimings[1];
    status.active=static_cast<LldvFormat>(drm.active);
    return status;
  }
  bool FlipPlayerLedPage(CDVBridgeState& state, const DVBRIDGE::LldvTransport& packed,
                         bool async=false,gbm_bo* carrier=nullptr,std::shared_ptr<void> lease={},bool guiOutput=false) @LLDV@
};
int main(){
  {
    Window gui;auto drm=std::dynamic_pointer_cast<CDRMAtomic>(gui.m_DRM);
    gui.FlipPage(true,false,false);
    auto* accepted=displayed;
    gui.hdrStageOK=false;
    assert(!gui.FlipPage(true,false,true,{}));
    assert(displayed==accepted && accepted->locked && !gui.m_GBM->m_pendingBuffer);
    assert(drm->discardedColorRequests==1);
    gui.hdrStageOK=true;
    drm->guiHDR=true;drm->accept=false;
    drm->stagedBlob=99;
    assert(!gui.FlipPage(true,false,true,{}));
    assert(accepted==displayed&&accepted->locked&&drm->stagedBlob==0&&drm->stagedColorspace==7);
    drm->stagedBlob=99;drm->stagedColorspace.reset();drm->accept=true;
    assert(gui.FlipPage(true,false,true,{}));
    assert(accepted!=displayed&&drm->stagedBlob==0&&drm->stagedColorspace==7&&!drm->lastAsync);
    displayed=nullptr;
  }
  {
    Window gui;auto drm=std::dynamic_pointer_cast<CDRMAtomic>(gui.m_DRM);
    gui.FlipPage(true,false,false);
    auto* previous=displayed;
    gui.hdrStageOK=gui.pq=false;
    assert(!gui.FlipPage(true,false,true,{}));
    assert(gui.m_waitForNativeHDR10Frame && previous==displayed);
    gui.hdrStageOK=gui.pq=true;
    const auto calls=drm->calls;
    gui.FlipPage(true,false,false);
    assert(drm->calls==calls && previous==displayed && previous->locked);
    gui.FlipPage(false,false,false);
    assert(drm->calls==calls);
    gui.StageVideoSource(false,nullptr,0);
    assert(!gui.FlipPage(true,false,false,{}) && drm->calls==calls);
    gui.StageVideoSource(true,nullptr,0); // Video without optional side data.
    drm->range=true;drm->accept=false;drm->busy=true;
    assert(!gui.FlipPage(true,false,true,{}));
    assert(gui.m_waitForNativeHDR10Frame && previous==displayed && previous->locked);
    drm->accept=true;drm->busy=false;drm->range=true;
    assert(!gui.FlipPage(true,false,false,{}));
    assert(drm->calls==calls+1 && previous==displayed);
    gui.StageVideoSource(true,nullptr,0);
    assert(gui.m_GBM->LockTransactionalBuffer());
    assert(!gui.FlipPage(true,false,false,{}));
    gui.m_GBM->CompleteTransactionalBuffer(false);
    assert(!gui.FlipPage(true,false,false,{}) && drm->calls==calls+1);
    gui.StageVideoSource(true,nullptr,0);
    assert(gui.FlipPage(true,false,false,{}) && previous!=displayed);
    displayed=nullptr;
  }
  Window window;auto drm=std::dynamic_pointer_cast<CDRMAtomic>(window.m_DRM);
  window.FlipPage(true,false,true);auto* original=displayed;
  assert(original&&original->locked&&drm->lastAsync);
  for(int i=0;i<8;++i){
    drm->range=true;drm->accept=false;window.FlipPage(true,false,true);
    assert(displayed==original&&original->locked);
    assert(!window.m_GBM->m_pendingBuffer);
  }
  drm->range=true;drm->accept=true;window.FlipPage(true,false,true);
  assert(displayed!=original&&displayed->locked&&!original->locked);
  assert(!drm->lastAsync && "colour replacement must finish before old buffers unlock");
  window.FlipPage(true,false,true);assert(drm->lastAsync&&displayed->locked);
  auto* borrowed=window.m_GBM->LockTransactionalBuffer();assert(borrowed);
  const int calls=drm->calls,dirty=CServiceBroker::GetGUI()->dirty;
  drm->range=true;window.FlipPage(true,false,true);
  assert(drm->calls==calls&&window.m_GBM->m_pendingBuffer->Get()==borrowed);
  assert(CServiceBroker::GetGUI()->dirty==dirty+1);
  window.m_GBM->CompleteTransactionalBuffer(false);
  window.m_nativeSDRActive=true;
  window.FlipPage(true,false,true);
  assert(window.m_nativeSDRSubmitted);
  auto* previousWide=displayed;
  const int wideCalls=drm->calls,wideDirty=CServiceBroker::GetGUI()->dirty;
  window.nativeStageOK=false;window.m_queuedColorspace=1;
  drm->range=true;drm->accept=true;
  window.FlipPage(true,false,true);
  assert(drm->calls==wideCalls && drm->discardedColorRequests==1 && !drm->range);
  assert(displayed==previousWide && previousWide->locked && !window.m_GBM->m_pendingBuffer);
  assert(window.m_nativeSDRRejected && !window.m_queuedColorspace);
  assert(CServiceBroker::GetGUI()->dirty==wideDirty+1);
  window.nativeStageOK=true;window.m_nativeSDRRejected=false;
  drm->range=true;drm->accept=false;
  window.FlipPage(true,false,true);
  assert(displayed==previousWide && previousWide->locked);
  assert(window.m_nativeSDRRejected && "a refused new gamut tag needs fallback after an accepted wide frame");
  window.m_nativeSDRActive=false;drm->range=true;drm->accept=true;
  window.FlipPage(true,false,true);
  assert(displayed!=previousWide && !window.m_nativeSDRSubmitted);
  auto* previousNative=displayed;
  window.m_nativeSDRFormat=SDR_LIMITED_RGB8;
  drm->range=true;drm->accept=false;drm->busy=true;
  assert(!window.FlipPage(true,false,true,{}) && displayed==previousNative && previousNative->locked);
  assert(!window.m_sdrHDMIRejected && !window.m_nativeSDRRetryAuto);
  window.StageVideoSource(true,nullptr,0);
  drm->range=true;drm->accept=true;drm->busy=false;
  assert(window.FlipPage(true,false,true,{}) && window.m_nativeSDRFormatSubmitted==SDR_LIMITED_RGB8);
  window.m_nativeSDRFormat=0;
  drm->range=true;
  assert(window.FlipPage(true,false,true,{}) && !window.m_nativeSDRFormatSubmitted);
  previousNative=displayed;
  window.m_nativeSDRFormat=10;
  window.m_nativeSDRColorFormatBefore=3;
  drm->range=true;drm->accept=false;
  assert(!window.FlipPage(true,false,true,{}) && displayed==previousNative && previousNative->locked);
  assert(window.m_sdrHDMIRejected &&
         std::get<2>(*window.m_sdrHDMIRejected)==10 && !window.m_nativeSDRFormatSubmitted &&
         window.m_nativeSDRRetryAuto);
  drm->range=true;drm->accept=true;
  assert(window.FlipPage(true,false,true,{}) && window.m_nativeSDRFormatSubmitted==10 &&
         !window.m_nativeSDRRetryAuto);
  window.m_nativeSDRFormat=0;
  drm->range=true;
  assert(window.FlipPage(true,false,true,{}) && !window.m_nativeSDRFormatSubmitted &&
         !window.m_nativeSDRColorFormatBefore);
  auto* acceptedNative=displayed;
  drm->stageHDR=false;
  assert(!window.FlipPage(true,false,true,{},true,99) && displayed==acceptedNative && acceptedNative->locked);
  drm->stageHDR=true;drm->accept=false;
  assert(!window.FlipPage(true,false,true,{},true,99) && displayed==acceptedNative && drm->stagedBlob==99);
  drm->accept=true;
  assert(window.FlipPage(true,false,true,{},true,101) && displayed!=acceptedNative && drm->stagedBlob==101 && !drm->lastAsync);
  using namespace DVBRIDGE;
  CDVBridgeState state;
  auto* before=displayed;
  assert(!window.FlipPlayerLedPage(state,{18,LldvFormat::Y422_10,false}));
  assert(!state.Captured() && displayed==before);
  drm->pending=true;
  assert(!window.FlipPlayerLedPage(state,{17,LldvFormat::Y422_10,false}));
  assert(!state.Captured() && displayed==before);
  drm->pending=false;
  drm->accept=false;
  assert(!window.FlipPlayerLedPage(state,{17,LldvFormat::Y422_10,false}));
  assert(state.Captured() && displayed==before && drm->active==0);
  drm->accept=true;
  assert(window.FlipPlayerLedPage(state,{17,LldvFormat::Y422_10,false}));
  auto* ten=displayed;
  assert(ten!=before && ten->locked && !before->locked && drm->active==1);
  drm->accept=false;
  assert(!window.FlipPlayerLedPage(state,{17,LldvFormat::Y422_12,false}));
  assert(displayed==ten && ten->locked && drm->active==1);
  drm->accept=true;
  assert(window.FlipPlayerLedPage(state,{17,LldvFormat::Y422_12,false}));
  assert(!ten->locked && displayed->locked && drm->active==2);
  auto* twelve=displayed;
  assert(window.FlipPlayerLedPage(state,{17,LldvFormat::Y422_12,false},true));
  assert(drm->pending && drm->queued && drm->queued->locked && displayed==twelve && twelve->locked);
  assert(!window.CompleteDVBridgePage() && displayed==twelve && twelve->locked);
  drm->fenceReady=true;
  assert(window.CompleteDVBridgePage() && displayed!=twelve && displayed->locked && !twelve->locked);
  auto* egl=displayed;
  auto cpu=std::make_shared<gbm_bo>();cpu->locked=true;
  auto* cpuBO=cpu.get();std::weak_ptr<gbm_bo> displayedLease=cpu;
  drm->fenceReady=false;
  assert(window.FlipPlayerLedPage(state,{17,LldvFormat::Y422_12,false},true,cpuBO,std::move(cpu)));
  assert(!displayedLease.expired() && displayed==egl && !window.CompleteDVBridgePage());
  drm->fenceReady=true;
  assert(window.CompleteDVBridgePage() && displayed==cpuBO && !displayedLease.expired() && !egl->locked);

  auto refused=std::make_shared<gbm_bo>();refused->locked=true;
  auto* refusedBO=refused.get();std::weak_ptr<gbm_bo> refusedLease=refused;
  drm->accept=false;
  assert(!window.FlipPlayerLedPage(state,{17,LldvFormat::Y422_12,false},true,refusedBO,std::move(refused)));
  assert(refusedLease.expired() && !displayedLease.expired() && displayed==cpuBO);
  assert(!window.GetLldvConnectorStatus().currentRejected);
  drm->testReject=true;
  assert(!window.FlipPlayerLedPage(state,{17,LldvFormat::Y422_10,false}));
  const auto denied = window.GetLldvConnectorStatus();
  assert(LldvUnavailableLabel(denied,int(LldvFormat::Y422_10),false)==LLDV_DRIVER_REJECTED_LABEL);
  assert(SelectLldvTransport(denied,0).format==LldvFormat::Y422_12);
  drm->testReject=false;
  assert(!window.FlipPlayerLedPage(state,{17,LldvFormat::Y422_10,false}));
  assert(displayed==cpuBO);
  drm->accept=true;
  assert(window.FlipPlayerLedPage(state,{17,LldvFormat::Y422_12,false}));
  assert(displayedLease.expired() && displayed!=cpuBO);
  displayed=nullptr;
}
