// SPDX-License-Identifier: GPL-2.0
/* Drive the real stop. Inject only adverse events into the RAM model. */
static int zy_destroy(struct aipu_partition *part, int pool)
{
	struct zy_fixture *z = container_of(part, struct zy_fixture, part);
	int ret = get_zhouyi_v3_ops()->destroy_command_pool(part, pool);

	z->destroys++;
	if (z->late_signal)
		aipu_write32(part->reg, CMD_POOL_INTR_STATUS_REG(0), BIT(5));
	if (z->duplicate) {
		struct job_irq_info info = {
			.tail_tcbp = lower_32_bits(z->desc[0].last_task_tcb_pa -
						  z->desc[0].asid0_base),
		};

		aipu_job_manager_irq_upper_half(part, BIT(0), &info);
	}
	return ret;
}

static int zy_reserve(struct aipu_partition *part, struct aipu_job_desc *d, int trigger, int pool)
{
	struct zy_fixture *z = container_of(part, struct zy_fixture, part);
	int ret;

	/* Model a pool already made busy by CREATE. Exercise the real DISPATCH. */
	zy_idle(z, false);
	if (z->command_error)
		aipu_write32(part->reg, TSM_STATUS_REG, BIT(31));
	ret = get_zhouyi_v3_ops()->reserve(part, d, ZHOUYI_TRIGGER_TYPE_UPDATE_DISPATCH, pool);
	if (z->command_error) {
		/* Even a successful-looking ABORT must leave this job pinned. */
		aipu_write32(part->reg, TSM_STATUS_REG, 0);
		zy_idle(z, true);
	}
	return ret;
}

static void zy_register_irq(struct kunit *test, int n, u32 type)
{
	struct zy_fixture *z = test->priv;
	struct aipu_partition *part = &z->part;
	u32 before = aipu_read32(part->reg, CMD_POOL_STATUS_REG(0));

	/* Drive the V3 decoder and its actual acknowledgement writes. */
	aipu_write32(part->reg, CMD_POOL_INTR_STATUS_REG(0), BIT(11) | type);
	aipu_write32(part->reg, CMD_POOL_INTR_TCB_PTR_REG(0),
		     lower_32_bits(z->desc[n].last_task_tcb_pa - z->desc[n].asid0_base));
	KUNIT_EXPECT_EQ(test, part->ops->upper_half(part), (int)IRQ_HANDLED);
	KUNIT_EXPECT_EQ(test, aipu_read32(part->reg, CMD_POOL_STATUS_REG(0)),
			(u32)CLEAR_CMD_POOL_DONE);
	/* RAM cannot clear latched bits or generate a level interrupt. */
	aipu_write32(part->reg, CMD_POOL_INTR_STATUS_REG(0), 0);
	aipu_write32(part->reg, CMD_POOL_STATUS_REG(0), before);
	part->ops->bottom_half(part);
}

static void zy_arm(struct zy_fixture *z)
{
	z->priv.partition_cnt = 1;
	z->priv.partitions = &z->part;
	z->ops = *get_zhouyi_v3_ops();
	z->ops.destroy_command_pool = zy_destroy;
	z->ops.reserve = zy_reserve;
	z->part.ops = &z->ops;
	zy_idle(z, true);
}

static void zy_blocked(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_memory_manager *mm = &z->priv.mm;
	struct vm_area_struct vma = {
		.vm_pgoff = z->payload[0].desc.pa >> PAGE_SHIFT,
		.vm_end = PAGE_SIZE,
	};
	struct aipu_buf_request req = { .bytes = PAGE_SIZE, .align_in_page = 1 };
	int ret;

	KUNIT_EXPECT_TRUE(test, mm->trial_sealed);
	KUNIT_EXPECT_EQ(test, aipu_mm_mmap_buf(mm, &vma, &z->file[0]), -EBUSY);
	KUNIT_EXPECT_EQ(test, aipu_alloc_dma_iova_phy(mm, &req, &z->file[0]), -EBUSY);
	ret = aipu_job_manager_owner_guard_begin(m, aipu_file_ctx(&z->file[0]));
	if (!ret)
		aipu_job_manager_owner_guard_end(m);
	KUNIT_EXPECT_EQ(test, ret, -EBUSY);
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), -EBUSY);
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 1), -EBUSY);
}

