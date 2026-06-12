"""NL2SQL 批量测评：调用 Qwen3-32B(Groq)、语法校验、SQLite 执行试跑。"""

import re
import sqlite3
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import sqlparse
from dotenv import load_dotenv
from groq import Groq

from db_schema import SCHEMA_DESCRIPTION, VALID_COLUMNS, VALID_TABLES
from test_cases import TestCase, get_test_cases

load_dotenv()


class ErrorCategory(str, Enum):
    SYNTAX = "语法错误"
    HALLUCINATION = "字段/表名幻觉错误"
    LOGIC = "逻辑条件错误"
    AGGREGATE = "排序/聚合误用"
    API = "模型调用错误"
    OTHER = "其他错误"


@dataclass
class EvalResult:
    test_case: TestCase
    generated_sql: str = ""
    is_correct: bool = False
    error_category: ErrorCategory | None = None
    error_message: str = ""
    execution_time_ms: float = 0.0
    row_count: int = 0


PROMPT_TEMPLATE = """你是一个专业的 NL2SQL 助手，负责将用户的自然语言问题转换为 SQLite SQL 查询。

{schema}

规则：
1. 只使用上述表和字段，禁止引用不存在的表或字段
2. 严格使用 SQLite 语法
3. 只输出一条 SQL 语句，不要输出任何解释、注释或 markdown 代码块
4. 对于口语化问句，合理推断用户意图（如"明天"可映射到具体日期、"便宜"指低票价）

用户问题：{question}

SQL："""


def build_prompt(question: str) -> str:
    return PROMPT_TEMPLATE.format(schema=SCHEMA_DESCRIPTION.strip(), question=question)


def extract_sql(response_text: str) -> str:
    text = response_text.strip()
    # 去除 markdown 代码块
    code_block = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if code_block:
        text = code_block.group(1).strip()
    # 取第一条有效 SQL
    statements = sqlparse.split(text)
    for stmt in statements:
        cleaned = stmt.strip()
        if cleaned and not cleaned.startswith("--"):
            return cleaned.rstrip(";")
    return text.rstrip(";")


def validate_syntax(sql: str) -> tuple[bool, str]:
    parsed = sqlparse.parse(sql)
    if not parsed or not parsed[0].tokens:
        return False, "无法解析 SQL 语句"
    stmt_type = parsed[0].get_type()
    if stmt_type not in ("SELECT", "UNKNOWN"):
        return False, f"不支持的语句类型: {stmt_type}"
    return True, ""


def check_hallucination(sql: str) -> tuple[bool, str]:
    sql_lower = sql.lower()
    # 检查表名
    table_pattern = re.findall(r"(?:from|join)\s+([a-zA-Z_][a-zA-Z0-9_]*)", sql_lower)
    for table in table_pattern:
        if table not in VALID_TABLES:
            return False, f"引用了不存在的表: {table}"

    # 简单字段检查：提取可能的列名引用
    # 排除 SQL 关键字和函数
    keywords = {
        "select", "from", "where", "and", "or", "order", "by", "group",
        "limit", "asc", "desc", "count", "sum", "avg", "min", "max",
        "as", "on", "join", "inner", "left", "right", "between",
        "like", "in", "not", "null", "is", "distinct", "having",
    }
    # 匹配列名（含表前缀）
    col_refs = re.findall(r"(?:^|[,\s(])([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:=|<|>|!|,)?", sql_lower)
    for col in col_refs:
        if col in keywords or col in VALID_TABLES:
            continue
        if col not in VALID_COLUMNS and not col.isdigit():
            # 可能是别名或函数，宽松处理：仅检查明显幻觉
            if re.search(rf"\b{col}\b", sql_lower) and col not in {"true", "false"}:
                # 检查是否在 AS 别名位置
                if not re.search(rf"as\s+{col}\b", sql_lower):
                    pass  # 宽松模式，执行阶段再判定
    return True, ""


