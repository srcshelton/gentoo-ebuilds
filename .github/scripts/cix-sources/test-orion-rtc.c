// SPDX-License-Identifier: GPL-2.0-only
/* From the firmware coordinator's RTMX worker cases, using the real worker. */
#include <assert.h>
#include <errno.h>
#include <setjmp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int efi_status_t, efi_time_cap_t, efi_bool_t, efi_char16_t;
typedef int efi_guid_t, efi_capsule_header_t, u32, u64;
typedef void *acpi_handle;
typedef struct { int day, hour, minute; } efi_time_t;
static acpi_handle rtmx, alarm_event;
static char lock, event;
static bool broken, efi_rts_abandoned, active, sleeping, held, inside;
static int acquired, released, called, done, error, wake;
static jmp_buf parked;
enum { OK, BUSY, ABANDON_WAIT, DISABLE, ABANDON_CALL, RELEASE_ERROR, EFI_ERROR };
struct work_struct { int unused; };
static struct {
	const union efi_rts_args *args;
	int status, efi_rts_id;
} efi_rts_work;
static void *efi_runtime_lock_owner;
#define __efiapi
#define __nocfi
#define current ((void *)42)
#define EFI_SUCCESS 0
#define EFI_NOT_FOUND 1
#define EFI_DEVICE_ERROR 7
#define IS_ENABLED(x) 1
#define CONFIG_ACPI_PRMT
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, y) ((x) = (y))
#define smp_load_acquire(p) (*(p))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define acpi_disabled false
#define orion_board() true
#define ACPI_SUCCESS(x) ((x) == 0)
#define efi_enabled(x) active
#define pm_suspend_in_progress() sleeping
#define pm_system_irq_wakeup(irq) (wake = (irq))
#define pr_err(...) abort()
#define arch_efi_call_virt_setup() do { assert(!inside); inside = true; } while (0)
#define arch_efi_call_virt_teardown() do { assert(inside); inside = false; } while (0)
#define efi_call_virt_save_flags() 0
#define efi_call_virt_check_flags(x, y) assert(!(x) && inside)
#define efi_call_virt(...) invoke()
#define arch_efi_call_virt(...) invoke()
#define complete(x) do { assert(!inside && !held); done++; } while (0)
#define efi_rts_park_worker() longjmp(parked, 1)

static int acpi_acquire_mutex(void *h, char *path, int ms)
{
	assert(h == &lock && !path && ms == 50 && !held && !inside);
	acquired++;
	if (error == BUSY)
		return 1;
	if (error == ABANDON_WAIT)
		efi_rts_abandoned = true;
	if (error == DISABLE)
		active = false;
	held = true;
	return 0;
}

static int acpi_release_mutex(void *h, char *path)
{
	assert(h == &lock && !path && held && !inside);
	released++;
	held = false;
	return error == RELEASE_ERROR;
}

static int invoke(void)
{
	assert(inside && active && !efi_rts_abandoned);
	called++;
	if (error == ABANDON_CALL)
		efi_rts_abandoned = true;
	return error == EFI_ERROR ? 42 : EFI_SUCCESS;
}

