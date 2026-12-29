// SPDX-License-Identifier: GPL-2.0-only
/* Host fixtures for the prepared Sky1 ACPI scan and RTS5453 drivers. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef int irqreturn_t;
#define EPROBE_DEFER 517
#define BIT(n) (1U << (n))
#define GENMASK(h, l) ((BIT((h) + 1) - 1) & ~(BIT(l) - 1))
#define FIELD_GET(mask, x) (((x) & (mask)) >> __builtin_ctz(mask))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
static int dev_err_probe(void *dev, int err, const char *fmt, ...) { return err; }
#define dev_warn(...) ((void)0)
#define dev_err_ratelimited(...) ((void)0)
#define dev_warn_ratelimited(...) ((void)0)
#define dev_info(...) ((void)0)
#define dev_dbg(...) ((void)0)

typedef int acpi_status;
typedef void *acpi_handle;
struct acpi_device {
	struct { bool present, enabled, functional; } status;
	const char *hid, *uid;
};
static struct acpi_device test_wrapper = {{true, true, false}, "CIXH2030", "2"};
static struct acpi_device core = {{true, true, false}, "CIXH2031", "2"};
static struct acpi_device xhc = {{true, true, false}, "PNP0D10", "0"};
static bool advertised, linked;
static const char *test_mode = "host";
static int xhc_refs;
struct acpi_device_id { const char *id; };
static bool generic, companion;
#define CONFIG_ACPI 1
#define IS_ENABLED(x) (x)
#define ACPI_FAILURE(x) (x)
#define ACPI_STA_DEVICE_PRESENT 1
#define ACPI_STA_DEVICE_FUNCTIONING 8
#define AE_OK 0
#define AE_CTRL_TERMINATE 1
#define acpi_bus_get_status_handle(h, sta) (*(sta) = 15, 0)
#define acpi_get_devices(hid, fn, ctx, ret) do { \
	if ((!strcmp(hid, "PNP0D10") && generic) || \
	    (!strcmp(hid, "CIXH2033") && companion) || !strcmp(hid, "CIXH2031")) \
		fn(NULL, 0, ctx, ret); \
} while (0)
#include "scan.inc"

enum usb_role { USB_ROLE_NONE, USB_ROLE_HOST, USB_ROLE_DEVICE };
enum typec_orientation { TYPEC_ORIENTATION_NONE, TYPEC_ORIENTATION_NORMAL,
			 TYPEC_ORIENTATION_REVERSE };
enum typec_accessory { TYPEC_ACCESSORY_NONE, TYPEC_ACCESSORY_DEBUG };
enum { TYPEC_PORT_DFP, TYPEC_PORT_UFP, TYPEC_PORT_DRD };
enum { TYPEC_HOST, TYPEC_DEVICE, TYPEC_SINK, TYPEC_SOURCE };
enum { TYPEC_STATE_SAFE, TYPEC_STATE_USB, TYPEC_DP_STATE_D, TYPEC_DP_STATE_E };
enum { DP_STATUS_ENABLED = 8, DP_STATUS_HPD_STATE = 128, DP_STATUS_IRQ_HPD = 256 };
enum { USB_TYPEC_DP_SID = 0xff01, USB_TYPEC_DP_MODE = 1 };
enum { IRQF_SHARED = 1, IRQF_ONESHOT = 2, IRQ_HANDLED = 1, TEST_IRQ = 105 };
struct typec_capability {
	int data, accessory[1];
	bool orientation_aware;
	void *driver_data;
};
struct typec_partner_desc { enum typec_accessory accessory; };
struct typec_altmode_desc { int svid, mode, roles; bool inactive; };
struct typec_displayport_data { unsigned status, conf; };
struct typec_mux_state { void *alt, *data; unsigned long mode; };
struct regmap_config { int reg_bits, val_bits, max_register; };
struct mutex { bool held; };
#define mutex_init(m) assert(!(m)->held)
#define mutex_lock(m) do { assert(!(m)->held); (m)->held = true; } while (0)
#define mutex_unlock(m) do { assert((m)->held); (m)->held = false; } while (0)

/* Track each resource separately so a leaked reference cannot hide a double put. */
struct resource { int refs; };
struct device {
	struct resource connector, role, sw, mux, port, alt, partner;
	int data, role_error, mux_error, port_error, ack_error, read_error, irq_error;
	int acks, reads, starts, id;
	u8 status[6];
	enum usb_role selected;
	irqreturn_t (*handler)(int, void *);
	void *cookie;
};
struct i2c_client { struct device dev; int irq; void *data; };
static void *get(struct resource *r)
{
	assert(!r->refs);
	r->refs++;
	return r;
}
static void put(void *p)
{
	struct resource *r = p;

	if (r)
		assert(r->refs-- == 1);
}
static struct device *owner(void *role)
{
	return (struct device *)((char *)role - __builtin_offsetof(struct device, role));
}
static int set_role(void *sw, enum usb_role role)
{
	struct device *d = owner(sw);

	assert(d->role.refs);
	d->selected = role;
	if (role != USB_ROLE_NONE)
		d->starts++;
	return 0;
}
#define usb_role_switch_set_role set_role
#define usb_role_switch_put put
#define typec_switch_put put
#define typec_mux_put put
#define typec_unregister_port put
#define typec_unregister_altmode put
#define typec_unregister_partner put
static int typec_set_orientation(void *port, enum typec_orientation value)
{
	assert(port);
	return 0;
}
static int typec_mux_set(void *mux, struct typec_mux_state *state)
{
	assert(mux && state);
	return 0;
}
#define typec_set_data_role(port, value) assert(port)
#define typec_set_pwr_role(port, value) assert(port)
#define typec_altmode_update_active(alt, active) do { assert(alt); (void)(active); } while (0)
#define node(p) ((struct device *)(p))
#define is_acpi_node(p) true
#define device_for_each_child_node(d, c) for ((c) = (void *)(d); (c); (c) = NULL)
static struct resource test_ep, test_remote;
#define fwnode_property_present(c, key) (strcmp(key, "usb-role-switch") || advertised)
#define fwnode_property_read_string(c, key, out) (*(out) = test_mode, 0)
#define acpi_dev_parent(a) (&test_wrapper)
#define to_acpi_device_node(n) ((n) ? &core : NULL)
#define acpi_dev_hid_uid_match(a, h, u) (!strcmp((a)->hid, h) && !strcmp((a)->uid, u))
#define acpi_dev_get_first_match_dev(h, u, rev) \
	(generic && acpi_dev_hid_uid_match(&xhc, h, u) ? (xhc_refs++, &xhc) : NULL)
