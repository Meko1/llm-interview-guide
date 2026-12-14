# 0001 Dual-Layer Mastery Architecture and URL Preservation

The existing repository contains 255 tracked Markdown files (48,260 lines, 1.61M characters) built primarily as an interview Q&A repository, including 89 deep production playbooks under `docs/interview/`. We decide to introduce a new, cohesive four-stage learning spine under `docs/learn/` paired with runnable labs (`labs/` and `docs/labs/`), while keeping all existing published reference and playbook routes intact.

## Considered Options

- **Clean-slate deletion of all 235+ existing pages**: Rejected because it would discard roughly 1.6M characters of valuable production playbooks (such as vertical Copilot designs, multi-tenant control planes, and continuous evolution guides) and break every external bookmark, citation, and indexed search URL.
- **Navigation-only tweak over existing folders**: Rejected because existing directories (`basics/`, `rag/`, `agent/`, `engineering/`, `interview/`) reflect flat topic buckets rather than a progressive `入门 -> 基础 -> 进阶 -> 精通` learning graph, leaving beginners lost between 65-line stubs and staff-level control-plane playbooks.

## Consequences

- Learners entering from the homepage follow a single deterministic path (`L1 -> L2 -> L3 -> L4`) without wading through 255 unranked pages.
- Every legacy URL continues to resolve without 404 errors, enforced by a committed `scripts/url-manifest.json`.
- Maintenance requires respecting the `Concept Home` rule (ADR-0002) so new material lives in one canonical home rather than drifting across duplicates.
