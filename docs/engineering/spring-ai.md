---
title: "Spring AI 1.0+ 企业级 Java 接入架构"
stageId: l3-advanced
trackRole: deep-dive
order: 209
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: L2-05 从脚本到异步流式服务
    link: /learn/l2-foundation/05-service-architecture
  - text: L3-04 Tool Calling、MCP 与 A2A
    link: /learn/l3-advanced/04-tools-mcp-a2a
outcomes:
  - 掌握 Spring AI 1.0+ ChatClient、Advisor 拦截链、结构化输出转换与 VectorStore 抽象
  - 能够落地声明式 @Tool、MCP Client/Server Starter 与基于 ACL 过滤的企业 RAG
  - 具备结合 Micrometer/OpenTelemetry、虚拟线程/WebFlux 与权限治理的 Java 生产排障能力
---

# Spring AI 1.0+ 企业级 Java 接入架构

> **定位与姊妹页分工**：本页聚焦 Spring AI 1.0+ 核心抽象（`ChatClient`、`Advisor` 链、结构化输出、`@Tool` 与 MCP Starter、RAG 与 `VectorStore`、Micrometer/OTel 观测）以及与 LangChain4j 的客观对比。高频 Java 面试速答请看 [Spring AI / Java AI 生产化高频问答](/interview/spring-ai-production-qna)；完整分层、事务工具与 LLMOps 系统设计请看 [Java / Spring AI 生产架构系统设计面试题](/interview/java-ai-production-architecture-system-design)；身份委托与二次鉴权请看 [企业 Tool Gateway 安全执行系统设计面试题](/interview/tool-gateway-security-design)；横向速刷可配合 [基础篇高频问答加厚版](/interview/foundation-qna)。

## 一、问题定义与 2025-2026 现状校准

Java 企业后端引入大模型时，真正的工程难点从来不是“如何发一个 HTTP POST”，而是**如何把非确定性的 LLM 调用无缝纳入现有的 Spring Security 权限体系、多租户隔离、审计日志、配置中心、熔断限流与微服务观测栈**。如果每个业务线各自手写 HTTP 封装，很快会出现 Prompt 硬编码散落、模型厂商强耦合、Token 无法按租户拆账、SSE 线程被拖满等问题。

2025 至 2026 年，Spring AI 随着 **1.0 GA 及 1.1+ 迭代**完成生产化定型，四项关键变化需准确掌握：

1. **工具调用转向声明式 `@Tool` / `@ToolParam`**：取代早期繁琐的 `@Bean Function` 回调注册，由统一的 `ToolCallingManager` 管理参数解析、异常转换与循环上限控制。
2. **原生 MCP Client / Server Boot Starter**：官方提供 `spring-ai-starter-mcp-client` 与 `spring-ai-starter-mcp-server-webflux`（支持 stdio 与 Streamable HTTP / SSE 传输），把 Spring Bean 直接暴露为标准 MCP 工具，或将外部 MCP Server 注入 `ChatClient`。
3. **模块化 RAG 与 `Advisor` 链统一**：除开箱即用的 `QuestionAnswerAdvisor` 外，提供可插拔的 `RetrievalAugmentationAdvisor`（串联 Query 改写、元数据过滤、检索与上下文注入），拦截器统一抽象为 `CallAdvisor` 与 `StreamAdvisor`。
4. **Micrometer + OpenTelemetry GenAI 观测原生化**：自动采集模型延迟、Token 用量、Embedding 耗时与工具调用 Span，直接对接 Prometheus / Grafana / Tempo。

```text
Web / App / 客服工作台
  -> Spring MVC (Virtual Threads) / Spring WebFlux
  -> Spring Security Auth + TenantContext + RateLimiter (Resilience4j)
  -> AI Application Service (Thin Adapter)
       -> ChatClient.Builder (Fluent API)
            -> Advisor Chain: [10] AuditAdvisor -> [20] GuardrailAdvisor
                           -> [30] ChatMemoryAdvisor -> [40] RAG Advisor (ACL Filter)
            -> Model Gateway (OpenAI-compatible / Bedrock / Ollama / DashScope)
            -> ToolCallingManager -> @Tool Service / MCP Client -> Tool Gateway (二次鉴权)
  -> Micrometer / OTel GenAI Trace + Audit Log + Tenant Cost Ledger
  -> SSE (text/event-stream) / Typed DTO
```

