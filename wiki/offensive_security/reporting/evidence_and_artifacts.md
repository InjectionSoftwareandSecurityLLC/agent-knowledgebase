---
title: Evidence and Artifacts
summary: "What to capture during an authorized engagement, how to keep an activity log and a custody trail, how to mask and store evidence, and how to destroy it when the work ends."
sensitivity: public
skills:
  - ../../../skills/offensive_security/reporting/write_finding/SKILL.md
  - ../../../skills/offensive_security/reporting/write_report/SKILL.md
external: []
last_verified: 2026-12-12
---

# Evidence and Artifacts

> **In short:** Evidence proves a finding, reconstructs the engagement and protects the tester. Capture it as you go, in a log that records who did what and when, keep exhibits to the minimum that proves the point, mask secrets before they reach the report, protect everything as the sensitive data it is, and destroy it on the schedule the rules of engagement set.

A report is only as strong as the evidence behind it, and an engagement's evidence is itself dangerous. NIST SP 800-115 describes the stakes: in an adversary's hands, information about architecture, configuration, controls and vulnerabilities "would provide a blueprint and roadmap for exploiting" the organization's systems.[^nist] So evidence handling is two problems at once: capture enough to prove the work, and protect what you captured.

## What the evidence is for

1. **Proof.** Each [finding](writing_findings.md) needs exhibits that show it is real and what it reached.
2. **Timeline.** The [attack narrative](report_structure.md) and the [debrief](debrief.md) depend on an accurate sequence of actions.
3. **Deconfliction and defence.** The client needs to tell tester activity from a real adversary's. NIST SP 800-115 says an assessor activity log provides an audit trail and "allows the organization to distinguish between the actions of assessors and true adversaries".[^nist] The same recording can help counter accusations that testing hurt operations: it "can also assist in countering accusations that testing has negatively impacted operations and system performance".[^nist]
4. **Retest.** Exact steps and states make later [verification](retest_and_remediation.md) possible.

## The activity log

NIST recommends every test be recorded with a timestamp, test type, tool used, commands, and the IP address of the testing equipment, and suggests a logging script to capture commands and keystrokes.[^nist] Where tool audit logs or keystroke capture are not used, a manual log should carry at minimum the date and time, the assessor, the assessment system identifier, the target system identifier, the tool, the command executed and comments; NIST adds that the manual approach is time-consuming and leaves room for error.[^nist]

Fit that to red-team work:

- **Command-and-control history.** If your operation used a C2 framework, its task and session history is a natural timeline source. 3ndG4me's `lupo` is a modular C2 server and his `sliver` repository is a fork of an implant framework;[^lupo][^sliver] check what your own tooling actually records before relying on it, and export it at the end of each operating period rather than at the end of the engagement.
- **Infrastructure.** Record what was stood up, when, and when it was torn down. Reproducible, disposable infrastructure, a theme of Casey Erdmann's *Red Team Engineering* (its description lists replacing manual server setups with reproducible, disposable infrastructure),[^book] makes this record a by-product of the build rather than an afterthought.
- **Physical and human actions.** A badge tailgate, a phone pretext or a device placement leaves no tool log. Keep a dated notebook entry for each: who, where, what was said or done, who saw it, and what was left behind.
- **Time sync.** Use one time source and one time zone across all logs. A timeline in three zones is a timeline nobody trusts.

## What to capture for a finding

Capture the smallest set that proves the point:

| Evidence | Good practice |
|---|---|
| Screenshots | Show the full context (URL bar, hostname, timestamp, account), crop nothing that proves it, number each exhibit |
| Command output | Trim to the relevant lines, keep the command, and keep the raw capture separately |
| Packet or traffic captures | Keep only the relevant stream; treat as sensitive data |
| Files or data reached | Prove access with the file name, size and a small masked sample, not a copy of the data |
| Credentials | Prove validity with the account name and what it opened; never reproduce secrets in a report |
| Physical | Photos of the door, lock, badge reader or placed device, with date, place and who authorized access |
| Human | Call or message record per the rules of engagement, with names replaced by roles |

OWASP's reporting guide requires masking in the finding text itself: possibly-sensitive data "should be masked, for example, passwords, personal information, or credit card details".[^wstg] It also says tool output in appendices must be cleaned, not dumped.[^wstg]

### Practice guidance on minimum necessary data

The sources above set the rule (mask, protect, retain per the plan); the specifics below are working practice, not quoted from them.

- Decide in advance how you will prove access to sensitive data without copying it, and write it in the rules of engagement. Proving you could read a payroll file does not require taking the payroll.
- If you do capture real personal data by accident, stop, record that it happened, tell the engagement contact, and follow the agreed handling rule.
- Mask in the *source image*, not with an overlay that can be removed. Re-open the exported file and check.
- Keep raw and masked versions in separate locations. Only masked material goes in the report.

## Integrity and custody

A pentest exhibit is rarely courtroom evidence, but borrowing forensic habits makes it defensible. NIST SP 800-86 says forensic guidelines should cover gathering and handling evidence properly, preserving the integrity of tools and equipment, "maintaining the chain of custody, and storing evidence securely".[^forensic] It notes that, after copying, "it is important to verify that the copied data is an exact duplicate of the original data" using a message digest, which it describes as "a hash that uniquely identifies data".[^forensic] That 2006 text names MD5 and SHA-1 as the most common algorithms; this article's example uses SHA-256, the working choice today.

