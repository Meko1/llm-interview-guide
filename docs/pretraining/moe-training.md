---
title: "MoE 训练与专家并行"
stageId: l4-mastery
trackRole: deep-dive
order: 124
difficulty: 精通
readingTime: 22 分钟
updated: "2026-12"
prerequisites:
  - text: MoE 混合专家模型架构基础
    link: /basics/moe
  - text: 分布式训练与 5D 并行编排
    link: /pretraining/distributed-training
  - text: AI 训练集群与网络通信
    link: /pretraining/ai-infra-networking
outcomes:
  - 掌握专家并行（EP）的两次 AllToAll 通信开销建模、节点限域路由与 DualPipe 重叠原理
  - 对比经典 Auxiliary Loss 与 DeepSeek aux-loss-free 偏置均衡的梯度影响与调参边界
  - 理解 Token Dropping 与 Dropless（Grouped GEMM）路由权衡及 FP8 量化分发工程细节
---

# MoE 训练与专家并行

> MoE 的模型结构原理（稀疏门控直觉、细粒度专家划分、共享专家作用与代表模型对比）请阅读姊妹篇 [MoE 混合专家模型](/basics/moe)。本文聚焦**训练系统与专家并行（EP）工程视角**：剖析负载均衡机制、Token Dropping vs Dropless 路由、AllToAll 通信瓶颈、FP8 Grouped GEMM 与 DualPipe 计算通信重叠。

## 一、问题定义与 2025-2026 现状校准

稀疏 MoE（Mixture of Experts）通过「大总参、小激活算力」打破了稠密模型的算力与容量强绑定。以 DeepSeek-V3（671B 总参 / 37B 激活，每层 256 路由专家 + 1 共享专家，激活 Top-8）与 Qwen3-MoE 为代表，MoE 已成为 2025-2026 年前沿基座的主流架构。

但 MoE 把稠密模型省下来的 **FLOPs**，部分转移到了**显存容量、动态负载均衡与 AllToAll 通信**三个训练系统难题上：

1. **离散路由的梯度与坍缩问题**：Top-K 选择本身不可导，梯度只能借由被选专家的门控权重 $g_i$ 回传。训练早期容易出现「马太效应」——热门专家持续获得更多 token 和更新，冷门专家饿死，最终发生**专家坍缩（Expert Collapse）**。
2. **从 AllReduce 变为两次 AllToAll**：专家按 EP 切分到不同 GPU 后，token 必须先经 **Dispatch AllToAll** 路由至目标专家卡，计算完再经 **Combine AllToAll** 传回原卡。任意一张卡负载过重都会制造全局同步木桶效应。
3. **2025-2026 工程范式升级**：主流配方已从早期「固定容量因子 + 丢弃 token + 大权重 aux-loss」演进为 **aux-loss-free 动态偏置均衡 + Dropless Grouped GEMM + 节点限域路由 + FP8 Dispatch + DualPipe 通信计算重叠**。

## 二、核心机制、架构与选型对比

### 2.1 路由器与负载均衡算法演进

对输入 token 隐状态 $x_t \in \mathbb{R}^h$，路由器计算与 $N$ 个专家的亲和度分数 $s_{i,t}$（传统用 `softmax`，DeepSeek-V3 等细粒度 MoE 改用 `sigmoid` 后对 Top-K 归一化以解耦专家间竞争）：

$$s_{i,t} = \text{Softmax}_i(x_t W_g) \quad \text{或} \quad s_{i,t} = \sigma(x_t W_g), \quad y_t = x_t + \sum_{i \in \text{TopK}(s_t)} g_{i,t} \cdot E_i(x_t)$$

**经典 Auxiliary Loss（GShard / Switch Transformer）**：惩罚各专家实际分配占比 $f_i$ 与平均路由概率 $P_i$ 的内积：

$$\mathcal{L}_{aux} = \alpha \cdot N \cdot \sum_{i=1}^{N} f_i \cdot P_i, \qquad \mathcal{L}_z = \frac{1}{B} \sum_{t=1}^{B} \left(\log \sum_{i=1}^{N} e^{z_{i,t}}\right)^2$$

其中 router z-loss $\mathcal{L}_z$（ST-MoE 提出）用于抑制门控 logits 绝对值漂移，防止 softmax/指数溢出。但 $\mathcal{L}_{aux}$ 的根本缺陷在于**梯度冲突**：$\alpha$ 过大强行把语义不同的 token 塞给冷门专家，损害主任务困惑度；$\alpha$ 过小则压不住坍缩。

