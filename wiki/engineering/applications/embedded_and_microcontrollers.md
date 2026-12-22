---
title: Embedded and Microcontrollers
summary: "Programming a chip with kilobytes of RAM and no operating system: the bare-metal loop and interrupts, why you avoid dynamic allocation, memory-mapped hardware registers, and when to add an RTOS — the constraints that make embedded C feel like a different language."
sensitivity: public
skills:
  - ../../../skills/engineering/applications/embedded_project/SKILL.md
external: []
last_verified: 2026-12-11
---

# Embedded and Microcontrollers

> **In short:** A microcontroller is a whole computer on one chip — CPU, RAM, flash, peripherals — with kilobytes of RAM, no operating system by default, and no screen or filesystem. You program it in C (sometimes C++, Rust, or MicroPython) against the hardware directly: your code is a **`main` that sets things up and loops forever**, reacting to **interrupts** from peripherals. The constraints drive the style — avoid dynamic allocation, talk to hardware through **memory-mapped registers**, and keep interrupt handlers tiny. Add a **real-time operating system (RTOS)** only when you need several concurrent timed tasks.

Embedded work is ordinary C ([memory and pointers](../languages/c/memory_and_pointers.md), [numbers in computers](../fundamentals/numbers_in_computers.md)) under hard limits that change which techniques are safe.

## Bare metal: the super-loop and interrupts

With no OS, there is no scheduler and nothing to return to. The classic structure is the **super-loop**: initialise the hardware, then loop forever.

<!-- check: skip: illustrative bare-metal shape; needs a real MCU toolchain to build -->
```c
// Bare-metal shape (illustrative; needs a real MCU toolchain to build/run)
int main(void) {
    hardware_init();          // clocks, pins, peripherals
    for (;;) {                // the super-loop: never returns
        if (flag_from_isr) {  // work signalled by an interrupt
            flag_from_isr = 0;
            handle_event();
        }
        // ... poll, update outputs, maybe sleep until next interrupt
    }
}
```

Events (a byte arrived, a timer fired, a pin changed) are delivered as **interrupts**: the CPU drops what it's doing, runs an **interrupt service routine (ISR)**, and resumes. Two rules keep this reliable:

- **ISRs must be tiny and fast** — set a flag or push to a buffer and return. Do the real work in the loop. Long ISRs block other interrupts.
- **State shared between an ISR and the loop is concurrent state.** Mark it `volatile` so the compiler re-reads it, and guard multi-byte access against being interrupted mid-update. This is the same hazard as [concurrency models](../fundamentals/concurrency_models.md), on one core.

### The ISR-to-loop handoff: a single-producer ring buffer

The canonical structure is a **lock-free ring buffer** with one writer (the ISR) and one reader (the loop). Because exactly one side moves `head` and exactly one moves `tail`, no lock is needed on a single core — each index has a single writer, and `volatile` stops the compiler caching a stale copy. The ISR pushes a byte and returns immediately; the loop drains at its own pace. The program below runs on a workstation but is written exactly as the firmware would be, with `push_from_isr` standing in for the interrupt:

<!-- check: run -->
```c
#include <stdio.h>
#include <stdint.h>

#define CAP 8                       /* power of two, sized for the worst case */
static volatile uint8_t buf[CAP];
static volatile uint8_t head = 0;   /* written only by the ISR  */
static volatile uint8_t tail = 0;   /* written only by the loop */

/* Runs in interrupt context: tiny, no blocking, no malloc. */
static int push_from_isr(uint8_t byte) {
    uint8_t next = (head + 1) & (CAP - 1);
    if (next == tail) return 0;     /* full: drop (or count an overrun) */
    buf[head] = byte;
    head = next;                    /* publish last: reader sees data before index */
    return 1;
}

/* Runs in the super-loop. */
static int pop(uint8_t *out) {
    if (tail == head) return 0;     /* empty */
    *out = buf[tail];
    tail = (tail + 1) & (CAP - 1);
    return 1;
}

int main(void) {
    for (uint8_t i = 1; i <= 5; i++) push_from_isr(i);   /* "interrupts" fire */
    uint8_t b; int sum = 0;
    while (pop(&b)) sum += b;                             /* loop drains later */
    printf("drained sum=%d, empty=%d\n", sum, tail == head);
    return 0;
}
```
<!-- check: output -->
```text
drained sum=15, empty=1
```

Two subtleties that bite in real firmware: write the data *before* advancing `head` (so the reader never sees a published index pointing at a half-written slot — on a weakly-ordered core this needs a memory barrier, not just `volatile`), and make the capacity a power of two so the wrap is a cheap `& (CAP-1)` instead of a modulo. Sizing `CAP` for the worst-case burst is the whole game: too small and the ISR drops bytes.

## Why you avoid `malloc`

Dynamic allocation is discouraged or banned in most embedded code: RAM is tiny, a heap fragments over a device that runs for months, and `malloc` failure mid-operation is hard to handle on a device with no user. The discipline is **allocate everything statically up front** — fixed-size buffers and pools sized for the worst case — so memory use is known at build time and can't fail later. Safety-critical coding standards formalise this.

## Talking to hardware: memory-mapped registers

Peripherals (GPIO, timers, UART, ADC) are controlled by **registers** that appear at fixed memory addresses. You configure and drive hardware by reading and writing those addresses — often a `volatile` pointer to a specific address, with bit operations to set/clear individual control bits. The vendor's header files and datasheet define the addresses and bit meanings; this is why embedded C leans so heavily on bitwise operators and `volatile`.

## When to add an RTOS

A super-loop handles one main rhythm well. When you have **several independent tasks with their own timing** (read a sensor every 10 ms, update a display at 30 Hz, service a comms link), hand scheduling to a small **RTOS** (FreeRTOS, Zephyr): it gives you tasks, priorities, and preemptive or cooperative scheduling with a few kilobytes of overhead. You trade simplicity for real concurrency — now you need the usual synchronisation (queues, mutexes) between tasks. Don't add it until the super-loop genuinely can't meet the timing.

## Toolchain and debugging

You **cross-compile** on your workstation (e.g. `arm-none-eabi-gcc`) and flash the binary to the chip; there's usually no console, so debugging is a hardware debugger (JTAG/SWD), an LED, or bytes out a UART. Constrained links to other systems are often a [custom protocol](network_protocols_and_custom_servers.md). To start a board from scratch, see [start an embedded project](../../../skills/engineering/applications/embedded_project/SKILL.md).
