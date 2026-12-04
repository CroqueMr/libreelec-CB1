/* SPDX-License-Identifier: MIT */
#include "dvbridge_render.c"
#include <assert.h>
static GLuint buffers[3],sampler;
static const void *mapping;

void record_storage(struct dvbridge_renderer *r, bool same)
{
    fprintf(stderr,"fragment_quad=%d\n",r->fragment_quad);
    const struct dvbridge_dv_slot *s=&r->dv;
    const struct dvbridge_analysis_storage *a=&r->analysis_storage;
    assert(s->borrowed_storage && s->reference_curve && !s->ordered_handoff);
    assert(a->mapped && a->mapped==s->mapped && a->sampler==s->sampler &&
           !memcmp(a->buffers,s->buffers,sizeof(buffers)) && a->result_bytes==48);
    if(same) assert(a->mapped==mapping && a->sampler==sampler &&
                    !memcmp(a->buffers,buffers,sizeof(buffers)));
    if (r->dv.groups==2073600) assert(a->scratch_bytes==259200);
    mapping=a->mapped;sampler=a->sampler;memcpy(buffers,a->buffers,sizeof(buffers));
}

static GLenum GL_APIENTRY pending(GLsync sync,GLbitfield flags,GLuint64 timeout)
{ assert(sync && !flags && !timeout);return GL_TIMEOUT_EXPIRED; }

void check_retiring(struct dvbridge_renderer *r)
{
    assert(r->dv.retiring && r->dv.fence && !r->dv.ordered_handoff);
    PFNGLCLIENTWAITSYNCPROC actual=r->dv.wait_sync;
    r->dv.wait_sync=pending;
    assert(dvbridge_render_dv_policy_advance(r)==DVBRIDGE_DV_BUSY);
    assert(r->dv.retiring && !r->retired_packed.retiring);
    assert(r->dv.mapped==mapping && !memcmp(r->dv.buffers,buffers,sizeof(buffers)));
    r->dv.wait_sync=actual;
}

void check_idle(struct dvbridge_renderer *r)
{
    assert(!r->dv.active && !r->dv.mapped && !r->dv.sampler && !r->dv.borrowed_storage);
    assert(r->analysis_storage.mapped==mapping && r->analysis_storage.sampler==sampler);
    for(unsigned i=0;i<3;i++)assert(glIsBuffer(buffers[i]));
    assert(glIsSampler(sampler));
}