static void zy_pinned(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_job *job;

	KUNIT_EXPECT_TRUE(test, m->trial_held);
	if (aipu_file_ctx(&z->file[0]))
		KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[0], NULL, -1), EPOLLERR);
	KUNIT_EXPECT_TRUE(test, m->pools[0].created);
	KUNIT_EXPECT_TRUE(test, m->mm->trial_sealed);
	KUNIT_ASSERT_FALSE(test, list_empty(&m->scheduled_head->node));
	job = list_first_entry(&m->scheduled_head->node, struct aipu_job, node);
	KUNIT_EXPECT_FALSE(test, job->wake_up);
	KUNIT_ASSERT_NOT_NULL(test, job->tcb_mapping.tbuf);
	KUNIT_EXPECT_EQ(test, job->tcb_mapping.tbuf->active_jobs, 1U);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, job->curr_hold_tcb));
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[0].desc.pa));
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[0].desc.pa + 2 * PAGE_SIZE));
}

/*
 * Destroy a RAM-only fixture after all activity, including deferred close,
 * has stopped. No such transition exists in the lab driver.
 */
static void zy_dispose_model(struct zy_fixture *z)
{
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_job *job;

	/* There is no NPU connected to these mappings. No synthetic DONE or retry. */
	list_for_each_entry(job, &m->scheduled_head->node, node) {
		aipu_mm_acquire_tcb(m->mm, &job->tcb_mapping);
		aipu_mm_acquire_payloads(m->mm, job->owner);
	}
	deinit_aipu_job_manager(m);
}

static void zy_preflight(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_memory_manager *mm = &z->priv.mm;
	struct aipu_mem_region *reg;
	int i;

	zy_prepare(test, 0, 0);
	zy_arm(z);
	/* Common validation rejects profiling on this fixture before trial_begin. */
	z->desc[0].enable_prof = 1;
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), -EINVAL);
	z->desc[0].enable_prof = 0;
	z->desc[0].is_coredump_en = 1;
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), -EOPNOTSUPP);
	z->desc[0].is_coredump_en = 0;
	mm->iova_arenas_ready = false;
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), -EOPNOTSUPP);
	mm->iova_arenas_ready = true;
	zy_idle(z, false);
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), -EBUSY);
	zy_idle(z, true);
	aipu_write32(z->part.reg, CMD_POOL_INTR_STATUS_REG(0), BIT(5));
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), -EBUSY);
	aipu_write32(z->part.reg, CMD_POOL_INTR_STATUS_REG(0), 0);
	for (i = 0; i < 2; i++) {
		reg = aipu_mm_find_region(mm, i ? z->tcbs[0].desc.pa : z->payload[0].desc.pa,
					  "alias");
		KUNIT_ASSERT_NOT_NULL(test, reg);
		atomic_inc(&reg->map_count);
		KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), -EBUSY);
		atomic_dec(&reg->map_count);
	}
	KUNIT_EXPECT_FALSE(test, mm->trial_sealed);
	KUNIT_EXPECT_EQ(test, aipu_read32(z->part.reg, TSM_CMD_SCHD_CTRL_HANDLE_REG), 0U);
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->tcbs[0].desc.pa));
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->payload[0].desc.pa));
}

