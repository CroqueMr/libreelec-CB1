/* SPDX-License-Identifier: MIT */
#define main base_test_main
#include "dtm_dv_reference_engine.c"
#undef main
static GLuint compile_file(GLenum type,const char *path)
{
    FILE *fp=fopen(path,"rb");assert(fp);fseek(fp,0,SEEK_END);long n=ftell(fp);rewind(fp);
    char *p=malloc(n+1);assert(fread(p,1,n,fp)==(size_t)n);p[n]=0;fclose(fp);
    GLuint s=glCreateShader(type);const char *source=p;glShaderSource(s,1,&source,NULL);glCompileShader(s);
    GLint ok=0;glGetShaderiv(s,GL_COMPILE_STATUS,&ok);if(!ok){char m[4096];glGetShaderInfoLog(s,sizeof(m),NULL,m);fprintf(stderr,"%s\n",m);}assert(ok);free(p);return s;
}
static GLuint program(void)
{
    const char *base=getenv("KODI_NATIVE_SOURCE_TREE");
    assert(base && *base);
    char path[400];snprintf(path,sizeof(path),"%s/system/shaders/GLES/2.0/gles_gui_composite.vert",base);GLuint v=compile_file(GL_VERTEX_SHADER,path);
    snprintf(path,sizeof(path),"%s/system/shaders/GLES/2.0/gles_gui_composite.frag",base);GLuint f=compile_file(GL_FRAGMENT_SHADER,path);
    GLuint p=glCreateProgram();glAttachShader(p,v);glAttachShader(p,f);glLinkProgram(p);GLint ok;glGetProgramiv(p,GL_LINK_STATUS,&ok);assert(ok);
    glDeleteShader(v);glDeleteShader(f);return p;
}
static void compose(pl_gpu gpu,GLuint pg,pl_tex film,const struct dvbridge_native_overlay *o,int wp,int hp)
{
    GLuint fbo;assert(pl_opengl_unwrap(gpu,film,NULL,NULL,&fbo));glBindFramebuffer(GL_FRAMEBUFFER,fbo);
    glViewport(0,0,wp,hp);glDisable(GL_SCISSOR_TEST);glDisable(GL_DEPTH_TEST);glEnable(GL_BLEND);
    glBlendEquation(GL_FUNC_ADD);glBlendFunc(o->input_pq?GL_ONE:GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glUseProgram(pg);
    pl_tex textures[]={o->texture,o->degamma,o->pq};const char *units[]={"u_samp","u_lutDegamma","u_lutTF"};
    GLuint sampler;glGenSamplers(1,&sampler);glSamplerParameteri(sampler,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
    glSamplerParameteri(sampler,GL_TEXTURE_MAG_FILTER,GL_LINEAR);glSamplerParameteri(sampler,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
    glSamplerParameteri(sampler,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    for(unsigned j=0;j<3;j++){glActiveTexture(GL_TEXTURE0+j);glBindTexture(GL_TEXTURE_2D,pl_opengl_unwrap(gpu,textures[j],NULL,NULL,NULL));
        glBindSampler(j,sampler);glUniform1i(glGetUniformLocation(pg,units[j]),j);}
    glUniform1i(glGetUniformLocation(pg,"u_inputPQ"),o->input_pq);glUniform2f(glGetUniformLocation(pg,"u_outputRange"),1,0);
    GLfloat ident[]={1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};glUniformMatrix4fv(glGetUniformLocation(pg,"u_proj"),1,GL_FALSE,ident);
    GLfloat points[]={-1,-1,0,1,1,-1,1,1,-1,1,0,0,1,1,1,0};
    GLuint vao,vbo;glGenVertexArrays(1,&vao);glBindVertexArray(vao);glGenBuffers(1,&vbo);glBindBuffer(GL_ARRAY_BUFFER,vbo);glBufferData(GL_ARRAY_BUFFER,sizeof(points),points,GL_STATIC_DRAW);
    GLuint pos=glGetAttribLocation(pg,"a_pos"),uv=glGetAttribLocation(pg,"a_tex");glEnableVertexAttribArray(pos);glEnableVertexAttribArray(uv);
    glVertexAttribPointer(pos,2,GL_FLOAT,GL_FALSE,16,0);glVertexAttribPointer(uv,2,GL_FLOAT,GL_FALSE,16,(void*)8);
    glDrawArrays(GL_TRIANGLE_STRIP,0,4);assert(glGetError()==GL_NO_ERROR);
    glBindVertexArray(0);glDeleteVertexArrays(1,&vao);glDeleteBuffers(1,&vbo);glDisable(GL_BLEND);
    for(unsigned j=0;j<3;j++){glBindSampler(j,0);}glDeleteSamplers(1,&sampler);
    glUseProgram(0);glActiveTexture(GL_TEXTURE0);glBindFramebuffer(GL_FRAMEBUFFER,0);
}
static pl_tex lut(pl_gpu gpu,int which)
{
    float table[1024];for(int i=0;i<1024;i++){
        float x=i/1023.f;table[i]=which?encoded(203*x/10000.):x<=.04045f?x/12.92f:powf((x+.055f)/1.055f,2.4f);
    }
    pl_fmt fmt=pl_find_fmt(gpu,PL_FMT_FLOAT,1,16,32,PL_FMT_CAP_SAMPLEABLE|PL_FMT_CAP_LINEAR);assert(fmt);
    return pl_tex_create(gpu,pl_tex_params(.w=1024,.h=1,.format=fmt,.initial_data=table,.sampleable=true));
}
int main(void)
{
    enum {W=3840,H=2160};size_t n=(size_t)W*H;
    struct reference_gpu g=reference_gpu_create();pl_gpu gpu=g.gl->gpu;
    GLuint pg=program();
    uint8_t *pixels=calloc(n,4),*baseline=malloc(4*n),*current=malloc(4*n);assert(pixels&&baseline&&current);
    for(int y=0;y<H;y++)for(int x=0;x<W;x++){
        if(!((y>=38&&y<62)||(y>=560&&y<584)||(y>=1600&&y<1624)))continue;
        if(!(x<255 || (x>=1900 && x<2091) || (x>=3600 && x<3801)))continue;
        int a=(int[]){0,64,128,191,255}[(x+3*y)%5];unsigned p=4u*(y*W+x);
        pixels[p]=((x%3==1)?255:48)*a/255;pixels[p+1]=((x%3==0)?230:20)*a/255;pixels[p+2]=((x%3==2)?245:25)*a/255;pixels[p+3]=a;
    }
    pl_tex gui=pl_tex_create(gpu,pl_tex_params(.w=W,.h=H,.format=pl_find_named_fmt(gpu,"rgba8"),.initial_data=pixels,.sampleable=true));
    struct dvbridge_native_overlay o={.texture=gui,.degamma=lut(gpu,0),.pq=lut(gpu,1),.rect={0,0,W,H},.optimized=true};
    pl_tex target=pl_tex_create(gpu,pl_tex_params(.w=W,.h=H,.format=pl_find_named_fmt(gpu,"rgba8"),.renderable=true));
    unsigned fbo;assert(pl_opengl_unwrap(gpu,target,NULL,NULL,&fbo));
    float in[8*8*4];for(int i=0;i<8*8*4;i++)in[i]=(i%4==3?1:(.2f+.005f*((i/4)%63)));
    pl_tex bl=reference_texture(gpu,8,8,in);struct pl_frame image=reference_frame(bl,8,8);
    struct dvbridge_geometry geom={8,8,12,H-52,8,8,W,H};
    size_t bytes;AVDOVIMetadata *dv=task3_fixture(&bytes);dv->num_ext_blocks=1;
    av_dovi_get_ext(dv,0)->level=1;av_dovi_get_ext(dv,0)->l1.max_pq=3000;
    struct dvbridge_curve_config curve={.revision=11,.source_hdr=true,.output_hdr10=true,.num_points=3,
        .points={{0,0},{100,25},{10000,10000}},.target_nits=10000,.sdr_white_nits=203};
    struct dvbridge_identity id={19,1,11};struct dvbridge_policy pol={.revision=11,.mode=DVBRIDGE_MODE_STANDARD};
    bool all=true;
    for(int flip=0;flip<=1;flip++)for(int pq=0;pq<2;pq++){
        o.input_pq=pq;
        uint16_t levels[3];
        for(int fused=0;fused<2;fused++){
            struct dvbridge_retirement_owner *owner=dvbridge_retirement_owner_create(gpu);
            struct dvbridge_renderer *r=dvbridge_renderer_create_with_owner(owner);assert(r);
            dvbridge_renderer_set_overlay_visible(r,!fused);
            enum dvbridge_dv_policy_status st=dvbridge_render_dv_reference_curve_prepare(r,&pol,&id,&image,dv,bytes,0,0,geom,&curve);
            assert(st==DVBRIDGE_DV_PENDING);
            if(fused) assert(dvbridge_render_dv_policy_update_overlay(r,&o,true));
            for(unsigned i=0;i<3000&&st==DVBRIDGE_DV_PENDING;i++)st=dvbridge_render_dv_policy_wait(r,10000000);
            assert(st==DVBRIDGE_DV_READY);
            const struct dvbridge_dv_policy_output *out=dvbridge_render_dv_policy_output(r);
            if(!fused)memcpy(levels,out->value.l1,sizeof(levels));
            else assert(!memcmp(levels,out->value.l1,sizeof(levels)));
            if(fused){
                unsigned words0,words1,words2;
                const uint32_t *p=dvbridge_packets(out->candidate,&words0);uint32_t full[640];memcpy(full,p,words0*128*sizeof(*p));
                assert(dvbridge_render_dv_policy_update_overlay(r,NULL,false));p=dvbridge_packets(out->candidate,&words1);
                assert(words1!=words0 || memcmp(p,full,words1*128*sizeof(*p)));
                assert(dvbridge_render_dv_policy_update_overlay(r,&o,true));p=dvbridge_packets(out->candidate,&words2);
                assert(words2==words0 && !memcmp(p,full,words2*128*sizeof(*p)));
                assert(!memcmp(levels,out->value.l1,sizeof(levels)));
            }else compose(gpu,pg,out->intermediate,&o,W,H);
            assert(dvbridge_render_dv_policy_resolve(r,target,fbo,flip));
            assert(!dvbridge_render_dv_policy_update_overlay(r,NULL,false));
            glBindFramebuffer(GL_READ_FRAMEBUFFER,fbo);glReadPixels(0,0,W,H,GL_RGBA,GL_UNSIGNED_BYTE,fused?current:baseline);
            assert(glGetError()==GL_NO_ERROR);glBindFramebuffer(GL_FRAMEBUFFER,0);
            assert(dvbridge_render_dv_policy_commit(r,&id,target,out->resolve_serial));
            glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
            dvbridge_renderer_destroy(r);assert(dvbridge_retirement_owner_destroy(&owner));
        }
        unsigned count=0,uncovered=0,dY=0,dC=0,visible=0;
        for(size_t i=0;i<n;i++){
            unsigned char *a=baseline+4*i,*b=current+4*i;
            unsigned y0=(a[1]<<4)|(a[2]&15),y1=(b[1]<<4)|(b[2]&15),c0=(a[0]<<4)|(a[2]>>4),c1=(b[0]<<4)|(b[2]>>4);
            if(y0>512 && i/W<H-70 && i/W>4) visible++;
            unsigned dy=abs((int)y0-(int)y1),dc=abs((int)c0-(int)c1);if(!dy&&!dc)continue;
            size_t j=(flip?i/W:H-1-i/W)*W+i%W;
            if(!pixels[4*j+3] && !pixels[4*(j^1)+3])uncovered++;
            if(count<3)fprintf(stderr,"(%zu,%zu) Y=%u/%u C=%u/%u alpha=%u\n",i%W,i/W,y0,y1,c0,c1,pixels[4*j+3]);
            count++;if(dy>dY)dY=dy;if(dc>dC)dC=dc;
        }
        fprintf(stderr,"flip=%d PQ=%d differences=%u outside=%u max_Y=%u max_C=%u visible_nonblack=%u L1 unchanged, L5 wire swapped before/after readiness\n",flip,pq,count,uncovered,dY,dC,visible);
        assert(visible>1000);
        all=all&&!uncovered&&dY<=1&&dC<=2;
    }
    free(pixels);free(current);free(baseline);av_free(dv);glDeleteProgram(pg);
    pl_tex_destroy(gpu,&bl);pl_tex_destroy(gpu,&target);pl_tex_destroy(gpu,&gui);
    pl_tex_destroy(gpu,&o.degamma);pl_tex_destroy(gpu,&o.pq);reference_gpu_destroy(&g);
    return all?0:2;
}