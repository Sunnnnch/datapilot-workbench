from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from data_workbench.qt_bootstrap import ensure_qt_dll_paths

ensure_qt_dll_paths()

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QInputDialog,
    QProgressBar,
    QPushButton,
    QHeaderView,
    QSizePolicy,
    QSplitter,
    QSpinBox,
    QStackedWidget,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTableView,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from data_workbench.aliasing import (
    DEFAULT_ALIAS_TEXT,
    describe_rename_map,
    normalize_dataframe_columns,
    parse_alias_text,
)
from data_workbench.batch_worker import BatchWorker
from data_workbench.data_io import (
    DataReadError,
    discover_data_files,
    list_excel_sheets,
    read_table,
)
from data_workbench.naming import safe_filename
from data_workbench.plotting import (
    PlotConfig,
    PlotError,
    draw_dataframe,
    normalize_export_format,
    plot_config_from_dict,
    save_plot,
)
from data_workbench.presets import (
    COLUMN_TRANSFORM_OPERATIONS,
    EXPORT_FORMAT_OPTIONS,
    FONT_FAMILY_OPTIONS,
    IMAGE_PRESETS,
    PROCESSING_RULE_TYPES,
    RULE_TYPE_FILTER,
    RULE_TYPE_FORMULA,
    RULE_TYPE_QUICK,
    ROW_FILTER_OPERATIONS,
    operation_to_display,
    operation_to_internal,
)
from data_workbench.processing import (
    ColumnRule,
    FormulaRule,
    ProcessingError,
    ProcessingStep,
    apply_pipeline,
    processing_step_from_dict,
    split_processing_steps,
    steps_from_legacy_rules,
)
from data_workbench.rule_parser import QUICK_RULE_HELP, QuickRuleParseError, parse_quick_rule
from data_workbench.settings import load_settings, save_settings
from data_workbench.styles import APP_QSS
from data_workbench.table_model import PandasTableModel
from data_workbench.template_store import (
    ensure_builtin_templates,
    list_template_paths,
    read_template,
    safe_template_name,
    write_template,
)


