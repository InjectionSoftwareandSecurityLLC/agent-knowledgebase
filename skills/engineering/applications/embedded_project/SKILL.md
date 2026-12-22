---
name: embedded_project
description: >
  Start and structure firmware for a microcontroller: the bare-metal super-loop
  plus interrupts, static memory, memory-mapped registers, and when to move to
  an RTOS. Use when writing or structuring code for a microcontroller or other
  resource-constrained device.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/applications/embedded_and_microcontrollers.md
external: []
---

# Start an Embedded Project

**Use this when:** you're writing firmware for a microcontroller. Concepts and the reasons behind these rules are in [embedded and microcontrollers](../../../../wiki/engineering/applications/embedded_and_microcontrollers.md). General C care: [memory and pointers](../../../../wiki/engineering/languages/c/memory_and_pointers.md).

## Structure
- Start with a **super-loop**: `main` does `hardware_init()` then `for(;;)`. Don't add an RTOS until several tasks with independent timing genuinely need it — then use FreeRTOS/Zephyr and add queues/mutexes between tasks.
- **Interrupt handlers stay tiny:** set a flag or push to a ring buffer and return. Do the real work in the loop. A long ISR blocks other interrupts.
- Any variable shared between an ISR and the loop is `volatile`, and multi-byte access to it is guarded against being interrupted mid-update.

## Memory
- **No dynamic allocation.** Allocate everything statically up front — fixed-size buffers and pools sized for the worst case. RAM is tiny, the heap fragments over months of uptime, and there's no one to handle an allocation failure.
- Know your RAM and flash budget and watch it; the linker map tells you what you're using.

## Hardware
- Drive peripherals through their **memory-mapped registers** using the vendor header + datasheet; expect heavy bitwise and `volatile` work. Don't guess addresses or bit meanings — read the datasheet.
- Wrap each peripheral behind a small module so the rest of the code isn't littered with register pokes.

## Toolchain and debugging
- **Cross-compile** on your workstation (e.g. `arm-none-eabi-gcc`) and flash to the board. There's no console: debug with a hardware debugger (JTAG/SWD), an LED, or bytes out a UART.
- Links to other devices are often a hand-rolled wire protocol — see [build a network protocol client or server](../network_protocol_client_or_server/SKILL.md).

## Checklist
1. Super-loop + interrupts, no RTOS unless timing truly demands it?
2. Every ISR short (flag/buffer and return)?
3. ISR↔loop shared state `volatile` and access guarded?
4. Zero dynamic allocation; buffers static and worst-case sized?
5. Hardware driven via datasheet-defined registers, wrapped in small modules?

Safety-critical or certified work has stricter standards (e.g. MISRA) — confirm the target's rules. If unsure about the chip, toolchain or timing budget → grill the maintainer.
