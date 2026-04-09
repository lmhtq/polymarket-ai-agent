# LLM 驱动 Polymarket 交易策略：可行性研究报告

> 撰写时间：2026-04  
> 研究范围：学术文献、开源项目实证、市场微观结构、监管环境、策略可行性  
> 核心问题：**用 LLM 概率估计作为 Alpha 来源，在 Polymarket 上盈利是否可行？**

---

## 目录

1. [文献综述](#1-文献综述)
2. [已有项目与实证](#2-已有项目与实证)
3. [LLM 预测校准能力评估](#3-llm-预测校准能力评估)
4. [Polymarket 市场微观结构](#4-polymarket-市场微观结构)
5. [策略可行性分析](#5-策略可行性分析)
6. [对我们系统的建议](#6-对我们系统的建议)
7. [结论与风险提示](#7-结论与风险提示)

---

## 1. 文献综述

### 1.1 核心论文

#### (a) "Approaching Human-Level Forecasting with Language Models"
- **作者**: Danny Halawi, Fred Zhang, Chen Yueh-Han, Jacob Steinhardt (UC Berkeley)
- **发表**: NeurIPS 2024 ([arXiv:2402.18563](https://arxiv.org/abs/2402.18563))
- **方法**: 检索增强型 LLM pipeline — 自动生成搜索查询 → 检索日期约束的新闻 → LLM 排序/过滤 → 摘要 → 预测生成 → trimmed mean 聚合
- **数据集**: Metaculus + Good Judgment Open，仅包含模型训练截止日期之后的问题
- **关键发现**:
  - LLM 系统在配合高质量信息检索后，准确度**接近或有时超过**人类预测众包聚合
  - Brier Score 在有 RAG 增强时显著优于纯 zero-shot
  - 代码开源: [github.com/dannyallover/llm_forecasting](https://github.com/dannyallover/llm_forecasting)
- **对我们的意义**: 证明 RAG 是必要条件，纯 LLM 推理远远不够

#### (b) "PolySwarm: A Multi-Agent LLM Framework for Prediction Market Trading"
- **作者**: Rajat M. Barot, Arjun S. Borkhatariya
- **发表**: arXiv 2026 ([arXiv:2604.03888](https://arxiv.org/abs/2604.03888))
- **方法**: 50 个多样化 LLM "人格" 独立预测 → 信心加权贝叶斯聚合 → KL 散度识别市场低效 → 延迟套利模块
- **关键发现**:
  - 集成方法的 Brier Score **一致优于**单模型基线和市场价格
  - 在部分测试集上**接近甚至超过**顶级人类超级预测者
  - 信息论分析（KL 散度、JS 散度）可有效识别套利机会
- **对我们的意义**: 多模型集成 > 单模型；我们当前的单次 LLM 调用架构过于简陋

#### (c) "AlphaAgent: LLM-Driven Alpha Mining with Regularized Exploration"
- **发表**: arXiv 2025 ([arXiv:2502.16789](https://arxiv.org/abs/2502.16789))
- **核心发现**:
  - LLM 信号如不刻意正则化，会趋于同质化 → alpha 快速衰减
  - AST 正则化 + 假设对齐可延缓因子拥挤
  - **Alpha 衰减是系统性风险**：当多个参与者使用相似模型时，边际优势加速消失
- **对我们的意义**: 如果所有 Polymarket bot 都用 GPT/Claude 做预测，alpha 会迅速收敛至零

#### (d) ForecastBench 基准测试
- **来源**: [forecastbench.org](https://forecastbench.org/)
- **持续跟踪**: 真实世界预测问题的 LLM vs 人类基准
- **趋势**: 预测 LLM 与超级预测者在 **~2027 年**（95%CI: 2026-2028）达到平价

#### (e) Metaculus AI Benchmarking Series (Q3 2024 - Q1 2025)
- **来源**: [metaculus.com](https://www.metaculus.com/notebooks/38673/q1-ai-benchmarking-results/), [LessWrong 分析](https://www.lesswrong.com/posts/rDy5z8ZEtMrEGnfBd/q1-ai-benchmark-results-pro-forecasters-crush-bots)
- **Head-to-head 得分** (负数=bot 劣于人类 pro):
  - Q3 2024: **-11.3**
  - Q4 2024: **-8.9**
  - Q1 2025: **-17.7**
- **结论**: Bot 在统计显著性水平上仍不如专业人类预测者 (p=0.001)

### 1.2 相关综述论文

| 论文 | 发表 | 核心观点 |
|------|------|----------|
| "Large Language Models in Equity Markets" | Frontiers in AI, 2025 | 80+ 研究综述；LLM 在非结构化数据融合上优势明显，但可解释性和实盘验证仍不足 |
| "Stock Market Forecasting: From Traditional to LLMs" | Computational Economics, 2025 | LLM 优于传统 ML，但泛化能力和跨市场适用性存疑 |
| "Humans vs. LLMs: Judgmental Forecasting in an Era of..." | ScienceDirect, 2024 | 系统比较人类与 LLM 判断力预测，LLM 超过普通人但不及专家 |

---

## 2. 已有项目与实证

### 2.1 公开 Bot 表现（需极度警惕幸存者偏差）

| Bot/钱包 | 声称收益 | 策略 | 可信度评估 |
|-----------|----------|------|------------|
| 0x8dxd | $313 → $437,600 (139,000%) | 套利 + 动量 | ⚠️ 极端案例，98% 胜率可能含套利填充 |
| Claude AI bot (finbold 报道) | $1 → $3.3M | 快速套利，体育市场为主 | ⚠️ 来源为加密媒体，未经独立审计 |
| OpenClaw bot | $115K/周 | 高频做市，47K+ 微交易 | ⚠️ OpenClaw 自家博客报道 |
| Polybot Arena 排行榜 | abrak25: $13K+/日 | 加密短期预测 | ⚠️ 仅展示幸存者 |

**幸存者偏差警告**: 一项对 **8600 万笔交易**的分析表明：
- Polymarket 用户在一年内向 bot 类账户**净亏损约 $4000 万**
- 前三名最激进的钱包净赚超 $420 万
- **绝大多数参与者（包括 bot）的平均收益为负**
- 来源: [Yahoo Finance](https://finance.yahoo.com/news/polymarket-users-lost-millions-dollars-143016473.html)

### 2.2 开源项目架构

| 项目 | GitHub | 核心特点 |
|------|--------|----------|
| **Polymarket/agents** (官方) | [polymarket/agents](https://github.com/polymarket/agents) | 官方框架，RAG 支持，模块化 |
| **guberm/polymarket-bot** | [guberm/polymarket-bot](https://github.com/guberm/polymarket-bot) | AI 集成 + Kelly sizing，Python/.NET |
| **djienne/Polymarket-bot** | [djienne/Polymarket-bot](https://github.com/djienne/Polymarket-bot) | 双策略引擎（套利 + 动量），HFT 级基础设施 |
| **dylanpersonguy/... Trading Bot** | [GitHub](https://github.com/dylanpersonguy/Fully-Autonomous-Polymarket-AI-Trading-Bot) | 多模型集成，15+ 风控检查，fractional Kelly |
| **datori/market-edge** | [datori/market-edge](https://github.com/datori/market-edge) | LLM 驱动的预测市场交易系统 |

### 2.3 盈利 Bot 的真实策略分布

根据链上数据分析，盈利 bot 的 alpha 来源排序：

1. **单市场即时套利** (~70% 的 bot 利润) — YES + NO 价格之和 < $1 时买入两侧
2. **做市/提供流动性** (~20%) — 挂单赚 bid-ask spread + maker rebate
3. **新闻反应速度** (~8%) — 比市场更快反应突发事件
4. **LLM 概率估计优势** (~2%) — 纯信息优势，我们系统的策略类型

**关键洞察**: 绝大多数成功 bot 的 alpha 不来自"预测更准"，而来自**执行速度和市场微观结构**套利。纯粹依赖 LLM 概率估计的策略属于竞争最激烈、边际最薄的领域。

---

## 3. LLM 预测校准能力评估

### 3.1 量化基准数据

| 预测者类型 | Brier Score | 备注 |
|------------|-------------|------|
| 随机猜测 (50/50) | 0.250 | 最差基线 |
| 普通人类众包 | 0.110 - 0.130 | Metaculus 社区聚合 |
| **最佳 LLM (GPT-4.5/4o)** | **0.101 - 0.103** | ForecastBench 2025 |
| **人类超级预测者** | **0.081** | Good Judgment / ForecastBench |
| 完美预测 | 0.000 | 理论最优 |

### 3.2 关键校准特征

**LLM 的优势:**
- 超过普通公众/众包水平的预测准确度
- 处理速度快、成本低、可大规模并行
- 在有 RAG 增强的情况下，信息综合能力强
- 可以 24/7 持续监控

**LLM 的劣势:**
- **校准偏差**: 倾向过度自信（概率偏极端），伤害 Brier Score
- **范围敏感性不足**: 对相似但微妙不同的问题，概率调整不够精确
- **训练数据依赖**: 对训练截止日期后的事件预测能力有限（RAG 可缓解但不能根治）
- **叙事偏差**: CoT (Chain-of-Thought) 推理有时反而恶化校准
- **同质化风险**: 所有主流 LLM 的预测趋于收敛

### 3.3 LLM vs 市场价格

这是我们策略的核心假设：**LLM 概率估计 > 市场价格反映的概率**。

现有证据对此假设**不支持或仅弱支持**:

1. **市场价格本身就是聚合预测**: Polymarket 价格已反映了大量参与者（包括 bot）的信息
2. **LLM Brier Score (0.10) 仅略优于社区聚合 (0.11-0.13)**，但**劣于超级预测者 (0.08)**
3. Polymarket 的活跃交易者约 19 万人 + 大量 bot，市场效率在提升
4. LLM 的信息集 ⊆ 市场参与者的信息集（市场还包含内部信息、领域专家知识等）

**结论**: LLM 概率估计不太可能系统性地优于高流动性 Polymarket 市场的定价。在低流动性、冷门市场中可能存在短暂的信息优势窗口。

---

## 4. Polymarket 市场微观结构

### 4.1 费用结构

| 费用类型 | 金额 | 备注 |
|----------|------|------|
| Taker 费 (加密) | 最高 1.80%（50% 概率时） | `fee = C × feeRate × p × (1-p)` |
| Taker 费 (政治) | 最高 1.00% | 概率越接近极端，费率越低 |
| Taker 费 (体育) | 最高 0.75% | |
| Taker 费 (地缘政治) | 0% | |
| Maker 费 | **0%** | 反而有 20-25% 的 taker 费返还 |
| 赢家税 | 0% | 正确预测 $1 全额结算 |
| 链上 gas 费 | < $0.05 | Polygon 网络 |

**对我们策略的影响**:
- 在 50% 概率市场买入，单向 taker 费约 **0.45%** (政治市场)
- 买入 + 卖出全程交易成本约 **0.9-1.0%**
- 如果通过结算退出（持有到期），只有买入时的 taker 费

### 4.2 流动性与滑点

- **主流市场**: 选举、体育大赛等深度可达百万美元级，spread 较窄 (1-3%)
- **冷门市场**: liquidity 可能仅 $1K-$10K，spread 可达 5-10%
- **实际滑点**: 活跃市场 1-5%，对 $50 的仓位影响约 $0.5-$2.5
- **最佳执行时间**: 美国东部时间白天流动性最好

### 4.3 市场规模与趋势

- **2025 年全平台交易量**: $7.5B - $21.5B+
- **月均交易量**: $1B+，大事件月份可达 $2.5-3.5B
- **日交易量**: 常态 ~$200-400M
- **活跃交易者**: ~19.3 万（2025），但平均交易额增至 ~$4,800/人
- **趋势**: 散户减少 57%，机构和鲸鱼主导，bot 占比持续上升

### 4.4 平台最近变化

- 2026 年初取消 500ms 订单延迟，实现即时执行
- 强化 maker rebate 机制，鼓励挂单而非抢单
- 动态费率设计抑制纯套利策略

---

## 5. 策略可行性分析

### 5.1 盈利条件数学模型

我们系统的核心逻辑:

```
净边际 = |LLM概率估计 - 市场价格| - 交易成本 - 滑点
```

假设条件:
- LLM Brier Score: 0.10 (当前最佳水平)
- 市场有效定价 Brier Score: ~0.12 (社区聚合级别)
- 平均交易成本 (taker fee): ~0.5% (单向)
- 平均滑点: ~1% (对 $50 仓位)
- 总成本: ~1.5% (单向) 或 ~3% (往返，如中途卖出)

**要盈利，需要: 平均概率估计优势 > 1.5%（持有到期）或 > 3%（中途退出）**

### 5.2 概率估计优势可行性

| 场景 | LLM 能否提供 > 1.5% 边际？ | 评估 |
|------|---------------------------|------|
| 高流动性政治市场 (选举) | **极不可能** | 信息充分定价，数千交易者，Brier 差距仅 0.01-0.02 |
| 中等流动性事件市场 | **偶尔可能** | 突发新闻后的短暂窗口，市场反应延迟 |
| 低流动性冷门市场 | **有可能** | 信息不对称较大，但 spread 和滑点也更高 |
| 短期体育/加密市场 | **不太可能** | 已被 HFT bot 充分套利 |

### 5.3 Kelly 仓位分析（我们的参数）

当前设定: `KELLY_FRACTION = 0.25`, `MAX_POSITION_USDC = 50`, `MIN_EDGE_PCT = 5`

假设我们发现一个 LLM 估计 60%、市场定价 50% 的机会 (10% edge):

```python
# Kelly 计算
odds = (1/0.50) - 1 = 1.0  # 市场赔率
p = 0.60                     # 我们的估计
q = 0.40
kelly_f = (1.0 * 0.60 - 0.40) / 1.0 = 0.20  # 20% full Kelly
fractional = 0.20 * 0.25 = 0.05               # 5% of bankroll
size = 0.05 * 200 = $10                        # $10 仓位
```

- 如果这个预测**正确**: 赚 $10 (100% return on position)
- 如果这个预测**错误**: 亏 $10
- **但**: 10% edge 是否真实存在极其可疑。LLM Brier 优势仅 ~0.02，换算成单题概率优势远小于 10%

### 5.4 期望收益模拟

保守假设:
- 每周发现 3 个交易机会
- 平均 "真实" edge: 2-3%（考虑 LLM 校准误差后）
- 交易成本: 1.5%
- 净 edge: 0.5-1.5%
- 平均仓位: $10 (Kelly 在低 edge 时给出小仓位)
- 每周期望利润: 3 × $10 × 1% = **$0.30**
- **年化期望利润: ~$15** (不含方差风险)

激进假设:
- 每周 10 个机会
- 平均 "真实" edge: 5%（乐观）
- 净 edge: 3.5%
- 平均仓位: $20
- 每周期望利润: 10 × $20 × 3.5% = **$7**
- **年化期望利润: ~$365**

### 5.5 核心矛盾

| 问题 | 分析 |
|------|------|
| **Alpha 来源单一** | 100% 依赖 LLM 概率估计优于市场——而这是最难持续的 alpha |
| **Alpha 衰减** | 越来越多 bot 使用相似 LLM，市场效率提升，边际持续收窄 |
| **成本结构** | LLM API 调用成本 (尤其 Tier 2-3) 可能超过交易利润 |
| **规模不经济** | $50 max position 下，即使有 edge 也赚不了几块钱 |
| **与套利 bot 不同** | 套利 bot 无需预测，是确定性利润；我们是概率赌注 |

### 5.6 与套利策略的对比

| 维度 | LLM 预测策略 (我们) | 套利策略 (成功 bot) |
|------|---------------------|---------------------|
| Alpha 来源 | 概率估计优势 (不确定) | 价格低效 (确定性) |
| 年化 bot 利润总额 | 估计 ~$1M 全行业 | ~$40M/年 已验证 |
| 竞争壁垒 | 低（人人都能调 API） | 中高（需要延迟优化、资金规模） |
| 风险特征 | 单笔高方差 | 单笔低方差、高频率 |
| 资金需求 | 低 | 高（做市需要大量资本） |
| 适合小资金？ | 理论上是，但绝对收益极低 | 否 |

---

## 6. 对我们系统的建议

### 6.1 如果继续开发（谨慎推进路径）

#### 6.1.1 关键架构升级

1. **多模型集成 (Critical)**
   - 当前: 单次 LLM 调用 (Tier 2)
   - 建议: 3-5 个不同模型并行预测 → 加权聚合 (参考 PolySwarm)
   - 实现: 在 `llm.py` 中增加 `ensemble_predict()` 方法，调用 Tier 2 的 gemini/gpt/claude
   - **预期效果**: Brier Score 提升 5-10%，减少单模型偏差

2. **RAG 增强 (Critical)**
   - 当前: 仅用 crawler 收集的新闻片段
   - 建议: 实现完整的检索增强管线（参考 Halawi et al.）
     - 自动生成搜索查询
     - 多源检索 (Google News, Twitter/X, 专业数据源)
     - LLM 排序和过滤检索结果
     - 日期约束的信息过滤
   - **预期效果**: 信息时效性和覆盖面大幅提升

3. **校准后处理 (Important)**
   - LLM 原始概率存在系统性偏差
   - 建议: 用历史数据拟合 Platt scaling 或 isotonic regression 做校准
   - 维护一个 calibration log: 每次预测的 (估计概率, 实际结果) 对

4. **市场选择策略 (Important)**
   - 不要在高流动性市场与 HFT bot 竞争
   - 聚焦: 流动性 $1K-$50K 的中小市场、信息不对称较大的事件市场
   - 增加: 市场类型过滤器（优先地缘政治 0% fee 市场）

5. **成本控制 (Important)**
   - 追踪 LLM API 成本 vs 交易利润
   - 设置: 每日/周 API 成本上限
   - 当 `API成本 > 预期利润 * 0.3` 时暂停交易

#### 6.1.2 配置参数优化

```python
# 当前 → 建议
MIN_EDGE_PCT = 5       # → 8-10（提高门槛减少假信号）
KELLY_FRACTION = 0.25  # → 0.15（更保守，因为 edge 估计不可靠）
MAX_POSITION_USDC = 50 # → 保持（作为学习阶段合理）
MIN_LIQUIDITY_USDC = 1000  # → 5000（避免低流动性陷阱的滑点）
MAX_TIME_TO_EXPIRY_H = 168 # → 720（30天）扩大搜索空间
```

#### 6.1.3 新增必要组件

- **Backtesting 框架**: 用历史 Polymarket 数据回测策略，这是在实盘之前**必须完成**的步骤
- **PnL 归因系统**: 区分利润来自 edge 准确性 vs Kelly sizing vs 运气
- **基准比较**: 每月对比 "始终买 50/50" 策略 vs 我们的 LLM 策略
- **LLM 概率 vs 市场价格的追踪日志**: 记录每次 LLM 预测并与最终结果比较

### 6.2 替代策略方向（可能更有价值）

#### 6.2.1 做市策略（转型方向 A）
- 利用 LLM 估计的 fair value 作为中间价
- 在 fair value ± spread 处挂双边单
- 赚取 bid-ask spread + 20-25% maker rebate
- **优势**: 不需要 LLM 极其精准，只需要大致正确
- **劣势**: 需要更多资金、更复杂的订单管理

#### 6.2.2 新闻驱动快速反应（转型方向 B）
- 聚焦: 突发新闻 → LLM 快速评估影响 → 在市场反应前建仓
- 时间窗口: 秒到分钟级
- **优势**: 有实证支持（新闻反应速度是可验证的 alpha）
- **劣势**: 需要极低延迟基础设施，与 HFT bot 竞争

#### 6.2.3 跨市场套利辅助（转型方向 C）
- LLM 识别逻辑相关的市场对（如 "X 当选" 和 "Y 政策通过"）
- 发现条件概率不一致时套利
- **注意**: 研究表明 62% 的 LLM 检测到的组合套利机会实际不可执行（滑点、执行延迟）

### 6.3 最低可行验证方案 (MVP Validation)

**在投入更多开发资源之前，建议先完成以下验证:**

1. **历史校准测试** (1-2 周)
   - 收集 100+ Polymarket 已结算市场
   - 用当前 LLM 管线生成概率估计（用历史信息模拟）
   - 比较 LLM 估计 vs 当时市场价格 vs 实际结果
   - 计算 Brier Score 并与市场价格的 Brier Score 对比

2. **模拟交易分析** (2-4 周)
   - 扩展当前 DRY_RUN 模式的记录
   - 追踪每个"交易"的: LLM 概率、市场价格、最终结果、假设 PnL
   - 累计 50+ 个模拟交易后评估净收益

3. **成本-收益阈值** (持续)
   - 如果模拟 50 笔交易后净收益 < LLM API 成本: **停止开发**
   - 如果净收益 > 3× API 成本: 考虑小资金实盘
   - 如果净收益 1-3× API 成本: 需要更多数据或架构改进

---

## 7. 结论与风险提示

### 7.1 总体可行性评估

| 维度 | 评估 | 置信度 |
|------|------|--------|
| LLM 能否提供概率估计 alpha？ | **微弱且不稳定** | 75% |
| Alpha 是否足以覆盖交易成本？ | **在当前架构下大概率不行** | 70% |
| 升级架构后能否盈利？ | **可能微利，但绝对金额很小** | 50% |
| 是否值得投入开发资源？ | **作为学习/研究项目值得，作为盈利项目不确定** | 65% |
| 长期 alpha 可持续性？ | **随竞争加剧持续衰减** | 80% |

### 7.2 核心结论

**直白结论: 纯 LLM 概率预测驱动的 Polymarket 交易，在当前技术水平下，大概率是微利或亏损策略。**

支持这一结论的证据:

1. **LLM 校准差距客观存在**: 最佳 LLM (Brier 0.10) vs 超级预测者 (Brier 0.08)，20% 差距意味着 LLM 概率估计尚不能稳定击败市场定价
2. **市场效率在快速提升**: 19 万+ 交易者 + 大量 bot，Polymarket 正在成为一个越来越有效的市场
3. **成功 bot 靠的不是预测**: $40M 套利利润 vs 极少有公开验证的"纯预测" alpha
4. **Alpha 衰减是结构性问题**: 当所有人用同样的 LLM，预测趋同，edge 消失
5. **小资金放大了成本问题**: $50 仓位赚 2% = $1，一次 Tier 2 LLM 调用可能花 $0.1-0.5

### 7.3 建议行动路径

```
Phase 0 (当前): DRY_RUN 模式 → 收集数据
                ↓
Phase 1 (1-2月): 历史回测 + 校准评估
                ↓ 如果 LLM Brier < 市场 Brier
Phase 2 (2-3月): 实现多模型集成 + RAG + 校准后处理
                ↓ 如果模拟 PnL > 3× API 成本
Phase 3 (3-6月): 小额实盘 ($50-200 总资金)
                ↓ 如果 3 个月累计盈利
Phase 4 (6-12月): 考虑做市策略转型，提高资金利用率
```

**如果 Phase 1 结果显示 LLM 概率估计的 Brier Score 不优于 Polymarket 市场价格: 建议将精力转向其他项目。**

### 7.4 风险清单

| 风险类型 | 描述 | 严重程度 | 缓解措施 |
|----------|------|----------|----------|
| **Alpha 不存在** | LLM 概率估计不优于市场 | 🔴 高 | Phase 1 验证 |
| **Alpha 衰减** | 竞争加剧导致 edge 消失 | 🔴 高 | 持续监控，及时退出 |
| **LLM 成本** | API 费用超过利润 | 🟡 中 | 成本追踪 + 上限 |
| **智能合约风险** | Polymarket/Polygon 合约漏洞 | 🟡 中 | 小仓位 + 分散 |
| **监管风险** | 中国用户合规问题 | 🟡 中 | VPN/法律咨询 |
| **市场操纵** | 低流动性市场被操纵 | 🟡 中 | 流动性门槛过滤 |
| **过拟合** | 回测过度优化 | 🟡 中 | 样本外验证 |
| **平台风险** | Polymarket 政策变化、费率调整 | 🟢 低 | 已获 CFTC 批准，趋于稳定 |

### 7.5 监管环境概要

- **美国联邦**: Polymarket 已获 CFTC Designated Contract Market (DCM) 批准 (2025.11)，作为衍生品交易所合法运营
- **美国州级**: 多州（亚利桑那、康涅狄格、伊利诺伊、马萨诸塞、内华达）仍以赌博法抵制，联邦 vs 州的管辖权争议进行中
- **非美国用户**: 可通过加密钱包直接访问（现状），但长期合规前景不明
- **总体趋势**: 监管合法化方向明确，但地区差异仍存在

---

## 附录 A: 主要参考资料

### 学术论文
1. Halawi et al., "Approaching Human-Level Forecasting with Language Models," NeurIPS 2024. [arXiv:2402.18563](https://arxiv.org/abs/2402.18563)
2. Barot & Borkhatariya, "PolySwarm: A Multi-Agent LLM Framework for Prediction Market Trading," arXiv 2026. [arXiv:2604.03888](https://arxiv.org/abs/2604.03888)
3. "AlphaAgent: LLM-Driven Alpha Mining with Regularized Exploration," arXiv 2025. [arXiv:2502.16789](https://arxiv.org/abs/2502.16789)
4. "Humans vs. LLMs: Judgmental Forecasting in an Era of Advanced AI," ScienceDirect 2024. [链接](https://www.sciencedirect.com/science/article/pii/S0169207024000700)
5. "Large Language Models in Equity Markets: Applications, Techniques, and Insights," Frontiers in AI 2025. [链接](https://www.frontiersin.org/journals/artificial-intelligence/articles/10.3389/frai.2025.1608365/full)
6. "LLM-as-a-Prophet: Understanding Predictive Intelligence," OpenReview 2025. [链接](https://openreview.net/forum?id=VpiHkMSPqI)

### 基准与排行榜
7. ForecastBench: [forecastbench.org](https://forecastbench.org/)
8. Metaculus AI Benchmarking Q1 2025: [metaculus.com](https://www.metaculus.com/notebooks/38673/q1-ai-benchmarking-results/)
9. Good Judgment: Human vs AI Forecasts: [goodjudgment.com](https://goodjudgment.com/human-vs-ai-forecasts/)

### 市场数据与分析
10. Polymarket Official Docs - Fees: [docs.polymarket.com/trading/fees](https://docs.polymarket.com/trading/fees)
11. "How AI Trading Bots Are Making Millions on Polymarket": [andrew.ooo](https://andrew.ooo/posts/ai-trading-bots-polymarket-profits/)
12. "Polymarket users lost millions to bot-like bettors," Yahoo Finance: [链接](https://finance.yahoo.com/news/polymarket-users-lost-millions-dollars-143016473.html)
13. "How Prediction Markets Actually Grew in 2025," Forbes: [链接](https://www.forbes.com/sites/boazsobrado/2025/12/16/how-prediction-markets-actually-grew-in-2025/)
14. "Combinatorial Arbitrage in Prediction Markets": [Substack](https://navnoorbawa.substack.com/p/combinatorial-arbitrage-in-prediction)
15. Polymarket Analytics: [polymarketanalytics.com](https://polymarketanalytics.com/)

### 开源项目
16. Polymarket/agents (官方): [github.com/polymarket/agents](https://github.com/polymarket/agents)
17. LLM Forecasting (Halawi): [github.com/dannyallover/llm_forecasting](https://github.com/dannyallover/llm_forecasting)
18. market-edge: [github.com/datori/market-edge](https://github.com/datori/market-edge)

---

## 附录 B: 我们系统当前架构概要

```
RSS/Reddit/Polymarket API → Crawler
        ↓
    新闻去重/分类 (Tier 0: mimo/gpt-5-nano)
        ↓
    新闻评分/市场匹配 (Tier 1: MiniMax/doubao/gpt-5-mini)
        ↓
    概率估计 (Tier 2: gemini-2.5-pro/gpt-5.1/claude-sonnet-4-6)
        ↓
    深度分析 (Tier 3: gpt-5.2/gemini-3.1-pro/claude-sonnet-4-6)
        ↓
    Edge Filter (≥5% edge + ≥60 confidence + liquidity ≥$1K)
        ↓
    Kelly Sizing (0.25 fraction, max $50/市场, max $200 总额)
        ↓
    Risk Gate (止损30%, 冷却1h, max 10 个持仓)
        ↓
    Execution (当前: DRY_RUN 纸交易)
```

**关键参数**: `MAX_POSITION_USDC=50`, `KELLY_FRACTION=0.25`, `MIN_EDGE_PCT=5`, `MIN_LIQUIDITY_USDC=1000`

---

*本报告基于截至 2026 年 4 月的公开信息编写。预测市场领域发展极快，建议每季度更新一次评估。*
