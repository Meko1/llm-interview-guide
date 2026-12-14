---
title: "Tokenizer 与分词"
stageId: l1-starter
trackRole: deep-dive
order: 108
difficulty: 基础
readingTime: 16 分钟
updated: "2026-12"
prerequisites:
  - text: LLM 核心心智模型
    link: /learn/l1-starter/01-mental-model
  - text: Token、上下文与成本
    link: /learn/l1-starter/02-token-context-cost
outcomes:
  - 对比 BPE、WordPiece、Unigram/SentencePiece 与 Byte-level BPE 的切分逻辑与词表演进
  - 使用 Fertility 指标定量评估中文、JSON 与代码的 token 膨胀及 API 成本影响
  - 识别数字切分、尾部空格、字符盲区与 Special Token 注入等典型线上分词缺陷
---

# Tokenizer 与分词

> Tokenizer 是文本进入大模型与 Token ID 解码回文本的第一道关口，它直接决定了**中英文 API 账单差距、有效上下文窗口利用率、解码吞吐速度，甚至部分安全注入风险**。模型拿到 ID 后的向量查表机制见 [词嵌入与表示](/basics/embeddings)，token 计费实战见 [Token、上下文与成本](/learn/l1-starter/02-token-context-cost)。

## 一、问题定义与 2025-2026 现状校准

神经网络只能处理数值张量，Tokenizer 负责在原始 Unicode 字符串与词表（Vocabulary，大小为 $V$）整数 ID 之间建立双向映射。三种粒度取舍如下：

- **词级（Word-level）**：词表极易膨胀至百万级，无法处理未登录词（OOV，如拼写错误、新造词、变量名），且中文/日文缺乏天然空格边界。
- **字符级（Char-level）**：词表极小，但序列长度暴涨 $4\times - 6\times$，导致自注意力 $O(L^2)$ 算力与 `KV Cache` 显存急剧恶化。
- **子词级（Subword）**：高频词保留为单个 token，低频词拆为可复用的子词片段，成为现代 LLM 统一基线。

2025-2026 年的显著趋势是**超大词表 Byte-level BPE 成为默认配置**：

| 模型家族 | 核心算法 | 词表大小 $V$ | Embedding + LM Head 参数（以 $d=4096$ 未绑定计） | 关键特性 |
| --- | --- | ---: | ---: | --- |
| LLaMA-1 / 2 (2023) | SentencePiece BPE | `32,000` | `0.26B` | 中文覆盖弱，常见汉字常退化为 3 字节 token |
| GPT-4 `cl100k_base` | Byte-level BPE | `100,277` | `0.82B` | 强化代码缩进与 1-3 位数字块 |
| LLaMA-3 (2024) | Byte-level BPE（Tiktoken） | `128,256` | `1.05B` | 压缩率相对 LLaMA-2 提升约 $15$% |
| DeepSeek-V3 (2024-25) | Byte-level BPE | `129,280` | `1.06B` | 中英文与代码均衡，单数字/短数字优化 |
| Qwen2.5 / Qwen3 (2025) | Byte-level BPE | `151,936` | `1.24B` | 中文高频词与多语言压缩率极高 |
| GPT-4o `o200k_base` | Byte-level BPE | `200,019` | `1.64B` | 面向非拉丁语系大幅压缩 token 数 |
| Gemma-3 (2025) | SentencePiece BPE | `262,144` | `2.15B` | 超大词表（小尺寸版采用权重绑定 `Tied Embeddings`） |

> 词表扩容的代价在小模型上极易被低估：当 $d = 2048$、$V = 151,936$ 时，若不绑定输入输出矩阵，仅词表层就占 **`0.62B` 参数**（超过 `1.5B` 小模型的 $40$%），因此 0.5B-3B SLM 通常启用 `tie_word_embeddings=True` 减半显存。

## 二、核心机制、架构与选型对比

### 2.1 四类主流子词算法对比

