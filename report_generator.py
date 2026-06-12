"""测评报告生成：正确率统计、错误分类汇总、Markdown 报告输出。"""

import json
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd

from nl2sql_evaluator import ErrorCategory, EvalResult


def compute_stats(results: list[EvalResult]) -> dict:
    total = len(results)
    correct = sum(1 for r in results if r.is_correct)
    incorrect = total - correct
    accuracy = (correct / total * 100) if total > 0 else 0.0

    category_counts = Counter(
        r.error_category.value for r in results if not r.is_correct and r.error_category
    )
    test_category_stats: dict[str, dict] = {}
    for r in results:
        cat = r.test_case.category
        if cat not in test_category_stats:
            test_category_stats[cat] = {"total": 0, "correct": 0}
        test_category_stats[cat]["total"] += 1
        if r.is_correct:
            test_category_stats[cat]["correct"] += 1

    for cat in test_category_stats:
        t = test_category_stats[cat]["total"]
        c = test_category_stats[cat]["correct"]
        test_category_stats[cat]["accuracy"] = round(c / t * 100, 2) if t else 0

    avg_time = (
        sum(r.execution_time_ms for r in results) / total if total > 0 else 0
    )

    return {
        "total": total,
        "correct": correct,
        "incorrect": incorrect,
        "accuracy": round(accuracy, 2),
        "error_categories": dict(category_counts),
        "category_stats": test_category_stats,
        "avg_execution_time_ms": round(avg_time, 2),
        "model": __import__("os").environ.get("GROQ_MODEL", "qwen/qwen3-32b"),
        "timestamp": datetime.now().isoformat(),
    }


def generate_markdown_report(results: list[EvalResult], stats: dict) -> str:
    lines = [
        "# NL2SQL 航班业务测评报告",
        "",
        f"**生成时间**: {stats['timestamp']}",
        f"**模型**: {stats['model']}",
        "",
        "## 总体指标",
        "",
        "| 指标 | 数值 |",
        "|------|------|",
        f"| 总用例数 | {stats['total']} |",
        f"| 正确数 | {stats['correct']} |",
        f"| 错误数 | {stats['incorrect']} |",
        f"| **SQL 语法正确率** | **{stats['accuracy']}%** |",
        f"| 平均响应时间 | {stats['avg_execution_time_ms']} ms |",
        "",
        "## 指标说明",
        "",
        "- **业务 SQL 语法正确率**：SQL 在 SQLite 中无语法报错、表名字段名合法、可正常执行",
        "- **Spider 零样本准确率 85%**：公开基准指标，代表 Qwen3-32B 通用 NL2SQL 能力（参考值）",
        "",
        "## 场景分类准确率",
        "",
        "| 场景 | 总数 | 正确 | 准确率 |",
        "|------|------|------|--------|",
    ]

    for cat, data in stats["category_stats"].items():
        lines.append(
            f"| {cat} | {data['total']} | {data['correct']} | {data['accuracy']}% |"
        )

    lines.extend([
        "",
        "## 错误分类统计",
        "",
        "| 错误类型 | 数量 |",
        "|----------|------|",
    ])

    if stats["error_categories"]:
        for cat, count in stats["error_categories"].items():
            lines.append(f"| {cat} | {count} |")
    else:
        lines.append("| 无错误 | 0 |")

    lines.extend([
        "",
        "## 错误用例明细",
        "",
    ])

    failed = [r for r in results if not r.is_correct]
    if failed:
        for r in failed:
            lines.extend([
                f"### 用例 #{r.test_case.id} - {r.test_case.category}",
                "",
                f"**问句**: {r.test_case.question}",
                "",
                f"**生成 SQL**:",
                f"```sql",
                r.generated_sql,
                "```",
                "",
                f"**错误类型**: {r.error_category}",
                f"**错误信息**: {r.error_message}",
                "",
            ])
    else:
        lines.append("全部用例通过，无错误。")

    lines.extend([
        "",
        "## 正确用例抽样（前10条）",
        "",
        "| ID | 问句 | SQL |",
        "|----|------|-----|",
    ])

    for r in results[:10]:
        if r.is_correct:
            sql_short = r.generated_sql.replace("|", "\\|")[:60]
            q_short = r.test_case.question[:30]
            lines.append(f"| {r.test_case.id} | {q_short} | `{sql_short}` |")

    return "\n".join(lines)


def save_report(
    results: list[EvalResult],
    output_dir: str | Path = "reports",
) -> dict:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    stats = compute_stats(results)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # Markdown 报告
    md_content = generate_markdown_report(results, stats)
    md_path = output_dir / f"eval_report_{timestamp}.md"
    md_path.write_text(md_content, encoding="utf-8")

    # JSON 详细结果
    json_data = {
        "stats": stats,
        "results": [
            {
                "id": r.test_case.id,
                "question": r.test_case.question,
                "category": r.test_case.category,
                "generated_sql": r.generated_sql,
                "is_correct": r.is_correct,
                "error_category": r.error_category.value if r.error_category else None,
                "error_message": r.error_message,
                "row_count": r.row_count,
                "execution_time_ms": r.execution_time_ms,
            }
            for r in results
        ],
    }
    json_path = output_dir / f"eval_results_{timestamp}.json"
    json_path.write_text(json.dumps(json_data, ensure_ascii=False, indent=2), encoding="utf-8")

    # CSV 汇总
    df = pd.DataFrame(json_data["results"])
    csv_path = output_dir / f"eval_results_{timestamp}.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")

    print("\n" + "=" * 60)
    print("测评完成")
    print("=" * 60)
    print(f"总用例: {stats['total']}")
    print(f"正确数: {stats['correct']}")
    print(f"错误数: {stats['incorrect']}")
    print(f"SQL 语法正确率: {stats['accuracy']}%")
    print("-" * 60)
    print(f"Markdown 报告: {md_path}")
    print(f"JSON 结果: {json_path}")
    print(f"CSV 结果: {csv_path}")
    print("=" * 60)

    return {
        "stats": stats,
        "md_path": str(md_path),
        "json_path": str(json_path),
        "csv_path": str(csv_path),
    }
