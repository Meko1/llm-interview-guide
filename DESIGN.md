---
name: LLMGuide
description: CERN-inspired Collider Event Display visual system for a full-stack LLM application engineering curriculum, runnable Python lab suite, and 295-page production reference handbook.
colors:
  signal-yellow: "#ffd23a"
  signal-yellow-fg: "#050b12"
  signal-yellow-soft: "rgba(255, 210, 58, 0.12)"
  track-cyan: "#35d0ff"
  track-cyan-soft: "rgba(53, 208, 255, 0.11)"
  energy-red: "#ff4d4d"
  ring-blue: "#3a5a7a"
  title-steel: "#5490c7"
  vacuum-ground: "#050b12"
  vacuum-alt: "#08101a"
  panel-surface: "#0b1420"
  panel-alt: "#0f1b2b"
  steel-hairline: "#223244"
  divider-hairline: "#1d2c3e"
  gutter-hairline: "#152130"
  ink-primary: "#eef4fa"
  ink-secondary: "#a7b3c2"
  ink-muted: "#7c93ad"
  status-online: "#22c55e"
  stage-l1-starter: "#3a5a7a"
  stage-l2-foundation: "#026c9e"
  stage-l3-advanced: "#a16207"
  stage-l4-mastery: "#dc2626"
  lab-ground: "#f4f7fa"
  lab-panel: "#ffffff"
  lab-panel-alt: "#ecf1f6"
  lab-soft: "#eaf0f6"
  lab-steel: "#c5d2e0"
  lab-steel-strong: "#8fa5bc"
  lab-divider: "#cbd6e2"
  lab-gutter: "#d6e0ea"
  lab-ring-blue: "#2d5d8c"
  lab-title-steel: "#1c5b93"
  lab-brand: "#0f5288"
  lab-brand-deep: "#0b416c"
  lab-yellow: "#b45309"
  lab-yellow-fg: "#ffffff"
  lab-yellow-soft: "rgba(180, 83, 9, 0.1)"
  lab-cyan: "#0277a8"
  lab-cyan-soft: "rgba(2, 119, 168, 0.1)"
  lab-red: "#dc2626"
  lab-ink-primary: "#0b1623"
  lab-ink-secondary: "#3d5269"
  lab-ink-muted: "#52677d"
typography:
  display:
    fontFamily: "'Manrope', 'HarmonyOS Sans SC', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', system-ui, sans-serif"
    fontSize: "clamp(2.35rem, 4.1vw, 3.65rem)"
    fontWeight: 800
    lineHeight: 1.08
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "'Manrope', 'HarmonyOS Sans SC', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', system-ui, sans-serif"
    fontSize: "2.05rem"
    fontWeight: 800
    lineHeight: 1.24
    letterSpacing: "-0.025em"
  section:
    fontFamily: "'Manrope', 'HarmonyOS Sans SC', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', system-ui, sans-serif"
    fontSize: "clamp(1.45rem, 2.2vw, 1.95rem)"
    fontWeight: 800
    lineHeight: 1.2
    letterSpacing: "-0.02em"
  title:
    fontFamily: "'Manrope', 'HarmonyOS Sans SC', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', system-ui, sans-serif"
    fontSize: "1.08rem"
    fontWeight: 750
    lineHeight: 1.35
    letterSpacing: "-0.018em"
  tech-kpi:
    fontFamily: "'Orbitron', 'Manrope', 'HarmonyOS Sans SC', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', system-ui, sans-serif"
    fontSize: "1.18rem"
    fontWeight: 800
    lineHeight: 1.2
    letterSpacing: "0.04em"
    fontFeature: "tnum"
  body:
    fontFamily: "'HarmonyOS Sans SC', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', system-ui, -apple-system, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.78
    letterSpacing: "normal"
  label:
    fontFamily: "'HarmonyOS Sans SC', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', system-ui, -apple-system, sans-serif"
    fontSize: "0.78rem"
    fontWeight: 700
    lineHeight: 1.4
    letterSpacing: "0.03em"
    fontFeature: "tnum"
  mono:
    fontFamily: "'JetBrains Mono', 'Cascadia Code', ui-monospace, SFMono-Regular, Menlo, Consolas, 'HarmonyOS Sans SC', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', monospace"
    fontSize: "0.76rem"
    fontWeight: 700
    lineHeight: 1.45
    letterSpacing: "normal"
    fontFeature: "tnum"
rounded:
  micro: "2px"
  chip: "3px"
  panel: "4px"
  dot: "999px"
spacing:
  xs: "8px"
  sm: "12px"
  md: "16px"
  lg: "24px"
  xl: "36px"
  section: "56px"
  container-x: "32px"
  container-x-mobile: "18px"
