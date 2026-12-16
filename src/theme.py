from __future__ import annotations

LIGHT_QSS = """
* {
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}

QMainWindow, QDialog {
    background-color: #F3F3F3;
    color: #1B1B1B;
}

QWidget#CentralRoot {
    background-color: #F3F3F3;
}

/* Menu Bar */
QMenuBar {
    background-color: #F3F3F3;
    color: #1B1B1B;
    border-bottom: 1px solid #E5E5E5;
    padding: 3px 6px;
}
QMenuBar::item {
    background: transparent;
    padding: 5px 10px;
    border-radius: 5px;
}
QMenuBar::item:selected {
    background-color: #E6E6E6;
}
QMenu {
    background-color: #FFFFFF;
    border: 1px solid #DCDCDC;
    border-radius: 8px;
    padding: 5px;
}
QMenu::item {
    padding: 6px 24px 6px 14px;
    border-radius: 5px;
    color: #1B1B1B;
}
QMenu::item:selected {
    background-color: #EDF4FC;
    color: #005A9E;
}
QMenu::separator {
    height: 1px;
    background-color: #EAEAEA;
    margin: 4px 8px;
}

/* Tab Widget */
QTabWidget::pane {
    border: 1px solid #E2E2E2;
    border-radius: 10px;
    background-color: #FFFFFF;
    top: -1px;
}
QTabBar::tab {
    background-color: transparent;
    color: #555555;
    padding: 9px 20px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 500;
}
QTabBar::tab:hover {
    background-color: #EAEAEA;
    color: #1B1B1B;
}
QTabBar::tab:selected {
    background-color: #FFFFFF;
    color: #0067C0;
    border: 1px solid #E2E2E2;
    border-bottom: 2px solid #0067C0;
    font-weight: 600;
}

/* Cards / GroupBoxes */
QGroupBox {
    background-color: #FAFAFA;
    border: 1px solid #E5E5E5;
    border-radius: 8px;
    margin-top: 12px;
    padding: 12px 12px 10px 12px;
    font-weight: 600;
    color: #2B2B2B;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    background-color: #FAFAFA;
}

QFrame#Card {
    background-color: #FAFAFA;
    border: 1px solid #E5E5E5;
    border-radius: 8px;
}

/* Buttons */
QPushButton {
    background-color: #FFFFFF;
    color: #1B1B1B;
    border: 1px solid #D5D5D5;
    border-bottom: 1px solid #C2C2C2;
    border-radius: 6px;
    padding: 6px 14px;
    min-height: 20px;
}
QPushButton:hover {
    background-color: #F6F6F6;
    border-color: #C0C0C0;
}
QPushButton:pressed {
    background-color: #EAEAEA;
}
QPushButton:disabled {
    background-color: #F5F5F5;
    color: #A0A0A0;
    border-color: #E5E5E5;
}

QPushButton#PrimaryButton {
    background-color: #0067C0;
    color: #FFFFFF;
    border: 1px solid #005A9E;
    font-weight: 600;
    padding: 7px 20px;
}
QPushButton#PrimaryButton:hover {
    background-color: #1975C5;
}
QPushButton#PrimaryButton:pressed {
    background-color: #0056A3;
}
QPushButton#PrimaryButton:disabled {
    background-color: #B4D2EC;
    border-color: #B4D2EC;
    color: #FFFFFF;
}

QPushButton#DangerButton {
    background-color: #FFF0F0;
    color: #C42B1C;
    border: 1px solid #F1C4C0;
}
QPushButton#DangerButton:hover {
    background-color: #FDE2E0;
}

/* Inputs */
QLineEdit, QComboBox, QSpinBox, QTimeEdit, QPlainTextEdit, QTextEdit {
    background-color: #FFFFFF;
    color: #1B1B1B;
    border: 1px solid #D0D0D0;
    border-radius: 6px;
    padding: 5px 8px;
    selection-background-color: #0067C0;
    selection-color: #FFFFFF;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTimeEdit:focus, QPlainTextEdit:focus {
    border: 1px solid #0067C0;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    border: none;
    width: 24px;
}
QComboBox::down-arrow {
    width: 0px;
    height: 0px;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid #555555;
    margin-right: 8px;
}
QComboBox::down-arrow:disabled {
    border-top-color: #B0B0B0;
}
QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    border: 1px solid #D0D0D0;
    border-radius: 6px;
    selection-background-color: #EDF4FC;
    selection-color: #005A9E;
}

/* Tables / Lists */
QTableWidget, QListWidget {
    background-color: #FFFFFF;
    alternate-background-color: #F9FBFD;
    color: #1B1B1B;
    border: 1px solid #E0E0E0;
    border-radius: 8px;
    gridline-color: #F0F0F0;
    outline: 0;
}
QTableWidget::item {
    padding: 6px 8px;
}
QTableWidget::item:selected, QListWidget::item:selected {
    background-color: #E3F0FC;
    color: #004578;
}
QHeaderView::section {
    background-color: #F6F6F6;
    color: #444444;
    padding: 7px 8px;
    border: none;
    border-right: 1px solid #E8E8E8;
    border-bottom: 1px solid #E0E0E0;
    font-weight: 600;
}

/* Progress Bar */
QProgressBar {
    background-color: #E6E6E6;
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
}
QProgressBar::chunk {
    background-color: #0067C0;
    border-radius: 4px;
}

/* Log Box */
QPlainTextEdit#LogOutput {
    background-color: #1E1E1E;
    color: #DCDCDC;
    border: 1px solid #D5D5D5;
    border-radius: 6px;
    font-family: "Consolas", "Cascadia Mono", "Microsoft YaHei UI", monospace;
    font-size: 12px;
}

/* Hints / Muted Labels */
QLabel#MutedLabel {
    color: #666666;
    font-size: 12px;
}
QLabel#DropHint {
    color: #0067C0;
    background-color: #F0F7FD;
    border: 1px dashed #9AC4E8;
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 12px;
}

/* Scrollbars */
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #C8C8C8;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #A0A0A0;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: #C8C8C8;
    border-radius: 4px;
    min-width: 24px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

QStatusBar {
    background-color: #EFEFEF;
    border-top: 1px solid #E0E0E0;
    color: #444444;
}
"""

