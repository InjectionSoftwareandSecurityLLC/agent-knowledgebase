---
name: web_api
description: >
  Build a small Python HTTP service: request/response models, handlers, error
  shape, outgoing calls, tests and how to run it — framework-neutral, with the
  common frameworks named. Use when adding or reviewing a small Python web service.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/python/concurrency.md
  - ../../../../../wiki/engineering/languages/python/errors_and_logging.md
  - ../../../../../wiki/engineering/languages/python/testing_with_pytest.md
  - ../../../../../wiki/engineering/languages/python/type_hints.md
external: []
---

# Small Python Web API

**Use this when:** writing or changing a small HTTP service in Python. Scope: services of one or a few modules; a large service follows its own project's structure.

**Pick the framework for the job** (maintainer, 2026-12-11) — this skill is the shape a service should have, not a vote for one framework:
- **Flask** — lightweight WSGI, huge ecosystem, synchronous by default. Good default for a plain CRUD/JSON service.
- **FastAPI** (on Starlette) — async, Pydantic models, generated OpenAPI docs. Good when you want typed models and async I/O.
- **Starlette** — FastAPI's ASGI core without the extras; good for minimal async services.
- **Django + DRF** — batteries-included (ORM, admin, auth) when the service is really an app.

Match the framework the project already uses; for a new one, pick the lightest that covers the need.

## Rules (framework-independent)
- **Environment:** project `.venv`, per [project_conventions](../project_conventions/SKILL.md). Pin the framework, the server (e.g. gunicorn/uvicorn) and the HTTP client (`httpx`/`requests`) with `==` in `requirements.txt`.
- **Layout:** one module (`app.py`) until it's hard to read; then `src/<name>/` with a router/blueprint per area (see [package_project](../package_project/SKILL.md)).
- **Validate at the edge.** Every request body and query param is parsed into a typed model with constraints and rejected with a 4xx if it doesn't fit — never trust incoming JSON. (Pydantic with FastAPI; marshmallow/pydantic or explicit checks with Flask.) Annotate handler return types.
- **Don't block the event loop.** On an async framework, `await` non-blocking calls only; push blocking work to a thread (`asyncio.to_thread`, or a sync handler the framework runs in a threadpool). Never call `requests`/`time.sleep`/blocking file I/O inside `async def`. See [async_code](../async_code/SKILL.md).
- **One error shape.** Expected failures return a consistent body — default to RFC 9457 problem details (`type`, `title`, `status`, `detail`) — with the right status (404 missing, 422/400 invalid). Never put tracebacks or internal paths in a response; log them with `log.exception(...)`.
- **Outgoing calls:** one shared HTTP client with an explicit `timeout=`, created at startup and closed at shutdown.
- **Configuration** from environment variables, read once at startup into one typed object. No secrets in code or git.
- **Binding:** development binds `127.0.0.1`. Binding `0.0.0.0` is a deliberate choice, written in the README, behind a reverse proxy that terminates TLS.
- **State:** no per-request data in module-level variables. Shared state is one object, with a lock if threads can reach it.
- **Logging:** `logging.getLogger(__name__)`, configured once at startup; no secrets or full request bodies.

## Steps
1. Install the framework + server + client into `.venv`, then pin the versions into `requirements.txt` with `==`.
2. Write `app.py` (models, handlers) and run it in the framework's dev mode.
3. Write tests with the framework's test client (Flask `test_client()`, FastAPI/Starlette `TestClient`) — plain `def`, no live server.
4. Cover the happy path, a not-found, and an invalid body (expect the validation status).
5. Run `.venv/bin/python -m pytest`, `.venv/bin/mypy .` and `.venv/bin/ruff check .`.
6. To serve for real: run the production server (gunicorn/uvicorn) behind a reverse proxy.

## Decisions
- If the service must stream → use the framework's streaming response with a generator, and test the stream end to end.
- If background work is long → don't hold the request open; return an id and run the work elsewhere (see the backend domain's background-jobs guidance).
- If handlers need a database → ask which one first; don't choose silently.
- If unsure which framework → grill the maintainer.
