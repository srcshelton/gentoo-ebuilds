#!/usr/bin/env python3
"""Exercise snapshot creation on disposable Git histories only."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).with_name('promote-cix-release.py')


class Promotion(unittest.TestCase):
    def test_release(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage = root/'integration'
            def git(*args, cwd=root):
                return subprocess.check_output(['git', *args], cwd=cwd, text=True).strip()
            def write(path, value='1'):
                file = root/path
                file.parent.mkdir(exist_ok=True, parents=True)
                file.write_text(value)
            def commit():
                git('add', '.github', 'sys-kernel', 'local')
                git('commit', '-qm', 'fixture')
                return git('rev-parse', 'HEAD')
            git('init', '-q', '-b', 'master')
            git('config', 'user.name', 'Fixture')
            git('config', 'user.email', 'fixture@example.org')
            git('config', 'commit.gpgsign', 'false')
            for file in ('.gitignore', 'Makefile', 'dependabot.yml', 'workflows/cix-kernel-debs.yml',
                         'workflows/cix-headers.yml', 'workflows/cix-external-inputs.yml',
                         'workflows/cix-source-version-check.yml'):
                write('.github/'+file)
            for package in ('cix-sources', 'cix-headers'):
                for file in ('Manifest', 'current.ebuild'):
                    write('sys-kernel/'+package+'/'+file)
            write('local/bin/preserve')
            obsolete = 'sys-kernel/cix-sources/old.ebuild'
            write(obsolete)
            base = commit()
            git('switch', '-qc', 'development')
            (root/obsolete).unlink()
            write('.github/AGENTS.md')
            write('.github/scripts/O6_BOOT_CHECKS.md')
            write('local/bin/other')
            write('sys-kernel/cix-headers/new.ebuild')
            write('sys-kernel/cix-sources/Manifest','2')
            dev = commit()
            git('worktree','add','-q','--detach',str(stage),base)
            script = TOOL.read_text().replace("INITIAL = '99d13eb8eea460bbceb5ea87fd14999d80192a9a'",f"INITIAL = '{base}'")
            def run(source, parent, *args, ok=True):
                result = subprocess.run([sys.executable,'-c',script,source,parent,*args],
                                        text=True,capture_output=True,cwd=stage)
                self.assertEqual(result.returncode == 0, ok, result.stderr)
                return result.stdout + result.stderr
            self.assertIn('D '+obsolete, run(dev,base))
            self.assertFalse(git('status','--porcelain',cwd=stage))
            (stage/'dirty').touch()
            self.assertIn('clean the integration',run(dev,base,ok=False))
            (stage/'dirty').unlink()
            run(dev,base,'--commit','Release')
            one = git('rev-parse','HEAD',cwd=stage)
            self.assertEqual(git('show','-s','--format=%P',one), base)
            self.assertIn('already present',run(dev,one))
            for name in (obsolete,'.github/AGENTS.md','.github/scripts/O6_BOOT_CHECKS.md','local/bin/other'):
                self.assertFalse((stage/name).exists())
            self.assertTrue((stage/'local/bin/preserve').exists())
            (root/'sys-kernel/cix-headers/new.ebuild').unlink()
            dev2 = commit()
            (stage/'overlay').touch()
            git('add','overlay',cwd=stage)
            git('commit','-qm','independent overlay',cwd=stage)
            run(dev2,git('rev-parse','HEAD',cwd=stage),'--commit','Release two')
            self.assertFalse((stage/'sys-kernel/cix-headers/new.ebuild').exists())
            self.assertTrue((stage/'overlay').exists())
            (stage/'.github/Makefile').write_text('independent')
            git('commit','-qam','independent',cwd=stage)
            self.assertIn('independent master',run(dev,git('rev-parse','HEAD',cwd=stage),ok=False))


if __name__ == '__main__':
    unittest.main()
