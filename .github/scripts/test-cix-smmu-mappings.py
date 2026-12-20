#!/usr/bin/env python3
"""Validate maintained Sky1 IORT/PCI partitions and malformed mapping rejection."""
import runpy
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACPI = ROOT / 'sys-kernel/cix-sources/files/acpi-table-upgrade'
IORT = Path(__file__).parent / 'cix-sources/iort'
S = runpy.run_path(str(IORT / 'sky1_smmu.py'))


def checksum(data):
    data[9] = 0
    data[9] = -sum(data) & 255
    return data


def dtb(nodes):
    strings = bytearray()
    block = bytearray()
    def node(name, props, children):
        block.extend(struct.pack('>I', 1) + name.encode() + b'\0')
        block.extend(b'\0' * (-len(block) % 4))
        for key, value in props.items():
            off = len(strings)
            strings.extend(key.encode() + b'\0')
            block.extend(struct.pack('>III', 3, len(value), off) + value)
            block.extend(b'\0' * (-len(block) % 4))
        for child in children:
            node(*child)
        block.extend(struct.pack('>I', 2))
    node('', {'#address-cells': struct.pack('>I', 2)}, nodes)
    block.extend(struct.pack('>I', 9))
    return struct.pack('>10I', 0xd00dfeed, 56 + len(block) + len(strings), 56,
                       56 + len(block), 40, 17, 16, 0, len(strings), len(block)) + b'\0' * 16 + block + strings


def tree(sid=0x1e, handle=1, enabled=True, imap=None):
    provider = {'compatible': b'arm,smmu-v3\0', 'phandle': struct.pack('>I', 1),
                '#iommu-cells': struct.pack('>I', 1), 'reg': struct.pack('>4I', 0, S['MMHUB_BASE'], 0, 0x20000)}
    if not enabled:
        provider['status'] = b'disabled\0'
    master = {'iommus': struct.pack('>2I', handle, sid)}
    if imap is not None:
        provider['reg'] = struct.pack('>4I', 0, S['PCIE_BASE'], 0, 0x20000)
        master = {'iommu-map': struct.pack('>4I', *imap)}
    return dtb([('smmu@b1b0000', provider, []), ('master', master, [])])


