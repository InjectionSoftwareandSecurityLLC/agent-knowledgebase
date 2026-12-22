---
title: Access Control and SSRF
summary: How to decide who may do what on every request, why object-level checks are the usual gap, and how to stop a server being used to reach addresses the caller should not.
sensitivity: public
skills:
  - ../../../skills/engineering/secure_coding/secure_code_review/SKILL.md
  - ../../../skills/engineering/secure_coding/web_app_hardening/SKILL.md
external: []
last_verified: 2026-12-11
---

# Access Control and SSRF

> **In short:** Authentication says who is asking; access control says what they may do. Enforce it on the server, on every request, deny by default, and tie every object lookup to the caller. When the server itself fetches URLs, treat the destination as an access-control question too: prefer an allowlist, and check the address actually connected to, not just the name.

OWASP's 2025 Top 10 keeps Broken Access Control at number one, reporting that every application tested had some form of it, and lists server-side request forgery (SSRF, CWE-918) among the weaknesses in that category.[^a01]

## Rules that hold everywhere

- **Server side only.** Access control is effective only in trusted server code, where an attacker cannot change the check or the data it depends on.[^a01]
- **Deny by default.** Except for public resources, the default answer is no.[^a01] Saltzer and Schroeder's version is to base access decisions on permission rather than exclusion, so that the default is lack of access.[^ss]
- **Check every request.** The same paper's "complete mediation" asks that every access to every object be checked for authority.[^ss] OWASP adds that the check should come from global, application-wide configuration such as middleware, not be remembered per handler, because an attacker needs only one missed check.[^authz]
- **Prefer explicit configuration to library defaults.** Framework defaults can change without you noticing, and OWASP says to test the configuration rather than assume it.[^authz]
- **Log failures and rate-limit.** Access-control failures should be logged and, when repeated, alerted on; API access should be rate-limited.[^a01]

<!-- check: run -->
```go
package main

import (
	"fmt"
	"net/http"
	"net/http/httptest"
)

type Role string

// sessions stands in for a server-side session store.
var sessions = map[string]Role{"t-admin": "admin", "t-member": "member"}

func roleOf(r *http.Request) Role { return sessions[r.Header.Get("Authorization")] }

// requireRole denies unless the caller's role is allowed. A route that is
// registered without calling it is refused by the outer default.
func requireRole(allowed Role, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if roleOf(r) != allowed {
			http.Error(w, "forbidden", http.StatusForbidden)
			return
		}
		next.ServeHTTP(w, r)
	})
}

func main() {
	protected := http.NewServeMux()
	protected.Handle("GET /admin", requireRole("admin", http.HandlerFunc(
		func(w http.ResponseWriter, _ *http.Request) { fmt.Fprintln(w, "admin page") })))
	protected.HandleFunc("GET /forgotten", func(w http.ResponseWriter, _ *http.Request) {
		fmt.Fprintln(w, "someone forgot the check")
	})

	// Deny by default: only routes on this list are reachable without a login.
	public := map[string]bool{"/health": true}
	root := http.NewServeMux()
	root.HandleFunc("GET /health", func(w http.ResponseWriter, _ *http.Request) { fmt.Fprintln(w, "ok") })
	root.Handle("/", http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if !public[r.URL.Path] && roleOf(r) == "" {
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}
		protected.ServeHTTP(w, r)
	}))

	for _, c := range []struct{ path, role string }{
		{"/health", ""}, {"/admin", ""}, {"/admin", "member"}, {"/admin", "admin"}, {"/forgotten", ""},
	} {
		req := httptest.NewRequest("GET", c.path, nil)
		if c.role != "" {
			req.Header.Set("Authorization", "t-"+c.role)
		}
		rec := httptest.NewRecorder()
		root.ServeHTTP(rec, req)
		fmt.Printf("%-11s role=%-7q %d\n", c.path, c.role, rec.Code)
	}
}
```

<!-- check: output -->
```text
/health     role=""      200
/admin      role=""      401
/admin      role="member" 403
/admin      role="admin" 200
/forgotten  role=""      401
```