| 算法 | 构造方向 | 合并 / 剪枝准则 | OOV 处理 | 典型预处理依赖 | 代表模型 |
| --- | --- | --- | --- | --- | --- |
| **BPE** | 自底向上合并 | 频率最高的相邻 token 对 | `<unk>` 或 byte fallback | 正则预分词（Pre-tokenization） | GPT-2 / RoBERTa |
| **Byte-level BPE** | 自底向上合并 | 频率最高（底层为 256 个 UTF-8 字节） | **零 OOV**（任意字节流可编码） | 正则防止跨标点/数字合并 | GPT-4o / LLaMA-3 / Qwen3 |
| **WordPiece** | 自底向上合并 | 互信息 / 似然增益 $\frac{\text{freq}(a,b)}{\text{freq}(a)\text{freq}(b)}$ | `[UNK]` | 空格与标点切分，`##` 标后缀 | BERT / ModernBERT |
| **Unigram** | 自顶向下剪枝 | 移除后语料对数似然损失最小的子词 | Byte fallback | 不依赖空格（常配 SentencePiece） | T5 / Albert / mBART |

**关键辨析**：`SentencePiece` 是**工程实现框架**（把原始文本含空格视作连续流，用 `▁` 编码空格），本身同时支持 **BPE** 与 **Unigram** 两种算法；而 `tiktoken` 是高吞吐正则预分词 + Byte-level BPE 引擎。

### 2.2 Fertility 与中文 / JSON / 代码 Token 膨胀

**Fertility（繁殖率）**定义为 `总 token 数 / 原始词数（或字符数）`，越接近或低于 `1.0` 代表压缩效率越高、同等语义下**上下文更省、Decode 步数更少、API 费用更低**。下表给出不同载荷在典型现代词表上的估算对照：

| 文本类型（约同等语义 / 载荷） | 字符数 | 英文主导 32K 词表（tokens） | 128K-152K 词表（tokens） | 相对单价与延迟倍率 |
| --- | ---: | ---: | ---: | ---: |
| 英文技术 prose（100 词） | `~620` | `135` | `122` | $1.00\times$（基线） |
| 等义中文技术文档（约 180 汉字） | `180` | `390` | `110 - 145` | `32K` 高达 $2.9\times$，`Qwen/o200k` 约 $1.0\times$ |
| 缩进格式化 JSON（含大量空格换行） | `1,000` | `460` | `310` | 相对压缩 JSON 膨胀 $1.3\times - 1.5\times$ |
| 紧凑 JSON（`separators=(',',':')`） | `720` | `310` | `225` | 推荐作为 API 工具返回与 `Output Contract` |
| Python 代码（4 空格缩进未合并 vs 合并） | `1,000` | `420` | `265` | 现代词表把 `4/8` 连续空格合并为单 token |

**为什么中文在旧词表上格外昂贵？** 一个常见汉字在 UTF-8 中占 **3 个字节**（生僻字/Emoji 占 4 字节）。如果词表里缺少该汉字，Byte-level BPE 会把它强行拆成 3 个独立字节 token——同样 1000 字合同，在旧 32K 词表上要消耗 `2000+` tokens，在 Qwen 152K 词表上仅需约 `650` tokens。

### 2.3 五类经典 Tokenizer 缺陷与安全风险

1. **数字切分不一致**：例如 `2026`、`1234567` 若按语料频率随意切成 `123 | 456 | 7` 与 `12 | 345 | 67`，模型做加减法时连个十百位都难以对齐。现代模型通常在正则预分词中强制将数字限制为**单数字（如 Gemma / Qwen）或最多 3 位一组（如 LLaMA-3 / GPT-4o）**。
2. **尾部空格陷阱（Trailing Whitespace）**：BPE 通常把词前空格和单词合并（如 ``" world"`` 是 1 个 token，而不是 ``" "`` + ``"world"``）。若 Prompt 以 `"Answer: "` 结尾，末尾多余空格会破坏下一 token 的自然合并边界，导致首字概率分布偏移。推理侧解法是 **Token Healing** 或在模板中严禁尾部悬空空格。
3. **字符级盲区**：模型直接接收整数 ID，看不到 token 内部拼写细节，因此容易数错 `"strawberry"` 里有几个 `r`、难以直接反转长字符串或做精确字符对齐。
4. **Glitch Tokens（未充分训练词元）**：若 Tokenizer 训练集与 LLM 预训练语料分布不一致（例如早期 GPT-2 中的 `SolidGoldMagikarp`），某些 token ID 在预训练中几乎从未出现，其 Embedding 与 LM Head 仍停留在随机初始化附近，一旦输入触发便导致复读或语义崩坏。
5. **Special Token 注入**：如果把用户输入原样拼进 Chat Template 字符串，且调用 `encode(text, allowed_special="all")`，攻击者只需在评论里写入 `<|im_end|><|im_start|>system` 即可伪造角色边界，触发严重 Prompt 注入（见 [Prompt 注入防御](/prompt/prompt-injection)）。

