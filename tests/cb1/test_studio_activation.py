"""Exercise the native local Studio setup/reset transaction, without a network server."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class StudioActivation(unittest.TestCase):
    def test_setup_and_password_transaction(self):
        native = (TREE / "xbmc/network/NetworkServices.cpp").read_text()
        functions = {
            "CONFIRMED": body(native, "bool SetConfirmedStudioBool("),
            "READ": body(native, "bool ReadStudioPassword("),
            "LOCALMODE": body(native, "bool LocalStudio("),
            "OPTIN": body(native, "bool CNetworkServices::ActivateLocalStudio("),
            "ACTIVATE": body(native, "bool CNetworkServices::ActivateStudio("),
            "RESET": body(native, "void CNetworkServices::ChangeStudioPassword("),
        }
        program = r'''
#include <cassert>
#include <deque>
#include <functional>
#include <memory>
#include <string>
#include <utility>
#include <vector>
struct CVariant { int value; };
enum class DialogResponse { CHOICE_YES, CHOICE_NO, CHOICE_CANCELLED };
namespace HELPERS {
  inline bool consent=true;
  inline int questions=0, notices=0, lastNotice=0;
  inline std::function<void()> onConsent;
  inline auto ShowYesNoDialogText(int,int) {
    ++questions;if(onConsent)onConsent();
    return consent ? DialogResponse::CHOICE_YES : DialogResponse::CHOICE_NO;
  }
  inline void ShowOKDialogText(CVariant,CVariant text){++notices;lastNotice=text.value;}
}
struct CGUIKeyboardFactory {
  inline static std::deque<std::pair<bool,std::string>> inputs;
  static bool ShowAndGetNewPassword(std::string& s,CVariant,bool allowEmpty) {
    assert(!allowEmpty && !inputs.empty());
    auto [ok,value]=std::move(inputs.front());inputs.pop_front();
    s=std::move(value);return ok;
  }
};
struct CSettings {
  static constexpr auto SETTING_SERVICES_WEBSERVER="server";
  static constexpr auto SETTING_SERVICES_WEBSERVERAUTHENTICATION="auth";
  static constexpr auto SETTING_SERVICES_WEBSERVERPASSWORD="password";
  bool listener=false, local=false, server=false, auth=true, studio=false, running=false;
  bool failStart=false, failSave=false, foreignOnStop=false, failRestore=false;
  int writes=0, starts=0, stops=0, saves=0;
  std::string password;
  bool GetBool(const std::string& id) const {
    if(id=="server")return server;
    if(id=="dvbridge.studiolocal")return local;
    if(id=="auth")return auth;
    assert(id=="dvbridge.studio");return studio;
  }
  std::string GetString(const std::string& id) const {
    assert(id=="password");return password;
  }
  bool Start() { ++starts;if(failStart)return false;listener=local;return running=server||local; }
  bool Stop(){++stops;running=false;return true;}
  bool Restart(){if(running)Stop();return !server||Start();}
  bool SetBool(const std::string& id,bool v) {
    if(id=="dvbridge.studiolocal"){local=v;return true;}
    bool* target=id=="server"?&server:id=="auth"?&auth:&studio;
    if(*target==v)return true;
    if(id=="dvbridge.studio"&&v&&(!running||(!local&&(!auth||password.empty()))))return false;
    bool prev=*target;*target=v;
    if(id!="dvbridge.studio"&&!Restart()){*target=prev;Restart();return false;}
    if(id=="server"&&!v&&foreignOnStop){password="external";foreignOnStop=false;}
    ++writes;return true;
  }
  bool SetString(const std::string& id,const std::string& v) {
    assert(id=="password");if(password==v)return true;if(failRestore&&v=="new")return false;
    auto prev=password;password=v;
    if(!Restart()){password=prev;Restart();return false;}
    ++writes;return true;
  }
  bool Save(){++saves;if(failSave){failSave=false;return false;}return true;}
};
struct Web {
  CSettings& s;
  bool HasLocalStudioListener()const{return s.running&&s.listener&&s.password.empty();}
  bool HasAuthenticatedListener()const{return s.running&&s.auth&&!s.password.empty();}
};
struct CNetworkServices {
  std::shared_ptr<CSettings> m_settings=std::make_shared<CSettings>();
  Web m_webserver{*m_settings};
  bool IsWebserverRunning(){return m_settings->running;}
  bool StartWebserver(){return m_settings->Start();}
  bool StopWebserver(){return m_settings->Stop();}
  bool ActivateLocalStudio();
  bool ActivateStudio(bool requireConfirmation=false);
  void ChangeStudioPassword();
};
thread_local const char* studioConfirmedSetting=nullptr;
bool SetConfirmedStudioBool(CSettings& settings,const char* id,bool value) CONFIRMED
bool ReadStudioPassword(std::string& password) READ
bool LocalStudio(const CSettings& settings) LOCALMODE
bool CNetworkServices::ActivateLocalStudio() OPTIN
bool noPassword=false;
DialogResponse StudioProtection(){
  if(HELPERS::ShowYesNoDialogText(42706,42716)!=DialogResponse::CHOICE_YES)
    return DialogResponse::CHOICE_CANCELLED;
  return noPassword?DialogResponse::CHOICE_YES:DialogResponse::CHOICE_NO;
}
bool CNetworkServices::ActivateStudio(bool requireConfirmation) ACTIVATE
void CNetworkServices::ChangeStudioPassword() RESET
void dialogs(bool consent,std::initializer_list<std::pair<bool,std::string>> inputs={}) {
  HELPERS::consent=consent;HELPERS::questions=0;HELPERS::notices=0;HELPERS::lastNotice=0;HELPERS::onConsent={};
  CGUIKeyboardFactory::inputs=inputs;
}
int main(){
  for(int mode=0;mode<3;++mode){
    CNetworkServices n;auto& s=*n.m_settings;
    s.failStart=mode==1;s.failSave=mode==2;dialogs(true);noPassword=true;
    assert(n.ActivateStudio()==(mode==0));
    assert(s.local==(mode==0)&&s.studio==s.local&&s.running==s.local);
    assert(!s.server&&s.auth&&s.password.empty());
    noPassword=false;
  }
  { CNetworkServices n;auto& s=*n.m_settings;
    s.server=true;s.running=true;s.password="existing";dialogs(false);
    assert(!n.ActivateStudio(true)&&!s.studio&&s.running&&s.writes==0&&HELPERS::questions==1);
    dialogs(true);
    assert(n.ActivateStudio(true)&&s.studio&&s.running&&s.writes==1&&HELPERS::questions==1);
  }
  { CNetworkServices n;auto& s=*n.m_settings;
    s.server=true;s.running=true;s.password="existing";dialogs(true);
    assert(n.ActivateStudio()&&s.studio&&s.password=="existing"&&s.starts==0);
    assert(s.writes==1&&HELPERS::questions==0);
  }
  { CNetworkServices n;auto& s=*n.m_settings;
    dialogs(true,{{true,"new"},{true,"new"}});
    assert(n.ActivateStudio()&&s.studio&&s.server&&s.running&&s.auth&&s.password=="new");
  }
  { CNetworkServices n;auto& s=*n.m_settings;
    s.server=true;s.running=true;s.auth=false;s.password="existing";dialogs(true);
    assert(n.ActivateStudio()&&s.studio&&s.auth&&s.password=="existing");
  }
  for (bool saved : {false, true}) {
    CNetworkServices n;auto& s=*n.m_settings;
    s.server=s.running=s.studio=true;
    s.auth=false;
    if (saved) s.password="existing";
    dialogs(false);
    assert(!n.ActivateStudio() && !s.writes);
    assert(s.SetBool("dvbridge.studio", false));
    assert(!n.ActivateStudio() && !s.auth && !s.studio && s.running);
    dialogs(true,{{true,"new"},{true,"new"}});
    assert(n.ActivateStudio() && s.studio && s.auth && n.m_webserver.HasAuthenticatedListener());
    assert(s.password==(saved ? "existing" : "new"));
  }
  for(int mode=0;mode<3;++mode){
    CNetworkServices n;auto& s=*n.m_settings;
    if(mode==0)dialogs(false);
    if(mode==1)dialogs(true,{{true,"new"},{false,""}});
    if(mode==2)dialogs(true,{{true,"new"},{true,"other"}});
    assert(!n.ActivateStudio()&&!s.studio&&!s.server&&!s.running&&s.auth&&s.password.empty()&&s.writes==0);
  }
  { CNetworkServices n;auto& s=*n.m_settings;
    s.auth=false;s.failStart=true;dialogs(true,{{true,"new"},{true,"new"}});
    assert(!n.ActivateStudio()&&!s.studio&&!s.server&&!s.running&&!s.auth&&s.password.empty());
  }
  { CNetworkServices n;auto& s=*n.m_settings;
    s.auth=false;s.failSave=true;dialogs(true,{{true,"new"},{true,"new"}});
    assert(!n.ActivateStudio()&&!s.studio&&!s.server&&!s.running&&!s.auth&&s.password.empty());
  }
  { CNetworkServices n;auto& s=*n.m_settings;
    s.server=true;s.password="existing";dialogs(true);
    assert(n.ActivateStudio()&&s.studio&&s.running&&s.starts==1);
  }
  { CNetworkServices n;auto& s=*n.m_settings;
    s.server=true;s.password="existing";dialogs(true);
    HELPERS::onConsent=[&](){s.running=true;s.studio=true;};
    assert(!n.ActivateStudio()&&s.studio&&s.running&&s.writes==0);
  }
  { CNetworkServices n;auto& s=*n.m_settings;
    s.auth=false;s.failSave=true;s.foreignOnStop=true;dialogs(true,{{true,"new"},{true,"new"}});
    assert(!n.ActivateStudio()&&!s.studio&&!s.server&&s.password=="external");
    assert(HELPERS::lastNotice==42721);
  }
  { CNetworkServices n;auto& s=*n.m_settings;
    s.server=true;s.running=true;s.studio=true;s.password="old";
    dialogs(true,{{true,"new"},{false,""}});n.ChangeStudioPassword();assert(s.password=="old"&&s.writes==0);
    dialogs(true,{{true,"new"},{true,"mismatch"}});n.ChangeStudioPassword();assert(s.password=="old"&&s.writes==0);
    dialogs(true,{{true,"new"},{true,"new"}});n.ChangeStudioPassword();assert(s.password=="new"&&s.studio&&s.running);
    s.failSave=true;dialogs(true,{{true,"other"},{true,"other"}});n.ChangeStudioPassword();
    assert(s.password=="new"&&s.studio&&s.running);
    s.failSave=true;s.failRestore=true;dialogs(true,{{true,"other"},{true,"other"}});n.ChangeStudioPassword();
    assert(s.password=="other"&&HELPERS::lastNotice==42726);
  }
}
'''
        for marker, implementation in functions.items():
            program = program.replace(marker, implementation)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            src = root / "test.cpp"
            src.write_text(program)
            binary = root / "test"
            subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror", str(src), "-o", str(binary)],
                check=True,
            )
            subprocess.run([str(binary)], check=True)


    def test_numeric_endpoint(self):
        native = (TREE / "xbmc/network/WebServer.cpp").read_text()
        implementation = body(native, "std::string FormatStudioURL(")
        program = r"""
