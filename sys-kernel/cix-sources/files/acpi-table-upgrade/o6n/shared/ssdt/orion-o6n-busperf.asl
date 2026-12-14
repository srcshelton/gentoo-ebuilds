/** @file
  Supplemental BusPerf devices for Radxa Orion O6N ACPI table upgrade.

  Copyright 2026 Cix Technology Group Co., Ltd. All Rights Reserved.

  SCMI domain and device references follow the Sky1-Linux descriptions.
  https://github.com/Sky1-Linux/linux-sky1/commit/57e018a398248d7e5e4d798610df79a557c0629f

  SPDX-License-Identifier: BSD-2-Clause-Patent
**/

DefinitionBlock ("", "SSDT", 2, "CIXTEK", "O6NBPERF", 0x00000002)
{
    External (\_SB.SCMI.DVFS, DeviceObj)

    Scope (\_SB)
    {
        Device (CI70)
        {
            Name (_HID, "CIXHA030")
            Name (_UID, Zero)
            Name (_STA, 0x0F)

            Name (_DSD, Package ()
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301"),
                Package ()
                {
                    Package () { "compatible", "cix,bus-ci700" },
                    Package () { "power-domains", Package () { \_SB.SCMI.DVFS, 10 } },
                    Package () { "power-domain-names", Package () { "perf" } },
                },
            })
        }

        Device (MMHB)
        {
            Name (_HID, "CIXHA031")
            Name (_UID, Zero)
            Name (_STA, 0x0F)

            Name (_DSD, Package ()
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301"),
                Package ()
                {
                    Package () { "compatible", "cix,bus-ni700" },
                    Package () { "power-domains", Package () { \_SB.SCMI.DVFS, 11 } },
                    Package () { "power-domain-names", Package () { "perf" } },
                },
            })
        }
    }
}
