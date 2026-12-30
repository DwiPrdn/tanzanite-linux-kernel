#!/usr/bin/env python3
"""
Parse MediaTek Kleaf BUILD.bazel (define_mgk_ddk_ko / ddk_headers) definitions
in MTK_kernel_device_modules and build all Redmi Note 14 4G (tanzanite / MT6789)
kernel modules cleanly via standard Kbuild in topological ko_deps order with
accumulated KBUILD_EXTRA_SYMBOLS.
"""

import argparse
import glob as pyglob
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict, deque


# Normalized target names (hyphens/underscores matched flexibly) for tanzanite / MT6789
SEED_MODULES = [
    # Pinctrl, Clocks, Power, PMIC, I2C, Mailbox
    "pinctrl-mtk-v2",
    "pinctrl-mt6789",
    "pinctrl-mtk-common-v2_debug",
    "mtk_wdt",
    "clk-common",
    "clk-mt6789",
    "clk-mt6789-bus",
    "clk-mt6789-i2c",
    "clk-mt6789-impen",
    "clk-mt6789-mmsys",
    "clk-mt6789-disp_dsc",
    "clk-mt6789-disp-dsc",
    "clk-mt6789-mfgcfg",
    "clk-mt6789-audiosys",
    "clk-mt6789-img",
    "clk-mt6789-cam",
    "clk-mt6789-vcodec",
    "clk-fmeter-mt6789",
    "clk-chk-mt6789",
    "clk-disable-unused",
    "mtk-scpsys",
    "mtk-scpsys-mt6789",
    "mtk-dvfsrc",
    "mtk-dvfsrc-helper",
    "mtk-dvfsrc-regulator",
    "mtk-dvfsrc-devfreq",
    "mtk-dvfsrc-start",
    "mediatek-cpufreq-hw",
    "mtk-emi",
    "mtk-emibus-icc",
    "pwm-mtk-disp",
    "mtk-pmic-wrap",
    "mt6397",
    "mt6397-core",
    "mt6358-regulator",
    "mt6375",
    "spmi-mtk-pmif",
    "mtk-spmi-pmic",
    "mtk-pmic-keys",
    "mtk-kpd",
    "rtc-mt6397",
    "i2c-mt65xx",
    "mtk-mbox",
    "mtk-mbox-mailbox",
    "mtk-tinysys-ipi",
    "mt635x-auxadc",
    "clkbuf",
    # MicroSD & Storage
    "blocktag",
    "cqhci",
    "rpmb-mtk",
    "mtk-mmc-dbg",
    "mtk-mmc-autok",
    "mtk-mmc",
    "mtk-sd",
    # USB Gadget (MUSB + TPHY for RNDIS SSH)
    "phy-mtk-tphy",
    "musb_hdrc",
    "musb_main",
    "musb_boost",
    "extcon-mtk-usb",
    "mtk_u_ether",
    "mtk_usb_f_rndis",
    # Display (AMOLED 1080x2400 panel-o7-38-0c-0a-dsc-vdo + mediatek_drm_v1)
    "mtk-icc-core",
    "mmqos-common",
    "mmqos-mt6789",
    "mtk-smi",
    "mtk-smi-dbg",
    "mtk_iommu",
    "iommu_secure",
    "iommu_debug",
    "mtk_iommu_util",
    "mtk_cmdq_drv_ext",
    "cmdq-platform-mt6789",
    "cmdq_helper_inf",
    "mtk-mml",
    "mtk_sync",
    "mtk_disp_notify",
    "mtk-mminfra-util",
    "mtk-mmdvfs",
    "mtk-mmdvfs-v3",
    "mtk_panel_ext",
    "leds-mtk",
    "leds-mtk-disp",
    "hqsysfs",
    "mediatek_drm_v1",
    "panel-o7-38-0c-0a-dsc-vdo",
    # Touchscreen (FT3519T), Battery, & Power Supply
    "xiaomi",
    "lct_tp",
    "switch_class",
    "ft3519t",
    "hq_fg_class",
    "mt6358-battery",
    # USB-C Type-C PD / OTG 5V Auto-Switch & Sub-PMIC
    "rt-regmap",
    "tcpc_sc660x",
    "tcpc_ba41a",
    "rt_pd_manager",
    "tcpci_late_sync",
    "subpmic",
    "subpmic_charger",
    "subpmic_sy",
    "subpmic_sy_charger",
    "main_chg",
    "hq_pd_adapter",
    # Audio (MT6789 AFE + MT6366 + SmartPA + NVMEM efuse; get_smem_phy_start_addr stubbed in ccci_util_lib)
    "nvmem_mtk-devinfo",
    "nvmem-mt635x-efuse",
    "ccci_util_lib",
    "mtk-btcvsd",
    "snd-soc-mt6789-afe",
    "snd-soc-mt6366",
    "snd-soc-sipa",
    "mt6789-mt6366",
    # WiFi & Bluetooth (MT6789 CONNAC1X from MTK_kernel_modules/connectivity)
    "wmt_drv",
    "wmt_chrdev_wifi",
    "wlan_drv_gen4m_6789",
    "bt_drv_connac1x",
    # Hardware Video Codec (MT6789 VCU + V4L2 M2M VDEC/VENC)
    "mtk-vcodec-common",
    "mtk-vcu",
    "mtk-vcodec-dec",
    "mtk-vcodec-enc",
    # Cellular Modem / SIM Card (MT6789 ECCCI + CCIF + DPMAIF)
    "ccci_md_all",
    "ccci_ccif",
    "ccci_dpmaif",
    "ccci_fsm_scp",
]


