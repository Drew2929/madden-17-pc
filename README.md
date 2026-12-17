# Madden 17 PC

A fan-made patch set and mod tools for running **Madden NFL 17 (PS4, CUSA02095 v1.00)** natively on a Windows PC, built on the open-source inFAMOUS Second Son PC port core (`iss_pc`) and shadPS4's video core.

> **Bring your own game.** You must have your own dump of your own copy of Madden NFL 17 to use any of this.
> This repository contains **no game files**: no game program, no game data, no rosters, no team logos, no uniforms,
> no ratings data and no audio. Nothing here helps you obtain the game.
> This project is not made, endorsed or supported by Electronic Arts, the NFL, any NFL team, the NFLPA or Sony.
> All names and trademarks belong to their owners.

## What is in here

| Folder | What it is |
|---|---|
| `port-patches/` | `apply_madden.py` and the C sources it adds: the Madden-specific changes applied on top of a checkout of the `iss_pc` port core (runtime stubs, JSON and thread additions, a diagnostic patch file) |
| `mod-tools/` | Python scripts that work on files from **your own** game dump: roster database reader/writer, roster builder, texture scanner, uniform and logo swap tools (they take your own images; none are included) |

## How to use it

1. Dump your own copy of the game.
2. Get the `iss_pc` port core from its own repository and build it as its README says.
3. Run `python port-patches/apply_madden.py <path to the port folder>`, then rebuild.
4. Point the loader at the `eboot.bin` of your own dump.

## Honest status

Early and experimental: it boots and reaches gameplay on one PC, with known graphics faults on the field. Expect breakage.

## Licence

GPL-2.0, the licence of the port core these patches apply to (see `LICENSE`).
