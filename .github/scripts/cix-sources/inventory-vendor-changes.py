#!/usr/bin/env python3
"""Inventory explicit vendor Git snapshots without applying patches or executing ebuilds.

Output is structural evidence, never a semantic equivalence or compatibility verdict.
Requires Python 3 standard library and Git. Does not fetch or change either repository.
The default vendor endpoints reproduce the October 2026 audit. Pass --latest
explicitly to extend that comparison to a later vendor commit.
"""
import argparse
import fnmatch
import hashlib
import json
from pathlib import Path
import re
import subprocess

BASE = 'bc078a383042a6c14b05c56e12390e422f893088'
LATEST = '81586ff147a415e2108f2d5059c3b65ff4ed00af'
PRE = 'c50170aae637b6eddb6213487d4f615a3f1d5f04'
MIGRATION = '520a35aaafd8e31d45fee212728dbfd9fe9056c4'


def git(repo, *args, data=None):
    return subprocess.run(['git', '--no-replace-objects', '-C', str(repo), *args], input=data,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          check=True).stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def write_jsonl(path, rows):
    path.write_text(''.join(json.dumps(r, sort_keys=True) + '\n' for r in rows))


def policy(text):
    """Parse the literal vendor dispatcher without evaluating shell code."""
    match = re.search(
        r'^[ \t]*cix_apply_patch\(\) \{\n[ \t]*local pf=\$1\n\s*case "\$\{pf##\*/\}" in\n'
        r'(.*?)^\t\tesac\n\s*eapply "\$\{pf\}" \|\| die\n[ \t]*\}',
        text, re.M | re.S,
    )
    if not match:
        raise ValueError('unrecognised cix_apply_patch dispatcher')

    vendor_apply = 'eapply "${pf}" || die'
    arms = []
    for arm in match[1].split(';;'):
        if not arm.strip():
            continue
        label, delimiter, body = arm.partition(')\n')
        label = re.sub(r'\\\n[ \t]*', '', label.strip())
        patterns = label.split('|')
        if not delimiter or any(not re.fullmatch(r'[a-zA-Z0-9_.+*?-]+\.patch', p) for p in patterns):
            raise ValueError('unrecognised cix_apply_patch pattern: ' + label)
        replacements, comments, commands = [], [], []
        for line in body.splitlines():
            line = line.strip()
            if line.startswith('#'):
                comments.append(line[1:].strip())
            elif line:
                commands.append(line)
        if not commands or commands[-1] != 'return':
            raise ValueError('cix_apply_patch arm must end with return: ' + label)
        vendor_index = None
        for command in commands[:-1]:
            if command == vendor_apply and vendor_index is None:
                vendor_index = len(replacements)
                continue
            replacement = re.fullmatch(r'eapply "\$\{FILESDIR\}"/([a-zA-Z0-9_./+-]+\.patch) \|\| die', command)
            if not replacement:
                raise ValueError('unrecognised cix_apply_patch command: ' + command)
            replacements.append(replacement[1])
        action = 'substituted' if replacements else 'excluded'
        entry = {'patterns': patterns, 'action': action, 'replacements': replacements,
                 'reason': ' '.join(comments)}
        if vendor_index is not None:
            entry.update(action='applied-vendor', replacements=[])
            if replacements:
                entry.update(action='applied-vendor-with-overlay', supplements=replacements,
                             vendor_index=vendor_index)
        arms.append(entry)
    return arms


def disposition(name, arms):
    for arm in arms:
        if any(fnmatch.fnmatchcase(name, p) for p in arm['patterns']):
            return {k: v for k, v in arm.items() if k != 'patterns'}
    return {'action': 'applied-vendor', 'replacements': [], 'reason': 'default eapply branch'}


def batch_blobs(repo, object_ids):
    ids = sorted(set(object_ids))
    raw = git(repo, 'cat-file', '--batch', data=('\n'.join(ids) + '\n').encode())
    blobs, pos = {}, 0
    for oid in ids:
        end = raw.index(b'\n', pos)
        header = raw[pos:end].split()
        if len(header) != 3 or header[1] != b'blob':
            raise ValueError('expected blob: ' + oid)
        size = int(header[2])
        blobs[oid] = raw[end + 1:end + 1 + size]
        pos = end + size + 2
    return blobs


