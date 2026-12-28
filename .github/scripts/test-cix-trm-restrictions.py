#!/usr/bin/env python3
"""Run prepared display boundary checks and VPU suspend fault paths as C.

The real source functions are compiled with substitutes for hardware and kernel
services. Work products stay in the caller's explicitly selected directory.
"""

import argparse
import runpy
import subprocess
from pathlib import Path

extract = runpy.run_path(str(Path(__file__).with_name("test-cix-dpu-sequencing.py")))["function"]

GPU_STUBS = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <stdio.h>
typedef uint32_t u32;
#define __iomem
#define swap(a,b) do { typeof(a) tmp=(a);(a)=(b);(b)=tmp; } while(0)
#define BIT(n) (1U << (n))
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define L_IT BIT(4)
#define L_R2R BIT(5)
#define L_FT BIT(6)
#define L_ITSEL(n) (n)
#define L_FTSEL(n) ((n)<<16)
#define LAYER_LT_COEFFTAB 0
#define LAYER_RGB_RGB_COEFF0 1
#define LINLONDP_N_CTM_COEFFS 1
#define KERNEL_VERSION(a,b,c) (((a)<<16)|((b)<<8)|(c))
#define LINUX_VERSION_CODE KERNEL_VERSION(7,2,0)
#define drm_atomic_state drm_atomic_commit
#define linlondp_lut_to_fgamma_coeffs drm_lut_to_fgamma_coeffs
#define linlondp_ctm_to_coeffs drm_ctm_to_coeffs
#define linlondp_pipeline_composition_size pipeline_composition_size
#define DRM_COLOR_FORMAT_YCBCR420 BIT(3)
#define DRM_OUTPUT_COLOR_FORMAT_YCBCR420 3
#define DRM_MODE_BLEND_PIXEL_NONE 0
#define DRM_MODE_ROTATE_0 0
#define DRM_FORMAT_X0L2 1
#define DRM_FORMAT_YUV420_10BIT 2
#define AFBC_FORMAT_MOD_BLOCK_SIZE_MASK 15
#define AFBC_FORMAT_MOD_BLOCK_SIZE_32x8 2
#define LINLONDP_PIPELINE_COMPIZS BIT(1)
#define DRM_DEBUG_ATOMIC(...) ((void)0)
#define WARN_ON(x) (x)
#define IS_ERR(x) false
#define PTR_ERR(x) (-EIO)
#define is_power_of_2(x) ((x) && !((x)&((x)-1)))
#define __fls(x) (31-__builtin_clz(x))
#define __ffs(x) __builtin_ctz(x)
#define has_bit(x, mask) (BIT(x)&(mask))
struct linlondp_pipeline;
struct drm_crtc { bool side_by_side; struct linlondp_pipeline *master,*slave; };
#define linlondp_crtc drm_crtc
struct drm_encoder { int unused; };
struct drm_display_mode { int unused; };
struct drm_crtc_state { struct drm_crtc *crtc; bool color_mgmt_changed,active,connectors_changed; void *gamma_lut,*ctm; struct drm_display_mode adjusted_mode; };
struct linlondp_crtc_state { struct drm_crtc_state base; u32 output_format; };
struct drm_atomic_commit { int unused; };
struct linlondp_component_state { struct { void *state; } obj; void *plane; };
struct linlondp_pipeline;
struct linlondp_component { int id; struct linlondp_pipeline *pipeline; u32 *reg; };
struct linlondp_layer { struct linlondp_component base; u32 line_sz; struct linlondp_layer *right; };
struct pipefunc { int (*downscaling_clk_check)(struct linlondp_pipeline *,struct drm_display_mode *,unsigned long,void *); };
struct linlondp_pipeline { u32 pixel_per_cycle; struct linlondp_layer *compiz; struct pipefunc *funcs; void *scalers[1],*merger; };
struct input { struct linlondp_component *component; };
struct linlondp_data_flow_cfg { u32 in_w,in_h,out_w,out_h,total_in_w,total_in_h,total_out_w,rot,pixel_blend_mode; bool en_split,en_scaling,en_img_enhancement,is_yuv; struct input input; };
struct range { u32 min,max; };
struct linlondp_scaler { struct linlondp_component base; struct range hsize,vsize; u32 max_upscaling,max_downscaling; };
struct linlondp_improc { struct linlondp_component base; u32 supported_color_depths,supported_color_formats; };
struct linlondp_improc_state { struct linlondp_component_state base; u32 hsize,vsize,color_depth,color_format; u32 fgamma_coeffs[1],ctm_coeffs[1]; };
struct linlondp_coeffs_table { bool needs_update; u32 hw_id; };
struct linlondp_color_state { struct linlondp_coeffs_table *igamma,*fgamma; };
struct linlondp_layer_state { struct linlondp_component_state base; u32 rot,hsize,vsize,afbc_crop_t,afbc_crop_b,afbc_crop_l,afbc_crop_r; uint64_t addr[1]; struct linlondp_color_state color_st; };
struct format { u32 format; bool has_alpha,is_yuv; };
struct drm_framebuffer { u32 width,height; struct format *format; uint64_t modifier; };
struct drm_plane_state { struct drm_framebuffer *fb; u32 pixel_blend_mode; void *plane; };
struct linlondp_plane_state { struct drm_plane_state base; bool color_mgmt_changed; void *ctm; };
#define to_kplane_st(st) ((struct linlondp_plane_state *)(st))
struct drm_writeback_job { struct drm_framebuffer *fb; };
struct linlondp_wb_connector { bool force_scaling_split; struct linlondp_layer *wb_layer; };
struct drm_connector_state { struct drm_writeback_job *writeback_job; struct linlondp_wb_connector *connector; void *state; };
static struct linlondp_improc_state ist;
static struct drm_plane_state pst;
static u32 color_depths=BIT(8), color_formats=BIT(0)|BIT(3);
#define to_kcrtc(x) (x)
#define to_kcrtc_st(x) ((struct linlondp_crtc_state *)(x))
#define to_wb_conn(x) (x)
#define to_kconn(x) (x)
#define linlondp_is_only_changed_connector is_only_changed_connector
#define to_improc_st(x) ((struct linlondp_improc_state *)(x))
#define to_layer_st(x) ((struct linlondp_layer_state *)(x))
#define to_layer(x) ((struct linlondp_layer *)(x))
#define _drm_conn_to_kconn(x) (x)
static bool linlon_in_range(struct range *r,u32 n) { return n>=r->min && n<=r->max; }
static unsigned long linlondp_crtc_get_aclk(void *st) { return 800000000; }
static int clk_check(struct linlondp_pipeline *p,struct drm_display_mode *m,unsigned long a,void *d) { return 0; }
static bool drm_rotation_90_or_270(u32 r) { return r!=0; }
static struct drm_plane_state *drm_atomic_get_new_plane_state(void *a,void *b) { return &pst; }
static struct linlondp_component_state *linlondp_component_get_state_and_set_user(void *a,void *b,void *c,void *d) { return &ist.base; }
static bool drm_atomic_crtc_needs_modeset(void *st) { return true; }
static void linlondp_crtc_get_color_config(void *st,u32 *depth,u32 *fmt) { *depth=color_depths;*fmt=color_formats; }
static void drm_lut_to_fgamma_coeffs(void *a,void *b) { }
static void drm_ctm_to_coeffs(void *a,void *b) { }
static void linlondp_component_add_input(void *a,void *b,int n) { }
static void linlondp_component_set_output(void *a,void *b,int n) { }
static void pipeline_composition_size(void *st,bool a,u32 *w,u32 *h,bool b) { *w=1920;*h=1080; }
static int coefficient_writes;
static void linlondp_coeffs_update(struct linlondp_coeffs_table *t) { if(t) { assert(t->needs_update);coefficient_writes++;t->needs_update=false; } }
static void linlondp_write32(u32 *r,int off,u32 v) { r[off]=v; }
static void linlondp_write_group(void *r,int off,int n,void *c) { }
static void linlondp_split_data_flow(void *s,struct linlondp_data_flow_cfg *in,struct linlondp_data_flow_cfg *l,struct linlondp_data_flow_cfg *r) { *l=*in;*r=*in; }
static int linlondp_build_layer_data_flow(void *l,void *p,void *c,void *a,void *f) { return 0; }
static void linlondp_rotate_data_flow(void *f,int r) { }
static int linlondp_merger_validate(void *m,void *p,void *c,void *a,void *l,void *r,void *f) { return 0; }
static int linlondp_compiz_set_input(void *c,void *s,void *a,void *f) { return 0; }
static bool is_only_changed_connector(void *c,void *s) { return false; }
static int linlondp_build_wb_sbs_data_flow(void *c,void *s,void *a,void *f) { return 0; }
static int linlondp_build_wb_split_data_flow(void *c,void *s,void *a,void *b,void *f) { return 0; }
static int linlondp_build_wb_data_flow(void *c,void *s,void *a,void *b,void *f) { return 0; }
"""

GPU_TESTS = r"""
int main(void) {
    struct pipefunc pf={clk_check};
    struct linlondp_pipeline p={.pixel_per_cycle=1,.funcs=&pf};
    struct linlondp_layer layer={.base={.id=1,.pipeline=&p},.line_sz=4096};
    p.compiz=&layer;
    struct linlondp_scaler scaler={.base={.pipeline=&p},.hsize={1,4096},.vsize={1,4096},.max_upscaling=64,.max_downscaling=6};
    struct drm_crtc crtc={0};
    struct linlondp_crtc_state st={.base={.crtc=&crtc}};
    struct linlondp_data_flow_cfg f={.in_w=2016,.out_w=2016,.in_h=1080,.out_h=1080,.en_split=true,.total_in_w=4032,.total_out_w=4032,.input={&layer.base}};
    assert(linlondp_scaler_check_cfg(&scaler,&st,&f)==0);
    f.total_in_w=4033;
    assert(linlondp_scaler_check_cfg(&scaler,&st,&f)==-EINVAL);
    f.total_in_w=4032;f.total_out_w=4033;
    assert(linlondp_scaler_check_cfg(&scaler,&st,&f)==-EINVAL);
    f.en_split=false;f.in_w=10;f.out_w=640;layer.base.id=0;
    assert(linlondp_scaler_check_cfg(&scaler,&st,&f)==0);
    f.out_w=641;
    assert(linlondp_scaler_check_cfg(&scaler,&st,&f)==-EINVAL);
    f.in_w=600;f.out_w=100;
    assert(linlondp_scaler_check_cfg(&scaler,&st,&f)==0);
    f.in_w=601;
    assert(linlondp_scaler_check_cfg(&scaler,&st,&f)==-EINVAL);
    struct linlondp_improc imp={.base={.pipeline=&p},.supported_color_depths=BIT(8),.supported_color_formats=BIT(0)|BIT(3)};
    struct drm_atomic_commit commit={0};
    st.output_format=BIT(3);
    assert(linlondp_improc_validate(&imp,&st,&commit,&f,0)==0);
    crtc.side_by_side=true;
    assert(linlondp_improc_validate(&imp,&st,&commit,&f,0)==-EINVAL);
    crtc.side_by_side=false;p.pixel_per_cycle=2;
    assert(linlondp_improc_validate(&imp,&st,&commit,&f,0)==-EINVAL);
    p.pixel_per_cycle=1;st.output_format=BIT(0)|BIT(3);
    assert(linlondp_improc_validate(&imp,&st,&commit,&f,0)==-EINVAL);
    st.output_format=BIT(2);
    assert(linlondp_improc_validate(&imp,&st,&commit,&f,0)==-EINVAL);
    struct format fmt={DRM_FORMAT_X0L2};
    struct drm_framebuffer fb={.width=1920,.height=1080,.format=&fmt};
    pst.fb=&fb;struct linlondp_layer_state lst={.hsize=1920,.vsize=1080};
    assert(dp_layer_validate(&layer.base,&lst.base)==0);
    pst.pixel_blend_mode=1;
    assert(dp_layer_validate(&layer.base,&lst.base)==0);
    /* X0L2 has no alpha; its effective blend mode is forced opaque even
     * when userspace keeps the default plane blending property.
     */
    f.pixel_blend_mode=1;
    linlondp_complete_data_flow_cfg(&layer,&f,&fb);
    assert(f.pixel_blend_mode==DRM_MODE_BLEND_PIXEL_NONE);
    struct linlondp_coeffs_table inverse={.hw_id=1},forward={.hw_id=2};
    lst.color_st.igamma=&inverse;lst.color_st.fgamma=&forward;
    dp_layer_prepare_luts(&layer.base,&lst.base);
    assert(coefficient_writes==2 && !inverse.needs_update && !forward.needs_update);
    /* Recovery lost hardware controls; unchanged blobs must restore them. */
    struct linlondp_plane_state kp={.color_mgmt_changed=false};
    u32 registers[2]={0},mask=0;
    assert(dp_layer_update_color(&kp.base,registers,&lst.color_st,&mask)==(L_IT|L_FT));
    assert(mask==(L_IT|L_FT|L_R2R) && registers[0]==(1|(2<<16)));
    assert(coefficient_writes==2);
    struct linlondp_layer right={0};layer.right=&right;
    /* No scaler participates in this unscaled split. */
    f=(struct linlondp_data_flow_cfg){.in_w=4032,.in_h=1080,.out_w=4032};
    assert(linlondp_build_layer_split_data_flow(&layer,&kp,&st,&commit,&f)==0);
    f.in_w=4033;
    assert(linlondp_build_layer_split_data_flow(&layer,&kp,&st,&commit,&f)==-EINVAL);
    f.in_w=1920;f.in_h=4033;f.rot=1;
    assert(linlondp_build_layer_split_data_flow(&layer,&kp,&st,&commit,&f)==-EINVAL);
    f.rot=0;f.in_h=1080;f.out_w=4033;
    assert(linlondp_build_layer_split_data_flow(&layer,&kp,&st,&commit,&f)==-EINVAL);
    struct drm_writeback_job job={&fb};
    struct linlondp_wb_connector wb={.force_scaling_split=true};
    struct drm_connector_state conn={&job,&wb};
    assert(linlondp_wb_init_data_flow(&layer,&conn,&st,&f)==0);
    fb.width=1921;
    assert(linlondp_wb_init_data_flow(&layer,&conn,&st,&f)==-EINVAL);
    fb.width=960;fb.height=540;st.base.active=true;wb.wb_layer=&layer;
    struct linlondp_pipeline second=p,foreign=p;
    crtc.master=&p;crtc.slave=&second;
    assert(linlondp_wb_encoder_atomic_check(0,&st.base,&conn)==0);
    layer.base.pipeline=&second;
    assert(linlondp_wb_encoder_atomic_check(0,&st.base,&conn)==-EINVAL);
    crtc.side_by_side=true;
    assert(linlondp_wb_encoder_atomic_check(0,&st.base,&conn)==0);
    layer.base.pipeline=&foreign;
    assert(linlondp_wb_encoder_atomic_check(0,&st.base,&conn)==-EINVAL);
    layer.base.pipeline=&p;st.base.active=false;
    assert(linlondp_wb_encoder_atomic_check(0,&st.base,&conn)==-EINVAL);
    fb.width=960;fb.height=540;
    assert(linlondp_wb_init_data_flow(&layer,&conn,&st,&f)==0 && f.en_split);
    fb.height=1081;
    assert(linlondp_wb_init_data_flow(&layer,&conn,&st,&f)==-EINVAL);
    puts("PASS: split/scale limits, YUV420, alpha, writeback, LUT preload and color recovery");
}
"""

VPU_STUBS = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <stdio.h>
#define IS_ENABLED(x) 0
#define IS_ERR_OR_NULL(x) (!(x))
#define MVX_LOG_PRINT(...) ((void)0)
#define MVX_LSID_MAX 2
#define PF_WQ_WORKER 1
#define MVE_SVN_ENPWOFF 1
#define MVX_HWREG_CLKFORCE 1
enum mvx_sched_state { MVX_SCHED_STATE_IDLE,MVX_SCHED_STATE_RUNNING,MVX_SCHED_STATE_SUSPEND };
struct mvx_session { int job_frames,switched_in; };
struct mvx_sched_session { void *isession; };
struct mvx_sched { int nlsid,cmp,mutex,sched_task; void *sched_queue; enum mvx_sched_state state; struct { struct mvx_sched_session *session; bool terminating; } lsid[MVX_LSID_MAX]; };
struct mvx_dev_ctx { struct { struct { int svn_revision; } hw_ver; } hwreg; struct mvx_sched scheduler; bool scheduler_initialized,irq_enabled; int irq,work; void *if_ops,*work_queue,*rstc,*clk,*pmdomains[1]; };
struct device { struct mvx_dev_ctx *ctx; };
static struct { int flags; } worker;
static typeof(worker) *current=&worker;
static int wait_result=1,lock_result,unmaps,queues,clock_puts,core_puts,top_puts,reset_call,reset_failure;
static int reset_errno = -EIO;
static bool idle;
static int wait_scheduler_timeout=100;
static void *mvx_if_session_to_session(void *s) { return s; }
static void mvx_session_switch_out(void *s) { }
static void reinit_completion(void *s) { }
static int mutex_lock_interruptible(void *s) { return lock_result; }
static void mutex_lock(void *s) { }
static void mutex_unlock(void *s) { }
static void set_sched_state(struct mvx_sched *s,enum mvx_sched_state st) { s->state=st; }
static int msecs_to_jiffies(int n) { return n; }
static int wait_for_completion_timeout(void *c,int n) { return wait_result; }
static bool is_all_lsid_idle(void *s) { return idle; }
static void queue_work(void *q,void *w) { queues++; }
static void unmap_session(void *s,void *ss) { unmaps++; }
static struct mvx_dev_ctx *dev_get_drvdata(struct device *d) { return d->ctx; }
static uint64_t mvx_hwreg_get_core_mask(void *h) { return 1; }
static void mvx_if_flush_work(void *s) { }
static void disable_irq(int i) { }
static void cancel_work(void *w) { }
static void cancel_work_sync(void *w) { }
static void mvx_sched_cancel_work(void *s) { }
static void mvx_hw_uninit(void) { }
static void mvx_switch_qchannel_clock_gating(void *s,bool b) { }
static void usleep_range(int a,int b) { }
static int reset_control_assert(void *r) { return ++reset_call==reset_failure ? reset_errno : 0; }
static int reset_control_deassert(void *r) { return ++reset_call==reset_failure ? reset_errno : 0; }
static void mvx_switch_enpwoff(void *s,bool b) { }
static void mvx_hwreg_write(void *s,int r,int v) { }
static void clk_disable_unprepare(void *c) { clock_puts++; }
static void mvx_core_pmdomains_put(void *c,uint64_t m) { core_puts++; }
static bool mvx_has_attached_top_pmdomain(void *c) { return true; }
static void pm_runtime_put_autosuspend(void *c) { top_puts++; }
"""

