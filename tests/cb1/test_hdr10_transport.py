"""Compile the real replayed kernel selectors, not a parallel policy model.

CB1_KERNEL_SOURCE must name the pinned Generic Linux source with the shipped kernel patches applied.
No kernel build or GPU access is needed. The native DC global validation and
physical wire precision still require hardware qualification.
"""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


def function(source, name):
    match = re.search(r'^(?:static )?(?:inline )?(?:[\w]+\s+)+\*?' + name +
                      r'\([^;{]+\)\s*\{', source, re.M)
    if not match:
        raise AssertionError('Missing native function: ' + name)
    start, position, depth = match.start(), match.end(), 1
    while depth:
        depth += (source[position] == '{') - (source[position] == '}')
        position += 1
    return source[start:position]


@unittest.skipUnless(os.environ.get('CB1_KERNEL_SOURCE'),
                     'set CB1_KERNEL_SOURCE to the privately replayed pinned kernel')
class HDR10Transport(unittest.TestCase):
    def compile_run(self, code):
        with tempfile.TemporaryDirectory() as directory:
            source, binary = Path(directory)/'check.c', Path(directory)/'check'
            source.write_text(code)
            built = subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                    str(source), '-o', str(binary)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_amd_auto_selects_deep_bt2020_only_on_static_hdmi(self):
        root = Path(os.environ['CB1_KERNEL_SOURCE'])/'drivers/gpu/drm/amd/display/amdgpu_dm'
        source = (root/'amdgpu_dm_connector.c').read_text()
        start = source.index('stream->native_hdmi_ycc =')
        selector = source[start:source.index(';', start)+1]
        self.compile_run(r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
enum { AMDGPU_HDR10_422_12=2, AMDGPU_HDR10_444_10, AMDGPU_HDR10_422_10 };
enum { SIGNAL_TYPE_HDMI_TYPE_A=1, COLOR_SPACE_2020_YCBCR_LIMITED, COLOR_DEPTH_121212 };
#define dc_is_hdmi_signal(signal) ((signal)==SIGNAL_TYPE_HDMI_TYPE_A)
#define amdgpu_dm_dv_transport(state) ((state)->dv)
#define amdgpu_dm_sdr_is_ycbcr(value) (value)
int main(void)
{
    for (int scenario=0; scenario<9; ++scenario) {
        struct test_link { int connector_signal; } link={SIGNAL_TYPE_HDMI_TYPE_A};
        struct {
            int signal, output_color_space;
            struct test_link *link;
            struct { int display_color_depth; } timing;
            bool native_hdmi_ycc;
        } stream_data={SIGNAL_TYPE_HDMI_TYPE_A, COLOR_SPACE_2020_YCBCR_LIMITED,
                       &link, {COLOR_DEPTH_121212}, false}, *stream=&stream_data;
        struct {
            int hdr10_deep_color, sdr_bt2020_deep_color;
            bool dv;
            struct { bool hdr10plus_metadata; } base;
        } state={1,0,false,{false}}, *dm_state=&state;
        if (scenario==1) stream->signal=0;
        if (scenario==2) state.dv=true;
        if (scenario==3) state.hdr10_deep_color=0;
        if (scenario==4) state.base.hdr10plus_metadata=true;
        if (scenario==5) stream->link=NULL;
        if (scenario==6) link.connector_signal=0;
        if (scenario==7) stream->output_color_space=0;
        if (scenario==8) stream->timing.display_color_depth=0;
        ''' + selector + r'''
        assert(stream->native_hdmi_ycc == (scenario==0));
    }
}
''')


    def test_amd_csc_follows_native_encoding_depth_and_gamut(self):
        root = Path(os.environ['CB1_KERNEL_SOURCE'])/'drivers/gpu/drm/amd/display/amdgpu_dm'
        csc = function((root/'amdgpu_dm_color.c').read_text(), 'dm_native_hdmi_csc')
        self.compile_run(r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
typedef uint16_t u16;
enum { PIXEL_ENCODING_YCBCR444=1, PIXEL_ENCODING_YCBCR422, PIXEL_ENCODING_YCBCR420 };
enum { COLOR_SPACE_YCBCR709_LIMITED=1, COLOR_SPACE_2020_YCBCR_LIMITED };
enum { COLOR_DEPTH_888=8, COLOR_DEPTH_101010=10, COLOR_DEPTH_121212=12 };
struct dc_csc_transform { u16 matrix[12]; bool enable_adjustment; };
struct dc_stream_state {
    bool native_hdmi_ycc, dv_standard, preencoded_hdmi_ycc;
    struct { int pixel_encoding, display_color_depth; } timing;
    int output_color_space;
    struct dc_csc_transform csc_color_matrix;
};
''' + csc + r'''
int main(void)
{
    struct dc_stream_state raw = {.preencoded_hdmi_ycc=true};
    dm_native_hdmi_csc(&raw);
    assert(raw.csc_color_matrix.enable_adjustment);
    for (int i=0; i<12; ++i)
        assert(raw.csc_color_matrix.matrix[i] == (i%5==0 ? 8192 : 0));
    const unsigned center[] = {0x1010,0x1004,0x1001};
    for (int hdr=0; hdr<2; ++hdr)
    for (int encoding=1; encoding<=3; ++encoding)
    for (int step=0; step<3; ++step)
    for (int scenario=0; scenario<6; ++scenario) {
        if (encoding==PIXEL_ENCODING_YCBCR420 && (!hdr || step!=2)) continue;
        struct dc_stream_state s = {.native_hdmi_ycc=true, .timing={encoding,8+step*2},
            .output_color_space=hdr ? COLOR_SPACE_2020_YCBCR_LIMITED : COLOR_SPACE_YCBCR709_LIMITED};
        if (scenario==1) s.native_hdmi_ycc=false;
        if (scenario==2) s.dv_standard=true;
        if (scenario==3) s.timing.pixel_encoding=0;
        if (scenario==4) s.timing.display_color_depth=6;
        if (scenario==5) s.output_color_space=0;
        dm_native_hdmi_csc(&s);
        assert(s.csc_color_matrix.enable_adjustment == (scenario==0));
        if (scenario) continue;
        const u16 *m=s.csc_color_matrix.matrix;
        assert(m[3]==center[step] && m[11]==center[step]);
        const double max_code=(1u<<(8+step*2))-1;
        const double kr=hdr?0.2627:0.2126;
        const double red_gain=kr*219*(1u<<(step*2))*8192/max_code;
        assert(m[4]>=red_gain-1 && m[4]<=red_gain+1);
    }
}
''')

    def test_amd_hdmi_preserves_deep_color_through_format_selection_and_atomic_check(self):
        root = Path(os.environ['CB1_KERNEL_SOURCE'])/'drivers/gpu/drm/amd/display/amdgpu_dm'
        source = (root/'amdgpu_dm_connector.c').read_text()
        source = source.replace('struct dc_stream_state *\namdgpu_dm_create_validate_stream_for_sink',
                                'struct dc_stream_state *amdgpu_dm_create_validate_stream_for_sink')
        dv = (root/'amdgpu_dm_dv.c').read_text()
        format_stream = function(source, 'fill_stream_properties_from_drm_display_mode')
        admission = 'const bool deep_tmds =' + format_stream.split('const bool deep_tmds =', 1)[1].split('if (connector->connector_type', 1)[0]
        depth = format_stream.split('stream->out_transfer_func.tf = TRANSFER_FUNCTION_SRGB;', 1)[1]
        depth = depth.split('stream->output_color_space =', 1)[0]
        sdr = (root/'amdgpu_dm.h').read_text()
        sdr_mode = re.search(r'enum amdgpu_sdr_hdmi_mode\s*\{[^}]+};', sdr).group()
        helpers = [function(sdr, name) for name in ('amdgpu_dm_sdr_is_explicit',
                   'amdgpu_dm_sdr_is_ycbcr', 'amdgpu_dm_sdr_uses_deep_color')]
        helpers.extend(function(dv,name) for name in ('amdgpu_dm_hdr10_external_dp','amdgpu_dm_hdr10_validate',
                   'amdgpu_dm_hdr10_depth','amdgpu_dm_hdr10_422_accepted','amdgpu_dm_hdr10_atomic_check',
                   'amdgpu_dm_sdr_exact_depth','amdgpu_dm_sdr_depth_supported',
                   'amdgpu_dm_sdr_bt2020_validate','amdgpu_dm_sdr_bt2020_stream_valid',
                   'amdgpu_dm_sdr_bt2020_atomic_check'))
        helpers.extend(function(source,name) for name in ('amdgpu_dm_hdr10_tmds','amdgpu_dm_hdr10_pcon',
                       'amdgpu_dm_hdr10_encoding_depth','adjust_colour_depth_from_display_info',
                       'amdgpu_dm_hdr10_pcon_sink_valid',
                       'amdgpu_dm_convert_color_depth_from_display_info','dm_validate_stream_color_format'))
        selector = function(source, 'amdgpu_dm_create_validate_stream_for_sink')
        mode_valid = function(source, 'amdgpu_dm_connector_mode_valid')
        start = mode_valid.index('dm_state = to_dm_connector_state(connector->state);')
        probe = mode_valid[start:mode_valid.index('stream = amdgpu_dm_create_validate_stream_for_sink', start)]
        dm = (root/'amdgpu_dm.c').read_text()
        start = dm.index('if (state && plane_state->crtc && fb->format->format == DRM_FORMAT_ABGR16161616)')
        opacity = dm[start:dm.index('\n\t}',start)+3]
        start = dm.index('/* DPMS off has no')
        owner = dm.rindex('dm_old_conn_state = to_dm_connector_state(drm_old_conn_state);', 0, start)
        start = dm.index('\n', owner)
        dpms = dm[start:dm.index('new_stream = amdgpu_dm_create_validate_stream_for_sink', start)]
        self.compile_run(r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define EINVAL 22
#define AMDGPU_HDR10_422_12 2
#define AMDGPU_HDR10_444_10 3
#define AMDGPU_HDR10_422_10 4
#define AMDGPU_HDR10_444_12 5
#define DITHER_OPTION_DISABLE 17
@@SDR_MODE@@
#define DRM_FORMAT_XRGB2101010 1
#define DRM_FORMAT_ARGB2101010 2
#define DRM_FORMAT_XBGR2101010 3
#define DRM_FORMAT_ABGR2101010 4
#define DRM_FORMAT_ABGR16161616 0x38344241
#define DRM_MODE_FLAG_INTERLACE 1
#define DRM_MODE_FLAG_DBLSCAN 2
#define DRM_MODE_FLAG_3D_MASK 4
#define BIT(n) (1U << (n))
#define ARRAY_SIZE(a) (sizeof(a)/sizeof(*(a)))
#define min_t(t,a,b) ((t)((a)<(b)?(a):(b)))
#define STATIC_IFN_KUNIT static
#define drm_dbg_kms(...) ((void)0)
#define drm_err(...) ((void)0)
typedef uint8_t u8;
typedef uint32_t u32;
enum dc_pixel_encoding { PIXEL_ENCODING_RGB, PIXEL_ENCODING_YCBCR444, PIXEL_ENCODING_YCBCR422,
 PIXEL_ENCODING_YCBCR420, PIXEL_ENCODING_UNDEFINED };
enum dc_color_depth { COLOR_DEPTH_UNDEFINED, COLOR_DEPTH_666, COLOR_DEPTH_888, COLOR_DEPTH_101010,
 COLOR_DEPTH_121212, COLOR_DEPTH_141414, COLOR_DEPTH_161616, COLOR_DEPTH_999, COLOR_DEPTH_111111 };
enum signal_type { SIGNAL_TYPE_NONE, SIGNAL_TYPE_HDMI_TYPE_A, SIGNAL_TYPE_HDMI_FRL,
 SIGNAL_TYPE_DISPLAY_PORT, SIGNAL_TYPE_DISPLAY_PORT_MST };
enum dc_status { DC_OK, DC_ERROR_UNEXPECTED, DC_UNSUPPORTED_VALUE, DC_FAIL_BANDWIDTH_VALIDATE };
enum dc_color_space { COLOR_SPACE_SRGB=3, COLOR_SPACE_2020_RGB_LIMITEDRANGE,
 COLOR_SPACE_2020_RGB_FULLRANGE, COLOR_SPACE_2020_YCBCR_LIMITED,
 COLOR_SPACE_SRGB_LIMITED, COLOR_SPACE_YCBCR709_LIMITED };
enum { DRM_MODE_CONNECTOR_HDMIA=1, DRM_MODE_CONNECTOR_WRITEBACK, DRM_MODE_CONNECTOR_DisplayPort,
 DRM_OUTPUT_COLOR_FORMAT_YCBCR444=1, DRM_OUTPUT_COLOR_FORMAT_YCBCR422,
 DRM_CONNECTOR_COLOR_FORMAT_AUTO=0, DRM_CONNECTOR_COLOR_FORMAT_RGB444,
 DRM_CONNECTOR_COLOR_FORMAT_YCBCR444, DRM_CONNECTOR_COLOR_FORMAT_YCBCR422,
 DRM_CONNECTOR_COLOR_FORMAT_YCBCR420, DISPLAY_DONGLE_DP_HDMI_CONVERTER,
 DRM_EDID_HDMI_DC_30=1, DRM_EDID_HDMI_DC_36=2, DRM_EDID_HDMI_DC_48=4,
 DRM_EDID_YCBCR420_DC_30=1, DRM_EDID_YCBCR420_DC_36=2, DRM_EDID_YCBCR420_DC_48=4,
 DRM_MODE_COLORIMETRY_DEFAULT=0, DRM_MODE_COLORIMETRY_BT2020_RGB=1, DRM_MODE_COLORIMETRY_BT2020_YCC,
 DRM_MODE_COLORIMETRY_BT709_YCC, HDMI_EOTF_SMPTE_ST2084=2,
 HDMI_EOTF_TRADITIONAL_GAMMA_SDR=0, HDMI_STATIC_METADATA_TYPE1=0,
 TRANSFER_FUNCTION_SRGB=0, TRANSFER_FUNCTION_PQ, TRANSFER_FUNCTION_HLG, TRANSFER_FUNCTION_HLG12,
 TRANSFER_FUNCTION_GAMMA22 };
struct hdr_static_metadata {unsigned eotf,metadata_type;};
struct drm_display_info { unsigned color_formats; int bpc,max_tmds_clock; bool is_hdmi,has_hdmi_infoframe;
 unsigned edid_hdmi_rgb444_dc_modes,edid_hdmi_ycbcr444_dc_modes; struct {unsigned y420_dc_modes;} hdmi;
 struct {struct hdr_static_metadata hdmi_type1;} hdr_sink_metadata; };
struct drm_connector { void *dev; int connector_type; struct drm_display_info display_info;
 struct drm_connector_state *state; };
struct hdr_output_metadata { int metadata_type; struct {int metadata_type,eotf;} hdmi_metadata_type1; };
struct drm_property_blob { size_t length; void *data; };
struct drm_connector_state { struct drm_connector *connector; struct drm_crtc *crtc; unsigned max_requested_bpc;
 int colorspace,color_format; struct drm_property_blob *hdr_output_metadata; void *hdr10plus_metadata; };
struct dm_connector_state { struct drm_connector_state base; u8 hdr10_deep_color; bool dv_standard; u8 sdr_bt2020_deep_color; unsigned lldv_format; };
struct dc_link {
 enum signal_type connector_signal;const void *dc;
 struct {int dongle_type;struct {u32 dp_hdmi_frl_max_link_bw_in_kbps,dp_hdmi_max_pixel_clk_in_khz;} dongle_caps;} dpcd_caps;
};
struct dc_sink {struct {u8 max_frl_rate;} edid_caps;};
static struct dc_sink sink;
struct amdgpu_dm_connector { struct drm_connector base; struct dc_link *dc_link;
 enum dc_pixel_encoding force_yuv_pixel_format; void *hdr10_deep_color_property,*sdr_bt2020_deep_color_property; };
struct drm_display_mode { unsigned clock; bool only420,also420; unsigned flags; };
struct dc_crtc_timing { enum dc_pixel_encoding pixel_encoding; enum dc_color_depth display_color_depth;
 unsigned pix_clk_100hz; struct { bool DSC; } flags; struct {bool is_frl;} dsc_cfg; };
struct dc_stream_state { enum signal_type signal; struct dc_link *link; struct dc_crtc_timing timing;
 struct dc_sink *sink;
 bool preencoded_hdmi_ycc; int dither_option;
 bool dv_standard,dv_native_lldv,dv_low_latency; int output_color_space,phy_pix_clk;
 struct {bool valid; u8 sb[32];} hdr_static_metadata,vsc_infopacket;
 bool use_vsc_sdp_for_colorimetry; struct {int tf;} out_transfer_func; };
struct amdgpu_device { struct {void *dc;} dm; };
struct drm_framebuffer { struct { unsigned format; } *format; };
struct drm_plane_state { struct drm_crtc *crtc; struct drm_framebuffer *fb; };
struct drm_plane { struct drm_plane_state *state; };
struct drm_crtc { struct drm_plane *primary; };
struct drm_crtc_state { bool active; struct dc_stream_state *stream; unsigned plane_mask,connector_mask;
 struct drm_display_mode mode; bool ctm, gamma_lut, degamma_lut; };
static bool neutral=true;
static bool dm_preencoded_plane_neutral(const struct drm_plane_state *p,const struct drm_display_mode *mode)
{ (void)p;(void)mode;return neutral; }
static bool dm_preencoded_crtc_neutral(const struct drm_crtc_state *cs)
{ return !cs->ctm && !cs->gamma_lut && !cs->degamma_lut; }
struct drm_atomic_commit { struct drm_connector_state *con; struct drm_crtc_state *cs; };
#define drm_atomic_get_new_plane_state(state, plane) ((void)(state), (plane)->state)
#define drm_plane_mask(plane) ((void)(plane), 1U)
#define drm_connector_mask(connector) ((void)(connector), 1U)
#define to_dm_crtc_state(p) (p)
#define to_amdgpu_dm_connector(p) ((struct amdgpu_dm_connector *)(p))
#define to_dm_connector_state(p) ((const struct dm_connector_state *)(p))
#define for_each_new_connector_in_state(s,c,con,i) \
 for((i)=0;(i)<1 && (((con)=(s)->con),((c)=(con)->connector),true);++(i))
static struct drm_crtc_state *drm_atomic_get_new_crtc_state(struct drm_atomic_commit *s,void *crtc)
{ (void)crtc; return s->cs; }
static bool amdgpu_dm_dv_transport(const struct dm_connector_state *s)
{ return s->dv_standard || s->lldv_format; }
static bool drm_mode_is_420_only(const struct drm_display_info *i,const struct drm_display_mode *m)
{ (void)i; return m->only420; }
static bool drm_mode_is_420_also(const struct drm_display_info *i,const struct drm_display_mode *m)
{ (void)i; return m->also420; }
static bool dc_is_hdmi_signal(enum signal_type s)
{ return s==SIGNAL_TYPE_HDMI_TYPE_A || s==SIGNAL_TYPE_HDMI_FRL; }
static bool dc_is_dp_signal(enum signal_type s)
{ return s==SIGNAL_TYPE_DISPLAY_PORT || s==SIGNAL_TYPE_DISPLAY_PORT_MST; }
#define min(a,b) ((a)<(b)?(a):(b))
#define DC_LINK_ENCODING_HDMI_FRL 1
static u32 dc_link_bw_kbps_from_raw_frl_link_rate_data(const void *dc,u8 code)
{(void)dc;return code*10000000u;}
static u32 dc_bandwidth_in_kbps_from_timing(const struct dc_crtc_timing *t,int encoding)
{assert(encoding==DC_LINK_ENCODING_HDMI_FRL);return t->pix_clk_100hz * 3;}
static struct amdgpu_device device;
static struct amdgpu_device *drm_to_adev(void *p){ (void)p; return &device; }
@@HELPERS@@
static int check_dpms(struct drm_connector *connector, struct dm_connector_state *dm_new_conn_state,
                      struct drm_crtc_state *new_crtc_state)
{
 int ret=0;
 bool dp_hdr10;
 #define drm_atomic_crtc_needs_modeset(state) ((void)(state), true)
 @@DPMS@@
 #undef drm_atomic_crtc_needs_modeset
 return 1;
 skip_modeset: return 0;
 fail: return ret;
}
static bool reject_422,reject_420,downgrade_422,frl_to_tmds;
static unsigned tested_formats,live;
static struct dc_stream_state stream_value;
static struct dc_stream_state *create_stream_for_sink(struct drm_connector *connector,
 const struct drm_display_mode *mode,const struct dm_connector_state *state,
 const struct dc_stream_state *old,int requested_bpc,enum dc_pixel_encoding requested_encoding,bool is_hdmi_ep)
{
 (void)old;
 assert(live++==0);
 struct dc_stream_state *stream=&stream_value;
 struct dc_crtc_timing *timing_out=&stream->timing;
 const struct drm_display_info *info=&connector->display_info;
 const struct drm_connector_state *connector_state=&state->base;
 stream->link=to_amdgpu_dm_connector(connector)->dc_link;stream->sink=&sink;
 stream->signal=stream->link->connector_signal;
 stream->dv_native_lldv=false;
 stream->dv_standard=state->dv_standard;
 *timing_out=(struct dc_crtc_timing){requested_encoding,
  amdgpu_dm_convert_color_depth_from_display_info(connector,requested_encoding==PIXEL_ENCODING_YCBCR420,requested_bpc),
  mode->clock*10,{false},{false}};
 @@ADMISSION@@
 @@DEPTH@@
 stream->output_color_space=state->base.colorspace==DRM_MODE_COLORIMETRY_BT2020_RGB ||
   state->base.colorspace==DRM_MODE_COLORIMETRY_BT2020_YCC ?
   (requested_encoding==PIXEL_ENCODING_RGB ? COLOR_SPACE_2020_RGB_LIMITEDRANGE :
    COLOR_SPACE_2020_YCBCR_LIMITED) : COLOR_SPACE_SRGB;
 stream->hdr_static_metadata.valid=false;
 if (state->lldv_format==3 || state->lldv_format==4) {
  assert(requested_encoding==PIXEL_ENCODING_RGB);
  stream->dv_native_lldv=true;
  timing_out->pixel_encoding=state->lldv_format==3?PIXEL_ENCODING_YCBCR422:PIXEL_ENCODING_YCBCR444;
  timing_out->display_color_depth=COLOR_DEPTH_101010;
 }
 return stream;
}
static enum dc_status dc_validate_stream(void *dc,struct dc_stream_state *s)
{
 (void)dc;
 tested_formats|=BIT(s->timing.pixel_encoding);
 s->phy_pix_clk=s->timing.pix_clk_100hz/10;
 if(s->timing.pixel_encoding==PIXEL_ENCODING_YCBCR420)
  s->phy_pix_clk/=2;
 if(s->timing.pixel_encoding!=PIXEL_ENCODING_YCBCR422 &&
    s->timing.display_color_depth==COLOR_DEPTH_101010)
  s->phy_pix_clk=s->phy_pix_clk*10/8;
 if(s->timing.pixel_encoding==PIXEL_ENCODING_YCBCR444 &&
    s->timing.display_color_depth==COLOR_DEPTH_121212)
  s->phy_pix_clk=s->phy_pix_clk*12/8;
 if(frl_to_tmds) s->signal=SIGNAL_TYPE_HDMI_TYPE_A;
 return DC_OK;
}
static enum dc_status dm_dp_mst_is_port_support_mode(void *a,void *s)
{ (void)a; (void)s; return DC_OK; }
static enum dc_status dm_validate_stream_and_context(void *dc,struct dc_stream_state *s)
{
 (void)dc;
 if(downgrade_422 && s->timing.pixel_encoding==PIXEL_ENCODING_YCBCR422)
  s->timing.display_color_depth=COLOR_DEPTH_888;
 return (reject_422 && s->timing.pixel_encoding==PIXEL_ENCODING_YCBCR422) ||
        (reject_420 && s->timing.pixel_encoding==PIXEL_ENCODING_YCBCR420) ? DC_FAIL_BANDWIDTH_VALIDATE : DC_OK;
}
static void dc_stream_release(void *s){ (void)s; assert(live--==1); }
@@SELECTOR@@
static const struct dm_connector_state *probe_mode(const struct drm_connector *connector,
                                                   struct dm_connector_state *copy)
{
 struct dm_connector_state probe_state;
 const struct dm_connector_state *dm_state;
 @@PROBE@@
 if(dm_state==&probe_state){*copy=probe_state;return copy;}
 return dm_state;
}
int main(void)
{
 struct dc_link link={.connector_signal=SIGNAL_TYPE_HDMI_TYPE_A};
 struct amdgpu_dm_connector c={.base={.connector_type=DRM_MODE_CONNECTOR_HDMIA,
  .display_info={.color_formats=BIT(DRM_OUTPUT_COLOR_FORMAT_YCBCR422),.bpc=10,.max_tmds_clock=600000,
    .is_hdmi=true,.has_hdmi_infoframe=true,
    .edid_hdmi_rgb444_dc_modes=DRM_EDID_HDMI_DC_30,.hdmi={DRM_EDID_YCBCR420_DC_30},
    .hdr_sink_metadata={{BIT(HDMI_EOTF_SMPTE_ST2084),BIT(HDMI_STATIC_METADATA_TYPE1)}}}},
  .dc_link=&link,.force_yuv_pixel_format=PIXEL_ENCODING_UNDEFINED,.hdr10_deep_color_property=&c,.sdr_bt2020_deep_color_property=&c};
 struct hdr_output_metadata hdr={.hdmi_metadata_type1={0,HDMI_EOTF_SMPTE_ST2084}};
 struct drm_property_blob blob={sizeof(hdr),&hdr};
 struct drm_plane primary={0};
 struct drm_crtc crtc={&primary};
 struct dm_connector_state state={.base={.connector=&c.base,.crtc=&crtc,.max_requested_bpc=10,
  .colorspace=DRM_MODE_COLORIMETRY_BT2020_RGB,.hdr_output_metadata=&blob},.hdr10_deep_color=true};
 const struct drm_display_info defaults=c.base.display_info;
 const struct dm_connector_state preferences=state;
 for(int i=0;i<16;++i) {
  struct drm_display_mode mode={.clock=594000,.also420=true};
  enum dc_pixel_encoding expected=PIXEL_ENCODING_YCBCR422;
  enum dc_color_depth depth=COLOR_DEPTH_101010;
  bool valid=true;
  c.base.display_info=defaults; state=preferences; tested_formats=0; reject_422=false; reject_420=false;
  if(i==1){ mode.clock=297000; expected=PIXEL_ENCODING_RGB; }
  if(i==2){ reject_422=true; expected=PIXEL_ENCODING_YCBCR420; }
  if(i==3){ reject_422=true; reject_420=true; valid=false; }
  if(i==4){ mode.only420=true; mode.also420=false; expected=PIXEL_ENCODING_YCBCR420; }
  if(i==5){ mode.only420=true; state.base.color_format=DRM_CONNECTOR_COLOR_FORMAT_RGB444; valid=false; }
  if(i==6){ c.base.display_info.hdmi.y420_dc_modes=0; reject_422=true; valid=false; }
  if(i==7){ mode.clock=297000; c.base.display_info.edid_hdmi_rgb444_dc_modes=0; }
  if(i==8){ c.base.display_info.bpc=8; }
  if(i==9){ state.hdr10_deep_color=false; state.base.hdr10plus_metadata=&state; }
  if(i==10){ state.hdr10_deep_color=false; state.base.max_requested_bpc=8;
   expected=PIXEL_ENCODING_RGB; depth=COLOR_DEPTH_888; }
  if(i==11 || i==12){ state.hdr10_deep_color=false; state.lldv_format=i==11?3:4;
   state.base.color_format=DRM_CONNECTOR_COLOR_FORMAT_RGB444;
   expected=i==11?PIXEL_ENCODING_YCBCR422:PIXEL_ENCODING_YCBCR444; }
  if(i==13){ state.hdr10_deep_color=false; state.dv_standard=true; state.base.max_requested_bpc=8;
   expected=PIXEL_ENCODING_RGB; depth=COLOR_DEPTH_888; }
  if(i==14){ mode.clock=297000; state.base.color_format=DRM_CONNECTOR_COLOR_FORMAT_YCBCR444;
   c.base.display_info.bpc=8; c.base.display_info.color_formats|=BIT(DRM_OUTPUT_COLOR_FORMAT_YCBCR444);
   c.base.display_info.edid_hdmi_ycbcr444_dc_modes=DRM_EDID_HDMI_DC_30; expected=PIXEL_ENCODING_YCBCR444; }
  if(i==15){ reject_422=true; c.base.display_info.bpc=8; expected=PIXEL_ENCODING_YCBCR420; }
  struct dc_stream_state *s=amdgpu_dm_create_validate_stream_for_sink(&c.base,&mode,&state,NULL);
  assert(c.force_yuv_pixel_format==PIXEL_ENCODING_UNDEFINED);
  assert((s!=NULL)==valid);
  if(i==2)assert(tested_formats==(BIT(PIXEL_ENCODING_YCBCR422)|BIT(PIXEL_ENCODING_YCBCR420)));
  if(valid){
   assert(s->timing.pixel_encoding==expected && s->timing.display_color_depth==depth);
   assert(s->timing.pix_clk_100hz==mode.clock*10);
   dc_stream_release(s);
  }
  assert(live==0);
 }
 state=preferences;
 struct dc_stream_state wire={.signal=SIGNAL_TYPE_HDMI_TYPE_A,.link=&link,
  .timing={PIXEL_ENCODING_YCBCR422,COLOR_DEPTH_101010,5940000,{false},{false}}};
 struct drm_crtc_state cs={.active=true,.stream=&wire,.plane_mask=1,.connector_mask=1};
 struct drm_atomic_commit commit={&state.base,&cs};
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==0);
 wire.signal=SIGNAL_TYPE_HDMI_FRL;
 wire.timing.pixel_encoding=PIXEL_ENCODING_RGB;
 wire.timing.display_color_depth=COLOR_DEPTH_121212;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==0);
 wire.timing.display_color_depth=COLOR_DEPTH_999;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 wire.timing.display_color_depth=COLOR_DEPTH_101010;
 wire.dv_standard=true;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 wire.dv_standard=false; cs.active=false;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 cs.active=true; wire.link=NULL;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);

 /* DP guard checks the accepted signal, not the requested depth or EDID alone. */
 c.base.connector_type=DRM_MODE_CONNECTOR_DisplayPort;
 link.connector_signal=SIGNAL_TYPE_DISPLAY_PORT;
 wire.link=&link;
 wire.signal=SIGNAL_TYPE_DISPLAY_PORT;
 wire.output_color_space=COLOR_SPACE_2020_RGB_LIMITEDRANGE;
 wire.hdr_static_metadata.valid=true;
 wire.hdr_static_metadata.sb[2]=HDMI_EOTF_SMPTE_ST2084;
 wire.use_vsc_sdp_for_colorimetry=true; wire.vsc_infopacket.valid=true;
 assert(amdgpu_dm_hdr10_validate(&state)==0);
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==0);
 c.base.display_info.hdr_sink_metadata.hdmi_type1.eotf=BIT(3); /* HLG-only replacement. */
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 cs.active=false;
 assert(check_dpms(&c.base,&state,&cs)==0);
 cs.active=true;
 assert(check_dpms(&c.base,&state,&cs)==-EINVAL);
 state.hdr10_deep_color=0;
 assert(check_dpms(&c.base,&state,&cs)==1);
 state.hdr10_deep_color=1;
 c.base.display_info.hdr_sink_metadata=defaults.hdr_sink_metadata;
 c.base.display_info.hdr_sink_metadata.hdmi_type1.metadata_type=0;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 c.base.display_info.hdr_sink_metadata=defaults.hdr_sink_metadata;
 wire.vsc_infopacket.valid=false;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 wire.vsc_infopacket.valid=true;
 wire.use_vsc_sdp_for_colorimetry=false;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 wire.use_vsc_sdp_for_colorimetry=true;
 /* The driver's Auto choice can use YCbCr even with a BT.2020 RGB request. */
 wire.timing.pixel_encoding=PIXEL_ENCODING_YCBCR422;
 wire.output_color_space=COLOR_SPACE_2020_YCBCR_LIMITED;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==0);
 wire.timing.pixel_encoding=PIXEL_ENCODING_RGB;
 wire.output_color_space=COLOR_SPACE_2020_RGB_LIMITEDRANGE;
 wire.timing.display_color_depth=COLOR_DEPTH_888;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 wire.timing.display_color_depth=COLOR_DEPTH_101010;
 wire.output_color_space=COLOR_SPACE_SRGB;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 wire.output_color_space=COLOR_SPACE_2020_RGB_LIMITEDRANGE;
 wire.hdr_static_metadata.valid=false;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 wire.hdr_static_metadata.valid=true;
 wire.signal=SIGNAL_TYPE_DISPLAY_PORT_MST;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 wire.signal=SIGNAL_TYPE_DISPLAY_PORT;
 cs.active=false;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==0);
 cs.active=true;
 state.base.crtc=NULL;
 assert(amdgpu_dm_hdr10_validate(&state)==0 && amdgpu_dm_hdr10_atomic_check(&commit)==0);
 state.base.crtc=&crtc;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==0);
 /* Active PCON uses the HDMI deep-color flags, even with 8 in the base EDID. */
 reject_422=false; reject_420=false; downgrade_422=false;
 c.base.display_info=defaults;
 c.base.display_info.bpc=8;
 link.dpcd_caps.dongle_type=DISPLAY_DONGLE_DP_HDMI_CONVERTER;
 link.dpcd_caps.dongle_caps.dp_hdmi_max_pixel_clk_in_khz=600000;
 const struct drm_display_mode pcon_mode={.clock=594000};
 struct dc_stream_state *pcon=amdgpu_dm_create_validate_stream_for_sink(&c.base,&pcon_mode,&state,NULL);
 assert(pcon && pcon->timing.display_color_depth==COLOR_DEPTH_101010 &&
        pcon->timing.pixel_encoding==PIXEL_ENCODING_YCBCR422);
 dc_stream_release(pcon);
 link.dpcd_caps.dongle_caps.dp_hdmi_max_pixel_clk_in_khz=500000;
 assert(!amdgpu_dm_create_validate_stream_for_sink(&c.base,&pcon_mode,&state,NULL));
 link.dpcd_caps.dongle_caps.dp_hdmi_max_pixel_clk_in_khz=0;
 assert(!amdgpu_dm_create_validate_stream_for_sink(&c.base,&pcon_mode,&state,NULL));
 link.dpcd_caps.dongle_caps.dp_hdmi_frl_max_link_bw_in_kbps=32000000;
 sink.edid_caps.max_frl_rate=3;
 pcon=amdgpu_dm_create_validate_stream_for_sink(&c.base,&pcon_mode,&state,NULL);
 assert(pcon && pcon->timing.display_color_depth==COLOR_DEPTH_101010 &&
        pcon->timing.pixel_encoding==PIXEL_ENCODING_RGB);
 dc_stream_release(pcon);
 const struct drm_display_mode pcon420={.clock=594000,.only420=true};
 state.base.color_format=DRM_CONNECTOR_COLOR_FORMAT_RGB444;
 assert(!amdgpu_dm_create_validate_stream_for_sink(&c.base,&pcon420,&state,NULL));
 state.base.color_format=DRM_CONNECTOR_COLOR_FORMAT_AUTO;
 pcon=amdgpu_dm_create_validate_stream_for_sink(&c.base,&pcon420,&state,NULL);
 assert(pcon && pcon->timing.pixel_encoding==PIXEL_ENCODING_YCBCR420);
 dc_stream_release(pcon);
 sink.edid_caps.max_frl_rate=0;
 link.dpcd_caps.dongle_caps.dp_hdmi_frl_max_link_bw_in_kbps=0;
 link.dpcd_caps.dongle_type=0;
 assert(!amdgpu_dm_create_validate_stream_for_sink(&c.base,&pcon_mode,&state,NULL));
 /* Mode enumeration includes 8-bit SDR on an existing or replacement DP sink. */
 c.base.state=&state.base;
 struct dm_connector_state mode_probe;
 const struct dm_connector_state *inventory=probe_mode(&c.base,&mode_probe);
 assert(inventory==&mode_probe && !inventory->hdr10_deep_color && state.hdr10_deep_color);
 struct dc_stream_state *ordinary=amdgpu_dm_create_validate_stream_for_sink(&c.base,&pcon_mode,inventory,NULL);
 assert(ordinary && ordinary->timing.display_color_depth==COLOR_DEPTH_888);
 dc_stream_release(ordinary);
 state.base.hdr10plus_metadata=&state;
 assert(amdgpu_dm_hdr10_validate(&state)==-EINVAL);
 state.base.hdr10plus_metadata=NULL;
 state.hdr10_deep_color=AMDGPU_HDR10_422_12;
 assert(amdgpu_dm_hdr10_validate(&state)==-EINVAL);
 c.base.connector_type=DRM_MODE_CONNECTOR_HDMIA;
 link.connector_signal=SIGNAL_TYPE_HDMI_TYPE_A;

 /* An exact static HDR request tests only 4:2:2 at 12-bit, even when
  * the screen lacks the RGB/4:4:4 deep-color flags. */
 struct drm_display_mode exact_mode={.clock=297000,.also420=true};
 state=preferences; c.base.display_info=defaults;
 c.base.display_info.edid_hdmi_rgb444_dc_modes=0;
 state.hdr10_deep_color=AMDGPU_HDR10_422_12;
 state.base.max_requested_bpc=12;
 state.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_YCC;
 state.base.color_format=DRM_CONNECTOR_COLOR_FORMAT_YCBCR422;
 tested_formats=0; reject_422=false; reject_420=false;
 struct dc_stream_state *exact=amdgpu_dm_create_validate_stream_for_sink(&c.base,&exact_mode,&state,NULL);
 assert(exact && tested_formats==BIT(PIXEL_ENCODING_YCBCR422));
 assert(exact->timing.display_color_depth==COLOR_DEPTH_121212 && exact->phy_pix_clk==297000);
 struct { unsigned format; } fmt={DRM_FORMAT_ABGR16161616};
 struct drm_framebuffer fb={.format=(void*)&fmt};
 struct drm_plane_state ps={&crtc,&fb};
 primary.state=&ps;
 cs.stream=exact;
 exact->hdr_static_metadata.valid=true;
 exact->hdr_static_metadata.sb[1]=HDMI_EOTF_SMPTE_ST2084;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==0);
 #define WRONG(field,bad,good) do { field=bad; assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL); field=good; } while(0)
 WRONG(fmt.format,0,DRM_FORMAT_ABGR16161616);
 WRONG(cs.plane_mask,3,1);
 WRONG(cs.connector_mask,3,1);
 WRONG(exact->signal,SIGNAL_TYPE_HDMI_FRL,SIGNAL_TYPE_HDMI_TYPE_A);
 WRONG(exact->timing.pixel_encoding,PIXEL_ENCODING_RGB,PIXEL_ENCODING_YCBCR422);
 WRONG(exact->timing.display_color_depth,COLOR_DEPTH_101010,COLOR_DEPTH_121212);
 WRONG(exact->timing.flags.DSC,true,false);
 WRONG(exact->output_color_space,COLOR_SPACE_SRGB,COLOR_SPACE_2020_YCBCR_LIMITED);
 WRONG(exact->hdr_static_metadata.valid,false,true);
 WRONG(exact->hdr_static_metadata.sb[1],0,HDMI_EOTF_SMPTE_ST2084);
 WRONG(state.base.hdr10plus_metadata,&state,NULL);
 WRONG(state.sdr_bt2020_deep_color,true,false);
 WRONG(state.base.max_requested_bpc,10,12);
 WRONG(state.lldv_format,2,0);
 #undef WRONG
 dc_stream_release(exact);
 reject_422=true; tested_formats=0;
 assert(!amdgpu_dm_create_validate_stream_for_sink(&c.base,&exact_mode,&state,NULL));
 assert(tested_formats==BIT(PIXEL_ENCODING_YCBCR422));
 reject_422=false; exact_mode.only420=true;
 assert(!amdgpu_dm_create_validate_stream_for_sink(&c.base,&exact_mode,&state,NULL));
 exact_mode.only420=false; c.base.display_info.max_tmds_clock=296999;
 assert(!amdgpu_dm_create_validate_stream_for_sink(&c.base,&exact_mode,&state,NULL));
 c.base.display_info=defaults; exact_mode.flags=DRM_MODE_FLAG_INTERLACE;
 assert(!amdgpu_dm_create_validate_stream_for_sink(&c.base,&exact_mode,&state,NULL));
 cs.stream=&wire;

 /* Native 422/10 must not negotiate 422/12 or 444/10 in its place. */
 c.base.display_info=defaults; state=preferences; exact_mode.flags=0;
 state.hdr10_deep_color=AMDGPU_HDR10_422_10;
 state.base.max_requested_bpc=10;
 state.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_YCC;
 state.base.color_format=DRM_CONNECTOR_COLOR_FORMAT_YCBCR422;
 for (int clock=297000;clock<=594000;clock*=2) {
  exact_mode.clock=clock;
  tested_formats=0;
  exact=amdgpu_dm_create_validate_stream_for_sink(&c.base,&exact_mode,&state,NULL);
  assert(exact && tested_formats==BIT(PIXEL_ENCODING_YCBCR422));
  assert(exact->timing.display_color_depth==COLOR_DEPTH_101010);
  cs.stream=exact;
  fmt.format=DRM_FORMAT_XRGB2101010;
  exact->hdr_static_metadata.valid=true;
  exact->hdr_static_metadata.sb[1]=HDMI_EOTF_SMPTE_ST2084;
  assert(amdgpu_dm_hdr10_atomic_check(&commit)==0);
  exact->timing.display_color_depth=COLOR_DEPTH_121212;
  assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
  exact->timing.display_color_depth=COLOR_DEPTH_888;
  assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
  dc_stream_release(exact);
 }
 exact_mode.clock=297000;
 state.base.max_requested_bpc=12;
 assert(amdgpu_dm_hdr10_validate(&state)==-EINVAL);
 cs.stream=&wire;

 /* Native 444/10 must survive both DC selection and the final atomic check. */
 c.base.display_info=defaults; state=preferences; exact_mode.flags=0;
 c.base.display_info.color_formats|=BIT(DRM_OUTPUT_COLOR_FORMAT_YCBCR444);
 c.base.display_info.edid_hdmi_ycbcr444_dc_modes=DRM_EDID_HDMI_DC_30;
 state.hdr10_deep_color=AMDGPU_HDR10_444_10;
 state.base.max_requested_bpc=10;
 state.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_YCC;
 state.base.color_format=DRM_CONNECTOR_COLOR_FORMAT_YCBCR444;
 assert(amdgpu_dm_hdr10_validate(&state)==0);
 tested_formats=0;
 exact=amdgpu_dm_create_validate_stream_for_sink(&c.base,&exact_mode,&state,NULL);
 assert(exact && tested_formats==BIT(PIXEL_ENCODING_YCBCR444));
 assert(exact->timing.display_color_depth==COLOR_DEPTH_101010);
 cs.stream=exact;
 exact->hdr_static_metadata.valid=true;
 exact->hdr_static_metadata.sb[1]=HDMI_EOTF_SMPTE_ST2084;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==0);
 exact->timing.display_color_depth=COLOR_DEPTH_888;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 exact->timing.display_color_depth=COLOR_DEPTH_101010;
 exact->timing.pixel_encoding=PIXEL_ENCODING_RGB;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL);
 cs.stream=&wire;
 dc_stream_release(exact);
 state.base.hdr10plus_metadata=&state;
 assert(amdgpu_dm_hdr10_validate(&state)==-EINVAL);
 state.base.hdr10plus_metadata=NULL;
 c.base.display_info.edid_hdmi_ycbcr444_dc_modes=0;
 assert(amdgpu_dm_hdr10_validate(&state)==-EINVAL);
 c.base.display_info=defaults;

 state.hdr10_deep_color=AMDGPU_HDR10_444_12;
 state.base.max_requested_bpc=12;
 c.base.display_info.color_formats|=BIT(DRM_OUTPUT_COLOR_FORMAT_YCBCR444);
 c.base.display_info.bpc=12;
 c.base.display_info.edid_hdmi_ycbcr444_dc_modes=DRM_EDID_HDMI_DC_30;
 assert(amdgpu_dm_hdr10_validate(&state)==-EINVAL);
 c.base.display_info.edid_hdmi_ycbcr444_dc_modes|=DRM_EDID_HDMI_DC_36;
 assert(amdgpu_dm_hdr10_validate(&state)==0);
 tested_formats=0;
 exact=amdgpu_dm_create_validate_stream_for_sink(&c.base,&exact_mode,&state,NULL);
 assert(exact && tested_formats==BIT(PIXEL_ENCODING_YCBCR444));
 assert(exact->timing.display_color_depth==COLOR_DEPTH_121212 && exact->phy_pix_clk==445500);
 exact->hdr_static_metadata.valid=true;
 exact->hdr_static_metadata.sb[1]=HDMI_EOTF_SMPTE_ST2084;
 exact->preencoded_hdmi_ycc=true;
 exact->dither_option=DITHER_OPTION_DISABLE;
 fmt.format=DRM_FORMAT_ABGR16161616;
 cs.stream=exact;
 assert(amdgpu_dm_hdr10_atomic_check(&commit)==0);
 for (int i=0;i<4;i++) {
   struct drm_atomic_commit *state=&commit;
   struct drm_plane_state *plane_state=&ps;
   const struct drm_framebuffer *fb=ps.fb;
   struct {bool per_pixel_alpha;} info={true},*plane_info=&info;
   exact->preencoded_hdmi_ycc=i!=1;
   if (i==2) fmt.format=DRM_FORMAT_XRGB2101010;
   if (i==3) state=NULL;
   @@OPACITY@@
   assert(info.per_pixel_alpha==(i!=0));
   fmt.format=DRM_FORMAT_ABGR16161616;
 }
 #define BAD(field,bad,good) do { field=bad; assert(amdgpu_dm_hdr10_atomic_check(&commit)==-EINVAL); field=good; } while(0)
 BAD(fmt.format,DRM_FORMAT_XRGB2101010,DRM_FORMAT_ABGR16161616);
 BAD(cs.plane_mask,3,1);
 BAD(cs.gamma_lut,true,false);
 BAD(neutral,false,true);
 BAD(exact->dither_option,0,DITHER_OPTION_DISABLE);
 BAD(exact->preencoded_hdmi_ycc,false,true);
 BAD(exact->timing.display_color_depth,COLOR_DEPTH_101010,COLOR_DEPTH_121212);
 BAD(exact->timing.pixel_encoding,PIXEL_ENCODING_YCBCR422,PIXEL_ENCODING_YCBCR444);
 BAD(exact->timing.flags.DSC,true,false);
 BAD(state.base.max_requested_bpc,10,12);
 BAD(state.base.hdr10plus_metadata,&state,NULL);
 #undef BAD
 cs.stream=&wire;
 dc_stream_release(exact);
 exact_mode.clock=594000;
 assert(!amdgpu_dm_create_validate_stream_for_sink(&c.base,&exact_mode,&state,NULL));
 c.base.display_info=defaults;

 /* SDR opt-in must select an actual matching wide, deep HDMI transport.
  * Preserve all HDR10 cases above unchanged. */
 for(int i=0;i<16;++i) {
  struct drm_display_mode mode={.clock=297000,.also420=true};
  enum dc_pixel_encoding expected=PIXEL_ENCODING_RGB;
  bool valid=true;
  c.base.display_info=defaults; state=preferences;
  state.hdr10_deep_color=false; state.base.hdr_output_metadata=NULL;
  state.sdr_bt2020_deep_color=true;
  c.base.display_info.bpc=8; /* CTA RGB30 is more specific than base EDID. */
  tested_formats=0; reject_422=false; reject_420=false;
  downgrade_422=false; frl_to_tmds=false;
  link.connector_signal=SIGNAL_TYPE_HDMI_TYPE_A;
  if(i==1){ mode.clock=594000; valid=false; } /* Never substitute YCC for RGB. */
  if(i==2 || i==3 || i==4) {
   mode.clock=594000; state.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_YCC;
   expected=PIXEL_ENCODING_YCBCR422;
   if(i>=3){ reject_422=true; expected=PIXEL_ENCODING_YCBCR420; }
   if(i==4){ c.base.display_info.hdmi.y420_dc_modes=0; valid=false; }
  }
  if(i==5){ state.base.max_requested_bpc=8; valid=false; }
  if(i==6){ state.base.hdr_output_metadata=&blob; valid=false; }
  if(i==7){ state.base.hdr10plus_metadata=&state; valid=false; }
  if(i==8){ state.dv_standard=true; valid=false; }
  if(i==9){ state.lldv_format=3; valid=false; }
  if(i==10){ state.hdr10_deep_color=true; valid=false; }
  if(i==11){ mode.clock=594000; link.connector_signal=SIGNAL_TYPE_HDMI_FRL; }
  if(i==12){ c.base.display_info.edid_hdmi_rgb444_dc_modes=0; valid=false; }
  if(i==13){ state.sdr_bt2020_deep_color=false; state.base.max_requested_bpc=8; }
  if(i==14){ mode.clock=594000; state.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_YCC;
   downgrade_422=true; expected=PIXEL_ENCODING_YCBCR420; }
  if(i==15){ link.connector_signal=SIGNAL_TYPE_HDMI_FRL; frl_to_tmds=true;
   c.base.display_info.max_tmds_clock=300000; valid=false; }
  struct dc_stream_state *s=amdgpu_dm_create_validate_stream_for_sink(&c.base,&mode,&state,NULL);
  assert((s!=NULL)==valid);
  if(valid){
   assert(s->timing.pixel_encoding==expected);
   assert(s->timing.display_color_depth==(i==13?COLOR_DEPTH_888:COLOR_DEPTH_101010));
   dc_stream_release(s);
  }
  assert(live==0);
 }
 state=preferences; state.hdr10_deep_color=false; state.sdr_bt2020_deep_color=true;
 state.base.hdr_output_metadata=NULL;
 c.base.display_info=defaults; link.connector_signal=SIGNAL_TYPE_HDMI_TYPE_A;
 wire=(struct dc_stream_state){.signal=SIGNAL_TYPE_HDMI_TYPE_A,.link=&link,
   .timing={PIXEL_ENCODING_RGB,COLOR_DEPTH_101010,2970000},
   .output_color_space=COLOR_SPACE_2020_RGB_LIMITEDRANGE,.phy_pix_clk=371250};
 cs.stream=&wire;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==0);
 wire.phy_pix_clk=700000;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==-EINVAL);
 wire.phy_pix_clk=371250;
 wire.timing.display_color_depth=COLOR_DEPTH_888;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==-EINVAL);
 wire.timing.display_color_depth=COLOR_DEPTH_999;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==-EINVAL);
 wire.timing.display_color_depth=COLOR_DEPTH_101010;
 wire.timing.pixel_encoding=PIXEL_ENCODING_YCBCR422;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==-EINVAL);
 state.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_YCC;
 wire.output_color_space=COLOR_SPACE_2020_YCBCR_LIMITED;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==0);
 wire.output_color_space=COLOR_SPACE_SRGB;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==-EINVAL);
 wire.output_color_space=COLOR_SPACE_2020_YCBCR_LIMITED;
 wire.hdr_static_metadata.valid=true; wire.hdr_static_metadata.sb[1]=HDMI_EOTF_SMPTE_ST2084;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==-EINVAL);
 wire.hdr_static_metadata.sb[1]=HDMI_EOTF_TRADITIONAL_GAMMA_SDR;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==0);
 wire.out_transfer_func.tf=TRANSFER_FUNCTION_PQ;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==-EINVAL);
 wire.out_transfer_func.tf=TRANSFER_FUNCTION_HLG;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==-EINVAL);
 wire.out_transfer_func.tf=TRANSFER_FUNCTION_HLG12;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==-EINVAL);
 wire.out_transfer_func.tf=TRANSFER_FUNCTION_GAMMA22;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==-EINVAL); /* DC would emit BT.709 AVI. */
 wire.out_transfer_func.tf=TRANSFER_FUNCTION_SRGB;
 link.connector_signal=SIGNAL_TYPE_DISPLAY_PORT;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==-EINVAL);
 cs.active=false; cs.stream=NULL;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==0);
 state.base.crtc=NULL;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==0);
 state.sdr_bt2020_deep_color=false; cs.active=true;
 assert(amdgpu_dm_sdr_bt2020_atomic_check(&commit)==0);
}
'''.replace('@@SDR_MODE@@', sdr_mode).replace('@@HELPERS@@','\n'.join(helpers)).replace('@@SELECTOR@@',selector).replace('@@OPACITY@@',opacity)
        .replace('@@ADMISSION@@',admission).replace('@@DEPTH@@',depth).replace('@@PROBE@@',probe)
        .replace('@@DPMS@@', dpms))


    def test_amd_rechecks_sdr_guard_on_omitted_and_changed_connectors(self):
        root = Path(os.environ['CB1_KERNEL_SOURCE'])/'drivers/gpu/drm/amd/display/amdgpu_dm'
        dv = (root/'amdgpu_dm_dv.c').read_text()
        source = (root/'amdgpu_dm.c').read_text()
        connector = (root/'amdgpu_dm_connector.c').read_text()
        atomic = function(source, 'amdgpu_dm_atomic_check')
        cursor = atomic[atomic.index('if (state->legacy_cursor_update)'):].split('/* Check scaling', 1)[0]
        self.assertIn('amdgpu_dm_sdr_bt2020_atomic_check(state)', cursor)
        self.assertLess(cursor.index('amdgpu_dm_sdr_bt2020_atomic_check(state)'),
                        cursor.index('return 0;'))
        self.assertGreater(atomic.rindex('amdgpu_dm_sdr_bt2020_atomic_check(state)'),
                           atomic.index('status = dc_validate_global_state('))
        probe = function(connector, 'amdgpu_dm_connector_mode_valid')
        self.assertIn('probe_state.sdr_bt2020_deep_color = false;', probe)
        self.compile_run(r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
enum { DRM_MODE_CONNECTOR_HDMIA=1, DRM_MODE_CONNECTOR_DisplayPort };
struct drm_crtc { int unused; };
struct dc_stream_state { bool dv_standard; };
struct drm_crtc_state { unsigned connector_mask; struct dc_stream_state *stream; };
struct drm_connector_state { struct drm_crtc *crtc; };
struct dm_connector_state { struct drm_connector_state base;
 bool hdr10_deep_color, sdr_bt2020_deep_color, dv_standard; };
struct drm_connector { int connector_type; unsigned mask; struct drm_connector_state *state; };
struct drm_device { struct {int connection_mutex;} mode_config; struct drm_connector *live; };
struct drm_atomic_commit { struct drm_device *dev; void *acquire_ctx;
 struct drm_crtc *crtc; struct drm_crtc_state *cs; struct drm_connector *conn;
 struct drm_connector_state *old_con,*new_con; unsigned add_connectors,add_planes; };
struct drm_connector_list_iter { struct drm_device *dev; };
#define to_dm_crtc_state(p) (p)
#define to_dm_connector_state(p) ((struct dm_connector_state *)(p))
#define drm_connector_mask(p) ((p)->mask)
#define for_each_new_crtc_in_state(s,c,crs,i) \
 for((i)=0,(c)=(s)->crtc,(crs)=(s)->cs; (i)<1; ++(i))
#define drm_for_each_connector_iter(c,iter) \
 for((c)=(iter)->dev->live; (c); (c)=NULL)
#define for_each_oldnew_connector_in_state(s,c,o,n,i) \
 for((i)=0,(c)=(s)->conn,(o)=(s)->old_con,(n)=(s)->new_con; (i)<1 && (n); ++(i))
static int lock_error;
static int drm_modeset_lock(int *m,void *a)
{ (void)m; (void)a; return lock_error; }
static void drm_connector_list_iter_begin(struct drm_device *dev,struct drm_connector_list_iter *i)
{ i->dev=dev; }
static void drm_connector_list_iter_end(struct drm_connector_list_iter *i)
{ (void)i; }
static bool amdgpu_dm_dv_transport(const struct dm_connector_state *s)
{ return s->dv_standard; }
static int drm_atomic_add_affected_connectors(struct drm_atomic_commit *s,struct drm_crtc *c)
{ (void)c; ++s->add_connectors; return 0; }
static int drm_atomic_add_affected_planes(struct drm_atomic_commit *s,struct drm_crtc *c)
{ (void)c; ++s->add_planes; return 0; }
@@FUNCTION@@
int main(void)
{
 struct drm_crtc crtc={0};
 struct drm_crtc_state cs={.connector_mask=1};
 struct dm_connector_state current={.base={&crtc}}, next=current;
 struct drm_connector connector={DRM_MODE_CONNECTOR_HDMIA,1,&current.base};
 struct drm_device dev={.live=&connector};
 struct drm_atomic_commit state={.dev=&dev,.crtc=&crtc,.cs=&cs,.conn=&connector};
 /* Regular unguarded updates don't enlarge the atomic state. */
 assert(!amdgpu_dm_dv_add_affected(&state) && !state.add_connectors);
 /* Legacy cursor/plane update, connector omitted by userspace. */
 current.sdr_bt2020_deep_color=true;
 assert(!amdgpu_dm_dv_add_affected(&state) && state.add_connectors==1 && !state.add_planes);
 state.add_connectors=0;
 /* Entry through new state. */
 current.sdr_bt2020_deep_color=false; next.sdr_bt2020_deep_color=true;
 state.old_con=&current.base; state.new_con=&next.base;
 assert(!amdgpu_dm_dv_add_affected(&state) && state.add_connectors==1 && !state.add_planes);
 state.add_connectors=0;
 /* Exit/detach: only the old state still names this CRTC and guard. */
 current.sdr_bt2020_deep_color=true; next.sdr_bt2020_deep_color=false;
 next.base.crtc=NULL; cs.connector_mask=0;
 assert(!amdgpu_dm_dv_add_affected(&state) && state.add_connectors==1 && !state.add_planes);
 state.add_connectors=0;
 /* Keep the original HDR10 and DV affected-state behavior. */
 current.sdr_bt2020_deep_color=false; current.hdr10_deep_color=true;
 cs.connector_mask=1; state.new_con=NULL;
 assert(!amdgpu_dm_dv_add_affected(&state) && state.add_connectors==1 && !state.add_planes);
 connector.connector_type=DRM_MODE_CONNECTOR_DisplayPort; state.add_connectors=0;
 assert(!amdgpu_dm_dv_add_affected(&state) && state.add_connectors==1);
 connector.connector_type=DRM_MODE_CONNECTOR_HDMIA;
 current.hdr10_deep_color=false; state.add_connectors=0;
 struct dc_stream_state stream={true}; cs.stream=&stream;
 assert(!amdgpu_dm_dv_add_affected(&state) && state.add_connectors==1 && state.add_planes==1);
 lock_error=-22; assert(amdgpu_dm_dv_add_affected(&state)==-22);
}
'''.replace('@@FUNCTION@@', function(dv, 'amdgpu_dm_dv_add_affected')))


    def test_intel_native_rgb_then_420_obeys_edid_depth_and_link_limits(self):
        root = Path(os.environ['CB1_KERNEL_SOURCE'])/'drivers/gpu/drm/i915/display'
        source = (root/'intel_hdmi.c').read_text()
        policy = (root/'intel_dvbridge_hdr_policy.h').read_text()
        names = ('intel_hdmi_has_gmp_hdr', 'intel_hdmi_has_hdr_metadata',
                 'intel_hdmi_tmds_clock', 'intel_hdmi_source_bpc_possible',
                 'intel_hdmi_sink_bpc_possible', 'intel_hdmi_sink_format_valid',
                 'intel_hdmi_compute_bpc', 'intel_hdmi_compute_clock',
                 'intel_hdmi_output_format', 'intel_hdmi_compute_output_format',
                 'intel_dvbridge_hdr_deep_requested', 'intel_hdmi_compute_hdr10_444',
                 'intel_hdr10_packed_metadata', 'intel_hdmi_compute_packed_hdr10',
                 'intel_hdmi_compute_formats')
        properties = function(source, 'intel_hdmi_add_properties')
        hdr = properties.index('static const struct drm_prop_enum_list hdr10[]')
        start = properties.rindex('\n\tif (', 0, hdr)
        end = properties.rindex('\n\tif (', hdr, properties.index('sdr_hdmi_format_property'))
        hdr_properties = properties[start:end]
        config = function(source, 'intel_hdmi_compute_config')
        transport = next(line for line in config.splitlines() if 'lldv =' in line)
        admission = config.split('/* This opt-in', 1)[1].split('pipe_config->has_audio', 1)[0]
        admission = ('/* This opt-in' + admission).rsplit('\n\t}',1)[0]
        final_guard = config.split('ret = intel_hdmi_compute_formats(', 1)[1].replace('\n\t\t', '\n\t')
        final_guard = '\tret = intel_hdmi_compute_formats(' + final_guard.split('\n\tif (ret) {', 1)[0]
        code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#define EINVAL 22
