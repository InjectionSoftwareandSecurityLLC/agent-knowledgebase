---
title: "Learning Resources for DevSecOps and AI Security"
summary: "An annotated list of 15 courses, a book, video series, conference talks and a vendor channel for a builder learning DevSecOps, pipeline security and AI and agent security, grouped by type, plus a few free primary references."
sensitivity: public
skills:
  - ../../../skills/defensive_security/devsecops/secure_saas_baseline/SKILL.md
external: []
last_verified: 2026-12-19
---

# Learning Resources for DevSecOps and AI Security

> **In short:** Start with the free Linux Foundation secure-development course or the Google book for fundamentals, use the freeCodeCamp courses for hands-on DevSecOps, and use the 2025 to 2026 talks to see where agent and pipeline security is going.

These are resources the maintainer chose. For each, the facts (title, author or channel, length, count, date) come from the resource's own page as fetched on 2026-12-19. **We have not watched or taken them**: the one-line "covers" notes restate what each page says it covers, and the "suits" notes are our judgement, not yet reviewed by the maintainer. Video counts and lengths change; recheck before relying on them.

## Courses

| Resource | Facts | Covers | Suits |
|---|---|---|---|
| [Developing Secure Software (LFD121)](https://training.linuxfoundation.org/training/developing-secure-software-lfd121/), Linux Foundation, developed by the OpenSSF | Online, self-paced; page lists "16-20 Hours of Course Material", price $0, experience level beginner | Security basics, secure design principles, reusing external software, input validation, processing data, calling other programs, output, verification, threat modeling, cryptography, final exam[^lfd121] | A developer new to security; its page says it focuses "on practical steps that can be taken, even with limited resources"[^lfd121] |
| [DevSecOps Course for Beginners: Web App Vulnerabilities](https://www.youtube.com/watch?v=F5KJVuii0Yw), freeCodeCamp.org | One video, 88 min 49 s, published 2021-12-14; developed by Beau Carnes, container section by Eric Smalling (Snyk); sponsored by Snyk | What DevSecOps is, exploiting common web vulnerabilities, finding and fixing them with Snyk's tools, and securing containers[^fcc-web] | A beginner who wants to see the vulnerabilities and one vendor's tooling; the demo tool is Snyk's, so treat the tooling as one example |
| [DevSecOps Course for Beginners: API Security](https://www.youtube.com/watch?v=JfiWi8RjN-8), freeCodeCamp.org | One video, 122 min 47 s, published 2025-08-12; developed by Scott Bly | DevSecOps concepts across the software lifecycle with an API-security focus[^fcc-api] | A builder of API-heavy products who wants the process view first |
| [MCP Security Fundamentals Course](https://www.youtube.com/watch?v=gYXLRMycVMk), freeCodeCamp.org | One video, 130 min 16 s, published 2026-10-22; created by Dan Barahona of AI Security University | How the Model Context Protocol works, the lethal trifecta, and the items of the OWASP MCP Top 10 with an incident and fixes for each[^mcp-course] | Anyone running or writing MCP servers; pairs with `skills/defensive_security/ai_defense/harden_mcp_servers/SKILL.md` |
| [CompTIA SY0-701 Security+ Training Course](https://www.youtube.com/playlist?list=PLG49S3nxzAnl4QDVqK-hOnoqcSKEIDDuv), Professor Messer | Playlist of 121 videos; described as the official playlist for Professor Messer's SY0-701 course | General security knowledge organised for the CompTIA Security+ exam[^messer] | Someone with no security background, or sitting that certification; broad rather than DevSecOps-specific |

## Book

| Resource | Facts | Covers | Suits |
|---|---|---|---|
| [Building Secure and Reliable Systems](https://google.github.io/building-secure-and-reliable-systems/raw/toc.html), Heather Adkins, Betsy Beyer, Paul Blankinship, Piotr Lewandowski, Ana Oprea and Adam Stubblefield (Google) | Launched 2020-04-08 per the book's repository; five parts and 21 chapters in the table of contents | Adversaries, designing for least privilege, understandability, resilience and recovery, writing, testing and deploying code, investigating systems, disaster planning, crisis management, and building a culture of security and reliability[^book] | An engineer who wants the design thinking behind the controls; long and written for a large organisation, so take the principles and skip the scale-specific parts |

## YouTube series and playlists

| Resource | Facts | Covers | Suits |
|---|---|---|---|
| [Cybersecurity Architecture Series](https://www.youtube.com/playlist?list=PLOspHqNVtKADkWLFt9OcziQF7EatuANSY), IBM Technology | Playlist of 10 videos, described as ongoing | Based on a 400-level class on Enterprise Cybersecurity Architecture taught by Jeff Crume[^ibm-arch] | Someone who wants the architecture vocabulary (the playlist is enterprise-oriented; apply selectively at small scale) |
| [AI Security Explained](https://www.youtube.com/playlist?list=PLOspHqNVtKADin6JGozvzSvUQFTQRdum-), IBM Technology | Playlist of 30 videos | AI security topics as explained on the IBM Technology channel; the playlist page gives no further description[^ibm-ai] | A quick orientation to AI security terms before reading the OWASP material |
| [Tailscale Explained](https://www.youtube.com/playlist?list=PLbKN2w7aG8ELRhEl3b-skkHxz6jcKLuFT), Tailscale | Playlist of 9 videos; published by the vendor | Explanations of Tailscale, the mesh VPN named in this domain's reader profile[^tailscale] | Teams that join a VPS and home hardware on Tailscale; vendor material, so check security claims against the product docs |
| [Hacking Artificial Intelligence](https://www.youtube.com/playlist?list=PLhixgUqwRTjzerY4bJgwpxCLyfqNYwDVB), LiveOverflow | Playlist of 4 videos | Attacks on AI systems; the playlist page gives no description[^liveoverflow] | A builder who learns best from seeing an attack, so as to defend against it; offensive demonstrations belong to the `security` domain (`skills/offensive_security/SKILL.md`) |

## Single talks

| Resource | Facts | Covers | Suits |
|---|---|---|---|
| [Securing Your GitHub Actions](https://www.youtube.com/watch?v=z68feG_L4yE), Jaroslav Lobacevski (GitHub), OpenSSF channel | 17 min 2 s, published 2025-09-15 | Common vulnerability patterns the GitHub Security Lab team has seen in workflows, with best practices and tools; motivated by the `tj-actions` and `reviewdog` compromises[^lobacevski] | Anyone with GitHub Actions workflows; the best first watch for [CI/CD security](ci_cd_security.md) |
| [Breaking the Lethal Trifecta (Without Ruining Your Agents)](https://www.youtube.com/watch?v=cNE7P5FkqR8), Andrew Bullen (Stripe), [un]prompted 2026 | 19 min 2 s, published 2026-03-25 | Containment as a response to prompt injection: controlled egress, human confirmation UI patterns, and enforcing guardrails in CI using tool annotations[^bullen] | Teams building agents with real tools; shows how a larger company applies the idea in [AI-assisted development risks](ai_assisted_development_risks.md) |
| [Your Agent Works for Me Now](https://www.youtube.com/watch?v=zVUm23P7ZNg), Johann Rehberger, [un]prompted 2026 | 26 min 5 s, published 2026-03-25 | Attacks on agentic AI products, including delayed tool invocation, persistence and data exfiltration; the abstract says some demos had not been publicly disclosed before[^rehberger] | Those who need to understand what a poisoned input can do to an agent with tools |
| [Remote Server, Local Root. Welcome to MCP.](https://www.youtube.com/watch?v=wYcG_6SS788), Black Hat Asia 2026 | 31 min 22 s, published 2026-08-20; by Jiacheng Zhong, Shuyang Wang, Zhengyu Liu and Aonan Guan | A flaw in how MCP clients accept authorization metadata from remote servers, leading to outcomes including remote code execution and account takeover depending on the client; the abstract reports five assigned CVEs[^blackhat] | People who build MCP clients or connect to remote MCP servers |

## Channel

| Resource | Facts | Covers | Suits |
|---|---|---|---|
| [Truffle Security](https://www.youtube.com/@TruffleSecurity/videos) | YouTube channel whose description says it is the company behind TruffleHog | Content from the vendor of the TruffleHog secret scanner; the page could not be read for a video list, so topics are not stated here[^truffle] | Teams adopting secret scanning ([pipeline gates](../../../skills/defensive_security/devsecops/pipeline_security_gates/SKILL.md)); vendor channel |

## Further references

Free primary references for when a course is too slow:

- OWASP DevSecOps Guideline: what to put in a pipeline and why.[^guideline]
- OWASP CI/CD Security Cheat Sheet: practical guidance for the ten CI/CD risks.[^cheat]
- OWASP Application Security Verification Standard: "a list of requirements for secure development."[^asvs]
- NIST SP 800-218, the Secure Software Development Framework.[^ssdf]

## References

[^lfd121]: The Linux Foundation, *Developing Secure Software (LFD121)*, Linux Foundation Training & Certification. https://training.linuxfoundation.org/training/developing-secure-software-lfd121/ (accessed 2026-12-19).
[^fcc-web]: freeCodeCamp.org, *Web App Vulnerabilities - DevSecOps Course for Beginners*, YouTube, 2021-12-14. https://www.youtube.com/watch?v=F5KJVuii0Yw (accessed 2026-12-19).
[^fcc-api]: freeCodeCamp.org, *DevSecOps Course for Beginners – API Security*, YouTube, 2025-08-12. https://www.youtube.com/watch?v=JfiWi8RjN-8 (accessed 2026-12-19).
[^mcp-course]: freeCodeCamp.org, *MCP Security Fundamentals Course*, YouTube, 2026-10-22. https://www.youtube.com/watch?v=gYXLRMycVMk (accessed 2026-12-19).
[^messer]: Professor Messer, *CompTIA SY0-701 Security+ Training Course*, YouTube playlist. https://www.youtube.com/playlist?list=PLG49S3nxzAnl4QDVqK-hOnoqcSKEIDDuv (accessed 2026-12-19).
[^book]: Heather Adkins, Betsy Beyer, Paul Blankinship, Piotr Lewandowski, Ana Oprea and Adam Stubblefield, *Building Secure and Reliable Systems*, table of contents and repository home page. https://google.github.io/building-secure-and-reliable-systems/raw/toc.html and https://google.github.io/building-secure-and-reliable-systems/ (accessed 2026-12-19).
[^ibm-arch]: IBM Technology, *Cybersecurity Architecture Series*, YouTube playlist. https://www.youtube.com/playlist?list=PLOspHqNVtKADkWLFt9OcziQF7EatuANSY (accessed 2026-12-19).
[^ibm-ai]: IBM Technology, *AI Security Explained*, YouTube playlist. https://www.youtube.com/playlist?list=PLOspHqNVtKADin6JGozvzSvUQFTQRdum- (accessed 2026-12-19).
[^tailscale]: Tailscale, *Tailscale Explained*, YouTube playlist. https://www.youtube.com/playlist?list=PLbKN2w7aG8ELRhEl3b-skkHxz6jcKLuFT (accessed 2026-12-19).
[^liveoverflow]: LiveOverflow, *Hacking Artificial Intelligence*, YouTube playlist. https://www.youtube.com/playlist?list=PLhixgUqwRTjzerY4bJgwpxCLyfqNYwDVB (accessed 2026-12-19).
[^lobacevski]: Jaroslav Lobacevski, *Securing Your GitHub Actions*, OpenSSF, YouTube, 2025-09-15. https://www.youtube.com/watch?v=z68feG_L4yE (accessed 2026-12-19).
[^bullen]: Andrew Bullen, *Breaking the Lethal Trifecta (Without Ruining Your Agents)*, [un]prompted 2026, YouTube, 2026-03-25. https://www.youtube.com/watch?v=cNE7P5FkqR8 (accessed 2026-12-19).
[^rehberger]: Johann Rehberger, *Your Agent Works for Me Now*, [un]prompted 2026, YouTube, 2026-03-25. https://www.youtube.com/watch?v=zVUm23P7ZNg (accessed 2026-12-19).
[^blackhat]: Jiacheng Zhong, Shuyang Wang, Zhengyu Liu and Aonan Guan, *Remote Server, Local Root. Welcome to MCP.*, Black Hat Asia 2026, YouTube, 2026-08-20. https://www.youtube.com/watch?v=wYcG_6SS788 (accessed 2026-12-19).
[^truffle]: Truffle Security, YouTube channel. https://www.youtube.com/@TruffleSecurity/videos (accessed 2026-12-19).
[^guideline]: OWASP Foundation, *OWASP DevSecOps Guideline*. https://owasp.org/www-project-devsecops-guideline/ (accessed 2026-12-19).
[^cheat]: OWASP Cheat Sheet Series Team, *CI CD Security Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/CI_CD_Security_Cheat_Sheet.html (accessed 2026-12-19).
[^asvs]: OWASP Foundation, *OWASP Application Security Verification Standard (ASVS) Project*. https://owasp.org/www-project-application-security-verification-standard/ (accessed 2026-12-19).
[^ssdf]: Murugiah Souppaya, Karen Scarfone and Donna Dodson, *SP 800-218: Secure Software Development Framework (SSDF) Version 1.1*, NIST, February 2022. https://csrc.nist.gov/pubs/sp/800/218/final (accessed 2026-12-19).
