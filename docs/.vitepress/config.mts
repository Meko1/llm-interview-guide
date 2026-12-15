import { defineConfig } from 'vitepress'
import {
  buildLearnNavGroupsFromCurriculum,
  buildLearnSidebarFromCurriculum
} from './data/curriculum.shared'

const BASE = '/llm-interview-guide/'

export default defineConfig({
  base: BASE,
  lang: 'zh-CN',
  title: 'LLMGuide',
  description:
    '大模型应用开发全栈指南（入门 -> 基础 -> 进阶 -> 精通）：25 篇四阶段主线精讲、5 套零依赖 Python 动手实验、RAG / Agent / MCP / Harness / 评测安全与高频面试手册。',
  lastUpdated: true,
  cleanUrls: true,
  appearance: 'dark',
  ignoreDeadLinks: false,
  srcExclude: ['superpowers/**'],

  transformHtml(code, id) {
    if (id.endsWith('index.html')) {
      const contract = [
        '<!--',
        'THESIS: Replace stock VitePress template cards with a CERN-inspired concentric Collider Event Display mapping L1-L4 curriculum rings, isolatable learning/interview particle tracks, and real doc-density calorimeter wedges.',
        'OWN-WORLD: Deep vacuum obsidian (#050b12) and instrument panel (#0b1420), 1px steel borders (#223244), detector blue (#3a5a7a/#5490c7), signal yellow (#ffd23a) primary, cyan (#35d0ff) muon tracks, red (#ff4d4d) calorimeter bars, sharp 4px geometry, zero drop shadows, zero gradient text.',
        'STORY: Engineers immediately see LLMGuide as a verifiable 295-doc + 5-lab system, isolate any learning stage or interview track by clicking rings/rays, and enter the exact chapter or playbook in one click.',
        'FIRST VIEWPORT: Asymmetric 42/58 split on #050b12 — left dual-tone display title, 2 rectilinear CTAs, and live Active Event Inspector; right interactive concentric ColliderStage with clickable stage rings, cyan muon tracks, red calorimeter bars, and horizontal telemetry leaders.',
        'FORM: Challenger 6 (scientific-notation-particle-detector-event-display), user-selected competitive challenger from seed 5a8679d3.',
        'FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance',
        '-->'
      ].join('\n')
      return code.replace(/<body([^>]*)>/, `<body$1>\n${contract}`)
    }
    return code
  },

  sitemap: {
    hostname: 'https://meko1.github.io/llm-interview-guide/'
  },

  head: [
    ['meta', { name: 'theme-color', content: '#050b12' }],
    [
      'meta',
      {
        name: 'keywords',
        content:
          '大模型应用开发,LLM,AI Engineering,RAG,Agent,MCP,A2A,Context Engineering,Harness,Transformer,微调,LoRA,RLHF,DeepSeek,vLLM,推理优化,大模型面试'
      }
    ],
    ['meta', { name: 'author', content: 'Meko1' }],
    ['meta', { property: 'og:type', content: 'website' }],
    ['meta', { property: 'og:title', content: 'LLMGuide | 大模型应用开发全栈指南' }],
    [
      'meta',
      {
        property: 'og:description',
        content: '从入门、基础、进阶到精通的四阶段大模型应用开发体系，配套 5 套零依赖 Python 实验与企业级系统设计手册。'
      }
    ],
    ['meta', { property: 'og:site_name', content: 'LLMGuide' }],
    ['meta', { property: 'og:url', content: 'https://meko1.github.io/llm-interview-guide/' }],
    ['meta', { property: 'og:image', content: 'https://meko1.github.io/llm-interview-guide/logo.svg' }],
    ['meta', { property: 'og:locale', content: 'zh_CN' }],
    ['meta', { name: 'twitter:card', content: 'summary' }],
    ['meta', { name: 'twitter:title', content: 'LLMGuide | 大模型应用开发全栈指南' }],
    [
      'meta',
      {
        name: 'twitter:description',
        content: 'L1 入门到 L4 精通大模型应用开发主线 + 5 套可运行实验 + 高频面试手册。'
      }
    ],
    // KaTeX zero-lockfile math rendering (triggered on initial load & SPA route changes in Layout.vue)
    [
      'link',
      {
        rel: 'stylesheet',
        href: 'https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css',
        crossorigin: 'anonymous'
      }
    ],
    [
      'script',
      {
        defer: '',
        src: 'https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js',
        crossorigin: 'anonymous'
      }
    ],
    [
      'script',
      {
        defer: '',
        src: 'https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js',
        crossorigin: 'anonymous'
      }
    ]
  ],

  themeConfig: {
    logo: '/logo.svg',
    siteTitle: 'LLMGuide',

    nav: [
      { text: '学习路线', link: '/learn/', activeMatch: '^/learn/$' },
      ...buildLearnNavGroupsFromCurriculum(),
      {
        text: '动手实验',
        activeMatch: '^/labs/',
        items: [
          { text: '实验总览与环境说明', link: '/labs/' },
          { text: 'Lab 01: API 流式与 Prompt 契约', link: '/labs/lab01-api-and-prompt' },
          { text: 'Lab 02: 结构化输出与 EDD 评测', link: '/labs/lab02-structured-eval' },
          { text: 'Lab 03: 从零手写 Hybrid RAG', link: '/labs/lab03-hybrid-rag' },
          { text: 'Lab 04: Agent 循环与 MCP Server', link: '/labs/lab04-agent-mcp-loop' },
          { text: 'Lab 05: 模型网关与 Judge 校准', link: '/labs/lab05-production-gateway-eval' }
        ]
      },
      {
        text: '专题百科',
        activeMatch: '^/(beginner|basics|pretraining|finetuning|prompt|rag|agent|inference|engineering|claude-code|evaluation|multimodal|models|advanced|meta|adr)/',
        items: [
          {
            text: '模型与训练原理',
            items: [
              { text: '新手导引（经典入口）', link: '/beginner/getting-started' },
              { text: '大模型基础原理（19 篇）', link: '/basics/overview' },
              { text: '预训练与微调对齐（16 篇）', link: '/pretraining/pretrain' },
              { text: '推理优化与部署（11 篇）', link: '/inference/inference-optimization' }
            ]
          },
          {
            text: '应用与智能体专题',
            items: [
              { text: 'Prompt 工程专题（7 篇）', link: '/prompt/prompt-engineering' },
              { text: 'RAG 检索增强专题（11 篇）', link: '/rag/rag-basics' },
              { text: 'Agent 智能体专题（17 篇）', link: '/agent/agent-basics' },
              { text: '工程实战与框架（24 篇）', link: '/engineering/llm-app-dev' },
              { text: 'Claude Code 深入（7 篇）', link: '/claude-code/overview' }
            ]
          },
          {
            text: '评估、多模态与前沿',
            items: [
              { text: '模型评估与基准', link: '/evaluation/evaluation' },
              { text: '经典与前沿模型盘点', link: '/models/classic-models' },
              { text: '多模态与语音视频', link: '/multimodal/multimodal' },
              { text: '前沿专题与安全（12 篇）', link: '/advanced/reasoning-models' }
            ]
          },
          {
            text: '规范与架构文档',
            items: [
              { text: '领域统一术语表 (GLOSSARY)', link: '/meta/glossary' },
              { text: '架构决策记录 (ADR)', link: '/adr/' },
              { text: '全站重构设计树', link: '/meta/design-tree' },
              { text: '关于本项目', link: '/about' }
            ]
          }
        ]
      },
      {
        text: '面试冲刺',
        activeMatch: '^/interview/',
        items: [
          {
            text: '总纲与速记',
            items: [
              { text: '2026 岗位能力地图', link: '/interview/job-market-2026' },
              { text: '高频面试题速记', link: '/interview/high-frequency' },
              { text: '手撕代码题解集', link: '/interview/coding-problems' },
              { text: '分岗位面试真题', link: '/interview/real-questions' }
            ]
          },
          {
            text: '系统设计与排障',
            items: [
              { text: '应用系统设计面试题', link: '/interview/application-system-design' },
              { text: '大模型应用线上排障手册', link: '/interview/application-troubleshooting-playbook' },
              { text: '行业 Copilot 设计（9 篇）', link: '/interview/text2sql-chatbi-production-playbook' },
              { text: 'Agent 运行时治理手册', link: '/interview/agent-runtime-architecture-qna' }
            ]
          },
          {
            text: '路线与外部资源',
            items: [
              { text: '大模型学习路线', link: '/interview/learning-path' },
              { text: 'LLM Course 中文路线图', link: '/interview/llm-course-roadmap' },
              { text: '精选学习资源汇总', link: '/interview/resources' }
            ]
          }
        ]
      }
    ],

    sidebar: {
      '/learn/': sidebarLearn(),
      '/labs/': sidebarLabs(),
      '/meta/': sidebarMeta(),
      '/adr/': sidebarMeta(),
      '/beginner/': [
        {
          text: '新手入门（经典入口）',
          items: [
            { text: '前往新版 L1-L4 学习主线', link: '/learn/' },
            { text: '大模型零基础入门', link: '/beginner/getting-started' },
            { text: '从零到能做项目：LLM 实战手册', link: '/beginner/llm-first-practice-handbook' },
            { text: '大模型是怎么工作的（直觉版）', link: '/beginner/how-llm-works' },
            { text: '能做什么与不能做什么', link: '/beginner/llm-capabilities' },
            { text: '大模型发展简史', link: '/beginner/llm-history' },
            { text: '大模型术语速查表', link: '/beginner/glossary' },
            { text: '大模型必备数学基础', link: '/beginner/math-basics' }
          ]
        }
      ],
      '/basics/': [
        {
          text: '大模型基础原理',
          items: [
            { text: '总览：大模型核心概念', link: '/basics/overview' },
            { text: 'Transformer 架构详解', link: '/basics/transformer' },
            { text: 'Attention 与变体', link: '/basics/attention' },
            { text: '线性注意力与混合架构', link: '/basics/linear-attention' },
            { text: '位置编码（RoPE / ALiBi）', link: '/basics/position-encoding' },
            { text: '归一化与激活函数', link: '/basics/normalization' },
            { text: 'Tokenizer 与分词', link: '/basics/tokenizer' },
            { text: '嵌入层与表示学习', link: '/basics/embeddings' },
            { text: '解码与采样策略', link: '/basics/decoding' },
            { text: '从 Logits 到损失（Softmax/PPL）', link: '/basics/logits-loss' },
            { text: 'Mask 与 Padding（掩码/打包）', link: '/basics/masks-padding' },
            { text: 'MoE 混合专家模型', link: '/basics/moe' },
            { text: '长上下文专题', link: '/basics/long-context' },
            { text: '模型架构谱系与选型', link: '/basics/model-architecture-landscape' },
            { text: '从数据到回答：LLM 全链路', link: '/basics/llm-lifecycle-dataflow' },
            { text: '缩放规律、容量与能力边界', link: '/basics/scaling-capacity-boundaries' },
            { text: '自回归训练与 Teacher Forcing', link: '/basics/autoregressive-training' },
            { text: '反向传播与参数更新', link: '/basics/backpropagation-optimization' },
            { text: '分布式训练与显存账本', link: '/basics/distributed-training-memory' }
          ]
        }
      ],
      '/pretraining/': sidebarTraining(),
      '/finetuning/': sidebarTraining(),
      '/prompt/': [
        {
          text: 'Prompt 工程专题',
          items: [
            { text: 'Prompt 工程总览', link: '/prompt/prompt-engineering' },
            { text: '推理类提示（CoT 全家桶）', link: '/prompt/cot-reasoning' },
            { text: '高级提示模式与工程技巧', link: '/prompt/advanced-patterns' },
            { text: '自动化优化与 Prompt Ops', link: '/prompt/prompt-optimization' },
            { text: 'Prompt 生命周期与发布', link: '/prompt/prompt-lifecycle' },
            { text: '提示注入与越狱攻防', link: '/prompt/prompt-injection' },
            { text: '从提示工程到上下文工程', link: '/prompt/agentic-prompting' }
          ]
        }
      ],
      '/rag/': [
        {
          text: 'RAG 检索增强专题',
          items: [
            { text: 'RAG 基础与流程', link: '/rag/rag-basics' },
            { text: '切分与检索策略深挖', link: '/rag/chunking-retrieval' },
            { text: 'Embedding 与向量数据库', link: '/rag/embedding-vectordb' },
            { text: 'Embedding 与 Reranker 训练', link: '/rag/embedding-training' },
            { text: 'RAG 进阶与优化', link: '/rag/rag-advanced' },
            { text: 'RAG 生产化与系统设计', link: '/rag/rag-production' },
            { text: 'Agentic RAG 智能体检索', link: '/rag/agentic-rag' },
            { text: 'GraphRAG 与知识图谱', link: '/rag/graphrag' },
            { text: 'RAG 评估（RAGAS）', link: '/rag/rag-evaluation' },
            { text: '多模态 RAG（ColPali）', link: '/rag/multimodal-rag' },
            { text: 'RAG vs 长上下文 vs 微调', link: '/rag/rag-vs-long-context' },
            { text: '长上下文验证与真实任务证据', link: '/rag/long-context-validation' }
          ]
        }
      ],
      '/agent/': [
        {
          text: '核心范式与协议',
          items: [
            { text: 'Agent 基础与框架', link: '/agent/agent-basics' },
            { text: 'Function Calling 与 MCP', link: '/agent/function-calling-mcp' },
            { text: 'MCP 协议深入', link: '/agent/mcp' },
            { text: 'Agent 工具安全与权限边界', link: '/agent/tool-safety' },
            { text: 'A2A 协议与 Agent 互操作', link: '/agent/a2a-protocol' },
            { text: 'Agent 记忆系统', link: '/agent/agent-memory' },
            { text: '上下文工程', link: '/agent/context-engineering' }
          ]
        },
        {
          text: '工作流与进阶架构',
          items: [
            { text: 'AI 工作流 vs Agent', link: '/agent/workflow' },
            { text: 'AI 工作流工程化', link: '/agent/workflow-engineering' },
            { text: 'Dify 与 Coze 工作流生产化', link: '/agent/dify-coze-workflow-production' },
            { text: 'n8n AI 工作流生产化', link: '/agent/n8n-ai-workflow-production' },
            { text: '耐久化 Agent 工作流', link: '/agent/durable-agent-workflows' },
            { text: '多 Agent 与进阶范式', link: '/agent/multi-agent' },
            { text: 'Computer Use 与浏览器 Agent', link: '/agent/computer-use' },
            { text: '深度研究 Agent', link: '/agent/deep-research' },
            { text: 'Agent 评估与可靠性工程', link: '/agent/agent-evaluation' },
            { text: 'Agent 重复试验（pass@k vs pass^k）', link: '/agent/repeated-trial-evaluation' },
            { text: 'Agent 持续进化与生命周期', link: '/agent/agent-continuous-evolution' }
          ]
        }
      ],
      '/inference/': [
        {
          text: '推理优化与部署',
          items: [
            { text: '推理优化与部署总览', link: '/inference/inference-optimization' },
            { text: '推理时算力扩展', link: '/inference/test-time-scaling' },
            { text: '推理框架对比（vLLM/SGLang）', link: '/inference/serving-frameworks' },
            { text: '推理性能压测与指标', link: '/inference/inference-benchmark' },
            { text: '推理 SLO 账本与 Goodput', link: '/inference/slo-goodput' },
            { text: 'KV Cache 深度专题', link: '/inference/kv-cache' },
            { text: '投机解码详解', link: '/inference/speculative-decoding' },
            { text: '投机采样分布无损证明', link: '/inference/speculative-sampling-proof' },
            { text: '量化实战深入', link: '/inference/quantization' },
            { text: '知识蒸馏与模型压缩', link: '/inference/model-compression' },
            { text: 'AI 编译器与图优化', link: '/inference/ai-compiler' },
            { text: 'GPU 与硬件基础', link: '/inference/gpu-hardware' },
            { text: '国产算力与国产化适配', link: '/inference/domestic-ai-stack' }
          ]
        }
      ],
      '/claude-code/': [
        {
          text: 'Claude Code 深入拆解',
          items: [
            { text: '功能总览', link: '/claude-code/overview' },
            { text: '代码架构', link: '/claude-code/architecture' },
            { text: '核心机制与扩展', link: '/claude-code/mechanisms' },
            { text: '工具系统详解', link: '/claude-code/tools' },
            { text: '扩展机制（Hooks/MCP/Skills）', link: '/claude-code/extensibility' },
            { text: '子 Agent 与多 Agent 编排', link: '/claude-code/subagents' },
            { text: '最佳实践与高效用法', link: '/claude-code/best-practices' }
          ]
        }
      ],
      '/engineering/': [
        {
          text: '应用框架与编排',
          items: [
            { text: 'LLM 应用开发实战', link: '/engineering/llm-app-dev' },
            { text: '结构化输出详解', link: '/engineering/structured-output' },
            { text: 'LangChain 与应用框架', link: '/engineering/langchain' },
            { text: 'LangGraph 与状态图 Agent', link: '/engineering/langgraph' },
            { text: 'LangGraph 生产化与系统设计', link: '/engineering/langgraph-production' },
            { text: 'Spring AI 基础与面试题', link: '/engineering/spring-ai' },
            { text: 'Dify 与低代码工作流', link: '/engineering/dify-workflow' }
          ]
        },
        {
          text: '专项生产链路',
          items: [
            { text: 'LLM 流式应用生产化', link: '/engineering/llm-streaming-production' },
            { text: '实时语音 Agent 生产化', link: '/engineering/voice-agent-production' },
            { text: '多模态输入接入与资产处理', link: '/engineering/multimodal-input-pipeline' },
            { text: 'Deep Research 生产化', link: '/engineering/deep-research-production' },
            { text: '企业 Connector 增量同步与撤权', link: '/engineering/connector-sync-data-plane' },
            { text: 'LLM 文档生成与审阅生产化', link: '/engineering/llm-document-generation-production' }
          ]
        },
        {
          text: 'Coding Agent 与 AI 编程',
          items: [
            { text: 'AI 编程工具实战', link: '/engineering/ai-coding-tools' },
            { text: 'AI 编程与 Coding Agent', link: '/engineering/coding-agent' },
            { text: '编程 Agent 底层架构与机制', link: '/engineering/coding-agent-internals' }
          ]
        },
        {
          text: '网关、平台与商业落地',
          items: [
            { text: '模型网关与多模型路由', link: '/engineering/llm-gateway' },
            { text: 'MaaS 平台与模型服务治理', link: '/engineering/maas-platform' },
            { text: 'LLMOps 生产运营', link: '/engineering/llmops' },
            { text: 'LLM 应用版本血缘与质量归因', link: '/engineering/llm-release-provenance-control-plane' },
            { text: '多租户 LLM 应用控制面', link: '/engineering/llm-multi-tenant-identity-isolation' },
            { text: 'AI 系统设计专题', link: '/engineering/system-design' },
            { text: 'AI 项目实战案例', link: '/engineering/projects' },
            { text: '商业落地与价值评估', link: '/engineering/llm-business' }
          ]
        }
      ],
      '/evaluation/': [
        {
          text: '模型评估',
          items: [
            { text: '模型评估与幻觉治理', link: '/evaluation/evaluation' },
            { text: '评测基准深入', link: '/evaluation/benchmarks' },
            { text: '校准 LLM 裁判（一致性与偏差）', link: '/evaluation/judge-calibration' }
          ]
        }
      ],
      '/multimodal/': [
        {
          text: '多模态专题',
          items: [
            { text: '多模态大模型', link: '/multimodal/multimodal' },
            { text: '多模态架构深挖（VLM）', link: '/multimodal/vlm-architecture' },
            { text: '扩散模型与图像生成', link: '/multimodal/diffusion' },
            { text: '视频生成', link: '/multimodal/video-generation' },
            { text: '语音大模型', link: '/multimodal/speech' },
            { text: '实时语音 Agent 生产化', link: '/engineering/voice-agent-production' },
            { text: '多模态输入接入与资产处理', link: '/engineering/multimodal-input-pipeline' }
          ]
        }
      ],
      '/models/': [
        {
          text: '经典与前沿模型',
          items: [
            { text: '经典模型盘点', link: '/models/classic-models' },
            { text: '2025-2026 前沿模型盘点', link: '/models/frontier-models-2025' },
            { text: 'LLaMA 与 Qwen 架构演进', link: '/models/llama-qwen' },
            { text: 'DeepSeek 专题', link: '/models/deepseek' },
            { text: '小语言模型与端侧（SLM）', link: '/models/slm' },
            { text: '中文大模型生态全景', link: '/models/chinese-llm-landscape' }
          ]
        }
      ],
      '/advanced/': [
        {
          text: '前沿专题',
          items: [
            { text: '推理模型与慢思考', link: '/advanced/reasoning-models' },
            { text: '强化学习基础（面向 LLM）', link: '/advanced/rl-basics' },
            { text: 'Agentic RL（智能体强化学习）', link: '/advanced/agentic-rl' },
            { text: '状态空间模型与 Mamba', link: '/advanced/state-space-models' },
            { text: '扩散语言模型（Diffusion LLM）', link: '/advanced/diffusion-llm' },
            { text: '机制可解释性（SAE/Circuits）', link: '/advanced/interpretability' },
            { text: '具身智能与 VLA', link: '/advanced/embodied-ai' }
          ]
        },
        {
          text: '深入原理',
          items: [
            { text: 'FlashAttention 深入', link: '/advanced/flash-attention' },
            { text: '训练深入（优化器/混合精度）', link: '/advanced/training-internals' },
            { text: '向量检索与 ANN 算法', link: '/advanced/vector-search' },
            { text: '一手资料阅读地图', link: '/advanced/primary-source-reading' }
          ]
        },
        {
          text: '安全与治理',
          items: [
            { text: '大模型安全与对齐', link: '/advanced/safety' },
            { text: 'AI 安全合规与治理', link: '/advanced/governance' }
          ]
        }
      ],
      '/interview/': sidebarInterview(),
      '/paths/': sidebarPaths()
    },

    socialLinks: [{ icon: 'github', link: 'https://github.com/Meko1/llm-interview-guide' }],

    search: {
      provider: 'local',
      options: {
        translations: {
          button: { buttonText: '搜索文档', buttonAriaLabel: '搜索文档' },
          modal: {
            noResultsText: '无法找到相关结果',
            resetButtonTitle: '清除查询条件',
            footer: {
              selectText: '选择',
              navigateText: '切换',
              closeText: '关闭'
            }
          }
        }
      }
    },

    docFooter: { prev: '上一篇', next: '下一篇' },
    outline: { label: '本页目录', level: [2, 3] },
    returnToTopLabel: '回到顶部',
    sidebarMenuLabel: '菜单',
    darkModeSwitchLabel: '主题',
    lightModeSwitchTitle: '切换到浅色模式',
    darkModeSwitchTitle: '切换到深色模式',
    lastUpdatedText: '最后更新于',

    editLink: {
      pattern: 'https://github.com/Meko1/llm-interview-guide/edit/main/docs/:path',
      text: '在 GitHub 上编辑此页'
    },

    footer: {
      message: '基于 MIT 许可发布',
      copyright: 'Copyright © 2026 Meko1 | LLMGuide 大模型应用开发全栈指南'
    }
  }
})

