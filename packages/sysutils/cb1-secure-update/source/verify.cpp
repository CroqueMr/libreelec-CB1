// SPDX-License-Identifier: GPL-2.0-or-later
// One verifier for the running system and the initramfs. Minisign owns signatures;
// libsodium owns SHA-256. Parse only the exact, verified metadata bytes.
#include <nlohmann/json.hpp>
#include <sodium.h>
#include <array>
#include <cerrno>
#include <ctime>
#include <filesystem>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>
#include <fcntl.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#ifndef CB1_ROOT_KEY_FILE
#define CB1_ROOT_KEY_FILE "/etc/cb1-update/root.pub"
#endif
#ifndef CB1_MINISIGN_PATH
#define CB1_MINISIGN_PATH "/usr/bin/minisign"
#endif

namespace fs = std::filesystem;
using Json = nlohmann::json;
using U64 = uint64_t;
constexpr U64 Repo = 1388186965;
constexpr U64 Protocol = 1;
constexpr U64 Day = 86400;
constexpr U64 MaxArchive = 8ULL * 1024 * 1024 * 1024;
constexpr size_t MaxMetadata = 1024 * 1024;
constexpr const char* Target = "Generic.x86_64";

void require(bool ok, const char* message)
{
  if (!ok) throw std::runtime_error(message);
}

class Fd
{
public:
  explicit Fd(int value) : fd(value) { require(fd >= 0, "Cannot open update file"); }
  ~Fd() { close(fd); }
  Fd(const Fd&) = delete;
  Fd& operator=(const Fd&) = delete;
  operator int() const { return fd; }
private:
  int fd;
};

void writeAll(int fd, const std::string& data)
{
  size_t offset = 0;
  while (offset < data.size())
  {
    const auto n = write(fd, data.data() + offset, data.size() - offset);
    if (n < 0 && errno == EINTR) continue;
    require(n > 0, "Cannot write update state");
    offset += static_cast<size_t>(n);
  }
}

void directory(const fs::path& path)
{
  struct stat st{};
  require(lstat(path.c_str(), &st) == 0 && S_ISDIR(st.st_mode), "Invalid update directory");
}

bool stateExists(const fs::path& path)
{
  struct stat st{};
  if (lstat(path.c_str(), &st) == 0) return true;
  require(errno == ENOENT, "Cannot access update state");
  return false;
}

std::string readText(const fs::path& path, size_t limit = MaxMetadata)
{
  Fd fd(open(path.c_str(), O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK));
  struct stat st{};
  require(fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && st.st_size > 0 &&
          static_cast<U64>(st.st_size) <= limit, "Invalid update metadata size or type");
  std::string data(static_cast<size_t>(st.st_size), '\0');
  size_t position = 0;
  while (position < data.size())
  {
    const auto n = read(fd, data.data() + position, data.size() - position);
    if (n < 0 && errno == EINTR) continue;
    require(n > 0, "Incomplete update metadata");
    position += static_cast<size_t>(n);
  }
  char extra;
  require(read(fd, &extra, 1) == 0, "Update metadata changed during read");
  return data;
}

std::string hex(const unsigned char* hash, size_t size)
{
  std::string result(size * 2 + 1, '\0');
  sodium_bin2hex(result.data(), result.size(), hash, size);
  result.resize(size * 2);
  return result;
}

std::string digest(const std::string& bytes)
{
  unsigned char result[crypto_hash_sha256_BYTES];
  crypto_hash_sha256(result, reinterpret_cast<const unsigned char*>(bytes.data()), bytes.size());
  return hex(result, sizeof(result));
}

bool safeId(const std::string& id)
{
  return !id.empty() && id.size() <= 128 && id != "." && id != ".." &&
      id.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-") == std::string::npos;
}

bool hashString(const std::string& value, size_t length = 64)
{
  return value.size() == length && value.find_first_not_of("0123456789abcdef") == std::string::npos;
}

bool publicKey(const std::string& key)
{
  return key.size() == 56 && key.find_first_not_of(
      "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=") == std::string::npos;
}

std::string rootKey()
{
  auto key = readText(CB1_ROOT_KEY_FILE, 1024);
  while (!key.empty() && (key.back() == '\n' || key.back() == '\r')) key.pop_back();
  const auto pos = key.find_last_of('\n');
  if (pos != std::string::npos) key.erase(0, pos + 1);
  require(publicKey(key), "Invalid embedded update trust key");
  return key;
}

