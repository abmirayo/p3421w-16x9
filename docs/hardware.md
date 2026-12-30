# Hardware test record

One Dell P3421W was updated from M2B205 using Dell’s macOS firmware utility 2.0.0.67. The update reported success, the monitor restarted and a PS5 displayed the intended proportions over HDMI. This is the entire physical test sample.

> [!CAUTION]
> A failed update or a bad boot can leave the screen unusable. There is no verified recovery path, backup of the original M2B205 image or demonstrated downgrade. If you depend on this monitor, stick to the offline check. No hardware test is needed to contribute.

## When to stop

- The exact model must be **P3421W**. Similar model numbers are outside the scope of this project.
- The only tested starting version was **M2B205**, visible under **Others → Firmware**. Other starting versions and reinstalling over M2B208 are unverified. Leave a working installation alone.
- Only Dell’s Mac utility was used on hardware. Stock and custom files have identical version labels. A version alone cannot distinguish them.
- The utility must detect the intended monitor and select the same scaler variant as in the hardware test. A mismatched or unavailable value is a reason to stop. Do not force an update, bypass a warning or substitute another model’s updater.
- `python3 -m p3421w verify` must recognize the exact file. It checks a file on disk only. It cannot tell you which component a connected monitor will use.

## Reading the updater

The file contains a USB controller payload and two scaler payloads. A checksum may change when the utility detects a monitor and selects a component. The initial whole-file value **cannot identify the scaler**.

| File loaded in Dell’s Mac utility | Before detection, whole file | After detection on the tested unit |
| --- | --- | --- |
| Dell M2B208 | `5793` | **`A9B9`** |
| Custom M2B208 | `E236` | **`33E9`** |

The first stock scaler has sum `1A14`. It is untouched and untested. Even **A9B9 → 33E9** only identifies the component selected by the utility. It offers no guarantee of safe installation.

## What happened on the tested unit

1. The Mac was connected by USB-C. [Dell’s M2B208 package](https://www.dell.com/support/home/en-us/drivers/driversdetails?driverid=rgk6r) includes an instruction PDF. Its prerequisites include stable power, one connected monitor, one active video connection from the computer, a direct USB connection and sleep disabled. Dell’s [general update instructions](https://www.dell.com/support/kbdoc/en-us/000131809/steps-for-updating-the-firmware-for-your-dell-monitor) cover stock firmware.
2. Dell’s utility loaded the original UPG automatically. After the monitor was detected it showed `A9B9`. The file picker described on page 6 of the bundled guide allowed manual selection of the verified custom UPG. The detected checksum then showed `33E9`.
3. The owner chose **Update** in Dell’s utility. That is the step that writes the monitor. The Python tool cannot perform it. Once an update is in progress, leave power and cables connected and follow the utility’s instructions. On this unit the utility reported success at 100% and then requested a physical restart.
4. After reconnection, macOS saw a 3440 × 1440 display again. DDC/CI VCP `0xC9` changed from `0x4205` to `0x4208`, consistent with M2B208. Both custom and stock M2B208 report this version.

A future stock update may overwrite the change. Selecting **Wide 21:9** changes the picture without reverting the firmware. A factory reset has not been shown to restore the original image.

## Check the PS5 picture

1. Connect the PS5 directly by HDMI. Select **HDMI**, turn **PIP/PBP off**, then select **Display → Aspect Ratio → 5:4**.
2. Compare **Wide 21:9** and **5:4** on the same screen. In the patched preset, a circle should appear round and the picture should fill the panel height with two similar black side bars.
3. To identify the incoming signal, check **Settings → Screen and Video → Video Output** on the PS5. [Sony’s video guide](https://www.playstation.com/en-us/support/hardware/ps5-4k-resolution-guide/) explains **Test 1440p Output**. The observed aspect ratio cannot distinguish a scaled 1080p signal from a 1440p signal.

With uncropped 16:9 input, the predicted width is `1440 × 16 ÷ 9 = 2560` pixels. Each bar is `(3440 − 2560) ÷ 2 = 440` columns, about 10.2 cm along the panel at [Dell’s 0.2325 mm pixel pitch](https://dl.dell.com/manuals/all-products/esuprt_electronics_accessories/esuprt_electronics_accessories_monitors/dell-p3421w-monitor_user%27s-guide_en-us.pdf#page=12). The original 5:4 bars would be about 19.1 cm each.

A fit to the photographed screen and image edges, accounting for perspective and panel curvature, estimated a picture width of about 2563 columns and an aspect ratio around 1.780:1. This is consistent with the model. It is an estimate from a photo, with no direct pixel or input timing measurement.