function sidebarLearn() {
  return buildLearnSidebarFromCurriculum()
}

function sidebarLabs() {
  return [
    {
      text: '动手实验（Python 零依赖）',
      items: [
        { text: '实验总览与运行说明', link: '/labs/' },
        { text: 'Lab 01: API 流式与 Prompt 契约', link: '/labs/lab01-api-and-prompt' },
        { text: 'Lab 02: 结构化输出与 EDD 评测', link: '/labs/lab02-structured-eval' },
        { text: 'Lab 03: 从零手写 Hybrid RAG', link: '/labs/lab03-hybrid-rag' },
        { text: 'Lab 04: Agent 循环与 MCP Server', link: '/labs/lab04-agent-mcp-loop' },
        { text: 'Lab 05: 模型网关与 Judge 校准', link: '/labs/lab05-production-gateway-eval' }
      ]
    }
  ]
}

function sidebarMeta() {
  return [
    {
      text: '领域模型与架构文档',
      items: [
        { text: '领域统一术语表 (GLOSSARY)', link: '/meta/glossary' },
        { text: '全站重构设计树', link: '/meta/design-tree' },
        { text: '架构决策记录总览 (ADR)', link: '/adr/' },
        { text: 'ADR-0001 双层架构与 URL 兼容', link: '/adr/0001-dual-layer-architecture-and-url-preservation' },
        { text: 'ADR-0002 四阶段学习图与单一事实源', link: '/adr/0002-four-stage-learning-graph-and-one-home-per-fact' },
        { text: 'ADR-0003 零依赖 Python 实验', link: '/adr/0003-zero-dependency-python-labs-with-offline-mock-mode' },
        { text: 'ADR-0004 静态 SVG 与 KaTeX 渲染', link: '/adr/0004-static-svg-diagrams-and-build-time-math' },
        { text: 'ADR-0005 分组导航与严格死链门禁', link: '/adr/0005-grouped-reference-navigation-and-strict-link-gate' },
        { text: 'ADR-0006 声明式课程引擎与动效', link: '/adr/0006-declarative-curriculum-and-editorial-motion' },
        { text: '关于本项目', link: '/about' }
      ]
    }
  ]
}

