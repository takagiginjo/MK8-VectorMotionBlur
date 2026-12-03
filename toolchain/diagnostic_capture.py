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
         "static uint64_t mb_trace_frame = ~0ull;\nstatic unsigned mb_trace_count, mb_trace_frames;\nstatic bool mb_trace_armed;\nstatic FILE *mb_trace_out;\nstatic void mk8_mb_trace_tick(void) {\n    uint64_t now = renderer_present_count();\n    if (now == mb_trace_frame) return;\n    mb_trace_frame = now;\n    mb_trace_count = 0;\n    if (mb_trace_out) {\n        fflush(mb_trace_out);\n        if (++mb_trace_frames >= 4) {\n            fclose(mb_trace_out); mb_trace_out = NULL;\n        } else fprintf(mb_trace_out,\"FRAME %llu\\n\",(unsigned long long)now);\n    }\n    if (!mb_trace_out && !mb_trace_armed) {\n        FILE *trigger = fopen(\"vector-mb-capture.txt\",\"r\");\n        if (trigger) {\n            fclose(trigger); remove(\"vector-mb-capture.txt\"); mb_trace_armed=true;\n        }\n    }\n}\nvoid mk8_mb_trace_event(const char *event, const void *color, const void *depth, unsigned w, unsigned h) {\n    mk8_mb_trace_tick();\n    if (mb_trace_out) {\n        fprintf(mb_trace_out,\"EVENT %s frame=%llu after_draw=%u color=%p depth=%p size=%ux%u\\n\",event,(unsigned long long)mb_trace_frame,mb_trace_count,color,depth,w,h);\n        fflush(mb_trace_out);\n    }\n}\nstatic void mk8_mb_trace_draw(Prog *pr) {\n    mk8_mb_trace_tick();\n    if (mb_trace_armed && st.rt.depth && st.ds[0] && st.rt.ncolor && st.rt.color[0]) {\n        mb_trace_out=fopen(\"vector-mb-trace.log\",\"w\");\n        mb_trace_armed=false; mb_trace_frames=0; mb_trace_count=0;\n        if(mb_trace_out) fprintf(mb_trace_out,\"TRACE v2: depth-backed trigger\\nFRAME %llu (partial start)\\n\",(unsigned long long)mb_trace_frame);\n    }\n    if (!mb_trace_out || mb_trace_count>=12000) return;\n    fprintf(mb_trace_out,\"DRAW %u fs=%016llx depth=%p ds=%d/%d vp=%.0f,%.0f,%.0f,%.0f\",\n        ++mb_trace_count,(unsigned long long)(st.program->stages[1].code_addr?g_cur_fs_hash:0),\n        (void*)st.rt.depth,(int)st.ds[0],(int)st.ds[1],st.viewport[0][0],st.viewport[0][1],st.viewport[0][2],st.viewport[0][3]);\n    for(int i=0;i<st.rt.ncolor;i++) if(st.rt.color[i])\n        fprintf(mb_trace_out,\" c%d=%p/%ux%u/f%x backend=%p\",i,(void*)st.rt.color[i],st.rt.color[i]->width,st.rt.color[i]->height,st.rt.color[i]->format,(void*)st.rt.color[i]->backend);\n    ShaderInfo *infos[2]={pr->vi,pr->fi};\n    for(int s=0;s<2;s++) for(int i=0;i<(infos[s]?infos[s]->ntex:0);i++) {\n        NvnTexture *t=shader_texture_object(s,&infos[s]->tex[i]);\n        if(t) fprintf(mb_trace_out,\" tex%d.%d=%p/%ux%u backend=%p\",s,i,(void*)t,t->width,t->height,(void*)t->backend);\n    }\n    fputc('\\n',mb_trace_out);\n}\nstatic void draw_(CmdRec *r, bool indexed) {"),
        ('    stat_draws++;', '    mk8_mb_trace_draw(pr);\n    mk8_gpu_record_draw(st.program->stages[1].code_addr ? g_cur_fs_hash : 0);\n'
                              '    stat_draws++;'),
        ('    stat_passes++;', '    mk8_gpu_pending.passes++;\n    stat_passes++;'),
        ('    stat_dispatches++;', '    mk8_gpu_pending.dispatches++;\n    stat_dispatches++;'),
    ))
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
