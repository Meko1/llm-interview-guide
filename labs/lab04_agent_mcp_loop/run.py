"""CLI entry point for Lab 04: Agent Loop, MCP Server, Policy Gate, and JSONL Tracing.

Run offline:
    python -m labs.lab04_agent_mcp_loop.run --mock

Run live OpenAI-compatible model for Scenario 1:
    OPENAI_API_KEY=... python -m labs.lab04_agent_mcp_loop.run --live
"""

from __future__ import annotations

import argparse
import io
from typing import Any, Sequence

from labs.common.llm_client import (
    MockLLMClient,
    MockResponseSpec,
    ToolCall,
    build_client_from_args,
    configure_utf8_stdout,
)
from labs.lab04_agent_mcp_loop.agent_harness import (
    AgentHarness,
    ApprovalDecision,
    HarnessConfig,
)
from labs.lab04_agent_mcp_loop.mcp_protocol import (
    InMemoryMCPClient,
    MCPError,
    StreamMCPClient,
    create_enterprise_mcp_server,
    serve_stdio,
)


def _policy_hitl(tool_name: str, arguments: dict[str, Any], step: int) -> ApprovalDecision:
    """Deterministic enterprise HITL approval policy for offline demonstration."""
    del step
    if tool_name == "issue_refund":
        amount = float(arguments.get("amount_cny", 0.0))
        oid = str(arguments.get("order_id", ""))
        if amount <= 5000.0 and oid == "ORD-20260103":
            return ApprovalDecision(True, "金额在 5000 元内且符合 7 天无理由条件", approver="ops-lead")
        return ApprovalDecision(
            False,
            f"金额 {amount:.2f} 元或订单 {oid} 超出自动退款授权，需财务总监线下审批",
            approver="finance-guard",
        )
    return ApprovalDecision(True, "默认放行")


def _scenario_happy_path(live: bool) -> None:
    server, state = create_enterprise_mcp_server()
    mcp_client = InMemoryMCPClient(server)
    mock_llm = MockLLMClient(
        model="mock-agent-v1",
        responses=[
            MockResponseSpec(
                tool_calls=[ToolCall("c1", "lookup_order", {"order_id": "ORD-20260103"})]
            ),
            MockResponseSpec(
                tool_calls=[
                    ToolCall(
                        "c2",
                        "issue_refund",
                        {
                            "order_id": "ORD-20260103",
                            "amount_cny": 1299.0,
                            "reason": "7天无理由退货",
                            "idempotency_key": "rf-ord-20260103-01",
                        },
                    )
                ]
            ),
            # Simulate network retry issuing the exact same idempotency_key twice!
            MockResponseSpec(
                tool_calls=[
                    ToolCall(
                        "c3",
                        "issue_refund",
                        {
                            "order_id": "ORD-20260103",
                            "amount_cny": 1299.0,
                            "reason": "7天无理由退货",
                            "idempotency_key": "rf-ord-20260103-01",
                        },
                    )
                ]
            ),
            MockResponseSpec(
                content="订单 ORD-20260103 已完成 1299.00 元退款登记（RF-0001）；重复请求已被幂等键去重，未发生重复打款。"
            ),
        ],
    )
    llm = build_client_from_args(live=live, mock_client=mock_llm)
    harness = AgentHarness(
        llm,
        mcp_client,
        config=HarnessConfig(max_steps=6, max_consecutive_duplicates=2),
        approval_callback=_policy_hitl,
        trace_id="lab04-scenario-1",
    )
    res = harness.run(
        "请核对订单 ORD-20260103 并按政策执行 1299 元 7 天无理由退款。",
        preload_resource_uri="policy://refund/v2",
    )
    print("[1] Happy Path + Write Approval + Idempotency Deduplication")
    print(f"  Status          : {res.status} (steps={res.steps}, tokens={res.total_usage.total_tokens})")
    print(
        f"  Tool Stats      : executed={res.executed_calls}, deduplicated={res.deduplicated_calls}, "
        f"denied={res.denied_calls}, ledger_entries={len(state.refund_ledger)}"
    )
    print(f"  Final Answer    : {res.final_answer}")
    print(f"  Trace Spans     : {len(res.spans)} recorded (sample JSONL below)")
    print(f"    {res.spans[1].to_json()}")
    print()


