# Reproducing the HDMI patch

This is a deterministic builder for one output. The [hardware record](hardware.md) describes the single installation. No code here talks to a display, runs the installer, invokes the updater or downloads anything.

## File identities

| File | SHA-256 |
| --- | --- |
| [Dell Mac installer RGK6R](https://www.dell.com/support/home/en-us/drivers/driversdetails?driverid=rgk6r) | `d5e5bc614d11e6eda4260ecadf9f88d9fac4ea72018ac9438f8e8122ef2e9cf5` |
| [Dell Windows installer V8G5Y](https://www.dell.com/support/home/en-us/drivers/driversdetails?driverid=v8g5y), reference only | `cc4725e6fe30e6d4f01f2ab3f8edceab3249fc7df7ae4631ab964edef3a0a2bf` |
| Original `P3421W_M2B208_20230413(ISP).UPG` | `06b26c9677a79b0157eddd372268b518182c43e8c032639856abfd5deca90d71` |
| Custom UPG used in the physical test | `0aa032ae51293a8fa80ee99a7eb5fa38004a2b593484c54bbb86bf2f1aaed489` |

Both UPGs are 2,712,793 bytes. The two original Dell downloads contained the same stock UPG. The builder accepts the Mac installer on any host with suitable Python and zlib, or the original extracted UPG. It rejects other versions, modified inputs and a second application of the patch.

The Mac package reader checks the exact size and hash first. It then reads a fixed gzip payload inside the XAR and extracts only the known UPG range in the decompressed cpio archive. It never uses filenames from the archive or extracts files to the filesystem. The embedded UPG has its own required hash.

## Why the 5:4 slot works

The P3421W’s single-input menu stores the selected aspect preset per source. The firmware already has a scaler mode that fits a source into a destination rectangle. One picture-by-picture (PBP) path uses that mode. Patching the menu’s shared lookup table would affect other inputs, so the edit is confined to the single-input selection logic.

In the decoded second scaler, the selector starts at `0x5B189`. The input read and selection paths map internal input 2 to and from DDC/CI HDMI value `0x11`. Preset 2 is the saved 5:4 choice. The patch makes the following decision.

```python
if layout == SINGLE_INPUT:
    mode = saved_preset
    if input_index == 2 and saved_preset == 2:
        mode = 5  # existing source-fit path
```

[`scaler.edit`](../p3421w/scaler.py) reuses the existing source-fit load, pointer setup and scaler call. It encodes two conditional branches and a short jump. Nineteen decoded bytes differ within two spans, `0x5B1D0–0x5B1DD` and `0x5B1E5–0x5B1EA` inclusive. These are **decoded offsets**, unsuitable for editing the UPG directly. The rectangle routine at `0x59B1E`, menu strings, EDIDs and saved preset format are unchanged relative to stock M2B208.

## Repacking and verification

[`firmware.py`](../p3421w/firmware.py) uses the last of three 80-byte records, at file offset 192. The second scaler starts at `0x14D25E`. Its raw DEFLATE stream starts at `0x1B931E` and spans 477,209 bytes. The decoded program is 1,270,696 bytes.

1. Validate the exact source, directory fields, scaler sum, CRCs, program size and decoded hash.
2. Apply the selector edit. Check the edited program’s hash before compressing.
3. Compress with raw DEFLATE, level 9, 32 KiB window and memory level 6. End blocks at decoded offsets 720,896 and 1,249,334 with `Z_BLOCK`. These boundaries reproduce the required length without moving resources. A different compressor can emit different bytes. The final UPG must match the full reference hash.
4. Recompute the application CRC-32 (little-endian), component CRC-32 (big-endian), component byte sum and directory record byte sum. The CRCs are MSB-first, polynomial `0x04C11DB7`, initial value and final XOR zero. Both sums are modulo 65,536.
5. Check every byte outside the stream and the four integrity fields against the original. Verify the full output hash, decode it again and compare its behavior with stock. Only `build` saves anything. It reads back a temporary file, then uses a hard link to create a new output without overwriting an existing path. Choose a local filesystem that supports hard links.

The six-byte trailer contains the decoded length and two unexplained bytes, `FE 79`. The builder preserves the full trailer. One successful boot leaves the purpose of these bytes unresolved. The first scaler, USB controller payload and startup code are unchanged from **M2B208**. No M2B205 image was available for comparison.

## What the tests cover

The [limited AEON interpreter](../p3421w/scaler.py) models only the instructions used in the selector and rectangle calculation. It checks the arguments, call targets, return path and computed rectangles. No firmware instruction runs natively.

- 3 input choices × 3 presets × 3 layout paths (single input and two PBP settings) × 7 source sizes × 2 crop settings = **378** comparisons.
- **14** cases route HDMI 5:4 to source-fit mode. The other **364** retain stock geometry. **9** additional picture-in-picture (PIP) checks leave the scaler call skipped.
- Uncropped 1920 × 1080 and 2560 × 1440 both give `(x, y, width, height) = (440, 0, 2560, 1440)`. With simulated 97% cropping and integer alignment, a 1080p example gives 436 and 444 columns. The PS5 signal’s crop setting is unknown.

The model does not predict full boot behavior, which crop path will be used for every timing, subsequent image processing or reliability on other monitors.

From the repository root, run the synthetic tests alone or include a local Dell input to exercise the complete builder.

```sh
python3 -m unittest discover -s tests -v
P3421W_INPUT="$HOME/Downloads/Dell_P3421W_FWUpdate_M2B208_macOS.pkg" \
  python3 -m unittest discover -s tests -v
```

The first run skips the five tests that need firmware. Optionally set `P3421W_REFERENCE` to a previously verified local custom UPG for a direct byte comparison. If a check fails, keep the original file and report the error. Do not relax the hash checks.

## References

- [AEON R2 instruction definitions by shinyquagsire23](https://github.com/shinyquagsire23/ghidra-aeon) informed the instruction decoder.
- [MST9U container research by franc1sc0sv](https://github.com/franc1sc0sv/monitor-firmware/blob/main/docs/hardware/mst9u-container.md) describes a related Samsung scaler and helped identify the CRC convention.
- [MStar packing code for another product family](https://github.com/Toysoft/mstar/blob/master/Chakra3_017a0d6_20170731/scripts/BinIDPackFiles_Compress.py) provided context for the container format. The offsets and checks here were verified against the Dell files.
