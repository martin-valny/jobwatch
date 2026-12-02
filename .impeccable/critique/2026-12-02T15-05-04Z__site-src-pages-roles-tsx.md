---
target: jobwatch Roles page
total_score: 26
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 4
target_identity: "file:/Users/martin.valny/jobwatch/site/src/pages/Roles.tsx"
target_fingerprint: "sha256:dfed704369344b2a29f95473c1aeddf98431631d9af948329fb470ec5afa1c9c"
target_path: /Users/martin.valny/jobwatch/site/src/pages/Roles.tsx
timestamp: 2026-12-02T15-05-04Z
slug: site-src-pages-roles-tsx
---
Method: dual-agent (A: design review · B: detector and browser evidence)

Design Health 26/40 (Acceptable): H1 3, H2 3, H3 3, H4 2, H5 3, H6 2, H7 3, H8 2, H9 3, H10 2.

Design specificity: partly authored (map lighting the area a role covers; "every role shows the words that decide it"), mostly category-interchangeable Linear token copy (#08090a/#f7f8f8/#8a8f98, Inter, hairlines, round pills, / kbd, side panel, row stagger). Detector: overused-font (suppressed, Linear reference), 2 line-length + 1 straggler on How it works; overlay not run (no interactive browser).

Priority issues
1. [P1] Split hero buries the product: 3-line h1 + decorative map take ~55% of the fold; list starts at y≈517. Fix: one-line title and lede, filters and list near the top; map only as the filter itself (clickable band, lights shown roles). /impeccable layout, distill
2. [P1] Panel inverts the value: company boilerplate first, evidence last as a semicolon dump. Fix: verdict, evidence quote with highlighted deciding words, unboxed map, 2-line summary (strip ABOUT X), facts, Apply. /impeccable clarify, layout
3. [P1] Contradictory numbers: 65/All 65/New 65 vs 3 shown; Worldwide 0 lights the map; May internships tagged New. Fix: counts follow filters, map lights shown roles, dim empty groups, no all-New first visit. /impeccable harden, clarify
4. [P1] Six-hue rainbow, Europe blue = accent blue, colour-only group on phones. Fix: greyscale + one accent; ring-fill glyph per group with its label. /impeccable quieter, colorize
5. [P2] Craft: 600 headings (Linear ~500), 15px UI text (13–14), 46px rows (36–40), full-round 32px pills (24px radius 6), three left edges, one flat surface, per-row stagger on filter. /impeccable typeset, polish, animate

Persona red flags: Jordan (65 vs 3, "Specific countries", boilerplate first); Sam (faint keyboard ring, colour-only on phones); Casey (210px map before controls, pills clip the largest group, Apply below boilerplate).

Minor: truncated titles with panel open; 8,443 vs ~9,900 boards; native checkbox; generic globe mark; How it works lacks a worked example; stock shimmer skeleton.