struct device { int unused; };
struct timerqueue_node { int expires; };
struct rtc_timer { struct timerqueue_node node; int enabled; };
struct rtc_device { struct rtc_timer aie_timer; int timerqueue, flags, ops_lock, features[1]; };
struct rtc_time { int tm_mday, tm_hour, tm_min, tm_sec, tm_mon, tm_year; };
static struct rtc_device clockdev;
static struct timerqueue_node deadline;
static efi_time_t observed;
static struct rtc_time sampled;
static int read_error, arm_error, pending_flag, armed, restored;
#define dev_get_drvdata(dev) (&clockdev)
#define device_may_wakeup(dev) true
#define RTC_FEATURE_ALARM_RES_MINUTE 0
#define test_bit(bit, ptr) (*(ptr) & (1 << (bit)))
static int invalid_time;
#define rtc_valid_tm(tm) invalid_time
#define guard(x) (void)
#define timerqueue_getnext(q) (deadline.expires ? &deadline : NULL)
#define rtc_ktime_to_tm(t) ((struct rtc_time) { 1, 0, (t)/60, (t)%60, 11, 126 })
#define rtc_tm_to_time64(t) ((t)->tm_min * 60 + (t)->tm_sec)
#define efi_status_to_err(err) (-(err))
#define efi_read_time(dev, t) (*(t) = sampled, read_error)
#define rtc_timer_remove(r, t) ((t)->enabled = 0, arm_error)
#define timerqueue_add(q, n) (restored++)
#define trace_rtc_timer_enqueue(t) assert((t)->enabled)
static int read_alarm(int *enabled, int *pending, typeof(observed) *val)
{
	*val = observed;
	*enabled = armed;
	*pending = pending_flag;
	return arm_error;
}
static struct { typeof(read_alarm) *get_wakeup_time; void *runtime; } efi = {read_alarm};

#include "paths.h"

static void dispatch(int id, int scenario, int expect_call, int result)
{
	active = true;
	efi_rts_abandoned = false;
	acquired = released = called = done = 0;
	efi_rts_work.efi_rts_id = id;
	error = scenario;
	if (!setjmp(parked))
		efi_call_rts(NULL);
	assert(!inside && !held && called == expect_call);
	assert(done == !efi_rts_abandoned);
	if (done)
		assert(efi_rts_work.status == result);
	assert(acquired == released + (scenario == BUSY));
}

static void check_worker(void)
{
	const int ids[] = { EFI_GET_TIME, EFI_SET_TIME, EFI_GET_WAKEUP_TIME,
			    EFI_SET_WAKEUP_TIME,
#if HAS_TIMEOUT
			    EFI_LKDTM_RUNTIME_RO_TEST,
#endif
	};

	rtmx = NULL;
	dispatch(EFI_GET_TIME, OK, 1, EFI_SUCCESS);
	assert(!acquired);
	rtmx = ERR_PTR(-EAGAIN);
	dispatch(EFI_SET_TIME, OK, 0, EFI_DEVICE_ERROR);
	rtmx = ERR_PTR(-EINVAL);
	dispatch(EFI_SET_WAKEUP_TIME, OK, 0, EFI_DEVICE_ERROR);
	rtmx = &lock;
	dispatch(EFI_GET_VARIABLE, OK, 1, EFI_SUCCESS);
	assert(!acquired);
	for (size_t i = 0; i < sizeof(ids) / sizeof(*ids); i++) {
		dispatch(ids[i], OK, 1, EFI_SUCCESS);
		assert(acquired == 1 && released == 1);
		dispatch(ids[i], BUSY, 0, EFI_DEVICE_ERROR);
		dispatch(ids[i], EFI_ERROR, 1, 42);
#if HAS_TIMEOUT
		dispatch(ids[i], ABANDON_WAIT, 0, 0);
		dispatch(ids[i], DISABLE, 0, EFI_DEVICE_ERROR);
		dispatch(ids[i], ABANDON_CALL, 1, 0);
		assert(released == 1);
#endif
		dispatch(ids[i], RELEASE_ERROR, 1, EFI_DEVICE_ERROR);
		assert(broken);
		dispatch(ids[i], OK, 0, EFI_DEVICE_ERROR);
		broken = false;
	}
}

