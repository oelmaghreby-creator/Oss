# AUH stand data from the UAE AIP

These two files are the only real data in this repository: a narrow exception to the synthetic-data rule, for the airport layout only, and only with `--airport aip`. They come from the public UAE Aeronautical Information Publication.

- **Source:** UAE AIP (GCAA), aerodrome OMAA (Abu Dhabi), AD 2-22A and AD 2-22B (edition 2026-11), AD 2-22C (edition 2026-08). The same source and editions are in `stand-capability.json` under `meta.source`.
- **`stand-coordinates.json`**: 173 stands, each `[id, "DDMMSS.ssN", "DDDMMSS.ssE"]`.
- **`stand-capability.json`**: `{meta, stands: {id: {code, types?, maxLengthM?, note?}}}`. `code` is the ICAO aerodrome reference code letter (C wingspan < 36 m, D < 52 m, E < 65 m, F < 80 m).

The files were copied unchanged from the owner's apron-data project, where they were extracted from the AIP and checked. They describe capability from the AIP allocation tables, not the airport's live allocation.

## What the model uses (`airport.load_aip`)

- **Hard rules** (CP model constraints, also checked by `validate()` and respected by greedy):
  - the size code and `maxLengthM` of each stand, against the fleet's type and length;
  - **MARS** stands: stand `nnnC` and `nnnL`/`nnnR` are never occupied at the same time;
  - **135** is an alternative to 134 and 136: never at the same time as either.
- **Not modelled:** the `types` lists and the free-text notes. These include adjacency downgrades (for example "an A388 here downgrades the stands next to it to Code D"), "tow in and out" stands, and "restricted" types.
- **Zones** are a documented rule (`airport.aip_zone`), not AIP data.
- **Tug counts, taxi times, tug speed and runways** are synthetic assumptions in `config.py`.
