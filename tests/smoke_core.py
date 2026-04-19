from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from data_workbench.data_io import export_dataframe, read_table
from data_workbench.aliasing import DEFAULT_ALIAS_TEXT, normalize_dataframe_columns, parse_alias_text
from data_workbench.batch_worker import BatchWorker
from data_workbench.naming import safe_filename
from data_workbench.plotting import PlotConfig, save_plot
from data_workbench.processing import ColumnRule, FormulaRule, ProcessingStep, apply_pipeline
from data_workbench.rule_parser import parse_quick_rule
from data_workbench.template_store import ensure_builtin_templates, list_template_paths, read_template


def main() -> None:
    source = ROOT / "examples" / "sample_experiment.csv"
    output_dir = ROOT / "outputs" / "smoke"
    template_dir = ROOT / "outputs" / "templates_smoke"
    created_templates = ensure_builtin_templates(template_dir)
    assert created_templates or list_template_paths(template_dir)
    assert read_template(template_dir / "电压电流功率.json")["plots"]
    assert safe_filename("时间/电压 图") == "时间_电压_图"

    df = read_table(source)
    alias_df, rename_map = normalize_dataframe_columns(
        df.rename(columns={"电压": "Voltage", "电流": "Current"}),
        parse_alias_text(DEFAULT_ALIAS_TEXT),
    )
    assert "电压" in alias_df.columns
    assert "电流" in alias_df.columns
    assert rename_map
    columns = list(df.columns)
    quick_formula = parse_quick_rule("功率 = 电压 * 电流", columns)
    assert quick_formula.formula_rule
    assert quick_formula.formula_rule.expression == "{电压} * {电流}"
    quick_unit = parse_quick_rule("电压_V = 电压 * 0.001", columns)
    assert quick_unit.formula_rule
    assert quick_unit.formula_rule.expression == "{电压} * 0.001"
    quick_smooth = parse_quick_rule("电压_平滑 = smooth(电压, 5)", columns)
    assert quick_smooth.rule_type == "常用处理"
    assert quick_smooth.column_rule
    assert quick_smooth.column_rule.operation == "移动平均"
    quick_norm = parse_quick_rule("电压_norm = normalize(电压)", columns)
    assert quick_norm.column_rule
    assert quick_norm.column_rule.operation == "标准化0-1"
    quick_range = parse_quick_rule("时间 between 2, 8", columns)
    assert quick_range.column_rule
    assert quick_range.column_rule.operation == "范围筛选"
    quick_filter = parse_quick_rule("电流 >= 0.24", columns)
    assert quick_filter.column_rule
    assert quick_filter.column_rule.parameter == ">=0.24"
    quick_sqrt = parse_quick_rule("result = sqrt(t)", ["t"])
    assert quick_sqrt.formula_rule
    assert quick_sqrt.formula_rule.expression == "sqrt({t})"
    quick_function_args = parse_quick_rule("result = max(A, B)", ["A", "B"])
    assert quick_function_args.formula_rule
    assert quick_function_args.formula_rule.expression == "max({A}, {B})"

    processed = apply_pipeline(
        df,
        column_rules=[ColumnRule(column="电压", operation="移动平均", parameter="3")],
        formula_rules=[FormulaRule(output="功率", expression="{电压} * {电流}")],
    )
    ordered = apply_pipeline(
        df,
        steps=[
            ProcessingStep(kind="formula", rule=FormulaRule(output="功率", expression="{电压} * {电流}")),
            ProcessingStep(kind="column", rule=ColumnRule(column="功率", operation="条件过滤", parameter=">=0.6")),
        ],
    )
    assert "功率" in ordered.columns
    assert ordered["功率"].min() >= 0.6
    cleaned = apply_pipeline(
        df,
        column_rules=[
            ColumnRule(column="时间", operation="范围筛选", parameter="2,8"),
            ColumnRule(column="电压", operation="单位换算", parameter="1000", output="电压_mV"),
            ColumnRule(column="电流", operation="条件过滤", parameter=">=0.24"),
        ],
    )
    assert cleaned["时间"].min() >= 2
    assert cleaned["时间"].max() <= 8
    assert "电压_mV" in cleaned.columns
    assert cleaned["电流"].min() >= 0.24
    voltage_with_missing = df["电压"].copy()
    voltage_with_missing.iloc[:2] = None
    filled = apply_pipeline(
        df.assign(电压_缺失=voltage_with_missing),
        column_rules=[ColumnRule(column="电压_缺失", operation="缺失值填充", parameter="mean", output="电压_填充")],
    )
    assert filled["电压_填充"].isna().sum() == 0
    friendly_processed = apply_pipeline(
        df,
        column_rules=[ColumnRule(column="电压", operation="平滑曲线（移动平均）", parameter="3")],
    )
    assert "电压_MA3" in friendly_processed.columns

    export_dataframe(processed, output_dir / "sample_processed.xlsx")
    save_plot(
        processed,
        PlotConfig(
            x_column="时间",
            y_columns=["电压", "电压_MA3", "功率"],
            title="样例数据",
            font_family="Microsoft YaHei",
            title_font_size=15,
            label_font_size=12,
            tick_font_size=10,
            legend_font_size=10,
            figure_width=7.2,
            figure_height=4.2,
            export_dpi=300,
            export_format="png",
        ),
        output_dir / "sample_plot.png",
    )
    save_plot(
        processed,
        PlotConfig(x_column="时间", y_columns=["功率"], title="矢量图导出验证", export_format="svg"),
        output_dir / "sample_plot.svg",
    )
    assert "功率" in processed.columns
    assert (output_dir / "sample_processed.xlsx").exists()
    assert (output_dir / "sample_plot.png").exists()
    assert (output_dir / "sample_plot.svg").exists()

    batch_dir = ROOT / "outputs" / "batch_smoke"
    worker = BatchWorker(
        files=[source],
        output_dir=batch_dir,
        sheet_name=None,
        column_rules=[ColumnRule(column="电压", operation="移动平均", parameter="3")],
        formula_rules=[FormulaRule(output="功率", expression="{电压} * {电流}")],
        charts=[
            ("时间-电压", PlotConfig(x_column="时间", y_columns=["电压"], export_format="png")),
            ("时间-功率", PlotConfig(x_column="时间", y_columns=["功率"], export_format="svg")),
        ],
        alias_rules=parse_alias_text(DEFAULT_ALIAS_TEXT),
        use_aliases=True,
    )
    worker.run()
    assert (batch_dir / "001_sample_experiment_processed.xlsx").exists()
    assert (batch_dir / "001_sample_experiment_时间-电压.png").exists()
    assert (batch_dir / "001_sample_experiment_时间-功率.svg").exists()
    assert (batch_dir / "batch_log.csv").exists()
    print("smoke test passed")


if __name__ == "__main__":
    main()
