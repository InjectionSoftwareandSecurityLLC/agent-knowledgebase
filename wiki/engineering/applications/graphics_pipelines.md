---
title: Graphics Pipelines
summary: "How a 3D scene becomes a 2D image: vertices transformed through coordinate spaces into clip space, primitives rasterised into fragments, and a fragment/pixel shader deciding each pixel's colour — the programmable stages you actually write, and why the GPU does this and not the CPU."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# Graphics Pipelines

> **In short:** Drawing 3D on a screen means turning a list of 3D points (vertices) into coloured pixels. The **graphics pipeline** is the fixed sequence that does it: a **vertex shader** transforms each vertex through coordinate spaces into *clip space*; primitives (triangles) are assembled and **rasterised** into *fragments* (candidate pixels); a **fragment shader** (a.k.a. pixel shader) computes each fragment's colour; then depth/blend tests decide what actually lands in the framebuffer. You write the two shader stages; the GPU runs them massively in parallel, which is why graphics runs on a GPU and not the CPU.

Whether you use OpenGL, WebGL, Vulkan, Metal or Direct3D, the shape of the pipeline is the same. Learn it once and every API reads as a variation.

## From model space to the screen

A 3D object is a list of **vertices** (points) with attributes (position, normal, texture coordinates). To appear on screen each vertex is transformed through a series of coordinate systems, conventionally by a **model** matrix (object → world), a **view** matrix (world → camera), and a **projection** matrix (camera → clip space) — the *model–view–projection* chain MDN's WebGL tutorial builds up.[^mvp] The matrix maths is the linear-algebra core of graphics; the key idea is that each stage is a change of coordinate frame.

The output of the vertex stage is **clip space**: a normalised volume where the GPU can cheaply discard (clip) anything outside the view, before the expensive per-pixel work.

## Rasterisation and fragments

After vertices are transformed, triangles are assembled and **rasterised** — converted from geometry into **fragments**, one per pixel the triangle covers. A fragment is a *candidate* pixel: it carries interpolated attributes (colour, texture coords, depth) but has not yet been written. Vertex attributes are interpolated across the triangle's face, so a colour set at three corners becomes a smooth gradient across the surface.

## The shaders you write

The two programmable stages are small programs that run once per vertex and once per fragment:

- **Vertex shader:** runs per vertex, outputs its clip-space position (and passes attributes down).
- **Fragment/pixel shader:** runs per fragment, outputs a colour — this is where lighting, texturing and most visual effects live.

They are written in a shading language (GLSL, HLSL, MSL, WGSL) and compiled for the GPU. Everything else (clipping, rasterisation, depth test, blending) is fixed-function the API configures. Modern APIs (Vulkan, Metal, D3D12, WebGPU) add compute shaders and explicit control, but the vertex→raster→fragment core remains.

## Depth, blending and the framebuffer

Fragments are not pixels until they pass tests. The **depth (Z) buffer** keeps the nearest fragment so near objects hide far ones regardless of draw order. **Blending** combines a fragment with what's already there (for transparency). Survivors are written to the **framebuffer**, which is scanned out to the display — on its own cadence, which is why rendering is decoupled from simulation ([game loops and engines](game_loops_and_engines.md)).

## Why a GPU

Every vertex is transformed by the same shader; every fragment is shaded by the same shader. That is thousands to millions of identical, independent operations — the data-parallel workload a GPU's many cores are built for, and a poor fit for a CPU's few fast cores. The same parallelism is now reused for compute (ML, simulation), but the graphics pipeline is where it came from. GPU memory, buffers and the float formats involved connect to [numbers in computers](../fundamentals/numbers_in_computers.md) and [memory and pointers](../languages/c/memory_and_pointers.md).

## Footnotes

[^mvp]: MDN Web Docs, *WebGL model view projection*. https://developer.mozilla.org/en-US/docs/Web/API/WebGL_API/WebGL_model_view_projection (accessed 2026-12-11).