The `/forgotten` handler has no check of its own and is still refused, because the outer handler denies anything not listed as public. (The token table stands in for a real session store; never read a role from a client-supplied header.)

## Object-level access: the usual gap

Checking that someone is logged in is not checking that this object is theirs. This is called an insecure direct object reference (IDOR): change `/documents/2` to `/documents/3` and read someone else's file. OWASP's note is that the reference may be a number, a filename, an account number or a token.[^idor]

The structural fix is to scope every lookup to the caller, so the query itself cannot return another user's data:

<!-- check: run -->
```go
package main

import (
	"errors"
	"fmt"
)

type Doc struct {
	ID    int
	Owner string
	Body  string
}

var ErrNotFound = errors.New("not found")

type Store struct{ docs map[int]Doc }

// Vulnerable: any signed-in user can read any ID.
func (s *Store) GetByID(id int) (Doc, error) {
	d, ok := s.docs[id]
	if !ok {
		return Doc{}, ErrNotFound
	}
	return d, nil
}

// Fixed: the owner is part of the lookup. A missing document and someone
// else's document look the same to the caller.
func (s *Store) GetForUser(user string, id int) (Doc, error) {
	d, ok := s.docs[id]
	if !ok || d.Owner != user {
		return Doc{}, ErrNotFound
	}
	return d, nil
}

func main() {
	s := &Store{docs: map[int]Doc{1: {1, "ada", "ada's report"}, 2: {2, "bob", "bob's report"}}}

	d, err := s.GetByID(2)
	fmt.Println("by id as ada:", d.Body, err)

	_, err = s.GetForUser("ada", 2)
	fmt.Println("scoped as ada:", err)
	_, err = s.GetForUser("ada", 99)
	fmt.Println("missing:", err)
}
```

<!-- check: output -->
```text
by id as ada: bob's report <nil>
scoped as ada: not found
missing: not found
```

Three details from OWASP's guidance:

- A scoped lookup that answers "not found" for both a missing object and someone else's avoids revealing which objects exist.[^idor]
- Random identifiers (UUIDs or other long random values) are a defence in depth only; the check is still required, because attackers may obtain a URL by other means.[^idor]
- Test with two accounts: create objects as user A, then try every read, update, delete and export as user B.[^idor]

**Mass assignment** is the write-side version. If a request body is bound straight onto a domain object, a caller can set fields they should not, such as `role` or `owner`. Bind to a dedicated input type containing only editable fields, and allowlist fields explicitly; a blocklist leaves any new sensitive field bindable.[^mass]

## Roles or attributes

Role-based access control (RBAC) grants permissions through roles. Attribute-based (ABAC) decides from attributes of the user, the object and the environment, and relationship-based (ReBAC) from relationships such as "created this post".[^authz]

## Perspectives

OWASP's authorization cheat sheet says ABAC and ReBAC should typically be preferred over RBAC for application development. Its reasons: RBAC copes poorly with object-level and cross-organisation rules, role checks are easy to get wrong in large systems, and "role explosion" grows the number of roles.[^authz] The same sheet concedes that RBAC's initial setup is often simpler. For a small internal tool with two roles, plain roles plus object ownership checks may be all the policy there is; the trigger for moving on is rules that mention *this particular object* or *this customer's staff*.

## Server-side request forgery

SSRF happens when the server makes a request to an address an attacker influenced, reaching networks or services the attacker could not reach directly. OWASP's examples: fetching an avatar from a user-supplied URL, rendering HTML to PDF where the engine fetches URLs in the document, webhooks and callbacks.[^ssrf] It is not limited to HTTP; the second hop may use other schemes such as `file://` or `gopher://`.[^ssrf]

OWASP separates two cases.

**The application only talks to known services.** Use an allowlist: accept the destination only from a fixed list, validate the protocol, and build the request from validated parts. Disable redirect following in the client so a trusted URL cannot bounce to an internal one.[^ssrf]

