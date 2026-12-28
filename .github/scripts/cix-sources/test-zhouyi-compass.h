// SPDX-License-Identifier: GPL-2.0
/* Replay the public Compass ADD client's memory and scheduling contract.
 * Device instructions, userspace mappings and arithmetic are separate tests.
 */
static void zy_compass_release(struct kunit *test)
{
	static const u8 release[] = { 2, 3, 6, 7, 8, 9, 10, 11, 12, 13, 4, 5, 0, 1 };
	static const u8 pages4k[] = { 1, 1, 1, 1, 3, 1, 2, 1, 2, 1, 2, 1, 2, 1 };
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_job_desc *d = &z->desc[0];
	struct aipu_job_status_query q = { .max_cnt = 1, .of_this_thread = 1 };
	struct aipu_job_status_snapshot snap;
	struct aipu_buf_request *buf;
	struct aipu_tcb *t;
	struct aipu_job *job;
	unsigned int i;
	int tid = task_pid_nr(current), ret;

	buf = kunit_kcalloc(test, ARRAY_SIZE(release), sizeof(*buf), GFP_KERNEL);
	KUNIT_ASSERT_NOT_NULL(test, buf);
	for (i = 0; i < ARRAY_SIZE(release); i++) {
		buf[i].bytes = PAGE_ALIGN(pages4k[i] * SZ_4K);
		buf[i].align_in_page = 1;
		if (i == 3)
			buf[i].data_type = AIPU_MM_DATA_TYPE_TCB;
		KUNIT_ASSERT_EQ(test, aipu_alloc_dma_iova_phy(m->mm, &buf[i], &z->file[0]), 0);
	}
	d->aipu_version = z->priv.version;
	d->job_id = 0x100000001ULL;
	d->profile_fd = -1;
	d->exec_flag = AIPU_JOB_EXEC_FLAG_QOS_SLOW | AIPU_JOB_EXEC_FLAG_SINGLE_GROUP;
	d->head_tcb_pa = buf[3].desc.pa;
	d->first_task_tcb_pa = d->head_tcb_pa + 3 * sizeof(*t);
	d->last_task_tcb_pa = d->tail_tcb_pa = d->head_tcb_pa + 6 * sizeof(*t);
	t = aipu_mm_get_tcb(m->mm, d->head_tcb_pa);
	KUNIT_ASSERT_NOT_NULL(test, t);
	t[0].flag = 3U << 16;
	t[0].next = lower_32_bits(d->first_task_tcb_pa - m->asid0_base);
	((u32 *)t)[5] = 1U << 16;
	for (i = 3; i <= 6; i++) {
		t[i].flag = TCB_FLAG_TASK_TYPE_TASK;
		t[i].task.grid_id = 1;
		t[i].task.interrupt_en = i == 6 ? 0x63d : 0x3d;
		t[i].task.tcbp = t[0].next + (i - 3) * sizeof(*t);
	}
	t[6].flag |= TCB_FLAG_END_TYPE_GROUP_END;
#ifdef ZY_ADMISSION_TEST
	zy_arm(z);
	d->exec_flag = AIPU_JOB_EXEC_FLAG_QOS_SLOW | AIPU_JOB_EXEC_FLAG_MULTI_GROUP;
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), -EOPNOTSUPP);
	KUNIT_ASSERT_FALSE(test, m->mm->trial_sealed);
	d->exec_flag = AIPU_JOB_EXEC_FLAG_QOS_SLOW | AIPU_JOB_EXEC_FLAG_SINGLE_GROUP;
#else
	z->part.ops->enable_interrupt(&z->part, false);
#endif
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	job = list_first_entry(&m->scheduled_head->node, struct aipu_job, node);
	KUNIT_EXPECT_FALSE(test, m->tec_intr_en);
	KUNIT_EXPECT_EQ(test, aipu_read32(z->part.reg, CMD_POOL_INTR_CTRL_REG(0)), 0x63dU);
	KUNIT_EXPECT_EQ(test, aipu_read32(z->part.reg, TSM_CMD_SCHD_ADDR_LOW_REG),
			lower_32_bits(d->head_tcb_pa));
	ret = aipu_job_manager_owner_guard_begin(m, &z->ctx[0]);
	if (!ret)
		aipu_job_manager_owner_guard_end(m);
	KUNIT_ASSERT_EQ(test, ret, -EBUSY);
#ifdef ZY_ADMISSION_TEST
	KUNIT_ASSERT_TRUE(test, zy_decode_irq(z, ZY_HOLD_DONE,
					    lower_32_bits(job->curr_hold_tcb - m->asid0_base)));
	KUNIT_ASSERT_TRUE(test, zy_decode_irq(z, ZY_TASK_DONE,
					    lower_32_bits(d->last_task_tcb_pa - m->asid0_base)));
#else
	zy_core(test, job->curr_hold_tcb, 1);
	zy_core(test, d->last_task_tcb_pa, 0);
#endif
	zy_idle(z, true);
	z->part.ops->bottom_half(&z->part);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[0], NULL, tid + 1), 0U);
	KUNIT_EXPECT_TRUE(test, aipu_job_manager_poll(m, &z->file[0], NULL, tid) & EPOLLIN);
	KUNIT_ASSERT_EQ(test, aipu_job_manager_take_job_status(m, &q, &snap, &z->file[0]), 0);
	KUNIT_ASSERT_EQ(test, snap.count, 1U);
	KUNIT_EXPECT_EQ(test, snap.status[0].job_id, d->job_id);
	KUNIT_EXPECT_EQ(test, snap.status[0].thread_id, (u32)tid);
	KUNIT_EXPECT_EQ(test, snap.status[0].state, (u32)AIPU_JOB_STATE_DONE);
	aipu_job_manager_finish_job_status(m, &snap, true);
	KUNIT_EXPECT_EQ(test, t[6].next, 0U);
	KUNIT_EXPECT_EQ(test, t[6].task.interrupt_en, 0x63dU);
	for (i = 0; i < ARRAY_SIZE(release); i++) {
		struct aipu_buf_desc *b = &buf[release[i]].desc;

		KUNIT_EXPECT_FALSE(test, zy_mapped(z, b->pa));
		KUNIT_ASSERT_EQ(test, aipu_job_manager_owner_guard_begin(m, &z->ctx[0]), 0);
		ret = aipu_free_dma_iova_phy(m->mm, b, &z->file[0]);
		aipu_job_manager_owner_guard_end(m);
		KUNIT_ASSERT_EQ(test, ret, 0);
	}
}
