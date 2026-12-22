---
sensitivity: public
---

# Labs and Ranges

Building places to practise and test offensive security safely: vulnerable machines, King-of-the-Hill and CTF games, ranges that imitate a real environment, and the automation and containment that make them repeatable and safe. Includes the maintainer's public lab tooling: the Injection org's `Propane` platform and `vulndocker` images, and `VagrantSec`.

| Item | What it's for |
|---|---|
| [building_practice_environments](building_practice_environments.md) | Why red teamers build labs, what a good one needs, and the isolation mistakes to avoid |
| [vulnerable_targets_and_images](vulnerable_targets_and_images.md) | Container and VM targets: vulndocker, Sample-Propane-Environment boxes, and VagrantSec workstations |
| [ctf_and_koth_platforms](ctf_and_koth_platforms.md) | How King-of-the-Hill scoring works and how Propane, PropaneAccessories and PropaneCloud run a game |
| [adversary_emulation_ranges](adversary_emulation_ranges.md) | Building a range that replays an adversary's ATT&CK behavior and measures detection |
| [lab_automation](lab_automation.md) | Vagrant, Compose and Terraform: building, resetting and destroying a lab from files |
| [safe_malware_handling](safe_malware_handling.md) | Running live or emulated malware in a lab without it reaching anything real |

Skills for this subdomain are in [skills/offensive_security/labs_and_ranges](../../../skills/offensive_security/labs_and_ranges/README.md).
