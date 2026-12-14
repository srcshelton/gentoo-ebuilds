#!/usr/bin/env python3
"""Check CIX ebuild inputs, patch selections and Manifest bytes."""
import argparse
import hashlib
import re
from pathlib import Path
from cix_repo import PACKAGE, Repository, version


GIT_INDEX_HEADER = re.compile(rb'index ([0-9a-fA-F]{4,64})\.\.([0-9a-fA-F]{4,64})(?: [0-7]{6})?')
MAIL_COMMIT = re.compile(rb'From (?!0{40} )[a-f0-9]{40} Mon Sep 17 00:00:00 2001\r?\n')
GIT_EXTENDED_HEADERS = (
    b'old mode ', b'new mode ', b'deleted file mode ', b'new file mode ',
    b'copy from ', b'copy to ', b'rename from ', b'rename to ',
    b'similarity index ', b'dissimilarity index ',
)
SERIES_DIR = re.compile(r'(\d+\.\d+)\.x')
PROFILE_PATCHES = (
    (re.compile(r'100(?:50|70)-experimental-'), 'experimental'),
    (re.compile(r'90050-arm64-cix-add-radxa-orion-board-profiles\.patch$'), 'radxa-menu'),
)
MANIFEST_DIRS = {'AUX': PACKAGE / 'files', 'EBUILD': PACKAGE, 'MISC': PACKAGE}
MANIFEST_HASHES = {'BLAKE2B': 'blake2b', 'SHA512': 'sha512'}


# Ordinary IDs are five digits. The 74000-79999 band is not allocated yet.
# Vendor IDs are a separate namespace: preserve the vendor-relative spelling
# (including leading zeroes), with optional numeric insertion slots.
PATCH_NAME = re.compile(
    r'(?:(?P<local>[1-9][0-9]{4})|'
    r'vendor-(?P<vendor>[0-9]{4,5})(?:-(?P<slot>[0-9]{2}))?)'
    r'(?:-(?P<boundary>[0-9]+\.[0-9]+\.[0-9]+))?'
    r'-(?P<description>[A-Za-z][A-Za-z0-9_.+-]*)\.patch\Z'
)
ORDERED_ARRAY = re.compile(r'^\s*(?:local\s+(?:-a\s+)?)?(PATCHES|CIX_CORE_PATCHES|post_vendor_patches)\s*=\(')


def patch_key(match):
    """Stable logical ID; vendor-relative positions have their own namespace."""
    if match['local']:
        return ('local', int(match['local']))
    return ('vendor', match['vendor'], match['slot'] or '')


def profile_variant(match):
    # The existing core array substitutions are mutually exclusive. Do not
    # generalise arbitrary USE conditions into proof of mutual exclusion.
    return (match['local'] in ('10050', '10070')
            and match['description'].startswith('experimental-'))


def description(match):
    value = match['description']
    return value.removeprefix('experimental-') if profile_variant(match) else value


