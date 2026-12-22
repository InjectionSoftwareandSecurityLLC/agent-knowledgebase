---
title: Alarms and Sensors
summary: The main sensor families behind a facility's intrusion alarm — contact, motion, glass-break — and how a physical assessment accounts for each when planning and scoring an attempt.
sensitivity: public
skills:
  - ../../../skills/offensive_security/physical/attempt_covert_entry/SKILL.md
external: []
last_verified: 2026-12-12
---

# Alarms and Sensors

> **In short:** An intrusion alarm is built from a small set of sensor families — contact, motion, and glass-break — each detecting a different physical event (a door opening, a body moving, glass vibrating). A physical assessment treats these sensors as the control under test, not an obstacle: defeating a door's lock while missing its contact sensor doesn't prove entry is undetected, it proves the opposite.

## Sensor families

**Contact (or "contact switch") sensors** are built around a magnet and a reed switch mounted on either side of a door or window: "Door and window sensors are contact sensors that trigger the alarm when a door or a window is opened. They work with a magnet and a sensor both installed on the door/window but in different parts."[^kisi] Specifically, "the magnet is installed on the door itself, whereas the sensor is placed on the door frame," and opening the door moves the magnet away from the switch, breaking the circuit the panel is monitoring.[^kisi] This is the most common sensor on a controlled door, and it detects the *door moving*, independent of whether a key, a badge, a pick or a bypass opened it.

**Motion sensors** detect a moving body in a space rather than a door event. The passive infrared (PIR) type is the common interior choice: "passive infrared sensors are only detecting radiations in the surroundings and only trigger the alarm if there are objects that have a much higher temperature than what is around them, like an intruder."[^kisi] Microwave and ultrasonic sensors work the same way with a different signal (microwave radiation or sound waves) and tend to appear in business rather than residential installations.[^kisi]

**Glass-break sensors** are a separate category built around vibration rather than motion or contact: "these sensors do not generally work with magnetic fields, but with vibrations," and they trigger "in case the vibrations of the glass that is being monitored change rapidly," as when glass is struck hard or breaks.[^kisi]

## Why this matters to an assessment

Each family answers a different question, so an assessment's plan has to account for all three, not just the lock:

- Bypassing a latch or cloning a badge defeats the **door**, but a contact sensor still fires the instant the door is moved — unless the assessment has also confirmed (through recon) whether that door's contact sensor is armed, monitored, or even present.
- Moving through a space after entry triggers **motion** sensors regardless of how entry happened — an attacker who defeats the door perfectly but walks through an armed PIR zone still gets caught.
- A forced window or a loud destructive-entry attempt can trigger a **glass-break** sensor even when the door itself was never touched.

A finding that says the door was bypassed without saying what, if anything, the contact or motion sensors covering that door did, is incomplete: it tells the client the lock failed but not whether their detection layer would have caught the same real intruder.

## Planning around sensors

[physical_recon_and_surveillance](physical_recon_and_surveillance.md) is where sensor presence and coverage get mapped before an entry attempt: visible readers and sensor housings, camera placement and blind spots, and any pattern that suggests when an alarm is armed versus disarmed (an office that silences its system during business hours, for instance). The skill [attempt_covert_entry](../../../skills/offensive_security/physical/attempt_covert_entry/SKILL.md) treats sensor coverage and live/armed status at the entry point as a pre-attempt check, not an afterthought.

## References

[^kisi]: Kisi, *Intrusion Alarm Systems: Overview and Buyer's Guide*. https://getkisi.com/guides/intrusion-alarm (accessed 2026-12-12).
