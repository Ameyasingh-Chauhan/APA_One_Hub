# 02 — Design System

The portal should look like a confident, modern financial product: calm surfaces, one strong
accent, generous spacing, and motion used only to explain. Orange carries identity and action.
Blue carries information and system state. Everything else is neutral.

---

## 1. Colour

### Brand scale — APA Orange (primary)

```
--apa-50:  #FFF5EE
--apa-100: #FFE7D6
--apa-200: #FFCCAB
--apa-300: #FFA873
--apa-400: #FC8140
--apa-500: #F26522   ← primary
--apa-600: #DE4F11
--apa-700: #B83C0F
--apa-800: #933214
--apa-900: #782C14
```

### Accent — Signal Blue (information, system, links)

```
--blue-50:  #EFF6FF
--blue-100: #DBEAFE
--blue-300: #93C5FD
--blue-500: #2E7FD4
--blue-600: #1F63AC
--blue-800: #15406F
--blue-900: #0F2E52   ← deep navy, used for the dark side menu in light mode
```

### Neutrals

Use a slate-warm grey. `#0B0E13 #12161D #1B212B #2A323F #4A5668 #6B7889 #98A2B3 #C7CDD6 #E4E7EC #F2F4F7 #F9FAFB #FFFFFF`

### Semantic

| Token | Light | Dark | Used for |
|---|---|---|---|
| `--ok` | `#15803D` | `#4ADE80` | Approve, success, reconciled, active |
| `--danger` | `#C62828` | `#F87171` | Reject, failure, overdue, lapsed |
| `--warn` | `#B45309` | `#FBBF24` | Needs review, pending, SLA at risk |
| `--info` | `#1F63AC` | `#60A5FA` | In progress, informational |
| `--neutral-action` | surface + border | surface + border | **Modify** (white / outline) |

Confidence heatmap (used on extracted fields — the same three colours, nothing new):
`≥ 0.90` green tint · `0.70–0.89` amber tint · `< 0.70` red tint.

### Theme tokens

Define everything as CSS custom properties in `src/theme/tokens.css` on `:root`, override
under `[data-theme="dark"]`, and have Tailwind read them so `bg-surface`, `text-fg-muted`
etc. work in both themes with no conditional classes in components.

```css
:root {
  --bg:            #F7F8FA;   /* app background */
  --surface:       #FFFFFF;   /* cards, panels */
  --surface-2:     #F2F4F7;   /* subtle fills, table header, inputs */
  --surface-3:     #E4E7EC;   /* dividers on fills */
  --border:        #E4E7EC;
  --border-strong: #C7CDD6;
  --fg:            #12161D;   /* primary text — near black */
  --fg-muted:      #4A5668;   /* secondary text — grey */
  --fg-subtle:     #6B7889;   /* captions, meta */
  --primary:       #F26522;
  --primary-fg:    #FFFFFF;
  --primary-soft:  #FFF5EE;
  --menu-bg:       #0F2E52;   /* deep navy left menu */
  --menu-fg:       #C7D6E6;
  --menu-active:   #F26522;
  --ring:          #F26522;
  --shadow-sm: 0 1px 2px rgba(16,24,40,.06), 0 1px 3px rgba(16,24,40,.08);
  --shadow-md: 0 4px 8px -2px rgba(16,24,40,.08), 0 2px 4px -2px rgba(16,24,40,.06);
  --shadow-lg: 0 12px 24px -6px rgba(16,24,40,.12);
}

[data-theme="dark"] {
  --bg:            #0B0E13;
  --surface:       #12161D;
  --surface-2:     #1B212B;
  --surface-3:     #2A323F;
  --border:        #242C38;
  --border-strong: #38414F;
  --fg:            #ECEFF4;
  --fg-muted:      #A8B2C1;
  --fg-subtle:     #7E8899;
  --primary:       #FF7A3D;   /* lifted for contrast on dark */
  --primary-fg:    #1A0F07;
  --primary-soft:  #2A1810;
  --menu-bg:       #12161D;
  --menu-fg:       #A8B2C1;
  --menu-active:   #FF7A3D;
  --ring:          #FF7A3D;
  --shadow-sm: 0 1px 2px rgba(0,0,0,.5);
  --shadow-md: 0 4px 10px rgba(0,0,0,.55);
  --shadow-lg: 0 16px 32px rgba(0,0,0,.6);
}
```

