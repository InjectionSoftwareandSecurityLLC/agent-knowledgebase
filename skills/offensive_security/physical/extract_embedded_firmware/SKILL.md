---
name: extract_embedded_firmware
description: >
  Extract firmware or dump flash from embedded hardware over UART, SPI/I2C,
  or JTAG: wire up the debug interface, capture a live UART boot log, dump
  flash with a hardware programmer or flashrom, and pull firmware over
  JTAG/SWD with OpenOCD. Use when a physical target has a serial port, SPI
  flash, or JTAG pins and you need its firmware, boot log, or flash image
  for analysis.
sensitivity: public
external:
  - path: ../../exploitation/develop_binary_exploit/SKILL.md
    by: author
    summary: Analyze and exploit a binary; extracted firmware becomes the input to this binary-analysis loop.
---

# Extract Embedded Firmware

**Use this when:** you have physical access to an embedded device (router, IoT, lock controller, card, sensor) and want its firmware or flash image — via UART console, SPI/I2C flash read, or JTAG/SWD — to analyze for backdoors, credentials, or memory maps.

## The gate
**Only against systems you are authorized in writing to test, within the agreed scope and rules of engagement.** See [work_within_scope](../../methodology/work_within_scope/SKILL.md) — confirm you may open/alter the device (soldering, desoldering) and that extraction won't render it unusable during the engagement window.

## Rules
- **Work on a sacrificial or spare unit first.** Practice desoldering and probe placement before touching the in-scope device; if only one unit exists, do the least-destructive method first.
- **Start with the cheapest, least-destructive interface** (UART boot-log, then SPI flash in-circuit, then JTAG/SWD, then desoldering) and escalate only when the lower rungs fail.
- **Identify the flash part before dumping.** Read its silkscreen/label, check the datasheet for the interface (SPI vs I2C), voltage, and package; set the programmer voltage and protocol to match or you can destroy the chip.
- **Never assume a UART console is a shell.** A boot log is still a win (kernel version, config, init scripts, sometimes a root shell or credentials). Capture the raw log before trying to interrupt the boot.
- **Preserve the exact image and record provenance** (device, firmware version, date, dump method, chip, offsets). A corrupt or partial dump is worse than no dump if you mislabel it.
- **Ground everything common** and never hot-swap connections on a live target unless the interface is designed for it; ESD and floating lines corrupt dumps.

## Steps
1. **Identify interfaces on the board.** Look for the UART TX/RX pads (often 3-4 pins, 3.3V or 5V), SPI flash chip (8-pin, `W25Qxx`/`MX25L`/`S25FL` etc.), and JTAG/SWD header (10-pin, or pads). Read the flash chip label and note voltage (1.8V/3.3V) and package.
2. **UART: capture a live boot log.** Wire a USB-UART adapter to TX/RX/GND (RX→TX, TX→RX, common GND), set 115200 baud by default (try 9600/57600 if garbled), and use `minicom`/`picocom` to log the boot. Press keys/break to try to drop into a bootloader prompt (often U-Boot), then `saveenv`/`printenv`/`md`/`nand read` if present.
   - Example (picocom): `picocom -b 115200 /dev/ttyUSB0 --logfile bootlog.txt`; interrupt U-Boot with `\x00`/space at power-on.
3. **SPI/I2C: read the flash in-circuit.** Use `flashrom` with a hardware programmer (e.g. CH341A) or `spi-pi` on a Raspberry Pi, with the exact chip in `-c`. Read full size and save the image; read twice and compare hashes to confirm a clean dump before analysis.
   - Example (flashrom): `flashrom -p ch341a_spi -c "W25Q64BV" -r flash.bin` (use the exact chip string; mismatch can brick).
4. **JTAG/SWD: dump via OpenOCD.** Attach a debugger (e.g. J-Link, ST-Link, or an FT232H), write an OpenOCD config for the target (CPU and flash), halt, and read flash memory to a file. Use for firmware extraction and also for live register/memory inspection during exploitation.
5. **Verify the dump.** Confirm size matches the chip, hash twice, and check for a valid filesystem header (`UBIFS`, `JFFS2`, `squashfs`, `uImage`) with `binwalk`/`strings` before extracting or reflashing anything.
6. **Back up and, if needed, restore.** Keep a pristine copy; if you must reflash to return the device to service, write back from the verified dump and re-test boot.

## Decisions
- If the target has a live UART boot console → capture the boot log first; you often get credentials, kernel/version, and a bootloader prompt without touching flash.
- If UART is absent or useless but an SPI flash is visible → use an in-circuit SPI read before desoldering; desolder only if in-circuit probing fails or the pins are not accessible.
- If a JTAG/SWD port exists → prefer it for both firmware and live analysis; it's the richest interface.
- If the flash is a BGA/other non-accessible package and you have no debug port → the firmware may not be extractable in scope; report the limitation.
- If unsure → grill the maintainer.
