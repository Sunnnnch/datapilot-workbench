from __future__ import annotations

import ast
import keyword
import re
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd

from data_workbench.presets import operation_to_internal


@dataclass(slots=True)
class ColumnRule:
    column: str
    operation: str
    parameter: str = ""
    output: str = ""

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(slots=True)
class FormulaRule:
    output: str
    expression: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(slots=True)
class ProcessingStep:
    kind: str
    rule: ColumnRule | FormulaRule

    def to_dict(self) -> dict:
        return {"kind": self.kind, "rule": self.rule.to_dict()}


def processing_step_from_dict(data: dict) -> ProcessingStep:
    kind = str(data.get("kind", "")).strip()
    payload = data.get("rule", {})
    if kind == "column":
        return ProcessingStep(kind="column", rule=ColumnRule(**payload))
    if kind == "formula":
        return ProcessingStep(kind="formula", rule=FormulaRule(**payload))
    raise ProcessingError(f"未知数据处理步骤: {kind}")


def steps_from_legacy_rules(
    column_rules: list[ColumnRule] | None = None,
    formula_rules: list[FormulaRule] | None = None,
) -> list[ProcessingStep]:
    return [
        *(ProcessingStep(kind="column", rule=rule) for rule in column_rules or []),
        *(ProcessingStep(kind="formula", rule=rule) for rule in formula_rules or []),
    ]


def split_processing_steps(steps: list[ProcessingStep]) -> tuple[list[ColumnRule], list[FormulaRule]]:
    column_rules: list[ColumnRule] = []
    formula_rules: list[FormulaRule] = []
    for step in steps:
        if step.kind == "column" and isinstance(step.rule, ColumnRule):
            column_rules.append(step.rule)
        elif step.kind == "formula" and isinstance(step.rule, FormulaRule):
            formula_rules.append(step.rule)
    return column_rules, formula_rules


ALLOWED_FUNCTIONS: dict[str, Any] = {
    "abs": np.abs,
    "sqrt": np.sqrt,
    "log": np.log,
    "log10": np.log10,
    "exp": np.exp,
    "sin": np.sin,
    "cos": np.cos,
    "tan": np.tan,
    "round": np.round,
    "floor": np.floor,
    "ceil": np.ceil,
    "mean": lambda value: value.mean(),
    "median": lambda value: value.median(),
    "std": lambda value: value.std(),
    "min": lambda value: value.min(),
    "max": lambda value: value.max(),
}


ALLOWED_AST_NODES = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Call,
    ast.Load,
    ast.Name,
    ast.Constant,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.UAdd,
    ast.USub,
)


class ProcessingError(RuntimeError):
    pass


def apply_pipeline(
    df: pd.DataFrame,
    column_rules: list[ColumnRule] | None = None,
    formula_rules: list[FormulaRule] | None = None,
    steps: list[ProcessingStep] | None = None,
) -> pd.DataFrame:
    result = df.copy()
    ordered_steps = steps if steps is not None else steps_from_legacy_rules(column_rules, formula_rules)
    for step in ordered_steps:
        if step.kind == "column" and isinstance(step.rule, ColumnRule):
            result = apply_column_rule(result, step.rule)
        elif step.kind == "formula" and isinstance(step.rule, FormulaRule):
            result = apply_formula_rule(result, step.rule)
        else:
            raise ProcessingError(f"未知数据处理步骤: {step.kind}")
    return result