components:
  button-primary:
    backgroundColor: "{colors.signal-yellow-soft}"
    textColor: "{colors.signal-yellow}"
    typography: "{typography.label}"
    rounded: "{rounded.panel}"
    padding: "0 20px"
    height: "44px"
  button-primary-hover:
    backgroundColor: "{colors.signal-yellow}"
    textColor: "{colors.signal-yellow-fg}"
    rounded: "{rounded.panel}"
    padding: "0 20px"
    height: "44px"
  button-secondary:
    backgroundColor: "{colors.panel-surface}"
    textColor: "{colors.ink-primary}"
    typography: "{typography.label}"
    rounded: "{rounded.panel}"
    padding: "0 20px"
    height: "44px"
  button-secondary-hover:
    backgroundColor: "{colors.panel-alt}"
    textColor: "{colors.track-cyan}"
    rounded: "{rounded.panel}"
    padding: "0 20px"
    height: "44px"
  panel-instrument:
    backgroundColor: "{colors.panel-surface}"
    textColor: "{colors.ink-primary}"
    rounded: "{rounded.panel}"
    padding: "24px"
  tab-stage:
    backgroundColor: "{colors.panel-surface}"
    textColor: "{colors.ink-secondary}"
    padding: "14px 16px"
  tab-stage-active:
    backgroundColor: "{colors.panel-alt}"
    textColor: "{colors.ink-primary}"
    padding: "14px 16px"
  chip-filter:
    backgroundColor: "{colors.vacuum-ground}"
    textColor: "{colors.ink-secondary}"
    typography: "{typography.label}"
    rounded: "{rounded.panel}"
    padding: "5px 10px"
  chip-filter-active:
    backgroundColor: "{colors.signal-yellow-soft}"
    textColor: "{colors.signal-yellow}"
    typography: "{typography.label}"
    rounded: "{rounded.panel}"
    padding: "5px 10px"
  input-control:
    backgroundColor: "{colors.vacuum-ground}"
    textColor: "{colors.ink-primary}"
    typography: "{typography.mono}"
    rounded: "{rounded.panel}"
    padding: "7px 10px"
  pill-stage:
    backgroundColor: "{colors.stage-l1-starter}"
    textColor: "{colors.lab-panel}"
    typography: "{typography.label}"
    rounded: "{rounded.chip}"
    padding: "3px 9px"
  nav-bar:
    backgroundColor: "{colors.vacuum-ground}"
    textColor: "{colors.ink-primary}"
    height: "64px"
---

# Design System: LLMGuide

## Overview

**Creative North Star: "The Collider Event Display"**

LLMGuide adopts the visual language of a CERN concentric particle-detector event display (seed `5a8679d3`, `scientific-notation-particle-detector-event-display`) engineered for VitePress 1.6.4 static documentation. The system defaults to a deep vacuum obsidian canvas (`#050b12`, configured via `appearance: 'dark'` in `docs/.vitepress/config.mts`) paired with an opt-in Daylight Laboratory Blueprint light theme (`#f4f7fa`) so engineers can move seamlessly between high-density telemetry exploration on the homepage and calm long-form study across 295 technical documentation pages.

Structure replaces ornament throughout the interface. Every region sits on a single rectilinear plane bounded by crisp `1px` detector-steel hairlines (`#223244` dark / `#c5d2e0` light) and a restrained single-step surface lift (`#050b12` -> `#0b1420`). All measurement geometry—concentric silicon/calorimeter shells, radial sector spokes, vernier ticks, magnetic-field shower curls, and segmented energy wedges—lives exclusively inside the live interactive `ColliderStage` SVG rather than bleeding across page backgrounds as decorative grid wallpapers.

The system explicitly rejects stock VitePress hero cards, drop-shadow elevation, gradient display typography, thick colored side bars (`>1px`), nested bordered mini-cards, decorative eyebrows/kickers above headings, emoji chrome, and tiled background grids.

**Key Characteristics:**
- Dark Vacuum default (`#050b12`) with Daylight Laboratory Blueprint light adaptation (`#f4f7fa`), calibrated to WCAG AA contrast across both surfaces.
- Tri-signal scientific color coding: Signal Yellow (`#ffd23a`) for active state and primary actions, Track Cyan (`#35d0ff`) for high-momentum links and telemetry, and Energy Red (`#ff4d4d`) for calorimeter density and overflow warnings.
- Self-hosted display and technical typography (`Orbitron` 700/800 + `Manrope` 700–850) paired with an explicit Simplified Chinese sans fallback chain that prevents Windows `NSimSun` monospace-CJK serif degradation.
- Declarative, data-driven visual geometry: concentric rings, calorimeter energy stacks, stage pills, and mounted ledgers derive dynamically from `docs/learn/curriculum.json` and Frontmatter metadata without hardcoding stage count.
- Strict rectilinear `4px` / `1px` steel-hairline grammar with GPU-only `transform` and `opacity` motion and full `prefers-reduced-motion` compliance.

## Colors

The palette pairs matte vacuum obsidian surfaces and cool detector steel with three high-contrast particle-track signal colors, mirrored by an optical-blueprint daylight palette when the user toggles light mode.

### Primary
- **Signal Yellow** (`#ffd23a`, `--cd-yellow`, `--vp-c-brand-2`; light `#b45309`): Reserved for primary CTA borders and hover fills, active stage rings, active particle tracks, active nav/sidebar/outline indicators, reading progress fill, focus-visible rings, text selection, range slider accents, open `<details>` frames, and active tab underlines. Text over solid Signal Yellow uses **Vacuum Ink** (`#050b12`, `--cd-yellow-fg`; light `#ffffff`). Resting control fills use **Signal Yellow Soft** (`rgba(255, 210, 58, 0.12)`, `--cd-yellow-soft`; light `rgba(180, 83, 9, 0.1)`).

