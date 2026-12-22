---
name: stand_up_koth
description: >
  Run a King-of-the-Hill (KoTH) game with the Propane scoreboard: set up the
  scoring server, list the vulnerable targets, set rules and timing, and take
  it all down afterwards, locally or in AWS with PropaneCloud. Use when
  hosting a CTF or KoTH event, workshop or training range for players.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/labs_and_ranges/ctf_and_koth_platforms.md
  - ../../../../wiki/offensive_security/labs_and_ranges/vulnerable_targets_and_images.md
  - ../../../../wiki/offensive_security/labs_and_ranges/lab_automation.md
external:
  - path: ../../../../wiki/engineering/infrastructure/infrastructure_as_code.md
    by: author
    summary: >
      Terraform and OpenTofu in general: plans, state and why state must
      be guarded; PropaneCloud is a Terraform project.
---

# Stand Up a KoTH

**Use this when:** you are hosting a King-of-the-Hill or CTF event on machines you own, for players you have invited. Scope: the event's own range only.

## Rules
- **Only machines and networks you own or are authorized to use, and only players you have admitted.** Publish rules before the game: the machines and ports in play, and that nothing outside them is. Players are authorized to attack the listed targets and nothing else ([work_within_scope](../../methodology/work_within_scope/SKILL.md) is the model for the boundary).
- Keep the scoring server out of players' reach. Propane's authors say it must never run in a directory accessible to users; install it outside the web root.
- Restrict network access to the players' addresses. PropaneCloud's `access_addr` defaults to the whole internet; change it before `apply`.
- Treat third-party Propane Accessories (plugins) as code that runs on the scorer: use the official ones or read the plugin first.
- Snapshot or script the reset of every target before the game, and destroy everything when it ends.

## Steps
1. **Plan the game.** Targets (see [build_vulnerable_lab](../build_vulnerable_lab/SKILL.md): vulndocker folders, Vagrant boxes), players, start and end times, the rules page, who can halt the game.
2. **Pick the venue.** LAN: Vagrant, modelled on Sample-Propane-Environment (a scoreboard VM plus targets, with snapshot, restore and delete scripts). Cloud: PropaneCloud (Terraform and Docker, AWS).
3. **Run the scoreboard.** Docker: run the `propane` image with a volume mounted at `/tmp` and a published web port; put your `propane_config.ini` in that volume. Or install behind Apache per the project's setup guide.
4. **Configure `propane_config.ini`.** `[Targets]` is name and address per box (port 80 by default; `enableCustomPorts` plus `[PortConfig]` for others). `sleeptime` is the scoring interval in seconds (default 60). `whiteListOn` or `blackListOn` plus `[WhiteList]`/`[BlackList]` for who may score. `starttime` and `endtime` in 24-hour time. `enableBackUp` to keep a time-stamped scores file each interval. The file is re-read each interval, so targets can be added live.
5. **Cloud path (PropaneCloud).** Set your SSH key in every `.tf` file, set `access_addr`, then `terraform apply` in `PropaneLab/propane`, then in `PropaneLab/vuln`. Copy the target addresses (remove the quotes) into `propane_config.ini` in the `tmp` folder on the scoreboard host.
6. **Prove it before players arrive.** From a test machine, plant a team tag on one target and confirm the scoreboard credits it within one interval; reset the box.
7. **Optional plugins.** Set `enablePropAcc = true` and add accessories under `PropAcc/` (for example `score_sync` to mirror scores to a second scoreboard).
8. **Run the game.** Watch the scoreboard and target health; use the white or black list to remove a rule-breaker; restore single boxes from snapshots if they are broken.
9. **Close.** Save the scores file, then restore or destroy every target and the scoreboard (`terraform destroy`, `vagrant destroy`, `docker-compose down`), and confirm nothing is still running.

## Decisions
- If a plugin is from an unknown source → do not enable it until you have read it.
- If a target keeps breaking → restore its snapshot, or comment it out of `[Targets]` for the game.
- If players include people you cannot vouch for → put the range on a network that has no route to anything else of yours.
- If unsure → grill the maintainer.
