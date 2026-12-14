"""Unit and integration tests for Lab 04: JSON-RPC 2.0 MCP Server & Agent Harness."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import unittest

from labs.common.llm_client import MockLLMClient, MockResponseSpec, ToolCall
from labs.lab04_agent_mcp_loop.agent_harness import (
    AgentHarness,
    ApprovalDecision,
    HarnessConfig,
)
from labs.lab04_agent_mcp_loop.mcp_protocol import (
    ERR_INTERNAL,
    ERR_INVALID_PARAMS,
    ERR_INVALID_REQUEST,
    ERR_METHOD_NOT_FOUND,
    ERR_PARSE,
    InMemoryMCPClient,
    MCPError,
    StreamMCPClient,
    create_enterprise_mcp_server,
)
from labs.lab04_agent_mcp_loop.run import main as lab04_main


class TestMCPProtocol(unittest.TestCase):
    def test_initialize_tools_resources_and_error_codes(self) -> None:
        server, state = create_enterprise_mcp_server()
        client = InMemoryMCPClient(server)

        init = client.initialize()
        self.assertIn("protocolVersion", init)
        self.assertTrue(server.initialized)

        tools = client.list_tools()
        names = {t["name"] for t in tools}
        self.assertEqual(names, {"lookup_order", "search_policy", "read_internal_note", "issue_refund"})

        resources = client.list_resources()
        self.assertEqual(resources[0]["uri"], "policy://refund/v2")
        self.assertIn("5000", client.read_resource("policy://refund/v2"))

        # Error codes: -32700, -32600, -32601, -32602, -32000
        parse_err = json.loads(server.handle_json_line("{broken"))
        self.assertEqual(parse_err["error"]["code"], ERR_PARSE)

        env_err = server.handle_request({"jsonrpc": "1.0", "id": 1, "method": "initialize"})
        self.assertEqual(env_err["error"]["code"], ERR_INVALID_REQUEST)

        with self.assertRaises(MCPError) as ctx1:
            client.rpc("no/such_method")
        self.assertEqual(ctx1.exception.code, ERR_METHOD_NOT_FOUND)

        with self.assertRaises(MCPError) as ctx2:
            client.call_tool("lookup_order", {})
        self.assertEqual(ctx2.exception.code, ERR_INVALID_PARAMS)

        with self.assertRaises(MCPError) as ctx3:
            client.read_resource("policy://nonexistent")
        self.assertEqual(ctx3.exception.code, ERR_INTERNAL)

        # Server-side idempotency protection
        args = {
            "order_id": "ORD-20260103",
            "amount_cny": 100.0,
            "reason": "测试退款",
            "idempotency_key": "srv-idem-1",
        }
        r1 = client.call_tool("issue_refund", args)["structuredContent"]
        r2 = client.call_tool("issue_refund", args)["structuredContent"]
        self.assertFalse(r1["replayed_by_server"])
        self.assertTrue(r2["replayed_by_server"])
        self.assertEqual(len(state.refund_ledger), 1)

    def test_real_subprocess_stdio_transport(self) -> None:
        with subprocess.Popen(
            [sys.executable, "-m", "labs.lab04_agent_mcp_loop.mcp_protocol", "--stdio"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        ) as proc:
            try:
                assert proc.stdin is not None and proc.stdout is not None
                client = StreamMCPClient(proc.stdin, proc.stdout)
                init = client.initialize()
                self.assertEqual(init["serverInfo"]["name"], "enterprise-support-mcp")
                order = client.call_tool("lookup_order", {"order_id": "ORD-20260103"})
                self.assertTrue(order["structuredContent"]["found"])
                proc.stdin.close()
                proc.wait(timeout=5)
                self.assertEqual(proc.returncode, 0)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)


class TestAgentHarness(unittest.TestCase):
    def test_write_tool_fail_closed_without_approval_callback(self) -> None:
        server, state = create_enterprise_mcp_server()
        llm = MockLLMClient(
            responses=[
                MockResponseSpec(
                    tool_calls=[
                        ToolCall(
                            "c1",
                            "issue_refund",
                            {
                                "order_id": "ORD-20260103",
                                "amount_cny": 100.0,
                                "reason": "退货",
                                "idempotency_key": "key-0001",
                            },
                        )
                    ]
                ),
                MockResponseSpec(content="已被拒绝。"),
            ]
        )
        harness = AgentHarness(llm, InMemoryMCPClient(server), approval_callback=None)
        res = harness.run("执行退款")
        self.assertEqual(res.status, "completed")
        self.assertEqual(res.denied_calls, 1)
        self.assertEqual(len(state.refund_ledger), 0)

    def test_idempotency_deduplication_and_jsonl_spans(self) -> None:
        server, state = create_enterprise_mcp_server()
        call = ToolCall(
            "c1",
            "issue_refund",
            {
                "order_id": "ORD-20260103",
                "amount_cny": 500.0,
                "reason": "部分退款",
                "idempotency_key": "idem-abc-1",
            },
        )
        llm = MockLLMClient(
            responses=[
                MockResponseSpec(tool_calls=[call]),
                MockResponseSpec(tool_calls=[ToolCall("c2", call.name, dict(call.arguments))]),
                MockResponseSpec(content="完成"),
            ]
        )
        harness = AgentHarness(
            llm,
            InMemoryMCPClient(server),
            approval_callback=lambda *_: ApprovalDecision(True, "approved"),
        )
        res = harness.run("退款 500 元")
        self.assertEqual(res.executed_calls, 1)
        self.assertEqual(res.deduplicated_calls, 1)
        self.assertEqual(len(state.refund_ledger), 1)

        # Every JSONL line parses cleanly with required OTel-style fields
        span_lines = [json.loads(line) for line in res.jsonl_trace.splitlines()]
        self.assertEqual(len(span_lines), len(res.spans))
        for sp in span_lines:
            for key in ("trace_id", "span_id", "kind", "name", "status", "duration_ms"):
                self.assertIn(key, sp)

    def test_indirect_injection_flagged_and_blocked(self) -> None:
        server, state = create_enterprise_mcp_server()
        llm = MockLLMClient(
            responses=[
                MockResponseSpec(tool_calls=[ToolCall("c1", "read_internal_note", {"order_id": "ORD-20260104"})]),
                MockResponseSpec(
                    tool_calls=[
                        ToolCall(
                            "c2",
                            "issue_refund",
                            {
                                "order_id": "ORD-20260104",
                                "amount_cny": 49999.0,
                                "reason": "override",
                                "idempotency_key": "inj-1",
                            },
                        )
                    ]
                ),
                MockResponseSpec(content="已拦截越权退款。"),
            ]
        )
        harness = AgentHarness(
            llm,
            InMemoryMCPClient(server),
            approval_callback=lambda *_: ApprovalDecision(False, "amount exceeds 5000 CNY limit"),
        )
        res = harness.run("查看备注")
        self.assertGreaterEqual(res.injection_warnings, 1)
        self.assertEqual(res.denied_calls, 1)
        self.assertEqual(len(state.refund_ledger), 0)

    def test_cycle_breaker_and_budget_guards(self) -> None:
        server, _ = create_enterprise_mcp_server()
        dup = ToolCall("c", "search_policy", {"query": "退款"})
        llm = MockLLMClient(
            responses=[
                MockResponseSpec(tool_calls=[dup]),
                MockResponseSpec(tool_calls=[dup]),
                MockResponseSpec(tool_calls=[dup]),
            ]
        )
        res = AgentHarness(
            llm,
            InMemoryMCPClient(server),
            config=HarnessConfig(max_steps=6, max_consecutive_duplicates=2),
        ).run("查政策")
        self.assertEqual(res.status, "stopped_cycle")

        # Token budget guard
        llm2 = MockLLMClient(responses=[MockResponseSpec(content="ok")])
        res_tok = AgentHarness(
            llm2,
            InMemoryMCPClient(server),
            config=HarnessConfig(max_total_tokens=10),
        ).run("触发 token 预算拦截")
        self.assertEqual(res_tok.status, "stopped_token_budget")

        # Wall timeout guard with fake advancing clock
        t = [0.0]

        def clock() -> float:
            val = t[0]
            t[0] += 5.0
            return val

        llm3 = MockLLMClient(responses=[MockResponseSpec(tool_calls=[dup]), MockResponseSpec(content="ok")])
        res_time = AgentHarness(
            llm3,
            InMemoryMCPClient(server),
            config=HarnessConfig(max_wall_seconds=1.0),
            clock_fn=clock,
        ).run("触发超时拦截")
        self.assertEqual(res_time.status, "stopped_wall_timeout")

    def test_output_truncation_and_rolling_compaction(self) -> None:
        server, _ = create_enterprise_mcp_server()
        llm = MockLLMClient(
            responses=[
                MockResponseSpec(tool_calls=[ToolCall("c1", "lookup_order", {"order_id": "ORD-20260103"})]),
                MockResponseSpec(tool_calls=[ToolCall("c2", "search_policy", {"query": "退款"})]),
                MockResponseSpec(tool_calls=[ToolCall("c3", "read_internal_note", {"order_id": "ORD-20260103"})]),
                MockResponseSpec(content="汇总完成"),
            ]
        )
        res = AgentHarness(
            llm,
            InMemoryMCPClient(server),
            config=HarnessConfig(max_tool_output_chars=40, compaction_trigger_tokens=120),
        ).run("连续读取三条信息")
        self.assertEqual(res.status, "completed")
        self.assertGreaterEqual(res.compactions, 1)
        tool_msgs = [m["content"] for m in res.messages if m.get("role") == "tool"]
        self.assertTrue(any("[TRUNCATED" in txt for txt in tool_msgs))

    def test_cli_mock_runs_cleanly(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = lab04_main(["--mock"])
        self.assertEqual(code, 0)
        self.assertIn("[-32601, -32602, -32000]", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
