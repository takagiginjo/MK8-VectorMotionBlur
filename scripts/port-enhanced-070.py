"""Port v0.20 onto the exact upstream 0.7.0 tree, failing on unexpected conflicts."""
import subprocess
from pathlib import Path
import re

BASE="9c4fdf50ef58ef13fbc452c632ec4756423254d4"
MOD="469a17f085401d0ebb82ebf8ab0f93de7fa8c4ac"
UP="b82642c597ae23a047ab7645f10525143fa006e0"
def git(*args, **kw):
    return subprocess.check_output(["git",*args], **kw)
def get(ref,p):
    return git("show",f"{ref}:{p}").decode("utf-8")
def replace(s,a,b):
    if s.count(a)!=1: raise RuntimeError("Unexpected port boundary: "+a[:100])
    return s.replace(a,b)
git("fetch","--no-tags","https://github.com/Vnnc1/MK8-online.git",UP)
# Keep the branch's workflow and migration script; take upstream tracked files as the base.
changed=git("diff","--name-only",BASE,MOD).decode().splitlines()
up_changed=set(git("diff","--name-only",BASE,UP).decode().splitlines())
overlap=set(changed)&up_changed
expected={"apps/launcher/src/game_session.rs","crates/installer/src/lib.rs","runtime/mk8/support/settings_catalog.h"}
if overlap!=expected: raise RuntimeError(f"Unexpected overlaps: {overlap}")
# Materialize upstream into working tree, including deletions, then restore mod-only files.
git("read-tree","--reset","-u",UP)
for p in changed:
    if p in overlap: continue
    dest=Path(p);dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(git("show",f"{MOD}:{p}"))
for p in expected:
    s=get(UP,p); m=get(MOD,p)
    if p.endswith("game_session.rs"):
        anchor='    .map_err(|e| format!("validate game installation: {e}"))?;'
        call=m[m.index("    #[cfg(windows)]\n    install_root_runtime_override("):m.index("    crate::vulkan::check")]
        s=replace(s,anchor,anchor+"\n"+call.rstrip())
        helper=m[m.index("/// Private development builds:"):m.index("fn ctgp_menu_overlay")]
        s=replace(s,"fn ctgp_menu_overlay",helper+"fn ctgp_menu_overlay")
    elif p.endswith("lib.rs"):
        # Preserve upstream DLC verification and all guest hashes; allow the explicit local host override.
        s=replace(s,"    verify(&install.executable)?;",'''    if verify(&install.executable).is_err() {
        // Only permit the explicitly supplied local host when its bytes match the installed host.
        let launcher = std::env::current_exe().map_err(|e| e.to_string())?;
        let override_path = launcher.with_file_name("mk8drecomp.exe");
        if override_path == install.executable.path || !override_path.is_file()
            || fs::read(&override_path).map_err(|e| e.to_string())? != fs::read(&install.executable.path).map_err(|e| e.to_string())? {
            verify(&install.executable)?;
        }
    }''')
        # Keep all remaining file checks (including DLC). Only exempt the exact host file if duplicated.
        s=replace(s,"        verify(file)?;\n    }\n    let romfs", "        if file.path != install.executable.path { verify(file)?; }\n    }\n    let romfs")
    else:
        start=m.index('    S(RESET, CONTROLS,')
        end=m.index("\n\n#define MK8_FIELD_ID",start)
        original=get(BASE,p)
        old=original[original.index('    S(RESET, CONTROLS,'):original.index("\n\n#define MK8_FIELD_ID")]
        s=replace(s,old,m[start:end])
    Path(p).write_text(s,encoding="utf-8",newline="\n")
# Include the very same freshly built host that the launcher embeds.
p=Path("scripts/package-launcher.py");s=p.read_text(encoding="utf-8")
s=replace(s,"            archive.write(launcher, LAUNCHER)","            archive.write(launcher, LAUNCHER)\n            archive.write(ROOT / 'prebuilt/host/mk8drecomp.exe', 'mk8drecomp.exe')")
p.write_text(s,encoding="utf-8",newline="\n")
print("Merged upstream 0.7.0 with v0.20 enhancements; host and launcher packaging enabled.")
