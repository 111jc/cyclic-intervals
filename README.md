# 指定长度与成本的环形区间纠错搜索

复现包 v1.0.0 已在 Zenodo 归档，版本 DOI 为 `10.5281/zenodo.24741882`。[Zenodo 归档](https://doi.org/10.5281/zenodo.24741882) · [GitHub Release](https://github.com/111jc/cyclic-intervals/releases/tag/v1.0.0)

[英文阅读稿](paper/en.pdf) · [本次运行日志](review/run.log)

分类给定区间长度、最小距离 d ≥ 2 时的最少查询次数，并在指定价格假设下给出最优成本。15 点容许空目标、距离 3 的例子需要 23 次查询。

## 复核结果与发表范围

SciPy 与独立 OR-Tools CP-SAT 重算 1,998 个等成本、3,404 个定价实例。例子的 384 个清洁或单翻转接收词和 4,048 个双擦除译码也已复算。

阅读稿 r2 的首页、PDF 作者字段及引用条目均署名**梁家聪（Jiacong Liang）**。文末沿用审计修订稿对 AI 推导、编程和起草的披露。一般定理依赖文章中的解析证明，有限整数规划核对所列实例。[论文引用条目](CITATION.cff)

## 代码、原稿与证据

[当前署名版 LaTeX 源码](paper/en.tex) · [审计时的原稿](source/cyclic-interval-search-reviewed.tex) · [原始对照及结果](source/results/) · [独立优化](source/independent_check.py) · [中文选题简报](evidence/research-brief-zh.pdf)

`paper/` 提供本次署名修订稿 r2 及其可编辑源码，可用 XeLaTeX 或 Tectonic 编译。`source/` 保存核验时的原版工程。[文件摘要](FILES.sha256)

## 复现

需要Python 3.10+、NumPy、支持 milp 的 SciPy、uv（运行附带的 OR-Tools 9.15.6755 脚本）。在整理总库根目录运行以下命令。脚本在临时目录中从源码构建，逐项核对 SHA-256 与原包清单，输出写到 `verification-run/`。

```sh
python research/verify.py cyclic-intervals
```

单项导出包根目录的对应命令为 `python verify.py`。可用 `--lean-bin` 指定 Lean 与 Lake 的 bin 目录。[本项复核命令](checks.json)

## 引用与许可

作者为梁家聪（Jiacong Liang）。代码及 Lean 证明采用 MIT，论文和自制图表采用 CC BY 4.0，第三方材料沿用原许可。[引用信息](CITATION.cff) · [许可适用范围与全文](LICENSE)
