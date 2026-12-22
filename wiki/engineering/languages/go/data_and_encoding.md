---
title: Data and Encoding in Go
summary: Reading and writing data with io, encoding JSON with encoding/json and its v2 revision in Go 1.27, and using database/sql safely.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/go/http_service/SKILL.md
external: []
last_verified: 2026-12-11
---

# Data and Encoding in Go

> **In short:** Treat data as streams: `io.Reader` and `io.Writer` connect almost everything, and limit what you read from untrusted sources. `encoding/json` maps JSON to structs through tags and has defaults you should know. Go 1.27 adds `encoding/json/v2` with stricter defaults. With `database/sql`, pass values as arguments, close rows, and set pool limits.

## io: readers and writers

The `io.Reader` interface has one method, `Read`, which fills a buffer and returns a count and an error. The documentation tells callers to process the `n > 0` bytes returned before looking at the error, since a read may return data and an error together.[^io] `io.EOF` is the error that signals no more input, and a `Read` must return it itself, not an error wrapping it, so compare it with `==`.[^io] An `io.Writer` is the other half.

The useful functions:[^io]

| Function | Does |
|---|---|
| `io.Copy(dst, src)` | Streams from reader to writer without holding it all in memory |
| `io.ReadAll(r)` | Reads to EOF into memory; a successful call returns a nil error, not `EOF` |
| `io.LimitReader(r, n)` | A reader that stops with EOF after `n` bytes |
| `io.TeeReader(r, w)` | Copies what is read from `r` to `w` as well |
| `io.Pipe()` | A synchronous in-memory pipe, to connect code that writes with code that reads |

`io.ReadAll` on a network body with no limit lets a sender choose how much memory you use. Wrap the reader first, or use `http.MaxBytesReader` for requests (see [HTTP services in Go](http_services.md)).

<!-- check: run -->
```go
package main

import (
	"fmt"
	"io"
	"strings"
)

func main() {
	src := strings.NewReader(strings.Repeat("x", 1000))

	// Cap how much is read from an untrusted source.
	data, err := io.ReadAll(io.LimitReader(src, 16))
	fmt.Println(len(data), err)

	// Copy streams without holding everything in memory.
	var sb strings.Builder
	n, err := io.Copy(&sb, strings.NewReader("hello"))
	fmt.Println(n, err, sb.String())
}
```

<!-- check: output -->
```text
16 <nil>
5 <nil> hello
```

## encoding/json

`json.Marshal` turns a value into JSON and `json.Unmarshal` fills a value from JSON. Struct tags choose names and options. Some behaviour of the original package (v1) that surprises people:

- **Names:** `Unmarshal` matches object keys to the field name or tag, preferring an exact match but also accepting a case-insensitive one.[^json]
- **Unknown keys** are ignored by default; a `Decoder` with `DisallowUnknownFields()` rejects them.[^json]
- **Nil slices** encode as `null`, not `[]`.[^json]
- **Numbers** decoded into an `any` become `float64`.[^json] A `float64` holds integers exactly only up to 2^53, so decode large IDs into a typed field or use `Decoder.UseNumber`.
- **`omitempty`** omits false, 0, nil pointers, nil interfaces and empty arrays, slices, maps and strings. It never omits a struct such as `time.Time`. `omitzero` omits a field that is the zero value of its type or whose `IsZero` method says so, and it suits those types.[^json] The v2 documentation tells code that uses `omitempty` on a bool, number, pointer or interface field to move to `omitzero`, which behaves the same in v1 and v2.[^v2]

<!-- check: run -->
```go
package main

import (
	"encoding/json"
	"fmt"
	"strings"
)

type Server struct {
	Host    string   `json:"host"`
	Port    int      `json:"port"`
	Tags    []string `json:"tags"`
	Comment string   `json:"comment,omitempty"`
	Retries *int     `json:"retries,omitzero"`
}

func main() {
	// A nil slice is encoded as null by encoding/json.
	out, _ := json.Marshal(Server{Host: "example.com", Port: 8080})
	fmt.Println(string(out))

	// Decoding is case-insensitive by default, and unknown keys are ignored.
	var s Server
	err := json.Unmarshal([]byte(`{"HOST":"a.example","port":1,"extra":true}`), &s)
	fmt.Println(s.Host, s.Port, err)

	// A Decoder can reject unknown keys.
	dec := json.NewDecoder(strings.NewReader(`{"host":"b","extra":true}`))
	dec.DisallowUnknownFields()
	fmt.Println(dec.Decode(&s))

	// Into an interface, every number becomes a float64.
	var v any
	json.Unmarshal([]byte(`{"id": 12345678901234567890}`), &v)
	fmt.Printf("%T %v\n", v.(map[string]any)["id"], v.(map[string]any)["id"])
}
```

<!-- check: output -->
```text
{"host":"example.com","port":8080,"tags":null}
a.example 1 <nil>
json: unknown field "extra"
float64 1.2345678901234567e+19
```

`json.NewDecoder(r)` reads and decodes JSON values from an input stream, one after another.[^json]

## encoding/json/v2

Go 1.27 adds `encoding/json/v2` and `encoding/json/jsontext`. v2 has `Marshal`, `MarshalWrite`, `Unmarshal` and `UnmarshalRead` with variadic options, and `jsontext` handles JSON as tokens and values. The release notes describe stricter, more interoperable defaults: invalid UTF-8 and duplicate names within an object are rejected. They also say the existing `encoding/json` package is now backed by the v2 implementation, with its behaviour kept and some error message text possibly different. The v1 API stays supported and nobody is required to migrate.[^go127] (In Go 1.25 and 1.26 v2 was an experiment behind `GOEXPERIMENT=jsonv2`.[^go125])

