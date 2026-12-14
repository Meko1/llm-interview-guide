# 0006 Declarative Curriculum Engine and Editorial Motion System

After launching the initial L1-L4 learning spine, stage definitions and chapter lists were duplicated across `docs/.vitepress/config.mts`, `HomeExtras.vue`, and `docs/learn/index.md`, coupling the site to four fixed hardcoded tracks. Meanwhile, the visual layer used generic gradients without deliberate editorial motion or scroll feedback. We decide to make the learning track structure fully declarative via `docs/learn/curriculum.json` + build-time Frontmatter auto-discovery (`curriculum.shared.ts`), allowing any number of stages and dynamic mounting of upgraded historical deep-dive docs, paired with a zero-dependency Linear/Stripe/Anthropic editorial visual and motion system.

## Considered Options

- **Keep hardcoded 4-stage arrays in `config.mts` and `HomeExtras.vue`**: Rejected because adding, splitting, or reordering stages (e.g., expanding to 5 stages or adding thematic tracks) required editing multiple Vue/TS files in sync and prevented upgraded historical docs from surfacing automatically inside stage views.
- **Install external animation libraries (GSAP / Framer Motion / Lenis)**: Rejected to preserve zero extra npm dependencies (`package-lock.json` stays clean and deterministic in CI) and avoid SSR hydration bloat; pure CSS custom-property spotlights, `IntersectionObserver` stagger reveals, SVG stroke-flow animations, and Vue 3 transitions achieve silky 60fps feedback natively while honoring `prefers-reduced-motion`.

## Consequences

- Adding or reorganizing stages requires only editing `docs/learn/curriculum.json` and Markdown Frontmatter (`stageId`, `trackRole`, `order`); top navigation groups, `/learn/` sidebar, homepage interactive explorer, and `StageHeader` badges update automatically on build.
- Upgraded legacy pages across all 15 topic folders automatically appear under their matching stage's mounted deep-dive/playbook shelf without duplicating content.
- Motion remains lightweight, GPU-composited, SSR-safe, and fully disabled when `prefers-reduced-motion: reduce` is set.
