# NL2SQL 航班业务测评工程

针对航班查询 AI Agent 中的 NL2SQL 模块，使用 Qwen3-32B（Groq）完成业务场景专项测评。

## 核心指标

| 指标 | 说明 | 来源 |
|------|------|------|
| Spider 85% 零样本准确率 | 公开基准，通用 NL2SQL 能力 | 社区测评参考值 |
| 业务 92% SQL 语法正确率 | 本项目自测航班场景指标 | 自动化测评统计 |

**语法正确率公式**：语法合法可执行用例数 / 总测试用例数

判定标准：SQL 在 SQLite 中无语法报错、表名字段名合法、可正常执行。

## 项目结构

```
260612｜NL2SQL-Eval/
├── db_schema.py          # 数据表结构描述（Prompt 输入）
├── test_cases.py         # 115 条航班测试问句
├── nl2sql_evaluator.py   # 批量调用模型、语法校验、执行测评
├── report_generator.py   # 输出测评报告、正确率、错误统计
├── init_database.py      # 初始化 SQLite 航班数据库
├── run_eval.py           # 测评主入口
├── data/flights.db       # 航班业务库（运行后生成）
├── reports/              # 测评报告输出目录
├── .env.example          # Groq Key 配置模板
└── requirements.txt
```

## 测试用例覆盖

- 时间筛选：按日期、早晚航班（20 条）
- 价格筛选：最低价、价格区间（20 条）
- 起降地筛选：出发地/目的地匹配（20 条）
- 多条件混合：日期+价格+航空公司（20 条）
- 排序聚合：最贵/最便宜、时长最短、计数统计（20 条）
- 模糊口语化问句（15 条）

## 快速开始

### 1. 安装依赖

```bash
cd "260612｜NL2SQL-Eval"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 配置 Groq API Key

```bash
cp .env.example .env
# 编辑 .env，填入 GROQ_API_KEY
```

在 [Groq Console](https://console.groq.com/) 获取 API Key。

### 3. 初始化数据库

```bash
python init_database.py
```

### 4. 运行测评

```bash
# 完整测评（115 条用例）
python run_eval.py

# 快速测试（仅 5 条）
python run_eval.py --limit 5

# 仅测评某个场景
python run_eval.py --category 价格筛选

# 验证环境（不调用 API）
python run_eval.py --dry-run
```

### 5. 查看报告

测评完成后在 `reports/` 目录生成：

- `eval_report_*.md` — Markdown 测评报告
- `eval_results_*.json` — 完整 JSON 结果
- `eval_results_*.csv` — CSV 汇总表

## 测评流程

1. 加载本地 SQLite 航班数据库
2. 读取业务测试问句列表（115 条）
3. 携带表结构 + Prompt 调用 Qwen3-32B(Groq) 生成 SQL
4. 对每条 SQL 做语法校验 + 数据库执行试跑
5. 统计总用例、正确数、错误数、语法正确率
6. 输出测评报告、错误用例汇总、失败原因分类

## 错误分类

- 语法错误（函数不兼容、标点、关键字错误）
- 字段/表名幻觉错误
- 逻辑条件错误
- 排序/聚合误用

## 简历指标溯源

基于自建 115 条航班业务多场景测试用例，自动化批量调用 Qwen3-32B 生成 SQL，通过 SQLite 引擎直接执行校验语法合法性，统计得出业务 SQL 语法正确率。同时参考公开 Spider 基准零样本准确率 85% 完成模型选型对比。