**无辅助损失偏置均衡（Aux-Loss-Free，DeepSeek-V3）**：为每个专家维护独立偏置项 $b_i$。关键细节在于 **$b_i$ 仅参与 Top-K 路由选择，不参与最终加权系数 $g_{i,t}$ 计算**，也不引入反传梯度：

$$i \in \text{TopK}\!\left(\{s_{j,t} + b_j\}_{j=1}^{N},\ K\right), \qquad b_i \leftarrow b_i + \gamma \cdot \text{sign}\!\left(\bar{c} - c_i\right)$$

每步统计各专家命中 token 数 $c_i$ 与 batch 均值 $\bar{c}$：过载专家（$c_i > \bar{c}$）下调 $b_i$，欠载专家上调 $b_i$（典型步长 $\gamma \approx 10^{-3}$，退火末期设为 $0$ 冻结路由）。为防止**单条序列内**出现极端偏斜，仍可辅以极小权重的序列级均衡损失（$\alpha_{seq} \approx 10^{-4}$）。

| 均衡 / 路由策略 | 核心机制 | 是否干扰主任务梯度 | Token 丢弃 | 跨机通信友好度 | 典型代表 |
| --- | --- | --- | --- | --- | --- |
| GShard Aux Loss | 惩罚 $N \sum f_i P_i$ | 是（需精调 $\alpha$） | 可选 | 一般 | Switch / Mixtral |
| Aux-Loss-Free Bias | 仅在 Top-K 选择加动态偏置 $b_i$ | 否（主梯度纯净） | 无（配 Dropless） | 高 | DeepSeek-V3 |
| Expert Choice | 由专家反选 Top-C 个 token | 否 | 隐式（部分 token 零专家） | 极高（负载绝对均分） | EC-MoE（因果推理难适配） |
| Node-Limited Routing | 限制每 token 最多发往 $M$ 个节点 | 轻微约束搜索空间 | 无 | 极高（上界锁定） | DeepSeek-V3（$M=4$） |

### 2.2 Token Dropping vs Dropless 路由对比

在固定容量模式下，每专家单 batch 容量为 $C = \text{CF} \cdot \frac{T \cdot K}{N}$（$\text{CF}$ 为容量因子，常见 `1.0 - 1.5`）。超出 $C$ 的 token 被丢弃并经残差直连跳过该层。

| 对比维度 | Token Dropping（静态容量） | Dropless（MegaBlocks / Grouped GEMM） |
| --- | --- | --- |
| 张量形状 | 静态规整 `[E, C, h]`（易编译） | 动态变长 ragged tensor（按 token 排布） |
| 质量影响 | 高 $\text{CF}$ 浪费算力；低 $\text{CF}$ 丢弃尾部 token 损质量 | 零丢弃，长尾专业 token 完整计算 |
| 显存确定性 | 严格固定，不易因偏斜 OOM | 极端偏斜时激活显存突增，需均衡策略兜底 |
| Padding 浪费 | 欠载专家需填零计算 | 几乎零无效计算（依赖 Grouped GEMM 内核） |
| 2026 生产定位 | TPU / 静态图 XLA 场景常见 | GPU（H100/B200）主流训练与推理方案 |

### 2.3 专家并行（EP）通信链路与 DualPipe 重叠

```text
Rank r (持有 T 个 token 与 N/EP 个本地专家):
  [Attention + Router]
         │  (1) 本地 permute + FP8 量化 (1 B/elem)
         ▼
  [AllToAll Dispatch] ─── 跨节点走 IB (节点限域 <= M 节点), 机内走 NVLink 转发
         │  (2) 收到各卡路由来的变长 token 集合
         ▼
  [Grouped GEMM (FP8)] ── 同时并行计算 Shared Expert (零 AllToAll 依赖!)
         │  (3) 反量化 / 加权准备
         ▼
  [AllToAll Combine]  ─── 按原索引归还并按 g_{i,t} 加权求和 (通常 BF16 累加保精度)
         ▼
  [Residual Add + Next Layer]
```