VPU_TESTS = r"""
int main(void) {
    struct mvx_sched_session ss[MVX_LSID_MAX]={0};
    struct mvx_dev_ctx ctx={.scheduler_initialized=true,.irq_enabled=true,.clk=(void *)1,.rstc=(void *)1,
        .scheduler={.nlsid=MVX_LSID_MAX,.state=MVX_SCHED_STATE_RUNNING,
                    .lsid={{.session=&ss[0]},{.session=&ss[1]}}}};
    struct device dev={&ctx};
    wait_result=0;
    assert(mvx_pm_runtime_suspend(&dev)==-EBUSY);
    assert(ctx.scheduler.state==MVX_SCHED_STATE_RUNNING && ctx.irq_enabled);
    assert(!unmaps && !clock_puts && !core_puts && !top_puts && queues==1);
    /* A successful wait must not let suspend unmap even the first slot
     * while firmware termination still owns the second one. */
    wait_result=1;
    ctx.scheduler.lsid[1].terminating=true;
    assert(mvx_pm_runtime_suspend(&dev)==-EBUSY);
    assert(ctx.scheduler.state==MVX_SCHED_STATE_RUNNING && ctx.irq_enabled);
    assert(!unmaps && !clock_puts && !core_puts && !top_puts && !reset_call && queues==2);
    ctx.scheduler.lsid[1].terminating=false;
    ctx.hwreg.hw_ver.svn_revision=MVE_SVN_ENPWOFF;
    const int provider_errors[] = { -EIO, -EBUSY, -EAGAIN, -EACCES, -EINVAL };
    for (unsigned int i = 0; i < sizeof(provider_errors) / sizeof(*provider_errors); i++) {
        reset_errno = provider_errors[i];
        for (int fail = 1; fail <= SUSPEND_RESET_CALLS; fail++) {
            ctx.scheduler.state = MVX_SCHED_STATE_RUNNING;
            reset_call = 0;
            reset_failure = fail;
            assert(mvx_pm_runtime_suspend(&dev) == (reset_errno == -EINVAL ? -EINVAL : -EIO));
            assert(!clock_puts && !core_puts && !top_puts);
        }
    }
    const int before_suspend = unmaps;
    reset_call=0;reset_failure=0;
    assert(mvx_pm_runtime_suspend(&dev)==0);
    assert(unmaps == before_suspend + MVX_LSID_MAX);
    assert(clock_puts==1 && core_puts==1 && top_puts==1);
    puts("PASS: busy or terminating slots retain mappings; reset errors retain clock/domain references");
}
"""