class Mappings(unittest.TestCase):
    def setUp(self):
        self.data = bytearray((IORT / 'IORT.dat').read_bytes())

    def component_mapping(self, name):
        offset = struct.unpack_from('<I', self.data, 40)[0]
        for _ in range(struct.unpack_from('<I', self.data, 36)[0]):
            kind, length = struct.unpack_from('<BH', self.data, offset)
            mapoff = struct.unpack_from('<I', self.data, offset + 12)[0]
            if kind == 1 and self.data[offset + 29:offset + mapoff].split(b'\0')[0].endswith(name.encode()):
                return offset + mapoff
            offset += length
        raise AssertionError(name)

    def reject(self, data):
        with self.assertRaises(ValueError):
            S['validate_iort'](checksum(data), '1.2')

    def test_both_board_inputs_and_profiles(self):
        self.assertTrue(S['validate_iort'](self.data, '1.2'))
        for board in ('o6', 'o6n'):
            for firmware in ('1.2', '1.3'):
                source = ACPI / board / firmware / 'dsdt/DSDT.asl'
                ranges = S['validate_pcie_bus_ranges'](source.read_text())
                self.assertEqual({r['controller'] for r in ranges}, {r[2] for r in S['PCIE_RANGES']})

    def test_all_generated_variants_preserve_assignments(self):
        before = S['validate_iort'](self.data, '1.2')
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('httu', 'msi', 'httu-msi'):
                with self.subTest(variant=name):
                    out = Path(tmp) / (name + '.aml')
                    flags = ['--' + flag for flag in name.split('-')]
                    subprocess.run([sys.executable, IORT / 'build_iort_upgrade.py', *flags,
                                    IORT / 'IORT.dat', out], check=True)
                    generated = out.read_bytes()
                    self.assertEqual(generated, (ACPI / 'shared/1.2/iort' / out.name).read_bytes())
                    self.assertEqual(S['validate_iort'](generated, '1.2'), before)
                    self.assertEqual(struct.unpack_from('<I', generated, 24)[0],
                                     struct.unpack_from('<I', self.data, 24)[0] + 1)

    def test_missing_pci_mapping(self):
        offset = struct.unpack_from('<I', self.data, 40)[0]
        while self.data[offset] != 2:
            offset += struct.unpack_from('<H', self.data, offset + 1)[0]
        struct.pack_into('<I', self.data, offset + 8, 0)
        self.reject(self.data)

    def test_npu_configured_sid_not_reset_default(self):
        struct.pack_into('<I', self.data, self.component_mapping('NPU0') + 8, 0)
        self.reject(self.data)

    def test_wrong_namespace(self):
        struct.pack_into('<I', self.data, self.component_mapping('DPU0') + 12, 0x48)
        self.reject(self.data)

    def test_missing_adu_protected_sid(self):
        struct.pack_into('<I', self.data, self.component_mapping('DPU0') + 4 * 20 + 8, 4)
        self.reject(self.data)

    def test_bad_output_reference(self):
        struct.pack_into('<I', self.data, 0xa0 + 0x28 + 12, 0x49)
        self.reject(self.data)

    def test_node_local_mapping_bounds(self):
        struct.pack_into('<I', self.data, 0x120 + 12, 0x98)
        self.reject(self.data)

    def test_corrupt_checksum_and_truncation(self):
        for data in (self.data[:-1], self.data[:40], self.data + b'\0'):
            with self.assertRaises(ValueError):
                S['validate_iort'](data, '1.2')

    def test_firmware13_does_not_require_firmware12_topology(self):
        # A structurally valid live table can differ; it is not rewritten.
        struct.pack_into('<I', self.data, self.component_mapping('NPU0') + 8, 0)
        self.assertTrue(S['validate_iort'](checksum(self.data), '1.3'))

    def test_fault_namespace_collision(self):
        maps = S['validate_iort'](self.data, '1.2')
        self.assertEqual(S['attribute'](maps, S['MMHUB_BASE'], 0), ['\\_SB_.DPU0 LPU0 non-protected'])
        self.assertEqual(S['attribute'](maps, S['PCIE_BASE'], 0), ['PCI segment 0 RID 00:00.0 x1_0'])
        self.assertEqual(S['attribute'](maps, 0xdead0000, 0), [])

    def test_pcie_partition_boundaries_and_adu(self):
        maps = S['validate_iort'](self.data, '1.2')
        for low, high, name in S['PCIE_RANGES']:
            for sid in (low, high):
                self.assertTrue(S['attribute'](maps, S['PCIE_BASE'], sid)[0].endswith(name))
        self.assertEqual(S['attribute'](maps, S['MMHUB_BASE'], 2), ['\\_SB_.AEU0 ADU non-protected'])
        for index in range(5):
            self.assertEqual(S['attribute'](maps, S['MMHUB_BASE'], index * 6 + 5),
                             [f'\\_SB_.DPU{index} ADU protected'])

    def test_acpi_cross_partition_rejected(self):
        text = (ACPI / 'o6/1.2/dsdt/DSDT.asl').read_text()
        # First x8 bridge begins at c0. Expanding it into x4 is invalid.
        start = text.index('WordBusNumber')
        end = text.index(')', start)
        old = text[start:end]
        modified = old.replace('0x00C0', '0x00BF').replace('0x0040', '0x0041')
        self.assertNotEqual(old, modified)
        with self.assertRaises(ValueError):
            S['validate_pcie_bus_ranges'](text[:start] + modified + text[end:])

    def test_dt_direct_mapping_and_missing_provider(self):
        maps = S['dt_mappings'](tree())
        self.assertEqual(S['attribute'](maps, S['MMHUB_BASE'], 0x1e), ['/master'])
        for data in (tree(handle=2), tree(enabled=False), tree()[:-1]):
            with self.assertRaises(ValueError):
                S['dt_mappings'](data)

    def test_dt_pcie_identity_and_partition(self):
        maps = S['dt_mappings'](tree(imap=(0xc000, 1, 0xc000, 0x4000)))
        self.assertEqual(S['attribute'](maps, S['PCIE_BASE'], 0xc100), ['/master RID c1:00.0 x8'])
        for imap in ((0xbfff, 1, 0xbfff, 2), (0xc000, 1, 0x9000, 0x1000), (0xc000, 1, 0xc000, 0)):
            with self.assertRaises(ValueError):
                S['dt_mappings'](tree(imap=imap))


if __name__ == '__main__':
    unittest.main()