def check_patch_names(repo, aux):
    names = {}
    for ref, path in sorted(aux.items()):
        if ref.suffix != '.patch':
            continue
        match = PATCH_NAME.fullmatch(ref.name)
        if not match:
            repo.fail(path, 1, 'patch filename must be NNNNN[-version]-description.patch '
                      'or vendor-NNNN[N][-NN][-version]-description.patch; no alphabetic numeric suffixes')
            continue
        if match['local'] and 74000 <= int(match['local']) <= 79999:
            repo.fail(path, 1, 'patch number is in the unallocated 74000-79999 range')
        if match['slot'] == '00':
            repo.fail(path, 1, 'vendor insertion slot must be 01-99')
        series = SERIES_DIR.fullmatch(ref.parts[0]) if len(ref.parts) == 2 else None
        if len(ref.parts) != 1 and not series:
            repo.fail(path, 1, 'patch placement must be files/ or files/<major>.<minor>.x/')
        if match['boundary'] and (not series or version(match['boundary'])[:2] != version(series[1])):
            repo.fail(path, 1, 'kernel-version qualifier must match its series directory')
        names[str(ref)] = match

    # The same ordinary number must retain a common description across series.
    # Use a subsystem-level description if implementation names differ.
    labels = {}
    for ref, match in names.items():
        if match['local']:
            labels.setdefault(patch_key(match), {}).setdefault(description(match), []).append(ref)
    for key, alternatives in labels.items():
        if len(alternatives) > 1:
            repo.fail(PACKAGE / 'files' / next(iter(alternatives.values()))[0], 1,
                      f'inconsistent descriptions for logical ID {key[1]}: ' + '; '.join(sorted(alternatives)))

    by_ebuild = {}
    consumers = {}
    for path, line_no, ref, _ in repo.references:
        if ref not in names:
            continue
        by_ebuild.setdefault(path, []).append((line_no, ref))
        v, line, _ = repo.ebuilds[path]
        consumers.setdefault(ref, set()).add((line, version(v.partition('-r')[0])))

    for path, refs in by_ebuild.items():
        # Same number is legal across versions, or for the two explicit
        # experimental substitutions. It must not identify two co-applied patches.
        seen = {}
        for line_no, ref in refs:
            match = names[ref]
            key = patch_key(match)
            for other in seen.get(key, ()):
                if other == ref:
                    continue
                previous = names[other]
                if (profile_variant(match) != profile_variant(previous)
                        and description(match) == description(previous)
                        and match['boundary'] == previous['boundary']):
                    continue
                repo.fail(path, line_no, f'duplicate logical patch ID: {other}, {ref}')
            seen.setdefault(key, set()).add(ref)
            if match['boundary']:
                v = repo.ebuilds[path][0].partition('-r')[0]
                if version(v) < version(match['boundary']):
                    repo.fail(path, line_no, f'{ref}: filename suggests applicability from {match["boundary"]}')

        # These arrays are separate application phases. Vendor archive case
        # arms are deliberately not numerically sorted; their dependencies and
        # original vendor order remain authoritative.
        array = None
        previous = None
        array_refs = {}
        for line_no, ref in refs:
            array_refs.setdefault(line_no, []).append(ref)
        for line_no, line in enumerate(repo.read(path).splitlines(), 1):
            line = re.split(r'(?:^|\s)#', line, maxsplit=1)[0]
            start = ORDERED_ARRAY.match(line)
            if start:
                array, previous = start[1], None
            if array:
                for ref in array_refs.get(line_no, ()):
                    match = names[ref]
                    if not match['local']:
                        repo.fail(path, line_no, f'{array}: vendor-relative patch in ordinary array: {ref}')
                        continue
                    number = int(match['local'])
                    if previous and number <= previous[0]:
                        repo.fail(path, line_no, f'{array}: patch IDs must increase: {previous[1]}, {ref}')
                    previous = (number, ref)
                # The maintained ebuild arrays contain literal patch paths.
                if re.search(r'\)\s*$', line):
                    array, previous = None, None

    # A point-version suffix exists only to select a newer alternative while
    # a genuinely older consumer in that same series remains supported.
    for ref, match in names.items():
        if not match['boundary']:
            continue
        if not consumers.get(ref):
            repo.fail(PACKAGE / 'files' / ref, 1, 'version-qualified patch has no retained consumer')
        boundary = version(match['boundary'])
        series = '.'.join(match['boundary'].split('.')[:2])
        older_variants = [
            other for other, previous in names.items()
            if other != ref and patch_key(previous) == patch_key(match)
            and description(previous) == description(match)
            and profile_variant(previous) == profile_variant(match)
            and (not previous['boundary'] or version(previous['boundary']) < boundary)
        ]
        if not any(line == series and v < boundary for other in older_variants
                   for line, v in consumers.get(other, ())):
            repo.fail(PACKAGE / 'files' / ref, 1,
                      'redundant kernel-version qualifier: no retained older consumer of another variant')
        for other in older_variants:
            if any(line == series and v >= boundary for line, v in consumers.get(other, ())):
                repo.fail(PACKAGE / 'files' / other, 1,
                          f'older patch variant selected after boundary {match["boundary"]}: {ref}')


def check_git_index_headers(repo, path, data):
    # Intact third-party mail patches normally include their Git object IDs.
    # This is a hint for the advisory only. Binary patches always need full IDs.
    mail = MAIL_COMMIT.match(data)
    in_header = False
    for number, line in enumerate(data.splitlines(), 1):
        if line.startswith(b'diff --git '):
            in_header = True
            index = None
        elif in_header:
            match = GIT_INDEX_HEADER.fullmatch(line)
            if match:
                index = match.groups()
                index_line = number
            elif not line.startswith(GIT_EXTENDED_HEADERS):
                in_header = False
                if line == b'GIT binary patch':
                    if not index or len(index[0]) != len(index[1]) or len(index[0]) not in (40, 64):
                        repo.fail(path, number, 'Git binary patch requires a full index header')
                elif line.startswith(b'--- ') and index and not mail:
                    repo.advise(path, index_line, 'Git index metadata in patch header')


