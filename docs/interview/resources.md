# 学习资源汇总

> 精选大模型应用开发与系统工程的高质量课程、书籍、开源仓库、一手官方文档与源码级实验清单。按学习阶段与技术主题分类整理，方便配合 [四阶段学习总纲](/learn/) 与 [5 套动手实验](/labs/) 使用。

## 一、核心标杆开源仓库（含实测星标基线）

以下 GitHub 仓库代表了当前社区口碑最高的系统化课程与技术合集（星标数为 2026-12-03 核验快照，标注「参考」者为公开检索整理）：

| 仓库 | 定位 | 适合阶段 | 参考星标 |
| :--- | :--- | :---: | ---: |
| [mlabonne/llm-course](https://github.com/mlabonne/llm-course) | Fundamentals / LLM Scientist / LLM Engineer 三轨路线图与 Colab（本站有[中文译本](/interview/llm-course-roadmap)） | L1 到 L4 | 85,422 |
| [NirDiamant/RAG_Techniques](https://github.com/NirDiamant/RAG_Techniques) | 高级 RAG 技巧全集：切分、查询增强、上下文丰富、融合重排与评估 | L2 到 L3 | 30,632 |
| [chiphuyen/aie-book](https://github.com/chiphuyen/aie-book) | Chip Huyen《AI Engineering》配套资料库与工程案例索引 | L2 到 L4 | 18,500 |
| [datawhalechina/llm-universe](https://github.com/datawhalechina/llm-universe) | 面向新手的中文大模型应用开发教程（API、Prompt、RAG、部署） | L1 到 L2 | 14,368 |
| [datawhalechina/all-in-rag](https://github.com/datawhalechina/all-in-rag) | Datawhale 全栈 RAG 深度教程（多模态解析、混合检索、Text2SQL、GraphRAG） | L2 到 L3 | 参考 |
| [datawhalechina/hello-agents](https://github.com/datawhalechina/hello-agents) | Datawhale AI-Native Agent 教程（自建框架、记忆、上下文工程、MCP、Agentic RL） | L3 到 L4 | 参考 |
| [datawhalechina/happy-llm](https://github.com/datawhalechina/happy-llm) | 从零实现 LLaMA 风格模型的原理与微调实践 | L2 / L4 | 参考 |
| [datawhalechina/self-llm](https://github.com/datawhalechina/self-llm) | 开源大模型微调与本地部署实战指南 | L4 | 参考 |
| [datawhalechina/llm-cookbook](https://github.com/datawhalechina/llm-cookbook) | 吴恩达 LLM 系列短课中文版 | L1 到 L2 | 参考 |
| [rasbt/LLMs-from-scratch](https://github.com/rasbt/LLMs-from-scratch) | Sebastian Raschka 从零用 PyTorch 实现 GPT 配套代码 | L2 / 原理 | 参考 |
| [DataTalksClub/llm-zoomcamp](https://github.com/DataTalksClub/llm-zoomcamp) | 10 周免费生产级 RAG 与 Agent 工程训练营 | L2 到 L3 | 参考 |
| [microsoft/generative-ai-for-beginners](https://github.com/microsoft/generative-ai-for-beginners) | 微软官方 21 节生成式 AI 入门课程 | L1 到 L2 | 参考 |
| [qufei1993/ai-agent-guide](https://github.com/qufei1993/ai-agent-guide) | 中英双语交互式 LLM / Agent / RAG 工程指南 | L1 到 L3 | 45 |

## 二、必读一手工程指南与规范（2025–2026）

| 指南 / 规范 | 来源 | 核心价值 | 对应主线 |
| :--- | :--- | :--- | :--- |
| *Building Effective Agents* | Anthropic Engineering | 划清 Workflow 与 Agent 边界，提出五大可组合编排模式 | [L3-02](/learn/l3-advanced/02-workflows-vs-agents) |
| *Effective Context Engineering for AI Agents* | Anthropic Engineering | 解释 Context Rot、注意力预算、压缩、外部笔记与子 Agent 隔离 | [L3-03](/learn/l3-advanced/03-context-and-memory) |
| *Effective Harnesses for Long-Running Agents* | Anthropic Engineering | 跨上下文窗口的初始化器、检查点与长任务状态交接 | [L4-01](/learn/l4-mastery/01-harness-and-evolution) |
| [Demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) | Anthropic Research | 结合 [Agent 评估](/agent/agent-evaluation)，对比「至少成功一次」（`pass@k`）与「每次都成功」（`pass^k`） | [L4-02](/learn/l4-mastery/02-production-evals-judge) |
| *A Practical Guide to Building Agents* | OpenAI | Run Loop、Responses API、Structured Outputs、Prompt Caching 与 Eval 驱动 | [L3-02](/learn/l3-advanced/02-workflows-vs-agents) |
| *What We Learned from a Year of Building with LLMs* | O'Reilly / Applied LLMs | Eugene Yan、Hamel Husain、Shreya Shankar、Jason Liu 等合著的生产经验宣言 | [L2-04](/learn/l2-foundation/04-eval-driven-dev) |
| Model Context Protocol (MCP) 规范 | Linux Foundation AAIF | JSON-RPC 2.0 纵向工具协议（Tools / Resources / Prompts）与 2026 无状态演进 | [L3-04](/learn/l3-advanced/04-tools-mcp-a2a) |
| Agent-to-Agent (A2A) 规范 | A2A Project | 跨厂商/跨框架 Agent 水平发现、异步任务委派与 Artifact 交换 | [L3-04](/learn/l3-advanced/04-tools-mcp-a2a) |
| OWASP Top 10 for LLM Applications (2026) & Agentic Top 10 (ASI) | OWASP | 提示注入、过度代理、隐藏上下文泄露、工具滥用、记忆投毒与级联失效 | [L4-03](/learn/l4-mastery/03-security-owasp-governance) |

## 三、必学课程与视频（按优先级）

| 优先级 | 课程 | 平台 | 说明 |
| :---: | :--- | :--- | :--- |
| P0 | ChatGPT Prompt Engineering / Building Systems with API | DeepLearning.AI | 吴恩达免费短课，快速建立 Prompt 与 API 直觉 |
| P0 | Building and Evaluating Advanced RAG / AI Agents in LangGraph / MCP | DeepLearning.AI | 紧跟 RAG、状态图 Agent、MCP 与 Evals 实操 |
| P0 | *Deep Dive into LLMs like ChatGPT*（Andrej Karpathy） | YouTube | 从语料、分词、Transformer 到 SFT 与 RLVR/R1 的全景心智模型 |
| P1 | *Stanford CS336: Language Modeling from Scratch* | Stanford | 从数据清洗、架构、分布式训练到对齐的硬核高校课 |
| P1 | Neural Networks: Zero to Hero（Karpathy） | YouTube | 手写 micrograd / makemore / GPT / Tokenizer |
| P1 | 动手学深度学习与论文精读（李沐） | B 站 | 中文免费，理论与代码结合，适合精读 Transformer 等经典论文 |
| P1 | [2026 版 LangChain / Agent / RAG 实战（尚硅谷）](https://www.bilibili.com/video/BV1rv7A6oEeP) | B 站 | 约 297 万播放（2026-12 检索），偏中文工程入门 |
| P1 | [大模型 RAG 与 Agent 智能体项目实战（黑马程序员）](https://www.bilibili.com/video/BV1yjz5BLEoY) | B 站 | 约 400 万播放（2026-12 检索），适合完整跟敲项目 |
| P2 | [Go 后端转 Agent 开发：字节 Eino 框架实战](https://www.bilibili.com/video/BV1auJw6CECD) | B 站 | 适合 Go 后端工程师切入高并发 Agent 工程 |
| P2 | Hugging Face LLM / Agents Course | huggingface.co/learn | 免费实操，配套 Transformers 生态 |

## 四、必读书籍与经典论文

### 书籍

| 书名 | 作者 / 出品 | 核心定位 |
| :--- | :--- | :--- |
| 《AI Engineering》 | Chip Huyen | 2025 旗舰教材，系统阐述基础模型应用工程、评测、RAG/Agent、微调与架构 |
| 《Build a Large Language Model (From Scratch)》 | Sebastian Raschka | 从零用 PyTorch 实现 LLM，理解底层原理首选 |
| 《Hands-On Large Language Models》 | Jay Alammar / Maarten Grootendorst | 全彩图解大模型内部机制与应用实战 |
| 《Designing Machine Learning Systems》 | Chip Huyen | 传统 ML 系统设计与数据飞轮经典，与《AI Engineering》互补 |
| 《动手学深度学习》 | 李沐等 | 中文免费在线深度学习基础教材 |

### 经典论文

- **Attention Is All You Need**（Transformer 开山）
- **GPT-3: Language Models are Few-Shot Learners**（上下文学习与涌现）
- **LoRA: Low-Rank Adaptation**（参数高效微调）
- **InstructGPT / RLHF** 与 **DPO**（偏好对齐）
- **Chain-of-Thought** 与 **ReAct**（推理与行动交替）
- **RAG** 原始论文与 **RAGAS**（检索增强与自动化评估）
- **DeepSeek-V3 / DeepSeek-R1 技术报告**（MLA、DeepSeekMoE、GRPO、RLVR）
- **LLaMA 3 / Qwen 技术报告**（现代开源基座配方）

> 读法建议：先读摘要、架构图与消融实验结论，遇到具体实现问题再回查公式与源码。

## 五、源码级深度资料与可验证微实验

以下 70+ 条一手官方文档、论文与源码切入点按工程子域归类，每条均附有可直接复现的微实验或高区分度面试题。

### 5.1 RAG、分块与向量检索

| 一手资料 | 核心要点与实验 / 面试题 |
| :--- | :--- |
| [Chroma Research：按证据 token 评估分块](https://www.trychroma.com/research/evaluating-chunking) | 按标注证据区间计算 token 级 Recall 和 IoU，区分证据覆盖与检索冗余。实验：固定检索器和 top-k，只调分块大小，对比两项指标。 |
| [Docling：结构感知分块实现](https://github.com/docling-project/docling-core/blob/main/docling_core/transforms/chunker/hybrid_chunker.py) | 从源码看结构分块如何把标题上下文算入嵌入模型的 token 预算。面试题：长标题挤占预算时，怎样保留检索线索又避免正文被截断？ |
| [Vespa：分阶段排序](https://docs.vespa.ai/en/ranking/phased-ranking#using-a-global-phase-expression) | 讲清各节点结果汇总后，如何在容器层用 `global-phase` 和 cross-encoder 重排前 N 条。实验：固定召回和前序排序，只调重排窗口，对比 nDCG@10 与 P95 延迟。 |
| [Qdrant：用稠密模型做后期交互检索](https://qdrant.tech/articles/late-interaction-models/) | 展示常规稠密编码器的逐 token 输出如何用于 MaxSim。实验：固定编码器、语料和查询集，对比均值池化单向量与逐 token 多向量的 nDCG@10 和向量存储量。 |
| [Qdrant：多条件过滤下的 ACORN](https://qdrant.tech/articles/filtered-vector-search-acorn/) | 一跳邻居不满足过滤条件时，可检查其二跳邻居，缓解严格过滤造成的漏召回。实验：固定 `hnsw_ef` 和过滤条件，以精确检索为基准，比较启用前后的 Recall@10 和 P95 延迟。 |
| [pgvector：迭代索引扫描](https://github.com/pgvector/pgvector/tree/v0.8.0#iterative-index-scans) | 解释 HNSW 先扫描候选、再过滤时为何可能返回不足 K 条。实验：在相同过滤条件下对比关闭和开启迭代扫描的 Recall@K 与 P95 延迟，以精确检索为基线。 |
| [Elasticsearch：近似 kNN 的预过滤与后过滤](https://www.elastic.co/docs/reference/query-languages/query-dsl/query-dsl-knn-query#knn-filter-post-filtering) | 解释为什么满足条件的文档明明足够，后过滤仍可能返回不足 K 条。实验：把同一条件分别放进 `knn.filter` 和外层 `bool.filter`，比较返回条数与 Recall@K。 |
| [Milvus：检索一致性](https://milvus.io/docs/consistency.md) | 讲清 `Strong` 为何等查询节点追上最新时间戳，而 `Bounded` 为何可能暂时搜不到新文档。实验：每次插入新文档后立即检索，对比两种模式的新文档命中率和 P95 延迟。 |
| [Milvus：按文档分组检索](https://milvus.io/docs/grouping-search.md) | 避免同一文档的切片挤满 Top-K：`limit` 限制文档组数，`group_size` 设定每组目标片段数。实验：固定上下文 token 预算，对比分组前后的相关文档覆盖率和证据片段召回率。 |
| [OpenSearch：解释混合检索评分](https://github.com/opensearch-project/documentation-website/blob/main/_search-plugins/search-pipelines/explanation-processor.md) | 用 `hybrid_score_explanation` 和 `explain=true` 查看各路分数如何归一化并合并。面试题：BM25 原始分更高的文档为何在融合后落后？该看哪些归一化分和权重？ |
| [OpenSearch：混合检索分页](https://opensearch.org/blog/navigating-pagination-in-hybrid-queries-with-the-pagination_depth-parameter/) | `pagination_depth` 限定每个分片、每路子查询参与融合的候选数。实验：固定查询和页大小，只调候选深度，对比深页的返回条数与排序。 |
| [Weaviate：多目标向量检索](https://docs.weaviate.io/weaviate/search/multi-vector) | 按标题和正文的命名向量并行检索，再合并距离。实验：用同一组查询对比 `minimum` 与 `average` 的 Recall@10，看仅匹配标题的候选如何换位。 |
| [LanceDB：量化索引的候选重排](https://raw.githubusercontent.com/lancedb/lancedb/main/rust/lancedb/src/query.rs) | 解释 `refine_factor` 如何扩大候选集，再用原始向量距离重排。面试题：为什么设为 `1` 能纠正候选顺序，却找不回未进入候选集的文档？ |
| [RAGChecker：按事实声明诊断 RAG](https://github.com/amazon-science/RAGChecker) | 用参考答案中的事实声明分别衡量检索覆盖率和生成对已召回证据的利用率。面试题：`claim_recall` 高而 `context_utilization` 低时，先排查哪一段？如何人工抽样确认？ |
| [MIRACL：中文与多语种检索基准](https://project-miracl.github.io/) | 用母语者标注的查询与段落相关性评估检索，不测答案生成。实验：在中文开发集上比较 BM25、mDPR 和混合检索的 nDCG@10 与 Recall@100。 |
| [eRAG：用下游任务衡量检索](https://github.com/alirezasalemi7/eRAG) | 固定生成模型，每次只给一篇候选文档，用答案得分作为文档的效用标签。面试题：两篇证据缺一不可时，逐篇打分会漏掉什么？ |
| [BRIGHT：需要推理的检索基准](https://brightbenchmark.github.io/) | 用跨领域复杂查询检验检索器能否找到字面不相似的相关文档。实验：固定语料和 BM25，对比原始查询与推理改写查询的 nDCG@10。 |
| [RGB：中英双语 RAG 鲁棒性评测](https://github.com/chen700564/RGB) | 区分有证据但混入干扰与完全缺少证据。实验：固定模型和提示，保留或替换中文问题的唯一证据，分别测回答正确率与缺证据时的拒答率。 |
| [IBM MTRAG：多轮 RAG 检索评测](https://github.com/IBM/mt-rag-benchmark/blob/main/mtrag-human/retrieval_tasks/README.md) | 同一追问提供末轮原句、历轮问题拼接和独立改写，便于隔离检索输入的影响。实验：固定 BM25，对含指代的可回答追问比较三种输入的 Recall@5。 |
| [Azure AI Search：混合检索的关键词候选深度](https://learn.microsoft.com/en-us/azure/search/hybrid-search-how-to-query) | 区分 `maxTextRecallSize`（预览）限制的 BM25 融合候选数，和 `countAndFacetMode` 控制的统计范围。面试题：为什么文档计入命中数，却没参与 RRF 排序？ |
| [Qdrant：分层多租户检索](https://qdrant.tech/documentation/manage-data/multitenancy/) | 小租户共用分片，大租户可迁到独立分片，权衡分片开销与租户隔离。实验：固定数据和流量，对比大租户迁出前后小租户的 P95 检索延迟与集群内存。 |
| [Faiss：IVF-PQ 距离表预计算](https://github.com/facebookresearch/faiss/wiki/Implementation-notes) | CPU 残差 L2 检索可预存依赖倒排列表的距离项，用内存换查询计算。实验：固定索引和 `nprobe`，切换 `use_precomputed_table`（`-1` / `1`）并调用 `precompute_table()`，比较内存和 P95 延迟。 |
| [FreshStack：技术问答检索的证据覆盖](https://arxiv.org/abs/2504.13128) | 将社区技术问答拆成答案要点，再为各点匹配技术文档或源码证据。实验：固定语料和 top-k，对比 BM25 与混合检索的要点覆盖率。 |
| [Vespa：二值向量召回与浮点查询重排](https://docs.vespa.ai/en/rag/binarizing-vectors.html) | 先用汉明距离召回，再将候选文档的符号位映射为 ±1，与浮点查询做点积，无须保留原浮点文档向量。面试题：相较纯汉明排序，这种重排保留了什么，又无法恢复什么？ |
| [OpenData Vector：对象存储上的向量检索](https://www.opendata.dev/blog/introducing-vector/) | 先找最近质心，再按倒排列表批量读取候选并打分，减少冷查询时对对象存储的逐点读取。面试题：多探测几个簇为何可能提高 Recall@10，却让冷查询 P95 变差？ |
| [Elastic：用 Block-Max WAND 加速词法召回](https://www.elastic.co/blog/faster-retrieval-of-top-hits-in-elasticsearch-with-block-max-wand) | 解释如何用倒排块的分数上界跳过进不了 Top-K 的候选，以及精确计数为何会关闭这项优化。微实验：固定索引和 BM25 查询，切换 `track_total_hits`，比较 Top-10、总命中数是否返回和 P95。 |
| [Elastic：DiskBBQ 的搜索范围](https://www.elastic.co/search-labs/blog/diskbbq-elasticsearch-introduction) | 建索引时把向量分簇并二值量化，查询用 `visit_percentage` 调整搜索覆盖的向量比例。面试题：为什么扩大重排窗口也补不回未访问簇里的近邻？ |
| [CFDA：TREC RAG 的逐句引用评测](https://trec.nist.gov/pubs/trec34/papers/cfdalab.rag.pdf) | 先为子问题生成带证据的答案，再汇总并逐句标注出处，分别衡量要点覆盖与句子支持率。实验：固定答案正文，把引用换成无关片段，观察两项分数如何变化。 |
| [RAGTruth：标注回答中的幻觉片段](https://github.com/ParticleMedia/RAGTruth) | 用起止位置标注幻觉，并用 `implicit_true` 标记正确但上下文未提供的信息。实验：固定检测器输出，对比将此类片段纳入或排除金标时的片段级 F1。 |
| [OpenSearch：用相关性标注调优混合检索](https://opensearch.org/blog/hybrid-search-optimization/) | 用有标注的查询集比较分数归一化、融合方式与权重。实验：在调参集选权重，在留出集比较所选权重与等权方案的 nDCG@10。 |
| [Vespa：按文档索引多个段落向量](https://blog.vespa.ai/semantic-search-with-multi-vector-indexing/) | 用最接近查询的段落向量衡量文档距离，按文档返回结果。实验：固定分块与向量，对比段落级 Top-K 后去重与文档级多向量检索的独立来源数和文档 Recall@K。 |
| [Qdrant：用 MMR 减少近重复召回](https://qdrant.tech/documentation/search/search-relevance/) | `candidates_limit` 决定候选池大小，`diversity` 越高越偏向与已选片段不同的候选。面试题：候选池被近重复段落占满时，为什么只调高 `diversity` 找不回遗漏的证据？ |
| [Qdrant：索引优化时的写时复制](https://qdrant.tech/articles/immutable-data-structures/) | 优化器通过代理管理旧段、重建中的段和可写段；更新旧段中的点时，先复制到可写段再修改。面试题：新旧段并存时，怎样避免检索返回同一 ID 的旧向量？ |

### 5.2 Agent、评测基准与观测治理

| 一手资料 | 核心要点与实验 / 面试题 |
| :--- | :--- |
| [METR：Agent 任务时长与成功率](https://metr.org/time-horizons/) | 用人类专家完成任务的耗时衡量难度，再拟合 Agent 的成功率。面试题：为什么 50% 成功率对应的任务时长，不等于 Agent 能自主运行的时长？ |
| [Google ADK：用模拟用户做多轮评测](https://raw.githubusercontent.com/google/adk-docs/main/docs/evaluate/user-sim.md) | 用 `ConversationScenario` 固定开场和任务目标，让模拟用户根据 Agent 的回复继续提问。实验：同一排障任务只切换用户角色，对比解决率与澄清轮数。 |
| [Harbor](https://github.com/harbor-framework/harbor) | 从源码学习如何把 Agent 任务、运行环境和评分拆开。结合 [Agent 评估与安全面试题](./agent-evaluation-safety-qna)，区分环境启动失败和任务未通过。 |
| [Inspect AI：评测断点续跑](https://inspect.aisi.org.uk/eval-sets.html) | 用专用 `log_dir` 跟踪评测进度，续跑时复用已记录的完成样本。实验：在部分样本落盘后中断，以原配置续跑，核对哪些样本未重跑。 |
| [Messier：Agent 评测的评分聚合](https://arxiv.org/html/2607.25891v1) | 保留逐项核验结果，可用同一批运行记录比较「全部通过」和按项平均得分。实验：不重跑 Agent，用两套规则重算排名，找出换位的案例。 |
| [τ²-Bench：双控对话评估](https://github.com/sierra-research/tau2-bench) | 用电信排障任务对照 Agent 自行操作与指导用户操作，衡量协作带来的难度。面试题：固定任务和模型，如何结合成功率和对话轨迹，区分诊断错误与协作失败？ |
| [WorkArena++：组合式办公任务评测](https://github.com/ServiceNow/WorkArena) | 把网页原子操作组合成办公任务，按页面或数据库状态验收。面试题：补货工单已关闭却只补齐部分商品，评分器该检查哪些状态？ |
| [ToolSandbox：按里程碑评估工具调用](https://github.com/apple-aiml-research/ToolSandbox) | 用有向无环图约束里程碑的先后，把轨迹中的中间状态纳入评分。面试题：两条轨迹最终状态相同，怎样区分「先确认再提交」和「先提交后确认」？ |
| [SWE-bench-Live：隔离解题与评分](https://github.com/microsoft/SWE-bench-Live) | 解题时只开放题面和任务镜像，测试补丁留到评分。面试题：复用评测容器时，如何防止上轮的测试补丁泄漏到下一轮解题环境？ |
| [WebArena-Verified：网页 Agent 离线评分](https://github.com/ServiceNow/webarena-verified) | 用保存的最终回答和 HAR 网络日志离线重评，无需重跑 Agent 或网站。实验：固定同一批回答和轨迹，对比两版校验器的得分，排除 Agent 行为变化。 |
| [AppWorld：按数据库状态评估 Agent](https://github.com/StonyBrookNLP/appworld) | 用任务级断言检查目标是否达成、无关数据是否被误改，不限定 API 调用路径。面试题：Agent 改对了目标歌单，却误删了另一份歌单，该怎样写断言判失败？ |
| [AgentEvals：工具调用轨迹匹配](https://github.com/langchain-ai/agentevals) | 用 `strict` 或 `unordered` 比对参考轨迹，工具参数可单独设匹配规则。面试题：两次独立查询可以换序，但查错账号必须判失败，怎么组合规则？ |
| [Who&When：多 Agent 失败归因](https://arxiv.org/abs/2505.00212) | 在失败轨迹中标注致错的 Agent 和关键步骤，分别评估「找对谁」和「找对哪一步」。面试题：上游传错参数、下游最终报错，如何通过重跑验证根因在哪一步？ |
| [LongMemEval：长期记忆评测](https://github.com/xiaowu0162/LongMemEval) | 把跨会话推理、事实更新和无证据拒答分开评测。实验：用带日期的两次偏好记录和一条从未出现的偏好问题，分别测旧事实误答率与正确拒答率。 |
| [Pydantic AI：延迟工具调用](https://raw.githubusercontent.com/pydantic/pydantic-ai/main/docs/deferred-tools.md) | 用待处理请求把 Agent 运行与人工审批或外部执行分开；续跑时传入原消息历史，并按 `tool_call_id` 回填结果。面试题：外部工具写库成功后、回填结果前崩溃，怎样恢复而不重复写库？ |
| [Temporal：Worker 版本路由](https://docs.temporal.io/production-deployment/worker-deployments/worker-versioning) | `Pinned` 将工作流固定在首次执行它的 Worker 版本；`Auto-Upgrade` 可切换版本，需保证历史可重放。面试题：灰度回滚后，新版本还负责等待人工审批的 `Pinned` 工作流，能立刻下线吗？ |
| [OpenTelemetry：Agent 调用指标](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-metrics.md#generative-ai-agent-metrics) | 讲清 Agent 的模型与工具调用如何归属、失败调用是否计数（约定仍在开发中）。面试题：父 Agent 调模型一次，子 Agent 调两次且一次失败，父、子各记几次模型调用？ |
| [Langfuse：追踪数据导出前脱敏](https://langfuse.com/docs/observability/features/masking) | Python SDK v5 在导出前批量脱敏，`mask_otel_spans` 抛错会丢弃整批。面试题：怎样用模拟数据验证原文不外发，同时监测追踪缺失？ |
| [MLflow：用别名切换 Prompt 版本](https://mlflow.org/docs/latest/genai/prompt-registry/manage-prompt-lifecycles-with-aliases/) | 把生产别名与具体版本分开，不改调用代码即可回指旧版。实验：将 `@production` 从 v2 指回 v1，重新加载并核对实际版本号。 |
| [TheAgentCompany：跨应用任务的检查点计分](https://arxiv.org/html/2412.14161v2) | 一半分数按加权检查点给出，另一半仅在全部通过时给出。实验：为工单设建单、通知、关闭三项等权检查点，比较漏做末步与完整交付的得分。 |
| [MCPMark Verified：固定评测环境与评分规则](https://github.com/eval-sys/mcpmark/pull/264) | 保留原任务，固定服务端版本与评测配置，并改进状态校验脚本。实验：保存同一批任务的结束状态，用新旧校验器分别打分，找出通过结果翻转的样本。 |
| [BrowseComp-Plus：固定语料评测深度研究 Agent](https://github.com/texttron/BrowseComp-Plus) | 固定检索语料，区分必需证据和含最终答案的证据，便于分别评估检索与作答。微实验：固定 Agent，只换检索器，对比证据 Recall@K 和最终答对率。 |
| [Meta Gaia2：动态环境下的 Agent 评测](https://facebookresearch.github.io/meta-agents-research-environments/user_guide/gaia2_evaluation.html) | 评测 Agent 能否随环境变化调整计划，并用 API 变化或随机故障检验鲁棒性。微实验：固定模型与任务，在 Gaia2-mini 上开关环境扰动，对比成功率并复盘失败轨迹。 |
| [SkillsBench：用配对实验评估 Agent 技能](https://arxiv.org/abs/2602.12670) | 用确定性验证器比较同一模型和运行框架在无技能与提供人工整理技能时的表现。微实验：固定任务和预算，只切换技能是否可用，多次运行并比较通过率。 |
| [Langfuse：按时间戳固定评测数据集](https://langfuse.com/docs/evaluation/experiments/datasets) | `version` 按时间戳选取评测条目版本，不包含数据集 Schema。微实验：固定 Agent 输出和评分器，只改一条参考答案，用新旧版本分别计分，量化题集变动的影响。 |

### 5.3 结构化输出、流式、网关与批处理

| 一手资料 | 核心要点与实验 / 面试题 |
| :--- | :--- |
| [BAML：结构化输出的断言与检查](https://docs.boundaryml.com/guide/baml-advanced/checks-and-asserts) | 区分严格断言和软检查：`@assert` 失败可抛错或丢弃容器内的值，`@check` 保留值和检查结果。实验：在抽取列表中混入一条负金额记录，对比返回条数和校验结果。 |
| [BAML：流式结构化输出](https://docs.boundaryml.com/guide/baml-basics/streaming) | 区分流式预览与最终解析值，`@stream.done` 让字段解析完整前保持为 `null`。面试题：摘要可逐步展示，但订单号必须完整才显示，怎样设计预览和最终入库？ |
| [JSONSchemaBench：结构化输出评测](https://github.com/guidance-ai/jsonschemabench) | 区分 Schema 支持范围、解码效率与任务正确率。实验：固定模型和样本，对比两种约束解码引擎的校验通过率、生成耗时和字段值准确率。 |
| [Vercel AI SDK：聊天流断线续传](https://ai-sdk.dev/docs/ai-sdk-ui/chatbot-resume-streams) | 用 `useChat` 和 Redis 演示续传，解释为何开启续传后 `stop()` 断开连接却不取消生成。实验：分别刷新页面、调用独立取消接口，观察是否复用原流、上游是否继续产出 token。 |
| [Envoy AI Gateway：按 Token 用量限流](https://github.com/theagentrouter/agent-router/blob/main/site/versioned_docs/version-1.3/capabilities/traffic/usage-based-ratelimiting.md) | 讲清网关为何按已结算用量放行、等流结束后才扣额度。面试题：同一租户有多个并发流式请求时，如何用原子预扣保证硬预算？ |
| [Anthropic Python SDK：批量推理结果对账](https://raw.githubusercontent.com/anthropics/anthropic-sdk-python/main/src/anthropic/resources/messages/batches.py) | 批处理结果逐行返回 JSONL，顺序不保证与提交顺序一致，需按 `custom_id` 对账。实验：打乱模拟结果行，验证每条结果能否正确关联原请求。 |
| [Gateway API Inference Extension：端点选择器失联策略](https://gateway-api-inference-extension.sigs.k8s.io/reference/spec/) | `endpointPickerRef.failureMode` 决定选择器不响应时网关是否继续转发，默认 `FailClose`。实验：断开选择器，对比 `FailOpen` 与 `FailClose` 的请求成功率和副本流量分布。 |
| [Pydantic：流式 JSON 的部分校验](https://pydantic.dev/docs/validation/latest/concepts/experimental/#partial-validation) | `experimental_allow_partial` 可能忽略末项错误，即使 JSON 已完整。实验：用 `TypeAdapter(list[int])` 解析 `[1,null]`，对比开启部分校验与最终校验的结果。 |
| [Ray Serve：按 token 预算组批](https://docs.ray.io/en/latest/serve/advanced-guides/dyn-req-batch.html) | 用 `batch_size_fn` 按输入 token 总数而非请求条数限制批大小。实验：用模型分词器计数，固定流量和 `batch_wait_timeout_s`，对比两种组批方式的 P95 排队时延与峰值显存。 |
| [Ray Serve：客户端断开与下游取消](https://github.com/ray-project/ray/blob/master/doc/source/serve/http-guide.md#request-cancellation) | 客户端断开后，取消会传播到下游 `DeploymentHandle` 调用，`asyncio.shield()` 也无法阻止。实验：在下游等待 I/O 时断开客户端，对比有无 `shield` 时下游是否收到 `CancelledError`。 |
| [Cloudflare AI Gateway：分离正文与用量日志](https://developers.cloudflare.com/ai-gateway/observability/logging/) | `cf-aig-collect-log-payload: false` 可不存请求和响应正文，仍保留 token、费用和耗时。面试题：如何不落正文又保留对账数据？统一计费请求关闭日志后还会留下什么？ |
| [LLGuidance：词表前缀树与解码掩码](https://github.com/guidance-ai/llguidance/blob/main/docs/toktrie.md) | 按字节检查共享前缀，跳过不符合语法的整个子树。面试题：一个 token 同时包含 JSON 字符串的结束引号和逗号，为什么仍可能合法？ |
| [vLLM：按标签约束结构化输出](https://docs.vllm.ai/en/latest/features/structured_outputs/) | `structural_tag` 只在指定标签内应用 JSON Schema，标签外可保留说明文字。实验：用同一提示对比整段和标签内约束，检查说明能否保留、JSON 能否通过校验。 |
| [Gemini Live：会话快照与透明续接](https://docs.cloud.google.com/gemini/platform/models/live-api/start-manage-session) | 收到 `GoAway` 后可用恢复句柄重连；透明模式返回会话快照对应的客户端消息索引。面试题：如何据此只补发未进入快照的输入，避免漏发或重复？ |
| [gRPC：双向流的背压与死锁](https://grpc.io/docs/guides/flow-control/) | 手动流控下，两端若都等写完才读，可能互相阻塞。面试题：语音 Agent 既收音频又流式返回结果，如何让读写独立推进，并限制慢端造成的积压？ |

### 5.4 推理优化、KV Cache 与 Serving

| 一手资料 | 核心要点与实验 / 面试题 |
| :--- | :--- |
| [NVIDIA Dynamo Snapshot：Kubernetes 推理冷启动](https://developer.nvidia.com/blog/nvidia-dynamo-snapshot-fast-startup-for-inference-workloads-on-kubernetes/) | 用单 GPU 原型讲清 CRIU 如何保存进程状态、cuda-checkpoint 如何恢复 GPU 状态。面试题：为什么恢复快照可能比从头启动更慢？应分段测哪些耗时？ |
| [llm-d：前缀缓存感知路由](https://llm-d.ai/docs/architecture/kv-management/prefix-cache-aware-routing) | 对比按请求历史估算前缀命中与按 KV 事件追踪实际缓存位置。面试题：缓存命中的副本排队更长时，何时改投冷副本能缩短首 token 延迟？ |
| [SGLang HiCache：分层 KV 缓存预取](https://github.com/sgl-project/sglang/blob/main/docs/docs/advanced_features/hicache_design.mdx#prefetch-from-l3) | L1/L2 未命中的前缀可从 L3 预取，`wait_complete` 等到预取完成，`timeout` 限制等待时间。实验：让同一长前缀只命中 L3，放慢存储，比较两种策略的 P95 首 token 延迟和 KV 复用量。 |
| [TensorRT-LLM：KV 缓存保留优先级](https://raw.githubusercontent.com/NVIDIA/TensorRT-LLM/main/cpp/include/tensorrt_llm/executor/executor.h) | `KvCacheRetentionConfig` 可为输入 token 范围和生成部分分别设置缓存块优先级及其生效时长。实验：固定 KV 缓存容量，混跑共享长前缀与一次性请求，对比调高共享前缀优先级前后的前缀命中率和 P95 首 token 延迟。 |
| [vLLM：外部 KV 缓存加载失败策略](https://docs.vllm.ai/en/latest/api/vllm/config/kv_transfer/) | 对比默认 `fail` 与 `recompute`：后者会重新调度相关请求以重算失败块。面试题：外部 KV 偶发加载失败时，怎样结合请求失败率和 P99 首 token 延迟选择策略？ |
| [vLLM：混合注意力层的 KV 缓存](https://raw.githubusercontent.com/vllm-project/vllm/main/docs/design/hybrid_kv_cache_manager.md) | 全注意力层需要完整前缀的 KV，滑窗层只需前缀末尾窗口所需的 KV。面试题：全注意力层的最长命中在滑窗层缺块时，怎样找到两类层都能复用的最长前缀？ |
| [vLLM：CUDA Graph 捕获模式](https://docs.vllm.ai/en/stable/design/cuda_graphs/) | 后端支持时，`FULL_AND_PIECEWISE` 对等长解码批用整图，对混合批用分段图。实验：固定混合流量，对比该模式与 `FULL_DECODE_ONLY` 的 P95 首 token 延迟和峰值显存。 |
| [vLLM：休眠与分阶段唤醒](https://github.com/vllm-project/vllm/blob/main/docs/features/sleep_mode.md) | 共用 GPU 做 RLHF 时，一级休眠把权重备份到 CPU，二级丢弃待更新的权重；两者都丢弃 KV 缓存。面试题：为什么先唤醒并更新权重、再分配 KV 缓存，能减少更新阶段的显存占用？ |
| [vLLM：解码上下文并行（DCP）](https://vllm-project.github.io/2026/08/07/decode-context-parallelism.html) | 解释如何在原 TP 组内按 Token 维度分片，减少重复的 KV 缓存。面试题：为什么 DCP 能省显存，却可能因跨卡通信抬高短上下文的解码延迟？ |
| [vLLM：推理批次不变性](https://raw.githubusercontent.com/vllm-project/vllm/main/docs/features/batch_invariance.md) | 解释为什么固定种子仍可能因拼批不同得到不同输出。实验：固定种子和采样参数，开关 `VLLM_BATCH_INVARIANT`，比较单跑与拼批的 token 序列及吞吐。 |
| [vLLM：流式输出的 Token 缓冲](https://raw.githubusercontent.com/vllm-project/vllm/main/vllm/config/scheduler.py) | `stream_interval` 按 token 数缓冲输出，增大间隔可减少主机侧开销，但会牺牲流式平滑度。实验：对比间隔为 1 和 10 时的客户端块间隔与服务端 token 吞吐。 |
| [FlashInfer：分页 KV 解码计划](https://github.com/flashinfer-ai/flashinfer/blob/5228ea6be8ec42a5abd656a9f89cad75d505389e/flashinfer/decode.py#L1338-L1400) | 从源码看 `plan()` 如何根据分页 KV 索引准备多层 `run()` 共用的辅助结构。面试题：跨层能复用的是哪些元数据，为什么不是各层的 K/V？ |
| [NVIDIA Triton：推理请求取消](https://docs.nvidia.com/deeplearning/triton-inference-server/user-guide/docs/user_guide/request_cancellation.html) | 区分调度取消与后端早停：请求转交限流器后，Triton 核心不再检查取消；进入执行后，能否早停取决于后端。面试题：gRPC 已取消，如何确认该请求确实停止解码？ |
| [Ray Data：离线推理批大小](https://docs.ray.io/en/latest/data/api/doc/ray.data.llm.vLLMEngineProcessorConfig.html) | 区分 Ray 送入引擎的 `batch_size` 与 vLLM 单轮调度的序列数上限 `max_num_seqs`。实验：固定调度上限，只调 `batch_size`，比较每秒完成样本数与 GPU 利用率。 |
| [PEFT：aLoRA 的 KV 缓存复用](https://raw.githubusercontent.com/huggingface/peft/main/src/peft/tuners/lora/config.py) | `alora_invocation_tokens` 让适配器从激活序列起才生效，因此此前的 KV 可与同一基座模型共用。面试题：切回基座时，激活序列本身的 KV 能复用吗？为什么？ |
| [S-LoRA：适配器与 KV Cache 统一分页](https://arxiv.org/html/2311.03285) | 不同秩的适配器权重和不同长度的 KV Cache 共用显存页池，减少碎片。面试题：长序列把共享池占满时，为什么新适配器仍可能装不下？怎样调整请求准入？ |
| [Llumnix：在途推理请求迁移](https://arxiv.org/html/2406.03243v1) | 利用 KV Cache 只追加的特点，边解码边复制已有缓存块，最后短暂停顿以复制剩余块并切换实例。面试题：为什么评估迁移影响要看 P99 token 间隔，而不能只看总拷贝耗时？ |
| [Hugging Face Transformers：异步连续批处理](https://raw.githubusercontent.com/huggingface/transformers/main/docs/source/en/continuous_batching_architecture.md) | 用双缓冲和两条 CUDA 流重叠 CPU 备批与 GPU 执行，依赖 CUDA Graph。实验：固定模型、请求集和 KV 块数，开关异步批处理，对比吞吐和峰值显存。 |
| [vLLM：按租户隔离前缀缓存](https://raw.githubusercontent.com/vllm-project/vllm/main/docs/design/prefix_caching.md) | `cache_salt` 混入首个 KV 块的哈希，后续块通过父哈希继承隔离。实验：预热一段覆盖多个块的提示词，再对比同盐和异盐请求的缓存命中数与首 token 延迟。 |
| [TensorRT-LLM：KV 缓存紧张时的批调度](https://docs.nvidia.com/deeplearning/triton-inference-server/user-guide/docs/tensorrtllm_backend/docs/model_config.html) | `max_utilization` 贪心入批，KV 缓存不足时可能暂停再恢复请求；`guaranteed_no_evict` 不暂停已启动的请求。实验：固定 KV 容量，混跑长短请求，比较吞吐、P95 首 token 延迟与 P99 token 间隔。 |
| [NVIDIA Dynamo：Prefill/Decode 扩缩容](https://raw.githubusercontent.com/ai-dynamo/dynamo/main/docs/fern/pages/developer-guide/knowledge-base/modular-components/planner/choose-planner-mode.md) | 分离部署时，`load` 模式按 Prefill 排队 token 数与 Decode KV 利用率分别设阈值。实验：固定 QPS，分别拉长输入和输出，观察两组副本数与 TTFT/ITL。 |
| [NVIDIA Triton：按资源约束跨模型调度](https://raw.githubusercontent.com/triton-inference-server/server/main/docs/user_guide/rate_limiter.md) | 按设备级或全局资源计数限制模型实例并发，而非按秒限流。实验：让同卡两个模型争用一份资源，对比启停限流时的并发执行数和 P95 排队延迟。 |
| [推测式 KV 编码：用预测模型无损压缩 FP8 KV](https://fergusfinn.com/blog/kv-entropy-coder/) | 小模型读取同一提示词，为算术编码提供预测；无损指逐位还原量化后的 FP8 KV。面试题：计入预测与编解码耗时，什么场景下压缩后传输比直接传 FP8 KV 更快？ |
| [SGLang：流水线推理的动态 Prefill 分块](https://www.lmsys.org/blog/2026-01-15-chunked-pipeline/) | 解释等长块为何耗时不等，并用实测耗时拟合来缩小长前缀后的分块。实验：固定模型、流水线并行度和长提示词，对比等长与动态分块的流水线空闲比例和首 token 延迟。 |
| [NVIDIA AIPerf：按到达时间回放推理流量](https://github.com/ai-dynamo/aiperf/blob/main/docs/benchmark-modes/trace-replay.md) | 用 `--fixed-schedule` 按毫秒时间戳回放请求，保留流量突发。实验：固定请求集和平均 QPS，对比原始节奏与等间隔压测的 P99 首 token 延迟。 |

### 5.5 分布式训练、微调与数据工程

| 一手资料 | 核心要点与实验 / 面试题 |
| :--- | :--- |
| [PyTorch FSDP2 官方教程](https://github.com/pytorch/tutorials/blob/main/intermediate_source/FSDP_tutorial.rst) | 用 Transformer 示例讲清如何逐层调用 `fully_shard`，以及参数何时聚合、梯度何时归约。实验：切换 `reshard_after_forward`，比较峰值显存和反向传播的 all-gather 次数。 |
| [PyTorch：用 Join 处理各 rank 输入不均](https://raw.githubusercontent.com/pytorch/tutorials/main/advanced_source/generic_join.rst) | 用 `Join` 让先耗尽数据的 rank 配合其余 rank 的集合通信，避免训练卡住。面试题：尾部只剩一个 rank 时，按初始还是活跃 rank 数归一化，会怎样改变尾部样本的梯度权重？ |
| [TorchAO：FSDP2 的 Float8 缩放因子预计算](https://docs.pytorch.org/ao/stable/api_reference/generated/torchao.float8.precompute_float8_dynamic_scale_for_fsdp.html) | 在优化器更新后用一次 all-reduce 预计算所有 Float8 权重的缩放因子。面试题：按张量缩放时，为什么不能让各 rank 只按本地参数分片计算缩放因子？ |
| [TorchData：数据加载断点续跑](https://meta-pytorch.org/data/main/stateful_dataloader_tutorial.html) | 说明如何保存迭代式数据集各 worker 的游标与随机数状态，恢复时须保持 `num_workers` 一致。实验：在 epoch 中途保存，对比续跑和不中断运行的样本序列。 |
| [Transformers：无 Padding 训练](https://github.com/huggingface/transformers/blob/main/docs/source/en/padding_free.md) | 说明 `DataCollatorWithFlattening` 如何显式传递样本边界，以及线性注意力为何不能只靠重置 `position_ids`。实验：在 `eval()` 模式下等长替换第一个样本，检查第二个样本的 logits 是否变化。 |
| [Hugging Face Accelerate：变长样本的梯度累积](https://raw.githubusercontent.com/huggingface/accelerate/main/docs/source/usage_guides/gradient_accumulation.md) | 说明为何按一次更新内有效目标 token 的总数归一化，而不是平均各小批次的 loss。面试题：两批分别有 10 和 90 个有效目标 token，怎样合并两批的平均 loss？ |
| [Megatron Core：上下文并行](https://docs.nvidia.com/megatron-core/developer-guide/latest/user-guide/features/context_parallel.html) | 讲清长上下文训练如何按序列切分激活，前向跨卡聚集 K/V，反向对 K/V 梯度做 reduce-scatter。面试题：相比 `CP=1`，单卡省下哪些显存，又增加哪些通信？ |
| [Megatron Core：自定义流水线并行布局](https://archive.docs.nvidia.com/megatron-core/developer-guide/0.15.0/api-guide/pipeline_parallel_layout.html) | 用实验性参数 `--pipeline-model-parallel-layout` 分配嵌入、解码、MTP 和损失层，缓解阶段负载不均。实验：固定并行度和微批大小，比较调整布局前后的最慢阶段耗时与吞吐。 |
| [Hugging Face TRL：GRPO 的训推偏差修正](https://raw.githubusercontent.com/huggingface/trl/main/docs/source/grpo_trainer.md) | 用序列级重要性采样重加权，减轻采样端与训练端对数概率不一致带来的偏差；用 `sampling/sampling_logp_difference/mean` 观察差异。面试题：权重相同，两端为何仍可能给同一 token 不同的对数概率？ |
| [PyTorch DCP：异步保存训练检查点](https://github.com/pytorch/tutorials/blob/main/recipes_source/distributed_async_checkpoint_recipe.rst) | 将训练状态的 CPU 暂存与后台写盘分开。面试题：使用 `DefaultStager` 时，为什么下一次 `optimizer.step()` 前要等 `staging_completion`，却不必等 `upload_completion`？ |
| [PyTorch Flight Recorder：排查分布式训练卡死](https://raw.githubusercontent.com/pytorch/tutorials/main/unstable_source/flight_recorder_tutorial.rst) | 用各 rank 的 NCCL 集合通信转储定位调用不一致。面试题：一张卡报超时，如何对照各 rank 的转储判断调用顺序是否一致？ |
| [PyTorch：选择性激活检查点](https://github.com/pytorch/pytorch/blob/v2.8.0/torch/utils/checkpoint.py#L1357) | 用 `create_selective_checkpoint_contexts` 按算子控制保存或重算。实验：保留矩阵乘法输出、其余优先重算，与普通激活检查点比较峰值显存和单步耗时。 |
| [PyTorch：在反向传播中更新参数](https://raw.githubusercontent.com/pytorch/tutorials/main/intermediate_source/optimizer_step_in_backward_tutorial.py) | 用 `register_post_accumulate_grad_hook` 在参数的梯度就绪后立即更新，减少梯度占用显存的时间。面试题：为什么每个微批都直接更新，不等价于先累积梯度再更新？ |
| [Apple：面向大词表的 Cut Cross-Entropy](https://machinelearning.apple.com/research/cut-your-losses) | 将词表投影与分块 `logsumexp` 归约融合，避免把完整 logits 矩阵写入显存。面试题：如何稳定地合并各块的 `logsumexp`，避免指数溢出？ |
| [FineWeb2：多语预训练语料处理](https://github.com/huggingface/fineweb-2) | 按语言跨快照去重，并保留近重复簇大小供后续上采样。面试题：为什么不直接保留所有副本？如何在相同训练 token 预算下验证上采样的收益？ |
| [OLMoTrace：查找输出与训练语料的重合片段](https://arxiv.org/html/2504.07096v1) | 用后缀数组在训练语料中查找与输出逐字匹配的片段，区分文本重合与因果归因。面试题：一句话命中多份训练文档，为什么不能断定模型从哪一份学到？ |
| [PyTorch：ZBV 零气泡流水线调度](https://raw.githubusercontent.com/pytorch/pytorch/v2.9.0/torch/distributed/pipelining/schedules.py) | 拆开输入梯度与权重梯度的反向计算，用后者填补流水线空档；ZBV 要求每个 rank 恰有两个阶段。面试题：为什么上游阶段要等输入梯度，却不用等权重梯度？ |
| [PyTorch：异步张量并行](https://discuss.pytorch.org/t/distributed-w-torchtitan-introducing-async-tensor-parallelism-in-pytorch/209487) | 拆分 all-gather 与矩阵乘法，让下一分片传输和当前分片计算重叠。面试题：为什么分片切得更细，训练单步反而可能更慢？ |
| [PyTorch：PowerSGD 梯度通信压缩](https://raw.githubusercontent.com/pytorch/pytorch/main/torch/distributed/algorithms/ddp_comm_hooks/powerSGD_hook.py) | DDP 只对压缩收益足够的梯度矩阵做低秩近似，并用误差反馈补偿近似损失。实验：固定模型和批大小，对比原生 AllReduce 与 PowerSGD 的单步耗时和损失曲线。 |
| [PyTorch：词表分片下的交叉熵](https://raw.githubusercontent.com/pytorch/pytorch/main/torch/distributed/tensor/parallel/loss.py) | `loss_parallel()` 可直接从按词表分片的 logits 计算交叉熵，无须先 all-gather 完整 logits。面试题：每张卡只持有一段词表，如何得到全局 `logsumexp` 和目标 token 的 logit？ |
| [DeepSpeed：跨并行拓扑恢复训练](https://raw.githubusercontent.com/deepspeedai/DeepSpeed/master/docs/_tutorials/universal-checkpointing.md) | 将 ZeRO 分片转成通用检查点，再按目标拓扑恢复模型与优化器状态，区分断点续训与权重热启动。面试题：从 8 卡缩到 4 卡时，怎样验证 Adam 的一、二阶矩和学习率进度都已恢复？ |
| [vLLM：异步强化学习中的在途权重切换](https://docs.vllm.ai/en/latest/training/async_rl/) | `keep` 保留在途请求，换权并清理旧 KV 缓存后继续生成。面试题：同一条采样轨迹跨策略版本时，如何标记切换前后的 token 区间？ |
| [PyTorch：用 Compiled Autograd 捕获反向图](https://docs.pytorch.org/tutorials/intermediate/compiled_autograd_tutorial.html) | 在反向执行时捕获计算图，可纳入常规 AOT 反向图遗漏的钩子。实验：注册梯度缩放钩子，开关 `compiled_autograd`，检查缩放是否进入图中并核对梯度一致性。 |
| [TorchFT：训练副本掉线与恢复](https://github.com/meta-pytorch/torchft/blob/main/torchft/manager.py) | 参与副本不足时不提交该训练步，恢复副本从健康副本接收检查点。面试题：三个副本中最低要求两个参与，掉线副本重新加入时，如何验证它的步数和优化器状态已同步？ |
| [PyTorch `torchrun`：弹性训练的进程组重建](https://docs.pytorch.org/docs/2.9/elastic/run.html#membership-changes) | 扩缩容会先停止旧 worker 组，再按新的 `WORLD_SIZE` 和 `RANK` 启动；`RANK` 不能当作固定身份。面试题：从 4 节点缩到 3 节点时，如何按全局数据进度重分片，避免漏读或重复读样本？ |
| [Hugging Face TRL：SFT 激活卸载](https://raw.githubusercontent.com/huggingface/trl/main/docs/source/reducing_memory_usage.md) | `activation_offloading=True` 把反传所需的激活暂存到 CPU，CUDA 流可让传输与计算重叠。微实验：固定序列长度和批大小，比较开关卸载前后的峰值显存与单步耗时。 |

## 六、常用工程工具与框架速览

| 方向 | 代表工具 |
| :--- | :--- |
| **应用与 Agent 框架** | LangGraph、PydanticAI、OpenAI Agents SDK、Google ADK、Vercel AI SDK、Spring AI（Java）、Eino（Go） |
| **低代码与耐久工作流** | Dify、Coze、n8n、FastGPT、Temporal |
| **RAG 与向量数据库** | RAGFlow、Docling、Milvus、Qdrant、pgvector、Weaviate、Elasticsearch / OpenSearch、LanceDB、Faiss |
| **微调与后训练** | LLaMA-Factory、Hugging Face PEFT / TRL、Unsloth、Axolotl、verl |
| **推理与部署** | vLLM、SGLang、TensorRT-LLM、Ollama、llama.cpp、LMDeploy、MLX |
| **结构化输出 / 约束解码** | Outlines、XGrammar、BAML、Instructor、Guidance |
| **评测与基准** | RAGAS、Inspect AI、AgentEvals、Promptfoo、DeepEval、OpenCompass、EvalScope |
| **可观测与网关** | OpenTelemetry GenAI、Langfuse、LangSmith、Arize Phoenix、LiteLLM、Envoy AI Gateway |

## 七、博客、实验平台与同类开源指南

### 经典个人博客与社区

- **Lilian Weng**（`lilianweng.github.io`）：Agent、Prompt、对齐、推理长文。
- **Sebastian Raschka**（*Ahead of AI*）：LLM 架构、微调与论文周报。
- **Eugene Yan**（`eugeneyan.com`）：Applied LLMs、评测、RAG 与系统模式。
- **Hamel Husain**（`hamel.dev`）：AI Evals 实战与错误分析方法论。
- **Jay Alammar**（*The Illustrated Transformer*）：视觉图解入门经典。
- **Hugging Face Blog** / **中文社区**：掘金、知乎、机器之心、量子位、B 站。

### 低成本实验平台

| 平台 | 用途 | 费用特征 |
| :--- | :--- | :--- |
| 本仓库 `labs/` `--mock` 模式 | 离线零依赖学习与单测 | 完全免费 |
| Ollama / llama.cpp | 本地小模型 API 调试 | 免费（用本机 CPU/GPU） |
| Google Colab / Hugging Face Spaces | 轻量 GPU 实验与展示 | 免费额度 / 按需付费 |
| AutoDL | 国内按小时 GPU 租用（微调 / vLLM 压测） | 按小时计费 |
| 兼容 OpenAI 协议的国内 API | DeepSeek / 通义千问 / 智谱 / 硅基流动 | 成本低、易上手 |

### 同类优秀开源指南（致敬与延伸阅读）

| 项目 | 特点 |
| :--- | :--- |
| [JavaGuide](https://javaguide.cn/) / [JavaGuide AI 专栏](https://javaguide.cn/ai/) / [AI 编程实战](https://javaguide.cn/ai-coding/) | 后端面试指南标杆与 AI 专栏 |
| [AIGuide（Snailclimb）](https://github.com/Snailclimb/AIGuide) | AI 应用开发与编程实战指南 |
| [鱼皮 AI 知识库](https://ai.codefather.cn/) / [专题页](https://ai.codefather.cn/library/1936010874183520257) | AI 工具测评与编程实战 |
| [掘金 AI Coding](https://aicoding.juejin.cn/) | 中文 AI 编程实践与案例 |
| [Datawhale 组织主页](https://github.com/datawhalechina) / [so-large-lm](https://github.com/datawhalechina/so-large-lm) | 系统化中文开源 AI 教程矩阵 |
| [ProcessOn 复习图谱 1](https://www.processon.com/view/link/6818579ca71fd53a76b8ae51) / [图谱 2](https://www.processon.com/view/link/68f8f47505b3f06eb45494c1) | 思维导图复盘知识树 |
| [Awesome-LLM-Interview](https://github.com/laoshan-song/Awesome-LLM-Interview) | 模块化 LLM 面试笔记 |
| [LLM-Interview-Guidebook](https://github.com/chensi-cs/LLM-Interview-Guidebook) | 算法方向 LLM 面试宝典 |
| [llm_interview_note](https://github.com/wdndev/llm_interview_note) | LLM 算法与应用知识及面试题 |
| [小林面试笔记 - 大模型专题](https://xiaolinnote.com/ai/) | 图解大模型面试题 |
| [LLMForEverybody](https://github.com/luhengshiwo/LLMForEverybody) | 体系化大模型原理与面试系列 |
| [awesome-LLM-resources](https://github.com/WangRongsheng/awesome-LLM-resources) | 综合大模型资源索引 |
| [llm-action](https://github.com/liguodongiot/llm-action) | 训练、推理、压缩与国产化系统实战 |
| [Awesome-Chinese-LLM](https://github.com/HqWu-HITCS/Awesome-Chinese-LLM) | 中文大模型全景资料集 |
| [AgentGuide](https://adongwanai.github.io/AgentGuide/) | Agent 与 LangGraph 学习面试指南 |

---

> 本页持续更新。欢迎在 [GitHub](https://github.com/Meko1/llm-interview-guide) 提 PR 补充高质量一手资料。