#define acpi_dev_put(a) assert(--xhc_refs == 0)
#define fwnode_graph_get_endpoint_by_id(c, p, e, flags) \
	(linked && !(p) && !(e) && !(flags) ? get(&test_ep) : NULL)
#define fwnode_graph_get_remote_port_parent(e) (assert(test_ep.refs), get(&test_remote))
#define fwnode_handle_get(c) (get(&node(c)->connector), (c))
#define fwnode_handle_put(c) put((void *)(c)) /* connector is the first member */
#define typec_get_fw_cap(cap, c) ((cap)->data = node(c)->data, 0)
#define fwnode_usb_role_switch_get(c) (node(c)->role_error ? \
	ERR_PTR(node(c)->role_error) : get(&node(c)->role))
#define fwnode_typec_switch_get(c) (companion ? get(&node(c)->sw) : NULL)
#define fwnode_typec_mux_get(c) (node(c)->mux_error ? ERR_PTR(node(c)->mux_error) : \
	(companion ? get(&node(c)->mux) : NULL))
#define typec_register_port(d, cap) ((d)->port_error ? ERR_PTR((d)->port_error) : get(&(d)->port))
#define typec_port_register_altmode(p, desc) (assert((desc)->inactive), get(&rts->dev->alt))
#define typec_register_partner(p, desc) get(&rts->dev->partner)
#define i2c_check_functionality(a, f) true
#define i2c_set_clientdata(c, p) ((c)->data = (p))
#define i2c_get_clientdata(c) ((c)->data)
#define devm_kzalloc(d, size, flags) calloc(1, size)
#define device_property_read_u32(d, key, out) (*(out) = (d)->id)
#define devm_regmap_init_i2c(c, cfg) ((void)(cfg), (void *)&(c)->dev)
static int regmap_bulk_write(void *map, int reg, const u8 *buf, int len)
{
	struct device *d = map;

	assert(reg == 0x50 && len == 3 && buf[0] == 2 && buf[1] == BIT(2));
	d->acks++;
	return d->ack_error;
}
static int regmap_bulk_read(void *map, int reg, u8 *buf, int len)
{
	struct device *d = map;

	assert(reg == 0x5f && len == 6 && d->acks > d->reads);
	d->reads++;
	if (!d->read_error)
		memcpy(buf, d->status, len);
	return d->read_error;
}
static int devm_request_threaded_irq(struct device *d, int irq, void *top,
				     irqreturn_t (*thread)(int, void *), int flags,
				     const char *name, void *cookie)
{
	assert(irq == TEST_IRQ && !top && flags == (IRQF_SHARED | IRQF_ONESHOT));
	assert(d->reads == 1 && !d->read_error && d->port.refs && cookie);
	if (d->irq_error)
		return d->irq_error;
	d->handler = thread;
	d->cookie = cookie;
	return 0;
}
#define dev_name(d) "pd"
static void devm_free_irq(struct device *d, int irq, void *cookie)
{
	assert(irq == TEST_IRQ && d->handler && cookie == d->cookie && d->port.refs);
	d->handler = NULL;
	d->cookie = NULL;
}
#include "rts.inc"

