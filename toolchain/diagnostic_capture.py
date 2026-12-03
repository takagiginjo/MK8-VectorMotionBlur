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
         "static void mk8_mb_trace_draw(void) {\n    static int enabled = -1;\n    static uint64_t frame = ~0ull;\n    static unsigned count, captures;\n    static FILE *out;\n    if (enabled < 0) enabled = 1;\n    if (!enabled || captures >= 3) return;\n    uint64_t now = renderer_present_count();\n    // A marker in the game working directory allows capture during a race.\n    if (now != frame) {\n        frame = now;\n        count = 0;\n        if (out) { fclose(out); out = NULL; captures++; }\n        if (captures >= 3) return;\n        FILE *trigger = fopen(\"vector-mb-capture.txt\", \"r\");\n        if (trigger) {\n            fclose(trigger);\n            remove(\"vector-mb-capture.txt\");\n            out = fopen(\"vector-mb-trace.log\", \"a\");\n            if (out) fprintf(out, \"FRAME %llu\\n\", (unsigned long long)now);\n        }\n    }\n    if (!out || count++ >= 12000) return;\n    fprintf(out, \"DRAW %u fs=%016llx depth=%p ds=%d/%d vp=%.0f,%.0f,%.0f,%.0f\",\n        count, (unsigned long long)(st.program->stages[1].code_addr ? g_cur_fs_hash : 0),\n        (void*)st.rt.depth, (int)st.ds[0], (int)st.ds[1], st.viewport[0][0], st.viewport[0][1],\n        st.viewport[0][2], st.viewport[0][3]);\n    for (int i=0;i<st.rt.ncolor;i++) if(st.rt.color[i])\n        fprintf(out,\" c%d=%p/%ux%u/f%x\",i,(void*)st.rt.color[i],st.rt.color[i]->width,st.rt.color[i]->height,st.rt.color[i]->format);\n    fputc('\\n',out);\n}\nstatic void draw_(CmdRec *r, bool indexed) {"),
        ('    stat_draws++;', '    mk8_mb_trace_draw();\n    mk8_gpu_record_draw(st.program->stages[1].code_addr ? g_cur_fs_hash : 0);\n'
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
