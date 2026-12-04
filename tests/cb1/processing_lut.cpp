/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "cores/VideoPlayer/CB1ProcessingLut.h"
#include "cores/VideoPlayer/CB1ToneCurveLibrary.h"

#include <cassert>
#include <cmath>
#include <fstream>
#include <limits>
#include <sstream>

using namespace CB1::Processing;
using namespace CB1::ToneCurves;

constexpr LutContract SDR{Route::SdrToSdr, LutPrimaries::Bt709, LutTransfer::Linear, 100};
constexpr LutContract HDR{Route::HdrToHdr10, LutPrimaries::Bt2020, LutTransfer::Linear, 1000};

std::shared_ptr<const Lut1D> Parse(const std::string& text, LutContract contract = SDR)
{
  std::istringstream stream(text);
  return Lut1D::ParseCube(stream, contract);
}

void TestInterpolation()
{
  const auto identity = Parse("# identity\nTITLE \"Rec.709 # reference\" # ignored\r\nLUT_1D_SIZE 3\r\n0 0 0\r\n.5 .5 .5\r\n1 1 1\r\n");
  assert(identity && identity->Identity() && identity->Matches(SDR) && !identity->Matches(HDR));
  assert(identity->DomainMin() == (LutRGB{0, 0, 0}));
  assert(identity->DomainMax() == (LutRGB{1, 1, 1}));
  assert(identity->Sample({.25f, .5f, .75f}) == (LutRGB{.25f, .5f, .75f}));
  assert(identity->Sample({-1, .5f, 2}) == (LutRGB{0, .5f, 1}));
  assert(!identity->Sample({0, std::numeric_limits<float>::quiet_NaN(), 1}));

  const auto channels = Parse("DOMAIN_MIN 0 .25 .5\nDOMAIN_MAX 1 .75 1\nLUT_1D_SIZE 3\n0 1 .25\n.5 0 .5\n1 .25 .75\n", HDR);
  assert(channels && !channels->Identity() && channels->Samples().size() == 3);
  assert(channels->Contract() == HDR && channels->Matches(HDR));
  assert(channels->Sample({.25f, .625f, .875f}) == (LutRGB{.25f, .125f, .625f}));
  assert(channels->Sample({0, 0, 1}) == (LutRGB{0, 1, .75f}));
  // Exact identity cannot hide a subtle but non-neutral correction.
  assert(!Parse("LUT_1D_SIZE 2\n0 0 0\n1 .9999999 1")->Identity());
  assert(!Parse("DOMAIN_MIN .25 .25 .25\nDOMAIN_MAX .75 .75 .75\nLUT_1D_SIZE 2\n.25 .25 .25\n.75 .75 .75")->Identity());
}

