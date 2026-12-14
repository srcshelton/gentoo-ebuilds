#!/usr/bin/env python3
"""Model the candidate PCM and FIFO callbacks with cached MMIO and injected failures.
Derived from the original f6bc2a925 register model. Runs on extracted C, no hardware.
"""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import sys

MODEL = r'''#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint32_t u32;
#define BIT(n) (1U << (n))
#define GENMASK(h, l) ((UINT32_MAX >> (31 - (h))) & (UINT32_MAX << (l)))
#define FIELD_PREP(mask, val) (((u32)(val) << __builtin_ctz(mask)) & (mask))
#define SNDRV_PCM_STREAM_PLAYBACK 0
#define SNDRV_PCM_STREAM_CAPTURE 1
enum { SNDRV_PCM_TRIGGER_START, SNDRV_PCM_TRIGGER_RESUME,
       SNDRV_PCM_TRIGGER_PAUSE_RELEASE, SNDRV_PCM_TRIGGER_STOP,
       SNDRV_PCM_TRIGGER_SUSPEND, SNDRV_PCM_TRIGGER_PAUSE_PUSH };

struct snd_pcm_runtime { void *dma_buffer_p; };
struct snd_pcm_substream { int stream; struct snd_pcm_runtime *runtime; };
struct snd_soc_dai { void *data; };
#define snd_soc_dai_get_drvdata(dai) ((dai)->data)

static pthread_mutex_t *take_lock(pthread_mutex_t *lock)
{
	assert(pthread_mutex_lock(lock) == 0);
	return lock;
}
static void drop_lock(pthread_mutex_t **lock)
{
	assert(pthread_mutex_unlock(*lock) == 0);
}
#define guard(kind) __attribute__((cleanup(drop_lock))) pthread_mutex_t *held = take_lock

struct regmap {
	u32 cache[32], mmio[32];
	unsigned op, fault, pulses[2];
};

static _Thread_local int preparing = -1;
static _Thread_local int enabling = -1;

#include "defs.inc"

static int regmap_read(struct regmap *map, unsigned reg, u32 *val)
{
	if (++map->op == map->fault)
		return -EIO;
	*val = map->cache[reg / 4];
	return 0;
}

static int update(struct regmap *map, unsigned reg, u32 mask, u32 val, bool force)
{
	u32 old = map->cache[reg / 4];
	u32 next = (old & ~mask) | (val & mask);
	if (preparing >= 0) {
		u32 strobe = preparing ? I2S_CID_CTRL_STROBE_RS : I2S_CID_CTRL_STROBE_TS;
		u32 reset = preparing ? I2S_CTRL_RFIFO_RST : I2S_CTRL_TFIFO_RST;
		if (reg == I2S_CID_CTRL)
			assert(mask == strobe);
		else if (reg == I2S_CTRL) {
			assert(mask == reset);
			assert((next & (I2S_CTRL_RFIFO_RST | I2S_CTRL_TFIFO_RST) & ~reset)
			       == ((I2S_CTRL_RFIFO_RST | I2S_CTRL_TFIFO_RST) & ~reset));
			if (!(next & reset)) {
				assert(!(map->mmio[I2S_CID_CTRL / 4] & strobe));
				map->pulses[preparing]++;
				sched_yield();
			}
		} else {
			assert(reg == (preparing ? I2S_RFIFO_CTRL : I2S_TFIFO_CTRL));
		}
	}
	if (enabling >= 0 && reg == I2S_CTRL)
		assert((next & (I2S_CTRL_RFIFO_RST | I2S_CTRL_TFIFO_RST))
		       == (I2S_CTRL_RFIFO_RST | I2S_CTRL_TFIFO_RST));
	if (!force && next == old)
		return 0;
	map->cache[reg / 4] = next;
	if (++map->op == map->fault)
		return -EIO;
	map->mmio[reg / 4] = next;
	return 0;
}
#define regmap_set_bits(m, r, b) update(m, r, b, b, false)
#define regmap_clear_bits(m, r, b) update(m, r, b, 0, false)
#define regmap_update_bits(m, r, b, v) update(m, r, b, v, false)
#define regmap_write_bits(m, r, b, v) update(m, r, b, v, true)
#define regmap_write(m, r, v) update(m, r, UINT32_MAX, v, true)

struct cdns_i2s_mc_priv {
	struct regmap *regmap;
	pthread_mutex_t ctrl_lock;
	unsigned fifo_prepared;
	const struct cdns_i2s_mc_devtype_data *devtype_data;
	uint8_t pin_rx_mask_adjust, pin_tx_mask_adjust;
};

struct snd_soc_pcm_runtime { struct snd_soc_dai *cpu; };
static struct snd_soc_pcm_runtime rtd_model;
#define snd_soc_substream_to_rtd(s) (&rtd_model)
#define snd_soc_rtd_to_cpu(r, i) ((r)->cpu)
#include "funcs.inc"

#define SND_DMAENGINE_PCM_FLAG_CHECKED_STOP 16
#define soc_component_to_pcm(c) ((c)->pcm)
#define snd_soc_component_to_priv(c) ((c)->pcm)
#define set_bit(b,p) __atomic_fetch_or(p, 1ul<<(b), __ATOMIC_SEQ_CST)
#define clear_bit(b,p) __atomic_fetch_and(p, ~(1ul<<(b)), __ATOMIC_SEQ_CST)
struct snd_dma_buffer { u32 unused; };
struct llist_node { u32 unused; };
struct dma_chan { bool live, callback, paused, fail; unsigned issues, drains; };
struct snd_dmaengine_pcm_config {
    unsigned long *active_dma, *failed_dma;
    int (*check_start)(struct snd_pcm_substream *);
};
struct dmaengine_pcm {
    unsigned flags;
    struct dmaengine_pcm_buffer *buffer[2];
    struct dma_chan *chan[2];
    struct snd_dmaengine_pcm_config *config;
};
struct snd_soc_component { struct dmaengine_pcm *pcm; };
static struct dma_chan dma[2];
static unsigned long active, failed;
static struct snd_dmaengine_pcm_config config = {
    .active_dma=&active, .failed_dma=&failed, .check_start=cdns_i2s_mc_check_start,
};
static int dmaengine_terminate_async(struct dma_chan *c)
{
    if (c->fail) return -ETIMEDOUT;
    c->live=c->paused=false;
    return 0;
}
static void dmaengine_synchronize(struct dma_chan *c)
{
    c->callback=false;
    c->drains++;
}
static int dmaengine_pause(struct dma_chan *c)
{
    assert(c->live);
    c->paused=true;
    return 0;
}
static int dmaengine_resume(struct dma_chan *c)
{
    assert(c->live && c->paused);
    c->paused=false;
    return 0;
}
static int snd_dmaengine_pcm_trigger(struct snd_pcm_substream *s, int cmd)
{
    struct dma_chan *c=&dma[s->stream];
    assert(cmd==SNDRV_PCM_TRIGGER_START && !c->live && !c->callback);
    assert(!cdns_i2s_mc_check_start(s));
    c->issues++;
    c->live=c->callback=true;
    return 0;
}
#include "pcm.inc"
static struct dmaengine_pcm_buffer buffers[2];
static struct dmaengine_pcm pcm = {
    .buffer={buffers,buffers+1}, .chan={dma,dma+1},
    .config=&config, .flags=SND_DMAENGINE_PCM_FLAG_CHECKED_STOP,
};
static struct snd_soc_component component={&pcm};
static struct snd_pcm_runtime rt[2]={{&buffers[0].dma},{&buffers[1].dma}};

static const struct cdns_i2s_mc_devtype_data fifo_sizes = {
	.tfifo_aempty_threshold = 3, .tfifo_afull_threshold = 99,
	.rfifo_aempty_threshold = 4, .rfifo_afull_threshold = 105,
};
static struct snd_pcm_substream tx = { SNDRV_PCM_STREAM_PLAYBACK, &rt[0] };
static struct snd_pcm_substream rx = { SNDRV_PCM_STREAM_CAPTURE, &rt[1] };
static struct regmap map;
static struct cdns_i2s_mc_priv priv = {
	.regmap = &map, .ctrl_lock = PTHREAD_MUTEX_INITIALIZER,
	.devtype_data = &fifo_sizes,
	.pin_rx_mask_adjust = 2, .pin_tx_mask_adjust = 1,
};
static struct snd_soc_dai dai = { &priv };

static void start_case(void)
{
	rtd_model.cpu=&dai;
    memset(&map, 0, sizeof(map));
    memset(dma,0,sizeof(dma));
    memset(buffers,0,sizeof(buffers));
    active=0;
	priv.fifo_prepared = 0;
	map.mmio[I2S_CID_CTRL / 4] = I2S_CID_CTRL_STROBE_RS | I2S_CID_CTRL_STROBE_TS;
	map.mmio[I2S_CTRL / 4] = I2S_CTRL_RFIFO_RST | I2S_CTRL_TFIFO_RST | I2S_CTRL_SFR_RST;
	memcpy(map.cache, map.mmio, sizeof(map.cache));
	assert(cdns_i2s_mc_startup(&tx, &dai) == 0);
}
static int prepare(struct snd_pcm_substream *stream)
{
	int ret;
    ret=dmaengine_pcm_prepare(&component,stream);
    if (ret) return ret;
    assert(!dma[stream->stream].live && !dma[stream->stream].callback);
    preparing = stream->stream;
	ret = cdns_i2s_mc_prepare(stream, &dai);
	preparing = -1;
	return ret;
}
static int trigger(struct snd_pcm_substream *stream, int cmd)
{
	int ret;
    bool start=(cmd==SNDRV_PCM_TRIGGER_START || cmd==SNDRV_PCM_TRIGGER_PAUSE_RELEASE);
    if(start) {
        ret=dmaengine_pcm_trigger(&component,stream,cmd);
        if(ret) return ret;
    }
    enabling = stream->stream;
	ret = cdns_i2s_mc_trigger(stream, cmd, &dai);
    enabling = -1;
    if (!ret && !start) ret=dmaengine_pcm_trigger(&component,stream,cmd);
    return ret;
}
static void check_peer(struct snd_pcm_substream *active, struct snd_pcm_substream *recovering)
{
	u32 fifo_reg = active->stream ? I2S_RFIFO_CTRL : I2S_TFIFO_CTRL;
	unsigned peer_pulses = map.pulses[active->stream];
	u32 peer_fifo = map.mmio[fifo_reg / 4];
	u32 ctrl = map.mmio[I2S_CTRL / 4];
	u32 active_mask = active->stream ? (I2S_CTRL_RSYNC_RST | 2) : (I2S_CTRL_TSYNC_RST | 1);

	for (unsigned i = 0; i < 2; ++i) {
		assert(prepare(recovering) == 0);
		assert(trigger(recovering, SNDRV_PCM_TRIGGER_START) == 0);
		assert(trigger(recovering, SNDRV_PCM_TRIGGER_STOP) == 0);
	}
	assert(map.pulses[active->stream] == peer_pulses);
	assert(map.pulses[recovering->stream] == 2);
	assert(map.mmio[fifo_reg / 4] == peer_fifo);
	assert((map.mmio[I2S_CTRL / 4] & active_mask) == (ctrl & active_mask));
	assert(map.mmio[I2S_CID_CTRL / 4] & I2S_CID_CTRL_INTREQ_MASK);
}
static void check_failure(struct snd_pcm_substream *active, struct snd_pcm_substream *recovering)
{
	for (unsigned step = 1; step <= 5; ++step) {
		u32 saved_cid;
		start_case();
		assert(prepare(active) == 0);
		assert(trigger(active, SNDRV_PCM_TRIGGER_START) == 0);
		assert(prepare(recovering) == 0);
		assert(trigger(recovering, SNDRV_PCM_TRIGGER_START) == 0);
		assert(trigger(recovering, SNDRV_PCM_TRIGGER_STOP) == 0);
		saved_cid = map.mmio[I2S_CID_CTRL / 4];
		map.fault = map.op + step;
		assert(prepare(recovering) == -EIO);
		assert(map.mmio[I2S_CID_CTRL / 4] == saved_cid);
		assert((map.cache[I2S_CTRL / 4] & (I2S_CTRL_TFIFO_RST | I2S_CTRL_RFIFO_RST)) ==
		       (I2S_CTRL_TFIFO_RST | I2S_CTRL_RFIFO_RST));
        unsigned issued = dma[recovering->stream].issues;
        assert(buffers[recovering->stream].ready);
        assert(cdns_i2s_mc_check_start(recovering)==-EIO);
        assert(trigger(recovering, SNDRV_PCM_TRIGGER_START) == -EIO);
        assert(trigger(recovering, SNDRV_PCM_TRIGGER_START) == -EIO);
        assert(dma[recovering->stream].issues==issued);
        assert(cdns_i2s_mc_trigger(recovering,SNDRV_PCM_TRIGGER_START,&dai)==-EIO);
        assert(dma[active->stream].live && !cdns_i2s_mc_check_start(active));
		assert(map.pulses[active->stream] == 1);
		assert(prepare(recovering) == 0);
		assert(trigger(recovering, SNDRV_PCM_TRIGGER_START) == 0);
	}
}
static void *episodes(void *arg)
{
	struct snd_pcm_substream *stream = arg;
	for (unsigned i = 0; i < 1000; ++i) {
		assert(prepare(stream) == 0);
		assert(trigger(stream, SNDRV_PCM_TRIGGER_START) == 0);
		assert(trigger(stream, SNDRV_PCM_TRIGGER_STOP) == 0);
	}
	return NULL;
}
static void check_dma_failure(struct snd_pcm_substream *s,struct snd_pcm_substream *peer)
{
    struct dma_chan *c=&dma[s->stream];
    start_case();
    assert(!prepare(peer) && !trigger(peer,SNDRV_PCM_TRIGGER_START));
    assert(!prepare(s) && !prepare(s));
    assert(map.pulses[s->stream]==2);
    assert(!trigger(s,SNDRV_PCM_TRIGGER_START));
    c->fail=true;
    assert(trigger(s,SNDRV_PCM_TRIGGER_STOP)==-ETIMEDOUT);
    unsigned before=map.op;
    assert(prepare(s)==-ETIMEDOUT);
    assert(c->live && !c->callback && !buffers[s->stream].ready && active==3);
    /* Prior DAI state still claims readiness, so a PCM-side check is essential. */
    assert(!cdns_i2s_mc_check_start(s));
    assert(trigger(s,SNDRV_PCM_TRIGGER_START)==-EIO);
    assert(c->issues==1 && map.op==before && map.pulses[s->stream]==2);
    c->fail=false;
    assert(!prepare(s) && active==BIT(peer->stream));
    assert(!trigger(s,SNDRV_PCM_TRIGGER_START));
    assert(!trigger(s,SNDRV_PCM_TRIGGER_PAUSE_PUSH));
    assert(c->paused && active==3);
    c->fail=true;
    before=map.op;
    assert(prepare(s)==-ETIMEDOUT && map.op==before && c->paused);
    assert(trigger(s,SNDRV_PCM_TRIGGER_START)==-EIO);
    c->fail=false;
    assert(!prepare(s) && !c->paused && !c->live && !c->callback);
    assert(!trigger(s,SNDRV_PCM_TRIGGER_START));
    assert(!trigger(s,SNDRV_PCM_TRIGGER_SUSPEND));
    assert(!prepare(s));
    assert(map.pulses[s->stream]==5 && map.pulses[peer->stream]==1);
    assert(active==BIT(peer->stream) && dma[peer->stream].live);
}
int main(void)
{
	pthread_t tx_worker, rx_worker;
	start_case();
	assert(prepare(&tx) == 0);
	assert(trigger(&tx, SNDRV_PCM_TRIGGER_START) == 0);
	check_peer(&tx, &rx);
	start_case();
	assert(prepare(&rx) == 0);
	assert(trigger(&rx, SNDRV_PCM_TRIGGER_START) == 0);
	check_peer(&rx, &tx);
	check_failure(&tx, &rx);
	check_failure(&rx, &tx);
    check_dma_failure(&tx,&rx);
    check_dma_failure(&rx,&tx);
	start_case();
	assert(!pthread_create(&tx_worker, NULL, episodes, &tx));
	assert(!pthread_create(&rx_worker, NULL, episodes, &rx));
	assert(!pthread_join(tx_worker, NULL));
	assert(!pthread_join(rx_worker, NULL));
	assert(map.pulses[0] == 1000 && map.pulses[1] == 1000);
	assert(!active && dma[0].issues==1000 && dma[1].issues==1000);
    puts("PASS repeated prepare, peer isolation, 10 register faults, pre-DMA checks, failed STOP + paused reprepare, late recovery, 2000 concurrent sequences");
}
'''
def function(src, name):
    start=src.index('static int '+name+'(')
    return src[start:src.index('\n}',start)+2]+'\n'

