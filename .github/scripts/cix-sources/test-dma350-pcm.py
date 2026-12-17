#!/usr/bin/env python3
"""Extract PCM lifetime operations and exercise them against a fault-injectable DMA channel."""
from pathlib import Path
import hashlib
import os
import subprocess
import sys
import tempfile

PRE = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <string.h>
#define SZ_2M (2U << 20)
#define SNDRV_PCM_STREAM_PLAYBACK 0
#define SNDRV_DMA_TYPE_DEV 2
#define GFP_KERNEL 0
#define SND_DMAENGINE_PCM_FLAG_CHECKED_STOP 16
#define SND_DMAENGINE_PCM_FLAG_HALF_DUPLEX 8
#define for_each_pcm_streams(i) for ((i)=0; (i)<2; ++(i))
#define EPROBE_DEFER 517
#define DL_FLAG_AUTOREMOVE_CONSUMER 1
#define DL_FLAG_PM_RUNTIME 2
#define THIS_MODULE 0
#define kzalloc(n,f) calloc(1,n)
#define kfree free
#define dev_crit(d,...) ((void)0)
#define params_buffer_bytes(params) ((params)->bytes)
#define smp_store_release(p,v) (*(p) = (v))
#define atomic_read(p) (*(p))
#define READ_ONCE(x) (x)
#define cmpxchg(p,o,n) ({__typeof__(*(p)) prev = *(p); if (prev == (o)) *(p)=(n); prev;})
#define snd_soc_component_to_priv(c) ((c)->pcm)
#define soc_component_to_pcm(c) ((c)->pcm)
#define LLIST_HEAD(n) struct llist_node *n
#define llist_add(n,h) (*(h)=(n))
struct llist_node {int unused;};
enum dma_data_direction {DMA_TO_DEVICE, DMA_FROM_DEVICE};
enum {SNDRV_PCM_TRIGGER_START, SNDRV_PCM_TRIGGER_STOP, SNDRV_PCM_TRIGGER_PAUSE_PUSH,
      SNDRV_PCM_TRIGGER_PAUSE_RELEASE, SNDRV_PCM_TRIGGER_SUSPEND, SNDRV_PCM_TRIGGER_RESUME};
struct device { bool bound, busy; int refs; };
struct dma_device {struct device *dev; bool managed_stop_required, device_terminate_all, device_synchronize;};
struct dma_chan_dev { struct dma_chan *chan; };
struct dma_chan {struct dma_chan_dev *dev; struct dma_device *device; bool timeout, active, callback, paused, enabled;
                 int stops, drains, issues, releases;};
struct dma_slave_config {bool client_managed_stop;};
struct snd_dma_buffer {struct {struct device *dev;} dev; void *area; struct dma_chan *dma;};
struct snd_pcm_runtime {struct snd_dma_buffer *dma_buffer_p; size_t dma_bytes; bool buffer_changed;
                        struct dma_chan *chan;};
struct snd_pcm_substream {int stream, mmap_count; struct snd_pcm_runtime *runtime;};
struct snd_pcm_hw_params {size_t bytes;};
#define set_bit(n,p) (*(p) |= (1UL << (n)))
#define clear_bit(n,p) (*(p) &= ~(1UL << (n)))
struct snd_dmaengine_pcm_config {
 unsigned long *active_dma, *failed_dma;
 int (*prepare_slave_config)(struct snd_pcm_substream *,struct snd_pcm_hw_params *,struct dma_slave_config *);
 int (*check_start)(struct snd_pcm_substream *);
};
struct dmaengine_pcm {struct dma_chan *chan[2]; struct dmaengine_pcm_buffer *buffer[2];
 struct snd_pcm_substream *owner[2]; unsigned int flags; struct snd_dmaengine_pcm_config *config;};
struct snd_soc_component {struct dmaengine_pcm *pcm;};
static struct device dev={.bound=true}, consumer;
static struct dma_device dmac={&dev,true,true,true};
static struct dma_chan channels[2]={{.device=&dmac},{.device=&dmac}};
static int allocated, freed, modules, link_count, closes;
static bool fail_alloc, fail_config, fail_start, fail_submit, fail_open;
static struct device *dmaengine_dma_dev(struct dmaengine_pcm *p,struct snd_pcm_substream *s)
{return p->chan[s->stream]->device->dev;}
static int snd_dma_alloc_dir_pages(int type,struct device *d,enum dma_data_direction dir,
                                  size_t bytes,struct snd_dma_buffer *b)
{assert(type==SNDRV_DMA_TYPE_DEV&&d==&dev); if(fail_alloc)return -ENOMEM;
 b->dma=&channels[dir==DMA_FROM_DEVICE]; b->dev.dev=d; b->area=calloc(1,bytes);
 assert(b->area); allocated++; return 0;}
