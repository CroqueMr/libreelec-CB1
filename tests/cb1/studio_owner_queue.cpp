#include "network/httprequesthandler/CB1StudioOwnerQueue.h"
#include <cassert>
#include <chrono>
#include <future>
#include <thread>
using namespace std::chrono_literals;
int main()
{
  CB1::Studio::OwnerQueue q;
  int calls=0;
  assert(q.Submit([&]{++calls;return nlohmann::json{{"ok",true}};})["reason"]=="studio-disabled");
  q.SetAccess(true);
  auto submit=[&]{return q.Submit([&]{++calls;return nlohmann::json{{"ok",true}};});};
  auto f=std::async(std::launch::async,submit);
  for(int i=0;!q.HasPending()&&i<100;++i)std::this_thread::sleep_for(1ms);
  assert(q.HasPending());
  q.SetAccess(false);
  assert(f.get()["reason"]=="studio-disabled");
  q.SetAccess(true);q.Process();
  assert(!calls);
  f=std::async(std::launch::async,submit);
  for(int i=0;!q.HasPending()&&i<100;++i)std::this_thread::sleep_for(1ms);
  assert(q.HasPending());
  assert(submit()["reason"]=="owner-busy");
  q.Process();assert(f.get()["ok"]==true&&calls==1);
  f=std::async(std::launch::async,submit);
  assert(f.get()["reason"]=="owner-timeout");q.Process();assert(calls==1);

  // An already-started owner operation retains its exact reply even if it
  // takes longer than the admission deadline.
  auto slow=std::async(std::launch::async,[&]{
    return q.Submit([]{std::this_thread::sleep_for(650ms);return nlohmann::json{{"ok",true},{"token","42"}};});
  });
  for(int i=0;!q.HasPending()&&i<100;++i)std::this_thread::sleep_for(1ms);
  q.Process();assert(slow.get()["token"]=="42");

  // Disabling the server must wake a worker even during native execution.
  std::promise<void> entered,release;auto go=release.get_future();
  auto active=std::async(std::launch::async,[&]{
    return q.Submit([&]{entered.set_value();go.wait();return nlohmann::json{{"ok",true}};});
  });
  for(int i=0;!q.HasPending()&&i<100;++i)std::this_thread::sleep_for(1ms);
  std::thread owner([&]{q.Process();});entered.get_future().wait();
  q.SetAccess(false);assert(active.wait_for(100ms)==std::future_status::ready);
  assert(active.get()["reason"]=="studio-disabled");
  q.SetAccess(true);assert(submit()["reason"]=="owner-busy");
  release.set_value();owner.join();

  // A Remote button pressed during a Studio poll must execute exactly once.
  auto poll=std::async(std::launch::async,submit);
  for(int i=0;!q.HasPending()&&i<100;++i)std::this_thread::sleep_for(1ms);
  assert(q.HasPending());
  auto stop=std::async(std::launch::async,submit);
  assert(stop.wait_for(15ms)==std::future_status::timeout);
  q.Process();
  assert(poll.get()["ok"]==true);
  for(int i=0;!q.HasPending()&&i<100;++i)std::this_thread::sleep_for(1ms);
  assert(q.HasPending());
  q.Process();
  assert(stop.get()["ok"]==true&&calls==3);
  q.Process();assert(calls==3);

  // Turning Studio off also cancels a second client waiting for admission.
  poll=std::async(std::launch::async,submit);
  for(int i=0;!q.HasPending()&&i<100;++i)std::this_thread::sleep_for(1ms);
  assert(q.HasPending());
  stop=std::async(std::launch::async,submit);
  assert(stop.wait_for(15ms)==std::future_status::timeout);
  q.SetAccess(false);q.SetAccess(true);
  assert(poll.get()["reason"]=="studio-disabled");
  assert(stop.get()["reason"]=="studio-disabled");
  q.Process();assert(calls==3);
}
