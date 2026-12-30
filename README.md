# Dell P3421W · 16:9 over HDMI

Play a PS5 on a Dell P3421W without stretching the picture across the ultrawide panel. This experimental firmware patch makes **Display → Aspect Ratio → 5:4** fit the source proportions when HDMI is the only active input. A 16:9 signal fills the height with black bars on both sides.

![Diagram of a circular target stretched in Wide, squeezed in stock 5:4 and round in patched HDMI 5:4](docs/aspect.svg)

> [!WARNING]
> **Flashing custom firmware can permanently disable the monitor.** One P3421W has been tested. There is no verified rollback or independent recovery method. This project is unaffiliated with Dell. The Python tool works offline on files only. It cannot identify your monitor or flash it.

## What worked

On one P3421W, Dell’s Mac updater installed the custom M2B208 image over M2B205. After restart, a PS5 connected directly by HDMI showed a centered, full-height picture with dark side bars. A photo measurement gave **1.780:1**, close to **16:9 ≈ 1.778:1**. The incoming resolution was not recorded.

The menu still says **5:4**. This replaces true 5:4 on single-input HDMI. **Wide 21:9** still selects full width. The offline model preserves HDMI 4:3, USB-C, DisplayPort and the tested PIP/PBP paths. Other units, consoles and updater versions remain unverified.

## Reproduce it offline

You need Python 3.9+ with the standard library and [Dell’s original M2B208 Mac download (RGK6R)](https://www.dell.com/support/home/en-us/drivers/driversdetails?driverid=rgk6r). Save the `.pkg` in Downloads. You can leave it unopened. No monitor, administrator privileges or Python packages are needed for this check.

```sh
git clone https://github.com/abmirayo/p3421w-16x9.git
cd p3421w-16x9
PKG="$HOME/Downloads/Dell_P3421W_FWUpdate_M2B208_macOS.pkg"
python3 -m p3421w check "$PKG"
```

The dry run verifies Dell’s package, builds in memory, checks the complete output against the file tested on hardware and compares the scaler paths. Expect **378 rectangle checks** with **14 remapped cases**, plus **9 PIP checks**. No firmware file is saved.

To save a local copy for inspection and verify it again, run these in the same terminal.

```sh
OUT="$HOME/Downloads/P3421W_M2B208_HDMI_EXPERIMENTAL.UPG"
python3 -m p3421w build "$PKG" -o "$OUT"
python3 -m p3421w verify "$OUT"
```

The output must be a new file. Both `check` and `build` also accept the [exact original UPG](docs/technical.md#file-identities) extracted from Dell’s Mac or Windows installer. The Windows executable itself is unsupported.

**Expected custom UPG SHA-256**

```text
0aa032ae51293a8fa80ee99a7eb5fa38004a2b593484c54bbb86bf2f1aaed489
```

## Before considering an update

Dell ships **two scaler variants** in this download. The tool modifies only the second. On the tested unit, Dell’s Mac utility showed **A9B9** with the stock file after detecting the monitor, then **33E9** with the custom file. **Stop if either value is different or unavailable.** A match alone cannot establish hardware compatibility.

Read the [hardware test record and stop conditions](docs/hardware.md) first. It covers the difference between file and component checksums, the observed update process and how to check the result. If the patch is already installed, choose **HDMI**, turn **PIP/PBP off**, and select **Display → Aspect Ratio → 5:4**. There is no need to flash again to switch modes.

## Why this exists

[Dell’s guide, page 44](https://dl.dell.com/manuals/all-products/esuprt_electronics_accessories/esuprt_electronics_accessories_monitors/dell-p3421w-monitor_user%27s-guide_en-us.pdf#page=44) lists Wide 21:9, 4:3 and 5:4. In 2021, [a Switch owner asked Dell to repurpose 5:4 for 16:9](https://www.dell.com/community/en/conversations/monitors/p3421w-nintendo-switch-no-169-aspect-ratio-option/647f9081f4ccf8a8de1c6d58). [PlayStation owners ran into the same problem](https://www.reddit.com/r/ultrawidemasterrace/comments/115nobh/). The monitor already contains a source-fit calculation. This patch makes that calculation available through the existing menu.

## Review and contribute

- [How the 19-byte edit works, file hashes and tests](docs/technical.md)
- [Report an existing result or an offline failure](https://github.com/abmirayo/p3421w-16x9/issues/new/choose). Please omit firmware, logs, service tags, serial numbers and photos. Reports from offline checks are useful on their own.
- [MIT license](LICENSE) for the project’s code and documentation. Dell firmware, installers and generated UPGs are excluded from this repository and license.
