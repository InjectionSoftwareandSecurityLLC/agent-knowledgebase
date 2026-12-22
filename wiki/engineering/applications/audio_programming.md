---
title: Audio Programming
summary: "Digital audio as a stream of samples at a fixed rate delivered in buffers, the real-time callback whose one rule is to return in time and never block, and the trade-off between buffer size and latency."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# Audio Programming

> **In short:** Digital audio is a stream of samples (amplitude values) at a fixed sample rate (e.g. 44,100/second), delivered to and from the hardware in small buffers. Your code supplies each buffer in a **real-time audio callback** that runs on a high-priority thread with a hard deadline: it must return the next buffer before the hardware needs it, or the user hears a click or dropout. The one unbreakable rule follows: **never block in the callback** — no locks, no memory allocation, no file or network I/O, nothing with unbounded latency. Buffer size trades latency against the risk of dropouts.

Audio feels different from most programming because it has a hard real-time deadline a human can hear being missed.

## Samples, rate and buffers

Sound is a continuous wave; a computer stores it as **samples** — amplitude values taken at a fixed **sample rate** (44,100 Hz for CD, 48,000 Hz common for video). More samples per second captures higher frequencies ([numbers in computers](../fundamentals/numbers_in_computers.md) covers the float/int representation). Samples move between your program and the sound hardware in **buffers** (blocks of N samples per channel), not one at a time, because per-sample overhead would be ruinous.

## The real-time callback and its one rule

The audio system calls your code on a high-priority thread to fill (or consume) each buffer, and that callback has a deadline: the next buffer must be ready before the current one finishes playing. Ross Bencina's treatment frames the whole discipline around this deadline and reliable scheduling.[^bencina] The OS or audio driver schedules the callback; the caller.s "job is to return audio by the required deadline" — Apple's CoreAudio, Windows' time-critical threads/MMCSS and Linux RT scheduling exist for exactly this.[^bencina]

From the deadline comes the rule that governs all audio code: **the callback must never do anything that can take an unbounded or unpredictable amount of time.** In the callback, do not:
- **allocate or free memory** (`malloc`/`new`/GC can block),
- **take a lock** that a non-real-time thread holds (priority inversion),
- **do file, network or console I/O**,
- **call anything that might do the above** (many library calls allocate).

Pre-allocate everything, and pass data to the callback with wait-free structures (a lock-free ring buffer / single-producer-single-consumer queue), not mutexes. This connects directly to [concurrency models](../fundamentals/concurrency_models.md) and [memory and pointers](../languages/c/memory_and_pointers.md).

## Latency versus dropouts

Buffer size is the central tuning knob:
- **Small buffers → low latency** (the gap between an action and its sound), which live performance and interactive apps need — but less headroom, so any late callback causes a dropout (an audible click/glitch).
- **Large buffers → high latency** but robust against occasional scheduling delays — fine for playback.

Choose the smallest buffer that reliably makes its deadline on the target hardware. Round-trip latency also includes the OS, the driver and the hardware, not just your buffer.

## Where the work goes

- **Playback/recording:** use the platform API (CoreAudio, WASAPI, ALSA) or a cross-platform layer (PortAudio, JUCE, miniaudio). Don't talk to hardware directly.
- **DSP** (effects, synthesis) runs in the callback, so it must be allocation- and lock-free, and fast enough to beat the deadline every time.
- **Encoding/decoding and file formats** ([serialization formats](../data/serialization_formats.md)) happen off the real-time thread.

The mental model that prevents most audio bugs: there is a thread you must never make wait, and a human ear that will hear it if you do.

## Footnotes

[^bencina]: Ross Bencina, *Real-time audio programming 101: time waits for nothing*. http://www.rossbencina.com/code/real-time-audio-programming-101-time-waits-for-nothing (accessed 2026-12-11).
