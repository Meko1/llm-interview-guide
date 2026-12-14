# 0003 Zero-Dependency Python Labs with Offline Mock Mode

Before this overhaul, the entire 48,260-line repository contained only 16 Python code blocks and zero executable end-to-end projects, leaving learners unable to run and verify what they read. We decide to build five capstone labs (`labs/lab01` through `labs/lab05`) using only the Python 3.11+ standard library, supporting both any OpenAI-compatible HTTP endpoint (OpenAI, DeepSeek, Qwen, SiliconFlow, Ollama, vLLM via environment variables) and a deterministic offline `--mock` mode verified by `unittest`.

## Considered Options

- **Framework-heavy labs (LangChain / LlamaIndex / ChromaDB / Docker Compose)**: Rejected as the mandatory baseline because version drift, multi-gigabyte PyTorch/vector-DB downloads, and OS-specific install errors block beginners on Day 1 and break CI reproducibility. Framework equivalents are documented and compared in `L3` and `docs/engineering/`.
- **Jupyter Notebooks only**: Rejected because notebooks resist clean diff review, hide execution order bugs, and encourage copy-paste instead of testable software modules.

## Consequences

- Any reader with Python 3.10+ can run all five labs and the entire automated test suite locally in under 5 seconds with zero API spend and zero pip dependency conflicts.
- Readers who want to run against live models simply export `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `OPENAI_MODEL` and pass `--live`.
- Implementing BM25, TF-IDF vector search, RRF fusion, JSON Schema validation, a JSON-RPC 2.0 MCP server/client, circuit breaker, semantic cache, and Rogan-Gladen judge calibration from scratch exposes exact failure modes that wrapper libraries obscure.
