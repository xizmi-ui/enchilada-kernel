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
