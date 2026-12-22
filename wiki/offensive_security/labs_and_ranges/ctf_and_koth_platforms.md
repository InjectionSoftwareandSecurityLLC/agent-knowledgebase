---
title: CTF and King-of-the-Hill Platforms
summary: "How a King-of-the-Hill (KoTH) game scores players against live vulnerable machines, and how the Injection org's open-source Propane platform does it: configuration, white and black lists, timed events, plugins (PropaneAccessories), and the PropaneCloud and Sample-Propane-Environment ways to stand a whole game up."
sensitivity: public
skills:
  - ../../../skills/offensive_security/labs_and_ranges/stand_up_koth/SKILL.md
external:
  - path: ../../../wiki/engineering/infrastructure/infrastructure_as_code.md
    by: author
    summary: >
      How declarative infrastructure code, state, plans and modules fit
      together in Terraform and OpenTofu; PropaneCloud is an instance of it.
last_verified: 2026-12-12
---

# CTF and King-of-the-Hill Platforms

> **In short:** In a King-of-the-Hill game, players attack shared vulnerable machines and then hold them, and a scoring server keeps checking who holds each one and awards points over time. Propane is an open-source KoTH scoreboard from the Injection org, built on NetKotH. Around it sit PropaneAccessories (plugins), PropaneCloud (Terraform and Docker to stand the game up in AWS) and Sample-Propane-Environment (a Vagrant-built set of targets).

Capture-the-flag games usually ask a player to find a hidden value once. King of the Hill is continuous: the same machines are contested for the whole event, and a box earns points for whoever controls it at each scoring check. That makes the platform two things at once, a set of [vulnerable targets](vulnerable_targets_and_images.md) and a scorer that can reach them. The procedure is the [stand_up_koth](../../../skills/offensive_security/labs_and_ranges/stand_up_koth/SKILL.md) skill; the isolation rules in [building practice environments](building_practice_environments.md) apply doubly, because players are being invited to attack.

## Propane

Propane is "An Open Source KoTH Platform", written in Python, and its README says it is based on the earlier NetKotH project.[^readme] The repository is GPL-3.0 licensed.[^repo] The mechanics, from the project's own documentation and code:

- **Targets.** Each machine to score is listed in a `[Targets]` section as a name and an address. By default Propane fetches the web page served on port 80 at that address, looks in it for the team tag, and scores the box for the player who put the tag there; a per-target port can be set when the page is served elsewhere.[^config]
- **Scoring interval.** `sleeptime` is "the interval at which the scoreboard scores TARGETS in SECONDS", with a default of 60.[^config] In the code, the check searches the page with a regular expression for a `<team>` tag and credits the first one found.[^code]
- **The score file.** Scores live in a plain text file, `propane_scores.txt`, not a database. The authors give the reason that a real database would be one more input vector against the score box, and the documentation is explicit that "Propane should NEVER be run in a directory accessible to users in any way shape or form."[^scores] The setup guide repeats the point: install it outside the web root, or players might be able to read its files and spoof white or black lists or a custom plugin.[^setup]
- **White and black lists.** A white list "only allows specified users in the list to earn points when a box is scored"; a black list "bans specified users in the list from earning points when a box is scored."[^config]
- **Timed events.** `starttime` and `endtime` are 24-hour times; before the start time nothing is scored, and at the end time the scoreboard shows a countdown and the game ends itself.[^config] Either can be left empty.[^timed]
- **Live changes.** The configuration file is read again on each interval, so a target can be added mid-game ("to trip up competitors"), and the scoring interval changed, without restarting.[^config]
- **Templates.** The scoreboard page is generated from `template.html`, which must contain a `<SERVER>` placeholder where each target's row goes. Edits belong in the template, not in the generated `index.html`, which is overwritten every interval.[^templates]
- **Backups.** An option writes a time-stamped copy of the scores file on every interval.[^config]

A minimal configuration, from the project's default file:[^cfgfile]

<!-- check: skip: ini excerpt from the project's default config, not executable -->
```ini
[General]
outfile = changeme/index.html
outdir = changeme/
sleeptime = 60
whiteListOn = false
blackListOn = false
enablePropAcc = false
showTargetIP = true
enableCustomPorts = false
enableBackUp = false
starttime =
endtime =

[Targets]
linux = 192.168.2.51
windoos = 192.168.2.52
```

The project ships a Dockerfile and says to run its image with a volume at `/tmp` and a published web port; a changed `propane_config.ini` placed in that volume is copied over on the next update.[^readme] The documentation also describes a manual install behind Apache.[^setup]

## PropaneAccessories: plugins

Propane's plugin mechanism is called a Propane Accessory (PropAcc). The documentation describes one as "a completely empty barebones python script, which means that you can add in ANYTHING you want to Propane."[^acc] Each lives in a folder under `PropAcc/`, with an `__init__.py` whose entry point is a function named `start()`. Plugins run only when `enablePropAcc` is set, and they can read and change scores and configuration, which is also why an unknown plugin is a risk to the scoring server.[^acc]

