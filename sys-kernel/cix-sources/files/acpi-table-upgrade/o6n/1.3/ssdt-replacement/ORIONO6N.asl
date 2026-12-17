/*
 * Intel ACPI Component Architecture
 * AML/ASL+ Disassembler version 20200925 (64-bit version)
 * Copyright (c) 2000 - 2020 Intel Corporation
 *
 * Disassembling to symbolic ASL+ operators
 *
 * Radxa Orion O6N 1.3.3 board SSDT, SHA-256
 * 9236bd0358c37828fa5d3c1ccf24e66759e2829cff185f14777b8c73268e1d60
 * GPIO-only power and radio controls use GpioIo without a second pin claim.
 * The Type-C graph uses direct endpoint paths.
 *
 * Original Table Header:
 *     Signature        "SSDT"
 *     Length           0x00003296 (12950)
 *     Revision         0x02
 *     Checksum         0x87
 *     OEM ID           "RADXA"
 *     OEM Table ID     "ORIONO6N"
 *     OEM Revision     0x00000001 (1)
 *     Compiler ID      "INTL"
 *     Compiler Version 0x20200925 (538970405)
 *
 * Radxa platform source for the stock firmware described above:
 * https://github.com/radxa/edk2-platforms/commit/86821803b0730860b5e4f32b112f46bc259fd602
 */