def run(root, work, cc, name, stubs, selected, tests):
    code = stubs
    for filename, names in selected:
        source = (root / filename).read_text()
        if filename == "mvx_dev.c":
            suspend = extract(source, "mvx_pm_runtime_suspend")
            calls = suspend.count("reset_control_assert(") + suspend.count("reset_control_deassert(")
            code = f"#define SUSPEND_RESET_CALLS {calls}\n" + code
        code += "\n".join(extract(source, fn) for fn in names)
    source = work / f"{name}.c"
    source.write_text(code + tests)
    binary = source.with_suffix("")
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Werror", "-Wno-unused-function",
                    str(source), "-o", str(binary)], check=True)
    subprocess.run([str(binary.resolve())], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel-tree", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--cc", default="cc")
    args = parser.parse_args()
    args.work_dir.mkdir(parents=True, exist_ok=True)
    run(args.kernel_tree / "drivers/gpu/drm/cix/linlon-dp", args.work_dir, args.cc,
        "display-restrictions", GPU_STUBS, (
            ("linlondp_pipeline_state.c", ("scaling_ratio_valid", "linlondp_scaler_check_cfg", "linlondp_improc_validate", "linlondp_build_layer_split_data_flow", "linlondp_complete_data_flow_cfg")),
            ("hw/dp_component.c", ("dp_layer_validate", "dp_layer_prepare_luts", "dp_layer_update_color")),
            ("linlondp_wb_connector.c", ("linlondp_wb_init_data_flow", "linlondp_wb_encoder_atomic_check")),
        ), GPU_TESTS)
    run(args.kernel_tree / "drivers/media/platform/cix/dev", args.work_dir, args.cc,
        "vpu-suspend", VPU_STUBS, (
            ("mvx_scheduler.c", ("mvx_sched_suspend",)),
            ("mvx_dev.c", ("mvx_pm_runtime_suspend",)),
        ), VPU_TESTS)


if __name__ == "__main__":
    main()
