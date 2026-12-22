---
title: Browser Security
summary: The browser's security model and the defences built on it, covering the same-origin policy, XSS and output encoding, Content Security Policy, CSRF, CORS and cookie attributes, with Go examples.
sensitivity: public
skills:
  - ../../../skills/engineering/secure_coding/web_app_hardening/SKILL.md
  - ../../../skills/engineering/secure_coding/secure_code_review/SKILL.md
external: []
last_verified: 2026-12-11
---

# Browser Security

> **In short:** The browser keeps pages from different origins apart, and most web defences are about the places where that wall has a door. Escape output for the context it lands in to stop XSS, add a Content Security Policy as a second layer, protect state-changing requests from cross-site forgery, treat CORS as a way to open the wall rather than a lock, and set cookie attributes deliberately.

## Origins and sites

Two URLs have the same **origin** if scheme, host and port all match. The same-origin policy restricts how a document or script from one origin can interact with a resource from another; MDN's example is that it stops a malicious page from reading a signed-in webmail page and relaying it.[^sop] Cookies use a looser unit, the **site** (the registrable domain). `app.example.com` and `static.example.com` are different origins but the same site, and that gap matters below.[^csrf]

## Cross-site scripting

XSS is script from an attacker running in your page, with your page's privileges. OWASP's guidance is that no single technique solves it; use a combination.[^xss] The core one is **output encoding**: encode a value for the exact context it is placed in (HTML body, attribute, JavaScript, CSS, URL), because the right escaping differs in each.[^xss]

Use a template engine that does this for you. Go's `html/template` escapes contextually, adapting to whether an action sits in HTML, JavaScript, CSS or a URI;[^template] `text/template` does not.

<!-- check: run -->
```go
package main

import (
	"html/template"
	"os"
	ttemplate "text/template"
)

func main() {
	comment := `<script>alert(1)</script>`
	const page = "<p>{{.}}</p>\n"

	// Vulnerable: text/template does no escaping.
	ttemplate.Must(ttemplate.New("t").Parse(page)).Execute(os.Stdout, comment)

	// Fixed: html/template escapes for the context it finds the value in.
	template.Must(template.New("h").Parse(page)).Execute(os.Stdout, comment)
}
```

<!-- check: output -->
```text
<p><script>alert(1)</script></p>
<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>
```

Most XSS in modern code comes from the escape hatches. OWASP lists React's `dangerouslySetInnerHTML` without sanitizing, and unvalidated URL values, among the ways frameworks are used insecurely.[^xss] On the client, prefer sinks that treat the value as text: assigning to `textContent` creates a text node without parsing HTML.[^xss] When users must author HTML, run it through a maintained sanitizer (OWASP recommends DOMPurify) and keep that library patched, because bypasses are found regularly.[^xss]

## Content Security Policy

A CSP header tells the browser which sources of script, style and other resources to allow. MDN describes what it can do: block loads from unlisted origins, disable inline scripts, allow only scripts with a matching nonce or hash, disable inline event handlers and `javascript:` URLs, and disable `eval()`. MDN is also clear that a CSP is not an alternative to sanitizing input; the two together are defence in depth.[^csp]

The recommended approach for scripts and styles is a **nonce**: a random value generated for every response, placed in the header and in each `<script nonce="...">` the server intends to include. It must be unpredictable and different on every response, which means the HTML must be generated per request. A policy of `script-src 'nonce-{RANDOM}'; object-src 'none'; base-uri 'none'` is MDN's strict example.[^csp] If you cannot generate pages dynamically, hashes of script contents work instead, at the cost of recomputing them when a script changes.[^csp]

<!-- check: run -->
```go
package main

import (
	"crypto/rand"
	"encoding/base64"
	"fmt"
	"html/template"
	"net/http"
	"net/http/httptest"
)

var page = template.Must(template.New("p").Parse(
	`<script nonce="{{.Nonce}}">console.log("ok")</script>` + "\n"))

func handler(w http.ResponseWriter, r *http.Request) {
	b := make([]byte, 16)
	rand.Read(b)
	nonce := base64.StdEncoding.EncodeToString(b)
	w.Header().Set("Content-Security-Policy",
		"script-src 'nonce-"+nonce+"'; object-src 'none'; base-uri 'none'")
	page.Execute(w, struct{ Nonce string }{nonce})
}

func main() {
	seen := map[string]bool{}
	for range 3 {
		rec := httptest.NewRecorder()
		handler(rec, httptest.NewRequest("GET", "/", nil))
		seen[rec.Header().Get("Content-Security-Policy")] = true
	}
	fmt.Println("distinct policies in 3 responses:", len(seen))
}
```