class MainWindow(QMainWindow):
    cancel_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("DataPilot 批量数据处理与绘图")
        self.settings = load_settings()
        self.resize(int(self.settings["window_width"]), int(self.settings["window_height"]))

        self.files: list[Path] = []
        self.current_path: Path | None = None
        self.raw_df = pd.DataFrame()
        self.processed_df = pd.DataFrame()
        self.preview_df = pd.DataFrame()
        self.column_rules: list[ColumnRule] = []
        self.formula_rules: list[FormulaRule] = []
        self.processing_steps: list[ProcessingStep] = []
        self.chart_templates: list[tuple[str, PlotConfig]] = []
        self.result_rows: list[dict[str, str]] = []
        self.alias_rules = parse_alias_text(DEFAULT_ALIAS_TEXT)
        self.template_dir = self._resolve_setting_path("template_dir", "templates")
        self.output_dir = self._resolve_setting_path("output_dir", "outputs")
        self.last_input_dir = self._resolve_setting_path("last_input_dir", ".")
        self._loading_sheet = False
        self.batch_thread: QThread | None = None
        self.batch_worker: BatchWorker | None = None
        self.pending_plot_selection: dict[str, object] | None = None

        self.table_model = PandasTableModel()
        self.figure = Figure(figsize=(7.6, 4.8), dpi=120)
        self.canvas = FigureCanvas(self.figure)
        self.ax = self.figure.add_subplot(111)

        self._build_ui()
        self._refresh_rule_lists()
        self._refresh_preview_table()
        self._update_column_controls([])
        if isinstance(self.settings.get("splitter_sizes"), list):
            self.main_splitter.setSizes([int(value) for value in self.settings["splitter_sizes"]])
        if isinstance(self.settings.get("center_splitter_sizes"), list):
            self.center_splitter.setSizes([int(value) for value in self.settings["center_splitter_sizes"]])
        self.statusBar().showMessage(f"输出目录: {self.output_dir}")

    def _set_processing_steps(self, steps: list[ProcessingStep]) -> None:
        self.processing_steps = list(steps)
        self.column_rules, self.formula_rules = split_processing_steps(self.processing_steps)

    def _append_processing_step(self, step: ProcessingStep) -> None:
        self.processing_steps.append(step)
        self.column_rules, self.formula_rules = split_processing_steps(self.processing_steps)

    def _build_ui(self) -> None:
        root = QWidget(objectName="Root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 16, 18, 12)
        layout.setSpacing(12)
        layout.addWidget(self._build_header())

        self.main_splitter = QSplitter(Qt.Horizontal)
        self.main_splitter.addWidget(self._build_left_panel())
        self.main_splitter.addWidget(self._build_center_panel())
        self.main_splitter.addWidget(self._build_right_panel())
        self.main_splitter.setStretchFactor(0, 0)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setStretchFactor(2, 0)
        self.main_splitter.setSizes([280, 650, 430])
        layout.addWidget(self.main_splitter, 1)

        bottom_tabs = QTabWidget()
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setPlaceholderText("处理日志会显示在这里")
        bottom_tabs.addTab(self.log_box, "处理日志")

        result_page = QWidget()
        result_layout = QVBoxLayout(result_page)
        result_layout.setContentsMargins(8, 8, 8, 8)
        result_layout.setSpacing(6)
        result_actions = QHBoxLayout()
        open_output_button = QPushButton("打开输出目录")
        open_output_button.setProperty("variant", "secondary")
        open_output_button.clicked.connect(self.open_output_dir)
        self.failed_only_check = QCheckBox("只看失败项")
        self.failed_only_check.toggled.connect(lambda _: self._populate_result_table())
        result_actions.addWidget(open_output_button)
        result_actions.addWidget(self.failed_only_check)
        result_actions.addStretch(1)
        result_layout.addLayout(result_actions)

        self.result_table = QTableWidget(0, 6)
        self.result_table.setHorizontalHeaderLabels(["文件", "图片", "状态", "数据输出", "图片输出", "消息"])
        self.result_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.result_table.horizontalHeader().setStretchLastSection(True)
        self.result_table.setAlternatingRowColors(True)
        result_layout.addWidget(self.result_table, 1)
        bottom_tabs.addTab(result_page, "批处理结果")
        bottom_tabs.setFixedHeight(168)
        layout.addWidget(bottom_tabs)

        self.setCentralWidget(root)

    def _resolve_setting_path(self, key: str, fallback: str) -> Path:
        raw = str(self.settings.get(key, fallback))
        path = Path(raw)
        return path if path.is_absolute() else Path.cwd() / path

    def _build_header(self) -> QWidget:
        header = QFrame(objectName="Panel")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(16, 12, 16, 12)

        title_box = QVBoxLayout()
        title = QLabel("DataPilot")
        title.setObjectName("Title")
        subtitle = QLabel("批量读取 txt/csv/excel，按规则处理列，自动绘图并导出结果")
        subtitle.setObjectName("Subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        layout.addLayout(title_box, 1)

        for text, slot, variant in [
            ("添加文件", self.add_files, "secondary"),
            ("添加文件夹", self.add_folder, "secondary"),
            ("选择输出目录", self.choose_output_dir, "secondary"),
            ("保存模板", self.save_template, "secondary"),
            ("加载模板", self.load_template, "secondary"),
            ("模板管理", self.open_template_manager, "secondary"),
            ("批量处理并导出", self.batch_export, "success"),
        ]:
            button = QPushButton(text)
            button.setProperty("variant", variant)
            button.clicked.connect(slot)
            if text == "批量处理并导出":
                self.batch_export_button = button
            layout.addWidget(button)

        return header

    def _build_left_panel(self) -> QWidget:
        panel = QFrame(objectName="Panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        layout.addWidget(QLabel("文件队列"))
        self.file_list = QListWidget()
        self.file_list.currentItemChanged.connect(self.load_selected_file)
        layout.addWidget(self.file_list, 1)

        clear_button = QPushButton("清空队列")
        clear_button.setProperty("variant", "danger")
        clear_button.clicked.connect(self.clear_files)
        layout.addWidget(clear_button)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("等待批处理")
        layout.addWidget(self.progress_bar)

        self.cancel_batch_button = QPushButton("取消批处理")
        self.cancel_batch_button.setProperty("variant", "secondary")
        self.cancel_batch_button.setEnabled(False)
        self.cancel_batch_button.clicked.connect(self.cancel_batch)
        layout.addWidget(self.cancel_batch_button)

        hint = QLabel("支持 .txt / .csv / .tsv / .xlsx / .xls\nExcel 默认读取当前选择的 Sheet。")
        hint.setObjectName("Subtitle")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return panel

    def _build_center_panel(self) -> QWidget:
        panel = QFrame(objectName="Panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        self.center_splitter = QSplitter(Qt.Vertical)
        self.center_splitter.setChildrenCollapsible(False)
        self.center_splitter.setHandleWidth(7)

        preview_widget = QWidget()
        preview_layout = QVBoxLayout(preview_widget)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.setSpacing(8)

        top_row = QHBoxLayout()
        preview_title = QLabel("数据预览")
        preview_title.setObjectName("SectionTitle")
        top_row.addWidget(preview_title)
        top_row.addStretch(1)
        top_row.addWidget(QLabel("Excel Sheet"))
        self.sheet_combo = QComboBox()
        self.sheet_combo.setMinimumWidth(170)
        self.sheet_combo.currentTextChanged.connect(self.reload_current_sheet)
        top_row.addWidget(self.sheet_combo)
        preview_layout.addLayout(top_row)

        self.preview_summary_label = QLabel("尚未读取数据。\n表格只是预览，绘图和导出会使用完整数据。")
        self.preview_summary_label.setObjectName("PreviewSummary")
        self.preview_summary_label.setWordWrap(True)
        self.preview_summary_label.setMinimumHeight(46)
        preview_layout.addWidget(self.preview_summary_label)

        preview_row = QHBoxLayout()
        self.preview_source_combo = QComboBox()
        self.preview_source_combo.addItems(["原始数据", "处理后数据"])
        self.preview_source_combo.currentTextChanged.connect(self._refresh_preview_table)
        self.preview_rows_combo = QComboBox()
        self.preview_rows_combo.addItems(["前 10 行", "前 100 行", "全部"])
        self.preview_rows_combo.currentTextChanged.connect(self._refresh_preview_table)
        preview_row.addWidget(QLabel("预览内容"))
        preview_row.addWidget(self.preview_source_combo)
        preview_row.addWidget(QLabel("预览行数"))
        preview_row.addWidget(self.preview_rows_combo)
        preview_row.addStretch(1)
        preview_layout.addLayout(preview_row)

        self.table_view = QTableView()
        self.table_view.setModel(self.table_model)
        self.table_view.setAlternatingRowColors(True)
        self.table_view.setSortingEnabled(False)
        self.table_view.setMinimumHeight(210)
        preview_layout.addWidget(self.table_view, 1)
        self.center_splitter.addWidget(preview_widget)

        tabs = QTabWidget()
        tabs.addTab(self._build_processing_tab(), "数据处理")
        tabs.addTab(self._build_alias_tab(), "列名统一")
        tabs.setMinimumHeight(250)
        self.center_splitter.addWidget(tabs)
        self.center_splitter.setStretchFactor(0, 3)
        self.center_splitter.setStretchFactor(1, 2)
        self.center_splitter.setSizes([430, 300])
        layout.addWidget(self.center_splitter, 1)
        return panel

    def _build_processing_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        button_row = QHBoxLayout()
        add_button = QPushButton("添加规则")
        add_button.clicked.connect(self.add_processing_rule)
        self.remove_processing_button = QPushButton("删除选中规则")
        self.remove_processing_button.setProperty("variant", "secondary")
        self.remove_processing_button.clicked.connect(self.remove_processing_rule)
        self.processing_count_label = QLabel("已添加 0 条规则")
        self.processing_count_label.setObjectName("Subtitle")
        button_row.addWidget(add_button)
        button_row.addWidget(self.remove_processing_button)
        button_row.addStretch(1)
        button_row.addWidget(self.processing_count_label)
        layout.addLayout(button_row)

        self.processing_rule_list = QListWidget()
        self.processing_rule_list.setMinimumHeight(110)
        self.processing_rule_list.currentItemChanged.connect(lambda *_: self._sync_processing_rule_actions())
        layout.addWidget(self.processing_rule_list, 1)

        hint = QLabel("数据处理规则会从原始数据重新计算；表格预览显示前几行，不影响实际处理、绘图和导出。")
        hint.setObjectName("Subtitle")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return widget

    def _build_column_rule_form(self) -> QWidget:
        widget = QWidget()
        form = QGridLayout(widget)
        form.setContentsMargins(0, 0, 0, 0)
        self.rule_column_combo = QComboBox()
        self.rule_operation_combo = QComboBox()
        self.rule_operation_combo.addItems(COLUMN_TRANSFORM_OPERATIONS)
        self.rule_parameter_input = QLineEdit()
        self.rule_parameter_input.setPlaceholderText("平滑窗口=5；填充值=0 或 mean；其他常用处理可留空")
        self.rule_output_input = QLineEdit()
        self.rule_output_input.setPlaceholderText("可选；为空则覆盖原列或自动命名，例如 电压_平滑")

        form.addWidget(QLabel("列"), 0, 0)
        form.addWidget(self.rule_column_combo, 0, 1)
        form.addWidget(QLabel("要做什么"), 0, 2)
        form.addWidget(self.rule_operation_combo, 0, 3)
        form.addWidget(QLabel("填写内容"), 1, 0)
        form.addWidget(self.rule_parameter_input, 1, 1)
        form.addWidget(QLabel("新列名"), 1, 2)
        form.addWidget(self.rule_output_input, 1, 3)
        return widget

    def _build_formula_rule_form(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)

        name_row = QHBoxLayout()
        self.formula_output_input = QLineEdit()
        self.formula_output_input.setPlaceholderText("新列名，例如 功率")
        self.formula_column_combo = QComboBox()
        insert_button = QPushButton("插入列名")
        insert_button.setProperty("variant", "secondary")
        insert_button.clicked.connect(self.insert_formula_column)
        name_row.addWidget(QLabel("新列名"))
        name_row.addWidget(self.formula_output_input, 1)
        name_row.addWidget(QLabel("列"))
        name_row.addWidget(self.formula_column_combo)
        name_row.addWidget(insert_button)
        layout.addLayout(name_row)

        self.formula_expression_input = QPlainTextEdit()
        self.formula_expression_input.setFixedHeight(72)
        self.formula_expression_input.setPlaceholderText("示例：{电压} * {电流}，支持 sqrt/log/sin/cos/mean/max 等白名单函数")
        layout.addWidget(self.formula_expression_input)
        return widget

    def _build_filter_rule_form(self) -> QWidget:
        widget = QWidget()
        form = QGridLayout(widget)
        form.setContentsMargins(0, 0, 0, 0)
        self.filter_column_combo = QComboBox()
        self.filter_operation_combo = QComboBox()
        self.filter_operation_combo.addItems(ROW_FILTER_OPERATIONS)
        self.filter_parameter_input = QLineEdit()
        self.filter_parameter_input.setPlaceholderText("范围=10,100；条件=>=0 或 contains pass；删除空值行可留空")

        form.addWidget(QLabel("列"), 0, 0)
        form.addWidget(self.filter_column_combo, 0, 1)
        form.addWidget(QLabel("保留方式"), 0, 2)
        form.addWidget(self.filter_operation_combo, 0, 3)
        form.addWidget(QLabel("填写内容"), 1, 0)
        form.addWidget(self.filter_parameter_input, 1, 1, 1, 3)
        return widget

    def _build_alias_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.alias_auto_check = QCheckBox("读取和批处理时自动统一列名")
        self.alias_auto_check.setChecked(bool(self.settings.get("use_aliases", True)))
        layout.addWidget(self.alias_auto_check)

        self.alias_text = QPlainTextEdit()
        self.alias_text.setPlaceholderText("每行一个标准列名，例如：电压=电压,Voltage,U,V")
        self.alias_text.setPlainText(DEFAULT_ALIAS_TEXT)
        self.alias_text.setFixedHeight(120)
        layout.addWidget(self.alias_text)

        button_row = QHBoxLayout()
        apply_button = QPushButton("应用列名统一")
        apply_button.clicked.connect(self.apply_alias_rules)
        reset_button = QPushButton("恢复默认")
        reset_button.setProperty("variant", "secondary")
        reset_button.clicked.connect(self.reset_alias_rules)
        button_row.addWidget(apply_button)
        button_row.addWidget(reset_button)
        button_row.addStretch(1)
        layout.addLayout(button_row)

        hint = QLabel(
            "如果不同文件里的同一列叫法不一样，可以在这里统一。\n"
            "例如：电压 = 电压, Voltage, U, V。之后公式和绘图只需要使用“电压”。"
        )
        hint.setObjectName("Subtitle")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return widget

    def _build_right_panel(self) -> QWidget:
        panel = QFrame(objectName="Panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        self.x_combo = QComboBox()
        self.y_list = QListWidget()
        self.y_list.setObjectName("YAxisList")
        self.y_list.setSelectionMode(QListWidget.MultiSelection)
        self.y_list.setFixedHeight(138)
        self.y_list.setSpacing(3)
        self.chart_type_combo = QComboBox()
        self.chart_type_combo.addItems(["折线图", "散点图", "柱状图"])
        self.title_input = QLineEdit()
        self.xlabel_input = QLineEdit()
        self.ylabel_input = QLineEdit()
        self.font_family_combo = QComboBox()
        self.font_family_combo.setEditable(True)
        self.font_family_combo.addItems(FONT_FAMILY_OPTIONS)
        self.font_family_combo.setCurrentText("Microsoft YaHei")
        self.title_font_size_spin = QSpinBox()
        self.title_font_size_spin.setRange(8, 42)
        self.title_font_size_spin.setValue(14)
        self.label_font_size_spin = QSpinBox()
        self.label_font_size_spin.setRange(8, 36)
        self.label_font_size_spin.setValue(12)
        self.tick_font_size_spin = QSpinBox()
        self.tick_font_size_spin.setRange(6, 30)
        self.tick_font_size_spin.setValue(10)
        self.legend_font_size_spin = QSpinBox()
        self.legend_font_size_spin.setRange(6, 30)
        self.legend_font_size_spin.setValue(10)
        self.figure_width_spin = QDoubleSpinBox()
        self.figure_width_spin.setRange(2.0, 30.0)
        self.figure_width_spin.setDecimals(1)
        self.figure_width_spin.setSingleStep(0.5)
        self.figure_width_spin.setValue(8.0)
        self.figure_height_spin = QDoubleSpinBox()
        self.figure_height_spin.setRange(2.0, 30.0)
        self.figure_height_spin.setDecimals(1)
        self.figure_height_spin.setSingleStep(0.5)
        self.figure_height_spin.setValue(4.8)
        self.export_dpi_spin = QSpinBox()
        self.export_dpi_spin.setRange(72, 1200)
        self.export_dpi_spin.setSingleStep(50)
        self.export_dpi_spin.setValue(300)
        self.export_format_combo = QComboBox()
        self.export_format_combo.addItems(EXPORT_FORMAT_OPTIONS)
        self.image_preset_combo = QComboBox()
        self.image_preset_combo.addItems(list(IMAGE_PRESETS))
        last_preset = str(self.settings.get("last_image_preset", "普通预览"))
        if last_preset in IMAGE_PRESETS:
            self.image_preset_combo.setCurrentText(last_preset)
        self.grid_check = QCheckBox("显示网格")
        self.grid_check.setChecked(True)
        self.chart_name_input = QLineEdit()
        self.chart_name_input.setPlaceholderText("例如：电压随时间变化")
        self.chart_list = QListWidget()
        self.chart_list.currentRowChanged.connect(self.apply_selected_chart)

        nav_layout = QHBoxLayout()
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(8)
        self.right_nav = QListWidget()
        self.right_nav.setObjectName("SideNav")
        self.right_nav.setFixedWidth(96)
        self.right_nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.right_nav.setSpacing(4)
        self.right_stack = QStackedWidget()
        for label, page in [
            ("坐标轴", self._build_plot_basic_tab()),
            ("字体", self._build_plot_style_tab()),
            ("图片参数", self._build_plot_export_tab()),
            ("预览", self._build_plot_preview_tab()),
            ("导出清单", self._build_chart_list_tab()),
        ]:
            item = QListWidgetItem(label)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.right_nav.addItem(item)
            self.right_stack.addWidget(page)
        self.right_nav.currentRowChanged.connect(self.right_stack.setCurrentIndex)
        self.right_nav.setCurrentRow(0)
        nav_layout.addWidget(self.right_nav)
        nav_layout.addWidget(self.right_stack, 1)
        layout.addLayout(nav_layout, 1)

        return panel

    def _build_chart_list_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        group = QGroupBox("导出清单")
        group_layout = QVBoxLayout(group)
        intro = QLabel("需要每个文件导出多张图时，先配好一张图，再把它加入这里。")
        intro.setObjectName("Subtitle")
        intro.setWordWrap(True)
        group_layout.addWidget(intro)
        group_layout.addWidget(QLabel("图片名称（用于导出文件名）"))
        group_layout.addWidget(self.chart_name_input)
        group_layout.addWidget(QLabel("已加入的图片"))
        self.chart_list.setFixedHeight(210)
        group_layout.addWidget(self.chart_list)

        button_grid = QGridLayout()
        add_button = QPushButton("加入清单")
        add_button.clicked.connect(self.add_current_chart)
        update_button = QPushButton("保存修改")
        update_button.setProperty("variant", "secondary")
        update_button.clicked.connect(self.update_selected_chart)
        copy_button = QPushButton("复制选中")
        copy_button.setProperty("variant", "secondary")
        copy_button.clicked.connect(self.copy_selected_chart)
        delete_button = QPushButton("删除选中")
        delete_button.setProperty("variant", "danger")
        delete_button.clicked.connect(self.delete_selected_chart)
        button_grid.addWidget(add_button, 0, 0)
        button_grid.addWidget(update_button, 0, 1)
        button_grid.addWidget(copy_button, 1, 0)
        button_grid.addWidget(delete_button, 1, 1)
        group_layout.addLayout(button_grid)
        layout.addWidget(group)

        hint = QLabel(
            "清单为空：批处理使用当前坐标轴、字体和图片参数导出一张图。\n"
            "清单有内容：每个数据文件都会按清单导出多张图片。"
        )
        hint.setObjectName("Subtitle")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)
        return widget

    def _build_plot_basic_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        group = QGroupBox("数据与标题")
        grid = QGridLayout(group)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        grid.addWidget(QLabel("X 轴"), 0, 0)
        grid.addWidget(self.x_combo, 0, 1)
        grid.addWidget(QLabel("Y 轴"), 1, 0)
        y_axis_box = QWidget()
        y_axis_layout = QVBoxLayout(y_axis_box)
        y_axis_layout.setContentsMargins(0, 0, 0, 0)
        y_axis_layout.setSpacing(6)
        y_axis_hint = QLabel("选择一个或多个 Y 轴列")
        y_axis_hint.setObjectName("Subtitle")
        y_axis_layout.addWidget(y_axis_hint)
        y_axis_layout.addWidget(self.y_list)
        grid.addWidget(y_axis_box, 1, 1)
        grid.addWidget(QLabel("图类型"), 2, 0)
        grid.addWidget(self.chart_type_combo, 2, 1)
        grid.addWidget(QLabel("标题"), 3, 0)
        grid.addWidget(self.title_input, 3, 1)
        grid.addWidget(QLabel("X 名称"), 4, 0)
        grid.addWidget(self.xlabel_input, 4, 1)
        grid.addWidget(QLabel("Y 名称"), 5, 0)
        grid.addWidget(self.ylabel_input, 5, 1)
        layout.addWidget(group)
        layout.addStretch(1)
        return widget

    def _build_plot_style_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        group = QGroupBox("字体与视觉")
        grid = QGridLayout(group)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        grid.addWidget(QLabel("字体"), 0, 0)
        grid.addWidget(self.font_family_combo, 0, 1)
        grid.addWidget(QLabel("标题字号"), 1, 0)
        grid.addWidget(self.title_font_size_spin, 1, 1)
        grid.addWidget(QLabel("轴标题字号"), 2, 0)
        grid.addWidget(self.label_font_size_spin, 2, 1)
        grid.addWidget(QLabel("刻度字号"), 3, 0)
        grid.addWidget(self.tick_font_size_spin, 3, 1)
        grid.addWidget(QLabel("图例字号"), 4, 0)
        grid.addWidget(self.legend_font_size_spin, 4, 1)
        grid.addWidget(self.grid_check, 5, 1)
        layout.addWidget(group)
        layout.addStretch(1)
        return widget

    def _build_plot_export_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        group = QGroupBox("图片输出")
        grid = QGridLayout(group)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        preset_button = QPushButton("应用预设")
        preset_button.setProperty("variant", "secondary")
        preset_button.clicked.connect(self.apply_image_preset)
        grid.addWidget(QLabel("参数预设"), 0, 0)
        grid.addWidget(self.image_preset_combo, 0, 1)
        grid.addWidget(preset_button, 1, 1)
        grid.addWidget(QLabel("图片宽 inch"), 2, 0)
        grid.addWidget(self.figure_width_spin, 2, 1)
        grid.addWidget(QLabel("图片高 inch"), 3, 0)
        grid.addWidget(self.figure_height_spin, 3, 1)
        grid.addWidget(QLabel("导出 DPI"), 4, 0)
        grid.addWidget(self.export_dpi_spin, 4, 1)
        grid.addWidget(QLabel("导出格式"), 5, 0)
        grid.addWidget(self.export_format_combo, 5, 1)
        layout.addWidget(group)

        hint = QLabel("建议：PPT/Word 使用 200-300 DPI；论文图使用 300-600 DPI；svg/pdf 适合矢量图。")
        hint.setObjectName("Subtitle")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)
        return widget

    def _build_plot_preview_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        button_row = QHBoxLayout()
        preview_button = QPushButton("预览图形")
        preview_button.clicked.connect(self.preview_plot)
        save_button = QPushButton("保存当前图")
        save_button.setProperty("variant", "secondary")
        save_button.clicked.connect(self.save_current_plot)
        add_button = QPushButton("加入导出清单")
        add_button.setProperty("variant", "secondary")
        add_button.clicked.connect(self.add_current_chart)
        button_row.addWidget(preview_button)
        button_row.addWidget(save_button)
        button_row.addWidget(add_button)
        layout.addLayout(button_row)

        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.canvas, 1)
        return widget

    def add_files(self) -> None:
        file_names, _ = QFileDialog.getOpenFileNames(
            self,
            "选择数据文件",
            str(self.last_input_dir),
            "Data files (*.txt *.csv *.tsv *.xlsx *.xls)",
        )
        if file_names:
            self.last_input_dir = Path(file_names[0]).parent
        self._add_paths(file_names)

    def add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择数据文件夹", str(self.last_input_dir))
        if folder:
            self.last_input_dir = Path(folder)
            self._add_paths([folder])

    def choose_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择输出目录", str(self.output_dir))
        if folder:
            self.output_dir = Path(folder)
            self.statusBar().showMessage(f"输出目录: {self.output_dir}")
            self.log(f"输出目录已设置为: {self.output_dir}")

    def open_output_dir(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.output_dir.resolve())))
        if not opened:
            QMessageBox.warning(self, "打开失败", f"无法打开输出目录:\n{self.output_dir}")

    def apply_image_preset(self) -> None:
        preset_name = self.image_preset_combo.currentText()
        preset = IMAGE_PRESETS.get(preset_name)
        if not preset:
            return
        self.figure_width_spin.setValue(float(preset["figure_width"]))
        self.figure_height_spin.setValue(float(preset["figure_height"]))
        self.export_dpi_spin.setValue(int(preset["export_dpi"]))
        self.export_format_combo.setCurrentText(str(preset["export_format"]))
        self.font_family_combo.setCurrentText(str(preset["font_family"]))
        self.title_font_size_spin.setValue(int(preset["title_font_size"]))
        self.label_font_size_spin.setValue(int(preset["label_font_size"]))
        self.tick_font_size_spin.setValue(int(preset["tick_font_size"]))
        self.legend_font_size_spin.setValue(int(preset["legend_font_size"]))
        self.settings["last_image_preset"] = preset_name
        self.log(f"已应用图片参数预设: {preset_name}")

    def add_current_chart(self) -> None:
        config = self._plot_config()
        if not config.y_columns:
            QMessageBox.information(self, "缺少 Y 轴", "请至少选择一个 Y 轴列后再加入清单")
            return
        name = self._current_chart_name(config)
        self.chart_templates.append((name, config))
        self._refresh_chart_list(select_row=len(self.chart_templates) - 1)
        self.log(f"已加入导出清单: {name}")

    def update_selected_chart(self) -> None:
        row = self.chart_list.currentRow()
        if row < 0 or row >= len(self.chart_templates):
            QMessageBox.information(self, "未选择图片", "请先选择要保存修改的图片")
            return
        config = self._plot_config()
        if not config.y_columns:
            QMessageBox.information(self, "缺少 Y 轴", "请至少选择一个 Y 轴列")
            return
        name = self._current_chart_name(config)
        self.chart_templates[row] = (name, config)
        self._refresh_chart_list(select_row=row)
        self.log(f"已保存清单项修改: {name}")

    def copy_selected_chart(self) -> None:
        row = self.chart_list.currentRow()
        if row < 0 or row >= len(self.chart_templates):
            return
        name, config = self.chart_templates[row]
        self.chart_templates.insert(row + 1, (f"{name}_副本", plot_config_from_dict(config.to_dict())))
        self._refresh_chart_list(select_row=row + 1)

    def delete_selected_chart(self) -> None:
        row = self.chart_list.currentRow()
        if row < 0 or row >= len(self.chart_templates):
            return
        name, _ = self.chart_templates.pop(row)
        self._refresh_chart_list(select_row=min(row, len(self.chart_templates) - 1))
        self.log(f"已从导出清单删除: {name}")

    def apply_selected_chart(self, row: int) -> None:
        if row < 0 or row >= len(self.chart_templates):
            return
        name, config = self.chart_templates[row]
        self.chart_name_input.setText(name)
        self._apply_plot_template(config.to_dict())

    def apply_alias_rules(self) -> None:
        self.alias_rules = parse_alias_text(self.alias_text.toPlainText())
        self.log(f"已应用列名统一规则: {len(self.alias_rules)} 组")
        if self.current_path is not None:
            self._load_current_file(sheet_name=self.sheet_combo.currentText())

    def reset_alias_rules(self) -> None:
        self.alias_text.setPlainText(DEFAULT_ALIAS_TEXT)
        self.apply_alias_rules()

    def clear_files(self) -> None:
        self.files.clear()
        self.file_list.clear()
        self.current_path = None
        self.raw_df = pd.DataFrame()
        self.processed_df = pd.DataFrame()
        self.preview_df = pd.DataFrame()
        self._refresh_preview_table()
        self._update_column_controls([])
        self.log("已清空文件队列")

    def _add_paths(self, paths: list[str]) -> None:
        discovered = discover_data_files(paths)
        existing = set(self.files)
        added = 0
        for path in discovered:
            if path in existing:
                continue
            self.files.append(path)
            item = QListWidgetItem(path.name)
            item.setToolTip(str(path))
            item.setData(Qt.UserRole, str(path))
            self.file_list.addItem(item)
            added += 1
        if added:
            self.log(f"已添加 {added} 个文件")
            if self.file_list.currentRow() < 0:
                self.file_list.setCurrentRow(0)
        else:
            self.log("没有发现新的支持文件")

    def load_selected_file(self, current: QListWidgetItem | None) -> None:
        if current is None:
            return
        self.current_path = Path(current.data(Qt.UserRole))
        self._load_current_file()

    def reload_current_sheet(self) -> None:
        if self._loading_sheet or self.current_path is None:
            return
        if self.current_path.suffix.lower() in {".xlsx", ".xls"}:
            self._load_current_file(sheet_name=self.sheet_combo.currentText())

    def _load_current_file(self, sheet_name: str | None = None) -> None:
        if self.current_path is None:
            return

        try:
            self._loading_sheet = True
            self._refresh_sheet_combo(self.current_path, sheet_name)
            selected_sheet = self.sheet_combo.currentText() if self.current_path.suffix.lower() in {".xlsx", ".xls"} else None
            self.raw_df = read_table(self.current_path, sheet_name=selected_sheet)
            if self._aliases_enabled():
                self.raw_df, rename_map = normalize_dataframe_columns(self.raw_df, self.alias_rules)
                if rename_map:
                    self.log(f"列名统一匹配: {describe_rename_map(rename_map)}")
            self.processed_df = apply_pipeline(self.raw_df, steps=self.processing_steps)
            self._refresh_preview_table()
            self._update_column_controls(list(self.processed_df.columns))
            self.log(f"已读取: {self.current_path.name}，行数 {len(self.raw_df)}，列数 {len(self.raw_df.columns)}")
        except (DataReadError, ProcessingError) as exc:
            self.raw_df = pd.DataFrame()
            self.processed_df = pd.DataFrame()
            self.preview_df = pd.DataFrame()
            self._refresh_preview_table()
            self._update_column_controls([])
            self.preview_summary_label.setText(
                f"当前文件读取失败：{self.current_path.name if self.current_path else '-'}\n"
                "请检查文件格式、Sheet 或数据处理规则。"
            )
            self.log(str(exc))
            QMessageBox.warning(self, "读取失败", str(exc))
        finally:
            self._loading_sheet = False

    def _refresh_sheet_combo(self, path: Path, preferred: str | None = None) -> None:
        self.sheet_combo.blockSignals(True)
        self.sheet_combo.clear()
        if path.suffix.lower() in {".xlsx", ".xls"}:
            sheets = list_excel_sheets(path)
            self.sheet_combo.addItems(sheets)
            if preferred and preferred in sheets:
                self.sheet_combo.setCurrentText(preferred)
        else:
            self.sheet_combo.addItem("-")
        self.sheet_combo.blockSignals(False)

    def _preview_row_limit(self) -> int | None:
        if not hasattr(self, "preview_rows_combo"):
            return 10
        text = self.preview_rows_combo.currentText()
        if "100" in text:
            return 100
        if "全部" in text:
            return None
        return 10

    def _refresh_preview_table(self) -> None:
        if not hasattr(self, "preview_source_combo"):
            return

        source_name = self.preview_source_combo.currentText()
        source_df = self.processed_df if source_name == "处理后数据" else self.raw_df
        limit = self._preview_row_limit()
        self.preview_df = source_df if limit is None else source_df.head(limit)
        self.table_model.set_dataframe(self.preview_df)

        if self.raw_df.empty and self.processed_df.empty:
            self.preview_summary_label.setText("尚未读取数据。\n表格只是预览，绘图和导出会使用完整数据。")
            return

        shown_rows = len(self.preview_df)
        raw_shape = f"{len(self.raw_df)} 行 × {len(self.raw_df.columns)} 列"
        processed_shape = f"{len(self.processed_df)} 行 × {len(self.processed_df.columns)} 列"
        file_name = self.current_path.name if self.current_path else "-"
        limit_text = "全部" if limit is None else f"前 {limit} 行"
        self.preview_summary_label.setText(
            f"当前文件：{file_name}    当前预览：{source_name}，{limit_text}，显示 {shown_rows} 行\n"
            f"原始数据：{raw_shape}    处理后数据：{processed_shape}    表格只用于查看，不影响实际处理、绘图和导出。"
        )

    def add_processing_rule(self) -> None:
        columns = list(self.processed_df.columns) or list(self.raw_df.columns)
        if not columns:
            QMessageBox.information(self, "没有列", "请先添加并选中数据文件")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("添加数据处理规则")
        dialog.resize(720, 440)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        quick_row = QHBoxLayout()
        quick_input = QLineEdit()
        quick_input.setPlaceholderText("快捷输入，例如：功率 = 电压 * 电流；电压_V = 电压 * 0.001；电压_平滑 = smooth(电压, 5)")
        parse_button = QPushButton("解析")
        parse_button.setProperty("variant", "secondary")
        help_button = QPushButton("常用写法")
        help_button.setProperty("variant", "secondary")
        quick_row.addWidget(QLabel("快捷输入"))
        quick_row.addWidget(quick_input, 1)
        quick_row.addWidget(parse_button)
        quick_row.addWidget(help_button)
        layout.addLayout(quick_row)

        type_row = QHBoxLayout()
        rule_type_combo = QComboBox()
        rule_type_combo.addItems(PROCESSING_RULE_TYPES)
        type_row.addWidget(QLabel("规则类型"))
        type_row.addWidget(rule_type_combo)
        type_row.addStretch(1)
        layout.addLayout(type_row)

        stack = QStackedWidget()
        rule_type_combo.currentIndexChanged.connect(stack.setCurrentIndex)

        column_page = QWidget()
        column_form = QGridLayout(column_page)
        column_form.setHorizontalSpacing(10)
        column_form.setVerticalSpacing(10)
        column_combo = QComboBox()
        column_combo.addItems(columns)
        operation_combo = QComboBox()
        operation_combo.addItems(COLUMN_TRANSFORM_OPERATIONS)
        parameter_input = QLineEdit()
        output_input = QLineEdit()
        output_input.setPlaceholderText("可选；为空则覆盖原列或自动命名，例如 电压_平滑")
        operation_hint_label = QLabel()
        operation_hint_label.setObjectName("Subtitle")
        operation_hint_label.setWordWrap(True)
        column_form.addWidget(QLabel("列"), 0, 0)
        column_form.addWidget(column_combo, 0, 1)
        column_form.addWidget(QLabel("要做什么"), 1, 0)
        column_form.addWidget(operation_combo, 1, 1)
        column_form.addWidget(QLabel("填写内容"), 2, 0)
        column_form.addWidget(parameter_input, 2, 1)
        column_form.addWidget(QLabel("新列名"), 3, 0)
        column_form.addWidget(output_input, 3, 1)
        column_form.addWidget(operation_hint_label, 4, 0, 1, 2)
        stack.addWidget(column_page)

        formula_page = QWidget()
        formula_layout = QVBoxLayout(formula_page)
        formula_layout.setContentsMargins(0, 0, 0, 0)
        formula_top = QHBoxLayout()
        formula_output_input = QLineEdit()
        formula_output_input.setPlaceholderText("例如 功率")
        formula_column_combo = QComboBox()
        formula_column_combo.addItems(columns)
        insert_button = QPushButton("插入列名")
        insert_button.setProperty("variant", "secondary")
        formula_top.addWidget(QLabel("新列名"))
        formula_top.addWidget(formula_output_input, 1)
        formula_top.addWidget(QLabel("列"))
        formula_top.addWidget(formula_column_combo)
        formula_top.addWidget(insert_button)
        formula_layout.addLayout(formula_top)
        formula_expression_input = QPlainTextEdit()
        formula_expression_input.setPlaceholderText("示例：{电压} * {电流}，支持 sqrt/log/sin/cos/mean/max 等白名单函数")
        formula_layout.addWidget(formula_expression_input, 1)
        insert_button.clicked.connect(
            lambda: formula_expression_input.textCursor().insertText(f"{{{formula_column_combo.currentText()}}}")
        )
        stack.addWidget(formula_page)

        filter_page = QWidget()
        filter_form = QGridLayout(filter_page)
        filter_form.setHorizontalSpacing(10)
        filter_form.setVerticalSpacing(10)
        filter_column_combo = QComboBox()
        filter_column_combo.addItems(columns)
        filter_operation_combo = QComboBox()
        filter_operation_combo.addItems(ROW_FILTER_OPERATIONS)
        filter_parameter_input = QLineEdit()
        filter_hint_label = QLabel()
        filter_hint_label.setObjectName("Subtitle")
        filter_hint_label.setWordWrap(True)
        filter_form.addWidget(QLabel("列"), 0, 0)
        filter_form.addWidget(filter_column_combo, 0, 1)
        filter_form.addWidget(QLabel("保留方式"), 1, 0)
        filter_form.addWidget(filter_operation_combo, 1, 1)
        filter_form.addWidget(QLabel("填写内容"), 2, 0)
        filter_form.addWidget(filter_parameter_input, 2, 1)
        filter_form.addWidget(filter_hint_label, 3, 0, 1, 2)
        stack.addWidget(filter_page)

        layout.addWidget(stack, 1)

        hint = QLabel("添加后会从原始数据重新计算，并自动切到“处理后数据”预览。")
        hint.setObjectName("Subtitle")
        layout.addWidget(hint)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        cancel_button = QPushButton("取消")
        cancel_button.setProperty("variant", "secondary")
        submit_button = QPushButton("添加规则")
        button_row.addWidget(cancel_button)
        button_row.addWidget(submit_button)
        layout.addLayout(button_row)

        def submit() -> None:
            rule_type = rule_type_combo.currentText()
            if rule_type == RULE_TYPE_QUICK:
                self._append_processing_step(
                    ProcessingStep(
                        kind="column",
                        rule=ColumnRule(
                            column=column_combo.currentText(),
                            operation=operation_to_internal(operation_combo.currentText()),
                            parameter=parameter_input.text().strip(),
                            output=output_input.text().strip(),
                        ),
                    )
                )
            elif rule_type == RULE_TYPE_FORMULA:
                output = formula_output_input.text().strip()
                expression = formula_expression_input.toPlainText().strip()
                if not output or not expression:
                    QMessageBox.information(dialog, "公式不完整", "请填写输出列名和公式")
                    return
                self._append_processing_step(
                    ProcessingStep(kind="formula", rule=FormulaRule(output=output, expression=expression))
                )
            else:
                self._append_processing_step(
                    ProcessingStep(
                        kind="column",
                        rule=ColumnRule(
                            column=filter_column_combo.currentText(),
                            operation=operation_to_internal(filter_operation_combo.currentText()),
                            parameter=filter_parameter_input.text().strip(),
                            output="",
                        ),
                    )
                )

            self._refresh_rule_lists()
            self._reprocess_current()
            self.preview_source_combo.setCurrentText("处理后数据")
            dialog.accept()

        def sync_column_operation_fields() -> None:
            operation = operation_to_internal(operation_combo.currentText())
            if operation == "转为数值":
                parameter_input.clear()
                parameter_input.setEnabled(False)
                parameter_input.setPlaceholderText("无需填写")
                output_input.setPlaceholderText("可选；为空则覆盖原列")
                operation_hint_label.setText("把看起来像数字的文本转成真正数字；无法转换的内容会变为空值。")
            elif operation == "移动平均":
                parameter_input.setEnabled(True)
                parameter_input.setPlaceholderText("窗口大小，例如 5；为空默认 5")
                output_input.setPlaceholderText("可选；为空自动命名，例如 电压_MA5")
                operation_hint_label.setText("用于减少曲线抖动。填 5 表示每 5 个相邻点求平均。")
            elif operation == "标准化0-1":
                parameter_input.clear()
                parameter_input.setEnabled(False)
                parameter_input.setPlaceholderText("无需填写")
                output_input.setPlaceholderText("可选；为空自动命名，例如 电压_norm")
                operation_hint_label.setText("把这一列缩放到 0 到 1，方便不同量纲的数据放在一起比较。")
            elif operation == "缺失值填充":
                parameter_input.setEnabled(True)
                parameter_input.setPlaceholderText("填充值，例如 0、mean、median、ffill、bfill")
                output_input.setPlaceholderText("可选；为空则覆盖原列")
                operation_hint_label.setText("用指定内容填补空值；mean=均值，median=中位数，ffill=上一行，bfill=下一行。")
            else:
                parameter_input.setEnabled(True)
                parameter_input.setPlaceholderText("可选填写内容")
                output_input.setPlaceholderText("可选；为空则覆盖原列或自动命名")
                operation_hint_label.setText("")

        def sync_filter_operation_fields() -> None:
            operation = operation_to_internal(filter_operation_combo.currentText())
            if operation == "范围筛选":
                filter_parameter_input.setEnabled(True)
                filter_parameter_input.setPlaceholderText("下限,上限，例如 10,100")
                filter_hint_label.setText("保留当前列位于指定范围内的行。")
            elif operation == "条件过滤":
                filter_parameter_input.setEnabled(True)
                filter_parameter_input.setPlaceholderText("例如 >=0、<5、==OK、contains pass")
                filter_hint_label.setText("保留符合条件的行。文本包含使用 contains，例如 contains pass。")
            elif operation == "删除缺失行":
                filter_parameter_input.clear()
                filter_parameter_input.setEnabled(False)
                filter_parameter_input.setPlaceholderText("无需填写")
                filter_hint_label.setText("删除当前列为空的行。")
            else:
                filter_parameter_input.setEnabled(True)
                filter_parameter_input.setPlaceholderText("可选条件")
                filter_hint_label.setText("")

        def apply_quick_rule() -> None:
            try:
                parsed = parse_quick_rule(quick_input.text(), columns)
            except QuickRuleParseError as exc:
                QMessageBox.information(dialog, "无法解析", str(exc))
                return

            if parsed.formula_rule:
                rule_type_combo.setCurrentText(RULE_TYPE_FORMULA)
                formula_output_input.setText(parsed.formula_rule.output)
                formula_expression_input.setPlainText(parsed.formula_rule.expression)
                return

            if not parsed.column_rule:
                return

            rule = parsed.column_rule
            if operation_to_display(rule.operation) in COLUMN_TRANSFORM_OPERATIONS:
                rule_type_combo.setCurrentText(RULE_TYPE_QUICK)
                column_combo.setCurrentText(rule.column)
                operation_combo.setCurrentText(operation_to_display(rule.operation))
                parameter_input.setText(rule.parameter)
                output_input.setText(rule.output)
            else:
                rule_type_combo.setCurrentText(RULE_TYPE_FILTER)
                filter_column_combo.setCurrentText(rule.column)
                filter_operation_combo.setCurrentText(operation_to_display(rule.operation))
                filter_parameter_input.setText(rule.parameter)

        operation_combo.currentTextChanged.connect(lambda _: sync_column_operation_fields())
        filter_operation_combo.currentTextChanged.connect(lambda _: sync_filter_operation_fields())
        sync_column_operation_fields()
        sync_filter_operation_fields()
        quick_input.returnPressed.connect(apply_quick_rule)
        parse_button.clicked.connect(apply_quick_rule)
        help_button.clicked.connect(lambda: QMessageBox.information(dialog, "快捷输入常用写法", QUICK_RULE_HELP))
        cancel_button.clicked.connect(dialog.reject)
        submit_button.clicked.connect(submit)
        dialog.exec()

    def add_column_rule(self) -> None:
        column = self.rule_column_combo.currentText()
        operation = self.rule_operation_combo.currentText()
        if not column:
            QMessageBox.information(self, "缺少列", "请先读取数据并选择列")
            return
        rule = ColumnRule(
            column=column,
            operation=operation_to_internal(operation),
            parameter=self.rule_parameter_input.text().strip(),
            output=self.rule_output_input.text().strip(),
        )
        self._append_processing_step(ProcessingStep(kind="column", rule=rule))
        self._refresh_rule_lists()
        self._reprocess_current()

    def add_filter_rule(self) -> None:
        column = self.filter_column_combo.currentText()
        operation = self.filter_operation_combo.currentText()
        if not column:
            QMessageBox.information(self, "缺少列", "请先读取数据并选择列")
            return
        rule = ColumnRule(
            column=column,
            operation=operation_to_internal(operation),
            parameter=self.filter_parameter_input.text().strip(),
            output="",
        )
        self._append_processing_step(ProcessingStep(kind="column", rule=rule))
        self._refresh_rule_lists()
        self._reprocess_current()

    def remove_processing_rule(self) -> None:
        item = self.processing_rule_list.currentItem()
        if item is None:
            return
        payload = item.data(Qt.UserRole)
        if payload is None:
            return

        index = int(payload)
        if 0 <= index < len(self.processing_steps):
            steps = list(self.processing_steps)
            steps.pop(index)
            self._set_processing_steps(steps)
        self._refresh_rule_lists()
        self._reprocess_current()

    def remove_column_rule(self) -> None:
        self.remove_processing_rule()

    def insert_formula_column(self) -> None:
        column = self.formula_column_combo.currentText()
        if not column:
            return
        cursor = self.formula_expression_input.textCursor()
        cursor.insertText(f"{{{column}}}")
        self.formula_expression_input.setTextCursor(cursor)

    def add_formula_rule(self) -> None:
        output = self.formula_output_input.text().strip()
        expression = self.formula_expression_input.toPlainText().strip()
        if not output or not expression:
            QMessageBox.information(self, "公式不完整", "请填写输出列名和公式")
            return
        self._append_processing_step(
            ProcessingStep(kind="formula", rule=FormulaRule(output=output, expression=expression))
        )
        self.formula_output_input.clear()
        self.formula_expression_input.clear()
        self._refresh_rule_lists()
        self._reprocess_current()

    def remove_formula_rule(self) -> None:
        self.remove_processing_rule()

    def _refresh_rule_lists(self) -> None:
        if not hasattr(self, "processing_rule_list"):
            return

        rule_count = len(self.processing_steps)
        if hasattr(self, "processing_count_label"):
            self.processing_count_label.setText(f"已添加 {rule_count} 条规则")

        self.processing_rule_list.clear()
        for index, step in enumerate(self.processing_steps):
            if step.kind == "column" and isinstance(step.rule, ColumnRule):
                rule = step.rule
                parameter = f"，填写={rule.parameter}" if rule.parameter else ""
                output = f"，输出={rule.output}" if rule.output else ""
                operation = operation_to_display(rule.operation)
                prefix = "筛选/保留" if operation in ROW_FILTER_OPERATIONS else "常用处理"
                item = QListWidgetItem(f"{index + 1}. {prefix}：{rule.column} -> {operation}{parameter}{output}")
            elif step.kind == "formula" and isinstance(step.rule, FormulaRule):
                rule = step.rule
                item = QListWidgetItem(f"{index + 1}. 用公式生成新列：{rule.output} = {rule.expression}")
            else:
                item = QListWidgetItem(f"{index + 1}. 未知规则：{step.kind}")
            item.setData(Qt.UserRole, index)
            self.processing_rule_list.addItem(item)

        if not self.processing_steps:
            item = QListWidgetItem("暂无数据处理规则。需要时先选择规则类型，再点击“添加规则”。")
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            self.processing_rule_list.addItem(item)
        self._sync_processing_rule_actions()

    def _sync_processing_rule_actions(self) -> None:
        if not hasattr(self, "remove_processing_button") or not hasattr(self, "processing_rule_list"):
            return
        item = self.processing_rule_list.currentItem()
        payload = item.data(Qt.UserRole) if item is not None else None
        self.remove_processing_button.setEnabled(item is not None and payload is not None)

    def _reprocess_current(self) -> None:
        if self.raw_df.empty:
            return
        try:
            self.processed_df = apply_pipeline(self.raw_df, steps=self.processing_steps)
            self._refresh_preview_table()
            self._update_column_controls(list(self.processed_df.columns))
            self.log("当前数据已按规则重新处理")
        except ProcessingError as exc:
            self.log(str(exc))
            QMessageBox.warning(self, "处理失败", str(exc))

    def _update_column_controls(self, columns: list[str]) -> None:
        controls = [self.x_combo]
        for name in ("rule_column_combo", "filter_column_combo", "formula_column_combo"):
            combo = getattr(self, name, None)
            if combo is not None:
                controls.append(combo)
        for combo in controls:
            current = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(columns)
            if current in columns:
                combo.setCurrentText(current)
            elif combo is self.x_combo and "时间" in columns:
                combo.setCurrentText("时间")
            combo.blockSignals(False)

        selected_y = set(self._selected_y_columns())
        self.y_list.clear()
        if not columns:
            item = QListWidgetItem("请先添加并选中数据文件")
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            self.y_list.addItem(item)
            return

        for column in columns:
            item = QListWidgetItem(column)
            if column in selected_y:
                item.setSelected(True)
            self.y_list.addItem(item)

        if self._apply_pending_plot_selection():
            return

        if not any(column in selected_y for column in columns):
            preferred = ["电压", "电流", "功率", "温度", "频率"]
            x_column = self.x_combo.currentText()
            selected_count = 0
            for row in range(self.y_list.count()):
                item = self.y_list.item(row)
                if item.text() in preferred and item.text() != x_column:
                    item.setSelected(True)
                    selected_count += 1
            if selected_count == 0 and len(columns) >= 2:
                self.y_list.item(1).setSelected(True)

    def _apply_pending_plot_selection(self) -> bool:
        if not self.pending_plot_selection:
            return False

        columns = [self.y_list.item(row).text() for row in range(self.y_list.count())]
        if not columns:
            return False

        x_column = str(self.pending_plot_selection.get("x_column", ""))
        y_columns = [str(value) for value in self.pending_plot_selection.get("y_columns", [])]
        matched = False

        if x_column and x_column in columns:
            self.x_combo.setCurrentText(x_column)
            matched = True

        if y_columns:
            y_set = set(y_columns)
            matched_y = []
            for row in range(self.y_list.count()):
                item = self.y_list.item(row)
                selected = item.text() in y_set
                item.setSelected(selected)
                if selected:
                    matched_y.append(item.text())
            matched = matched or bool(matched_y)
        else:
            matched = matched or bool(x_column)

        x_ready = not x_column or x_column in columns
        y_ready = all(column in columns for column in y_columns)
        if x_ready and y_ready:
            self.pending_plot_selection = None
        return matched

    def _selected_y_columns(self) -> list[str]:
        return [item.text() for item in self.y_list.selectedItems()]

    def _current_chart_name(self, config: PlotConfig) -> str:
        name = self.chart_name_input.text().strip() or config.title.strip()
        if name:
            return name
        if config.x_column and config.y_columns:
            return f"{config.x_column}-{','.join(config.y_columns)}"
        return f"图片{len(self.chart_templates) + 1}"

    def _refresh_chart_list(self, select_row: int = -1) -> None:
        self.chart_list.blockSignals(True)
        self.chart_list.clear()
        for name, config in self.chart_templates:
            y_text = ", ".join(config.y_columns or [])
            self.chart_list.addItem(f"{name}（X={config.x_column or 'Index'}，Y={y_text}）")
        if self.chart_templates and select_row >= 0:
            self.chart_list.setCurrentRow(max(0, min(select_row, len(self.chart_templates) - 1)))
        self.chart_list.blockSignals(False)

    def _chart_configs_for_export(self) -> list[tuple[str, PlotConfig]]:
        if self.chart_templates:
            return [(name, plot_config_from_dict(config.to_dict())) for name, config in self.chart_templates]
        config = self._plot_config()
        name = self._current_chart_name(config)
        return [(name, config)]

    def _aliases_enabled(self) -> bool:
        return hasattr(self, "alias_auto_check") and self.alias_auto_check.isChecked()

    def _plot_config(self) -> PlotConfig:
        return PlotConfig(
            x_column=self.x_combo.currentText(),
            y_columns=self._selected_y_columns(),
            chart_type=self.chart_type_combo.currentText(),
            title=self.title_input.text().strip(),
            xlabel=self.xlabel_input.text().strip(),
            ylabel=self.ylabel_input.text().strip(),
            font_family=self.font_family_combo.currentText().strip() or "Microsoft YaHei",
            font_size=self.label_font_size_spin.value(),
            title_font_size=self.title_font_size_spin.value(),
            label_font_size=self.label_font_size_spin.value(),
            tick_font_size=self.tick_font_size_spin.value(),
            legend_font_size=self.legend_font_size_spin.value(),
            figure_width=self.figure_width_spin.value(),
            figure_height=self.figure_height_spin.value(),
            export_dpi=self.export_dpi_spin.value(),
            export_format=self.export_format_combo.currentText(),
            grid=self.grid_check.isChecked(),
        )

    def preview_plot(self) -> None:
        if self.processed_df.empty:
            QMessageBox.information(self, "没有数据", "请先读取文件")
            return
        try:
            draw_dataframe(self.ax, self.processed_df, self._plot_config())
            self.canvas.draw()
            self.log("图形预览已更新")
        except PlotError as exc:
            self.log(str(exc))
            QMessageBox.warning(self, "绘图失败", str(exc))

    def save_current_plot(self) -> None:
        if self.processed_df.empty:
            QMessageBox.information(self, "没有数据", "请先读取文件")
            return

        config = self._plot_config()
        if not config.y_columns:
            QMessageBox.information(self, "缺少 Y 轴", "请至少选择一个 Y 轴列")
            return

        try:
            export_format = normalize_export_format(config.export_format)
        except PlotError as exc:
            QMessageBox.warning(self, "格式错误", str(exc))
            return

        default_name = f"{safe_filename(self._current_chart_name(config), fallback='plot')}.{export_format}"
        default_path = self.output_dir / default_name
        path, _ = QFileDialog.getSaveFileName(
            self,
            "保存当前图",
            str(default_path),
            "PNG 图片 (*.png);;JPG 图片 (*.jpg);;SVG 矢量图 (*.svg);;PDF 矢量图 (*.pdf);;所有文件 (*)",
        )
        if not path:
            return

        output_path = Path(path)
        if not output_path.suffix:
            output_path = output_path.with_suffix(f".{export_format}")
        try:
            save_plot(self.processed_df, config, output_path)
            self.log(f"当前图已保存: {output_path}")
            self.statusBar().showMessage(f"当前图已保存: {output_path.name}")
        except PlotError as exc:
            self.log(str(exc))
            QMessageBox.warning(self, "保存失败", str(exc))
        except Exception as exc:  # noqa: BLE001
            self.log(f"保存当前图失败: {exc}")
            QMessageBox.warning(self, "保存失败", str(exc))

    def batch_export(self) -> None:
        if not self.files:
            QMessageBox.information(self, "没有文件", "请先添加数据文件")
            return
        if self.batch_thread is not None:
            QMessageBox.information(self, "正在处理", "当前批处理还没有结束")
            return

        charts = self._chart_configs_for_export()
        if any(not config.y_columns for _, config in charts):
            QMessageBox.information(self, "缺少 Y 轴", "请至少选择一个 Y 轴列")
            return

        self.alias_rules = parse_alias_text(self.alias_text.toPlainText())
        self.output_dir.mkdir(parents=True, exist_ok=True)
        sheet_name = self.sheet_combo.currentText()
        if sheet_name == "-":
            sheet_name = None

        self.progress_bar.setRange(0, len(self.files))
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("准备批处理")
        self.result_rows = []
        self._populate_result_table()
        self.cancel_batch_button.setEnabled(True)
        if hasattr(self, "batch_export_button"):
            self.batch_export_button.setEnabled(False)

        self.batch_thread = QThread(self)
        self.batch_worker = BatchWorker(
            files=list(self.files),
            output_dir=self.output_dir,
            sheet_name=sheet_name,
            column_rules=list(self.column_rules),
            formula_rules=list(self.formula_rules),
            processing_steps=list(self.processing_steps),
            charts=charts,
            alias_rules=dict(self.alias_rules),
            use_aliases=self._aliases_enabled(),
        )
        self.batch_worker.moveToThread(self.batch_thread)
        self.batch_thread.started.connect(self.batch_worker.run)
        self.cancel_requested.connect(self.batch_worker.cancel)
        self.batch_worker.progress.connect(self._on_batch_progress)
        self.batch_worker.log.connect(self.log)
        self.batch_worker.finished.connect(self._on_batch_finished)
        self.batch_worker.finished.connect(lambda *_: self.batch_thread.quit())
        self.batch_worker.finished.connect(lambda *_: self.batch_worker.deleteLater())
        self.batch_thread.finished.connect(self._on_batch_thread_finished)
        self.batch_thread.finished.connect(self.batch_thread.deleteLater)
        self.log(f"开始批量处理: {len(self.files)} 个文件，{len(charts)} 张待导出图片")
        self.batch_thread.start()

    def cancel_batch(self) -> None:
        if self.batch_worker is not None:
            self.cancel_requested.emit()
            self.cancel_batch_button.setEnabled(False)
            self.progress_bar.setFormat("正在取消...")

    def _on_batch_progress(self, value: int, total: int, message: str) -> None:
        self.progress_bar.setRange(0, max(total, 1))
        self.progress_bar.setValue(value)
        self.progress_bar.setFormat(message)

    def _on_batch_finished(self, success: int, failed: int, log_path: str, rows: object) -> None:
        self.cancel_batch_button.setEnabled(False)
        if hasattr(self, "batch_export_button"):
            self.batch_export_button.setEnabled(True)
        self.progress_bar.setFormat(f"完成: 成功 {success}，失败 {failed}")
        self._populate_result_table(rows if isinstance(rows, list) else [])
        self.log(f"批量日志已保存: {log_path}")
        QMessageBox.information(self, "批量处理完成", f"成功 {success} 个，失败 {failed} 个\n输出目录: {self.output_dir}")
        self.statusBar().showMessage(f"批量处理完成: 成功 {success}，失败 {failed}")

    def _on_batch_thread_finished(self) -> None:
        self.batch_thread = None
        self.batch_worker = None

    def _populate_result_table(self, rows: list[dict[str, str]] | None = None) -> None:
        if rows is not None:
            self.result_rows = rows

        headers = ["file", "chart", "status", "data_output", "plot_output", "message"]
        visible_rows = self.result_rows
        if hasattr(self, "failed_only_check") and self.failed_only_check.isChecked():
            visible_rows = [row for row in self.result_rows if row.get("status") != "success"]

        self.result_table.setRowCount(len(visible_rows))
        for row_index, row in enumerate(visible_rows):
            for col_index, key in enumerate(headers):
                item = QTableWidgetItem(str(row.get(key, "")))
                if key == "status":
                    item.setText("成功" if row.get(key) == "success" else "失败")
                self.result_table.setItem(row_index, col_index, item)

    def _collect_settings(self) -> dict:
        size = self.size()
        return {
            **self.settings,
            "window_width": size.width(),
            "window_height": size.height(),
            "splitter_sizes": self.main_splitter.sizes(),
            "center_splitter_sizes": self.center_splitter.sizes(),
            "output_dir": str(self.output_dir),
            "template_dir": str(self.template_dir),
            "last_input_dir": str(self.last_input_dir),
            "use_aliases": self._aliases_enabled(),
            "last_image_preset": self.image_preset_combo.currentText(),
        }

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override name
        save_settings(self._collect_settings())
        super().closeEvent(event)

    def save_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "保存处理模板",
            str(Path.cwd() / "data_pilot_template.json"),
            "JSON template (*.json)",
        )
        if not path:
            return
        self._save_template_to_path(Path(path))
        self.log(f"模板已保存: {path}")

    def load_template(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "加载处理模板", str(Path.cwd()), "JSON template (*.json)")
        if not path:
            return
        try:
            self._load_template_from_path(Path(path))
            self.log(f"模板已加载: {path}")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "模板加载失败", str(exc))

    def open_template_manager(self) -> None:
        created = ensure_builtin_templates(self.template_dir)
        if created:
            self.log(f"已准备内置模板: {len(created)} 个")
        dialog = QDialog(self)
        dialog.setWindowTitle("模板管理中心")
        dialog.resize(460, 420)
        layout = QVBoxLayout(dialog)

        template_list = QListWidget()
        layout.addWidget(template_list, 1)

        button_row = QGridLayout()
        save_button = QPushButton("保存当前为模板")
        load_button = QPushButton("加载选中模板")
        load_button.setProperty("variant", "secondary")
        delete_button = QPushButton("删除选中模板")
        delete_button.setProperty("variant", "danger")
        close_button = QPushButton("关闭")
        close_button.setProperty("variant", "secondary")
        button_row.addWidget(save_button, 0, 0)
        button_row.addWidget(load_button, 0, 1)
        button_row.addWidget(delete_button, 1, 0)
        button_row.addWidget(close_button, 1, 1)
        layout.addLayout(button_row)

        def refresh() -> None:
            template_list.clear()
            for path in list_template_paths(self.template_dir):
                item = QListWidgetItem(path.stem)
                item.setToolTip(str(path))
                item.setData(Qt.UserRole, str(path))
                template_list.addItem(item)

        def selected_path() -> Path | None:
            item = template_list.currentItem()
            if item is None:
                return None
            return Path(item.data(Qt.UserRole))

        def save_current() -> None:
            name, ok = QInputDialog.getText(dialog, "保存模板", "模板名称")
            if not ok or not name.strip():
                return
            safe_name = safe_template_name(name)
            path = self.template_dir / f"{safe_name}.json"
            if path.exists():
                reply = QMessageBox.question(dialog, "覆盖模板", f"模板 {path.stem} 已存在，是否覆盖？")
                if reply != QMessageBox.StandardButton.Yes:
                    return
            self._save_template_to_path(path)
            refresh()
            self.log(f"模板已保存到管理中心: {path.name}")

        def load_selected() -> None:
            path = selected_path()
            if path is None:
                return
            self._load_template_from_path(path)
            self.log(f"模板已加载: {path.name}")

        def delete_selected() -> None:
            path = selected_path()
            if path is None:
                return
            reply = QMessageBox.question(dialog, "删除模板", f"确定删除模板 {path.stem} 吗？")
            if reply != QMessageBox.StandardButton.Yes:
                return
            path.unlink(missing_ok=True)
            refresh()
            self.log(f"模板已删除: {path.name}")

        save_button.clicked.connect(save_current)
        load_button.clicked.connect(load_selected)
        delete_button.clicked.connect(delete_selected)
        close_button.clicked.connect(dialog.accept)
        refresh()
        dialog.exec()

    def _template_payload(self) -> dict:
        return {
            "version": 2,
            "processing_steps": [step.to_dict() for step in self.processing_steps],
            "column_rules": [rule.to_dict() for rule in self.column_rules],
            "formula_rules": [rule.to_dict() for rule in self.formula_rules],
            "plot": self._plot_config().to_dict(),
            "plots": [
                {"name": name, "config": config.to_dict()}
                for name, config in self.chart_templates
            ],
            "aliases": self.alias_text.toPlainText() if hasattr(self, "alias_text") else DEFAULT_ALIAS_TEXT,
            "use_aliases": self._aliases_enabled(),
        }

    def _save_template_to_path(self, path: Path) -> None:
        write_template(path, self._template_payload())

    def _load_template_from_path(self, path: Path) -> None:
        data = read_template(path)
        if "processing_steps" in data:
            self._set_processing_steps([processing_step_from_dict(item) for item in data.get("processing_steps", [])])
        else:
            self._set_processing_steps(
                steps_from_legacy_rules(
                    [ColumnRule(**item) for item in data.get("column_rules", [])],
                    [FormulaRule(**item) for item in data.get("formula_rules", [])],
                )
            )
        alias_text = data.get("aliases", DEFAULT_ALIAS_TEXT)
        self.alias_text.setPlainText(alias_text)
        self.alias_rules = parse_alias_text(alias_text)
        self.alias_auto_check.setChecked(bool(data.get("use_aliases", True)))

        self.chart_templates = [
            (item.get("name", f"图片{index + 1}"), plot_config_from_dict(item.get("config", {})))
            for index, item in enumerate(data.get("plots", []))
        ]
        self._refresh_chart_list(select_row=0 if self.chart_templates else -1)
        if self.chart_templates:
            self.apply_selected_chart(0)
        else:
            self._apply_plot_template(data.get("plot", {}))
        self._refresh_rule_lists()
        self._reprocess_current()

    def _apply_plot_template(self, plot: dict) -> None:
        self.chart_type_combo.setCurrentText(plot.get("chart_type", "折线图"))
        self.title_input.setText(plot.get("title", ""))
        self.xlabel_input.setText(plot.get("xlabel", ""))
        self.ylabel_input.setText(plot.get("ylabel", ""))
        base_font_size = int(plot.get("font_size", 11))
        self.font_family_combo.setCurrentText(plot.get("font_family", "Microsoft YaHei"))
        self.title_font_size_spin.setValue(int(plot.get("title_font_size", base_font_size + 2)))
        self.label_font_size_spin.setValue(int(plot.get("label_font_size", base_font_size)))
        self.tick_font_size_spin.setValue(int(plot.get("tick_font_size", max(base_font_size - 1, 8))))
        self.legend_font_size_spin.setValue(int(plot.get("legend_font_size", max(base_font_size - 1, 8))))
        self.figure_width_spin.setValue(float(plot.get("figure_width", 8.0)))
        self.figure_height_spin.setValue(float(plot.get("figure_height", 4.8)))
        self.export_dpi_spin.setValue(int(plot.get("export_dpi", 300)))
        self.export_format_combo.setCurrentText(plot.get("export_format", "png"))
        self.grid_check.setChecked(bool(plot.get("grid", True)))

        self.pending_plot_selection = {
            "x_column": plot.get("x_column", ""),
            "y_columns": list(plot.get("y_columns", []) or []),
        }
        self._apply_pending_plot_selection()

    def log(self, message: str) -> None:
        self.log_box.append(message)


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyleSheet(APP_QSS)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
