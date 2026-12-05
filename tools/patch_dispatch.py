"""把 BakaSU 新版 SUSFS supercall 调度层适配到旧版 susfs4ksu(kernel-4.9) API。

旧 API：susfs_xxx(struct st_xxx __user *) -> int
新调度：susfs_xxx(void __user **arg)

做法：
1. 删除旧内核没有对应实现的命令分支
2. 其余调用改为把 *arg 强转成旧结构体指针
"""
import os
import sys

ROOT = sys.argv[1]
path = os.path.join(ROOT, "drivers/kernelsu/supercall/dispatch.c")

with open(path, encoding="utf-8") as f:
    src = f.read()

DROPPED = [
    "CMD_SUSFS_ADD_SUS_PATH_LOOP",
    "CMD_SUSFS_SET_SUS_PATH_UID_FILTER",
    "CMD_SUSFS_HIDE_SUS_MNTS_FOR_NON_SU_PROCS",
    "CMD_SUSFS_ADD_SUS_MAP",
    "CMD_SUSFS_SET_PRIORITY_UID_FILTER",
    "CMD_SUSFS_ENABLE_AVC_LOG_SPOOFING",
    "CMD_SUSFS_SHOW_ENABLED_FEATURES",
    "CMD_SUSFS_SHOW_VARIANT",
    "CMD_SUSFS_SHOW_VERSION",
]


def remove_case(text, cmd):
    i = text.find("case " + cmd + ":")
    if i < 0:
        print("[SKIP] case not found: " + cmd)
        return text
    j = text.find("\n    }", i)
    if j < 0:
        raise SystemExit("cannot find end of case " + cmd)
    print("[DEL] " + cmd)
    return text[:i] + text[j + len("\n    }"):]


for c in DROPPED:
    src = remove_case(src, c)

REPLACEMENTS = [
    ("susfs_add_sus_path(arg);",
     "susfs_add_sus_path((struct st_susfs_sus_path __user *)(*arg));"),
    ("susfs_add_sus_kstat(arg);",
     "susfs_add_sus_kstat((struct st_susfs_sus_kstat __user *)(*arg));"),
    ("susfs_update_sus_kstat(arg);",
     "susfs_update_sus_kstat((struct st_susfs_sus_kstat __user *)(*arg));"),
    ("susfs_set_uname(arg);",
     "susfs_set_uname((struct st_susfs_uname __user *)(*arg));"),
    ("susfs_add_open_redirect(arg);",
     "susfs_add_open_redirect((struct st_susfs_open_redirect __user *)(*arg));"),
    ("susfs_set_cmdline_or_bootconfig(arg);",
     "susfs_set_cmdline_or_bootconfig((char __user *)(*arg));"),
    ("susfs_enable_log(arg);",
     "{ bool __en = false; if (!copy_from_user(&__en, *arg, sizeof(__en))) susfs_set_log(__en); }"),
]

for old, new in REPLACEMENTS:
    if old in src:
        src = src.replace(old, new)
        print("[OK] " + old)
    else:
        print("[SKIP] not found: " + old)

# susfs_set_log 需要 bool，确认头文件已包含
with open(path, "w", encoding="utf-8") as f:
    f.write(src)

# 旧版 susfs.h 没有 SUSFS_MAGIC，补上（BakaSU 用 0xFAFAFAFA 路由 SUSFS 命令）
hdr = os.path.join(ROOT, "include/linux/susfs.h")
with open(hdr, encoding="utf-8") as f:
    h = f.read()
if "SUSFS_MAGIC" not in h:
    h += "\n#ifndef SUSFS_MAGIC\n#define SUSFS_MAGIC 0xFAFAFAFA\n#endif\n"
    with open(hdr, "w", encoding="utf-8") as f:
        f.write(h)
    print("[OK] SUSFS_MAGIC added to susfs.h")
else:
    print("[SKIP] SUSFS_MAGIC already present")


# 把兼容桩加进 fs/Makefile
mk = os.path.join(ROOT, "fs/Makefile")
with open(mk, encoding="utf-8") as f:
    m = f.read()
if "susfs_compat_api.o" not in m:
    m += "\nobj-$(CONFIG_KSU_SUSFS) += susfs_compat_api.o\n"
    with open(mk, "w", encoding="utf-8") as f:
        f.write(m)
    print("[OK] susfs_compat_api.o added to fs/Makefile")
