/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "cores/VideoPlayer/OmniphonyControl.h"
#include "cores/VideoPlayer/OmniphonyTuning.h"
#include "OmniphonySession.h"
#include "dialogs/OmniphonyScope.h"
#include "network/httprequesthandler/CB1StudioProtocol.h"

#include <cassert>
#include <iostream>

using namespace KODI::AUDIO::OMNIPHONY;
namespace tune = TUNING;
namespace api = CB1::Studio;
using Json = tune::Json;

int main(int argc, char** argv)
{
  assert(argc==4);
  const std::string base=argv[1], cfg=argv[2], bridge=argv[3];

  auto centre = Json{{"op","omniSet"},{"version",1},{"scope","centre"},
                     {"serial","2"},{"generation","4"},{"centre",3}};
  auto request=centre;
  assert(api::DecodeRequestIdentifiers(request));
  centre["centre"]=31;
  assert(!api::DecodeRequestIdentifiers(centre));

  // The head turns in the room, opposite to the renderer's world rotation.
  const auto forward = ListenerOrientation({1.f,0.f,0.f,0.f}).front;
  assert(forward.x==0 && forward.y==1 && forward.z==0);
  for (float side : {-1.f,1.f})
  {
    const auto axes = ListenerOrientation({.70710678f,0.f,0.f,side*.70710678f});
    assert(std::abs(axes.front.x-side)<1e-5f && std::abs(axes.front.y)<1e-5f);
    assert(std::abs(axes.right.y+side)<1e-5f && axes.up.z==1);
  }

  History scope;
  Snapshot stream;
  stream.active=SPEAKERS;
  stream.channels=6;
  stream.generation=1;
  stream.levels[2]=.75f;
  stream.rms=.25f;
  for(unsigned ms=0;ms<=12000;ms+=40)
  {
    ++stream.sequence;
    scope.Update(stream,ms);
  }
  assert(scope.points.front().time>=2000 && scope.points.back().time==12000);
  assert(scope.points.back().mixPeak==.75f && scope.points.back().mixRms==.25f);
  stream.stereo=std::make_shared<CAEStereoTrim>();
  stream.stereo->channel[1].peak=.5f;
  stream.stereo->rms=.2f;
  stream.stereo->blocks=1;
  ++stream.generation;
  scope.Update(stream,12100);
  assert(scope.points.size()==1 && scope.points.back().mixPeak==.5f);
  assert(scope.points.back().mixRms==.2f && scope.points.back().peak==.75f);
  stream.active=KODI_AUDIO;
  scope.Update(stream,12200);
  assert(scope.points.empty());

  CAEStereoTrim stereo;
  stereo.channel[0].gain=.5f;
  stereo.channel[1].delayMs=1;
  float buffer[128]={1,1};
  stereo.Apply(buffer,buffer+1,2,32,48000);
  assert(buffer[0]==.5f && buffer[1]==0);
  stereo.Apply(buffer+64,buffer+65,2,32,48000);
  assert(buffer[97]==1.f && stereo.channel[1].peak==1.f);
  stereo.Reset();
  float left[128]={1},right[128]={1};
  stereo.Apply(left,right,1,128,96000);
  assert(left[0]==.5f && right[96]==1.f && right[0]==0);
  stereo.channel[1].delayMs=50;
  stereo.Reset();
  float frame[2]={1,1};
  stereo.Apply(frame,frame+1,2,1,192000);
  stereo.Reset();
  for(int i=0;i<9602;++i)
  {
    frame[0]=frame[1]=0;
    stereo.Apply(frame,frame+1,2,1,192000);
    assert(!frame[1]);
  }

  for (int n : {2,6,8,tune::STEREO})
  {
    auto t=tune::Default(n);
    auto& p=t["processing"];
    for(const auto& [key,invalid] : std::vector<std::pair<std::string,Json>>{
            {"master",12.5},{"master","3"},{"drc","loud"},{"weight",-1},{"automatic",1},
            {"ceiling",1},{"osc",true}})
    {
      auto bad=t;
      bad["processing"][key]=invalid;
      assert(!tune::Compile(bad,base,n).is_object());
    }
    if(n!=tune::STEREO)
    {
      auto legacy=t;
      legacy.erase("processing");
      legacy["revision"]=3u;
      const auto path=tune::Path(base,n);
      std::filesystem::create_directories(path.parent_path());
      std::ofstream(path)<<tune::Compile(legacy,base,n).dump();
      t["revision"]=3u;
      assert(tune::Load(base,n)==t);
    }
    p["master"]=-6.;
    p["automatic"]=true;
    p["ceiling"]=-2.;
    p["dialnorm"]=true;
    p["weight"]=60;
    p["drc"]="standard/line";
    if(n==6 || n==8)
    {
      auto bad=t;
      bad["controls"]["FL"]["xyz"]={0,0,0};
      assert(!tune::Compile(bad,base,n).is_object());
      bad["controls"]["FL"]["xyz"]={16,0,0};
      assert(!tune::Compile(bad,base,n).is_object());
      p["perSpeaker"]=true;
      p["crossover"]="fir";
      p["phantom"]="spectral";
      p["distance"]="linear";
      p["diffuse"]=true;
      for(auto& c:t["controls"])c["cutoff"]=80;
      t["controls"]["FL"]["cutoff"]=100;
      t["controls"]["FL"]["xyz"]={-1,2,0};
      const auto compiled=tune::Compile(t,base,n);
      assert(compiled["speakers"][0]["freq_low"]==100);
      assert(compiled["speakers"][0]["x"]==-.5);
      assert(compiled["radius_m"]==2);
      assert(!tune::Flat(t,n));
    }
    if(n==2)
    {
      t["controls"]["reflections"]=true;
      t["controls"]["reverb"]=true;
      p["invert"]=true;
      p["smoothing"]=30;
      p["lfe"]=5;
      assert(tune::Compile(t,base,n)["render"]["binaural"]["head_tracking"]["smoothing"]==.3);
    }
    assert(tune::Store(base,n,t));
    assert(!tune::Store(base,n,t));
    assert(tune::Load(base,n)["processing"]==p);
    const auto path=tune::Path(base,n).string();
    auto speakers=n==2 ? cfg+"/7.1.yaml" : n==tune::STEREO ? cfg+"/5.1.yaml" : path;
    Session session;
    assert(session.Open(nullptr,48000,path,speakers,bridge,n==2));
    Snapshot meter;
    session.GainMeter(meter);
    assert(meter.gainValid && std::abs(meter.effective+6)<.001f);
    GainSettings previous{1,-6,-2,true}, next{2,3,-2,true};
    assert(session.UpdateGain(previous,next));
    session.GainMeter(meter);
    assert(std::abs(meter.effective-3)<.001f);
    constexpr uint8_t input[]={0,1};
    std::vector<float> pcm(4096);
    pcm[180]=n==tune::STEREO ? 1.f : .5f;
    size_t produced=0;
    for(int i=0;i<5;++i)
    {
      assert(session.PCM(pcm.data(),2048,input,2));
      produced+=session.Frames();
      for(size_t j=0;j<session.Frames()*session.Channels();++j)
        assert(std::isfinite(session.Data()[j]));
    }
    for (int i=0;i<16;++i)
    {
      assert(session.Finish());
      if (!session.Frames())
        break;
      produced+=session.Frames();
    }
    assert(produced==5 * 2048);
    if(n==tune::STEREO)
    {
      session.GainMeter(meter);
      assert(meter.clips>0 && meter.effective<3);
    }
    std::cout<<"route "<<n<<" latency "<<session.Latency()<<std::endl;
    if(n==6||n==8)assert(session.Latency()>0);
  }
}
