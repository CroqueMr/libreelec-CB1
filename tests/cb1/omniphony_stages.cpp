/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "OmniphonySession.h"

#include <cassert>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>

using namespace KODI::AUDIO::OMNIPHONY;
namespace fs = std::filesystem;
int main(int argc, char** argv)
{
  assert(argc==5);
  const fs::path cfg=argv[1], fixture=argv[2], temp=argv[3];
  const std::string bridge=argv[4];
  constexpr uint8_t input[2]={0,1};
  for (int n : {6,8})
  {
    Session s;
    const auto layout=temp/"delay.yaml";
    std::ifstream in(cfg/(n==6 ? "5.1.yaml" : "7.1.yaml"));
    std::string yaml((std::istreambuf_iterator<char>(in)),{});
    yaml.replace(yaml.find("delay_ms: 0"),11,"delay_ms: 10");
    std::ofstream(layout)<<yaml;
    assert(s.Open(nullptr,48000,cfg/"speakers.yaml",layout,bridge,false,10.));
    std::vector<float> b(4096);
    assert(s.PCM(b.data(),2048,input,2));
    b[0]=b[4094]=.25;
    assert(s.PCM(b.data(),2048,input,2));
    size_t i=0;
    do
    {
      for (size_t j=0;j<s.Frames();++i,++j)
        assert(std::abs(s.Data()[j*n] - (i==480 || i==2527 ? .25 : 0))<.0001);
      assert(s.Finish());
    } while (s.Frames());
    assert(i==2528);
    std::cout<<n<<"ch +10ms final sample="<<i-1<<" OK"<<std::endl;
  }
  for (const char* path : {"Pulse.sofa","chunked_multispeaker_brir.sofa","rows_multispeaker_brir.sofa","bad.sofa"})
  {
    Session s;
    const auto file=temp/"ears.yaml";
    const bool room=std::string(path).find("brir")!=std::string::npos;
    const bool bad=path==std::string("bad.sofa");
    if (bad) std::ofstream(temp/path)<<"not a SOFA";
    std::ofstream(file)<<"render:\n  osc: false\n  binaural:\n    output_mode: binaural\n"
                       <<"    mode: "<<(room?"cascaded":"direct")<<"\n"
                       <<"    hrir_source: "<<(room?"brir":"sofa")<<"\n"
                       <<"    "<<(room?"brir_sofa_path":"hrtf_sofa_path")<<": "<<(bad?temp:fixture)/path<<"\n";
    bool opened=s.Open(nullptr,48000,file,cfg/"7.1.yaml",bridge,true,0.,room);
    std::vector<float> b(4096);
    unsigned latency=0;
    for(int i=0;i<50 && opened;++i)
    {
      b[0]=i==1 ? .5 : 0;
      opened=s.PCM(b.data(),2048,input,2);
      if(!i)latency=s.Latency();
      assert(s.Latency()==latency);
    }
    if (opened)
    {
      for (int repeat=0;repeat<2;++repeat)
      {
        s.Reset();
        size_t rendered=0;
        for(int i=0;i<3;++i)
        {
          assert(s.PCM(b.data(),128,input,2) && s.Latency()==latency);
          if(!i) assert(!s.Frames());
          rendered+=s.Frames();
        }
        do
        {
          assert(s.Finish());
          rendered+=s.Frames();
        } while(s.Frames());
        assert(rendered==384 && s.Finish() && !s.Frames());
      }
    }
    std::cout<<path<<" valid="<<opened<<" latency="<<latency<<std::endl;
    assert(opened!=bad);
  }
  uint64_t cursor=0;
  char message[640];
  int seen=0;
  const auto& api=Library();
  while(api.read_log(&cursor,message,sizeof(message))>0)
    assert(++seen<=512);
  assert(seen);
  std::cout<<"relayed "<<seen<<" records"<<std::endl;
}
