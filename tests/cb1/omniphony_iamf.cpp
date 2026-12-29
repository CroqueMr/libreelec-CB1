/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "OmniphonySession.h"

#include <cassert>
#include <cmath>
#include <cstdio>
#include <vector>

// Single simple-profile stereo LPCM substream. Separate descriptor and
// temporal OBUs exercise the stream parser without media files.
using Packet = std::vector<uint8_t>;
Packet Obu(uint8_t kind, const Packet& payload)
{
  const auto length = payload.size();
  assert(length < 16384);
  Packet packet{static_cast<uint8_t>(kind << 3),
                static_cast<uint8_t>(length < 128 ? length : (length & 127) | 128)};
  if (length >= 128)
    packet.push_back(length >> 7);
  for (auto v : payload) packet.push_back(v);
  return packet;
}

int main(int argc, char** argv)
{
  assert(argc==3);
  const std::string root = argv[1];
  for (const int outputs : {6,8,2})
  {
    using namespace KODI::AUDIO::OMNIPHONY;
    Session s;
    assert(s.Open("iamf", 48000, root+(outputs==2?"/headphones.yaml":"/speakers.yaml"),
                  root+(outputs==6?"/5.1.yaml":"/7.1.yaml"), argv[2],outputs==2));
    std::vector<Packet> packets = {
        Obu(31,{'i','a','m','f',0,1}),
        Obu(0,{0,'i','p','c','m',0xe0,3,0,0,1,16,0,0,0xbb,0x80}),
        Obu(1,{1,0,0,1,0,0,32,16,1,1}),
        Obu(2,{42,0,1,1,1,0,0, 7,0x80,0xf7,2,128,0,0,
               8,0x80,0xf7,2,128,0,0,1,0x84,0,0,0,0,0})};
    for (int i=0; i<100; ++i)
    {
      Packet pcm(480*4);
      for (int j=0; j<480; ++j)
      {
        const auto tone = static_cast<int16_t>(3000*std::sin(j*3.141592653589793/24));
        pcm[4*j] = tone&255;
        pcm[4*j+1] = static_cast<uint16_t>(tone)>>8;
      }
      packets.emplace_back(Obu(5,{}));
      packets.emplace_back(Obu(6,pcm));
    }
    for (int fragments : {1, 3})
    {
      s.Reset();
      size_t count = 0;
      double energy[8]{};
      auto collect = [&] {
        for (size_t j=0; j<s.Frames(); ++j)
          for (int k=0; k<outputs; ++k)
          {
            const double value = s.Data()[j*outputs+k];
            assert(std::isfinite(value) && std::abs(value)<1.);
            energy[k] += value*value;
          }
        count += s.Frames();
      };
      for (const auto& packet : packets)
      {
        const auto size = (packet.size()+fragments-1)/fragments;
        for (size_t p=0; p<packet.size(); p+=size)
        {
          assert(s.Packet(packet.data()+p,std::min(size,packet.size()-p),count));
          collect();
        }
      }
      for (int i=0; i<150; ++i)
      {
        assert(s.Finish());
        if (!s.Frames()) break;
        collect();
      }
      printf("IAMF LPCM %d ch fragments=%d frames=%zu L=%.5f R=%.5f\n",outputs,fragments,count,energy[0],energy[1]);
      fflush(stdout);
      assert(count==48000 && energy[0]>1. && energy[0]>energy[1]);
    }
  }
}
