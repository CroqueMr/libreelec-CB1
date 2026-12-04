/* SPDX-License-Identifier: MIT */
#pragma once

/* Read the terminal PQ surface in either admitted format. Do not change the
 * raw reference oracle or emulate normalized storage in shader code. */
static void dtm_readback(pl_gpu gpu,pl_tex tex,int x,int y,int w,int h,float *data)
{
    if(tex->params.format->type!=PL_FMT_UNORM){
        reference_read(gpu,tex,x,y,w,h,data);return;
    }
    assert(tex->params.format->num_components==4 && tex->params.format->component_depth[0]==16);
    GLuint fbo;assert(pl_opengl_unwrap(gpu,tex,NULL,NULL,&fbo) && fbo);
    size_t n=(size_t)w*h*4;uint16_t *q=malloc(n*sizeof(*q));assert(q);
    glBindFramebuffer(GL_READ_FRAMEBUFFER,fbo);glReadPixels(x,y,w,h,GL_RGBA,GL_UNSIGNED_SHORT,q);
    assert(glGetError()==GL_NO_ERROR);glBindFramebuffer(GL_READ_FRAMEBUFFER,0);
    for(size_t i=0;i<n;i++)data[i]=q[i]/65535.0f;
    free(q);
}
#define reference_read dtm_readback
