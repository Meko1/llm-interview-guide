# LLMGuide Domain Glossary

Canonical domain vocabulary for **LLMGuide**, a full-stack Large Language Model application engineering guide structured across four mastery stages from starter to production mastery.

## Curriculum Architecture

**Stage**:
One of the four progressive mastery tiers (**L1 入门**, **L2 基础**, **L3 进阶**, **L4 精通**) that orders **Concepts** along an acyclic **Learning Graph**.
_Avoid_: Level, grade, chapter bucket, random track

**Learning Graph**:
A directed acyclic graph of **Concepts** where an edge from A to B means B depends on understanding A first.
_Avoid_: Tag cloud, flat syllabus

**Concept Home**:
The single canonical document or section where a **Concept** is defined and explained in depth; every other page references it via link instead of repeating its definition.
_Avoid_: Duplicate overview, copy-pasted explainer

**Capstone Lab**:
A runnable, automated-test-verified engineering implementation in `labs/` paired with a walkthrough in `docs/labs/` that proves mastery of one or more **Stages**.
_Avoid_: Toy snippet, pseudocode demo, notebook dump

**Stage Gate**:
A concrete exit checklist of deliverables, verifiable behaviors, and diagnostic questions that confirms readiness to advance to the next **Stage**.
_Avoid_: Vague summary, reading-only checkmark

**Reference Vault**:
The preserved library of specialized deep dives, Q&A banks, and vertical production playbooks (under `basics/`, `rag/`, `agent/`, `engineering/`, `inference/`, `finetuning/`, `interview/`, etc.) indexed from the **Learning Graph**.
_Avoid_: Legacy dump, uncategorized archive

**URL Manifest**:
The committed snapshot (`scripts/url-manifest.json`) of all published site routes used in CI to prevent silent URL removals or broken external bookmarks.
_Avoid_: Manual link list

## LLM Application Primitives

**Token**:
The smallest discrete unit of text processed and billed by a language model tokenizer, ranging from a single character or byte to a common subword.
_Avoid_: Word, character count

**Context Window**:
The fixed upper bound on total **Tokens** (system instructions, retrieved evidence, tool schemas, conversation history, tool outputs, and reserved output budget) visible to a single model invocation.
_Avoid_: Model memory, permanent storage

**Prompt Contract**:
A versioned, structured task specification defining role boundary, inputs, evidence rules, **Output Contract**, refusal criteria, and safety invariants for a model call.
_Avoid_: Magic spell, casual prompt

**Output Contract**:
A machine-validated schema (such as JSON Schema, Pydantic, or Zod) together with compatibility rules governing what downstream code expects from a model response.
_Avoid_: Free-form JSON, best-effort format

**Decoding Strategy**:
The algorithm (such as greedy decoding, temperature scaling, top-p sampling, or constrained decoding) that selects the next **Token** from model logits.
_Avoid_: Model creativity slider

## Retrieval and Knowledge

**RAG (Retrieval-Augmented Generation)**:
An application pattern that queries external authoritative sources at request time and injects bounded, attributable evidence into the **Context Window** before generation.
_Avoid_: Model fine-tuning, attaching a whole folder

**Chunk**:
An indexed segment of a source document paired with structural metadata (title path, page, version, timestamp, and access-control labels).
_Avoid_: Random text slice

**Hybrid Retrieval**:
The combination of lexical retrieval (such as BM25) and dense or multi-vector semantic retrieval merged by a fusion method (such as Reciprocal Rank Fusion) prior to reranking.
_Avoid_: Dual vector search

**Grounding**:
The degree to which every factual claim in a model response is explicitly supported by retrieved evidence or verified tool output within the same request trace.
_Avoid_: Fluency, plausible wording

**Hallucination**:
A syntactically fluent model claim that contradicts or lacks verifiable support in authoritative external facts or provided evidence.
_Avoid_: Model lie, random glitch

## Orchestration, Context, and Agents

**Workflow**:
An application pattern where model calls and tools are orchestrated along explicit, developer-defined code paths (such as chaining, routing, parallelization, or evaluator-optimizer loops).
_Avoid_: Autonomous agent, free loop