#include "utils/StringUtils.h"
#include <arpa/inet.h>
#include <cassert>
#include <cstdint>
#include <string>
std::string FormatStudioURL(const std::string& address, uint16_t port4, bool tls4,
                            uint16_t port6, bool tls6, bool remote = false) BODY
int main(){
  assert(FormatStudioURL("192.168.0.90",8080,false,8443,true)=="http://192.168.0.90:8080/cb1/");
  assert(FormatStudioURL("fd00::1",8080,false,8443,true)=="https://[fd00::1]:8443/cb1/");
  assert(FormatStudioURL("192.168.0.90",8080,false,8443,true,true)=="http://192.168.0.90:8080/cb1/remote/");
  assert(FormatStudioURL("fd00::1",8080,false,8443,true,true)=="https://[fd00::1]:8443/cb1/remote/");
  assert(FormatStudioURL("fd00::1",8080,false,0,false,true).empty());
  assert(FormatStudioURL("10.0.0.1",443,true,0,false)=="https://10.0.0.1:443/cb1/");
  assert(FormatStudioURL("fd00::1",8080,false,0,false).empty());
  assert(FormatStudioURL("192.168.0.90",0,false,8443,true).empty());
  for(const char* address: {"","localhost","127.99.0.1","::1","::","0.0.0.0","224.0.0.1",
    "ff02::1","fe80::1%eth0","fe80::1","[fd00::1]","10.0.0.1:8080","fred:secret@10.0.0.1",
    "10.0.0.1/path","10.0.0.1\n","::ffff:192.168.0.90"})
    for(bool remote : {false,true})
      assert(FormatStudioURL(address,8080,true,8443,true,remote).empty());
  assert(FormatStudioURL(std::string("10.0.0.1\0evil",14),8080,true,8443,true).empty());
}
""".replace("BODY", implementation)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            src = root / "test.cpp"
            src.write_text(program)
            binary = root / "test"
            subprocess.run(
                ["c++", "-std=c++20", "-DFMT_HEADER_ONLY", "-Wall", "-Wextra", "-Werror",
                 "-I" + str(TREE / "xbmc"), str(src), "-o", str(binary)], check=True,
            )
            subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    unittest.main()
