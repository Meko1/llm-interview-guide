# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Software engineers and backend / full-stack developers** transitioning into 2026 LLM application engineering (building production RAG, Agent, MCP/A2A, eval, and serving systems).
- **Interview candidates** preparing for LLM Application Engineer, Agent Engineer, RAG/Memory Engineer, Java AI Engineer, and AI Infra roles who need both first-principles mastery and concrete system-design / troubleshooting playbooks.
- **Technical self-learners and students** progressing systematically from first API calls to enterprise production architecture with runnable verification code.

## Product Purpose

LLMGuide is an open-source, full-stack LLM Application Engineering curriculum, runnable lab suite, and production/interview reference handbook hosted on GitHub Pages (`https://meko1.github.io/llm-interview-guide/`). Success on the homepage means a first-time visitor immediately understands the dual value — a structured, executable learning graph paired with an exhaustive 2026 production & interview vault — and enters the exact stage, lab, or interview playbook matching their goal within seconds.

## Positioning

Unlike static interview cheat sheets or scattered blog collections, LLMGuide unifies a declarative multi-stage curriculum (`curriculum.json` + Frontmatter auto-mounting of 161 deep-dives/playbooks), 5 zero-dependency Python 3.11+ runnable labs with 50 automated tests (`--mock` offline or live OpenAI-compatible models), interactive engineering calculators, and 295 verified, zero-broken-link technical pages under one MIT-licensed VitePress repository.

## Operating Context

- Engineers read at desktop monitors and laptops alongside their IDE, terminal, and arXiv papers, switching between exploratory browsing on the homepage, structured linear study in `/learn/` and `/labs/`, and rapid lookup in `/interview/`, `/catalog`, and domain reference sidebars.
- Mobile reading occurs during commutes for interview Q&A review and conceptual refresh.
- Site deploys statically via GitHub Actions (`npm ci`, `npm run check`, `python -m unittest`, `npm run build` with `ignoreDeadLinks: false`) to GitHub Pages under base path `/llm-interview-guide/`.

## Capabilities and Constraints

- **Stack**: VitePress 1.6.4 (Vue 3 SFCs + static SSG) with zero extra runtime npm dependencies (`package-lock.json` contains only `vitepress`). Self-hosted assets under `docs/public/` are supported and preferred over external CDNs.
- **Dynamic Curriculum Engine**: Learning stages are driven declaratively by `docs/learn/curriculum.json` and `docs/.vitepress/data/curriculum.data.ts` (never hardcoded to 4 stages).
- **URL Preservation**: All 295 historical and core routes tracked in `scripts/url-manifest.json` must remain intact with zero dead links.
- **Interactive Capabilities on Hand**: Live `<LlmCalculators />` (Context Window / Prefix Cache / Agent `p^n` Compound Reliability / KV Cache), `<AnimatedStageFlow />`, `<StageMountedDirectory />`, `<StageHeader />`, `<LearningChecklist />`, `<DiagramLightbox />`, and client-side KaTeX math rendering.
- **Bilingual Reality**: Primary content is Simplified Chinese with English technical terms, formulas, code blocks, and architecture diagrams.

## Brand Commitments

- **Name**: LLMGuide (`大模型应用开发全栈指南`)
- **Voice**: Calm, quantitative, engineering-first; zero exclamation marks (`！`), zero hype clichés, explicit separation of verified facts from illustrative calculations.
- **Open-Source License**: MIT (`https://github.com/Meko1/llm-interview-guide`).

## Evidence on Hand

- `docs/learn/` — 25 core curriculum chapters across L1–L4 + `docs/learn/curriculum.json` + `docs/learn/index.md`
- `labs/` + `docs/labs/` — 5 zero-dependency Python 3.11+ labs with 50 passing `unittest` cases
- `docs/{beginner,basics,pretraining,finetuning,prompt,rag,agent,claude-code,inference,engineering,evaluation,models,multimodal,advanced,interview}/` — 240+ deep-dive articles and production playbooks (161 dynamically mounted via `stageId`)
- `docs/public/diagrams/` — 11 crisp animated vector architecture SVGs
- `docs/public/fonts/manrope-bold.ttf` — SIL OFL self-hosted geometric display font
- `docs/adr/` + `GLOSSARY.md` — 6 ADRs and unified domain glossary
- **Absences (must not fabricate)**: No fake user counts, company logo walls, paid tiers, testimonials, or unverified benchmark rankings.

## Product Principles

1. **Executable proof over static prose**: Surface real labs, live calculators, and structured stage gates rather than generic marketing claims.
2. **Dual entry without split personality**: Serve systematic learners and interview sprinters cleanly from one cohesive architectural system.
3. **Reading clarity governs inner pages**: Expressive composition leads on the homepage; comprehension, typography, tables, code, and diagrams govern all 295 doc pages.
4. **Declarative scalability**: Every stage indicator, counter, and directory must derive live from `curriculum.data.ts` and `siteStats.data.ts`.
5. **Zero-bloat static reliability**: Ship fast, offline-safe, `prefers-reduced-motion` compliant builds under `base: /llm-interview-guide/`.

## Accessibility & Inclusion

- Maintain WCAG AA contrast (≥4.5:1 body, ≥3:1 large display) across both light and dark modes (or any committed theme surface), full keyboard navigation, visible focus states, and `prefers-reduced-motion` compliance.
