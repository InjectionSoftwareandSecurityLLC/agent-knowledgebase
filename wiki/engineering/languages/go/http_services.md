---
title: HTTP Services in Go
summary: "Writing an HTTP server and client with net/http: routing, the timeouts that must be set, graceful shutdown, request limits, and reusing clients."
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/go/http_service/SKILL.md
external: []
last_verified: 2026-12-11
---

# HTTP Services in Go

> **In short:** `net/http` is enough for a production server and client, but its conveniences (`http.ListenAndServe`, `http.Get`) have no timeouts. Build your own `http.Server` and `http.Client`, set the timeouts, bound request bodies, reuse the client, and shut down with `Server.Shutdown`.

The standard library's `net/http` package contains both halves: a server that calls a `Handler` for each request, and a `Client` that sends requests. This article covers what to configure and what goes wrong when you don't. Goroutines and contexts, which both halves lean on, are in [Concurrency in Go](concurrency.md); encoding request bodies is in [Data and encoding](data_and_encoding.md).

## Routing

Since Go 1.22 the standard router, `http.ServeMux`, matches an HTTP method and path wildcards in the pattern string.[^routing] A pattern such as `GET /hello/{name}` matches only GET (and HEAD) requests,[^routing] and the handler reads the value with `r.PathValue("name")`.[^http] A request that matches a path but not the method gets a 405 response with an `Allow` header.[^routing]

The precedence rule is that the most specific pattern wins. Two patterns that overlap with neither more specific are a conflict, and registering both panics.[^routing] The wildcard `{$}` matches only the end of the URL, so `/{$}` matches the root path alone, where `/` matches everything.[^http] Third-party routers are a choice, not a need.

`http.Handle` and `http.HandleFunc` register on a shared global mux, `DefaultServeMux`. Create your own with `http.NewServeMux()` so that no imported package can add routes to your server.

## A server with the timeouts set

`http.ListenAndServe(addr, handler)` is convenient, and it returns an error that is easy to ignore: it always returns non-nil.[^http] More important, the server it builds has no timeouts. The `Server` fields document what each timeout covers, and that a zero value means none:[^http]

| Field | Covers |
|---|---|
| `ReadHeaderTimeout` | Reading the request headers. The read deadline is then reset so the handler can decide how long the body may take |
| `ReadTimeout` | Reading the whole request, body included. The documentation says most users will prefer `ReadHeaderTimeout` |
| `WriteTimeout` | Writing the response; reset when a new request's headers are read. Applies to every handler alike |
| `IdleTimeout` | Waiting for the next request on a keep-alive connection |
| `MaxHeaderBytes` | Header size only; it does not limit the body |

At the least, set `ReadHeaderTimeout` and `IdleTimeout`, so a client that opens a connection and sends nothing can't hold it forever. Pick `WriteTimeout` with care: it is one number for every handler, so a streaming or large download needs a longer one. A handler can adjust per request with `http.ResponseController`, whose `SetReadDeadline` sets the deadline for reading the whole request, body included.[^http] `http.TimeoutHandler` wraps a handler with a time limit for the response.[^http]

### Limit what clients can send

The request body is yours to bound. `http.MaxBytesReader` wraps it so that reading past the limit fails, and where possible tells the server to close the connection; the documentation says it exists to stop clients from "accidentally or maliciously" sending a large request that wastes server resources.[^http] Wrap `r.Body` before reading or decoding it. (A server always has a non-nil body, and closes it for you, so a handler need not.[^http])

### The request context

For an incoming request, `r.Context()` is canceled when the client's connection closes, when an HTTP/2 request is canceled, or when `ServeHTTP` returns.[^http] Pass it to every call the handler makes (database, outgoing HTTP) so that abandoned requests stop costing work.

## Graceful shutdown

`Server.Shutdown(ctx)` closes the listeners, then closes idle connections, then waits for active ones to become idle. If the context expires first it returns the context's error.[^http] The call makes `Serve` and `ListenAndServe` return `http.ErrServerClosed` at once, so the program must wait for `Shutdown` to return rather than exit.[^http] `Shutdown` doesn't wait for hijacked connections such as WebSockets; use `RegisterOnShutdown` to tell those to stop.[^http]

`signal.NotifyContext` gives a context that is canceled when a listed signal arrives.[^signal] The program below ties these together. It listens on a random local port so it can run anywhere, sends two requests, and then cancels the context, as a signal would.

