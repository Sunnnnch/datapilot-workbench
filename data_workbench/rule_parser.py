from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from data_workbench.processing import ColumnRule, FormulaRule
from data_workbench.presets import RULE_TYPE_FILTER, RULE_TYPE_FORMULA, RULE_TYPE_QUICK


QUICK_RULE_HELP = """常用快捷写法：

计算列：功率 = {电压} * {电流}
计算列：功率 = 电压 * 电流
单位换算：电压_V = 电压 * 0.001
单位换算：温度_K = 温度 + 273.15
平滑曲线：电压_平滑 = smooth(电压, 5)
平滑曲线：电压_平滑 = moving_average(电压, 5)
缩放到0-1：电压_norm = normalize(电压)
按范围保留：时间 between 10, 100
按条件保留：电压 >= 0
文本包含：状态 contains pass

说明：
- 计算列会自动转成“用公式生成新列”
- smooth/mean/moving_average 会转成“平滑曲线（移动平均）”
- normalize/norm 会转成“缩放到0-1（标准化）”
- between/in 会转成“按范围保留行”
- >=、<=、>、<、==、!=、contains 会转成“按条件保留行”
"""


class QuickRuleParseError(RuntimeError):
    pass


@dataclass(slots=True)
class ParsedQuickRule:
    rule_type: str
    column_rule: ColumnRule | None = None
    formula_rule: FormulaRule | None = None


def parse_quick_rule(text: str, columns: Iterable[str]) -> ParsedQuickRule:
    raw = text.strip()
    if not raw:
        raise QuickRuleParseError("请先输入快捷规则")

    column_names = [str(column) for column in columns]

    parsed = _parse_moving_average(raw, column_names)
    if parsed:
        return parsed

    parsed = _parse_normalize(raw, column_names)
    if parsed:
        return parsed

    parsed = _parse_range_filter(raw, column_names)
    if parsed:
        return parsed

    parsed = _parse_contains_filter(raw, column_names)
    if parsed:
        return parsed

    parsed = _parse_condition_filter(raw, column_names)
    if parsed:
        return parsed

    parsed = _parse_formula(raw, column_names)
    if parsed:
        return parsed

    raise QuickRuleParseError("无法识别该快捷规则。可以点击“常用写法”查看示例。")


def _parse_moving_average(text: str, columns: list[str]) -> ParsedQuickRule | None:
    match = re.match(
        r"^(.+?)\s*=\s*(smooth|mean|moving_average|ma)\s*\(\s*(.+?)\s*,\s*(\d+)\s*\)\s*$",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    output, _function, column, window = match.groups()
    return ParsedQuickRule(
        rule_type=RULE_TYPE_QUICK,
        column_rule=ColumnRule(
            column=_known_column(column, columns),
            operation="移动平均",
            parameter=window.strip(),
            output=output.strip(),
        ),
    )


def _parse_normalize(text: str, columns: list[str]) -> ParsedQuickRule | None:
    match = re.match(
        r"^(.+?)\s*=\s*(normalize|norm)\s*\(\s*(.+?)\s*\)\s*$",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    output, _function, column = match.groups()
    return ParsedQuickRule(
        rule_type=RULE_TYPE_QUICK,
        column_rule=ColumnRule(
            column=_known_column(column, columns),
            operation="标准化0-1",
            parameter="",
            output=output.strip(),
        ),
    )


def _parse_range_filter(text: str, columns: list[str]) -> ParsedQuickRule | None:
    match = re.match(r"^(.+?)\s+(between|in)\s+(.+?)\s*[,，]\s*(.+?)\s*$", text, flags=re.IGNORECASE)
    if not match:
        return None
    column, _operator, lower, upper = match.groups()
    return ParsedQuickRule(
        rule_type=RULE_TYPE_FILTER,
        column_rule=ColumnRule(
            column=_known_column(column, columns),
            operation="范围筛选",
            parameter=f"{lower.strip()},{upper.strip()}",
            output="",
        ),
    )


def _parse_contains_filter(text: str, columns: list[str]) -> ParsedQuickRule | None:
    match = re.match(r"^(.+?)\s+contains\s+(.+?)\s*$", text, flags=re.IGNORECASE)
    if not match:
        return None
    column, needle = match.groups()
    return ParsedQuickRule(
        rule_type=RULE_TYPE_FILTER,
        column_rule=ColumnRule(
            column=_known_column(column, columns),
            operation="条件过滤",
            parameter=f"contains {needle.strip()}",
            output="",
        ),
    )


def _parse_condition_filter(text: str, columns: list[str]) -> ParsedQuickRule | None:
    match = re.match(r"^(.+?)\s*(>=|<=|==|!=|>|<)\s*(.+?)\s*$", text)
    if not match:
        return None
    column, operator, value = match.groups()
    return ParsedQuickRule(
        rule_type=RULE_TYPE_FILTER,
        column_rule=ColumnRule(
            column=_known_column(column, columns),
            operation="条件过滤",
            parameter=f"{operator}{value.strip()}",
            output="",
        ),
    )


def _parse_formula(text: str, columns: list[str]) -> ParsedQuickRule | None:
    match = re.match(r"^(.+?)\s*=\s*(.+?)\s*$", text, flags=re.S)
    if not match:
        return None
    output, expression = match.groups()
    output = output.strip()
    expression = expression.strip()
    if not output or not expression:
        raise QuickRuleParseError("计算列需要写成：输出列 = 公式")
    return ParsedQuickRule(
        rule_type=RULE_TYPE_FORMULA,
        formula_rule=FormulaRule(output=output, expression=_brace_known_columns(expression, columns)),
    )


def _known_column(value: str, columns: list[str]) -> str:
    name = value.strip().strip("{}").strip("'\"")
    if name in columns:
        return name
    lower_map = {column.lower(): column for column in columns}
    if name.lower() in lower_map:
        return lower_map[name.lower()]
    raise QuickRuleParseError(f"找不到列：{name}")


def _brace_known_columns(expression: str, columns: list[str]) -> str:
    parts = re.split(r"(\{[^{}]+\})", expression)
    protected: list[str] = []
    for part in parts:
        if part.startswith("{") and part.endswith("}"):
            protected.append(part)
            continue
        protected.append(_replace_bare_columns(part, columns))
    return "".join(protected)


def _replace_bare_columns(text: str, columns: list[str]) -> str:
    result = text
    for column in sorted(columns, key=len, reverse=True):
        if not column:
            continue
        pattern = re.compile(rf"(?<![\w]){re.escape(column)}(?![\w(])")
        result = pattern.sub(f"{{{column}}}", result)
    return result
