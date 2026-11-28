# Tanzanite Linux 6.12.30 Dualboot Kernel Builder (Slot B)

Experimental **Linux 6.12.30** kernel + MT6789/tanzanite device modules + MicroSD / USB-RNDIS dualboot `boot_b.img` & `vendor_boot_b.img` builder for **Redmi Note 14 4G (`tanzanite`)**, built cleanly via GitHub Actions from official `MiCode/*@tanzanite-w-oss` sources.

## Dualboot Architecture (Zero Touch to Slot A / ColorOS 17)
- **Slot `_a`**: Untouched ColorOS 17 (`5.10` kernel + HOS 2 firmware + `super` + `userdata`)
- **Slot `_b`**: `boot_b.img` (Linux `6.12.30` + BusyBox initramfs) + `vendor_boot_b.img` (`tanzanite-merged.dtb` + MT6789 `.ko` modules)
- **Rootfs**: MicroSD partition 2 (`/dev/mmcblk0p2`, `ext4`) — if not present yet, boots into an in-RAM **USB RNDIS rescue shell** at `10.15.19.82` (`telnet 10.15.19.82`) for zero-risk kernel verification.

## Quick Recovery
If Slot `_b` fails to boot, enter fastboot and run:
```bash
fastboot --set-active=a
fastboot reboot
```
And check `/sys/fs/pstore/console-ramoops-0` on Slot `_a` for full `6.12.30` boot logs!
