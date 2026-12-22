---
title: Injection and Input Validation
summary: Why injection happens, how to keep data out of the code path with parameterized queries, argument lists and traversal-resistant file APIs, and what input validation can and cannot do.
sensitivity: public
skills:
  - ../../../skills/engineering/secure_coding/secure_code_review/SKILL.md
external: []
last_verified: 2026-12-11
---

# Injection and Input Validation

> **In short:** Injection happens when program text and untrusted data are mixed into one string that an interpreter then reads. The fix is to keep them apart: bind values as parameters, pass command arguments as a list, and open files through an API that cannot leave its directory. Validation narrows what comes in, but it is a second layer, not the fix.

An interpreter (a SQL engine, a shell, a template engine, a path resolver) reads a string and decides which parts are instructions and which are data. If the program builds that string by pasting in a value from outside, the value gets a say in the instructions. OWASP ranks injection as its own category in the 2025 Top 10.[^top10]

The defence is the same in every case: **separate the channel for instructions from the channel for data.** Escaping a value so it looks harmless is the weaker version of the same idea. OWASP calls manual escaping of SQL values error-prone and strongly discouraged.[^sql]

## SQL

A parameterized query sends the SQL text and the values separately, so a value can never become syntax. Python's `sqlite3` documentation says to use placeholders instead of string formatting, and shows how string assembly lets an attacker close a quote and inject `OR TRUE`.[^sqlite]

<!-- check: run -->
```python
import sqlite3

con = sqlite3.connect(":memory:")
con.execute("CREATE TABLE users (name TEXT, role TEXT)")
con.executemany("INSERT INTO users VALUES (?, ?)", [("ada", "admin"), ("bob", "member")])

name = "x' OR '1'='1"

# Vulnerable: the input becomes part of the SQL text.
rows = con.execute(f"SELECT name FROM users WHERE name = '{name}'").fetchall()
print("concatenated:", rows)

# Fixed: the input is bound as a value.
rows = con.execute("SELECT name FROM users WHERE name = ?", (name,)).fetchall()
print("bound:", rows)

# Parts of a query that cannot be bound come from a fixed mapping.
SORTS = {"name": "name", "role": "role"}
column = SORTS.get("role; DROP TABLE users", "name")
print(con.execute(f"SELECT name FROM users ORDER BY {column}").fetchall())
```

<!-- check: output -->
```text
concatenated: [('ada',), ('bob',)]
bound: []
[('ada',), ('bob',)]
```

The first query returns every row. The bound one returns none, because no user is literally named `x' OR '1'='1`.

Placeholders stand for values only. Table names, column names and `ASC`/`DESC` cannot be bound, so for those OWASP's advice is to map the user's choice to a fixed, application-owned value.[^sql] The third query above does that: the unknown sort name falls back to a default, and the attacker's text never reaches the SQL.

Two more places catch people out. ORM query languages such as HQL can be injected the same way as SQL, and binding the arguments of a stored procedure call does not protect dynamic SQL built inside the procedure.[^sql] In Go the same rule applies with `database/sql`: the query methods take the values as separate arguments for the query's placeholder parameters.[^dbsql]

## Operating system commands

The best defence is not to run a command at all, because a library function cannot be talked into doing something else; OWASP's example is calling a directory-creation function instead of running `mkdir`.[^cmd] When a command is unavoidable, pass the program and its arguments as separate items.

Go's `os/exec` intentionally does not invoke a shell, so shell metacharacters in an argument are just characters.[^exec] Python's `subprocess` behaves the same way until you ask for `shell=True`, at which point quoting every metacharacter becomes your job.[^subprocess]

Avoiding the shell stops *command* injection but not **argument injection**: a value that starts with `-` can be read by the program as an option. OWASP notes that every command injection is also an argument injection, and that for commands that support it, `--` ends option parsing; it also warns that for `curl` the later arguments are still URL operands, so `--` alone does not make a value safe.[^cmd] Validate the value against an allowlist and reject a leading `-`:

<!-- check: run -->
```go
package main

import (
	"errors"
	"fmt"
	"os/exec"
	"strings"
)

// catLines prints the lines of the file called name, numbered by cat.
func catUnsafe(name string) (string, error) {
	cmd := exec.Command("cat", name)
	cmd.Stdin = strings.NewReader("from stdin\n")
	out, err := cmd.CombinedOutput()
	return string(out), err
}

func catSafe(name string) (string, error) {
	if strings.HasPrefix(name, "-") {
		return "", errors.New("file name may not start with '-'")
	}
	cmd := exec.Command("cat", "--", name)
	out, err := cmd.CombinedOutput()
	return string(out), err
}

func main() {
	out, _ := catUnsafe("-n")
	fmt.Printf("unsafe: %q\n", out)

	_, err := catSafe("-n")
	fmt.Println("safe:", err)
}
```

<!-- check: output -->
```text
unsafe: "     1\tfrom stdin\n"
safe: file name may not start with '-'
```

Here the unsafe call lets the user's "file name" turn into the option `-n`, so `cat` numbers its input instead of reading a file. The safe version rejects it and also passes `--`.

## Paths and files

Joining a user-supplied name onto a directory does not keep the result inside it. The Go team's article on traversal-resistant file APIs lists `..` components, Windows device names, symlinks planted by an attacker, and time-of-check/time-of-use races between a validation and the open.[^root] `filepath.IsLocal` (Go 1.20) and `filepath.Localize` (Go 1.23) validate and convert paths, and are enough when attackers have no access to the local file system.[^root] When they might (an archive extractor that can create symlinks, a container sharing a directory), Go 1.24 added `os.Root`, which opens files relative to a directory and refuses to leave it.[^root]

