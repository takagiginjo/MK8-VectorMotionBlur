"""Add bounded report diagnostics to the prepared host without editing pinned sources."""

from pathlib import Path
import shutil

RUNTIME = Path(__file__).resolve().parents[1] / 'runtime/mk8'


def patch(path, replacements):
    text = path.read_text(encoding='utf-8')
    for old, new in replacements:
        if text.count(old) != 1:
            raise ValueError(f'{path.name}: diagnostic boundary changed: {old!r}')
        text = text.replace(old, new)
    path.write_text(text, encoding='utf-8')


def prepare(runtime):
    vulkan = runtime / 'nvn/vulkan'
    shutil.copyfile(RUNTIME / 'graphics/device_loss_history.h', vulkan / 'mk8_device_loss_history.h')
    patch(vulkan / 'exec.c', (
        ('static int dl_on = -1;', '#include "mk8_device_loss_history.h"\n\nstatic int dl_on = -1;'),
        ('        dl_note("submit %llu", (unsigned long long)submit_seq + 1);',
         '        mk8_gpu_record_submit(submit_seq + 1, n);\n'
         '        dl_note("submit %llu", (unsigned long long)submit_seq + 1);'),
        ('static void draw_(CmdRec *r, bool indexed) {',
         "static uint64_t mb_trace_frame = ~0ull;\nstatic unsigned mb_trace_count, mb_trace_frames;\nstatic bool mb_trace_armed;\nstatic FILE *mb_trace_out;\nstatic void mk8_mb_trace_tick(void) {\n    uint64_t now = renderer_present_count();\n    if (now == mb_trace_frame) return;\n    mb_trace_frame = now;\n    mb_trace_count = 0;\n    if (mb_trace_out) {\n        fflush(mb_trace_out);\n        if (++mb_trace_frames >= 4) {\n            fclose(mb_trace_out); mb_trace_out = NULL;\n        } else fprintf(mb_trace_out,\"FRAME %llu\\n\",(unsigned long long)now);\n    }\n    if (!mb_trace_out && !mb_trace_armed) {\n        FILE *trigger = fopen(\"vector-mb-capture.txt\",\"r\");\n        if (trigger) {\n            fclose(trigger); remove(\"vector-mb-capture.txt\"); mb_trace_armed=true;\n        }\n    }\n}\nvoid mk8_mb_trace_event(const char *event, const void *color, const void *depth, unsigned w, unsigned h) {\n    mk8_mb_trace_tick();\n    if (mb_trace_out) {\n        fprintf(mb_trace_out,\"EVENT %s frame=%llu after_draw=%u color=%p depth=%p size=%ux%u\\n\",event,(unsigned long long)mb_trace_frame,mb_trace_count,color,depth,w,h);\n        fflush(mb_trace_out);\n    }\n}\nstatic void mk8_mb_trace_draw(Prog *pr) {\n    mk8_mb_trace_tick();\n    if (mb_trace_armed && st.rt.depth && st.ds[0] && st.rt.ncolor && st.rt.color[0]) {\n        mb_trace_out=fopen(\"vector-mb-trace.log\",\"w\");\n        mb_trace_armed=false; mb_trace_frames=0; mb_trace_count=0;\n        if(mb_trace_out) fprintf(mb_trace_out,\"TRACE v5: kart identification, full vertex uniform candidates and split composition\\nFRAME %llu (partial start)\\n\",(unsigned long long)mb_trace_frame);\n    }\n    if (!mb_trace_out || mb_trace_count>=12000) return;\n    fprintf(mb_trace_out,\"DRAW %u fs=%016llx depth=%p ds=%d/%d vp=%.0f,%.0f,%.0f,%.0f\",\n        ++mb_trace_count,(unsigned long long)(st.program->stages[1].code_addr?g_cur_fs_hash:0),\n        (void*)st.rt.depth,(int)st.ds[0],(int)st.ds[1],st.viewport[0][0],st.viewport[0][1],st.viewport[0][2],st.viewport[0][3]);\n    for(int i=0;i<st.rt.ncolor;i++) if(st.rt.color[i])\n        fprintf(mb_trace_out,\" c%d=%p/%ux%u/f%x backend=%p\",i,(void*)st.rt.color[i],st.rt.color[i]->width,st.rt.color[i]->height,st.rt.color[i]->format,(void*)st.rt.color[i]->backend);\n    ShaderInfo *infos[2]={pr->vi,pr->fi};\n    for(int s=0;s<2;s++) for(int i=0;i<(infos[s]?infos[s]->ntex:0);i++) {\n        NvnTexture *t=shader_texture_object(s,&infos[s]->tex[i]);\n        if(t) fprintf(mb_trace_out,\" tex%d.%d=%p/%ux%u backend=%p\",s,i,(void*)t,t->width,t->height,(void*)t->backend);\n    }\n    fputc('\\n',mb_trace_out);\n}\nstatic void mk8_mb_geometry_trace(Prog *pr, CmdRec *r, bool indexed, uint32_t streams, uint32_t instances) {\n    if (!mb_trace_out || !st.rt.depth || !st.ds[0] || !pr->vi || mb_trace_count>12000) return;\n    uint64_t vs=st.program->stages[0].code_addr;\n    uint64_t vh=vs?hmix(1469598103934665603ull,(const void *)(uintptr_t)(vs+0x30),0x200):0;\n    fprintf(mb_trace_out,\"GEOM draw=%u vs=%016llx fs=%016llx mode=%llu indexed=%d count=%llu instances=%u args=\",mb_trace_count,(unsigned long long)vh,(unsigned long long)g_cur_fs_hash,(unsigned long long)r->x[0],(int)indexed,(unsigned long long)r->x[2],instances);\n    for(int i=1;i<7;i++)fprintf(mb_trace_out,\"%llx,\",(unsigned long long)r->x[i]);\n    for(int i=0;i<16;i++)if((streams&(1u<<i)) && st.vbuf[i].addr)\n        fprintf(mb_trace_out,\" vb%d=%llx/%llu\",i,(unsigned long long)st.vbuf[i].addr,(unsigned long long)st.vbuf[i].size);\n    fprintf(mb_trace_out,\" cbufmask=%llx\\n\",(unsigned long long)pr->vi->cbuf_mask);\n    for(int i=0;i<18;i++){\n        Range u=st.ubuf[0][i];\n        if(!u.addr || u.size<16 || !((pr->vi->cbuf_mask>>(i+3))&1))continue;\n        unsigned n=(unsigned)(u.size<4096?u.size:4096)/4;\n        fprintf(mb_trace_out,\" UBO draw=%u slot=%d addr=%llx size=%llu words=\",mb_trace_count,i,(unsigned long long)u.addr,(unsigned long long)u.size);\n        for(unsigned j=0;j<n;j++){uint32_t v;memcpy(&v,(const void *)(uintptr_t)(u.addr+j*4),4);fprintf(mb_trace_out,\"%08x,\",v);}\n        fputc('\\n',mb_trace_out);\n    }\n    for(int i=0;i<16;i++){\n        Range u=st.sbuf[0][i];\n        if(!u.addr || u.size<16)continue;\n        fprintf(mb_trace_out,\" SSBO draw=%u slot=%d addr=%llx size=%llu\\n\",mb_trace_count,i,(unsigned long long)u.addr,(unsigned long long)u.size);\n    }\n}\nstatic TexBackend *mb_clean, *mb_source, *mb_final;\nstatic VkImageView mb_mask_view;\nstatic uint64_t mb_clean_frame = ~0ull, mb_mask_frame = ~0ull;\nstatic VkImage mb_source_image;\nstatic bool mk8_mb_hud_enabled(void) {\n    static int enabled=-1;\n    if(enabled<0) {\n        enabled=!getenv(\"MK8_MB_LEGACY\");\n    }\n    return enabled;\n}\nstatic VkImageView mb_hud_view(TexBackend *b) {\n    return vk_image_view(b,VK_IMAGE_VIEW_TYPE_2D,b->format,0,1,0,1,(VkComponentMapping){0},VK_IMAGE_ASPECT_COLOR_BIT);\n}\nVkImageView mk8_mb_hud_mask(const void *color) {\n    return mb_mask_frame==renderer_present_count() && color==mb_final ? mb_mask_view : VK_NULL_HANDLE;\n}\nstatic void mk8_mb_hud_after_draw(void) {\n    if(!mk8_mb_hud_enabled() || g_cur_fs_hash!=0xdd475c2c10ddf381ull || !st.rt.ncolor || !st.rt.color[0] || !st.rt.depth) return;\n    TexBackend *b=st.rt.color[0]->backend;\n    if(!b || !b->image || b->samples!=1 || b->layers!=1 || b->levels!=1 || b->width<640 || b->height<360) return;\n    vk_end_pass();\n    VkCommandBuffer cmd=vk_cmd();\n    mb_clean=post_image(MB_CLEAN_SLOT,b->width,b->height,VK_FORMAT_R16G16B16A16_SFLOAT);\n    VkImageView v=mb_hud_view(b);\n    float pc[8]={(float)b->width,(float)b->height};\n    post_pass(cmd,\"mb_clean.frag\",&v,1,mb_clean,pc,false);\n    vk_full_barrier(cmd);\n    ss_forget(); st.rt_dirty=true;\n    mb_source=b; mb_source_image=b->image; mb_clean_frame=renderer_present_count();\n    mb_mask_frame=~0ull;\n    mk8_mb_trace_event(\"HUD_CLEAN\",b,NULL,b->width,b->height);\n    static int once; if(!once++) LOG(\"[vector-mb] pre-HUD scene snapshot active\\n\");\n}\nstatic void mk8_mb_hud_before_draw(Prog *pr) {\n    if(!mk8_mb_hud_enabled() || g_cur_fs_hash!=0x8eba7f986357f323ull || st.rt.depth ||\n       mb_clean_frame!=renderer_present_count() || !mb_clean || !pr->fi || pr->fi->ntex!=1 ||\n       !st.rt.ncolor || !st.rt.color[0]) return;\n    NvnTexture *src=shader_texture_object(1,&pr->fi->tex[0]);\n    TexBackend *b=src?src->backend:NULL;\n    TexBackend *dst=st.rt.color[0]->backend;\n    if(!b || b!=mb_source || b->image!=mb_source_image || !dst || !dst->image || dst==b ||\n       b->width!=mb_clean->width || b->height!=mb_clean->height || dst->width!=b->width || dst->height!=b->height) return;\n    vk_end_pass();\n    VkCommandBuffer cmd=vk_cmd();\n    TexBackend *mask=post_image(MB_MASK_SLOT,b->width,b->height,VK_FORMAT_R8_UNORM);\n    VkImageView views[2]={mb_hud_view(mb_clean),mb_hud_view(b)};\n    float pc[8]={(float)b->width,(float)b->height};\n    post_pass(cmd,\"mb_hud_diff.frag\",views,2,mask,pc,false);\n    vk_full_barrier(cmd);\n    ss_forget(); st.rt_dirty=true;\n    mb_mask_view=mb_hud_view(mask); mb_final=dst; mb_mask_frame=renderer_present_count();\n    mk8_mb_trace_event(\"HUD_MASK\",dst,NULL,b->width,b->height);\n    static int once; if(!once++) LOG(\"[vector-mb] dynamic HUD difference mask active\\n\");\n}\nstatic void draw_(CmdRec *r, bool indexed) {"),
        ('    stat_draws++;', '    mk8_mb_trace_draw(pr);\n    mk8_mb_geometry_trace(pr,r,indexed,k.used_streams,inst);\n    mk8_mb_hud_after_draw();\n    mk8_gpu_record_draw(st.program->stages[1].code_addr ? g_cur_fs_hash : 0);\n'
                              '    stat_draws++;'),
        ('    stat_passes++;', '    mk8_gpu_pending.passes++;\n    stat_passes++;'),
        ('    stat_dispatches++;', '    mk8_gpu_pending.dispatches++;\n    stat_dispatches++;'),
    ))

    # Allocate two renderer-owned post targets beyond all earlier adapters.
    import re
    ep = vulkan / 'exec.c'
    source = ep.read_text(encoding='utf-8')
    m = re.search(r'\bN_POST\s*=\s*(\d+)', source)
    if not m:
        raise ValueError('HUD mask post image slot boundary missing')
    n = int(m.group(1))
    source = source[:m.start(1)] + str(n + 2) + source[m.end(1):]
    source = source.replace('MB_CLEAN_SLOT', str(n)).replace('MB_MASK_SLOT', str(n + 1))
    ep.write_text(source, encoding='utf-8')
    patch(ep, (('    alias_draw_check();', '    mk8_mb_hud_before_draw(pr);\n    alias_draw_check();'),))
    shader = vulkan / 'shaders.c'
    patch(shader, (('    if (!strcmp(name, "easu.frag")) {', '''    if (!strcmp(name, "mb_clean.frag")) {
        *stage = STAGE_FRAGMENT;
        return "#version 450\\n"
               "layout(binding=0) uniform sampler2D t;\\n"
               "layout(location=0) out vec4 o;\\n"
               "void main(){o=texelFetch(t,ivec2(gl_FragCoord.xy),0);}\\n";
    }
    if (!strcmp(name, "mb_hud_diff.frag")) {
        *stage = STAGE_FRAGMENT;
        return "#version 450\\n"
               "layout(binding=0) uniform sampler2D clean;\\n"
               "layout(binding=1) uniform sampler2D composed;\\n"
               "layout(location=0) out vec4 o;\\n"
               "void main(){ivec2 p=ivec2(gl_FragCoord.xy),s=textureSize(clean,0);float m=0.0;\\n"
               "for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){ivec2 q=clamp(p+ivec2(x,y),ivec2(0),s-1);\\n"
               "vec3 d=abs(texelFetch(clean,q,0).rgb-texelFetch(composed,q,0).rgb);m=max(m,max(d.r,max(d.g,d.b)));}\\n"
               "o=vec4(smoothstep(0.005,0.025,m),0,0,1);}\\n";
    }
    if (!strcmp(name, "easu.frag")) {'''),))


    # Apply after all provider adapters, preserving their exact patch anchors.
    source = ep.read_text(encoding='utf-8')
    def mb_replace(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f'Standalone MB boundary changed: {old!r}')
        source = source.replace(old, new, 1)
    # Always reserve the storage descriptors required by the two compute passes.
    source, n = re.subn(r'(?ms)\bbool\s+fsr_mv_pool\s*=.*?;(?=\s*\n\s*if\s*\(fsr_mv_pool\))', 'bool fsr_mv_pool = true;', source)
    if n != 1:
        raise ValueError('Standalone MB descriptor pool boundary changed')
    # Match by the structural tail, not by the exact provider expression.
    source, n = re.subn(r'(?m)^([ \t]*)if\s*\([^\n]*\bg_pass_depth\s*&&\s*g_pass_depth->backend\s*\)\s*\{', r'\1if (g_pass_depth && g_pass_depth->backend) {', source)
    if n != 1:
        raise ValueError(f'Standalone MB depth capture boundary changed ({n})')
    source, n = re.subn(r'(?m)^([ \t]*)if\s*\([^\n]*MK8_FSR4[^\n]*\)\s*\{[^\n]*\n([ \t]*for \(int c = 3; c < 21; c\+\+\))', r'\1if (true) {\n\2', source)
    if n != 1:
        raise ValueError(f'Standalone MB matrix capture boundary changed ({n})')
    mb_replace('            memcpy(g_fsr_view, u, sizeof g_fsr_view);',
               '''            if (mb_trace_out) {
                fprintf(mb_trace_out,"CAMERA frame=%llu next_draw=%u slot=%d vp=%.0f,%.0f,%.0f,%.0f depth=%p color=%p view=",
                    (unsigned long long)renderer_present_count(),mb_trace_count+1,c-3,
                    st.viewport[0][0],st.viewport[0][1],st.viewport[0][2],st.viewport[0][3],
                    (void*)st.rt.depth,(void*)(st.rt.ncolor?st.rt.color[0]:NULL));
                for(int m=0;m<12;m++) fprintf(mb_trace_out,"%.8g,",u[m]);
                fprintf(mb_trace_out," proj=");
                for(int m=0;m<16;m++) fprintf(mb_trace_out,"%.8g,",u[28+m]);
                fputc(10,mb_trace_out);
            }
            memcpy(g_fsr_view, u, sizeof g_fsr_view);''')
    # Split-screen camera capture and pre-composition dispatch.
    split_helpers = r'''
static NvnTexture *mb_split_color, *mb_split_depth;
static float mb_split_view[12], mb_split_proj[16];
static float mb_solo_geometry[8];
static uint64_t mb_solo_frame=~0ull;
static TexBackend *mb_solo_source;
static bool mb_camera_solo;
bool mk8_mb_solo_geometry(const void *color,float *out){
    memset(out,0,8*sizeof(float));
    if(mb_solo_frame!=renderer_present_count() || mb_mask_frame!=mb_solo_frame ||
       color!=mb_final || mb_source!=mb_solo_source || !mb_solo_geometry[7])return false;
    memcpy(out,mb_solo_geometry,sizeof mb_solo_geometry);
    return true;
}
static uint64_t mb_split_camera_frame = ~0ull;
static float mb_kart_bounds[4], mb_kart_near, mb_kart_far;
static unsigned mb_kart_count;
static uint64_t mb_kart_frame=~0ull;
static void mb_kart_reset(void){mb_kart_count=0;mb_kart_near=1e9f;mb_kart_far=0;
    mb_kart_bounds[0]=mb_kart_bounds[1]=1.f;mb_kart_bounds[2]=mb_kart_bounds[3]=0.f;}
static void mk8_mb_kart_draw(Prog *pr) {
    if(!st.rt.depth || !st.ds[0] || !st.rt.ncolor || st.rt.color[0]!=mb_split_color ||
       st.rt.depth!=mb_split_depth || mb_split_camera_frame!=renderer_present_count() || !pr->vi)return;
    if(mb_kart_frame!=renderer_present_count()){mb_kart_reset();mb_kart_frame=renderer_present_count();}
    Range u=st.ubuf[0][1];if(!u.addr || u.size!=256 || !(pr->vi->cbuf_mask & (1ull<<4)))return;
    uint64_t vs=st.program->stages[0].code_addr;
    if(!vs)return;
    uint64_t vh=hmix(1469598103934665603ull,(const void *)(uintptr_t)(vs+0x30),0x200);
    if(vh!=0x9939ecf2261d5490ull && vh!=0x733143f42b5f56ebull && vh!=0xfb0e6d665e2d1a0aull &&
       vh!=0xa16a1792f5de492bull && vh!=0x11530048361526f4ull && vh!=0xc9140b1dd365054full &&
       vh!=0xfb549335d5c7c37eull && vh!=0x857699ddc625a531ull)return;
    float m[12];memcpy(m,(const void *)(uintptr_t)u.addr,sizeof m);
    float v[3];for(int i=0;i<3;i++)v[i]=mb_split_view[i*4]*m[3]+mb_split_view[i*4+1]*m[7]+mb_split_view[i*4+2]*m[11]+mb_split_view[i*4+3];
    float z=-v[2];if(!(z>24.f && z<90.f))return;
    float x=0.5f+0.5f*mb_split_proj[0]*v[0]/z;
    float y=0.5f-0.5f*mb_split_proj[5]*v[1]/z;
    if(!(x>(mb_camera_solo?0.34f:0.20f) && x<(mb_camera_solo?0.66f:0.80f) && y>0.30f && y<0.92f))return;
    if(x<mb_kart_bounds[0])mb_kart_bounds[0]=x;if(y<mb_kart_bounds[1])mb_kart_bounds[1]=y;
    if(x>mb_kart_bounds[2])mb_kart_bounds[2]=x;if(y>mb_kart_bounds[3])mb_kart_bounds[3]=y;
    if(z<mb_kart_near)mb_kart_near=z;if(z>mb_kart_far)mb_kart_far=z;
    mb_kart_count++;
    if(mb_camera_solo && mb_kart_count>=3){
        memcpy(mb_solo_geometry,mb_kart_bounds,4*sizeof(float));
        mb_solo_geometry[4]=mb_kart_near;mb_solo_geometry[5]=mb_kart_far;
        mb_solo_geometry[6]=(float)mb_kart_count;mb_solo_geometry[7]=1.f;
        mb_solo_frame=renderer_present_count();mb_solo_source=mb_split_color->backend;
    }
}
static uint64_t mb_split_composition_frame = ~0ull;
bool mk8_mb_split_frame(void) { return mb_split_composition_frame==renderer_present_count(); }
static void mk8_mb_split_camera(const float *u) {
    if(!st.rt.depth || !st.rt.ncolor || !st.rt.color[0] || !st.ds[0])return;
    NvnTexture *t=st.rt.color[0];
    if(t->width<320 || t->height<360)return;
    bool solo=t->width*9>=t->height*15 && t->width*9<=t->height*33;
    if(!solo && t->width*9!=t->height*8)return;
    if(solo && (t->width<640 || st.viewport[0][0]!=0 || st.viewport[0][1]!=0))return;
    if(st.viewport[0][2]!=t->width || st.viewport[0][3]!=t->height)return;
    if(mb_split_camera_frame!=renderer_present_count() || mb_split_color!=t || mb_split_depth!=st.rt.depth || mb_camera_solo!=solo){
        mb_kart_reset();mb_kart_frame=renderer_present_count();
    }
    mb_camera_solo=solo;
    mb_split_color=t;mb_split_depth=st.rt.depth;
    memcpy(mb_split_view,u,sizeof mb_split_view);
    memcpy(mb_split_proj,u+28,sizeof mb_split_proj);
    mb_split_camera_frame=renderer_present_count();
    if(mb_trace_out)fprintf(mb_trace_out,"KART_CAMERA frame=%llu next_draw=%u color=%p depth=%p\n",(unsigned long long)mb_split_camera_frame,mb_trace_count+1,(void*)mb_split_color,(void*)mb_split_depth);
}
static void mk8_mb_split_before_draw(Prog *pr) {
    if(mb_camera_solo || g_cur_fs_hash!=0xdd475c2c10ddf381ull || st.rt.depth || !pr->fi ||
       !st.rt.ncolor || !st.rt.color[0] || mb_split_camera_frame!=renderer_present_count())return;
    NvnTexture *dst=st.rt.color[0];
    NvnTexture *src=NULL;
    for(int i=0;i<pr->fi->ntex;i++){
        NvnTexture *t=shader_texture_object(1,&pr->fi->tex[i]);
        if(t==mb_split_color){src=t;break;}
    }
    if(!src || !mb_split_depth || !src->backend || !mb_split_depth->backend ||
       dst->width!=src->width*2 || dst->height!=src->height ||
       st.viewport[0][2]!=src->width || st.viewport[0][3]!=src->height)return;
    unsigned player=st.viewport[0][0]>src->width/2?1:0;
    mb_split_composition_frame=renderer_present_count();
    mk8_mb_trace_event(player?"KART_PROBE_P2":"KART_PROBE_P1",src->backend,mb_split_depth->backend,src->width,src->height);
    TexBackend *b=src->backend,*d=mb_split_depth->backend;
    if(!b->image || !d->image || b->samples!=1 || b->layers!=1 || b->levels!=1 ||
       d->width!=b->width || d->height!=b->height){mb_kart_reset();return;}
    vk_end_pass();
    VkCommandBuffer cmd=vk_cmd();
    float save_view[12],save_proj[16];int save_valid=g_fsr_vp_valid;
    memcpy(save_view,g_fsr_view,sizeof save_view);memcpy(save_proj,g_fsr_proj,sizeof save_proj);
    memcpy(g_fsr_view,mb_split_view,sizeof mb_split_view);memcpy(g_fsr_proj,mb_split_proj,sizeof mb_split_proj);
    g_fsr_vp_valid=1;
    extern VkImageView mk8_mb_split(VkCommandBuffer,TexBackend *,TexBackend *,VkImageView,unsigned,uint64_t,const float *);
    float kart[8]={0};
    if(mb_kart_count>=3 && mb_kart_frame==renderer_present_count()){
        for(int i=0;i<4;i++)kart[i]=mb_kart_bounds[i];
        kart[4]=mb_kart_near;kart[5]=mb_kart_far;kart[6]=(float)mb_kart_count;kart[7]=1.f;
        static bool logged[2];if(!logged[player]){fprintf(stderr,"[vector-mb] geometry candidates P%u count=%u depth=%.1f..%.1f\n",player+1,mb_kart_count,mb_kart_near,mb_kart_far);logged[player]=true;}
    }
    mb_kart_reset();
    VkImageView result=mk8_mb_split(cmd,b,d,mb_hud_view(b),player,renderer_present_count(),kart);
    memcpy(g_fsr_view,save_view,sizeof save_view);memcpy(g_fsr_proj,save_proj,sizeof save_proj);g_fsr_vp_valid=save_valid;
    if(result){
        float pc[8]={(float)b->width,(float)b->height};
        post_pass(cmd,"mb_clean.frag",&result,1,b,pc,false);
        vk_full_barrier(cmd);
        mk8_mb_trace_event(player?"SPLIT_P2":"SPLIT_P1",b,d,b->width,b->height);
    }
    ss_forget();st.rt_dirty=true;
}
'''
    mb_replace('static void draw_(CmdRec *r, bool indexed) {', split_helpers + '\nstatic void draw_(CmdRec *r, bool indexed) {')
    mb_replace('            memcpy(g_fsr_view, u, sizeof g_fsr_view);',
               '            mk8_mb_split_camera(u);\n            memcpy(g_fsr_view, u, sizeof g_fsr_view);')
    mb_replace('    mk8_mb_geometry_trace(pr,r,indexed,k.used_streams,inst);', '    mk8_mb_geometry_trace(pr,r,indexed,k.used_streams,inst);\n    mk8_mb_kart_draw(pr);')
    mb_replace('    mk8_mb_hud_before_draw(pr);',
               '    mk8_mb_split_before_draw(pr);\n    mk8_mb_hud_before_draw(pr);')
    # Only enter the extra path when this very image has a same-frame HUD mask.
    mb_replace('if (!smaa && !fsr && !mk8_temporal_requested()) {',
               'if (!smaa && !fsr && !mk8_temporal_requested() && !mk8_mb_hud_mask(b)) {')
    # Native mode runs before the existing optional temporal branch; no NGX call.
    # Do not replace FSR/SMAA with raw blur: those combinations need a separate composition path.
    anchor = '    if (mk8_temporal_requested()) { extern VkImageView mk8_fsr4_upscale'
    native = '''    if (!mk8_temporal_requested() && !smaa && !fsr && mk8_mb_hud_mask(b)) {
        extern VkImageView mk8_mb_native(VkCommandBuffer, TexBackend *, TexBackend *, VkImageView);
        TexBackend *depth = g_fsr_captured;
        if (depth && (depth->width != b->width || depth->height != b->height)) {
            TexBackend *copy = post_image(22, b->width, b->height, VK_FORMAT_R32_SFLOAT);
            VkImageView dv = vk_image_view(depth, VK_IMAGE_VIEW_TYPE_2D, depth->format, 0, 1, 0, 1,
                                          (VkComponentMapping){0}, VK_IMAGE_ASPECT_COLOR_BIT);
            float pc[8] = {(float)copy->width, (float)copy->height};
            post_pass(cb, "depth_copy.frag", &dv, 1, copy, pc, false);
            depth = copy;
        }
        VkImageView mb = mk8_mb_native(cb, b, depth, v);
        if (mb) { vk_full_barrier(cb); vk_frame_resume(); return mb; }
    }
'''
    mb_replace(anchor, native + anchor)
    mb_replace('static VkImageView post_process(VkCommandBuffer cb, TexBackend *b, double ow_d, double oh_d) {',
               'VkImageView mk8_mb_hud_mask(const void *color);\nstatic VkImageView post_process(VkCommandBuffer cb, TexBackend *b, double ow_d, double oh_d) {')
    ep.write_text(source, encoding='utf-8')

    patch(vulkan / 'device.c', (
        ('void vk_device_fault_report(void) {\n    static int once;\n    if (once++ || !g_fault_ext) return;',
         'void vk_device_fault_report(void) {\n'
         '    extern void mk8_gpu_report_loss(void);\n'
         '    mk8_gpu_report_loss();\n'
         '    static _Atomic int once;\n'
         '    if (atomic_exchange_explicit(&once, 1, memory_order_relaxed) || !g_fault_ext) return;'),
    ))
    shutil.copyfile(RUNTIME / 'support/hang_snapshot.h', runtime / 'mk8_hang_snapshot.h')
    patch(runtime / 'kernel.h', (
        ('    bool started, finished;', '    _Atomic bool started;\n    bool finished;'),
        ('    uint32_t last_svc;', '    _Atomic uint64_t report_svc;  // guest offset, SVC number and in-progress bit\n'
                                 '    _Atomic uint32_t last_svc;'),
    ))
    patch(runtime / 'kernel.c', (
        ('    pthread_cond_init(&t->cond, NULL);',
         '    atomic_init(&t->started, false);\n'
         '    atomic_init(&t->last_svc, 0);\n'
         '    atomic_init(&t->report_svc, 0);\n'
         '    pthread_cond_init(&t->cond, NULL);'),
        ('        t_cur->last_svc = imm | 0x100;',
         '        uint64_t offset = pc >= GUEST_LO && pc < GUEST_HI ? pc - GUEST_LO : 0;\n'
         '        atomic_store_explicit(&t_cur->report_svc, (offset << 9) | (imm & 0xff) | 0x100, memory_order_relaxed);\n'
         '        t_cur->last_svc = imm | 0x100;'),
        ('    if (t_cur) t_cur->last_svc &= 0xFF;',
         '    if (t_cur) {\n'
         '        uint64_t svc = atomic_load_explicit(&t_cur->report_svc, memory_order_relaxed);\n'
         '        atomic_store_explicit(&t_cur->report_svc, svc & ~0x100ull, memory_order_relaxed);\n'
         '        t_cur->last_svc &= 0xFF;\n'
         '    }'),
        ('// Every guest thread: where it is and what it waits for',
         '#include "mk8_hang_snapshot.h"\n\n// Every guest thread: where it is and what it waits for'),
    ))
    patch(runtime / 'main.c', (
        ('    rt_paths_init();  // the data root becomes the working directory (runtime/paths.h)',
         '    rt_paths_init();  // the data root becomes the working directory (runtime/paths.h)\n'
         '    { extern void mk8_start_hang_report_worker(void); mk8_start_hang_report_worker(); }'),
    ))
