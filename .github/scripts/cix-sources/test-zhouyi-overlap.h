// SPDX-License-Identifier: GPL-2.0
/* Included only in the existing aipu_mm.o KUnit guest. */
#include <linux/sort.h>

struct zy_traffic {
	unsigned int links, syncs, unlinks;
	unsigned long linked, synced, unlinked;
	u64 ns;
};

static struct zy_traffic zy_io;
static int zy_fail_sync;

/* Count real DMA API calls made by this translation unit under mm->lock.
 * Timing includes instrumentation and guest scheduling. No DMA payload runs.
 */
static int zy_link(struct device *dev, struct dma_iova_state *state, phys_addr_t phys,
		   size_t offset, size_t size, enum dma_data_direction dir, unsigned long attrs)
{
	u64 start = ktime_get_ns();
	int ret = dma_iova_link(dev, state, phys, offset, size, dir, attrs);

	zy_io.ns += ktime_get_ns() - start;
	zy_io.links++;
	zy_io.linked += size;
	return ret;
}

static int zy_sync(struct device *dev, struct dma_iova_state *state, size_t offset, size_t size)
{
	u64 start = ktime_get_ns();
	int ret = dma_iova_sync(dev, state, offset, size);

	zy_io.ns += ktime_get_ns() - start;
	zy_io.syncs++;
	zy_io.synced += size;
	if (zy_fail_sync && !--zy_fail_sync)
		return -EIO;
	return ret;
}

static void zy_unlink(struct device *dev, struct dma_iova_state *state, size_t offset,
		      size_t size, enum dma_data_direction dir, unsigned long attrs)
{
	u64 start = ktime_get_ns();

	dma_iova_unlink(dev, state, offset, size, dir, attrs);
	zy_io.ns += ktime_get_ns() - start;
	zy_io.unlinks++;
	zy_io.unlinked += size;
}

#define dma_iova_link zy_link
#define dma_iova_sync zy_sync
#define dma_iova_unlink zy_unlink

static void zy_reap(struct kunit *test, int owner, int n)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_job_status_query q = { .max_cnt = 1 };
	struct aipu_job_status_snapshot snap;

	KUNIT_ASSERT_EQ(test, aipu_job_manager_take_job_status(m, &q, &snap,
							      &z->file[owner]), 0);
	KUNIT_ASSERT_EQ(test, snap.count, 1U);
	KUNIT_EXPECT_EQ(test, snap.status[0].state, (u32)AIPU_JOB_STATE_DONE);
	KUNIT_EXPECT_EQ(test, snap.status[0].job_id, z->desc[n].job_id);
	aipu_job_manager_finish_job_status(m, &snap, true);
}

/* Synthesize a 15-allocation footprint per job, including its private TCB.
 * zy_prepare's first payload is three pages. The other payloads are one.
 */
static void zy_footprint(struct kunit *test, int n, int owner)
{
	struct zy_fixture *z = test->priv;
	int i;

	zy_prepare(test, n, owner);
	for (i = 0; i < 13; i++) {
		struct aipu_buf_request p = {
			.bytes = PAGE_SIZE, .align_in_page = 1,
			.data_type = AIPU_MM_DATA_TYPE_REUSE,
		};

		KUNIT_ASSERT_EQ(test, aipu_alloc_dma_iova_phy(&z->priv.mm, &p,
							      &z->file[owner]), 0);
	}
}

enum { ZY_ROUNDS = 31 };
struct zy_samples {
	u64 submit[ZY_ROUNDS], link[ZY_ROUNDS], retire[ZY_ROUNDS], dma[ZY_ROUNDS];
};

static int zy_cmp(const void *a, const void *b)
{
	u64 x = *(const u64 *)a, y = *(const u64 *)b;

	return (x > y) - (x < y);
}

static u64 zy_median(u64 *values)
{
	sort(values, ZY_ROUNDS, sizeof(*values), zy_cmp, NULL);
	return values[ZY_ROUNDS / 2];
}

