// SPDX-License-Identifier: GPL-2.0
/*
 * Force-include only for aipu_mm.o in an ARM64 KUnit guest. Run on
 * QEMU virt with SMMUv3, PCI_HOST_GENERIC and an unbound pci-testdev.
 * Only the command registers are RAM. All DMA mappings, file ownership,
 * scheduling, IRQ transitions, teardown and status handling use the KMD.
 */
#include <kunit/test.h>
#include <linux/file.h>
#include <linux/kthread.h>
#include <linux/iopoll.h>
#include <linux/pci.h>
#include <linux/iommu.h>
#include "config.h"
#include "aipu_priv.h"
#include "aipu_file.h"
#include "aipu_mm.h"
#include "aipu_common.h"
#include "aipu_dma_buf.h"
#include "v3.h"

static void aipu_mm_configure_iommu(struct aipu_memory_manager *mm);
static int aipu_mm_init_iova_pools(struct aipu_memory_manager *mm);
static void aipu_mm_destroy_iova_pools(struct aipu_memory_manager *mm);
static void aipu_mm_set_safe_dma_api_range(struct aipu_memory_manager *mm);
static struct aipu_mem_region *aipu_mm_find_region(struct aipu_memory_manager *mm,
						   u64 iova, char *log_str);

struct zy_fixture {
	struct platform_device *pdev;
	struct pci_dev *pci;
	struct aipu_priv priv;
	struct aipu_partition part;
	struct aipu_file_ctx ctx[2];
	struct file file[2];
	struct aipu_buf_request payload[2];
	struct aipu_buf_request tcbs[2];
	struct aipu_job_desc desc[2];
	struct aipu_operations ops;
	u32 late_pool, late_irq, late_tsm;
#ifdef ZY_ADMISSION_TEST
	unsigned int destroys;
	bool duplicate;
	bool command_error;
	bool late_signal;
#endif
};

static int zy_init(struct kunit *test)
{
	struct zy_fixture *z = kunit_kzalloc(test, sizeof(*z), GFP_KERNEL);
	struct aipu_memory_manager *mm;
	struct aipu_priv *priv;
	int i, ret;

	KUNIT_ASSERT_NOT_NULL(test, z);
	test->priv = z;
	priv = &z->priv;
	mm = &priv->mm;
	z->pdev = platform_device_register_simple("zhouyi-test", -1, NULL, 0);
	KUNIT_ASSERT_NOT_ERR_OR_NULL(test, z->pdev);
	priv->dev = &z->pdev->dev;
	kref_init(&priv->kref);
	mutex_init(&priv->state_lock);
	priv->is_init = true;
	priv->version = AIPU_ISA_VERSION_ZHOUYI_V3;
	KUNIT_ASSERT_EQ(test, dma_coerce_mask_and_coherent(priv->dev, DMA_BIT_MASK(32)), 0);
	KUNIT_ASSERT_EQ(test, aipu_init_mm(mm, z->pdev, priv->version), 0);
	z->pci = pci_get_device(0x1b36, 0x0005, NULL);
	KUNIT_ASSERT_NOT_NULL(test, z->pci);
	KUNIT_ASSERT_NULL(test, z->pci->dev.driver);
	mm->dev = &z->pci->dev;
	mm->iommu_domain = iommu_get_domain_for_dev(mm->dev);
	KUNIT_ASSERT_NOT_NULL(test, mm->iommu_domain);
	KUNIT_ASSERT_EQ(test, mm->iommu_domain->type, (unsigned int)IOMMU_DOMAIN_DMA);
	aipu_mm_configure_iommu(mm);
	kunit_info(test, "page size %lu, strict DMA domain on %s", PAGE_SIZE, dev_name(mm->dev));
	ret = aipu_mm_init_iova_pools(mm);
	KUNIT_ASSERT_EQ(test, ret, 0);
	KUNIT_ASSERT_EQ(test, init_aipu_job_manager(&priv->job_manager, mm, priv), 0);
	priv->reg.size = SZ_4K;
	priv->reg.kern = (void __iomem *)kunit_kzalloc(test, SZ_4K, GFP_KERNEL);
	KUNIT_ASSERT_NOT_NULL(test, priv->reg.kern);
	z->part.dev = priv->dev;
	z->part.priv = priv;
	z->part.reg = &priv->reg;
	z->part.ops = get_zhouyi_v3_ops();
	z->part.version = priv->version;
	z->part.cluster_cnt = 1;
	atomic_set(&z->part.clusters[0].en_core_cnt, 1);
	KUNIT_ASSERT_EQ(test, aipu_job_manager_set_partitions_info(&priv->job_manager,
								  1, &z->part), 0);
	for (i = 0; i < 2; i++) {
		kref_init(&z->ctx[i].kref);
		z->ctx[i].priv = priv;
		aipu_mm_init_file_ctx(&z->ctx[i]);
		z->file[i].private_data = &z->ctx[i];
	}
	return 0;
}