static void released(struct i2c_client *client)
{
	struct device *d = &client->dev;

	assert(!xhc_refs && !test_ep.refs && !test_remote.refs);
	assert(!d->handler && !d->cookie && !d->connector.refs && !d->role.refs);
	assert(!d->sw.refs && !d->mux.refs && !d->port.refs && !d->alt.refs && !d->partner.refs);
	assert(d->selected == USB_ROLE_NONE);
	free(client->data); /* devm allocation */
	client->data = NULL;
}

static void probe_errors(void)
{
	struct i2c_client c = { .irq = TEST_IRQ };
	struct device *d = &c.dev;

	companion = true;
	d->role_error = -EPROBE_DEFER;
	assert(rts5453_probe(&c) == -EPROBE_DEFER);
	released(&c);
	d->role_error = 0;
	d->mux_error = -EPROBE_DEFER;
	assert(rts5453_probe(&c) == -EPROBE_DEFER);
	released(&c);
	d->mux_error = 0;
	d->port_error = -EINVAL;
	assert(rts5453_probe(&c) == -EINVAL && !d->acks);
	released(&c);
	d->port_error = 0;
	d->ack_error = -ENXIO;
	assert(rts5453_probe(&c) == -ENXIO && !d->reads);
	released(&c);
	d->ack_error = 0;
	d->read_error = -ENXIO;
	assert(rts5453_probe(&c) == -ENXIO && d->reads == 1 && !d->starts);
	released(&c);
	d->reads = d->acks = d->read_error = 0;
	d->status[1] = RTS5453_STATUS_USB2;
	d->irq_error = -EBUSY;
	assert(rts5453_probe(&c) == -EBUSY && d->starts == 1);
	released(&c);
}

static void fixed_host(void)
{
	struct i2c_client c = { .irq = TEST_IRQ, .dev.role_error = -ENODEV };
	const struct acpi_device_id xhci = { "PNP0D10" }, cdns = { "CIXH2031" },
				    phy = { "CIXH2033" };

	assert(!sky1_usb_scan_attach(NULL, &cdns));
	generic = true;
	assert(!sky1_usb_scan_attach(NULL, &xhci));
	assert(sky1_usb_scan_attach(NULL, &cdns) == 1);
	assert(!sky1_usb_scan_attach(NULL, &phy));
	c.dev.role_error = -EIO;
	assert(rts5453_probe(&c) == -EIO);
	released(&c);
	c.dev.role_error = -ENODEV;
	c.dev.data = TYPEC_PORT_DRD;
	assert(rts5453_probe(&c) == -ENODEV);
	released(&c);
	c.dev.data = TYPEC_PORT_DFP;
	c.dev.read_error = -ENXIO;
	assert(rts5453_probe(&c) == -ENXIO && !c.dev.starts);
	released(&c);
	c.dev.acks = c.dev.reads = c.dev.read_error = 0;
	/* Generic xHCI suppresses the Cadence switch the graph points at. */
	c.dev.role_error = -EPROBE_DEFER;
	c.dev.status[1] = RTS5453_STATUS_USB2;
	assert(!rts5453_probe(&c));
	assert(!c.dev.role.refs && !c.dev.starts && c.dev.partner.refs);
	assert(((struct rts5453 *)c.data)->role == USB_ROLE_HOST);
	rts5453_remove(&c);
	released(&c);
	generic = false;
}

/* Missing lane controls must not turn a USB3-only report into a host. */
static void usb2_only(void)
{
	struct i2c_client c = { .irq = TEST_IRQ };

	companion = false;
	c.dev.status[1] = RTS5453_STATUS_USB3;
	c.dev.status[2] = RTS5453_STATUS_DP;
	assert(!rts5453_probe(&c));
	assert(!c.dev.starts && !c.dev.alt.refs);
	c.dev.status[1] = RTS5453_STATUS_USB2;
	c.dev.status[2] = 0;
	assert(c.dev.handler(TEST_IRQ, c.dev.cookie) == IRQ_HANDLED);
	assert(c.dev.selected == USB_ROLE_HOST);
	c.dev.status[1] |= RTS5453_STATUS_DEVICE;
	assert(c.dev.handler(TEST_IRQ, c.dev.cookie) == IRQ_HANDLED);
	assert(c.dev.selected == USB_ROLE_NONE);
	rts5453_remove(&c);
	released(&c);
	companion = true;
}

