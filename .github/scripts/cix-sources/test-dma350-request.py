"""Exercise DMA350 trigger ownership during contested allocation and failed release."""
from pathlib import Path
import subprocess
import sys
import tempfile


def function(s,name):
    i=s.index(name+'(')
    return s[s.rfind('\nstatic ',0,i)+1:s.index('\n}',i)+2]
# Arguments are a prepared arm-dma350.c and its matching dmaengine.c.
s,core=(Path(arg).read_text() for arg in sys.argv[1:])
with tempfile.TemporaryDirectory() as root:
    d=Path(root)
    i=core.index('struct dma_chan *dma_get_slave_channel(')
    get=core[i:core.index('\n}',i)+2]
    stop=function(s,'d350_terminate_all')
    assert 'ret = d350_stop_channel(dch);' in stop and 'return ret;' in stop
    src=r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <stddef.h>
struct dma_device { unsigned privatecnt,cap_mask; int dev; };
struct dma_chan { struct dma_device *device; int client_count; };
struct d350_chan { struct {struct dma_chan chan;} vc; bool initialized,has_trig,resources_allocated,quiesce_failed; unsigned req_line; };
struct d350 { unsigned nchan,nreq; unsigned long requests[4]; struct {bool managed_stop_required;} dma; struct d350_chan channels[2]; };
struct acpi_dma_spec { int chan_id,slave_id; };
struct acpi_dma { struct d350 *data; int dev,base_request_line,end_request_line; };
#define to_d350_chan(c) ((struct d350_chan *)(c))
#define FIELD_FIT(mask,val) ((unsigned)(val)<=255)
#define CH_TRIGINCFG_SEL 255
#include <pthread.h>
#define d350_requires_dma_range(d) (d)
#define ERR_PTR(e) ((void *)(long)(e))
#define test_and_set_bit_lock(n,p) (__atomic_fetch_or((p),1ul<<(n),__ATOMIC_ACQUIRE)&(1ul<<(n)))
#define clear_bit_unlock(n,p) __atomic_fetch_and((p),~(1ul<<(n)),__ATOMIC_RELEASE)

#define dev_dbg(...) (void)0
#define dma_cap_set(a,b) (void)0
#define dma_cap_clear(a,b) (void)0
#define mutex_lock(a) (void)0
#define mutex_unlock(a) (void)0
static int dma_chan_get(struct dma_chan *chan) {
    struct d350_chan *c=to_d350_chan(chan);
    if(c->resources_allocated)return c->quiesce_failed ? -EIO : -EBUSY;
    c->resources_allocated=true; chan->client_count++; return 0;
}
"""
    # Exercise the driver's actual selector and ID table, including a
    # non-CIX ACPI device bound through its compatible property.
    ids = s.index("static const struct acpi_device_id d350_acpi_match[]")
    selector = s.split("dmac->dma.managed_stop_required =", 1)[1].split(";", 1)[0]
    src += r"""
#include <string.h>
struct acpi_device_id { char id[16]; int data; };
struct driver { const struct acpi_device_id *acpi_match_table; };
struct device { struct driver *driver; const char *id; };
static const char *machine;
#define of_machine_is_compatible(name) (!strcmp(machine, name))
static bool acpi_match_device(const struct acpi_device_id *ids, struct device *dev)
{
    for (; *ids->id; ids++)
        if (!strcmp(dev->id, ids->id)) return true;
    return false;
}
"""
    src += s[ids:s.index("};", ids) + 2]
    src += "\nstatic bool managed(struct device *dev) { return " + selector + "; }\n"
    src+='\n'.join([get,function(s,'d350_get_slave_channel'),function(s,'d350_request_valid'),function(s,'d350_claim'),function(s,'d350_acpi_xlate')])
    src+="""
