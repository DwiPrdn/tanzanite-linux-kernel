# Tanzanite Linux 6.12.30 Dualboot Kernel Builder (Slot B)

Builder eksperimental **Linux `6.12.30`** + modul perangkat **MT6789 / `tanzanite`** (`boot_b.img` & `vendor_boot_b.img`) untuk **Redmi Note 14 4G (`tanzanite`, Helio G99-Ultra / Mali-G57 MC2)** yang dibuild otomatis lewat GitHub Actions dari source resmi `MiCode/*@tanzanite-w-oss`.

> **Fakta kunci:** Kernel **`6.12.30`** ini berhasil boot **langsung di atas Firmware HyperOS 2 (bawaan kernel `5.10` + `dtbo` 5.10)** tanpa menyentuh partisi Android (`Slot _a`) ataupun firmware bootloader sama sekali.

---

## Arsitektur Dualboot (Slot A 100% Utuh)

- **Slot `_a` (Android — Tidak Disentuh)**: ColorOS / Android bawaan + kernel `5.10` + FW HyperOS 2 + `super` + `userdata`.
- **Slot `_b` (Native Linux)**:
  - `boot_b.img` (Header v4): `Image.gz` Linux `6.12.30` + initramfs BusyBox (`initramfs/init`).
  - `vendor_boot_b.img` (Header v4): `mt6789-dttable.img` + 317 modul `.ko` MT6789/tanzanite.
- **Rootfs**: MicroSD partisi 2 (`/dev/mmcblk0p2`, `ext4`, contoh: Ubuntu 26.04 LTS `arm64`). Jika MicroSD belum dipasang, otomatis masuk ke **USB RNDIS rescue shell** di `10.15.19.82` (`telnet 10.15.19.82`).

### Status Hardware di Linux 6.12 (`Slot _b`)
- **Stabil 24/7**: Watchdog `mtk_wdt` + `systemd`, USB RNDIS SSH + NAT internet.
- **Display AMOLED 1080×2400 @ 120 Hz / 90 Hz / 60 Hz**: `mediatek_drm_v1` + `panel-o7-38-0c-0a-dsc-vdo` + `mtk-emi` + `mmqos-mt6789` + `/dev/fb0` fbdev console + Wayland (`Weston 14`).
- **Touchscreen**: FocalTech `ft3519t` (10-finger AMOLED touch) + `mtk-pmic-keys`.
- **GPU Mali-G57 MC2**: Mainline `Panfrost` (`OpenGL 3.1 / GLES 3.1`, Mesa 26) + boost `1.1 GHz @ 0.90V` (power sequencing `Vsram_gpu` → `Vgpu` → `MFGPLL`).
- **Storage, Konektivitas, Audio, USB-C**: Mainline `ufs-mediatek`, Fuel Gauge `mt6358-battery` + `hq_fg_class`, Audio `mt6789-mt6366` + dual stereo SmartPA `snd-soc-sipa`, Sub-PMIC & USB-C PD/OTG SouthChip `subpmic` (`sc660x`) + `tcpc_sc660x`, WiFi/BT `wmt_drv` + `wlan_drv_gen4m_6789` + `bt_drv_connac1x`.

---

## Panduan Acuan: Kalau Mau Coba Porting Kernel 6.12 Ini ke Android (`tanzanite`)

Kernel di repo ini memang **khusus Linux di Slot `_b`** (tidak bisa langsung dipakai boot Android). **TAPI**, repo ini sudah menyelesaikan **~70% bagian paling sulit** untuk menembus FW HyperOS 2 (`5.10`) menggunakan kernel `6.12`.

Kalau kamu/dev lain mau menjadikan repo ini acuan untuk eksperimen **Android di kernel `6.12`** pada `tanzanite`, ini pembagian lengkapnya:

### 1. Yang BISA Langsung Dicontek 100% dari Repo Ini

