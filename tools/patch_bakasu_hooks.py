#!/usr/bin/env python3
"""为 4.9 内核（LineageOS enchilada）打 BakaSU 手动 hook 补丁。"""
import os
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "kernel"


def rep(path, old, new):
    p = os.path.join(ROOT, path)
    with open(p, encoding="utf-8", errors="surrogateescape") as f:
        s = f.read()
    if old not in s:
        print("[FAIL] anchor not found: %s" % path)
        print("---- anchor ----")
        print(old[:300])
        sys.exit(1)
    if s.count(old) != 1:
        print("[WARN] anchor appears %d times: %s" % (s.count(old), path))
    s = s.replace(old, new, 1)
    with open(p, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(s)
    print("[OK] patched %s" % path)


# ---------- fs/stat.c ----------
rep(
    "fs/stat.c",
    "SYSCALL_DEFINE4(newfstatat, int, dfd, const char __user *, filename,",
    """#ifdef CONFIG_KSU_MANUAL_HOOK
__attribute__((hot))
extern int ksu_handle_stat(int *dfd, const char __user **filename_user, int *flags);
extern void ksu_handle_newfstat_ret(unsigned int *fd, struct stat __user **statbuf_ptr);
#if defined(__ARCH_WANT_STAT64) || defined(__ARCH_WANT_COMPAT_STAT64)
extern void ksu_handle_fstat64_ret(unsigned long *fd, struct stat64 __user **statbuf_ptr);
#endif
#endif

SYSCALL_DEFINE4(newfstatat, int, dfd, const char __user *, filename,""",
)

rep(
    "fs/stat.c",
    """	struct kstat stat;
	int error;

	error = vfs_fstatat(dfd, filename, &stat, flag);""",
    """	struct kstat stat;
	int error;

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_stat(&dfd, &filename, &flag);
#endif
	error = vfs_fstatat(dfd, filename, &stat, flag);""",
)

rep(
    "fs/stat.c",
    """	struct kstat stat;
	int error;

	error = vfs_fstatat(dfd, filename, &stat, flag);
	if (error)
		return error;
	return cp_new_stat64(&stat, statbuf);""",
    """	struct kstat stat;
	int error;

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_stat(&dfd, &filename, &flag);
#endif
	error = vfs_fstatat(dfd, filename, &stat, flag);
	if (error)
		return error;
	return cp_new_stat64(&stat, statbuf);""",
)

rep(
    "fs/stat.c",
    """SYSCALL_DEFINE2(fstat64, unsigned long, fd, struct stat64 __user *, statbuf)
{
	struct kstat stat;
	int error = vfs_fstat(fd, &stat);

	if (!error)
		error = cp_new_stat64(&stat, statbuf);

	return error;
}""",
    """SYSCALL_DEFINE2(fstat64, unsigned long, fd, struct stat64 __user *, statbuf)
{
	struct kstat stat;
	int error = vfs_fstat(fd, &stat);

	if (!error)
		error = cp_new_stat64(&stat, statbuf);

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_fstat64_ret(&fd, &statbuf);
#endif
	return error;
}""",
)

rep(
    "fs/stat.c",
    """	if (!error)
		error = cp_new_stat(&stat, statbuf);

	return error;""",
    """	if (!error)
		error = cp_new_stat(&stat, statbuf);

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_newfstat_ret(&fd, &statbuf);
#endif
	return error;""",
)

# ---------- fs/exec.c ----------
rep(
    "fs/exec.c",
    "static int do_execveat_common(int fd, struct filename *filename,",
    """#ifdef CONFIG_KSU_MANUAL_HOOK
__attribute__((hot))
extern int ksu_handle_execveat(int *fd, struct filename **filename_ptr,
				void *argv, void *envp, int *flags);
__attribute__((hot))
extern int ksu_handle_post_execveat(int *fd, struct filename **filename_ptr,
				void *argv, void *envp, int *flags, int *retval);
#endif

static int do_execveat_common(int fd, struct filename *filename,""",
)

rep(
    "fs/exec.c",
    """	struct files_struct *displaced;
	int retval;

	if (IS_ERR(filename))""",
    """	struct files_struct *displaced;
	int retval;

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_execveat(&fd, &filename, &argv, &envp, &flags);
#endif
	if (IS_ERR(filename))""",
)

rep(
    "fs/exec.c",
    """out_ret:
	putname(filename);
	return retval;""",
    """out_ret:
#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_post_execveat(&fd, &filename, &argv, &envp, &flags, &retval);
#endif
	putname(filename);
	return retval;""",
)

# ---------- fs/open.c ----------
rep(
    "fs/open.c",
    "SYSCALL_DEFINE3(faccessat, int, dfd, const char __user *, filename, int, mode)",
    """#ifdef CONFIG_KSU_MANUAL_HOOK
__attribute__((hot))
extern int ksu_handle_faccessat(int *dfd, const char __user **filename_user,
				int *mode, int *flags);
#endif

SYSCALL_DEFINE3(faccessat, int, dfd, const char __user *, filename, int, mode)""",
)

rep(
    "fs/open.c",
    """	int res;
	unsigned int lookup_flags = LOOKUP_FOLLOW;

	if (mode & ~S_IRWXO)""",
    """	int res;
	unsigned int lookup_flags = LOOKUP_FOLLOW;

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_faccessat(&dfd, &filename, &mode, NULL);
#endif
	if (mode & ~S_IRWXO)""",
)

# ---------- kernel/reboot.c ----------
rep(
    "kernel/reboot.c",
    """SYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,
		void __user *, arg)""",
    """#ifdef CONFIG_KSU_MANUAL_HOOK
extern int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd, void __user **arg);
#endif

SYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,
		void __user *, arg)""",
)

rep(
    "kernel/reboot.c",
    """	char buffer[256];
	int ret = 0;

	/* We only trust the superuser with rebooting the system. */""",
    """	char buffer[256];
	int ret = 0;

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_sys_reboot(magic1, magic2, cmd, &arg);
#endif
	/* We only trust the superuser with rebooting the system. */""",
)

print("all hooks applied")