#define BIT(n) (1U << (n))
#define min(a,b) ((a)<(b)?(a):(b))
#define max(a,b) ((a)>(b)?(a):(b))
#define DIV_ROUND_CLOSEST(a,b) (((a)+(b)/2)/(b))
typedef unsigned char u8;
#define DISPLAY_VER(d) ((d)->version)
#define HAS_GMCH(d) (false)
#define MISSING_CASE(x) ((void)(x))
#define drm_dbg_kms(d,...) ((void)(d))
#define drm_info(...) ((void)0)
#define __ratelimit(p) ((void)(p),false)
enum intel_output_format { INTEL_OUTPUT_FORMAT_RGB, INTEL_OUTPUT_FORMAT_YCBCR420, INTEL_OUTPUT_FORMAT_YCBCR444 };
enum drm_mode_status { MODE_OK, MODE_NO_420, MODE_BAD };
enum { DRM_OUTPUT_COLOR_FORMAT_YCBCR422=0, DRM_OUTPUT_COLOR_FORMAT_YCBCR444=1, DRM_MODE_FLAG_DBLCLK=1, DRM_MODE_COLORIMETRY_BT2020_RGB=1, DRM_MODE_COLORIMETRY_BT2020_YCC=2,
 HDMI_EOTF_SMPTE_ST2084=2, DRM_EDID_YCBCR420_DC_30=1, DRM_EDID_YCBCR420_DC_36=2,
 DRM_MODE_FLAG_INTERLACE=2, DRM_MODE_FLAG_3D_MASK=4, DRM_EDID_HDMI_DC_30=1, DRM_EDID_HDMI_DC_36=2 };