**Rule:** no component may hardcode a hex value. Charts read their colours from a
`useChartTheme()` hook that pulls the computed custom properties, so charts re-theme too.

### Theme switching

- A sun/moon toggle in the header, far right.
- Three states cycled or offered in a small popover: **Light · Dark · System**. Persist to
  `localStorage` under `apa.theme`; respect `prefers-color-scheme` for System.
- The switch is animated: add `.theme-transition` to `<html>` for 320 ms, which applies
  `transition: background-color .32s ease, color .32s ease, border-color .32s ease` to
  everything, then remove the class. The icon itself does a 180° rotate + crossfade with
  anime.js. Charts re-render on theme change.
- **Set the theme before first paint** with a tiny inline script in `index.html` that reads
  `localStorage` and sets `data-theme`, so there is no white flash on a dark-mode reload.

---

## 2. Typography

- **Inter** from Google Fonts, weights 400 / 500 / 600 / 700. Fallback
  `-apple-system, Segoe UI, Roboto, sans-serif`.
- Numerals in tables, money and KPIs use `font-variant-numeric: tabular-nums`.
- Scale: `display 32/40 · h1 24/32 · h2 20/28 · h3 16/24 · body 14/20 · small 13/18 ·
  caption 12/16 · overline 11/16 uppercase, .06em tracking`.
- Page titles are h1 semibold; the subtitle beside them is `--fg-subtle` regular.
- Body copy never goes below 13px. Table headers are overline style.

---

## 3. Layout

- 8px spacing grid. Card padding 20–24px. Gap between cards 16–20px.
- Radii: inputs/buttons `8px`, cards `12px`, modals `16px`, pills `999px`.
- Content max width `1440px`, centred, with 24px page gutters.
- **App shell**: fixed left menu `248px` (collapsible to `72px` icon rail), fixed header `64px`,
  scrollable content.

### Header (64px, sticky)

Left to right:
1. **Logo mark + wordmark** — "APA **Insurance**" (the word *Insurance* in primary orange).
   Below it, in caption grey: `One Hub · Intermediary Portal`.
2. **Global search** — centred, max 520px. See §6.
3. Right cluster, in this order:
   - **Acting as** pill `Admin · Customer · Broker · Underwriter` — **admin login only**. Broker,
     underwriter and customer logins have no switch. Menu accent: violet for admin, blue for
     underwriter, orange for broker.
   - Notification bell with an unread count badge, opening a dropdown panel
   - **Date and time** — `Thu, 13 Nov 2026 · 14:32`, the clock ticking every second,
     seconds hidden, `--fg-subtle`, hidden below `lg`
   - **Theme toggle**
   - **User avatar** — initials in a primary-tinted circle; a menu with the name, role,
     organisation, Profile, About this demo, Reset demo (broker only), Sign out

### Left menu

- Background `--menu-bg`, 16px padding, the product name at the top and a phase label pinned
  to the bottom (`Phase 1 · Motor Private — ACMA Insurance General`).
- Each item: icon + label, 40px tall, 8px radius. Hover lifts the background 6%. The active
  item gets a solid `--menu-active` 3px left bar, a tinted background, and semibold text.
- Count badges (orange pill) on Submissions, Claims, Underwriter workbench.
- The active-item indicator **slides** between items with anime.js (240 ms, `easeOutCubic`).
- Collapse button at the bottom; collapsed shows icons with tooltips.

---

## 4. Components to build

Build these in `components/ui/` first; every page is assembled from them.

