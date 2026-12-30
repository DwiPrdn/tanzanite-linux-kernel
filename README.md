# Tanzanite Linux 6.12.30 Dualboot Kernel Builder (Slot B)

Experimental **Linux `6.12.30`** kernel + **MT6789 / `tanzanite`** device modules builder (`boot_b.img` & `vendor_boot_b.img`) for the **Redmi Note 14 4G (`tanzanite`, Helio G99-Ultra / Mali-G57 MC2)**, automatically built via GitHub Actions from official `MiCode/*@tanzanite-w-oss` sources.

> **Key highlight:** This **`6.12.30`** kernel boots **directly on top of HyperOS 2 firmware (stock `5.10` kernel + `5.10` `dtbo`)** without touching Android partitions (`Slot _a`) or bootloader/firmware partitions.

---

## Dualboot Architecture (Slot A Untouched)

- **Slot `_a` (Android — Untouched)**: Stock/custom Android + `5.10` kernel + HyperOS 2 firmware + `super` + `userdata`.
- **Slot `_b` (Native Linux)**:
  - `boot_b.img` (Header v4): Linux `6.12.30` `Image.gz` + BusyBox initramfs (`initramfs/init`).
  - `vendor_boot_b.img` (Header v4): `mt6789-dttable.img` + 310+ MT6789/`tanzanite` `.ko` device modules.
- **Rootfs**: Boots from a dedicated UFS Linux partition (`PARTNAME=linux`, `ext4`, e.g. Ubuntu 26.04 LTS `arm64`) with automatic fallback to MicroSD partition 2 (`/dev/mmcblk0p2`). If neither rootfs is present, it drops cleanly into a **USB RNDIS rescue shell** at `10.15.19.82` (`telnet 10.15.19.82`).

### Hardware Status on Linux 6.12 (`Slot _b`)
- **24/7 Stability & Reboot**: `mtk_wdt` hardware watchdog + `systemd`, `syscon-reboot-mode` (`reboot bootloader` directly into Fastboot), USB RNDIS SSH + NAT networking.
- **AMOLED Display 1080×2400 @ 120 Hz / 90 Hz / 60 Hz**: `mediatek_drm_v1` + `panel-o7-38-0c-0a-dsc-vdo` + `mtk-emi` + `mmqos-mt6789` + `/dev/fb0` fbdev console + Wayland (GNOME / Weston) + native `/sys/class/backlight/lcd-backlight` brightness bridge.
- **Touchscreen & Keys**: FocalTech `ft3519t` (10-finger AMOLED multitouch) + `mtk-pmic-keys`.
- **CPUFreq**: Dynamic `schedutil` scaling via `mediatek-cpufreq-hw` (`500 MHz – 2.0 GHz` little cluster, `725 MHz – 2.2 GHz` big cluster).
- **Mali-G57 MC2 GPU**: Mainline `Panfrost` (`OpenGL 3.1 / GLES 3.1`, Mesa 26) + `1.1 GHz @ 0.90 V` boost (`Vsram_gpu` → `Vgpu` → `MFGPLL` power sequencing).
- **Storage, Connectivity, Audio, USB-C**: Mainline `ufs-mediatek` + `mtk_mmc`, Fuel Gauge `mt6358-battery` + `hq_fg_class`, Audio `mt6789-mt6366` + dual stereo SmartPA `snd-soc-sipa`, Sub-PMIC & USB-C PD/OTG SouthChip `subpmic` (`sc660x`) + `tcpc_sc660x` + `rt_pd_manager`, Wi-Fi/BT `wmt_drv` + `wlan_drv_gen4m_6789` + `bt_drv_connac1x`.

---

## Reference Guide: Porting This 6.12 Kernel to Android (`tanzanite`)

This repository targets **native Linux on Slot `_b`** (not a drop-in Android boot image). However, it already solves **~70% of the hardest bring-up work** required to boot Linux `6.12` on top of HyperOS 2 (`5.10`) firmware.

If you want to use this repository as a reference for **Android on kernel `6.12`** for `tanzanite`, here is the full breakdown:

### 1. What You Can Reuse Directly (100%)

1. **`mt6789.dtb` + `dt_table` + Dummy `/pe4` Node Trick** (see `.github/workflows/build-linux-6.12.yml`):
   - HyperOS 2 `lk` automatically overlays the stock (`5.10`) `dtbo` partition onto the DTB inside `vendor_boot`.
   - In the `6.12` DTB, the `pe4` `__fixups__` symbol was removed, causing `lk` to panic/fail boot unless a dummy `pe4: pe4 { status = "disabled"; };` node exists under the root of `mt6789.dts`.
   - Base `mt6789.dtb` must be compiled with `dtc -@` (preserving symbols) and wrapped in an Android `dt_table` container (`magic 0xd7b7ab1e`, `page=2048`, `id=0`, `rev=0`).
2. **Exact `tanzanite` `mkbootimg` Header v4 Memory Layout**:
   - `boot.img`: `--header_version 4 --os_version 16.0.0 --os_patch_level 2026-02`
   - `vendor_boot.img`: `--header_version 4 --pagesize 4096 --base 0x40000000 --kernel_offset 0x00000000 --ramdisk_offset 0x26f00000 --tags_offset 0x07c80000 --dtb_offset 0x07c80000`
