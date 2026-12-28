#!/usr/bin/env python3
"""Focused static-check regressions; all patch fixtures are source-tree diffs."""
import difflib
import hashlib
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from cix_repo import PACKAGE, Repository, tracked


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


layout = load('check-cix-patch-layout')
markdown = load('check-markdown-staleness')
changes = load('cix-build-changes')


class Checks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.paths = set()
        self.patch('10000-shared.patch', 'shared')
        self.patch('6.18.x/10010-local.patch', '6.18')
        self.patch('7.2.x/10010-local.patch', '7.2')
        for v in ('6.18.62', '7.2.15'):
            line = '.'.join(v.split('.')[:2])
            self.write(PACKAGE / f'cix-sources-{v}.ebuild', f'''K_WANT_GENPATCHES="base extras"
K_GENPATCHES_VER="70"
EGIT_CIX_COMMIT="{'a' * 40}"
IUSE="experimental +radxa-menu"
PATCHES=( "${{FILESDIR}}"/10000-shared.patch "${{FILESDIR}}"/{line}.x/10010-local.patch )
''')
        self.doc = PACKAGE / 'files/README.md'
        self.write(self.doc, '`10000-shared.patch` `10010-local.patch`\n')
        self.manifest()

    def write(self, path, text):
        self.paths.add(path)
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)

    def patch(self, ref, content):
        data = ''.join(difflib.unified_diff(['before\n'], [content + '\n'],
                                           fromfile='a/file', tofile='b/file'))
        self.write(PACKAGE / 'files' / ref, data)

    def git_diff(self, before, after, *options):
        with tempfile.TemporaryDirectory(dir=self.root) as directory:
            for name, snapshot in (('before', before), ('after', after)):
                tree = Path(directory) / name
                tree.mkdir()
                for filename, content in snapshot.items():
                    (tree / filename).write_text(content)
            result = subprocess.run(
                ['git', 'diff', '--no-index', '--no-color', '--no-ext-diff',
                 '--no-renames', '--unified=3', *options, '--', 'before', 'after'],
                cwd=directory, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            return result.stdout

    def manifest(self):
        rows = []
        for path in sorted(self.paths):
            if path.is_relative_to(PACKAGE / 'files'):
                kind = 'AUX'
                name = path.relative_to(PACKAGE / 'files')
            elif path.parent == PACKAGE and path.suffix == '.ebuild':
                kind = 'EBUILD'
                name = path.name
            else:
                continue
            data = (self.root / path).read_bytes()
            rows.append(f'{kind} {name} {len(data)} '
                        f'BLAKE2B {hashlib.blake2b(data).hexdigest()} SHA512 {hashlib.sha512(data).hexdigest()}')
        self.write(PACKAGE / 'Manifest', '\n'.join(rows) + '\n')

    def run_check(self, checker):
        return '\n'.join(checker.check(Repository(self.root, self.paths)))

    def advisories(self, checker):
        repo = Repository(self.root, self.paths)
        self.assertFalse(checker.check(repo))
        return '\n'.join(repo.advisories)

    def append_doc(self, text):
        self.write(self.doc, (self.root / self.doc).read_text() + text + '\n')

    def edit_ebuild(self, old, new, v='6.18.62'):
        path = PACKAGE / f'cix-sources-{v}.ebuild'
        self.write(path, (self.root / path).read_text().replace(old, new))

    def test_valid(self):
        self.assertEqual(self.run_check(layout), '')
        self.assertEqual(self.run_check(markdown), '')

    def test_git_index_headers_in_shared_line_specific_and_retained_patches(self):
        retained = '7.2.x/71140-retained.patch'
        fixtures = (
            ('10000-shared.patch', self.git_diff({'a': 'before\n'}, {'a': 'after\n', 'b': 'new\n'},
                                           '--abbrev=7'), [2, 10]),
            ('6.18.x/10010-local.patch', self.git_diff({'a': 'old\n'}, {'a': 'changed\n'},
                                                 '--full-index'), [2]),
            (retained, self.git_diff({}, {'a': 'retained\n'}, '--full-index'), [3]),
        )
        expected = []
        for ref, data, numbers in fixtures:
            path = PACKAGE / 'files' / ref
            self.write(path, data)
            expected.extend(f'{path}:{number}: advisory: Git index metadata in patch header'
                            for number in numbers)
        self.manifest()
        self.assertEqual(sorted(self.advisories(layout).splitlines()), sorted(expected))

    def test_git_index_mail_import_and_binary_patch(self):
        mail = f'From {"c" * 40} Mon Sep 17 00:00:00 2001\nFrom: Test\nSubject: Example\n\n'
        text = self.git_diff({'a': 'a\n'}, {'a': 'new\n'})
        binary = self.git_diff({'b': 'a\0b'}, {'b': 'b\0a'}, '--binary')
        self.assertIn('GIT binary patch', binary)
        path = PACKAGE / 'files/10000-shared.patch'
        self.write(path, mail + text + binary)
        self.manifest()
        self.assertEqual(self.advisories(layout), '')
        self.write(path, binary + text)
        self.manifest()
        self.assertEqual(self.advisories(layout).count('Git index metadata'), 1)
        # An index from a previous file cannot substitute for the missing IDs.
        self.write(path, mail + text + ''.join(line for line in binary.splitlines(keepends=True)
                                               if not line.startswith('index ')))
        self.manifest()
        self.assertIn('Git binary patch requires a full index', self.run_check(layout))

    def test_git_index_headers_package(self):
        self.write(Path('sys-kernel/cix-headers/files/example.patch'),
                   self.git_diff({'a': 'a\n'}, {'a': 'changed\n'}))
        self.assertIn('Git index metadata', self.advisories(layout))

    def test_git_index_text_outside_headers(self):
        data = self.git_diff(
            {'a': 'index abcd..ef01\nindex 0123..4567 100644\n'},
            {'a': 'index abcd..ef01\nindex 89ab..cdef 100644\n'})
        data = ''.join(line for line in data.splitlines(keepends=True)
                       if not line.startswith('index '))
        preamble = 'Commit message\n\nindex deadbeef..0123abcd 100644\n\n---\n'
        trailer = '-- \nindex 0123..abcd 100644\n'
        self.write(PACKAGE / 'files/10000-shared.patch', preamble + data + trailer)
        self.manifest()
        self.assertEqual(self.advisories(layout), '')

    def test_git_tracking_and_failure_stderr(self):
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        subprocess.run(['git', '-C', str(self.root), 'add', str(self.doc)], check=True)
        self.assertEqual(tracked(self.root), {self.doc})
        outside = self.root / 'not-a-repository'
        outside.mkdir()
        # Prevent Git from finding the parent fixture's repository.
        result = subprocess.run(
            [sys.executable, str(Path(__file__).with_name('check-cix-patch-layout.py')),
             '--root', str(outside)],
            env={**os.environ, 'GIT_CEILING_DIRECTORIES': str(self.root), 'LC_ALL': 'C'},
            capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('fatal: not a git repository', result.stderr)

    def test_unconventional_directories_are_errors(self):
        for directory in ('6.18.62', 'unknown', '6.18.x/nested'):
            with self.subTest(directory=directory):
                self.patch(directory + '/10030-bad.patch', directory)
                self.manifest()
                self.assertIn('patch placement must be', self.run_check(layout))

    def test_missing_reference(self):
        self.edit_ebuild('10000-shared.patch', 'missing.patch')
        self.manifest()
        self.assertIn('missing FILESDIR input: files/missing.patch', self.run_check(layout))

    def test_patch_reference_requires_a_file(self):
        self.write(PACKAGE / 'files/misplaced.patch/nested', 'content')
        self.edit_ebuild('10000-shared.patch', 'misplaced.patch')
        self.manifest()
        self.assertIn('missing FILESDIR input: files/misplaced.patch', self.run_check(layout))

    def test_literal_filesdir_inputs_and_comments(self):
        self.edit_ebuild('\nPATCHES=', '''
# "${FILESDIR}"/unused.patch
doins "${FILESDIR}/README.md" # "${FILESDIR}"/unused.md
test -d "${FILESDIR}/6.18.x"
test -d "${FILESDIR}/${selected_directory}"
PATCHES=''')
        self.manifest()
        self.assertEqual(self.run_check(layout), '')
        self.edit_ebuild('/README.md', '/missing.md')
        self.manifest()
        self.assertIn('missing FILESDIR input: files/missing.md', self.run_check(layout))

    def test_wrong_kernel_line(self):
        self.edit_ebuild('6.18.x/10010-local.patch', '7.2.x/10010-local.patch')
        self.manifest()
        self.assertIn('expected patch for kernel line', self.run_check(layout))

    def test_duplicate_shared_is_advisory(self):
        self.patch('6.18.x/10020-copy.patch', 'shared')
        self.manifest()
        self.assertIn('byte-identical patches', self.advisories(layout))

    def test_shared_patch_may_have_one_consumer(self):
        self.edit_ebuild(' "${FILESDIR}"/10000-shared.patch', '')
        self.manifest()
        self.assertEqual(self.advisories(layout), '')

    def test_manifest_metadata(self):
        for old, new, diagnostic in (('BLAKE2B ', 'BLAKE2B f', 'expected BLAKE2B'),
                                     ('SHA512 ', 'SHA512 f', 'expected SHA512'),
                                     ('10000-shared.patch ', '10000-shared.patch 0', 'expected size')):
            with self.subTest(diagnostic=diagnostic):
                self.manifest()
                path = PACKAGE / 'Manifest'
                self.write(path, (self.root / path).read_text().replace(old, new))
                self.assertIn(diagnostic, self.run_check(layout))

    def test_missing_manifest_entry(self):
        self.write(PACKAGE / 'Manifest', '')
        errors = self.run_check(layout)
        self.assertIn('missing AUX entry for README.md', errors)
        self.assertIn('missing EBUILD entry for cix-sources-6.18.62.ebuild', errors)

    def test_stale_ebuild_manifest_hashes(self):
        self.edit_ebuild('K_GENPATCHES_VER="70"', 'K_GENPATCHES_VER="71"')
        errors = self.run_check(layout)
        self.assertIn('cix-sources-6.18.62.ebuild: expected BLAKE2B', errors)
        self.assertIn('cix-sources-6.18.62.ebuild: expected SHA512', errors)
        self.manifest()
        self.assertEqual(self.run_check(layout), '')

    def test_duplicate_and_missing_aux(self):
        path = PACKAGE / 'Manifest'
        text = (self.root / path).read_text()
        self.write(path, text + text)
        self.assertIn('duplicate AUX entry', self.run_check(layout))
        self.write(path, text.replace('10000-shared.patch', 'missing.patch'))
        self.assertIn('AUX file does not exist', self.run_check(layout))

    def test_dist_digest_metadata(self):
        path = PACKAGE / 'Manifest'
        text = (self.root / path).read_text()
        dist = f'DIST linux.tar.xz 100 BLAKE2B {"a" * 128} SHA512 {"b" * 128}\n'
        self.write(path, text + dist)
        self.assertEqual(self.run_check(layout), '')
        self.write(path, text + dist.replace('SHA512 ', 'SHA512 z'))
        self.assertIn('linux.tar.xz: invalid DIST SHA512', self.run_check(layout))

    def test_unapplied_patch_needs_only_manifest(self):
        self.patch('7.2.x/71140-retained.patch', 'retained')
        self.assertIn('missing AUX entry for 7.2.x/71140-retained.patch', self.run_check(layout))
        self.manifest()
        self.assertEqual(self.run_check(layout), '')
        self.assertEqual(self.run_check(markdown), '')

    def test_qualifier_without_surviving_older_consumer(self):
        ref = '6.18.x/10010-6.18.57-local.patch'
        self.patch(ref, 'new')
        self.edit_ebuild('6.18.x/10010-local.patch', ref)
        self.manifest()
        self.assertIn('redundant kernel-version qualifier', self.run_check(layout))

    def test_valid_current_package_and_link(self):
        self.append_doc('`linux-libc-dev_6.18.62-1_arm64.deb` [inventory](README.md)')
        self.assertEqual(self.run_check(markdown), '')

    def test_stale_kernel_list(self):
        self.append_doc('| Kernel | `6.18.54`, `7.2.15` | Maintained |')
        self.assertIn('expected maintained kernels', self.run_check(markdown))

    def test_wrong_patch_path(self):
        self.append_doc('`6.18.62/10010-local.patch`')
        self.assertIn('documented local patch path does not exist', self.run_check(markdown))

    def test_version_boundary(self):
        ref = '6.18.x/10010-6.18.63-local.patch'
        self.patch(ref, 'new')
        old = PACKAGE / 'cix-sources-6.18.62.ebuild'
        new = old.with_name('cix-sources-6.18.63-r1.ebuild')
        self.write(new, (self.root / old).read_text().replace('6.18.x/10010-local.patch', ref))
        self.manifest()
        self.assertEqual(self.run_check(layout), '')
        self.edit_ebuild('6.18.x/10010-local.patch', ref)
        self.manifest()
        self.assertIn('filename suggests applicability from 6.18.63', self.run_check(layout))

    def test_older_variant_after_boundary(self):
        ref = '6.18.x/10010-6.18.63-local.patch'
        self.patch(ref, 'new')
        old = PACKAGE / 'cix-sources-6.18.62.ebuild'
        contents = (self.root / old).read_text()
        self.write(old.with_name('cix-sources-6.18.63.ebuild'),
                   contents.replace('6.18.x/10010-local.patch', ref))
        self.write(old.with_name('cix-sources-6.18.64.ebuild'), contents)
        self.manifest()
        self.assertIn('older patch variant selected after boundary', self.run_check(layout))

    def test_patch_name_policy(self):
        for ref in ('30126a-acpi.patch', '0005-clk.patch', 'vendor-0005a-clk.patch',
                    'linux-rtc.patch', '74000-unallocated.patch', 'vendor-0005-00-clk.patch',
                    '6.18.x/10050-7.2.15-other.patch', '10050-6.18.62-other.patch'):
            with self.subTest(ref=ref):
                self.patch(ref, ref)
                self.manifest()
                self.assertIn(ref, self.run_check(layout))

    def test_vendor_slots_are_valid(self):
        for ref in ('6.18.x/vendor-0005-clk.patch', '6.18.x/vendor-0005-10-syscon.patch',
                    '6.18.x/vendor-00101-display.patch'):
            self.patch(ref, ref)
        self.edit_ebuild('IUSE=', 'eapply "${FILESDIR}"/6.18.x/vendor-0005-clk.patch\n'
                                'eapply "${FILESDIR}"/6.18.x/vendor-0005-10-syscon.patch\nIUSE=')
        self.manifest()
        self.assertEqual(self.run_check(layout), '')

    def test_duplicate_id_and_reversed_order(self):
        ref = '6.18.x/10000-unrelated.patch'
        self.patch(ref, 'other')
        self.edit_ebuild('6.18.x/10010-local.patch', ref)
        self.manifest()
        self.assertIn('duplicate logical patch ID', self.run_check(layout))
        self.edit_ebuild(ref, '6.18.x/10010-local.patch')
        self.edit_ebuild('"${FILESDIR}"/10000-shared.patch "${FILESDIR}"/6.18.x/10010-local.patch',
                         '"${FILESDIR}"/6.18.x/10010-local.patch "${FILESDIR}"/10000-shared.patch')
        self.manifest()
        self.assertIn('patch IDs must increase', self.run_check(layout))

    def test_experimental_guard(self):
        self.patch('7.2.x/10070-experimental-policy.patch', 'experimental')
        self.edit_ebuild('7.2.x/10010-local.patch', '7.2.x/10070-experimental-policy.patch', '7.2.15')
        self.manifest()
        self.assertIn('expected explicit use experimental', self.run_check(layout))
        self.edit_ebuild('\nPATCHES=', '\nif use experimental; then\nPATCHES=', '7.2.15')
        self.edit_ebuild(' )', ' )\nfi', '7.2.15')
        self.manifest()
        self.assertEqual(self.run_check(layout), '')
        self.edit_ebuild('IUSE="experimental', 'IUSE="', '7.2.15')
        self.manifest()
        self.assertIn('expected explicit use experimental', self.run_check(layout))

    def test_profile_guard(self):
        ref = '7.2.x/90050-arm64-cix-add-radxa-orion-board-profiles.patch'
        self.patch(ref, 'profile')
        self.edit_ebuild('7.2.x/10010-local.patch', ref, '7.2.15')
        self.edit_ebuild('\nPATCHES=', '\nif ! use radxa-menu; then\nPATCHES=', '7.2.15')
        self.edit_ebuild(' )', ' )\nfi', '7.2.15')
        self.manifest()
        self.assertIn('expected explicit use radxa-menu', self.run_check(layout))
        self.edit_ebuild('! use radxa-menu', 'use radxa-menu', '7.2.15')
        self.manifest()
        self.assertEqual(self.run_check(layout), '')

    def test_stale_package(self):
        self.append_doc('`linux-image-6.18.54-cix-o6-acpi-fw1.2-arm64_6.18.54-1_arm64.deb`')
        self.assertIn('stale/invalid package example', self.run_check(markdown))

    def test_invalid_package_revision(self):
        self.append_doc('`linux-libc-dev_6.18.62-2_arm64.deb`')
        self.assertIn('stale/invalid package example', self.run_check(markdown))

    def test_revised_package_documents_upstream_kernel(self):
        src = PACKAGE / 'cix-sources-6.18.62.ebuild'
        self.write(src.with_name('cix-sources-6.18.62-r1.ebuild'), (self.root / src).read_text())
        self.append_doc('| [Linux 6.18.62](https://example.org) | `cix-sources-6.18.62-r1` | '
                        '`6.18-70` base and extras | `linux-libc-dev_6.18.62-1_arm64.deb` |')
        self.assertEqual(self.run_check(markdown), '')
        self.append_doc('`linux-libc-dev_6.18.62-2_arm64.deb`')
        self.assertIn('stale/invalid package example', self.run_check(markdown))

    def test_stale_ebuild(self):
        self.append_doc('`cix-sources-6.18.54.ebuild`')
        self.assertIn('stale cix-sources', self.run_check(markdown))

    def test_kernel_and_genpatches(self):
        self.append_doc('| [Linux 6.18.62](https://example.org) | `cix-sources-6.18.62` | `6.18-69` base and extras | source |')
        self.assertIn('expected Gentoo genpatches 6.18-70', self.run_check(markdown))

    def test_genpatches_selection(self):
        self.append_doc('| [Linux 6.18.62](https://example.org) | `cix-sources-6.18.62` | `6.18-70` base, extras, experimental | source |')
        self.assertIn('expected Gentoo selections: base extras', self.run_check(markdown))

    def test_cix_pin(self):
        self.append_doc('https://github.com/cixtech/cix-linux-main/commit/' + 'b' * 40)
        self.assertIn('stale CIX source pin', self.run_check(markdown))

    def test_missing_documented_patch(self):
        self.append_doc('`99999-no-longer-here.patch`')
        self.assertIn('documented local patch does not exist', self.run_check(markdown))

    def test_patch_guide_distinguishes_same_named_backports(self):
        guide = self.doc.with_name('PATCHES.md')
        # A mention in README does not cover an omitted variant.
        self.write(guide, '`10000-shared.patch`\n| 6.18 | `6.18.x/10010-local.patch` |\n')
        self.assertIn('missing from inventory: 7.2.x/10010-local.patch', self.advisories(markdown))
        self.write(guide, '`10000-shared.patch`\n| 6.18 | `6.18.x/10010-local.patch` |\n'
                          '| 7.2 | `7.2.x/10010-local.patch` |\n')
        self.assertEqual(self.advisories(markdown), '')
        self.edit_ebuild('6.18.x/10010-local.patch', '7.2.x/10010-local.patch')
        self.assertIn('check kernel versions for 7.2.x/10010-local.patch: 6.18.62, 7.2.15', self.advisories(markdown))

    def test_local_links(self):
        for text in ('[broken](missing.md)', '[broken]: missing.md', '`sys-kernel/cix-sources/missing.py`'):
            with self.subTest(text=text):
                self.write(self.doc, '`10000-shared.patch` `10010-local.patch`\n' + text)
                self.assertIn('broken repository-local', self.run_check(markdown))

    def test_external_vendor_and_historical(self):
        self.append_doc('''`vendor:0058-external.patch` `1510_gentoo.patch`
[external](https://example.org/no-such-file.md)
`dev-vcs/pre-commit`
<!-- cix-check: historical start: old installation example -->
`cix-sources-6.18.54` `99999-old-local.patch`
[removed](missing.md)
<!-- cix-check: historical end -->''')
        self.assertEqual(self.run_check(markdown), '')

    def test_unclosed_history(self):
        self.append_doc('<!-- cix-check: historical start: example -->')
        self.assertIn('unclosed historical', self.run_check(markdown))

    def test_documentation_build_filter(self):
        manifest = str(PACKAGE / 'Manifest')
        self.assertFalse(changes.requires_build(['README.md']))
        self.assertFalse(changes.requires_build(['README.md', manifest], 'AUX README.md 1', 'AUX README.md 2'))
        self.assertTrue(changes.requires_build([manifest], 'AUX change.patch 1', 'AUX change.patch 2'))
        self.assertTrue(changes.requires_build(['.github/scripts/check-cix-patch-layout.py']))
        self.assertTrue(changes.requires_build(['sys-kernel/cix-sources/cix-sources-7.2.15.ebuild']))

    def test_incremental_build_needs_exclusive_inputs(self):
        ebuilds = {'6.18': PACKAGE / 'cix-sources-6.18.62.ebuild',
                   '7.2': PACKAGE / 'cix-sources-7.2.15.ebuild'}
        patch = '6.18.x/10010-local.patch'
        paths = [PACKAGE / 'files' / patch, PACKAGE / 'Manifest', self.doc]
        before = f'AUX {patch} 1'
        after = f'AUX {patch} 2'

        def select(files, manifest=after):
            return changes.private_line(list(map(str, files)), before, manifest, ebuilds, self.root)

        self.assertEqual(select(paths), '6.18')
        self.assertEqual(select(paths + [ebuilds['6.18']], after + '\nEBUILD cix-sources-6.18.62.ebuild 2'), '6.18')
        for other in (ebuilds['7.2'], PACKAGE / 'files/10000-shared.patch',
                      PACKAGE / 'files/6.18.x/removed.patch', '.github/Makefile'):
            self.assertFalse(select(paths + [other]))
        for row in ('DIST linux.tar.xz 2', 'AUX 10000-shared.patch 2', 'MISC mystery 2'):
            self.assertFalse(select(paths, after + '\n' + row))
        self.edit_ebuild('7.2.x/10010-local.patch', patch, v='7.2.15')
        self.assertFalse(select(paths))


if __name__ == '__main__':
    unittest.main()
