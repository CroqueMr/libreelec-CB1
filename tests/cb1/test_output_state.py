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
struct drm_crtc_state { bool active, modeset; };
static bool drm_atomic_crtc_needs_modeset(const struct drm_crtc_state *state) { return state->modeset; }
struct intel_crtc_state {
    struct drm_crtc_state uapi;
    struct { bool active; } hw;
    struct { struct {struct hdmi_avi_infoframe avi;} avi; struct {struct hdmi_drm_infoframe drm;} drm; } infoframes;
    int pipe_bpp, output_format;
    bool update_pipe, limited_color_range;
};
#define to_intel_crtc_state(state) ((struct intel_crtc_state *)(state))
static bool intel_crtc_needs_fastset(const struct intel_crtc_state *state) { return state->update_pipe; }
enum { PIXEL_ENCODING_RGB, PIXEL_ENCODING_YCBCR444, PIXEL_ENCODING_YCBCR422, PIXEL_ENCODING_YCBCR420 };
enum { COLOR_SPACE_UNKNOWN, COLOR_SPACE_SRGB, COLOR_SPACE_SRGB_LIMITED,
       COLOR_SPACE_YCBCR601, COLOR_SPACE_YCBCR601_LIMITED, COLOR_SPACE_YCBCR709,
       COLOR_SPACE_YCBCR709_LIMITED, COLOR_SPACE_2020_RGB_LIMITEDRANGE };
enum { COLOR_DEPTH_666, COLOR_DEPTH_888, COLOR_DEPTH_101010, COLOR_DEPTH_121212, COLOR_DEPTH_161616 };
struct dc_info_packet { bool valid; int hb0, hb2; u8 sb[32]; int hb1, hb3; };
struct encoder_info_frame { struct dc_info_packet avi, hdrsmd, vsc; };
struct dc_stream_state {
    struct {int pixel_encoding, display_color_depth;} timing;
    int signal, output_color_space;
    bool use_vsc_sdp_for_colorimetry;
    bool dv_low_latency, dv_native_lldv;
    void *dm_stream_context;
    u32 stream_id;
};
struct pipe_ctx { struct dc_stream_state *stream; struct pipe_ctx *top_pipe; struct {struct encoder_info_frame encoder_info_frame;} stream_res; };
static bool dc_is_hdmi_signal(int signal) { return signal == 1; }
static bool dc_is_dp_signal(int signal) { return signal == 2; }
struct drm_connector_state;
struct drm_connector { struct drm_connector_state *state; int status, connector_type; };
struct drm_crtc { struct drm_crtc_state *state; };
struct intel_crtc { struct drm_crtc base; u32 cb1_output_readback; };
#define to_intel_crtc(crtc) ((struct intel_crtc *)(crtc))
#define READ_ONCE(x) (x)
enum { DRM_MODE_CONNECTOR_DisplayPort = 10, DRM_MODE_CONNECTOR_HDMIA, INTEL_OUTPUT_FORMAT_YCBCR420 = 1,
       INTEL_OUTPUT_FORMAT_YCBCR444 };
struct drm_connector_state {
   struct drm_connector *connector; struct drm_crtc *crtc; struct {bool hw_done;} *commit;
};
enum {connector_status_connected = 1};
static bool completion_done(bool *done) { return *done; }
'''
        source += abi[abi.index("enum cb1_pixel"):abi.index("static inline struct drm_property")]
        source += function(abi, "cb1_output_pending") + '\n'
        source += function(abi, "cb1_output_active") + '\n'
        source += function(intel, "intel_hdmi_output_state") + '\n'
        source += function(intel, "intel_connector_output_state") + '\n'
        source += function(amd, "dm_pipe_output") + '\n'
        source += r'''
