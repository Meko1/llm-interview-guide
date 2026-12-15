---
version: 1
slug: "docs-index-md"
primary_target: "docs/index.md"
related_targets: ["docs/.vitepress/theme/custom.css","docs/.vitepress/theme/Layout.vue"]
---

# Surface Brief: LLMGuide Homepage & Full-Site Collider Visual World

- **Primary target**: `docs/index.md` (`docs/.vitepress/theme/components/ColliderHome.vue`, `ColliderStage.vue`)
- **Related targets**: `docs/.vitepress/theme/custom.css`, `docs/.vitepress/theme/Layout.vue`, `docs/.vitepress/theme/components/StageHeader.vue`, `docs/.vitepress/theme/components/LlmCalculators.vue`, `docs/.vitepress/theme/components/StageMountedDirectory.vue`, `docs/.vitepress/config.mts`
- **Visitor modes**: Homepage = `Persuade + Experience`; `/learn/`, `/labs/`, `/catalog`, and all 295 inner docs = `Read` (inside the same visual grammar).
- **Seed & World**: `5a8679d3` / `scientific-notation-particle-detector-event-display` (Collider Event Display — CERN concentric detector cross-section).
- **Approved Reference**: `.impeccable/mocks/decision/collider-quality-hero.png` & `.impeccable/mocks/decision/collider-quality-board.png` (build path note: raster direction comp skipped due to 5h HTTP 429 quota cooldown on the image model at 15:36 CST; primary centerpiece is live interactive SVG/Canvas geometry governed directly by the downloaded official 2048x1152 QUALITY BAR board & hero + pixel-sampled palette below).

## Sampled Pixel Palette & Design Grammar

- **Ground (Vacuum)**: `#050b12` (interior hero patch `#010b13`–`#080f17` calibrated for AA contrast & readability)
- **Surface (Panel / Instrument)**: `#0b1420` (hover / nested control `#111d2c`)
- **Detector Steel (1px hairline border)**: `#223244`
- **Ring Blue (concentric rings & secondary headline contrast)**: `#3a5a7a` / `#5490c7`
- **Stage Accents (WCAG AA on `#ffffff` pills)**: `L1 #3a5a7a` (7.19:1), `L2 #026c9e` (5.77:1), `L3 #a16207` (4.93:1), `L4 #dc2626` (4.83:1)
- **Track Yellow (primary CTA, active track, active rule)**: `#ffd23a` (foreground on yellow `#050b12`)
- **Track Cyan (secondary high-momentum tracks, links, inline code)**: `#35d0ff`
- **Energy Red (outer radial calorimeter wedges, warning telemetry)**: `#ff4d4d`
- **Text Primary / Steel / Muted**: `#eef4fa` / `#a7b3c2` / `#7c93ad`
- **Typography**: Self-hosted `Orbitron` (700/800) for geometric technical wordmark/IDs/KPIs, self-hosted `Manrope` (700–850) for display headings, `HarmonyOS Sans SC / PingFang SC / Noto Sans SC / Microsoft YaHei` for CJK UI & prose, and explicit CJK sans fallback before `monospace` in `--vp-font-family-mono` to prevent Windows `NSimSun` serif fallback.
- **Daylight Lab Light Mode (opt-in toggle)**: ground `#f4f7fa`, surface `#ffffff`, steel hairline `#cbd6e2`, primary steel-blue `#0f5288`, signal gold `#b45309`, cyan accent `#0277a8`, text `#0b1623`.
- **Corner language**: Rectilinear `4px` on buttons, inputs, panels, and code frames; `2px` on calorimeter wedges; `999px` only on tiny 6px status indicator dots. Zero `12-16px` puffy cards.
- **Elevation law**: Single elevation mechanism — crisp `1px solid #223244` borders + surface value step (`#050b12` -> `#0b1420`). Zero drop shadows (`box-shadow: none`), zero thick colored `border-left` > 1px, zero gradient text, zero `feTurbulence` grain, zero eyebrows/kickers, zero 6-equal icon cards.

## Implementation Fidelity Inventory