### Secondary
- **Track Cyan** (`#35d0ff`, `--cd-cyan`, `--vp-c-brand-1`; light `#0277a8`, `--vp-c-brand-2`, paired with Lab Brand `#0f5288` / `#0b416c`): Used for high-momentum muon rays (interview and lab tracks), documentation hyperlinks, inline code text, telemetry right-hand readouts, active engineer role borders, and healthy KPI metrics. Translucent tint **Track Cyan Soft** (`rgba(53, 208, 255, 0.11)`, `--cd-cyan-soft`; light `rgba(2, 119, 168, 0.1)`) fills inline code spans, table row hovers, active role buttons, and directory role tags.

### Tertiary
- **Energy Red** (`#ff4d4d`, `--cd-red`; light `#dc2626`): Used for segmented outer calorimeter wedges in `ColliderStage.vue`, overflow stack borders, danger custom-block outlines, and threshold-breach KPI states (`is-warn`).

### Stage Accents (WCAG AA on `#ffffff` Pill Ink)
Defined canonically in `docs/learn/curriculum.json` and mirrored as fallback constants in `docs/.vitepress/theme/components/StageHeader.vue`, calibrated to pass WCAG AA contrast against white `#ffffff` text inside `.lg-pill` stage badges:
- **L1 Starter Steel** (`#3a5a7a`, contrast 7.19:1 on `#ffffff`, soft `rgba(58, 90, 122, 0.16)`): Stage L1 pills, detector shell rings (`--cd-ring-blue`), and strong borders (`--cd-steel-strong`).
- **L2 Foundation Cerulean** (`#026c9e`, contrast 5.77:1 on `#ffffff`, soft `rgba(53, 208, 255, 0.14)`): Stage L2 pills.
- **L3 Advanced Ochre** (`#a16207`, contrast 4.93:1 on `#ffffff`, soft `rgba(255, 210, 58, 0.16)`): Stage L3 pills.
- **L4 Mastery Crimson** (`#dc2626`, contrast 4.83:1 on `#ffffff`, soft `rgba(255, 77, 77, 0.15)`): Stage L4 pills.

### Neutral
- **Vacuum Ground** (`#050b12`, `--cd-vacuum`, `--vp-c-bg`; light `#f4f7fa`): Page canvas, top navigation bar, documentation sidebar, and recessed instrument wells (mini radar, filter chips, calculator inputs, KPI cells, lightbox stage).
- **Vacuum Alternate** (`#08101a`, `--vp-c-bg-alt`; light `#ecf1f6`): Alternate subtle structural background.
- **Instrument Panel** (`#0b1420`, `--cd-panel`, `--vp-c-bg-elv`, `--vp-c-bg-soft`; light `#ffffff`): Primary container fill for Active Event Inspector, curriculum and role consoles, interactive calculators, stage headers, checklists, custom blocks, even table rows, and lightbox cards.
- **Panel Hover / Header Surface** (`#0f1b2b`, `--cd-panel-alt`; light `#ecf1f6`): Hover washes on ledger rows and secondary buttons, table header fills, and `<details>` summary bars.
- **Detector Steel Hairline** (`#223244`, `--cd-steel`; light `#c5d2e0`, VitePress `--vp-c-divider: #cbd6e2`, `--vp-c-gutter: #d6e0ea`; dark `--vp-c-divider: #1d2c3e`, `--vp-c-gutter: #152130`): Standard `1px` structural hairline separating all bands, panels, rows, tables, and code frames.
- **Steel Strong & Title Steel** (`#3a5a7a`, `--cd-steel-strong` / `--cd-ring-blue`; light `#8fa5bc` / `#2d5d8c`; and `#5490c7`, `--cd-title-steel`, `--vp-c-brand-3`; light `#1c5b93`): Secondary button outlines, column header rules, structural detector circles, and the second line of the dual-tone hero display headline.
- **Ink Ramp**: **Primary Ink** (`#eef4fa`, `--cd-text-1`; light `#0b1623`) for headings, body copy, and KPI figures; **Secondary Ink** (`#a7b3c2`, `--cd-text-2`; light `#3d5269`) for lead copy, summaries, inactive tabs, and blockquotes; **Muted Telemetry Ink** (`#7c93ad`, `--cd-text-3`; light `#52677d`) for reading times, counts, hints, and SVG callout subtitles.
- **Operational Status Green** (`#22c55e`): Used exclusively on the 6px live telemetry dot in the inspector mini-radar and the RAG evidence segment inside the calculator stacked budget bar.

### Named Rules
**The Signal Scarcity Rule.** Signal Yellow (`#ffd23a` / `#b45309`) marks only the single active state, primary call to action, or keyboard focus ring on screen. Inactive controls stay strictly in Detector Steel and Neutral Ink so signal luminance retains immediate scanning priority.