<!-- check: run -->
```go
package main

import (
	"fmt"
	"os"
	"path/filepath"
)

func main() {
	dir, _ := os.MkdirTemp("", "uploads")
	defer os.RemoveAll(dir)
	os.WriteFile(filepath.Join(dir, "a.txt"), []byte("public\n"), 0o600)
	secret := filepath.Join(filepath.Dir(dir), "outside-secret.txt")
	os.WriteFile(secret, []byte("private\n"), 0o600)
	defer os.Remove(secret)

	user := "../outside-secret.txt"

	// Vulnerable: Join cleans the path but does not keep it inside dir.
	data, err := os.ReadFile(filepath.Join(dir, user))
	fmt.Printf("join: %q %v\n", data, err)

	// Fixed: the root refuses any name that leaves the directory.
	root, err := os.OpenRoot(dir)
	if err != nil {
		panic(err)
	}
	defer root.Close()
	for _, name := range []string{"a.txt", user} {
		f, err := root.Open(name)
		if err != nil {
			fmt.Println("root:", name, "refused")
			continue
		}
		f.Close()
		fmt.Println("root:", name, "ok")
	}
}
```

<!-- check: output -->
```text
join: "private\n" <nil>
root: a.txt ok
root: ../outside-secret.txt refused
```

## What input validation is for

Validation checks that data fits what the application expects before using it. OWASP's guide separates syntax (type and format) from semantics (does the value make sense, such as an end date after its start date), and says to check both.[^input] Its main points:

- **Allowlist, not denylist.** Define what is accepted and reject the rest. Blocking apostrophes, for instance, rejects real names such as O'Brien without making a query safe.[^input]
- **Limit size before parsing.** Apply request size limits before buffering, and set parser limits such as maximum nesting depth; a schema check after parsing cannot save a parser that has already run out of memory.[^input]
- **Parse with a maintained parser, then validate the values.** Turning text into an integer proves the type, not that the quantity is acceptable.[^input]
- **Decode once, then validate.** Check the representation you will actually use, and never decode again afterwards, or an earlier check is invalidated.[^input]
- **Match whole values.** Use full-match APIs for regular expressions, bound the length first, and treat a regex timeout as a validation failure.[^input]
- **Reject, don't repair.** Reject a header value containing CR, LF or NUL instead of stripping the characters; otherwise an attacker can add headers or split a response.[^input]
- **Build absolute URLs from configuration.** The `Host` header and `X-Forwarded-*` values are chosen by the client unless a proxy you control sets them, so a password-reset link built from the request can point to an attacker's domain.[^input]

The same guide is explicit that validation is not the cure for injection: it points to parameterized queries for SQL and context-aware output encoding for XSS, and says a valid account identifier does not mean the caller may use that account.[^input] That last point belongs to [access control](access_control_and_ssrf.md); output encoding belongs to [browser security](browser_security.md).

## Traps that really bite

- **Validating in one place and using in another.** A value validated at the edge and then re-decoded or concatenated deeper in loses its guarantee.
- **Trusting identifiers because they validated.** A well-formed ID is not an authorised one.
- **Filtering instead of fixing.** Stripping dangerous-looking strings from input is a denylist, which the guide advises against;[^input] use the structural fix for the sink.
- **Second-order injection.** Data stored safely and later pasted into a query or command by another component. Parameterize at every sink, whatever the data's history.
- **Unknown fields.** For JSON, a listed property is neither required nor is an unlisted one rejected unless the schema says so; the guide says to configure both explicitly.[^input]

## References

[^top10]: OWASP Top 10 Team, *A05:2025 Injection*, OWASP Top 10:2025, 2025. https://owasp.org/Top10/2025/A05_2025-Injection/ (accessed 2026-12-11).
[^sql]: OWASP Cheat Sheet Series Team, *SQL Injection Prevention Cheat Sheet*, sections Primary Defenses, Allow-List Input Validation, Manually escaping, and stored procedures. https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html (accessed 2026-12-11).
[^sqlite]: Python Software Foundation, *sqlite3: How to use placeholders to bind values in SQL queries*, Python documentation. https://docs.python.org/3/library/sqlite3.html (accessed 2026-12-11).
[^cmd]: OWASP Cheat Sheet Series Team, *OS Command Injection Defense Cheat Sheet*, sections Argument Injection and Primary Defenses. https://cheatsheetseries.owasp.org/cheatsheets/OS_Command_Injection_Defense_Cheat_Sheet.html (accessed 2026-12-11).
[^dbsql]: The Go Authors, *Package database/sql*, DB.QueryContext and DB.ExecContext. https://pkg.go.dev/database/sql (accessed 2026-12-11).
[^exec]: The Go Authors, *Package os/exec*. https://pkg.go.dev/os/exec (accessed 2026-12-11).
[^subprocess]: Python Software Foundation, *subprocess: Security Considerations*, Python documentation. https://docs.python.org/3/library/subprocess.html (accessed 2026-12-11).
[^root]: Damien Neil, *Traversal-resistant file APIs*, The Go Blog, 12 March 2025. https://go.dev/blog/osroot (accessed 2026-12-11).
[^input]: OWASP Cheat Sheet Series Team, *Input Validation Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html (accessed 2026-12-11).