1. **Trik DTB `mt6789.dtb` + `dt_table` + Node `/pe4` Dummy** (lihat `.github/workflows/build-linux-6.12.yml`):
   - Bootloader `lk` HyperOS 2 akan otomatis nge-overlay partisi `dtbo` bawaan (`5.10`) ke DTB di dalam `vendor_boot`.
   - Di DTB `6.12`, simbol `__fixups__` `pe4` sudah dihapus sehingga `lk` bakal panic / gagal boot jika tidak ada node `pe4: pe4 { status = "disabled"; };` di root `mt6789.dts`.
   - Base `mt6789.dtb` wajib dikompilasi dengan flag `dtc -@` (simbol utuh) lalu dibungkus container Android `dt_table` (`magic 0xd7b7ab1e`, `page=2048`, `id=0`, `rev=0`).
2. **Layout & Alamat Memori `mkbootimg` Header v4 Persis `tanzanite`**:
   - `boot.img`: `--header_version 4 --os_version 16.0.0 --os_patch_level 2026-02`
   - `vendor_boot.img`: `--header_version 4 --pagesize 4096 --base 0x40000000 --kernel_offset 0x00000000 --ramdisk_offset 0x26f00000 --tags_offset 0x07c80000 --dtb_offset 0x07c80000`
3. **Pipeline Compile MiCode `tanzanite-w-oss` Tanpa Ribet Bazel/Kleaf**:
   - Script `scripts/build_mtk_ddk_modules.py` mem-parsing `BUILD.bazel` (`define_mgk_ddk_ko` & `ddk_headers`) dari `MTK_kernel_device_modules` + `MTK_kernel_modules` lalu mengkompilasinya secara berurutan (topological `ko_deps` + `KBUILD_EXTRA_SYMBOLS`) memakai Kbuild + Clang standar.
   - Termasuk semua patch bug source MiCode yang wajib diterapkan:
     - Tutup kutip yang hilang di `Kconfig.ext` (`kswapd_aff/Kconfig`).
     - Fix path `#include "../../mtk_panel_ext.h"` di `mi_panel_ext.h`.
     - Stub `IPI_OUT_TP_PS` + dummy `fw_sample.i` / pramboot di driver touch `FT3519T`.
     - Wajib pass `-DCONFIG_BUILD_TARGET_TANZANITE=1` agar tabel TX power WiFi Xiaomi `tanzanite` di `rlm_txpwr_init.h` terkompilasi pada `wlan_drv_gen4m_6789.ko`.
4. **Peta Hardware Asli `tanzanite` yang Sudah Terbukti Live**:
   - **Panel AMOLED**: `panel-o7-38-0c-0a-dsc-vdo` + `mediatek_drm_v1` (wajib ada `mtk-emi`, `mtk-emibus-icc`, `mtk-dvfsrc-*`, `pwm-mtk-disp`, dan `mmqos-mt6789` atau DRM tidak akan probe!).
   - **Touchscreen**: `ft3519t` (FocalTech).
   - **Speaker Stereo**: Dual SmartPA `snd-soc-sipa` (`0x56` & `0x29`) + codec `mt6358-sound` (`nvmem_mtk-devinfo` + `nvmem-mt635x-efuse`) + `mt6789-mt6366`.
   - **Sub-PMIC / Charger / USB-C PD**: SouthChip `sc660x` (`subpmic` @ I2C `5-0061`, `subpmic_charger`, `tcpc_sc660x`, `rt_pd_manager`).
   - **WiFi / Bluetooth**: `wmt_drv` + `wmt_chrdev_wifi` + `wlan_drv_gen4m_6789` + `bt_drv_connac1x`.

---

### 2. Yang WAJIB Diubah Kalau Targetnya ANDROID

1. **Ramdisk & Partisi Modul (`vendor_boot` + `vendor_dlkm`)**:
   - Ganti BusyBox `initramfs/init` dengan ramdisk Android (`first_stage_init` + `fstab.mt6789` + `avb`/`dm-verity` handling).
   - Pisahkan modul first-stage ke `vendor_boot` dan modul sisanya ke partisi **`vendor_dlkm`** (di Android tidak dimuat dari `/lib/modules` MicroSD).
