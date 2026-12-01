# SPDX-License-Identifier: MIT
"""Reproduce the DRM remove-fb retry: detach a connector with inherited HDR10+."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_hdr10_transport import function

@unittest.skipUnless(os.environ.get("CB1_NVIDIA_SOURCE"), "requires matched R620 source")
class NvidiaHdr10PlusRetirement(unittest.TestCase):
    def test_retirement_keeps_active_frame_contract(self):
        source=(Path(os.environ["CB1_NVIDIA_SOURCE"])/"kernel-open/nvidia-drm/nvidia-drm-modeset.c").read_text()
        check=function(source,"nv_drm_cb1_check_frame")
        # Compare actual pre-change check and candidate's retirement followed by
        # the unchanged per-picture check used at the top of atomic_check.
        has_retire="nv_drm_cb1_retire_frame(" in source
        retire=function(source,"nv_drm_cb1_retire_frame") if has_retire else ""
        if has_retire:
            atomic=function(source,"nv_drm_atomic_check")
            self.assertLess(atomic.index("nv_drm_cb1_retire_frame("),atomic.index("nv_drm_cb1_check_frame("))
        program=r'''
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stddef.h>
struct drm_crtc {void *primary;};
struct drm_crtc_state {bool active;};
struct drm_connector {int id;};
struct drm_connector_state {void *hdr10plus_metadata;struct drm_crtc *crtc;bool cb1_deep_color;};
struct drm_plane_state {void *fb;struct drm_crtc *crtc;};
typedef struct {struct drm_plane_state *primary;struct drm_connector_state *old;
 struct drm_crtc_state *crtc_state;} nv_drm_atomic_state_base_t;
static struct drm_plane_state *drm_atomic_get_new_plane_state(nv_drm_atomic_state_base_t*s,void*p)
{(void)p;return s->primary;}
static struct drm_connector_state *drm_atomic_get_old_connector_state(nv_drm_atomic_state_base_t*s,struct drm_connector*c)
{(void)c;return s->old;}
static struct drm_crtc_state *drm_atomic_get_new_crtc_state(nv_drm_atomic_state_base_t*s,struct drm_crtc*c)
{(void)c;return s->crtc_state;}
static void drm_property_replace_blob(void**dst,void*blob){*dst=blob;}
#define to_nv_drm_connector_state(c) (c)
@@CHECK@@
@@RETIRE@@
static int validate(nv_drm_atomic_state_base_t*s,struct drm_connector*c,struct drm_connector_state*n){
 (void)c;
 @@CALL@@
 return nv_drm_cb1_check_frame(s,n);
}
int main(void){
 struct drm_crtc crtc={0},foreign={0};struct drm_connector connector={0};
 int packet,other;struct drm_connector_state old={&packet,&crtc,true},next=old;
 struct drm_crtc_state crtc_state={true};struct drm_plane_state primary={&packet,&crtc};
 nv_drm_atomic_state_base_t state={&primary,&old,&crtc_state};
 assert(validate(&state,&connector,&next)==0 && next.hdr10plus_metadata==&packet);
 state.primary=NULL;next=old;assert(validate(&state,&connector,&next)==-EINVAL);
 assert(next.hdr10plus_metadata==&packet);
 /* DRM core's retry on an active-primary removal detaches all connectors. */
 next=old;next.crtc=NULL;crtc_state.active=false;
 assert(validate(&state,&connector,&next)==0 && !next.hdr10plus_metadata && !next.cb1_deep_color);
 assert(old.hdr10plus_metadata==&packet);
 /* CRTC-only DPMS off has the same retirement semantics. */
 next=old;crtc_state.active=false;
 assert(validate(&state,&connector,&next)==0 && !next.hdr10plus_metadata && !next.cb1_deep_color);
 /* An explicitly different packet on a detached connector remains invalid. */
 next=old;next.crtc=NULL;next.hdr10plus_metadata=&other;
 assert(validate(&state,&connector,&next)==-EINVAL && next.hdr10plus_metadata==&other);
 next=old;next.crtc=&foreign;crtc_state.active=true;
 assert(validate(&state,&connector,&next)==-EINVAL && next.hdr10plus_metadata==&packet);
 /* No dynamic session: preserve the ordinary static HDR state. */
 old.hdr10plus_metadata=NULL;next=old;next.crtc=NULL;
 assert(validate(&state,&connector,&next)==0 && next.cb1_deep_color);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            src,exe=Path(temp)/"check.c",Path(temp)/"check"
            src.write_text(program.replace("@@CHECK@@",check).replace("@@RETIRE@@",retire)
                           .replace("@@CALL@@","nv_drm_cb1_retire_frame(s,c,n);" if has_retire else ""))
            subprocess.run(["cc","-std=gnu11","-Wall","-Wextra","-Werror","-Wno-unused-function",str(src),"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
