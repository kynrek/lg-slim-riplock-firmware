# Riplock off for two slim LG DVD writers: GP60NB50 and GP65NB60

Scripts that remove the 4x read limit on video DVDs from the firmware of an LG GP60NB50 (firmware 1.00) or GP65NB60 (firmware RF01). They change five bytes in **your own** dump of **your own** drive.

**Riplock** is a limit in the drive's firmware that makes it read video DVDs slowly, usually to keep it quiet. These two drives read at up to 8x, but drop to 4x when the disc has a `VIDEO_TS` folder and CSS copy protection.

| Drive | Same disc, before | Same disc, after | Status |
|---|---|---|---|
| GP60NB50 1.00 (MT1885 chip) | 33 min 42 s, 3.7 MB/s | **17 min 3 s, 7.4 MB/s** | Works: 1 of 1 drives flashed, 1 timed |
| GP65NB60 RF01 (MT1887 chip) | 33 min 28 s, 3.7 MB/s | **16 min 48 s, 7.5 MB/s** | Works: 4 of 4 drives flashed, all 4 timed with the same disc before and after |

## Read this first

- **This can permanently kill your drive.** If the new firmware starts and then hangs, there is no known way back over USB. You would need a flash programmer on the chip.
- **It has been done on five drives**: one GP60NB50 (a $10 thrift store find) and four GP65NB60. All five were updated successfully. All five now read DVDs about twice as fast. Each was timed with the same disc before and after.
- **The published scripts have been tested end to end on one real drive of each model**: back to the original firmware, then patched again, from a fresh clone of this repo in a clean container. All four flashes read back correctly. The same disc took about 34 and a half minutes on the original firmware and about 17 and a half on the patched one, in both drives. See [End-to-end test](#end-to-end-test-of-the-published-scripts).
- My other three GP65NB60 were flashed with an earlier version tied to my own setup, which sends the same command sequence and builds byte-identical images.
- **Recovering from an interrupted flash has only been tested in the simulator**, on both models.
- **Never flash an image or dump from another drive**, even the same model. Each image belongs to the one drive it was made from.
- **There are no firmware files here, on purpose, and please don't post yours.** The firmware is LG's copyright, and every dump holds that drive's own serial number and calibration. You make your own.
- Only for the exact versions above. The scripts refuse anything else.
- No warranty. You do this at your own risk.

## What you need

- Linux with Python 3 (no extra packages), root, and the `sg` kernel module (`sudo modprobe sg`). **On Windows**, use WSL 2, see below
- The drive on a USB connection and power supply you trust
- A CSS-protected video DVD for the speed test (almost any store-bought movie), and a program that can copy it, such as MakeMKV

### Is my drive one of these?

The case label may show another name, so ask the drive itself:

```
for d in /sys/block/sr*; do echo "/dev/${d##*/}  $(cat $d/device/vendor $d/device/model $d/device/rev | xargs)"; done
```

You need one of these two lines, including the version at the end:

```
/dev/sr0  HL-DT-ST DVDRAM GP60NB50 1.00
/dev/sr0  HL-DT-ST DVDRAM GP65NB60 RF01
```

Any other model or version: stop here. The byte changes don't apply to it, and the scripts will refuse.

### Windows: through WSL 2

This is how all five of my drives were flashed. Install WSL 2 and [usbipd-win](https://github.com/dorssel/usbipd-win), then in PowerShell:

```
usbipd list
usbipd bind --busid 2-8
usbipd attach --wsl --busid 2-8
```

Use the bus ID that `usbipd list` shows for your drive. `bind` needs an administrator window and is only needed once. Windows can't see the drive while it is attached. **Every time you unplug the drive, run `attach` again.** If no `/dev/sr0` appears in WSL, try `sudo modprobe usb-storage`. Don't let the PC sleep or restart, and don't run `wsl --shutdown`, during the flash.

## Files

| File | What it does | Writes to the drive? |
|---|---|---|
| `dump.py` | Reads the whole 1 MiB flash twice, compares, saves both | No |
| `build_patch.py` | Makes the patched image from your two dumps | No, files only |
| `flash.py` | Checks everything, then patches or restores if you add `--write` | **Only with `--write`** |
| `verify.py` | Says whether the drive now has your original or the patched firmware | No |
| `simulate.py` | Runs all of the above against a simulated drive that holds your dump | No, opens no device |
| `slimlg.py` | Shared: addresses for each model, SCSI access | - |

## Steps

Replace `sr0` with your drive and `GP60NB50` with `GP65NB60` if that is yours. Do every step with the same drive, and work on one drive at a time.

Get the scripts:

```
git clone https://github.com/kynrek/lg-slim-riplock-firmware.git
cd lg-slim-riplock-firmware
```

1. **Take a speed baseline.** Copy a whole CSS-protected DVD with your usual program, for example a MakeMKV backup. Note the time, and the MD5 of the result (`md5sum` on the ISO or on each VOB file). Without this you can't tell whether the patch did anything.
2. **Dump twice and compare.** Tray empty:
   ```
   sudo python3 dump.py /dev/sr0 mydumps
   ```
   It must end with `both reads are identical`. Copy both files somewhere safe, not only on this computer: they are your only way back. If you ever change the drive's region, dump again, because that changes the flash.
3. **Build the patched image from your own dump:**
   ```
   sudo python3 build_patch.py GP60NB50 mydumps/GP60NB50_dump_a.bin mydumps/GP60NB50_dump_b.bin mydumps/patched.bin
   ```
   It lists the five changed bytes. It stops if the dumps differ, or if the version, the original bytes or the checksums are not as expected.
4. **Try it in the simulator:**
   ```
   python3 simulate.py GP60NB50 mydumps/GP60NB50_dump_a.bin mydumps/GP60NB50_dump_b.bin
   ```
   The last line must be `42 of 42 cases as expected`. If not, don't flash.
5. **Stop everything that uses the drive**, and stop the kernel from polling it:
   ```
   echo 0 | sudo tee /sys/block/sr0/events_poll_msecs
   ```
6. **Check, without writing:**
   ```
   sudo python3 flash.py patch /dev/sr0 mydumps/GP60NB50_dump_a.bin mydumps/GP60NB50_dump_b.bin mydumps/patched.bin
   ```
   It must say `flash now: your original dump`, `bytes that will change: 5`, `before --write: nothing else to do` and `CHECK ONLY: nothing was written`.
7. **Flash:** the same command with `--write` at the end:
   ```
   sudo python3 flash.py patch /dev/sr0 mydumps/GP60NB50_dump_a.bin mydumps/GP60NB50_dump_b.bin mydumps/patched.bin --write
   ```
   Mine took about 10 seconds. **Do not unplug the drive until it says `read back: MATCHES`.** The boot loader does not reliably report write errors, so the read-back of the whole flash is the only proof.
8. **Unplug the drive, plug it back in, and check that the new firmware stayed.** The drive may have a new name now, so look it up again:
   ```
   sudo python3 verify.py /dev/sr0 mydumps/GP60NB50_dump_a.bin mydumps/GP60NB50_dump_b.bin
   ```
   It must say `has the PATCHED firmware`.
9. **Copy the same disc again.** Compare the time and the MD5 with step 1: about half the time, same MD5.

If a script prints `STOP:`, nothing more is done, and the line says why. If that happens after `unlocked`, **keep the drive powered** and go to the next section.

## Going back

Same preparation as steps 5 and 6, then:

```
sudo python3 flash.py restore /dev/sr0 mydumps/GP60NB50_dump_a.bin mydumps/GP60NB50_dump_b.bin
```

Add `--write` once the check looks right. This is also what to try if a flash is interrupted. **Keep the drive powered**: as long as it still answers, or shows `BOOT` as its revision, a restore should be possible. Restoring a healthy, patched drive has worked on one real drive of each model. Recovering from an interrupted flash has only been simulated.

Restore does not write back the serial number and calibration, because the drive's boot loader never erases most of that area. One exception on the GP65NB60: the sector with the serial number is read, changed and written back during the flash. If the power fails at that moment, the serial number could be lost, and these scripts can't put it back.

## What the five bytes are

The firmware is stored compressed, in 1 KB blocks, each with a check byte. A 16-bit sum covers the whole main firmware. So even a tiny change of code means changing five bytes of flash here.

**GP60NB50 1.00** - one jump now skips the instruction that sets the 4x limit, only in the branch for `VIDEO_TS` plus CSS (unpacked code: bank 13, B944, `2A` to `2D`).

| Flash address | From | To | What it is |
|---|---|---|---|
| 6A368 | 7B | 83 | Check byte of the block |
| 6A456 | 46 | 5C | The riplock byte, compressed |
| 6A457 | 05 | 45 | The riplock byte, compressed |
| E706A | E1 | FF | Image sum |
| E706B | 0F | 4F | Image sum |

**GP65NB60 RF01** - the comparison that triggers the 4x limit now compares with a value that is never reached. The same comparison is in three branches of one function, and because of the compression, the five changed bytes of flash change all three (unpacked code: bank 13, C255, C275 and C28B, `04` to `FF`).

| Flash address | From | To | What it is |
|---|---|---|---|
| 6A171 | 9C | 6E | Check byte of the block |
| 6A2D8 | 0A | 0D | The riplock byte, compressed |
| 6A2D9 | 12 | 52 | The riplock byte, compressed |
| F906A | FF | 02 | Image sum |
| F906B | 93 | A6 | Image sum |

The scripts also contain a SHA-256 of the main firmware of each version, to be sure it is the version these changes were made for. That area holds only LG's program, not the serial number or calibration.

### How the GP65NB60 works

It does the same job as the GP60NB50, but inside it is a different drive:

| | GP60NB50 1.00 | GP65NB60 RF01 |
|---|---|---|
| Chip | MT1885 | MT1887 |
| What sets the 4x limit | One branch, for `VIDEO_TS` plus CSS | The same comparison in three branches of one function |
| What the patch does | Skips the instruction that sets the limit | Makes the comparison never true |
| Code bytes that change after unpacking | 1 | 3 |
| Flash bytes that change | 5 | 5 |
| Image sum is at | E706A | F906A |
| LG updater to learn the write sequence from | Yes | None found; its boot loader has the same logic at other addresses |
| Serial number during a flash | Not touched | Its sector is read, changed and written back |
| Time per 256 KB section when flashing | 1.1 to 1.4 s | 0.9 to 1.1 s |

- **When the limit applies:** when a disc goes in, the firmware looks for a `VIDEO_TS` folder and CSS. With both, it caps the reading speed at 4x. The patch only takes that cap away: it doesn't touch the CSS handling, and you still need a program such as MakeMKV to copy the disc.
- **How it takes a flash:** the boot loader inside the drive does the writing, in four sections of 256 KB. The section at C0000 goes first and clears the "valid" marker, and section 0 goes last and sets it again. The whole flash took about 10 seconds.
- **It works with the tray open.** After the flash the drive runs the new firmware by itself. I still recommend the unplug in step 8, because it shows that the firmware survives a power cut.

## How it was found

1. Dumped the flash with the read-only READ BUFFER command.
2. Worked out the compression and unpacked the code (8051 type), then disassembled it.
3. Found the code that looks for a `VIDEO_TS` folder and CSS and then sets the speed limit to 4x.
4. Changed that code in the compressed data, then recalculated the block's check byte and the image sum. As a check, I first confirmed that both formulas give the right result for every block of the untouched firmware, and then unpacked the patched image: one byte of code differed on the GP60NB50, and three on the GP65NB60 (see above).
5. **GP60NB50:** took the write sequence from LG's own updater for this model, by reading it. I did not run it.
6. **GP65NB60:** I found no LG updater. I compared its boot loader with the GP60NB50's instruction by instruction: same logic, other addresses.
7. Ran the flash script against a simulated drive, including failures such as a bad write or the drive disappearing, before touching a real one.

I found no signature check in either firmware, but I did not read all of the GP65NB60's.

## Test results

**Five drives, each with an image made from its own dump.** On every one, the flash read back exactly as planned, and the new firmware was still in place after the drive was unplugged and plugged back in. Each kept its own serial number and calibration.

| Drive | Flash read back | Still correct after a replug | Speed before | Speed after | Gain |
|---|---|---|---|---|---|
| GP60NB50 | Yes | Yes | 33 min 42 s | 17 min 3 s | 1.98x |
| GP65NB60 no. 1 | Yes | Yes | 33 min 28 s | 16 min 48 s | 1.99x |
| GP65NB60 no. 2 | Yes | Yes | 35 min 17 s | 18 min 40 s | 1.89x |
| GP65NB60 no. 3 | Yes | Yes | 36 min 17 s | 19 min 30 s | 1.86x |
| GP65NB60 no. 4 | Yes | Yes | 33 min 37 s | 16 min 56 s | 1.98x |

**GP60NB50 1.00, one drive.** The same disc (7556 MB, CSS) read completely, in the same drive:

| | Time | Average | Unread sectors | Compared with an earlier copy |
|---|---|---|---|---|
| Original firmware | 33 min 42 s | 3.7 MB/s | 0 | Identical (MD5) |
| Patched firmware | 17 min 3 s | 7.4 MB/s | 0 | Identical (MD5) |

The earlier copy came from a different drive. The flash still matched the patched image after the drive had been unplugged and plugged back in.

### End-to-end test of the published scripts

| Drive | Original firmware | Patched firmware | Gain | Copies |
|---|---|---|---|---|
| GP60NB50 | 34 min 38 s, 3.8 MB/s | **17 min 41 s, 7.5 MB/s** | 1.96x | Identical (MD5) |
| GP65NB60 no. 1 | 34 min 37 s, 3.8 MB/s | **17 min 37 s, 7.5 MB/s** | 1.96x | Identical (MD5) |

The same disc (7945 MB, CSS) in both drives, one after the other. All four copies are identical to each other.

**GP60NB50.** On 25 December 2026 I repeated the whole process on the GP60NB50 with the scripts exactly as published here (commit `282eb1a`). The drive had been running the patched firmware since the first flash. Everything ran in a new, plain Ubuntu 24.04 container that had only `git`, `python3`, `sudo` and `ca-certificates` added, from a fresh `git clone` of this repo.

| Step | Result |
|---|---|
| `verify.py` before starting | Patched firmware |
| `simulate.py` | 42 of 42 cases as expected |
| `flash.py restore --write`, using my dump from before the first flash | Read back matches, about 10 seconds |
| `verify.py` | Original firmware |
| `dump.py` | Both reads identical, and identical to my dump from before the first flash |
| `build_patch.py` | Identical to the image from the first flash |
| Copy of a whole CSS disc (7945 MB) on the restored original firmware | 34 min 38 s, 3.8 MB/s, identical (MD5) to an earlier copy |
| `flash.py patch --write` | Read back matches, about 10 seconds |
| `verify.py` | Patched firmware |
| Second copy of the same disc, now on the patched firmware | **17 min 41 s, 7.5 MB/s**, identical (MD5) to the first copy |
| `verify.py` after the copy | Patched firmware |

So the drive went from patched to original and back to patched. With the original firmware it was slow again, and with the patched firmware it was 1.96x as fast. That matches the 17 min 48 s the same drive needed for the same disc on 23 December, after the first flash.

**GP65NB60, drive no. 1.** On 26 December 2026 I did the same with a GP65NB60, in a new container with a fresh clone (commit `a87bf76`; the scripts are the same as in `282eb1a`, only the README had changed).

| Step | Result |
|---|---|
| `verify.py` before starting | Patched firmware |
| `flash.py restore --write`, using my dump from before the first flash | Read back matches, about 10 seconds |
| `verify.py` | Original firmware |
| `dump.py` | Both reads identical, and identical to my dump from before the first flash |
| `build_patch.py` | Identical to the image from the first flash |
| `simulate.py` | 42 of 42 cases as expected |
| Copy of the whole disc on the restored original firmware | 34 min 37 s, 3.8 MB/s |
| `flash.py patch --write` | Read back matches, about 10 seconds |
| `verify.py` | Patched firmware |
| Second copy of the same disc, now on the patched firmware | **17 min 37 s, 7.5 MB/s**, identical (MD5) to the first copy |
| `verify.py` after the copy | Patched firmware |

Not covered by these tests: I didn't unplug the drives after these flashes (step 8). It was one drive of each model.

To do this in a container yourself, pass it both device nodes of the drive and the right to send write commands: `docker run --device /dev/sr0 --device /dev/sg0 --cap-add SYS_RAWIO ...`. The `sg` number is often different from the `sr` number; `ls /sys/block/sr0/device/scsi_generic` shows it. Do step 5 on the host, not in the container, and make sure yourself that nothing on the host uses the drive: from inside a container, `flash.py` can't see the host's programs.

### Speed tests of the GP65NB60

**GP65NB60 RF01, drive no. 1.** The same disc (7511 MB, CSS) read completely, in the same drive:

| | Time | Average | Unread sectors | Data |
|---|---|---|---|---|
| Original firmware | 33 min 28 s | 3.7 MB/s | 0 | - |
| Patched firmware | 16 min 48 s | 7.5 MB/s | 0 | Identical to the first read (MD5) |

**GP65NB60 RF01, the other three drives.** Whole CSS discs again. Several drives were reading at the same time, both before and after, so these times may be a little slower than one drive on its own.

| Disc | Size | Original firmware | Patched firmware | Gain | Drives |
|---|---|---|---|---|---|
| One Piece Collection 8, Disc 3 | 8078 MB | 35 min 17 s, 3.8 MB/s | 18 min 40 s, 7.2 MB/s | 1.89x | Same drive (no. 2) |
| One Piece Collection 8, Disc 4 | 8313 MB | 36 min 17 s, 3.8 MB/s | 19 min 30 s, 7.1 MB/s | 1.86x | Same drive (no. 3) |
| Pokémon Master Quest, Disc 7 | 7563 MB | 33 min 37 s, 3.7 MB/s | 16 min 56 s, 7.4 MB/s | 1.98x | Same drive (no. 4) |
| The Princess Diaries 2 | 7708 MB | no time for this disc | 17 min 53 s, 7.2 MB/s | - | No. 4 |

Drive no. 1 read the Pokémon disc too, in 17 min 23 s. The first three discs were identical (MD5) before and after. All reads, including The Princess Diaries 2, had 0 unread sectors.

This firmware also has code for a possible second limit (4x or 2x) at bank 5, D3BF, that does not depend on CSS. I left it alone, and it did not slow any of these discs down. I found no code that switches it on.

Each time is a single read. Burning, CDs and long-term use are untested on both models.

## Simulator

`simulate.py` runs 42 cases per model: normal patch and restore, a half-written drive, wrong drive, wrong version, damaged dumps, bad writes, a drive that vanishes, and more. All 42 behave as expected on both models. It proves the logic of the scripts, not the behaviour of a real drive.

I used Claude Code to help with the analysis, scripts and testing.