DefinitionBlock ("", "SSDT", 2, "RADXA", "ORIONO6N", 0x00000002)
{
    External (_SB_.ACRU, DeviceObj)
    External (_SB_.GPI0, DeviceObj)
    External (_SB_.GPI1, DeviceObj)
    External (_SB_.GPI2, DeviceObj)
    External (_SB_.GPI3, DeviceObj)
    External (_SB_.GPI4, DeviceObj)
    External (_SB_.GPI5, DeviceObj)
    External (_SB_.I2C0, DeviceObj)
    External (_SB_.I2C1, DeviceObj)
    External (_SB_.I2C3.MXID, IntObj)
    External (_SB_.I2C5, DeviceObj)
    External (_SB_.I2C7, DeviceObj)
    External (_SB_.I2S2, DeviceObj)
    External (_SB_.ISP0, DeviceObj)
    External (_SB_.MUX1, DeviceObj)
    External (_SB_.PRC0, DeviceObj)
    External (_SB_.PRC1, DeviceObj)
    External (_SB_.PRC2, DeviceObj)
    External (_SB_.PRC3, DeviceObj)
    External (_SB_.PRC4, DeviceObj)
    External (_SB_.SUB0.CUB0, DeviceObj)
    External (_SB_.UCP0, DeviceObj)

    Scope (_SB)
    {
        Device (SNDC)
        {
            Name (_HID, "CIXH6070")  // _HID: Hardware ID
            Name (_UID, Zero)  // _UID: Unique ID
            Name (_STA, 0x0F)  // _STA: Status
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x01)
                {
                    Package (0x02)
                    {
                        "cru-ctrl",
                        \_SB.ACRU
                    }
                }
            })
            Name (CLKT, Package (0x02)
            {
                Package (0x03)
                {
                    0x4C,
                    "audio_clk0",
                    \_SB.SNDC
                },

                Package (0x03)
                {
                    0x4E,
                    "audio_clk2",
                    \_SB.SNDC
                }
            })
        }

        Scope (\_SB.I2C7)
        {
            Device (EEP0)
            {
                Name (_HID, "PRP0001")  // _HID: Hardware ID
                Name (_UID, 0x21)  // _UID: Unique ID
                Name (_STA, 0x0B)  // _STA: Status
                Name (_CCA, Zero)  // _CCA: Cache Coherency Attribute
                Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
                {
                    I2cSerialBusV2 (0x0050, ControllerInitiated, 0x00061A80,
                        AddressingMode7Bit, "\\_SB.I2C7",
                        0x00, ResourceConsumer, , Exclusive,
                        )
                })
                Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
                {
                    ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                    Package (0x03)
                    {
                        Package (0x02)
                        {
                            "compatible",
                            Package (0x01)
                            {
                                "atmel,24c16"
                            }
                        },

                        Package (0x02)
                        {
                            "reg",
                            0x50
                        },

                        Package (0x02)
                        {
                            "pagesize",
                            0x10
                        }
                    }
                })
            }
        }

        Device (CPE4)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x0B)  // _UID: Unique ID
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI1", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x0006
                    }
            })
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x06)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "cam_power_en_4"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^CPE4,
                            Zero,
                            Zero,
                            Zero
                        }
                    },

                    Package (0x02)
                    {
                        "regulator-always-on",
                        One
                    }
                }
            })
        }

        Device (CPE5)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x0C)  // _UID: Unique ID
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI1", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x0000
                    }
            })
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x06)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "cam_power_en_5"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x004C4B40
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x004C4B40
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^CPE5,
                            Zero,
                            Zero,
                            Zero
                        }
                    },

                    Package (0x02)
                    {
                        "regulator-always-on",
                        One
                    }
                }
            })
        }

        Scope (\_SB.I2C0)
        {
            Device (IIS0)
            {
                Name (_HID, "CIXH3024")  // _HID: Hardware ID
                Name (_UID, Zero)  // _UID: Unique ID
                Name (_STA, 0x0F)  // _STA: Status
                Name (_CCA, Zero)  // _CCA: Cache Coherency Attribute
                Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
                {
                    I2cSerialBusV2 (0x0034, ControllerInitiated, 0x00061A80,
                        AddressingMode7Bit, "\\_SB.I2C0",
                        0x00, ResourceConsumer, , Exclusive,
                        )
                    PinGroupFunction (Exclusive, 0x0000, "\\_SB.MUX0", 0x00,
                        "pinctrl_cam0_hw", ResourceConsumer, ,)
                    GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                        "\\_SB.GPI1", 0x00, ResourceConsumer, ,
                        )
                        {   // Pin list
                            0x000D,
                            0x000E
                        }
                })
                Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
                {
                    ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                    Package (0x07)
                    {
                        Package (0x02)
                        {
                            "actuator-src",
                            \_SB.I2C0.MTR0
                        },

                        Package (0x02)
                        {
                            "isp-src",
                            \_SB.ISP0
                        },

                        Package (0x02)
                        {
                            "cix,camera-module-index",
                            Zero
                        },

                        Package (0x02)
                        {
                            "power0-supply",
                            Package (0x01)
                            {
                                \_SB.CPE4
                            }
                        },

                        Package (0x02)
                        {
                            "power1-supply",
                            Package (0x01)
                            {
                                \_SB.CPE5
                            }
                        },

                        Package (0x02)
                        {
                            "reset-gpios",
                            Package (0x04)
                            {
                                ^IIS0,
                                Zero,
                                Zero,
                                Zero
                            }
                        },

                        Package (0x02)
                        {
                            "pwdn-gpios",
                            Package (0x04)
                            {
                                ^IIS0,
                                Zero,
                                One,
                                Zero
                            }
                        }
                    }
                })
                Name (CLKT, Package (0x01)
                {
                    Package (0x03)
                    {
                        0x48,
                        "mclk",
                        \_SB.I2C0.IIS0
                    }
                })
            }

            Device (MTR0)
            {
                Name (_HID, "CIXH3023")  // _HID: Hardware ID
                Name (_UID, Zero)  // _UID: Unique ID
                Name (_STA, 0x0F)  // _STA: Status
                Name (_CCA, Zero)  // _CCA: Cache Coherency Attribute
                Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
                {
                    I2cSerialBusV2 (0x0040, ControllerInitiated, 0x0773593F,
                        AddressingMode7Bit, "\\_SB.I2C0",
                        0x00, ResourceConsumer, , Exclusive,
                        )
                })
                Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
                {
                    ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                    Package (0x01)
                    {
                        Package (0x02)
                        {
                            "pi-max-frequency",
                            0x0773593F
                        }
                    }
                })
            }
        }

        Scope (\_SB.I2C1)
        {
            Device (IIS1)
            {
                Name (_HID, "CIXH3024")  // _HID: Hardware ID
                Name (_UID, One)  // _UID: Unique ID
                Name (_STA, 0x0F)  // _STA: Status
                Name (_CCA, Zero)  // _CCA: Cache Coherency Attribute
                Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
                {
                    I2cSerialBusV2 (0x0036, ControllerInitiated, 0x00061A80,
                        AddressingMode7Bit, "\\_SB.I2C1",
                        0x00, ResourceConsumer, , Exclusive,
                        )
                    PinGroupFunction (Exclusive, 0x0000, "\\_SB.MUX0", 0x00,
                        "pinctrl_cam1_hw", ResourceConsumer, ,)
                    GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                        "\\_SB.GPI1", 0x00, ResourceConsumer, ,
                        )
                        {   // Pin list
                            0x000A,
                            0x0007
                        }
                })
                Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
                {
                    ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                    Package (0x05)
                    {
                        Package (0x02)
                        {
                            "cix,camera-module-index",
                            One
                        },

                        Package (0x02)
                        {
                            "power0-supply",
                            Package (0x01)
                            {
                                \_SB.CPE4
                            }
                        },

                        Package (0x02)
                        {
                            "power1-supply",
                            Package (0x01)
                            {
                                \_SB.CPE5
                            }
                        },

                        Package (0x02)
                        {
                            "reset-gpios",
                            Package (0x04)
                            {
                                ^IIS1,
                                Zero,
                                Zero,
                                Zero
                            }
                        },

                        Package (0x02)
                        {
                            "pwdn-gpios",
                            Package (0x04)
                            {
                                ^IIS1,
                                Zero,
                                One,
                                Zero
                            }
                        }
                    }
                })
                Name (CLKT, Package (0x01)
                {
                    Package (0x03)
                    {
                        0x4A,
                        "mclk",
                        \_SB.I2C1.IIS1
                    }
                })
            }
        }

        Scope (\_SB.I2C5)
        {
            Device (PD10)
            {
                Name (_HID, "CIXH200D")  // _HID: Hardware ID
                Name (_UID, Zero)  // _UID: Unique ID
                Name (_STA, 0x0F)  // _STA: Status
                Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
                {
                    I2cSerialBusV2 (0x0051, ControllerInitiated, 0x000186A0,
                        AddressingMode7Bit, "\\_SB.I2C5",
                        0x00, ResourceConsumer, , Exclusive,
                        )
                    GpioInt (Level, ActiveLow, Exclusive, PullUp, 0x0000,
                        "\\_SB.GPI4", 0x00, ResourceConsumer, ,
                        )
                        {   // Pin list
                            0x0008
                        }
                })
                Name (_DSD, Package (0x04)  // _DSD: Device-Specific Data
                {
                    ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                    Package (0x01)
                    {
                        Package (0x02)
                        {
                            "id",
                            Zero
                        }
                    },

                    ToUUID ("dbb8e3e6-5886-4ba6-8795-1319f52a966b") /* Hierarchical Data Extension */,
                    Package (0x01)
                    {
                        Package (0x02)
                        {
                            "usbc_con0",
                            "UC00"
                        }
                    }
                })
                Name (UC00, Package (0x04)
                {
                    ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                    Package (0x03)
                    {
                        Package (0x02)
                        {
                            "data-role",
                            "host"
                        },

                        Package (0x02)
                        {
                            "power-role",
                            "source"
                        },

                        Package (0x02)
                        {
                            "try-power-role",
                            "source"
                        }
                    },

                    ToUUID ("dbb8e3e6-5886-4ba6-8795-1319f52a966b") /* Hierarchical Data Extension */,
                    Package (0x03)
                    {
                        Package (0x02)
                        {
                            "port@0",
                            "PRT0"
                        },

                        Package (0x02)
                        {
                            "port@1",
                            "PRT1"
                        },

                        Package (0x02)
                        {
                            "port@2",
                            "PRT2"
                        }
                    }
                })
                Name (PRT0, Package (0x04)
                {
                    ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                    Package (0x01)
                    {
                        Package (0x02)
                        {
                            "reg",
                            Zero
                        }
                    },

                    ToUUID ("dbb8e3e6-5886-4ba6-8795-1319f52a966b") /* Hierarchical Data Extension */,
                    Package (0x01)
                    {
                        Package (0x02)
                        {
                            "endpoint@0",
                            "EP00"
                        }
                    }
                })
                Name (EP00, Package (0x02)
                {
                    ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                    Package (0x02)
                    {
                        Package (0x02)
                        {
                            "reg",
                            Zero
                        },

                        Package (0x02)
                        {
                            "remote-endpoint",
                            "\\_SB.SUB0.CUB0.EP00"
                        }
                    }
                })
                Name (PRT1, Package (0x04)
                {
                    ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                    Package (0x01)
                    {
                        Package (0x02)
                        {
                            "reg",
                            One
                        }
                    },

                    ToUUID ("dbb8e3e6-5886-4ba6-8795-1319f52a966b") /* Hierarchical Data Extension */,
                    Package (0x01)
                    {
                        Package (0x02)
                        {
                            "endpoint@0",
                            "EP01"
                        }
                    }
                })
                Name (EP01, Package (0x02)
                {
                    ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                    Package (0x02)
                    {
                        Package (0x02)
                        {
                            "reg",
                            Zero
                        },

                        Package (0x02)
                        {
                            "remote-endpoint",
                            "\\_SB.UCP0.EP00"
                        }
                    }
                })
                Name (PRT2, Package (0x04)
                {
                    ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                    Package (0x01)
                    {
                        Package (0x02)
                        {
                            "reg",
                            0x02
                        }
                    },

                    ToUUID ("dbb8e3e6-5886-4ba6-8795-1319f52a966b") /* Hierarchical Data Extension */,
                    Package (0x01)
                    {
                        Package (0x02)
                        {
                            "endpoint@1",
                            "EP02"
                        }
                    }
                })
                Name (EP02, Package (0x02)
                {
                    ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                    Package (0x02)
                    {
                        Package (0x02)
                        {
                            "reg",
                            One
                        },

                        Package (0x02)
                        {
                            "remote-endpoint",
                            "\\_SB.UCP0.EP01"
                        }
                    }
                })
            }
        }

        Device (MUX0)
        {
            Name (_HID, "CIXHA016")  // _HID: Hardware ID
            Name (_UID, Zero)  // _UID: Unique ID
            Name (_STA, 0x0F)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                Memory32Fixed (ReadWrite,
                    0x04170000,         // Address Base
                    0x00001000,         // Address Length
                    )
                PinGroup ("pinctrl_fch_i2c0", ResourceProducer, ,
                    RawDataBuffer (0x08)  // Vendor Data
                    {
                        0x00, 0x78, 0x00, 0x47, 0x00, 0x7C, 0x00, 0x47
                    })
                    {   // Pin list
                        0x001E,
                        0x001F
                    }
                PinGroup ("pinctrl_fch_i2c2", ResourceProducer, ,
                    RawDataBuffer (0x08)  // Vendor Data
                    {
                        0x00, 0x88, 0x00, 0x5C, 0x00, 0x8C, 0x00, 0x5C
                    })
                    {   // Pin list
                        0x0022,
                        0x0023
                    }
                PinGroup ("pinctrl_fch_uart2", ResourceProducer, ,
                    RawDataBuffer (0x08)  // Vendor Data
                    {
                        0x01, 0x5C, 0x00, 0x27, 0x01, 0x60, 0x00, 0x27
                    })
                    {   // Pin list
                        0x0057,
                        0x0058
                    }
                PinGroup ("pinctrl_fch_uart3_gpio", ResourceProducer, ,
                    RawDataBuffer (0x08)  // Vendor Data
                    {
                        0x01, 0x64, 0x00, 0xA7, 0x01, 0x68, 0x00, 0xA7
                    })
                    {   // Pin list
                        0x0059,
                        0x005A
                    }
                PinGroup ("pinctrl_substrate_i2s1", ResourceProducer, ,
                    RawDataBuffer (0x14)  // Vendor Data
                    {
                        0x00, 0xC4, 0x00, 0x3C, 0x00, 0xC8, 0x00, 0x3C,
                        0x00, 0xCC, 0x00, 0x5C, 0x00, 0xD0, 0x00, 0x3C,
                        0x00, 0xD4, 0x00, 0x3C
                    })
                    {   // Pin list
                        0x0031,
                        0x0032,
                        0x0033,
                        0x0034,
                        0x0035
                    }
                PinGroup ("pinctrl_substrate_i2s4", ResourceProducer, ,
                    RawDataBuffer (0x14)  // Vendor Data
                    {
                        0x01, 0x28, 0x00, 0x9C, 0x01, 0x2C, 0x00, 0x9C,
                        0x01, 0x30, 0x00, 0x9C, 0x01, 0x34, 0x00, 0x9C,
                        0x01, 0x38, 0x00, 0x9C
                    })
                    {   // Pin list
                        0x004A,
                        0x004B,
                        0x004C,
                        0x004D,
                        0x004E
                    }
                PinGroup ("3v3_bkey", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0xE4, 0x00, 0xBC
                    })
                    {   // Pin list
                        0x0039
                    }
                PinGroup ("bkey_reset", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0xE8, 0x00, 0xBC
                    })
                    {   // Pin list
                        0x003A
                    }
                PinGroup ("cam_5v_pwren", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0xEC, 0x00, 0xBC
                    })
                    {   // Pin list
                        0x003B
                    }
                PinGroup ("cam_pwren", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x01, 0x04, 0x00, 0xBC
                    })
                    {   // Pin list
                        0x0041
                    }
                PinGroup ("pinctrl_cam0_hw", ResourceProducer, ,
                    RawDataBuffer (0x08)  // Vendor Data
                    {
                        0x01, 0x94, 0x00, 0xBC, 0x01, 0x1C, 0x00, 0xBC
                    })
                    {   // Pin list
                        0x0065,
                        0x0047
                    }
                PinGroup ("pinctrl_cam1_hw", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x01, 0x98, 0x00, 0xBC
                    })
                    {   // Pin list
                        0x0066
                    }
            })
        }

        Device (MUX1)
        {
            Name (_HID, "CIXHA017")  // _HID: Hardware ID
            Name (_UID, One)  // _UID: Unique ID
            Name (_STA, 0x0F)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                Memory32Fixed (ReadWrite,
                    0x16007000,         // Address Base
                    0x00001000,         // Address Length
                    )
                PinGroup ("pinctrl_fch_spi0", ResourceProducer, ,
                    RawDataBuffer (0x10)  // Vendor Data
                    {
                        0x00, 0xA8, 0x00, 0x5C, 0x00, 0xAC, 0x00, 0x5C,
                        0x00, 0xB4, 0x00, 0x5C, 0x00, 0xB8, 0x00, 0x1C
                    })
                    {   // Pin list
                        0x002A,
                        0x002B,
                        0x002D,
                        0x002E
                    }
                PinGroup ("pinctrl_fch_xspi", ResourceProducer, ,
                    RawDataBuffer (0x18)  // Vendor Data
                    {
                        0x00, 0xF0, 0x00, 0xDC, 0x00, 0xF4, 0x00, 0xDC,
                        0x00, 0xF8, 0x00, 0xDC, 0x00, 0xFC, 0x00, 0xDC,
                        0x01, 0x00, 0x00, 0xDC, 0x01, 0x04, 0x00, 0xDC
                    })
                    {   // Pin list
                        0x003C,
                        0x003D,
                        0x003E,
                        0x003F,
                        0x0040,
                        0x0041
                    }
                PinGroup ("usb_drive_vbus0", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0xE4, 0x00, 0x24
                    })
                    {   // Pin list
                        0x0039
                    }
                PinGroup ("pinctrl_usb4", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0xE8, 0x00, 0x24
                    })
                    {   // Pin list
                        0x003A
                    }
                PinGroup ("pinctrl_usb5", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0xEC, 0x00, 0x24
                    })
                    {   // Pin list
                        0x003B
                    }
                PinGroup ("pinctrl_pcie_x8_rc", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x04, 0x00, 0x24
                    })
                    {   // Pin list
                        0x0001
                    }
                PinGroup ("pinctrl_pcie_x4_rc", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x0C, 0x00, 0x24
                    })
                    {   // Pin list
                        0x0003
                    }
                PinGroup ("pinctrl_pcie_x2_rc", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x10, 0x00, 0x24
                    })
                    {   // Pin list
                        0x0004
                    }
                PinGroup ("pinctrl_pcie_x1_1_rc", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x14, 0x00, 0x24
                    })
                    {   // Pin list
                        0x0005
                    }
                PinGroup ("pinctrl_pcie_x1_0_rc", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x08, 0x00, 0x24
                    })
                    {   // Pin list
                        0x0002
                    }
                PinGroup ("pd_reset", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x18, 0x00, 0x24
                    })
                    {   // Pin list
                        0x0006
                    }
                PinGroup ("i2c0_grp", ResourceProducer, ,
                    RawDataBuffer (0x08)  // Vendor Data
                    {
                        0x00, 0x70, 0x00, 0x47, 0x00, 0x74, 0x00, 0x47
                    })
                    {   // Pin list
                        0x001C,
                        0x001D
                    }
                PinGroup ("i2c1_grp", ResourceProducer, ,
                    RawDataBuffer (0x08)  // Vendor Data
                    {
                        0x00, 0x78, 0x00, 0x47, 0x00, 0x7C, 0x00, 0x47
                    })
                    {   // Pin list
                        0x001E,
                        0x001F
                    }
                PinGroup ("gpio001_mkey_en", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x00, 0x00, 0x44
                    })
                    {   // Pin list
                        0x0000
                    }
                PinGroup ("lom_pwren", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x24, 0x00, 0x44
                    })
                    {   // Pin list
                        0x0009
                    }
                PinGroup ("rtc_alarm_l", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x28, 0x00, 0x44
                    })
                    {   // Pin list
                        0x000A
                    }
                PinGroup ("wlan_pwren", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x30, 0x00, 0x44
                    })
                    {   // Pin list
                        0x000C
                    }
                PinGroup ("ufs_5v_en", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x34, 0x00, 0x44
                    })
                    {   // Pin list
                        0x000D
                    }
                PinGroup ("phy2_pwr_en", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x9C, 0x00, 0xC4
                    })
                    {   // Pin list
                        0x0027
                    }
                PinGroup ("tpm_pwr_en", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0xA0, 0x00, 0xC4
                    })
                    {   // Pin list
                        0x0028
                    }
                PinGroup ("gpio_leds", ResourceProducer, ,
                    RawDataBuffer (0x08)  // Vendor Data
                    {
                        0x00, 0x80, 0x00, 0x57, 0x00, 0x98, 0x00, 0xD7
                    })
                    {   // Pin list
                        0x0020,
                        0x0026
                    }
                PinGroup ("wl_radio_disable_l", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x90, 0x00, 0xD4
                    })
                    {   // Pin list
                        0x0024
                    }
                PinGroup ("bt_radio_disable_l", ResourceProducer, ,
                    RawDataBuffer (0x04)  // Vendor Data
                    {
                        0x00, 0x94, 0x00, 0xD4
                    })
                    {   // Pin list
                        0x0025
                    }
            })
        }

        Device (BTNS)
        {
            Name (_HID, "ACPI0011" /* Generic Buttons Device */)  // _HID: Hardware ID
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                GpioInt (Level, ActiveLow, ExclusiveAndWake, PullUp, 0x0000,
                    "\\_SB.GPI5", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x0001
                    }
            })
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("fa6bd625-9ce8-470d-a2c7-b3ca36c4282e") /* Generic Buttons Device */,
                Package (0x02)
                {
                    Package (0x05)
                    {
                        Zero,
                        One,
                        Zero,
                        One,
                        0x0D
                    },

                    Package (0x05)
                    {
                        One,
                        Zero,
                        One,
                        One,
                        0x81
                    }
                }
            })
        }

        Scope (\_SB.GPI4)
        {
            Name (_AEI, ResourceTemplate ()  // _AEI: ACPI Event Interrupts
            {
                GpioInt (Level, ActiveLow, ExclusiveAndWake, PullUp, 0x0000,
                    "\\_SB.GPI4", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x000A
                    }
            })
            Method (_L0A, 0, NotSerialized)  // _Lxx: Level-Triggered GPE, xx=0x00-0xFF
            {
                \_SB.ERTC.CAFG ()
            }
        }

        Device (LEDS)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x20)  // _UID: Unique ID
            Name (_DDN, "GPIO LEDs device")  // _DDN: DOS Device Name
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI4", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x0007
                    }
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI5", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x0000,
                        0x0006
                    }
                PinGroupFunction (Exclusive, 0x0000, "\\_SB.MUX1", 0x00,
                    "gpio_leds", ResourceConsumer, ,)
            })
            Name (_DSD, Package (0x04)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x01)
                {
                    Package (0x02)
                    {
                        "compatible",
                        Package (0x01)
                        {
                            "gpio-leds"
                        }
                    }
                },

                ToUUID ("dbb8e3e6-5886-4ba6-8795-1319f52a966b") /* Hierarchical Data Extension */,
                Package (0x03)
                {
                    Package (0x02)
                    {
                        "led@0",
                        "LED0"
                    },

                    Package (0x02)
                    {
                        "led@1",
                        "LED1"
                    },

                    Package (0x02)
                    {
                        "led@2",
                        "LED2"
                    }
                }
            })
            Name (LED0, Package (0x02)
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x03)
                {
                    Package (0x02)
                    {
                        "label",
                        "blue:status"
                    },

                    Package (0x02)
                    {
                        "linux,default-trigger",
                        "heartbeat"
                    },

                    Package (0x02)
                    {
                        "gpios",
                        Package (0x04)
                        {
                            ^LEDS,
                            Zero,
                            Zero,
                            One
                        }
                    }
                }
            })
            Name (LED1, Package (0x02)
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x03)
                {
                    Package (0x02)
                    {
                        "label",
                        "green:power"
                    },

                    Package (0x02)
                    {
                        "linux,default-trigger",
                        "default-on"
                    },

                    Package (0x02)
                    {
                        "gpios",
                        Package (0x04)
                        {
                            ^LEDS,
                            One,
                            Zero,
                            Zero
                        }
                    }
                }
            })
            Name (LED2, Package (0x02)
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x03)
                {
                    Package (0x02)
                    {
                        "label",
                        "red:user"
                    },

                    Package (0x02)
                    {
                        "linux,default-trigger",
                        "none"
                    },

                    Package (0x02)
                    {
                        "gpios",
                        Package (0x04)
                        {
                            ^LEDS,
                            One,
                            One,
                            One
                        }
                    }
                }
            })
        }

        Scope (\_SB.GPI0)
        {
            Name (GPIN, Package (0x20)
            {
                "GPIO043",
                "PIN_18",
                "PIN_22",
                "PIN_32",
                "GPIO047",
                "GPIO048",
                "GPIO049",
                "GPIO050",
                "GPIO051",
                "GPIO052",
                "GPIO053",
                "GPIO054",
                "PIN_28",
                "PIN_27",
                "GPIO057",
                "GPIO058",
                "GPIO059",
                "GPIO060",
                "PIN_5",
                "PIN_3",
                "GPIO063",
                "GPIO064",
                "GPIO065",
                "GPIO066",
                "GPIO067",
                "GPIO068",
                "GPIO069",
                "GPIO070",
                "PIN_7",
                "GPIO072",
                "GPIO073",
                "GPIO074"
            })
        }

        Scope (\_SB.GPI1)
        {
            Name (GPIN, Package (0x20)
            {
                "GPIO075",
                "PIN_29",
                "GPIO077",
                "PIN_31",
                "PIN_33",
                "PIN_37",
                "GPIO081",
                "GPIO082",
                "GPIO083",
                "GPIO084",
                "GPIO085",
                "GPIO086",
                "GPIO087",
                "GPIO088",
                "GPIO089",
                "PIN_36",
                "PIN_12",
                "PIN_35",
                "PIN_38",
                "PIN_40",
                "PIN_11",
                "PIN_13",
                "GPIO097",
                "GPIO098",
                "GPIO099",
                "GPIO100",
                "GPIO101",
                "GPIO102",
                "PIN_8",
                "PIN_10",
                "PIN_15",
                "PIN_16"
            })
        }

        Scope (\_SB.GPI2)
        {
            Name (GPIN, Package (0x20)
            {
                "GPIO107",
                "GPIO108",
                "GPIO109",
                "GPIO110",
                "GPIO111",
                "GPIO112",
                "GPIO113",
                "GPIO114",
                "GPIO115",
                "GPIO116",
                "GPIO117",
                "GPIO118",
                "GPIO119",
                "GPIO120",
                "GPIO121",
                "GPIO122",
                "GPIO123",
                "GPIO124",
                "GPIO125",
                "GPIO126",
                "GPIO127",
                "GPIO128",
                "GPIO129",
                "GPIO130",
                "GPIO131",
                "GPIO132",
                "GPIO133",
                "GPIO134",
                "GPIO135",
                "GPIO136",
                "GPIO137",
                "PIN_21"
            })
        }

        Scope (\_SB.GPI3)
        {
            Name (GPIN, Package (0x11)
            {
                "PIN_24",
                "PIN_26",
                "PIN_19",
                "PIN_23",
                "GPIO143",
                "GPIO144",
                "GPIO145",
                "GPIO146",
                "GPIO147",
                "GPIO148",
                "GPIO149",
                "GPIO150",
                "GPIO151",
                "GPIO152",
                "GPIO153",
                "DP2_DIGON",
                "DP2_BLON"
            })
        }

        Scope (\_SB.GPI4)
        {
            Name (GPIN, Package (0x20)
            {
                "GPIO001",
                "GPIO002",
                "GPIO003",
                "GPIO004",
                "GPIO005",
                "GPIO006",
                "GPIO007",
                "GPIO008",
                "GPIO009",
                "GPIO010",
                "GPIO011",
                "GPIO012",
                "GPIO013",
                "GPIO014",
                "GPIO025",
                "GPIO026",
                "GPIO027",
                "GPIO028",
                "GPIO029",
                "GPIO030",
                "GPIO031",
                "GPIO032",
                "GPIO033",
                "GPIO034",
                "GPIO035",
                "GPIO036",
                "GPIO037",
                "GPIO038",
                "GPIO039",
                "GPIO040",
                "GPIO041",
                "GPIO042"
            })
        }

        Scope (\_SB.GPI5)
        {
            Name (GPIN, Package (0x0A)
            {
                "GPIO015",
                "GPIO016",
                "GPIO017",
                "GPIO018",
                "GPIO019",
                "GPIO020",
                "GPIO021",
                "GPIO022",
                "GPIO023",
                "GPIO024"
            })
        }

        Device (ERTC)
        {
            Name (_HID, "ERTC0000")  // _HID: Hardware ID
            Name (_UID, Zero)  // _UID: Unique ID
            Name (_STA, Zero)  // _STA: Status
            Mutex (RTMX, 0x00)
            OperationRegion (I2CA, SystemMemory, 0x04040000, 0x0100)
            Field (I2CA, DWordAcc, NoLock, Preserve)
            {
                CR,     32,
                SR,     32,
                AR,     32,
                DR,     32,
                ISR,    32,
                TSR,    32,
                SMPR,   32,
                TOR,    32,
                IMR,    32,
                IER,    32,
                IDR,    32,
                GFCR,   32
            }

            Method (_INI, 0, NotSerialized)  // _INI: Initialize
            {
                REST ()
            }

            Method (REST, 0, Serialized)
            {
                IDR = 0x02FF
                Local0 = CR /* \_SB_.ERTC.CR__ */
                Local0 &= 0xFFFFFFFFFFFFFFEF
                Local0 |= 0x40
                CR = Local0
                TSR = Zero
                Local0 = ISR /* \_SB_.ERTC.ISR_ */
                ISR = Local0
                Local0 = SR /* \_SB_.ERTC.SR__ */
                SR = Local0
            }

            Method (STAT, 0, Serialized)
            {
                Local0 = CR /* \_SB_.ERTC.CR__ */
                If (!(Local0 & 0x04))
                {
                    CR = (Local0 | 0x04)
                }

                CLRB ()
                Local1 = 0x000F4240
                While (Local1)
                {
                    Local0 = SR /* \_SB_.ERTC.SR__ */
                    If (!(Local0 & 0x0100))
                    {
                        Break
                    }

                    Local1--
                }

                If ((Local1 == Zero))
                {
                    Return (0x02)
                }

                SETB ()
                Return (Zero)
            }

            Method (STOP, 0, Serialized)
            {
                CLRB ()
                CLRF ()
            }

            Method (READ, 4, Serialized)
            {
                If ((Arg1 == Zero))
                {
                    Return (Zero)
                }

                If ((Arg1 > 0x10))
                {
                    TSR = 0x11
                }
                Else
                {
                    TSR = Arg1
                }

                Local0 = Arg3
                Local0 = CR /* \_SB_.ERTC.CR__ */
                Local0 |= One
                CR = Local0
                AR = (Arg0 & 0x03FF)
                Local3 = Zero
                While ((Arg1 != Zero))
                {
                    Local0 = ISR /* \_SB_.ERTC.ISR_ */
                    ISR = Local0
                    If ((Local0 & 0x08))
                    {
                        Return (0x02)
                    }

                    If ((Local0 & 0x04))
                    {
                        Return (One)
                    }

                    Local0 &= 0xFFFFFFFFFFFFFFFD
                    Local0 &= 0xFFFFFFFFFFFFFFFE
                    If ((Local0 != Zero))
                    {
                        Return (One)
                    }

                    If ((Arg1 <= 0x10))
                    {
                        Local1 = One
                    }
                    Else
                    {
                        Local1 = Zero
                    }

                    If ((Local1 == One))
                    {
                        If ((SR & 0x20))
                        {
                            Arg2 [Local3] = DR /* \_SB_.ERTC.DR__ */
                            Local3 += One
                            Arg1 -= One
                        }

                        Continue
                    }

                    Local4 = TSR /* \_SB_.ERTC.TSR_ */
                    If ((Local4 != One))
                    {
                        Continue
                    }

                    Local5 = (Arg1 - 0x10)
                    If ((Local5 > 0x10))
                    {
                        TSR = 0x11
                    }
                    Else
                    {
                        TSR = Local5
                    }

                    Local5 = 0x10
                    While ((Local5 != Zero))
                    {
                        Arg2 [Local3] = DR /* \_SB_.ERTC.DR__ */
                        Local3 += One
                        Arg1 -= One
                        Local5 -= One
                    }
                }

                Return (Zero)
            }

            Method (WRIT, 4, Serialized)
            {
                If ((Arg1 == Zero))
                {
                    Return (Zero)
                }

                Local0 = Arg3
                Local0 = IER /* \_SB_.ERTC.IER_ */
                Local0 |= One
                IER = Local0
                Local0 = CR /* \_SB_.ERTC.CR__ */
                Local0 &= 0xFFFFFFFFFFFFFFFE
                CR = Local0
                Local0 = ISR /* \_SB_.ERTC.ISR_ */
                ISR = Local0
                TSR = Zero
                AR = (Arg0 & 0x03FF)
                Local0 = Zero
                Local1 = Arg1
                DR = DerefOf (Arg2 [Local0])
                Local0++
                Local1--
                While (One)
                {
                    If ((Local1 <= 0x0F))
                    {
                        Local2 = One
                        Local3 = Local1
                    }
                    Else
                    {
                        Local2 = Zero
                        Local3 = 0x0F
                    }

                    Local4 = Local3
                    While ((Local4 > Zero))
                    {
                        DR = DerefOf (Arg2 [Local0])
                        Local1--
                        Local4--
                        Local0++
                    }

                    If (Local2)
                    {
                        TSR = (Local3 + One)
                    }
                    Else
                    {
                        TSR = Local3
                    }

                    Local5 = 0x000F4240
                    While (One)
                    {
                        Local6 = ISR /* \_SB_.ERTC.ISR_ */
                        ISR = Local6
                        Local6 &= 0xFFFFFFFFFFFFFFFD
                        Local5--
                        If (((Local5 == Zero) || (Local6 != Zero)))
                        {
                            Break
                        }
                    }

                    If ((Local5 == Zero))
                    {
                        Return (0x02)
                    }

                    If ((Local6 & 0xFFFFFFFFFFFFFFFE))
                    {
                        If ((Local6 & 0x08))
                        {
                            Return (0x02)
                        }

                        If ((Local6 & 0x40))
                        {
                            CLRF ()
                        }

                        Return (One)
                    }

                    If (Local2)
                    {
                        Return (Zero)
                    }
                }

                Return (Zero)
            }

            Method (CKSB, 1, Serialized)
            {
                Local0 = SizeOf (Arg0)
                Local1 = Zero
                Local2 = Zero
                While ((Local1 < Local0))
                {
                    If ((Local1 != One))
                    {
                        Mid (Arg0, Local1, One, Local3)
                        Local2 += ToInteger (Local3)
                    }

                    Local1++
                }

                Return ((0x0100 - (Local2 & 0xFF)))
            }

            Method (CLRB, 0, Serialized)
            {
                Local0 = CR /* \_SB_.ERTC.CR__ */
                If ((Local0 & 0x10))
                {
                    CR = (Local0 & 0xFFFFFFFFFFFFFFEF)
                }
            }

            Method (SETB, 0, Serialized)
            {
                Local0 = CR /* \_SB_.ERTC.CR__ */
                If (!(Local0 & 0x10))
                {
                    CR = (Local0 | 0x10)
                }
            }

            Method (CLRF, 0, Serialized)
            {
                Local0 = CR /* \_SB_.ERTC.CR__ */
                CR = (Local0 | 0x40)
                While ((CR & 0x40)){}
            }

            Method (CAFG, 0, Serialized)
            {
                Local0 = Buffer (One){}
                Local1 = Buffer (0x02)
                    {
                         0x01                                             // .
                    }
                CreateByteField (Local0, Zero, CTL2)
                CTL2 &= 0xFFFFFFFFFFFFFFF7
                CreateByteField (Local1, One, DATA)
                DATA = CTL2 /* \_SB_.ERTC.CAFG.CTL2 */
                If ((WRIT (0x51, SizeOf (Local1), Local1, One) != Zero))
                {
                    Return (One)
                }

                Return (Zero)
            }
        }

        Device (PVC0)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x03)  // _UID: Unique ID
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                PinGroupFunction (Exclusive, 0x0000, "\\_SB.MUX1", 0x00,
                    "gpio001_mkey_en", ResourceConsumer, ,)
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI4", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x0000
                    }
            })
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x09)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "vgfx_power"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^PVC0,
                            Zero,
                            Zero,
                            Zero
                        }
                    },

                    Package (0x02)
                    {
                        "regulator-always-on",
                        One
                    },

                    Package (0x02)
                    {
                        "regulator-pull-down",
                        One
                    },

                    Package (0x02)
                    {
                        "enable-active-high",
                        One
                    },

                    Package (0x02)
                    {
                        "off-on-delay-us",
                        0x3A98
                    }
                }
            })
        }

        Device (PVC2)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x05)  // _UID: Unique ID
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                PinGroupFunction (Exclusive, 0x0000, "\\_SB.MUX1", 0x00,
                    "wlan_pwren", ResourceConsumer, ,)
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI4", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x000C
                    }
            })
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x09)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "vdd_3v3_pcie"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^PVC2,
                            Zero,
                            Zero,
                            Zero
                        }
                    },

                    Package (0x02)
                    {
                        "regulator-always-on",
                        One
                    },

                    Package (0x02)
                    {
                        "regulator-pull-down",
                        One
                    },

                    Package (0x02)
                    {
                        "enable-active-high",
                        One
                    },

                    Package (0x02)
                    {
                        "off-on-delay-us",
                        0x3A98
                    }
                }
            })
        }

        Device (PVC3)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x06)  // _UID: Unique ID
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                PinGroupFunction (Exclusive, 0x0000, "\\_SB.MUX1", 0x00,
                    "phy2_pwr_en", ResourceConsumer, ,)
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI5", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x0007
                    }
            })
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x09)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "gbe2_power_3v3"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^PVC3,
                            Zero,
                            Zero,
                            Zero
                        }
                    },

                    Package (0x02)
                    {
                        "regulator-always-on",
                        One
                    },

                    Package (0x02)
                    {
                        "regulator-pull-down",
                        One
                    },

                    Package (0x02)
                    {
                        "enable-active-high",
                        One
                    },

                    Package (0x02)
                    {
                        "off-on-delay-us",
                        0x3A98
                    }
                }
            })
        }

        Device (PVC4)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x07)  // _UID: Unique ID
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                PinGroupFunction (Exclusive, 0x0000, "\\_SB.MUX1", 0x00,
                    "lom_pwren", ResourceConsumer, ,)
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI4", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x0009
                    }
            })
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x09)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "gbe1_power_3v3"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^PVC4,
                            Zero,
                            Zero,
                            Zero
                        }
                    },

                    Package (0x02)
                    {
                        "regulator-always-on",
                        One
                    },

                    Package (0x02)
                    {
                        "regulator-pull-down",
                        One
                    },

                    Package (0x02)
                    {
                        "enable-active-high",
                        One
                    },

                    Package (0x02)
                    {
                        "off-on-delay-us",
                        0x3A98
                    }
                }
            })
        }

        Device (VTP0)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x22)  // _UID: Unique ID
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                PinGroupFunction (Exclusive, 0x0000, "\\_SB.MUX1", 0x00,
                    "tpm_pwr_en", ResourceConsumer, ,)
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI5", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x0008
                    }
            })
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x08)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "vdd_tpm_pwr_en"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^VTP0,
                            Zero,
                            Zero,
                            One
                        }
                    },

                    Package (0x02)
                    {
                        "regulator-always-on",
                        One
                    },

                    Package (0x02)
                    {
                        "regulator-pull-down",
                        One
                    },

                    Package (0x02)
                    {
                        "off-on-delay-us",
                        0x3A98
                    }
                }
            })
        }

        Device (VBP0)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x25)  // _UID: Unique ID
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI0", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x001E
                    }
            })
            Name (_DSD, Package (0x04)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x08)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "vdd_3v3_bkey"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^VBP0,
                            Zero,
                            Zero,
                            Zero
                        }
                    },

                    Package (0x02)
                    {
                        "vin-supply",
                        ^VBR0
                    },

                    Package (0x02)
                    {
                        "regulator-always-on",
                        One
                    },

                    Package (0x02)
                    {
                        "enable-active-high",
                        One
                    }
                },

                ToUUID ("dbb8e3e6-5886-4ba6-8795-1319f52a966b") /* Hierarchical Data Extension */,
                Package (0x03)
                {
                    Package (0x02)
                    {
                        "regulator-state-standby",
                        "RGS0"
                    },

                    Package (0x02)
                    {
                        "regulator-state-mem",
                        "RGS0"
                    },

                    Package (0x02)
                    {
                        "regulator-state-disk",
                        "RGS0"
                    }
                }
            })
            Name (RGS0, Package (0x02)
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x01)
                {
                    Package (0x02)
                    {
                        "regulator-off-in-suspend",
                        One
                    }
                }
            })
        }

        Device (VBR0)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x26)  // _UID: Unique ID
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI0", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x001F
                    }
            })
            Name (_DSD, Package (0x04)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x07)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "vdd_bkey_reset"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x001B7740
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x001B7740
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^VBR0,
                            Zero,
                            Zero,
                            Zero
                        }
                    },

                    Package (0x02)
                    {
                        "regulator-pull-down",
                        One
                    },

                    Package (0x02)
                    {
                        "enable-active-high",
                        One
                    }
                },

                ToUUID ("dbb8e3e6-5886-4ba6-8795-1319f52a966b") /* Hierarchical Data Extension */,
                Package (0x03)
                {
                    Package (0x02)
                    {
                        "regulator-state-standby",
                        "RGS0"
                    },

                    Package (0x02)
                    {
                        "regulator-state-mem",
                        "RGS0"
                    },

                    Package (0x02)
                    {
                        "regulator-state-disk",
                        "RGS0"
                    }
                }
            })
            Name (RGS0, Package (0x02)
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x01)
                {
                    Package (0x02)
                    {
                        "regulator-off-in-suspend",
                        One
                    }
                }
            })
        }

        Device (VUF0)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x27)  // _UID: Unique ID
            Method (_STA, 0, Serialized)  // _STA: Status
            {
                If (Zero)
                {
                    Return (0x0B)
                }

                Return (Zero)
            }

            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI4", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x000D
                    }
            })
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x07)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "vdd_5v0_ufs"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x004C4B40
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x004C4B40
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^VUF0,
                            Zero,
                            Zero,
                            One
                        }
                    },

                    Package (0x02)
                    {
                        "regulator-pull-down",
                        One
                    },

                    Package (0x02)
                    {
                        "off-on-delay-us",
                        0x3A98
                    }
                }
            })
        }

        Device (VUS0)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x28)  // _UID: Unique ID
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI4", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x001D
                    }
            })
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x09)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "vdd_usb_drive_vbus0"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x004C4B40
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x004C4B40
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^VUS0,
                            Zero,
                            Zero,
                            Zero
                        }
                    },

                    Package (0x02)
                    {
                        "regulator-always-on",
                        One
                    },

                    Package (0x02)
                    {
                        "regulator-pull-down",
                        One
                    },

                    Package (0x02)
                    {
                        "enable-active-high",
                        One
                    },

                    Package (0x02)
                    {
                        "off-on-delay-us",
                        0x3A98
                    }
                }
            })
        }

        Device (VWL0)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x23)  // _UID: Unique ID
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI5", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x0004
                    }
            })
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x08)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "vdd_wl_radio_disable_l"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^VWL0,
                            Zero,
                            Zero,
                            One
                        }
                    },

                    Package (0x02)
                    {
                        "regulator-always-on",
                        One
                    },

                    Package (0x02)
                    {
                        "regulator-pull-down",
                        One
                    },

                    Package (0x02)
                    {
                        "off-on-delay-us",
                        0x3A98
                    }
                }
            })
        }

        Device (VBT0)
        {
            Name (_HID, "PRP0001")  // _HID: Hardware ID
            Name (_UID, 0x24)  // _UID: Unique ID
            Name (_STA, 0x0B)  // _STA: Status
            Name (_CRS, ResourceTemplate ()  // _CRS: Current Resource Settings
            {
                GpioIo (Exclusive, PullNone, 0x0000, 0x0000, IoRestrictionOutputOnly,
                    "\\_SB.GPI5", 0x00, ResourceConsumer, ,
                    )
                    {   // Pin list
                        0x0005
                    }
            })
            Name (_DSD, Package (0x02)  // _DSD: Device-Specific Data
            {
                ToUUID ("daffd814-6eba-4d8c-8a91-bc9bbf4aa301") /* Device Properties for _DSD */,
                Package (0x08)
                {
                    Package (0x02)
                    {
                        "compatible",
                        "regulator-fixed"
                    },

                    Package (0x02)
                    {
                        "regulator-name",
                        "vdd_bt_radio_disable_l"
                    },

                    Package (0x02)
                    {
                        "regulator-min-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "regulator-max-microvolt",
                        0x00325AA0
                    },

                    Package (0x02)
                    {
                        "gpio",
                        Package (0x04)
                        {
                            ^VBT0,
                            Zero,
                            Zero,
                            One
                        }
                    },

                    Package (0x02)
                    {
                        "regulator-always-on",
                        One
                    },

                    Package (0x02)
                    {
                        "regulator-pull-down",
                        One
                    },

                    Package (0x02)
                    {
                        "off-on-delay-us",
                        0x3A98
                    }
                }
            })
        }

        Name (M98S, Zero)
        Device (MAXM)
        {
            Name (_HID, "MX98357A")  // _HID: Hardware ID
            Name (_DDN, "Maxim Integrated 98357A Amplifier")  // _DDN: DOS Device Name
            Name (_UID, Zero)  // _UID: Unique ID
            Name (_CCA, Zero)  // _CCA: Cache Coherency Attribute
            Method (_STA, 0, Serialized)  // _STA: Status
            {
                If ((M98S == One))
                {
                    Return (0x0B)
                }
                Else
                {
                    Return (Zero)
                }
            }
        }
    }
}
