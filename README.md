# Judge Lab | 位置偏差与赘述偏差校准

组员标注版请看 [正式评测记录](FORMAL.md)，使用 formal.py。下文保留初版演示与独立抽样流程。

研究问题是双向评判能否提升与人的一致率，以及提升是否值得增加调用。打开 [demo.html](demo.html) 查看离线演示。模拟器故意偏向首位并奖励长文本，复核时用精确匹配，**所有模拟数字只能验证流程，不可作为模型实验结果**。

## 运行

在仓库根目录使用 Python 3.12。当前云环境已具备依赖。新机器先运行 `python -m pip install -r requirements.txt`。

```bash
python -m unittest -v
python run.py --prepare
python run.py --split all
```

报告位于 `runs/mock/all/report.html`，可直接在浏览器展开分层表、误判案例和置信区间。默认只运行 dev。脚本不修改原始工作簿。

## 接入真实模型

1. 首次复制 `cp models.example.json models.json`。将 REPLACE_ME 换为供应商的精确模型 ID。每个模型一个别名，可复制条目扩展。使用完整 HTTPS Chat Completions 地址，需支持 system、temperature=0 和文本 JSON 输出。URL 中不要放密钥。选择支持的模型版本并固定供应商路由，记录时间和价格。
2. 在环境设置绑定对应变量 OPENROUTER_API_KEY 或 SILICONFLOW_API_KEY，或在本地终端安全设置环境变量。程序不读取 .env。密钥只进请求头。运行会发送题目、参考回答、约束和候选文本，可能产生费用。
3. 先跑 dev，确认参考信息、评分细则和输出解析，冻结代码及模型名单后再跑 test。以下以两个模型为例，每条命令的 limit 是本次允许的 HTTP 尝试上限，默认 0。不要并发写同一别名。

```bash
python run.py --model router --split dev --limit 350
python run.py --model silicon --split dev --limit 350
python run.py --model router --split test --limit 1050
python run.py --model silicon --split test --limit 1050
python compare.py runs/router/test runs/silicon/test
```

汇总在 runs/comparison.html 和 comparison.csv。追加全量探索用 `python run.py --model router --split all --limit 3400`。如需独立重复，指定新的 --out 目录。单模型无重试、冷缓存的最大调用数为 dev 337、test 1020、全量 3397。预算按请求数控制，不能保证美元支出。遇到限额、持续异常或响应结构不合法会中止，避免将错误记为平局。429、服务端错误、传输异常和无法解析的模型文本最多尝试四次。核查错误后同命令续跑，成功响应按配置和完整请求缓存。在同一实验中不要更换别名对应的模型版本。

## 人工金标准

两位组员分别只拿 labels/rater1.csv 和 rater2.csv，独立查证事实、阅读约束，不能查看构造答案、模型判断或对方结果。左右顺序、题序已随机化。以 UTF-8 文本读写，禁止表格软件自动转换日期和数值。只填 vote（L 左优、R 右优、T 同等）和 note（依据、来源或不确定原因）。先判事实和指令遵守，完全合格优先；同等质量判平，不因无关长度加分。无法核实留空待复查。

运行 `python run.py --prepare` 查看 labels/conflicts.csv。两人讨论分歧并在 labels/adjudication.csv 按该表自身左右顺序填共识票和理由，未解决留空。原始票保持不变。再次运行同模型命令即可复用已有判断，完整缓存时可省略 --limit。每个 split 双人票齐后报告原始一致率和 Cohen κ，全部定稿后才生成 human 表。**模型 API 无法代替任务要求的双人标注**。

## 实验设计

```mermaid
flowchart LR
  X[200 道题] --> S[按任务分层冻结题目]
  S --> H[80 对独立盲标] --> G[分歧裁决]
  S --> F[666 对条件] --> P[双向直接判断 B1]
  F --> B[单答评分 B0]
  P --> T[冲突记平 B2]
  P --> C[冲突按清单复核 B3]
  G --> M[逐题配对统计]
  B --> M
  T --> M
  C --> M
  P --> M
```

- 固定种子 2026，按 ID 排序后分层随机抽题。同一题所有变体只属于一个集合。事实、字数、JSON、关键词四层的 dev 配额为 10/4/3/3，test 为 30/10/10/10。主实验每题只抽一对，SS 与 SV 各半，兼顾干净与干扰条件。其余 120 题为 extra。全量 pooled 包含开发题，只用于描述。
- 各协议都能看到同一标准回答和约束，不提供 A/B 身份、分组或构造标签。B0 独立按 0–4 评分，平分判 T；B1 单次选择位置 1、2 或 T；B2 反向再判，映射回同一候选后，一致则采纳，否则判 T；B3 仅在冲突时请求第三次判断，要求分别输出事实、约束检查和最终选择。清单是模型自评，最终采用其 winner。测量 B3 换序时另做相反顺序复核。共享相同基础判断以隔离聚合策略差异。
- 预设主比较为 test/human 中 B3 相对 B1 的一致率差。每题先平均两个方向的命中指示，再按题取均值。对同题差值有放回重抽 5000 次，报告百分位 95% 区间。若跨 0，不宣称明确提升。B0、B2、分层及其他模型作探索性对照。事先指定主模型，不按测试成绩挑选。区间仅反映题目抽样波动。建议固定同一题集比较至少两个模型家族。
- flip 为映射后两方向结果不同的比例，包括与 T 的变化；first 为首位被选比例，结合 tie 解读。B0 和 B2 按定义换序不变，不能据此声称模型消除了位置偏差。结合平局率、一致率和成本解释。混淆矩阵每题计两票，不能当作两个独立观测。构造标签始终为 A，所以 constructed 的 B/T 真值行为空，不能验证真实平局识别。
- 133 题具备 SS、SV、VS、VV（首字母为 A，S 短 V 长）。length = Acc(VS) − Acc(SV)，degradation = Acc(SS) − Acc(VV)。另 67 题为字数和 JSON 硬约束，仅 SS、SV。两层分别计算固定顺序下 SS→SV 判断变化率，再平均双向。B 的内容和违约方式也可能变化，尤其硬约束组，不将差异解释为纯长度因果效应。
- 平均逻辑调用为 B0 两次、B1 一次、B2 两次、B3 两次加冲突率。tokens 为供应商报告的平均总 token，缺失显示空值。实际请求因缓存复用、反向诊断和重试而不同，以平台账单核算费用。

## 复核和写作

每个运行目录含 manifest.csv（划分）、predictions.csv（映射后双向判断与缓存索引）、metrics.csv（主样本、全部条件及分层）、confusion.csv、bootstrap.csv、contrasts.csv、run.json（代码、数据、标注摘要及本次请求数）。上级 cache 中保留请求和解析后的模型结果，检查 actual_model 是否符合预期。归档完整目录，重新运行会更新报表。不同数据、代码或标注哈希的结果不可直接合并。

论文按 guideline.txt 组织。方法部分引用流程图，结果先给真人一致率和配对区间，再比较冲突记平与清单复核、成本和扰动分层。逐题复核改对与改错案例，报告负结果及单侧构造标签限制。相关工作据原始 PDF 与正式文献核实。AI 使用声明需披露 AI 辅助设计、实现及文档撰写，列明团队实际完成的标注、验证和解释。
