/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "OmniphonySession.h"

#include <arpa/inet.h>
#include <cassert>
#include <chrono>
#include <cstring>
#include <fstream>
#include <iostream>
#include <thread>
#include <unistd.h>

using namespace KODI::AUDIO::OMNIPHONY;
using namespace std::chrono_literals;

// Use only a local test sender. The helper is the real omniphony-tracker.
int main(int argc, char** argv)
{
  assert(argc==4);
  const int probe=socket(AF_INET,SOCK_DGRAM|SOCK_CLOEXEC,0);
  sockaddr_in target{};
  target.sin_family=AF_INET;
  target.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
  socklen_t len=sizeof(target);
  assert(bind(probe,reinterpret_cast<sockaddr*>(&target),len)==0);
  assert(getsockname(probe,reinterpret_cast<sockaddr*>(&target),&len)==0);
  close(probe);
  std::ofstream(argv[1]) << "render:\n  osc: false\n  binaural:\n    output_mode: binaural\n"
                            "    mode: direct\n    hrir_source: saf\n"
                            "    head_tracking:\n      source: osc\n      sony_port: "
                         << ntohs(target.sin_port) << '\n';
  const int fd=socket(AF_INET,SOCK_DGRAM|SOCK_CLOEXEC,0);
  auto pose=[&](const char* json){
    assert(sendto(fd,json,strlen(json),0,reinterpret_cast<sockaddr*>(&target),len)>0);
    std::this_thread::sleep_for(15ms);
  };
  auto& lib=Library();
  assert(lib.Tracking());
  Session s;
  assert(s.Open(nullptr,48000,argv[1],argv[2],argv[3],true));
  auto control=s.Tracking();
  auto state=[&](){return lib.tracking_state(control.get());};
  auto recenter=[&](){return lib.tracking_recenter(control.get());};
  auto balance=[&](){
    std::vector<float> samples(4096,0.f);
    unsigned char ch[]={0,1};
    for (int i=0;i<6;++i)assert(s.PCM(samples.data(),2048,ch,2));
    samples[512]=samples[513]=.2f;
    assert(s.PCM(samples.data(),2048,ch,2));
    double left=0,right=0;
    for (size_t i=0;i<s.Frames();++i)
    {
      left+=std::pow(s.Data()[2*i],2);
      right+=std::pow(s.Data()[2*i+1],2);
    }
    assert(std::isfinite(left+right) && left>0 && right>0);
    return 10*std::log10(left/right);
  };
  assert(state()==0 && !recenter());
  assert(!lib.tracking_select(control.get(), 99));
  assert(lib.tracking_select(control.get(), 2));
  assert(state()==1 && !recenter());
  for (int i=0;i<14;++i)pose(R"({"version":2,"quaternion":[0,0,0,0]})");
  assert(state()==1);
  for (int i=0;i<150 && state()!=2;++i)pose(R"({"version":2,"quaternion":[1,0,0,0]})");
  assert(state()==2);
  const auto front=balance();
  for (int i=0;i<30;++i)pose(R"({"version":2,"quaternion":[0.707107,0,0,-0.707107]})");
  const auto opposite=balance();
  auto turn=[&](){pose(R"({"version":2,"quaternion":[0.707107,0,0,0.707107]})");};
  for (int i=0;i<30;++i)turn();
  const auto side=balance();
  assert(recenter());
  for (int i=0;i<12;++i)turn();
  const auto centred=balance();
  std::cout<<"Left/right dB front="<<front<<" opposite="<<opposite<<" side="<<side<<" recentered="<<centred<<std::endl;
  assert(std::abs(side-front)>1 && opposite*side<0 && std::abs(centred-front)<.1);
  std::this_thread::sleep_for(2600ms);
  assert(state()!=2 && !recenter());
  for(int i=0;i<80 && state()!=2;i++)turn();
  assert(state()==2);
  s.Discard();
  std::this_thread::sleep_for(50ms);
  assert(state()==-1 && !recenter());
  std::this_thread::sleep_for(6700ms);
  const int check=socket(AF_INET,SOCK_DGRAM|SOCK_CLOEXEC,0);
  assert(bind(check,reinterpret_cast<sockaddr*>(&target),len)==0);
  close(check);
  close(fd);
  std::cout<<"PASS loss, return, stale session and helper exit\n";
  const int blocker=socket(AF_INET,SOCK_DGRAM|SOCK_CLOEXEC,0);
  assert(bind(blocker,reinterpret_cast<sockaddr*>(&target),len)==0);
  assert(s.Open(nullptr,48000,argv[1],argv[2],argv[3],true));
  control=s.Tracking();
  assert(lib.tracking_select(control.get(),2));
  for (int i=0;i<80 && state()>=0;++i)std::this_thread::sleep_for(50ms);
  assert(state()<0 && !recenter());
  assert(std::abs(balance()-front)<.1);
  s.Discard();
  close(blocker);
  std::cout<<"PASS occupied sensor port, recenter denied, headphone audio unchanged\n";
}