void TestInvalidCube()
{
  for (const auto* text : {
       "", "LUT_3D_SIZE 2\n0 0 0\n1 1 1",
       "LUT_1D_SIZE 2\nLUT_3D_SIZE 2\n0 0 0\n1 1 1",
       "LUT_1D_SIZE 2\nLUT_1D_SIZE 2\n0 0 0\n1 1 1",
       "LUT_1D_SIZE 1\n0 0 0", "LUT_1D_SIZE 4097\n0 0 0",
       "LUT_1D_SIZE -1", "LUT_1D_SIZE 2.0\n0 0 0\n1 1 1",
       "1 1 1\nLUT_1D_SIZE 2\n0 0 0", "LUT_1D_SIZE 2\n0 0 0",
       "LUT_1D_SIZE 2\n0 0 0\n1 1 1\n1 1 1",
       "LUT_1D_SIZE 2\n0 0 0\n1 1 1 1",
       "LUT_1D_SIZE 2\n0+0+0\n1 1 1", "LUT_1D_SIZE 2\n0 0 0\n1 nan 1",
       "LUT_1D_SIZE 2\n0 0 0\n1 inf 1", "LUT_1D_SIZE 2\n0 0 0\n1 1e100 1",
       "LUT_1D_SIZE 2\n0 0 0\n1 -.1 1", "LUT_1D_SIZE 2\n0 0 0\n1 1.01 1",
       "LUT_1D_SIZE 2\n0 0 0\n1 1 x", "LUT_1D_INPUT_RANGE 0 1\nLUT_1D_SIZE 2\n0 0 0\n1 1 1",
       "LUT_1D_SIZE 2\nDOMAIN_MIN 0 0 0\n0 0 0\n1 1 1",
       "DOMAIN_MIN 0 1 0\nDOMAIN_MAX 1 1 1\nLUT_1D_SIZE 2\n0 0 0\n1 1 1",
       "DOMAIN_MIN -1 0 0\nDOMAIN_MAX 1 1 1\nLUT_1D_SIZE 2\n0 0 0\n1 1 1",
       "DOMAIN_MIN 0 0 0\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\nLUT_1D_SIZE 2\n0 0 0\n1 1 1",
       "LUT_1D_SIZE 2\n0 0 0\nTITLE \"late\"\n1 1 1",
       "TITLE unfinished\nLUT_1D_SIZE 2\n0 0 0\n1 1 1",
       "TITLE \"unterminated\nLUT_1D_SIZE 2\n0 0 0\n1 1 1",
       "TITLE \"first\"\nTITLE \"second\"\nLUT_1D_SIZE 2\n0 0 0\n1 1 1"
     })
    assert(!Parse(text));
  const std::string valid = "LUT_1D_SIZE 2\n0 0 0\n1 1 1\n";
  assert(!Parse(std::string(1024 * 1024, '#') + "\n" + valid));
  assert(!Parse(valid, {static_cast<Route>(99), LutPrimaries::Bt709, LutTransfer::Linear, 100}));
  assert(!Parse(valid, {Route::SdrToSdr, static_cast<LutPrimaries>(99), LutTransfer::Linear, 100}));
  assert(!Parse(valid, {Route::SdrToSdr, LutPrimaries::Bt709, static_cast<LutTransfer>(99), 100}));
  assert(!Parse(valid, {Route::SdrToSdr, LutPrimaries::Bt709, LutTransfer::Linear, 1000}));
  assert(!Parse(valid, {Route::SdrToSdr, LutPrimaries::Bt709, LutTransfer::Linear,
                       std::numeric_limits<float>::infinity()}));

  std::string largest = "LUT_1D_SIZE 4096\n";
  for (int i=0; i<4096; ++i)
    largest += ".25 .5 .75\n";
  const auto bounded = Parse(largest);
  assert(bounded && bounded->Samples().size() == 4096);
  assert(bounded->Sample({0, .5f, 1}) == (LutRGB{.25f, .5f, .75f}));
}

void TestJson()
{
  auto original = Parse("DOMAIN_MIN 0 .25 .5\nDOMAIN_MAX .75 .75 1\nLUT_1D_SIZE 2\n.25 .5 .75\n1 0 .5", HDR);
  assert(original);
  const nlohmann::json encoded = original->Encode();
  const auto copy = Lut1D::Decode(nlohmann::json::parse(encoded.dump()));
  assert(copy && copy->Contract() == HDR);
  assert(copy->DomainMin() == original->DomainMin() && copy->DomainMax() == original->DomainMax());
  assert(copy->Samples() == original->Samples() && copy->Encode() == encoded);
  const auto valid = encoded;
  for (const auto* key : {"version", "route", "primaries", "transfer", "targetNits", "domainMin", "domainMax", "samples"})
  {
    auto corrupt = valid;
    corrupt.erase(key);
    assert(!Lut1D::Decode(corrupt));
  }
  auto reject = [&](const char* key, nlohmann::json value) {
    auto corrupt = valid;
    corrupt[key] = std::move(value);
    assert(!Lut1D::Decode(corrupt));
  };
  reject("version", 2);
  reject("route", 99);
  reject("route", 3.5);
  reject("primaries", "unknown");
  reject("transfer", "pq");
  reject("targetNits", 0);
  reject("targetNits", std::numeric_limits<float>::quiet_NaN());
  reject("domainMin", {0, 0});
  reject("domainMax", {0, 0, 0});
  reject("samples", {{{0, 0, 0}}});
  reject("samples", {{0, 0, 0}, {1, 1, 1, 1}});
  reject("samples", {{0, 0, 0}, {1, "1", 1}});
  reject("samples", {{0, 0, 0}, {1, 1.3, 1}});
  auto extra = valid;
  extra["filename"] = "not-part-of-the-value";
  assert(!Lut1D::Decode(extra));
  auto tooMany = nlohmann::json::array();
  for (int i=0; i<4097; ++i)
    tooMany.push_back({0, 0, 0});
  reject("samples", std::move(tooMany));
}