<!-- check: output -->
```text
distinct policies in 3 responses: 3
```

`'strict-dynamic'` lets a trusted script load further scripts without each needing a nonce, which eases third-party scripts but weakens the policy if those scripts create script elements from attacker-influenced data.[^csp] To roll out safely, send the policy in `Content-Security-Policy-Report-Only` first: violations are reported but nothing is blocked.[^csp]

## Cross-site request forgery

Browsers attach cookies to requests automatically, so a malicious page can make your user's browser send a request that your server cannot tell from a real one. OWASP's rules of thumb: use your framework's built-in CSRF protection if it has one; otherwise use tokens on all state-changing requests; never change state on GET; and remember that XSS defeats every CSRF defence.[^csrf-sheet]

Options, roughly from most to least conventional:

| Defence | Notes |
|---|---|
| Synchronizer token | A server-generated token tied to the session and checked on each state-changing request; OWASP's recommendation for stateful software[^csrf-sheet] |
| Signed double-submit cookie | For stateless software; the naive unsigned form is discouraged because an attacker who can write cookies on the domain (for example through a vulnerable sibling subdomain) can bypass it[^csrf-sheet] |
| Fetch Metadata (`Sec-Fetch-Site`) | Reject cross-site state-changing requests in modern browsers[^csrf-sheet] |
| `SameSite` cookie attribute | Useful, but only one layer (see below)[^csrf-sheet] |

Go 1.25 added `net/http.CrossOriginProtection`, which rejects non-safe cross-origin browser requests using `Sec-Fetch-Site`, or by comparing the `Origin` header's hostname with `Host`. Requests with neither header are assumed to be same-origin or non-browser and are allowed, and GET, HEAD and OPTIONS are always allowed, so no safe method may change state.[^gocop]

<!-- check: run -->
```go
package main

import (
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
)

func main() {
	mux := http.NewServeMux()
	mux.HandleFunc("POST /transfer", func(w http.ResponseWriter, r *http.Request) {
		io.WriteString(w, "done\n")
	})
	h := http.NewCrossOriginProtection().Handler(mux)

	try := func(label, site string) {
		req := httptest.NewRequest("POST", "/transfer", strings.NewReader("amount=1"))
		if site != "" {
			req.Header.Set("Sec-Fetch-Site", site)
		}
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, req)
		fmt.Println(label, rec.Code)
	}
	try("same-origin:", "same-origin")
	try("cross-site:", "cross-site")
	try("no header (non-browser):", "")
}
```

<!-- check: output -->
```text
same-origin: 200
cross-site: 403
no header (non-browser): 200
```

## CORS

Cross-Origin Resource Sharing lets a server say which other origins may *read* its responses from a browser. It relaxes the same-origin policy; it does not add protection, and it does nothing about requests from non-browser clients.[^cors] MDN says to prevent cross-origin writes with an unguessable token (CSRF), and that preventing cross-origin reads means making the resource non-embeddable.[^sop]

The mistakes are in the details:

- With credentialed requests (cookies or HTTP authentication), the server must name an explicit origin: a `*` wildcard in `Access-Control-Allow-Origin` makes the browser block access to the response.[^cors]
- If the server picks one origin from an allowlist per request, it should add `Vary: Origin`.[^cors]
- OWASP lists CORS misconfiguration that admits untrusted origins among the access-control failures, and advises minimising CORS use.[^a01]

Reflecting whatever `Origin` arrives is an allowlist in name only; compare it against a fixed list.

## Cookies

| Attribute | What it does | What it does not do |
|---|---|---|
| `HttpOnly` | Hides the cookie from `document.cookie` | The cookie is still sent with script-initiated requests, so it limits theft, not abuse[^cookie] |
| `Secure` | Sends only over HTTPS | Does not stop reads from the client's disk or, without `HttpOnly`, from JavaScript[^cookie] |
| `SameSite=Strict` | Sent only for same-site requests | |
| `SameSite=Lax` | Also sent on top-level navigations using a safe method | Does not stop state change reachable by GET[^cookie][^csrf] |
| `Path` | Selects which paths get the cookie | Not a security measure; it does not stop other paths from reading it[^cookie] |

