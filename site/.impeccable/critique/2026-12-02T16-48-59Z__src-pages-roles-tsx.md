---
target: jobwatch roles page
total_score: 25
max_score: 40
na_heuristics: 
p0_count: 2
p1_count: 2
target_identity: "file:/Users/martin.valny/jobwatch/site/src/pages/Roles.tsx"
target_fingerprint: "sha256:512bd39ecb41b186d1cc5d531bd3a40caa926f68cb7a92f400c4bbe685c69a7a"
target_path: /Users/martin.valny/jobwatch/site/src/pages/Roles.tsx
timestamp: 2026-12-02T16-48-59Z
slug: src-pages-roles-tsx
---
# Critique: roles page (owner: "colours hurt, squashed, jobs under hero, not Linear-breezy")
Score 25/40. Method: dual-agent.

## Priority issues
- [P0] List below the fold: first row at y=630 of 861 (73%), ~6 rows visible. Stack: 64px pad + 56px h1 + 50px lede + 249px map band + chips + toolbar + count line (Roles.tsx:178-193, styles.css:94-101,146). Fix: remove .intro and .map-band from roles route (move map to How it works), one 13px context line, page padding-top 16-20px; target first row y<=150.
- [P0] Location hidden on mobile/721-900px: .row-where visually-hidden at <=900 (styles.css:232), <=720 rule only sets display:inline (:251). Fix: reset clip at <=720; drop date not where at 721-900.
- [P1] Squashed column: --edge caps content at 1040px (styles.css:32) = 69% of 1512, ~54% of 1920. Fix: full-width app shell (max ~1440), title minmax(0,1fr), optional 220px left filter rail with the 6 groups + counts; .page.has-panel padding-right so panel pushes list (class set, no CSS).
- [P1] Eye strain: #f7f8f8 on #08090a = 18.7:1 halation, 54px weight-500 h1, 2431 fully-lit dots shimmer, blue New tag on most rows, dark forced. Fix: ground #0e0f11, text #e6e7e9, text-2 #a0a4ab; New as 6px dot; theme toggle; consider light default (#fbfbfc / #1b1c1f).
- [P2] 10 filter controls in 3 visual languages (chips, segment, toggle). Fix: one filter row or sidebar; quiet same-style toggles; column header row instead of count sentence.

## Other
- Dev bug: /jobs.json returns index.html 200, roles.ts:61-62 fallback never fires -> "could not be loaded" on every dev load.
- styles.css:163-164 dangling selector list; double selection signal (wash + ring); error notice double-indent.
- Detector: CLI 0 findings; overlay only overused-font (Inter, already ignored by owner choice).