static void zy_measure(struct kunit *test, int second)
{
	struct zy_fixture *z = test->priv;
	struct zy_samples *t = kunit_kzalloc(test, sizeof(*t), GFP_KERNEL);
	struct aipu_job_manager *m = &z->priv.job_manager;
	u64 first_hold = 0;
	int r;

	KUNIT_ASSERT_NOT_NULL(test, t);
	zy_footprint(test, 0, 0);
	zy_footprint(test, 1, second < 0 ? 1 : second);
	for (r = -3; r < ZY_ROUNDS; r++) {
		unsigned int pages = second < 0 ? 17 : 34;
		u64 begin, submitted, linked, stopped, hold;
		int ret;

		zy_idle(z, false);
		z->desc[0].job_id = 100 + 2 * (r + 3);
		z->desc[1].job_id = z->desc[0].job_id + 1;
		memset(&zy_io, 0, sizeof(zy_io));
		begin = ktime_get_ns();
		ret = zy_submit(z, 0, 0);
		submitted = ktime_get_ns();
		KUNIT_ASSERT_EQ(test, ret, 0);
		hold = m->pools[0].qlist[AIPU_JOB_QOS_SLOW].curr_tail;
		if (!first_hold)
			first_hold = hold;
		if (second < 0)
			KUNIT_EXPECT_EQ(test, hold, first_hold);
		KUNIT_EXPECT_EQ(test, zy_io.linked, (second == 0 ? 33UL : 17UL) * PAGE_SIZE +
				(r == -3 ? PAGE_SIZE : 0));
		KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->tcbs[1].desc.pa));
		KUNIT_EXPECT_EQ(test, zy_mapped(z, z->payload[1].desc.pa), second == 0);
		linked = 0;
		if (second >= 0) {
			u64 start = ktime_get_ns();

			ret = zy_submit(z, 1, second);
			linked = ktime_get_ns() - start;
			KUNIT_ASSERT_EQ(test, ret, 0);
			zy_irq(z, 1, BIT(0));
			KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[1].desc.pa));
			KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[0].desc.pa));
		}
		zy_idle(z, true);
		stopped = ktime_get_ns();
		zy_irq(z, 0, BIT(0));
		stopped = ktime_get_ns() - stopped;
		KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->payload[0].desc.pa));
		KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->payload[1].desc.pa));
		if (second == 0)
			zy_status(test, 2, AIPU_JOB_STATE_DONE);
		else {
			zy_reap(test, 0, 0);
			if (second == 1)
				zy_reap(test, 1, 1);
		}
		if (r < 0)
			continue;
		KUNIT_ASSERT_EQ(test, zy_io.linked, pages * PAGE_SIZE);
		KUNIT_ASSERT_EQ(test, zy_io.synced, zy_io.linked);
		KUNIT_ASSERT_EQ(test, zy_io.unlinked, zy_io.linked);
		t->submit[r] = submitted - begin;
		t->link[r] = linked;
		t->retire[r] = stopped;
		t->dma[r] = zy_io.ns;
	}
	kunit_info(test, "software %s n=%d median_ns submit=%llu link=%llu retire=%llu dma=%llu calls=%u/%u/%u pages=%lu",
		   second < 0 ? "single" : second ? "independent" : "shared", ZY_ROUNDS,
		   zy_median(t->submit), zy_median(t->link), zy_median(t->retire),
		   zy_median(t->dma), zy_io.links, zy_io.syncs, zy_io.unlinks,
		   zy_io.linked >> PAGE_SHIFT);
}

static void zy_single_cost(struct kunit *test)
{
	zy_measure(test, -1);
}

static void zy_shared_cost(struct kunit *test)
{
	zy_measure(test, 0);
}

static void zy_independent_cost(struct kunit *test)
{
	zy_measure(test, 1);
}

struct zy_racer {
	struct zy_fixture *z;
	int owner;
	struct completion *start;
	struct completion ready, finish;
	u64 enter, leave;
	int ret;
};

static int zy_race_submit(void *arg)
{
	struct zy_racer *r = arg;

	complete(&r->ready);
	wait_for_completion(r->start);
	r->enter = ktime_get_ns();
	r->ret = zy_submit(r->z, r->owner, r->owner);
	r->leave = ktime_get_ns();
	complete(&r->finish);
	return 0;
}

static void zy_race_once(struct kunit *test, u64 *elapsed, int *overlap)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	DECLARE_COMPLETION_ONSTACK(start);
	struct zy_racer r[2] = {};
	struct task_struct *task;
	struct aipu_hold_tcb_buf *h;
	struct aipu_job *first;
	int i, winner;

	zy_idle(z, false);
	for (i = 0; i < 2; i++) {
		r[i].z = z;
		r[i].owner = i;
		r[i].start = &start;
		init_completion(&r[i].ready);
		init_completion(&r[i].finish);
		task = kthread_create(zy_race_submit, &r[i], "zy-submit-%d", i);
		if (IS_ERR(task)) {
			complete_all(&start);
			if (i)
				wait_for_completion(&r[0].finish);
			KUNIT_FAIL(test, "could not start submitter");
			return;
		}
		kthread_bind(task, i);
		wake_up_process(task);
		wait_for_completion(&r[i].ready);
	}
	complete_all(&start);
	for (i = 0; i < 2; i++)
		wait_for_completion(&r[i].finish);
	KUNIT_ASSERT_EQ(test, r[0].ret, 0);
	KUNIT_ASSERT_EQ(test, r[1].ret, 0);
	*elapsed = max(r[0].leave, r[1].leave) - min(r[0].enter, r[1].enter);
	if (max(r[0].enter, r[1].enter) < min(r[0].leave, r[1].leave))
		(*overlap)++;
	first = list_first_entry(&m->scheduled_head->node, struct aipu_job, node);
	winner = first->owner == &z->ctx[1];
	h = aipu_mm_get_hold_htbuf(m->mm, first->curr_hold_tcb);
	KUNIT_ASSERT_NOT_NULL(test, h);
	KUNIT_EXPECT_EQ(test, READ_ONCE(h->hold_tcb->next),
			lower_32_bits(z->desc[!winner].head_tcb_pa - m->asid0_base));
	zy_irq(z, winner, BIT(0));
	KUNIT_EXPECT_EQ(test, aipu_job_manager_cancel_jobs(m, &z->file[winner]), -EBUSY);
	zy_status(test, 0, 0);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[winner].desc.pa));
	zy_idle(z, true);
	zy_irq(z, !winner, BIT(0));
	zy_reap(test, !winner, !winner);
	zy_reap(test, winner, winner);
	KUNIT_EXPECT_EQ(test, READ_ONCE(h->hold_tcb->next), 0U);
}

