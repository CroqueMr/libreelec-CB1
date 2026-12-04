/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "network/httprequesthandler/CB1StudioLogs.h"
#include "utils/Base64.h"

#include <cassert>
#include <chrono>
#include <filesystem>
#include <condition_variable>
#include <thread>
#include <mutex>
#include <fstream>
#include <string>
#include <unistd.h>

using namespace CB1::Studio;
using namespace std::chrono_literals;
using Json = nlohmann::json;
namespace fs = std::filesystem;

static void Write(const fs::path& path, std::string_view bytes, bool append = false)
{
  std::ofstream file(path, std::ios::binary | (append ? std::ios::app : std::ios::trunc));
  file.write(bytes.data(), bytes.size());
  assert(file);
}
static std::string Bytes(const Json& result)
{
  assert(result.at("ok")==true);
  return Base64::Decode(result.at("data").get<std::string>());
}
static bool OK(const Json& response) { return response.at("ok").get<bool>(); }

int main(int argc, char** argv)
{
  assert(argc == 2);
  const fs::path dir=argv[1], current=dir/"kodi.log", previous=dir/"kodi.old.log";
  std::string uploaded;
  int calls=0;
  auto paste=[&](std::string_view bytes) {
    ++calls;
    uploaded.assign(bytes);
    return PasteResult{PasteStatus::OK,"https://paste.libreelec.tv/synthetic-id\n"};
  };
  StudioLogStore store(current, previous, paste);
  const Json read={{"op","logRead"},{"source","current"}};
  const Json download={{"op","logDownload"},{"source","current"}};
  const Json prepare={{"op","sharePrepare"},{"source","current"}};
  const std::string raw=std::string("2026-11-29 T:1 DEBUG: tab\t line\n  continuation\n")+
                        std::string("\0\xff\xe2",3);
  assert(!OK(store.Handle({{"op","logRead"},{"source","../kodi.log"}})));
  assert(!OK(store.Handle({{"op","logRead"},{"source","previous"}})));
  Write(current,raw);
  const auto first=store.Handle(read);
  assert(Bytes(first)==raw && first.at("name")=="kodi.log");
  assert(Bytes(store.Handle(download))==raw);
  const std::string append="\x82\xac\n";
  Write(current,append,true);
  auto follow=read; follow["cursor"]=first.at("cursor");
  auto next=store.Handle(follow);
  assert(Bytes(next)==append && !next.at("reset").get<bool>());
  Write(current,std::string(300,'r'));
  follow["cursor"]=next.at("cursor");
  auto truncated=store.Handle(follow);
  assert(truncated.at("reset")==true && Bytes(truncated)==std::string(300,'r'));
  fs::rename(current,previous);
  Write(current,"fresh\n");
  follow["cursor"]=truncated.at("cursor");
  auto rotated=store.Handle(follow);
  assert(rotated.at("reset")==true && Bytes(rotated)=="fresh\n");
  assert(Bytes(store.Handle({{"op","logRead"},{"source","previous"}}))==std::string(300,'r'));

  const std::string longLog(200000,'x');
  Write(current,longLog);
  auto tail=store.Handle(read);
  auto tailBytes=Bytes(tail);
  assert(tailBytes.size()<=128*1024 && tail.at("earlier")==true);
  auto earlier=read;
  earlier["direction"]="before";
  earlier["cursor"]=tail.at("beforeCursor");
  assert(Bytes(store.Handle(earlier))+tailBytes==longLog);
  assert(Bytes(store.Handle(download))==longLog);
  Write(current,std::string(9*1024*1024,'z'));
  assert(!OK(store.Handle(download)));
  assert(!OK(store.Handle(prepare)));
  assert(!OK(store.Handle({{"op","logRead"},{"source","current"},{"cursor",{{"file","x"},{"offset","-1"}}}})));

  Write(current,"no secrets\nmultiline\n");
  auto snap=store.Handle(prepare);
  assert(OK(snap) && snap.at("length")=="21");
  const auto token=snap.at("token");
  assert(!OK(store.Handle({{"op","shareCreate"},{"token",token},{"confirm",false}})));
  assert(calls==0);
  Write(current,"appended but not shared\n",true);
  assert(OK(store.Handle({{"op","shareCreate"},{"token",token},{"confirm",true}})));
  assert(calls==1 && uploaded=="no secrets\nmultiline\n");
  assert(!OK(store.Handle({{"op","shareCreate"},{"token",token},{"confirm",true}})));
  assert(calls==1);

  StudioLogStore rotateStore(current,previous,paste);
  Write(current,"snapshot\n");
  auto second=rotateStore.Handle(prepare);
  assert(OK(second));
  fs::remove(previous);
  fs::rename(current,previous);
  Write(current,"replacement\n");
  assert(!OK(rotateStore.Handle({{"op","shareCreate"},{"token",second.at("token")},{"confirm",true}})));
  assert(calls==1);

  StudioLogStore secretStore(current,previous,paste);
  Write(current,"Authorization: Bearer private-value\n");
  assert(!OK(secretStore.Handle(prepare)));
  assert(Bytes(secretStore.Handle(download))=="Authorization: Bearer private-value\n");
  Write(current,"smb://user:pass@host/movie.mkv\n");
  assert(!OK(secretStore.Handle(prepare)));
  assert(calls==1);
  Write(current,"{\"password\":\"some-credential\"}\n");
  assert(!OK(secretStore.Handle(prepare)));
  Write(current,"request?token=another-secret\n");
  assert(!OK(secretStore.Handle(prepare)));
  Write(current,"Cookie: session=private-value\n");
  assert(!OK(secretStore.Handle(prepare)));

  StudioLogStore invalidUrlStore(current,previous,[](auto) {
    return PasteResult{PasteStatus::OK,"https://paste.libreelec.tv.evil.invalid/a"};
  });
  Write(current,"safe\n");
  const auto candidate=invalidUrlStore.Handle(prepare);
  assert(OK(candidate));
  assert(!OK(invalidUrlStore.Handle({{"op","shareCreate"},{"token",candidate.at("token")},{"confirm",true}})));

  // Reject symlinks, even when a fixed filename points somewhere readable.
  fs::remove(previous);
  fs::create_symlink(current,previous);
  assert(!OK(store.Handle({{"op","logRead"},{"source","previous"}})));
  fs::remove(previous);

  std::mutex guard;
  std::condition_variable signal;
  bool started=false, finish=false;
  StudioLogStore concurrentStore(current,previous,[&](auto) {
    std::unique_lock lock(guard);
    started=true;
    signal.notify_one();
    signal.wait(lock,[&]{return finish;});
    return PasteResult{PasteStatus::OK,"https://paste.libreelec.tv/local"};
  });
  const auto pending=concurrentStore.Handle(prepare);
  assert(OK(pending));
  Json concurrentResult;
  std::thread sharing([&]{
    concurrentResult=concurrentStore.Handle({{"op","shareCreate"},{"token",pending.at("token")},{"confirm",true}});
  });
  {
    std::unique_lock lock(guard);
    signal.wait(lock,[&]{return started;});
  }
  assert(concurrentStore.Handle(prepare).at("reason")=="share-busy");
  assert(Bytes(concurrentStore.Handle(read))=="safe\n"); // local reads are independent
  {
    std::lock_guard lock(guard);
    finish=true;
  }
  signal.notify_one();
  sharing.join();
  assert(OK(concurrentResult));
  assert(concurrentStore.Handle(prepare).at("reason")=="share-rate-limited");

  const auto stub=dir/"stub";
  Write(stub,"#!/bin/sh\ncat > \"$0.input\"\nprintf 'https://paste.libreelec.tv/local-fixture\\n'\n");
  fs::permissions(stub,fs::perms::owner_exec|fs::perms::owner_read|fs::perms::owner_write);
  auto result=RunStudioPaste(raw,stub.c_str(),2s);
  assert(result.status==PasteStatus::OK);
  std::ifstream file(stub.string()+".input",std::ios::binary);
  assert(std::string(std::istreambuf_iterator<char>(file),{})==raw);
  Write(stub,"#!/bin/sh\nprintf 'https://paste.libreelec.tv/local-fixture\\n'\nexit 1\n");
  assert(RunStudioPaste(raw,stub.c_str(),2s).status==PasteStatus::FAILED);
  Write(stub,"#!/bin/sh\nprintf 'https://paste.libreelec.tv/local-fixture\\n'\nsleep 10\n");
  assert(RunStudioPaste(raw,stub.c_str(),100ms).status==PasteStatus::TIMEOUT);
  Write(stub,"#!/bin/sh\nhead -c 8192 /dev/zero\n");
  assert(RunStudioPaste(raw,stub.c_str(),2s).status==PasteStatus::FAILED);
}