bool signature(const std::string& bytes, const std::string& sig, const std::string& key)
{
  require(publicKey(key), "Invalid update public key");
  // Immutable in-memory files ensure that the parser consumes the same bytes
  // as the independent, upstream Minisign verifier.
  Fd data(memfd_create("cb1-update-metadata", MFD_ALLOW_SEALING));
  Fd sign(memfd_create("cb1-update-signature", MFD_ALLOW_SEALING));
  writeAll(data, bytes);
  writeAll(sign, sig);
  for (int fd : {static_cast<int>(data), static_cast<int>(sign)})
  {
    require(lseek(fd, 0, SEEK_SET) == 0 &&
            fcntl(fd, F_ADD_SEALS, F_SEAL_WRITE | F_SEAL_GROW | F_SEAL_SHRINK | F_SEAL_SEAL) == 0,
            "Cannot protect signed metadata");
  }
  const auto dataPath = "/proc/self/fd/" + std::to_string(static_cast<int>(data));
  const auto sigPath = "/proc/self/fd/" + std::to_string(static_cast<int>(sign));
  const pid_t child = fork();
  require(child >= 0, "Cannot launch update verifier");
  if (child == 0)
  {
    execl(CB1_MINISIGN_PATH, CB1_MINISIGN_PATH, "-V", "-H", "-q", "-P", key.c_str(),
          "-m", dataPath.c_str(), "-x", sigPath.c_str(), static_cast<char*>(nullptr));
    _exit(127);
  }
  int status;
  pid_t result;
  do { result = waitpid(child, &status, 0); } while (result < 0 && errno == EINTR);
  require(result == child, "Cannot wait for update verifier");
  return WIFEXITED(status) && WEXITSTATUS(status) == 0;
}

Json parse(const std::string& bytes)
{
  std::vector<std::set<std::string>> keys;
  auto callback = [&keys](int depth, Json::parse_event_t event, Json& value) {
    require(depth <= 16, "Update metadata nesting is too large");
    if (event == Json::parse_event_t::object_start) keys.emplace_back();
    if (event == Json::parse_event_t::key)
      require(!keys.empty() && keys.back().insert(value.get<std::string>()).second,
              "Duplicate update metadata field");
    if (event == Json::parse_event_t::object_end) keys.pop_back();
    return true;
  };
  return Json::parse(bytes, callback);
}

void fields(const Json& value, std::initializer_list<const char*> names)
{
  require(value.is_object() && value.size() == names.size(), "Unexpected update metadata fields");
  for (const char* name : names) require(value.contains(name), "Missing update metadata field");
}

U64 integer(const Json& value, const char* name)
{
  const auto& item = value.at(name);
  require(item.is_number_unsigned(), "Invalid update metadata number");
  return item.get<U64>();
}

std::string string(const Json& value, const char* name)
{
  const auto& item = value.at(name);
  require(item.is_string(), "Invalid update metadata text");
  return item.get<std::string>();
}

std::string id(const Json& value, const char* name)
{
  auto text = string(value, name);
  require(safeId(text), "Invalid update identifier");
  return text;
}

void identity(const Json& value)
{
  require(integer(value, "schema") == 1 && integer(value, "repo") == Repo,
          "Unsupported update schema or repository");
}

void fresh(const Json& value, U64 now, U64 maxDays)
{
  const auto issued = integer(value, "issued"), expires = integer(value, "expires");
  require(issued <= now && expires > now && expires - issued <= maxDays * Day,
          "Update metadata has expired or clock is not reliable");
}

void atomicState(const fs::path& dir, const Json& value)
{
  std::string temporary = (dir / "state.XXXXXX").string();
  Fd fd(mkstemp(temporary.data()));
  try
  {
    writeAll(fd, value.dump());
    require(fsync(fd) == 0 && rename(temporary.c_str(), (dir / "state.json").c_str()) == 0,
            "Cannot persist authenticated update state");
    Fd parent(open(dir.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW));
    require(fsync(parent) == 0, "Cannot synchronize authenticated update state");
  }
  catch (...) { unlink(temporary.c_str()); throw; }
}

std::string verifiedSigner(const Json& policy, const std::string& bytes, const std::string& sig)
{
  for (const auto& key : policy.at("keys"))
    if (signature(bytes, sig, string(key, "public_key"))) return id(key, "id");
  throw std::runtime_error("Release signature verification failed");
}

void identityFields(const Json& item)
{
  id(item, "id");
  require(integer(item, "sequence") > 0 && integer(item, "security_epoch") > 0 &&
          integer(item, "protocol") > 0 && integer(item,"data_epoch")>0, "Invalid release identity");
}