static void snd_dma_free_pages(struct snd_dma_buffer *b)
{assert(b->area && !b->dma->active && !b->dma->callback); free(b->area); freed++;}
static void snd_pcm_set_runtime_buffer(struct snd_pcm_substream *s,struct snd_dma_buffer *b)
{if(!b)assert(!s->runtime->chan->callback && !s->mmap_count); s->runtime->dma_buffer_p=b;}
static int dmaengine_terminate_async(struct dma_chan *c)
{c->stops++; if(c->timeout)return -ETIMEDOUT; c->active=c->paused=false; return 0;}
static void dmaengine_synchronize(struct dma_chan *c)
{assert(c->stops>c->drains); c->callback=false; c->drains++;}
static int dmaengine_pcm_set_runtime_hwparams(struct snd_soc_component *c,struct snd_pcm_substream *s)
{return 0;}
static int snd_dmaengine_pcm_open(struct snd_pcm_substream *s,struct dma_chan *c)
{if(fail_open)return -ENOMEM; s->runtime->chan=c; return 0;}
static int snd_dmaengine_pcm_close(struct snd_pcm_substream *s)
{assert(!s->runtime->chan->callback); closes++; s->runtime->chan=NULL; return 0;}
static struct dma_chan *snd_dmaengine_pcm_get_chan(struct snd_pcm_substream *s)
{return s->runtime->chan;}
static int dmaengine_slave_config(struct dma_chan *c,struct dma_slave_config *cfg)
{assert(!c->active); c->enabled=cfg->client_managed_stop; return fail_config ? -EIO:0;}
static int cfg(struct snd_pcm_substream *s,struct snd_pcm_hw_params *p,struct dma_slave_config *c)
{return 0;}
static int precheck(struct snd_pcm_substream *s){return fail_start?-EIO:0;}
static int snd_dmaengine_pcm_trigger(struct snd_pcm_substream *s,int cmd)
{struct dma_chan *c=s->runtime->chan; assert(!c->active && c->enabled);
 if(fail_submit)return -EINVAL;
 assert(cmd==SNDRV_PCM_TRIGGER_START&&s->runtime->dma_buffer_p->dma==c);
 c->issues++; c->active=c->callback=true; return 0;}
