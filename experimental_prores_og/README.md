# Experimental full-frame ProRes open gate · DC-S9 FW 0210

实验性全画幅开门模式，仅适用于 DC-S9 固件 0210。三个规格均为 23.98p ProRes 422。早期 RAM 原型已录制短片，当前动态分配版本仅完成离线测试，未接入网页激活器。

This offline builder adds three Rec Quality entries for the 59.94 Hz system setting. All request full-frame open gate, 10-bit ProRes 422 at 24000/1001 fps. The two smaller sizes use the same sensor aspect selection as 6K. C4K and UHD refer to **width**. The 4096 output is slightly taller than exact 3:2.

| Badge | Recorded pixels | Nominal Mbps | Whole-file Mbps | Seconds | Decoded frames |
|---|---:|---:|---:|---:|---:|
| 6K | 5952 × 3968 | 1015 | 1387.7 | 11.51 | 276 |
| C4K | 4096 × 2736 | 482 | 658.4 | 52.05 | 1248 |
| UHD | 3840 × 2560 | 423 | 580.5 | 8.01 | 192 |

[Clip metadata and hashes](capture-summary.json) come from an earlier instrumented RAM prototype on one body. Whole-file rates include audio and container overhead. The 6K sample averaged about 173 MB/s, above the V90 minimum of 90 MB/s. Short clips cannot establish sustained recording or exact field of view.

## Reproduce offline

Use Python 3.10+ with Clang, llvm-readobj and llvm-objcopy on PATH. The tests also need the Python package unicorn 2.x. Run from the repository root.

```sh
python -B experimental_prores_og/open_gate.py
python -B experimental_prores_og/test_open_gate.py
```

The builder checks the repository's two menu specifications and links a 9,136-byte image with 64 relocations. Optional `--out DIR` writes a template and JSON relocation manifest for inspection. Neither command connects to a camera. The tests run ARM64 instructions in Unicorn and simulate publication, restore, refusal and lost acknowledgements.

## Integration limits

- The builder starts from stock 0210. It reuses the ProRes format table and the original quality list in `alli_add`. It excludes the extra All-Intra rows, four unlabeled APS-C donors and one unused full-frame donor. Existing named rows keep their order. Do not stack this with a menu unlock.
- A host must exclusively control menu and recording consumers, own a 16-byte-aligned 9 KiB executable allocation, stage the image for its actual address and synchronize caches. The observed address window alone proves no ownership. No host adapter, boot changes or activator entry ship here.
- A 48-byte branch island at `0x11E5AC000` bridges the ARM64 branch range. The host must confirm both reservations through `owns_executable(address, size)` before each write, including rollback. Call `OpenGateHeap.prepare(target, base)` under the lock before staging. It reads the reserved bytes twice. Stage the returned object’s `image` and retain the object through restore. The session image includes those original bytes, so its hash may differ from the offline fixture.
- `OpenGateHeap.apply` checks identity, idle state, ownership, the staged image and 38 firmware records plus the reserved branch island. It changes 38 records, publishing 12 menu pointers last. Restore detaches those pointers first. Keep the allocation live until restore and consumer shutdown are verified. On a partial write, lost reservation or connection failure, stop and retain the allocation. Rollback can be incomplete.
- The size and rate gates and the 254 to 128 MiB recording ring change affect shared firmware paths. Isolate the ring change and test stock recording before enabling this in an activator.

## Camera test sequence

The dynamic build has only been tested offline. A verified host is required before step 2.

1. Start from a battery reset. Confirm stock 0210, idle recording and 59.94 Hz. With stabilization off, record a stock 6K 3:2 reference of a fixed, well-lit scene with edge markers and motion. Keep framing and exposure fixed.
2. Verify both reservations, cache handling and all 38 firmware records and the captured island. After applying, read back the entire image and plan. Stop on any mismatch.
3. Check badge order, detail dimensions and 23.98p. Record with audio for 10 seconds each at UHD, C4K and 6K. Play back each clip. Return through C4K to UHD and repeat. Stop on errors, hangs, blank rows or damaged images.
4. Check the files below before longer takes. Record card model, free space, take lengths, warnings and failures. Try 60 seconds per size before any endurance run.
5. Restore while idle, verify all original records and shut down consumers before releasing memory. Retest stock MOV and APS-C recording and check a fresh battery boot.

## Verify recordings

With FFmpeg 6+ and FFprobe on PATH, supply at least one MOV per size in any order. Include audio when recording. Use copies from the same test session.

```sh
python -B experimental_prores_og/verify_clips.py 6K.MOV C4K.MOV UHD.MOV
```

The command checks the codec, pixel format, exact frame cadence, audio duration and complete audio/video decode. It prints frame counts, whole-file bitrates and SHA-256 hashes in input order. Missing sizes and decode errors fail the run. Inspect the image separately for framing, repeated content, color and lower-frame corruption.
