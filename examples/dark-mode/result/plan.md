# Plan: Dark mode for Snippets (simple example)

Finalized 2026-12-03, round 1. This file is the plan: build from it. The cycle's intent.md (and spec.md) say why. The user's words are quoted exactly. The same plan as data is `plan.json` next to this file: if anything here is unclear, check it there.

**Goal:** People can switch Snippets to dark mode, and it stays that way.

**Task:** Example deck: a small plan with one design question, to try the deck in a minute

**Screens:** `files/mocks`: the agreed mock screens (one file per step), the target the build matches; `files/shots/` has a screenshot of every step. A picked screen is settled: everything on it gets built.

## Intents

1. **Switch to dark, and it stays** (`i-switch`, walk-through `theme-A`): I want to choose Dark once and have every page dark, also after I reload or come back tomorrow.
   Check: browser test, `pytest -k theme_stays`; expected: Choose Dark, reload: the page is still dark.
2. **Follow my device until I choose** (`i-system`): I want Snippets to match my device's light or dark setting until I pick one myself.
   Check: browser test, `pytest -k theme_follows_system`; expected: With no choice saved and the device set to dark, the page opens dark.

## Boundaries

- **Only colours change**: Dark mode changes colours only. No layout, text or code changes.

## Decisions

### Where does the dark mode switch live? (`fork-theme`)

**Picked: A. In Settings.**
Needs you because it decides where people find the switch, and whether they can follow their device.
Two ways to turn dark mode on. Try both, then pick one.
A way to switch between light and dark. **Recommended: A**, because it also lets people follow their device. The plan below is written for it; pick B and the intents follow.
**Recommended: A.**
- Options: A. In Settings; B. A button in the top bar

### Where is the choice saved? (`fork-save`)

**Picked: On the account.**
Needs you because it decides whether the choice follows you to your other devices.
On this device only, or on the account so it follows you.
Where Snippets remembers Light, Dark or Follow system.
**Recommended: On the account.**
- **On the account**: the choice follows you to your phone. Needs one new field and one API call.
- **On this device**: nothing to build on the server. Each device has to be set once.
- Options: On the account (Follows you to your phone. Needs one new field and one API call.); On this device (Nothing to build on the server. Each device is set once.)

## Steps

1. **Colours as theme variables** (for `i-switch`): Move the app's colours into one set of variables with a light and a dark value each. Files: web/theme.css. Test: unit.
2. **Appearance in Settings** (for `i-switch`): Three choices in Settings: Light, Dark, Follow system. The page changes as soon as one is picked. Files: web/settings.html. Test: browser.
3. **Remember the choice** (for `i-switch`): Save the choice and read it before the first paint, so there is no flash of the wrong theme. Files: api/me.py. Test: browser.

## Final checks

| Expected | Intent | Method | Command |
|---|---|---|---|
| Choose Dark, reload: the page is still dark. | i-switch | browser test | pytest -k theme_stays |
| With no choice saved and the device set to dark, the page opens dark. | i-system | browser test | pytest -k theme_follows_system |
