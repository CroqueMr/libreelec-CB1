"""Cross-check the native encoder state producers against the Kodi decoder."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_hdr10_transport import function
from test_native_video_source import TREE


@unittest.skipUnless(os.environ.get("CB1_KERNEL_SOURCE"), "requires patched Generic kernel")
class OutputState(unittest.TestCase):
    def test_driver_to_panel(self):
        kernel = Path(os.environ["CB1_KERNEL_SOURCE"])
        drivers = kernel / "drivers/gpu/drm"
        intel = (drivers / "i915/display/intel_atomic.c").read_text()
        amd = (drivers / "amd/display/amdgpu_dm/amdgpu_dm_connector.c").read_text()
        abi = (kernel / "include/drm/drm_cb1_output.h").read_text()
        source = r'''
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
typedef uint32_t u32;
typedef uint8_t u8;
#define BIT(x) (1u << (x))
#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
enum { HDMI_COLORSPACE_RGB, HDMI_COLORSPACE_YUV422, HDMI_COLORSPACE_YUV444, HDMI_COLORSPACE_YUV420 };
enum { HDMI_COLORIMETRY_ITU_601 = 1, HDMI_COLORIMETRY_ITU_709, HDMI_COLORIMETRY_EXTENDED,
       HDMI_EXTENDED_COLORIMETRY_BT2020_CONST_LUM = 5, HDMI_EXTENDED_COLORIMETRY_BT2020 };
enum { HDMI_QUANTIZATION_RANGE_LIMITED = 1, HDMI_QUANTIZATION_RANGE_FULL,
       HDMI_YCC_QUANTIZATION_RANGE_FULL = 1, INTEL_OUTPUT_FORMAT_RGB = 0,
       HDMI_INFOFRAME_TYPE_AVI = 0x82, HDMI_INFOFRAME_TYPE_DRM = 0x87 };
struct hdmi_avi_infoframe {
    int type, colorspace, colorimetry, extended_colorimetry, quantization_range, ycc_quantization_range;
};
struct hdmi_drm_infoframe { int type, eotf; };
struct intel_crtc_state {
    struct { bool active; } hw;
    struct { struct {struct hdmi_avi_infoframe avi;} avi; struct {struct hdmi_drm_infoframe drm;} drm; } infoframes;
    int pipe_bpp, output_format;
};
enum { PIXEL_ENCODING_RGB, PIXEL_ENCODING_YCBCR444, PIXEL_ENCODING_YCBCR422, PIXEL_ENCODING_YCBCR420 };
enum { COLOR_DEPTH_666, COLOR_DEPTH_888, COLOR_DEPTH_101010, COLOR_DEPTH_121212, COLOR_DEPTH_161616 };
struct dc_info_packet { bool valid; int hb0, hb2; u8 sb[32]; };
struct encoder_info_frame { struct dc_info_packet avi, hdrsmd; };
struct dc_stream_state {
    struct {int pixel_encoding, display_color_depth;} timing;
    int signal;
    bool dv_low_latency, dv_native_lldv;
};
struct pipe_ctx { struct dc_stream_state *stream; struct {struct encoder_info_frame encoder_info_frame;} stream_res; };
static bool dc_is_hdmi_signal(int signal) { return signal == 1; }
static bool dc_is_dp_signal(int signal) { return signal == 2; }
struct drm_connector_state;
struct drm_connector { struct drm_connector_state *state; int status; };
struct drm_crtc {struct {bool active;} *state;};
struct drm_connector_state {
   struct drm_connector *connector; struct drm_crtc *crtc; struct {bool hw_done;} *commit;
};
enum {connector_status_connected = 1};
static bool completion_done(bool *done) { return *done; }
'''
        source += abi[abi.index("enum cb1_pixel"):abi.index("static inline struct drm_property")]
        source += function(abi, "cb1_output_active") + '\n'
        source += function(intel, "intel_hdmi_output_state") + '\n'
        source += function(amd, "dm_pipe_output") + '\n'
        source += r'''
u32 intel_sample(int bpc, int format, bool readback)
{
    struct intel_crtc_state crtc = {.hw.active = true, .pipe_bpp = bpc * 3};
    crtc.infoframes.avi.avi = (struct hdmi_avi_infoframe){0x82, format, 3, 6, 1, 0};
    crtc.infoframes.drm.drm = (struct hdmi_drm_infoframe){0x87, 2};
    return intel_hdmi_output_state(&crtc, readback);
}
u32 amd_sample(int mode, int format)
{
    struct dc_stream_state stream = {.timing = {PIXEL_ENCODING_RGB, COLOR_DEPTH_888}, .signal = 1};
    struct pipe_ctx pipe = {.stream = &stream};
    struct encoder_info_frame *frames = &pipe.stream_res.encoder_info_frame;
    frames->avi = (struct dc_info_packet){true, 0x82, 13, {0, format << 5, 0xc0, 0x60, 16, 0}};
    if (mode == 0) frames->avi.valid = false;
    if (mode == 1) stream.dv_low_latency = true;
    if (mode == 2) {
        stream.dv_native_lldv = stream.dv_low_latency = true;
        stream.timing.display_color_depth = COLOR_DEPTH_101010;
        stream.timing.pixel_encoding = PIXEL_ENCODING_YCBCR422;
    }
    if (mode == 3) stream.signal = 2;
    if (mode == 4) {
        stream.timing.display_color_depth = COLOR_DEPTH_121212;
        frames->hdrsmd.valid = true;
        frames->hdrsmd.sb[1] = 3;
    }
    return dm_pipe_output(&pipe);
}
int active_steps(void)
{
    struct drm_connector connector = {.status=1};
    struct drm_crtc crtc = {0};
    struct drm_connector_state state = {.connector=&connector,.crtc=&crtc};
    typeof(*crtc.state) live = {true};
    typeof(*state.commit) commit = {false};
    state.commit = &commit;
    crtc.state = &live;
    connector.state = &state;
    if (cb1_output_active(&state)) return 1;
    commit.hw_done = true;
    if (!cb1_output_active(&state)) return 2;
    connector.state = NULL;
    if (cb1_output_active(&state)) return 3;
    connector.state = &state;
    connector.status = 0;
    if (cb1_output_active(&state)) return 4;
    connector.status = 1;
    live.active = false;
    return cb1_output_active(&state) ? 5 : 0;
}
'''
        check = r'''
#include <cassert>
#include "windowing/gbm/OutputSignal.h"
using namespace KODI::WINDOWING::GBM;
extern "C" uint32_t intel_sample(int, int, bool);
extern "C" uint32_t amd_sample(int, int);
extern "C" int active_steps();
int main()
{
  assert(active_steps() == 0);
  OutputSample out;
  out.request = HdrRequest(0, false);
  for (int pass = 0; pass < 100; ++pass)
  {
    out.link = DecodeOutput(intel_sample(10, 2, true));
    assert(!out.Fallback() && out.link.readBack && out.link.format == OUTPUT_444);
    assert(out.link.space == 3 && out.link.range == 1 && out.link.eotf == 2);
    out.link = DecodeOutput(intel_sample(8, 0, true));
    assert(out.Fallback() && out.link.format == OUTPUT_RGB);
    out.link = DecodeOutput(intel_sample(8, 0, false));
    assert(!out.Fallback() && !out.link.readBack);
    out.link = DecodeOutput(intel_sample(8, 1, true));
    assert(!out.Fallback() && out.link.packed && out.link.bits == 12);
    out.link = DecodeOutput(intel_sample(10, 7, true));
    assert(!out.link.format);
    out.link = DecodeOutput(amd_sample(0, 2));
    assert(!out.link.format && !out.Fallback());
    out.link = DecodeOutput(amd_sample(1, 1));
    assert(out.link.packed && out.link.format == OUTPUT_422 && out.link.bits == 12);
    out.link = DecodeOutput(amd_sample(2, 1));
    assert(!out.link.packed && out.link.format == OUTPUT_422 && out.link.bits == 10);
    out.link = DecodeOutput(amd_sample(3, 0));
    assert(!out.link.hdmi && !out.link.readBack && !out.link.eotf);
    out.link = DecodeOutput(amd_sample(4, 3));
    assert(out.link.hdmi && out.link.format == OUTPUT_420 && out.link.bits == 12 && out.link.eotf == 3);
    assert(!DecodeOutput(amd_sample(4, 7)).format);
  }
}
'''
        with tempfile.TemporaryDirectory() as work:
            flags = ['-Wall', '-Wextra', '-Werror']
            subprocess.run(['cc', '-std=gnu11', *flags, '-x', 'c', '-', '-c', '-o', 'drivers.o'],
                           input=source, cwd=work, text=True, check=True)
            subprocess.run(['c++', '-std=c++20', *flags, '-I', str(TREE / 'xbmc'), 'drivers.o',
                            '-x', 'c++', '-', '-o', 'check'], input=check, cwd=work, text=True, check=True)
            subprocess.run(['./check'], cwd=work, check=True)