static void zy_exit(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_memory_manager *mm = &z->priv.mm;
	int i;

	deinit_aipu_job_manager(&z->priv.job_manager);
	for (i = 0; i < 2; i++) {
		aipu_mm_free_buffers(mm, &z->file[i]);
		KUNIT_EXPECT_EQ(test, kref_read(&z->ctx[i].kref), 1U);
	}
	if (mm->gm_policy_attr)
		aipu_common_destroy_attr(z->priv.dev, &mm->gm_policy_attr);
	mm->gm_policy_attr = NULL;
	aipu_deinit_mm(mm);
	pci_dev_put(z->pci);
	platform_device_unregister(z->pdev);
}

static void zy_prepare(struct kunit *test, int n, int owner)
{
	struct zy_fixture *z = test->priv;
	struct aipu_memory_manager *mm = &z->priv.mm;
	struct aipu_buf_request *t = &z->tcbs[n], *p = &z->payload[n];
	struct aipu_job_desc *d = &z->desc[n];
	struct aipu_tcb *chain;

	p->bytes = 3 * PAGE_SIZE;
	p->align_in_page = 1;
	p->data_type = AIPU_MM_DATA_TYPE_REUSE;
	KUNIT_ASSERT_EQ(test, aipu_alloc_dma_iova_phy(mm, p, &z->file[owner]), 0);
	t->bytes = PAGE_SIZE;
	t->align_in_page = 1;
	t->data_type = AIPU_MM_DATA_TYPE_TCB;
	t->asid = 1;
	KUNIT_ASSERT_EQ(test, aipu_alloc_dma_iova_phy(mm, t, &z->file[owner]), -EINVAL);
	t->asid = 0;
	KUNIT_ASSERT_EQ(test, aipu_alloc_dma_iova_phy(mm, t, &z->file[owner]), 0);
	d->aipu_version = z->priv.version;
	d->job_id = 100 + n;
	d->enable_poll_opt = 1;
	d->exec_flag = AIPU_JOB_EXEC_FLAG_QOS_SLOW | AIPU_JOB_EXEC_FLAG_MULTI_GROUP;
	d->head_tcb_pa = t->desc.pa;
	d->first_task_tcb_pa = t->desc.pa + 3 * sizeof(*chain);
	d->tail_tcb_pa = d->last_task_tcb_pa = d->first_task_tcb_pa;
	chain = aipu_mm_get_tcb(mm, t->desc.pa);
	KUNIT_ASSERT_NOT_NULL(test, chain);
	chain[0].flag = 3U << 16;
	chain[0].next = lower_32_bits(d->first_task_tcb_pa);
	/* Compass encodes INIT grid ID at +22. No KMD reader depends on +20. */
	((u32 *)&chain[0])[5] = (n + 1) << 16;
	chain[3].flag = TCB_FLAG_TASK_TYPE_TASK | TCB_FLAG_END_TYPE_GROUP_END;
	chain[3].task.grid_id = n + 1;
	chain[3].task.tcbp = chain[0].next;
}

