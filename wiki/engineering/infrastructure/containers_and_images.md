---
title: Containers and Images
summary: What a container is, how an image is built in layers, and the Dockerfile habits that keep builds fast, small and repeatable.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/containerize_app/SKILL.md
  - ../../../skills/engineering/infrastructure/deploy_service/SKILL.md
external: []
last_verified: 2026-12-11
---

# Containers and Images

> **In short:** A container is an ordinary process run in isolation from the rest of the machine, started from an image. An image is a stack of layers produced by a build, and most of what makes a good Dockerfile is arranging those layers so the cache works for you, the final image carries only what it runs, and the base is a version you chose on purpose.

## What a container is

Docker's own introduction describes a container as an ordinary process that runs in isolation, with its own filesystem and its own view of processes, network interfaces and hostname.[^container] It is not a small virtual machine. Every container on a host shares that host's kernel, and nothing boots an operating system.[^container] Two consequences follow. Starting one is about as cheap as starting a process. And the isolation is only as strong as the kernel it shares, so a container is a packaging and separation tool, not a substitute for patching or for running as an unprivileged user.

The image is where the container's files come from. A new container adds a thin writable layer on top of the image layers, and that layer does not persist after the container is deleted.[^storage] Data you want to keep therefore belongs in a volume (see [Compose and local stacks](compose_and_local_stacks.md)).

## Building an image

A Dockerfile is a list of instructions. Each build step produces a layer, and the builder caches them. If a layer's inputs change, that layer and every layer after it are rebuilt.[^cache] So the order of instructions is a performance decision: put what changes rarely (installing dependencies) before what changes often (copying your source).

For a Go program that looks like this:

```dockerfile
# syntax=docker/dockerfile:1
FROM golang:1.27 AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -o /out/app ./cmd/app

FROM gcr.io/distroless/static-debian13:nonroot
COPY --from=build /out/app /app
ENTRYPOINT ["/app"]
```

The module files are copied and downloaded first, so editing a source file leaves the download layer cached. The second `FROM` starts a new stage, and `COPY --from` brings across only the built binary; the compiler and intermediate files are left behind and are not saved in the final image.[^multistage]

## Slimming and repeatability

- **Multi-stage builds** are the main tool for small images, as above.[^multistage]
- **A `.dockerignore` file** excludes files the build does not need, using patterns like those in `.gitignore`.[^bp] It keeps the build context small, keeps `.git` and local secrets out of `COPY . .`, and stops irrelevant file changes from invalidating the cache.
- **Pin the base image.** Tags are mutable: a publisher can point `alpine:3.21` at a newer patch release, so two builds of the same Dockerfile may differ, and you have no audit trail of what you ran.[^bp] Pinning to a digest guarantees the same image even if the tag is replaced.[^bp] The trade-off is that a pinned digest also never gets security fixes on its own, so pair it with something that proposes updates.
- **Combine `apt-get update` with the install in one `RUN`.** Docker's guidance shows `RUN apt-get update && apt-get install -y --no-install-recommends ...` as one instruction, so a stale cached update layer cannot be paired with a new install.[^bp]
- **Use `--no-cache`** for a clean build when you need the latest versions of dependencies.[^bp]

## Who the process runs as

If a service can run without privileges, Docker's guidance is to use `USER` to switch to a non-root user, created in the Dockerfile.[^bp] The same page advises an explicit UID and GID, because the numbers assigned to a user are otherwise chosen on each rebuild.[^bp] Some base images ship a ready-made unprivileged user, as the `:nonroot` tag in the example does.

## Start-up behaviour

`RUN`, `CMD` and `ENTRYPOINT` each have two forms. The exec form is a JSON array and avoids shell string munging; the shell form runs the command through a shell.[^ref] A practical consequence is that with the shell form your program runs as a child of a shell and may not receive stop signals directly, so services normally use the exec form. That last inference is a judgement from the two definitions, not a statement in the reference.

## What bites

- **Secrets in the image.** Build arguments and environment variables are not suitable for secrets, because they persist in the final image; Docker's guidance is to use secret mounts or SSH mounts instead.[^secrets]
- **`latest` in production.** An untagged `FROM` or `latest` makes the deployed version depend on when the build ran.
- **Writing state inside the container.** The container's writable layer goes away with the container.
- **Big build contexts.** Without a `.dockerignore`, `COPY . .` sends everything, including `node_modules` or build output, and any change busts the cache.

## Further reading

- Docker, [*Building best practices*](https://docs.docker.com/build/building/best-practices/): the source for most of the habits above.
- Docker, [*Dockerfile reference*](https://docs.docker.com/reference/dockerfile/): every instruction in detail.

**Defending it in operation:** [Container Hardening](../../defensive_security/hardening/container_hardening.md) (Defensive Security).

## References

[^container]: Docker, Inc., *What is a container?*, Docker Docs. https://docs.docker.com/get-started/docker-concepts/the-basics/what-is-a-container/ (accessed 2026-12-11).
[^cache]: Docker, Inc., *Docker build cache*, Docker Docs. https://docs.docker.com/build/cache/ (accessed 2026-12-11).
[^multistage]: Docker, Inc., *Multi-stage builds*, Docker Docs. https://docs.docker.com/build/building/multi-stage/ (accessed 2026-12-11).
[^bp]: Docker, Inc., *Building best practices*, Docker Docs. https://docs.docker.com/build/building/best-practices/ (accessed 2026-12-11).
[^storage]: Docker, Inc., *Storage drivers*, Docker Docs. https://docs.docker.com/engine/storage/drivers/ (accessed 2026-12-11).
[^secrets]: Docker, Inc., *Build secrets*, Docker Docs. https://docs.docker.com/build/building/secrets/ (accessed 2026-12-11).
[^ref]: Docker, Inc., *Dockerfile reference*, Docker Docs. https://docs.docker.com/reference/dockerfile/ (accessed 2026-12-11).