<!-- check: run -->
```go
package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"time"
)

func newMux() *http.ServeMux {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /hello/{name}", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprintf(w, "hello, %s\n", r.PathValue("name"))
	})
	mux.HandleFunc("POST /echo", func(w http.ResponseWriter, r *http.Request) {
		r.Body = http.MaxBytesReader(w, r.Body, 16)
		b, err := io.ReadAll(r.Body)
		if err != nil {
			http.Error(w, "body too large", http.StatusRequestEntityTooLarge)
			return
		}
		w.Write(b)
	})
	return mux
}

func run(ctx context.Context, ln net.Listener) error {
	srv := &http.Server{
		Handler:           newMux(),
		ReadHeaderTimeout: 5 * time.Second,
		IdleTimeout:       60 * time.Second,
	}
	errc := make(chan error, 1)
	go func() { errc <- srv.Serve(ln) }()

	select {
	case err := <-errc:
		return err
	case <-ctx.Done():
	}
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := srv.Shutdown(shutdownCtx); err != nil {
		return err
	}
	if err := <-errc; !errors.Is(err, http.ErrServerClosed) {
		return err
	}
	return nil
}

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()

	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		fmt.Println(err)
		os.Exit(1)
	}
	done := make(chan error, 1)
	runCtx, cancel := context.WithCancel(ctx)
	go func() { done <- run(runCtx, ln) }()

	client := &http.Client{Timeout: 2 * time.Second}
	base := "http://" + ln.Addr().String()

	resp, err := client.Get(base + "/hello/gopher")
	if err != nil {
		fmt.Println(err)
		os.Exit(1)
	}
	body, _ := io.ReadAll(resp.Body)
	resp.Body.Close()
	fmt.Print(string(body))

	resp, err = client.Post(base+"/echo", "text/plain", strings.NewReader(strings.Repeat("x", 100)))
	if err != nil {
		fmt.Println(err)
		os.Exit(1)
	}
	resp.Body.Close()
	fmt.Println(resp.StatusCode)

	cancel() // stands in for Ctrl-C
	fmt.Println("shutdown:", <-done)
}
```

<!-- check: output -->
```text
hello, gopher
413
shutdown: <nil>
```

The second request is cut off by `MaxBytesReader` and gets 413. A server started in a goroutine reports its error on a buffered channel, so that the goroutine can finish even when nobody is reading.

## The client

`http.Get`, `http.Post` and the others use `http.DefaultClient`, which is an empty `Client{}`.[^http] A client with a zero `Timeout` has no limit, so a server that accepts the connection and never answers blocks the caller forever. Create a client with `Timeout` set. That timeout covers connecting, redirects and reading the response body, and keeps running after `Do` returns.[^http]

Two more rules from the documentation:

- Reuse clients. A `Client`'s `Transport` caches TCP connections, so creating one per request wastes them, and clients are safe for concurrent use.[^http]
- Close the response body when done with it.[^http] A response you ignore but never close ties up a connection.

For finer control than a single number, `Transport` has separate settings, among them `TLSHandshakeTimeout` and `ResponseHeaderTimeout` (time to wait for headers after the request is written; it excludes reading the body).[^http] For per-call cancellation, build the request with `http.NewRequestWithContext(ctx, ...)`: for outgoing requests the context controls cancellation.[^http]

The Transport keeps at most `DefaultMaxIdleConnsPerHost`, which is 2, idle connections per host, which can limit throughput when one client sends many parallel requests to a single host.[^http]

## Smaller points

- **Error responses:** `http.Error(w, msg, code)` replies with the given message and status code, but doesn't end the request, so return after calling it.[^http] Header changes after the first `Write` or `WriteHeader` have no effect, apart from trailers and 1xx statuses.[^http]
- **Browser forms and CSRF:** Go 1.25 added `http.CrossOriginProtection`, which rejects non-safe cross-origin browser requests.[^go125]
- **Testing:** `net/http/httptest` runs a handler without a real network. Testing is covered in [Testing in Go](testing.md).
- **Profiling endpoints:** `net/http/pprof` exposes profiles over HTTP; keep it off public interfaces. See [Performance and profiling](performance_and_profiling.md).

## Further reading

- Jonathan Amsterdam, [*Routing Enhancements for Go 1.22*](https://go.dev/blog/routing-enhancements): precedence and conflict rules.
- The Go Authors, [*Package http*](https://pkg.go.dev/net/http): the field comments are the real reference for every timeout.

## References

[^routing]: Jonathan Amsterdam, *Routing Enhancements for Go 1.22*, The Go Blog, 2024. https://go.dev/blog/routing-enhancements (accessed 2026-12-11).
[^http]: The Go Authors, *Package http*. https://pkg.go.dev/net/http (accessed 2026-12-11).
[^signal]: The Go Authors, *Package signal*, NotifyContext. https://pkg.go.dev/os/signal (accessed 2026-12-11).
[^go125]: The Go Authors, *Go 1.25 Release Notes*, 2025. https://go.dev/doc/go1.25 (accessed 2026-12-11).
