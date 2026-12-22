---
title: Compose and Local Stacks
summary: How a Compose file describes a multi-container stack, how start-up order and readiness really work, and how to keep state, secrets and variants straight.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/containerize_app/SKILL.md
  - ../../../skills/engineering/infrastructure/deploy_service/SKILL.md
external: []
last_verified: 2026-12-11
---

# Compose and Local Stacks

> **In short:** A `compose.yaml` file declares the services, networks and volumes of an application, and `docker compose up` creates them together. Compose orders start-up by `depends_on` but only waits for a container to be running, not ready, unless you add a health check and `condition: service_healthy`.

Most real applications are several processes: a web service, a database, a cache. Compose describes them in one file so a developer, a test job or a small single-host deployment can start the whole stack with one command. The file is also a precise, reviewable record of how the pieces connect.

## What the file contains

A Compose application is built from services, networks and volumes.[^model] A service defines how to run a container: its image or build, ports, environment and so on. Named volumes hold data that outlives a container, and the top-level `volumes` section is where they are declared.[^volumes] The Compose Specification's top-level `version` field is informative only and triggers an obsolete warning, so new files omit it.[^version]

```yaml
services:
  web:
    build: .
    ports:
      - "8080:8080"
    environment:
      DATABASE_URL: postgres://app:app@db:5432/app
    depends_on:
      db:
        condition: service_healthy
  db:
    image: postgres:18
    environment:
      POSTGRES_USER: app
      POSTGRES_PASSWORD: app
      POSTGRES_DB: app
    volumes:
      - dbdata:/var/lib/postgresql
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
      interval: 10s
      retries: 5

volumes:
  dbdata:
```

The `web` service reaches the database at the hostname `db`, the service name, because the services share a network. The password is a throwaway for a local stack; anything real comes from a secret, not the file. The health check mirrors the one in Docker's own start-up example.[^startup] The data volume is mounted at `/var/lib/postgresql`: the official image changed the declared volume to that path for PostgreSQL 18 and above (earlier versions mount `/var/lib/postgresql/data` instead), so mounts should target the updated location.[^pgvol]

## Start-up order is not readiness

Compose always starts and stops containers in dependency order, where dependencies come from `depends_on`, `links`, `volumes_from` and `network_mode: "service:..."`.[^startup] But on start-up it does not wait until a container is ready, only until it is running, and a database that needs time before it accepts connections can make the application fail.[^startup] The fix is the `condition` attribute: `service_started`, `service_healthy` (the dependency must pass its `healthcheck` first) or `service_completed_successfully` (it must run to a successful end, useful for a migration job).[^startup]

A health check does not remove the need for the application to retry its first connection. A dependency can restart later, and nothing in `depends_on` helps then. That is a judgement; see [retries, idempotency and timeouts](../backend/retries_idempotency_and_timeouts.md).

## State and cleanup

`docker compose down` removes the containers for the services in the file, the networks defined in it and the default network. Networks and volumes defined as external are never removed, and anonymous volumes are not removed by default.[^down] Named volumes survive unless you add the `-v` (`--volumes`) flag, which removes named volumes declared in the file and anonymous volumes attached to containers.[^down] So plain `down` leaves your data alone and `down -v` is the start-from-nothing command; the second cannot be undone.

The same page notes that anonymous volumes have no stable name, so a later `up` does not mount them again, and that data to be kept between updates should use named volumes or explicit bind mounts.[^down]

## Configuration and variants

A variable can be set in several places. From highest precedence to lowest: `docker compose run -e`; a value interpolated from your shell or an environment file; the `environment` attribute; the `env_file` attribute; the image's `ENV`.[^envprec] A Dockerfile `ARG` or `ENV` applies only if Compose sets nothing for that name.[^envprec] The practical rule is to set each variable in one place.

By default Compose reads `compose.yaml` and an optional `compose.override.yaml`; by convention the first holds the base configuration and the second the local changes.[^merge] For optional services, use `profiles`: a service with no `profiles` attribute is always enabled, and the others start only when their profile is.[^profiles]

```bash
docker compose --profile debug up
COMPOSE_PROFILES=debug docker compose down
```

`down` takes the same option, and then stops the services of that profile together with those that have none.[^profiles]

## What bites

- **Treating Compose as a production orchestrator.** It manages containers on one host. Replication, rolling updates across machines and self-healing belong to [Kubernetes](kubernetes.md) or a managed platform. On a single small host it can be a reasonable choice, with the volume and backup rules from [backups and recovery](backups_and_recovery.md).
- **Secrets in the file.** Values under `environment:` are committed with the file. Keep real credentials in an untracked env file or a secret store.
- **Ports published widely.** `"8080:8080"` publishes on the host's interfaces. Whether that is acceptable is a network decision; see [reverse proxies and TLS](reverse_proxies_and_tls_certificates.md).
- **Forgetting the volume.** A database container with no volume loses its data when the container is replaced.

## Further reading

- Docker, [*Compose file reference*](https://docs.docker.com/reference/compose-file/): every key, in the specification's wording.
- Docker, [*Control startup and shutdown order*](https://docs.docker.com/compose/how-tos/startup-order/): the readiness example above.

## References

[^model]: Docker, Inc., *How Compose works*, Docker Docs. https://docs.docker.com/compose/intro/compose-application-model/ (accessed 2026-12-11).
[^volumes]: Docker, Inc., *Define and manage volumes in Docker Compose*, Docker Docs. https://docs.docker.com/reference/compose-file/volumes/ (accessed 2026-12-11).
[^version]: Docker, Inc., *Version and name top-level elements*, Docker Docs. https://docs.docker.com/reference/compose-file/version-and-name/ (accessed 2026-12-11).
[^startup]: Docker, Inc., *Control startup and shutdown order in Compose*, Docker Docs. https://docs.docker.com/compose/how-tos/startup-order/ (accessed 2026-12-11).
[^down]: Docker, Inc., *docker compose down*, Docker Docs. https://docs.docker.com/reference/cli/docker/compose/down/ (accessed 2026-12-11).
[^envprec]: Docker, Inc., *Environment variables precedence in Docker Compose*, Docker Docs. https://docs.docker.com/compose/how-tos/environment-variables/envvars-precedence/ (accessed 2026-12-11).
[^merge]: Docker, Inc., *Merge Compose files*, Docker Docs. https://docs.docker.com/compose/how-tos/multiple-compose-files/merge/ (accessed 2026-12-11).
[^profiles]: Docker, Inc., *Using profiles with Compose*, Docker Docs. https://docs.docker.com/compose/how-tos/profiles/ (accessed 2026-12-11).
[^pgvol]: Docker Official Images, *postgres*, README, "PGDATA" (version-specific `PGDATA` and the `/var/lib/postgresql` volume change in PostgreSQL 18+). https://github.com/docker-library/docs/blob/master/postgres/README.md (accessed 2026-12-11).