static void zy_positive(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_job_status_query q = { .max_cnt = 1 };
	struct aipu_job_status_snapshot snap;

	zy_prepare(test, 0, 0);
	zy_arm(z);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	zy_blocked(test);
	zy_idle(z, true);
	aipu_job_manager_irq_bottom_half(&z->part); /* spurious work, no DONE */
	KUNIT_EXPECT_EQ(test, z->destroys, 0U);
	zy_status(test, 0, 0);
	zy_register_irq(test, 0, BIT(0));
	KUNIT_EXPECT_EQ(test, z->destroys, 1U);
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->payload[0].desc.pa));
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->tcbs[0].desc.pa));
	KUNIT_ASSERT_EQ(test, aipu_job_manager_take_job_status(m, &q, &snap, &z->file[0]), 0);
	KUNIT_ASSERT_EQ(test, snap.count, 1U);
	KUNIT_EXPECT_EQ(test, snap.status[0].job_id, z->desc[0].job_id);
	zy_blocked(test);
	aipu_job_manager_finish_job_status(m, &snap, false);
	zy_blocked(test);
	zy_status(test, 1, AIPU_JOB_STATE_DONE);
	KUNIT_EXPECT_FALSE(test, m->mm->trial_sealed);
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), -EBUSY);
}

static void zy_failed_destroy(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;

	zy_prepare(test, 0, 0);
	zy_arm(z);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	zy_idle(z, true);
	aipu_write32(z->part.reg, TSM_STATUS_REG, BIT(31));
	zy_register_irq(test, 0, BIT(0));
	zy_pinned(test);
	aipu_write32(z->part.reg, TSM_STATUS_REG, 0);
	zy_register_irq(test, 0, BIT(0));
	z->part.event_type = AIPU_IRQ_EVENT_RESET;
	aipu_job_manager_irq_bottom_half(&z->part);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_cancel_jobs(m, &z->file[0]), -EIO);
	KUNIT_EXPECT_EQ(test, z->destroys, 1U);
	zy_blocked(test);
	zy_status(test, 0, 0);
	zy_pinned(test);
	zy_dispose_model(z);
}

enum zy_veto { ZY_LATE, ZY_CLOSING, ZY_DUPLICATE };

static void zy_veto_completion(struct kunit *test, enum zy_veto veto)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;

	zy_prepare(test, 0, 0);
	zy_arm(z);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	zy_idle(z, true);
	if (veto == ZY_LATE)
		m->trial_deadline_ns = 0;
	if (veto == ZY_CLOSING)
		WRITE_ONCE(z->ctx[0].closing, true);
	z->duplicate = veto == ZY_DUPLICATE;
	zy_register_irq(test, 0, BIT(0));
	KUNIT_EXPECT_EQ(test, z->destroys, 1U);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_cancel_jobs(m, &z->file[0]), -EIO);
	zy_status(test, 0, 0);
	zy_blocked(test);
	zy_pinned(test);
	zy_dispose_model(z);
}

static void zy_late_done(struct kunit *test)
{
	zy_veto_completion(test, ZY_LATE);
}

static void zy_close_race(struct kunit *test)
{
	zy_veto_completion(test, ZY_CLOSING);
}

static void zy_duplicate_done(struct kunit *test)
{
	zy_veto_completion(test, ZY_DUPLICATE);
}

static void zy_late_signal(struct kunit *test)
{
	struct zy_fixture *z = test->priv;

	zy_prepare(test, 0, 0);
	zy_arm(z);
	z->late_signal = true;
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	zy_idle(z, true);
	zy_register_irq(test, 0, BIT(0));
	KUNIT_EXPECT_EQ(test, z->destroys, 1U);
	zy_status(test, 0, 0);
	zy_pinned(test);
	zy_dispose_model(z);
}

static void zy_dispatch_error(struct kunit *test)
{
	struct zy_fixture *z = test->priv;

	zy_prepare(test, 0, 0);
	zy_arm(z);
	z->command_error = true;
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), -EFAULT);
	KUNIT_EXPECT_EQ(test, aipu_read32(z->part.reg, TSM_CMD_SCHD_CTRL_HANDLE_REG),
			(u32)TSM_ABORT_CMD_POOL(0));
	zy_register_irq(test, 0, BIT(0));
	KUNIT_EXPECT_EQ(test, z->destroys, 0U);
	zy_status(test, 0, 0);
	zy_pinned(test);
	zy_dispose_model(z);
}

static void zy_abort_timeout(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;

	zy_prepare(test, 0, 0);
	zy_arm(z);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_cancel_jobs(m, &z->file[0]), -ETIMEDOUT);
	zy_idle(z, true);
	zy_register_irq(test, 0, BIT(0));
	KUNIT_EXPECT_EQ(test, aipu_job_manager_cancel_jobs(m, &z->file[0]), -EIO);
	KUNIT_EXPECT_EQ(test, z->destroys, 0U);
	zy_pinned(test);
	zy_dispose_model(z);
}

