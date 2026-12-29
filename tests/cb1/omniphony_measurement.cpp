/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "cores/VideoPlayer/OmniphonyTuning.h"
#include "network/httprequesthandler/CB1StudioProtocol.h"
#include <cassert>
#include <iostream>

using namespace KODI::AUDIO::OMNIPHONY;
namespace api=CB1::Studio;
using Json=ROOM::Json;

int main(int argc, char** argv)
{
  assert(argc==2);
  const std::string base=argv[1];
  Json request{{"op","omniMeasure"},{"version",1},{"action","start"},{"job","42"}};
  assert(!api::DecodeRequestIdentifiers(request));
  request["confirmed"]=false;
  assert(!api::DecodeRequestIdentifiers(request));
  request["confirmed"]=true;
  assert(api::DecodeRequestIdentifiers(request));
  request["path"]="foreign";
  assert(!api::DecodeRequestIdentifiers(request));
  request={{"op","omniMeasure"},{"version",1},{"action","prepare"},{"job","42"},
           {"input","Mic"},{"channel",1},{"channels",6}};
  assert(api::DecodeRequestIdentifiers(request));
  for (auto k : {0,-1,65,1234567})
  {
    request["channel"]=k;
    assert(!api::DecodeRequestIdentifiers(request));
  }
  for(int n : {6,8})
  {
    ROOM::Bank result;
    auto factory=ROOM::Load(base,n);
    auto tuning=TUNING::Default(n);
    assert(TUNING::Flat(tuning,n));
    tuning["controls"]["FL"]["gain"]=-1.;
    assert(!TUNING::Flat(tuning,n));
    auto measured=factory;
    measured["device"]="virtual PCM";
    const float impulse=1.f;
    const auto sample=Base64::Encode(std::string(reinterpret_cast<const char*>(&impulse),4));
    for (const auto& channel:ROOM::Names(n))
    {
      if(channel=="LFE")
        continue;
      measured["filters"][channel]=sample;
      measured["alignment"][channel]={{"gain_db",-6.020599913279624},
                                     {"delay_ms",channel=="FL"? 2.5:0.}};
    }
    assert(ROOM::Decode(measured,n,result) && result.aligned && result.tailFrames==120);
    assert(result.fir[3].empty() && result.fir[0].size()==121);
    for(const auto& taps:result.fir)
      if(!taps.empty())
        assert(taps.back()==.5f && static_cast<size_t>(std::count(taps.begin(),taps.end(),0.f))==taps.size()-1);
    auto bad=measured;
    bad["alignment"]["FL"]["delay_ms"]=50.01;
    assert(!ROOM::Decode(bad,n,result));
    bad=measured;
    bad["alignment"]["FL"]["gain_db"]=1.;
    assert(!ROOM::Decode(bad,n,result));
    bad=measured;
    bad["alignment"].erase("FL");
    assert(!ROOM::Decode(bad,n,result));
    bad=measured;
    bad["alignment"]["LFE"]=bad["alignment"]["FR"];
    bad["filters"]["LFE"]=sample;
    assert(!ROOM::Decode(bad,n,result));
    assert(!ROOM::Store(base,n,measured));
    assert(ROOM::StoreLocked(base,n,measured));
    assert(!ROOM::StoreLocked(base,n,measured));
    assert(ROOM::Load(base,n).at("alignment")==measured.at("alignment"));
    factory["revision"]=1u;
    assert(ROOM::StoreLocked(base,n,factory));
    assert(ROOM::Decode(ROOM::Load(base,n),n,result));
    assert(!result.aligned && result.fir.empty() && result.revision==2);
    std::cout<<n<<"ch: generation, gain, delay, LFE, undo verified\n";
  }
}
