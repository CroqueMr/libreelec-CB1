"""Immutable driver receipts must be read from DRM, not its startup cache."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class LiveProperty(unittest.TestCase):
    def test_changed_driver_value_and_failed_query(self):
        source = (TREE / 'xbmc/windowing/gbm/drm/DRMObject.cpp').read_text()
        signature = 'std::optional<uint64_t> CDRMObject::ReadPropertyValue('
        self.assertTrue(signature in source, 'Live driver receipt query is missing')
        program = r'''
#include <cassert>
#include <cstdint>
#include <memory>
#include <optional>
#include <string_view>
struct drmModeObjectProperties {uint32_t count_props=1;uint32_t props[1]={7};uint64_t prop_values[1]={8};};
static drmModeObjectProperties value;
static bool failure=false;
static unsigned reads=0,frees=0;
static drmModeObjectProperties* drmModeObjectGetProperties(int fd,uint32_t id,uint32_t type) {
 assert(fd==3 && id==9 && type==11);++reads;return failure?nullptr:&value;
}
static void drmModeFreeObjectProperties(drmModeObjectProperties*) {++frees;}
struct CDRMObject {
 struct DrmModeObjectPropertiesDeleter {void operator()(drmModeObjectProperties*p){drmModeFreeObjectProperties(p);}};
 int m_fd=3;uint32_t m_id=9,m_type=11;
 uint32_t GetPropertyId(std::string_view name)const {return name=="CB1_OUTPUT_BPC"?7:0;}
 std::optional<uint64_t> ReadPropertyValue(std::string_view name)const BODY
};
int main() {
 CDRMObject object;
 assert(object.ReadPropertyValue("CB1_OUTPUT_BPC")==8);
 value.prop_values[0]=12;assert(object.ReadPropertyValue("CB1_OUTPUT_BPC")==12);
 assert(reads==2 && frees==2);
 assert(!object.ReadPropertyValue("absent") && reads==2);
 failure=true;assert(!object.ReadPropertyValue("CB1_OUTPUT_BPC") && reads==3);
 failure=false;value.props[0]=99;assert(!object.ReadPropertyValue("CB1_OUTPUT_BPC"));
}
'''.replace('BODY', body(source, signature))
        with tempfile.TemporaryDirectory() as directory:
            code, binary = Path(directory)/'test.cpp', Path(directory)/'test'
            code.write_text(program)
            built = subprocess.run(['c++', '-std=c++20', '-Wall', '-Wextra', '-Werror',
                                    str(code), '-o', str(binary)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_immutable_property_flags_and_rejected_plane_move(self):
        drm = TREE / 'xbmc/windowing/gbm/drm'
        object_code = (drm / 'DRMObject.cpp').read_text()
        plane_code = (drm / 'DRMPlane.cpp').read_text()
        program = r'''
#include <algorithm>
#include <cassert>
#include <memory>
#include <optional>
#include <string_view>
#include <utility>
#include <vector>
#include <xf86drmMode.h>

constexpr int LOGDEBUG = 0;
struct CLog { template <class... Args> static void LogF(Args&&...) {} };

struct CDRMPlane
{
  std::vector<std::unique_ptr<drmModePropertyRes>> m_propsInfo;
  uint64_t zpos, min, max;
  bool accepts;
  CDRMPlane(uint64_t position, bool immutable, bool accepts)
    : zpos(position), min(0), max(5), accepts(accepts)
  {
    auto property = std::make_unique<drmModePropertyRes>();
    property->flags = DRM_MODE_PROP_RANGE | (immutable ? DRM_MODE_PROP_IMMUTABLE : 0);
    property->name[0] = 'z';
    property->name[1] = 'p';
    property->name[2] = 'o';
    property->name[3] = 's';
    m_propsInfo.push_back(std::move(property));
  }
  std::optional<bool> IsPropertyImmutable(std::string_view name) const IMMUTABILITY_BODY
  bool SupportsProperty(std::string_view name) const { return name == "zpos"; }
  std::optional<uint64_t> GetPropertyValue(std::string_view) const { return zpos; }
  std::optional<std::pair<uint64_t, uint64_t>> GetRangePropertyLimits(std::string_view) const
  {
    return std::pair{min, max};
  }
  uint64_t GetId() const { return zpos + 1; }
  bool SetProperty(std::string_view, uint64_t value)
  {
    if (!accepts)
      return false;
    zpos = value;
    return true;
  }
  bool MoveOnTopOf(CDRMPlane* other) MOVE
};
int main()
{
  CDRMPlane fixed(2, true, false), other(3, false, false);
  assert(fixed.IsPropertyImmutable("zpos") == true);
  assert(other.IsPropertyImmutable("zpos") == false);
  assert(!fixed.IsPropertyImmutable("absent"));
  assert(!fixed.MoveOnTopOf(&other) && other.zpos == 3);
  other.accepts = true;
  assert(fixed.MoveOnTopOf(&other) && other.zpos == 0);
}
'''
        program = program.replace('IMMUTABILITY_BODY', body(object_code, 'CDRMObject::IsPropertyImmutable('), 1)
        program = program.replace('MOVE', body(plane_code, 'CDRMPlane::MoveOnTopOf('))
        with tempfile.TemporaryDirectory() as directory:
            source, binary = Path(directory) / 'test.cpp', Path(directory) / 'test'
            source.write_text(program)
            cflags = subprocess.check_output(['pkg-config', '--cflags', 'libdrm'], text=True).split()
            subprocess.run(['c++', '-std=c++20', *cflags, str(source), '-o', str(binary)], check=True)
            subprocess.run([binary], check=True)