std::string reason(const Json& entry, const Json& policy, const Json& build, U64 floor)
{
  const auto name = id(entry, "id");
  if (integer(entry, "protocol") != Protocol) return "Unsupported update protocol";
  if (integer(entry, "security_epoch") < floor) return "Below security floor";
  if (integer(entry, "security_epoch") > floor) return "Recovery policy must authorize the new security epoch";
  for (const auto& revoked : policy.at("revoked"))
    if (revoked.get<std::string>() == name) return "Revoked release";
  const auto seq = integer(entry, "sequence"), installed = integer(build, "sequence");
  if (seq == installed || name == id(build, "id")) return "Already installed";
  return "";
}

void fileDescription(const Json& value, bool archive)
{
  if (archive)
  {
    fields(value, {"asset_id", "name", "bytes", "sha256"});
    const auto name = id(value, "name");
    require(name.size() > 4 && name.substr(name.size()-4) == ".tar" && integer(value,"asset_id") > 0,
            "Invalid update archive identity");
  }
  else fields(value, {"bytes", "sha256"});
  require(integer(value, "bytes") > 0 && integer(value, "bytes") <= MaxArchive &&
          hashString(string(value, "sha256")), "Invalid signed file description");
}

void checkFile(const fs::path& path, const Json& description)
{
  Fd fd(open(path.c_str(), O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK));
  struct stat st{};
  const U64 expected = integer(description,"bytes");
  require(fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && st.st_size >= 0 &&
          static_cast<U64>(st.st_size) == expected, "Update file size or type mismatch");
  crypto_hash_sha256_state hash;
  crypto_hash_sha256_init(&hash);
  std::array<unsigned char, 65536> buffer{};
  U64 size = 0;
  while (true)
  {
    const auto n = read(fd, buffer.data(), buffer.size());
    if (n < 0 && errno == EINTR) continue;
    require(n >= 0, "Cannot read update file");
    if (n == 0) break;
    size += static_cast<U64>(n);
    require(size <= expected, "Update file changed during verification");
    crypto_hash_sha256_update(&hash, buffer.data(), static_cast<U64>(n));
  }
  unsigned char result[crypto_hash_sha256_BYTES];
  crypto_hash_sha256_final(&hash, result);
  require(size == expected && hex(result,sizeof(result)) == string(description,"sha256"),
          "Update SHA-256 verification failed");
}

struct Trust
{
  Json policy, catalogue, build, state;
  U64 floor;
};

