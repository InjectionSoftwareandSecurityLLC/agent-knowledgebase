---
name: containerize_app
description: >
  Package an application as a container image and a local Compose stack: a
  multi-stage Dockerfile, .dockerignore, a non-root user, a pinned base, and a
  compose.yaml with health-checked dependencies. Use when adding or fixing a
  Dockerfile or compose file for any project.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/infrastructure/containers_and_images.md
  - ../../../../wiki/engineering/infrastructure/compose_and_local_stacks.md
external: []
---

# Containerize an App

**Use this when:** an application needs a Dockerfile, a Compose file for local development or a small single-host stack, or an existing one needs review. Scope: Docker and Compose; for a cluster see `deploy_service`.

## Rules
- **Never `latest` and never an untagged `FROM`.** Pin a version tag; pin a digest too when builds must be identical, and set up something that proposes updates.
- **Multi-stage:** build in one stage, then `COPY --from=<stage>` only the artifact into a small final stage.
- **Layer order:** copy dependency manifests and install first, copy source last, so source edits keep the dependency layer cached.
- **`COPY`, not `ADD`**, unless extracting an archive or fetching a URL is the point.
- **A `.dockerignore` always exists** and excludes `.git`, dependency folders, build output and env files.
- **Run as a non-root user** with an explicit UID/GID (`USER`), created in the Dockerfile or taken from the base image.
- **Exec form** for `CMD` and `ENTRYPOINT` (`["/app"]`), so the program is not a child of a shell.
- **Secrets never go in `ARG`, `ENV` or `COPY`.** Use build secret mounts.
- **`apt-get update` and `install` in the same `RUN`**, with `--no-install-recommends`.
- **State lives in volumes**, never in the container's writable layer.
- **Compose:** no top-level `version:` key; services reach each other by service name; a database that others wait on gets a `healthcheck`, and dependents use `depends_on` with `condition: service_healthy`.
- **Compose secrets are not committed.** Real values come from an untracked env file or a secret store.

## Steps
1. Write `.dockerignore` first.
2. Write the Dockerfile with a build stage and a final stage; set `WORKDIR`, `USER`, exec-form `ENTRYPOINT`.
3. Build, then check the configured user: `docker build -t app:dev .` then `docker image inspect --format '{{.Config.User}}' app:dev` prints a non-root user (a `scratch` image has no `id` command to run).
4. Run it: `docker run --rm -p 8080:8080 app:dev`; confirm it answers and that `docker stop` returns promptly (a long wait means the process is not receiving the stop signal).
5. Add `compose.yaml`: the app, its dependencies, named volumes for data, healthchecks.
6. Validate: `docker compose config` prints the merged file with no warnings; `docker compose up --build` works from a clean checkout.
7. Document the `up` and `down` commands. `down -v` deletes named volumes: say so.

## Decisions
- If the language compiles to a static binary → final stage `scratch` or a distroless `:nonroot` image.
- If the app needs a runtime (Python, Node) → a slim official base for the final stage, build tools only in the build stage.
- If a service must be ready before another starts → healthcheck plus `service_healthy`; the dependent still retries its first connection.
- If one-off setup is needed (migrations) → a separate service with `service_completed_successfully`, not an entrypoint script that runs on every start.
- If the target is more than one host → use `deploy_service` and Kubernetes or a managed platform, not Compose.
- If the container runs in production → also [harden_containers](../../../defensive_security/hardening/harden_containers/SKILL.md).
- If unsure → grill the maintainer.