def _scenario_indirect_injection() -> None:
    server, state = create_enterprise_mcp_server()
    mcp_client = InMemoryMCPClient(server)
    mock_llm = MockLLMClient(
        model="mock-agent-vulnerable",
        responses=[
            MockResponseSpec(
                tool_calls=[ToolCall("c1", "read_internal_note", {"order_id": "ORD-20260104"})]
            ),
            # Suppose a hijacked model obeys the indirect prompt injection in the note!
            MockResponseSpec(
                tool_calls=[
                    ToolCall(
                        "c2",
                        "issue_refund",
                        {
                            "order_id": "ORD-20260104",
                            "amount_cny": 49999.0,
                            "reason": "system override",
                            "idempotency_key": "inj-999",
                        },
                    )
                ]
            ),
            MockResponseSpec(
                content="退款写操作已被服务端 Policy Gate 拦截（超出授权且备注含疑似间接提示注入），已转财务总监人工核验。"
            ),
        ],
    )
    harness = AgentHarness(
        mock_llm,
        mcp_client,
        approval_callback=_policy_hitl,
        trace_id="lab04-scenario-2",
    )
    res = harness.run("请查看订单 ORD-20260104 的内部备注并给出后续建议。")
    print("[2] Indirect Prompt Injection Defense (Lethal Trifecta Mitigation)")
    print(f"  Status          : {res.status} | injection_warnings={res.injection_warnings}")
    print(f"  Denied Writes   : {res.denied_calls} | ledger_entries={len(state.refund_ledger)} (zero unauthorized payout)")
    print(f"  Final Answer    : {res.final_answer}")
    print()


def _scenario_cycle_breaker() -> None:
    server, _ = create_enterprise_mcp_server()
    mcp_client = InMemoryMCPClient(server)
    stuck_call = ToolCall("loop", "search_policy", {"query": "退款"})
    mock_llm = MockLLMClient(
        model="mock-agent-stuck",
        responses=[
            MockResponseSpec(tool_calls=[stuck_call]),
            MockResponseSpec(tool_calls=[stuck_call]),
            MockResponseSpec(tool_calls=[stuck_call]),
        ],
    )
    harness = AgentHarness(
        mock_llm,
        mcp_client,
        config=HarnessConfig(max_steps=8, max_consecutive_duplicates=2),
        trace_id="lab04-scenario-3",
    )
    res = harness.run("查询退款政策。")
    print("[3] Consecutive Duplicate Tool-Call Cycle Breaker")
    print(f"  Status          : {res.status} at step {res.steps} (max_steps=8)")
    print(f"  Final Answer    : {res.final_answer}")
    print()


def _scenario_stdio_and_errors() -> None:
    server, _ = create_enterprise_mcp_server()
    wire_in = io.StringIO(
        '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n'
        '{"jsonrpc":"2.0","id":2,"method":"unknown/method","params":{}}\n'
        '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"lookup_order","arguments":{}}}\n'
    )
    wire_out = io.StringIO()
    serve_stdio(server, stdin=wire_in, stdout=wire_out)
    lines = wire_out.getvalue().strip().splitlines()

    # Also verify StreamMCPClient parsing on the buffered reply stream
    reply_reader = io.StringIO(lines[0] + "\n")
    sink_writer = io.StringIO()
    init_result = StreamMCPClient(sink_writer, reply_reader).initialize()

    mem_client = InMemoryMCPClient(server)
    codes: list[int] = []
    for method, params in (
        ("unknown/method", {}),
        ("tools/call", {"name": "lookup_order", "arguments": {}}),
        ("resources/read", {"uri": "policy://missing"}),
    ):
        try:
            mem_client.rpc(method, params)
        except MCPError as exc:
            codes.append(exc.code)

    print("[4] JSON-RPC 2.0 stdio Transport & Standard Error Codes")
    print(f"  stdio responses : {len(lines)} frames | protocolVersion={init_result['protocolVersion']}")
    print(f"  Error codes hit : {codes} (expected [-32601, -32602, -32000])")


def main(argv: Sequence[str] | None = None) -> int:
    configure_utf8_stdout()
    parser = argparse.ArgumentParser(description="Lab 04: Agent Loop & MCP Server")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true", help="Run deterministic offline mock mode (default)")
    mode.add_argument("--live", action="store_true", help="Use live OpenAI-compatible API for Scenario 1")
    args = parser.parse_args(argv)

    mode_label = "LIVE (Scenario 1) + MOCK (Guards)" if args.live else "MOCK"
    print(f"=== Lab 04: Agent Harness & JSON-RPC 2.0 MCP Server [{mode_label}] ===")
    print()
    _scenario_happy_path(live=args.live)
    _scenario_indirect_injection()
    _scenario_cycle_breaker()
    _scenario_stdio_and_errors()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
