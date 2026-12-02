---
target: jobwatch Roles page
total_score: 27
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 2
target_identity: "file:/Users/martin.valny/jobwatch/site/src/pages/Roles.tsx"
target_fingerprint: "sha256:b47af5c3703a1b996d0d304a21f0ef5bb6a92788f1ddc9e0f2b8e5403d79315d"
target_path: /Users/martin.valny/jobwatch/site/src/pages/Roles.tsx
timestamp: 2026-12-02T15-15-55Z
slug: site-src-pages-roles-tsx
---
Method: dual-agent (A: design review · B: detector and browser evidence)

Design Health 27/40 (Acceptable): H1 3, H2 3, H3 3, H4 3, H5 3, H6 2, H7 3, H8 2, H9 3, H10 2.

Specificity: about half authored (ring-fill glyph system, map of where shown roles are, evidence block), half Linear skin (palette, Inter, chips, / kbd). Detector clean except overused-font (Inter, recorded exception); one left edge; contrast ≥5.1:1 both themes; weights 400/500.

Priority issues
1. [P1] Default groups (worldwide+europe) hide ~95% of roles from a cold visitor. Fix: all groups but Unclear on first visit, or ask once where they apply from; filters in the URL. /impeccable onboard
2. [P1] Evidence invisible in the list. Fix: deciding words in the row (second line or hover); quote the largest text in the panel. /impeccable layout, typeset
3. [P2] Flat type scale (34px h1), centred map off the left edge, date/board count three times. /impeccable typeset, layout
4. [P2] No motion continuity: filter cuts, no row→panel transition, map hover per dot. /impeccable animate
5. [P2] Map contradicts chips (lights US with only Europe on), no affordance, gone on phones. /impeccable clarify

Minor: empty chip opacity ~2.5:1; New 0 selectable; logo = Europe glyph; two-tone lede; panel map mostly dead dots.