static bool zy_mapped(struct zy_fixture *z, u64 pa)
{
	return iommu_iova_to_phys(z->priv.mm.iommu_domain, pa) != 0;
}

static int zy_submit(struct zy_fixture *z, int n, int owner)
{
	return aipu_job_manager_scheduler(&z->priv.job_manager, &z->desc[n], &z->file[owner]);
}

static void zy_irq(struct zy_fixture *z, int n, u32 type)
{
	struct job_irq_info info = {
		.tail_tcbp = lower_32_bits(z->desc[n].last_task_tcb_pa),
	};

	aipu_job_manager_irq_upper_half(&z->part, type, &info);
	aipu_job_manager_irq_bottom_half(&z->part);
}

static void zy_idle(struct zy_fixture *z, bool idle)
{
	aipu_write32(z->part.reg, CMD_POOL_STATUS_REG(0), idle ? BIT(6) : 0);
}

static void zy_status(struct kunit *test, int count, int expected)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_job_status_query q = { .max_cnt = 4 };
	struct aipu_job_status_snapshot snap;
	int i;

	KUNIT_ASSERT_EQ(test, aipu_job_manager_take_job_status(m, &q, &snap, &z->file[0]), 0);
	KUNIT_EXPECT_EQ(test, q.poll_cnt, count);
	for (i = 0; i < q.poll_cnt; i++)
		KUNIT_EXPECT_EQ(test, snap.status[i].state, expected);
	aipu_job_manager_finish_job_status(m, &snap, true);
}

static int zy_quiesce(struct aipu_file_ctx *ctx, struct file *file)
{
	struct aipu_priv *priv = ctx->priv;

	return aipu_job_manager_cancel_jobs(&priv->job_manager, file);
}

static void zy_release(struct aipu_file_ctx *ctx, struct file *file)
{
	struct aipu_priv *priv = ctx->priv;

	aipu_mm_free_buffers(&priv->mm, file);
}

static struct device *zy_dev(void *priv)
{
	return ((struct aipu_priv *)priv)->dev;
}

static void zy_put(void *priv)
{
	aipu_priv_put(priv);
}

#ifdef ZY_ADMISSION_TEST
#include "zhouyi-admission/cases.h"
#else
static void zy_link_reuse(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_memory_manager *mm = &z->priv.mm;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_hold_tcb_buf *hold;
	struct aipu_tcb *chain;
	u64 data, first;

	zy_prepare(test, 0, 0);
	zy_prepare(test, 1, 0);
	first = z->tcbs[0].desc.pa;
	data = z->payload[0].desc.pa;
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 1), -EPERM);
	KUNIT_ASSERT_EQ(test, aipu_mm_cache_op(mm, &z->tcbs[0].desc, &z->file[0], false), 0);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, first));
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, first));
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, data + 2 * PAGE_SIZE));
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->tcbs[1].desc.pa));
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), -EBUSY);
	hold = aipu_mm_get_hold_htbuf(mm, m->pools[0].qlist[AIPU_JOB_QOS_SLOW].curr_tail);
	KUNIT_ASSERT_NOT_NULL(test, hold);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, hold->head));
	KUNIT_ASSERT_EQ(test, zy_submit(z, 1, 0), 0);
	KUNIT_EXPECT_EQ(test, READ_ONCE(hold->hold_tcb->next), lower_32_bits(z->tcbs[1].desc.pa));
	zy_irq(z, 0, BIT(0));
	zy_status(test, 0, 0);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, data));
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, first));
	zy_idle(z, true);
	zy_irq(z, 1, BIT(0));
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, first));
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, data));
	KUNIT_EXPECT_EQ(test, READ_ONCE(hold->hold_tcb->next), 0U);
	chain = aipu_mm_get_tcb(mm, first);
	KUNIT_EXPECT_EQ(test, ((u32 *)&chain[0])[5], 1U << 16);
	KUNIT_EXPECT_EQ(test, READ_ONCE(chain[3].next), 0U);
	zy_status(test, 2, AIPU_JOB_STATE_DONE);
	zy_idle(z, false);
	z->desc[0].job_id++;
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	zy_idle(z, true);
	zy_irq(z, 0, BIT(0));
	zy_status(test, 1, AIPU_JOB_STATE_DONE);
}