def check_manifest(repo, expected):
    manifest = PACKAGE / 'Manifest'
    if not (repo.root / manifest).is_file():
        repo.fail(manifest, 1, 'missing Manifest')
        return
    entries = set()
    for number, row in enumerate(repo.read(manifest).splitlines(), 1):
        words = row.split()
        if not words:
            continue
        kind = words[0]
        if (kind not in MANIFEST_DIRS and kind != 'DIST') or len(words) < 5 or len(words) % 2 != 1:
            repo.fail(manifest, number, 'malformed Manifest entry')
            continue
        _, ref, size, *hash_fields = words
        key = (kind, ref)
        if key in entries:
            repo.fail(manifest, number, f'duplicate {kind} entry: {ref}')
        entries.add(key)
        sums = dict(zip(hash_fields[::2], hash_fields[1::2]))
        if len(sums) != len(hash_fields) // 2:
            repo.fail(manifest, number, f'{ref}: duplicate hash algorithm')

        if kind == 'DIST':
            if not size.isdecimal():
                repo.fail(manifest, number, f'{ref}: invalid DIST size')
            for digest, algorithm in MANIFEST_HASHES.items():
                length = hashlib.new(algorithm).digest_size * 2
                if not re.fullmatch(rf'[0-9a-f]{{{length}}}', sums.get(digest, '')):
                    repo.fail(manifest, number, f'{ref}: invalid DIST {digest}')
            continue

        path = MANIFEST_DIRS[kind] / ref
        if path not in repo.paths or not (repo.root / path).is_file():
            repo.fail(manifest, number, f'{kind} file does not exist: {ref}')
            continue
        data = (repo.root / path).read_bytes()
        if size != str(len(data)):
            repo.fail(manifest, number, f'{ref}: expected size {len(data)}')
        for digest, algorithm in MANIFEST_HASHES.items():
            actual = hashlib.new(algorithm, data).hexdigest()
            if sums.get(digest) != actual:
                repo.fail(manifest, number, f'{ref}: expected {digest} {actual}')

    for kind, ref in sorted(expected - entries):
        repo.fail(manifest, 1, f'missing {kind} entry for {ref}')


def check(repo):
    files = MANIFEST_DIRS['AUX']
    aux = {p.relative_to(files): p for p in repo.paths if p.is_relative_to(files)}
    directories = {parent for p in aux for parent in p.parents}
    expected = {('AUX', str(ref)) for ref in aux}
    expected.update(('EBUILD', p.name) for p in repo.paths
                    if p.parent == PACKAGE and p.suffix == '.ebuild')
    check_manifest(repo, expected)
    check_patch_names(repo, aux)
    for path in sorted(repo.paths):
        if path.is_relative_to('sys-kernel/cix-headers/files') and path.suffix == '.patch':
            check_git_index_headers(repo, path, (repo.root / path).read_bytes())

    for path, number, ref, guards in repo.references:
        v, line, values = repo.ebuilds[path]
        relative = Path(ref)
        is_patch = relative.suffix == '.patch'
        present_file = relative in aux and (repo.root / files / relative).is_file()
        present_dir = not is_patch and relative in directories and (repo.root / files / relative).is_dir()
        if not (present_file or present_dir):
            repo.fail(path, number, f'missing FILESDIR input: files/{ref}')
            continue
        if not is_patch:
            continue
        series = SERIES_DIR.fullmatch(relative.parts[0])
        if series and series[1] != line:
            repo.fail(path, number, f'expected patch for kernel line {line}.x: {ref}')
        for pattern, flag in PROFILE_PATCHES:
            if pattern.match(relative.name) and (
                not re.search(r'\buse\s+' + flag + r'\b', guards)
                or re.search(r'!\s*use\s+' + flag + r'\b', guards)
                or flag not in {item.lstrip('+-') for item in values['IUSE'].split()}
            ):
                repo.fail(path, number, f'{ref}: expected explicit use {flag} selection and IUSE')

    hashes = {}
    for ref, path in sorted(aux.items()):
        if path.suffix != '.patch' or not (repo.root / path).is_file():
            continue
        data = (repo.root / path).read_bytes()
        check_git_index_headers(repo, path, data)
        hashes.setdefault(hashlib.sha256(data).digest(), []).append(str(ref))
    for copies in hashes.values():
        if len(copies) > 1:
            repo.advise(files / copies[0], 1, 'byte-identical patches: ' + ', '.join(copies))
    return repo.errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('.'))
    args = parser.parse_args()
    repo = Repository(args.root)
    errors = check(repo)
    for advisory in repo.advisories:
        print(advisory)
    print('\n'.join(errors) if errors else 'CIX patch layout: OK')
    return bool(errors)


if __name__ == '__main__':
    raise SystemExit(main())
