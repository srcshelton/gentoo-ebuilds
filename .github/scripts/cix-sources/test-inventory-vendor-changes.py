#!/usr/bin/env python3
"""Small parser/identity tests; no network, kernel source tree or builds."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
import sys
sys.dont_write_bytecode = True

spec = importlib.util.spec_from_file_location('inventory', Path(__file__).with_name('inventory-vendor-changes.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def dispatcher(body):
    return ('cix_apply_patch() {\n\t\tlocal pf=$1\n\n\t\tcase "${pf##*/}" in\n'
            + body + '\n\t\tesac\n\n\t\teapply "${pf}" || die\n\t}\n')


class InventoryTests(unittest.TestCase):
    def test_case_policy_preserves_reason_and_multiple_patterns(self):
        text = dispatcher('''\t\t\told.patch|\\
\t\t\tother.patch)
                # Preserve ownership.
                eapply "${FILESDIR}"/7.2.x/audited.patch || die
                return
                ;;
\t\t\tunsafe*.patch)
                # Quarantined.
                return
                ;;
''')
        arms = m.policy(text)
        self.assertEqual(m.disposition('other.patch', arms)['replacements'], ['7.2.x/audited.patch'])
        self.assertEqual(m.disposition('unsafe1.patch', arms)['action'], 'excluded')
        self.assertEqual(m.disposition('new.patch', arms)['action'], 'applied-vendor')
        self.assertEqual(arms[0]['reason'], 'Preserve ownership.')

    def test_commented_out_replacement_is_excluded(self):
        text = dispatcher('a.patch)\n# eapply "${FILESDIR}"/unused.patch || die\nreturn\n;;')
        self.assertEqual(m.disposition('a.patch', m.policy(text))['action'], 'excluded')

    def test_vendor_patch_and_overlays_keep_execution_order(self):
        text = dispatcher('''a.patch)
                eapply "${FILESDIR}"/before.patch || die
                eapply "${pf}" || die
                eapply "${FILESDIR}"/after.patch || die
                return
                ;;
''')
        result = m.disposition('a.patch', m.policy(text))
        self.assertEqual(result['action'], 'applied-vendor-with-overlay')
        self.assertEqual(result['vendor_index'], 1)
        self.assertEqual(result['supplements'], ['before.patch', 'after.patch'])
        self.assertEqual(result['replacements'], [])

    def test_unrecognised_nonreturning_arm_fails(self):
        text = dispatcher('a.patch)\n# return\neapply "${FILESDIR}"/a.patch || die\n;;')
        with self.assertRaisesRegex(ValueError, 'must end with return'):
            m.policy(text)

    def test_snapshot_ignores_nested_patch_outside_dispatch_glob(self):
        with tempfile.TemporaryDirectory() as scratch:
            repo = Path(scratch)
            m.git(repo, 'init', '-q')
            series = repo / 'patches-7.3'
            (series / 'nested').mkdir(parents=True)
            (series / 'only.patch').write_bytes(b'top-level patch')
            (series / 'nested' / 'only.patch').write_bytes(b'unconsumed patch')
            m.git(repo, 'add', 'patches-7.3')
            m.git(repo, '-c', 'user.name=Inventory', '-c', 'user.email=inventory@example.invalid',
                  'commit', '-qm', 'Fixture')
            files = m.snapshot(repo, 'HEAD', 'patches-7.3', {})
            self.assertEqual(set(files), {'only.patch'})
            self.assertEqual(files['only.patch']['sha256'], m.sha(b'top-level patch'))

    def test_current_policies_match_isolated_shell_dispatch(self):
        # Execute only the reviewed literal dispatcher, with eapply stubbed to print.
        # This validates parsing against bash without sourcing any whole ebuild.
        repo = Path(__file__).resolve().parents[3]
        for path in sorted((repo / 'sys-kernel/cix-sources').glob('*.ebuild')):
            text = path.read_text()
            arms = m.policy(text)
            body = 'cix_apply_patch() {' + text.split('cix_apply_patch() {', 1)[1].split('\n\tfor pf', 1)[0]
            command = 'FILESDIR=/files\neapply() { printf "%s\\n" "$@"; }\ndie() { exit 1; }\n' + body
            test_name = 'inventory-default-vendor.patch'
            self.assertEqual(m.disposition(test_name, arms)['action'], 'applied-vendor')
            self.assertEqual(subprocess.check_output(['bash', '-c', command + '\ncix_apply_patch "$1"',
                                                      '--', test_name], text=True).splitlines(), [test_name])
            for arm in arms:
                for pattern in arm['patterns']:
                    self.assertNotIn('*', pattern)
                    actual = subprocess.check_output(['bash', '-c', command + '\ncix_apply_patch "$1"',
                                                      '--', pattern], text=True).splitlines()
                    overlays = arm.get('supplements', arm['replacements'])
                    expected = ['/files/' + patch for patch in overlays]
                    if arm['action'] in ('applied-vendor', 'applied-vendor-with-overlay'):
                        expected.insert(arm.get('vendor_index', 0), pattern)
                    self.assertEqual(actual, expected, str(path) + ':' + pattern)


if __name__ == '__main__':
    unittest.main()