void TestLibrary(const std::string& path)
{
  std::ofstream(path) << R"({"version":2,"curves":[{"id":7,"revision":3,"route":3,"name":"Legacy","targetNits":1000,"points":[[0,0],[10000,1000]]}],"assignments":{},"lastId":7})";
  Library store(path);
  Snapshot snapshot;
  assert(store.Read(snapshot) && snapshot.Find(7) && !snapshot.Find(7)->lut);

  Curve identity;
  identity.name = "Identity LUT";
  identity.route = Route::SdrToSdr;
  identity.targetNits = 100;
  identity.gamut = 1;
  identity.points = {{0, 0}, {100, 100}};
  identity.lut = Parse("LUT_1D_SIZE 2\n0 0 0\n1 1 1");
  assert(identity.lut && identity.lut->Identity());
  assert(store.SaveNew(identity) == Result::Ok && identity.id > 7);
  assert(store.Assign(CurveCircuit::SdrRendering, identity.id) == Result::Ok);

  Curve calibrated;
  calibrated.name = "HDR display calibration";
  calibrated.route = Route::HdrToHdr10;
  calibrated.targetNits = 1000;
  calibrated.gamut = 3;
  calibrated.curveEnabled = false;
  calibrated.lut = Parse("LUT_1D_SIZE 2\n0 0 0\n1 .95 .9", HDR);
  assert(calibrated.lut && !calibrated.lut->Identity());
  assert(ValidProfile(calibrated) && !FitsTarget(calibrated, calibrated.route, 1000));
  assert(FitsProfileTarget(calibrated, calibrated.route, 1000, LutPrimaries::Bt2020));
  assert(!FitsProfileTarget(calibrated, calibrated.route, 1000));
  assert(!FitsProfileTarget(calibrated, calibrated.route, 1000, LutPrimaries::Bt709));
  assert(!FitsProfileTarget(calibrated, calibrated.route, 1001, LutPrimaries::Bt2020));
  assert(!FitsProfileTarget(calibrated, Route::SdrToHdr10, 1000, LutPrimaries::Bt2020));

  // Actual EDID coordinates are part of the calibration contract, not the
  // BT.2020 HDMI carrier. A switched display cannot inherit this LUT silently.
  const LutXY xy{.690f,.300f,.270f,.660f,.145f,.060f};
  auto edid = calibrated;
  edid.name = "EDID display calibration";
  edid.gamut = 0;
  edid.lut = Parse("LUT_1D_SIZE 2\n0 0 0\n1 .95 .9",
      {Route::HdrToHdr10,LutPrimaries::CustomD65,LutTransfer::Linear,1000,xy});
  assert(edid.lut && ValidProfile(edid));
  assert(edid.lut->Encode()["version"] == 2);
  const auto reloaded = Lut1D::Decode(edid.lut->Encode());
  assert(reloaded && reloaded->Contract() == edid.lut->Contract());
  assert(FitsProfileTarget(edid,edid.route,1000,LutPrimaries::CustomD65,xy));
  auto other=xy; other[0]-=.001f;
  assert(!FitsProfileTarget(edid,edid.route,1000,LutPrimaries::CustomD65,other));
  assert(!FitsProfileTarget(edid,edid.route,1000,LutPrimaries::Bt2020));
  auto malformed=edid.lut->Encode();malformed["xy"][0]=0;
  assert(!Lut1D::Decode(malformed));
  auto invalid = calibrated;
  invalid.name = "Mismatch";
  invalid.targetNits = 1001;
  assert(store.SaveNew(invalid) == Result::Invalid);
  invalid = calibrated;
  invalid.name = "Mismatch";
  invalid.route = Route::SdrToHdr10;
  assert(store.SaveNew(invalid) == Result::Invalid);
  invalid = calibrated;
  invalid.name = "Mismatch";
  invalid.gamut = 2;
  assert(store.SaveNew(invalid) == Result::Invalid);
  invalid = calibrated;
  invalid.gamut = 0; // A default gamut is resolved against the actual output at playback.
  assert(ValidProfile(invalid));
  assert(!FitsProfileTarget(invalid, calibrated.route, 1000, LutPrimaries::Bt709));

  assert(store.SaveNew(calibrated) == Result::Ok && calibrated.id > identity.id);
  assert(store.AssignChecked(CurveCircuit::Hdr10Native, calibrated.id, calibrated.revision, 0) == Result::Ok);
  assert(store.Read(snapshot) && snapshot.schema == 3 && snapshot.curves.size() == 3);
  const auto* saved = snapshot.Find(calibrated.id);
  assert(saved && saved->lut && saved->lut->Encode() == calibrated.lut->Encode());
  assert(snapshot.Find(identity.id)->lut->Identity());
  assert(snapshot.Find(7) && !snapshot.Find(7)->lut);

  Capabilities caps;
  caps.curve = true;
  assert(ResolveProfile(snapshot, CurveCircuit::SdrRendering, true, caps).status == ProfileStatus::Ready);
  auto resolution = ResolveProfile(snapshot, CurveCircuit::Hdr10Native, true, caps);
  assert(resolution.status == ProfileStatus::Unsupported && !resolution.active && resolution.rememberedId == calibrated.id);
  caps.lut = true;
  resolution = ResolveProfile(snapshot, CurveCircuit::Hdr10Native, true, caps);
  assert(resolution.status == ProfileStatus::Ready && resolution.active == saved);
  resolution = ResolveProfile(snapshot, CurveCircuit::Hdr10Native, false, caps);
  assert(resolution.status == ProfileStatus::Bypassed && !resolution.active && resolution.rememberedId == calibrated.id);

  // A target/route adaptation cannot silently reuse a physical calibration.
  auto adapted = identity;
  assert(!Adapt(adapted, Route::SdrToSdr, 120));
  assert(!Adapt(adapted, Route::HdrToSdr, 100));
  assert(adapted.targetNits == 100 && adapted.route == Route::SdrToSdr && adapted.lut == identity.lut);

  const auto retained = saved->lut; // Immutable sample data remains usable after snapshot reload.
  calibrated.lut.reset();
  assert(store.SaveChanges(calibrated) == Result::Ok && calibrated.revision == saved->revision + 1);
  assert(store.Read(snapshot) && !snapshot.Find(calibrated.id)->lut);
  assert(retained->Sample({1, 1, 1}) == (LutRGB{1, .95f, .9f}));
  assert(FitsProfileTarget(*snapshot.Find(calibrated.id), calibrated.route, 1000));

  // Never silently drop a malformed LUT or accept a LUT in a schema predating it.
  nlohmann::json doc;
  std::ifstream(path) >> doc;
  auto corrupted = doc;
  for (auto& row : corrupted["curves"])
    if (row["id"] == identity.id)
      row["lut"]["samples"][1][1] = 3;
  std::ofstream(path) << corrupted.dump();
  assert(!store.Read(snapshot) && snapshot.curves.empty());
  doc["version"] = 2;
  std::ofstream(path) << doc.dump();
  assert(!store.Read(snapshot) && snapshot.curves.empty());
}

int main(int argc, char** argv)
{
  assert(argc == 2);
  TestInterpolation();
  TestInvalidCube();
  TestJson();
  TestLibrary(argv[1]);
}