struct hdr_output_metadata { int metadata_type; struct {int metadata_type,eotf;} hdmi_metadata_type1; };
struct drm_property_blob { size_t length; void *data; };
struct drm_hdmi_info {unsigned y420_dc_modes;};
struct drm_display_info {struct drm_hdmi_info hdmi;unsigned edid_hdmi_rgb444_dc_modes,edid_hdmi_ycbcr444_dc_modes,color_formats;
 int max_tmds_clock;bool also420,only420,has_hdmi_infoframe;};
struct drm_connector {struct drm_display_info display_info;bool ycbcr_420_allowed;};
struct intel_connector {struct drm_connector base;int dv_log_limit,dv_hdr10_property;};
struct drm_connector_state {struct drm_connector *connector;unsigned max_requested_bpc;int colorspace;
 struct drm_property_blob *hdr_output_metadata;void *hdr10plus_metadata;};
struct intel_digital_connector_state {struct drm_connector_state base;unsigned dv_hdr10_deep_color;bool dv_lab_standard;unsigned lldv_format;};
struct drm_display_mode {int crtc_clock,flags,crtc_hblank_start,crtc_hblank_end,hdisplay;};
#define drm_err(...) ((void)0)
struct intel_display {int version;void *drm;struct{bool skylake,kabylake;}platform;};
struct intel_encoder {int limit;struct intel_connector *connector;};
struct intel_crtc_state {struct {struct drm_display_mode adjusted_mode;} hw;
 int pipe_bpp,port_clock;enum intel_output_format sink_format,output_format;bool has_hdmi_sink,native_hdmi_ycc,hdmi_xv36,dither_force_disable,cloned;
 struct intel_connector *connector;};
