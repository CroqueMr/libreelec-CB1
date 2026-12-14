#include "cores/VideoPlayer/CB1ProcessingService.h"
#include <cassert>
#include <fstream>
#include <limits>
using namespace CB1::Processing;
using namespace CB1::ToneCurves;
int main(int argc, char** argv)
{
  assert(argc==2);
  const std::string path=argv[1];
  std::ofstream(path) << R"({"version":2,"curves":[{"id":7,"revision":1,"route":3,"name":"Cinema","targetNits":1000,"points":[[0,0],[10000,1000]]},{"id":8,"revision":1,"route":3,"name":"Expansion","targetNits":1000,"points":[[0,0],[10000,900]]}],"assignments":{"hdr10-native":7},"lastId":8})";
  Library library(path);
  Service service(library);
  const auto list=[&]{return service.Handle({{"version",1},{"op","list"}},true);};
  auto initial=list();
  assert(initial["ok"]==true && initial["profileRules"].is_object());
  assert(initial["profileRules"]["hdr10-native"]["mode"]=="static");
  assert(initial["profileRules"]["hdr10-native"]["revision"]=="0");
  assert(!initial["profileRules"].contains("sdr-default") && !initial["profileRules"].contains("hlg-native"));
  Json request={{"version",1},{"op","saveProfileRules"},{"circuit","hdr10-native"},{"revision",0},{"mode","peak"},
      {"bands",Json::array({{{"maxNits",1000},{"profile","8"}},{{"maxNits",4000},{"profile","7"}}})},{"above","0"},{"unknown","static"}};
  assert(service.Handle(request,true)["ok"]==true);
  auto lldvRule=request;
  lldvRule["circuit"]="dv-lldv";
  assert(service.Handle(lldvRule,true)["ok"]==true);
  assert(service.Handle(lldvRule,true)["reason"]=="conflict");
  auto next=list();
  assert(next["profileRules"]["hdr10-native"]["mode"]=="peak" && next["assignments"]["hdr10-native"]==7);
  assert(next["profileRules"]["hdr10-native"]["revision"]=="1");
  assert(service.Handle(request,true)["reason"]=="conflict");
  request["revision"]=1; request["mode"]="static";
  assert(service.Handle(request,true)["ok"]==true);
  assert(list()["profileRules"]["hdr10-native"]["bands"]==request["bands"]);
  request["revision"]=2;request["mode"]="peak";request["bands"][1]["maxNits"]=1000;
  assert(service.Handle(request,true)["ok"]==false);
  request["bands"][1]["maxNits"]=4000;request["bands"][0]["profile"]="999";
  assert(service.Handle(request,true)["ok"]==false);
  assert(list()["profileRules"]["hdr10-native"]["revision"]=="2");
  ProfileRuleMap stored;
  ProfileRuleStore rules(library);
  assert(rules.Read(stored));
  Snapshot snapshot;
  assert(library.Read(snapshot));
  auto config=stored.at("hdr10-native");
  assert(!config.byPeak && PeakProfile(snapshot,CurveCircuit::Hdr10Native,config,1000)==7);
  config.byPeak=true;
  assert(PeakProfile(snapshot,CurveCircuit::Hdr10Native,config,999.99)==8);
  assert(PeakProfile(snapshot,CurveCircuit::Hdr10Native,config,1000)==8);
  assert(PeakProfile(snapshot,CurveCircuit::Hdr10Native,config,1000.01)==7);
  assert(PeakProfile(snapshot,CurveCircuit::Hdr10Native,config,4000)==7);
  assert(PeakProfile(snapshot,CurveCircuit::Hdr10Native,config,4000.01)==0);
  assert(PeakProfile(snapshot,CurveCircuit::Hdr10Native,config,std::nullopt)==7);
  assert(PeakProfile(snapshot,CurveCircuit::Hdr10Native,config,std::numeric_limits<double>::quiet_NaN())==7);
  assert(DeclaredMasteringPeak(true,400000,100)==4000);
  assert(!DeclaredMasteringPeak(true,100,0));
  assert(!DeclaredMasteringPeak(false,1000,1));
  assert(!DeclaredMasteringPeak(true,20000,1));
  assert(!PeakRulesSupported(CurveSource::Sdr) && !PeakRulesSupported(CurveSource::Hlg));
  // Old version changes the static assignment. The companion remains intact.
  assert(library.Assign(CurveCircuit::Hdr10Native,8)==Result::Ok);
  assert(rules.Read(stored) && stored.at("hdr10-native").revision==2);
  assert(library.Read(snapshot));
  assert(PeakProfile(snapshot,CurveCircuit::Hdr10Native,config,std::nullopt)==8);
  assert(library.Delete(8,1)==Result::Ok);
  assert(library.Read(snapshot));
  assert(PeakProfile(snapshot,CurveCircuit::Hdr10Native,config,1000)==0);
  assert(PeakProfile(snapshot,CurveCircuit::Hdr10Native,config,3000)==7);
  auto oldRule = CB1::ToneCurves::detail::EncodeProfileRules(config);
  std::ofstream(path+".rules.json") << Json{{"version",1},{"circuits",{{"hdr10-rendering",oldRule}}}};
  assert(rules.Read(stored) && !stored.contains("hdr10-rendering"));
  assert(PeakProfile(snapshot,CurveCircuit::Hdr10Native,stored.at("hdr10-native"),3000)==7);
  assert(PeakProfile(snapshot,CurveCircuit::Hdr10Native,stored.at("hdr10-native"),5000)==0);
  auto currentRule = oldRule;
  currentRule["mode"] = "static";
  std::ofstream(path+".rules.json") << Json{{"version",1},
      {"circuits",{{"hdr10-rendering",oldRule},{"hdr10-native",currentRule}}}};
  assert(rules.Read(stored) && !stored.at("hdr10-native").byPeak);
  std::ofstream(path+".rules.json") << "not json";
  assert(list()["profileRulesError"]==true && list()["ok"]==true);
  request["revision"]=2;request["mode"]="static";request["bands"][0]["profile"]="8";
  assert(service.Handle(request,true)["reason"]=="storage-error");
  std::ifstream corrupt(path+".rules.json");std::string value;std::getline(corrupt,value);assert(value=="not json");
}