**The Dual-Surface Token Rule.** Every UI component binds exclusively to `--cd-*` and `--vp-c-*` semantic custom properties so toggling between Dark Vacuum (`#050b12`) and Daylight Lab Blueprint (`#f4f7fa`) preserves WCAG AA legibility without per-component overrides.

## Typography

**Display Font:** `Manrope` (self-hosted `docs/public/fonts/manrope-bold.ttf`, SIL OFL, weights `700`–`850`, `font-display: swap`) with `'HarmonyOS Sans SC', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', system-ui, sans-serif` (`--lg-font-display`).
**Tech / Telemetry Font:** `Orbitron` (self-hosted `docs/public/fonts/orbitron-latin-700.woff2` and `orbitron-latin-800.woff2`, weights `700` and `800`, `font-display: swap`) chained into `Manrope` and the CJK sans stack (`--lg-font-tech`).
**Body Font:** `'HarmonyOS Sans SC', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', system-ui, -apple-system, sans-serif` (`--vp-font-family-base`).
**Mono Font:** `'JetBrains Mono', 'Cascadia Code', ui-monospace, SFMono-Regular, Menlo, Consolas, 'HarmonyOS Sans SC', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', monospace` (`--vp-font-family-mono`).

**Character:** Geometric, wide-aperture technical display lettering paired with clean Simplified Chinese sans-serif prose and strictly aligned tabular numerals. `Orbitron` lends laboratory instrument precision exclusively to short Latin/numeric identifiers (wordmark, Event IDs, stage codes, step indices, KPI numbers) while `Manrope` and CJK sans anchor extended Chinese readability.

### Hierarchy
- **Display** (`800`, `clamp(2.35rem, 4.1vw, 3.65rem)`, line-height `1.08`, tracking `-0.025em`, `text-wrap: balance`): Homepage hero `<h1>` only, split into stacked two-line dual-tone blocks (`--cd-text-1` over `--cd-title-steel`).
- **Headline — Doc H1** (`800`, `2.05rem`, line-height `1.24`, tracking `-0.025em`, `text-wrap: balance`): Primary title across all 295 inner documentation pages.
- **Section Heading — H2** (`800` homepage `clamp(1.45rem, 2.2vw, 1.95rem)`, line-height `1.2`, tracking `-0.02em`; inner doc H2 `760`, tracking `-0.018em`, `margin-top: 2.65rem`, `padding-top: 1.35rem`, `1px` steel top rule): Major homepage folds and inner article chapters; interview follow-up sections (`h2[id^='高频追问']`) switch the top rule to dashed `--cd-steel-strong`.
- **Title — Console / Card H3** (`750`–`760`, `0.94rem`–`1.2rem`): Sub-panel headers inside the curriculum console (`1.08rem`), engineer role console (`1.2rem`), checklist (`0.96rem`), and full-site index column heads (`0.94rem`).
- **Tech Wordmark & KPI** (`Orbitron` `700`–`800`, `tabular-nums`): Navbar title (`800`, `letter-spacing: 0.04em`), calculator KPI readouts (`1.18rem`, `800`), Active Event ID / stage rail codes / step indices (`0.76rem`–`0.78rem`, `700`–`800`), and SVG beam-pipe marker (`9px`, `700`, `letter-spacing: 0.08em`).
- **Body** (`400`, `1rem` base, line-height `1.78`, `text-wrap: pretty`; hero lead `0.98rem`, line-height `1.72`, `max-width: 50ch`; section descriptions `0.92rem`, `max-width: 68ch`): All instructional prose, chapter goals, and engineering explanations.
- **Label & Telemetry** (`600`–`700`, `0.71rem`–`0.82rem`, `tabular-nums`): Metadata strips, filter controls, stage pills, table headers (`0.84rem`), and ledger metrics. Pure ASCII/numeric indices (`01`, `10 题`, `295 DOCS`, calculator numeric fields) use `--vp-font-family-mono` (`0.69rem`–`0.84rem`).

### Named Rules
**The Zero-NSimSun CJK Fallback Rule.** `--vp-font-family-mono` always places explicit Simplified Chinese sans-serif families (`'HarmonyOS Sans SC', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei'`) immediately before generic `monospace` so Windows never falls back to `NSimSun` serif glyphs inside code blocks. Mixed Chinese/numeric telemetry labels (inspector bars, filter chips, stage tags, SVG callouts) bind to `--vp-font-family-base` with `font-variant-numeric: tabular-nums` instead of `--vp-font-family-mono`.

**The Tabular Instrument Rule.** Every counter, reading time, chapter index, KPI figure, and markdown table cell applies `font-variant-numeric: tabular-nums` so interactive stage switches and calculator slider updates never cause horizontal layout jitter.

**The No-Eyebrow Rule.** Headings stand directly at the top of their band or panel without uppercase kicker lines above them. Contextual metadata (such as role cycle duration `.cd-rc-meta`) renders strictly below the heading, never above it.

## Layout

The homepage replaces stock VitePress `VPHome` (`layout: page` in `docs/index.md` mounting `<ColliderHome />`) with five full-bleed horizontal bands bounded by `1px solid var(--cd-steel)` hairlines inside a `1360px` centered container (`32px` horizontal padding desktop, `18px` at `<=768px`). Inner documentation pages inherit VitePress's three-column reading shell (left sidebar, central `68ch`-rhythm `.vp-doc` column, right on-page outline) restyled into the same vacuum/steel hairline contract.

