# Roles page rebuild: brief

Rebuild the jobwatch website's roles page so it feels like Linear's light-mode app: full width, the list first, calm
colours. A design critique (25/40) found that polishing the current page won't get there, because the layout is a
landing page wrapped around an app. The owner has already decided the direction below, so don't re-open it. Use the
impeccable skill (layout → colorize → adapt → distill → polish), reading its craft-floor reference before editing.

## Context

- Site: React 18 + Vite + TypeScript in `site/`. Main page `site/src/pages/Roles.tsx`. Also `site/src/App.tsx`,
  `site/src/components/*` (Filters, Toolbar, RoleList, RolePanel, GroupGlyph, Header, Notice), `site/src/styles.css`
  (all tokens), `site/src/map/DotMap.tsx`, `site/src/pages/HowItWorks.tsx`.
- Product context: `PRODUCT.md` at the repo root. Read it. Success means a visitor finds roles they can apply to from
  where they live within a minute. The owner visits daily.
- Branch: `site-v2`. No DESIGN.md exists. When you finish, write one that records the new system (impeccable `document`).
- Inter is the owner's deliberate choice. Keep it.
- Previous critique snapshot: `site/.impeccable/critique/2026-12-02T16-48-59Z__src-pages-roles-tsx.md`.

## Problems found (measured at 1512×861, line numbers as of commit 8c58c5a)

1. The first job row sits at y=630, so about 6 rows are visible. The space goes to the h1, the lede, a 249px world-map
   band, chips, the toolbar and a count sentence (`Roles.tsx:178-193`, `styles.css:94-101,146`).
2. Content is capped at 1040px by `--edge: max(var(--gutter), calc((100% - 1040px)/2))` (`styles.css:32`), leaving
   large empty sides.
3. Eye strain:
   - `#f7f8f8` text on a `#08090a` background (18.7:1) causes glare, made worse by a 54px weight-500 h1.
   - A dot map with all 2,431 dots lit shimmers.
   - A filled blue "New" tag on most rows.
   - Dark mode is forced, with no toggle.
4. 10 filter controls in 3 visual styles: chips, a segmented control and a toggle.
5. The role panel overlaps the list. A `.has-panel` class is set in `Roles.tsx:177,213` but has no CSS.
6. Location ("where"), the main fact, is hidden on rows below 900px. `styles.css:232` hides it visually, and the
   ≤720px rule at `:251` never undoes the clip. Rows show "Company ·" with nothing after it.
7. A selected row has two highlights (accent wash plus cursor ring, `styles.css:156,161`).
8. `styles.css:163-164` has a dangling selector list that styles `.row-glyph`, `.row-main` and `.row-date` by accident.
9. The error notice (`.notice-warn`, `styles.css:205`) is indented twice inside `.page`, and has no retry.
10. Dev bug: Vite serves `/jobs.json` as index.html with HTTP 200. The fallback in `site/src/roles.ts:61-62` only runs
    when `!res.ok`, so every dev load fails. Also fall back when the content-type isn't JSON or the parse fails.

## Decided direction

- **Layout:** a full-width app shell, max about 1440px, no hero.
  - **Sidebar:** about 220px on the left, listing the 6 remoteness groups with counts, Linear style. It replaces the
    chips. Search and the New and Broader toggles go in one quiet top bar or the sidebar, all in one control style.
  - **List:** dense 1px-divided rows, about 36–40px tall, with a column header row (title `minmax(0,1fr)`, company,
    where, date). It replaces the "N roles · new first…" sentence.
  - **Intro:** one 13px line above the list, e.g. "9,859 boards read · sorted by where you can work from", linking to
    How it works. Use the real count from the snapshot if it's available.
  - **Map:** move the world map to How it works. Remove it from the roles page.
  - **Panel:** opening a role pushes the list aside (`.page.has-panel` or a grid column) instead of covering it.
  - **Target:** first role row at y≤150 at 1440×900, about 18 rows visible.
- **Colour:**
  - Light by default: `#fbfbfc` background, `#1b1c1f` text, lower-contrast secondary greys, 1px borders at low alpha,
    one quiet accent used sparingly.
  - Dark theme behind a toggle in the header, saved in localStorage, first visit following the OS setting is fine:
    background `#0e0f11`, raised surface `#141518`, text `#e6e7e9`, text-2 `#a0a4ab`.
  - Keep WCAG AA in both themes. `site/src/contrast.test.ts` exists, so update it.
- **New:** show it as a 6px accent dot (or accent-coloured date), not a filled tag.
- **Responsive:**
  - ≤900px: the sidebar becomes a horizontally scrollable group bar.
  - Rows always show "where". At 721–900px, drop the date column instead.
  - Check 390px.
- Keep the ring glyphs, the evidence panel, the keyboard model (`/`, j/k, Enter, Esc), filters in the URL and
  localStorage, and reduced-motion support. Leave copy unchanged except the intro line. Ask before adding any new claim.

## Verify

- `cd site && npm test && npm run build` must pass. Update tests that assert the removed hero or map, but don't weaken
  the assertions about behaviour.
- Run `npx vite --port 5199` in the background and look at the page in a fresh browser tab:
  - Check 1440×900, 1920×1080 and 390×844, in both themes.
  - Check with the panel open and closed.
  - Measure the first row's y position.
  - Stop the server afterwards.
- Run the impeccable detector on the changed files. Then run `/impeccable critique` on `site/src/pages/Roles.tsx` and
  report the new score against 25/40.
- Commit on `site-v2` with a message like "Website: rebuild roles page as a full-width light app". Don't push.

Report back with before and after screenshots described in words, the first-row y values, the test and build output,
the new critique score, and anything you couldn't do.