def norm_name(s: str) -> str:
    s = s.strip()
    if s.endswith(".ko"):
        s = s[:-3]
    return s.replace("-", "_").lower()


def load_dotconfig(path: str) -> dict:
    cfg = {}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"')
    return cfg


def canonical_label(label: str, cur_pkg: str) -> str:
    label = label.strip()
    # Strip repo prefix like //kernel_device_modules-6.12/
    m = re.match(r"^//kernel_device_modules-[^/]+/([^:]+):(.+)$", label)
    if m:
        return f"//{m.group(1)}:{m.group(2)}"
    m = re.match(r"^//kernel_device_modules-[^/:]+:(.+)$", label)
    if m:
        return f"//:{m.group(1)}"
    # Keep //vendor/mediatek/kernel_modules/... normalized as //@ext/...
    m = re.match(r"^//vendor/mediatek/kernel_modules/([^:]+):(.+)$", label)
    if m:
        return f"//@ext/{m.group(1)}:{m.group(2)}"
    if label.startswith(":"):
        return f"//{cur_pkg}:{label[1:]}"
    if label.startswith("//"):
        if ":" in label:
            return label
        pkg = label[2:]
        return f"//{pkg}:{os.path.basename(pkg)}"
    # Bare local target name
    return f"//{cur_pkg}:{label}"