static void zy_concurrent(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	u64 elapsed[ZY_ROUNDS], warm;
	int overlap = 0, i;

	KUNIT_ASSERT_TRUE(test, cpu_online(0) && cpu_online(1));
	zy_footprint(test, 0, 0);
	zy_footprint(test, 1, 1);
	zy_race_once(test, &warm, &overlap);
	overlap = 0;
	for (i = 0; i < ZY_ROUNDS; i++) {
		z->desc[0].job_id += 2;
		z->desc[1].job_id += 2;
		zy_race_once(test, &elapsed[i], &overlap);
	}
	kunit_info(test, "software concurrent n=%d median_pair_ns=%llu overlapping_calls=%d",
		   ZY_ROUNDS, zy_median(elapsed), overlap);
}

static void zy_partition_pair(struct kunit *test, bool shared)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_partition *parts;
	struct job_irq_info info = {};
	int other = !shared;
	int i;

	/* This is a scheduler topology test, not an assertion of board topology. */
	parts = kunit_kcalloc(test, 2, sizeof(*parts), GFP_KERNEL);
	KUNIT_ASSERT_NOT_NULL(test, parts);
	for (i = 0; i < 2; i++) {
		parts[i].dev = z->part.dev;
		parts[i].priv = &z->priv;
		parts[i].reg = z->part.reg;
		parts[i].ops = z->part.ops;
		parts[i].version = z->part.version;
		parts[i].id = i;
		parts[i].cluster_cnt = 1;
		atomic_set(&parts[i].clusters[0].en_core_cnt, 1);
	}
	KUNIT_ASSERT_EQ(test, aipu_job_manager_set_partitions_info(m, 2, parts), 0);
	zy_prepare(test, 0, 0);
	zy_prepare(test, 1, other);
	z->desc[1].partition_id = 1;
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 1, other), 0);
	zy_idle(z, true);
	zy_irq(z, 0, BIT(0));
	KUNIT_EXPECT_FALSE(test, m->pools[0].created);
	KUNIT_EXPECT_TRUE(test, m->pools[1].created);
	KUNIT_EXPECT_EQ(test, zy_mapped(z, z->payload[0].desc.pa), shared);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[1].desc.pa));
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[1].desc.pa));
	if (shared) {
		zy_status(test, 0, 0);
		KUNIT_EXPECT_EQ(test, aipu_job_manager_owner_guard_begin(m, &z->ctx[0]), -EBUSY);
	} else {
		zy_reap(test, 0, 0);
		/* Reuse after one pool stops, while the other is still running. */
		z->desc[0].job_id += 2;
		zy_idle(z, false);
		KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
		zy_idle(z, true);
		zy_irq(z, 0, BIT(0));
		zy_reap(test, 0, 0);
		KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[1].desc.pa));
	}
	info.tail_tcbp = lower_32_bits(z->desc[1].last_task_tcb_pa - m->asid0_base);
	aipu_write32(z->part.reg, CMD_POOL_STATUS_REG(1), BIT(6));
	aipu_job_manager_irq_upper_half(&parts[1], BIT(0), &info);
	aipu_job_manager_irq_bottom_half(&parts[1]);
	if (shared)
		zy_status(test, 2, AIPU_JOB_STATE_DONE);
	else
		zy_reap(test, 1, 1);
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->payload[0].desc.pa));
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->payload[1].desc.pa));
}

static void zy_independent_pools(struct kunit *test)
{
	zy_partition_pair(test, false);
}

static void zy_shared_pools(struct kunit *test)
{
	zy_partition_pair(test, true);
}

