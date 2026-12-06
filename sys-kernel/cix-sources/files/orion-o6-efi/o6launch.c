/* EFI launcher for stock Radxa Orion O6 1.2.4.
 * GPL-3.0-or-later, as required for a GRUB module.
 */
#include <grub/command.h>
#include <grub/dl.h>
#include <grub/efi/efi.h>
#include <grub/env.h>
#include <grub/misc.h>

GRUB_MOD_LICENSE ("GPLv3+");

#define AUDIO_START 0xcde00000ULL
#define AUDIO_PAGES 0x2200
#define AUDIO_END (AUDIO_START + AUDIO_PAGES * 4096ULL)
#define AUDIO_EFI_TYPE 0x80004358U
#define EFI_MEMORY_SP 0x00040000ULL
#define U64_MAX_VALUE (~(grub_uint64_t) 0)
#define ARG_COUNT(a) ((int) (sizeof (a) / sizeof ((a)[0])))

static int attempted;

static void __attribute__ ((noreturn))
stop_boot (const char *reason)
{
  if (reason)
    {
      grub_print_error ();
      grub_printf ("O6-BOOT-REFUSED: %s\n", reason);
    }
  else
    grub_printf ("O6-BOOT-CANCELLED\n");
  grub_printf ("Stopped. Use the independent operator-controlled reset and known-good fallback.\n");
  for (;;)
    grub_efi_stall (1000000);
}

static int
matches_smbios (char *type, char *offset, const char *expected)
{
  char *argv[] = { "--type", type, "--get-string", offset, "--set", "o6_identity" };
  const char *value;

  grub_env_unset ("o6_identity");
  if (grub_command_execute ("smbios", ARG_COUNT (argv), argv))
    return 0;
  value = grub_env_get ("o6_identity");
  return value && !grub_strcmp (value, expected);
}

static int
aperture_map_ok (int claimed)
{
  static grub_efi_memory_descriptor_t memory[3277] __attribute__ ((aligned (8)));
  grub_efi_uintn_t size = sizeof (memory), stride = 0, i;
  grub_efi_uint32_t version = 0;
  unsigned int matches = 0;

  if (grub_efi_get_memory_map (&size, memory, 0, &stride, &version) != 1
      || !size || size > sizeof (memory) || stride < sizeof (memory[0])
      || size % stride || version != 1)
    return 0;

  for (i = 0; i < size; i += stride)
    {
      grub_efi_memory_descriptor_t desc;
      grub_uint64_t end;
      grub_memcpy (&desc, (const char *) memory + i, sizeof (desc));
      if (!desc.num_pages)
        {
          if (desc.type == AUDIO_EFI_TYPE)
            return 0;
          continue;
        }
      if (desc.num_pages > (U64_MAX_VALUE - desc.physical_start) / 4096)
        return 0;
      end = desc.physical_start + desc.num_pages * 4096;
      if (desc.physical_start >= AUDIO_END || end <= AUDIO_START)
        {
          if (desc.type == AUDIO_EFI_TYPE)
            return 0;
          continue;
        }

      if (++matches != 1 || (desc.physical_start & 4095)
          || !(desc.attribute & GRUB_EFI_MEMORY_WB)
          || (desc.attribute & (GRUB_EFI_MEMORY_RUNTIME | EFI_MEMORY_SP)))
        return 0;
      if (claimed)
        {
          if (desc.type != AUDIO_EFI_TYPE || desc.physical_start != AUDIO_START || end != AUDIO_END)
            return 0;
        }
      else if (desc.type != GRUB_EFI_CONVENTIONAL_MEMORY
               || desc.physical_start > AUDIO_START || end < AUDIO_END)
        return 0;
    }

  return matches == 1;
}