class BazelCollector:
    def __init__(self, dmod_root: str, kconfig: dict, ext_dmod_root: str = None):
        self.dmod_root = os.path.abspath(dmod_root)
        self.ext_dmod_root = os.path.abspath(ext_dmod_root) if ext_dmod_root else None
        self.kconfig = kconfig
        self.modules = {}   # canonical_label -> dict
        self.headers = {}   # canonical_label -> dict
        self.filegroups = {} # canonical_label -> dict
        self.bzl_cache = {}
        self.parse_errors = []

    def _make_glob(self, pkg_dir: str):
        def _glob(include, exclude=None, **kwargs):
            if isinstance(include, str):
                include = [include]
            exclude = exclude or []
            if isinstance(exclude, str):
                exclude = [exclude]
            inc_files = []
            for pat in include:
                full = os.path.join(pkg_dir, pat)
                for p in sorted(pyglob.glob(full, recursive=True)):
                    if os.path.isfile(p):
                        inc_files.append(os.path.relpath(p, pkg_dir))
            if exclude:
                exc_set = set()
                for pat in exclude:
                    full = os.path.join(pkg_dir, pat)
                    for p in pyglob.glob(full, recursive=True):
                        exc_set.add(os.path.relpath(p, pkg_dir))
                inc_files = [f for f in inc_files if f not in exc_set]
            return inc_files
        return _glob

    def _make_select(self, config_settings: dict):
        def _select(mapping, **kwargs):
            if not isinstance(mapping, dict):
                return []
            # Check matching config_settings first
            for k, v in mapping.items():
                if k == "//conditions:default":
                    continue
                cname = k.lstrip(":")
                if cname in config_settings:
                    matched = True
                    for ck, cv in config_settings[cname].items():
                        actual = self.kconfig.get(ck, "n")
                        if cv in ("y", "m") and actual not in ("y", "m"):
                            matched = False
                        elif cv == "n" and actual in ("y", "m"):
                            matched = False
                        elif cv not in ("y", "m", "n") and actual != cv:
                            matched = False
                    if matched:
                        return v
            if "//conditions:default" in mapping:
                return mapping["//conditions:default"]
            # Fall back to empty list/dict matching value types
            for v in mapping.values():
                if isinstance(v, list):
                    return []
                if isinstance(v, dict):
                    return {}
                if isinstance(v, str):
                    return ""
            return []
        return _select

    def _make_env(self, pkg_rel: str, pkg_dir: str, config_settings: dict):
        glob_fn = self._make_glob(pkg_dir)
        select_fn = self._make_select(config_settings)

        class _Native:
            glob = staticmethod(glob_fn)

            def __getattr__(self, _name):
                return lambda *a, **kw: None

        def _register_ko(name=None, **kw):
            if not name:
                return
            lbl = f"//{pkg_rel}:{name}" if pkg_rel else f"//:{name}"
            entry = dict(kw)
            entry["name"] = name
            entry["pkg"] = pkg_rel
            entry["pkg_dir"] = pkg_dir
            entry["label"] = lbl
            self.modules[lbl] = entry

        def _register_hdr(name=None, **kw):
            if not name:
                return
            lbl = f"//{pkg_rel}:{name}" if pkg_rel else f"//:{name}"
            entry = dict(kw)
            entry["name"] = name
            entry["pkg"] = pkg_rel
            entry["pkg_dir"] = pkg_dir
            entry["label"] = lbl
            self.headers[lbl] = entry

        def _register_filegroup(name=None, srcs=None, **kw):
            if not name:
                return
            lbl = f"//{pkg_rel}:{name}" if pkg_rel else f"//:{name}"
            self.filegroups[lbl] = {
                "name": name,
                "pkg": pkg_rel,
                "pkg_dir": pkg_dir,
                "srcs": list(srcs) if isinstance(srcs, (list, tuple)) else [],
            }

        def _config_setting(name=None, define_values=None, flag_values=None, **kw):
            if name:
                vals = {}
                if isinstance(define_values, dict):
                    vals.update(define_values)
                if isinstance(flag_values, dict):
                    vals.update(flag_values)
                config_settings[name] = vals

        def _noop(*a, **kw):
            return None

        env = {
            "__builtins__": __builtins__,
            "True": True,
            "False": False,
            "None": None,
            "kernel_version": "6.12",
            "KERNEL_VERSION": "kernel-6.12",
            "KERNEL_BUILD_VARIANT": "user",
            "DEFCONFIG_OVERLAYS": "wifionly.config",
            "glob": glob_fn,
            "select": select_fn,
            "native": _Native(),
            "define_mgk_ddk_ko": _register_ko,
            "define_ddk_module": _register_ko,
            "ddk_module": _register_ko,
            "ddk_headers": _register_hdr,
            "config_setting": _config_setting,
            "package": _noop,
            "filegroup": _register_filegroup,
            "exports_files": _noop,
            "genrule": _noop,
            "alias": _noop,
            "dummy": _noop,
            "define_mgk": _noop,
            "ddk_submodule": _register_ko,
            "kernel_module_group": _noop,
            "fail": lambda *a, **kw: None,
            "print": lambda *a, **kw: None,
        }

        def _make_loader(target_env, cur_dir):
            def _load(bzl_ref, *symbols, **kw_symbols):
                # Resolve local .bzl files inside kernel_device_modules-6.12 or ext_dmod_root
                target_path = None
                if bzl_ref.startswith("//kernel_device_modules-"):
                    sub = re.sub(r"^//kernel_device_modules-[^/]+/?", "", bzl_ref)
                    sub = sub.replace(":", "/")
                    cand = os.path.join(self.dmod_root, sub)
                    if os.path.isfile(cand):
                        target_path = cand
                elif bzl_ref.startswith("//vendor/mediatek/kernel_modules/") and self.ext_dmod_root:
                    sub = re.sub(r"^//vendor/mediatek/kernel_modules/?", "", bzl_ref).replace(":", "/")
                    cand = os.path.join(self.ext_dmod_root, sub)
                    if os.path.isfile(cand):
                        target_path = cand
                elif not bzl_ref.startswith("//") and not bzl_ref.startswith("@"):
                    rel = bzl_ref.lstrip(":")
                    cand = os.path.join(cur_dir, rel)
                    if os.path.isfile(cand):
                        target_path = cand

                loaded_ns = {}
                if target_path and os.path.isfile(target_path):
                    bzl_env = dict(env)
                    bzl_env["load"] = _make_loader(bzl_env, os.path.dirname(target_path))
                    try:
                        code = open(target_path, "r", encoding="utf-8", errors="replace").read()
                        exec(compile(code, target_path, "exec"), bzl_env)
                        loaded_ns = bzl_env
                    except Exception as exc:
                        self.parse_errors.append(f"{target_path}: {exc}")

                for sym in symbols:
                    if sym in loaded_ns:
                        target_env[sym] = loaded_ns[sym]
                    elif sym not in target_env:
                        # Unknown macro/value from external repo
                        if sym.startswith("define_") or sym.endswith("_ko") or sym.endswith("_module"):
                            target_env[sym] = _register_ko
                        elif sym.isupper():
                            target_env[sym] = ""
                        else:
                            target_env[sym] = _noop
                for alias_name, orig_sym in kw_symbols.items():
                    if orig_sym in loaded_ns:
                        target_env[alias_name] = loaded_ns[orig_sym]
                    elif orig_sym in target_env:
                        target_env[alias_name] = target_env[orig_sym]
                    else:
                        target_env[alias_name] = _noop
            return _load

        env["load"] = _make_loader(env, pkg_dir)
        return env

    def _scan_tree(self, base_root: str, pkg_prefix: str = ""):
        for root, dirs, files in os.walk(base_root):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            if "BUILD.bazel" not in files:
                continue
            bpath = os.path.join(root, "BUILD.bazel")
            pkg_rel = os.path.relpath(root, base_root)
            if pkg_rel == ".":
                pkg_rel = pkg_prefix
            elif pkg_prefix:
                pkg_rel = f"{pkg_prefix}/{pkg_rel}"
            config_settings = {}
            env = self._make_env(pkg_rel, root, config_settings)
            try:
                src = open(bpath, "r", encoding="utf-8", errors="replace").read()
                exec(compile(src, bpath, "exec"), env)
            except Exception as exc:
                self.parse_errors.append(f"{bpath}: {exc}")

    def scan_all(self):
        self._scan_tree(self.dmod_root, "")
        if self.ext_dmod_root and os.path.isdir(self.ext_dmod_root):
            conn_dir = os.path.join(self.ext_dmod_root, "connectivity")
            if os.path.isdir(conn_dir):
                self._scan_tree(conn_dir, "@ext/connectivity")


