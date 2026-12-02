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

# ---------- SUSFS / inline hooks ----------
def _has(path, needle):
    try:
        return needle in open(os.path.join(ROOT, path), encoding="utf-8", errors="surrogateescape").read()
    except FileNotFoundError:
        return False


if not _has("fs/read_write.c", "ksu_handle_sys_read"):
    rep(
        "fs/read_write.c",
        """SYSCALL_DEFINE3(read, unsigned int, fd, char __user *, buf, size_t, count)
{
	struct fd f = fdget_pos(fd);
	ssize_t ret = -EBADF;
""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
extern __attribute__((cold)) int ksu_handle_sys_read(unsigned int fd,
				char __user **buf_ptr, size_t *count_ptr);
#endif

SYSCALL_DEFINE3(read, unsigned int, fd, char __user *, buf, size_t, count)
{
	struct fd f = fdget_pos(fd);
	ssize_t ret = -EBADF;

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_sys_read(fd, &buf, &count);
#endif
""",
    )

if not _has("fs/stat.c", "INODE_STATE_SUS_KSTAT"):
    rep(
        "fs/stat.c",
        """#include <linux/pagemap.h>

#include <asm/uaccess.h>
#include <asm/unistd.h>
""",
        """#include <linux/pagemap.h>
#if defined(CONFIG_KSU_SUSFS_SUS_KSTAT) || defined(CONFIG_KSU_SUSFS_SUS_MOUNT)
#include <linux/susfs_def.h>
#endif

#include <asm/uaccess.h>
#include <asm/unistd.h>

#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT
extern void susfs_sus_ino_for_generic_fillattr(unsigned long ino, struct kstat *stat);
#endif
""",
    )
    rep(
        "fs/stat.c",
        """void generic_fillattr(struct inode *inode, struct kstat *stat)
{
	stat->dev = inode->i_sb->s_dev;""",
        """void generic_fillattr(struct inode *inode, struct kstat *stat)
{
#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT
	if (likely(current->susfs_task_state & TASK_STRUCT_NON_ROOT_USER_APP_PROC) &&
			unlikely(inode->i_state & INODE_STATE_SUS_KSTAT)) {
		susfs_sus_ino_for_generic_fillattr(inode->i_ino, stat);
		stat->mode = inode->i_mode;
		stat->rdev = inode->i_rdev;
		stat->uid = inode->i_uid;
		stat->gid = inode->i_gid;
		return;
	}
#endif
	stat->dev = inode->i_sb->s_dev;""",
    )

if not _has("fs/stat.c", "ksu_handle_vfs_fstat"):
    rep(
        "fs/stat.c",
        """	if (f.file) {
		error = vfs_getattr(&f.file->f_path, stat,
				    request_mask, query_flags);
		fdput(f);
	}
	return error;
}
EXPORT_SYMBOL(vfs_statx_fd);""",
        """#ifdef CONFIG_KSU_SUSFS
extern void ksu_handle_vfs_fstat(int fd, loff_t *kstat_size_ptr);
#endif
	if (f.file) {
		error = vfs_getattr(&f.file->f_path, stat,
				    request_mask, query_flags);
		fdput(f);
	}
#ifdef CONFIG_KSU_SUSFS
	if (!error)
		ksu_handle_vfs_fstat(fd, &stat->size);
#endif
	return error;
}
EXPORT_SYMBOL(vfs_statx_fd);""",
    )

if not _has("kernel/sys.c", "ksu_handle_setresuid"):
    rep(
        "kernel/sys.c",
        """SYSCALL_DEFINE3(setresuid, uid_t, ruid, uid_t, euid, uid_t, suid)""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
extern int ksu_handle_setresuid(uid_t ruid, uid_t euid, uid_t suid);
#endif

SYSCALL_DEFINE3(setresuid, uid_t, ruid, uid_t, euid, uid_t, suid)""",
    )
    rep(
        "kernel/sys.c",
        """	int retval;
	kuid_t kruid, keuid, ksuid;

	kruid = make_kuid(ns, ruid);""",
        """	int retval;
	kuid_t kruid, keuid, ksuid;

#ifdef CONFIG_KSU_MANUAL_HOOK
	(void)ksu_handle_setresuid(ruid, euid, suid);
#endif
	kruid = make_kuid(ns, ruid);""",
    )

if not _has("drivers/input/input.c", "ksu_handle_input_handle_event"):
    rep(
        "drivers/input/input.c",
        """void input_event(struct input_dev *dev,
		 unsigned int type, unsigned int code, int value)
{
	unsigned long flags;
""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
extern __attribute__((cold)) int ksu_handle_input_handle_event(
			unsigned int *type, unsigned int *code, int *value);
#endif

void input_event(struct input_dev *dev,
		 unsigned int type, unsigned int code, int value)
{
	unsigned long flags;

#ifdef CONFIG_KSU_MANUAL_HOOK
	ksu_handle_input_handle_event(&type, &code, &value);
#endif
""",
    )

print("susfs/inline hooks applied")
