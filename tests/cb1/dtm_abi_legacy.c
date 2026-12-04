/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <EGL/egl.h>
#include <libplacebo/opengl.h>
#include <libplacebo/renderer.h>
#include <libplacebo/shaders/custom.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

static void *guarded_copy(const void *src,size_t bytes)
{
    const size_t page=sysconf(_SC_PAGESIZE);
    assert(bytes<page);
    char *pages=mmap(NULL,2*page,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    assert(pages!=MAP_FAILED && !mprotect(pages+page,page,PROT_NONE));
    return memcpy(pages+page-bytes,src,bytes);
}

int main(int argc,char **argv)
{
    assert(argc==2);
    EGLDisplay display=eglGetDisplay(EGL_DEFAULT_DISPLAY);
    assert(eglInitialize(display,NULL,NULL) && eglBindAPI(EGL_OPENGL_ES_API));
    EGLConfig config; EGLint count;
    const EGLint ca[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE};
    const EGLint attrs[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES3_BIT,EGL_NONE};
    const EGLint size[]={EGL_WIDTH,1,EGL_HEIGHT,1,EGL_NONE};
    assert(eglChooseConfig(display,attrs,&config,1,&count) && count);
    EGLSurface surface=eglCreatePbufferSurface(display,config,size);
    EGLContext context=eglCreateContext(display,config,EGL_NO_CONTEXT,ca);
    assert(eglMakeCurrent(display,surface,surface,context));
    pl_opengl gl=pl_opengl_create(NULL,pl_opengl_params(.egl_display=display,.egl_context=context,
        .get_proc_addr=(pl_voidfunc_t (*)(const char *))eglGetProcAddress,.allow_software=true));
    assert(gl);
    if(!strcmp(argv[1],"render")){
        const struct pl_render_params *old=guarded_copy(&pl_render_default_params,sizeof(*old));
        pl_renderer renderer=pl_renderer_create(NULL,gl->gpu);
        const pl_fmt fmt=pl_find_fmt(gl->gpu,PL_FMT_UNORM,4,8,8,PL_FMT_CAP_RENDERABLE);
        assert(renderer && fmt);
        pl_tex tex=pl_tex_create(gl->gpu, pl_tex_params(.w=2,.h=2,.format=fmt,.renderable=true));
        assert(tex);
        const struct pl_frame target={.num_planes=1,.planes={{.texture=tex,.components=4,
            .component_mapping={0,1,2,3}}},.repr=pl_color_repr_rgb,.color=pl_color_space_srgb};
        assert(pl_render_image(renderer,NULL,&target,old));
        pl_tex_destroy(gl->gpu,&tex);
        pl_renderer_destroy(&renderer);
    }else if(!strcmp(argv[1],"shader")){
        const struct pl_color_map_args args={.src=pl_color_space_hdr10,.dst=pl_color_space_srgb};
        const struct pl_color_map_args *old=guarded_copy(&args,sizeof(args));
        pl_shader shader=pl_shader_alloc(NULL,pl_shader_params(.gpu=gl->gpu));
        const struct pl_custom_shader begin={.input=PL_SHADER_SIG_NONE,.output=PL_SHADER_SIG_COLOR,
            .body="vec4 color=vec4(0.2,0.2,0.2,1.0);\n"};
        assert(shader && pl_shader_custom(shader,&begin));
        pl_shader_color_map_ex(shader,NULL,old);
        assert(!pl_shader_is_failed(shader));
        pl_shader_free(&shader);
    }else assert(0);
    pl_opengl_destroy(&gl);
    eglMakeCurrent(display,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
    eglDestroyContext(display,context);eglDestroySurface(display,surface);eglTerminate(display);
    printf("PASS .387 legacy consumer %s guard page\n",argv[1]);
}
