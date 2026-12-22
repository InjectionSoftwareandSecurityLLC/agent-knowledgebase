---
title: Web Audio Visualizers and Synced Lyrics
summary: How a page can draw audio as it plays and show lyrics in time with it, and the browser rules (autoplay, cross-origin, iOS volume) that decide what's possible.
sensitivity: public
skills:
  - ../../../skills/engineering/web/audio_player/SKILL.md
external: []
last_verified: 2026-12-06
---

# Web Audio Visualizers and Synced Lyrics

> **In short:** Route an `<audio>` element through the Web Audio API, read its spectrum with an `AnalyserNode` each animation frame, and draw it. This works only for audio the page is allowed to inspect, never for embedded players from other sites. Lyrics in timed cues (SRT or WebVTT) are matched against the element's `currentTime`.

A music site can do more than play a file: bars that move with the sound, lyrics that light up line by line. Both rest on a few browser APIs, and on rules that exist to protect users and other sites.

## The audio graph

The Web Audio API processes sound as a graph of nodes. To analyse an existing `<audio>` element, create a `MediaElementAudioSourceNode` from it. The element is then "re-routed" into the graph[^wa-mes], so the graph's output must be connected to the destination (the speakers) or nothing is heard.

A typical chain is:

```text
<audio> → MediaElementAudioSourceNode → GainNode → AnalyserNode → destination
```

## Reading the spectrum

An `AnalyserNode` exposes the current frequency spectrum. `getByteFrequencyData()` fills an array of integers "on a scale from 0 to 255", each representing "the decibel value for a specific frequency".[^gbfd] The array has `frequencyBinCount` entries (half the `fftSize`), and "[t]he frequencies are spread linearly from 0 to 1/2 of the sample rate"; at 48 kHz, the last bin is 24,000 Hz.[^gbfd]

Because the bins are **linear** while musical pitch is closer to logarithmic, a naive bar chart gives most of its width to treble. Grouping bins on a logarithmic scale (few bins per bar in the bass, many in the treble) usually looks more musical. That choice is aesthetic, not a rule.

Draw in a `requestAnimationFrame` loop, and stop the loop when playback stops.

## What the browser won't allow

**Starting sound needs the user.** A new `AudioContext` "will always begin in the suspended state", and a browser may refuse to let it start until the page has sticky user activation, such as a click.[^wa-start] In practice, create or `resume()` the context inside a click or tap handler.

**Other sites' audio is off limits.** To stop one origin from reading another origin's content, a `MediaElementAudioSourceNode` "MUST output silence" for media that the fetch labelled CORS-cross-origin.[^wa-cors] Audio from another domain can be analysed only if that server sends CORS headers and the element requests it with the `crossorigin` attribute. Embedded players (Spotify, YouTube, SoundCloud iframes) expose no audio to the page at all, so no visualizer can follow them.

**iOS ignores script volume.** Apple's documentation states: "On iOS devices, the audio level is always under the user's physical control. The volume property is not settable in JavaScript. Reading the volume property always returns 1."[^apple-ios] A `GainNode` in the graph is the usual way to give the page its own volume control. *(Apple's guide is archived; recent developer reports describe the same behaviour.[^apple-forum])*

## Lyrics in time

**SRT (SubRip)** is the simplest timed-text format: a counter, a timecode line such as `00:02:16,612 --> 00:02:19,376`, one or more lines of text, and a blank line.[^srt] It has no official specification and "no official character encoding standard", so save files as UTF-8 and parse leniently.[^srt]

**WebVTT** grew out of it. A format first called WebSRT, "based on parts of the SubRip format, but … not fully compatible with it", became WebVTT.[^srt] WebVTT files start with `WEBVTT` and use a full stop before the milliseconds.[^vtt] It's a W3C Candidate Recommendation Draft[^vtt] and works natively with the HTML `<track>` element.

| | SRT | WebVTT |
|---|---|---|
| Standard | None; de facto | W3C (Candidate Recommendation Draft) |
| Milliseconds separator | `,` | `.` |
| Header | None | `WEBVTT` |
| Native `<track>` support | No | Yes |

For lyrics drawn by the page's own code, either works: parse the cues, and on each `timeupdate` (or animation frame) highlight the cue whose start and end bracket `currentTime`. For captions shown by the browser itself, use WebVTT.

## Further reading

- W3C, *Web Audio API 1.1*: the graph model, `AnalyserNode`, and the security rules.
- MDN, *Visualizations with Web Audio API*: a worked canvas example.
- W3C, *WebVTT: The Web Video Text Tracks Format*: cue syntax and styling.

## References

[^wa-mes]: W3C, *Web Audio API 1.1*, Working Draft, 22 September 2026, §1.22 "The MediaElementAudioSourceNode Interface" (the `mediaElement` member: "The media element that will be re-routed"). https://www.w3.org/TR/webaudio-1.1/ (accessed 2026-12-06).
[^wa-start]: Ibid., §1.1.1 (`onstatechange`) and §1.2 "The AudioContext Interface" ("allowed to start").
[^wa-cors]: Ibid., §1.22.4 "Security with MediaElementAudioSourceNode and Cross-Origin Resources".
[^gbfd]: MDN Web Docs, *AnalyserNode: getByteFrequencyData() method*. https://developer.mozilla.org/en-US/docs/Web/API/AnalyserNode/getByteFrequencyData (accessed 2026-12-06).
[^apple-ios]: Apple, *Safari HTML5 Audio and Video Guide*, "iOS-Specific Considerations" (archived documentation). https://developer.apple.com/library/safari/documentation/audiovideo/conceptual/using_html5_audio_video/Device-SpecificConsiderations/Device-SpecificConsiderations.html (accessed 2026-12-06).
[^apple-forum]: Apple Developer Forums, "iOS - Control HTML video volume programmatically". https://developer.apple.com/forums/thread/45096 (accessed 2026-12-06).
[^srt]: Wikipedia, *SubRip*. https://en.wikipedia.org/wiki/SubRip (accessed 2026-12-06).
[^vtt]: W3C, *WebVTT: The Web Video Text Tracks Format*, Candidate Recommendation Draft, 20 May 2026. https://www.w3.org/TR/webvtt1/ (accessed 2026-12-06).