### Spatial Rhythm & Grids
- **Viewport 1 — Opening Asymmetric Split**: `.cd-hero-band` spans `min-height: calc(100dvh - var(--vp-nav-height, 64px))` with `36px` top and `44px` bottom padding. `.cd-hero-grid` divides into `minmax(0, 0.96fr) minmax(0, 1.24fr)` (~44% / 56% asymmetric split, `36px` gap): left column holds the dual-tone display title, 50ch lead paragraph, two rectilinear CTAs, and the live Active Event Inspector (`112px minmax(0, 1fr)` internal split); right column holds the interactive `ColliderStage` detector.
- **Folds 2–5 — Hairline Section Cadence**: Each band uses `56px 0` vertical padding (`72px` bottom on the final borderless-bottom index band) and a flex-wrap header (`.cd-sec-head`, `margin-bottom: 28px`) pairing title/description on the left with compact telemetry readouts or signal action links on the right.
- **Split Consoles & Hairline Ledgers**: The curriculum console pairs a dynamic `repeat(auto-fit, minmax(180px, 1fr))` stage rail above a `1fr / 1.15fr` two-pane frame (`24px` pane padding, `1px` center divider); the mounted document list and `StageMountedDirectory` arrange links in 2-column horizontal-hairline rows (`column-gap: 18px` homepage, `24px` directory); the role console splits `1fr / 1.2fr`; the Fold 5 Full-Site Index Ledger runs a 4-column (`repeat(4, minmax(0, 1fr))`, `28px` gap) side-borderless table.

### Responsive Behavior & Mobile Telemetry Handoff
- **`<=1120px`**: Hero split, curriculum console, and role console collapse to single-column (`1fr`), converting vertical panel dividers to `1px` horizontal top hairlines; the 4-column index ledger steps down to 2 columns.
- **`768px`–`1080px`**: Top navbar menu links compress to `padding: 0 7px` and `font-size: 13px` to prevent line wrapping across all navigation groups.
- **`<=768px` (Mobile HTML Telemetry Handoff)**: Container horizontal padding tightens to `18px`; inner documentation tables switch to horizontally scrollable blocks (`display: block; overflow-x: auto`). Inside `ColliderStage.vue`, `.cd-callouts-desktop` hides (`display: none`) so SVG labels never shrink to illegible sub-6px glyphs; `.cd-stage-svg` zooms to `width: 132%` with `margin-left: -2%` inside an `overflow: hidden` stage wrapper so the circular detector fills mobile width; `.cd-ring-tag` enlarges from `11.5px` to `13.5px`; and `.cd-mobile-telemetry` mounts directly below the SVG as full-width HTML button rows (`10px auto minmax(0, 1fr)`, `0.86rem` titles, `0.78rem` right-aligned tabular metadata).
- **`<=720px`**: `StageMountedDirectory` collapses from 2 columns to `1fr`.
- **`<=680px`**: Active Event Inspector stacks its mini-radar into a horizontal top bar (`48x48` SVG); the stage rail shifts to a 2-column grid; mounted document lists and the full-site index ledger collapse to `1fr`.

### Motion Grammar
Motion uses `--cd-ease: cubic-bezier(0.22, 1, 0.36, 1)` and restricts continuous or interactive movement to GPU-composited `transform` and `opacity`:
- Detector pointer parallax: outer frame `translate(tiltX * 0.35px, tiltY * 0.35px)`, active signal layer `0.75` factor (`0.28s var(--cd-ease)`, `+-2.5px` max deflection).
- Active stage ring orbit: dashed ring (`r + 5`) rotates via `@keyframes cd-orbit-spin` (`28s linear infinite` around `transform-origin: 304px 296px`).
- Tactile press and progress feedback: `transform: scale(0.985)` (`0.12s`) on buttons/tabs/filters; `transform: scaleX(...)` (`transform-origin: left center`) on the 2px fixed reading bar and checklist progress bar; `transform: translateY(-1px)` on diagram hover; `opacity 0.12s ease` on lightbox transitions.
- `@media (prefers-reduced-motion: reduce)` disables smooth scroll, halts `cd-orbit-spin`, and removes transitions on parallax layers, ring groups, and primary/secondary buttons.

## Elevation & Depth

This system uses **zero drop shadows** (`box-shadow` is absent across `docs/.vitepress/theme/custom.css`). Depth is communicated exclusively through two restrained mechanisms:

1. **Single-Step Tonal Layering**: Vacuum ground (`#050b12` / `#f4f7fa`) -> Instrument Panel (`#0b1420` / `#ffffff`) -> Panel Hover / Header Surface (`#0f1b2b` / `#ecf1f6`). Recessed controls inside a panel (mini-radar well, filter buttons, KPI tiles, inputs, prereq links) step back down to Vacuum Ground so nested elements read as milled instrument cutouts rather than stacked cards.
2. **1px Steel Hairline Framing**: Every bounded surface carries a crisp `1px solid var(--cd-steel)` edge (`#223244` dark / `#c5d2e0` light), shifting to `var(--cd-steel-strong)`, `var(--cd-cyan)`, or `var(--cd-yellow)` only to signify structural emphasis or active focus.
3. **Opaque Modal Plane**: `DiagramLightbox` isolates zoomed architecture SVGs behind a `rgba(3, 7, 12, 0.94)` backdrop (`z-index: 200`) with a 100% opaque card surface (`#0b1420` dark / `#ffffff` light) and zero glassmorphism bleed-through.