def classify_error(sql: str, error_message: str) -> ErrorCategory:
    msg = error_message.lower()
    if "syntax" in msg or "parse" in msg or "语法" in error_message:
        return ErrorCategory.SYNTAX
    if "no such table" in msg or "no such column" in msg:
        return ErrorCategory.HALLUCINATION
    if any(kw in sql.lower() for kw in ["order by", "group by", "count(", "sum(", "avg(", "min(", "max("]):
        if "misuse" in msg or "aggregate" in msg:
            return ErrorCategory.AGGREGATE
    if "no such" in msg or "column" in msg or "table" in msg:
        return ErrorCategory.HALLUCINATION
    if "order" in msg or "group" in msg:
        return ErrorCategory.AGGREGATE
    if "where" in sql.lower() and ("条件" in error_message or "logic" in msg):
        return ErrorCategory.LOGIC
    return ErrorCategory.OTHER


class NL2SQLEvaluator:
    def __init__(
        self,
        db_path: str | Path,
        api_key: str | None = None,
        model: str | None = None,
    ):
        self.db_path = Path(db_path)
        api_key = api_key or __import__("os").environ.get("GROQ_API_KEY", "")
        self.model = model or __import__("os").environ.get("GROQ_MODEL", "qwen/qwen3-32b")
        self.client = Groq(api_key=api_key) if api_key else None

    def call_model(self, question: str) -> str:
        if not self.client:
            raise RuntimeError("未配置 GROQ_API_KEY，请在 .env 中设置")

        prompt = build_prompt(question)
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=512,
        )
        return response.choices[0].message.content or ""

    def execute_sql(self, sql: str) -> tuple[bool, str, int]:
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.execute(sql)
            rows = cursor.fetchall()
            conn.close()
            return True, "", len(rows)
        except sqlite3.Error as e:
            return False, str(e), 0

    def evaluate_single(self, test_case: TestCase, sql: str | None = None) -> EvalResult:
        result = EvalResult(test_case=test_case)
        start = time.perf_counter()

        try:
            if sql is None:
                raw = self.call_model(test_case.question)
                result.generated_sql = extract_sql(raw)
            else:
                result.generated_sql = extract_sql(sql)
        except Exception as e:
            result.error_category = ErrorCategory.API
            result.error_message = str(e)
            result.execution_time_ms = (time.perf_counter() - start) * 1000
            return result

        ok, msg = validate_syntax(result.generated_sql)
        if not ok:
            result.error_category = ErrorCategory.SYNTAX
            result.error_message = msg
            result.execution_time_ms = (time.perf_counter() - start) * 1000
            return result

        ok, msg = check_hallucination(result.generated_sql)
        if not ok:
            result.error_category = ErrorCategory.HALLUCINATION
            result.error_message = msg
            result.execution_time_ms = (time.perf_counter() - start) * 1000
            return result

        ok, msg, row_count = self.execute_sql(result.generated_sql)
        result.row_count = row_count
        result.execution_time_ms = (time.perf_counter() - start) * 1000

        if ok:
            result.is_correct = True
        else:
            result.error_category = classify_error(result.generated_sql, msg)
            result.error_message = msg

        return result

    def evaluate_batch(
        self,
        test_cases: list[TestCase] | None = None,
        delay_seconds: float = 0.5,
    ) -> list[EvalResult]:
        cases = test_cases or get_test_cases()
        results: list[EvalResult] = []

        for i, tc in enumerate(cases):
            print(f"[{i + 1}/{len(cases)}] 测评: {tc.question[:40]}...")
            result = self.evaluate_single(tc)
            status = "✓" if result.is_correct else "✗"
            print(f"  {status} SQL: {result.generated_sql[:80]}")
            if not result.is_correct:
                print(f"  错误: {result.error_category} - {result.error_message}")
            results.append(result)
            if delay_seconds > 0 and i < len(cases) - 1:
                time.sleep(delay_seconds)

        return results
