"""Exercise the R580 DRM adapter lifecycle with a small DRM boundary double."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from test_hdr10_transport import function


class PascalConnector(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('CB1_PASCAL_SOURCE'), 'requires patched pinned R580 sources')
    def test_blob_ownership_and_failed_restore_are_not_lost(self):
        root = Path(os.environ['CB1_PASCAL_SOURCE'])/'kernel-open/nvidia-drm'
        header = (root/'nvidia-drm-connector.h').read_text()
        struct = re.search(r'struct nv_cb1_connector_state \{.*?^};', header, re.S|re.M).group()
        source = (root/'nvidia-drm-connector.c').read_text()
        helpers='\n'.join(function(source,name) for name in
                          ('nv_drm_connector_hdmi_properties','nv_drm_connector_dual_tmds'))
        start = source.index('static struct nv_cb1_connector_state *nv_cb1_state')
        end = source.index('static struct drm_connector_funcs nv_connector_funcs', start)
        code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <errno.h>
#include "nvkms-dv-vsif.h"
#include "nvkms-cb1-vsif.h"
#define DRM_MODE_CONNECTOR_HDMIA 11
#define KERNEL_VERSION(a,b,c) (((a)<<16)|((b)<<8)|(c))
#define LINUX_VERSION_CODE KERNEL_VERSION(7,KERNEL_MINOR,0)
#define ERR_PTR(error) ((void *)(intptr_t)(error))
#define connector_status_connected 1
#define NVKMS_CONNECTOR_TYPE_HDMI 2
#define NVKMS_CONNECTOR_TYPE_DP 3
#define NVKMS_CONNECTOR_SIGNAL_FORMAT_TMDS 2
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
struct drm_property {int id;};
struct drm_property_blob {struct {unsigned id;} base; unsigned length; int refs; NvU8 data[27];};
struct nv_drm_device {struct drm_property *cb1_vsif_property,*cb1_bpc_property,*cb1_dither_property;
 struct drm_property *cb1_output_bpc_property,*cb1_output_state_property,*cb1_hdr10plus_status_property,*cb1_deep_color_property,
 *cb1_native_tmds_property,*cb1_lldv_format_property,*cb1_sdr_hdmi_format_property,
 *cb1_native_lldv_422_property,*cb1_native_lldv_active_property;void*pDevice;};
struct drm_crtc {struct {int active;}*state;unsigned head;};
struct drm_encoder {unsigned hDisplay;int signal_format;};
#define nv_drm_encoder drm_encoder
#define to_nv_crtc(x) (x)
#define to_nv_encoder(x) (x)
static unsigned query(void*d,unsigned display,unsigned head){(void)d;(void)display;(void)head;return 0;}
typedef unsigned NvU32;
struct commit {int hw_done;};
static bool completion_done(int *p) {return *p;}
static struct {unsigned(*getCurrentOutputState)(void*,unsigned,unsigned);
 unsigned(*getCurrentOutputBpc)(void*,unsigned,unsigned);
 unsigned(*getHdr10plusStatus)(void*,unsigned,unsigned);
 NvBool(*getNativeLldv422)(void*,unsigned,unsigned,NvBool*);}api={query,query,query,NULL},*nvKms=&api;
struct drm_connector;
struct drm_connector_state {struct drm_connector *connector; unsigned max_requested_bpc,max_bpc;
 struct commit*commit;struct drm_crtc*crtc;struct drm_encoder*best_encoder;};
struct drm_connector {struct drm_connector_state *state; struct nv_drm_device *dev;int status;
 int type,internal,connector_type;char dpAddress[8];struct drm_encoder*nv_detected_encoder;};
#define nv_drm_connector drm_connector
#define to_nv_connector(c) (c)
static bool alloc_fail;
static struct drm_property_blob blob={{91},27,1,{}};
static void *nv_drm_calloc(size_t n,size_t s){return alloc_fail?NULL:calloc(n,s);}
static void nv_drm_free(void *p){free(p);}
static struct nv_drm_device *to_nv_device(struct nv_drm_device *d){return d;}
/* Linux drm_property_blob_get requires a valid blob. */
static struct drm_property_blob *drm_property_blob_get(struct drm_property_blob *b)
{
    assert(b);
    b->refs++;
    return b;
}
static void drm_property_blob_put(struct drm_property_blob *b){if(b){assert(b->refs>0);b->refs--;}}
static struct drm_property_blob *drm_property_lookup_blob(struct nv_drm_device *d,uint64_t id){(void)d;return id==91?drm_property_blob_get(&blob):NULL;}
static void __drm_atomic_helper_connector_destroy_state(struct drm_connector_state *s){(void)s;}
#if KERNEL_MINOR >= 4
static void __drm_atomic_helper_connector_state_init(struct drm_connector_state *s,struct drm_connector *c){s->connector=c;}
#else
static void __drm_atomic_helper_connector_reset(struct drm_connector *c,struct drm_connector_state *s){c->state=s;s->connector=c;}
#endif
static void __drm_atomic_helper_connector_duplicate_state(struct drm_connector *c,struct drm_connector_state *s){*s=*c->state;}
'''+helpers+'\n'+struct+'\n'+source[start:end]+r'''
#if KERNEL_MINOR >= 4
static void reset_connector(struct drm_connector *c){
 if(c->state) nv_cb1_destroy_state(c,c->state);
 c->state=nv_cb1_create_state(c);
 if(alloc_fail){assert(c->state==ERR_PTR(-ENOMEM));c->state=NULL;}
}
#else
#define reset_connector nv_cb1_reset
#endif
int main(void){
 struct drm_property vsif={1},bpc={2},dither={3},other={4},deep={5},depth={6},status={7},tmds={8},lldv={9},sdr={10};
 struct nv_drm_device d={.cb1_vsif_property=&vsif,.cb1_bpc_property=&bpc,.cb1_dither_property=&dither,
 .cb1_deep_color_property=&deep,.cb1_output_bpc_property=&depth,.cb1_hdr10plus_status_property=&status,
 .cb1_native_tmds_property=&tmds,.cb1_lldv_format_property=&lldv,.cb1_sdr_hdmi_format_property=&sdr};
 struct drm_connector c={.dev=&d,.status=1};
 uint64_t value;
 reset_connector(&c);assert(c.state && c.state->max_requested_bpc==12);
 /* fbdev can duplicate the initial connector state before Kodi sets a VSIF. */
 struct drm_connector_state *boot_copy=nv_cb1_duplicate_state(&c);
 assert(boot_copy && !nv_cb1_state(boot_copy)->vsif && blob.refs==1);
 nv_cb1_destroy_state(&c,boot_copy);
 struct drm_encoder encoder={9,2};c.type=3;c.nv_detected_encoder=&encoder;
 assert(nv_cb1_get_property(&c,c.state,&tmds,&value)==0 && value==1);
 assert(nv_cb1_set_property(&c,c.state,&tmds,0)==-EINVAL);
 c.status=0;assert(nv_cb1_get_property(&c,c.state,&tmds,&value)==0 && value==0);c.status=1;
 assert(nv_cb1_get_property(&c,c.state,&lldv,&value)==0 && value==0);
 assert(nv_cb1_set_property(&c,c.state,&sdr,NV_CB1_SDR_YCBCR444_10)==-EINVAL);
 c.connector_type=DRM_MODE_CONNECTOR_HDMIA;
 assert(nv_cb1_set_property(&c,c.state,&sdr,NV_CB1_SDR_LIMITED_RGB8)==0);
 assert(nv_cb1_get_property(&c,c.state,&sdr,&value)==0 && value==NV_CB1_SDR_LIMITED_RGB8);
 assert(nv_cb1_set_property(&c,c.state,&sdr,NV_CB1_SDR_LIMITED_RGB10)==0);
 assert(nv_cb1_get_property(&c,c.state,&sdr,&value)==0 && value==NV_CB1_SDR_LIMITED_RGB10);
 assert(nv_cb1_set_property(&c,c.state,&sdr,NV_CB1_SDR_YCBCR444_10)==0);
 assert(nv_cb1_set_property(&c,c.state,&sdr,NV_CB1_SDR_LIMITED_RGB10+1)==-EINVAL);
 assert(nv_cb1_set_property(&c,c.state,&lldv,2)==0);
 assert(nv_cb1_set_property(&c,c.state,&lldv,3)==0);
 assert(nv_cb1_set_property(&c,c.state,&lldv,4)==-EINVAL);
 assert(nv_cb1_set_property(&c,c.state,&lldv,1)==0);
 for(unsigned i=0;i<27;i++) blob.data[i]=nvDoviLowLatencyPayload[i];
 assert(nv_cb1_set_property(&c,c.state,&vsif,91)==-EINVAL && blob.refs==1);
 blob.data[3]=2;
 assert(nv_cb1_set_property(&c,c.state,&vsif,91)==0 && blob.refs==2);
 struct drm_connector_state *copy=nv_cb1_duplicate_state(&c);
 assert(copy && blob.refs==3);
 assert(nv_cb1_set_property(&c,c.state,&sdr,NV_CB1_SDR_AUTO)==0);
 assert(nv_cb1_get_property(&c,copy,&sdr,&value)==0 && value==NV_CB1_SDR_YCBCR444_10);
 assert(nv_cb1_get_property(&c,c.state,&sdr,&value)==0 && value==NV_CB1_SDR_AUTO);
 assert(nv_cb1_get_property(&c,copy,&lldv,&value)==0 && value==1);
 assert(nv_cb1_set_property(&c,c.state,&vsif,999)==-EINVAL && blob.refs==3);
 assert(nv_cb1_get_property(&c,c.state,&vsif,&value)==0 && value==91);
 assert(nv_cb1_set_property(&c,c.state,&vsif,0)==0 && blob.refs==2);
 assert(nv_cb1_get_property(&c,copy,&vsif,&value)==0 && value==91);
 struct drm_connector_state *cleared_copy=nv_cb1_duplicate_state(&c);
 assert(cleared_copy && !nv_cb1_state(cleared_copy)->vsif && blob.refs==2);
 nv_cb1_destroy_state(&c,cleared_copy);
 blob.length=28;
 assert(nv_cb1_set_property(&c,c.state,&vsif,91)==-EINVAL && blob.refs==2);
 blob.length=27;
 assert(nv_cb1_set_property(&c,c.state,&dither,1)==0);
 assert(nv_cb1_get_property(&c,c.state,&dither,&value)==0 && value==1);
 assert(nv_cb1_set_property(&c,c.state,&deep,1)==0);
 assert(nv_cb1_get_property(&c,c.state,&deep,&value)==0 && value==1);
 assert(nv_cb1_set_property(&c,c.state,&depth,10)==-EINVAL);
 assert(nv_cb1_set_property(&c,c.state,&status,1)==-EINVAL);
 assert(nv_cb1_set_property(&c,c.state,&dither,2)==-EINVAL);
 assert(nv_cb1_get_property(&c,c.state,&dither,&value)==0 && value==1);
 assert(nv_cb1_set_property(&c,c.state,&other,1)==-EINVAL);
 alloc_fail=true;assert(!nv_cb1_duplicate_state(&c));alloc_fail=false;
 nv_cb1_destroy_state(&c,copy);assert(blob.refs==1);
 reset_connector(&c);assert(c.state && !nv_cb1_state(c.state)->vsif && !nv_cb1_state(c.state)->dither_off && !nv_cb1_state(c.state)->lldv_format);
 alloc_fail=true;reset_connector(&c);assert(!c.state);alloc_fail=false;
 assert(blob.refs==1);
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'check.c'; path.write_text(code)
            for minor in (3, 4):
                subprocess.run(['cc',f'-DKERNEL_MINOR={minor}','-std=c11','-Wall','-Wextra','-Wno-unused-parameter','-I'+str(root.parent.parent/'src/common/inc'),
                    '-I'+str(root.parent.parent/'src/common/sdk/nvidia/inc'),
                    str(path),'-o',str(Path(tmp)/'check')],check=True)
                subprocess.run([str(Path(tmp)/'check')],check=True)


if __name__ == '__main__':
    unittest.main()
