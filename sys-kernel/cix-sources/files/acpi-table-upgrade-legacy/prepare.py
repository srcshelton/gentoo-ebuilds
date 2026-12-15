# SPDX-License-Identifier: GPL-2.0-only
"""Recreate the retained ebuilds' input layout with their original executable tables."""
from pathlib import Path
import shutil
import sys


def prepare(destination):
    legacy = Path(__file__).resolve().parent
    current = legacy.parent / "acpi-table-upgrade"

    def omit(directory, names):
        relative = Path(directory).relative_to(current)
        if relative == Path("shared/shared/ssdt"):
            return {"sky1-thermal-sensors.asl"}
        if relative == Path("shared/shared"):
            return {"mpam", "pptt"}
        if relative.parts[:1] == ("o6n",) and len(relative.parts) == 2:
            return {"dsdt", "ssdt-replacement"}
        return set()

    shutil.copytree(current, destination, ignore=omit)
    for board in ("o6", "o6n"):
        shutil.copytree(legacy / board, destination / board, dirs_exist_ok=True)
    for table in ("pptt", "mpam"):
        shutil.copytree(current / "shared/shared" / table, destination / "shared/1.2" / table)


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
