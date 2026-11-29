"""Check the compiled kernel snapshot and the on-demand support collector."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from test_hdr10_transport import function


ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.environ.get('CB1_KERNEL_SOURCE'), 'matched patched kernel required')
class AMDStreamTests(unittest.TestCase):
    def test_selected_stream_snapshot(self):
        source = (Path(os.environ['CB1_KERNEL_SOURCE']) /
                  'drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm_debugfs.c').read_text()
        show = function(source, 'amdgpu_current_stream_show')
        self.assertIn('debugfs_create_file("amdgpu_current_stream", 0444', source)
        code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
#include <errno.h>
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(*(x)))
typedef unsigned char u8;
enum dc_pixel_encoding { PIXEL_ENCODING_UNDEFINED, PIXEL_ENCODING_RGB,
 PIXEL_ENCODING_YCBCR422, PIXEL_ENCODING_YCBCR444, PIXEL_ENCODING_YCBCR420, PIXEL_ENCODING_COUNT };
enum dc_color_depth { COLOR_DEPTH_UNDEFINED, COLOR_DEPTH_666, COLOR_DEPTH_888,
 COLOR_DEPTH_101010, COLOR_DEPTH_121212, COLOR_DEPTH_141414, COLOR_DEPTH_161616,
 COLOR_DEPTH_999, COLOR_DEPTH_111111, COLOR_DEPTH_COUNT };
enum dc_color_space { COLOR_SPACE_UNKNOWN, COLOR_SPACE_SRGB, COLOR_SPACE_XR_RGB,
 COLOR_SPACE_SRGB_LIMITED, COLOR_SPACE_MSREF_SCRGB, COLOR_SPACE_YCBCR601,
 COLOR_SPACE_YCBCR709, COLOR_SPACE_XV_YCC_709, COLOR_SPACE_XV_YCC_601,
 COLOR_SPACE_YCBCR601_LIMITED, COLOR_SPACE_YCBCR709_LIMITED, COLOR_SPACE_2020_RGB_FULLRANGE,
 COLOR_SPACE_2020_RGB_LIMITEDRANGE, COLOR_SPACE_2020_YCBCR_LIMITED,
 COLOR_SPACE_2020_YCBCR_FULL, COLOR_SPACE_ADOBERGB, COLOR_SPACE_DCIP3,
 COLOR_SPACE_DISPLAYNATIVE, COLOR_SPACE_DOLBYVISION };
enum signal_type { SIGNAL_TYPE_NONE, SIGNAL_TYPE_HDMI_TYPE_A, SIGNAL_TYPE_HDMI_FRL,
 SIGNAL_TYPE_DISPLAY_PORT, SIGNAL_TYPE_DISPLAY_PORT_MST, SIGNAL_TYPE_EDP };
struct dc_stream_state { struct {enum dc_pixel_encoding pixel_encoding;
 enum dc_color_depth display_color_depth;} timing; enum dc_color_space output_color_space;
 enum signal_type signal; };
struct drm_crtc_state { bool active; };
struct dm_crtc_state { struct drm_crtc_state base; struct dc_stream_state *stream; };
struct drm_device { struct { int mutex; } mode_config; };
struct drm_crtc { struct drm_device *dev; struct drm_crtc_state *state; int mutex; };
struct seq_file { void *private; char output[256]; };
static int held;
static void mutex_lock(int *m) { assert(*m == 1 && held == 0); held = 1; }
static void mutex_unlock(int *m) { assert(*m == 1 && held == 1); held = 0; }
static void drm_modeset_lock(int *m, void *ctx) { assert(*m == 2 && !ctx && held == 1); held = 2; }
static void drm_modeset_unlock(int *m) { assert(*m == 2 && held == 2); held = 1; }
static struct dm_crtc_state *to_dm_crtc_state(struct drm_crtc_state *s) { assert(held == 2); return (void*)s; }
static void seq_printf(struct seq_file *m,const char *format,...) {
 va_list args; assert(held == 2); va_start(args,format);
 vsnprintf(m->output,sizeof(m->output),format,args); va_end(args);
}
SHOW
int main(void) {
 struct drm_device dev = {.mode_config.mutex = 1};
 struct drm_crtc crtc = {.dev = &dev,.mutex = 2};
 struct seq_file seq = {.private = &crtc};
 struct dc_stream_state stream = {.timing = {PIXEL_ENCODING_RGB,COLOR_DEPTH_101010},
  .output_color_space = COLOR_SPACE_2020_RGB_LIMITEDRANGE,.signal = SIGNAL_TYPE_HDMI_TYPE_A};
 struct dm_crtc_state state = {.base.active = true};
 assert(amdgpu_current_stream_show(&seq,NULL) == -ENODEV && !held && !seq.output[0]);
 crtc.state = &state.base;
 assert(amdgpu_current_stream_show(&seq,NULL) == -ENODEV && !held && !seq.output[0]);
 state.stream = &stream; state.base.active = false;
 assert(amdgpu_current_stream_show(&seq,NULL) == -ENODEV && !held && !seq.output[0]);
 state.base.active = true;
 assert(!amdgpu_current_stream_show(&seq,NULL) && !held);
 assert(strstr(seq.output,"encoding=RGB bpc=10 colorspace=BT2020_RGB range=limited signal=HDMI"));
 stream.timing.pixel_encoding = PIXEL_ENCODING_YCBCR422;
 stream.output_color_space = COLOR_SPACE_2020_YCBCR_LIMITED;
 assert(!amdgpu_current_stream_show(&seq,NULL) && !held);
 assert(strstr(seq.output,"encoding=YCbCr422 bpc=10 colorspace=BT2020_YCC range=limited"));
 stream.timing.pixel_encoding = PIXEL_ENCODING_YCBCR444;
 stream.timing.display_color_depth = COLOR_DEPTH_121212;
 stream.output_color_space = COLOR_SPACE_2020_RGB_FULLRANGE;
 assert(!amdgpu_current_stream_show(&seq,NULL) && !held);
 assert(strstr(seq.output,"encoding=YCbCr444 bpc=12 colorspace=BT2020_RGB range=full"));
 stream.timing.pixel_encoding = PIXEL_ENCODING_YCBCR420;
 stream.timing.display_color_depth = COLOR_DEPTH_888;
 stream.output_color_space = COLOR_SPACE_YCBCR709_LIMITED;
 assert(!amdgpu_current_stream_show(&seq,NULL) && !held);
 assert(strstr(seq.output,"encoding=YCbCr420 bpc=8 colorspace=BT709_YCC range=limited"));
 stream.timing.pixel_encoding = (enum dc_pixel_encoding)99;
 stream.timing.display_color_depth = COLOR_DEPTH_UNDEFINED;
 stream.output_color_space = COLOR_SPACE_UNKNOWN;
 stream.signal = SIGNAL_TYPE_NONE;
 assert(!amdgpu_current_stream_show(&seq,NULL) && !held);
 assert(strstr(seq.output,"encoding=unknown bpc=0 colorspace=unknown range=unknown signal=unknown"));
}
'''.replace('SHOW', show)
        with tempfile.TemporaryDirectory() as directory:
            c, binary = Path(directory)/'test.c', Path(directory)/'test'
            c.write_text(code)
            built = subprocess.run([os.environ.get('CC', 'cc'), '-std=c11', '-Wall', '-Wextra',
                                    '-Werror', '-Wno-unused-parameter', str(c), '-o', str(binary)],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


class AMDStreamCollectorTests(unittest.TestCase):
    def test_support_snapshot_is_amd_only_and_reports_missing_reads(self):
        source = (ROOT/'packages/mediacenter/kodi/scripts/pastekodi').read_text()
        helpers = '\n'.join(re.search(r'^'+name+r'\(\) \{.*?^\}', source, re.M | re.S).group(0)
                            for name in ('cat_data', 'cat_amd_streams'))
        self.assertIn('cat_amd_streams /sys/class/drm /sys/kernel/debug/dri', source)
        script = helpers + r'''
set -eu
root=$1
mkdir -p "$root/sys/card0/device" "$root/sys/card1/device" "$root/sys/card2/device" \
 "$root/debug/0/crtc-0" \
 "$root/debug/0/crtc-1" "$root/debug/1/crtc-0"
printf '/drivers/amdgpu\n' > "$root/sys/card0/device/driver"
printf '/drivers/i915\n' > "$root/sys/card1/device/driver"
printf '/drivers/amdgpu\n' > "$root/sys/card2/device/driver"
readlink() { command cat "$1"; }
printf 'crtc[42]: crtc-0\nactive=1\n' > "$root/debug/0/state"
printf 'encoding=RGB bpc=10\n' > "$root/debug/0/crtc-0/amdgpu_current_stream"
printf 'inactive\n' > "$root/debug/0/crtc-1/amdgpu_current_stream"
printf 'unexpected\n' > "$root/debug/1/crtc-0/amdgpu_current_stream"
cat() {
 case "${1:-}" in */crtc-1/amdgpu_current_stream) echo 'No such device' >&2; return 1;; esac
 command cat "$@"
}
cat_amd_streams "$root/sys" "$root/debug"
'''
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run([os.environ.get('SH', 'sh'), '-c', script, 'test',
                                     Path(directory).as_posix()], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('crtc[42]: crtc-0', result.stdout)
        self.assertIn('encoding=RGB bpc=10', result.stdout)
        self.assertIn('No such device', result.stdout)
        self.assertIn('read failed', result.stdout)
        self.assertIn('/debug/2', result.stdout)
        self.assertIn('unavailable', result.stdout)
        self.assertNotIn('unexpected', result.stdout)