static int dmaengine_pause(struct dma_chan *c){assert(c->active);c->paused=true;return 0;}
static int dmaengine_resume(struct dma_chan *c){assert(c->active&&c->paused);c->paused=false;return 0;}
static bool device_trylock(struct device *d){if(d->busy)return false;d->busy=true;return true;}
static void device_unlock(struct device *d){assert(d->busy);d->busy=false;}
static bool device_is_bound(struct device *d){assert(d->busy);return d->bound;}
static bool device_link_add(struct device *d,struct device *sup,int flags)
{assert(sup->busy&&d==&consumer&&flags==3);link_count++;return true;}
static void get_device(struct device *d){d->refs++;}
static void __module_get(int m){modules++;}
static void dma_release_channel(struct dma_chan *c){assert(!c->callback);c->releases++;}
"""

TEST = r"""
int main(void) {
 unsigned long active=0, failed=0;
 struct snd_dmaengine_pcm_config config={&active,&failed,cfg,precheck};
 struct dmaengine_pcm pcm={.chan={&channels[0],&channels[1]},.config=&config,
                           .flags=SND_DMAENGINE_PCM_FLAG_CHECKED_STOP};
 struct snd_soc_component cmp={&pcm};
 struct snd_pcm_runtime rt[2]={0};
 struct snd_pcm_substream tx={0,0,&rt[0]},rx={1,0,&rt[1]};
 struct snd_pcm_hw_params p={65536};
 struct dma_chan *c=&channels[0];
 #define TR(cmd) dmaengine_pcm_trigger(&cmp,&tx,SNDRV_PCM_TRIGGER_##cmd)
 #define PREP() dmaengine_pcm_prepare(&cmp,&tx)
 #define CFG() dmaengine_pcm_hw_params(&cmp,&tx,&p)
 #define FREE() dmaengine_pcm_hw_free(&cmp,&tx)
 struct dma_chan_dev slave={c}; c->dev=&slave;
 dmac.managed_stop_required=false;
 assert(dmaengine_pcm_link(&consumer,c)==-EOPNOTSUPP);
 dmac.managed_stop_required=true; dev.bound=false;
 assert(dmaengine_pcm_link(&consumer,c)==-EPROBE_DEFER);
 dev.bound=true; dev.busy=true;
 assert(dmaengine_pcm_link(&consumer,c)==-EPROBE_DEFER);
 dev.busy=false; slave.chan=NULL; assert(dmaengine_pcm_link(&consumer,c)==-EPROBE_DEFER);
 slave.chan=c; assert(!dmaengine_pcm_link(&consumer,c)&&link_count==1);
 fail_open=true; assert(dmaengine_pcm_open(&cmp,&tx)==-ENOMEM && !pcm.owner[0]);
 fail_open=false; assert(!dmaengine_pcm_open(&cmp,&tx)); assert(dmaengine_pcm_open(&cmp,&tx)==-EBUSY);
 assert(PREP()==-EIO && TR(START)==-EIO);
 p.bytes=SZ_2M+1; assert(CFG()==-EINVAL); p.bytes=65536;
 fail_alloc=true; assert(CFG()==-ENOMEM && !pcm.buffer[0]); fail_alloc=false;
 fail_config=true; assert(CFG()==-EIO && !pcm.buffer[0]); fail_config=false;
 assert(!CFG() && c->enabled && rt[0].dma_bytes==p.bytes && !PREP());
 assert(!PREP() && !TR(START) && c->issues==1 && TR(START)==-EIO);
 struct snd_dma_buffer *held=rt[0].dma_buffer_p;
 assert(!TR(PAUSE_PUSH) && c->paused && !TR(PAUSE_RELEASE));
 assert(!TR(PAUSE_PUSH) && !PREP() && !c->paused && !c->active && !c->callback);
 assert(!TR(START)&&!TR(SUSPEND)&&TR(RESUME)==-EINVAL && !PREP());
 fail_start=true; assert(TR(START)==-EIO && !c->active); fail_start=false;
 assert(!TR(START) && active == 1 && !TR(STOP) && !active && !PREP());
 fail_submit=true; assert(TR(START)==-EINVAL && !active && TR(START)==-EINVAL); fail_submit=false;
 assert(!PREP() && !TR(START) && !TR(STOP) && !PREP() && !TR(START));
 c->timeout=true; tx.mmap_count=1;
 assert(TR(STOP)==-ETIMEDOUT && PREP()==-ETIMEDOUT && TR(START)==-EIO);
 assert(failed == 1 && active == 1 && c->active && !c->callback && rt[0].dma_buffer_p==held);
 assert(FREE()==-ETIMEDOUT && rt[0].dma_buffer_p==held && !freed);
 assert(!dmaengine_pcm_open(&cmp,&rx) && !dmaengine_pcm_hw_params(&cmp,&rx,&p));
 assert(!dmaengine_pcm_prepare(&cmp,&rx));
 assert(!dmaengine_pcm_trigger(&cmp,&rx,SNDRV_PCM_TRIGGER_START));
 assert(!dmaengine_pcm_hw_free(&cmp,&rx) && !dmaengine_pcm_close(&cmp,&rx));
 assert(active == 1 && freed==1 && c->active && rt[0].dma_buffer_p==held);
 tx.mmap_count=0;
 assert(CFG()==-ETIMEDOUT && !rt[0].dma_buffer_p && &pcm.buffer[0]->dma==held);
 assert(FREE()==-ETIMEDOUT && dmaengine_pcm_close(&cmp,&tx)==-ETIMEDOUT);
 assert(dmaengine_pcm_open(&cmp,&tx)==-ETIMEDOUT && !pcm.owner[0] && freed==1);
 c->timeout=false;
 assert(!dmaengine_pcm_open(&cmp,&tx) && !active && !failed && !pcm.buffer[0] && freed==2);
 assert(!CFG() && !PREP() && !TR(START) && !TR(STOP));
 assert(!CFG() && freed==3 && allocated==4);
 assert(!FREE() && !FREE() && freed==4);
 assert(!CFG() && !PREP() && !TR(START));
 c->timeout=true;
 assert(dmaengine_pcm_close(&cmp,&tx)==-ETIMEDOUT && closes==3 && !c->callback);
 dmaengine_pcm_release_chan(&pcm,&consumer);
 assert(c->releases==1 && channels[1].releases==1 && allocated-freed==1);
 assert(consumer.refs==1 && dev.refs==1 && modules==1 && dmaengine_pcm_retained==&pcm.buffer[0]->node);
 puts("PASS checked DMA ownership, duplex, mapped failure, reconfiguration, pause/suspend, restart, rollback, teardown");
 return 0;
}
"""
def extract(src,fn):
    import re
    m=re.search(r'^static (?:int|void) '+fn+r'\(',src,re.M)
    assert m,fn
    return src[m.start():src.index('\n}',m.start())+2]+'\n'
def check(path):
    src=(path/'sound/soc/soc-generic-dmaengine-pcm.c').read_text()
    core=(path/'sound/core/pcm_dmaengine.c').read_text()
    assert 'return dma_submit_error(prtd->cookie);' in core
    assert 'hw.info &= ~SNDRV_PCM_INFO_RESUME;' in src
    for k in ['mc','sc']:
        assert 'SND_DMAENGINE_PCM_FLAG_CHECKED_STOP' in (path/f'sound/soc/cix/cdns_i2s_{k}.c').read_text()
    fragment=src[src.index('struct dmaengine_pcm_buffer {'):src.index('static int dmaengine_pcm_hw_params(')]
    for fn in ['hw_params','open','close','trigger','link','release_chan']:
        fragment+=extract(src,'dmaengine_pcm_'+fn)
    with tempfile.TemporaryDirectory() as d:
        dest=Path(d)/'test'
        print(path,hashlib.sha256(fragment.encode()).hexdigest(),flush=True)
        subprocess.run(['gcc','-std=gnu11','-Werror','-Wall','-O1','-g','-fsanitize=address,undefined',
                        '-fno-sanitize-recover=all','-fno-omit-frame-pointer','-o',dest,'-x','c','-'],
                       input=PRE+fragment+TEST, text=True,check=True)
        subprocess.run([dest],check=True)
if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("expected prepared kernel source path")
    check(Path(sys.argv[1]))
