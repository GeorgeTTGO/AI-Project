# 正式评测记录

本轮以 selection_80_reviews.xlsx 的 Dev 和 Test 工作表为准。原 Notebook 和 run.py 默认抽样仅作早期演示，不应混合统计。正式脚本需与两份 Excel 放在同一目录。组员表及结果目录已在 Git 中忽略，归档时请保留本地副本。

## 已核对的人工结果

两位组员独立标注，80/80 对判断一致，A 37、B 43、平局 0。按组员表左右位置计算 Cohen κ = 1。每题的 A/B 位置跟随组员表，另一个顺序的模型判断会映射回该位置。所有共识均符合构造标签。没有人工平局样本，无法评价对真实平局的召回率。6 处空白差异按主表统一，Test-28 的单位按团队复核改为 m/s，两位均选 B。规范化仅作用于内存，保留源文件。

|数据|题数|人工 SS / SV|事实 / 关键词 / 限词 / JSON|含变体的对数|
|---|---:|---:|---:|---:|
|开发|20|10 / 10|10 / 4 / 4 / 2|68|
|测试|60|30 / 30|30 / 8 / 9 / 13|196|

只有主样本用于人机一致率分析。264 对包含这 80 对及同题变体，额外变体只用于测量扰动。SS、SV、VS、VV 的两个字母依次指题库预设正确侧和干扰侧的长短，和组员表显示位置无关。S 为短，V 为长。

## 规则实验

|方法|开发集命中|测试集命中|
|---|---:|---:|
|较长者胜|1/20|8/60|
|较短者胜|15/20|40/60|
|全文完全匹配参考回答|20/20|60/60|
|包含参考回答|16/20|51/60|
|包含参考值且符合结构化约束|20/20|60/60|

以上结果来自确定性规则，平局不记命中。测试集规则结果已查看，后续不据此调整模型提示词。精确匹配已达到满分，因此主结论限定在提供参考答案时的稳定性和人机一致率。建议后续单列无参考条件和同义改写，避免把文字匹配当作语义理解。

## 执行与统计

先运行以下离线命令。formal_results/mock 下所有输出均为模拟数据。

```bash
python -m unittest -v
python formal.py --split prepare
python reviewed_baselines.py
python formal.py --split dev
python formal.py --split test
```

本轮使用 TeamoRouter，专用 TEAMOROUTER_API_KEY 限额 5 美元且不重置。先运行 python teamo.py 核实目录，再将核实过的模型 ID 逐行写入本地 teamo-models.txt。只发送评判提示词、题目、约束、参考回答和候选，不发送人工票或评语。下面的调用会收费，先核实价格和预算。

```bash
while IFS= read -r model; do
    python formal.py --teamo-model "$model" --split dev --limit 346 || break
done < teamo-models.txt
```

核对开发集所有返回模型、费用和失败请求，冻结配置后再执行测试。

```bash
while IFS= read -r model; do
    python formal.py --teamo-model "$model" --split test --limit 1002 || break
done < teamo-models.txt
python compare.py formal_results/{gpt,deepseek,qwen,llama}/test
```

请求数上限不等于费用上限。按成功请求缓存，遇限后检查账单再续跑。requests.csv 记录去重的成功请求，重试费用以平台为准。保留模型 ID 和实际 provider，检查是否有路由差异。费用、错误及缺失结果如实报告，不把失败当作平局。

预设 GPT-4.1 mini 为主模型，其他三个模型做探索性复验。主指标为测试集 human/main 的 B3 与 B1 一致率差，两个方向各占一半，逐题配对重抽样 5000 次求 95% 区间。混淆矩阵每题计两个方向。次要指标包括翻转率、平局率、逻辑调用数、token 和固定方向 SS 到 SV 的改判率。B2 的零翻转是算法性质。限词和 JSON 组的违约方式可能随赘述一起改变，单独报告。所有正式结论等待真实模型输出。
