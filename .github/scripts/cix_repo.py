"""Shared, read-only inputs for CIX repository checks (no ebuild execution)."""
import re
import subprocess
from pathlib import Path

PACKAGE = Path('sys-kernel/cix-sources')
REFERENCE = re.compile(r'\$\{FILESDIR\}["\']?/([\w.+/-]+)(?=[\s"\');}]|$)')
VERSION = r'\d+\.\d+\.\d+(?:-r\d+)?'
SOURCE_EBUILD = re.compile(r'^cix-sources-(\d+)\.(\d+)\.(\d+)(?:-r(\d+))?\.ebuild$')
MAINTAINED_LINES = ("6.18", "7.4")
# Last published binary revision per Linux PV (deb-20261228-2).
# Advance after publication. Gentoo PR never selects a Debian package version.
PUBLISHED_DEB_REVISIONS = {"6.18.71": 2, "7.4.0": 2}
UBUNTU_CONFIG_SEED_BY_LINE = {"6.18": "6.17", "7.4": "7.0"}


def release_ebuilds(package_dir):
    """Select the latest local ebuilds for the declared release lines."""
    selected = {}
    for ebuild in sorted(package_dir.glob("cix-sources-*.ebuild")):
        match = SOURCE_EBUILD.fullmatch(ebuild.name)
        if not match:
            if ebuild.name != "cix-sources-9999.ebuild":
                raise SystemExit(f"Unrecognised cix-sources ebuild name: {ebuild}")
            continue

        major, minor, patch, revision = map(int, (part or 0 for part in match.groups()))
        if (major, minor) < (6, 18):
            continue

        line = f"{major}.{minor}"
        if line == "7.3":
            # Retained for source users only, outside the release matrix.
            continue
        if line not in MAINTAINED_LINES:
            raise SystemExit(
                f"Linux {line} has no declared release policy; "
                "classify it explicitly when onboarding the kernel line"
            )
        key = (major, minor, patch, revision)
        if line not in selected or key > selected[line][0]:
            selected[line] = (key, ebuild)

    missing = set(MAINTAINED_LINES) - selected.keys()
    if missing:
        raise SystemExit(
            "Missing required maintained cix-sources line(s): "
            + ", ".join(sorted(missing))
        )
    return selected


def tracked(root):
    """Use the index as the scope; unrelated untracked work is not maintained input."""
    result = subprocess.run(['git', '-C', str(root), 'ls-files', '-z'],
                            stdout=subprocess.PIPE, check=True)
    return {Path(p.decode()) for p in result.stdout.split(b'\0') if p}


def version(value):
    return tuple(int(n) for n in re.findall(r'\d+', value))


class Repository:
    def __init__(self, root, paths=None):
        self.root = Path(root)
        self.paths = tracked(self.root) if paths is None else set(paths)
        self.ebuilds = {}
        self.references = []
        self.errors = []
        self.advisories = []
        for path in sorted(self.paths):
            match = re.fullmatch(r'cix-sources-(' + VERSION + r')\.ebuild', path.name)
            if path.parent != PACKAGE or not match:
                continue
            v = match[1]
            text = self.read(path)
            values = {}
            for key in ('K_WANT_GENPATCHES', 'K_GENPATCHES_VER', 'EGIT_CIX_COMMIT', 'IUSE'):
                assignment = re.search(r'^' + key + r'="([^"]*)"', text, re.M)
                if not assignment:
                    self.fail(path, 1, f'expected literal {key} assignment')
                values[key] = assignment[1] if assignment else ''
            self.ebuilds[path] = (v, '.'.join(v.split('.')[:2]), values)
            guards = []
            for number, line in enumerate(text.splitlines(), 1):
                line = re.split(r'(?:^|\s)#', line, maxsplit=1)[0]
                # Only the package's explicit USE conditionals are relevant here.
                if re.match(r'\s*if\b', line):
                    guards.append(line)
                elif re.match(r'\s*(else|elif)\b', line) and guards:
                    guards[-1] = line
                for ref in REFERENCE.findall(line):
                    self.references.append((path, number, ref, '\n'.join(guards)))
                if re.match(r'\s*fi\b', line) and guards:
                    guards.pop()

    def read(self, path):
        return (self.root / path).read_text(encoding='utf-8')

    def fail(self, path, line, message):
        self.errors.append(f'{path}:{line}: {message}')

    def advise(self, path, line, message):
        self.advisories.append(f'{path}:{line}: advisory: {message}')

    def latest(self):
        result = {}
        for path, (v, line, values) in self.ebuilds.items():
            if line not in result or version(v) > version(result[line][1]):
                result[line] = (path, v, values)
        return result

    def active(self):
        return {ref for _, _, ref, _ in self.references if ref.endswith('.patch')}
