#!/usr/bin/env python3
"""Prepare a local, single-parent CIX snapshot in a clean detached worktree.

Run from a separate `git worktree add --detach PATH MASTER_SHA` checkout,
using this script from the development tree. Review the dry run first.
No fetch, tag, push or release takes place here.
"""
import argparse
from pathlib import Path
import re
import subprocess

ROOTS = ('.github', 'sys-kernel/cix-sources', 'sys-kernel/cix-headers')
INITIAL = '99d13eb8eea460bbceb5ea87fd14999d80192a9a'
TRAILER = 'CIX-Development-Commit'
EXCLUDE = {'AGENTS.md', 'O6_BOOT_CHECKS.md'}


def git(*args):
    return subprocess.check_output(['git', *args]).decode().strip()


def commit_id(value):
    if not re.fullmatch('[0-9a-f]{40}', value) or git('rev-parse', '--verify', value+'^{commit}') != value:
        raise SystemExit('Expected an exact commit ID')
    return value


def contents(commit, *, filter_dev=False):
    files = {}
    for record in git('ls-tree', '-rz', commit, '--', *ROOTS).split('\0'):
        if record:
            attrs, path = record.split('\t', 1)
            if not filter_dev or Path(path).name not in EXCLUDE:
                files[path] = attrs
    return files


def baseline(master):
    previous = git('log', '--first-parent', '-1', '--grep=^'+TRAILER+': ',
                   '--format=%H', master)
    if previous:
        source = commit_id(git('show', '-s', '--format=%(trailers:key='+TRAILER+',valueonly)', previous))
        return contents(source, filter_dev=True)
    git('merge-base', '--is-ancestor', INITIAL, master)
    return contents(INITIAL)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('development', type=commit_id)
    parser.add_argument('master', type=commit_id)
    parser.add_argument('--commit', metavar='SUBJECT', help='stage and commit, default is a dry run')
    args = parser.parse_args()
    if (git('rev-parse', 'HEAD') != args.master or git('branch', '--show-current')
            or git('rev-parse', '--show-prefix')
            or git('rev-parse', '--absolute-git-dir') == git('rev-parse', '--path-format=absolute', '--git-common-dir')):
        parser.error('run at the exact master base in a separate, detached worktree')
    if git('status', '--porcelain', '--untracked-files=all') or git('ls-files', '-oi', '--exclude-standard', '--', *ROOTS):
        parser.error('clean the integration worktree before promotion')
    old = contents(args.master)
    if old != baseline(args.master):
        parser.error('independent master changes in snapshot paths require review')
    new = contents(args.development, filter_dev=True)
    for root in ROOTS[1:]:
        if root+'/Manifest' not in new or not any(x.startswith(root+'/') and x.endswith('.ebuild') for x in new):
            parser.error('incomplete package '+root)
    for path in ('.github/.gitignore', '.github/dependabot.yml', '.github/Makefile',
                 '.github/workflows/cix-kernel-debs.yml', '.github/workflows/cix-headers.yml',
                 '.github/workflows/cix-external-inputs.yml', '.github/workflows/cix-source-version-check.yml'):
        if path not in new:
            parser.error('missing infrastructure '+path)
    if old == new:
        print('Snapshot already present')
        return
    for name in sorted(old.keys() | new.keys()):
        if old.get(name) != new.get(name):
            print('D' if name not in new else 'A' if name not in old else 'M', name)
    if args.commit is None:
        return
    if not args.commit.strip() or len(args.commit.splitlines()) != 1 or TRAILER in args.commit:
        parser.error('supply one commit subject')
    excluded = sorted(contents(args.development).keys() - new.keys())
    git('restore', '--source='+args.development, '--staged', '--worktree', '--', *ROOTS,
        *(':(exclude,literal)'+path for path in excluded))
    previously_tracked = sorted(old.keys() & set(excluded))
    if previously_tracked:
        git('rm', '-q', '--', *previously_tracked)
    tree = git('write-tree')
    paths = set(git('diff', '--cached', '--no-renames', '--name-only', '-z', args.master).rstrip('\0').split('\0'))
    expected = {p for p in old.keys() | new.keys() if old.get(p) != new.get(p)}
    if paths != expected or contents(tree) != new or git('diff', '--name-only'):
        parser.error('staged changes differ from release snapshot')
    git('commit', '-m', args.commit, '-m', f'{TRAILER}: {args.development}')
    if (git('show', '-s', '--format=%P', 'HEAD') != args.master or
            git('rev-parse', 'HEAD^{tree}') != tree or git('status', '--porcelain')):
        parser.error('commit verification failed')
    print(git('rev-parse', 'HEAD'))


if __name__ == '__main__':
    main()