def apply_column_rule(df: pd.DataFrame, rule: ColumnRule) -> pd.DataFrame:
    result = df.copy()
    if rule.column not in result.columns:
        raise ProcessingError(f"列不存在: {rule.column}")

    operation = operation_to_internal(rule.operation)
    source = result[rule.column]

    if operation == "不处理":
        return result

    if operation == "转为数值":
        result[rule.output or rule.column] = pd.to_numeric(source, errors="coerce")
        return result

    if operation == "缺失值填充":
        output = rule.output or rule.column
        fill_mode = rule.parameter.strip().lower()
        if fill_mode == "mean":
            result[output] = source.fillna(pd.to_numeric(source, errors="coerce").mean())
            return result
        if fill_mode == "median":
            result[output] = source.fillna(pd.to_numeric(source, errors="coerce").median())
            return result
        if fill_mode in {"ffill", "forward"}:
            result[output] = source.ffill()
            return result
        if fill_mode in {"bfill", "backward"}:
            result[output] = source.bfill()
            return result

        fill_value: Any = rule.parameter
        if rule.parameter:
            try:
                fill_value = float(rule.parameter)
            except ValueError:
                fill_value = rule.parameter
        result[output] = source.fillna(fill_value)
        return result

    numeric = pd.to_numeric(source, errors="coerce")

    if operation == "移动平均":
        window = _parse_int(rule.parameter, default=5, minimum=1)
        output = rule.output or f"{rule.column}_MA{window}"
        result[output] = numeric.rolling(window=window, min_periods=1).mean()
        return result

    if operation == "标准化0-1":
        output = rule.output or f"{rule.column}_norm"
        min_value = numeric.min()
        max_value = numeric.max()
        if pd.isna(min_value) or pd.isna(max_value) or max_value == min_value:
            result[output] = np.nan
        else:
            result[output] = (numeric - min_value) / (max_value - min_value)
        return result

    if operation == "删除缺失行":
        return result.dropna(subset=[rule.column]).reset_index(drop=True)

    if operation == "范围筛选":
        lower, upper = _parse_range(rule.parameter)
        mask = pd.Series(True, index=result.index)
        if lower is not None:
            mask &= numeric >= lower
        if upper is not None:
            mask &= numeric <= upper
        return result.loc[mask.fillna(False)].reset_index(drop=True)

    if operation == "条件过滤":
        mask = _build_condition_mask(source, rule.parameter)
        return result.loc[mask.fillna(False)].reset_index(drop=True)

    if operation == "单位换算":
        factor, offset = _parse_factor_offset(rule.parameter)
        result[rule.output or rule.column] = numeric * factor + offset
        return result

    raise ProcessingError(f"未知列处理规则: {operation}")


def apply_formula_rule(df: pd.DataFrame, rule: FormulaRule) -> pd.DataFrame:
    if not rule.output.strip():
        raise ProcessingError("公式输出列名不能为空")
    result = df.copy()
    result[rule.output.strip()] = evaluate_formula(result, rule.expression)
    return result


def evaluate_formula(df: pd.DataFrame, expression: str) -> Any:
    if not expression.strip():
        raise ProcessingError("公式不能为空")

    transformed, variables = _prepare_expression(df, expression)
    try:
        tree = ast.parse(transformed, mode="eval")
    except SyntaxError as exc:
        raise ProcessingError(f"公式语法错误: {exc}") from exc

    _validate_ast(tree, set(variables) | set(ALLOWED_FUNCTIONS))
    try:
        compiled = compile(tree, "<formula>", "eval")
        return eval(compiled, {"__builtins__": {}}, {**ALLOWED_FUNCTIONS, **variables})  # noqa: S307
    except Exception as exc:  # noqa: BLE001
        raise ProcessingError(f"公式计算失败: {exc}") from exc


def _prepare_expression(df: pd.DataFrame, expression: str) -> tuple[str, dict[str, Any]]:
    variables: dict[str, Any] = {}
    placeholder_map: dict[str, str] = {}

    for index, column in enumerate(df.columns):
        name = str(column)
        safe_name = name if name.isidentifier() and not keyword.iskeyword(name) else f"_c{index}"
        if safe_name in variables or safe_name in ALLOWED_FUNCTIONS:
            safe_name = f"_c{index}"
        variables[safe_name] = df[column]
        placeholder_map[name] = safe_name

    def replace_placeholder(match: re.Match[str]) -> str:
        column_name = match.group(1).strip()
        if column_name not in placeholder_map:
            raise ProcessingError(f"公式中引用了不存在的列: {column_name}")
        return placeholder_map[column_name]

    transformed = re.sub(r"\{([^{}]+)\}", replace_placeholder, expression)
    return transformed, variables