struct zy_close {
	struct zy_fixture *z;
	struct completion start, finish;
	int ret;
};

static int zy_close_thread(void *arg)
{
	struct zy_close *c = arg;

	wait_for_completion(&c->start);
	c->ret = aipu_job_manager_cancel_jobs(&c->z->priv.job_manager, &c->z->file[0]);
	complete(&c->finish);
	return 0;
}

static void zy_stall_close(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct zy_close c = { .z = z };

	zy_prepare(test, 0, 0);
	zy_prepare(test, 1, 1);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->payload[1].desc.pa));
	KUNIT_ASSERT_EQ(test, zy_submit(z, 1, 1), 0);
	WRITE_ONCE(z->ctx[0].closing, true);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_cancel_jobs(m, &z->file[0]), -EBUSY);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[1], NULL, -1), 0U);
	WRITE_ONCE(z->ctx[1].closing, true);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_cancel_jobs(m, &z->file[0]), -ETIMEDOUT);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[0], NULL, -1), EPOLLERR);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_poll(m, &z->file[1], NULL, -1), EPOLLERR);
	zy_irq(z, 0, BIT(0));
	zy_irq(z, 1, BIT(0));
	zy_status(test, 0, 0);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_owner_guard_begin(m, &z->ctx[0]), -EBUSY);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[0].desc.pa));
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[1].desc.pa));
	zy_idle(z, true);
	init_completion(&c.start);
	init_completion(&c.finish);
	KUNIT_ASSERT_NOT_ERR_OR_NULL(test, kthread_run(zy_close_thread, &c, "zy-close"));
	complete(&c.start);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_cancel_jobs(m, &z->file[1]), 0);
	wait_for_completion(&c.finish);
	KUNIT_EXPECT_EQ(test, c.ret, 0);
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->payload[0].desc.pa));
	KUNIT_EXPECT_TRUE(test, list_empty(&m->scheduled_head->node));
}

static void zy_deferred_close(struct kunit *test)
{
	static const struct aipu_file_ctx_ops ops = {
		.quiesce = zy_quiesce, .release = zy_release,
		.dev = zy_dev, .priv_put = zy_put,
	};
	struct zy_fixture *z = test->priv;
	struct aipu_file_ctx *ctx;

	KUNIT_ASSERT_TRUE(test, aipu_priv_get(&z->priv));
	ctx = aipu_file_ctx_alloc(&z->priv, &ops, THIS_MODULE);
	KUNIT_ASSERT_NOT_ERR_OR_NULL(test, ctx);
	aipu_mm_init_file_ctx(ctx);
	z->file[0].private_data = ctx;
	zy_prepare(test, 0, 0);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	/* Keep an observer reference while the real close worker runs. */
	aipu_file_ctx_get(ctx);
	KUNIT_EXPECT_EQ(test, aipu_file_ctx_close(&z->file[0]), 0);
	KUNIT_EXPECT_NULL(test, z->file[0].private_data);
	flush_delayed_work(&ctx->close_work);
	KUNIT_EXPECT_TRUE(test, aipu_file_ctx_is_closing(ctx));
	KUNIT_EXPECT_FALSE(test, aipu_file_ctx_is_released(ctx));
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[0].desc.pa));
	zy_irq(z, 0, BIT(0));
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[0].desc.pa));
	zy_idle(z, true);
	flush_delayed_work(&ctx->close_work);
	cancel_delayed_work_sync(&ctx->close_work);
	KUNIT_EXPECT_TRUE(test, aipu_file_ctx_is_released(ctx));
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->payload[0].desc.pa));
	KUNIT_EXPECT_EQ(test, kref_read(&ctx->kref), 1U);
	aipu_file_ctx_put(ctx);
	KUNIT_EXPECT_EQ(test, kref_read(&z->priv.kref), 1U);
}

