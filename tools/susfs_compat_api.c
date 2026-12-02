/*
 * 旧版 SUSFS(4.9) 缺失的新 API 桩函数。
 *
 * BakaSU v4.2 的 setuid/umount hook 直接引用了新版 SUSFS 才有的
 * per-task 状态接口和 susfs_extra_works 工作队列。
 * 这里给出可链接的实现：
 *   - no_su / umounted 状态：用 task_struct 里的保留位记录，避免完全空实现
 *   - susfs_extra_works：注册一个空工作项，保证 schedule_work 安全
 */
#include <linux/kernel.h>
#include <linux/sched.h>
#include <linux/workqueue.h>
#include <linux/init.h>

#ifdef CONFIG_KSU_SUSFS

struct work_struct susfs_extra_works;

static void susfs_extra_work_fn(struct work_struct *work)
{
	/* 新版 SUSFS 用来做挂起任务等清理，旧版没有对应逻辑，保持空实现 */
}

static int __init susfs_extra_works_init(void)
{
	INIT_WORK(&susfs_extra_works, susfs_extra_work_fn);
	return 0;
}
late_initcall(susfs_extra_works_init);

/*
 * BIT0 表示“当前是 su 进程”。
 * 默认 0 → 非 su，等价于“no_su = true”，这样内核线程（如 init）
 * 在 faccessat/execve 等 hook 里会走早期返回，不会拿内核指针当用户指针用。
 */
void susfs_set_current_proc_no_su(void)
{
	clear_bit(0, (unsigned long *)&current->susfs_task_state);
}

void susfs_clear_current_proc_no_su(void)
{
	set_bit(0, (unsigned long *)&current->susfs_task_state);
}

bool susfs_is_current_proc_no_su(void)
{
	return !test_bit(0, (unsigned long *)&current->susfs_task_state);
}

void susfs_set_current_proc_umounted(void)
{
	set_bit(1, (unsigned long *)&current->susfs_task_state);
}

void susfs_set_current_proc_umounted_for_zygote_next(void)
{
	set_bit(2, (unsigned long *)&current->susfs_task_state);
}

bool susfs_is_current_proc_umounted(void)
{
	return test_bit(1, (unsigned long *)&current->susfs_task_state);
}

/* 新版才有的辅助接口：旧版没有对应数据，做空实现 */
void susfs_parse_priority_app_strings(void) {}
void susfs_parse_sus_path_app_strings(void) {}
void susfs_start_sdcard_monitor_fn(void) {}

int susfs_add_sus_avd_allowed_by_type(u32 s_type, u32 t_type, u32 c_type,
				      u32 orig_avd_allowed)
{
	return 0;
}

#endif /* CONFIG_KSU_SUSFS */