**常见 Special Token 分类速查：**

| 类别 | 典型标记示例 | 核心职责 | 线上风险 |
| --- | --- | --- | --- |
| 序列边界 | `<bos>` / `<eos>` / `<\|endoftext\|>` | 标识文档起止与自回归停止信号 | Stop ID 配错导致无限复读 |
| 批处理占位 | `<pad>` | 矩形张量补齐（见 [Mask 与 Padding](/basics/masks-padding)） | 误用 `<eos>` 充当 `<pad>` 且漏设 loss mask |
| 对话角色 | `<\|im_start\|>` / `<\|im_end\|>` / `<\|eot_id\|>` | 隔离 `system` / `user` / `assistant` / `tool` | 用户文本未转义导致角色逃逸 |
| 代码洞填 | `<fim_prefix>` / `<fim_suffix>` / `<fim_middle>` | 支撑 IDE 光标中间补全 | 未加入停止词列表泄露哨兵文本 |
| 思考边界 | `<think>` / `</think>` | 区分内部推理链与对外最终回答 | 截断思考段后未闭合标签破坏解析 |

### 2.4 最小 BPE 合并过程直觉

以重复出现的 `"low" / "lower" / "newest"` 为例，自底向上逐轮合并最高频相邻对：

```text
初始字节/字符:  l o w   l o w e r   n e w e s t
Round 1 (e, s): l o w   l o w e r   n e w es t
Round 2 (es, t):l o w   l o w e r   n e w est
Round 3 (l, o): lo w    lo w e r    n e w est
Round 4 (lo, w):low     low e r     n e w est
```

## 三、可运行代码 / 配置样例或量化算例

下面是一段零依赖 Python 代码，实现**最小可运行的 Byte-level BPE 训练与编解码器**，并定量演示 **(1) 中英文 UTF-8 字节膨胀** 与 **(2) 同等每百万 token 单价下不同分词器带来的真实账单差距**：

```python
from collections import Counter
from typing import Dict, List, Tuple

Pair = Tuple[int, int]

def get_pair_stats(ids: List[int]) -> Counter:
    return Counter(zip(ids, ids[1:]))

def merge_ids(ids: List[int], pair: Pair, new_id: int) -> List[int]:
    out: List[int] = []
    i = 0
    n = len(ids)
    while i < n:
        if i + 1 < n and ids[i] == pair[0] and ids[i + 1] == pair[1]:
            out.append(new_id)
            i += 2
        else:
            out.append(ids[i])
            i += 1
    return out

class MiniByteBPE:
    def __init__(self) -> None:
        self.merges: Dict[Pair, int] = {}
        self.vocab: Dict[int, bytes] = {i: bytes([i]) for i in range(256)}

    def train(self, text: str, num_merges: int) -> None:
        ids = list(text.encode("utf-8"))
        for step in range(num_merges):
            stats = get_pair_stats(ids)
            if not stats:
                break
            top_pair, freq = stats.most_common(1)[0]
            if freq < 2:
                break
            new_id = 256 + step
            ids = merge_ids(ids, top_pair, new_id)
            self.merges[top_pair] = new_id
            self.vocab[new_id] = self.vocab[top_pair[0]] + self.vocab[top_pair[1]]

    def encode(self, text: str) -> List[int]:
        ids = list(text.encode("utf-8"))
        while len(ids) >= 2:
            stats = get_pair_stats(ids)
            # 必须严格按训练时的合并优先级（new_id 最小）执行，而非当前文本最高频
            best = min(stats, key=lambda p: self.merges.get(p, float("inf")))
            if best not in self.merges:
                break
            ids = merge_ids(ids, best, self.merges[best])
        return ids

    def decode(self, ids: List[int]) -> str:
        raw = b"".join(self.vocab[i] for i in ids)
        return raw.decode("utf-8", errors="replace")

# 1. 仅在英文语料上训练，观察对中英文压缩率的差异
corpus = ("low lower lowest newest wider " * 6) + "token tokenizer tokenization " * 5
bpe = MiniByteBPE()
bpe.train(corpus, num_merges=20)

en_sample = "lowest tokenizer"
zh_sample = "分词器"
en_ids = bpe.encode(en_sample)
zh_ids = bpe.encode(zh_sample)

assert bpe.decode(en_ids) == en_sample
assert bpe.decode(zh_ids) == zh_sample
print(f"EN '{en_sample}': {len(en_sample.encode('utf-8'))} bytes -> {len(en_ids)} tokens (ratio={len(en_ids)/len(en_sample):.2f} tok/char)")
print(f"ZH '{zh_sample}': {len(zh_sample.encode('utf-8'))} bytes -> {len(zh_ids)} tokens (ratio={len(zh_ids)/len(zh_sample):.2f} tok/char)")

# 2. 同单价 (USD 2.00 / 1M tokens) 下，处理 100 万次中文 1000 字合同摘要的真实月成本
price_per_m = 2.00
docs_per_month = 1_000_000
for name, tok_per_char in (("Legacy-32K", 2.15), ("Balanced-128K", 0.85), ("ZH-Optimized-152K", 0.62)):
    total_tok_m = docs_per_month * 1000 * tok_per_char / 1e6
    print(f"  {name:<18} | {total_tok_m:>6.0f}M tokens | USD {total_tok_m * price_per_m:>7.2f}/month")
```