typedef uint64_t u64;
struct dm_crtc_state { struct drm_crtc_state base; struct dc_stream_state *stream; };
struct amdgpu_dm_connector { struct drm_connector base; bool cb1_output_property; u64 cb1_programmed_output; };
#define to_dm_crtc_state(x) ((struct dm_crtc_state *)(x))
#define to_amdgpu_dm_connector(x) ((struct amdgpu_dm_connector *)(x))
#define MAX_PIPES 2
struct dc_state { struct { struct pipe_ctx pipe_ctx[MAX_PIPES]; } res_ctx; };
struct dc { struct dc_state *current_state; };
struct amdgpu_display_manager { struct dc *dc; };
#define lockdep_assert_held(x) ((void)0)
#define atomic64_set(p, v) (*(p) = (v))
#define atomic64_read(p) (*(p))
#define upper_32_bits(v) ((u32)((v) >> 32))
#define lower_32_bits(v) ((u32)(v))
'''
        source += function(amd, "amdgpu_dm_record_output") + '\n'
        source += function(amd, "dm_output_state") + '\n'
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
    frames->avi = (struct dc_info_packet){.valid=true, .hb0=0x82, .hb2=13, .sb={0, format << 5, 0xc0, 0x60, 16, 0}};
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
u32 intel_dp_sample(int format, bool limited)
{
    struct intel_crtc_state pipe = {.hw.active=true, .pipe_bpp=30,
        .output_format=format, .limited_color_range=limited, .uapi.active=true};
    struct drm_connector connector = {.status=connector_status_connected,
        .connector_type=DRM_MODE_CONNECTOR_DisplayPort};
    struct intel_crtc crtc = {.base.state=&pipe.uapi};
    struct drm_connector_state state = {.connector=&connector,.crtc=&crtc.base};
    connector.state = &state;
    return intel_connector_output_state(&state);
}
u32 amd_dp_sample(int mode)
{
    struct dc_stream_state stream = {.timing={PIXEL_ENCODING_RGB,COLOR_DEPTH_101010},
        .signal=2, .output_color_space=COLOR_SPACE_SRGB};
    struct pipe_ctx pipe = {.stream=&stream};
    struct dc_info_packet *vsc = &pipe.stream_res.encoder_info_frame.vsc;
    if (mode == 1) stream.output_color_space=COLOR_SPACE_SRGB_LIMITED;
    if (mode == 2) {
        stream.timing.pixel_encoding=PIXEL_ENCODING_YCBCR444;
        stream.output_color_space=COLOR_SPACE_YCBCR709;
    }
    if ((mode >= 3 && mode <= 6) || mode == 8) {
        stream.use_vsc_sdp_for_colorimetry=true;
        *vsc=(struct dc_info_packet){.valid=true,.hb1=7,.hb2=5,.hb3=0x13};
        vsc->sb[17]=mode == 3 ? 0x82 : 2;
        if (mode == 5) vsc->valid=false;
        if (mode == 6) vsc->hb2=2;
        if (mode == 8) vsc->hb2=7;
    }
    if (mode == 7) stream.output_color_space=COLOR_SPACE_2020_RGB_LIMITEDRANGE;
    return dm_pipe_output(&pipe);
}
int amd_steps(void)
{
    struct amdgpu_dm_connector connector = {.base.status=1, .cb1_output_property=true};
    struct dc_stream_state stream = {.timing={PIXEL_ENCODING_RGB,COLOR_DEPTH_121212},
        .signal=1, .dm_stream_context=&connector, .stream_id=32};
    struct dm_crtc_state live = {.base.active=true, .stream=&stream};
    struct drm_crtc crtc = {&live.base};
    struct drm_connector_state state = {.connector=&connector.base, .crtc=&crtc};
    typeof(*state.commit) commit = {false};
    struct dc_state pipes = {0};
    struct dc dc = {&pipes};
    struct amdgpu_display_manager dm = {&dc};
    struct pipe_ctx *pipe = &pipes.res_ctx.pipe_ctx[1];
    struct encoder_info_frame *frames = &pipe->stream_res.encoder_info_frame;
    connector.base.state = &state;
    state.commit = &commit;
    pipe->stream = &stream;
    pipes.res_ctx.pipe_ctx[0] = (struct pipe_ctx){.stream=&stream, .top_pipe=pipe};
    frames->avi = (struct dc_info_packet){.valid=true, .hb0=0x82, .hb2=13, .sb={0,0,0,4}};
    if (dm_output_state(&state)) return 1;
    amdgpu_dm_record_output(&dm, &stream);
    const u32 sdr = dm_pipe_output(pipe);
    if (!sdr || dm_output_state(&state) != sdr) return 2;
    /* During a flip the DC pipe can be under construction. */
    frames->hdrsmd.valid = true;
    frames->hdrsmd.sb[1] = 2;
    if (dm_output_state(&state) != sdr) return 3;
    amdgpu_dm_record_output(&dm, &stream);
    if (dm_output_state(&state) != (sdr | (2u << 14))) return 4;
    live.base.modeset = true;
    if (dm_output_state(&state)) return 5;
    commit.hw_done = true;
    stream.stream_id++;
    if (dm_output_state(&state)) return 6;
    amdgpu_dm_record_output(&dm, &stream);
    if (!dm_output_state(&state)) return 7;
    connector.base.status = 0;
    if (dm_output_state(&state)) return 8;
    connector.base.status = 1;
    pipe->stream = NULL;
    amdgpu_dm_record_output(&dm, &stream);
    return dm_output_state(&state) ? 9 : 0;
}
int active_steps(void)
{
    struct drm_connector connector = {.status=1};
    struct drm_crtc crtc = {0};
    struct drm_connector_state state = {.connector=&connector,.crtc=&crtc};
    struct drm_crtc_state live = {true, true};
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
    if (cb1_output_active(&state)) return 5;
    /* A Dolby Vision frame carries the connector but leaves the signal alone. */
    live = (struct drm_crtc_state){true, false};
    commit.hw_done = false;
    return cb1_output_active(&state) ? 0 : 6;
}
/* Play Dolby Vision, then change the signal. Never show the old one meanwhile. */
int intel_steps(int type)
{
    const bool hdmi = type == DRM_MODE_CONNECTOR_HDMIA;
    const u32 dolby = 0x1222081, hdr = 0x1229681;
    struct drm_connector connector = {.status = 1, .connector_type = type};
    struct intel_crtc crtc = {.cb1_output_readback = dolby};
    struct drm_connector_state state = {.connector = &connector, .crtc = &crtc.base};
    struct intel_crtc_state pipe = {.uapi.active = true, .hw.active = true, .pipe_bpp = 24};
    typeof(*state.commit) commit = {true};
    u32 steady;

    state.commit = &commit;
    crtc.base.state = &pipe.uapi;
    connector.state = &state;
    steady = intel_connector_output_state(&state);
    if (hdmi ? steady != dolby : !steady) return 1;
    for (int frame = 0; frame < 3; ++frame) {
        commit.hw_done = false;
        if (intel_connector_output_state(&state) != steady) return 2;
        commit.hw_done = true;
        if (intel_connector_output_state(&state) != steady) return 3;
    }
    for (int fast = 0; fast < 2; ++fast) {
        commit.hw_done = false;
        pipe.uapi.modeset = !fast;
        pipe.update_pipe = fast;
        if (intel_connector_output_state(&state)) return 4 + fast;
        crtc.cb1_output_readback = hdr;
        commit.hw_done = true;
        steady = intel_connector_output_state(&state);
        if (hdmi ? steady != hdr : !steady) return 6;
        pipe.uapi.modeset = pipe.update_pipe = false;
    }
    connector.status = 0;
    return intel_connector_output_state(&state) ? 7 : 0;
}
'''
        check = r'''
#include <cassert>
#include "windowing/gbm/OutputSignal.h"
using namespace KODI::WINDOWING::GBM;
extern "C" uint32_t intel_sample(int, int, bool);
extern "C" uint32_t amd_sample(int, int);
extern "C" int active_steps();
extern "C" int amd_steps();
extern "C" uint32_t intel_dp_sample(int, bool);
extern "C" uint32_t amd_dp_sample(int);
extern "C" int intel_steps(int);
int main()
{
  assert(active_steps() == 0);
  assert(amd_steps() == 0);
  assert(intel_steps(10) == 0 && intel_steps(11) == 0);
  const auto full = DecodeOutput(intel_dp_sample(0, false));
  const auto limited = DecodeOutput(intel_dp_sample(0, true));
  const auto ycbcr = DecodeOutput(intel_dp_sample(2, false));
  assert(full.range == 2 && limited.range == 1 && ycbcr.range == 1);
  assert(!full.hdmi && !full.readBack && !full.space && !full.eotf && full.bits == 10);
  const unsigned expected[] = {2,1,1,1,2,0,0,0,2};
  for (int i = 0; i < 9; ++i)
  {
    const auto sample = DecodeOutput(amd_dp_sample(i));
    assert(sample.range == expected[i]);
    assert(!sample.hdmi && !sample.readBack && !sample.space && !sample.eotf && sample.bits == 10);
  }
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
