"""Confirm capture ownership at the displayed KMS page, independently of decoder slots."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class PresentedCaptureTests(unittest.TestCase):
    def test_confirmed_owner_survives_slot_reuse_and_expires_on_epoch(self):
        cores = TREE / 'xbmc/cores'
        cache = (cores / 'DataCacheCore.cpp').read_text()
        manager = (cores / 'VideoPlayer/VideoRenderers/RenderManager.cpp').read_text()
        window = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        self.assertIn('CDataCacheCore::SetPresentedTestImage(', cache,
                      'the confirmed picture disappears as soon as the renderer retires its slot')
        def method(source, sig):
            begin = source.index(sig)
            return source[begin:source.index('{', begin)] + body(source, sig)
        methods = '\n'.join(method(source, sig) for source, sig in (
            (cache, 'bool CDataCacheCore::SetPresentedTestImage('),
            (cache, 'std::shared_ptr<const VideoPicture> CDataCacheCore::GetPresentedTestImage()'),
            (cache, 'void CDataCacheCore::ClearPresentedTestImage()'),
            (cache, 'uint64_t CDataCacheCore::ResetVideoProcessingInfo()'),
            (window, 'void CWinSystemGbmGLESContext::ConfirmCapture('),
            (window, 'void CWinSystemGbmGLESContext::PublishSubmittedSource('),
            (window, 'void CWinSystemGbmGLESContext::TrackCB1VideoPage('),
            (window, 'bool CWinSystemGbmGLESContext::CompleteDVBridgePage('),
            (manager, 'std::shared_ptr<const VideoPicture> CRenderManager::ReferenceTestImage()')))
        program = r'''
#include <cassert>
#include <cstdint>
#include <memory>
#include <mutex>
#include <optional>
#include <utility>
#define HAVE_GBM
#define HAS_GLES
struct VideoSourceSideData {
 uint64_t generation, serial;
 uint64_t Generation() const {return generation;}
 uint64_t Serial() const {return serial;}
};
struct VideoPicture {std::shared_ptr<const VideoSourceSideData> sourceSideData;};
struct CDataCacheCore {
 std::mutex m_videoPlayerSection;
 std::shared_ptr<const VideoSourceSideData> m_videoSourceSideData;
 std::shared_ptr<const VideoPicture> m_presentedTestImage;
 uint64_t m_videoProcessingGeneration{},m_presentedCaptureSerial{};
 bool m_hasAVInfoChanges{};
 struct {uint64_t informationGeneration{};} m_videoProcessingInfo{};
 bool SetPresentedTestImage(const std::shared_ptr<const VideoSourceSideData>&,std::shared_ptr<const VideoPicture>);
 auto GetPresentedTestImage() -> std::shared_ptr<const VideoPicture>;
 void ClearPresentedTestImage();
 uint64_t ResetVideoProcessingInfo();
};
struct CServiceBroker {static CDataCacheCore& GetDataCacheCore(){static CDataCacheCore cache;return cache;}};
struct CLog {template<typename... T> static void Log(T&&...) {}};
constexpr int LOGDEBUG=0;
struct CRenderManager { std::shared_ptr<const VideoPicture> ReferenceTestImage(); };
struct CDVBridgeGLES {
 struct CaptureReceipt {std::shared_ptr<const VideoSourceSideData> source;std::shared_ptr<const VideoPicture> picture;};
 struct Submission {CaptureReceipt capture;};
 unsigned analyzerConfirmations{};
 void ConfirmStudioAnalyzerPage(){++analyzerConfirmations;}
};
struct DRM {virtual ~DRM()=default;};
struct CDRMAtomic : DRM {bool CanWaitForCB1Page(){return true;}};
struct CWinSystemGbm {bool done=true;bool CompleteDVBridgePage(int){return done;}};
struct Binding {unsigned id{}; bool Valid(){return id!=0;}};
struct CWinSystemGbmGLESContext : CWinSystemGbm {
 using CaptureReceipt=CDVBridgeGLES::CaptureReceipt;
 bool m_captureActive{},m_dvModeSwitchDeferred{},m_dvActivating{};
 Binding m_cb1PageSource{},m_preparedSource{},m_cb1DisplayedSource{};
 std::optional<CaptureReceipt> m_pageCapture;
 CDVBridgeGLES bridge;
 CDVBridgeGLES* m_dvBridge=&bridge;
 struct ManagedStudio {
   unsigned completed{};
   void CompletePage(){++completed;}
   void Finish(bool success){assert(success);}
 } m_managedStudio;
 std::optional<int> m_playerLedPage;
 double m_playerLedPagePts{};
 std::shared_ptr<DRM> m_DRM=std::make_shared<CDRMAtomic>();
 void ConfirmCapture(const CaptureReceipt&);
 void PublishSubmittedSource(const CDVBridgeGLES::Submission&);
 void TrackCB1VideoPage(bool);
 bool CompleteDVBridgePage(int timeoutMs=0);
 bool FinishPlayerLedFrame(int,double){return true;}
 void RejectDVOutputSurface(){}
};
'''
        exercise = r'''
int main(){
 auto& cache=CServiceBroker::GetDataCacheCore();
 CWinSystemGbmGLESContext window;
 CRenderManager renderer;
 auto generation=cache.ResetVideoProcessingInfo();
 auto make=[&](unsigned serial){
   auto source=std::make_shared<const VideoSourceSideData>(VideoSourceSideData{generation,serial});
   auto pic=std::make_shared<const VideoPicture>(VideoPicture{source});
   return CDVBridgeGLES::Submission{{source,pic}};
 };
 auto one=make(1);
 window.m_preparedSource={1}; window.TrackCB1VideoPage(false); window.PublishSubmittedSource(one);
 std::weak_ptr<const VideoPicture> first=one.capture.picture;
 auto firstSource=one.capture.source;
 one={};
 auto two=make(2);
 assert(renderer.ReferenceTestImage()->sourceSideData==firstSource);
 // N+1 was decoded but rejected; only the first page is displayed.
 two={};
 assert(renderer.ReferenceTestImage()==first.lock());
 auto three=make(3);
 window.m_preparedSource={3};window.TrackCB1VideoPage(true);window.PublishSubmittedSource(three);
 std::weak_ptr<const VideoPicture> third=three.capture.picture;
 auto thirdSource=three.capture.source;
 three={};
 window.done=false;assert(!window.CompleteDVBridgePage());
 assert(window.m_managedStudio.completed==0 && window.bridge.analyzerConfirmations==0);
 assert(renderer.ReferenceTestImage()==first.lock() && !third.expired());
 window.done=true;assert(window.CompleteDVBridgePage());
 assert(window.m_managedStudio.completed==1 && window.bridge.analyzerConfirmations==1);
 assert(first.expired() && renderer.ReferenceTestImage()==third.lock());
 window.m_preparedSource={4};window.TrackCB1VideoPage(true);
 assert(window.CompleteDVBridgePage() && renderer.ReferenceTestImage()==third.lock());
 // A redraw of the same page must retain its source.
 window.ConfirmCapture({thirdSource,{}});
 assert(renderer.ReferenceTestImage()==third.lock() && !third.expired());
 cache.SetPresentedTestImage(firstSource,third.lock());  // deliberately mismatched
 cache.SetPresentedTestImage(firstSource,{});
 assert(renderer.ReferenceTestImage()==third.lock());
 auto stale=make(4);
 window.m_preparedSource={4};window.TrackCB1VideoPage(true);window.PublishSubmittedSource(stale);
 stale={};
 generation=cache.ResetVideoProcessingInfo();
 assert(third.expired() && !renderer.ReferenceTestImage());
 assert(window.CompleteDVBridgePage() && !renderer.ReferenceTestImage());
 // A confirmed unsupported source owns no decoded surface.
 auto current=make(1);
 window.ConfirmCapture(current.capture);
 std::weak_ptr<const VideoPicture> cur=current.capture.picture;
 current={};
 window.ConfirmCapture({firstSource,{}});
 assert(renderer.ReferenceTestImage()==cur.lock());
 auto unsupported=make(2);
 unsupported.capture.picture.reset();
 window.ConfirmCapture(unsupported.capture);
 assert(cur.expired() && !renderer.ReferenceTestImage());
 auto last=make(3);
 window.ConfirmCapture(last.capture);
 std::weak_ptr<const VideoPicture> final=last.capture.picture;
 last={};cache.ClearPresentedTestImage();
 assert(final.expired() && !renderer.ReferenceTestImage());
}
'''
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            (path / 'ownership.cpp').write_text(program + methods + exercise)
            build = subprocess.run(['c++','-std=c++20','-Wall','-Wextra','-Werror',
                                    '-fsanitize=address,undefined',str(path/'ownership.cpp'),
                                    '-o',str(path/'ownership')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            run = subprocess.run([str(path/'ownership')],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stderr)

    def test_capture_binding_and_release_use_the_actual_prepared_layer(self):
        window = (TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        render = TREE/'xbmc/cores/VideoPlayer/VideoRenderers'
        layer = body(window,'bool CWinSystemGbmGLESContext::RenderDVBridge(')
        self.assertLess(layer.index('if (m_cb1FramePending && m_dvFrame) return true;'),
                        layer.index('m_preparedCapture = {layer.sourceSideData, layer.testImage.lock()}'))
        for name, index in [('LinuxRendererGLES.cpp','index'),('HwDecRender/RendererVAAPIGLES.cpp','idx')]:
            self.assertIn('layer.testImage = ReferenceTestImage('+index+');',(render/name).read_text())
        self.assertEqual(window.count('submitted.capture = {m_preparedCapture.source, std::move(m_preparedCapture.picture)};'),2)
        self.assertEqual(window.count('PublishSubmittedSource(submitted);'),2)
        self.assertIn('m_preparedCapture = {};',body(window,'void CWinSystemGbmGLESContext::DiscardDVBridgeFrame('))
        cache=(TREE/'xbmc/cores/DataCacheCore.cpp').read_text()
        for sig in ('void CDataCacheCore::Reset()','uint64_t CDataCacheCore::ResetVideoProcessingInfo()'):
            self.assertIn('retired.swap(m_presentedTestImage)',body(cache,sig))
        eligibility=body((render/'LinuxRendererGLES.cpp').read_text(),'void CLinuxRendererGLES::AddVideoPicture(')
        for predicate in ('!picture.doviSourceInfo.profile','!picture.sourceSideData->HasDolbyVision()',
                          '!picture.sourceSideData->HDR10Plus()'):
            self.assertIn(predicate,eligibility)