Defaults that differ from v1, from the package documentation:[^v2]

| Behaviour | v1 | v2 |
|---|---|---|
| Matching object names to fields | Case-insensitive fallback | Case-sensitive by default |
| Duplicate names in an object | Allowed | Rejected |
| Nil slice | `null` | `[]`, unless `FormatNilSliceAsNull` |
| Unknown members | Ignored | Ignored, or rejected with `RejectUnknownMembers` |

The same program as above, using v2 (it needs `go 1.27` in `go.mod`):

<!-- check: skip: needs go 1.27 in go.mod; the checker's module says go 1.26. Compiled and run separately with Go 1.27.2 -->
```go
package main

import (
	"encoding/json/v2"
	"fmt"
)

type Server struct {
	Host    string   `json:"host"`
	Port    int      `json:"port"`
	Tags    []string `json:"tags"`
	Comment string   `json:"comment,omitempty"`
	Retries *int     `json:"retries,omitzero"`
}

func main() {
	// A nil slice is encoded as [] by default in v2.
	out, _ := json.Marshal(Server{Host: "example.com", Port: 8080})
	fmt.Println(string(out))

	// Name matching is case-sensitive, so "HOST" does not fill Host.
	var s Server
	err := json.Unmarshal([]byte(`{"HOST":"a.example","port":1,"extra":true}`), &s)
	fmt.Printf("%q %d %v\n", s.Host, s.Port, err)

	// Unknown members are ignored unless an option rejects them.
	err = json.Unmarshal([]byte(`{"host":"b","extra":true}`), &s, json.RejectUnknownMembers(true))
	fmt.Println(err != nil)

	// Duplicate names are an error.
	err = json.Unmarshal([]byte(`{"host":"a","host":"b"}`), &s)
	fmt.Println(err != nil)
}
```

Its output is below. The `"HOST"` key no longer fills `Host`, which is empty, while `port` is filled, and the nil slice is `[]`.

```text
{"host":"example.com","port":8080,"tags":[]}
"" 1 <nil>
true
true
```

New code on Go 1.27 can choose either. Code that depends on v1 behaviour can stay on `encoding/json`. Whichever is used, decode into a typed struct and validate it before trusting the values.

## database/sql

`database/sql` is an interface to SQL databases; a driver for your database is imported separately. Practices from its documentation:

- **One `*sql.DB` for the program.** It is a pool of connections, safe for concurrent use, and `Open` should be called once; it is rarely necessary to close it.[^sql] `Open` may only validate its arguments, so call `PingContext` to check that the database is reachable.[^sql]
- **Pass values as arguments**, never by formatting them into the query string. The Go documentation shows `db.Query("SELECT * FROM user WHERE id = ?", id)`; the package turns the arguments into prepared-statement parameters, which avoids SQL injection. The placeholder syntax depends on the database.[^inject]
- **Use the `Context` variants** (`QueryContext`, `ExecContext`) so a canceled request stops the query. This ties into the request context in [HTTP services in Go](http_services.md).[^cancel]
- **Close rows and check `rows.Err()`.** `Next` returns false both at the end and on error, so `Rows.Err` tells the two apart. When `Next` returns false the rows are closed automatically, but closing early with `defer rows.Close()` is still needed if you stop reading before then.[^sql]
- **`QueryRow` returns `sql.ErrNoRows`** from `Scan` when nothing matched; compare with `errors.Is`.[^sql]
- **NULL columns:** `sql.Null[T]` (Go 1.22) is a scan destination for a value that may be null, with a `Valid` field that says whether it was.[^sql]
- **Pool limits.** By default a `DB` opens a new connection whenever all are busy, and keeps two idle ones. `SetMaxOpenConns` caps the total, after which operations wait, so a limit works like a lock and can deadlock a program that holds one connection while asking for another.[^pool] `SetConnMaxLifetime` and `SetConnMaxIdleTime` recycle connections.[^pool]

<!-- check: skip: needs a database driver module outside the standard library -->
```go
rows, err := db.QueryContext(ctx, "SELECT id, name FROM users WHERE team = ?", team)
if err != nil {
	return fmt.Errorf("list users: %w", err)
}
defer rows.Close()
for rows.Next() {
	var u User
	if err := rows.Scan(&u.ID, &u.Name); err != nil {
		return fmt.Errorf("scan user: %w", err)
	}
	users = append(users, u)
}
return rows.Err()
```

## References

[^io]: The Go Authors, *Package io*. https://pkg.go.dev/io (accessed 2026-12-11).
[^json]: The Go Authors, *Package json*, encoding/json. https://pkg.go.dev/encoding/json (accessed 2026-12-11).
[^v2]: The Go Authors, *Package json*, encoding/json/v2. https://pkg.go.dev/encoding/json/v2 (accessed 2026-12-11).
[^go127]: The Go Authors, *Go 1.27 Release Notes*, 2026. https://go.dev/doc/go1.27 (accessed 2026-12-11).
[^go125]: The Go Authors, *Go 1.25 Release Notes*, 2025. https://go.dev/doc/go1.25 (accessed 2026-12-11).
[^sql]: The Go Authors, *Package sql*, database/sql. https://pkg.go.dev/database/sql (accessed 2026-12-11).
[^inject]: The Go Authors, *Avoiding SQL injection risk*. https://go.dev/doc/database/sql-injection (accessed 2026-12-11).
[^cancel]: The Go Authors, *Canceling in-progress database operations*. https://go.dev/doc/database/cancel-operations (accessed 2026-12-11).
[^pool]: The Go Authors, *Managing connections*. https://go.dev/doc/database/manage-connections (accessed 2026-12-11).