## 二、核心机制、架构与选型对比

### 2.1 核心抽象与 `Advisor` 执行链

`Advisor` 之于 `ChatClient`，等价于 Servlet `Filter` 或 Spring AOP 拦截器：按 `getOrder()` 从小到大在请求前改写 Prompt 与上下文，再按逆序在响应后执行审计、敏感词过滤与 Token 计量。

| 核心抽象 | 对应接口 / 注解 | 生产职责 | 关键注意事项 |
| --- | --- | --- | --- |
| **ChatClient** | `ChatClient` / `ChatClient.Builder` | Fluent API 统一同步 `.call()` 与流式 `.stream()` | 按业务场景注入不同默认 `Builder`，隔离超时与参数 |
| **Advisor 链** | `CallAdvisor` / `StreamAdvisor` | 编排记忆、RAG、审计、安全护栏与日志 | 必须同时实现同步与流式接口，避免流式链路绕过审计 |
| **Structured Output** | `BeanOutputConverter` / `.entity(Class)` | 自动拼接格式指令并反序列化为 Java `record` / DTO | 优先叠加上游原生 JSON Schema 约束解码，禁止裸依赖正则 |
| **VectorStore** | `VectorStore` / `Filter.Expression` | 屏蔽 pgvector / Milvus / Redis / ES 差异 | 所有查询必须强制注入 `tenantId` 与 `role` 过滤表达式 |
| **Tool Calling** | `@Tool` / `@ToolParam` / `ToolContext` | 把受控 Java 方法暴露给模型调用 | 身份信息必须经 `ToolContext` 下传，严禁相信模型传入的 `userId` |
| **MCP Integration** | `ToolCallbackProvider` | 接入企业统一 MCP Server 或对外提供工具 | 生产侧务必加白名单、超时与调用配额，防 `Lethal Trifecta` |

### 2.2 Spring AI vs LangChain4j vs Python 生态横向对比

| 维度 | Spring AI 1.0+ | LangChain4j | LangChain / LangGraph (Python) | 自研 `RestClient`/`WebClient` |
| --- | --- | --- | --- | --- |
| 生态归属 | Spring 官方团队维护 | 独立开源 Java 社区 | Python AI 生态主流 | 零第三方 AI 框架 |
| Spring Boot 集成度 | 原生 Auto-Configuration | 需引入 starter 适配 | 需跨语言 RPC / HTTP 拆服 | 原生但需自建全部抽象 |
| 典型单次框架开销 (ms) | 1.0 - 4.0 | 0.8 - 3.5 | 2.5 - 12.0 | 0.2 - 0.8 |
| 复杂有状态图编排 | 较弱（需配合状态机/自研） | 提供基础 Agentic 抽象 | 强（LangGraph 原生） | 完全手写 |
| MCP 与 OTel 支持 | 官方 Starter + Micrometer 原生 | 支持 MCP 与监听器 | 生态最全 | 需手写协议与埋点 |
| 向量库适配数量 | 20+ 主流库 | 25+ 主流库 | 70+ | 按需手写 |
| 最佳适用场景 | 政企/金融/存量 Spring 微服务 | 非 Spring Java（Quarkus）或轻量 `AiServices` | 复杂多分支 Agent / 离线评测 | 单一极简接口、极致性能 |

务实混合架构在大型企业最常见：**Java + Spring AI 负责在线业务网关、RBAC 权限、SSE 推送、事务工具与合规审计；Python 负责复杂非结构化文档解析、离线 `EDD` 评测与前沿模型实验**，二者通过 HTTP/gRPC 或消息队列解耦。

## 三、可运行代码与配置样例

下面给出 Spring Boot 3.4+ 与 Spring AI 1.0+ 的核心业务封装，演示四个生产关键点：结构化 `record` 输出、RAG 强制租户 ACL 过滤、`@Tool` 通过 `ToolContext` 获取可信身份、以及 SSE 流式断开时的上游取消钩子。