DARK_QSS = """
* {
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}

QMainWindow, QDialog {
    background-color: #1E1E1E;
    color: #F0F0F0;
}

QWidget#CentralRoot {
    background-color: #1E1E1E;
}

/* Menu Bar */
QMenuBar {
    background-color: #1E1E1E;
    color: #F0F0F0;
    border-bottom: 1px solid #323232;
    padding: 3px 6px;
}
QMenuBar::item {
    background: transparent;
    padding: 5px 10px;
    border-radius: 5px;
}
QMenuBar::item:selected {
    background-color: #323232;
}
QMenu {
    background-color: #2B2B2B;
    border: 1px solid #3E3E3E;
    border-radius: 8px;
    padding: 5px;
}
QMenu::item {
    padding: 6px 24px 6px 14px;
    border-radius: 5px;
    color: #F0F0F0;
}
QMenu::item:selected {
    background-color: #36495D;
    color: #7CC8FF;
}
QMenu::separator {
    height: 1px;
    background-color: #3E3E3E;
    margin: 4px 8px;
}

/* Tab Widget */
QTabWidget::pane {
    border: 1px solid #333333;
    border-radius: 10px;
    background-color: #252526;
    top: -1px;
}
QTabBar::tab {
    background-color: transparent;
    color: #A8A8A8;
    padding: 9px 20px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 500;
}
QTabBar::tab:hover {
    background-color: #2E2E2E;
    color: #FFFFFF;
}
QTabBar::tab:selected {
    background-color: #252526;
    color: #60CDFF;
    border: 1px solid #333333;
    border-bottom: 2px solid #60CDFF;
    font-weight: 600;
}

/* Cards / GroupBoxes */
QGroupBox {
    background-color: #2B2B2C;
    border: 1px solid #3A3A3A;
    border-radius: 8px;
    margin-top: 12px;
    padding: 12px 12px 10px 12px;
    font-weight: 600;
    color: #E8E8E8;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    background-color: #2B2B2C;
}

QFrame#Card {
    background-color: #2B2B2C;
    border: 1px solid #3A3A3A;
    border-radius: 8px;
}

/* Buttons */
QPushButton {
    background-color: #323233;
    color: #F0F0F0;
    border: 1px solid #454545;
    border-radius: 6px;
    padding: 6px 14px;
    min-height: 20px;
}
QPushButton:hover {
    background-color: #3D3D3F;
    border-color: #565656;
}
QPushButton:pressed {
    background-color: #2A2A2C;
}
QPushButton:disabled {
    background-color: #2A2A2A;
    color: #6E6E6E;
    border-color: #363636;
}

QPushButton#PrimaryButton {
    background-color: #0078D4;
    color: #FFFFFF;
    border: 1px solid #1A86D9;
    font-weight: 600;
    padding: 7px 20px;
}
QPushButton#PrimaryButton:hover {
    background-color: #1986DC;
}
QPushButton#PrimaryButton:pressed {
    background-color: #0066B8;
}
QPushButton#PrimaryButton:disabled {
    background-color: #2D4A61;
    border-color: #2D4A61;
    color: #889EB0;
}

QPushButton#DangerButton {
    background-color: #442726;
    color: #FF99A4;
    border: 1px solid #6E3A38;
}
QPushButton#DangerButton:hover {
    background-color: #54302E;
}

/* Inputs */
QLineEdit, QComboBox, QSpinBox, QTimeEdit, QPlainTextEdit, QTextEdit {
    background-color: #2D2D30;
    color: #F0F0F0;
    border: 1px solid #46464A;
    border-radius: 6px;
    padding: 5px 8px;
    selection-background-color: #0078D4;
    selection-color: #FFFFFF;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTimeEdit:focus, QPlainTextEdit:focus {
    border: 1px solid #60CDFF;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    border: none;
    width: 24px;
}
QComboBox::down-arrow {
    width: 0px;
    height: 0px;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid #CCCCCC;
    margin-right: 8px;
}
QComboBox::down-arrow:disabled {
    border-top-color: #666666;
}
QComboBox QAbstractItemView {
    background-color: #2D2D30;
    color: #F0F0F0;
    border: 1px solid #46464A;
    border-radius: 6px;
    selection-background-color: #36495D;
    selection-color: #60CDFF;
}

/* Tables / Lists */
QTableWidget, QListWidget {
    background-color: #232324;
    alternate-background-color: #28282A;
    color: #ECECEC;
    border: 1px solid #3A3A3A;
    border-radius: 8px;
    gridline-color: #323234;
    outline: 0;
}
QTableWidget::item {
    padding: 6px 8px;
}
QTableWidget::item:selected, QListWidget::item:selected {
    background-color: #264F78;
    color: #FFFFFF;
}
QHeaderView::section {
    background-color: #2D2D30;
    color: #CCCCCC;
    padding: 7px 8px;
    border: none;
    border-right: 1px solid #3A3A3A;
    border-bottom: 1px solid #3A3A3A;
    font-weight: 600;
}

/* Progress Bar */
QProgressBar {
    background-color: #3A3A3A;
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
}
QProgressBar::chunk {
    background-color: #60CDFF;
    border-radius: 4px;
}

/* Log Box */
QPlainTextEdit#LogOutput {
    background-color: #161616;
    color: #D4D4D4;
    border: 1px solid #3A3A3A;
    border-radius: 6px;
    font-family: "Consolas", "Cascadia Mono", "Microsoft YaHei UI", monospace;
    font-size: 12px;
}

/* Hints / Muted Labels */
QLabel#MutedLabel {
    color: #A0A0A0;
    font-size: 12px;
}
QLabel#DropHint {
    color: #60CDFF;
    background-color: #1E2E3D;
    border: 1px dashed #3A6B94;
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 12px;
}

QCheckBox, QRadioButton {
    color: #ECECEC;
    spacing: 6px;
}

/* Scrollbars */
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #555555;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #707070;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: #555555;
    border-radius: 4px;
    min-width: 24px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

QStatusBar {
    background-color: #252526;
    border-top: 1px solid #333333;
    color: #CCCCCC;
}
"""


def get_stylesheet(theme: str) -> str:
    return DARK_QSS if theme == "dark" else LIGHT_QSS