2. **Kembalikan Config Kernel GKI Android**:
   - Aktifkan kembali fitur wajib Android (`SELinux`, `CONFIG_ANDROID_BINDERFS`, `dm-verity`/`dm-crypt`/FBE, `BPF/CGROUP`).
   - Lepas `CONFIG_DRM_PANFROST` (kecuali memang mau eksperimen AOSP pakai Mesa Panfrost + `drm_hwcomposer`).
3. **Driver GPU Proprietary (`mali_kbase` + `ged` + `gpufreq`)**:
   - Hapus override `&mali` Panfrost di `mt6789.dts` dan patch `panfrost_*`.
   - Compile `mali_kbase` + `ged` + `gpufreq_v2` dari `MTK_kernel_modules/gpu/` supaya cocok dengan blob `libGLES_mali.so` Android.
4. **Modul Android-Only yang Sengaja Di-skip di Repo Linux Ini**:
   - Harus dibereskan & dikompilasi ulang untuk `6.12`:
     - **`ufs-mediatek-mod` (`mi_ufs`)** & **`rpmb`** (storage Android + RPMB).
     - **`mcDrvModule` (MobiCore TEE)** (keystore, fingerprint, enkripsi, Widevine).
     - **`ccci_md_all` (Modem 4G)** + `mddp` (tanpa flag `wifionly.config`).
     - **`imgsensor` + `camera_isp` + `lens` + `flashlight`** (kamera).
     - **`scp` + `hf_manager`** (sensor hub: gyro, accelerometer, proximity).
5. **Reality Check Soal `/vendor` HAL (`5.10` vs `6.12`)**:
   - Bagian tersulit porting kernel `6.12` ke Android **bukan kernel-nya, melainkan ABI userspace `/vendor`**.
   - Blob closed-source di `/vendor` HyperOS 2 (`hwcomposer`, `libGLES_mali.so`, Audio HAL, Camera HAL, RILD, TEE) dikompilasi untuk ioctl kernel **`5.10`** — kalau dipaksa jalan dengan kernel `6.12` hampir pasti bentrok/crash.
   - Opsi paling realistis: pakai **`/vendor` dari ROM native `6.12` (Android 16 / HyperOS 3)**, atau mulai bertahap dari **AOSP/LineageOS GSI** (`drm_hwcomposer` + `Panfrost`) sebelum menyentuh kamera/RIL/TEE.

---

## Cek Bukti Versi Kernel `boot_b` dari Terminal Android (`Slot _a`)

Bisa cek langsung (100% read-only) dari Termux root di Android Slot `_a`:

```bash
su -c 'echo "Device: $(getprop ro.product.device) | Active Slot: $(getprop ro.boot.slot_suffix)"; echo "=== SLOT A (ACTIVE) ==="; uname -a; echo "=== SLOT B (boot_b) ==="; dd if=/dev/block/by-name/boot_b bs=4096 skip=1 count=4096 2>/dev/null | gzip -dc 2>/dev/null | strings | grep -m1 "Linux version "'
```

---

## Peringatan Keselamatan & Quick Recovery

> **ATURAN WAJIB:** Jangan pernah menyentuh **Slot `_a`** atau partisi firmware/bootloader (`preloader`, `lk_*`, `tee_*`, `gz_*`, `scp_*`, `sspm_*`, `mcupm_*`, `spmfw_*`, `dtbo_*`). Selalu eksperimen hanya di **`boot_b` & `vendor_boot_b`** dan backup partisi asli sebelum flash!

Kalau Slot `_b` gagal boot / bootloop, masuk fastboot lalu balik ke Android Slot `_a`:

```bash
fastboot --set-active=a
fastboot reboot
```

Log kernel `6.12.30` dari boot terakhir bisa dibaca di Slot `_a` lewat `/sys/fs/pstore/console-ramoops-0`.