**三项核心通信压缩与隐藏技巧**：
1. **FP8 Dispatch 量化**：Dispatch 阶段将 token 激活从 BF16（2 B）量化为 FP8（1 B）连同小尺寸 block scale 发送，直接把分发通信量砍半；Combine 阶段为保证多专家加权求和精度，通常保留 BF16（或 FP32 规约）。
2. **分层转发 + 节点限域（Node-Limited）**：若跨 8 节点部署 `EP=64`，每个 token 若命中同一目标节点的多个专家，**只在 IB 上发送 1 份副本**到该节点代理卡，再由机内 NVLink（带宽约 IB 的 8-9 倍）广播至具体 GPU。限制每 token 最多命中 $M=4$ 节点后，跨机流量上限与专家数 $N$ 解耦。
3. **Shared Expert 与 DualPipe 重叠**：共享专家不需要 AllToAll，天然与 Dispatch/Combine 重叠；进一步采用 **DualPipe**（见 [分布式训练与 5D 并行编排](/pretraining/distributed-training)）把 micro-batch A 的 AllToAll 与 micro-batch B 的 Attention/MLP 交错执行，可将跨机通信几乎完全隐藏。

### 2.4 稠密模型 AllReduce vs MoE AllToAll

| 对比维度 | 稠密模型 DP / TP（AllReduce） | MoE 专家并行 EP（AllToAll） |
| --- | --- | --- |
| 传输内容 | 参数梯度或完整隐状态 | 按路由表动态切分的稀疏 token 切片 |
| 消息均衡性 | 各 rank 严格等长 | 随路由分布动态波动，偏斜即成木桶 |
| 单层通信次数 | TP 前反向各 2 次；DP 每步 1 次 | 每 MoE 层前向 2 次 + 反向 2 次（共 4 次） |
| 网络拥塞模式 | 规则 Ring / Tree | 突发多对多 Incast，极易触发 IB/RoCE 拥塞 |

## 三、可运行代码 / 配置样例与量化算例

### 3.1 Aux-Loss-Free 节点限域路由器与 EP 通信模拟器

以下 Python 脚本可独立运行（仅需 `numpy`），演示 **DeepSeek 风格 sigmoid 路由 + 动态偏置更新 + 节点限域 Top-K**，并输出负载偏斜度（`max / mean`）与每层 AllToAll 理论耗时对比。