static struct intel_display display_state={.version=12};
#define to_intel_display(p) ((void)(p),&display_state)
#define to_intel_connector(p) ((struct intel_connector *)(p))
#define to_intel_digital_connector_state(p) ((struct intel_digital_connector_state *)(p))
#define enc_to_intel_hdmi(p) (p)
static bool native_port=true;
#define intel_dv_lab_native_hdmi(...) native_port
#define intel_hdmi_is_cloned(p) ((p)->cloned)
#define drm_match_cea_mode(m) ((m)->crtc_clock==297000 || (m)->crtc_clock==296703)
struct drm_prop_enum_list {int value;const char *name;};
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define drm_property_create_enum(d,flags,key,values,n) check_formats(values,n)
#define drm_object_attach_property(obj,prop,initial) assert((prop) && !(initial))
static int check_formats(const struct drm_prop_enum_list *formats, int count) {
 const int values[]={0,1,2,3,5};
 assert(count<=5);
 for(int i=0;i<count;++i) assert(formats[i].value==values[i]);
 return count;
}
#define min_t(t,a,b) min(a,b)
static bool drm_mode_is_420_also(const struct drm_display_info *i,const struct drm_display_mode *m)
{(void)m;return i->also420;}
static bool drm_mode_is_420_only(const struct drm_display_info *i,const struct drm_display_mode *m)
{(void)m;return i->only420;}
static bool drm_mode_is_420(const struct drm_display_info *i,const struct drm_display_mode *m)
{return drm_mode_is_420_also(i,m)||drm_mode_is_420_only(i,m);}
static enum drm_mode_status hdmi_port_clock_valid(struct intel_encoder *e,int clock,bool strict,bool hdmi)
{(void)hdmi;return clock<=e->limit && (!strict || clock<=e->connector->base.display_info.max_tmds_clock)?MODE_OK:MODE_BAD;}
static bool hdmi_bpc_possible(const struct intel_crtc_state *s,int bpc);
@@FUNCTIONS@@
static bool intel_hdmi_bpc_possible(const struct intel_crtc_state *s,int bpc,bool hdmi)
{return intel_hdmi_sink_bpc_possible(&s->connector->base,bpc,hdmi,s->sink_format);}
#define intel_hdmi_is_ycbcr420(s) ((s)->output_format==INTEL_OUTPUT_FORMAT_YCBCR420)
@@BPC@@
static int hdr10_formats(struct intel_display *display, struct intel_connector *connector) {
 connector->dv_hdr10_property=0;
 @@HDR_PROPERTIES@@
 return connector->dv_hdr10_property;
}
static int native_config(struct intel_encoder *encoder,struct intel_crtc_state *pipe_config,
 const struct drm_connector_state *conn_state) {
 struct intel_display *display=&display_state;
 struct intel_connector *connector=encoder->connector;
 int ret;
 @@TRANSPORT@@
 @@ADMISSION@@
 @@FINAL_GUARD@@
 return ret;
}
int main(void) {
 struct intel_connector connector={.base={.display_info={.hdmi={1},.edid_hdmi_rgb444_dc_modes=1,
   .max_tmds_clock=600000,.also420=true},.ycbcr_420_allowed=true}};
 struct hdr_output_metadata hdr={0,{0,HDMI_EOTF_SMPTE_ST2084}};
 struct drm_property_blob blob={sizeof(hdr),&hdr};
 struct intel_digital_connector_state state={.base={&connector.base,10,DRM_MODE_COLORIMETRY_BT2020_RGB,&blob},
   .dv_hdr10_deep_color=true};
 struct intel_encoder encoder={600000,&connector};
 // Legacy HDMI has a 300 MHz TMDS budget. Keep Auto but only add packed 422.
 const struct {int version;bool skl,kbl;int count;} platforms[]={
   {8,false,false,0},{9,false,false,0},{9,true,false,3},{9,false,true,3},
   {10,false,false,3},{11,false,false,4},{12,false,false,4},{13,false,false,5}};
 for(size_t i=0;i<ARRAY_SIZE(platforms);++i) {
  display_state.version=platforms[i].version;
  display_state.platform.skylake=platforms[i].skl;
  display_state.platform.kabylake=platforms[i].kbl;
  assert(hdr10_formats(&display_state,&connector)==platforms[i].count);
  for(int scenario=0;scenario<9;++scenario) {
   struct intel_connector saved=connector;
   struct intel_digital_connector_state want=state;
   struct intel_crtc_state pipe={.hw={.adjusted_mode={.crtc_clock=297000,.hdisplay=3840}},
      .pipe_bpp=24,.has_hdmi_sink=true,.connector=&connector};
   struct drm_display_info *sink=&connector.base.display_info;
   sink->has_hdmi_infoframe=true;
   sink->color_formats=BIT(DRM_OUTPUT_COLOR_FORMAT_YCBCR422);
   sink->max_tmds_clock=300000;
   want.dv_hdr10_deep_color=2;
   want.base.max_requested_bpc=8;
   want.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_YCC;
   if(scenario==1)pipe.hw.adjusted_mode.crtc_clock=296703;
   if(scenario==2)sink->max_tmds_clock=270000;
   if(scenario==3)sink->color_formats=0;
   if(scenario==4)pipe.cloned=true;
   if(scenario==5)pipe.hw.adjusted_mode.crtc_clock=297100;
   if(scenario==6)pipe.hw.adjusted_mode.flags=DRM_MODE_FLAG_INTERLACE;
   if(scenario==7)want.base.hdr10plus_metadata=&blob;
   native_port=scenario!=8;
   int ret=intel_hdmi_compute_packed_hdr10(&encoder,&pipe,&want.base);
   assert((ret==0)==(platforms[i].count>=3 && scenario<2));
   if(!ret)assert(pipe.pipe_bpp==24 && pipe.dither_force_disable);
   connector=saved;
  }
 }
 native_port=true;
 display_state.version=12;
 for(int scenario=0;scenario<9;++scenario) {
  struct intel_connector saved=connector;
  struct intel_digital_connector_state want=state;
  struct intel_crtc_state pipe={.hw={.adjusted_mode={297000,0}},.pipe_bpp=30,
     .has_hdmi_sink=true,.connector=&connector};
  struct drm_display_info *sink=&connector.base.display_info;
  sink->has_hdmi_infoframe=true;
  sink->color_formats=BIT(DRM_OUTPUT_COLOR_FORMAT_YCBCR444);
  sink->edid_hdmi_ycbcr444_dc_modes=DRM_EDID_HDMI_DC_30;
  want.dv_hdr10_deep_color=3;
  want.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_YCC;
  if(scenario==1)pipe.hw.adjusted_mode.crtc_clock=296703;
  if(scenario==2)pipe.hw.adjusted_mode.crtc_clock=594000;
  if(scenario==3)sink->only420=true;
  if(scenario==4)sink->edid_hdmi_ycbcr444_dc_modes=0;
  if(scenario==5)pipe.pipe_bpp=24;
  if(scenario==6)want.base.hdr10plus_metadata=&blob;
  if(scenario==7)want.base.max_requested_bpc=8;
  if(scenario==8)want.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_RGB;
  int ret=intel_hdmi_compute_hdr10_444(&encoder,&pipe,&want.base);
  assert((ret==0)==(scenario<2));
  if(!ret)assert(pipe.output_format==INTEL_OUTPUT_FORMAT_YCBCR444 && pipe.pipe_bpp==30);
  connector=saved;
 }
 for(int scenario=0;scenario<16;++scenario) {
  display_state.version=scenario==15?12:13;
  struct intel_connector saved=connector;
  struct intel_digital_connector_state want=state;
  struct intel_crtc_state pipe={.hw={.adjusted_mode={297000,0}},.pipe_bpp=36,
     .has_hdmi_sink=true,.connector=&connector};
  struct drm_display_info *sink=&connector.base.display_info;
  sink->has_hdmi_infoframe=true;
  sink->color_formats=BIT(DRM_OUTPUT_COLOR_FORMAT_YCBCR444);
  sink->edid_hdmi_ycbcr444_dc_modes=DRM_EDID_HDMI_DC_36;
  sink->edid_hdmi_rgb444_dc_modes|=DRM_EDID_HDMI_DC_36;
  want.base.max_requested_bpc=12;
  want.dv_hdr10_deep_color=5;pipe.hdmi_xv36=true;
  want.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_YCC;
  if(scenario==1)pipe.hw.adjusted_mode.crtc_clock=296703;
  if(scenario==2)pipe.hw.adjusted_mode.crtc_clock=594000;
  if(scenario==3)sink->only420=true;
  if(scenario==4)sink->edid_hdmi_ycbcr444_dc_modes=0;
  if(scenario==5)pipe.pipe_bpp=24;
  if(scenario==6)want.base.hdr10plus_metadata=&blob;
  if(scenario==7)want.base.max_requested_bpc=8;
  if(scenario==8)want.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_RGB;
  if(scenario==9)pipe.pipe_bpp=30;
  if(scenario==10)sink->edid_hdmi_ycbcr444_dc_modes=DRM_EDID_HDMI_DC_30;
  if(scenario==11)want.base.max_requested_bpc=10;
  if(scenario==12)sink->max_tmds_clock=340000;
  if(scenario==13)want.lldv_format=2;
  if(scenario==14)want.base.hdr_output_metadata=NULL;
  int ret=intel_hdmi_compute_hdr10_444(&encoder,&pipe,&want.base);
  assert((ret==0)==(scenario<2));
  if(!ret)assert(pipe.output_format==INTEL_OUTPUT_FORMAT_YCBCR444 && pipe.pipe_bpp==36 && pipe.port_clock==DIV_ROUND_CLOSEST(pipe.hw.adjusted_mode.crtc_clock*3,2));
  connector=saved;
 }
 display_state.version=12;
 for(int scenario=0;scenario<31;++scenario) {
  struct intel_connector saved_connector=connector;
  struct intel_digital_connector_state saved_state=state;
  struct intel_crtc_state stream={.hw={.adjusted_mode={594000,0}},.pipe_bpp=30,
    .has_hdmi_sink=true,.connector=&connector};
  int want_result=0;enum intel_output_format want_format=INTEL_OUTPUT_FORMAT_YCBCR420;
  int want_bpp=30;
  if(scenario==1) {stream.hw.adjusted_mode.crtc_clock=297000;want_format=INTEL_OUTPUT_FORMAT_RGB;}
  if(scenario==2) {state.dv_hdr10_deep_color=false;want_format=INTEL_OUTPUT_FORMAT_RGB;want_bpp=24;}
  if(scenario==3) {state.dv_lab_standard=true;want_result=-EINVAL;}
  if(scenario==4) {connector.base.display_info.hdmi.y420_dc_modes=0;want_result=-EINVAL;}
  if(scenario==5) {connector.base.display_info.also420=false;want_result=-EINVAL;}
  if(scenario==6) {connector.base.ycbcr_420_allowed=false;want_result=-EINVAL;}
  if(scenario==7) {connector.base.display_info.max_tmds_clock=340000;want_result=-EINVAL;}
  if(scenario==8) {encoder.limit=340000;want_result=-EINVAL;}
  if(scenario==9) {connector.base.display_info.only420=true;connector.base.display_info.also420=false;}
  if(scenario==10) {connector.base.display_info.only420=true;connector.base.display_info.hdmi.y420_dc_modes=0;want_result=-EINVAL;}
  if(scenario==11) {state.base.hdr_output_metadata=NULL;want_result=-EINVAL;}
  if(scenario==12) {state.base.max_requested_bpc=8;want_result=-EINVAL;}
  if(scenario==13) {stream.pipe_bpp=24;want_result=-EINVAL;}
  if(scenario==14) {display_state.version=11;}
  if(scenario==15) {state.dv_hdr10_deep_color=false;state.dv_lab_standard=true;want_format=INTEL_OUTPUT_FORMAT_RGB;want_bpp=24;}
  if(scenario==16) {hdr.hdmi_metadata_type1.eotf=1;want_result=-EINVAL;}
  if(scenario==17) {display_state.version=10;want_result=-EINVAL;}
  if(scenario==18) {display_state.version=9;want_result=-EINVAL;}
  if(scenario>=19 && scenario<=23) {
   display_state.version=10;state.base.max_requested_bpc=12;stream.pipe_bpp=36;
   connector.base.display_info.edid_hdmi_rgb444_dc_modes=DRM_EDID_HDMI_DC_36;
   connector.base.display_info.hdmi.y420_dc_modes=DRM_EDID_YCBCR420_DC_36;
   want_bpp=36;
  }
  if(scenario==20) {stream.hw.adjusted_mode.crtc_clock=297000;want_format=INTEL_OUTPUT_FORMAT_RGB;}
  if(scenario==21) {connector.base.display_info.hdmi.y420_dc_modes=0;want_result=-EINVAL;}
  if(scenario==22) {connector.base.display_info.max_tmds_clock=400000;want_result=-EINVAL;}
  if(scenario==23) {display_state.version=9;want_result=-EINVAL;}
  if(scenario>=24 && scenario<=25) {state.dv_hdr10_deep_color=false;state.base.hdr10plus_metadata=&state;}
  if(scenario==25) {display_state.version=10;state.base.max_requested_bpc=12;stream.pipe_bpp=36;
   connector.base.display_info.hdmi.y420_dc_modes=DRM_EDID_YCBCR420_DC_36;want_bpp=36;}
  if(scenario>=26 && scenario<=29){
   display_state.version=9;display_state.platform.kabylake=true;state.base.max_requested_bpc=12;
   stream.pipe_bpp=36;stream.hw.adjusted_mode.crtc_clock=148500;encoder.limit=300000;
   connector.base.display_info.max_tmds_clock=300000;
   connector.base.display_info.edid_hdmi_rgb444_dc_modes=DRM_EDID_HDMI_DC_36;
   want_format=INTEL_OUTPUT_FORMAT_RGB;want_bpp=36;
  }
  if(scenario==27){state.base.max_requested_bpc=10;want_result=-EINVAL;}
  if(scenario==28){connector.base.display_info.edid_hdmi_rgb444_dc_modes=0;want_result=-EINVAL;}
  if(scenario==29){stream.hw.adjusted_mode.crtc_clock=297000;
   connector.base.display_info.also420=false;want_result=-EINVAL;}
  if(scenario==30){
   state.lldv_format=1;state.dv_hdr10_deep_color=false;state.base.hdr_output_metadata=NULL;
   state.base.max_requested_bpc=8;connector.base.display_info.also420=false;
   connector.base.display_info.max_tmds_clock=340000;want_result=-EINVAL;
  }
  int clock=stream.hw.adjusted_mode.crtc_clock;
  int result=native_config(&encoder,&stream,&state.base);
  if(result!=want_result) return 20+scenario;
  if(!result && (stream.sink_format!=want_format || stream.pipe_bpp!=want_bpp)) return 50+scenario;
  if(!result) assert(stream.native_hdmi_ycc==(want_format==INTEL_OUTPUT_FORMAT_YCBCR420 &&
      state.dv_hdr10_deep_color==1 && !state.base.hdr10plus_metadata));
  assert(stream.hw.adjusted_mode.crtc_clock==clock);
  connector=saved_connector;state=saved_state;encoder.limit=600000;display_state.version=12;
  display_state.platform.kabylake=false;
  hdr.hdmi_metadata_type1.eotf=HDMI_EOTF_SMPTE_ST2084;
 }
}
'''
        functions = [function(policy, 'intel_dvbridge_hdr_retry_420')]
        functions.extend(function(source, name) for name in names)
        code = code.replace('struct intel_hdmi *intel_hdmi =', 'struct intel_encoder *intel_hdmi =')
        functions = [f.replace('struct intel_hdmi *intel_hdmi =',
                               'struct intel_encoder *intel_hdmi =') for f in functions]
        code=code.replace('@@BPC@@',function(source,'hdmi_bpc_possible'))
        self.compile_run(code.replace('@@FUNCTIONS@@', '\n'.join(functions))
                         .replace('@@HDR_PROPERTIES@@', hdr_properties)
                         .replace('@@TRANSPORT@@', transport)
                         .replace('@@ADMISSION@@', admission)
                         .replace('@@FINAL_GUARD@@', final_guard))

    def test_xv36_plane_preserves_codes_or_refuses_the_commit(self):
        root = Path(os.environ['CB1_KERNEL_SOURCE'])/'drivers/gpu/drm/i915/display'
        plane = (root/'skl_universal_plane.c').read_text()
        start = plane.index('if (crtc_state->hdmi_xv36) {')
        check = plane[start:plane.index('\n\t}', start)+3]
        crtc = (root/'intel_display.c').read_text()
        start = crtc.index('if (crtc_state->hdmi_xv36 && crtc_state->hw.active')
        validate = crtc[start:crtc.index('ret = intel_color_check', start)]
        self.compile_run(r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#define DRM_FORMAT_XVYU12_16161616 10
#define PLANE_COLOR_PLANE_GAMMA_DISABLE 1
#define PLANE_COLOR_YUV_RANGE_CORRECTION_DISABLE 2
#define PLANE_CURSOR 7
#define BIT(n) (1u<<(n))
#define INTEL_OUTPUT_FORMAT_YCBCR444 3
#define icl_is_hdr_plane(d,id) ((id)<2)
#define is_power_of_2(n) ((n) && !((n)&((n)-1)))
struct rect {int w,h;};
#define drm_rect_width(r) ((r)->w)
#define drm_rect_height(r) ((r)->h)
#define drm_rect_equals(a,b) ((a)->w==(b)->w && (a)->h==(b)->h)
static int run(int i) {
 struct fmt {int format;} fmt={i==1?0:10};
 struct fb {struct fmt*format;} frame={&fmt}, *fb=&frame;
 struct plane {int id;} hw={i==2?3:0},*plane=&hw;
 struct state {
   struct {int color_pipeline;struct rect dst,src;}uapi;
   struct {int alpha;}hw;
   int force_black,color_ctl;
 } state={{i==3,{3840,2160},{3840<<16,2160<<16}},{i==4?0:65535},i==5,31},*plane_state=&state;
 struct crtc {
  bool hdmi_xv36;
  struct rect pipe_src;
  struct {bool active,ctm,degamma_lut,gamma_lut;}hw;
  unsigned active_planes;
  int output_format,pipe_bpp,dither;
  struct {bool enabled;}pch_pfit;
 } crtc={i!=18,{3840,2160},{true,i==9,i==10,i==11},1,i==12?0:3,i==13?30:36,i==14,{i==15}},*crtc_state=&crtc;
 if(i==6)state.uapi.dst.w--;
 if(i==7)state.uapi.src.h--;
 if(i==8)crtc.active_planes=3;
 if(i==16)crtc.active_planes=BIT(PLANE_CURSOR);
 if(i==17)crtc.active_planes=0;
 if(i==18)fmt.format=0;
 if(i==19)state.uapi.src.w--;
 @PLANE@
 @VALIDATE@
 return state.color_ctl;
}
int main(void){
 assert(run(0)==3);
 for(int i=1;i<=19;i++)
   assert(run(i)==(i==18?31:-EINVAL));
}
""".replace('@PLANE@',check).replace('@VALIDATE@',validate))

    def test_intel_packed_hdr_checks_the_carrier_separately_from_link_bpc(self):
        root = Path(os.environ['CB1_KERNEL_SOURCE'])/'drivers/gpu/drm/i915/display'
        check = function((root/'intel_hdmi.c').read_text(), 'intel_hdr10_packed_metadata')
        self.compile_run(r"""
#include <assert.h>
#include <stdbool.h>
#define DRM_MODE_COLORIMETRY_BT2020_YCC 9
#define HDMI_EOTF_SMPTE_ST2084 2
struct hdr_output_metadata {
  unsigned metadata_type;
  struct { unsigned metadata_type, eotf; } hdmi_metadata_type1;
};
struct blob { unsigned length; void *data; };
struct drm_connector_state {
  unsigned max_requested_bpc, colorspace;
  void *hdr10plus_metadata;
  struct blob *hdr_output_metadata;
};
@@FUNCTION@@
int main(void) {
  struct hdr_output_metadata hdr = {0, {0, 2}};
  struct blob meta = {sizeof hdr, &hdr};
  struct drm_connector_state s = {8, DRM_MODE_COLORIMETRY_BT2020_YCC, 0, &meta};
  assert(intel_hdr10_packed_metadata(&s));
  s.max_requested_bpc = 12; assert(!intel_hdr10_packed_metadata(&s));
  s.max_requested_bpc = 8; s.hdr10plus_metadata = &meta; assert(!intel_hdr10_packed_metadata(&s));
  s.hdr10plus_metadata = 0; hdr.hdmi_metadata_type1.eotf = 0; assert(!intel_hdr10_packed_metadata(&s));
  hdr.hdmi_metadata_type1.eotf = 2; s.colorspace = 0; assert(!intel_hdr10_packed_metadata(&s));
  s.colorspace = DRM_MODE_COLORIMETRY_BT2020_YCC; meta.length = 1; assert(!intel_hdr10_packed_metadata(&s));
}
""".replace('@@FUNCTION@@', check))


if __name__ == '__main__':
    unittest.main()