| Component | Notes |
|---|---|
| `Button` | variants `primary · secondary · ghost · danger · success · outline`; sizes `sm · md · lg`; `loading` shows an inline spinner and disables; icon slots both sides |
| `Card` | `title`, `subtitle`, `actions` slot, optional `footer`, `padded={false}` for tables |
| `Badge` / `StatusPill` | semantic colour from a single `statusToTone()` map so a status always looks the same everywhere |
| `Table` | sticky header, zebra off, row hover, selectable rows, right-aligned numeric columns, empty state, skeleton rows while loading |
| `Modal` | focus trap, Esc to close, backdrop blur 4px, scale-in 180 ms |
| `Drawer` | right slide-over, used for Modify and for case detail peeks |
| `Tabs`, `Stepper`, `Tooltip`, `Toast`, `Dropdown`, `Avatar`, `ProgressBar`, `Skeleton` | — |
| `FileDropzone` | drag-over highlight, per-file row with detected type, progress and status |
| `EmptyState` | icon, headline, one line of help, a primary action |
| `ConfidenceChip` | percentage + heatmap tint + tooltip explaining the band |
| `KpiCard` | label, big value, delta with arrow, sparkline, optional target |
| `Timeline` | vertical, for case activity and audit |
| `CopyRef` | reference number with a click-to-copy affordance |

**Toasts** sit bottom-right, stack to a maximum of three, auto-dismiss after 5 s (errors stay
until dismissed), and slide in from the right with a 6px overshoot.

---

## 5. Motion

Use **anime.js** for sequences and anything stateful; CSS transitions for simple hover and
colour changes. Centralise durations and easings in `src/lib/motion.ts`.

```ts
export const D = { fast: 150, base: 240, slow: 400, pipeline: 600 };
export const E = { out: 'easeOutCubic', inOut: 'easeInOutQuad', spring: 'spring(1, 80, 12, 0)' };
```

Rules:
1. **Entrances are cheap and once.** Page content fades up 8px over 240 ms with a 30 ms stagger
   across cards. Do not re-animate on every re-render — gate on mount.
2. **Numbers count up.** KPI values animate from 0 (or the previous value) over 600 ms with
   `anime({ round: 1 })`. Money counts up too, re-formatted each frame.
3. **Charts draw in** once: lines sweep left to right, bars grow from the baseline, donuts
   sweep clockwise. 600–800 ms. No looping.
4. **Processing is the hero.** See §7.
5. **Decisions are felt.** Approve: the button fills, a checkmark path draws (220 ms), the card
   gets a brief green ring, the stage node in the flow diagram flips to done and the connector
   to the next stage animates. Reject: a 4px horizontal shake (3 cycles, 300 ms) and a red ring.
6. **Respect `prefers-reduced-motion`.** Wrap every anime call in a helper that, when reduced
   motion is set, jumps straight to the final values. Pipelines still update their state — they
   just do not animate.
7. Never block input on an animation. Never animate `width`/`height`/`top`/`left`; use
   `transform` and `opacity`.

---

## 6. Global search ("search through fill")

A single search in the header that searches **everything**, with filters.

- Click or `⌘K` / `Ctrl+K` opens a command-palette overlay.
- Typing queries `GET /api/search?q=&types=` across cases, policies, claims, debit notes,
  customers, vehicle registrations and documents (debounced 250 ms).
- **Filter chips** above the results: `All · Cases · Policies · Claims · Payments · Documents ·
  People`. Clicking a chip narrows the search; chips show a per-type count.
- Results are grouped by type, each row showing the reference, the primary label, a status pill
  and a context line. `↑ ↓` move, `Enter` opens, `Esc` closes.
- Supports prefix filters typed inline: `case:`, `policy:`, `claim:`, `reg:`, `pin:`.
- Recent searches persist in `localStorage` and show when the query is empty, alongside
  three or four suggested quick actions.

---

## 7. Process visualisation

This is the most important visual in the demo. Build it once, reuse it for extraction,
validation, policy generation, core push, payment and claim assessment.

### `<ProcessRunner>`

Props: `requestId`, `title`, `steps[]` (id, label, description, systems[]), `variant`.
It subscribes to the SSE stream and renders:

**Layout (current build):** a hero with a progress ring and live counters, the stage row below, then per-document
lanes and a systems map with AutomationEdge at the centre. See `docs/12-PRODUCTS-AND-INTAKE.md` section 4.

**A. The pipeline** — a horizontal row of stage nodes (vertical on mobile) connected by lines. Each node carries an icon for what the step does.