static void zy_sync_rollback(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_hold_tcb_buf *h;
	u64 head;

	zy_footprint(test, 0, 0);
	zy_footprint(test, 1, 1);
	/* Warm both holds so the injected failure is in payload publication. */
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 1, 1), 0);
	zy_irq(z, 1, BIT(0));
	zy_idle(z, true);
	zy_irq(z, 0, BIT(0));
	zy_reap(test, 1, 1);
	zy_reap(test, 0, 0);
	zy_idle(z, false);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	head = m->pools[0].qlist[AIPU_JOB_QOS_SLOW].curr_tail;
	h = aipu_mm_get_hold_htbuf(m->mm, head);
	KUNIT_ASSERT_NOT_NULL(test, h);
	memset(&zy_io, 0, sizeof(zy_io));
	zy_fail_sync = 2;
	KUNIT_EXPECT_EQ(test, zy_submit(z, 1, 1), -EIO);
	zy_fail_sync = 0;
	KUNIT_EXPECT_EQ(test, zy_io.synced, 16UL * PAGE_SIZE);
	KUNIT_EXPECT_EQ(test, zy_io.unlinked, zy_io.linked);
	KUNIT_EXPECT_EQ(test, READ_ONCE(h->hold_tcb->next), 0U);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[0].desc.pa));
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->payload[1].desc.pa));
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->tcbs[1].desc.pa));
	KUNIT_EXPECT_TRUE(test, list_empty(&z->ctx[1].p1.publishing));
	KUNIT_ASSERT_EQ(test, zy_submit(z, 1, 1), 0);
	zy_irq(z, 0, BIT(0));
	zy_idle(z, true);
	zy_irq(z, 1, BIT(0));
	zy_reap(test, 0, 0);
	zy_reap(test, 1, 1);
}

struct zy_watcher {
	poll_table table;
	wait_queue_entry_t entry;
	wait_queue_head_t *queue;
	unsigned int errors;
};

static int zy_wake(wait_queue_entry_t *entry, unsigned int mode, int flags, void *key)
{
	struct zy_watcher *w = container_of(entry, struct zy_watcher, entry);

	if (key_to_poll(key) & EPOLLERR)
		w->errors++;
	return 0;
}

static void zy_watch(struct file *file, wait_queue_head_t *queue, poll_table *pt)
{
	struct zy_watcher *w = container_of(pt, struct zy_watcher, table);

	w->queue = queue;
	add_wait_queue(queue, &w->entry);
}

static void zy_error_poll(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct zy_watcher w[2] = {};
	int i;

	zy_prepare(test, 0, 0);
	zy_prepare(test, 1, 1);
	/* Register before submission, including a different polling thread ID. */
	for (i = 0; i < 2; i++) {
		init_waitqueue_func_entry(&w[i].entry, zy_wake);
		init_poll_funcptr(&w[i].table, zy_watch);
		KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[i], &w[i].table, -1), 0U);
	}
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), 0);
	aipu_write32(z->part.reg, TSM_STATUS_REG, BIT(31));
	KUNIT_EXPECT_EQ(test, zy_submit(z, 1, 1), -EFAULT);
	for (i = 0; i < 2; i++) {
		if (w[i].queue)
			remove_wait_queue(w[i].queue, &w[i].entry);
		KUNIT_EXPECT_EQ(test, w[i].errors, 1U);
		KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[i], NULL, -1), EPOLLERR);
		KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[i].desc.pa));
		KUNIT_EXPECT_EQ(test, aipu_job_manager_owner_guard_begin(m, &z->ctx[i]), -EBUSY);
	}
	zy_irq(z, 1, BIT(0));
	zy_status(test, 0, 0);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[0], NULL, -1), EPOLLERR);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[0].desc.pa));
	zy_idle(z, true);
	KUNIT_ASSERT_EQ(test, aipu_job_manager_abort_cmd_pool(m), 0);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[0], NULL, -1),
			EPOLLIN | EPOLLRDNORM);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[1], NULL, -1), 0U);
	zy_status(test, 1, AIPU_JOB_STATE_EXCEPTION);
}

static void zy_stop_poll(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;

	zy_prepare(test, 0, 0);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[0], NULL, -1), 0U);
	zy_irq(z, 0, BIT(0)); /* timeout waiting for idle */
	zy_status(test, 0, 0);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[0], NULL, -1), EPOLLERR);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[1], NULL, -1), 0U);
	zy_idle(z, true);
	zy_irq(z, 0, BIT(0));
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[0], NULL, -1), EPOLLERR);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[0].desc.pa));
	KUNIT_ASSERT_EQ(test, aipu_job_manager_abort_cmd_pool(m), 0);
	zy_status(test, 1, AIPU_JOB_STATE_EXCEPTION);
}
