---
target: jobwatch Roles page
total_score: 26
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 3
target_identity: "file:/Users/martin.valny/jobwatch/site/src/pages/Roles.tsx"
target_fingerprint: "sha256:65b1a3755c90b9f81eff300e8560d03222684280c475fd464a9174e553c8d625"
target_path: /Users/martin.valny/jobwatch/site/src/pages/Roles.tsx
timestamp: 2026-12-02T16-25-22Z
slug: site-src-pages-roles-tsx
---
Method: dual-agent (A: design review · B: detector and CDP measurements)

Design Health 26/40 (Acceptable): H1 3, H2 2, H3 3, H4 2, H5 3, H6 2, H7 3, H8 3, H9 3, H10 2.

Specificity: mostly authored (ring-fill glyph across rows/chips/panel/logo, verdict-first panel, shareable state), generic first screen (54px headline + world map). Detector: Inter (recorded exception), empty chip 4.48:1 on raised bg; one left edge; 400/500 weights; no overflow.

Priority issues
1. [P1] Evidence promise vs data: 63/65 roles only "Listed as: <location>" (no model reading without API key). Fix: label the source; reword the lede until quotes exist; API key. /impeccable clarify
2. [P1] Hover hides company and region (flicker; invisible on touch). Fix: keep columns steady; evidence on a second line or in the panel. /impeccable layout
3. [P1] First screen is a landing page: 6 rows at 1440x900, map uniform while 93% US; panel open reflows and the row jumps ~87px. Fix: list as hero; map as density or strip; freeze the list column. /impeccable distill, layout
4. [P2] Map and chips filter by different rules (Europe stays lit via specific countries). /impeccable clarify
5. [P2] Motion seams: title glide only first time (two role-title names), no exit motion, tween on setTimeout. /impeccable animate

Minor: "Position Summary:" headers not trimmed; panel map sparse for small countries; mobile chip strip hides groups; no retry on load failure.