Trust load(const fs::path& bundle, const fs::path& trust, const fs::path& buildPath)
{
  directory(bundle);
  directory(trust);
  auto build = parse(readText(buildPath));
  fields(build,{"schema","repo","target","id","sequence","security_epoch","protocol","data_epoch","built_at"});
  identity(build); identityFields(build);
  require(string(build,"target") == Target && integer(build,"protocol") == Protocol,
          "Installed build does not support secure updates");
  const auto time = std::time(nullptr);
  require(time > 0 && static_cast<U64>(time) + 300 >= integer(build,"built_at"), "System clock is not reliable");
  U64 now=static_cast<U64>(time);
  const bool persisted = stateExists(trust/"state.json");
  Json state = persisted ? parse(readText(trust/"state.json")) :
      Json{{"epoch",U64(0)},{"policy_sha256",""},{"sequence",U64(0)},{"catalogue_sha256",""},
           {"security_floor",integer(build,"security_epoch")},{"last_time",U64(0)}};
  fields(state,{"epoch","policy_sha256","sequence","catalogue_sha256","security_floor","last_time"});
  if (persisted)
  {
    const U64 sequence=integer(state,"sequence");
    require(integer(state,"epoch")>0 && integer(state,"security_floor")>0 &&
            integer(state,"last_time")>0 && hashString(string(state,"policy_sha256")) &&
            (sequence ? hashString(string(state,"catalogue_sha256")) : string(state,"catalogue_sha256").empty()),
            "Authenticated update state is invalid");
  }
  const auto previousTime=integer(state,"last_time");
  require(now + 300 >= previousTime, "System clock moved backwards");
  now=std::max(now,previousTime);
  const auto policyBytes=readText(bundle/"policy.json");
  require(signature(policyBytes,readText(bundle/"policy.json.minisig",4096),rootKey()),
          "Root policy signature verification failed");
  auto policy=parse(policyBytes);
  fields(policy,{"schema","repo","epoch","issued","expires","security_floor","keys","revoked"});
  identity(policy);fresh(policy,now,366);
  U64 epoch=integer(policy,"epoch"), oldEpoch=integer(state,"epoch");
  const auto policyHash=digest(policyBytes);
  require(epoch>0 && epoch>=oldEpoch && (epoch!=oldEpoch || policyHash==string(state,"policy_sha256")),
          "Update key policy rollback or conflicting epoch");
  const U64 floor=integer(policy,"security_floor");
  require(floor>=integer(state,"security_floor") && floor>=integer(build,"security_epoch"), "Update security floor regressed");
  const auto& keys=policy.at("keys"); const auto& revoked=policy.at("revoked");
  require(keys.is_array() && !keys.empty() && keys.size()<=8 && revoked.is_array() && revoked.size()<=512,
          "Invalid update key policy");
  std::set<std::string> keyIds, keyValues, revokedIds;
  for (const auto& key : keys)
  {
    fields(key,{"id","public_key"});
    const auto pub=string(key,"public_key");
    require(publicKey(pub) && keyIds.insert(id(key,"id")).second && keyValues.insert(pub).second,
            "Invalid or repeated release key");
  }
  for (const auto& entry : revoked)
    require(entry.is_string() && safeId(entry.get<std::string>()) && revokedIds.insert(entry.get<std::string>()).second,
            "Invalid revoked release identifier");
  // Commit a newly authenticated revocation even when the catalogue is unavailable.
  if (epoch!=oldEpoch) { state["sequence"]=U64(0); state["catalogue_sha256"]=""; }
  state["epoch"]=epoch;state["policy_sha256"]=policyHash;state["security_floor"]=floor;state["last_time"]=now;
  atomicState(trust,state);
  const auto catalogueBytes=readText(bundle/"catalogue.json");
  const auto signer=verifiedSigner(policy,catalogueBytes,readText(bundle/"catalogue.json.minisig",4096));
  auto catalogue=parse(catalogueBytes);
  fields(catalogue,{"schema","repo","key_epoch","sequence","issued","expires","key_id","entries"});
  identity(catalogue);fresh(catalogue,now,31);
  require(integer(catalogue,"key_epoch")==epoch && id(catalogue,"key_id")==signer &&
          integer(catalogue,"expires")<=integer(policy,"expires"), "Catalogue does not match trusted policy");
  const U64 seq=integer(catalogue,"sequence"), previous=integer(state,"sequence");
  const auto catalogHash=digest(catalogueBytes);
  require(seq>0 && seq>=previous && (seq!=previous || catalogHash==string(state,"catalogue_sha256")),
          "Catalogue rollback or conflicting sequence");
  const auto& entries=catalogue.at("entries");
  require(entries.is_array() && entries.size()<=256,"Invalid release catalogue size");
  std::set<std::string> ids;std::set<U64> sequences;
  for (const auto& entry : entries)
  {
    fields(entry,{"id","version","sequence","security_epoch","protocol","data_epoch","preview","date","manifest_asset_id",
                  "manifest_sig_asset_id","github_release_id","archive_bytes","manifest_sha256","notes"});
    identityFields(entry);
    require(ids.insert(id(entry,"id")).second && sequences.insert(integer(entry,"sequence")).second &&
            safeId(string(entry,"version")) && entry.at("preview").is_boolean() && integer(entry,"date")<=now &&
            integer(entry,"manifest_asset_id")>0 && integer(entry,"manifest_sig_asset_id")>0 && integer(entry,"github_release_id")>0 && integer(entry,"archive_bytes")>0 && integer(entry,"archive_bytes")<=MaxArchive &&
            hashString(string(entry,"manifest_sha256")) && string(entry,"notes").size()<=16384,
            "Invalid or repeated catalogue release");
  }
  state["sequence"]=seq;state["catalogue_sha256"]=catalogHash;atomicState(trust,state);
  return {policy,catalogue,build,state,floor};
}