```python
import numpy as np


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -20.0, 20.0)))


class AuxLossFreeRouter:
    """演示无辅助损失动态偏置均衡 + 节点限域路由 (Node-Limited Top-K)."""

    def __init__(
        self,
        num_experts: int = 256,
        num_nodes: int = 8,
        top_k: int = 8,
        max_nodes_per_token: int = 4,
        bias_lr: float = 0.002,
    ):
        assert num_experts % num_nodes == 0
        self.num_experts = num_experts
        self.num_nodes = num_nodes
        self.experts_per_node = num_experts // num_nodes
        self.top_k = top_k
        self.max_nodes = max_nodes_per_token
        self.bias_lr = bias_lr
        self.bias = np.zeros(num_experts, dtype=np.float32)

    def route(self, logits: np.ndarray, update_bias: bool = True) -> dict:
        # logits: [num_tokens, num_experts]
        scores = sigmoid(logits)  # 原始亲和度 (用于最终加权, 不含 bias)
        biased = scores + self.bias[None, :]  # 仅用于选择 Top-K

        num_tokens = logits.shape[0]
        # 1) 节点限域: 每个节点取 top-2 biased 分数之和作为节点得分, 仅保留前 M 节点
        grouped = biased.reshape(num_tokens, self.num_nodes, self.experts_per_node)
        top2_per_node = np.partition(grouped, -2, axis=-1)[..., -2:].sum(axis=-1)
        keep_nodes = np.argpartition(top2_per_node, -self.max_nodes, axis=-1)[:, -self.max_nodes :]

        mask = np.zeros((num_tokens, self.num_nodes), dtype=bool)
        np.put_along_axis(mask, keep_nodes, True, axis=-1)
        masked_biased = np.where(np.repeat(mask, self.experts_per_node, axis=-1), biased, -1e9)

        # 2) 在候选节点内选 Top-K 专家
        topk_idx = np.argpartition(masked_biased, -self.top_k, axis=-1)[:, -self.top_k :]
        topk_raw = np.take_along_axis(scores, topk_idx, axis=-1)
        gates = topk_raw / (topk_raw.sum(axis=-1, keepdims=True) + 1e-9)

        # 3) 统计负载并按符号更新偏置 (零梯度冲突)
        counts = np.bincount(topk_idx.ravel(), minlength=self.num_experts).astype(np.float32)
        mean_load = num_tokens * self.top_k / self.num_experts
        if update_bias:
            self.bias += self.bias_lr * np.sign(mean_load - counts)

        return {
            "counts": counts,
            "skew_ratio": float(counts.max() / mean_load),
            "zero_experts": int((counts == 0).sum()),
            "gate_sum_check": float(gates.sum(axis=-1).mean()),
        }


def estimate_ep_alltoall_ms(
    tokens_per_rank: int = 4096,
    hidden_dim: int = 7168,
    top_k: int = 8,
    max_nodes: int = 4,
    num_nodes: int = 8,
    dispatch_bytes: int = 1,  # FP8=1, BF16=2
    combine_bytes: int = 2,   # BF16=2
    ib_bw_gbps_per_gpu: float = 45.0,
) -> dict[str, float]:
    """估算分层转发 + 节点限域下, 单卡单 MoE 层前向跨机 AllToAll 耗时."""
    # 每 token 平均发送给 max_nodes 中位于远端的节点副本数 (每节点仅跨 IB 传 1 份)
    remote_copies = max_nodes * ((num_nodes - 1) / num_nodes)
    dispatch_mb = tokens_per_rank * remote_copies * hidden_dim * dispatch_bytes / 1e6
    combine_mb = tokens_per_rank * remote_copies * hidden_dim * combine_bytes / 1e6
    dispatch_ms = dispatch_mb / (ib_bw_gbps_per_gpu * 1e3) * 1e3
    combine_ms = combine_mb / (ib_bw_gbps_per_gpu * 1e3) * 1e3
    return {
        "dispatch_mb": dispatch_mb,
        "combine_mb": combine_mb,
        "fwd_total_ms": dispatch_ms + combine_ms,
    }


if __name__ == "__main__":
    rng = np.random.default_rng(42)
    router = AuxLossFreeRouter()
    # 模拟初始严重偏斜的专家偏好 (少数热门专家 logits 高出 +1.2)
    hot_shift = np.zeros(256, dtype=np.float32)
    hot_shift[:16] = 1.2

    for step in [1, 50, 200, 500]:
        for _ in range(step if step == 1 else 150):
            logits = rng.normal(0.0, 0.5, size=(4096, 256)).astype(np.float32) + hot_shift
            stats = router.route(logits, update_bias=True)
        print(f"iter~{step:3d} | skew(max/mean)={stats['skew_ratio']:.2f} | dead={stats['zero_experts']}")

    bf16 = estimate_ep_alltoall_ms(dispatch_bytes=2, combine_bytes=2)
    fp8 = estimate_ep_alltoall_ms(dispatch_bytes=1, combine_bytes=2)
    print(f"BF16 Fwd IB AllToAll: {bf16['dispatch_mb'] + bf16['combine_mb']:.1f} MB ({bf16['fwd_total_ms']:.2f} ms)")
    print(f"FP8  Fwd IB AllToAll: {fp8['dispatch_mb'] + fp8['combine_mb']:.1f} MB ({fp8['fwd_total_ms']:.2f} ms)")
```

### 3.2 量化算例：`N=256, K=8, h=7168, EP=64`（8 节点）单层前向跨机流量对比

| 路由与精度配置 | 每 token 跨机 IB 副本数 | 单卡前向 Dispatch | 单卡前向 Combine | 前向合计（IB 45 GB/s） | 相对朴素方案缩减 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 朴素 BF16（无节点去重） | $8 \times 7/8 = 7.0$ | `411.0 MB` | `411.0 MB` | `18.27 ms` | $1.00\times$ |
| 节点限域 $M=4$ + 分层去重（BF16） | $4 \times 7/8 = 3.5$ | `205.5 MB` | `205.5 MB` | `9.13 ms` | $2.00\times$ |
| 节点限域 $M=4$ + FP8 Dispatch | $4 \times 7/8 = 3.5$ | `102.8 MB` | `205.5 MB` | `6.85 ms` | $2.67\times$ |

*注：按单卡 `T=4096` tokens、有效 IB 单向 `45 GB/s` 估算；未计入 FP8 `1x128` 缩放因子（约占 payload 的 3%）。*

## 四、生产踩坑与线上排障清单