Some browsers default to `Lax` when `SameSite` is absent, and where that default applies it is a more permissive version that still sends cookies on POST requests made within two minutes of the cookie being set.[^cookie] Set the attribute explicitly.

Name-prefixes make the browser enforce attributes: `__Secure-` requires `Secure`; `__Host-` additionally requires no `Domain` and `Path=/`, pinning the cookie to the host that set it.[^cookie] Do not set a session cookie for a whole domain, since every subdomain then shares it, which is a particular risk when a subdomain's DNS points at a service you do not control.[^csrf-sheet]

<!-- check: run -->
```go
package main

import (
	"fmt"
	"net/http"
	"net/http/httptest"
)

func main() {
	rec := httptest.NewRecorder()
	http.SetCookie(rec, &http.Cookie{
		Name:     "__Host-session", // the prefix makes the browser enforce Secure, Path=/ and no Domain
		Value:    "opaque-random-id",
		Path:     "/",
		Secure:   true,
		HttpOnly: true,
		SameSite: http.SameSiteLaxMode,
		MaxAge:   3600,
	})
	fmt.Println(rec.Header().Get("Set-Cookie"))
}
```

<!-- check: output -->
```text
__Host-session=opaque-random-id; Path=/; Max-Age=3600; HttpOnly; Secure; SameSite=Lax
```

The cookie specification itself is in transition. RFC 6265 is still the published standard; its planned replacement, `draft-ietf-httpbis-rfc6265bis`, was an Internet-Draft when this was written and is where `SameSite` and cookie prefixes are specified.[^draft] Because those attributes are specified only in the draft, test in the browsers you support.

## Traps that really bite

- **Treating CORS as access control.** It is a browser read policy only.
- **A CSP with `'unsafe-inline'`.** It overrides the restriction on inline script, which is the protection you added the policy for.[^csp]
- **Static HTML with a fixed nonce.** A nonce an attacker can predict is useless.[^csp]
- **State changes on GET.** They defeat `SameSite=Lax` and `CrossOriginProtection` alike.
- **Building redirects or links from `Host`.** See [injection and input validation](injection_and_input_validation.md).

For Go servers generally (timeouts, request limits), see [HTTP services in Go](../languages/go/http_services.md).

## References

[^sop]: Mozilla contributors, *Same-origin policy*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Same-origin_policy (accessed 2026-12-11).
[^xss]: OWASP Cheat Sheet Series Team, *Cross Site Scripting Prevention Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html (accessed 2026-12-11).
[^template]: The Go Authors, *Package html/template*. https://pkg.go.dev/html/template (accessed 2026-12-11).
[^csp]: Mozilla contributors, *Content Security Policy (CSP)*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CSP (accessed 2026-12-11).
[^csrf-sheet]: OWASP Cheat Sheet Series Team, *Cross-Site Request Forgery Prevention Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html (accessed 2026-12-11).
[^csrf]: OWASP Cheat Sheet Series Team, *Cross-Site Request Forgery Prevention Cheat Sheet*, SameSite limitations. https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html (accessed 2026-12-11).
[^gocop]: The Go Authors, *Package net/http*, type CrossOriginProtection (added in Go 1.25). https://pkg.go.dev/net/http (accessed 2026-12-11).
[^cors]: Mozilla contributors, *Cross-Origin Resource Sharing (CORS)*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS (accessed 2026-12-11).
[^a01]: OWASP Top 10 Team, *A01:2025 Broken Access Control*, OWASP Top 10:2025, 2025. https://owasp.org/Top10/2025/A01_2025-Broken_Access_Control/ (accessed 2026-12-11).
[^cookie]: Mozilla contributors, *Set-Cookie header*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie (accessed 2026-12-11).
[^draft]: Steven Bingler, Mike West and John Wilander (eds.), *Cookies: HTTP State Management Mechanism*, draft-ietf-httpbis-rfc6265bis-22, IETF Internet-Draft. https://datatracker.ietf.org/doc/draft-ietf-httpbis-rfc6265bis/ (accessed 2026-12-11).
