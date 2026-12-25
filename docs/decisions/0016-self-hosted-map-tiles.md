# 0016 — The street map is one file on our own storage

**Status:** **Accepted** by the product owner on 24 December 2026. Uploading a file needs a separate yes each time · **Date:** 2026-12-24 · **Decision:** D64 (the map library, accepted 2026-12-22)
**Spec:** `015-r2-scope`, US13

## Context

The branches page shows competitors' branches among ours on a street map. D64 chose MapLibre GL with streets from a file we host, so no other company learns which places our customers look at (V26). This record decides where the file lives, what it covers, and how it stays current.

The file is a cut of the free Protomaps build of OpenStreetMap. Sizes below were measured on the build of 24 December 2026 with `pmtiles extract --dry-run`, for the area 34.4–60.0° E, 12.0–32.6° N. That covers Saudi Arabia, the UAE, Kuwait, Qatar, Bahrain, Oman and Yemen, and parts of their neighbours.

| Detail | Size | What it shows |
|---|---|---|
| Zoom 13 | 346 MB | Main streets |
| Zoom 14 | 678 MB | Most streets |
| **Zoom 15** | **1.3 GB** | Every street. The map can zoom further in without more data |

## Options

Prices were read on 24 December 2026 from the providers' public pages and need confirming at purchase.

| | **A. Bunny Storage, Frankfurt** | **B. Supabase Storage** | **C. A paid map service** |
|---|---|---|---|
| New supplier | No. Bunny already hosts the app (ADR 0007) | No | Yes |
| Storage, 1.3 GB | About $0.02 a month; the account minimum is $1 | Inside the Pro plan's 100 GB | None |
| Delivery | $0.01 per GB in Europe; other regions cost more | Inside 250 GB a month, then $0.03 to $0.09 per GB | Per map view |
| File size limit | 130 GB | Free plan: 50 MB, so it needs Pro (A3) | None |
| Who sees which places are viewed | Our supplier only | Our supplier only | **The map company** |

## Decision

**Option A**, with these terms:

- **Place:** one Bunny storage zone in Frankfurt with a pull zone in front, on our own domain. The file holds public street data only, never customer data, so it can be read without signing in. Only our own web addresses are allowed to load it from a browser.
- **Area and detail:** the area above at zoom 15.
- **Updates:** every three months, and when a customer reports a missing street. `scripts/build_map_tiles.mjs` makes the file. Its name carries the date of the data, so a new file never replaces the one in use; the switch is the value of `NEXT_PUBLIC_MAP_TILES_URL`, and going back is the old value.
- **Credit:** "© OpenStreetMap" with a link, always visible on the map. The data licence (ODbL) requires it.
- **Cost:** about $1 a month at pilot size.

## The first file

Made and checked on 24 December 2026. Uploaded on 25 December 2026, with the product owner's approval, as `https://maps.littlecutespy.app/branches.pmtiles` (`../architecture/infrastructure.md` §4). That public name has no date, the one exception to the rule above; every later file gets a dated name.

| | |
|---|---|
| Name when made | `gulf-20261224.pmtiles` |
| Size | 1,348,245,508 bytes (1.3 GB) |
| SHA-256 | `3eb914bc39f7456db2b7448eed01bcdde360a49f1b9af563be3d9f143c7600be` |

## Consequences

- The web server reads the address when it runs, so changing it needs a restart, not a new build.
- Without the address, or when the file does not answer, the page still shows every branch in its place, on a plain background, and says the streets are missing. The list beside it is complete either way.
- The upload is a manual step until it is worth automating.
- Before the first upload, check that the pull zone answers byte-range requests and sends the headers a browser needs to read from another address. Without either, use option B.

## Rejected

- **Option B** is the fallback. It needs the Pro plan first, and street data would share a bandwidth allowance with the customers' pictures.
- **Option C** sends the viewed area to another company, which V26 forbids.
- **The files inside the web app:** 1.3 GB in every image we build.