def exercise(path):
    s=(path/'sound/soc/cix/cdns_i2s_mc.c').read_text()
    p=(path/'sound/soc/soc-generic-dmaengine-pcm.c').read_text()
    assert '.check_start = cdns_i2s_mc_check_start,' in s and 'SND_DMAENGINE_PCM_FLAG_CHECKED_STOP' in s
    assert '.prepare = cdns_i2s_mc_prepare,' in s
    assert '.prepare\t= dmaengine_pcm_prepare,' in p
    defs = s[s.index("#define I2S_CTRL\t"):s.index("/* Device Configuration Register */")]
    defs += s[s.index("struct cdns_i2s_mc_devtype_data {"):s.index("struct cdns_i2s_mc_stats {")]
    funcs = s[s.index("static void cdns_i2s_mc_tx_config"):s.index("static irqreturn_t cdns_i2s_mc_isr")]
    funcs += s[s.index("static int cdns_i2s_mc_startup"):s.index("static int cdns_i2s_mc_hw_params")]
    funcs += s[s.index("static int cdns_i2s_mc_check_start"):s.index("static int cdns_i2s_mc_dai_probe")]
    b=p.index('struct dmaengine_pcm_buffer {')
    pcm=p[b:p.index('\n};',b)+3]+'\n'
    for fn in ('checked_stop','prepare','trigger'):
        pcm+=function(p,'dmaengine_pcm_'+fn)
    print(path,hashlib.sha256((defs+funcs+pcm).encode()).hexdigest(),flush=True)
    with tempfile.TemporaryDirectory() as scratch:
        d=Path(scratch)
        for name,code in [('defs.inc',defs),('funcs.inc',funcs),('pcm.inc',pcm),('model.c',MODEL)]:
            (d/name).write_text(code)
        subprocess.run(['gcc','-std=gnu11','-O2','-g','-pthread','-Wall','-Wextra','-Werror',
                        '-Wno-unused-parameter','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                        '-o','model','model.c'],cwd=d,check=True)
        subprocess.run(['./model'],cwd=d,check=True,timeout=30)

def exercise_params(path):
    # Only count writes to shared clock/frame controls. The peer's direction
    # may still program its own resolution and rate fields.
    model = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
typedef uint32_t u32;
typedef uint8_t u8;
struct clk { int id; };
struct snd_soc_dai { int id; };
struct snd_pcm_substream { unsigned int stream; };
struct snd_pcm_hw_params { unsigned int rate; };
struct cdns_i2s_mc_priv {
    int params_lock;
    struct clk *clk_i2s, *clks[2];
    unsigned long active_dma, failed_dma;
    unsigned int configured, rate, frame_slots, frame_width;
    int pin_rx_mask_adjust, pin_tx_mask_adjust, pin_rx_mask, pin_tx_mask;
    bool is_tdm_mode;
    struct { int slots, slot_width; } tdm_config;
    struct { int data_width; } *devtype_data;
    MASTER_FIELD
    struct device *dev;
};
static struct cdns_i2s_mc_priv state;
static int shared;
static struct clk *parent;
static int clk_set_parent(struct clk *child, struct clk *p)
{
    parent = p;
    shared++;
    return 0;
}
#define clk_get_parent(c) parent
#define clk_is_match(a,b) ((a)==(b))
#define clk_get_rate(c) 98304000u
#define snd_soc_dai_get_drvdata(dai) (&state)
#define guard(kind) (void)
#define READ_ONCE(x) (x)
#define test_bit(b,p) (*(p) & BIT(b))
#define BIT(x) (1u << (x))
#define params_rate(p) ((p)->rate)
#define params_channels(p) 2
#define params_width(p) 16
#define SNDRV_PCM_STREAM_PLAYBACK 0
#define AUDIO_CLK0 0
#define AUDIO_CLK2 1
#define dev_dbg(...) ((void)0)
#define dev_err(...) ((void)0)
#define dev_err_probe(d,e,...) (e)
#define DIV_ROUND_CLOSEST(a,b) (((a)+(b)/2)/(b))
#define hweight8(x) __builtin_popcount(x)
#define cdns_i2s_mc_adjust_pin_config(...) assert(0)
enum { I2S_CTRL_CHN_WIDTH_8, I2S_CTRL_CHN_WIDTH_12, I2S_CTRL_CHN_WIDTH_16, I2S_CTRL_CHN_WIDTH_18,
       I2S_CTRL_CHN_WIDTH_20, I2S_CTRL_CHN_WIDTH_24, I2S_CTRL_CHN_WIDTH_28, I2S_CTRL_CHN_WIDTH_32 };
enum { I2S_CTRL, I2S_SRATE, I2S_SRES, I2S_SRES_FDR, I2S_SRR };
static int reg_write(int r)
{
    if (r==I2S_CTRL || r==I2S_SRATE) shared++;
    return 0;
}
#define regmap_update_bits(m,r,...) reg_write(r)
#define regmap_write(m,r,...) reg_write(r)
"""
    cases = r"""
int main(void)
{
    struct clk clocks[2];
    typeof(*state.devtype_data) data = {32};
    state.devtype_data = &data;
    state.pin_tx_mask = state.pin_rx_mask = 1;
    state.clks[0] = &clocks[0];
    state.clks[1] = &clocks[1];
    struct snd_soc_dai dai = {0};
    struct snd_pcm_substream tx = {0}, rx = {1};
    struct snd_pcm_hw_params params = {48000};
    assert(!cdns_i2s_mc_hw_params(&tx,&params,&dai));
    int first = shared;
    assert(first && state.configured==1);
    params.rate = 44100;
    assert(cdns_i2s_mc_hw_params(&rx,&params,&dai)==-EBUSY);
    params.rate = 48000;
    state.active_dma = 1;
    assert(!cdns_i2s_mc_hw_params(&rx,&params,&dai));
    assert(state.configured==3 && shared==first);
    assert(!cdns_i2s_mc_hw_free(&rx,&dai));
    state.failed_dma = 1;
    assert(!cdns_i2s_mc_hw_free(&tx,&dai));
    assert(cdns_i2s_mc_hw_params(&rx,&params,&dai)==-EBUSY);
    assert(!state.configured && shared==first);
    state.failed_dma = state.active_dma = 0;
    assert(!cdns_i2s_mc_hw_params(&rx,&params,&dai));
    assert(shared>first);
}
"""
    for kind in ('mc', 'sc'):
        code = (path / f'sound/soc/cix/cdns_i2s_{kind}.c').read_text()
        assert 'dev_pm_domain_detach(&pdev->dev, false);' in code
        field = 'bool is_master_mode[2];' if kind == 'mc' else 'bool is_master_mode;'
        prefix = f'cdns_i2s_{kind}'
        params = function(code, prefix + '_hw_params')
        free = function(code, prefix + '_hw_free')
        assert 'guard(mutex)' in params and 'guard(mutex)' in free
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp, 'params.c')
            exe = Path(tmp, 'params')
            src.write_text('\n'.join((model.replace('MASTER_FIELD', field).replace('cdns_i2s_mc', prefix),
                                      params, free, cases.replace('cdns_i2s_mc', prefix))))
            subprocess.run(['cc', '-std=gnu11', '-O1', '-Werror', '-fsanitize=address,undefined',
                            str(src), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)
    print("PASS MC and SC shared-clock ownership across duplex setup, failed stop and retry")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("expected prepared kernel source path")
    exercise(Path(sys.argv[1]))
    exercise_params(Path(sys.argv[1]))