| 线上现象（Symptom） | 常见根因（Root Cause） | 关键观测指标（Telemetry） | 最小修复方案（Minimal Fix） |
| --- | --- | --- | --- |
| 少量专家吸收 60%+ token，其余专家梯度几乎为零（专家坍缩） | 初始 `aux_loss` 权重 $\alpha$ 过小，或 `aux-loss-free` 偏置更新步长 $\gamma$ 为 0 | 路由熵、活跃专家数、`max_load / mean_load` | 调高 $\gamma$（如 `1e-3`）或增大 $\alpha$；检查 bias 是否误加入最终 gating 权重 |
| 专家负载完全均匀，但验证集 PPL 明显差于预期 | $\alpha$ 过大导致均衡梯度压过主任务 LM 梯度，破坏专家专业化 | `aux_loss / lm_loss` 占比 > 5%、专家输出余弦相似度过高 | 改用 `aux-loss-free` 偏置更新，或将 $\alpha$ 降至主损失的 1% 以内 |
| Dropless 训练在特定 step 突然 OOM | 某一 batch 出现异常长重复文本，大量 token 涌入同一专家导致激活暴涨 | 单卡最大接收 token 数 `recv_tokens_max` | 叠加极小权重序列级均衡损失；对异常重复文档做上游清洗并预留 15% 激活缓冲 |
| 启用 FP8 Grouped GEMM 后随机出现 `NaN` 或 kernel 崩溃 | 某专家在本步收到 `0` 个 token（空专家），scale 除零或未跳过空矩阵 | `zero_token_expert_count`、FP8 `amax` 统计 | 在 Grouped GEMM 包装层显式 mask 空专家切片；对空专家填充 dummy zero 梯度防 FSDP 失步 |
| 训练中后期路由剧烈抖动，触发 loss spike | Router logits 绝对值持续漂移进入 softmax/sigmoid 饱和区 | `router_logit_abs_max`、token 路由翻转率 | 添加 router z-loss（权重 `1e-4 ~ 1e-3`）并强制 router 线性层使用 FP32 计算 |
| 扩增 EP 度后 MFU 不升反降 | 跨机 AllToAll 触发 IB/RoCE Incast 拥塞，且未与计算重叠 | NCCL AllToAll 耗时占比、RoCE ECN/PFC 暂停帧计数 | 启用节点限域 + 机内 NVLink 分层转发、FP8 dispatch 及 DualPipe/微批重叠 |
| 在线推理小 batch（BS=1-4）时吞吐极低、延迟高 | MoE 需全量加载所有专家权重，小 batch 时每 token 仅命中少数专家，严重 memory-bound | 算术强度、单卡 HBM 带宽利用率、专家平均命中数 | 推理采用大 batch 连续批处理 + PD 分离（Decode 用高 EP 凑 batch）或专家权重量化 |

::: details 进阶深挖：DeepEP 通信内核与 MoE 推理部署的显存错配
1. **为何标准 NCCL AllToAll 在 MoE 上效率不足**：MoE 在**训练/Prefill 阶段**追求高吞吐（大块连续传输，适合 NVLink + IB 异步拷贝），而在**推理 Decode 阶段**追求微秒级低延迟（每请求仅 1 个 token，消息极碎）。DeepEP 等专用内核将二者拆分：高吞吐内核用 SM 辅助的 RDMA/NVLink 流水线并支持 hook 式无 SM 占用重叠；低延迟内核则基于纯 RDMA IBGDA（GPU 发起直接网络写），将单次 dispatch 压至数十微秒。
2. **MoE 推理的显存 vs 算力错配**：671B-A37B 模型即使压到 FP8 也需约 `671 GB` 权重显存（至少 8-16 张 80 GB GPU），但单 token 计算量仅相当于 37B 稠密模型。若部署在低并发场景，大量显存与卡数被白白占用；因此生产中往往在 **Decode 集群使用大 EP（如 EP=32/64）配合超高并发 batch**，让每个专家在每步解码中都能分到足够 token 以拉高 GPU 算术强度。
3. **跨专家量化敏感度差异**：共享专家与高频路由专家对低比特（INT4）量化更敏感，低频长尾专家则易因校准集样本不足出现激活缩放失真。部署量化时建议对 router、shared expert 与 attention 保留 BF16/FP8，仅对 routed expert FFN 做 W4A16/FP8 压缩。
:::

## 五、延伸阅读与关联实验

- **姊妹篇（MoE 架构基础）**：[MoE 混合专家模型](/basics/moe)
- **DeepSeek-V3 / MoE 专题**：[DeepSeek 架构与训练专题](/models/deepseek)
- **多维并行与 DualPipe 编排**：[分布式训练与 5D 并行编排](/pretraining/distributed-training)
- **集群网络与 AllToAll 互联**：[AI 训练集群与网络通信](/pretraining/ai-infra-networking)
- **底层显存预算**：[分布式训练显存推导与预算](/basics/distributed-training-memory)
- **MoE 推理与量化实践**：[推理框架对比（vLLM / SGLang）](/inference/serving-frameworks) | [量化实战深入](/inference/quantization) | [模型量化生产验证手册](/interview/model-quantization-production-validation-playbook)

