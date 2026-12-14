#include "CB1ProcessingService.h"
#include "CB1AdvancedTone.h"
#include <cassert>
using namespace CB1::ToneCurves;
using namespace CB1::Processing;
int main(int argc,char** argv)
{
  Curve c;
  c.name="Open shadows";
  c.route=Route::HdrToHdr10;
  c.targetNits=1000;
  c.curveEnabled=false;
  c.advanced=MakeAdvancedPreset(ShadowPreset::Open,HighlightPreset::Detail);
  assert(c.advanced->Active() && ValidProfile(c));
  Curve dst=c;
  dst.id=77; dst.revision=4; dst.name="Different"; dst.targetNits=2300;
  dst.advanced=MakeAdvancedPreset(ShadowPreset::Deep,HighlightPreset::Soft);
  auto previous=dst.advanced->shadowStrength;
  assert(ImportSettings(dst,c,{"quick.highlights"}));
  assert(dst.advanced->shadowStrength==previous);
  assert(dst.advanced->highlightPreset==HighlightPreset::Detail);
  assert(dst.id==77 && dst.revision==4 && dst.name=="Different" && dst.targetNits==2300);
  assert(!ImportSettings(dst,c,{"mapping"}));
  Snapshot s;
  c.id=1; c.revision=1;
  s.curves.push_back(c);
  Curve legacy;
  legacy.id=2; legacy.revision=3; legacy.name="legacy"; legacy.curveEnabled=false;
  assert(legacy.tweaks.Set(Tweak::Contrast,1.2f));
  s.curves.push_back(legacy);
  s.assignments[Describe(CurveCircuit::Hdr10Native)-CIRCUITS.data()]=1;
  auto encoded=CB1::ToneCurves::detail::Encode(s);
  assert(encoded["version"]==4);
  Snapshot read;
  assert(CB1::ToneCurves::detail::Decode(encoded,read));
  assert(read.Find(2)->revision==3 && !read.Find(2)->advanced);
  assert(read.Find(1)->advanced==c.advanced);
  assert(ResolveProfile(read,CurveCircuit::Hdr10Native,true,Capabilities{}).status==ProfileStatus::Unsupported);
  Capabilities caps; caps.advanced=true;
  assert(ResolveProfile(read,CurveCircuit::Hdr10Native,true,caps).status==ProfileStatus::Ready);
  encoded["version"]=3u;
  read={};
  assert(!CB1::ToneCurves::detail::Decode(encoded,read));
  auto bad=c;
  bad.advanced->shadowStrength=-1;
  assert(!ValidProfile(bad));
  bad=c; bad.advanced->highlightTransition=1;
  assert(!ValidProfile(bad));
  bad=c; assert(bad.tweaks.Set(Tweak::Mapping,1));
  assert(!ValidProfile(bad));
  bad=c; bad.curveEnabled=true;
  assert(!ValidProfile(bad));
  assert(argc==2);
  Library library(argv[1]);
  c.id=c.revision=0;
  assert(library.SaveNew(c)==Result::Ok);
  assert(library.Assign(CurveCircuit::Hdr10Native,c.id)==Result::Ok);
  Curve lldv;
  lldv.name="Legacy LLDV preserved";
  lldv.route=Route::HdrToHdr10;
  lldv.targetNits=1000;
  lldv.curveEnabled=false;
  assert(lldv.tweaks.Set(Tweak::Contrast,1.1f));
  assert(library.SaveNew(lldv)==Result::Ok);
  assert(library.Assign(CurveCircuit::DvToLldv,lldv.id)==Result::Ok);
  assert(library.Assign(CurveCircuit::DvToHdr10Calibrated,lldv.id)==Result::Ok);
  Snapshot assigned;
  assert(library.Read(assigned) && assigned.Assigned(CurveCircuit::DvToLldv)->id==lldv.id &&
         assigned.Assigned(CurveCircuit::DvToHdr10Calibrated)->id==lldv.id);
  for (auto circuit : {CurveCircuit::DvToLldv,CurveCircuit::DvToHdr10Calibrated})
  {
    // Assignment is explicit, and still subject to the expected profile and
    // assignment revisions; admission of a live target is a separate step.
    assert(library.AssignChecked(circuit,c.id,c.revision+1,lldv.id)==Result::Conflict);
    assert(library.AssignChecked(circuit,c.id,c.revision,0)==Result::Conflict);
    assert(library.AssignChecked(circuit,c.id,c.revision,lldv.id)==Result::Ok);
    assert(library.Read(assigned) && assigned.Assigned(circuit)->id==c.id &&
           assigned.Find(lldv.id)->revision==lldv.revision && !assigned.Find(lldv.id)->advanced);
    assert(ResolveProfile(assigned,circuit,true,caps).status==ProfileStatus::Ready);
    assert(ResolveProfile(assigned,circuit,true,Capabilities{}).status==ProfileStatus::Unsupported);
    const auto bypassed=ResolveProfile(assigned,circuit,false,caps);
    assert(bypassed.status==ProfileStatus::Bypassed && bypassed.rememberedId==c.id && !bypassed.active);
  }
  // Saving a bound legacy profile with an explicitly authored Quick section is
  // now allowed (including outside this movie's current target). An unrelated
  // assigned profile and its revision are untouched.
  assert(library.AssignChecked(CurveCircuit::DvToLldv,lldv.id,lldv.revision,c.id)==Result::Ok);
  auto editLldv=lldv;
  editLldv.advanced=c.advanced;
  assert(library.SaveChanges(editLldv)==Result::Ok && editLldv.revision==lldv.revision+1);
  assert(library.Read(assigned) && assigned.Assigned(CurveCircuit::DvToLldv)->id==lldv.id &&
         assigned.Assigned(CurveCircuit::DvToHdr10Calibrated)->id==c.id &&
         assigned.Find(c.id)->revision==c.revision);
  assert(library.AssignChecked(CurveCircuit::DvToLldv,c.id,c.revision,lldv.id)==Result::Ok);

  // Test a canonical CLF asset at a fractional, custom EDID target. Neither
  // rounded peaks nor the carrier's nominal BT.2020 gamut are compatible.
  Curve bound=c;
  constexpr float edidPeak=2300.125f;
  const LutXY xy{.68f,.32f,.265f,.69f,.15f,.06f};
  const LutContract contract{Route::HdrToHdr10,LutPrimaries::CustomD65,LutTransfer::Linear,edidPeak,xy};
  const auto rawLut=Lut1D::FromSamples(contract,{0,0,0},{1,1,1},{{0,0,0},{.2f,.3f,.4f},{1,1,1}});
  assert(rawLut);
  bound.targetNits=edidPeak;
  bound.lut=Clf::ImportLut(Clf::ExportLut(*rawLut),contract);
  assert(bound.lut && bound.lut->ClfAsset() && ValidProfile(bound));
  assert(FitsProfileTarget(bound,bound.route,edidPeak,LutPrimaries::CustomD65,xy));
  assert(!FitsProfileTarget(bound,bound.route,2300,LutPrimaries::CustomD65,xy));
  assert(!FitsProfileTarget(bound,bound.route,edidPeak,LutPrimaries::Bt2020));
  auto otherXY=xy;
  otherXY[0]=std::nextafter(otherXY[0],0.0f);
  assert(!FitsProfileTarget(bound,bound.route,edidPeak,LutPrimaries::CustomD65,otherXY));
  Snapshot calibrated;
  calibrated.curves.push_back(bound);
  Snapshot rebound;
  assert(CB1::ToneCurves::detail::Decode(CB1::ToneCurves::detail::Encode(calibrated),rebound));
  assert(rebound.Find(bound.id)->lut->Contract()==contract &&
         rebound.Find(bound.id)->lut->Samples()==rawLut->Samples());
  Curve base;
  base.name="New independent profile";
  base.route=Route::HdrToHdr10;
  base.targetNits=2300;
  base.curveEnabled=false;
  assert(ImportSettings(base,c,{"quick.shadows"}));
  assert(base.advanced && base.advanced->shadowPreset==ShadowPreset::Open);
  assert(base.advanced->highlightStrength==0);
  const auto unchanged=base.advanced;
  assert(!ImportSettings(base,c,{"quick.highlightStrength"})); // Would activate Default.
  assert(base.advanced==unchanged);

  Service service(library,[&](auto){return std::optional<Capabilities>{caps};},{},{},SampleAdvancedQuick);
  auto resolve=Json{{"version",1},{"op","resolve"},{"circuit","dv-lldv"},{"enabled",true}};
  const auto unavailable=service.Handle(resolve,true);
  assert(unavailable["ok"] && unavailable["status"]=="unavailable" &&
         unavailable["reason"]=="target-unavailable" && unavailable["rememberedId"]==c.id);
  const auto compatible=[&](CurveCircuit,const Curve& profile)->std::optional<bool> {
    return AdvancedTargetUsable(profile,AdvancedTargetStatus(profile,2300.125f,.75f,203));
  };
  Service liveCompatible(library,[&](auto){return std::optional<Capabilities>{caps};},{},compatible,SampleAdvancedQuick);
  assert(liveCompatible.Handle(resolve,true)["status"]=="ready");
  Service liveRefused(library,[&](auto){return std::optional<Capabilities>{caps};},{},
      [&](auto,const Curve& profile)->std::optional<bool> {
        return AdvancedTargetUsable(profile,AdvancedTargetStatus(profile,600,.75f,203));
      },SampleAdvancedQuick);
  auto refused=liveRefused.Handle(resolve,true);
  assert(refused["status"]=="unsupported" && refused["reason"]=="target-mismatch" &&
         refused["rememberedId"]==c.id && refused["candidateId"]==0);
  auto draft = [&] {
    Snapshot single; single.curves.push_back(base);
    auto row=CB1::ToneCurves::detail::Encode(single)["curves"][0];
    row.erase("id"); row.erase("revision");
    if (!row.contains("tweaks")) row["tweaks"]=Json::object();
    return row;
  }();
  const auto imported=service.Handle({{"version",1},{"op","importSettings"},{"profile",draft},
      {"sourceId",c.id},{"sourceRevision",c.revision},{"elements",{"quick.highlights"}}},true);
  assert(imported["ok"] && imported["profile"]["advanced"]["highlightPreset"]=="detail");
  assert(imported["profile"]["name"]==base.name && imported["profile"]["targetNits"]==base.targetNits);
  assert(!imported["profile"].contains("id"));
  const auto noWrite=service.Handle({{"version",1},{"op","list"}},true);
  assert(noWrite["profiles"].size()==2 && noWrite["storageVersion"]==4);
  const auto preset=service.Handle({{"version",1},{"op","advancedPreset"},{"shadowPreset","deep"},
      {"highlightPreset","soft"}},true);
  assert(preset["ok"] && preset["advanced"]["shadowStrength"].get<float>()<0);
  const auto request=Json{{"version",1},{"op","previewQuick"},{"profile",imported["profile"]},
                          {"blackNits",.005f},{"inheritedWhiteNits",203},{"samples",1024}};
  assert(!service.Handle(request)["ok"]); // Local trusted caller only.
  auto preview=service.Handle(request,true);
  assert(preview["ok"] && preview["scope"]=="post-mapping-luminance" && preview["status"]=="ready");
  assert(preview["points"].size()==1024);
  assert(preview["points"].front()==Json::array({0,0}));
  assert(preview["points"].back()==Json::array({2300,2300}));
  auto sameProfileLargerDisplay = request;
  sameProfileLargerDisplay["domainNits"] = 3000;
  const auto larger = service.Handle(sameProfileLargerDisplay, true);
  assert(larger["ok"] && larger["points"].back() == Json::array({3000,3000}));
  assert(larger["limits"]["shadows"]["maximum"] == 203);
  assert(larger["limits"]["highlights"]["minimum"] == 203);
  assert(larger["limits"]["highlights"]["maximum"].get<float>() < 2300);
  sameProfileLargerDisplay["domainNits"] = 1000;
  assert(!service.Handle(sameProfileLargerDisplay, true)["ok"]);
  bool opened=false, shoulder=false;
  const auto points=preview["points"];
  for (size_t i=1;i<points.size();++i)
  {
    assert(points[i][0].get<float>()>=points[i-1][0].get<float>());
    assert(points[i][1].get<float>()>=points[i-1][1].get<float>());
    opened |= points[i][0].get<float>()<203 && points[i][1].get<float>()>points[i][0].get<float>();
    shoulder |= points[i][0].get<float>()>1300 && points[i][1].get<float>()>points[i][0].get<float>();
  }
  assert(opened && shoulder);
  auto whiteAtPeak=request;
  whiteAtPeak["inheritedWhiteNits"]=2300;
  assert(service.Handle(whiteAtPeak,true)["status"]=="no-highlight-headroom");
  auto tooMany=request; tooMany["samples"]=4097;
  assert(!service.Handle(tooMany,true)["ok"]);

  auto projector=request;
  auto& recipe=projector["profile"];
  recipe={{"name","Projector SDR"},{"route",2},{"targetNits",80},{"curveEnabled",false},
          {"points",Json::array()},{"tweaks",Json::object()}};
  AdvancedSettings compressor;
  compressor.tonalRanges.emplace();
  compressor.baseCurve=BaseCurve::HdrCompressor;
  compressor.conversionPreset=true;
  compressor.compressor={100,4,.5f};
  recipe["advanced"]=CB1::ToneCurves::detail::EncodeAdvanced(compressor);
  projector["circuit"]="hdr10-sdr";
  projector["sourcePeakNits"]=1000;
  projector["inheritedWhiteNits"]=80;
  const auto projectorPreview=service.Handle(projector,true);
  assert(projectorPreview["ok"] && projectorPreview["sourcePeakNits"]==1000);
  assert(projectorPreview["sourcePoints"].back()[0]==10000 &&
         std::abs(projectorPreview["sourcePoints"].back()[1].get<float>()-80)<.001f);
  assert(projectorPreview["outputPoints"].back()==Json::array({80,80}));

  // Zero is a live threshold in both the base and the post-mapping filter.
  compressor.compressor.threshold_nits=0;
  auto zeroCompressor=CB1::ToneCurves::detail::EncodeAdvanced(compressor);
  assert(zeroCompressor["compressor"]["thresholdNits"]==0);
  assert(CB1::ToneCurves::detail::DecodeAdvanced(zeroCompressor)==compressor);
  recipe["advanced"]=zeroCompressor;
  projector["blackNits"]=0;
  const auto zeroPreview=service.Handle(projector,true);
  assert(zeroPreview["ok"] && zeroPreview["sourcePoints"].front()==Json::array({0,0}));
  assert(std::abs(zeroPreview["sourcePoints"].back()[1].get<float>()-80)<.001f);
  for (auto circuit : {CurveCircuit::HlgNative, CurveCircuit::HlgToSdr, CurveCircuit::HlgToDv})
  {
    Curve p;
    p.name="HLG reference";
    p.curveEnabled=false;
    p.route=Describe(circuit)->route;
    p.targetNits=p.route==Route::HdrToSdr ? 100.0f : 600.0f;
    p.advanced=compressor;
    p.advanced->sourcePeakNits=10000;
    const auto preview=SampleAdvancedQuick(p,0,100,256,p.targetNits,circuit);
    assert(preview && preview->sourcePeak==1000);
    const auto mapping=HdrBase(p,p.targetNits,1000);
    for (const auto& [x,value] : preview->basePoints)
      assert(std::abs(value-pl_cb1_hdr_mapping_sample(mapping,x))<.002f);
  }
  for(const float master : {1000.f,4000.f})
  {
    Curve p;
    p.name="HDR compressor";
    p.curveEnabled=false;
    p.route=Route::HdrToSdr;
    p.targetNits=80;
    p.advanced=compressor;
    p.advanced->compressor.threshold_nits=100;
    const auto mapping=HdrBase(p,80,master);
    assert(pl_cb1_hdr_mapping_valid(mapping) && mapping.compressor.threshold_nits==100);
    assert(AdvancedTargetUsable(p,AdvancedTargetStatus(p,80,0,80,nullptr,CurveCircuit::Hdr10ToSdr)));
    assert(pl_cb1_hdr_mapping_sample(mapping,250)<pl_cb1_hdr_mapping_sample(mapping,750));
    const auto y=pl_cb1_hdr_mapping_sample(mapping,1000);
    assert(master==1000 ? std::abs(y-80)<.001f : y<80);
  }

  compressor={};
  compressor.baseCurve=BaseCurve::LibplaceboCompression;
  compressor.conversionPreset=true;
  compressor.tonalRanges.emplace();
  recipe["advanced"]=CB1::ToneCurves::detail::EncodeAdvanced(compressor);
  projector["sourcePeakNits"]=4000;
  const auto dynamicSimulation=service.Handle(projector,true);
  assert(dynamicSimulation["ok"] && dynamicSimulation["sourcePeakNits"]==4000);
  assert(dynamicSimulation["representative"]);

  // The SDR detector's quantised peak can exceed nominal white.
  for (const auto base : {BaseCurve::DynamicCompression, BaseCurve::LibplaceboCompression})
  {
    auto dynamic = request;
    auto& recipe = dynamic["profile"];
    recipe = {{"name","SDR dynamic"},{"route",0},{"targetNits",80},{"curveEnabled",false},
              {"points",Json::array()},{"tweaks",Json::object()}};
    AdvancedSettings profile;
    profile.tonalRanges.emplace();
    profile.conversionPreset = true;
    profile.baseCurve = base;
    profile.sourcePeakNits = 95;
    const bool cb1 = base == BaseCurve::DynamicCompression;
    if (cb1)
    {
      profile.dynamicThresholdNits = 44;
      profile.dynamicStrength = .75f;
    }
    using CB1::ToneCurves::detail::DecodeAdvanced;
    using CB1::ToneCurves::detail::EncodeAdvanced;
    const auto legacy = EncodeAdvanced(profile);
    assert(!legacy.contains("adaptationSpeed"));
    assert(DecodeAdvanced(legacy)->adaptationSpeed == 1.0f);
    profile.adaptationSpeed = 1.7f;
    auto adjusted = EncodeAdvanced(profile);
    assert(DecodeAdvanced(adjusted)->adaptationSpeed == 1.7f);
    adjusted["adaptationSpeed"] = 0;
    assert(!DecodeAdvanced(adjusted));
    adjusted["adaptationSpeed"] = "fast";
    assert(!DecodeAdvanced(adjusted));
    recipe["advanced"] = EncodeAdvanced(profile);
    dynamic["circuit"] = "sdr-default";
    dynamic["blackNits"] = 0;
    dynamic["inheritedWhiteNits"] = 80;
    dynamic["domainNits"] = 100;
    for (const float peak : {95.0f, 103.07138f, PL_CB1_SDR_SUPERWHITE_NITS, 0.0f, -1.0f})
    {
      dynamic["dynamicPeakNits"] = Json::array({peak,100,42});
      const auto preview = service.Handle(dynamic,true);
      assert(preview["ok"] && preview["representative"] == (peak <= 0));
      if (peak > 0)
        assert(preview["sourcePeakNits"].get<float>() == peak);
      assert(preview["sourcePoints"].back()[0].get<float>() >= PL_CB1_SDR_SUPERWHITE_NITS);
      assert(preview["outputPoints"].back()[0].get<float>() == 100);
      const pl_cb1_hdr_mapping mapping{std::max(0.0f,peak),80,0,{},
          cb1 ? PL_CB1_BASE_DYNAMIC_COMPRESSION : PL_CB1_BASE_DYNAMIC_LIBPLACEBO,
          {cb1 ? 44.0f : 0.0f, cb1 ? .75f : 1.0f, 100, !cb1 && peak > 0 ? 42.0f : 0.0f}};
      const auto& points = preview["sourcePoints"];
      for (const auto& point : points)
      {
        const float input = point[0].get<float>();
        const float output = point[1].get<float>();
        assert(std::abs(output-pl_cb1_hdr_mapping_sample(mapping,input))<.001f);
      }
    }
    dynamic["dynamicPeakNits"] = Json::array({103.07138f,100});
    assert(service.Handle(dynamic,true)["ok"]);
    auto playbackEvidence = profile;
    playbackEvidence.previewDynamicSceneNits = 103.07138f;
    playbackEvidence.previewDynamicFallbackNits = 100;
    playbackEvidence.previewDynamicAverageNits = 42;
    assert(CB1::ToneCurves::detail::EncodeAdvanced(playbackEvidence) == recipe["advanced"]);
    assert(CB1::ToneCurves::detail::DecodeAdvanced(recipe["advanced"]) == profile);
  }

  for (const auto& fixed : {std::pair{Route::HdrToHdr10, 1000.f},
                            std::pair{Route::HdrToSdr, 100.f},
                            std::pair{Route::SdrToSdr, 60.f}})
  {
    Curve p;
    p.name="ST 2094-10";
    p.curveEnabled=false;
    p.route=fixed.first;
    p.targetNits=fixed.second;
    p.advanced.emplace();
    auto& a=*p.advanced;
    a.tonalRanges.emplace();
    a.conversionPreset=true;
    a.baseCurve=BaseCurve::St2094_10;
    a.sourcePeakNits=p.route==Route::SdrToSdr ? 0 : 4000;
    assert(ValidProfile(p));
    assert(CB1::ToneCurves::detail::DecodeAdvanced(CB1::ToneCurves::detail::EncodeAdvanced(a))->baseCurve==a.baseCurve);
    const auto peak=p.route==Route::SdrToSdr ? 100.f : 4000.f;
    const auto mapping=HdrBase(p,p.targetNits,peak);
    assert(mapping.mode==PL_CB1_BASE_ST2094_10 && mapping.source_peak==peak);
    assert(pl_cb1_hdr_mapping_valid(mapping));
    const auto sampled=SampleAdvancedQuick(p,0,std::min(100.f,p.targetNits),1024);
    assert(sampled && sampled->sourcePeak==peak);
    const auto points=sampled->basePoints;
    for (const auto& point : points)
      assert(std::abs(point[1]-pl_cb1_hdr_mapping_sample(mapping,point[0]))<.001f);
    assert(std::abs(pl_cb1_hdr_mapping_sample(mapping,peak)-p.targetNits)<.01f);
  }
  {
    Curve p;
    p.name="SDR LLDV preview";
    p.curveEnabled=false;
    p.route=Route::SdrToHdr10;
    p.targetNits=600;
    p.advanced.emplace();
    p.advanced->conversionPreset=true;
    p.advanced->tonalRanges.emplace();
    p.advanced->baseCurve=BaseCurve::SdrSoftExpansion;
    const auto circuit=CurveCircuit::SdrToLldv;
    const auto soft=SampleAdvancedQuick(p,.005f,203,32,1000,circuit);
    assert(soft && soft->resolvedPeak==600);
    assert(std::abs(soft->basePoints.back()[1]-600)<.01f);
    p.targetNits=1000;
    p.advanced->baseCurve=BaseCurve::SdrExtendedExpansion;
    const auto extended=SampleAdvancedQuick(p,.005f,203,32,600,circuit);
    assert(extended && extended->resolvedPeak==600);
    assert(std::abs(extended->basePoints.back()[1]-600)<.01f);
    p.advanced->baseCurve=BaseCurve::Bt2446AInverse;
    assert(ConversionOutputPeak(p,600,circuit)==0);
    assert(!SampleAdvancedQuick(p,.005f,203,32,600,circuit));
    assert(SampleAdvancedQuick(p,.005f,203,32,1000,circuit));
  }
  pl_cb1_hdr_mapping fits{1000,2000,0,{},PL_CB1_BASE_ST2094_10};
  assert(pl_cb1_hdr_mapping_sample(fits,800)==800);
  assert(pl_cb1_hdr_mapping_sample(fits,3000)==2000);

  for (const auto base : {BaseCurve::Bt2446A, BaseCurve::SdrReference,
                          BaseCurve::SdrBrightRoom, BaseCurve::HdrToSdr, BaseCurve::St2094_10})
  {
    Curve p;
    p.name="Master peak";
    p.curveEnabled=false;
    p.route=Route::HdrToSdr;
    p.targetNits=120;
    p.advanced.emplace();
    p.advanced->tonalRanges.emplace();
    p.advanced->conversionPreset=true;
    p.advanced->baseCurve=base;
    assert(ValidProfile(p));
    assert(ConversionOutputPeak(p,100)==120);
    const auto bright=HdrBase(p,120,4000);
    const auto dim=HdrBase(p,120,1000);
    assert(pl_cb1_hdr_mapping_active(bright) && pl_cb1_hdr_mapping_valid(bright));
    const auto y=[&](float x) { return pl_cb1_hdr_mapping_sample(bright,x); };
    assert(y(1000)<y(2000) && y(2000)<y(4000));
    assert(y(1000)<pl_cb1_hdr_mapping_sample(dim,1000) && y(4000)<=120.001f);
    p.advanced->sourcePeakNits=4000;
    const auto preview=SampleAdvancedQuick(p,0,100,1024,120);
    assert(preview && std::abs(preview->sourcePeak-4000)<.01f);
    for(const auto& [x,value]:preview->basePoints)
      assert(std::abs(value-y(x))<.002f);
  }

  struct Standard { BaseCurve base; Route route; pl_cb1_base_mode mode; float target; };
  for (const auto& preset : {Standard{BaseCurve::Bt2408, Route::SdrToHdr10, PL_CB1_BASE_BT2408, 203},
           Standard{BaseCurve::Bt2446AInverse, Route::SdrToHdr10, PL_CB1_BASE_BT2446A_INVERSE, 1000}})
  {
    Curve p;
    p.name="Standard conversion";
    p.curveEnabled=false;
    p.route=preset.route;
    p.targetNits=preset.target;
    p.advanced.emplace();
    p.advanced->tonalRanges.emplace();
    p.advanced->conversionPreset=true;
    p.advanced->baseCurve=preset.base;
    assert(ValidProfile(p));
    assert(CB1::ToneCurves::detail::DecodeAdvanced(CB1::ToneCurves::detail::EncodeAdvanced(*p.advanced))==p.advanced);
    assert(StandardConversionBase(p).mode==preset.mode);
    const auto sample=SampleAdvancedQuick(p,0,100,1024,p.targetNits);
    assert(sample && !sample->representative && sample->basePoints.front()[0]==0 &&
           sample->basePoints.front()[1]==0);
    for (const auto& k : sample->basePoints)
      assert(std::abs(k[1]-pl_cb1_standard_mapping_sample(preset.mode,k[0]))<.001f);
  }
  assert(std::abs(pl_cb1_standard_mapping_sample(PL_CB1_BASE_BT2408,50)-101.5f)<.001f);
  assert(pl_cb1_standard_mapping_sample(PL_CB1_BASE_BT2446A_INVERSE,100)>990);

  Curve zero;
  zero.route=Route::HdrToHdr10;
  zero.targetNits=2000;
  zero.curveEnabled=false;
  zero.advanced.emplace();
  zero.advanced->tonalRanges.emplace();
  zero.advanced->baseCurve=BaseCurve::HdrPeakExpansion;
  zero.advanced->conversionPreset=true;
  const auto expansionJson=CB1::ToneCurves::detail::EncodeAdvanced(*zero.advanced);
  assert(expansionJson["expansionStartNits"]==0);
  assert(CB1::ToneCurves::detail::DecodeAdvanced(expansionJson)==zero.advanced);
  const auto exp=HdrBase(zero,2000,1000);
  assert(pl_cb1_hdr_mapping_valid(exp) && pl_cb1_hdr_mapping_active(exp));
  assert(pl_cb1_hdr_mapping_sample(exp,0)==0 && pl_cb1_hdr_mapping_sample(exp,100)>100);
  zero.advanced->baseCurve=BaseCurve::Neutral;
  zero.advanced->conversionPreset=false;
  for (const auto type : {RangeType::Compressor,RangeType::Expansion})
  {
    const bool expand=type==RangeType::Expansion;
    *zero.advanced->tonalRanges={{type,0,expand?1.0f:0.0f,expand?0.0f:.5f,RangeShape::Standard,
        true,"From black",expand?1.0f:4.0f}};
    assert(ValidProfile(zero));
    pl_cb1_quick_tone tone{};
    assert(ResolveAdvancedQuick(*zero.advanced,2000,0,203,tone)==AdvancedResolution::Ready);
    assert(pl_cb1_quick_tone_valid(&tone) && tone.range_count==1);
    assert(pl_cb1_quick_tone_sample(&tone,0)==0);
    const float gray=pl_cb1_quick_tone_sample(&tone,.25f);
    assert(expand ? gray>.25f : gray<.25f);
  }

  Curve adaptive;
  adaptive.name = "HDR expansion";
  adaptive.route = Route::HdrToHdr10;
  adaptive.targetNits = 2000;
  adaptive.curveEnabled = false;
  adaptive.advanced.emplace();
  auto& expansion = *adaptive.advanced;
  expansion.tonalRanges.emplace();
  expansion.conversionPreset = true;
  struct ExpansionPreview
  {
    BaseCurve base;
    float startRatio, masteringPeak, scenePeak;
    bool reachesTarget;
  };
  const ExpansionPreview scenes[] = {
      {BaseCurve::AdaptativeHdr, 0, 4000, 1000, true},
      {BaseCurve::DynamicExpansion, .05f, 4000, 1000, false},
      {BaseCurve::DynamicExpansion, .30f, 1000, 301, false},
      {BaseCurve::DynamicExpansion, .70f, 1000, 701, false},
      {BaseCurve::DynamicExpansion, .70f, 1000, 750, false},
      {BaseCurve::DynamicExpansion, .70f, 1000, 760, false},
      {BaseCurve::DynamicExpansion, .70f, 1000, 1000, true},
      {BaseCurve::DynamicExpansion, .70f, 1000, 1999, true},
      {BaseCurve::DynamicExpansion, .70f, 1000, 2001, true},
  };
  for (const auto& [base, startRatio, masteringPeak, scenePeak, reachesTarget] : scenes)
  {
    expansion.baseCurve = base;
    expansion.dynamicExpansion = base == BaseCurve::DynamicExpansion ?
        std::optional{DynamicExpansionSettings{startRatio, 1, true}} : std::nullopt;
    expansion.previewDynamicSceneNits = scenePeak;
    expansion.previewDynamicFallbackNits = masteringPeak;
    expansion.previewDynamicAverageNits = 80;
    auto simulated = request;
    simulated["circuit"] = "hdr10-native";
    simulated["domainNits"] = 10000;
    simulated["blackNits"] = 0;
    simulated["samples"] = 4096;
    simulated["dynamicPeakNits"] = {scenePeak, masteringPeak, 80};
    simulated["profile"] = {
        {"name", adaptive.name}, {"route", 3}, {"targetNits", 2000},
        {"curveEnabled", false}, {"points", Json::array()}, {"tweaks", Json::object()},
        {"advanced", CB1::ToneCurves::detail::EncodeAdvanced(expansion)}};
    const auto preview = service.Handle(simulated, true);
    assert(preview["ok"] && preview["sourcePeakNits"] == scenePeak && !preview["representative"]);
    const auto renderBase = HdrBase(adaptive, 2000, scenePeak);
    const auto& points = preview["sourcePoints"];
    const auto peakPoint = std::ranges::find_if(points, [scenePeak](const auto& point) {
      return point[0] == scenePeak;
    });
    assert(peakPoint != points.end());
    if (reachesTarget)
      assert((*peakPoint)[1] == adaptive.targetNits);
    float previous = 0;
    for (const auto& point : points)
    {
      const auto input = point[0].get<float>();
      const auto output = point[1].get<float>();
      const auto gpuLutSample = SampleNativeBaseLuma(renderBase, nullptr, input / 10000, 10000) * 10000;
      assert(std::abs(output - gpuLutSample) < .02f);
      assert(std::isfinite(output) && output + .001f >= previous);
      previous = output;
    }
  }

  Snapshot saved;
  assert(library.Read(saved) && saved.Find(c.id)->advanced==c.advanced &&
         saved.Assigned(CurveCircuit::Hdr10Native)->id==c.id);
}