**The application must fetch arbitrary external URLs** (webhooks, link previews). An allowlist is impossible, so the guidance is a blocklist of non-public ranges, which OWASP itself calls bypass-prone and a last resort.[^ssrf] Reject loopback, link-local, private and other special-purpose addresses; the cheat sheet's minimum list includes `169.254.169.254` (the cloud metadata address), `127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12` and `192.168.0.0/16`.[^ssrf] It also says that checking DNS answers in a separate step does not prevent DNS rebinding: connect only to an address you validated.[^ssrf]

The robust way to do that in Go is to validate in the dialer, at the moment the connection is made. `net.Dialer.Control` is called after the network connection is created but before it is dialed;[^dialer] in the run below it receives the numeric address, so a hostname that resolves to a private address is caught whatever it was called.

<!-- check: run -->
```go
package main

import (
	"context"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"syscall"
	"time"
)

// publicOnly runs after the dialer has resolved the name and picked an
// address, so it checks the address that will really be connected to.
func publicOnly(network, address string, _ syscall.RawConn) error {
	ap, err := netip.ParseAddrPort(address)
	if err != nil {
		return err
	}
	ip := ap.Addr().Unmap()
	if !ip.IsGlobalUnicast() || ip.IsPrivate() || ip.IsLoopback() || ip.IsLinkLocalUnicast() {
		return fmt.Errorf("blocked address %s", ip)
	}
	return nil
}

func newClient() *http.Client {
	d := &net.Dialer{Timeout: 5 * time.Second, Control: publicOnly}
	return &http.Client{
		Timeout:   10 * time.Second,
		Transport: &http.Transport{DialContext: d.DialContext},
		CheckRedirect: func(*http.Request, []*http.Request) error {
			return errors.New("redirects are not followed")
		},
	}
}

func main() {
	internal := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprintln(w, "internal admin page")
	}))
	defer internal.Close()

	_, err := http.Get(internal.URL)
	fmt.Println("plain client error:", err)

	req, _ := http.NewRequestWithContext(context.Background(), "GET", internal.URL, nil)
	_, err = newClient().Do(req)
	fmt.Println("guarded client error:", err != nil)
}
```

<!-- check: output -->
```text
plain client error: <nil>
guarded client error: true
```

This is one layer. OWASP also recommends network-level controls, so that even a bug in the application cannot reach internal services, and has a section on IMDSv2 for AWS.[^ssrf]

## Traps that really bite

- **Checking the role but not the object.** The most common access-control bug.
- **Checking only the hostname string.** A public-looking name can resolve to an internal address; check the address actually connected to.[^ssrf]
- **Following redirects by default.** With a nil `CheckRedirect`, Go's `http.Client` follows up to 10 consecutive requests.[^client]
- **Authorizing on the first request of a flow only.** Check on each step and each request.[^authz]

**Defending it in operation:** [Multi-Tenant Isolation](../../defensive_security/data_protection/multi_tenant_isolation.md) (Defensive Security).

## References

[^a01]: OWASP Top 10 Team, *A01:2025 Broken Access Control*, OWASP Top 10:2025, 2025. https://owasp.org/Top10/2025/A01_2025-Broken_Access_Control/ (accessed 2026-12-11).
[^ss]: Jerome H. Saltzer and Michael D. Schroeder, *The Protection of Information in Computer Systems*, section I.A.3, design principles. https://web.mit.edu/Saltzer/www/publications/protection/Basic.html (accessed 2026-12-11).
[^authz]: OWASP Cheat Sheet Series Team, *Authorization Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html (accessed 2026-12-11).
[^idor]: OWASP Cheat Sheet Series Team, *Insecure Direct Object Reference Prevention Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Insecure_Direct_Object_Reference_Prevention_Cheat_Sheet.html (accessed 2026-12-11).
[^mass]: OWASP Cheat Sheet Series Team, *Mass Assignment Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Mass_Assignment_Cheat_Sheet.html (accessed 2026-12-11).
[^ssrf]: OWASP Cheat Sheet Series Team, *Server-Side Request Forgery Prevention Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html (accessed 2026-12-11).
[^client]: The Go Authors, *Package net/http*, type Client, field CheckRedirect. https://pkg.go.dev/net/http (accessed 2026-12-11).
[^dialer]: The Go Authors, *Package net*, type Dialer. https://pkg.go.dev/net (accessed 2026-12-11).