function sidebarTraining() {
  return [
    {
      text: '预训练',
      items: [
        { text: '预训练目标与数据', link: '/pretraining/pretrain' },
        { text: '数据工程与合成数据', link: '/pretraining/data-engineering' },
        { text: '数据污染审计与证据边界', link: '/pretraining/contamination-audit' },
        { text: '缩放定律与涌现能力', link: '/pretraining/scaling-law' },
        { text: '训练预算与生命周期成本', link: '/pretraining/compute-budget' },
        { text: '分布式训练与显存优化', link: '/pretraining/distributed-training' },
        { text: 'AI 训练集群与网络通信', link: '/pretraining/ai-infra-networking' },
        { text: 'MoE 训练与专家并行', link: '/pretraining/moe-training' },
        { text: '大模型训练全流程（从0到1）', link: '/pretraining/llm-training-pipeline' }
      ]
    },
    {
      text: '微调与对齐',
      items: [
        { text: '微调范式（SFT / PEFT）', link: '/finetuning/finetuning' },
        { text: 'LoRA / QLoRA 详解', link: '/finetuning/lora' },
        { text: 'RLHF / DPO 对齐', link: '/finetuning/rlhf' },
        { text: '偏好优化方法全景（DPO 变体）', link: '/finetuning/preference-optimization' },
        { text: '前沿对齐技术（GRPO/DAPO/RLVR）', link: '/finetuning/frontier-alignment' },
        { text: '合成数据与自我改进', link: '/finetuning/synthetic-data' },
        { text: '模型融合与合并', link: '/finetuning/model-merging' },
        { text: '微调训练工具链实战', link: '/finetuning/training-frameworks' },
        { text: '垂直领域专家模型实战', link: '/finetuning/domain-expert-model' }
      ]
    }
  ]
}