Each node has four states:
- `pending` — hollow circle, `--border-strong`, muted label
- `running` — filled primary circle with a rotating conic-gradient ring, the label in `--fg`
  semibold, and a live detail line underneath (`Reading proposal_form_signed.pdf · page 2`)
- `done` — green circle with a drawn checkmark; the connector to the next node fills
  left-to-right over 300 ms as a travelling pulse
- `failed` — red circle with an `!`, the connector stops dead

The connector between nodes carries a small moving dot while the next node is running.

**B. The live log** — a monospace, auto-scrolling list of the `log` events, dimmed, max height
160px, collapsible. It makes the work feel real.

**C. The system strip** — small chips for each external system the run touches
(`Vertex AI`, `APAG Core`, `DMS`, `Payment Gateway`), each pulsing while `state: "calling"`
and settling to a ticked state when done. The AutomationEdge logo sits at the left of this
strip with the caption `Orchestrated by` — this is the integration story made visible.

**D. The result panel** — slides up when `complete` arrives, summarising what came out
(fields extracted, average confidence, documents produced, amount settled) with the primary
next action.

### Extraction pipeline steps

`upload → classify → ocr → extract → cross_check → validate → score`

While `extract` runs, show the per-document progress: a small card per file with its detected
type and a progress bar, exactly like the New submission screen.

### Policy generation pipeline steps

`assemble → rate → draft_wording (Vertex) → render_schedule → render_policy → render_certificate → render_debit_note → publish_dms`

### Claim assessment pipeline steps

`register → validate_policy → check_documents → assess → compute_settlement`

---

## 8. Charts

Recharts, themed from CSS variables. Keep the set small and purposeful.

| Chart | Where | Notes |
|---|---|---|
| KPI card with sparkline | Broker dashboard, Reports | 4 across |
| Line / area trend | Reports — submissions and turnaround over 12 weeks | single orange line, soft gradient fill |
| Stacked bar | Reports — submissions by status per week | orange, blue, grey, green |
| Donut | Reports — cover mix; Payments — settled vs outstanding | centre shows the total |
| Funnel | Reports — intake → extracted → underwriting → issued → paid | horizontal, orange gradient |
| Gauge / radial | SLA compliance | one radial bar, big number in the middle |
| Horizontal bar | Extraction accuracy by document type | — |

Rules: no 3-D, no drop shadows on data, no more than five series, grid lines at 8% opacity,
axis labels in `--fg-subtle`, always a themed tooltip, always an empty state. Every chart is
interactive: hover tooltips, click a segment to filter the table beneath it.

## 9. Flow diagrams (React Flow)

Two interactive diagrams, both using `@xyflow/react`:

1. **`<CaseFlowDiagram>`** — the eight HITL stages of the current case as nodes, left to right,
   with the current stage highlighted, completed stages green with a tick, and the pending ones
   muted. Clicking a completed node opens its audit entry (who decided, when, with what
   comment). Draggable and zoomable, with a `fitView` on mount. Shown on every case detail page
   and, in a compact read-only form, in the customer's tracker.

2. **`<SystemIntegrationMap>`** — the architecture, live. Three bands: *Portal* → *Automation &
   integration layer* (AutomationEdge logo here) → *Systems* (APAG Core, DMS, Vertex AI,
   Payment Gateway, Mail, SMS, DMVIC, KRA). Edges animate when a workflow touches that system.
   It has its own page under Reports & documents and a compact version on the dashboard.

---

## 10. Accessibility and quality bar

- Contrast ≥ 4.5:1 for text in **both** themes. Check `--primary` on white
  (`#F26522` on white is ~3.1:1 — so **never put small orange text on white**; orange is for
  fills, bars, icons and large type. Small text on an orange fill uses white).
- Every interactive element is keyboard reachable with a visible `--ring` focus style.
- Modals trap focus and return it on close. Icon-only buttons have `aria-label`.
- Tables have real `<th scope>`; status is never conveyed by colour alone — always a label too.
- Responsive from 360px up. Below `lg` the menu becomes a slide-over, pipelines go vertical,
  tables become stacked cards. The customer portal is designed mobile-first.