```java
package com.example.ai.support;

import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.chat.client.advisor.vectorstore.QuestionAnswerAdvisor;
import org.springframework.ai.chat.model.ToolContext;
import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.ai.vectorstore.SearchRequest;
import org.springframework.ai.vectorstore.VectorStore;
import org.springframework.http.codec.ServerSentEvent;
import org.springframework.stereotype.Component;
import org.springframework.stereotype.Service;
import reactor.core.publisher.Flux;

// 1. 强类型 Output Contract（reasoning 前置提升分类准确率）
public record TicketDecision(
    String reasoning,
    String intent,          // policy_qa | order_query | create_ticket
    boolean requiresHuman,
    List<String> citedDocIds
) {}

// 2. 受控只读工具：绝不从模型参数接收 tenantId / userId
@Component
class OrderReadTools {

    @Tool(name = "get_order_status", description = "查询当前登录用户本人名下的订单状态，仅只读")
    public Map<String, Object> getOrderStatus(
        @ToolParam(description = "业务订单号，如 ORD-202601") String orderId,
        ToolContext toolContext
    ) {
        String tenantId = (String) toolContext.getContext().get("tenantId");
        String userId = (String) toolContext.getContext().get("userId");
        if (tenantId == null || userId == null) {
            return Map.of("error_code", "UNAUTHORIZED", "message", "缺少可信身份上下文");
        }
        // 实际生产此处调用带行级权限校验的 OrderService
        return Map.of("orderId", orderId, "tenantId", tenantId, "status", "SHIPPED");
    }
}

// 3. AI 应用服务层
@Service
public class SupportAiService {

    private final ChatClient chatClient;
    private final VectorStore vectorStore;
    private final OrderReadTools orderReadTools;

    public SupportAiService(ChatClient.Builder builder, VectorStore vectorStore, OrderReadTools tools) {
        this.chatClient = builder
            .defaultSystem("你是企业客服助手。仅依据检索到的制度文档或工具返回作答，缺失依据时明确拒答。")
            .build();
        this.vectorStore = vectorStore;
        this.orderReadTools = tools;
    }

    public TicketDecision triage(String question, String tenantId, String role) {
        // ACL 前置过滤表达式：禁止全局召回后再靠 Prompt 掩盖
        String aclExpr = String.format("tenantId == '%s' && allowedRole == '%s'", tenantId, role);
        QuestionAnswerAdvisor ragAdvisor = QuestionAnswerAdvisor.builder(vectorStore)
            .searchRequest(SearchRequest.builder().topK(5).similarityThreshold(0.72).build())
            .build();

        return chatClient.prompt()
            .user(question)
            .advisors(ragAdvisor)
            .advisors(spec -> spec.param(QuestionAnswerAdvisor.FILTER_EXPRESSION, aclExpr))
            .call()
            .entity(TicketDecision.class);
    }

    public Flux<ServerSentEvent<String>> streamAnswer(String question, String tenantId, String userId) {
        return chatClient.prompt()
            .user(question)
            .tools(orderReadTools)
            .toolContext(Map.of("tenantId", tenantId, "userId", userId))
            .stream()
            .content()
            .bufferTimeout(8, Duration.ofMillis(60)) // 微批聚合降低网络帧与前端渲染抖动
            .map(chunks -> ServerSentEvent.builder(String.join("", chunks)).event("message.delta").build())
            .timeout(Duration.ofSeconds(30))
            .doOnCancel(() -> {
                // 记录客户端取消事件，Reactor 取消信号将向下游 WebClient 传播以中止上游 HTTP
            });
    }
}
```

配套 `application.yml` 关键治理配置（接模型网关、MCP Client 与 Micrometer/OTel 观测）：

```yaml
spring:
  threads:
    virtual:
      enabled: true                    # JDK 21+ 虚拟线程保护 MVC 同步调用
  ai:
    openai:
      base-url: https://llm-gateway.internal.example.com/v1
      api-key: ${LLM_GATEWAY_TOKEN}
      chat:
        options:
          model: qwen-max-latest
          temperature: 0.1
          max-tokens: 1024
    mcp:
      client:
        enabled: true
        request-timeout: 10s
        toolcallback:
          enabled: true
    chat:
      observations:
        include-prompt: false          # 生产默认关闭明文上报，防止 PII 泄漏到监控系统
        include-completion: false
management:
  tracing:
    sampling:
      probability: 0.2                 # 生产按比例采样，异常链路强制 100% 保留
```

## 四、生产踩坑与线上排障清单