function sidebarInterview() {
  return [
    {
      text: '1. 面试总纲与冲刺',
      collapsed: false,
      items: [
        { text: '2026 岗位能力地图', link: '/interview/job-market-2026' },
        { text: '高频面试题速记', link: '/interview/high-frequency' },
        { text: '手撕代码题解集', link: '/interview/coding-problems' },
        { text: '分岗位面试真题', link: '/interview/real-questions' },
        { text: '大模型学习路线', link: '/interview/learning-path' },
        { text: '大模型应用实战知识体系', link: '/interview/application-practice-roadmap' },
        { text: 'LLM Course 中文路线图', link: '/interview/llm-course-roadmap' },
        { text: 'B 站学习路线（从视频到证据）', link: '/interview/bilibili-learning-resources' },
        { text: '学习资源汇总', link: '/interview/resources' }
      ]
    },
    {
      text: '2. 综合问答、场景与排障',
      collapsed: false,
      items: [
        { text: '基础篇岗位要求总纲', link: '/interview/foundation-requirements' },
        { text: '基础篇高频问答加厚版', link: '/interview/foundation-qna' },
        { text: '大模型应用实战高频追问', link: '/interview/application-practice-qna' },
        { text: '大模型应用实战场景题库', link: '/interview/application-practice-scenarios' },
        { text: '大模型应用系统设计面试题', link: '/interview/application-system-design' },
        { text: '大模型应用线上排障手册', link: '/interview/application-troubleshooting-playbook' }
      ]
    },
    {
      text: '3. 行业 Copilot 系统设计（9 篇）',
      collapsed: true,
      items: [
        { text: 'Text-to-SQL / ChatBI', link: '/interview/text2sql-chatbi-production-playbook' },
        { text: '企业客服 Copilot', link: '/interview/customer-support-copilot-production-playbook' },
        { text: '企业 HR Copilot', link: '/interview/hr-copilot-production-playbook' },
        { text: '销售 / CRM Deal Copilot', link: '/interview/sales-crm-copilot-production-playbook' },
        { text: '反欺诈 / 风险调查 Copilot', link: '/interview/fraud-risk-investigation-copilot-playbook' },
        { text: '采购 / 供应商尽调 Copilot', link: '/interview/procurement-vendor-due-diligence-copilot-playbook' },
        { text: '合同审阅 / 法务 Copilot', link: '/interview/legal-contract-review-copilot-playbook' },
        { text: 'FP&A / 财务经营分析 Copilot', link: '/interview/fpa-financial-planning-analysis-copilot-playbook' },
        { text: 'ITSM / SRE 事故响应 Copilot', link: '/interview/itsm-sre-incident-response-copilot-playbook' }
      ]
    },
    {
      text: '4. RAG、上下文与记忆专题',
      collapsed: true,
      items: [
        { text: 'RAG、Memory 与评测安全问答', link: '/interview/rag-memory-eval-qna' },
        { text: '富文档与多模态 RAG 系统设计', link: '/interview/multimodal-rag-document-intelligence-playbook' },
        { text: '多租户 RAG 隔离与索引演进', link: '/interview/multi-tenant-rag-index-governance-playbook' },
        { text: 'Context Engineering 预算与记忆', link: '/interview/context-engineering-budget-memory-playbook' },
        { text: 'Agent 上下文与记忆生产治理', link: '/interview/agent-context-memory-governance' },
        { text: '用户记忆与个性化控制面', link: '/interview/llm-user-memory-personalization-control-plane' }
      ]
    },
    {
      text: '5. Agent 运行时与编排手册',
      collapsed: true,
      items: [
        { text: '智能体运行时架构问答', link: '/interview/agent-runtime-architecture-qna' },
        { text: '智能编码 Agent 企业操作手册', link: '/interview/coding-agent-production-playbook' },
        { text: '编码 Agent 测试策略与验证闭环', link: '/interview/coding-agent-testing-verification-playbook' },
        { text: 'Agent 代码审查与变更交付证据链', link: '/interview/agent-code-review-delivery-playbook' },
        { text: '跨运行时 Agent 扩展生产治理', link: '/interview/agent-skills-production-governance' },
        { text: 'Agent 生命周期与 Policy Hook', link: '/interview/agent-lifecycle-policy-hook-fabric' },
        { text: 'Agent 自动化与后台编排设计', link: '/interview/agent-automation-orchestration-playbook' },
        { text: '多 Agent 委派与 Handoff 控制面', link: '/interview/multi-agent-delegation-handoff-playbook' },
        { text: '多 Agent 共享工作区并发控制', link: '/interview/multi-agent-workspace-concurrency-playbook' },
        { text: '远程与云端 Agent 生产运行手册', link: '/interview/remote-agent-operations-playbook' },
        { text: '长运行 Agent 检查点与人工 Steer', link: '/interview/long-running-agent-recovery-playbook' },
        { text: 'Agent 可复现运行与配置溯源', link: '/interview/agent-reproducibility-provenance-playbook' },
        { text: 'Agent Runtime 升级与回滚', link: '/interview/agent-runtime-upgrade-rollback-playbook' },
        { text: 'Agent 模型路由与能力契约', link: '/interview/agent-model-routing-capability-playbook' },
        { text: 'Computer Use / 浏览器 Agent', link: '/interview/computer-use-browser-agent-system-design' },
        { text: 'Agent 观测、取证与事故响应', link: '/interview/agent-observability-incident-response' }
      ]
    },
    {
      text: '6. Agent 安全、授权与副作用事务',
      collapsed: true,
      items: [
        { text: '企业 Tool Gateway 安全执行设计', link: '/interview/tool-gateway-security-design' },
        { text: 'Agent 外部副作用事务与补偿', link: '/interview/agent-effect-transaction-compensation-playbook' },
        { text: 'Agent Tool Contract 演进与兼容', link: '/interview/agent-tool-contract-evolution-playbook' },
        { text: 'Prompt Injection 与上下文隔离', link: '/interview/agent-prompt-injection-provenance-playbook' },
        { text: '长任务 Agent 持续授权与撤权', link: '/interview/agent-continuous-authorization-playbook' },
        { text: '外部连接与 OAuth 凭证生命周期', link: '/interview/agent-connector-identity-lifecycle-playbook' },
        { text: 'Agent 沙箱、执行准入与逃逸处置', link: '/interview/agent-sandbox-execution-boundaries-playbook' },
        { text: 'Agent 评测与安全合规高频问答', link: '/interview/agent-evaluation-safety-qna' },
        { text: 'LLM 数据分级与外发审计', link: '/interview/data-governance-egress-audit-qna' },
        { text: 'LLM 内容安全策略与审核系统', link: '/interview/llm-safety-policy-moderation-system-design' },
        { text: '企业 AI 治理控制面设计', link: '/interview/enterprise-ai-governance-audit-system-design' }
      ]
    },
    {
      text: '7. 框架、协议与多语言问答',
      collapsed: true,
      items: [
        { text: '框架与智能工作流高频问答', link: '/interview/framework-workflow-qna' },
        { text: 'Dify/Coze/n8n 与耐久工作流题库', link: '/interview/agent-workflow-platform-qna' },
        { text: 'Dify 低代码工作流生产化问答', link: '/interview/dify-production-qna' },
        { text: 'LangGraph 状态图 Agent 问答', link: '/interview/langgraph-production-qna' },
        { text: 'MCP Server 生产化与企业治理', link: '/interview/mcp-production-qna' },
        { text: 'A2A 跨 Agent 互操作生产设计', link: '/interview/a2a-production-interoperability-qna' },
        { text: '结构化输出与 Schema 约束问答', link: '/interview/structured-output-qna' },
        { text: 'Spring AI / Java AI 生产化问答', link: '/interview/spring-ai-production-qna' },
        { text: 'Java / Spring AI 生产架构设计', link: '/interview/java-ai-production-architecture-system-design' }
      ]
    },
    {
      text: '8. 评测、PromptOps 与数据飞轮',
      collapsed: true,
      items: [
        { text: 'LLM 评测与发布门禁实战', link: '/interview/evaluation-release-gates' },
        { text: 'LLM-as-a-Judge 校准与门禁', link: '/interview/llm-as-judge-calibration-playbook' },
        { text: 'LLM 线上评测与灰度实验', link: '/interview/online-evaluation-rollout-operations' },
        { text: 'PromptOps 模板治理与回滚', link: '/interview/promptops-production-governance-playbook' },
        { text: 'LLM 人工审批与异常接管设计', link: '/interview/llm-human-approval-exception-handoff-playbook' },
        { text: 'LLM 数据标注与偏好数据运营', link: '/interview/llm-data-feedback-operations-playbook' },
        { text: '合成数据质量与污染控制', link: '/interview/synthetic-data-quality-governance-playbook' }
      ]
    },
    {
      text: '9. 推理、网关、高可用与 FinOps',
      collapsed: true,
      items: [
        { text: 'LLM 输出契约兼容与演进', link: '/interview/llm-output-contract-compatibility-playbook' },
        { text: 'LLM 流式输出与会话恢复设计', link: '/interview/llm-streaming-session-resilience-playbook' },
        { text: 'LLM 缓存正确性与语义缓存', link: '/interview/llm-cache-correctness-semantic-cache-playbook' },
        { text: 'LLM Prompt/Prefix Cache 工程', link: '/interview/llm-prompt-prefix-cache-production-playbook' },
        { text: 'LLM 离线批处理与异步作业', link: '/interview/llm-offline-batch-job-orchestration-playbook' },
        { text: 'LLM 推理容量与弹性伸缩设计', link: '/interview/llm-inference-capacity-autoscaling-playbook' },
        { text: 'LLM 在线流量准入与过载保护', link: '/interview/llm-traffic-admission-overload-control-playbook' },
        { text: 'LLM 多供应商故障切换与一致性', link: '/interview/llm-multi-provider-failover-playbook' },
        { text: 'LLM 多地域灾备与状态连续性', link: '/interview/llm-multi-region-disaster-recovery-playbook' },
        { text: 'LLM FinOps：计量与预算控制面', link: '/interview/llm-finops-metering-budget-control-plane' },
        { text: 'Test-time Compute 预算与路由', link: '/interview/test-time-compute-budget-routing-playbook' },
        { text: 'LoRA Adapter 服务化与回滚', link: '/interview/lora-adapter-serving-governance-playbook' },
        { text: '模型量化生产验收与精度回滚', link: '/interview/model-quantization-production-validation-playbook' },
        { text: '推理部署与成本治理高频问答', link: '/interview/inference-cost-qna' },
        { text: 'LLMOps 生产运营高频问答', link: '/interview/llmops-production-qna' },
        { text: 'MaaS 平台生产化高频问答', link: '/interview/maas-production-qna' },
        { text: '微调与模型平台高频问答', link: '/interview/finetuning-platform-qna' }
      ]
    }
  ]
}

function sidebarPaths() {
  return [
    {
      text: '职业学习路径与导航',
      items: [
        { text: '找到你的学习路径', link: '/paths/' },
        { text: '在校生与初次入门路线', link: '/paths/student' },
        { text: 'AI 应用开发路线', link: '/paths/application' },
        { text: '后端工程师转型路线', link: '/paths/backend' },
        { text: '推理与 Infra 路线', link: '/paths/infra' },
        { text: '算法与研究路线', link: '/paths/research' },
        { text: '前沿阅读与贡献判断', link: '/paths/frontier' },
        { text: '定位你的能力坐标', link: '/capability-map' },
        { text: '知识地图（全站筛选）', link: '/catalog' },
        { text: '阅读与分级说明', link: '/reading-guide' }
      ]
    }
  ]
}
