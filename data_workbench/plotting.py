from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from pathlib import Path

from matplotlib import rcParams
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
import pandas as pd


@dataclass(slots=True)
class PlotConfig:
    x_column: str = ""
    y_columns: list[str] | None = None
    chart_type: str = "折线图"
    title: str = ""
    xlabel: str = ""
    ylabel: str = ""
    font_family: str = "Microsoft YaHei"
    font_size: int = 11
    title_font_size: int = 14
    label_font_size: int = 12
    tick_font_size: int = 10
    legend_font_size: int = 10
    line_width: float = 1.8
    marker_size: float = 24
    grid: bool = True
    figure_width: float = 8.0
    figure_height: float = 4.8
    export_dpi: int = 300
    export_format: str = "png"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["y_columns"] = list(self.y_columns or [])
        return data


def plot_config_from_dict(data: dict) -> PlotConfig:
    valid_fields = {field.name for field in fields(PlotConfig)}
    payload = {key: value for key, value in data.items() if key in valid_fields}
    if "y_columns" in payload and payload["y_columns"] is None:
        payload["y_columns"] = []
    return PlotConfig(**payload)


class PlotError(RuntimeError):
    pass


def draw_dataframe(ax, df: pd.DataFrame, config: PlotConfig) -> None:
    y_columns = config.y_columns or []
    if not y_columns:
        raise PlotError("请至少选择一个 Y 轴列")

    missing = [column for column in [config.x_column, *y_columns] if column and column not in df.columns]
    if missing:
        raise PlotError(f"绘图列不存在: {', '.join(missing)}")

    rcParams["font.sans-serif"] = [config.font_family, "Microsoft YaHei", "SimHei", "Arial Unicode MS"]
    rcParams["axes.unicode_minus"] = False

    ax.clear()
    x_values = df[config.x_column] if config.x_column else df.index

    if config.chart_type == "散点图":
        for column in y_columns:
            ax.scatter(x_values, df[column], s=config.marker_size, label=column, alpha=0.86)
    elif config.chart_type == "柱状图":
        _draw_bar(ax, x_values, df, y_columns, config)
    else:
        for column in y_columns:
            ax.plot(x_values, df[column], label=column, linewidth=config.line_width)

    ax.set_title(config.title or "数据图", fontsize=config.title_font_size, pad=12)
    ax.set_xlabel(config.xlabel or config.x_column or "Index", fontsize=config.label_font_size)
    ax.set_ylabel(config.ylabel or "Value", fontsize=config.label_font_size)
    ax.tick_params(axis="both", labelsize=config.tick_font_size)
    ax.grid(config.grid, color="#E5E7EB", linewidth=0.8)
    ax.legend(frameon=False, fontsize=config.legend_font_size)
    ax.figure.set_size_inches(config.figure_width, config.figure_height)
    ax.figure.tight_layout()


def save_plot(df: pd.DataFrame, config: PlotConfig, output_path: str | Path) -> None:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig = Figure(figsize=(config.figure_width, config.figure_height), dpi=config.export_dpi)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    draw_dataframe(ax, df, config)
    fig.savefig(
        output_path,
        bbox_inches="tight",
        dpi=config.export_dpi,
        format=normalize_export_format(output_path.suffix.lstrip(".") or config.export_format),
        facecolor="white",
    )


def normalize_export_format(value: str) -> str:
    normalized = value.lower().strip().lstrip(".")
    if normalized == "jpeg":
        return "jpg"
    if normalized not in {"png", "jpg", "svg", "pdf"}:
        raise PlotError(f"不支持的图片格式: {value}")
    return normalized


def _draw_bar(ax, x_values, df: pd.DataFrame, y_columns: list[str], config: PlotConfig) -> None:
    if len(y_columns) == 1:
        ax.bar(x_values, df[y_columns[0]], label=y_columns[0])
        return

    positions = range(len(df))
    width = min(0.8 / len(y_columns), 0.32)
    for index, column in enumerate(y_columns):
        shifted = [pos + (index - len(y_columns) / 2) * width for pos in positions]
        ax.bar(shifted, df[column], width=width, label=column)
    if config.x_column:
        labels = [str(value) for value in x_values]
        ax.set_xticks(list(positions))
        ax.set_xticklabels(labels, rotation=30, ha="right")
