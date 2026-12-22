---
name: game_prototype
description: >
  Stand up a real-time game or interactive sim prototype: a fixed-timestep loop
  decoupled from rendering, and choosing an engine vs a framework vs hand-rolling.
  Use when building a game, a physics sim, or any real-time interactive loop.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/applications/game_loops_and_engines.md
external: []
---

# Prototype a Game

**Use this when:** you're building a game or any program with a continuous real-time loop. The loop timing and engine trade-offs are in [game loops and engines](../../../../wiki/engineering/applications/game_loops_and_engines.md).

## Pick your level of tool
- **Full engine (Godot, Unity, Unreal):** 3D or large 2D, an editor and asset pipeline, team content work. Most of your time becomes content, not loop code.
- **Framework/library (raylib, SDL, LÖVE, Bevy):** you keep the loop and structure, it gives windowing/rendering/input. Best for small games, tools, visualisers and learning.
- **Hand-rolled:** only the tiniest things or to learn — you'll end up rebuilding what engines already solved.

For a quick prototype, favour a framework or engine over hand-rolling; spend effort on the idea, not plumbing.

## Get the loop right
- **Decouple simulation from rendering.** Advance physics/logic in a **fixed timestep** (e.g. 1/60 s) using a time accumulator, and render as often as you can, interpolating between the last two states for smooth motion. Don't step the simulation by the variable frame time — it makes physics frame-rate-dependent and non-deterministic.
- **Clamp the catch-up.** Cap how many fixed steps you run per frame so a slow frame can't trigger a *spiral of death*.
- A fixed step gives deterministic, reproducible physics — needed for replays and networked lockstep.

## Structure
- Keep **update** (advance state from input + dt) separate from **render** (draw current state). Pure update makes the game testable and deterministic.
- Treat simulation, rendering and audio as running on their own cadences — a concurrency concern ([concurrency models](../../../../wiki/engineering/fundamentals/concurrency_models.md)); audio especially has a hard deadline ([audio programming](../../../../wiki/engineering/applications/audio_programming.md)).
- Heavy drawing belongs on the GPU ([graphics pipelines](../../../../wiki/engineering/applications/graphics_pipelines.md)).

## Checklist
1. Engine/framework/hand-rolled chosen to fit the scope?
2. Simulation on a fixed timestep with an accumulator, not variable dt?
3. Rendering decoupled and interpolating between states?
4. Max steps per frame clamped?
5. Update separated from render (testable, deterministic)?

If unsure about scope or which engine → grill the maintainer.