A lightweight custody habit for engagement evidence:

1. Hash each exhibit when it is created and record the hash in a manifest.
2. Record who created it, from which host, and when.
3. When it moves (to the report workspace, to the client), record who, when, and the hash again.
4. Keep the manifest with the evidence, and give the client a copy with the report so they can check integrity.

A minimal manifest builder (it creates its own sample files; an engagement tool would walk the evidence folder):

<!-- check: run -->
```python
import hashlib
import json
import pathlib
import tempfile

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()

def build_manifest(folder):
    rows = []
    for p in sorted(pathlib.Path(folder).glob("*")):
        rows.append({"exhibit": p.name, "bytes": p.stat().st_size, "sha256": sha256_file(p)})
    return rows

with tempfile.TemporaryDirectory() as d:
    (pathlib.Path(d) / "E-01_login_page.txt").write_text("sample exhibit one\n")
    (pathlib.Path(d) / "E-02_file_listing.txt").write_text("sample exhibit two\n")
    manifest = build_manifest(d)
    print(json.dumps(manifest, indent=2))
    # Verify: recompute and compare.
    assert all(sha256_file(pathlib.Path(d) / r["exhibit"]) == r["sha256"] for r in manifest)
    print("verified", len(manifest), "exhibits")
```

The hashes are fixed for fixed content, so the output can be checked exactly:

<!-- check: output -->
```text
[
  {
    "exhibit": "E-01_login_page.txt",
    "bytes": 19,
    "sha256": "795de2e48f438e7ec12719fae67b0d31942ab4f264e9c23e960698fb0a8e5263"
  },
  {
    "exhibit": "E-02_file_listing.txt",
    "bytes": 19,
    "sha256": "bd4d8d0deb288eb6cb08a50162d05b469c56883839579a3371ba6e4a11383b92"
  }
]
verified 2 exhibits
```

## Storage, transmission and destruction

NIST SP 800-115 treats this as a four-part problem:

- **Storage.** Secure storage of everything collected is the assessors' responsibility. The system holding it should be isolated physically or logically from day-to-day networks, access limited to those who need it, and the data encrypted. Test equipment is not left unattended without physical and logical safeguards.[^nist]
- **Transmission.** The plan or rules of engagement should say how sensitive data crosses a network: encrypted files, encrypted channels, or delivered copies.[^nist]
- **Retention.** Where the organization states no requirement, the assessment plan or rules of engagement should specify one; kept over time, assessment records also provide an audit trail of vulnerabilities and remediation, supporting trend measures such as mean time to remediation.[^nist]
- **Destruction.** When data is no longer needed, assessment systems, hard copy and media should be sanitized. NIST names four categories (disposal, clearing, purging and destruction), says simple deletion does not suffice for clearing, and notes that the plan may specify destruction requirements and that third-party assessors should understand the client's requirements.[^nist] Some organizations prohibit third-party assessors from having access to assessment data after final reports are submitted; in that case a qualified person at the client verifies the sanitization.[^nist]

The report and the evidence should have the same classification and handling rules as the most sensitive thing in them. OWASP's guide advises securing and encrypting the report so only the receiving party can use it.[^wstg]

## Leftovers are evidence too

Anything the team created in the client's environment is an artifact someone must find and remove or hand over: accounts, scheduled tasks, files, listeners, redirectors, placed hardware, test records in databases, badge or access tokens. Keep a running *artifacts-left-behind* list during the engagement, hand it to the client with the report, and have the client confirm removal. The [retest](retest_and_remediation.md) plan includes a check that the list is empty.

## Further reading

- [Writing findings](writing_findings.md): how exhibits are referenced.
- [Report structure](report_structure.md): where appendices and tool output go.

## References

[^nist]: Karen Scarfone, Murugiah Souppaya, Amanda Cody and Angela Orebaugh, *Technical Guide to Information Security Testing and Assessment*, NIST Special Publication 800-115, September 2008, sections 7.2 and 7.4. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf (accessed 2026-12-12).
[^wstg]: OWASP Foundation, *Reporting*, OWASP Web Security Testing Guide v4.2. https://owasp.org/www-project-web-security-testing-guide/v42/5-Reporting/ (accessed 2026-12-12).
[^forensic]: Karen Kent, Suzanne Chevalier, Tim Grance and Hung Dang, *Guide to Integrating Forensic Techniques into Incident Response*, NIST Special Publication 800-86, August 2006. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-86.pdf (accessed 2026-12-12).
[^lupo]: 3ndG4me, *lupo: Modular C2 server to tame your pack of wolves*, InjectionSoftwareandSecurityLLC/lupo, GitHub. https://github.com/InjectionSoftwareandSecurityLLC/lupo (accessed 2026-12-12).
[^sliver]: 3ndG4me, *sliver: Implant framework* (a fork), sliver repository, GitHub. https://github.com/3ndG4me/sliver (accessed 2026-12-12).
[^book]: Casey Erdmann, *Red Team Engineering: The Art of Building Offensive Tools and Infrastructure*, No Starch Press, March 2026, product page. https://nostarch.com/red-team (accessed 2026-12-12).
