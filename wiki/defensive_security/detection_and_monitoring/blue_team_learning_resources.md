---
title: Learning Resources for Blue Team, DFIR and Detection
summary: "Verified YouTube series, free hands-on practice platforms, public datasets (Splunk BOTS v3, KC7), and certifications with honest cost notes for SOC analysts, detection engineers, incident responders and cloud defenders—plus what was considered and left out."
sensitivity: public
skills:
  - ../../../skills/defensive_security/detection_and_monitoring/write_detections/SKILL.md
  - ../../../skills/defensive_security/detection_and_monitoring/security_logging/SKILL.md
external: []
last_verified: 2026-12-21
---

# Learning Resources for Blue Team, DFIR and Detection

> **In short:** Pair one structured lab series (Security Onion Essentials 2026 or the 30-Day MyDFIR Elastic challenge for SOC, 13Cubed for Windows and memory forensics) with free hands-on datasets like KC7 or Splunk BOTS v3 before paying for subscriptions or certifications. If you want DevSecOps, pipeline security, Security+ or AI agent security courses, see [learning resources for DevSecOps and AI security](../devsecops/learning_resources.md) instead of duplicating them here.

Every YouTube series below was inspected across its full playlist and channel metadata on 2026-12-21 (video counts, view ranges, channel owner line, and oldest/newest upload dates from the first and last playlist items). Platform tiers and certification prices come from each vendor's own page on 2026-12-21. **These descriptions restate verified metadata and course outlines** rather than full watch-throughs; the fit notes reflect editorial judgement.

## YouTube series by focus

### SOC operations and detection engineering