The [PropaneAccessories](https://github.com/InjectionSoftwareandSecurityLLC/PropaneAccessories) repository collects the official ones, described as created or approved by Propane's core developers, with a reminder to be careful with plugins from unknown sources.[^accrepo] Its `score_sync` plugin has a server mode that copies the scores file into a configured output directory, and a client mode that downloads that file from another server's address, so a second scoreboard can follow the first.[^sync]

## Standing a game up

Two repositories show whole games.

**PropaneCloud** is described as "The terraform/docker wombo combo to stand up the Propane KoTH challenge environment and scoreboard in AWS". It has two Terraform roots: one starts an Ubuntu instance that installs Docker and runs the Propane image; the other starts one instance per vulnerable target, and most of those install Docker and Compose, clone [vulndocker](https://github.com/InjectionSoftwareandSecurityLLC/vulndocker), and bring up one target folder. The README's steps are to apply the scoreboard root, apply the target root, copy the resulting addresses into `propane_config.ini` on the scoreboard host, and put that file in its `tmp` folder.[^cloud] The target root has a variable, `access_addr`, whose comment says to put your IP there to whitelist it, and the targets' network rule is built from it; its default is the whole internet, so changing it before an event is the first edit to make. The scoreboard root's rule is written with the whole internet fixed in it.[^cloudvars]

**Sample-Propane-Environment** does the same with Vagrant on a LAN: a Vagrantfile of eight machines, one of them the Propane scoreboard, plus snapshot, restore and delete scripts so the whole field can be returned to its first-boot state between rounds. Its README says it is used by DC706.[^spe] Each script is a list of per-machine `vagrant snapshot` commands, so a single box can be reset by copying one line.[^spe]

## What the game needs besides software

- **Rules and a referee.** The platform scores; it does not decide what counts as cheating. Propane's template includes a rules page,[^repo] and the white and black lists let a referee exclude a player.[^config] Write the rules before the game: which machines and ports are in play, and that nothing outside them is.
- **A way to reset.** Boxes get broken. Snapshots or a Terraform rebuild let you fix one without ending the game ([lab automation](lab_automation.md)).
- **Closing the event.** Destroy the cloud resources and delete the boxes when the game ends; vulnerable machines left running are the main hazard of a KoTH.

## References

[^repo]: InjectionSoftwareandSecurityLLC, *Propane*, GitHub repository (description "An Open Source KoTH Platform", license GPL-3.0; file tree includes Propane/template/rules.html). https://github.com/InjectionSoftwareandSecurityLLC/Propane (accessed 2026-12-12).
[^readme]: InjectionSoftwareandSecurityLLC, *Propane*, README.md, GitHub. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/Propane/master/README.md (accessed 2026-12-12).
[^config]: InjectionSoftwareandSecurityLLC, *Propane Configuration*, doc/markdown/propane_config.md in *Propane*. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/Propane/master/doc/markdown/propane_config.md (accessed 2026-12-12).
[^code]: InjectionSoftwareandSecurityLLC, *Propane*, Propane/propane.py, function `score`. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/Propane/master/Propane/propane.py (accessed 2026-12-12).
[^scores]: InjectionSoftwareandSecurityLLC, *Propane Scores*, doc/markdown/propane_scores.md in *Propane*. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/Propane/master/doc/markdown/propane_scores.md (accessed 2026-12-12).
[^setup]: InjectionSoftwareandSecurityLLC, *Propane Setup*, doc/markdown/propane_setup.md in *Propane*. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/Propane/master/doc/markdown/propane_setup.md (accessed 2026-12-12).
[^timed]: InjectionSoftwareandSecurityLLC, *Propane Timed Events*, doc/markdown/propane_timed_events.md in *Propane*. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/Propane/master/doc/markdown/propane_timed_events.md (accessed 2026-12-12).
[^templates]: InjectionSoftwareandSecurityLLC, *Propane Templates*, doc/markdown/propane_templates.md in *Propane*. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/Propane/master/doc/markdown/propane_templates.md (accessed 2026-12-12).
[^cfgfile]: InjectionSoftwareandSecurityLLC, *Propane*, Propane/propane_config.ini. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/Propane/master/Propane/propane_config.ini (accessed 2026-12-12).
[^acc]: InjectionSoftwareandSecurityLLC, *Propane Accessories*, doc/markdown/propane_accessories.md in *Propane*. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/Propane/master/doc/markdown/propane_accessories.md (accessed 2026-12-12).
[^accrepo]: InjectionSoftwareandSecurityLLC, *PropaneAccessories*, README.md, GitHub. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/PropaneAccessories/master/README.md (accessed 2026-12-12).
[^sync]: InjectionSoftwareandSecurityLLC, *PropaneAccessories*, score_sync/__init__.py and config.ini. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/PropaneAccessories/master/score_sync/__init__.py (accessed 2026-12-12).
[^cloud]: InjectionSoftwareandSecurityLLC, *PropaneCloud*, README.md and PropaneLab/propane/propane.tf, PropaneLab/vuln/tomcat.tf, GitHub. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/PropaneCloud/main/README.md (accessed 2026-12-12).
[^cloudvars]: InjectionSoftwareandSecurityLLC, *PropaneCloud*, PropaneLab/vuln/globals.tf and PropaneLab/propane/globals.tf. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/PropaneCloud/main/PropaneLab/vuln/globals.tf (accessed 2026-12-12).
[^spe]: InjectionSoftwareandSecurityLLC, *Sample-Propane-Environment*, README.md, Vagrantfile and snapshot scripts, GitHub. https://raw.githubusercontent.com/InjectionSoftwareandSecurityLLC/Sample-Propane-Environment/master/README.md (accessed 2026-12-12).
