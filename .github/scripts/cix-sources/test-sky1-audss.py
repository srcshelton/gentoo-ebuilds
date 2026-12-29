#!/usr/bin/env python3
"""Exercise the prepared AUDSS drivers with synthetic mappings and failed allocations."""
from pathlib import Path
import os
import re
import shlex
import subprocess
import sys
import tempfile


def function(source, name):
    pos = source.index(name + "(")
    while source.index(";", pos) < source.index("{", pos):
        pos = source.index(name + "(", pos + 1)
    return source[source.rindex("\nstatic ", 0, pos):source.index("\n}", pos) + 2] + "\n"


def main(tree):
    profiles = Path(__file__).resolve().parents[3] / "sys-kernel/cix-sources/files/acpi-table-upgrade"
    for name in ("sky1-audio-dma-api", "sky1-audss-dma-range"):
        source = (profiles / "shared/shared/ssdt" / (name + ".asl")).read_text()
        descriptor = source.split("QWordMemory (ResourceProducer,")[1].split("AddressRangeMemory")[0]
        values = re.findall(r"0x[0-9a-fA-F]+", re.sub(r"//.*", "", descriptor))
        assert [int(x, 16) for x in values] == [0, 0x30000000, 0x6fffffff, 0x90000000, 0x40000000], name

    header = (tree / "include/linux/soc/cix/sky1-audss.h").read_text()
    direct = (tree / "include/linux/dma-direct.h").read_text()
    dma = (tree / "drivers/dma/arm-dma350.c").read_text()
    hda = (tree / "sound/hda/controllers/cix-ipbloq.c").read_text()
    assert "addr_offset" not in hda
    parts = [header[header.index("#define SKY1_AUDSS_DDR"):header.rindex("#endif")]]
    parts.extend(function(direct, name) for name in ("translate_phys_to_dma", "translate_dma_to_phys"))
    parts.extend(function(dma, name) for name in (
        "d350_validate_dma_range", "d350_translate_reg_range", "d350_dma_range_matches",
        "d350_release_dma_range", "d350_configure_dma_range", "d350_prep_dma_cyclic"))
    parts.extend(function(hda, "cix_ipbloq_hda_" + op + "_stream_pages") for op in ("free", "alloc"))

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "functions.h").write_text("\n".join(parts))
        for page in (4096, 65536):
            subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=gnu11", "-Wall",
                            "-Werror", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                            "-I", tmp, f"-DPAGE_SIZE={page}", str(Path(__file__).with_suffix(".c")),
                            "-o", root / "test"], check=True)
            subprocess.run([root / "test"], check=True)
            print(f"Sky1 DMA1 and HDA range and allocation checks passed with {page}-byte pages")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