3. **Zero-Bazel/Kleaf MiCode `tanzanite-w-oss` Build Pipeline**:
   - `scripts/build_mtk_ddk_modules.py` parses `BUILD.bazel` (`define_mgk_ddk_ko` & `ddk_headers`) across `MTK_kernel_device_modules` and `MTK_kernel_modules`, then compiles them in topological `ko_deps` order (`KBUILD_EXTRA_SYMBOLS`) using standard Kbuild + Clang.
   - Includes all required MiCode source fixes:
     - Closing the missing quote in `Kconfig.ext` (`kswapd_aff/Kconfig`).
     - Fixing `#include "../../mtk_panel_ext.h"` path in `mi_panel_ext.h`.
     - Stubbing `IPI_OUT_TP_PS` + dummy `fw_sample.i` / pramboot in the `FT3519T` touchscreen driver.
     - Passing `-DCONFIG_BUILD_TARGET_TANZANITE=1` so Xiaomi's `tanzanite` Wi-Fi TX power table in `rlm_txpwr_init.h` compiles into `wlan_drv_gen4m_6789.ko`.
4. **Verified `tanzanite` Hardware Map**:
   - **AMOLED Panel**: `panel-o7-38-0c-0a-dsc-vdo` + `mediatek_drm_v1` (requires `mtk-emi`, `mtk-emibus-icc`, `mtk-dvfsrc-*`, `pwm-mtk-disp`, and `mmqos-mt6789`, otherwise DRM will not probe).
   - **Touchscreen**: `ft3519t` (FocalTech).
   - **Stereo Speakers**: Dual SmartPA `snd-soc-sipa` (`0x56` & `0x29`) + `mt6358-sound` codec (`nvmem_mtk-devinfo` + `nvmem-mt635x-efuse`) + `mt6789-mt6366`.
   - **Sub-PMIC / Charger / USB-C PD**: SouthChip `sc660x` (`subpmic` @ I2C `5-0061`, `subpmic_charger`, `tcpc_sc660x`, `rt_pd_manager`).
   - **Wi-Fi / Bluetooth**: `wmt_drv` + `wmt_chrdev_wifi` + `wlan_drv_gen4m_6789` + `bt_drv_connac1x`.

---

### 2. What Must Be Changed for an ANDROID Target

1. **Ramdisk & Module Partitions (`vendor_boot` + `vendor_dlkm`)**:
   - Replace BusyBox `initramfs/init` with an Android ramdisk (`first_stage_init` + `fstab.mt6789` + `avb`/`dm-verity` handling).
   - Split first-stage modules into `vendor_boot` and remaining modules into **`vendor_dlkm`** (Android does not load modules from `/lib/modules`).
2. **Restore Android GKI Kernel Configs**:
   - Re-enable mandatory Android features (`SELinux`, `CONFIG_ANDROID_BINDERFS`, `dm-verity`/`dm-crypt`/FBE, `BPF/CGROUP`).
   - Disable `CONFIG_DRM_PANFROST` (unless experimenting with AOSP on Mesa Panfrost + `drm_hwcomposer`).
3. **Proprietary GPU Driver (`mali_kbase` + `ged` + `gpufreq`)**:
   - Remove the `&mali` Panfrost override in `mt6789.dts` and `panfrost_*` patches.
   - Compile `mali_kbase` + `ged` + `gpufreq_v2` from `MTK_kernel_modules/gpu/` to match Android's `libGLES_mali.so` blob.
4. **Android-Only Modules Intentionally Skipped Here**:
   - Must be fixed and compiled for `6.12`:
     - **`ufs-mediatek-mod` (`mi_ufs`)** & **`rpmb`** (Android storage + RPMB).
     - **`mcDrvModule` (MobiCore TEE)** (keystore, fingerprint, encryption, Widevine).
     - **`ccci_md_all` (4G Modem)** + `mddp` (without `wifionly.config`).
     - **`imgsensor` + `camera_isp` + `lens` + `flashlight`** (camera stack).
     - **`scp` + `hf_manager`** (sensor hub: gyro, accelerometer, proximity).
5. **Reality Check on `/vendor` HALs (`5.10` vs `6.12`)**:
   - The hardest part of porting kernel `6.12` to Android is **not the kernel itself, but `/vendor` userspace ABI compatibility**.
   - Closed-source blobs in HyperOS 2 `/vendor` (`hwcomposer`, `libGLES_mali.so`, Audio HAL, Camera HAL, RILD, TEE) were compiled against **`5.10`** kernel ioctls and will likely clash/crash on `6.12`.
   - The most realistic path is using a **`/vendor` from a native `6.12` ROM (Android 16 / HyperOS 3)**, or starting incrementally with an **AOSP/LineageOS GSI** (`drm_hwcomposer` + `Panfrost`) before tackling camera/RIL/TEE.

---

## Verify `boot_b` Kernel Version from Android (`Slot _a`)

You can verify `boot_b`'s kernel version (100% read-only) from a rooted Termux shell on Android Slot `_a`:

```bash
su -c 'echo "Device: $(getprop ro.product.device) | Active Slot: $(getprop ro.boot.slot_suffix)"; echo "=== SLOT A (ACTIVE) ==="; uname -a; echo "=== SLOT B (boot_b) ==="; dd if=/dev/block/by-name/boot_b bs=4096 skip=1 count=4096 2>/dev/null | gzip -dc 2>/dev/null | strings | grep -m1 "Linux version "'
```

---

## Safety Warning & Quick Recovery

> **MANDATORY RULE:** Never touch **Slot `_a`** or firmware/bootloader partitions (`preloader`, `lk_*`, `tee_*`, `gz_*`, `scp_*`, `sspm_*`, `mcupm_*`, `spmfw_*`, `dtbo_*`). Always experiment exclusively on **`boot_b` & `vendor_boot_b`** and back up stock partitions before flashing.

If Slot `_b` fails to boot or bootloops, enter Fastboot and switch back to Android Slot `_a`:

```bash
fastboot --set-active=a
fastboot reboot
```

Kernel `6.12.30` logs from the previous boot can be inspected from Slot `_a` via `/sys/fs/pstore/console-ramoops-0`.