**Agent**:
A bounded execution loop where a language model dynamically selects tools, inspects observations, and decides the next action until a termination condition, verifier gate, or budget cap is reached.
_Avoid_: Chatbot wrapper, prompt chain

**Context Engineering**:
The active curation, structuring, progressive loading, compression, and isolation of the smallest high-signal **Token** set inside an **Agent** or **Workflow** **Context Window** at each step.
_Avoid_: Stuffing the prompt, long-context dumping

**Context Rot**:
The progressive degradation of retrieval accuracy, instruction adherence, and reasoning precision caused by noisy, stale, or contradictory **Tokens** accumulating inside a long **Context Window**.
_Avoid_: Out-of-memory error

**Memory**:
Persistent, scoped, revocable state carried across sessions (such as user preferences, episodic summaries, or procedural notes), distinct from transient **Context Window** turns and authoritative business databases.
_Avoid_: Raw chat log dump, knowledge base replacement

**Harness**:
The deterministic runtime software wrapped around a model—encompassing the execution loop, tool registry, permission checks, sandboxing, checkpoint recovery, context compaction, hooks, and automated verifiers.
_Avoid_: Thin API client, model weights

**MCP (Model Context Protocol)**:
An open JSON-RPC 2.0 protocol for vertical integration between model host applications and external data/tool servers via standardized Resources, Tools, and Prompts primitives.
_Avoid_: Proprietary plugin API, agent-to-agent chat

**A2A (Agent-to-Agent Protocol)**:
An open protocol for horizontal interoperability enabling independent **Agents** across frameworks or vendors to advertise capabilities, delegate asynchronous tasks, and exchange structured artifacts.
_Avoid_: Function calling, MCP replacement

## Evaluation, Serving, and Governance

**EDD (Evaluation-Driven Development)**:
The engineering discipline of defining failure taxonomies, a **Golden Dataset**, and automated graders before modifying a **Prompt Contract**, retriever, **Harness**, or model choice.
_Avoid_: Vibe check, spot-testing two examples

**Golden Dataset**:
A curated, versioned suite of representative inputs (including real production failures, edge cases, adversarial prompts, and abstention cases) used for repeatable offline evaluation.
_Avoid_: Ad-hoc sample list

**Evaluation Gate**:
A CI or release-pipeline threshold combining deterministic assertions, calibrated **LLM-as-a-Judge** metrics, latency, and cost bounds that blocks rollout on regression.
_Avoid_: Optional dashboard report

**LLM-as-a-Judge**:
An automated grader that uses a model and explicit rubric to score subjective or complex outputs, requiring periodic calibration against human labels (TPR/TNR and agreement metrics).
_Avoid_: Ground truth oracle

**KV Cache**:
Per-request GPU memory storing previously computed attention Key and Value tensors for past **Tokens** so autoregressive decoding avoids recomputing the full prefix on each generated **Token**.
_Avoid_: Response cache, Redis cache

**Prefix Cache**:
Server-side reuse of **KV Cache** blocks across requests that share an identical leading **Token** sequence (such as static system instructions and tool schemas).
_Avoid_: Semantic cache

**Semantic Cache**:
An application-layer response cache indexed by query embedding similarity, requiring strict tenant, permission, and freshness partitioning to prevent stale or cross-tenant leaks.
_Avoid_: Exact key cache, KV Cache

**Tool Gateway**:
A centralized server-side execution boundary that enforces authentication, least-privilege authorization, schema validation, idempotency keys, rate limits, approval gates, and audit logging on every tool call.
_Avoid_: Direct model DB access

**Lethal Trifecta**:
The high-risk security condition where an **Agent** simultaneously holds access to private data, processes untrusted external content, and possesses a channel to communicate or mutate external state.
_Avoid_: Harmless prompt leak

**Continuous Evolution**:
The governed dual-loop lifecycle separating stable online execution from offline improvement, converting sanitized traces into versioned candidate changes vetted through an **Evaluation Gate** before promotion.
_Avoid_: Self-modifying production agent, unreviewed memory auto-write