def _validate_ast(tree: ast.AST, allowed_names: set[str]) -> None:
    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED_AST_NODES):
            raise ProcessingError(f"公式中不允许使用该语法: {type(node).__name__}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in ALLOWED_FUNCTIONS:
                raise ProcessingError("公式中只能调用内置白名单函数")
        if isinstance(node, ast.Name) and node.id not in allowed_names:
            raise ProcessingError(f"公式中存在未知变量或函数: {node.id}")


def _parse_int(value: str, default: int, minimum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(parsed, minimum)


def _parse_range(value: str) -> tuple[float | None, float | None]:
    text = value.strip().replace("，", ",")
    if not text:
        raise ProcessingError("范围筛选参数不能为空，示例：10,100")
    parts = [part.strip() for part in text.split(",", 1)]
    if len(parts) == 1:
        raise ProcessingError("范围筛选参数需要写成：最小值,最大值，例如 10,100")
    try:
        lower = float(parts[0]) if parts[0] else None
        upper = float(parts[1]) if parts[1] else None
    except ValueError as exc:
        raise ProcessingError("范围筛选边界必须是数字，示例：10,100") from exc
    if lower is None and upper is None:
        raise ProcessingError("范围筛选至少需要一个边界")
    if lower is not None and upper is not None and lower > upper:
        raise ProcessingError("范围筛选最小值不能大于最大值")
    return lower, upper


def _parse_factor_offset(value: str) -> tuple[float, float]:
    text = value.strip().replace("，", ",")
    if not text:
        raise ProcessingError("单位换算参数不能为空，示例：0.001 或 0.001,0")
    parts = [part.strip() for part in text.split(",")]
    if len(parts) > 2:
        raise ProcessingError("单位换算参数格式为：倍数 或 倍数,偏移")
    try:
        factor = float(parts[0])
        offset = float(parts[1]) if len(parts) == 2 and parts[1] else 0.0
    except ValueError as exc:
        raise ProcessingError("单位换算参数必须是数字，示例：0.001 或 0.001,0") from exc
    return factor, offset


def _build_condition_mask(source: pd.Series, condition: str) -> pd.Series:
    text = condition.strip()
    if not text:
        raise ProcessingError("条件过滤参数不能为空，示例：>=0、<5、==OK、contains pass")

    contains_prefix = "contains "
    if text.lower().startswith(contains_prefix):
        needle = text[len(contains_prefix):].strip()
        if not needle:
            raise ProcessingError("contains 后面需要填写文本")
        return source.astype(str).str.contains(re.escape(needle), case=False, na=False)

    match = re.match(r"^(>=|<=|==|!=|>|<)\s*(.+)$", text)
    if not match:
        raise ProcessingError("条件过滤格式不正确，示例：>=0、<5、==OK、contains pass")

    operator, raw_value = match.groups()
    raw_value = raw_value.strip()
    numeric = pd.to_numeric(source, errors="coerce")
    try:
        target = float(raw_value)
        if operator == ">=":
            return numeric >= target
        if operator == "<=":
            return numeric <= target
        if operator == ">":
            return numeric > target
        if operator == "<":
            return numeric < target
        if operator == "==":
            return numeric == target
        if operator == "!=":
            return numeric != target
    except ValueError:
        if operator not in {"==", "!="}:
            raise ProcessingError("文本条件只支持 == 或 !=") from None

    text_source = source.astype(str)
    if operator == "==":
        return text_source == raw_value
    if operator == "!=":
        return text_source != raw_value
    raise ProcessingError(f"不支持的条件操作符: {operator}")
