# 0005 Grouped Reference Navigation and Strict Link Gate

Previously, `docs/.vitepress/config.mts` exposed 11 top-level navbar items (including a flat 89-item dropdown under `面试专题`), built 20 internal scratch plans under `docs/superpowers/` as public routes, hardcoded stale metrics (`65+ 深度文章`) in `HomeExtras.vue`, and set `ignoreDeadLinks: true` which masked broken links. We decide to consolidate the navbar to 6 top-level entries, split the `/interview/` sidebar into 8 collapsible semantic groups, exclude `superpowers/**` via `srcExclude`, compute homepage metrics dynamically at build time, enable strict dead-link checking (`ignoreDeadLinks: false`), and add `npm run check` (`scripts/check_docs.mjs`) to CI.

## Considered Options

- **Keep `ignoreDeadLinks: true` for convenience**: Rejected because silent dead links degrade learner trust during cross-stage refactoring.
- **Delete `docs/superpowers/` from git**: Rejected to preserve historical design provenance in the repository while cleanly hiding internal plans from published GitHub Pages output via `srcExclude`.

## Consequences

- Every PR and GitHub Pages deployment fails immediately if a broken internal link, invalid frontmatter field, missing lab test, or untracked URL deletion is introduced.
- Homepage stats and navigation always stay synchronized with actual file counts and word counts without manual edits.