### Named Rules
**The Flat-Hairline Elevation Rule.** Surfaces never cast drop shadows, ambient glows, or multi-stop gradients to simulate lift. Depth comes strictly from `1px` steel borders and a single tonal step between vacuum ground and instrument panel.

**The Zero-Nested-Card Rule.** Lists mounted inside a bordered panel (Active Event Inspector rows, homepage mounted docs, `StageMountedDirectory` grids, role steps, checklists) use side-borderless horizontal hairlines (`border-bottom: 1px solid var(--cd-steel)`) and transparent backgrounds rather than 4-sided mini-cards inside cards.

## Shapes

Form language is strictly rectilinear and instrument-machined:
- **Primary Rectilinear Radius (`4px`, `--cd-radius`)**: Applied uniformly to buttons, Active Event Inspector, curriculum and role consoles, calculator frames and inputs, stage header, checklists, custom blocks, tables, code blocks, KaTeX display boxes, diagram gallery frames, `<details>` accordions, and the lightbox card.
- **Compact Chip / Inline Code Radius (`3px`)**: Applied to inline `<code>` spans, stage pills (`.lg-pill`), role/meta/lab/prereq chips, and directory tags.
- **Micro Instrument Bar Radius (`2px`)**: Applied to scrollbar thumbs, stacked token budget bar, and checklist progress tracks.
- **Flush Ledger Geometry (`0px`)**: Applied to borderless-side horizontal-hairline rows (`.cd-mounted-row`) and lightened horizontal-hairline documentation blockquotes (`.vp-doc blockquote`).
- **Circular Micro-Indicators (`999px`)**: Restricted exclusively to `6px`–`7px` live status, role-tab, and mobile-telemetry dots. Circular geometry above `7px` appears only inside the scientific SVG detector emblem (`docs/public/logo.svg`, concentric rings on `60x60` `#050b12` badge) and `ColliderStage.vue`.

### Named Rules
**The Rectilinear Instrument Rule.** UI containers never exceed `4px` corner radius (`12px`–`16px` puffy cards are banned), and decorative thick left accent bars (`border-left > 1px`) are banned on blockquotes, custom blocks, and collapsible accordions.

## Components

Every component feels like a calibrated laboratory readout: rectilinear, hairline-framed, immediately scannable, and responsive without decorative clutter.

### Buttons
Rectilinear tactical triggers with `1px` outlines, `4px` radius (`--cd-radius`), `44px` minimum height (`38px` compact `.cd-btn-sm`), `0 20px` horizontal padding (`0 15px` compact), `0.9rem` (`0.84rem` compact) bold `700` text, and `16x16` geometric inline SVG icons.
- **Primary (`.cd-btn-primary`)**: `1px solid var(--cd-yellow)` border, `--cd-yellow-soft` resting fill, `--cd-yellow` ink; fills solid `--cd-yellow` with `--cd-yellow-fg` ink on hover.
- **Secondary (`.cd-btn-secondary`)**: `1px solid var(--cd-steel-strong)` border, `--cd-panel` fill, `--cd-text-1` ink; shifts border and ink to `--cd-cyan` over `--cd-panel-alt` on hover.
- **Active / Focus**: `transform: scale(0.985)` on `:active`; global `2px solid var(--cd-yellow)` with `2px` offset on `:focus-visible`.

### Navigation & Reading Shell
- **Top Bar (`.VPNavBar`)**: Vacuum ground (`--cd-vacuum`), `1px solid var(--cd-steel)` bottom rule, `Orbitron` `800` wordmark paired with `docs/public/logo.svg` concentric collider emblem, single-line menu links, and `--cd-yellow` active link highlight.
- **Reading Progress Bar (`ReadingProgress.vue`)**: Fixed `2px` full-width rail pinned to `top: var(--vp-nav-height)` (`z-index: 40`), driven by `requestAnimationFrame` scroll progress via GPU `transform: scaleX(...)` in `--cd-yellow`.
- **Sidebar & Aside Outline**: Vacuum ground sidebar with `1px` steel right rule; active sidebar link and right-hand outline marker highlight in `--cd-yellow`.

### Chips, Filters & Stage Tabs
- **Stage Selector Rail (`.cd-stage-rail`)**: Segmented full-width tablist (`role="tablist"`) capped cleanly to the curriculum console top (`4px 4px 0 0`), `1px` vertical dividers, `Orbitron` stage code (`--cd-yellow`), bold Chinese stage name, monospace count, and `2px` bottom `--cd-yellow` indicator when active.
- **Filter & Preset Chips (`.cd-filter-btn`, `.lg-preset-btn`, `.lg-dir-filters button`)**: Recessed `--cd-vacuum` fill, `1px solid var(--cd-steel)`, `4px` radius, `5px 10px`–`12px` padding, tabular counts; active state shifts to `--cd-yellow` border/ink over `--cd-yellow-soft`.
- **Role Trajectory Buttons (`.cd-role-btn`)**: Panel-filled rectilinear toggles with `6px` status dot; active state shifts border and dot to `--cd-cyan` over `--cd-cyan-soft`.

