#!/usr/bin/env python3
"""Exercise deferred ACPI pin configuration pathname ownership on a prepared tree."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile


def declaration(source, signature, end):
    start = source.index(signature)
    return source[start:source.index(end, start) + len(end)]


SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define GFP_KERNEL 0
static unsigned live, calls, fail_at;

static void *alloc(size_t size)
{
    if (++calls == fail_at)
        return NULL;
    void *p = calloc(1, size);
    assert(p);
    live++;
    return p;
}
static void kfree(void *p)
{
    if (p) {
        assert(live);
        live--;
        free(p);
    }
}
#define kzalloc_obj(obj, ...) alloc(sizeof(obj))
#define kzalloc(size, flags) alloc(size)
static char *kstrdup(const char *str, int flags)
{
    char *copy = alloc(strlen(str) + 1);
    return copy ? strcpy(copy, str) : NULL;
}

struct list_head { struct list_head *next, *prev; };
#define INIT_LIST_HEAD(head) do { (head)->next = (head)->prev = (head); } while (0)
static void list_add_tail(struct list_head *node, struct list_head *head)
{
    node->next = head;
    node->prev = head->prev;
    node->prev->next = node;
    head->prev = node;
}
static void list_del(struct list_head *node)
{
    node->next->prev = node->prev;
    node->prev->next = node->next;
}
#define entry(ptr, pos, member) \
    ((__typeof__(pos))((char *)(ptr) - offsetof(__typeof__(*pos), member)))
#define list_for_each_entry(pos, head, member) \
    for (struct list_head *n = (head)->next; n != (head) && (pos = entry(n, pos, member)); n = n->next)
#define list_for_each_entry_safe(pos, tmp, head, member) \
    for (struct list_head *n = (head)->next, *next; \
         n != (head) && (next = n->next, pos = entry(n, pos, member)); n = next)
"""

CASES = r"""
int main(void)
{
    struct list_head maps;
    struct config_map_info *first = NULL;
    char resource[] = "GPO0";
    INIT_LIST_HEAD(&maps);
    assert(!add_to_config_map(&maps, resource, 1, 10));
    first = entry(maps.next, first, node);
    /* Valid caller storage is reused for the next resource. */
    resource[3] = '1';
    assert(!strcmp(first->pinctrl_acpi, "GPO0"));
    assert(!add_to_config_map(&maps, "GPO0", 1, 20));
    assert(first->nconfigs == 2);
    assert(!add_to_config_map(&maps, resource, 1, 30));
    assert(!add_to_config_map(&maps, resource, 2, 40));
    assert(first->node.next != &maps && first->nconfigs == 2);
    for (unsigned i = 1; i <= 3; i++) {
        unsigned before = live;
        fail_at = calls + i;
        assert(add_to_config_map(&maps, "GPO2", 1, 50) == -ENOMEM);
        assert(live == before);
    }
    free_config_maps(&maps);
    assert(!live && maps.next == &maps && maps.prev == &maps);
    puts("ACPI pin configuration pathname ownership passed");
}
"""


def main():
    directory = Path(sys.argv[1]) / "drivers/pinctrl"
    source = (directory / "pinctrl-acpi.c").read_text()
    header = (directory / "pinctrl-acpi.h").read_text()
    for caller in ("process_pin_config(", "process_pin_group_config("):
        assert "add_to_config_map(" in declaration(source, "static int " + caller, "\n}")
    definitions = [
        declaration(header, "struct pinctrl_acpi_config_node {", "\n};"),
        declaration(source, "struct config_map_info {", "\n};"),
    ]
    for function in ("static int add_to_config_map(", "static void free_config_nodes(",
                     "static void free_config_maps("):
        definitions.append(declaration(source, function, "\n}"))
    with tempfile.TemporaryDirectory() as tmp:
        test = Path(tmp) / "test.c"
        binary = Path(tmp) / "test"
        test.write_text("\n".join([SHIM, *definitions, CASES]))
        subprocess.run([os.getenv("CC", "cc"), "-std=gnu11", "-O1",
                        "-fsanitize=address,undefined", str(test), "-o", str(binary)], check=True)
        subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    main()
