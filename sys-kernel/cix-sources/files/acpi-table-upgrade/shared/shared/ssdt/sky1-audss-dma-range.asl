DefinitionBlock ("", "SSDT", 2, "CIXTEK", "S1DMAR", 0x00000001)
{
    /*
     * P1 TRM Part 2 section 14.1.4.1. Only DDR is allocatable here.
     * Keep the separate peripheral register view in DMA1._DSD.
     *
     * Linux retains address translation offsets from producer descriptors
     * when constructing dma_range_map.  Keep this descriptor form aligned
     * with that parser until the ACPI _DMA consumer example and Linux
     * resource handling are reconciled upstream.
     */
    External (\_SB.DMA1, DeviceObj)

    Scope (\_SB.DMA1)
    {
        Name (_DMA, ResourceTemplate ()
        {
            QWordMemory (ResourceProducer, PosDecode, MinFixed, MaxFixed, NonCacheable, ReadWrite,
                0x0000000000000000, // Granularity
                0x0000000030000000, // Device address minimum
                0x000000006FFFFFFF, // Device address maximum
                0x0000000090000000, // CPU minus device address
                0x0000000040000000, // Length
                ,, , AddressRangeMemory, TypeStatic)
        })
    }
}
