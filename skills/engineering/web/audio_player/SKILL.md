---
name: audio_player
description: >
  Play audio on a site from several sources (local files, Spotify and YouTube
  embeds) without overlap, with a Web Audio visualizer, synced lyrics from SRT
  files, and gated tracks. Use when a site plays music.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/web_audio_visualizers_and_srt.md
external: []
---

# Audio Player

**Use this when:** a site plays music from more than one source, or needs a visualizer or lyrics. Scope: browser front ends.

## Rules
- **Use a single audio bus.** A source *claims* playback and every other source pauses: local `<audio>` elements, Spotify embeds (through their iFrame API), YouTube (through `postMessage` commands). A source releases playback only if it's **still the maintainer**, because pause events arrive late and must not tear down whatever replaced them.
- **The visualizer works only on same-origin `<audio>`**, through an `AnalyserNode`. Cross-origin embeds can't be analysed; give them a simpler effect (e.g. a pulse) or nothing.
- Create the `AudioContext` on a user gesture. Wire each element into the audio graph only once; a WeakMap remembers which ones are done.
- **Control volume with a `GainNode`.** iOS ignores `element.volume`, and once routed through the graph, the element's own volume is bypassed.
- **Map FFT bins to bars on a perceptual (logarithmic) scale**, not linearly.
- **Synced lyrics:** parse SRT on the client. Each animation frame, find the cue for `currentTime`, and hold the last line briefly after it ends. Validate SRT files with a script that uses **the same parsing rules** as the front end.
- **Gated tracks** can ship as base64 text and be decoded to a Blob URL when unlocked ([client_side_puzzles](../client_side_puzzles/SKILL.md)).
- Every player row uses the same play, pause and seek wiring.

## Steps
1. Write the bus: `claim(kind, el)` and `release(kind, el)`, plus a pause function for each source type.
2. Wire players: local `<audio>` → `play` claims and `pause`/`ended` releases. Hook up the Spotify iFrame API ready callback, and load YouTube with `enablejsapi=1`.
3. Visualizer: AudioContext → source → analyser → gain → output; a bar map; a draw loop on a sized canvas; stop the loop when nothing is playing.
4. Lyrics: SRT parser, a per-frame lookup, a display element.
5. Add a validation script for SRT files to the build.

## Decisions
- If the visualizer is needed for streamed tracks → host a local master copy of the track, since embeds can't be analysed.
- If unsure → grill the maintainer.
