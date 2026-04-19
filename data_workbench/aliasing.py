from __future__ import annotations

from collections.abc import Iterable

import pandas as pd


DEFAULT_ALIAS_TEXT = """时间=时间,Time,time,t,Date,date
电压=电压,Voltage,voltage,U,V,Volt,volt
电流=电流,Current,current,I,A,Amp,amp
温度=温度,Temp,temp,Temperature,temperature,T
功率=功率,Power,power,P,W
频率=频率,Frequency,frequency,Freq,f,Hz
"""


def parse_alias_text(text: str) -> dict[str, list[str]]:
    rules: dict[str, list[str]] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        standard, aliases = line.split("=", 1)
        standard = standard.strip()
        if not standard:
            continue
        values = [standard]
        values.extend(alias.strip() for alias in aliases.replace("，", ",").split(",") if alias.strip())
        rules[standard] = _unique(values)
    return rules


def format_alias_rules(rules: dict[str, list[str]]) -> str:
    lines = []
    for standard, aliases in rules.items():
        values = _unique([standard, *aliases])
        lines.append(f"{standard}={','.join(values)}")
    return "\n".join(lines)


def normalize_dataframe_columns(df: pd.DataFrame, rules: dict[str, list[str]]) -> tuple[pd.DataFrame, dict[str, str]]:
    rename_map = build_rename_map(df.columns, rules)
    if not rename_map:
        return df, {}
    return df.rename(columns=rename_map), rename_map


def build_rename_map(columns: Iterable[object], rules: dict[str, list[str]]) -> dict[object, str]:
    existing = {str(column) for column in columns}
    occupied = set(existing)
    rename_map: dict[object, str] = {}

    for column in columns:
        name = str(column)
        standard = find_standard_name(name, rules)
        if standard is None or name == standard:
            continue
        if standard in occupied and standard not in rename_map.values():
            continue
        rename_map[column] = standard
        occupied.add(standard)
    return rename_map


def find_standard_name(column: str, rules: dict[str, list[str]]) -> str | None:
    normalized = _normalize_name(column)
    for standard, aliases in rules.items():
        candidates = [standard, *aliases]
        if any(_normalize_name(candidate) == normalized for candidate in candidates):
            return standard
    return None


def describe_rename_map(rename_map: dict[object, str], limit: int = 8) -> str:
    if not rename_map:
        return ""
    pairs = [f"{source}->{target}" for source, target in rename_map.items()]
    if len(pairs) > limit:
        pairs = [*pairs[:limit], f"...共 {len(rename_map)} 列"]
    return "，".join(pairs)


def _normalize_name(value: object) -> str:
    return str(value).strip().lower().replace(" ", "").replace("_", "").replace("-", "")


def _unique(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        key = _normalize_name(value)
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result
