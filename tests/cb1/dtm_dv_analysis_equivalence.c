/* SPDX-License-Identifier: MIT */
#include "dvbridge_render.c"
#include "reference_test.h"
#include <time.h>

/* Keep the original three-channel calculation as the GPU oracle. The same
 * PQ transfer and reduction tree run on the same driver and input. */
static GLuint oracle_program(void)
{
    const char *legacy =
        "uvec2 origin=area.xy+2u*uvec2(index%width,index/width);vec3 sum=vec3(0.0);uint pixels=0u,bad=0u;"
        "for(uint y=0u;y<2u;y++)for(uint x=0u;x<2u;x++){uvec2 p=origin+uvec2(x,y);"
        "if(p.x>=area.z||p.y>=area.w)continue;vec3 q=texelFetch(video,ivec2(p),0).rgb;"
        "if(any(isnan(q))||any(isinf(q))||any(lessThan(q,vec3(0.0)))||any(greaterThan(q,vec3(1.0))))bad=0x80000000u;"
        "else sum+=vec3(decode_pq(q.r),decode_pq(q.g),decode_pq(q.b));pixels++;}"
        "float sample_pq=encode_pq(max(sum.r,max(sum.g,sum.b))/float(pixels));";
    const char *first=strstr(dv_analysis_shader,"uvec2 origin=");
    assert(first);
    const char *last=strstr(first,"if(isnan(sample_pq)");
    assert(last);
    size_t length=(size_t)(first-dv_analysis_shader)+strlen(legacy)+strlen(last)+1;
    char *source=malloc(length);assert(source);
    snprintf(source,length,"%.*s%s%s",(int)(first-dv_analysis_shader),dv_analysis_shader,legacy,last);
    GLuint shader=glCreateShader(GL_COMPUTE_SHADER);
    const char *code=source;glShaderSource(shader,1,&code,NULL);glCompileShader(shader);
    GLint ok;glGetShaderiv(shader,GL_COMPILE_STATUS,&ok);assert(ok);
    GLuint program=glCreateProgram();glAttachShader(program,shader);glLinkProgram(program);
    glGetProgramiv(program,GL_LINK_STATUS,&ok);assert(ok);
    glDeleteShader(shader);free(source);return program;
}

static void fill(float *film,unsigned pattern)
{
    for(unsigned y=0;y<2160;y++)for(unsigned x=0;x<3840;x++){
        float *q=film+4*((size_t)y*3840+x);
        uint32_t hash=(x*1664525u)^(y*22695477u);
        float value=(hash&65535u)/65535.0f;
        unsigned dominant=((x/2)+(y/2))%3;
        if(pattern==1 || pattern==4 || pattern==5)dominant=(x+2*y)%3;
        q[0]=value*.27f;q[1]=value*.53f;q[2]=value*.73f;q[dominant]=value;
        if(pattern==2){
            q[0]=value;q[1]=nextafterf(value,0);q[2]=fmaxf(0,value-1.0f/4096);
            if((x+y)&1){float swap=q[0];q[0]=q[1];q[1]=swap;}
        }else if(pattern==3){
            float dark=(hash&65535u)/65535.0f*.001f;
            q[0]=dark;q[1]=dark;q[2]=dark;
        }
        q[3]=1;
    }
    if(pattern==4 || pattern==5){
        unsigned x=pattern==4?0:100,y=pattern==4?0:100;
        float *q=film+4*((size_t)y*3840+x);
        q[0]=NAN;q[1]=INFINITY;q[2]=-1;
        q[4]=1.00001f;
    }
}