static void zy_failed_foreign_link(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;

	zy_prepare(test, 0, 0);
	zy_prepare(test, 1, 1);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	aipu_write32(z->part.reg, TSM_STATUS_REG, BIT(31));
	KUNIT_EXPECT_EQ(test, zy_submit(z, 1, 1), -EFAULT);
	KUNIT_EXPECT_NE(test, aipu_read32(z->part.reg, TSM_CMD_SCHD_CTRL_HANDLE_REG),
			(u32)TSM_ABORT_CMD_POOL(0));
	WRITE_ONCE(z->ctx[1].closing, true);
	zy_idle(z, true);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_cancel_jobs(m, &z->file[1]), -EBUSY);
	zy_irq(z, 1, BIT(0));
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[1].desc.pa));
	zy_status(test, 0, 0);
	WRITE_ONCE(z->ctx[0].closing, true);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_cancel_jobs(m, &z->file[1]), 0);
	zy_status(test, 1, AIPU_JOB_STATE_EXCEPTION);
}

static void zy_rejected(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;

	zy_prepare(test, 0, 0);
	zy_prepare(test, 1, 0);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	aipu_write32(z->part.reg, TSM_STATUS_REG, BIT(31));
	KUNIT_EXPECT_EQ(test, zy_submit(z, 1, 0), -EFAULT);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[1].desc.pa));
	KUNIT_EXPECT_EQ(test, aipu_job_manager_idle_guard_begin(m), -EBUSY);
	zy_status(test, 0, 0);
	zy_idle(z, true);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_abort_cmd_pool(m), 0);
	zy_status(test, 1, AIPU_JOB_STATE_EXCEPTION);
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->tcbs[1].desc.pa));
}

static void zy_fault(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_job *job;

	zy_prepare(test, 0, 0);
	z->desc[0].is_coredump_en = 1;
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	zy_irq(z, 0, BIT(3));
	job = list_first_entry(&m->scheduled_head->node, struct aipu_job, node);
	KUNIT_ASSERT_EQ(test, job->state, AIPU_JOB_STATE_CORED_WAIT);
	flush_delayed_work(&job->coredump_timeout_work);
	aipu_job_manager_irq_bottom_half(&z->part);
	zy_status(test, 0, 0);
	z->part.event_type = AIPU_IRQ_EVENT_RESET;
	aipu_job_manager_irq_bottom_half(&z->part);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[0].desc.pa));
	zy_idle(z, true);
	aipu_write32(z->part.reg, CMD_POOL_INTR_STATUS_REG(0), BIT(0));
	KUNIT_EXPECT_EQ(test, aipu_job_manager_abort_cmd_pool(m), -EBUSY);
	zy_status(test, 0, 0);
	aipu_write32(z->part.reg, CMD_POOL_INTR_STATUS_REG(0), 0);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_abort_cmd_pool(m), 0);
	zy_status(test, 1, AIPU_JOB_STATE_EXCEPTION);
}

