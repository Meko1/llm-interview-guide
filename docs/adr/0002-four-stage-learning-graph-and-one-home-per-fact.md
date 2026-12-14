# 0002 Four-Stage Learning Graph and One Home per Fact

Previous content growth created overlapping pages across `prompt/`, `rag/`, `agent/`, `engineering/`, `claude-code/`, and `interview/` (for example, four separate MCP pages and four context-engineering pages) without explicit prerequisites. We decide to organize primary instruction around four progressive stages (`L1 入门`, `L2 基础`, `L3 进阶`, `L4 精通`) ordered as an acyclic learning graph, designating each chapter in `docs/learn/` as the primary narrative spine that links out to specialized deep dives and Q&A sheets in the Reference Vault instead of duplicating their content.

## Considered Options

- **Role-based top-level folders** (`backend/`, `algo/`, `pm/`): Rejected because core primitives (Tokens, Prompt Contracts, Hybrid RAG, Evals, Tool Safety) are shared across roles, causing massive duplication; role differences are better served by path overlays on `docs/learn/index.md` and the homepage path selector.
- **Framework-based top-level folders** (`langchain/`, `dify/`, `spring-ai/`): Rejected because LLM frameworks churn rapidly, whereas underlying mechanisms (Context Engineering, EDD, Hybrid Retrieval, Harness loops) remain durable.

## Consequences

- Every `docs/learn/` page carries standardized YAML frontmatter (`stage`, `order`, `readingTime`, `difficulty`, `prerequisites`, `lab`, `outcomes`) so learners always know where they are and what comes next.
- Forward mentions to later stages are restricted to a term name and link to its Concept Home.
- Legacy hub pages (`docs/beginner/getting-started.md`, `docs/interview/learning-path.md`, etc.) explicitly cross-link to the canonical four-stage curriculum.