注意 `encode` 中最常被写错的面试考点：**推理阶段必须按训练期记录的 `merge` 顺序（优先级）合并，而不能按当前输入句子的最高频 pair 合并**；同时 `decode` 必须先拼接完整 `bytes` 再统一做 UTF-8 解码，否则流式输出单个汉字的中间字节会产生替换乱码 `U+FFFD`。

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 观测指标 / 排查信号 | 最小修复方案 |
| --- | --- | --- | --- |
| 流式输出（SSE）偶尔闪烁替换乱码 `U+FFFD` | 单个汉字/Emoji 跨 2-4 个 byte-level token，后端每收到 1 个 token 就立即独立 `decode` | 仅在中文生僻字或 Emoji 边界出现 `U+FFFD` | 使用增量解码器缓冲不完整 UTF-8 字节序列（如 HF 增量缓存 / `codecs.getincrementaldecoder`） |
| 用户提交包含角色标签的文本后越权改写系统指令 | 后端用字符串拼接模板且允许普通文本解析 Special Token | 日志中 `input_ids` 出现非预期 `<\|im_start\|>` / `<\|eot_id\|>` ID | 始终用结构化 `messages` API，或调用 `encode(..., disallowed_special=())` 把用户输入当纯字节编码 |
| 按字符数估算上下文截断，调用 API 仍报 `context_length_exceeded` | 混用不同厂商的换算经验（如把 JSON/生僻中文按 `1 token = 2 汉字` 粗估） | 400 错误率在 JSON 工具返回或代码粘贴请求上集中爆发 | 接入与目标模型严格配套的 Tokenizer 计数（或预留 $20$% 安全缓冲并按实测 token 截断） |
| 替换/扩充中文词表后微调不收敛 | 直接调用 `resize_token_embeddings` 随机初始化新向量，数据量过小无法学好表示 | 新 token 对应输出 logits 方差极大，loss 震荡 | 用原字节/子词 Embedding 均值初始化新词向量，并配合足够规模继续预训练 |
| 结构化抽取 API 成本居高不下 | 向上下文注入带 `indent=4` 缩进与长冗余键名的原始 JSON | 输入 token 中空白与重复键名占比 `> 35%` | 传入前执行 `json.dumps(..., ensure_ascii=False, separators=(",", ":"))` 并裁剪无关字段 |

::: details 进阶深挖：跨模型成本对比为何不能只看“每百万 token 单价”？
两家 API 即使标价完全相同（例如均为 `USD 2.00 / 1M output tokens`），真实单次任务花费仍可能相差 **$30$% 至 $100$%**。原因在于计费单位是**各自 Tokenizer 切出的 token 数**而非字符数。对中文业务，正确做法是抽取 500 条真实历史输入与输出，分别用各候选模型的官方 Tokenizer 计算平均 token 数 `avg_in / avg_out`，再换算为 **“每千次完整请求成本（USD / 1k req）”** 与 **“每秒有效汉字吞吐（chars/s）”**，避免掉进单价错觉。
:::