| 线上现象 | 常见根因 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| 高并发下普通业务接口也全部超时 | 在默认 Tomcat 200 线程池中同步阻塞等待 15 秒的慢 LLM 响应 | `tomcat.threads.busy`、`http.server.requests` | 开启 JDK 21 虚拟线程或迁移流式接口至 WebFlux，并用 Resilience4j Bulkhead 隔离并发槽位 |
| SSE 流式输出卡顿或 60 秒后中断 | Nginx 开启了默认 `proxy_buffering` 或 `proxy_read_timeout` 过短 | `sse.disconnect_before_done_rate` | 响应头加 `X-Accel-Buffering: no`，代理超时调至 120s+，定时发心跳注释帧 |
| RAG 偶发回答出其他租户或高密级文档内容 | 只在 System Prompt 中声明权限，未在 `VectorStore` 检索前注入 ACL 过滤 | `rag.acl_denied_postcheck_count` | 在 `Advisor` 中强制注入 `FILTER_EXPRESSION`，检索后按 `doc_id` 再做一次服务端权限复核 |
| 模型传入伪造 `userId` 查到他人订单 | 将 `userId`/`tenantId` 暴露为 `@ToolParam`，被 Prompt Injection 篡改 | `tool.auth_mismatch_count` | 从工具 Schema 删除身份参数，改由 `ToolContext` 注入 Spring Security 已鉴权主体 |
| `BeanOutputConverter` 偶发 JSON 解析异常 | 模型输出被 Markdown 代码块包裹或截断（`finish_reason=length`） | `llm.structured_parse_fail_rate` | 开启上游原生 JSON Schema 严格模式，校验 `finish_reason`，配置最多 1 次修复重试 |
| 监控平台出现用户手机号/银行卡明文 | 误在生产开启 `log-prompt` 或 `include-prompt: true` | 安全审计告警 | 关闭明文 Trace 开关，仅记录哈希、Token 数与脱敏摘要，高危字段前置脱敏 |
| 多轮对话 Token 费用呈二次方增长 | `MessageChatMemoryAdvisor` 未设窗口上限，且把大段工具 JSON 全部回填 | `gen_ai.client.token.usage` | 限制最近 N 轮窗口 + 远期摘要，工具返回超过阈值时截断或只保留结构化摘要 |

::: details 进阶深挖：Advisor 顺序编排、Virtual Threads vs WebFlux 与 MCP 权限边界
1. **Advisor 顺序决定安全性与账单准确性**：外层（小 `order` 值）应放 **Audit / Token 计量**（确保被护栏拦截或失败的请求也有完整审计），其次放 **输入安全护栏**（命中注入直接短路，不触发昂贵的 Embedding 检索），再放 **ChatMemory** 与 **RAG Advisor**，最内层放 **工具/输出校验**。
2. **JDK 21 Virtual Threads vs WebFlux 怎么选**：若存量系统是 Spring MVC + JPA/JDBC 阻塞驱动，且主要诉求是“别把 Tomcat 线程池拖死”，开启虚拟线程配合 `RestClient` 改造最小（注意避免在 `synchronized` 块内执行网络 IO 造成 carrier thread pinning，JDK 24 已基本消除该限制）。若系统以高并发长连接 SSE（单机数万并发流）、背压控制与流中微批聚合为核心，WebFlux + Reactor `Flux` 的内存占用与取消传播仍具优势。
3. **MCP Starter 的最小权限原则**：通过 `spring-ai-starter-mcp-client` 自动注入全部远端工具极易扩大攻击面。生产应自定义过滤型 `ToolCallbackProvider`，按当前租户角色与任务意图动态裁剪工具清单，且所有写操作必须经过独立 [Tool Gateway](/interview/tool-gateway-security-design) 执行二次鉴权与人工确认。
:::

## 五、延伸阅读与关联实验