### Cards, Consoles & Ledger Rows
- **Active Event Inspector (`.cd-inspector`)**: `1px` steel frame on `--cd-panel` (`4px` radius) with a telemetry header bar (`Orbitron` Event ID, badge summary, cyan right metric), recessed `112px` mini concentric radar SVG reflecting the selected ring/track (`295 DOCS` online indicator), 4 horizontal-hairline quick-jump rows, and signal footer links.
- **Stage Header & Doc Strip (`StageHeader.vue`)**: Renders on curriculum/mounted docs as a `1px` steel `--cd-panel` frame (`14px 16px` padding) containing the WCAG AA stage pill (`.lg-pill`), track-role tag, difficulty/reading-time/auto-measured word-count/update-date chips, right-aligned yellow lab jump chip, prerequisite link strip, and verifiable outcome list. Non-mounted docs show a compact single-row `.lg-doc-strip` (`8px 12px`).
- **Stage Mounted Directory (`StageMountedDirectory.vue`)**: Live declarative stage filter and 2-column horizontal-hairline link matrix across all `curriculum.json` stages, each row carrying a `3px`-radius `--cd-cyan-soft` role tag (`核心主线` / `专题深挖` / `生产手册`).
- **Inner Doc Frames**: Blockquotes use top/bottom `1px` hairlines (`border-radius: 0`, lead `h1 + blockquote` tinted `--cd-panel`); tables use horizontal-only cell borders (`1px`) with `--cd-panel-alt` headers and `--cd-cyan-soft` row hover; collapsible `<details>` interview cards use `1px` steel outlines (`--cd-yellow` when open) with monospace `+` / `−` toggles.

### Interactive Engineering Instruments
- **LLM Calculators (`LlmCalculators.vue`)**: Three-tab console (`context`, `compound`, `kvcache`) with `1px` steel border, `--cd-vacuum` tab bar, `2px` yellow active tab underline, `accent-color: var(--cd-yellow)` range sliders, monospace numeric/select inputs (`7px 10px`), `12px`-tall segmented context budget bar, `Orbitron` `1.18rem` KPI readout tiles on recessed `--cd-vacuum`, and formula callout strip.
- **Learning Checklist (`LearningChecklist.vue`)**: `localStorage`-persisted stage gate verifier (`llmguide_checklist_*`) with `6px` `scaleX` yellow progress bar, horizontal-hairline checkbox rows (`accent-color: var(--cd-yellow)`), strikethrough completion state, reset trigger, and yellow completion banner.
- **Diagram Lightbox (`DiagramLightbox.vue`)**: Teleported `role="dialog"` `aria-modal="true"` viewer bound to `.vp-doc img[src*='/diagrams/']` clicks and `Escape` key, pairing an opaque `--cd-panel` frame (`min(1240px, 95vw)`, `max-height: 92vh`), vacuum header bar, and `#f8faf9` diagram canvas so dark-line architectural SVGs stay crisp in dark mode.

### Signature Component: ColliderStage (`ColliderStage.vue`)
Live, zero-dependency interactive SVG detector cross-section (`viewBox="0 0 792 584"`, center `(304, 296)`) representing LLMGuide's full knowledge architecture:
- **Structural Detector Frame (Parallax 0.35x)**: Outer dashed halo (`r = 276`), twin vernier bezel rings (`r = 222`, `228`), 8 translucent steel concentric shell arc bands (`r = 54–72`, `92–114`, `134–158`, `176–202`), 12 radial sector spokes (`30°` intervals, `r = 30–220`), and 72 vernier degree ticks (`5°` minor, `30°` major).
- **Dynamic Stage Rings & Magnetic Shower (Parallax 0.75x)**: 10 curved inner shower tracks (`r = 88–134`, 7 yellow / 3 cyan) radiating from the `TOKEN VERTEX` beam pipe (`r = 24` ring, `r = 5` core); `N` interactive stage rings computed from `curriculum.stages.length` (`minR = 82` to `maxR = 208`), each with a `16px` hit ring, primary yellow track, ghost echo track, hit dot, active rotating dashed orbit (`r + 5`), keyboard support (`Enter` / `Space`), and click/hover isolation (dimming non-active rings to `0.36` dark / `0.56` light).
- **High-Momentum Cyan Muon Rays**: Straight twin cyan rays to `(430, 52)` and `(452, 70)` isolate the `interview` track; curved dashed cyan ray to `(482, 382)` isolates the `labs` track.
- **Segmented Multi-Cell Red Calorimeter**: 8 radial slices along `-44°` to `+47°` (`halfSpan = 4.2°`, 2–4 discrete `9.5px` arc cells with `2.8px` radial gaps starting at `r = 228`), normalized to real per-stage document counts. Outer radius is capped at `r = 274.4` (`x_max = 578.4`), guaranteeing `23.6` SVG units of clear horizontal gap before desktop leader dots at `x = 602` (`17.6` units before hit rects at `x = 596`).
- **Responsive Mobile Telemetry Handoff (`<=768px`)**: Hides SVG desktop callout leaders (`.cd-callouts-desktop`), scales the circular SVG to `width: 132%` (`margin-left: -2%`), and hands the 5 interactive telemetry entries to crisp full-width HTML rows (`.cd-mobile-telemetry`).