#if HAS_TIMEOUT
static void check_lifetime(void)
{
	efi_time_t time = { .minute = 15 };
	efi_bool_t enabled = 0, pending = 0;
	efi_time_cap_t caps = 0;
	union efi_rts_args a = { .SET_WAKEUP_TIME = {1, &time} };
	union efi_rts_args *s = stage_time(EFI_SET_WAKEUP_TIME, &a);

	time.minute = 16;
	assert(s != &a && s->SET_WAKEUP_TIME.time->minute == 15);
	assert(s->SET_WAKEUP_TIME.enable);
	a.SET_WAKEUP_TIME.time = NULL;
	assert(!stage_time(EFI_SET_WAKEUP_TIME, &a)->SET_WAKEUP_TIME.time);
	a.SET_TIME.time = &time;
	s = stage_time(EFI_SET_TIME, &a);
	time.minute = 17;
	assert(s->SET_TIME.time->minute == 16);

	a = (union efi_rts_args){ .GET_WAKEUP_TIME = {&enabled, &pending, &time} };
	s = stage_time(EFI_GET_WAKEUP_TIME, &a);
	*s->GET_WAKEUP_TIME.enabled = *s->GET_WAKEUP_TIME.pending = 1;
	s->GET_WAKEUP_TIME.time->minute = 18;
	assert(!enabled && !pending && time.minute == 17);
	finish_time(EFI_GET_WAKEUP_TIME, &a);
	assert(enabled && pending && time.minute == 18);
	a = (union efi_rts_args){ .GET_TIME = {NULL, &caps} };
	s = stage_time(EFI_GET_TIME, &a);
	assert(!s->GET_TIME.time);
	*s->GET_TIME.capabilities = 9;
	assert(!caps);
	finish_time(EFI_GET_TIME, &a);
	assert(caps == 9);
}
#endif

static void check_pm(void)
{
	clockdev.features[0] = 1 << RTC_FEATURE_ALARM_RES_MINUTE;
	clockdev.flags = 1 << RTC_CHECK_ALARM_DISABLE;
	assert(!test_bit(RTC_NO_CDEV, &clockdev.flags));
	assert(!test_bit(RTC_DEV_BUSY, &clockdev.flags));
	alarm_event = &event;
	orion_rtc_event(&event, 10);
	sleeping = true;
	orion_rtc_event(&lock, 6);
	assert(!wake);
	orion_rtc_event(&event, 10);
	assert(wake == 10);

	assert(!efi_rtc_suspend_late(NULL));
	deadline.expires = 125;
	observed = (efi_time_t){1, 0, 2};
	sampled = rtc_ktime_to_tm(119);
	assert(efi_rtc_suspend_late(NULL) == -EBUSY);
	armed = 1;
	assert(!efi_rtc_suspend_late(NULL));
	/* A matching day and minute can also fire in an earlier month. */
	sampled.tm_mon--;
	assert(efi_rtc_suspend_late(NULL) == -EBUSY);
	sampled.tm_mon++;
	sampled.tm_year--;
	assert(efi_rtc_suspend_late(NULL) == -EBUSY);
	sampled.tm_year++;
	assert(!efi_rtc_suspend_late(NULL));
	pending_flag = 1;
	assert(efi_rtc_suspend_late(NULL) == -EBUSY);
	pending_flag = 0;
	sampled = rtc_ktime_to_tm(120);
	assert(efi_rtc_suspend_late(NULL) == -EBUSY);
	invalid_time = -EINVAL;
	assert(efi_rtc_suspend_late(NULL) == -EINVAL);
	invalid_time = 0;
	read_error = -EIO;
	assert(efi_rtc_suspend_late(NULL) == -EIO);
	arm_error = 7;
	assert(efi_rtc_suspend_late(NULL) == -7);
	assert(rtc_remove_aie(&clockdev) == 7 && restored == 1 && clockdev.aie_timer.enabled);
	clockdev.flags = 0;
	assert(!rtc_remove_aie(&clockdev) && restored == 1 && !clockdev.aie_timer.enabled);
	clockdev.flags = 1 << RTC_CHECK_ALARM_DISABLE;
	arm_error = 0;
	assert(!rtc_remove_aie(&clockdev) && restored == 1 && !clockdev.aie_timer.enabled);
}

int main(void)
{
	check_worker();
#if HAS_TIMEOUT
	check_lifetime();
#endif
	check_pm();
	puts("Orion EFI time-service ownership, failure and wake checks passed");
}
