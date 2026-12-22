---
name: http_service
description: >
  Build a small HTTP service or client in Go with net/http: routing, timeouts,
  body limits, graceful shutdown, JSON handlers. Use when writing or reviewing
  a Go server or an HTTP client.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/go/http_services.md
  - ../../../../../wiki/engineering/languages/go/data_and_encoding.md
external: []
---

# Go HTTP Service

**Use this when:** a Go program serves HTTP or calls an HTTP API. Standard library first; add a router or framework only for a stated need.

## Rules
- **Never use `http.ListenAndServe`, `http.Get` or `http.Post` in real code:** the server and `http.DefaultClient` they use have no timeouts.
- **Build your own `http.Server`** with at least `ReadHeaderTimeout` and `IdleTimeout` set. Add `WriteTimeout` only if no handler streams; per-request limits use `http.ResponseController`.
- **Build your own `http.ServeMux`** with `http.NewServeMux()`. Patterns carry the method: `mux.HandleFunc("GET /items/{id}", h)`; read wildcards with `r.PathValue("id")`.
- **Wrap every request body:** `r.Body = http.MaxBytesReader(w, r.Body, limit)` before reading or decoding. Answer 413 when it trips.
- **Decode into a typed struct;** reject unknown fields where the API is strict (`Decoder.DisallowUnknownFields`).
- **Pass `r.Context()`** to every database or outgoing call.
- **Check the error from `Serve`.** It is `http.ErrServerClosed` after a clean shutdown and anything else is a failure.
- **One shared `http.Client`** per program or per upstream, with `Timeout` set. Always `defer resp.Body.Close()`.
- **Build requests with `http.NewRequestWithContext`.**
- **Errors:** log the detail server-side; send the client a short message and the right status via `http.Error`.
- **pprof and admin endpoints** go on a separate localhost listener, never the public mux.

## Steps
1. `ln, err := net.Listen("tcp", addr)`; build `srv := &http.Server{Handler: mux, ReadHeaderTimeout: 5 * time.Second, IdleTimeout: 60 * time.Second}`.
2. `ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)`; `defer stop()`.
3. `go func() { errc <- srv.Serve(ln) }()` with `errc` buffered (size 1).
4. `select` on `errc` and `ctx.Done()`. On `ctx.Done()`, call `srv.Shutdown` with a fresh context that has a timeout, then wait for `errc`.
5. Test handlers with `net/http/httptest`; run `go test -race`.

## Decisions
- If a handler must run longer than `WriteTimeout` → raise it for that route with `ResponseController.SetWriteDeadline`, not globally.
- If WebSockets or hijacked connections are used → `Shutdown` doesn't close them; register `srv.RegisterOnShutdown` to stop them.
- If the service sits behind a browser form → consider `http.CrossOriginProtection` (Go 1.25+).
- If SQL is involved → arguments are passed as parameters, never formatted into the query string.
- If unsure → grill the maintainer.
