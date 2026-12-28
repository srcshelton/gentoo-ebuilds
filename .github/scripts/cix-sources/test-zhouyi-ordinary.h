// SPDX-License-Identifier: GPL-2.0
/* Ordinary manager. Change only RAM-backed status after the real DESTROY. */
static int zy_late_status(struct aipu_partition *part, int pool)
{
	struct zy_fixture *z = container_of(part, struct zy_fixture, part);
	int ret = get_zhouyi_v3_ops()->destroy_command_pool(part, pool);

	if (!ret) {
		aipu_write32(part->reg, CMD_POOL_STATUS_REG(0), z->late_pool);
		aipu_write32(part->reg, CMD_POOL_INTR_STATUS_REG(0), z->late_irq);
		aipu_write32(part->reg, TSM_STATUS_REG, z->late_tsm);
	}
	return ret;
}

static void zy_retirement_window(struct kunit *test)
{
	static const struct { u32 pool, irq, tsm; } late[] = {
		{ BIT(6), BIT(5), 0 }, /* SIGNAL alone is outside IS_IRQ_TO_HANDLE */
		{ 0, 0, 0 },          /* no longer idle */
		{ BIT(6) | BIT(3), 0, 0 }, /* fault after idle sampling */
		{ BIT(6) | BIT(5), 0, 0 },
		{ BIT(6) | BIT(0), 0, 0 },
		{ BIT(6), 0, BIT(31) },
		{ BIT(6), BIT(0), 0 }, /* already checked before the change */
	};
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	unsigned int i;

	zy_prepare(test, 0, 0);
	z->ops = *z->part.ops;
	z->ops.destroy_command_pool = zy_late_status;
	z->part.ops = &z->ops;
	for (i = 0; i < ARRAY_SIZE(late); i++) {
		zy_idle(z, false);
		z->desc[0].job_id++;
		KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
		z->late_pool = late[i].pool;
		z->late_irq = late[i].irq;
		z->late_tsm = late[i].tsm;
		zy_idle(z, true);
		zy_irq(z, 0, BIT(0));
		KUNIT_ASSERT_TRUE_MSG(test, m->pools[0].created, "retired case %u", i);
		KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[0].desc.pa));
		KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[0].desc.pa));
		KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[0], NULL, -1), EPOLLERR);
		/* Restore the synthetic fixture for the next independent case. */
		z->late_pool = BIT(6);
		z->late_irq = z->late_tsm = 0;
		aipu_write32(z->part.reg, CMD_POOL_INTR_STATUS_REG(0), 0);
		aipu_write32(z->part.reg, TSM_STATUS_REG, 0);
		zy_idle(z, true);
		zy_status(test, 0, 0);
		KUNIT_ASSERT_EQ(test, aipu_job_manager_abort_cmd_pool(m), 0);
		zy_status(test, 1, AIPU_JOB_STATE_EXCEPTION);
	}
}

/* Deliver core IRQs through the maintained V3 decoder. RAM needs explicit W1C. */
static void zy_core(struct kunit *test, u64 tcb, unsigned int core)
{
	struct zy_fixture *z = test->priv;
	struct aipu_partition *p = &z->part;
	u32 status = aipu_read32(p->reg, CMD_POOL_STATUS_REG(0));
	u32 tail = lower_32_bits(tcb - z->priv.job_manager.asid0_base);

	z->priv.partition_cnt = 1;
	z->priv.partitions = p;
	aipu_write32(p->reg, CMD_POOL_INTR_STATUS_REG(0),
		     (core << 20) | EN_CORE_INTR | EN_DONE_INTR);
	aipu_write32(p->reg, CMD_POOL_INTR_TCB_PTR_REG(0), tail);
	KUNIT_EXPECT_EQ(test, p->ops->upper_half(p), IRQ_HANDLED);
	KUNIT_EXPECT_EQ(test, aipu_read32(p->reg, CMD_POOL_STATUS_REG(0)), CLEAR_CMD_POOL_DONE);
	aipu_write32(p->reg, CMD_POOL_INTR_STATUS_REG(0), 0);
	aipu_write32(p->reg, CMD_POOL_STATUS_REG(0), status);
}