static struct d350 d={.nchan=2,.nreq=32,.dma.managed_stop_required=true};
static struct acpi_dma ctrl={.data=&d,.dev=1,.base_request_line=32,.end_request_line=63};
static struct acpi_dma_spec spec={.chan_id=255,.slave_id=0};
static void *claim(void *unused) { return d350_acpi_xlate(&spec,&ctrl); }
int main(void) {

    struct driver driver={d350_acpi_match};
    struct device controller={&driver, "CIXH1006"};
    machine="";
    assert(managed(&controller));
    controller.id="CIXHA014"; assert(managed(&controller));
    controller.id="PRP0001"; assert(!managed(&controller));
    controller.id=""; assert(!managed(&controller));
    machine="cix,sky1"; assert(managed(&controller));
    struct dma_device dev={};

    for(unsigned i=0;i<2;i++){ d.channels[i].initialized=true;d.channels[i].has_trig=true;d.channels[i].vc.chan.device=&dev; }
    ctrl.base_request_line=ctrl.end_request_line=0;
    assert(!claim(NULL));
    ctrl.end_request_line=31; ctrl.dev=0;
    assert(claim(NULL)==ERR_PTR(-ENODEV));
    ctrl.dev=1; ctrl.base_request_line=32; ctrl.end_request_line=63;
    /* CSRT translation subtracts the controller base before xlate. */
    for(int request=42;request<=50;request+=2) {
        spec.slave_id=request-ctrl.base_request_line;
        struct dma_chan *tx=claim(NULL);
        assert(tx && tx==&d.channels[0].vc.chan);
        assert(to_d350_chan(tx)->req_line==(unsigned)spec.slave_id);
        tx->client_count--;
        to_d350_chan(tx)->resources_allocated=false;
        clear_bit_unlock(spec.slave_id,d.requests);
    }
    spec.slave_id=0;
    spec.chan_id=2; assert(!claim(NULL) && !d.requests[0]); spec.chan_id=255;
    pthread_t t[32]; void *result; unsigned won=0;
    struct dma_chan *old=NULL;
    for(int i=0;i<32;i++) assert(!pthread_create(t+i,NULL,claim,NULL));
    for(int i=0;i<32;i++){assert(!pthread_join(t[i],&result)); if(result){won++; old=result;}}
    assert(won==1);
    assert(old==&d.channels[0].vc.chan);
    /* dma_chan_put's final decrement plus d350_free_chan_resources timeout */
    old->client_count--; d.channels[0].quiesce_failed=true;
    assert(!claim(NULL));
    spec.slave_id=1; assert(claim(NULL)==&d.channels[1].vc.chan);
    assert(d.channels[0].resources_allocated && d.channels[0].quiesce_failed);
    assert(d.channels[1].req_line!=d.channels[0].req_line);
    puts("PASS: CSRT ownership, failed claim rollback, 32 contenders, poisoned trigger exclusion and independent peer");
}
"""
    c=d/'fifo-rebind.c'; c.write_text(src)
    subprocess.run(['cc','-std=gnu11','-pthread','-fsanitize=address,undefined','-O1',str(c),'-o',d/'fifo-rebind'],check=True)
    subprocess.run([d/'fifo-rebind'],check=True)

# Simulate supplier unregister between translation and establishing a device
# link. The DMAengine reference and channel-device reference are independent.
model = r"""
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#define CONFIG_DEBUG_FS
#define WARN_ONCE(c, ...) assert(!(c))
#define mutex_lock(x) assert(!locked++)
#define mutex_unlock(x) assert(!--locked)
#define dma_has_cap(x,y) true
#define kref_get_unless_zero(p) ((*(p))++)
#define dma_cap_clear(x,y) ((void)0)
#define balance_ref_count(x) abort()
#define kfree free
#define DMA_SLAVE_NAME "slave"
#define dma_chan_to_owner(c) NULL
#define try_module_get(m) (++modules)
#define __module_get(m) (++modules)
#define module_put(m) (--modules)
static int locked, modules, drains, releases, links, channel_devices, providers;
struct dma_chan;
struct device { int refs, kobj; };
struct dma_chan_dev { struct device device; struct dma_chan *chan; };
struct dma_device {
    bool managed_stop_required;
    int privatecnt, ref;
    int (*device_alloc_chan_resources)(struct dma_chan *);
    void (*device_free_chan_resources)(struct dma_chan *);
};
struct dma_router { void (*route_free)(void *, void *); void *dev; };
struct dma_chan {
    struct dma_device *device;
    /* Linux 7.4 names this member chan_dev and keeps dev as an alias. */
    union { struct dma_chan_dev *dev; struct dma_chan_dev *chan_dev; };
    int client_count;
    struct dma_router *router;
    void *route_data;
    struct device *slave;
    char *name, *dbg_client_name;
};
static inline struct device *dmaengine_chan_dev(struct dma_chan *chan)
{
    return &chan->chan_dev->device;
}
struct provider { struct dma_device dma; struct dma_chan chan; };
static void get_device(struct device *d) { assert(d->refs++); }
static void put_device(struct device *d) {
    if (!--d->refs) { --channel_devices; free(d); }
}
static bool dma_device_get(struct dma_device *d) { return d->ref++; }
static void dma_device_put(struct dma_device *d) {
    if (!--d->ref) { --providers; free(d); }
}
static void sysfs_remove_link(int *kobj, const char *name) {
    assert(locked && *kobj && name);
    ++links;
}
static void dmaengine_synchronize(struct dma_chan *c) { ++drains; }
static void release(struct dma_chan *c) { assert(drains > releases); ++releases; }
"""
start = core.index("void dma_release_channel(struct dma_chan *chan)")
model += "\n".join((function(core, "dma_chan_get"), function(core, "dma_chan_put"),
                    core[start:core.index("\n}", start) + 2]))
model += r"""
int main(void) {
    for (int early = 0; early <= 1; ++early) {
        struct provider *p = calloc(1, sizeof(*p));
        struct dma_chan_dev *cd = calloc(1, sizeof(*cd));
        struct device consumer = { .kobj = 1 };
        struct dma_chan *c = &p->chan;
        ++providers; ++channel_devices;
        p->dma = (struct dma_device){ .ref = 1, .privatecnt = 2,
            .managed_stop_required = true, .device_free_chan_resources = release };
        c->device = &p->dma; c->dev = cd;
        cd->device.refs = 1; cd->device.kobj = 1; cd->chan = c;
        assert(!dma_chan_get(c));
        c->slave = &consumer;
        c->name = strdup("dma:tx");
        c->dbg_client_name = strdup("pcm:tx");
        if (early) {
            cd->chan = NULL;
            cd->device.kobj = 0;
            put_device(&cd->device);
            dma_device_put(&p->dma);
            assert(channel_devices && providers);
        }
        dma_release_channel(c);
        if (!early) {
            put_device(&cd->device);
            dma_device_put(&p->dma);
        }
        assert(!providers && !channel_devices && !modules && !locked);
    }
    assert(links == 3 && drains == 2 && releases == 2);
}
"""
with tempfile.TemporaryDirectory() as root:
    exe = Path(root, "lifetime")
    subprocess.run(["cc", "-std=gnu11", "-O1", "-fsanitize=address,undefined",
                    "-fno-sanitize-recover=all", "-x", "c", "-", "-o", exe],
                   input=model, text=True, check=True)
    subprocess.run([exe], check=True)