static void fixed_c2(void)
{
	struct i2c_client c = { .irq = TEST_IRQ, .dev.role_error = -EPROBE_DEFER };
	struct device *d = &c.dev;

	/* An unrelated generic host must not consume C0's deferral. */
	generic = true;
	xhc.uid = "2";
	assert(rts5453_probe(&c) == -EPROBE_DEFER);
	released(&c);
	generic = false;
	xhc.uid = "0";
	d->id = 2;
	linked = true;
	assert(rts5453_probe(&c) == -EPROBE_DEFER);
	released(&c);
	d->role_error = -ENODEV;
	test_wrapper.status.enabled = false;
	assert(rts5453_probe(&c) == -ENODEV);
	released(&c);
	test_wrapper.status.enabled = true;
	core.uid = "8";
	assert(rts5453_probe(&c) == -ENODEV);
	released(&c);
	core.uid = "2";
	test_mode = "otg";
	assert(rts5453_probe(&c) == -ENODEV);
	released(&c);
	test_mode = "host";
	advertised = true;
	assert(rts5453_probe(&c) == -ENODEV);
	released(&c);
	advertised = false;
	d->data = TYPEC_PORT_DRD;
	assert(rts5453_probe(&c) == -ENODEV);
	released(&c);
	d->data = TYPEC_PORT_DFP;
	d->mux_error = -EPROBE_DEFER;
	assert(rts5453_probe(&c) == -EPROBE_DEFER);
	released(&c);
	d->mux_error = 0;
	d->read_error = -ENXIO;
	assert(rts5453_probe(&c) == -ENXIO && !d->starts);
	released(&c);
	d->acks = d->reads = d->read_error = 0;
	d->status[1] = RTS5453_STATUS_USB3 | RTS5453_STATUS_ORIENTATION;
	assert(!rts5453_probe(&c));
	struct rts5453 *rts = c.data;
	assert(!d->role.refs && !d->starts && d->partner.refs);
	assert(rts->role == USB_ROLE_HOST && rts->orientation == TYPEC_ORIENTATION_REVERSE);
	d->status[2] = RTS5453_STATUS_DP;
	assert(d->handler(TEST_IRQ, d->cookie) == IRQ_HANDLED);
	assert(rts->mux_mode == TYPEC_DP_STATE_D);
	d->status[1] |= RTS5453_STATUS_DEVICE;
	assert(d->handler(TEST_IRQ, d->cookie) == IRQ_HANDLED);
	assert(rts->role == USB_ROLE_NONE && rts->mux_mode == TYPEC_STATE_SAFE);
	rts5453_remove(&c);
	released(&c);
	linked = false;
}

static void shared_irq(void)
{
	struct i2c_client a = { .irq = TEST_IRQ }, b = { .irq = TEST_IRQ, .dev.data = TYPEC_PORT_DRD };

	a.dev.status[1] = b.dev.status[1] = RTS5453_STATUS_USB2;
	a.dev.read_error = -ENXIO;
	assert(rts5453_probe(&a) == -ENXIO);
	released(&a);
	assert(!rts5453_probe(&b));
	a.dev.acks = a.dev.reads = a.dev.read_error = 0;
	assert(!rts5453_probe(&a));
	assert(a.dev.selected == USB_ROLE_HOST && b.dev.selected == USB_ROLE_HOST);
	assert(a.dev.cookie != b.dev.cookie);
	a.dev.read_error = -EIO;
	assert(a.dev.handler(TEST_IRQ, a.dev.cookie) == IRQ_HANDLED);
	assert(a.dev.reads == 2 && b.dev.reads == 1);
	b.dev.status[1] |= RTS5453_STATUS_DEVICE;
	assert(b.dev.handler(TEST_IRQ, b.dev.cookie) == IRQ_HANDLED);
	assert(b.dev.selected == USB_ROLE_DEVICE && a.dev.selected == USB_ROLE_HOST);
	rts5453_remove(&a);
	released(&a);
	b.dev.status[1] = 0;
	assert(b.dev.handler(TEST_IRQ, b.dev.cookie) == IRQ_HANDLED);
	assert(!b.dev.partner.refs && b.dev.selected == USB_ROLE_NONE);
	rts5453_remove(&b);
	released(&b);
}

int main(void)
{
	probe_errors();
	fixed_host();
	usb2_only();
	fixed_c2();
	shared_irq();
	return 0;
}
