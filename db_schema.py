"""航班业务数据库表结构描述，用于 NL2SQL Prompt 与校验。"""

TABLE_NAME = "flights"

SCHEMA_DESCRIPTION = """
数据库类型：SQLite

表名：flights（航班信息表）

字段说明：
| 字段名            | 类型    | 含义                         | 示例值              |
|-------------------|---------|------------------------------|---------------------|
| id                | INTEGER | 主键，自增                   | 1                   |
| flight_number     | TEXT    | 航班号                       | CA1234              |
| airline           | TEXT    | 航空公司名称                 | 中国国际航空        |
| departure_city    | TEXT    | 出发城市                     | 北京                |
| arrival_city      | TEXT    | 到达城市                     | 上海                |
| departure_date    | TEXT    | 出发日期（YYYY-MM-DD）       | 2025-06-15          |
| departure_time    | TEXT    | 出发时间（HH:MM）            | 08:30               |
| arrival_time      | TEXT    | 到达时间（HH:MM）            | 10:45               |
| price             | REAL    | 票价（元）                   | 1280.0              |
| duration_minutes  | INTEGER | 飞行时长（分钟）             | 135                 |
| aircraft_type     | TEXT    | 机型                         | A320                |

约束与说明：
- 仅使用上述表和字段，禁止引用不存在的表或字段
- 城市名称使用中文（如：北京、上海、广州）
- 时间比较可使用 departure_time、arrival_time 字符串或 departure_date
- 早班机通常指 departure_time < '12:00'，晚班机指 departure_time >= '18:00'
- 必须使用 SQLite 兼容语法
"""

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS flights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    flight_number TEXT NOT NULL,
    airline TEXT NOT NULL,
    departure_city TEXT NOT NULL,
    arrival_city TEXT NOT NULL,
    departure_date TEXT NOT NULL,
    departure_time TEXT NOT NULL,
    arrival_time TEXT NOT NULL,
    price REAL NOT NULL,
    duration_minutes INTEGER NOT NULL,
    aircraft_type TEXT NOT NULL
);
"""

VALID_COLUMNS = {
    "id",
    "flight_number",
    "airline",
    "departure_city",
    "arrival_city",
    "departure_date",
    "departure_time",
    "arrival_time",
    "price",
    "duration_minutes",
    "aircraft_type",
}

VALID_TABLES = {TABLE_NAME}