else:
    print("[SKIP] fs/Makefile already has compat api")

print("dispatch compat done")

# ---------- 把 KSU_SUSFS 从 choice 里移出来，允许和 MANUAL_HOOK 共存 ----------
kc = os.path.join(ROOT, "KernelSU/kernel/Kconfig")
kc = os.path.normpath(kc)
with open(kc, encoding="utf-8") as f:
    kt = f.read()

if "config KSU_SUSFS" in kt:
    i = kt.index("config KSU_SUSFS")
    j = kt.index("endchoice", i)
    block = kt[i:j]
    # 去掉 choice 内的块
    kt = kt[:i] + kt[j:]
    # 规整依赖
    lines = []
    for line in block.splitlines():
        st = line.strip()
        if st.startswith("depends on THREAD_INFO_IN_TASK"):
            line = "	depends on KSU && 64BIT"
        elif st.startswith("bool "):
            line = line.replace('"SUSFS Inline Hook"', '"SUSFS support (manual hook compatible)"')
        lines.append(line)
    block = "\n".join(lines).rstrip() + "\n\n"
    # 插到 endchoice 之后
    k = kt.index("endchoice") + len("endchoice")
    kt = kt[:k] + "\n\n" + block + kt[k:]
    with open(kc, "w", encoding="utf-8") as f:
        f.write(kt)
    print("[OK] KSU_SUSFS moved out of hooking-method choice")
else:
    print("[SKIP] KSU_SUSFS already outside choice")

print("kconfig patched")

NL = chr(10)
# ---------- 4.9 ABI 修正：SUSFS 分支的新 struct filename ABI 不可用 ----------
sc = os.path.join(ROOT, "KernelSU/kernel/feature/sucompat.c")
with open(sc, encoding="utf-8") as f:
    src = f.read()

pairs = [
    ("#ifdef CONFIG_KSU_SUSFS" + NL + "int ksu_handle_faccessat(",
     "#if 0 /* 4.9: legacy user-pointer ABI */" + NL + "int ksu_handle_faccessat("),
    ("#ifdef CONFIG_KSU_SUSFS" + NL + "int ksu_handle_stat(",
     "#if 0 /* 4.9: legacy user-pointer ABI */" + NL + "int ksu_handle_stat("),
]
for old, new in pairs:
    if old in src:
        src = src.replace(old, new, 1)
        print("[OK] sucompat ABI fixed:", old.split(NL)[1][:40])
    else:
        print("[SKIP] pattern not found:", old.split(NL)[1][:40])

with open(sc, "w", encoding="utf-8") as f:
    f.write(src)

# 头文件里的原型也要一起改，否则 conflicting types
sh = os.path.join(ROOT, "KernelSU/kernel/feature/sucompat.h")
with open(sh, encoding="utf-8") as f:
    hdr = f.read()
if "#ifdef CONFIG_KSU_SUSFS" + NL + "int ksu_handle_faccessat(" in hdr:
    hdr = hdr.replace("#ifdef CONFIG_KSU_SUSFS" + NL + "int ksu_handle_faccessat(",
                      "#if 0 /* 4.9: legacy user-pointer ABI */" + NL + "int ksu_handle_faccessat(", 1)
    with open(sh, "w", encoding="utf-8") as f:
        f.write(hdr)
    print("[OK] sucompat.h prototypes switched to legacy ABI")
else:
    print("[SKIP] sucompat.h pattern not found")
print("sucompat patched")

# ---------- 调试：记录 reboot-magic 调用 ----------
sc2 = os.path.join(ROOT, "KernelSU/kernel/supercall/supercall.c")
with open(sc2, encoding="utf-8") as f:
    scs = f.read()
sig = "int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd, void __user **arg)"
if "KSUDBG reboot" not in scs and sig in scs:
    dbg = chr(9) + 'pr_info("KSUDBG reboot magic1=0x%x magic2=0x%x cmd=0x%x uid=%d pid=%d\n",' + NL
    dbg += chr(9) + chr(9) + "magic1, magic2, cmd, ksu_get_uid_t(current_uid()), current->pid);" + NL
    scs = scs.replace(sig + NL + "{", sig + NL + "{" + NL + dbg, 1)
    with open(sc2, "w", encoding="utf-8") as f:
        f.write(scs)
    print("[OK] reboot-magic debug print added")
else:
    print("[SKIP] debug print already present or signature not found")
