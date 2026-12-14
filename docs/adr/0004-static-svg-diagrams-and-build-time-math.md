# 0004 Static Vector SVG Diagrams and Zero-Lockfile KaTeX Rendering

The pre-overhaul site had zero Mermaid diagrams, only five SVG diagrams across 255 pages, and 295 raw LaTeX expressions (75 display `$$...$$` blocks and 220 inline `$...$` spans) rendered as plain unformatted text. We decide to generate high-contrast, light/dark-compatible static vector SVG diagrams into `docs/public/diagrams/`, and render LaTeX equations via a SPA-route-aware KaTeX auto-render hook in `Layout.vue` (ignoring `pre`, `code`, and `.lg-calc` price UI containers) while keeping `package-lock.json` strictly unchanged.

## Considered Options

- **Installing `markdown-it-mathjax3` at build time**: Attempted first during overhaul, but `registry.npmjs.org` timed out in the local environment. Switching to a third-party npm mirror would have altered `package-lock.json` integrity/resolved URLs and risked breaking GitHub Actions `npm ci`. A maintainer with clean registry access can optionally switch to `markdown-it-mathjax3` later without changing any Markdown syntax.
- **Client-side Mermaid.js runtime rendering**: Rejected for core hero and architecture diagrams because Mermaid adds large client JS bundles, risks VitePress SSR hydration mismatches, wraps Chinese labels inconsistently, and cannot be embedded directly inside GitHub `README.md` `<img>` tags.
- **Keep ASCII art boxes only**: Rejected because wide ASCII diagrams break on narrow mobile screens and under-communicate layered security and protocol boundaries.

## Consequences

- All six core architecture diagrams (`mastery-roadmap-l1-l4.svg`, `llm-app-stack.svg`, `hybrid-rag-pipeline.svg`, `agent-harness-loop.svg`, `eval-release-gate.svg`, `gateway-reliability-flow.svg`) are reproducible via `npm run diagrams`, load instantaneously with zero layout shift, and remain readable in both light and dark modes.
- All 295+ existing LaTeX expressions render cleanly on initial load and SPA navigation when online, and degrade gracefully to plain text when offline without failing SSR builds.
- Authors write currency values with `USD` or inside code spans (rather than paired `$` signs in prose) to prevent false inline math triggers.
