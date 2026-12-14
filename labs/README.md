# LLMGuide Capstone Labs (Zero-Dependency Python 3.11+)

All five labs use **only** the Python 3 standard library (`urllib.request`, `json`, `math`, `re`, `time`, `dataclasses`, `argparse`, `collections`, `hashlib`, `unittest`, `pathlib`, `typing`). No `pip install`, Docker, or API key is required to run offline `--mock` mode or the automated test suite.

## Lab Directory

| Lab | Package | Stage | Core Focus |
| :--- | :--- | :--- | :--- |
| Lab 01 | `labs.lab01_api_and_prompt` | L1 入门 | OpenAI-compatible HTTP/SSE streaming, 6-slot `PromptContract`, Prefix Cache hash, injection delimiter isolation, multi-turn $O(T^2)$ token growth |
| Lab 02 | `labs.lab02_structured_eval` | L2 基础 | Recursive JSON Schema validator, bounded retry-with-error-feedback loop, hard `assert` vs soft `check`, v1 vs v2 EDD baseline diff & CI gate |
| Lab 03 | `labs.lab03_hybrid_rag` | L2-L3 基础/进阶 | 4 chunking strategies (incl. Parent-Child), from-scratch BM25 + TF-IDF cosine + RRF, pre-filter vs post-filter ACL, citation verification & abstention |
| Lab 04 | `labs.lab04_agent_mcp_loop` | L3 进阶 | JSON-RPC 2.0 MCP server/client (in-memory & `stdio`), bounded Agent Harness, cycle breaker, HITL approval gate, idempotency store, JSONL tracing |
| Lab 05 | `labs.lab05_production_gateway_eval` | L4 精通 | Production LLM Gateway (rate limit, atomic budget reserve/settle, tenant-partitioned exact/semantic cache, prefix cache, circuit breaker, failover) + Rogan-Gladen judge calibration, Cohen's kappa, `pass@k` vs `pass^k` |

## Quickstart (Offline Mock Mode)

Run from the repository root (`llm-interview-guide/`):

```bash
python -m labs.lab01_api_and_prompt.run --mock
python -m labs.lab02_structured_eval.run --mock
python -m labs.lab03_hybrid_rag.run --mock
python -m labs.lab04_agent_mcp_loop.run --mock
python -m labs.lab05_production_gateway_eval.run --mock
```

Run the full automated `unittest` suite:

```bash
python -m unittest discover -s labs/tests -v
# or via npm script:
npm run test:labs
```

## Live Mode (Any OpenAI-Compatible Endpoint)

Set environment variables and pass `--live`:

```bash
export OPENAI_API_KEY="sk-..."
export OPENAI_BASE_URL="https://api.openai.com/v1"
export OPENAI_MODEL="gpt-4o-mini"

python -m labs.lab01_api_and_prompt.run --live
```

Works with OpenAI, DeepSeek (`https://api.deepseek.com/v1`), Qwen/DashScope (`https://dashscope.aliyuncs.com/compatible-mode/v1`), SiliconFlow, vLLM, and local Ollama (`http://localhost:11434/v1`).

See walkthrough guides under `docs/labs/` and design rationale in `docs/adr/0003-zero-dependency-python-labs-with-offline-mock-mode.md`.
