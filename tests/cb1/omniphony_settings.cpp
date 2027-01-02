/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "cores/VideoPlayer/OmniphonyTuning.h"
#include "network/httprequesthandler/CB1StudioProtocol.h"
#include <cassert>
#include <iostream>

using namespace KODI::AUDIO::OMNIPHONY;
namespace api=CB1::Studio;
int main(int argc, char** argv)
{
  assert(argc==2);
  std::string base=argv[1];
  for (int n : {2,6,8})
  {
    auto t=TUNING::Load(base,n);
    assert(t==TUNING::Default(n));
    auto request=api::Json{{"op","omniSaveTuning"},{"channels",n},{"version",1},{"tuning",t}};
    api::EncodeIdentifiers(request);
    assert(request["tuning"]["revision"]=="0");
    assert(api::DecodeRequestIdentifiers(request) && request["tuning"]==t);
    auto invalid=t;
    invalid["controls"]["script"]="bad";
    assert(!TUNING::Store(base,n,invalid));
    if(n==2)
    {
      auto tracking=t;
      auto& c=tracking["controls"];
      assert(c.at("tracking")=="off");
      c.erase("tracking");
      assert(TUNING::Compile(tracking,base,n).is_object());
      auto dir=base+"/previous";
      assert(TUNING::Store(dir,n,tracking));
      assert(TUNING::Load(dir,n)["controls"].at("tracking")=="off");
      for (const auto* unsupported : {"", "osc", "SONY", "sony:1234"})
      {
        c["tracking"]=unsupported;
        assert(!TUNING::Store(base,n,tracking));
      }
      for (const auto* source : {"nx", "sony"})
      {
        c["tracking"]=source;
        auto audio=TUNING::Compile(tracking,base,n).at("render");
        assert(!audio.at("binaural").contains("head_tracking"));
        assert(audio.at("osc")==false);
      }
      auto recenter=api::Json{{"op","omniRecenter"},{"version",1},{"serial","1"},{"generation","2"}};
      auto stale=recenter;
      stale["generation"]="0";
      assert(api::DecodeRequestIdentifiers(recenter));
      assert(!api::DecodeRequestIdentifiers(stale));
      t["controls"]["source"]="brir";
      assert(!TUNING::Store(base,n,t));
      t["controls"]["source"]="saf";
      t["controls"]["mode"]="cascaded";
      t["controls"]["reflections"]=true;
    }
    else
    {
      auto test = t;
      for (auto& ch : test["controls"])
        ch["delay"]=1;
      assert(!TUNING::Store(base,n,test));
      test["controls"]["FL"]["delay"]=0;
      test["controls"]["FL"]["cutoff"]=80;
      assert(!TUNING::Store(base,n,test));
      for (auto& ch : test["controls"])
        ch["cutoff"]=80;
      for(auto& channel:test["controls"])channel["delay"]=0;
      auto low=TUNING::Compile(test,base,n);
      std::ofstream(base+std::string("/low")+std::to_string(n)+".yaml")<<low.dump();
      assert(low["speakers"][3]["spatialize"]==true && low["speakers"][3]["freq_high"]==80 &&
             low["speakers"][0]["freq_low"]==80);
      t["controls"]["FL"]["gain"]=10;
      assert(!TUNING::Store(base,n,t));
      t["controls"]["FL"]["gain"]=-6.;
    }
    assert(TUNING::Store(base,n,t));
    assert(!TUNING::Store(base,n,t));
    auto reread=TUNING::Load(base,n);
    assert(reread.at("revision")==1 && reread.at("controls")==t.at("controls"));
  }
  assert(ROOM::SameDevice("ALSA:hdmi:CARD=A,DEV=0,AES3=0x02","ALSA:hdmi:CARD=A,DEV=0,AES3=0x0a"));
  assert(!ROOM::SameDevice("ALSA:hdmi:CARD=A,DEV=0,AES3=0x02","ALSA:hdmi:CARD=A,DEV=1,AES3=0x0a"));
  assert(!ROOM::SameDevice("",""));
  for (int n : {2,3,6,8})
  {
    auto b=ROOM::Load(base,n);
    b["device"]="ALSA:QA";
    b["filters"]["FL"]="AAAAPw==";
    api::Json data{{"op","omniSaveRoom"},{"version",1},{"channels",n},{"bank",b}};
    api::EncodeIdentifiers(data);
    assert(api::DecodeRequestIdentifiers(data) && data["bank"]==b);
    assert(ROOM::Store(base,n,data["bank"]) && !ROOM::Store(base,n,b));
    b=ROOM::Load(base,n);
    ROOM::Bank channels;
    assert(ROOM::Decode(b,n,channels) && channels.revision==1 &&
           channels.fir.at(0).at(0)==.5f && channels.fir.at(1).empty());
    for (const auto* bad : {"","AAAAAA==","AAAAfw==","AADAfw==","AAAAPw="})
    {
      b["filters"]["FL"]=bad;
      assert(!ROOM::Store(base,n,b));
    }
  }
  std::cout<<"settings and room round trips pass\n";
}