## 六、高频面试追问

**Q1：MoE 相比稠密模型省了什么，又把代价转移到了哪里？**
省的是**单 token 激活 FLOPs**（每 token 仅过 Top-K 专家 + 共享专家，训练和推理计算成本大幅下降）。代价转移到了四处：全量参数占用的**显存容量**、专家并行引入的 **AllToAll 通信与网络拥塞**、路由离散性带来的**负载不均与专家坍缩**，以及小 batch 推理时**专家利用率偏低**。

**Q2：DeepSeek 的 `aux-loss-free` 均衡是如何工作的？为什么比经典辅助损失效果更好？**
它为每个专家维护一个非梯度偏置 $b_i$，每步按专家实际命中数相对均值的正负符号微调（过载降偏置、欠载升偏置）。最关键的设计是 **$b_i$ 只加在 Top-K 路由选择分数上，不参与最终输出加权系数 $g_{i,t}$ 的计算**，也不向 router 反传均衡损失梯度。因此避免了经典辅助损失与语言建模主目标的梯度冲突，在实现高均衡度的同时保留了更好的困惑度。

**Q3：为什么用了 `aux-loss-free` 之后，往往还要保留一个极小的序列级均衡损失？**
动态偏置 $b_i$ 是按 **全局 batch 统计** 慢速更新的，只能保证跨大量样本的平均均衡。如果单条长序列（例如整篇代码或某小语种文档）内部所有 token 集中涌向少数专家，在推理阶段或小微批训练时仍会导致局部热点与 EP 卡顿。加入极小权重（如 $\alpha \approx 10^{-4}$）的序列级均衡损失可以在几乎不伤质量的前提下压制单序列极端偏斜。

**Q4：什么是容量因子（Capacity Factor）和 Token Dropping？为什么 2026 年 GPU 训练更偏向 Dropless？**
容量因子 $\text{CF}$ 定义每专家处理上限 $C = \text{CF} \cdot (T \cdot K / N)$，超限 token 被丢弃走残差直连。其痛点是 $\text{CF}$ 小则丢失关键 token 伤质量、$\text{CF}$ 大则 padding 计算与显存浪费严重。随着 MegaBlocks 块稀疏与 FP8 Grouped GEMM 内核成熟，GPU 端可直接高效计算变长 ragged tensor，配合 `aux-loss-free` 稳定控制偏斜，Dropless 实现了零丢弃与近零 padding。

**Q5：EP 的 AllToAll 为什么容易成为瓶颈？有哪些立竿见影的工程优化？**
每层 MoE 前反向共触发 4 次多对多 AllToAll，且消息长度随路由波动，易在机间 IB/RoCE 造成 Incast 拥塞与木桶等待。核心优化有四项：一是**节点限域路由 + 分层去重**（同节点多专家只跨 IB 传 1 份，机内 NVLink 转发）；二是 **FP8 Dispatch 量化**将分发流量减半；三是把**共享专家**与 Dispatch 重叠；四是用 **DualPipe / 异步 micro-batch** 将 AllToAll 隐藏进 Attention/MLP 计算窗口。

**Q6：MoE 训练中 Router 线性层通常用什么精度？为什么需要 router z-loss？**
即使主体矩阵采用 FP8 训练，Router 线性层与门控 softmax/sigmoid 通常仍**强制保留 FP32**。因为 router 参数量极小（算力占比可忽略），但微小数值抖动就会翻转 Top-K 离散选择并放大为剧烈的梯度噪声。router z-loss 惩罚门控 logits 的 log-sum-exp 平方，防止其绝对值无界增长导致指数溢出或路由僵化。

**Q7：为什么说 MoE 在推理部署时“并发越低越不划算”？**
MoE 的权重显存按**总参数量**刚性占用，不能随并发缩减。当并发很小（如 BS=1）时，每个 token 仍要从 HBM 搬运被激活专家的权重，甚至不同层命中不同专家导致极低的权重复用率，GPU 算术强度远低于计算拐点，呈现严重显存带宽瓶颈。只有凑够大 batch（结合 PD 分离、连续批处理与高 EP），才能让单次加载的专家权重服务多个 token，兑现 MoE 的单 token 成本优势。
