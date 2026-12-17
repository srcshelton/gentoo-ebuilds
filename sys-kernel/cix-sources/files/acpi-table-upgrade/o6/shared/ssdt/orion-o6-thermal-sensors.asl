/** @file
  Orion O6 board temperature channels reported by PMMX.SENG.

  These readings are independent of the EC thermal zone. Physical
  thermistor locations have not been established.

  SPDX-License-Identifier: BSD-2-Clause-Patent
**/

DefinitionBlock ("", "SSDT", 2, "RADXA", "O6TZSNS", 0x00000003)
{
    External (\_SB.C2DK, MethodObj)
    External (\_SB.PMMX.SENG, MethodObj)

    Scope (\_SB)
    {
        ThermalZone (TZN0)
        {
            Method (_CRT, 0, NotSerialized) { Return (0x0E80) }
            Method (RTMP, 0, Serialized)
            {
                Local0 = \_SB.PMMX.SENG (0x0E, Zero)
                CreateDWordField (Local0, Zero, STAT)
                If ((STAT == Zero))
                {
                    CreateQWordField (Local0, 0x04, TEMP)
                    TEMP = ToInteger (TEMP)
                    If ((TEMP != Zero))
                    {
                        Return (\_SB.C2DK (TEMP))
                    }

                    Return (Zero)
                }

                Return (Ones)
            }
            Method (_TMP, 0, Serialized)
            {
                Local0 = RTMP ()
                Local1 = 0x03
                While (((Local0 == Zero) && (Local1 > Zero)))
                {
                    Local0 = RTMP ()
                    Local1--
                }

                If ((Local0 == Zero))
                {
                    Return (Ones)
                }

                Return (Local0)
            }
            Method (_TZP, 0, NotSerialized) { Return (0x0A) }
            Name (_STR, Unicode ("Board Thermistor 0"))
        }

        ThermalZone (TZN1)
        {
            Method (_CRT, 0, NotSerialized) { Return (0x0E80) }
            Method (RTMP, 0, Serialized)
            {
                Local0 = \_SB.PMMX.SENG (0x0F, Zero)
                CreateDWordField (Local0, Zero, STAT)
                If ((STAT == Zero))
                {
                    CreateQWordField (Local0, 0x04, TEMP)
                    TEMP = ToInteger (TEMP)
                    If ((TEMP != Zero))
                    {
                        Return (\_SB.C2DK (TEMP))
                    }

                    Return (Zero)
                }

                Return (Ones)
            }
            Method (_TMP, 0, Serialized)
            {
                Local0 = RTMP ()
                Local1 = 0x03
                While (((Local0 == Zero) && (Local1 > Zero)))
                {
                    Local0 = RTMP ()
                    Local1--
                }

                If ((Local0 == Zero))
                {
                    Return (Ones)
                }

                Return (Local0)
            }
            Method (_TZP, 0, NotSerialized) { Return (0x0A) }
            Name (_STR, Unicode ("Board Thermistor 1"))
        }
    }
}