| Series and channel | Facts (as of 2026-12-21) | Covers | Suits |
|---|---|---|---|
| [Security Onion Essentials 2026](https://www.youtube.com/playlist?list=PLljFlTO9rB17JFrBQmnqX17y4rxrgUDzO), Security Onion (`@security-onion`, 14.7K subscribers) | 9 videos, 38.5K playlist views (1.1K–16K per video, median 4.7K); uploads 2026-01-26 to 2026-04-22[^so-2026] | Installing and updating Security Onion (2.4.190 and 2.4.200), analyst tools, alert triage and case creation, threat hunting and detection engineering[^so-2026] | Anyone standing up a free all-in-one open-source NSM/SIEM lab or learning alert triage end to end |
| [30-Day MYDFIR SOC Analyst Challenge](https://www.youtube.com/playlist?list=PLG6KGSNK4PuBb0OjyDIdACZnb8AoNBeq6), MyDFIR (`@MyDFIR`, 93.2K subscribers) | 32 videos, 107K playlist views (2.3K–46K per video, median 5K); uploads 2024-08-29 to 2024-10-01[^mydfir] | Building a home SOC lab from scratch: logical diagramming, ELK Stack, Elastic Agent/Fleet, Sysmon, Windows Server 2022, Ubuntu, brute-force detection, Kibana dashboards and alerts[^mydfir] | Aspiring SOC analysts who want a guided 30-day Elastic and Sysmon home-lab build |
| [SOC Summit 2026](https://www.youtube.com/playlist?list=PL-4fuTjKox5cEifyNTzQE3Bfo1VePFQUA), Antisyphon Training (`@AntisyphonTraining`, 30K subscribers) | 11 videos, 251 playlist views (202–922 per video, median 523); uploads 2026-04-21 to 2026-06-30[^anti-soc] | Atomic Red Team validation, Sigma, YARA, Wazuh threat prevention, CTI-to-detection, static email analysis and endpoint investigation[^anti-soc] | Defenders with basic SOC familiarity looking for current practitioner talks across tools |

### Digital forensics and incident response (DFIR)

| Series and channel | Facts (as of 2026-12-21) | Covers | Suits |
|---|---|---|---|
| [Introduction to Windows Forensics](https://www.youtube.com/playlist?list=PLlv3b9B16ZadqDQH0lTRO4kqn2P1g9Mve), 13Cubed (`@13Cubed`, 71.5K subscribers) | 22 videos, 178K playlist views (10K–242K per video, median 25K); uploads 2017-06-05 to 2024-01-01[^13c-win] | SRUM, NTFS timestamps and `$I30`, LNK/Jump Lists, ShellBags, Event Logs, EvtxECmd, KAPE, Kansa and persistence mechanisms[^13c-win] | Beginners and responders learning core Windows host artifacts with free tools |
| [Introduction to Memory Forensics](https://www.youtube.com/playlist?list=PLlv3b9B16Zaf-uDlgouB0DMiPNYU_sJFN), 13Cubed (`@13Cubed`, 71.5K subscribers) | 12 videos, 67.1K playlist views (8.2K–95K per video, median 12K); uploads 2017-05-26 to 2024-01-01[^13c-mem] | Memory acquisition, Volatility profiles, Windows process genealogy, threads, detecting persistence in memory and prefetch extraction[^13c-mem] | Responders starting RAM analysis; older Volatility 2 demos still teach the underlying OS concepts |
| [Digital Forensics](https://www.youtube.com/playlist?list=PLfouvuAjspTp711QMhbQGPA-IqPwdxekW), SANS Digital Forensics and Incident Response (`@SANSForensics`, 80.2K subscribers) | 43 videos (2 unavailable), 5.62K playlist views (998–154K per video, median 8.6K); uploads 2017-08-01 to 2024-10-17[^sans-dfir] | SIFT Workstation, Registry Explorer, KAPE, Arsenal Image Mounter, WMI and event log tampering, Ghidra basics and threat intelligence cycle[^sans-dfir] | Deep-dive webcasts from SANS instructors without paying SANS tuition |
| [Velociraptor](https://www.youtube.com/playlist?list=PLz4xB83Y3VbjGsopjdCVtZLvpHdIzREYZ), Velocidex Enterprises (`@velocidexenterprises8702`, 2.31K subscribers) | 87 videos, 3K playlist views (21–118K per video, median 1K); uploads 2020-07-31 to 2025-09-11; mixes Velocidex talks with conference talks from other channels[^velocidex] | VQL fundamentals, offline collection, hunting at scale and live DFIR walkthroughs with Velociraptor[^velocidex] | Teams adopting Velociraptor for endpoint triage; verify you are on the **Velocidex Enterprises** channel rather than unrelated `@Velocidex` |

### Threat hunting and cloud defense

| Series and channel | Facts (as of 2026-12-21) | Covers | Suits |
|---|---|---|---|
| [Threat Hunting Summit 2026](https://www.youtube.com/playlist?list=PL-4fuTjKox5cV0XogieVEGMZp_jrGpwCf), Antisyphon Training (`@AntisyphonTraining`, 30K subscribers) | 10 videos, 324 playlist views (207–3.1K per video, median 672); uploads 2026-06-03 to 2026-09-01[^anti-hunt] | Automated hunting keynote (David Bianco), C2 behavioural hunting with RITA, hypothesis generation and securing AI agents[^anti-hunt] | Analysts moving from reactive alert queues to hypothesis-driven hunting |
| [AWS re:Inforce 2025 \| Threat Detection and Incident Response](https://www.youtube.com/playlist?list=PL2yQDdvlhXf_5ABqZkZkCTUxAM-WFdmBt), AWS Events (`@AWSEventsChannel`, 187K subscribers) | 26 videos, 2.23K playlist views (130–3.8K per video, median 537); uploads 2025-06-18 to 2025-06-23[^aws-tdr] | GuardDuty, Security Hub, Amazon Security Lake, detection-as-code, AWS incident response and Well-Architected IR practices[^aws-tdr] | Engineers defending AWS accounts; vendor talks, so treat AWS-native service picks as one option |

## Free hands-on practice platforms and public datasets

| Platform / Dataset | Free tier & cost | What you practice | Notes |
|---|---|---|---|
| [KC7](https://kc7cyber.com/) | Free in browser (built on Azure Data Explorer)[^kc7] | Querying real-style intrusion datasets in KQL, pivoting across logs and answering investigation questions across 40+ cases[^kc7] | Best zero-setup start for log hunting and KQL thinking |
| [Splunk Boss of the SOC (BOTS v3)](https://github.com/splunk/botsv3) | Free dataset (320.1 MB pre-indexed Splunk bundle, no volume-based license limits on the pre-indexed data)[^botsv3] | Investigating multi-source enterprise + AWS incidents (CloudTrail, GuardDuty, VPC Flow, Sysmon, osquery, O365, Linux audit, network streams)[^botsv3] | Requires installing Splunk Enterprise and matching add-ons locally |
| [Blue Team Labs Online (BTLO)](https://blueteamlabs.online/) | Free tier includes downloadable challenges (memory dumps, phishing emails, PCAPs, logs); PRO adds 281 browser-hosted investigation labs at £15/month or £144/year[^btlo] | Incident response, digital forensics, SOC operations, reverse engineering and threat hunting[^btlo] | Designed for practitioners who already know basic tools rather than total beginners[^btlo] |
| [CyberDefenders](https://cyberdefenders.org/) | CyberRange Free tier ($0 forever: limited labs, 10 lab hours/month, shared instances); Pro $25/month or $255/year[^cd-price] | Threat hunting, disk/memory/network forensics and SOC artifact challenges[^cd-home] | Free tier is enough to test artifact challenges before paying |
| [LetsDefend](https://letsdefend.io/) | Basic ($0 always free: starter courses such as SOC Fundamentals, Phishing Email Analysis, Detecting Web Attacks, Network Fundamentals); VIP $24.99/month, VIP+ $39.99/month[^letsdefend] | Simulated Tier-1 SOC alert queue, playbook workflows and beginner defensive paths[^letsdefend] | Good for learning how a SOC ticket and triage queue feel in practice |

## Certifications (with honest cost notes)

Paid certifications rarely teach anything you cannot learn from the free resources above; buy one only if a job filter asks for it or an employer reimburses it.

| Certification | Cost (verified 2026-12-21) | Format & focus | Honest take |
|---|---|---|---|
| [Blue Team Level 1 (BTL1)](https://www.securityblue.team/certifications/blue-team-level-1) (Security Blue Team) | £399.00 GBP (includes training, labs, exam, 4 months access; seasonal discount listed at £359.10 GBP)[^btl1] | Junior practical defensive certification covering phishing, threat intel, SIEM, forensics and IR[^btl1] | Strongest value paid entry-level hands-on cert for Tier-1 SOC roles |
| [Certified CyberDefender (CCDL1 / CCDL2)](https://cyberdefenders.org/pricing/) (CyberDefenders) | CCDL1 $600 one-time; CCDL2 $1,700 one-time (includes training, certification labs, CyberRange subset, two exam attempts, 4 months access)[^cd-price] | Practical SOC analyst (CCDL1) and threat hunting / DFIR (CCDL2) exams[^cd-price] | Credible hands-on mid-tier option; pricier than BTL1, far cheaper than SANS |
| [CompTIA CySA+ (V4 / CS0-004)](https://www.comptia.org/en-us/certifications/cybersecurity-analyst/v4/) | Voucher price is rendered dynamically in the CompTIA Store (not printed in static page HTML)[^cysa-store] | Threat detection, analysis and response; V4 (`CS0-004`) launched 2026-06-23 while V3 English retires 2026-12-22[^cysa-main][^cysa-v4] | Broad HR-recognized exam, mostly multiple-choice; pair with hands-on labs if sitting it |
| [GIAC GCIH](https://www.giac.org/certifications/certified-incident-handler-gcih/) and [GIAC GCFA](https://www.giac.org/certifications/certified-forensic-analyst-gcfa/) | $999 USD per standalone exam attempt ($899 retake, $479 extension, $499 4-year renewal); paired SANS OnDemand course (such as SEC504) lists at $8,780 USD before taxes[^giac-price][^sec504] | Incident handling (GCIH) and advanced forensic analysis (GCFA); proctored web exams[^gcih][^gcfa] | Industry-respected, but out-of-pocket SANS bundle pricing is prohibitive without employer funding |

## Considered and left out

- **`@Velocidex` YouTube handle:** Belongs to an unrelated creator, not the Velociraptor project. The official channel is **Velocidex Enterprises** (`@velocidexenterprises8702`), linked above.
- **Official Wazuh YouTube channel (`@wazuh`):** When inspected on 2026-12-21, the channel's newest video hit an age-verification gate (`Sign in to confirm your age`), and YouTube playlist searches for Wazuh tutorials were dominated by fragmented third-party playlists rather than a single maintained official beginner track. Use the official Wazuh documentation instead.
- **Blue Team Village — Blue Team Fundamentals (`PLvQcui-UIwfTDklFnuT1-kgAnrP5pPnbS`):** A 6-video DEF CON 31 track from October 2023 (median 477 views). It is a decent short introduction, but narrower and older than *Security Onion Essentials 2026* and the 2026 Antisyphon summits.
- **TryHackMe SOC Level 1 (`tryhackme.com/path/outline/soclevel1`):** Returned HTTP 429 during source verification on 2026-12-21, so its current module list and subscription pricing could not be verified directly from its own page.

## References

[^so-2026]: Security Onion, *Security Onion Essentials 2026*, YouTube playlist (`PLljFlTO9rB17JFrBQmnqX17y4rxrgUDzO`). https://www.youtube.com/playlist?list=PLljFlTO9rB17JFrBQmnqX17y4rxrgUDzO (accessed 2026-12-21).
[^mydfir]: MyDFIR, *30-Day MYDFIR SOC Analyst Challenge*, YouTube playlist (`PLG6KGSNK4PuBb0OjyDIdACZnb8AoNBeq6`). https://www.youtube.com/playlist?list=PLG6KGSNK4PuBb0OjyDIdACZnb8AoNBeq6 (accessed 2026-12-21).
[^anti-soc]: Antisyphon Training, *SOC Summit 2026*, YouTube playlist (`PL-4fuTjKox5cEifyNTzQE3Bfo1VePFQUA`). https://www.youtube.com/playlist?list=PL-4fuTjKox5cEifyNTzQE3Bfo1VePFQUA (accessed 2026-12-21).
[^13c-win]: 13Cubed, *Introduction to Windows Forensics*, YouTube playlist (`PLlv3b9B16ZadqDQH0lTRO4kqn2P1g9Mve`). https://www.youtube.com/playlist?list=PLlv3b9B16ZadqDQH0lTRO4kqn2P1g9Mve (accessed 2026-12-21).
[^13c-mem]: 13Cubed, *Introduction to Memory Forensics*, YouTube playlist (`PLlv3b9B16Zaf-uDlgouB0DMiPNYU_sJFN`). https://www.youtube.com/playlist?list=PLlv3b9B16Zaf-uDlgouB0DMiPNYU_sJFN (accessed 2026-12-21).
[^sans-dfir]: SANS Digital Forensics and Incident Response, *Digital Forensics*, YouTube playlist (`PLfouvuAjspTp711QMhbQGPA-IqPwdxekW`). https://www.youtube.com/playlist?list=PLfouvuAjspTp711QMhbQGPA-IqPwdxekW (accessed 2026-12-21).
[^velocidex]: Velocidex Enterprises, *Velociraptor*, YouTube playlist (`PLz4xB83Y3VbjGsopjdCVtZLvpHdIzREYZ`). https://www.youtube.com/playlist?list=PLz4xB83Y3VbjGsopjdCVtZLvpHdIzREYZ (accessed 2026-12-21).
[^anti-hunt]: Antisyphon Training, *Threat Hunting Summit 2026*, YouTube playlist (`PL-4fuTjKox5cV0XogieVEGMZp_jrGpwCf`). https://www.youtube.com/playlist?list=PL-4fuTjKox5cV0XogieVEGMZp_jrGpwCf (accessed 2026-12-21).
[^aws-tdr]: AWS Events, *AWS re:Inforce 2025 | Threat Detection and Incident Response*, YouTube playlist (`PL2yQDdvlhXf_5ABqZkZkCTUxAM-WFdmBt`). https://www.youtube.com/playlist?list=PL2yQDdvlhXf_5ABqZkZkCTUxAM-WFdmBt (accessed 2026-12-21).
[^kc7]: KC7 Foundation, *KC7: The Cyber Detective Game*. https://kc7cyber.com/ (accessed 2026-12-21).
[^botsv3]: Splunk, *botsv3: Splunk Boss of the SOC version 3 dataset*. https://github.com/splunk/botsv3 (accessed 2026-12-21).
[^btlo]: Blue Team Labs Online, *Blue Team Labs Online - Cyber Range*. https://blueteamlabs.online/ (accessed 2026-12-21).
[^cd-price]: CyberDefenders, *Pricing & Plans*. https://cyberdefenders.org/pricing/ (accessed 2026-12-21).
[^cd-home]: CyberDefenders, *Blue Team Training for SOC Analysts & DFIR*. https://cyberdefenders.org/ (accessed 2026-12-21).
[^letsdefend]: LetsDefend, *Blue Team Training Platform*. https://letsdefend.io/ (accessed 2026-12-21).
[^btl1]: Security Blue Team, *Blue Team Level 1*. https://www.securityblue.team/certifications/blue-team-level-1 (accessed 2026-12-21).
[^cysa-store]: CompTIA, *CySA+ CS0-004 Exam Voucher*, CompTIA Store. https://store.comptia.org/comptia-cysa-plus-cs0-004-exam-voucher/p/COMP-CYSA-V4 (accessed 2026-12-21).
[^cysa-main]: CompTIA, *Cybersecurity Analyst+ (CySA+) Certification*. https://www.comptia.org/en-us/certifications/cybersecurity-analyst/ (accessed 2026-12-21).
[^cysa-v4]: CompTIA, *CySA+ Certification V4 (New Version)*. https://www.comptia.org/en-us/certifications/cybersecurity-analyst/v4/ (accessed 2026-12-21).
[^giac-price]: GIAC, *GIAC Certification Pricing and Fees*. https://www.giac.org/certifications/pricing/ (accessed 2026-12-21).
[^sec504]: SANS Institute, *SEC504: Hacker Tools, Techniques, and Incident Handling*. https://www.sans.org/cyber-security-courses/hacker-tools-techniques-incident-handling/ (accessed 2026-12-21).
[^gcih]: GIAC, *GIAC Certified Incident Handler (GCIH)*. https://www.giac.org/certifications/certified-incident-handler-gcih/ (accessed 2026-12-21).
[^gcfa]: GIAC, *GIAC Certified Forensic Analyst (GCFA)*. https://www.giac.org/certifications/certified-forensic-analyst-gcfa/ (accessed 2026-12-21).
