// SPDX-License-Identifier: GPL-2.0-or-later
#include "MvHevc.h"

#include <cassert>
#include <initializer_list>

using namespace KODI::VIDEO::MVHEVC;
using Bytes = std::vector<uint8_t>;

static Bytes Vps(unsigned int scalability = 1 << 14, unsigned int viewsMinusOne = 1)
{
  Bytes rbsp;
  unsigned int pos = 0;
  auto bits = [&](unsigned int value, unsigned int count)
  {
    while (count--)
    {
      if (!(pos % 8))
        rbsp.push_back(0);
      rbsp.back() |= ((value >> count) & 1) << (7 - pos % 8);
      ++pos;
    }
  };
  bits(0, 4); bits(1, 1); bits(1, 1); bits(viewsMinusOne, 6);
  bits(0, 3); bits(1, 1); bits(0xffff, 16);
  for (int i = 0; i < 12; ++i)
    bits(0, 8);
  bits(0, 1); bits(7, 3); bits(1, 6); bits(1, 1);
  bits(0, 1); bits(1, 1);
  while (pos % 8)
    bits(1, 1);
  bits(0, 8); bits(0, 1); bits(scalability, 16);
  bits(0, 3); bits(0, 1); bits(1, 1);
  bits(1, 1);

  Bytes nal{64, 1};
  unsigned int zeros = 0;
  for (auto byte : rbsp)
  {
    if (zeros == 2 && byte <= 3)
    {
      nal.push_back(3);
      zeros = 0;
    }
    nal.push_back(byte);
    zeros = byte ? 0 : zeros + 1;
  }
  return nal;
}

static Bytes Record(std::initializer_list<Bytes> nals)
{
  Bytes data(23);
  data[0] = 1;
  data[21] = 3;
  data[22] = nals.size();
  for (const auto& nal : nals)
  {
    data.insert(data.end(), {static_cast<uint8_t>(nal[0] >> 1), 0, 1, 0,
                             static_cast<uint8_t>(nal.size())});
    data.insert(data.end(), nal.begin(), nal.end());
  }
  return data;
}

static Bytes Packet(std::initializer_list<Bytes> nals)
{
  Bytes data;
  for (const auto& nal : nals)
  {
    data.insert(data.end(), {0, 0, 0, static_cast<uint8_t>(nal.size())});
    data.insert(data.end(), nal.begin(), nal.end());
  }
  return data;
}

int main()
{
  const auto base = Vps();
  const Bytes sps{66, 9, 0x80}, pps{68, 9, 0x80}, slice{2, 9, 0x80};
  const auto reduced = Record({base});
  const auto complete = Record({base, sps, pps});
  assert(MvHevcDeclaredLayer(reduced.data(), reduced.size()) == 1);
  assert(!MvHevcSecondLayer(reduced.data(), reduced.size()));
  assert(MvHevcSecondLayer(complete.data(), complete.size()) == 1);
  assert(!MvHevcDeclaredLayer(complete.data(), complete.size() - 1));
  assert(!MvHevcSecondLayer(complete.data(), complete.size() - 1));
  for (const auto& unsupported : {Vps(1 << 13), Vps(1 << 14, 2)})
  {
    const auto record = Record({unsupported, sps, pps});
    assert(!MvHevcDeclaredLayer(record.data(), record.size()));
  }

  InBandSearch search{};
  const auto setsOnly = Packet({sps, pps, sps});
  const Bytes baseIdr{38, 1, 0x80}, baseInter{2, 1, 0x80};
  const auto firstImage = Packet({baseIdr, slice});
  assert(LookInPacket(search, setsOnly.data(), setsOnly.size()) == InBand::LOOKING);
  assert(search.sps.size() == 1);
  assert(LookInPacket(search, firstImage.data(), firstImage.size()) == InBand::FOUND);
  const auto restored = HvccWithSets(reduced.data(), reduced.size(), search);
  assert(MvHevcSecondLayer(restored.data(), restored.size()) == 1);
  search = {};
  assert(LookInPacket(search, firstImage.data(), firstImage.size()) == InBand::NOT_THERE);
  assert(LookInPacket(search, firstImage.data(), firstImage.size() - 1) == InBand::NOT_THERE);
  const auto singleAccessUnit = Packet({baseIdr, sps, pps, slice});
  search = {};
  assert(LookInPacket(search, singleAccessUnit.data(), singleAccessUnit.size()) == InBand::FOUND);
  const auto nonKey = Packet({baseInter, sps, pps, slice});
  search = {};
  assert(LookInPacket(search, nonKey.data(), nonKey.size()) == InBand::NOT_THERE);
  const auto baseOnly = Packet({baseIdr});
  search = {};
  assert(LookInPacket(search, baseOnly.data(), baseOnly.size()) == InBand::NOT_THERE);
}