def expand_vars(s: str, ksrc: str, dmod: str, pkg_dir: str) -> str:
    top_dir = os.path.dirname(dmod)
    s = re.sub(r"\$\(location\s+([^)]+)\)", lambda m: os.path.join(pkg_dir, m.group(1).strip()), s)
    s = s.replace("$(srctree)/$(src)", pkg_dir)
    s = s.replace("$(DEVICE_MODULES_PATH)", dmod)
    s = s.replace("$(srctree)", ksrc)
    s = s.replace("$(MTK_PLATFORM)", "mt6789")
    s = s.replace("$(ROOT_DIR)/$(KERNEL_DIR)", ksrc)
    s = s.replace("$(ROOT_DIR)/kernel_device_modules-6.12", dmod)
    s = s.replace("$(TOP)", top_dir)
    s = s.replace("$(src)", pkg_dir)
    return s


def resolve_includes(target: dict, collector: BazelCollector, ksrc: str, dmod: str) -> list:
    inc_dirs = []
    seen_labels = set()
    queue = deque()

    def add_inc(raw: str, base_dir: str):
        raw = expand_vars(raw.strip(), ksrc, dmod, base_dir)
        if not raw:
            return
        if raw.startswith("/"):
            p = os.path.normpath(raw)
        else:
            p = os.path.normpath(os.path.join(base_dir, raw))
        if os.path.isdir(p) and p not in inc_dirs:
            inc_dirs.append(p)

    # Own includes
    add_inc(".", target["pkg_dir"])
    for inc in target.get("includes") or []:
        add_inc(inc, target["pkg_dir"])
    for inc in target.get("linux_includes") or []:
        add_inc(inc, target["pkg_dir"])

    # Enqueue header_deps, ko_deps, and any label refs inside hdrs (Kleaf exports hdrs/includes too!)
    for dep in (target.get("header_deps") or []) + (target.get("ko_deps") or []):
        if isinstance(dep, str):
            queue.append(canonical_label(dep, target["pkg"]))
    for h in target.get("hdrs") or []:
        if isinstance(h, str) and (h.startswith("//") or h.startswith(":")):
            queue.append(canonical_label(h, target["pkg"]))

    while queue:
        lbl = queue.popleft()
        if lbl in seen_labels:
            continue
        seen_labels.add(lbl)
        obj = collector.headers.get(lbl) or collector.modules.get(lbl)
        if not obj:
            # Also try matching by directory if label points inside dmod
            if lbl.startswith("//") and ":" in lbl:
                pkg = lbl[2:].split(":", 1)[0]
                cand = os.path.join(dmod, pkg)
                if os.path.isdir(cand):
                    add_inc(".", cand)
            continue
        for inc in obj.get("includes") or []:
            add_inc(inc, obj["pkg_dir"])
        for inc in obj.get("linux_includes") or []:
            add_inc(inc, obj["pkg_dir"])
        if not obj.get("includes") and not obj.get("linux_includes"):
            add_inc(".", obj["pkg_dir"])
        for subdep in obj.get("header_deps") or []:
            if isinstance(subdep, str):
                queue.append(canonical_label(subdep, obj["pkg"]))
        for h in obj.get("hdrs") or []:
            if isinstance(h, str) and (h.startswith("//") or h.startswith(":")):
                queue.append(canonical_label(h, obj["pkg"]))

    # Always include root dmod headers & common MTK include paths
    for common in [
        os.path.join(dmod, "include"),
        os.path.join(dmod, "include/uapi"),
        os.path.join(dmod, "include/linux/soc/mediatek"),
        os.path.join(dmod, "include/soc/mediatek"),
        os.path.join(dmod, "drivers/misc/mediatek/include"),
        os.path.join(dmod, "drivers/misc/mediatek/include/mt-plat"),
        os.path.join(dmod, "drivers/misc/mediatek/scp/include"),
        os.path.join(dmod, "drivers/misc/mediatek/scp/rv"),
        os.path.join(dmod, "drivers/misc/mediatek/geniezone/public"),
        os.path.join(dmod, "drivers/iommu"),
        os.path.join(dmod, "drivers/gpu/drm/mediatek/mediatek_v2"),
        os.path.join(dmod, "drivers/gpu/drm/mediatek/mediatek_v2/v1"),
        os.path.join(dmod, "drivers/gpu/drm/mediatek/mediatek_v2/v1/mi_disp"),
        os.path.join(ksrc, "drivers/ufs/core"),
        os.path.join(ksrc, "drivers/ufs/host"),
        os.path.join(os.path.dirname(dmod), "vendor/mediatek/kernel_modules/connectivity/bt/mt66xx/include"),
        os.path.join(os.path.dirname(dmod), "vendor/mediatek/kernel_modules/connectivity/bt/mt66xx/include/btif"),
    ]:
        if os.path.isdir(common) and common not in inc_dirs:
            inc_dirs.append(common)
    return inc_dirs


