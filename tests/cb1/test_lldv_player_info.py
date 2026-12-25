"""Exercise the Kodi presentation summary for a rendered LLDV picture."""

import os
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from test_native_video_source import TREE, body
from test_process_info_metadata import run


ROOT = Path(__file__).resolve().parents[2]


class PlayerLedInfoTests(unittest.TestCase):
    def test_confirmed_picture_owns_the_panel_facts(self):
        prefix = os.environ.get('FFMPEG_TEST_PREFIX')
        if not prefix:
            self.skipTest('matched FFmpeg required')
        prefix = Path(prefix)
        dialog = (TREE / 'xbmc/dialogs/GUIDialogPlayerProcessInfo.cpp').read_text()
        trim_text = body(dialog, 'std::string LldvTrimText(') if 'LldvTrimText(' in dialog else '{}'
        program = r'''
#include "cores/VideoPlayer/DVDCodecs/Video/DVPlayerLedOutput.h"
#include "cores/VideoPlayer/CB1ProcessingTarget.h"
#include <cassert>
#include <bit>

bool InfoValueFits(const std::string& text) { return text.size() < 30; }

std::string LldvTrimText(unsigned levels, unsigned groups) TRIM_TEXT

int main()
{
  using namespace DVBRIDGE;
  SourceBinding id{7,2,9};
  LldvConnectorStatus connector{};
  connector.sink.status=DV_EDID_LLDV_ONLY; connector.sink.lldv_422=true;
  connector.display.status=LldvEdidStatus::Ready;
  connector.display.primaries={.68,.32,.25,.70,.15,.05};
  connector.edidGeneration=2;
  connector.driverFormats=LLDV_422; connector.currentTiming=true; connector.output42212=true;
  connector.connectorId=17; connector.timingCommitted=true;
  LldvTransport packed{17,LldvFormat::Y422_10,false,2};
  dvbridge_creative_plan plan{};
  plan.policy.lldv_edid_generation=2;
  std::ranges::copy(connector.display.primaries,plan.policy.lldv_primaries);
  plan.policy.lldv_edid_version=2;
  plan.policy.tv={1000,DVBRIDGE_PANEL_OLED,DVBRIDGE_GAMUT_P3_D65};
  plan.policy.expert_black_nits=0.002;
  plan.status=DVBRIDGE_CREATIVE_READY;
  plan.backend=DVBRIDGE_CREATIVE_CM29_COMPATIBILITY;
  plan.cmv40_status=CB1_CMV40_APPEND;
  plan.applied_levels=(1u<<1)|(1u<<2)|(1u<<9);
  plan.l2_coverage.applied=31;
  for(double& code : plan.codes) code=2048;
  plan.codes[0]=2100; plan.codes[3]=3000; // Chroma is dormant without a saturation trim.
  plan.analysis[1]=3300; plan.analysis[2]=1800;
  const auto outputFor = [&](cb1_master_status status, SourceBinding mapped,
                             SourceBinding presented, bool fel, bool upscaled = false) {
    return PlayerLedOutput(status,mapped,presented,packed,connector,plan,fel,upscaled);
  };
  assert(!outputFor(CB1_MASTER_READY,id,id,true));
  connector.active=LldvFormat::Y422_10;
  assert(!outputFor(CB1_MASTER_FAILED,id,id,true));
  assert(!outputFor(CB1_MASTER_READY,{},{},true));
  assert(!outputFor(CB1_MASTER_READY,id,{7,3,9},true));
  connector.timingCommitted=false; // The selected mode has not flipped.
  assert(!outputFor(CB1_MASTER_READY,id,id,true));
  connector.timingCommitted=true;
  connector.connectorId=18; // A late receipt from another connector is insufficient.
  assert(!outputFor(CB1_MASTER_READY,id,id,true));
  connector.connectorId=17;
  ++connector.edidGeneration;
  assert(!outputFor(CB1_MASTER_READY,id,id,true));
  --connector.edidGeneration;
  connector.active=LldvFormat::Y422_12;
  assert(!outputFor(CB1_MASTER_READY,id,id,true)); // Carrier packed at 10 bits.
  connector.active=LldvFormat::Y422_10;
  connector.currentTiming=false;
  assert(!outputFor(CB1_MASTER_READY,id,id,true));
  connector.currentTiming=true;
  connector.driverFormats=0;
  assert(!outputFor(CB1_MASTER_READY,id,id,true));
  connector.forced42210=true; // Advertised capability alone cannot describe the active route.
  assert(!outputFor(CB1_MASTER_READY,id,id,true));
  connector.activeForced=true;
  assert(!outputFor(CB1_MASTER_READY,id,id,true)); // Native carrier request, forced readback.
  packed.forced=true;
  auto forced=outputFor(CB1_MASTER_READY,id,id,true);
  assert(forced && forced->bits==10 && forced->minimumLinkBits==12);
  assert(forced->lldv->edidVersion==2 && forced->lldv->primaries[0]==.68);
  connector.active=LldvFormat::Y422_12;
  assert(!outputFor(CB1_MASTER_READY,id,id,true));
  connector.active=LldvFormat::Y422_10;
  connector.forced42210=false;
  assert(!outputFor(CB1_MASTER_READY,id,id,true));
  connector.activeForced=false;
  packed.forced=false;
  connector.driverFormats=LLDV_422;
  connector.output42212=true;
  connector.sink.lldv_422=false;
  assert(!outputFor(CB1_MASTER_READY,id,id,true));
  connector.sink.lldv_422=true;
  auto output=outputFor(CB1_MASTER_READY,id,id,true);
  assert(output && output->lldv && output->bits==10 && output->minimumLinkBits==12);
  assert(!output->ignoreL5);
  assert(output->stream==7 && output->picture==2 && output->revision==9);
  assert((output->flags & CDVPlaybackInfo::FEL) && output->felUpscaling==-1);
  assert(outputFor(CB1_MASTER_READY,id,id,true,true)->felUpscaling==2);
  assert(output->target==1000 && output->displayBlack==0.002 && output->lldv->cm4Appended);
  assert(output->lldv->scenePQ[0]==3300 && output->lldv->scenePQ[1]==1800);
  assert(LldvTrimText(output->creativeApplied,output->lldv->trimGroups)=="L2 · SOP");
  plan.l2_coverage.applied=1u<<5;
  const auto detailOnly=outputFor(CB1_MASTER_READY,id,id,true);
  assert(detailOnly && LldvTrimText(detailOnly->creativeApplied,detailOnly->lldv->trimGroups)=="L2 · Tone Detail");
  plan.l2_coverage.applied=31;
  assert(CDVPlaybackInfo::Mode(*output)=="Dolby Vision LLDV Reference");

  StreamSnapshot source;
  source.profile=7; source.metadata=true; source.l1=true;
  source.blocks.set(1).set(2).set(5).set(8);
  source.output=*output;
  auto info=NativeProcessingInfo(source);
  assert(info.outputType==VideoOutputType::DolbyVision && info.output.lldv);
  // Target is an atomic EDID/transport snapshot, not values read from different
  // connectors or a stale presentation after EDID replacement.
  connector.modeCommitted=true;
  connector.display.peak=plan.policy.tv.peak_nits;
  connector.display.black=plan.policy.expert_black_nits;
  const auto target=CB1::Processing::LldvProfileTarget(connector, int(LldvFormat::Y422_10), false);
  assert(target.peak==1000 && target.black==.002f && target.transport==packed);
  assert(target.xy==CB1::Processing::LutCoordinates(connector.display.primaries));
  assert(CB1::Processing::LldvTargetPresented(target,info.output));
  const DisplayTarget manual{325,.015,1};
  const auto effective = LldvRenderingTarget(connector.display, manual);
  assert(effective.peak==325 && effective.black==.015 && effective.primaries[0]==.640);
  assert(connector.display.peak==1000 && connector.display.primaries[0]==.68);
  const auto profileTarget=CB1::Processing::LldvProfileTarget(connector,int(LldvFormat::Y422_10),false,manual);
  assert(profileTarget.peak==325 && profileTarget.black==.015f && profileTarget.transport==packed);
  assert(!CB1::Processing::LldvTargetPresented(profileTarget,info.output));
  const auto defaultPlan=plan;
  plan.policy.tv.peak_nits=effective.peak;
  plan.policy.expert_black_nits=effective.black;
  std::ranges::copy(effective.primaries,plan.policy.lldv_primaries);
  source.output=*outputFor(CB1_MASTER_READY,id,id,true);
  assert(CB1::Processing::LldvTargetPresented(profileTarget,NativeProcessingInfo(source).output));
  plan=defaultPlan;
  source.output=*output;

  auto replacement=connector;
  ++replacement.edidGeneration;
  assert(!CB1::Processing::LldvTargetPresented(
      CB1::Processing::LldvProfileTarget(replacement,int(LldvFormat::Y422_10),false),info.output));
  replacement=connector;replacement.display.black=.7;
  assert(!CB1::Processing::LldvTargetPresented(
      CB1::Processing::LldvProfileTarget(replacement,int(LldvFormat::Y422_10),false),info.output));
  replacement=connector;replacement.display.peak=1000.125;
  assert(CB1::Processing::LldvProfileTarget(replacement,int(LldvFormat::Y422_10),false).peak==1000.125f);
  replacement=connector;replacement.display.primaries[0]+=.001;
  assert(!CB1::Processing::LldvTargetPresented(
      CB1::Processing::LldvProfileTarget(replacement,int(LldvFormat::Y422_10),false),info.output));
  replacement=connector;replacement.timingCommitted=false; // ordinary queued page
  assert(CB1::Processing::LldvTargetPresented(
      CB1::Processing::LldvProfileTarget(replacement,int(LldvFormat::Y422_10),false),info.output));
  replacement.modeCommitted=false;
  assert(!CB1::Processing::LldvProfileTarget(replacement,int(LldvFormat::Y422_10),false).transport.connectorId);
  replacement.modeCommitted=true;replacement.currentTiming=false;
  assert(!CB1::Processing::LldvProfileTarget(replacement,int(LldvFormat::Y422_10),false).transport.connectorId);
  replacement=connector;replacement.currentRejected=LldvTransportBit(packed);
  assert(!CB1::Processing::LldvProfileTarget(replacement,int(LldvFormat::Y422_10),false).transport.connectorId);


  assert(info.AppliedBlocks()[2] && info.AppliedBlocks()[5] && !info.AppliedBlocks()[8]);
  assert(info.TransmittedBlocks().none() && !info.cm4);
  assert(!info.output.creativeL2BypassedByProfile);
  source.output.creativeL2BypassedByProfile=true;
  assert(NativeProcessingInfo(source).output.creativeL2BypassedByProfile);

  plan.codes[0]=2048;
  output=outputFor(CB1_MASTER_READY,id,id,false);
  assert(output && !(output->creativeApplied & (1u<<2)) && !(output->flags & CDVPlaybackInfo::FEL));
  assert(LldvTrimText(output->creativeApplied,output->lldv->trimGroups).empty());

  plan.backend=DVBRIDGE_CREATIVE_CM4; plan.cmv40_status=CB1_CMV40_EXISTING;
  plan.applied_levels=(1u<<1)|(1u<<3)|(1u<<8);
  plan.l8_coverage.present=0x3ff;
  plan.l8_coverage.applied=1u|(1u<<6);
  connector.active=LldvFormat::Y422_12;
  packed.format=LldvFormat::Y422_12;
  output=outputFor(CB1_MASTER_READY,id,id,false);
  assert(output && output->bits==12 && !output->lldv->cm4Appended);
  assert(LldvTrimText(output->creativeApplied,output->lldv->trimGroups)=="L8 · SOP · Mid");
  // Clip below the target and opposing Mid trims can be present but inactive.
  plan.l8_coverage.applied=1u;
  output=outputFor(CB1_MASTER_READY,id,id,false);
  assert(output && LldvTrimText(output->creativeApplied,output->lldv->trimGroups)=="L8 · SOP");
  plan.l8_coverage.applied=0;
  output=outputFor(CB1_MASTER_READY,id,id,false);
  assert(output && LldvTrimText(output->creativeApplied,output->lldv->trimGroups).empty());
  plan.l8_coverage.applied|=1u<<5; // Confirmed by the renderer after the spatial pass.
  output=outputFor(CB1_MASTER_READY,id,id,false);
  assert(output && (output->creativeApplied & (1u<<8)));
  assert(LldvTrimText(output->creativeApplied,output->lldv->trimGroups)=="L8 · Tone Detail");
  using Trims = VideoProcessingInfo::PlayerLed;
  assert(LldvTrimText(1u<<2, Trims::SOP | Trims::Colour | Trims::Detail)=="L2 · Tone Detail +2");
  assert(LldvTrimText(1u<<8, Trims::SOP | Trims::Colour | Trims::Mid | Trims::Clip |
                            Trims::Detail)=="L8 · Tone Detail +4");
  // A replacement mapping retained only L8 colour, but other coefficients
  // are still present in the authored metadata used to build the plan.
  plan.l8_coverage.applied=1u<<4;
  plan.l8_coverage.preserved=plan.l8_coverage.present & ~plan.l8_coverage.applied;
  output=outputFor(CB1_MASTER_READY,id,id,false);
  assert(output && output->lldv->trimGroups==Trims::Colour);
  assert(LldvTrimText(output->creativeApplied,output->lldv->trimGroups)=="L8 · Colour");

  plan.l8_coverage.applied=(1u<<6)|(1u<<7);
  output=outputFor(CB1_MASTER_READY,id,id,false);
  assert(output && output->lldv->trimGroups==(Trims::Mid | Trims::Clip));

  plan.l8_coverage.applied=1u|(1u<<6);
  output=outputFor(CB1_MASTER_READY,id,id,false);
  source.output=*output; source.cm4=true;
  for (unsigned profile : {5u,7u,8u})
  {
    source.profile=profile; source.compatibility=profile==8 ? 4 : 0;
    source.el=profile==7; // MEL on this render, since FEL was not executed.
    info=NativeProcessingInfo(source);
    assert(info.cm4 && info.profile==profile && info.compatibility==source.compatibility);
    assert(info.el==source.el && !(info.output.flags & CDVPlaybackInfo::FEL));
    assert(info.TransmittedBlocks().none());
  }

  using Encoding = VideoProcessingInfo::PlayerLed::Encoding;
  for (const auto format : {LldvFormat::Rgb12, LldvFormat::Y444_10, LldvFormat::Y444_12})
  {
    const unsigned bits = LldvUses10Bits(format) ? 10 : 12;
    connector.sink.lldv_444_bits=bits;
    connector.active=packed.format=format;
    connector.driverFormats=LldvBit(format);
    connector.activeRgbScanoutBits=packed.rgbScanoutBits=bits == 10 ? 10 : 16;
    output=outputFor(CB1_MASTER_READY,id,id,false);
    assert(output && output->bits==bits && output->minimumLinkBits==bits);
    assert(output->lldv->encoding==(format == LldvFormat::Rgb12 ? Encoding::RGB : Encoding::YCbCr444));
  }

  // A pending/failed frame has no accepted summary. TV-led and native SDR replace it.
  assert(!outputFor(CB1_MASTER_FAILED,{8,1,10},{8,1,10},false));
  assert(source.output.lldv && source.output.stream==id.stream);
  source.output={}; source.output.flags=CDVPlaybackInfo::HDMI;
  info=NativeProcessingInfo(source);
  assert(!info.output.lldv && info.TransmittedBlocks()[2]);
  assert(CDVPlaybackInfo::Mode(info.output)=="Dolby Vision Reference");
  source={}; info=NativeProcessingInfo(source);
  assert(!info.output.lldv && !info.outputType && info.AppliedBlocks().none());
}
'''.replace('TRIM_TEXT', trim_text)
        run(self, {
            'test.cpp': program,
            'ServiceBroker.h': '''#pragma once
#include "cores/DataCacheCore.h"
struct CServiceBroker { static CDataCacheCore& GetDataCacheCore(); };
''',
            'cores/DataCacheCore.h': '''#pragma once
#include "cores/VideoProcessingInfo.h"
struct CDataCacheCore {
  bool SetVideoProcessingInfo(uint64_t, const VideoProcessingInfo&);
  VideoProcessingInfo GetVideoProcessingInfo();
};
''',
        }, ('-I' + str(ROOT / 'CB1/src'), '-I' + str(prefix / 'include')))

    def test_reuses_the_queued_picture_without_hiding_a_new_policy(self):
        renderer = (TREE / 'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        begin = renderer.index('  if (m_playerLedCpu &&\n      (!m_playerLedCpuDevice')
        block = renderer[begin:renderer.index('  const auto retired', begin)]
        run(self, {'test.cpp': r'''
#include <algorithm>
#include <cassert>
#include <vector>
#include <cstdint>
#include <deque>
#include <memory>
struct Binding
{
  uint64_t stream=3, picture=17, revision=2;
  bool operator==(const Binding&) const = default;
};
struct Layer
{
  Binding binding;
  struct {uint64_t informationGeneration=4;} sourceInfo;
};
enum class FrameStatus {Busy, Reused, Ready};
struct Cpu
{
  Binding source;
  uint64_t generation=4, revision=8;
  std::deque<unsigned> queue{0};
  bool Backpressured() const { return true; }
};
struct Renderer
{
  std::unique_ptr<Cpu> m_playerLedCpu=std::make_unique<Cpu>();
  struct Receipt {bool playerLed, pagePending;};
  std::vector<Receipt> m_analyzerReceipts;
  void ResetPlayerLedCpu() CPU_CLEAR_METHOD
  bool m_playerLedCpuDevice=true;
  bool m_studioGpuSample{};
  bool PlayerLedCpuPending() const PENDING
  FrameStatus Prepare(const Layer& base, uint64_t revision, bool allowPacked)
  {
    BLOCK
    return FrameStatus::Ready;
  }
};
int main()
{
  Renderer r;
  Layer layer;
  assert(r.Prepare(layer,8,true)==FrameStatus::Reused);
  r.m_studioGpuSample=true;
  assert(r.Prepare(layer,8,true)==FrameStatus::Busy && r.m_playerLedCpu);
  r.m_playerLedCpu->queue.clear();
  assert(r.Prepare(layer,8,true)==FrameStatus::Reused);
  r.m_studioGpuSample=false;
  assert(r.Prepare(layer,8,false)==FrameStatus::Busy);
  ++layer.binding.picture;
  assert(r.Prepare(layer,8,true)==FrameStatus::Busy);
  --layer.binding.picture;
  ++layer.sourceInfo.informationGeneration;
  assert(r.Prepare(layer,8,true)==FrameStatus::Busy);
  assert(r.Prepare(layer,9,true)==FrameStatus::Ready);
  assert(!r.m_playerLedCpu);
}
'''.replace('CPU_CLEAR_METHOD', body(renderer, 'void CDVBridgeGLES::ResetPlayerLedCpu()')).replace('BLOCK', block).replace('PENDING', body(renderer, 'bool CDVBridgeGLES::PlayerLedCpuPending() const'))})

    def test_cpu_carrier_wait_preserves_unready_and_failed_heads(self):
        source = (TREE / 'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        take = body(source, 'CDVBridgeGLES::TakePlayerLedCpu()')
        run(self, {'test.cpp': r'''
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <memory>
#include <mutex>
#include <optional>
#include <utility>
struct Renderer
{
  struct Carrier {int buffer=5;};
  struct Slot
  {
    std::optional<int> frame=17;
    double pts=0;
    double renderPts=42;
    std::shared_ptr<Carrier> carrier=std::make_shared<Carrier>();
    int acquire=31;
    bool packed=false;
  };
  struct PlayerLedCpu
  {
    Slot slots[2];
    std::deque<unsigned> queue{0};
    std::mutex mutex;
    std::condition_variable_any changed;
    std::optional<std::chrono::steady_clock::time_point> primeUntil;
    bool failed=false;
  };
  struct PlayerLedCpuOutput
  {
    int frame;
    double pts;
    double renderPts{};
    int buffer;
    std::shared_ptr<Carrier> carrier;
    int acquire;
  };
  std::unique_ptr<PlayerLedCpu> m_playerLedCpu=std::make_unique<PlayerLedCpu>();
  bool PlayerLedCpuPending() const {return !m_playerLedCpu->queue.empty();}
  std::optional<PlayerLedCpuOutput> Take() TAKE
};
int main()
{
  Renderer r;
  auto& cpu=*r.m_playerLedCpu;
  assert(!r.Take() && cpu.queue.size()==1 && cpu.slots[0].acquire==31);
  cpu.slots[0].packed=true;
  cpu.failed=true;
  assert(!r.Take() && cpu.queue.size()==1 && cpu.slots[0].acquire==31);
  cpu.failed=false;
  cpu.primeUntil=std::chrono::steady_clock::now()+std::chrono::seconds(1);
  assert(!r.Take() && cpu.queue.size()==1);
  cpu.queue.push_back(1);
  assert(!r.Take() && cpu.queue.size()==2);
  cpu.slots[1].packed=true;
  auto frame=r.Take();
  assert(frame && frame->frame==17 && frame->acquire==31 && cpu.queue.size()==1);
  assert(frame->renderPts==42);
  assert(cpu.slots[0].acquire==-1 && *cpu.primeUntil<=std::chrono::steady_clock::now());
  assert(r.Take() && cpu.queue.empty());
  // A short or starved stream can drain its single prepared carrier.
  cpu.queue.push_back(0);
  cpu.slots[0].packed=true;
  cpu.slots[0].frame=19;
  cpu.slots[0].carrier=std::make_shared<Renderer::Carrier>();
  cpu.primeUntil=std::chrono::steady_clock::now();
  assert(r.Take()->frame==19 && cpu.queue.empty() && *cpu.primeUntil<=std::chrono::steady_clock::now());
}
'''.replace('TAKE',take)})

    def test_cpu_preparation_retires_a_completed_scanout_without_waiting(self):
        source = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        render = body(source, 'bool CWinSystemGbmGLESContext::RenderDVBridge(')
        start = render.index('  if (!BeginDVBridge()')
        retire = render[start:render.index('  const auto capture',start)]
        run(self, {'test.cpp': r'''
#include <cassert>
struct Window
{
  struct Bridge
  {
    bool pending=true;
    bool PlayerLedCpuPending() const {return pending;}
    bool SetSDROutputRange(bool) {assert(false); return false;}
  } bridge;
  Bridge* m_dvBridge=&bridge;
  bool ready=true,async=true,signalled=false,rejected=false;
  bool m_sdrConversion=false;
  bool UseLimitedColor() const {return false;}
  int polls=0,leases=4;
  bool BeginDVBridge() const {return ready;}
  bool CB1AsyncAvailable() const {return async;}
  bool CompleteDVBridgePage(int timeout)
  {
    assert(timeout==0);
    ++polls;
    if (!signalled) return false;
    --leases;
    if (rejected) {async=false;return false;}
    return true;
  }
  bool Prepare()
  {
    RETIRE
    return true;
  }
};
int main()
{
  Window w;
  assert(w.Prepare() && w.polls==1 && w.leases==4);
  w.signalled=true;
  assert(w.Prepare() && w.polls==2 && w.leases==3);
  w.rejected=true;
  assert(!w.Prepare() && w.polls==3);
  w.bridge.pending=false;
  assert(w.Prepare() && w.polls==3);
  w.ready=false;
  assert(!w.Prepare() && w.polls==3);
}
'''.replace('RETIRE',retire)})

    def test_seek_retires_only_unsubmitted_carriers(self):
        renderer = (TREE / 'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        current = body(renderer, 'bool CDVBridgeGLES::PlayerLedCpuCurrent(')
        window = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        present = body(window, 'bool CWinSystemGbmGLESContext::PresentPlayerLedFrame()')
        start = present.index('  if (m_dvBridge->PlayerLedCpuPending())')
        queue = present[start:present.index('  bool accepted', start)]
        present_cpu = body(window, 'void CWinSystemGbmGLESContext::PresentPlayerLedCpu(')
        after_wait = present_cpu[1:present_cpu.index('  const auto& requested')]
        run(self, {'test.cpp': r'''
#include <cassert>
#include <cstdint>
#include <deque>
#include <optional>
uint64_t generation=4;
int closed=-1;
int close(int fd) { closed=fd; return 0; }
struct Bridge
{
  struct Frame {struct {uint64_t informationGeneration;} source;} frame{{4}};
  struct Output {Frame frame; int acquire=31;};
  bool seekOnTake=false;
  std::optional<Output> TakePlayerLedCpu()
  {
    if (seekOnTake) ++generation;
    return Output{frame};
  }
  struct Cpu {struct {Frame* frame;} slots[1]; std::deque<unsigned> queue{0};} cpu{{{&frame}}};
  Cpu* m_playerLedCpu{&cpu};
  bool PlayerLedCpuPending() const { return !cpu.queue.empty(); }
  bool PlayerLedCpuCurrent(uint64_t generation) const CURRENT
};
struct CServiceBroker
{
  static CServiceBroker GetDataCacheCore() { return {}; }
  uint64_t GetVideoProcessingGeneration() const { return generation; }
};
struct Window
{
  Bridge bridge;
  Bridge* m_dvBridge{&bridge};
  unsigned queued=0, acceptedByKms=1;
  void DiscardDVBridgeFrame() { bridge.cpu.queue.clear(); }
  void PresentPlayerLedCpu(int) { AFTER_WAIT ++queued; }
  bool present()
  {
    const int transport=2;
    QUEUE
    return false;
  }
};
int main()
{
  Window w;
  assert(w.present() && w.queued==1 && w.acceptedByKms==1);
  generation=5;
  assert(w.present() && w.queued==1 && w.acceptedByKms==1 && !w.bridge.PlayerLedCpuPending());
  w.bridge.frame.source.informationGeneration=5;
  w.bridge.cpu.queue.push_back(0);
  assert(w.present() && w.queued==2 && w.acceptedByKms==1);
  w.bridge.seekOnTake=true;
  assert(w.present() && w.queued==2 && w.acceptedByKms==1);
  assert(closed==31 && !w.bridge.PlayerLedCpuPending());
}
'''.replace('CURRENT', current).replace('QUEUE', queue).replace('AFTER_WAIT', after_wait)})

    def test_panel_reuses_the_fixed_layout(self):
        path = ROOT / 'projects/Generic/filesystem/usr/share/kodi/media/cb1/IncludesDVProcessInfo.xml'
        panel = ET.parse(path)
        output = panel.find('./variable[@name="DVOutputFormat"]/value')
        self.assertEqual(output.text, '$LOCALIZE[41344]')
        menu = (TREE / 'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        strings = (TREE / 'addons/resource.language.en_gb/resources/strings.po').read_text()
        self.assertIn('video.output.lldv ? strings.Get(41344)', menu)
        self.assertIn('msgctxt "#41344"\nmsgid "Dolby Vision Player-led"', strings)
        self.assertIn('msgctxt "#41221"\nmsgid "Dolby Vision LLDV Reference"', strings)
        self.assertIn('msgctxt "#42670"\nmsgid "Peak exceeds display target"', strings)
        self.assertIn('msgctxt "#42671"\nmsgid "Calibration LUT target mismatch"', strings)
        self.assertIn('row.SetLabel2(strings.Get(42670))', menu)
        self.assertIn('row.SetLabel2(strings.Get(42671))', menu)
        # No new connector ioctls for the active-row receipt on every GUI frame.
        sheet = body(menu, 'QuickSwitchPage ShowCurveChoices(')
        callback = sheet[sheet.index('dialog.SetPlaybackReceipt('):sheet.index('dialog.Open();')]
        self.assertNotIn('ReadCurveTarget(', callback)
        self.assertIn('!= rows[row].target', sheet)
        self.assertIn('LldvTargetToken(curve->target)', menu)
        rows = panel.findall('./include[@name="DVRenderingFields"]//include[@content="DVInfoRow"]')
        self.assertTrue(any(row.find('./param[@name="value"]').get('value').endswith('Property(DV.LocalCM4)]')
                            for row in rows))