## Do's and Don'ts

### Do:
- **Do** bind every new surface, border, and ink value to `--cd-*` or `--vp-c-*` tokens so Dark Vacuum (`#050b12`) and Daylight Lab Blueprint (`#f4f7fa`) both maintain WCAG AA contrast.
- **Do** keep corners rectilinear at `4px` (`--cd-radius`) for containers/controls, `3px` for compact chips/inline code, `2px` for micro bars, and `0px` for horizontal-hairline ledger rows.
- **Do** keep `Orbitron` strictly for short technical codes, wordmarks, step numbers, and KPI readouts while routing Chinese UI copy and mixed-language telemetry through `--vp-font-family-base` with `font-variant-numeric: tabular-nums`.
- **Do** derive stage counts, ring geometry, calorimeter heights, stage pills, and mounted directories dynamically from `curriculum.data.ts` and `siteStats.data.ts`.
- **Do** isolate interactive motion to GPU-composited `transform` and `opacity` and guard every animation/transition under `@media (prefers-reduced-motion: reduce)`.
- **Do** hand SVG telemetry labels over to native HTML ledger rows at `<=768px` whenever viewBox scaling would push SVG font sizes below legible mobile thresholds.

### Don't:
- **Don't** add `box-shadow` drop shadows, ambient neon glows, or gradient text (`background-clip: text`) to any surface or headline.
- **Don't** add thick colored side bars (`border-left > 1px`) on blockquotes, custom blocks, `<details>` cards, or panels.
- **Don't** nest 4-sided bordered mini-cards inside bordered panels; use side-borderless horizontal hairlines (`1px solid var(--cd-steel)`) for inner rows.
- **Don't** place uppercase eyebrows or kickers above headings; place metadata strictly below the heading or in an inline right-hand telemetry slot.
- **Don't** apply CSS tiled grid/dot wallpapers behind hero or content sections; keep polar/measurement lines inside `ColliderStage.vue`.
- **Don't** drop Simplified Chinese sans fallbacks before `monospace` in `--vp-font-family-mono` (triggers Windows `NSimSun` serif fallback).
- **Don't** hardcode dark-mode hex values inside shared light/dark widgets or use emoji glyphs as UI chrome icons.

## Verification Scope

- **Round 1 Live Browser QA**: Audited live served output at `http://127.0.0.1:4173/llm-interview-guide/` (0 console errors, 0 failed network requests), followed by an independent Impeccable Finish Reviewer pass yielding 7 targeted remediation items.
- **Post-Fix Remediation & Mechanical Gates**: All 7 Finish Reviewer fixes were implemented in source (self-hosted `Orbitron` 700/800 fonts, concentric Collider `logo.svg`, WCAG AA stage badge accents, explicit CJK sans fallback before `monospace`, removal of role-section kicker above `<h3>`, conversion of nested mini-cards to horizontal-hairline ledger rows, and `ColliderStage.vue` upgrade adding 8 concentric steel shell bands, 10 inner magnetic-field showers, segmented multi-cell red calorimeter with `23.6` SVG-unit clearance before leader dots, and `<=768px` HTML telemetry handoff). Verified post-fix gates: `detect.mjs` = `[]` (0 findings), `npm run check` = 295 docs / 161 mounted / 0 errors, `npm run test:labs` = 50/50 OK, `npm run build` = 25.55s / 0 errors / 0 dead links, `dist/` artifact audit = 9/9 PASS.
- **Post-Fix Live Browser Boundary**: Automated live post-fix browser screenshot recapture was blocked by host environment constraint `HUB_WINDOW_REQUIRED` (conversation session not attached to a Hub window). Final visual pixel spot-check remains pending on the deployed GitHub Pages build or a Hub-attached browser session.
- **Built Code Quirks Deliberately Not Canonized**: Four minor implementation leaks present in shipped source were excluded from normative design tokens and should be cleaned up in maintenance rather than inherited by new surfaces: (1) `LlmCalculators.vue` line 256 uses class `lg-preset-row` while `custom.css` styles `.lg-presets`; (2) hardcoded dark-mode hexes remain in `ColliderHome.vue` mini-radar core (`#ffd23a`), `ColliderStage.vue` `<radialGradient id="cd-core-glow">` stops, and calculator stacked segments/link underline alpha; (3) `custom.css` line 664 animates SVG attribute `transition: r 0.18s ease` on `.cd-hit-dot` instead of GPU `transform`; and (4) `ReadingProgress.vue` guards on `frontmatter.layout !== 'home'` while `docs/index.md` declares `layout: page`, causing the 2px scroll bar to mount on the homepage as well as doc pages.