def collect_sources(target: dict, kconfig: dict, collector: BazelCollector = None) -> list:
    raw_srcs = []
    for s in target.get("srcs") or []:
        if isinstance(s, str):
            raw_srcs.append(s)

    cond = target.get("conditional_srcs") or {}
    if isinstance(cond, dict):
        for cfg_key, branches in cond.items():
            if not isinstance(branches, dict):
                continue
            val = kconfig.get(cfg_key, "n")
            enabled = val in ("y", "m")
            picked = None
            if val in branches:
                picked = branches[val]
            elif enabled and True in branches:
                picked = branches[True]
            elif (not enabled) and False in branches:
                picked = branches[False]
            if picked:
                for s in picked:
                    if isinstance(s, str):
                        raw_srcs.append(s)

    # Expand Bazel filegroup(...) labels ONLY from the same package or subpackages
    # (prevents cross-subsystem ddk_src filegroups like iommu:ddk_src leaking into cmdq)
    pkg_dir = target["pkg_dir"]
    pkg_prefix = target["pkg"] + "/" if target["pkg"] else ""
    srcs = []
    for s in raw_srcs:
        if collector is not None and (s.startswith("//") or s.startswith(":")):
            flbl = canonical_label(s, target["pkg"])
            fg = collector.filegroups.get(flbl)
            if fg and (fg["pkg"] == target["pkg"] or fg["pkg"].startswith(pkg_prefix)):
                for fs in fg.get("srcs") or []:
                    if isinstance(fs, str):
                        abs_f = os.path.join(fg["pkg_dir"], fs.lstrip(":"))
                        if os.path.isfile(abs_f):
                            srcs.append(os.path.relpath(abs_f, pkg_dir))
                continue
        srcs.append(s)

    # Filter to real existing .c / .S files inside pkg_dir (skip headers, :dummy.c, etc.)
    out = []
    seen = set()
    for s in srcs:
        s = s.lstrip(":")
        if not (s.endswith(".c") or s.endswith(".S")):
            continue
        if s == "dummy.c" and not os.path.isfile(os.path.join(pkg_dir, s)):
            continue
        if os.path.isfile(os.path.join(pkg_dir, s)) and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ksrc", required=True)
    ap.add_argument("--kout", required=True)
    ap.add_argument("--dmod", required=True)
    ap.add_argument("--ext-dmod", default="")
    ap.add_argument("--out-ko-dir", required=True)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--cc", default="clang")
    args = ap.parse_args()

    ksrc = os.path.abspath(args.ksrc)
    kout = os.path.abspath(args.kout)
    dmod = os.path.abspath(args.dmod)
    ext_dmod = os.path.abspath(args.ext_dmod) if args.ext_dmod else None
    out_ko_dir = os.path.abspath(args.out_ko_dir)
    os.makedirs(out_ko_dir, exist_ok=True)

    kconfig = load_dotconfig(os.path.join(kout, ".config"))
    kconfig.setdefault("CONFIG_MTK_COMBO_CHIP_CONSYS_6789", "y")
    print(f"[ddk] Loaded {len(kconfig)} Kconfig symbols from {kout}/.config")

    collector = BazelCollector(dmod, kconfig, ext_dmod_root=ext_dmod)
    collector.scan_all()
    print(f"[ddk] Discovered {len(collector.modules)} define_mgk_ddk_ko targets, "
          f"{len(collector.headers)} ddk_headers ({len(collector.parse_errors)} non-fatal parse notes)")

    # Build normalized name -> list of labels index (preferring Huaqin hq_typec/tcpc over generic mediatek/typec/tcpc!)
    by_norm = defaultdict(list)
    for lbl, info in collector.modules.items():
        if lbl.startswith("//drivers/misc/mediatek/typec/tcpc:"):
            hq_alt = lbl.replace("//drivers/misc/mediatek/typec/tcpc:", "//drivers/misc/hq_typec/tcpc:", 1)
            if hq_alt in collector.modules:
                continue
        by_norm[norm_name(info["name"])].append(lbl)
        if info.get("out"):
            by_norm[norm_name(info["out"])].append(lbl)

    def remap_preferred_label(lbl: str) -> str:
        if lbl.startswith("//drivers/misc/mediatek/typec/tcpc:"):
            hq_alt = lbl.replace("//drivers/misc/mediatek/typec/tcpc:", "//drivers/misc/hq_typec/tcpc:", 1)
            if hq_alt in collector.modules:
                return hq_alt
        return lbl

    # Match seed targets (preferring non-other-SoC paths if multiple)
    selected = set()
    missing_seeds = []
    for seed in SEED_MODULES:
        cands = by_norm.get(norm_name(seed), [])
        if not cands:
            missing_seeds.append(seed)
            continue
        for c in cands:
            selected.add(remap_preferred_label(c))
    print(f"[ddk] Matched {len(selected)} direct seed targets (unmatched optional seeds: {len(missing_seeds)})")
    if missing_seeds:
        print(f"[ddk] Unmatched seed names (may be built-in or differently named): {', '.join(missing_seeds)}")

    # Expand transitive ko_deps DAG
    q = deque(selected)
    dep_graph = defaultdict(set)  # lbl -> set of dep labels
    while q:
        lbl = q.popleft()
        info = collector.modules.get(lbl)
        if not info:
            continue
        for raw_dep in info.get("ko_deps") or []:
            if not isinstance(raw_dep, str):
                continue
            dlbl = remap_preferred_label(canonical_label(raw_dep, info["pkg"]))
            if dlbl in collector.modules:
                dep_graph[lbl].add(dlbl)
                if dlbl not in selected:
                    selected.add(dlbl)
                    q.append(dlbl)
            else:
                # Fallback by short target name after ':'
                short = raw_dep.split(":")[-1]
                for cand in by_norm.get(norm_name(short), []):
                    cand = remap_preferred_label(cand)
                    dep_graph[lbl].add(cand)
                    if cand not in selected:
                        selected.add(cand)
                        q.append(cand)

    print(f"[ddk] Total targets after transitive ko_deps expansion: {len(selected)}")

    # Topological sort (Kahn's algorithm; break any cycles gracefully)
    in_deg = {lbl: 0 for lbl in selected}
    rev = defaultdict(list)
    for lbl in selected:
        for d in dep_graph[lbl]:
            if d in selected and d != lbl:
                in_deg[lbl] += 1
                rev[d].append(lbl)

    ready = deque(sorted([l for l, deg in in_deg.items() if deg == 0]))
    ordered = []
    while ready:
        cur = ready.popleft()
        ordered.append(cur)
        for nxt in sorted(rev[cur]):
            in_deg[nxt] -= 1
            if in_deg[nxt] == 0:
                ready.append(nxt)
    for lbl in sorted(selected):
        if lbl not in ordered:
            ordered.append(lbl)

    # Accumulated Module.symvers for cross-module symbol resolution
    accum_symvers = os.path.join(kout, "ddk_accum.symvers")
    with open(accum_symvers, "w", encoding="utf-8") as f:
        pass

    succeeded = []
    failed = []
    skipped = []

    for idx, lbl in enumerate(ordered, 1):
        info = collector.modules[lbl]
        srcs = collect_sources(info, kconfig, collector)
        if not srcs:
            skipped.append((lbl, "no enabled .c sources"))
            continue

        out_ko = info.get("out") or f"{info['name']}.ko"
        if not out_ko.endswith(".ko"):
            out_ko += ".ko"
        mod_stem = out_ko[:-3]
        pkg_dir = info["pkg_dir"]

        inc_dirs = resolve_includes(info, collector, ksrc, dmod)
        flags = ["-Wno-error", "-DCONFIG_BUILD_TARGET_TANZANITE=1"]
        for inc in inc_dirs:
            flags.append(f"-I{inc}")
        for d in info.get("local_defines") or []:
            if isinstance(d, str) and d.strip():
                flags.append(f"-D{expand_vars(d.strip(), ksrc, dmod, pkg_dir)}")
        for copt in info.get("copts") or []:
            if not isinstance(copt, str):
                continue
            copt = expand_vars(copt.strip(), ksrc, dmod, pkg_dir)
            if not copt or copt == "-Werror":
                continue
            if copt.startswith("-Werror="):
                copt = copt.replace("-Werror=", "-Wno-error=")
            flags.append(copt)

        # Deduplicate flags: keep LAST override for -DFOO=... defines so wifionly overrides cleanly
        last_def = {}
        for idx_f, fl in enumerate(flags):
            if fl.startswith("-D"):
                dkey = fl[2:].split("=", 1)[0]
                last_def[dkey] = idx_f
        dedup_flags = []
        seen_f = set()
        for idx_f, fl in enumerate(flags):
            if fl.startswith("-D"):
                dkey = fl[2:].split("=", 1)[0]
                if last_def[dkey] != idx_f:
                    continue
            if fl not in seen_f:
                seen_f.add(fl)
                dedup_flags.append(fl)

        # Generate temporary Kbuild in pkg_dir
        kbuild_path = os.path.join(pkg_dir, "Kbuild")
        kbuild_backup = None
        if os.path.exists(kbuild_path):
            kbuild_backup = kbuild_path + ".orig_ddk"
            shutil.move(kbuild_path, kbuild_backup)

        temp_symlinks = []
        try:
            kbuild_lines = [
                # Critical: prepend MTK device_modules headers BEFORE mainline kernel LINUXINCLUDE!
                f"LINUXINCLUDE := -I{dmod}/include -I{dmod}/include/uapi $(LINUXINCLUDE)",
                f"ccflags-y += {' '.join(dedup_flags)}",
                f"subdir-ccflags-y += {' '.join(dedup_flags)}",
                f"obj-m := {mod_stem}.o",
            ]
            if len(srcs) == 1 and srcs[0] == f"{mod_stem}.c":
                pass  # Direct single-source obj-m := foo.o
            else:
                objs = []
                for s in srcs:
                    if s == f"{mod_stem}.c":
                        # Avoid Kbuild cyclic foo-y += foo.o rule
                        wrap_name = f"__ddk_wrap_{mod_stem}.c"
                        wrap_path = os.path.join(pkg_dir, wrap_name)
                        if os.path.lexists(wrap_path):
                            os.unlink(wrap_path)
                        os.symlink(os.path.join(pkg_dir, s), wrap_path)
                        temp_symlinks.append(wrap_path)
                        objs.append(wrap_name[:-2] + ".o")
                    else:
                        objs.append(s[:-2] + ".o")
                kbuild_lines.append(f"{mod_stem}-y := {' '.join(objs)}")

            with open(kbuild_path, "w", encoding="utf-8") as kf:
                kf.write("\n".join(kbuild_lines) + "\n")

            cmd = [
                "make",
                f"-j{args.jobs}",
                "-C", ksrc,
                f"O={kout}",
                f"M={pkg_dir}",
                "ARCH=arm64",
                "LLVM=1",
                "LLVM_IAS=1",
                f"CC={args.cc}",
                "KCONFIG_EXT_PREFIX=../kernel_device_modules-6.12/",
                "DEVICE_MODULES_REL_DIR=../kernel_device_modules-6.12",
                f"DEVICE_MODULES_PATH={dmod}",
                f"DEVCIE_MODULES_INCLUDE=-I{dmod}/include -I{dmod}/include/uapi",
                f"KBUILD_EXTRA_SYMBOLS={accum_symvers}",
                "KBUILD_MODPOST_WARN=1",
                "modules",
            ]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            built_ko = os.path.join(pkg_dir, f"{mod_stem}.ko")
            if res.returncode == 0 and os.path.isfile(built_ko):
                shutil.copy2(built_ko, os.path.join(out_ko_dir, f"{os.path.basename(mod_stem)}.ko"))
                # Merge Module.symvers into accumulated symvers (skip vcp_status_v2 so active vcp_status wins)
                mod_sym = os.path.join(pkg_dir, "Module.symvers")
                if mod_stem != "vcp_status_v2" and os.path.isfile(mod_sym):
                    with open(mod_sym, "r", encoding="utf-8", errors="replace") as sf:
                        sym_txt = sf.read()
                    if sym_txt.strip():
                        with open(accum_symvers, "a", encoding="utf-8") as af:
                            af.write(sym_txt)
                succeeded.append(f"{mod_stem}.ko")
                print(f"[ddk] [{idx}/{len(ordered)}] OK   {mod_stem}.ko ({lbl})")
            else:
                # Show last relevant error lines
                err_lines = [l for l in res.stdout.splitlines() if "error:" in l or "fatal error:" in l]
                summary = err_lines[0] if err_lines else (res.stdout.splitlines()[-1] if res.stdout.splitlines() else "unknown error")
                failed.append((lbl, f"{mod_stem}.ko", summary))
                print(f"[ddk] [{idx}/{len(ordered)}] FAIL {mod_stem}.ko ({lbl}) -> {summary}")
        finally:
            if os.path.exists(kbuild_path):
                os.unlink(kbuild_path)
            if kbuild_backup and os.path.exists(kbuild_backup):
                shutil.move(kbuild_backup, kbuild_path)
            for sl in temp_symlinks:
                if os.path.lexists(sl):
                    os.unlink(sl)
                # Remove temporary .o/.cmd for symlink wrapper
                for ext in (".o", ".o.d", ".o.cmd"):
                    p = sl[:-2] + ext
                    if os.path.exists(p):
                        os.unlink(p)

    print("\n================ DDK MODULE BUILD SUMMARY ================")
    print(f"SUCCEEDED: {len(succeeded)}")
    print(f"SKIPPED  : {len(skipped)}")
    print(f"FAILED   : {len(failed)}")
    if failed:
        print("\nFailed modules:")
        for lbl, ko, msg in failed:
            print(f"  - {ko} ({lbl}): {msg}")

    # Verify essential boot modules built!
    built_norms = {norm_name(k) for k in succeeded}
    critical = ["pinctrl_mt6789", "clk_mt6789", "mtk_mmc", "phy_mtk_tphy", "musb_hdrc", "mediatek_drm_v1", "panel_o7_38_0c_0a_dsc_vdo", "ft3519t"]
    print("\nCritical boot module status:")
    for c in critical:
        st = "PRESENT" if c in built_norms else "MISSING"
        print(f"  - {c}: {st}")

    if len(succeeded) < 10:
        print("ERROR: Too few MTK device modules built!", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
