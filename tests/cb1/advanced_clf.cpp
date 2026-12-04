#include "CB1ProcessingService.h"
#include "CB1Clf.h"
#include <cassert>
#include <iostream>
using namespace CB1::ToneCurves;
using namespace CB1::Processing;
// Independent float32 evaluation of a domain-normalization CLF. A re-import
// test alone could hide cancellation shared by the writer and reader.
static float EvaluateClf(const std::string& xml,float x)
{
  tinyxml2::XMLDocument document;
  assert(document.Parse(xml.c_str())==tinyxml2::XML_SUCCESS);
  for (auto* node=document.RootElement()->FirstChildElement();node;node=node->NextSiblingElement())
  {
    const std::string_view name=node->Name();
    if (name=="Matrix")
    {
      std::istringstream numbers(node->FirstChildElement("Array")->GetText());
      float scale,zero,offset;
      assert(numbers>>scale>>zero>>zero>>offset);
      const volatile float product=x*scale;
      x=product+offset;
    }
    else if (name=="Range")
      x=std::clamp(x,0.f,1.f);
    else if (name=="LUT1D")
    {
      auto* array=node->FirstChildElement("Array");
      std::istringstream numbers(array->GetText()), dim(array->Attribute("dim"));
      size_t count{},channels{};
      assert(dim>>count>>channels && channels==3 && count==3);
      std::array<float,3> red{};
      float other;
      for (auto& sample:red) assert(numbers>>sample>>other>>other);
      const float position=std::clamp(x,0.f,1.f)*2;
      const size_t i=std::min(static_cast<size_t>(position),size_t{1});
      return std::lerp(red[i],red[i+1],position-i);
    }
  }
  assert(false);
  return 0;
}