static void zy_ordinary_reuse(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	u64 previous = 0;
	int pass;

	/* A, disjoint B, then reuse B including its task chain after retirement. */
	for (pass = 0; pass < 3; pass++) {
		int n = !!pass;
		struct aipu_job_desc *d = &z->desc[n];
		struct aipu_job *job;
		struct aipu_tcb *chain;
		char *data;

		if (pass < 2)
			zy_prepare(test, n, 0);
		d->job_id = 0x51310001 + pass;
		chain = aipu_mm_get_tcb(m->mm, d->head_tcb_pa);
		KUNIT_ASSERT_NOT_NULL(test, chain);
		((u32 *)chain)[5] = (pass + 1) << 16;
		chain[3].task.grid_id = pass + 1;
		data = aipu_mm_get_va(m->mm, z->payload[n].desc.pa);
		KUNIT_ASSERT_NOT_NULL(test, data);
		*data = 41 + pass;
		zy_idle(z, false);
		KUNIT_ASSERT_EQ(test, zy_submit(z, n, 0), 0);
		job = list_first_entry(&m->scheduled_head->node, struct aipu_job, node);
		if (pass)
			KUNIT_EXPECT_EQ(test, job->curr_hold_tcb, previous);
		previous = job->curr_hold_tcb;
		if (pass == 1) {
			zy_core(test, z->desc[0].last_task_tcb_pa, 0);
			KUNIT_EXPECT_FALSE(test, job->done);
			zy_core(test, d->last_task_tcb_pa, 0);
		}
		zy_core(test, previous, 1);
		if (pass != 1) {
			z->part.ops->bottom_half(&z->part);
			KUNIT_EXPECT_FALSE(test, job->done);
			zy_status(test, 0, 0);
			KUNIT_EXPECT_TRUE(test, zy_mapped(z, d->head_tcb_pa));
			zy_core(test, d->last_task_tcb_pa, 0);
		}
		zy_idle(z, true);
		z->part.ops->bottom_half(&z->part);
		KUNIT_EXPECT_FALSE(test, zy_mapped(z, d->head_tcb_pa));
		KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->payload[n].desc.pa));
		zy_reap(test, 0, n);
		KUNIT_EXPECT_EQ(test, chain[3].next, 0U);
		KUNIT_EXPECT_EQ(test, *data, 41 + pass);
	}
}

/* Reverse task order with a hold IRQ interposed, then split status delivery.
 * Two opens deliberately use equal 64-bit IDs and the same scheduling TID.
 */
static void zy_route(struct kunit *test, int other)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_job_status_query q = { .max_cnt = 1, .of_this_thread = 1 };
	struct aipu_job_status_snapshot snap, snap_b;
	struct aipu_hold_tcb_buf *h;
	struct aipu_job *a, *b;
	int i;

	zy_prepare(test, 0, 0);
	zy_prepare(test, 1, other);
	z->desc[0].job_id = 0x100000001ULL;
	z->desc[1].job_id = other ? z->desc[0].job_id : 0x100000002ULL;
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	a = list_first_entry(&m->scheduled_head->node, struct aipu_job, node);
	h = aipu_mm_get_hold_htbuf(m->mm, a->curr_hold_tcb);
	KUNIT_ASSERT_NOT_NULL(test, h);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 1, other), 0);
	b = list_last_entry(&m->scheduled_head->node, struct aipu_job, node);
	KUNIT_EXPECT_EQ(test, READ_ONCE(h->hold_tcb->next),
			lower_32_bits(z->desc[1].head_tcb_pa - m->asid0_base));
	zy_core(test, b->desc.last_task_tcb_pa, 0);
	zy_core(test, a->curr_hold_tcb, 1);
	z->part.ops->bottom_half(&z->part);
	KUNIT_EXPECT_TRUE(test, b->done);
	KUNIT_EXPECT_FALSE(test, a->done);
	for (i = 0; i < 2; i++) {
		KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[i].desc.pa));
		KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[i], NULL, -1), 0U);
	}
	zy_core(test, a->desc.last_task_tcb_pa, 0);
	zy_idle(z, true);
	z->part.ops->bottom_half(&z->part);
	KUNIT_EXPECT_EQ(test, READ_ONCE(h->hold_tcb->next), 0U);
	KUNIT_ASSERT_EQ(test, aipu_job_manager_take_job_status(m, &q, &snap, &z->file[0]), 0);
	KUNIT_ASSERT_EQ(test, snap.count, 1U);
	KUNIT_EXPECT_PTR_EQ(test, snap.jobs[0], a);
	KUNIT_EXPECT_EQ(test, snap.status[0].job_id, z->desc[0].job_id);
	KUNIT_EXPECT_EQ(test, snap.status[0].thread_id, (u32)task_pid_nr(current));
	/* Complete B while A is reserved. A's copy failure must restore A only. */
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[!other], NULL, -1), 0U);
	KUNIT_ASSERT_EQ(test, aipu_job_manager_take_job_status(m, &q, &snap_b, &z->file[other]), 0);
	KUNIT_ASSERT_EQ(test, snap_b.count, 1U);
	KUNIT_EXPECT_PTR_EQ(test, snap_b.jobs[0], b);
	KUNIT_EXPECT_EQ(test, snap_b.status[0].job_id, z->desc[1].job_id);
	KUNIT_EXPECT_EQ(test, snap_b.status[0].state, (u32)AIPU_JOB_STATE_DONE);
	aipu_job_manager_finish_job_status(m, &snap_b, true);
	aipu_job_manager_finish_job_status(m, &snap, false);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[1], NULL, -1), 0U);
	zy_reap(test, 0, 0);
	KUNIT_EXPECT_TRUE(test, list_empty(&m->scheduled_head->node));
}

static void zy_linked_routing(struct kunit *test)
{
	zy_route(test, 0);
}

static void zy_open_routing(struct kunit *test)
{
	zy_route(test, 1);
}
