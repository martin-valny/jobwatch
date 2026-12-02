---
name: jobwatch
description: A light, full-width list app for remote computational-biology roles, after Linear. Dark behind a toggle.
colors:
  ground: "#fbfbfc"
  raised: "#ffffff"
  text: "#1b1c1f"
  text-2: "#484c53"
  text-3: "#5c616a"
  text-4: "#697079"
  accent: "#3b62c9"
  ground-dark: "#0e0f11"
  raised-dark: "#141518"
  text-dark: "#e6e7e9"
  text-2-dark: "#a0a4ab"
  text-3-dark: "#8d929a"
  text-4-dark: "#81868e"
  accent-dark: "#7b9cff"
typography:
  body:
    fontFamily: "Inter, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
  row-title:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 500
  label:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 400
  page-title:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "34px"
    fontWeight: 500
    lineHeight: 1.1
    letterSpacing: "-0.026em"
rounded:
  sm: "4px"
  md: "6px"
spacing:
  gutter: "28px"
  row: "38px"
  bar: "48px"
  sidebar: "220px"
components:
  toggle:
    backgroundColor: "transparent"
    textColor: "{colors.text-3}"
    rounded: "{rounded.md}"
    height: "30px"
    padding: "0 11px"
  toggle-pressed:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.text}"
  button-primary:
    backgroundColor: "{colors.text}"
    textColor: "{colors.raised}"
    rounded: "{rounded.md}"
    height: "34px"
    padding: "0 14px"
---

# Design System: jobwatch

## Overview

**Creative North Star: "The Morning List"**

jobwatch is opened daily to scan what is new and where it can be worked from. The system is a quiet list app in the
manner of Linear's light mode: the list comes first, everything else steps back. There is no hero and no
illustration on the roles page. Inter is the owner's deliberate choice and stays.

Density is high and calm: 38px rows divided by 1px hairlines, secondary greys, one accent used for selection, focus
and the New dot. Colour never carries meaning alone; the ring glyphs (full, three quarters, half, quarter, dot,
dashed) say how widely a role is open.

**Key Characteristics:**
- Full-width app shell, max 1440px: sidebar, list, and the open role as a third column.
- Light by default; dark by a header toggle, saved, first visit follows the system.
- Hairline borders at low alpha instead of shadows or cards.
- One accent, rare.

## Colors

Cool near-neutral greys with one desaturated blue. Both themes hold WCAG AA for every text token on the ground,
raised surface and the accent-washed open row (`src/contrast.test.ts` checks this).

### Primary
- **Quiet Cobalt** (#3b62c9 light, #7b9cff dark): selection wash, focus ring, search focus, the New dot, links in
  notices. Never a fill for large areas.

### Neutral
- **Paper** (#fbfbfc) and **Dusk** (#0e0f11): the ground. **White** (#ffffff) and **Slate** (#141518): inputs and
  the role panel.
- **Ink** (#1b1c1f) and **Mist** (#e6e7e9): text. Not pure black or white, to avoid glare.
- text-2, text-3, text-4: secondary, tertiary and empty-state text, each ≥4.5:1 on the ground.

### Named Rules
**The One Accent Rule.** The accent marks what is selected, focused or new. If it fills more than a few percent of a
screen, something is wrong.

## Typography

**Font:** Inter (with system fallbacks), features cv11, ss01, ss03.

**Character:** neutral and tight; hierarchy comes from weight and grey, not size.

### Hierarchy
- **Page title** (500, 26–34px, 1.1): How it works only. The roles page's h1 is visually hidden.
- **Row title** (500, 14px): the role, the one dark-ink element in a row.
- **Body** (400, 14px, 1.5): rows, notices, panel text. Prose measure 64ch.
- **Label** (400, 12px): column headers, counts, dates, sidebar title. Numerals are tabular.

## Layout

An app grid: 220px sidebar, flexible list, and a 360–440px panel when a role is open, inside a 1440px cap with a
fluid gutter (16–28px). The 48px bar is sticky; the column header sticks under it. One 13px intro line sits above
the list. The first row sits at y≈146 at 1440×900.

Opening a role adds a third column; the list narrows and drops columns by container width: date under 640px, then
company under 500px. "Where" is never dropped.

Between 901 and 1100px with a role open, and at ≤900px always, the sidebar becomes a horizontally scrolling bar of groups and the date column goes. ≤720px rows become two
lines (title and date; company · where) and the panel becomes a full-screen modal sheet.

## Elevation & Depth

Flat. Depth is a 1px hairline and tonal difference (raised vs ground). The panel is separated from the list by a
left hairline, not a shadow. The bar is solid; no blur.

## Shapes

6px radius for controls and the search field, 4px for focus rings, keys and tags. The New marker is a 6px circle. Ring
glyphs are 14px outlined circles with a filled wedge.

## Components

### Sidebar group
- A 30px line: 16px ring glyph, name, count. Shown groups carry the press tint; hidden groups are dimmed to 55%; Shift- or Alt-click shows only that group; empty groups use text-4. When fewer than all six are shown, "N of 6 groups shown · Show all" appears under the list.

### Toggle (New, Broader matches, Try again)
- 30px, 6px radius, 1px strong hairline, text-3. Pressed: press tint and full-strength text. One control style for
  every filter outside the sidebar.

### Sort
- A select styled as a toggle: New first (default), Most open first, Company A–Z.

### Search
- 30px field on the raised surface; accent border and 3px wash on focus; a `/` key hint.

### Row
- Grid: glyph, title (1fr), company (text-3), where (full-strength text; its title attribute holds the deciding sentence), date. Tags hide below 760px of list width. Hover and keyboard cursor share one tint; the open row takes the
  accent wash. Keyboard focus is a 2px accent outline inside the row.

### Role panel
- Third grid column, sticky, full height. Verdict and its evidence first, then map, summary, facts, and the primary
  Apply button (Ink fill).

### Theme toggle
- Icon button in the bar showing the theme it will switch to.

## Do's and Don'ts

### Do:
- **Do** keep the first row within 150px of the top at desktop sizes.
- **Do** show "where" on every row at every width.
- **Do** keep text tokens at ≥4.5:1 in both themes and update `contrast.test.ts` with any token change.
- **Do** mark New with the 6px dot.

### Don't:
- **Don't** add a hero, a map or a lede to the roles page; the map lives on How it works.
- **Don't** use cards, shadows or blur for depth.
- **Don't** stack two highlights on one row (wash plus ring).
- **Don't** introduce a second control style for filters.