int main(int argc,char** argv)
{
  LutContract target{Route::HdrToHdr10,LutPrimaries::Bt2020,LutTransfer::Linear,2300};
  std::istringstream cube("LUT_1D_SIZE 3\nDOMAIN_MIN 0.4901 0.25 0.125\nDOMAIN_MAX 0.4902 0.75 0.875\n0 0.1 0.2\n0.2 0.4 0.6\n1 0.9 0.8\n");
  auto original=Lut1D::ParseCube(cube,target);
  assert(original);
  const auto xml=Clf::ExportLut(*original);
  assert(xml.find("http://www.smpte-ra.org/ns/2136-1/2024")!=std::string::npos);
  auto imported=Clf::ImportLut(xml,target);
  assert(imported);
  assert(original->DomainMin()==imported->DomainMin() && original->DomainMax()==imported->DomainMax());
  assert(original->Samples()==imported->Samples());
  for (float x : {0.f,.125f,.25f,.49015f,.5f,1.f})
    assert(original->Sample({x,x,x})==imported->Sample({x,x,x}));
  assert(Clf::ImportLut(R"(<ProcessList id="a" compCLFversion="3.0"><LUT1D inBitDepth="32f" outBitDepth="32f"><Array dim="2 1">0 1</Array></LUT1D></ProcessList>)",target)->Identity());
  assert(Clf::ImportLut(R"(<ProcessList id="a" compCLFversion="3.0"><Matrix inBitDepth="32f" outBitDepth="32f"><Array dim="3 4">2 0 0 -0.5 0 2 0 -0.5 0 0 2 -0.5</Array></Matrix><LUT1D inBitDepth="32f" outBitDepth="32f"><Array dim="2 1">0 1</Array></LUT1D></ProcessList>)",target));
  const float low=.5000001192f, high=.5000002980f;
  const auto narrow=Lut1D::FromSamples(target,{low,low,low},{high,high,high},{{0,0,0},{.4f,.4f,.4f},{1,1,1}});
  assert(narrow);
  const auto narrowXml=Clf::ExportLut(*narrow);
  assert(!narrowXml.empty());
  assert(narrowXml.find("<Matrix")<narrowXml.find("<Range") &&
         narrowXml.find("<Range")<narrowXml.find("<Matrix",narrowXml.find("<Range")));
  const auto narrowImported=Clf::ImportLut(narrowXml,target);
  assert(narrowImported && narrowImported->DomainMin()==narrow->DomainMin() &&
         narrowImported->DomainMax()==narrow->DomainMax() && narrowImported->Samples()==narrow->Samples());
  for (float x=std::nextafter(low,0.f);x<=std::nextafter(high,1.f);x=std::nextafter(x,1.f))
    assert(std::abs(EvaluateClf(narrowXml,x)-(*narrow->Sample({x,x,x}))[0])<2e-7);
  // The old combined affine loses most of this domain in 32f consumers.
  const auto combined = [](float low, float high) {
    std::ostringstream xml;
    const double scale=1/(double(high)-low), offset=-low*scale;
    xml<<std::setprecision(17)<<R"(<ProcessList id="a" compCLFversion="3.0"><Matrix inBitDepth="32f" outBitDepth="32f"><Array dim="3 4">)"
       <<scale<<" 0 0 "<<offset<<" 0 "<<scale<<" 0 "<<offset<<" 0 0 "<<scale<<" "<<offset
       <<R"(</Array></Matrix><LUT1D inBitDepth="32f" outBitDepth="32f"><Array dim="2 1">0 1</Array></LUT1D></ProcessList>)";
    return xml.str();
  };
  assert(!Clf::ImportLut(combined(low,high),target));
  assert(!Clf::ImportLut(combined(.5f,.5000028610229492f),target)); // 48 ULP, missed by sparse probes.
  assert(Clf::ImportLut(combined(0.f,.4f),target)); // Scale-only has no cancellation.
  assert(Clf::ImportLut(combined(.5f,.5000038146972656f),target)); // Exact binary scaling.
  assert(!Clf::ImportLut(R"(<ProcessList id="a" compCLFversion="3.0"><LUT1D inBitDepth="32f" outBitDepth="32f" interpolation="cubic"><Array dim="2 1">0 1</Array></LUT1D></ProcessList>)",target));
  assert(!Clf::ImportLut(R"(<!DOCTYPE foo SYSTEM "file:///tmp/a"><ProcessList id="a" compCLFversion="3.0"><LUT1D inBitDepth="32f" outBitDepth="32f"><Array dim="2 1">0 1</Array></LUT1D></ProcessList>)",target));
  assert(!Clf::ImportLut(R"(<ProcessList id="a" compCLFversion="3.0"><LUT1D inBitDepth="32f" outBitDepth="32f" halfDomain="true"><Array dim="2 1">0 1</Array></LUT1D></ProcessList>)",target));
  assert(!Clf::ImportLut(R"(<ProcessList id="a" compCLFversion="3.0"><LUT1D inBitDepth="32f" outBitDepth="32f"><Array dim="2 1">-0.1 1</Array></LUT1D></ProcessList>)",target));
  Tweaks t;
  assert(Clf::ExportCalibration(t,original.get())==xml);
  assert(Clf::ExportCalibration(t).find("<Range")==std::string::npos);
  assert(t.Set(Tweak::RedGain,1.3f));
  assert(t.Set(Tweak::BlackLevel,.04f));
  assert(t.Set(Tweak::Gamma,2.f));
  auto exported=Clf::ExportCalibration(t,original.get());
  assert(exported.find("ExponentParams exponent=\"0.5\"")!=std::string::npos);
  assert(exported.find("<Range")<exported.find("<Matrix"));
  assert(exported.find("<Range")<exported.find("<Exponent"));
  assert(exported.find("<Exponent")<exported.find("<LUT1D"));
  assert(!Clf::ImportLut(exported,target)); // No guessing author settings.

  assert(argc==2);
  Library library(argv[1]);
  Service service(library);
  auto draft=Json{{"name","Calibrated panel"},{"route",3},{"targetNits",2300},
                   {"gamut",3},{"curveEnabled",false},{"points",Json::array()},{"tweaks",Json::object()}};
  auto request=Json{{"version",1},{"op","importClf"},{"profile",draft},
                     {"contract",Lut1D::EncodeContract(target)},{"clf",xml}};
  assert(!service.Handle(request)["ok"]);
  const auto response=service.Handle(request,true);
  assert(response["ok"]);
  assert(!response["profile"].contains("lut"));
  const auto decoded=Clf::ImportLut(response["profile"]["clf"]["xml"].get<std::string>(),target);
  assert(decoded && decoded->Samples()==original->Samples() && decoded->DomainMin()==original->DomainMin());
  assert(service.Handle({{"version",1},{"op","list"}},true)["profiles"].empty()); // Draft only.
  auto wrong=request; wrong["contract"]["targetNits"]=1000;
  assert(service.Handle(wrong,true)["reason"]=="target-mismatch");
  wrong=request; wrong["contract"]["primaries"]="bt709";
  assert(service.Handle(wrong,true)["reason"]=="target-mismatch");
  auto created=service.Handle({{"version",1},{"op","create"},{"profile",response["profile"]}},true);
  assert(created["ok"]);
  auto exportedResponse=service.Handle({{"version",1},{"op","exportClf"},
      {"id",created["profile"]["id"]},{"profileRevision",created["profile"]["revision"]},
      {"contract",Lut1D::EncodeContract(target)},{"kind","lut"}},true);
  assert(exportedResponse["ok"] && exportedResponse["clf"]==xml);
  assert(exportedResponse["contract"]==Lut1D::EncodeContract(target));
  Snapshot stored;
  assert(library.Read(stored) && stored.schema==4 && stored.curves.size()==1 && stored.curves.front().lut);
  assert(stored.curves.front().lut->ClfAsset());
  Curve legacy;
  legacy.name="Legacy cube"; legacy.route=Route::HdrToHdr10; legacy.targetNits=2300; legacy.gamut=3;
  legacy.curveEnabled=false; legacy.lut=original;
  assert(library.SaveNew(legacy)==Result::Ok);
  assert(library.Read(stored) && stored.curves.size()==2 && !stored.Find(legacy.id)->lut->ClfAsset());
  const auto persisted=CB1::ToneCurves::detail::Encode(stored);
  assert(!persisted["curves"][0].contains("lut") && persisted["curves"][0]["clf"]["xml"]==xml);
  assert(persisted["curves"][1].contains("lut") && !persisted["curves"][1].contains("clf"));
}