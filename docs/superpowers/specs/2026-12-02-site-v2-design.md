# jobwatch website v2: Linear-style restyle

Date: 2026-12-02. Status: approved by the owner in conversation ("yes"). Supersedes the visual direction of
`2026-12-02-website-design.md` ("Atlas legend"); its data, behaviour and states stay.

## Why

The owner found the first site "old, outdated, dull colours, not premium". The reference is Linear: simple and
quiet, clean thin lines, brilliant subtle animation.

## Approaches

| | Approach | Trade-off |
|---|---|---|
| **A (chosen)** | Restyle in place: same React app, data and tests; new tokens, components and motion | Keeps every behaviour and test; the work is all look and feel |
| B | Rebuild on a UI kit (shadcn/Radix) | Faster polish on controls, but a second visual vocabulary to bend into Linear's, and more weight |
| C | Keep the Atlas design, raise contrast and colour | Cheapest; does not answer "outdated" |

## Decided

- **Dark by default** (near-black ground, Linear's site), a light theme from `prefers-color-scheme: light`.
- **Type:** Inter (Linear's face), tight headings, three grey text tiers, tabular numbers.
- **Lines, not boxes:** 1px hairlines at low contrast; no card shadows; rows are single lines.
- **One accent** plus one small dot colour per group (no violet).
- **Signature: a dotted world map** under the title. Dots of the groups switched on light up and fade as the
  filters change. Dot positions are generated once from Natural Earth and committed.
- **Filters are pills** with the group dot and a count; search and All/New sit on one line under them.
- **A role opens in a side panel** sliding in from the right (Linear's issue peek); the list stays put; full
  screen on phones. Panel: title, company, where, small map, summary or excerpt, evidence, posted, Apply.
- **Motion** (none on scroll): rows entering after a filter change slide in with a short stagger, counts tick to
  their new value, map dots cross-fade, the panel glides, buttons press. Everything rests under reduced motion.
- **Keyboard:** `/` focuses search, `j`/`k` or arrows move between roles, Enter opens, Esc closes.

## Unchanged

`jobs.json`, filtering, "new", stale/empty/error/loading states, link safety, How it works content, routing,
deployment.

## Left to the builder

Exact tokens and timings within the above; component split; how the dot grid is sampled.
