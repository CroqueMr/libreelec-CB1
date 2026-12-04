#include "cores/VideoPlayer/CB1ProcessingService.h"

#include <cassert>
#include <fstream>

using namespace CB1::Processing;
using namespace CB1::ToneCurves;

int main(int argc, char** argv)
{
  assert(argc == 2);
  const std::string path = argv[1];
  std::ofstream(path) << R"({"version":1,"curves":[{"id":7,"revision":3,"route":3,"name":"Legacy","targetNits":1000,"points":[[0,0],[10000,1000]]}],"assignments":[0,0,0,7]})";
  const Library library(path);
  SessionReceipt owner{SessionState::Pending, 12, 21, 7, 0, ""};
  owner.rememberedId = 7;
  size_t calls = 0;
  const Service service(library, [](CurveCircuit circuit) -> std::optional<Capabilities> {
    if (circuit != CurveCircuit::Hdr10Native)
      return {};
    Capabilities capabilities;
    capabilities.curve = true;
    capabilities.Allow(Tweak::Exposure);
    return capabilities;
  }, [&](const SessionRequest& request) {
    if (request.operation == SessionOperation::State)
      return owner;
    ++calls;
    if (request.generation != 12)
      return SessionReceipt{SessionState::Obsolete, request.generation, request.revision, 0, 0, "generation"};
    if (request.operation == SessionOperation::Apply)
    {
      assert(request.circuit == CurveCircuit::Hdr10Native && request.id == 7);
      assert(request.profileRevision == 3 && request.enabled && request.revision == 20);
      // The real playback owner, not the adapter, serializes revision CAS.
      if (calls != 1)
        return SessionReceipt{SessionState::Obsolete, request.generation, request.revision, 0, owner.effectiveId, "revision"};
    }
    else
      assert(request.revision == 21);
    return owner;
  });
  const auto invoke = [&](Json request) {
    request["version"] = 1;
    const auto response = service.Handle(request, true);
    assert(response["version"] == 1);
    return response;
  };
  const auto bad = [&](Json request, const char* reason) {
    const auto response = invoke(std::move(request));
    assert(!response["ok"].get<bool>() && response["reason"] == reason);
  };

  assert(service.Handle({{"version", 1}, {"op", "list"}})["reason"] == "local-only");
  assert(service.Handle({{"version", 2}, {"op", "list"}}, true)["reason"] == "unsupported-version");
  assert(service.Handle({{"version", 1.0}, {"op", "list"}}, true)["reason"] == "invalid-request");
  bad({{"op", "not-supported"}}, "unsupported-operation");
  bad({{"op", "list"}, {"path", "/etc/passwd"}}, "invalid-request");
  auto list = invoke({{"op", "list"}});
  assert(list["ok"] == true && list["storageVersion"] == 1);
  assert(list["profiles"].size() == 1 && list["profiles"][0]["id"] == 7);
  assert(list["profiles"][0]["curveEnabled"] == true);
  assert(list["assignments"]["hdr10-native"] == 7);
  assert(list["assignments"]["hdr10plus-native"] == 0);

  auto cap = invoke({{"op", "capabilities"}, {"circuit", "hdr10-native"}});
  assert(cap["ok"] == true && cap["available"] == true && cap["curve"] == true);
  assert(cap["tweaks"]["exposure"]["supported"] == true);
  assert(cap["tweaks"]["saturation"]["supported"] == false);
  assert(cap["tweaks"]["contrastPivot"]["requiresNonNeutral"] == "contrast");
  assert(cap["tweaks"]["contrastPivot"]["stage"] == "luminance" &&
         cap["tweaks"]["contrastPivot"]["owner"] == "CB1");
  cap = invoke({{"op", "capabilities"}, {"circuit", "sdr-default"}});
  assert(cap["available"] == false && cap["curve"] == false);
  cap = invoke({{"op", "capabilities"}, {"circuit", "hdr10plus-native"}});
  assert(cap["ok"] == true && cap["available"] == false && cap["curve"] == false);

  Json profile = {{"name", "Highlights"}, {"route", 3}, {"targetNits", 1000},
                  {"curveEnabled", false}, {"points", Json::array()},
                  {"tweaks", {{"exposure", 0.75}}}};
  Json create = {{"op", "create"}, {"profile", profile}};
  auto response = invoke(create);
  assert(response["ok"] == true);
  const auto id = response["profile"]["id"].get<uint64_t>();
  assert(id > 7 && response["profile"]["revision"] == 1);
  assert(response["profile"]["curveEnabled"] == false);
  bad(create, "duplicate-name");
  auto malformed = profile;
  malformed["name"] = "Invalid";
  malformed["gamut"] = 1.5;
  bad({{"op", "create"}, {"profile", malformed}}, "invalid-request");
  malformed.erase("gamut");
  malformed["tweaks"]["arbitraryShader"] = 1;
  bad({{"op", "create"}, {"profile", malformed}}, "invalid-profile");
  malformed = profile;
  malformed["name"] = "Conflicting mapper";
  malformed["curveEnabled"] = true;
  malformed["points"] = Json::parse("[[0,0],[10000,1000]]");
  malformed["tweaks"]["mapping"] = 1;
  bad({{"op", "create"}, {"profile", malformed}}, "invalid-profile");

  Json assign = {{"op", "assign"}, {"circuit", "hdr10-native"}, {"id", id},
                 {"profileRevision", 1}, {"expectedId", 7}};
  assert(invoke(assign)["ok"] == true);
  bad(assign, "conflict");
  auto resolution = invoke({{"op", "resolve"}, {"circuit", "hdr10-native"}, {"enabled", true}});
  assert(resolution["ok"] == true && resolution["status"] == "ready" && resolution["candidateId"] == id);
  resolution = invoke({{"op", "resolve"}, {"circuit", "hdr10-native"}, {"enabled", false}});
  assert(resolution["status"] == "bypassed" && resolution["rememberedId"] == id && resolution["candidateId"] == 0);

  profile["tweaks"]["saturation"] = 1.25;
  Json update = {{"op", "update"}, {"id", id}, {"profileRevision", 1}, {"profile", profile}};
  response = invoke(update);
  assert(response["ok"] == true && response["profile"]["revision"] == 2);
  bad(update, "conflict");
  resolution = invoke({{"op", "resolve"}, {"circuit", "hdr10-native"}, {"enabled", true}});
  assert(resolution["status"] == "unsupported" && resolution["candidateId"] == 0);

  Json duplicate = {{"op", "duplicate"}, {"id", id}, {"profileRevision", 2}, {"name", "Second"}};
  response = invoke(duplicate);
  assert(response["ok"] == true && response["profile"]["id"] != id);
  assert(response["profile"]["tweaks"]["saturation"] == 1.25);
  bad(duplicate, "duplicate-name");
  bad({{"op", "delete"}, {"id", id}, {"profileRevision", 1}}, "conflict");
  assert(invoke({{"op", "delete"}, {"id", id}, {"profileRevision", 2}})["ok"] == true);
  bad({{"op", "delete"}, {"id", id}, {"profileRevision", 2}}, "conflict");
  list = invoke({{"op", "list"}});
  assert(list["profiles"].size() == 2 && list["assignments"]["hdr10-native"] == 0);
  assert(list["storageVersion"] == 3);
  Snapshot persisted;
  assert(library.Read(persisted) && persisted.Find(7)->revision == 3);

  Json apply = {{"op", "apply"}, {"circuit", "hdr10-native"}, {"enabled", true}, {"id", 7},
                {"profileRevision", 3}, {"generation", 12}, {"revision", 20}};
  bad({{"op", "delete"}, {"id", -1}, {"profileRevision", 2}}, "invalid-request");
  auto validate = apply;
  validate["op"] = "validate";
  validate.erase("generation");
  validate.erase("revision");
  assert(invoke(validate)["status"] == "ready" && calls == 0);
  validate["profileRevision"] = 2;
  bad(validate, "conflict");
  validate["profileRevision"] = 3;
  validate["circuit"] = "dv-hdr10";
  assert(invoke(validate)["status"] == "unavailable" && calls == 0);
  validate["circuit"] = "hdr10-native";
  validate["enabled"] = false;
  assert(invoke(validate)["status"] == "bypassed" && calls == 0);
  response = invoke(apply);
  assert(response["ok"] == true && response["state"] == "pending" && response["effectiveId"] == 0);
  assert(response["revision"] == 21 && calls == 1);
  assert(invoke(apply)["state"] == "obsolete");
  Json receipt = {{"op", "receipt"}, {"generation", 12}, {"revision", 21}};
  assert(invoke({{"op", "state"}})["state"] == "pending");
  assert(invoke({{"op", "state"}})["revision"] == 21);
  assert(invoke({{"op", "state"}})["rememberedId"] == 7);
  owner.state = SessionState::Configured;
  assert(invoke(receipt)["state"] == "configured");
  assert(invoke(receipt)["effectiveId"] == 0);
  owner.state = SessionState::Presented;
  owner.effectiveId = 7;
  assert(invoke(receipt)["state"] == "presented" && invoke(receipt)["effectiveId"] == 7);

  owner.state = SessionState::Refused;
  owner.effectiveId = 0;
  owner.reason = "output-admission";
  response = invoke({{"op", "cancel"}, {"generation", 12}, {"revision", 21}});
  assert(response["state"] == "refused" && response["reason"] == "output-admission");
  receipt["generation"] = 13;
  assert(invoke(receipt)["state"] == "obsolete");
  receipt["generation"] = 12;
  owner.generation = 11;
  assert(invoke(receipt)["state"] == "obsolete");
  owner.generation = 12;
  owner.revision = 22;
  assert(invoke(receipt)["state"] == "obsolete");
  assert(Service(library).Handle({{"version", 1}, {"op", "receipt"}, {"generation", 12}, {"revision", 21}}, true)["state"] == "unavailable");

  // LLDV operations must supply the exact target shown to the local caller,
  // including clearing a profile and requests whose profile is portable.
  unsigned lldvCalls=0;
  const Service lldvService(library,{},[&](const SessionRequest& request) {
    ++lldvCalls;
    assert(request.circuit==CurveCircuit::DvToLldv && !request.id);
    const std::array<uint64_t,3> expected{17,8,32};
    assert(request.lldvTarget==expected);
    SessionReceipt result{SessionState::Presented,12,20,0,0,""};
    result.lldvTarget=expected;
    return result;
  });
  Json lldvApply={{"version",1},{"op","apply"},{"circuit","dv-lldv"},{"enabled",true},
      {"id",0},{"profileRevision",0},{"generation",12},{"revision",20}};
  assert(!lldvService.Handle(lldvApply,true)["ok"] && lldvCalls==0);
  lldvApply["lldvTarget"]=Json::array({17,0,32});
  assert(!lldvService.Handle(lldvApply,true)["ok"] && lldvCalls==0);
  lldvApply["lldvTarget"]=Json::array({17,8,32});
  const auto confirmed=lldvService.Handle(lldvApply,true);
  assert(confirmed["ok"] && confirmed["lldvTarget"]==lldvApply["lldvTarget"] && lldvCalls==1);

  // API stores bounded LUT samples, not filenames or shader code.
  Json calibrated = {{"name", "Calibration"}, {"route", 3}, {"targetNits", 1000},
                     {"gamut", 3}, {"curveEnabled", false}, {"points", Json::array()},
                     {"tweaks", Json::object()},
                     {"lut", Json::parse(R"({"version":1,"route":3,"primaries":"bt2020","transfer":"linear","targetNits":1000,"domainMin":[0,0,0],"domainMax":[1,1,1],"samples":[[0,0,0],[0.8,1,1]]})")}};
  response = invoke({{"op", "create"}, {"profile", calibrated}});
  assert(response["ok"] == true && response["profile"]["lut"]["primaries"] == "bt2020");
  const auto lutId = response["profile"]["id"].get<uint64_t>();
  validate["enabled"] = true;
  validate["id"] = lutId;
  validate["profileRevision"] = 1;
  assert(invoke(validate)["status"] == "unsupported");
  assert(invoke({{"op", "capabilities"}, {"circuit", "hdr10-native"}})["lut"] == false);
  assert(invoke({{"op", "assign"}, {"circuit", "hdr10-native"}, {"id", lutId},
                 {"profileRevision", 1}, {"expectedId", 0}})["ok"] == true);
  assert(invoke({{"op", "resolve"}, {"circuit", "hdr10-native"}, {"enabled", true}})["status"] == "unsupported");
  calibrated["name"] = "Bad calibration";
  calibrated["lut"]["path"] = "/not-an-api-input";
  bad({{"op", "create"}, {"profile", calibrated}}, "invalid-profile");
  calibrated["lut"].erase("path");
  calibrated["name"] = "Identity calibration";
  calibrated["lut"]["samples"][1][0] = 1;
  response = invoke({{"op", "create"}, {"profile", calibrated}});
  validate["id"] = response["profile"]["id"];
  assert(response["ok"] == true && invoke(validate)["status"] == "neutral");
  auto neutralApply = validate;
  neutralApply["op"] = "apply";
  neutralApply["generation"] = 12;
  neutralApply["revision"] = 20;
  bad(neutralApply, "neutral-profile");
  const auto lutCapabilities = [](CurveCircuit) -> std::optional<Capabilities> {
    Capabilities c;
    c.lut = true;
    return c;
  };
  validate["id"] = lutId;
  validate["version"] = 1;
  assert(Service(library, lutCapabilities).Handle(validate, true)["reason"] == "target-unavailable");
  const Service wrongTarget(library, lutCapabilities, {}, [](CurveCircuit, const Curve&) -> std::optional<bool> {
    return false;
  });
  assert(wrongTarget.Handle(validate, true)["reason"] == "target-mismatch");
  assert(wrongTarget.Handle({{"version", 1}, {"op", "resolve"}, {"circuit", "hdr10-native"},
                             {"enabled", true}}, true)["candidateId"] == 0);
  Json dormant = {{"name", "Saved pivot"}, {"route", 3}, {"targetNits", 1000},
                  {"curveEnabled", false}, {"points", Json::array()},
                  {"tweaks", {{"contrastPivot", 0.25}}}};
  auto dormantResult = invoke({{"op", "create"}, {"profile", dormant}});
  assert(dormantResult["ok"] == true);
  validate["id"] = dormantResult["profile"]["id"];
  validate["profileRevision"] = 1;
  assert(invoke(validate)["status"] == "neutral" && invoke(validate)["candidateId"] == 0);
  dormant["tweaks"]["contrast"] = 1.5;
  auto activeResult = invoke({{"op", "update"}, {"id", validate["id"]}, {"profileRevision", 1},
                              {"profile", dormant}});
  assert(activeResult["ok"] == true);
  validate["profileRevision"] = 2;
  assert(invoke(validate)["status"] == "unsupported");

  std::ofstream(path) << R"({"version":2,"curves":[{"id":70,"revision":4,"route":3,"name":"Old V2","targetNits":1000,"points":[[0,0],[10000,1000]]}],"assignments":{"hdr10-rendering":70,"future-circuit":70},"lastId":70})";
  list = invoke({{"op", "list"}});
  assert(list["storageVersion"] == 2 && list["assignments"]["hdr10-native"] == 70);
  assert(list["profiles"][0]["id"] == 70 && list["profiles"][0]["revision"] == 4);
  assert(invoke({{"op", "duplicate"}, {"id", 70}, {"profileRevision", 4}, {"name", "From V2"}})["ok"] == true);
  assert(library.Read(persisted) && persisted.schema == 2 && persisted.Find(70)->revision == 4);
  assert(persisted.unknownAssignments.at("future-circuit") == 70);
  // Persistent selection has its own target/capability check, independent of
  // the currently playing circuit. Refusal cannot change the stored profile.
  unsigned defaultChecks=0;
  bool targetReady=false;
  Service defaultService(library, {}, {}, {}, {}, [&](CurveCircuit circuit,const Curve& candidate,const std::array<uint64_t,3>& target) -> const char* {
    ++defaultChecks;
    assert(circuit==CurveCircuit::Hdr10Native && candidate.id==70);
    assert((target==std::array<uint64_t,3>{}));
    return targetReady ? nullptr : "target-unavailable";
  });
  Json assignment={{"version",1},{"op","assign"},{"circuit","hdr10-native"},
      {"id",70},{"profileRevision",4},{"expectedId",70}};
  assert(defaultService.Handle(assignment,true)["reason"]=="target-unavailable");
  assert(library.Read(persisted) && persisted.Assigned(CurveCircuit::Hdr10Native)->id==70);
  targetReady=true;
  assert(defaultService.Handle(assignment,true)["ok"] && defaultChecks==2);
  targetReady=false;
  assignment["id"]=0;assignment["profileRevision"]=0;
  assert(defaultService.Handle(assignment,true)["ok"] && defaultChecks==2);
  assert(library.Read(persisted) && !persisted.Assigned(CurveCircuit::Hdr10Native));
  Service defaultLldv(library, {}, {}, {}, {}, [](CurveCircuit circuit,const Curve& candidate,const std::array<uint64_t,3>& target) -> const char* {
    assert(circuit==CurveCircuit::DvToLldv && candidate.id==70);
    return target==std::array<uint64_t,3>{17,8,32} ? nullptr : "target-changed";
  });
  Json lldvAssign={{"version",1},{"op","assign"},{"circuit","dv-lldv"},
      {"id",70},{"profileRevision",4},{"expectedId",0}};
  assert(defaultLldv.Handle(lldvAssign,true)["reason"]=="invalid-request");
  lldvAssign["lldvTarget"]={17,7,32};
  assert(defaultLldv.Handle(lldvAssign,true)["reason"]=="target-changed");
  lldvAssign["lldvTarget"]={17,8,32};
  assert(defaultLldv.Handle(lldvAssign,true)["ok"]);
  assert(library.Read(persisted) && persisted.Assigned(CurveCircuit::DvToLldv)->id==70);
  lldvAssign["id"]=0;lldvAssign["profileRevision"]=0;lldvAssign["expectedId"]=70;lldvAssign.erase("lldvTarget");
  assert(defaultLldv.Handle(lldvAssign,true)["ok"]);
  const auto beforePreset=library.ReadPreset(CurveCircuit::DvToDvReference);
  assert(beforePreset && library.SavePreset(CurveCircuit::DvToDvReference,PresetChoice::User(70,4),beforePreset)==Result::Ok);
  assert(library.SavePreset(CurveCircuit::DvToDvReference,PresetChoice::Adaptive(),beforePreset)==Result::Conflict);
  assert(library.ReadPreset(CurveCircuit::DvToDvReference)->assigned==70);
  // Malformed persisted data must not be replaced by an API mutation.
  std::ofstream(path) << "malformed";
  bad(create, "storage-error");
  std::ifstream damaged(path);
  std::string stillDamaged;
  damaged >> stillDamaged;
  assert(stillDamaged == "malformed");
}
