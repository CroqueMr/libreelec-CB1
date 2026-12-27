/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "network/httprequesthandler/CB1StudioProtocol.h"
#include <cassert>
using namespace CB1::Studio;
int main()
{
  assert(OriginMatches("localhost:8080","http://localhost:8080"));
  assert(OriginMatches("[::1]:8080","https://[::1]:8080"));
  assert(!OriginMatches("localhost:8080","https://other.invalid"));
  assert(!OriginMatches("localhost:8080",""));
  assert(!OriginMatches("localhost:8080","http://localhost:8080/path"));
  assert(!OriginMatches("bad/host","http://bad/host"));
  assert(AllowedOperation("list") && AllowedOperation("liveRestore") && AllowedOperation("capture"));
  assert(!AllowedOperation("System.Exec") && !AllowedOperation("File.Open"));
  assert(AllowedOperation("remoteState") && AllowedOperation("remoteAction") &&
         AllowedOperation("remoteService") && !AllowedOperation("remoteExec"));
  for (const auto op : STUDIO_OPERATIONS)
    assert(RemoteOperation(op) == (op == "remoteState" || op == "remoteAction" ||
                                   op == "remoteService" || op == "playback"));
  for (const auto op : SERVICE_OPERATIONS)
    assert(!RemoteOperation(op));
  assert(!RemoteOperation("remoteExec") && !RemoteOperation("systemReboot") &&
         !RemoteOperation("login") && !RemoteOperation("settingsApply"));
  Json remote={{"version",1},{"op","remoteAction"},{"action","chapter"},
               {"serial","9007199254740993"},{"value",3}};
  assert(DecodeRequestIdentifiers(remote) && remote["serial"]==9007199254740993ULL);
  remote["serial"]="1.5";
  assert(!DecodeRequestIdentifiers(remote));
  for (const char* bank : {"input", "output", "both"})
  {
    Json scopes={{"version",1},{"op","videoAnalyzer"},{"seq","0"},{"rgb",bank}};
    assert(DecodeRequestIdentifiers(scopes));
  }
  Json lumaOnly={{"version",1},{"op","videoAnalyzer"},{"seq","0"}};
  assert(DecodeRequestIdentifiers(lumaOnly) && RequestedAnalyzerRgb(lumaOnly)==AnalyzerRgb::None);
  Json freeze={{"version",1},{"op","videoAnalyzer"},{"seq","0"},{"freeze",true}};
  assert(!DecodeRequestIdentifiers(freeze));
  freeze["picture"]="42";
  assert(DecodeRequestIdentifiers(freeze));
  Json invalidScope={{"version",1},{"op","videoAnalyzer"},{"seq","0"},{"rgb","other"}};
  assert(!DecodeRequestIdentifiers(invalidScope));
  invalidScope["rgb"]=42;
  assert(!DecodeRequestIdentifiers(invalidScope));
  Json request={{"version",1},{"op","assign"},{"id","18446744073709551615"},{"profileRevision","9007199254740993"},{"expectedId","0"},{"lldvTarget",Json::array({"42","19","2"})}};
  assert(DecodeIdentifiers(request));
  assert(request["id"].get<uint64_t>()==UINT64_MAX && request["profileRevision"].get<uint64_t>()==9007199254740993ULL);
  assert(request["lldvTarget"][1]==19);
  Json imported={{"sourceId","9007199254740993"},{"sourceRevision","18446744073709551615"}};
  assert(DecodeIdentifiers(imported) && imported["sourceId"].get<uint64_t>()==9007199254740993ULL);
  Json rr={{"candidateId",UINT64_MAX}};EncodeIdentifiers(rr);assert(rr["candidateId"]=="18446744073709551615");
  Json display={{"lldvTarget",Json::array({UINT64_MAX,9007199254740993ULL,2})},
                {"defaultLldvTarget",Json::array({9007199254740993ULL,UINT64_MAX,4})}};
  EncodeIdentifiers(display);
  assert(display["lldvTarget"]==Json::array({"18446744073709551615","9007199254740993","2"}));
  assert(display["defaultLldvTarget"]==Json::array({"9007199254740993","18446744073709551615","4"}));
  Json bad={{"id","18446744073709551616"}};assert(!DecodeIdentifiers(bad));
  bad={{"id",-1}};assert(!DecodeIdentifiers(bad));
  bad={{"id","1e10"}};assert(!DecodeIdentifiers(bad));
  bad={{"id",1.5}};assert(!DecodeIdentifiers(bad));
  Json response={{"profiles",Json::array({{{"id",UINT64_MAX},{"revision",9007199254740993ULL},{"route",3},{"targetNits",1000}}})},{"assignments",{{"dv-sdr",UINT64_MAX}}},{"lldvTarget",Json::array({42,19,2})}};
  EncodeIdentifiers(response);
  assert(response["profiles"][0]["id"]=="18446744073709551615" && response["profiles"][0]["revision"]=="9007199254740993");
  assert(response["profiles"][0]["route"]==3 && response["profiles"][0]["targetNits"]==1000);
  assert(response["assignments"]["dv-sdr"]=="18446744073709551615");
  assert(response["lldvTarget"][1]=="19");
}
