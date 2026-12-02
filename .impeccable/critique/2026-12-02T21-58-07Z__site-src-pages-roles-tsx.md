---
target: site/src/pages/Roles.tsx
total_score: 29
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 2
target_identity: "file:/Users/martin.valny/jobwatch/site/src/pages/Roles.tsx"
target_fingerprint: "sha256:4fb17b1b7323434af593219fae6bd5103cfea582d0b25a3cdb3a3afac3f1462d"
target_path: /Users/martin.valny/jobwatch/site/src/pages/Roles.tsx
timestamp: 2026-12-02T21-58-07Z
slug: site-src-pages-roles-tsx
---
Method: dual-agent (A: design review · B: detector + measurements)

Score 29/40 (Good, low end). Heuristics: 1:3 2:3 3:3 4:3 5:3 6:2 7:3 8:3 9:3 10:3.
Detector: 0 findings. All measured text >=4.5:1 in both themes (lowest 4.84 light, 5.24 dark).

Priority issues
1. [P1] Evidence (the deciding sentence) is one click away on every row; list can't be judged by scanning.
2. [P1] Selection/filter state too quiet: all six groups look "on", pressed = hover tint; no "N of 6 groups" cue or solo-group.
3. [P2] "Where" has the same weight as Company and Posted; 14px glyph is the only differentiator.
4. [P2] With panel open, titles truncate before company/date drop; map in panel is large and decorative.
5. [P3] Mobile: group bar shows ~2 chips with no scroll affordance, sheet bleeds through, 30px targets, "Updated" hidden.
