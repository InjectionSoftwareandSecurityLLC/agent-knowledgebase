---
name: map_attack_surface
description: >
  Assemble OSINT, DNS, network scan, service enumeration, web app, and cloud
  recon results into one target picture, checked against scope. Use once
  the individual recon passes have produced results and before handing
  targeting input to exploitation, social engineering, or initial access.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/recon/recon_methodology.md
  - ../../../../wiki/offensive_security/recon/web_app_recon.md
  - ../../../../wiki/offensive_security/recon/cloud_recon.md
  - ../../../../wiki/offensive_security/recon/attack_surface_mapping.md
external: []
---

# Map Attack Surface

**Use this when:** OSINT, DNS, network scanning, service enumeration, web app recon, and/or cloud recon have each produced results and need to become one checked target picture before another phase acts on them.

## Rules
- **Every item in the map is checked against the written scope** ([work_within_scope](../../methodology/work_within_scope/SKILL.md)) before it's used by anything downstream; items outside scope are logged for the client, not acted on.
- Group by shared infrastructure (hosting provider, CDN, identity platform, database), not just by host — a single shared dependency is often one finding that affects many targets.
- Keep the map current for the length of the engagement; re-check it after any scope amendment and after any gap of more than a few days.
- The map lives in the engagement workspace. Only the abstracted method of building one comes back to this knowledgebase.

## Steps
1. Pull every result from [run_osint](../run_osint/SKILL.md), [scan_network](../scan_network/SKILL.md), [enumerate_services](../enumerate_services/SKILL.md), and any cloud recon findings into one document or diagram.
2. Group hosts and services by what they share: provider, CDN, identity platform, exposed cloud storage.
3. Check every resolved host, IP, and service against the written scope; route anything outside it to the client contact instead of the map.
4. Rank what's worth pursuing next by what it actually exposes (a known-vulnerable version, an exposed file, an open storage bucket), not by how early it was found.
5. Hand the finished map to the phase that needs it: scope/target input for exploitation or initial access, pretext material for social engineering, and the evidence baseline for reporting.
6. Re-run step 3 after any scope amendment or any pause in the engagement longer than a few days.

## Decisions
- If an item was in scope at the start of the engagement but the scope has since changed → re-check it against the current scope file, not the one read on day one.
- If two separate hosts share one piece of infrastructure (hosting, CDN, identity provider) → note the shared dependency explicitly; a vulnerability in it is one finding across many hosts, not many separate ones.
- If the map surfaces something immediately reportable (an open storage bucket, an exposed credential) → report it right away rather than holding it for the final map.
- If unsure → grill the maintainer.
