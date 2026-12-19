# Experimental full-frame ProRes open gate · DC-S9 FW 0210

实验性全画幅开门模式，仅适用于 DC-S9 固件 0210。三个规格均为 23.98p ProRes 422。三个规格均已在一台相机上实拍并完整解码短片。仅提供固定 RAM 离线构建工具，未接入网页激活器。

This offline builder adds three Rec Quality entries for the 59.94 Hz system setting. All request full-frame open gate, 10-bit ProRes 422 at 24000/1001 fps. The two smaller sizes use the same sensor aspect selection as 6K. C4K and UHD refer to **width**. The 4096 output is slightly taller than exact 3:2.

| Badge | Recorded pixels | Nominal Mbps | Whole-file Mbps | Seconds | Decoded frames |
|---|---:|---:|---:|---:|---:|
| 6K | 5952 × 3968 | 1015 | 1388.7 | 7.01 | 168 |
| C4K | 4096 × 2736 | 482 | 661.3 | 7.51 | 180 |
| UHD | 3840 × 2560 | 423 | 581.0 | 6.51 | 156 |

The fixed build recorded all three short clips on one DC-S9. All 504 frames decoded with continuous video timestamps and 48 kHz stereo PCM audio. Whole-file rates include audio and container overhead. The 6K file averaged 173.6 MB/s. Sustained recording remains unverified.

We compared three frames per clip against a 5952 × 3968 HEVC reference of the same scene. After normalizing each full frame to the same size, measured horizontal and vertical scale differed by less than 0.07% across nine comparisons. This supports matching framing in this test. It does not establish identical sensor sampling. C4K uses square pixels and has a 256:171 display aspect ratio.

See [clip measurements and SHA-256 hashes](capture-summary.json). In-camera playback, hardware restore and stock recording after restore remain unverified.

## Reproduce offline

Use Python 3.10+ with Clang, llvm-readobj and llvm-objcopy on PATH. The tests also need the Python package unicorn 2.x. Run from the repository root.

```sh
python -B experimental_prores_og/open_gate.py
python -B experimental_prores_og/test_open_gate.py
```

The build uses **6,864 bytes of fixed RAM** at `0x11E5AC000`. Direct branches reach the menu and recording code without a heap allocation. Optional `--out DIR` writes the image and a JSON manifest for inspection. The commands above run offline. This directory includes no camera transport, boot installer or web activator entry.

On one DC-S9 running 0210, a local service adapter installed the fixed build and independently verified all 6,864 bytes and 38 firmware records. The fixed image SHA-256 is `a84febc0b2512a43db41390dee0e8458cc1f1a024f72157c8975538edb614204`.

## Integration

- Start from stock 0210. The builder reuses the format table and stock quality list from the two pinned menu specifications. It excludes extra All-Intra rows, four unlabeled APS-C donors and one unused full-frame donor. Existing named rows keep their order.
- Never stack this with other unlocks, diagnostic hooks or other scratch users. The fixed window occupies shared scratch space. The size and rate gates and the 254 to 128 MiB recording ring change affect shared paths.
- Under exclusive access, verify identity and idle state. Read the entire scratch range twice and retain its exact contents. Pass the snapshot to `FixedGate(before)`. Its `apply(target)` verifies 38 firmware records, stages the image first and publishes 12 menu pointers last. The host must implement `identity()` returning `("DC-S9", "0210")`, `quiescent()`, `read(address, size)`, `write(address, data)` and `sync(address, size)` for cache synchronization.
- Use `apply(target, restore=True)` with the same snapshot to detach pointers first and restore scratch last. Stop on an unknown or partial write. After a connection failure, verify state before attempting recovery. A power switch cycle may leave RAM changes in place. After card activity stops, power down and remove the battery for 5–10 seconds for a cold reset. Verify stock state before reinstalling.

## Suggested camera checks

1. Confirm 59.94 Hz and idle recording. If measuring framing, take a matching stock 6K reference with stabilization off.
2. After installation, verify all 38 firmware records and the full image. Stop on any mismatch.
3. Check 6K, C4K and UHD badges in descending order, detail dimensions and 23.98p. Record short clips with audio at UHD, C4K and 6K. Check playback and switch back through C4K to UHD. Stop on errors, hangs, blank rows or damaged images.
4. Verify the files as described below. Record the card model, take lengths, warnings and failures.
5. Select stock MOV and close the menu. Restore while idle and verify the original bytes. Retest stock MOV and APS-C recording and check a fresh battery boot.

## Verify recordings

With FFmpeg 6+ and FFprobe on PATH, supply at least one MOV per size in any order. Include audio when recording. Use copies from the same test session.

```sh
python -B experimental_prores_og/verify_clips.py 6K.MOV C4K.MOV UHD.MOV
```

The command checks the codec, pixel format, exact frame cadence, audio duration and complete audio/video decode. It prints frame counts, whole-file bitrates and SHA-256 hashes in input order. Missing sizes and decode errors fail the run. Inspect the image separately for framing, repeated content, color and lower-frame corruption.
