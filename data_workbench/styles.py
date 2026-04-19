from pathlib import Path


ASSET_DIR = Path(__file__).resolve().parent / "assets"
CHEVRON_DOWN = (ASSET_DIR / "chevron_down.svg").as_posix()
CHEVRON_UP = (ASSET_DIR / "chevron_up.svg").as_posix()
CHEVRON_DOWN_SMALL = (ASSET_DIR / "chevron_down_small.svg").as_posix()
CHECK = (ASSET_DIR / "check.svg").as_posix()


APP_QSS = """
* {
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}

QMainWindow, QWidget#Root {
    background: #F5F7FA;
    color: #111827;
}

QFrame#Panel, QGroupBox {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
}

QGroupBox {
    margin-top: 14px;
    padding: 14px 10px 10px 10px;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 4px;
    color: #111827;
}

QLabel#Title {
    font-size: 22px;
    font-weight: 700;
    color: #111827;
}

QLabel#Subtitle {
    color: #6B7280;
}

QLabel#SectionTitle {
    font-size: 15px;
    font-weight: 700;
    color: #111827;
}

QLabel#PreviewSummary {
    background: #F8FAFC;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
    padding: 8px 10px;
    color: #4B5563;
}

QPushButton {
    background: #007AFF;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
    min-height: 18px;
}

QPushButton:hover {
    background: #0A84FF;
}

QPushButton:pressed {
    background: #0066D6;
}

QPushButton[variant="secondary"] {
    background: #F1F5F9;
    color: #111827;
    border: 1px solid #D8DEE8;
}

QPushButton[variant="secondary"]:hover {
    background: #E8EEF6;
}

QPushButton[variant="danger"] {
    background: #FF3B30;
    color: #FFFFFF;
}

QPushButton[variant="success"] {
    background: #34C759;
    color: #FFFFFF;
}

QPushButton[variant="success"]:hover {
    background: #2DBF55;
}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit {
    background: #FBFCFE;
    border: 1px solid #D5DBE5;
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: #CFE8FF;
    min-height: 18px;
    color: #111827;
}

QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QTextEdit:hover, QPlainTextEdit:hover {
    border: 1px solid #B8C2D1;
    background: #FFFFFF;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1px solid #007AFF;
    background: #FFFFFF;
}

QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    background: #F3F4F6;
    color: #9CA3AF;
    border: 1px solid #E5E7EB;
}

QComboBox {
    padding-right: 38px;
}

QComboBox::drop-down {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 34px;
    border: none;
    border-left: 1px solid transparent;
    border-top-right-radius: 8px;
    border-bottom-right-radius: 8px;
    background: transparent;
}

QComboBox::drop-down:hover {
    background: #EEF6FF;
    border-left: 1px solid #D9E8FF;
}

QComboBox::down-arrow {
    image: url("{CHEVRON_DOWN}");
    width: 16px;
    height: 16px;
}

QComboBox:on {
    border: 1px solid #007AFF;
    background: #FFFFFF;
}

QComboBox QAbstractItemView {
    background: #FFFFFF;
    border: 1px solid #D5DBE5;
    border-radius: 8px;
    padding: 6px;
    outline: 0;
    selection-background-color: #E8F3FF;
    selection-color: #111827;
}

QComboBox QAbstractItemView::item {
    min-height: 28px;
    padding: 6px 10px;
    border-radius: 6px;
}

QComboBox QAbstractItemView::item:hover {
    background: #F1F7FF;
}

QSpinBox, QDoubleSpinBox {
    padding-right: 32px;
}

QSpinBox::up-button, QDoubleSpinBox::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 28px;
    border: none;
    border-top-right-radius: 8px;
    background: #F6F8FB;
}

QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 28px;
    border: none;
    border-bottom-right-radius: 8px;
    background: #F6F8FB;
}

QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {
    background: #EAF3FF;
}

QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url("{CHEVRON_UP}");
    width: 12px;
    height: 12px;
}

QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url("{CHEVRON_DOWN_SMALL}");
    width: 12px;
    height: 12px;
}

QListWidget, QTableView {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
    selection-background-color: #DFF3E6;
    selection-color: #111827;
    alternate-background-color: #F9FAFB;
}

QListWidget#YAxisList {
    background: #FBFCFE;
    border: 1px solid #D5DBE5;
    border-radius: 8px;
    padding: 6px;
    outline: 0;
    selection-background-color: #DCEEFF;
    selection-color: #0F172A;
}

QListWidget#YAxisList:focus {
    border: 1px solid #007AFF;
    background: #FFFFFF;
}

QListWidget#YAxisList::item {
    min-height: 26px;
    padding: 5px 8px;
    border-radius: 6px;
    border-left: 3px solid transparent;
}

QListWidget#YAxisList::item:hover {
    background: #F1F7FF;
}

QListWidget#YAxisList::item:selected {
    background: #DCEEFF;
    color: #0F172A;
    border-left: 3px solid #007AFF;
}

QListWidget#SideNav {
    background: transparent;
    border: none;
    outline: 0;
    padding: 6px;
}

QListWidget#SideNav:focus {
    background: transparent;
    border: none;
    outline: 0;
}

QListWidget#SideNav::item {
    min-height: 34px;
    padding: 6px;
    border-radius: 8px;
    border: none;
    color: #374151;
}

QListWidget#SideNav::item:hover {
    background: #EEF6FF;
}

QListWidget#SideNav::item:selected {
    background: #007AFF;
    color: #FFFFFF;
    border: none;
    outline: 0;
}

QListWidget#SideNav::item:selected:active,
QListWidget#SideNav::item:selected:!active {
    background: #007AFF;
    color: #FFFFFF;
    border: none;
    outline: 0;
}

QListWidget#SideNav::item:focus {
    border: none;
    outline: 0;
}

QHeaderView::section {
    background: #F3F4F6;
    color: #374151;
    border: none;
    border-right: 1px solid #E5E7EB;
    border-bottom: 1px solid #E5E7EB;
    padding: 7px;
    font-weight: 600;
}

QTabWidget::pane {
    border: 1px solid #E5E7EB;
    border-radius: 8px;
    background: #FFFFFF;
}

QTabBar::tab {
    background: #F1F5F9;
    border: 1px solid #D8DEE8;
    padding: 8px 16px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
}

QTabBar::tab:selected {
    background: #FFFFFF;
    color: #007AFF;
}

QCheckBox {
    spacing: 8px;
}

QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #C7D0DD;
    background: #FFFFFF;
}

QCheckBox::indicator:hover {
    border: 1px solid #007AFF;
}

QCheckBox::indicator:checked {
    background: #0A7D8C;
    border: 1px solid #0A7D8C;
    image: url("{CHECK}");
}

QSplitter::handle {
    background: #E5E7EB;
}

QStatusBar {
    background: #FFFFFF;
    color: #4B5563;
}
"""

APP_QSS = (
    APP_QSS.replace("{CHEVRON_DOWN}", CHEVRON_DOWN)
    .replace("{CHEVRON_UP}", CHEVRON_UP)
    .replace("{CHEVRON_DOWN_SMALL}", CHEVRON_DOWN_SMALL)
    .replace("{CHECK}", CHECK)
)