def snapshot(repo, rev, directory, blob_cache):
    # The ebuild dispatches only the immediate *.patch glob in this directory.
    tree = git(repo, 'ls-tree', '-z', rev, '--', directory + '/').decode().split('\0')
    entries = [line.split('\t', 1) for line in tree if line.endswith('.patch')]
    missing = [meta.split()[2] for meta, _ in entries if meta.split()[2] not in blob_cache]
    if missing:
        blob_cache.update(batch_blobs(repo, missing))
    result = {}
    for meta, path in entries:
        oid = meta.split()[2]
        data = blob_cache[oid]
        parsed = data.decode('utf-8', errors='replace')
        pid = subprocess.run(['git', 'patch-id', '--stable'], input=data,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        # Malformed vendor patches remain evidence, with a null ID and diagnostic.
        words = pid.stdout.decode().split()
        row = {'revision': rev, 'path': path, 'git_blob': oid, 'sha256': sha(data),
               'bytes': len(data), 'stable_patch_id': words[0] if words and not pid.returncode else None,
               'patch_id_diagnostic': pid.stderr.decode().strip() or None,
               'source_files': sorted(set(re.findall(r'^diff --git a/(.*?) b/', parsed, re.M)))}
        result[Path(path).name] = row
    if not result:
        raise ValueError('missing/empty patch directory: ' + rev + ':' + directory)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--vendor-repo', type=Path, required=True)
    ap.add_argument('--downstream-repo', type=Path, required=True)
    ap.add_argument('--downstream-rev', required=True)
    ap.add_argument('--base', default=BASE)
    ap.add_argument('--latest', default=LATEST)
    ap.add_argument('--pre-rename', default=PRE)
    ap.add_argument('--migration', default=MIGRATION)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--decisions', type=Path, help='Curated JSON array; enrich selectors into ledger.jsonl in output parent')
    args = ap.parse_args()
    # Resolve all names to immutable commits and verify track topology.
    resolve = lambda repo, rev: git(repo, 'rev-parse', '--verify', rev + '^{commit}').decode().strip()
    base, latest, pre, migration = [resolve(args.vendor_repo, r) for r in
                                   (args.base, args.latest, args.pre_rename, args.migration)]
    downstream = resolve(args.downstream_repo, args.downstream_rev)
    for a, b in ((base, pre), (pre, migration), (migration, latest)):
        git(args.vendor_repo, 'merge-base', '--is-ancestor', a, b)
    if git(args.vendor_repo, 'rev-parse', migration + '^').decode().strip() != pre:
        raise ValueError('pre-rename must be migration first parent')
    tracks = [('A', base, latest, 'patches-6.18'), ('B', base, latest, 'patches-7.0'),
              ('C', base, pre, 'patches-7.1'), ('D', migration, latest, 'patches-7.3')]
    snapshots, blob_cache, deltas = {}, {}, []

    def patches_at(revision, directory):
        key = revision, directory
        if key not in snapshots:
            snapshots[key] = snapshot(args.vendor_repo, revision, directory, blob_cache)
        return snapshots[key]

    for track, before, after, directory in tracks:
        old, new = patches_at(before, directory), patches_at(after, directory)
        for name in sorted(old.keys() | new.keys()):
            o, n = old.get(name), new.get(name)
            if o and n and o['sha256'] == n['sha256']:
                status = 'unchanged'
            else:
                status = 'modified' if o and n else 'added' if n else 'removed'
            deltas.append({'track': track, 'status': status, 'before': o, 'after': n})
    rows = [r for key in sorted(snapshots) for _, r in sorted(snapshots[key].items())]
    history = []
    for commit in git(args.vendor_repo, 'rev-list', '--reverse', base + '..' + latest).decode().splitlines():
        fields = git(args.vendor_repo, 'show', '-s', '--format=%H%x00%P%x00%aI%x00%cI%x00%B', commit).decode().split('\0', 4)
        history.append(dict(zip(('commit', 'parents', 'author_date', 'committer_date', 'message'), fields),
                            paths=git(args.vendor_repo, 'diff-tree', '--no-commit-id', '--name-status', '-r', '--no-renames', commit).decode().splitlines()))
    policies, local_hashes = [], {}

    def downstream_sha(path):
        if path not in local_hashes:
            local_hashes[path] = sha(git(args.downstream_repo, 'show', downstream + ':' + path))
        return local_hashes[path]

    package = 'sys-kernel/cix-sources'
    ebuilds = git(args.downstream_repo, 'ls-tree', '-r', '--name-only', downstream, '--', package).decode().splitlines()
    for path in ebuilds:
        if not path.endswith('.ebuild'):
            continue
        text = git(args.downstream_repo, 'show', downstream + ':' + path).decode()
        pinned = re.search(r'^EGIT_CIX_COMMIT="(.*?)"', text, re.M)[1]
        directory = re.search(r'local cix_patch_dir=.*?/(patches-[\d.]+)"', text)[1]
        arms = policy(text)
        files = patches_at(pinned, directory)
        patches = []
        for name, entry in sorted(files.items()):
            patches.append(dict(entry, **disposition(name, arms)))
        refs = []
        for number, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith('#'):
                continue
            for local in re.findall(r'"\$\{FILESDIR\}"/([^\s";\\]+\.patch)', line):
                local = package + '/files/' + local
                refs.append({'line': number, 'path': local, 'sha256': downstream_sha(local)})
        policies.append({'ebuild': path, 'ebuild_sha256': sha(text.encode()), 'vendor_revision': pinned,
                         'vendor_directory': directory, 'genpatches': re.search(r'K_GENPATCHES_VER="(.*?)"', text)[1],
                         'case_arms': arms, 'vendor_order': patches, 'local_references_in_textual_order': refs,
                         'note': 'Textual local references are not execution order; case substitutions run in vendor order. radxa-menu entries are conditional. kernel-2 applies PATCHES last in src_prepare.'})
    if args.decisions:
        decisions = json.loads(args.decisions.read_text())
        allowed = {'unchanged', 'upstreamed', 'already-integrated', 'adopt', 'adapt', 'superseded', 'reject', 'needs-review'}
        ids = set()
        for decision in decisions:
            if decision['id'] in ids or decision['classification'] not in allowed:
                raise ValueError('duplicate ID or invalid classification')
            ids.add(decision['id'])
            selected = [r for r in rows if any(fnmatch.fnmatchcase(Path(r['path']).name, pat)
                                               for pat in decision['vendor_selectors'])]
            if not selected:
                raise ValueError('unmatched selectors: ' + decision['id'])
            decision['vendor_evidence'] = selected
            decision['baseline_ebuild_policy'] = [
                {'ebuild': e['ebuild'], 'vendor_revision': e['vendor_revision'],
                 'patches': [{k: r[k] for k in ('path', 'action', 'replacements', 'reason',
                                              'supplements', 'vendor_index') if k in r}
                             for r in e['vendor_order'] if any(fnmatch.fnmatchcase(Path(r['path']).name, pat)
                                                             for pat in decision['vendor_selectors'])]}
                for e in policies]
            for equivalent in decision.get('downstream_equivalents', []):
                equivalent['sha256'] = downstream_sha(equivalent['path'])
            decision['downstream_revision'] = downstream
            decision['runtime_status'] = 'unverified in Phase 1'
    args.output.mkdir(parents=True, exist_ok=True)
    write_jsonl(args.output / 'vendor-deltas.jsonl', deltas)
    write_jsonl(args.output / 'vendor-snapshots.jsonl', rows)
    write_json(args.output / 'vendor-history.json', history)
    write_json(args.output / 'ebuild-policy.json', policies)
    if args.decisions:
        write_jsonl(args.output.parent / 'ledger.jsonl', decisions)
    write_json(args.output / 'baselines.json', {'downstream_revision': downstream,
               'vendor_url': 'https://github.com/cixtech/cix-linux-main.git',
               'tracks': [dict(zip(('track', 'before', 'after', 'directory'), t)) for t in tracks],
               'vendor_commits_since_base': len(history),
               'counts': {t: {s: sum(d['track'] == t and d['status'] == s for d in deltas)
                              for s in ('unchanged', 'modified', 'added', 'removed')} for t, *_ in tracks}})


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr.decode(errors='replace').strip() or str(error)) from None
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from None
