from __future__ import annotations

import csv
from pathlib import Path

from data_workbench.qt_bootstrap import ensure_qt_dll_paths

ensure_qt_dll_paths()

from PySide6.QtCore import QObject, Signal, Slot

from data_workbench.aliasing import describe_rename_map, normalize_dataframe_columns
from data_workbench.data_io import export_dataframe, list_excel_sheets, read_table
from data_workbench.naming import safe_filename
from data_workbench.plotting import PlotConfig, normalize_export_format, save_plot
from data_workbench.processing import ColumnRule, FormulaRule, ProcessingStep, apply_pipeline


class BatchWorker(QObject):
    progress = Signal(int, int, str)
    log = Signal(str)
    finished = Signal(int, int, str, object)

    def __init__(
        self,
        files: list[Path],
        output_dir: Path,
        sheet_name: str | None,
        column_rules: list[ColumnRule],
        formula_rules: list[FormulaRule],
        charts: list[tuple[str, PlotConfig]],
        alias_rules: dict[str, list[str]],
        use_aliases: bool,
        processing_steps: list[ProcessingStep] | None = None,
    ):
        super().__init__()
        self.files = files
        self.output_dir = output_dir
        self.sheet_name = sheet_name
        self.column_rules = column_rules
        self.formula_rules = formula_rules
        self.processing_steps = processing_steps
        self.charts = charts
        self.alias_rules = alias_rules
        self.use_aliases = use_aliases
        self._cancel_requested = False

    @Slot()
    def run(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        log_rows: list[dict[str, str]] = []
        success = 0
        failed = 0
        total = len(self.files)

        for index, path in enumerate(self.files, start=1):
            if self._cancel_requested:
                self.log.emit("批量处理已取消")
                break

            self.progress.emit(index - 1, total, f"正在处理: {path.name}")
            data_path = self.output_dir / f"{index:03d}_{path.stem}_processed.xlsx"
            file_ok = True

            try:
                sheet = self._sheet_for_file(path)
                df = read_table(path, sheet_name=sheet)
                if self.use_aliases:
                    df, rename_map = normalize_dataframe_columns(df, self.alias_rules)
                    if rename_map:
                        self.log.emit(f"{path.name} 列名统一匹配: {describe_rename_map(rename_map)}")
                processed = apply_pipeline(df, self.column_rules, self.formula_rules, steps=self.processing_steps)
                export_dataframe(processed, data_path)

                for chart_name, config in self.charts:
                    if self._cancel_requested:
                        break
                    export_format = normalize_export_format(config.export_format)
                    plot_path = self.output_dir / f"{index:03d}_{path.stem}_{safe_filename(chart_name)}.{export_format}"
                    try:
                        save_plot(processed, config, plot_path)
                        log_rows.append(
                            {
                                "file": str(path),
                                "chart": chart_name,
                                "status": "success",
                                "data_output": str(data_path),
                                "plot_output": str(plot_path),
                                "message": "",
                            }
                        )
                    except Exception as exc:  # noqa: BLE001 - one chart should not stop the whole batch
                        file_ok = False
                        log_rows.append(
                            {
                                "file": str(path),
                                "chart": chart_name,
                                "status": "failed",
                                "data_output": str(data_path),
                                "plot_output": str(plot_path),
                                "message": str(exc),
                            }
                        )
                        self.log.emit(f"失败: {path.name} / {chart_name}，原因: {exc}")

                if self._cancel_requested:
                    break
                if file_ok:
                    success += 1
                    self.log.emit(f"完成: {path.name} -> {data_path.name}，图片 {len(self.charts)} 张")
                else:
                    failed += 1
            except Exception as exc:  # noqa: BLE001 - continue batch and report per-file failure
                failed += 1
                self.log.emit(f"失败: {path.name}，原因: {exc}")
                log_rows.append(
                    {
                        "file": str(path),
                        "chart": "",
                        "status": "failed",
                        "data_output": str(data_path),
                        "plot_output": "",
                        "message": str(exc),
                    }
                )
            finally:
                self.progress.emit(index, total, f"已处理 {min(index, total)}/{total}")

        log_path = self.output_dir / "batch_log.csv"
        with log_path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=["file", "chart", "status", "data_output", "plot_output", "message"],
            )
            writer.writeheader()
            writer.writerows(log_rows)
        self.finished.emit(success, failed, str(log_path), log_rows)

    @Slot()
    def cancel(self) -> None:
        self._cancel_requested = True

    def _sheet_for_file(self, path: Path) -> str | None:
        if path.suffix.lower() not in {".xlsx", ".xls"}:
            return None
        if not self.sheet_name:
            return None

        sheets = list_excel_sheets(path)
        if self.sheet_name in sheets:
            return self.sheet_name

        fallback = sheets[0] if sheets else None
        self.log.emit(f"{path.name} 中没有 Sheet: {self.sheet_name}，已改用第一个 Sheet")
        return fallback