static grub_err_t
o6launch (grub_command_t cmd __attribute__ ((unused)), int argc, char **argv)
{
  char *search[] = { "--fs-uuid", "--set=root", 0 };
  char *hash[] = { "--hash", "sha256", "--check", "(memdisk)/boot/grub/payload.sha256" };
  char *linux_argv[65]; /* Image, root argument and up to 63 site arguments. */
  int i;
  char *initrd_argv[] = { 0 };
  grub_efi_physical_address_t address = AUDIO_START;
  grub_efi_boot_services_t *boot_services;
  grub_efi_status_t status;

  if (!argc || grub_strcmp (argv[0], "BOOT-O6"))
    stop_boot (0);
  if (argc < 5 || argc - 3 > ARG_COUNT (linux_argv))
    stop_boot ("invalid embedded launch configuration");
  if (attempted++)
    stop_boot ("another launch was already attempted in this EFI session");
  if (!matches_smbios ("2", "5", "Radxa Orion O6")
      || !matches_smbios ("0", "4", "Radxa Computer (Shenzhen) Co., Ltd.")
      || !matches_smbios ("0", "5", "1.2.4"))
    stop_boot ("SMBIOS does not identify stock Radxa Orion O6 firmware 1.2.4");
  if (!grub_efi_system_table || !grub_efi_system_table->boot_services)
    stop_boot ("EFI Boot Services unavailable");
  if (!aperture_map_ok (0))
    stop_boot ("EFI aperture not wholly Conventional WB memory, or OS-loader type already present");

  /* Bypass GRUB's page tracking so its exit path cannot free this allocation.
     The aperture is never read or written. Even a failed attempt keeps it
     reserved until the operator resets: firmware FreePages may poison it. */
  boot_services = grub_efi_system_table->boot_services;
  status = boot_services->allocate_pages (GRUB_EFI_ALLOCATE_ADDRESS,
                                            (grub_efi_memory_type_t) AUDIO_EFI_TYPE,
                                            AUDIO_PAGES, &address);
  if (status != GRUB_EFI_SUCCESS)
    {
      grub_printf ("O6-EFI-ALLOCATE-PAGES-STATUS: 0x%" PRIxGRUB_UINT64_T "\n", (grub_uint64_t) status);
      stop_boot ("EFI AllocateAddress refused the HiFi5 aperture");
    }
  if (address != AUDIO_START || !aperture_map_ok (1))
    stop_boot ("EFI claim did not produce the exact HiFi5 descriptor");

  grub_printf ("O6-HIFI5-EFI-CLAIMED: 0xcde00000-0xcfffffff type=0x80004358\n");
  search[2] = argv[1];
  linux_argv[0] = argv[2];
  initrd_argv[0] = argv[3];
  for (i = 4; i < argc; i++)
    linux_argv[i - 3] = argv[i];
  if (grub_command_execute ("search", ARG_COUNT (search), search))
    stop_boot ("expected FAT ESP not found");
  if (grub_command_execute ("hashsum", ARG_COUNT (hash), hash))
    stop_boot ("Image or initrd differs from the embedded manifest");
  if (grub_command_execute ("linux", argc - 3, linux_argv))
    stop_boot ("verified Image could not be staged");
  if (grub_command_execute ("initrd", ARG_COUNT (initrd_argv), initrd_argv))
    stop_boot ("verified initrd could not be staged");
  if (!aperture_map_ok (1))
    stop_boot ("EFI claim changed while staging the boot payload");

  grub_printf ("O6-IMAGE-AND-INITRD-LOADED HIFI5-EFI-CLAIM-CONFIRMED\n");
  grub_printf ("O6-EFI-HANDOFF\n");
  grub_command_execute ("boot", 0, 0);
  stop_boot ("the kernel handoff returned");
}

static grub_command_t command;

GRUB_MOD_INIT (o6launch)
{
  command = grub_register_command ("o6launch", o6launch, "", "Launch a protected O6 Image once.");
}

GRUB_MOD_FINI (o6launch)
{
  grub_unregister_command (command);
}