- [Spring AI / Java AI 生产化高频问答](/interview/spring-ai-production-qna)：针对 Java AI 岗的深度高频问答集
- [Java / Spring AI 生产架构系统设计面试题](/interview/java-ai-production-architecture-system-design)：企业分层、事务工具与 LLMOps 端到端蓝图
- [企业 Tool Gateway 安全执行系统设计面试题](/interview/tool-gateway-security-design)：身份委托、凭证代理与写操作确认
- [LLM 应用开发实战](/engineering/llm-app-dev)：请求全生命周期、重试、缓存与成本治理
- [模型网关与多模型路由](/engineering/llm-gateway)：统一 Key 治理、多厂商容错与租户拆账
- [MaaS 平台与模型服务治理](/engineering/maas-platform)：企业级模型接入与配额管理
- [L3-05 2026 主流框架选型](/learn/l3-advanced/05-frameworks-comparison)：跨语言框架综合选型

## 六、高频面试追问

**Q1：Spring AI 相比团队自己用 `RestClient` / `WebClient` 封装 HTTP 有什么真实收益？**
初期调单一厂商接口手写 HTTP 确实更快，但业务扩展到第 2 个模型、RAG、流式 SSE 与多租户审计时，手写方案会在各服务重复造轮子。Spring AI 把 `ChatClient`、`Advisor`、`VectorStore`、`@Tool` 与 Micrometer 观测统一纳入 Spring Boot 自动装配与依赖注入体系，让 LLM 能力能像数据库和 Redis 一样被标准化治理。

**Q2：Spring AI 和 LangChain4j 怎么选？**
如果团队核心资产是 Spring Boot 3 微服务，看重官方长期维护、Spring Security / Actuator / Micrometer 一致性以及 MCP Boot Starter，优先选 Spring AI。如果团队使用 Quarkus/Helidon 等非 Spring 框架，或特别喜欢 LangChain4j 的声明式 `@AiService` 接口风格与某些特定向量库插件，则可选 LangChain4j。无论选哪家，业务层都应保留一层薄 Service 封装隔离。

**Q3：大模型响应动辄 5 到 20 秒，Java 服务如何避免线程池被打满？**
三层防线：第一，并发模型解耦，高并发 SSE 优先用 WebFlux，传统 MVC 阻塞栈开启 JDK 21 虚拟线程或使用独立异步线程池；第二，舱壁隔离（Bulkhead），为 AI 调用单独限制最大并发数与排队深度，禁止与核心交易共用线程池；第三，全链路超时、熔断与降级（超时切备用小模型、返回 FAQ 或转人工）。

**Q4：企业知识库用 Spring AI 做 RAG，如何彻底防止跨租户越权？**
绝不能“先全局向量召回 Top-K，再在 Prompt 里要求模型忽略无权文档”。正确做法是入库时为每个 Chunk 绑定 `tenantId`、`role`、`deptId` 与 `docVersion` 元数据；查询时从 Spring Security 上下文（而非前端传参）构造 `Filter.Expression` 做检索前硬过滤；召回后在服务端对 `doc_id` 做二次 ACL 校验，最后才拼接到 `Context Window`。

**Q5：为什么不能把 `userId` 作为 `@ToolParam` 让模型自己传给工具？**
因为模型输出属于不可信输入。一旦用户通过 Prompt Injection 诱导模型把 `userId` 改成他人 ID，工具就会发生水平越权。可信身份（`tenantId`、`userId`、权限范围、审批票据）必须由后端通过 `ToolContext` 隐式注入，工具方法内部只用 `ToolContext` 做数据归属校验，模型只负责传业务对象 ID（如订单号）。

**Q6：Spring AI 流式输出里，客户端突然断开连接怎么办？**
在 WebFlux 中，前端断开 SSE 会触发 Reactor 的 `cancel` 信号，应确保 `WebClient` 链路正确传播取消以中止上游推理（或按业务策略进入短期断连宽限期支持续传，区分“网络抖动断连”与“用户主动点击停止”）。在传统 MVC `SseEmitter` 中，则要显式注册 `onCompletion`、`onTimeout` 和 `onError` 回调释放上游句柄与并发槽位。

**Q7：Spring AI 项目接入企业可观测性时，怎么平衡排障需求与数据合规？**
默认开启 Micrometer/OTel 的结构化元数据指标：`trace_id`、`tenant_id`、`model`、`prompt_version`、TTFT、总耗时、输入/输出 Token、`tool_name`、`finish_reason` 与错误码；默认关闭 `include-prompt` 与 `include-completion` 明文上报。需要定位 bad case 时，通过受控脱敏流水线将哈希与脱敏样本写入带 RBAC 审计的独立评测库。