static void analyze(struct dvbridge_renderer *r,pl_tex image,GLuint program,
    const unsigned margins[4],uint32_t record[12],uint32_t *partials)
{
    const unsigned groups=((3840-margins[0]-margins[1]+1)/2)*
                          ((2160-margins[2]-margins[3]+1)/2);
    assert(dv_allocate(r,((groups+127)/128)*16,true));
    r->dv.program=program;r->dv.active=true;
    r->dv.output.value.identity=(struct dvbridge_identity){7,11,3};
    memcpy(r->dv.output.value.margins,margins,4*sizeof(unsigned));
    assert(dv_analyze(r,image));glFinish();assert(glGetError()==GL_NO_ERROR);
    memcpy(record,r->dv.mapped,48);assert(record[3]==groups);
    if(partials){
        // Full UHD reduces in three passes; the first scratch buffer is not
        // overwritten by the final scalar pass.
        assert(groups>128*128 && groups<=128*128*128);
        GLint binding;glGetIntegerv(GL_SHADER_STORAGE_BUFFER_BINDING,&binding);
        size_t size=((groups+127)/128)*16;
        glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT);
        glBindBuffer(GL_SHADER_STORAGE_BUFFER,r->dv.buffers[0]);
        void *mapped=glMapBufferRange(GL_SHADER_STORAGE_BUFFER,0,size,GL_MAP_READ_BIT);
        assert(mapped);memcpy(partials,mapped,size);assert(glUnmapBuffer(GL_SHADER_STORAGE_BUFFER));
        glBindBuffer(GL_SHADER_STORAGE_BUFFER,binding);
    }
    dv_release(r);
}

int main(void)
{
    struct reference_gpu g=reference_gpu_create();pl_gpu gpu=g.gl->gpu;
    struct dvbridge_retirement_owner *owner=dvbridge_retirement_owner_create(gpu);
    struct dvbridge_renderer *r=dvbridge_renderer_create_with_owner(owner);assert(r);
    GLuint old=oracle_program(),current=dv_compute_program();assert(old && current);
    float *film=malloc(3840ULL*2160*4*sizeof(*film));assert(film);
    uint32_t *old_partials=malloc(259200),*new_partials=malloc(259200);assert(old_partials && new_partials);
    for(unsigned pattern=0;pattern<6;pattern++){
        fill(film,pattern);
        pl_tex image=reference_texture(gpu,3840,2160,film);
        const unsigned full[]={0,0,0,0},odd[]={3,4,5,6};
        const unsigned *margins=pattern>=4?odd:full;
        uint32_t expected[12],actual[12];
        analyze(r,image,old,margins,expected,old_partials);
        analyze(r,image,current,margins,actual,new_partials);
        fprintf(stderr,"analysis pattern %u: %08x/%08x/%08x valid=%u\n",pattern,
            actual[0],actual[1],actual[2],actual[10]);
        assert(expected[10]==(pattern==5?0:1));
        assert(!memcmp(expected,actual,sizeof(actual)));
        assert(!memcmp(old_partials,new_partials,((actual[3]+127)/128)*16));
        if(getenv("CB1_ANALYSIS_TIMING")){
            for(unsigned i=0;i<6;i++)for(unsigned variant=0;variant<2;variant++){
                struct timespec start,end;clock_gettime(CLOCK_MONOTONIC,&start);
                analyze(r,image,variant?current:old,margins,actual,NULL);
                clock_gettime(CLOCK_MONOTONIC,&end);
                assert(!memcmp(expected,actual,sizeof(actual)));
                double ms=(end.tv_sec-start.tv_sec)*1000.0+(end.tv_nsec-start.tv_nsec)/1e6;
                printf("timing,%u,%u,%u,%.4f\n",pattern,variant,i,ms);
            }
        }
        pl_tex_destroy(gpu,&image);
    }
    // The test must actually exercise the shared-channel implementation.
    assert(strstr(dv_analysis_shader,"dominant"));
    free(old_partials);free(new_partials);free(film);glDeleteProgram(old);glDeleteProgram(current);
    dvbridge_renderer_destroy(r);assert(dvbridge_retirement_owner_destroy(&owner));reference_gpu_destroy(&g);
    puts("Full 48-byte analysis records and first-pass tiles are identical for all six UHD inputs");
}
