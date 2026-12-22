---
title: Game Loops and Engines
summary: "The loop at the heart of any real-time interactive program — read input, update, render, repeat — why the physics update needs a fixed timestep decoupled from the render rate, and what a game engine gives you over writing it yourself."
sensitivity: public
skills:
  - ../../../skills/engineering/applications/game_prototype/SKILL.md
external: []
last_verified: 2026-12-11
---

# Game Loops and Engines

> **In short:** A game (or any real-time sim or visualiser) runs a loop: read input, advance the world by some time step, render, repeat, as fast as it can. The trap is tying the simulation step to the render frame rate — then the physics behaves differently on a fast machine than a slow one. The fix is a **fixed timestep**: advance the simulation in constant `dt` increments, accumulate real elapsed time, and render whenever you can, interpolating between the last two states. An engine (Godot, Unity, Unreal, or a framework like raylib/SDL) hands you this loop, a renderer, assets and physics so you don't rebuild them.

Any program that must stay responsive while continuously updating — a game, a physics sim, a live visualiser — is built around a loop. Getting its timing right is the whole craft.

## The naive loop and why it breaks

The simplest loop advances the world by however much real time passed since the last frame (a variable `dt`). That seems natural but it couples your simulation to the frame rate: a faster machine takes smaller steps, a slower one takes larger steps, and physics integrated over a large step diverges — collisions get missed, behaviour differs run to run. Gaffer's treatment walks through the failure and the fixes.[^gaffer]

A pure **fixed delta time** ("the simplest way to step forward is with fixed delta time, like 1/60th of a second")[^gaffer] makes the simulation deterministic but ties how fast the game runs to how fast you render — wrong if the render rate varies.

## Fixed timestep, decoupled rendering

The standard solution decouples the two rates. Keep a time accumulator; each frame, add the real elapsed time to it, and run the simulation in fixed `dt` steps while the accumulator holds at least `dt`:

<!-- check: run -->
```python
dt = 1.0 / 60.0           # fixed simulation step
acc, sim_t, frames = 0.0, 0.0, 0
for real_frame in [0.030, 0.008, 0.050]:   # uneven render frames (s)
    acc += real_frame
    while acc >= dt:      # catch the sim up in fixed steps
        sim_t += dt
        acc -= dt
    frames += 1
print(f"{frames} renders, sim advanced {sim_t:.4f}s in fixed {dt:.4f}s steps")
```
<!-- check: output -->
```text
3 renders, sim advanced 0.0833s in fixed 0.0167s steps
```

Render as often as you can, using the leftover `acc` to interpolate between the previous and current simulation states so motion looks smooth. This gives deterministic, reproducible physics (needed for networked lockstep) independent of frame rate.[^gaffer] Guard against the *spiral of death* (a step so slow the catch-up loop never finishes) by clamping the max steps per frame.[^gaffer] Fixed-point or careful float handling matters here ([numbers in computers](../fundamentals/numbers_in_computers.md)).

## What an engine gives you

Writing the loop is easy; writing everything around it is not. An engine provides the loop plus a renderer, asset pipeline, physics, audio, input abstraction, a scene/entity model and usually an editor. Choose by the job:

- **Full engine (Godot, Unity, Unreal):** 3D/large 2D games, teams, an editor and asset workflow. Most of your time is content, not code.
- **Framework/library (SDL, raylib, LÖVE, Bevy):** you keep the loop and structure, get windowing/rendering/input. Good for small games, tools, visualisers and learning.
- **Hand-rolled:** only for the smallest things or to learn; you will rebuild what engines already solved.

The simulation often runs on its own cadence while rendering and audio run on theirs — a concurrency problem ([concurrency models](../fundamentals/concurrency_models.md)); and the heavy lifting goes to the GPU ([graphics pipelines](graphics_pipelines.md)). For a first build, see [prototype a game](../../../skills/engineering/applications/game_prototype/SKILL.md).

## Footnotes

[^gaffer]: Glenn Fiedler, *Fix Your Timestep!*, Gaffer On Games. https://gafferongames.com/post/fix_your_timestep/ (accessed 2026-12-11).
