#!/usr/bin/env python3
"""Skip documentation-only builds and identify changes private to one kernel line."""
import argparse
import subprocess
from pathlib import Path
from cix_repo import PACKAGE, REFERENCE, release_ebuilds


def requires_build(paths, before_manifest='', after_manifest=''):
    for path in paths:
        if path.lower().endswith('.md'):
            continue
        if path == str(PACKAGE / 'Manifest'):
            def non_docs(text):
                return [row for row in text.splitlines() if not (
                    row.startswith('AUX ') and row.split()[1].lower().endswith('.md'))]
            if non_docs(before_manifest) == non_docs(after_manifest):
                continue
        return True
    return False


def private_line(paths, before, after, ebuilds, root=Path(".")):
    """Narrow only when every changed build input has one proven consumer."""
    files = {Path(path) for path in paths if not path.lower().endswith('.md')}
    files.discard(PACKAGE / 'Manifest')
    if not files:
        return ''
    # Never infer ownership from a directory name alone. The layout check
    # enforces literal patch references and verifies the Manifest separately.
    owners = {}
    for line, ebuild in ebuilds.items():
        owners[ebuild] = {line}
        for ref in REFERENCE.findall((root / ebuild).read_text()):
            if ref.endswith('.patch'):
                owners.setdefault(PACKAGE / 'files' / ref, set()).add(line)
    lines = set()
    for path in files:
        if len(owners.get(path, ())) != 1:
            return ''
        line, = owners[path]
        if path.suffix == '.patch' and path.parent != PACKAGE / 'files' / f'{line}.x':
            return ''
        lines.add(line)
    for row in set(before.splitlines()) ^ set(after.splitlines()):
        fields = row.split()
        if len(fields) < 2 or fields[0] not in ('AUX', 'EBUILD'):
            return ''
        if fields[0] == 'AUX' and fields[1].lower().endswith('.md'):
            continue
        directory = PACKAGE / 'files' if fields[0] == 'AUX' else PACKAGE
        if directory / fields[1] not in files:
            return ''
    return lines.pop() if len(lines) == 1 else ''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='')
    parser.add_argument('--github-output', type=Path, required=True)
    args = parser.parse_args()
    def git(*arguments):
        return subprocess.check_output(['git', *arguments], text=True)
    # Dispatch, new branches, or unavailable base: preserve full qualification.
    required = True
    line = ''
    if args.base and set(args.base) != {'0'}:
        try:
            paths = [p for p in git('diff', '--no-renames', '--name-only', '-z', args.base, 'HEAD').split('\0') if p]
            manifest = str(PACKAGE / 'Manifest')
            before = git('show', f'{args.base}:{manifest}')
            after = Path(manifest).read_text()
            required = requires_build(paths, before, after)
            if required:
                ebuilds = {k: v[1] for k, v in release_ebuilds(PACKAGE).items()}
                line = private_line(paths, before, after, ebuilds)
        except subprocess.CalledProcessError:
            pass
    with args.github_output.open('a') as output:
        output.write(f'only_line={line}\n')
        output.write(f'build_required={str(required).lower()}\n')


if __name__ == '__main__':
    main()
