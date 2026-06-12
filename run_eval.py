"""NL2SQL 测评主入口：初始化数据库 → 批量推理 → 生成报告。"""

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

from init_database import init_db
from nl2sql_evaluator import NL2SQLEvaluator
from report_generator import save_report
from test_cases import get_test_cases

load_dotenv()

PROJECT_ROOT = Path(__file__).parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "flights.db"


def main():
    parser = argparse.ArgumentParser(description="NL2SQL 航班业务测评")
    parser.add_argument(
        "--db",
        type=str,
        default=os.environ.get("DB_PATH", str(DEFAULT_DB_PATH)),
        help="SQLite 数据库路径",
    )
    parser.add_argument(
        "--category",
        type=str,
        default=None,
        help="仅测评指定场景分类（如：时间筛选、价格筛选）",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="限制测评用例数量（用于快速测试）",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.5,
        help="每次 API 调用间隔秒数",
    )
    parser.add_argument(
        "--init-db",
        action="store_true",
        help="重新初始化数据库",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="不调用 API，仅验证数据库与用例加载",
    )
    args = parser.parse_args()

    db_path = Path(args.db)
    if args.init_db or not db_path.exists():
        init_db(db_path)

    test_cases = get_test_cases(args.category)
    if args.limit:
        test_cases = test_cases[:args.limit]

    print(f"数据库: {db_path}")
    print(f"用例数: {len(test_cases)}")
    print(f"模型: {os.environ.get('GROQ_MODEL', 'qwen/qwen3-32b')}")

    if args.dry_run:
        print("\n[dry-run] 跳过 API 调用，用例加载正常。")
        for tc in test_cases[:5]:
            print(f"  #{tc.id} [{tc.category}] {tc.question}")
        return

    if not os.environ.get("GROQ_API_KEY"):
        print("\n错误: 未设置 GROQ_API_KEY")
        print("请复制 .env.example 为 .env 并填入 Groq API Key")
        print("获取地址: https://console.groq.com/")
        return

    evaluator = NL2SQLEvaluator(db_path=db_path)
    results = evaluator.evaluate_batch(test_cases, delay_seconds=args.delay)
    save_report(results, output_dir=PROJECT_ROOT / "reports")


if __name__ == "__main__":
    main()