static void zy_single_asid(struct kunit *test, bool pages)
{
	struct zy_fixture *z = test->priv;
	struct aipu_memory_manager *mm = &z->priv.mm;
	struct aipu_mem_region *data, *tcbs;

	aipu_mm_destroy_iova_pools(mm);
	mm->valid_asid_cnt = 1;
	aipu_mm_set_safe_dma_api_range(mm);
	KUNIT_ASSERT_EQ(test, mm->dev->bus_dma_limit, (u64)SZ_1G * 3 - 1);
	mm->page_backed = pages;
	z->priv.job_manager.asid0_base = aipu_mm_get_asid_base(mm, 0);
	zy_prepare(test, 0, 0);
	zy_prepare(test, 1, 0);
	data = aipu_mm_find_region(mm, z->payload[0].desc.pa, "payload");
	tcbs = aipu_mm_find_region(mm, z->tcbs[0].desc.pa, "tcbs");
	KUNIT_ASSERT_NOT_NULL(test, data);
	KUNIT_ASSERT_NOT_NULL(test, tcbs);
	KUNIT_EXPECT_EQ(test, !!data->dma_sgt, pages);
	KUNIT_EXPECT_EQ(test, !!tcbs->dma_sgt, pages);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	KUNIT_EXPECT_EQ(test, data->device_owned, pages);
	KUNIT_EXPECT_EQ(test, tcbs->device_owned, pages);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 1, 0), 0);
	zy_irq(z, 0, BIT(0));
	zy_status(test, 0, 0);
	KUNIT_EXPECT_EQ(test, data->device_owned, pages);
	zy_idle(z, true);
	zy_irq(z, 1, BIT(0));
	KUNIT_EXPECT_FALSE(test, data->device_owned);
	KUNIT_EXPECT_FALSE(test, tcbs->device_owned);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[0].desc.pa));
	zy_status(test, 2, AIPU_JOB_STATE_DONE);
}

static void zy_sg(struct kunit *test)
{
	zy_single_asid(test, true);
}

static void zy_coherent(struct kunit *test)
{
	zy_single_asid(test, false);
}

static void zy_no_idle(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;

	zy_prepare(test, 0, 0);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	zy_irq(z, 0, BIT(0));
	zy_status(test, 0, 0);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[0].desc.pa));
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), -EBUSY);
	for (unsigned int bit = 2; bit <= 4; bit++) {
		aipu_write32(z->part.reg, CMD_POOL_STATUS_REG(0), BIT(6) | BIT(bit));
		KUNIT_EXPECT_EQ(test, aipu_job_manager_abort_cmd_pool(m), -EIO);
		KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[0].desc.pa));
		zy_status(test, 0, 0);
	}
	aipu_write32(z->part.reg, CMD_POOL_STATUS_REG(0), U32_MAX);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_abort_cmd_pool(m), -EIO);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->tcbs[0].desc.pa));
	zy_idle(z, true);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_abort_cmd_pool(m), 0);
	zy_status(test, 1, AIPU_JOB_STATE_EXCEPTION);
}

static void zy_rollback(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_job_manager *m = &z->priv.job_manager;
	struct aipu_memory_manager *mm = &z->priv.mm;
	struct aipu_mem_region *reg;
	struct aipu_tcb *chain;

	zy_prepare(test, 0, 0);
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	zy_prepare(test, 1, 0);
	reg = aipu_mm_find_region(mm, z->tcbs[1].desc.pa, "pre-link failure");
	KUNIT_ASSERT_NOT_NULL(test, reg);
	m->quiescing = true;
	KUNIT_EXPECT_EQ(test, zy_submit(z, 1, 0), -EBUSY);
	m->quiescing = false;
	KUNIT_EXPECT_FALSE(test, reg->device_owned);
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, z->payload[1].desc.pa));
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, z->payload[0].desc.pa));
	chain = aipu_mm_get_tcb(mm, z->tcbs[1].desc.pa);
	KUNIT_EXPECT_EQ(test, READ_ONCE(chain[3].next), 0U);
	zy_idle(z, true);
	zy_irq(z, 0, BIT(0));
	zy_status(test, 1, AIPU_JOB_STATE_DONE);
	zy_idle(z, false);
	aipu_write32(z->part.reg, TSM_STATUS_REG, BIT(31));
	KUNIT_EXPECT_EQ(test, zy_submit(z, 1, 0), -EFAULT);
	KUNIT_EXPECT_TRUE(test, reg->device_owned);
	zy_idle(z, true);
	KUNIT_EXPECT_EQ(test, aipu_job_manager_abort_cmd_pool(m), 0);
	KUNIT_EXPECT_FALSE(test, reg->device_owned);
	zy_status(test, 0, 0);
}

