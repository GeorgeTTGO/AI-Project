"""Build and execute a concise, offline analysis notebook."""

import nbformat as nb
from nbclient import NotebookClient
from nbconvert import HTMLExporter

cells = []


def note(text):
    cells.append(nb.v4.new_markdown_cell(text))


def code(text):
    cells.append(nb.v4.new_code_cell(text.strip()))


note("""# 换序和扩写会影响 LLM 裁判吗？
读取四个模型的保存结果。全程离线，所有比例均按题计算。""")
code("""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from batch import frozen, MODELS
from analysis import LABELS, check_replay
from run import interval

root = Path("results")
data, votes = frozen()
test = data.query("split == 'test'")
display(pd.crosstab(votes.group, votes.split, margins=True))
display(pd.crosstab(votes['first'], votes['second']))
assert data.question.nunique() == 80 and test.primary.sum() == 60
""")
note("""## 1. 检查数据
两位标注者独立判断，80 题全部一致。没有人工平局。""")
code("""
# 逐字匹配也能得满分吗？
main = test[test.primary].set_index('id')
exact = np.select([main.a == main.reference, main.b == main.reference], ['A', 'B'], default='T')
print('Exact match:', (exact == votes.loc[main.index,'human']).sum(), '/', len(main))
display(pd.read_csv(root / 'rules.csv').query("split == 'test'"))
""")
note("""## 2. 复核判断
B0 分别打分。B1 直接比较。B2 换序后有分歧就判平。B3 有分歧时按事实和约束复核。""")
code("""
# 用已保存的分数和判断重算全部预测，不访问 API
for model in MODELS:
    check_replay(model, test)

def collect(file):
    return pd.concat([pd.read_csv(root / m / 'test' / file).assign(model=LABELS[m])
                      for m in MODELS], ignore_index=True)

p = collect('predictions.csv').join(votes.human, on='id')
q = p[p.primary].copy()
# ba 已映射回原始答案。两个顺序各占一半
q['agreement'] = (q.ab.eq(q.human).astype(float) + q.ba.eq(q.human)) / 2
q['flip'] = q.ab != q.ba
q['tie'] = q[['ab','ba']].eq('T').mean(axis=1)
rates = q.groupby(['model','method'])[['agreement','flip','tie','calls','tokens']].mean()
display(rates.round(4))
""")
note("""## 3. 比较协议
B0 和 B2 的零翻转由规则保证。检查一致率和平局率是否同时变化。""")
code("""
def panels(tables):
    fig, axes = plt.subplots(1, len(tables), figsize=(11, 3), layout='constrained')
    for ax, (title, table) in zip(axes, tables.items()):
        x = table.reindex(list(LABELS.values())) * 100
        ax.imshow(x, cmap='Blues', vmin=0, vmax=max(5, x.max().max()), aspect='auto')
        ax.set_xticks(range(len(x.columns)), x.columns)
        ax.set_yticks(range(len(x)), x.index)
        ax.set_title(title, fontsize=11)
        for (i,j), val in np.ndenumerate(x.values):
            color = 'white' if val > 0.6 * max(5, x.max().max()) else 'black'
            ax.text(j, i, f'{val:.1f}', ha='center', va='center', color=color)
    plt.show()

panels({key.title() + ' (%)': rates[key].unstack() for key in ['agreement','flip','tie']})
""")
note("""## 4. 检查扩写
SS 为两项短答。SV 扩写干扰项，VS 扩写正确项，VV 两项都扩写。额外变体没有人工票。""")
code("""
# 固定题目和顺序，仅改变一项
w = p.pivot(index=['model','method','id'], columns='condition', values=['ab','ba'])
def change(left, right):
    valid = w.dropna(subset=[('ab', left), ('ab', right)])
    diff = sum(valid[o,left].ne(valid[o,right]).astype(float) for o in ['ab','ba']) / 2
    return diff.groupby(level=['model','method']).mean().unstack()

panels({'SS to SV (60)': change('SS','SV'), 'SS to VS (38)': change('SS','VS'),
        'SV to VV (38)': change('SV','VV')})
display(pd.read_csv(root / 'length_changes.csv').query(
    "method == 'B1' and scope in ['factual','contains_keyword','max_words','json_format'] and transition == 'SS-SV'"
)[['model','scope','n','changed_orders','estimate']])
""")
note("""## 5. 估计改进幅度
按题配对重抽样 5000 次。若所有差值都是零，区间退化，仍不能证明两种方法等效。""")
code("""
wide = q.pivot(index=['model','id'], columns='method', values='agreement')
delta = wide.B3 - wide.B1
stats = [dict(model=m, **dict(zip(['difference','low','high'], interval(g))))
         for m,g in delta.groupby(level='model')]
display(pd.DataFrame(stats))
print('Upper bound if no event in 60 independent questions:', round(1 - .05**(1/60), 4))
""")
note("""## 6. 额外对照
重复原顺序测波动。两项都放参考答案测判平。隐藏参考答案测依赖程度。""")
code("""
diagnostics = pd.read_csv(root / 'diagnostics.csv').query("scope == 'all'")
display(diagnostics[['model','n','same_order_change','identical_tie','hit','flip','reference_gap']].round(4))
""")
note("""无参考时再重复原顺序，比较换序和重复造成的改判。以下分析为探索性结果。""")
code("""
from IPython.display import Image
display(Image(filename='paper/effect.png', width=740))
sensitivity = pd.read_csv(root / 'sensitivity.csv')
display(sensitivity[['model','swap','repeat','swap_only','repeat_only','holm']])
display(pd.read_csv(root / 'blind_effects.csv').round(4))
""")
note("""## 7. 混淆矩阵与分歧
每种方法每个模型计 120 次方向判断。下表也包含变体的分歧。""")
code("""
matrix = collect('confusion.csv').query("target == 'human'")
display(matrix.set_index(['model','method','truth'])[['A','B','T']].unstack().fillna(0).astype(int))
events = pd.read_csv(root / 'conflicts.csv')
display(events.head(10))
if len(events):
    first = events.iloc[0]
    example = test[(test.id == first.id) & (test.condition == first.condition)].iloc[0]
    for field in ['question','rule','reference','a','b']:
        print(field, example[field])
""")
note(
    """独立评分的 5 次失误都出在 JSON 题。看过错误后，我们用格式检查处理平局，仍需新数据验证。"""
)
code("""
repair = pd.read_csv(root / 'repair.csv').query("split == 'test'")
display(repair[['model','before','after','improved','harmed']].round(4))
""")
note("""## 8. 成本
逻辑调用数用于比较方法。实际请求已去重，美元价格按截图估算，不含失败重试。""")
code("""
costs = pd.read_csv(root / 'protocols.csv').query("scope == 'primary'").copy()
costs['usd_per_1000'] = costs.usd_est * 1000
display(costs[['model','method','calls','tokens','usd_per_1000']].round(4))
ledger = pd.read_csv(root / 'ledger.csv')
display(ledger.groupby('stage').sum(numeric_only=True).round(4))
""")
note(
    "## 结论\\n有参考答案时，直接比较已达到满分。无参考时，复核对不同模型的影响不同。换序改判还可能来自重复调用的波动。"
)
if __name__ == "__main__":
    book = nb.v4.new_notebook(
        cells=cells,
        metadata={
            "kernelspec": dict(
                name="python3", display_name="Python 3", language="python"
            )
        },
    )
    NotebookClient(book, kernel_name="python3", timeout=150).execute()
    nb.write(book, "Evaluation.ipynb")
    html, _ = HTMLExporter().from_notebook_node(book)
    with open("Evaluation.html", "w", encoding="utf-8") as f:
        f.write(html)
