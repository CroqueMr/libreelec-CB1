"""TV calibration controls are offered only to modes that consume them."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_video_source import body
import xml.etree.ElementTree as ET


@unittest.skipUnless(os.environ.get('KODI_NATIVE_SOURCE_TREE'), 'Set patched Kodi source tree')
class TVProfileVisibilityTests(unittest.TestCase):
    def test_profile_controls_follow_selected_rendering_modes(self):
        tree = ET.parse(Path(os.environ['KODI_NATIVE_SOURCE_TREE']) / 'system/settings/settings.xml')
        settings = {s.get('id'): s for s in tree.iter('setting')}

        # Run the registered property with the stock build gate to obtain its truth table.
        kodi = Path(os.environ['KODI_NATIVE_SOURCE_TREE']) / 'xbmc'
        owner = (kodi / 'settings/SettingConditions.cpp').read_text()
        self.assertIn('m_complexConditions.try_emplace("cb1usesadaptiveprofile", UsesAdaptiveProfile)', owner)
        selector = (kodi / 'cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h').read_text()
        fixture = r"""
#include "CB1ToneCurveLibrary.h"
#include <cassert>
#include <iostream>
struct CSetting {virtual ~CSetting()=default;};
using SettingConstPtr=std::shared_ptr<const CSetting>;
struct CSettingInt : CSetting {
  std::string id; int value{};
  const auto& GetId() const {return id;} int GetValue() const {return value;}
};
namespace CB1::ToneCurves {
static_assert(!AdaptivePresetLab);
struct RunningCurves {
  struct Defaults {std::optional<bool> authored,generated;};
  static RunningCurves& Get();
  Defaults ProfileDefaults();
};
}
namespace DVBRIDGE {
std::optional<bool> AdaptiveDefault(bool authored,int selector,std::optional<bool> saved) DEFAULT
}
bool UsesAdaptiveProfile(const std::string&,const std::string&,const SettingConstPtr& setting) CALLBACK
int main(){
  for(auto id:{"dvbridge.outputmode","dvbridge.hdr10source"}) for(int mode=0;mode<8;++mode) {
    auto setting=std::make_shared<CSettingInt>();setting->id=id;setting->value=mode;
    std::cout<<id<<' '<<mode<<' '<<UsesAdaptiveProfile({}, {}, setting)<<'\n';
  }
}
""".replace(' DEFAULT', ' '+body(selector, 'inline std::optional<bool> AdaptiveDefault(')).replace(
                ' CALLBACK', ' '+body(owner, 'bool UsesAdaptiveProfile('))
        with tempfile.TemporaryDirectory() as tmp:
            source, exe = Path(tmp) / 'visibility.cpp', Path(tmp) / 'visibility'
            source.write_text(fixture)
            subprocess.run(['c++', '-std=c++20', '-I', str(kodi / 'cores/VideoPlayer'), str(source),
                            '-lpcre2-8', '-ltinyxml2', '-o', str(exe)], check=True)
            flags = {(key, int(mode)): enabled == '1' for key, mode, enabled in
                     (row.split() for row in subprocess.check_output([exe], text=True).splitlines())}
        self.assertEqual({key for key, visible in flags.items() if visible},
                         {('dvbridge.outputmode', 3), ('dvbridge.outputmode', 5), ('dvbridge.hdr10source', 2)})

        def evaluate(node, values):
            if node.tag == 'or':
                return any(evaluate(child, values) for child in node)
            if node.tag in ('and', 'dependency') and not node.get('setting'):
                return all(evaluate(child, values) for child in node)
            if node.get('on') == 'property':
                self.assertEqual(node.get('name'), 'cb1usesadaptiveprofile')
                key = node.get('setting')
                return flags[key, values[key]]
            self.assertEqual(node.get('operator'), 'is')
            return values[node.get('setting')] == int(node.text)

        for output, method, ai, expected in [(0, 0, 0, False), (2, 0, 0, False),
                (1, 0, 0, False), (1, 1, 0, True), (3, 0, 0, True), (5, 0, 0, True),
                (0, 0, 1, False), (0, 0, 2, True)]:
            values = {'dvbridge.outputmode': output, 'dvbridge.hdr10method': method,
                      'dvbridge.hdr10source': ai, 'dvbridge.cmv40': 0, 'dvbridge.cmv40trigger': 0}
            for key in ('dvbridge.configureprofile', 'dvbridge.tvpeak', 'dvbridge.tvgamut'):
                node = settings[key]
                dependencies = node.findall('./dependencies/dependency[@type="visible"]')
                visible = all(evaluate(d, values) for d in dependencies)
                with self.subTest(values=values, control=key):
                    self.assertEqual(visible, expected and not (output==1 and method==1))
                    if visible:
                        self.assertEqual(int(node.findtext('level')), 0)


if __name__ == '__main__':
    unittest.main()