static void zy_export(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_dma_buf_request req = { .bytes = PAGE_SIZE * 2 };
	struct aipu_dma_buf info = {};
	struct aipu_bind_buf_desc bind = { .exec_id = 11 };
	struct aipu_buf_request arena = {
		.exec_id = 11, .align_in_page = 1, .asid = 1,
		.bytes = 4 * PAGE_SIZE, .alloc_mode = AIPU_DMA_BUF_MALLOC_IOVA,
	};
	struct dma_buf_attachment *attach;
	struct dma_buf *buf;
	struct sg_table *sgt;
	long refs;

	zy_prepare(test, 0, 0);
	KUNIT_ASSERT_EQ(test, aipu_alloc_dma_buf(&z->priv, &req), 0);
	info.fd = req.fd;
	KUNIT_ASSERT_EQ(test, aipu_get_dma_buf_info(&info), 0);
	buf = dma_buf_get(req.fd);
	KUNIT_ASSERT_NOT_ERR_OR_NULL(test, buf);
	attach = dma_buf_attach(buf, z->priv.mm.dev);
	KUNIT_ASSERT_NOT_ERR_OR_NULL(test, attach);
	sgt = dma_buf_map_attachment_unlocked(attach, DMA_BIDIRECTIONAL);
	KUNIT_ASSERT_NOT_ERR_OR_NULL(test, sgt);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, info.pa));
	KUNIT_ASSERT_EQ(test, dma_buf_begin_cpu_access(buf, DMA_BIDIRECTIONAL), 0);
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, info.pa));
	bind.fd = req.fd;
	KUNIT_ASSERT_EQ(test, aipu_alloc_dma_iova_phy(&z->priv.mm, &arena, &z->file[0]), 0);
	KUNIT_EXPECT_EQ(test, aipu_bind_dma_buf(&z->priv.mm, &bind, &z->file[0]), -EBUSY);
	KUNIT_EXPECT_EQ(test, zy_submit(z, 0, 0), -EBUSY);
	KUNIT_ASSERT_EQ(test, dma_buf_end_cpu_access(buf, DMA_BIDIRECTIONAL), 0);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, info.pa));
	KUNIT_ASSERT_EQ(test, aipu_bind_dma_buf(&z->priv.mm, &bind, &z->file[0]), 0);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, bind.pa));
	KUNIT_ASSERT_EQ(test, zy_submit(z, 0, 0), 0);
	KUNIT_EXPECT_EQ(test, dma_buf_begin_cpu_access(buf, DMA_FROM_DEVICE), -EBUSY);
	zy_idle(z, true);
	zy_irq(z, 0, BIT(0));
	zy_status(test, 1, AIPU_JOB_STATE_DONE);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, bind.pa));
	KUNIT_EXPECT_EQ(test, aipu_mm_unbind_dma_buf(&z->priv.mm, bind.pa, &z->file[1]), -EPERM);
	KUNIT_ASSERT_EQ(test, aipu_mm_unbind_dma_buf(&z->priv.mm, bind.pa, &z->file[0]), 0);
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, bind.pa));
	dma_buf_unmap_attachment_unlocked(attach, sgt, DMA_BIDIRECTIONAL);
	dma_buf_detach(buf, attach);
	/* The KMD releases its binding reference on a worker. */
	KUNIT_ASSERT_EQ(test, read_poll_timeout(file_count, refs, refs == 2, 1000, 500000,
					       false, buf->file), 0);
	dma_buf_put(buf);
	KUNIT_ASSERT_EQ(test, aipu_free_dma_buf(&z->priv, req.fd), 0);
	flush_delayed_fput();
	KUNIT_EXPECT_EQ(test, kref_read(&z->priv.kref), 1U);
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, info.pa));
}