| Region / Ingredient | Visual Commitment | Medium |
| --- | --- | --- |
| Top Navigation Bar | 54px vacuum `#050b12` bar, 1px `#223244` bottom rule, crisp wordmark, single-line links, `#ffd23a` active indicator | Semantic VitePress VPNav + CSS |
| Opening Split Hero (Viewport 1) | Asymmetric 42/58 split on `#050b12` (zero stock VPHome): dual-tone monumental headline (`#eef4fa` + `#5288ba`), 2 rectilinear Collider CTAs, live Active Event Inspector below CTAs on left; live concentric Detector Stage on right | Semantic Vue 3 SFC (`ColliderHome.vue`) |
| Primary CTA Button | `1px solid #ffd23a` rectilinear button with crisp geometric concentric-circle SVG icon, fills solid `#ffd23a` + `#050b12` ink on hover/active | Semantic HTML + inline geometric SVG |
| Concentric Collider Display | Beam pipe center + dynamic N concentric detector rings from `curriculum.stages` + curved yellow (`#ffd23a`) & straight cyan (`#35d0ff`) isolatable particle tracks + radial red (`#ff4d4d`) calorimeter energy wedges + crisp leader callout lines + inertial pointer tilt & click isolation | Live interactive SVG (`ColliderStage.vue`, zero deps, `prefers-reduced-motion` safe) |
| Active Event Inspector | `1px solid #223244` rectilinear telemetry box with mini concentric radar + tabular readout of selected stage/track (real chapters, mounted docs count, 50/50 tests status, instant jump) | Semantic Vue 3 + live `curriculum.data.ts` |
| Fold 2 Curriculum & Role Console | Full-width stage rail with `#ffd23a` active underline + two-column hairline chapter/mounted-doc matrix + selectable engineer role tracks | Semantic Vue 3 (`ColliderHome.vue`) |
| Fold 3 Interactive Calculator | Restyled `<LlmCalculators />` in `#0b1420` + `#223244` + `#ffd23a` slider bars + tabular numerals | Existing Vue 3 SFC + Collider CSS |
| Fold 4 Full-Site Index Ledger | Pure borderless-side horizontal-hairline ledger covering `/learn/`, `/labs/`, `/catalog`, `/paths/`, `/interview/`, `/advanced/primary-source-reading`, `/meta/glossary`, `/adr/` | Semantic HTML + CSS Grid |
| Inner Reading Shell (295 Docs) | Unified Collider dark default + daylight lab light toggle; 68ch reading rhythm, `1px` steel frames, `<StageHeader />`, horizontal-hairline `<StageMountedDirectory />`, lightened horizontal-hairline blockquotes, `<details>` accordions without thick left borders, opaque `<DiagramLightbox />`, themed scrollbars/selection/focus rings | VitePress Theme CSS + Vue 3 |

## Verification & Evidence Boundary

- **Round 1 Live Browser QA**: Verified `http://127.0.0.1:4173/llm-interview-guide/` (0 console errors, 0 failed requests) + independent Impeccable Finish Reviewer returned 7 targeted polish fixes.
- **Post-Fix Mechanical & Build Gates**: All 7 Finish Reviewer fixes implemented (`Orbitron` self-hosted fonts, Collider `logo.svg`, WCAG AA stage palette, CJK sans fallback fixing Windows `NSimSun`, removed role-section kicker above `<h3>`, converted nested mini-cards to horizontal-hairline ledger rows, added 8 concentric steel detector shell bands + 10 inner magnetic-field showers + segmented multi-cell red calorimeter with 24px leader clearance + responsive `<=768px` HTML telemetry ledger). `detect.mjs` = `[]` (0 findings), `npm run check` = 295 docs / 161 mounted / 0 errors, `npm run test:labs` = 50/50 OK, `npm run build` = 25.55s / 0 errors / 0 dead links, `dist/` artifact verification = 9/9 PASS.
- **Post-Fix Live Browser Boundary**: Live post-fix browser recapture blocked by environment `HUB_WINDOW_REQUIRED` (conversation not open in a Hub window). Live visual spot-check can be performed immediately on the deployed GitHub Pages site once published.