static void zy_wrong_tail(struct kunit *test)
{
	struct zy_fixture *z = test->priv;

	zy_prepare(test, 0, 0);
	zy_arm(z);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	zy_idle(z, true);
	z->desc[1].last_task_tcb_pa = z->desc[0].first_task_tcb_pa + sizeof(struct aipu_tcb);
	zy_register_irq(test, 1, BIT(0));
	zy_register_irq(test, 0, BIT(0));
	KUNIT_EXPECT_EQ(test, z->destroys, 0U);
	zy_status(test, 0, 0);
	zy_pinned(test);
	zy_dispose_model(z);
}

/* For freeing fixture references only, after the RAM model has been destroyed. */
static int zy_model_gone(struct aipu_file_ctx *ctx, struct file *file)
{
	return 0;
}

static void zy_remove_held(struct kunit *test)
{
	static const struct aipu_file_ctx_ops ops = {
		.quiesce = zy_quiesce, .release = zy_release,
		.dev = zy_dev, .priv_put = zy_put,
	};
	struct zy_fixture *z = test->priv;
	struct aipu_file_ctx_ops cleanup = ops;
	struct aipu_file_ctx *ctx;

	init_completion(&z->priv.released);
	KUNIT_ASSERT_TRUE(test, aipu_priv_get(&z->priv));
	ctx = aipu_file_ctx_alloc(&z->priv, &ops, THIS_MODULE);
	KUNIT_ASSERT_NOT_ERR_OR_NULL(test, ctx);
	aipu_mm_init_file_ctx(ctx);
	z->file[0].private_data = ctx;
	zy_prepare(test, 0, 0);
	zy_arm(z);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	zy_idle(z, true);
	zy_register_irq(test, 0, BIT(0) | BIT(3));
	aipu_file_ctx_get(ctx);
	KUNIT_EXPECT_EQ(test, aipu_file_ctx_close(&z->file[0]), 0);
	flush_delayed_work(&ctx->close_work);
	aipu_priv_begin_remove(&z->priv);
	aipu_priv_put(&z->priv); /* drop the driver's reference without blocking KUnit */
	zy_irq(z, 0, BIT(0));
	flush_delayed_work(&ctx->close_work);
	cancel_delayed_work_sync(&ctx->close_work);
	KUNIT_EXPECT_FALSE(test, aipu_file_ctx_is_released(ctx));
	KUNIT_EXPECT_FALSE(test, completion_done(&z->priv.released));
	KUNIT_EXPECT_GT(test, kref_read(&ctx->kref), 1U);
	KUNIT_EXPECT_EQ(test, z->destroys, 0U);
	zy_pinned(test);
	zy_dispose_model(z);
	cleanup.quiesce = zy_model_gone;
	ctx->ops = &cleanup;
	mod_delayed_work(system_long_wq, &ctx->close_work, 0);
	flush_delayed_work(&ctx->close_work);
	cancel_delayed_work_sync(&ctx->close_work);
	KUNIT_EXPECT_TRUE(test, aipu_file_ctx_is_released(ctx));
	aipu_file_ctx_put(ctx);
	KUNIT_EXPECT_TRUE(test, completion_done(&z->priv.released));
}

static struct kunit_case zy_cases[] = {
	KUNIT_CASE(zy_preflight),
	KUNIT_CASE(zy_positive),
	KUNIT_CASE(zy_failed_destroy),
	KUNIT_CASE(zy_late_signal),
	KUNIT_CASE(zy_late_done),
	KUNIT_CASE(zy_close_race),
	KUNIT_CASE(zy_duplicate_done),
	KUNIT_CASE(zy_dispatch_error),
	KUNIT_CASE(zy_abort_timeout),
	KUNIT_CASE(zy_wrong_tail),
	KUNIT_CASE(zy_remove_held),
	{}
};
