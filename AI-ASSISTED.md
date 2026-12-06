# This is an AI-assisted project

This port was made by one person working with an AI coding assistant,
**Claude (Anthropic)**, running in Claude Code. We say so up front because it
affects how much you should trust the code, and because reviewers deserve to
know.

## Who did what

**The AI assistant**
- read Xiaomi's device tree and kernel sources and turned them into the mainline
  device tree
- wrote or adapted most of the kernel changes: the panel driver rework, the
  charger change, the GPU and display fixes, the PD-mapper table
- found the root cause of most bugs (logs, debugging kernels, reverse-engineering
  where needed) and proposed the fixes
- wrote the packaging, the GPS bridge, the tools and this documentation
- ran builds and commands on the build machine and the phone, with the human's
  permission

**The human**
- decided what to build and what to skip, and set the safety rules (Android
  stays on slot `_a`, nothing is written to internal storage, no disabling of
  security features)
- unlocked the bootloader, made the backups and did every flash by hand
- tested everything on a real POCO X4 Pro 5G and reported what worked
- debugged together with the AI: reproduced bugs on the phone, described what
  the screen, speakers and touch actually did, ran the experiments it proposed
  and decided which fixes to keep
- reviewed the result and published it

## What this means for you

- **Everything listed as working was tested on one real phone**, not just
  compiled. Things marked ❓ were not.
- **One phone is a small sample.** Different panel or firmware revisions may
  behave differently.
- **AI-written code can be wrong in ways that look right.** The device tree
  values came from Xiaomi's own sources, not from guesses, but please review
  before trusting it, especially anything that touches power supplies or
  charging.
- **Upstream maintainers may have their own AI policies.** The kernel patches
  carry an `Assisted-by:` trailer. Anyone sending them upstream should follow
  that project's rules for AI-assisted contributions and take responsibility for
  the code as its submitter.
- **Nura doesn't accept AI-assisted contributions**, so this port stays a
  separate, unofficial project. Please report its problems here, not to Nura.

## Where it's visible

- Kernel and rmtfs patches: `Assisted-by: Claude (Anthropic AI)` trailer
  (except patches 0001–0002, which are Aelin Reidel's own GTX8 driver).
- This file, and the notice at the top of the README.