Json release(const fs::path& bundle, const Trust& trust, const std::string& selected, const std::string& action)
{
  require(safeId(selected) && (action=="update" || action=="rollback"), "Invalid update request");
  const Json* approved=nullptr;
  for (const auto& entry : trust.catalogue.at("entries"))
    if (id(entry,"id")==selected) approved=&entry;
  require(approved!=nullptr, "Release is not in the signed catalogue");
  const std::string why=reason(*approved,trust.policy,trust.build,trust.floor);
  require(why.empty(),why.c_str());
  const bool older=integer(*approved,"sequence")<integer(trust.build,"sequence");
  require((older && action=="rollback") || (!older && action=="update"), "Explicit rollback authorization required");
  const auto bytes=readText(bundle/"manifest.json");
  require(digest(bytes)==string(*approved,"manifest_sha256"), "Manifest does not match the signed catalogue");
  const auto signer=verifiedSigner(trust.policy,bytes,readText(bundle/"manifest.json.minisig",4096));
  auto manifest=parse(bytes);
  fields(manifest,{"schema","repo","target","id","version","sequence","security_epoch","protocol","data_epoch","commit","key_id","archive","kernel","system"});
  identity(manifest);identityFields(manifest);
  require(string(manifest,"target")==Target && id(manifest,"key_id")==signer && hashString(string(manifest,"commit"),40),
          "Manifest target or signer mismatch");
  for (const char* field : {"id","version","sequence","security_epoch","protocol","data_epoch"})
    require(manifest.at(field)==approved->at(field),"Manifest release identity mismatch");
  fileDescription(manifest.at("archive"),true);fileDescription(manifest.at("kernel"),false);fileDescription(manifest.at("system"),false);
  require(integer(manifest.at("archive"),"bytes")==integer(*approved,"archive_bytes"),"Catalogue archive size mismatch");
  require(integer(manifest.at("kernel"),"bytes")+integer(manifest.at("system"),"bytes")<=integer(manifest.at("archive"),"bytes"),
          "Invalid update component sizes");
  return manifest;
}

int main(int argc, char** argv)
{
  try
  {
    require(sodium_init()>=0,"Cannot initialize update hashing");
    require(argc>=5,"Invalid verifier arguments");
    const std::string command=argv[1];const fs::path bundle=argv[2];
    require(((command=="catalogue" || command=="boot") && argc==5) ||
            (command=="target" && argc==6) ||
            ((command=="release" || command=="archive") && argc==7), "Unknown verifier command");
    const fs::path trustDir=argv[3];directory(trustDir);
    Fd lock(open((trustDir/"lock").c_str(), O_CREAT | O_RDWR | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK, 0600));
    require(flock(lock, LOCK_EX) == 0, "Cannot lock authenticated update state");
    const Trust trust=load(bundle,trustDir,argv[4]);
    if (command=="catalogue")
    {
      Json result=trust.catalogue;
      for (auto& entry : result["entries"])
      {
        const auto why=reason(entry,trust.policy,trust.build,trust.floor);
        entry["reason"]=why;
        entry["action"]=why.empty() ? (integer(entry,"sequence")<integer(trust.build,"sequence") ? "rollback" : "update") : "";
      }
      std::cout<<result.dump()<<'\n';return 0;
    }
    std::string selected, action;
    if (command=="boot" || command=="target")
    {
      const auto request=parse(readText(bundle/(command=="boot" ? "request.json" : "installing.json"),4096));fields(request,{"id","action"});
      selected=id(request,"id");action=string(request,"action");
    }
    else { selected=argv[5];action=argv[6]; }
    auto manifest=release(bundle,trust,selected,action);
    if (command=="archive" || command=="boot") checkFile(bundle/"archive.tar",manifest.at("archive"));
    if (command=="target")
    {
      const fs::path target=argv[5];directory(target);
      const auto build=parse(readText(target/"usr/share/cb1-update/build.json"));
      fields(build,{"schema","repo","target","id","sequence","security_epoch","protocol","data_epoch","built_at"});
      identity(build);identityFields(build);
      for (const char* field : {"id","target","sequence","security_epoch","protocol","data_epoch"})
        require(build.at(field)==manifest.at(field),"Target system identity differs from signed release");
      require(readText(target/"etc/cb1-update/root.pub",1024)==readText(CB1_ROOT_KEY_FILE,1024),
              "Target system does not preserve the embedded recovery key");
      for (const char* executable : {"usr/bin/cb1-update-verify","usr/bin/minisign","usr/bin/cb1-update-manager"})
      {
        struct stat st{};
        require(lstat((target/executable).c_str(), &st)==0 && S_ISREG(st.st_mode) && (st.st_mode & 0111),
                "Target system is missing the secure update implementation");
      }
    }
    if (command=="boot")
    {
      const auto native=bundle/"native";directory(native);
      std::set<std::string> names;
      for (const auto& entry : fs::directory_iterator(native)) names.insert(entry.path().filename().string());
      require(names==std::set<std::string>{"KERNEL","SYSTEM"},"Unexpected prepared update files");
      checkFile(native/"KERNEL",manifest.at("kernel"));checkFile(native/"SYSTEM",manifest.at("system"));
    }
    std::cout<<manifest.dump()<<'\n';return 0;
  }
  catch (const std::exception& error)
  {
    std::cerr<<"CB1 update: "<<error.what()<<'\n';return 1;
  }
}