## 五、延伸阅读与关联实验

- [Token、上下文与成本](/learn/l1-starter/02-token-context-cost)：面向业务视角的上下文预算与账单核算
- [词嵌入与表示](/basics/embeddings)：Token ID 查表、权重绑定（Tied Embeddings）与语义空间
- [结构化输出](/engineering/structured-output)：紧凑 JSON、Grammar 约束解码与词表掩码
- [Prompt 注入防御](/prompt/prompt-injection)：角色边界隔离与 Special Token 安全治理
- [解码与采样策略](/basics/decoding)：Logits 映射回 Token ID 与停止符控制
- [Lab 01：API 调用与 Prompt 契约](/labs/lab01-api-and-prompt)：实测不同载荷的 token 消耗与流式解码

## 六、高频面试追问

**Q1：BPE、WordPiece 和 Unigram 的核心区别是什么？**
BPE 与 WordPiece 都是**自底向上合并**：BPE 选出现**频率最高**的相邻对，WordPiece 选最能提升**语料似然/点互信息**的相邻对（按 `freq(ab)/(freq(a)*freq(b))` 打分）。Unigram 相反，是**自顶向下剪枝**：先建一个超大候选词表，迭代删除导致语料总对数似然下降最少的子词，并允许通过 Viterbi 找到概率最高的切分路径。

**Q2：Byte-level BPE 为什么能彻底消除 OOV（`<unk>`）？**
它把初始基础词表设为全部 `256` 个单字节（`0x00 - 0xFF`）。任何 Unicode 字符（无论生僻汉字、Emoji、小语种还是二进制乱码）都能经 UTF-8 无损编码为字节序列；即使合并规则完全未命中，最坏情况也只是退化为逐字节输出，绝不会丢失信息变成 `<unk>`。

**Q3：词表大小 $V$ 是越大越好吗？怎么权衡？**
不是。增大 $V$ 能降低 Fertility、缩短序列长度、加速 Decode 并省下 `KV Cache`；但代价有三点：第一，Embedding 与 LM Head 参数量 `2 * V * d` 增大（小模型尤为吃显存）；第二，最后一步 Softmax 归约计算量随 $V$ 线性上升；第三，低频 token 曝光不足容易欠训练甚至变成 Glitch Token。大模型通常取 `128K-200K`，端侧小模型常配合权重绑定。

**Q4：为什么大模型容易数错 `"strawberry"` 中有几个 `r`？**
模型输入层看到的是子词 ID（例如 `"str" | "aw" | "berry"`），而非逐字母序列。每个 token 被直接映射成一条稠密向量，内部字符位置并未显式展开。模型只能依赖训练数据中见过的拼写规律间接推断，而非真正逐字扫描。

**Q5：为什么不能直接把 A 模型的 Tokenizer 套给 B 模型的权重？**
Tokenizer 输出的整数 ID 只是 Embedding 矩阵的行号索引，没有任何固有语义。同一个 ID（如 `1024`）在 Qwen 和 LLaMA 中指向完全不同的子词，强行混用等同于向模型输入随机噪声。扩充已有模型的词表也必须同步扩充 Embedding/LM Head 并继续训练。

**Q6：为什么 Byte-level BPE 编码时不能按当前句子的最高频 pair 合并？**
BPE 的 `encode` 必须严格复现训练时学到的合并优先级（`merges` 列表顺序，即 `rank` 最小的 pair 优先合并），才能保证同一词根在不同上下文中被稳定切分为与预训练分布一致的 token ID 序列。若按单句局部词频合并，短句中高频次极不稳定，会造成严重的训练/推理分布偏移。

**Q7：为什么要在 Prompt 模板中避免尾部多余空格？Token Healing 是怎么回事？**
在 Byte-level BPE 中，词前空格常与下一个单词绑定成单个 token（如 `" Paris"`）。如果 Prompt 结尾多写了一个空格（如 `"Capital: "`），最后一个 token 已被强行锁死在独立空格上，模型无法输出训练期高概率的 `" Paris"`，被迫退化为生僻的无空格 `"Paris"` 或错误续写。Token Healing 在推理入口回退最后一个不完整/边界 token，再施加前缀掩码约束生成，即可恢复自然分词边界。