static void zy_rebind(struct kunit *test)
{
	struct zy_fixture *z = test->priv;
	struct aipu_memory_manager *mm = &z->priv.mm;
	struct aipu_rebind_transaction *txn;
	struct aipu_rebind_buf_desc move = { .exec_id = 42 };
	struct aipu_buf_request dst = {
		.exec_id = 42, .align_in_page = 1, .asid = 1,
		.bytes = 12 * PAGE_SIZE, .alloc_mode = AIPU_DMA_BUF_MALLOC_IOVA,
	};
	struct aipu_buf_desc *p = &z->payload[0].desc;

	zy_prepare(test, 0, 0);
	KUNIT_ASSERT_EQ(test, aipu_alloc_dma_iova_phy(mm, &dst, &z->file[0]), 0);
	move.pa_unmap = p->pa;
	KUNIT_ASSERT_EQ(test, aipu_prepare_rebind_dma_iova_phy(mm, &move, &z->file[0], &txn), 0);
	aipu_finish_rebind_dma_iova_phy(mm, txn, false);
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, move.pa));
	KUNIT_ASSERT_EQ(test, aipu_mm_cache_op(mm, p, &z->file[0], false), 0);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, move.pa_unmap));
	KUNIT_ASSERT_EQ(test, aipu_prepare_rebind_dma_iova_phy(mm, &move, &z->file[0], &txn), 0);
	aipu_finish_rebind_dma_iova_phy(mm, txn, true);
	KUNIT_EXPECT_TRUE(test, zy_mapped(z, move.pa));
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, move.pa_unmap));
	p->pa = move.pa;
	KUNIT_ASSERT_EQ(test, aipu_mm_cache_op(mm, p, &z->file[0], true), 0);
	KUNIT_EXPECT_FALSE(test, zy_mapped(z, move.pa));
}

#include "test-zhouyi-overlap.h"
#include "test-zhouyi-ordinary.h"
#include "test-zhouyi-compass.h"

static struct kunit_case zy_cases[] = {
	KUNIT_CASE(zy_retirement_window),
	KUNIT_CASE(zy_ordinary_reuse),
	KUNIT_CASE(zy_linked_routing),
	KUNIT_CASE(zy_open_routing),
	KUNIT_CASE(zy_compass_release),
	KUNIT_CASE(zy_link_reuse),
	KUNIT_CASE(zy_stall_close),
	KUNIT_CASE(zy_rejected),
	KUNIT_CASE(zy_deferred_close),
	KUNIT_CASE(zy_failed_foreign_link),
	KUNIT_CASE(zy_fault),
	KUNIT_CASE(zy_sg),
	KUNIT_CASE(zy_coherent),
	KUNIT_CASE(zy_no_idle),
	KUNIT_CASE(zy_rollback),
	KUNIT_CASE(zy_export),
	KUNIT_CASE(zy_rebind),
	KUNIT_CASE(zy_single_cost),
	KUNIT_CASE(zy_shared_cost),
	KUNIT_CASE(zy_independent_cost),
	KUNIT_CASE(zy_concurrent),
	KUNIT_CASE(zy_independent_pools),
	KUNIT_CASE(zy_shared_pools),
	KUNIT_CASE(zy_sync_rollback),
	KUNIT_CASE(zy_error_poll),
	KUNIT_CASE(zy_stop_poll),
	{}
};

#endif

static struct kunit_suite zy_suite = {
	.name = "zhouyi-r2p1",
	.init = zy_init,
	.exit = zy_exit,
	.test_cases = zy_cases,
};

kunit_test_suite(zy_suite);
