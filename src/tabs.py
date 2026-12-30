from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QEvent, Qt, QTime, Signal
from PySide6.QtGui import QAction, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from .constants import (
    DEMUX_FILE_FILTER,
    JOIN_FILE_FILTER,
    LANG_CODE_TO_LABEL,
    LANGUAGES,
    MKV_EXTENSIONS,
    MUX_FILE_FILTER,
    OUTPUT_FILE_FILTER,
    OUTPUT_FILE_FILTER_MKV,
    OUTPUT_FILE_FILTER_MP4,
    PAR_PRESETS,
    PRESET_FPS,
    QUEUE_FILE_FILTER,
    SPLIT_FILE_FILTER,
    get_ffmpeg_path,
)
from .mediainfo_wrapper import MediaInfoBridge, MediaTrack
from .mp4box_engine import (
    QueueJob,
    build_demux_commands,
    build_join_command,
    build_mp4_hardsub_command,
    build_mux_command,
    build_split_command,
    is_mkv_file,
)
from .settings import AppSettings


def open_in_explorer(path_str: str) -> None:
    if not path_str:
        return
    p = Path(path_str)
    if p.exists():
        if p.is_file():
            subprocess.Popen(["explorer", "/select,", str(p)])
        else:
            subprocess.Popen(["explorer", str(p)])
    elif p.parent.exists():
        subprocess.Popen(["explorer", str(p.parent)])


def format_size(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0 B"
    for unit in ("B", "KB", "MB", "GB"):
        if num_bytes < 1024:
            return f"{num_bytes:.2f} {unit}" if unit != "B" else f"{num_bytes} B"
        num_bytes /= 1024.0
    return f"{num_bytes:.2f} TB"


class ClickPopupComboBox(QComboBox):
    """Editable combo box that opens its dropdown menu whenever the user clicks inside it."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setEditable(True)
        if self.lineEdit() is not None:
            self.lineEdit().installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.lineEdit() and event.type() == QEvent.Type.MouseButtonPress:
            if self.isEnabled():
                self.showPopup()
        return super().eventFilter(obj, event)


class DropAwareWidget(QWidget):
    """Base widget supporting drag-and-drop of local files anywhere on the tab."""

    files_dropped = Signal(list)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        urls = event.mimeData().urls()
        paths = [u.toLocalFile() for u in urls if u.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()


# =============================================================================
# 1. MUX TAB
# =============================================================================
class MuxTab(DropAwareWidget):
    run_job_requested = Signal(object)  # QueueJob
    enqueue_job_requested = Signal(object)  # QueueJob
    preview_cmd_requested = Signal(object)  # QueueJob

    def __init__(self, settings: AppSettings, get_last_dir: Callable[[], str], set_last_dir: Callable[[str], None], parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.get_last_dir = get_last_dir
        self.set_last_dir = set_last_dir
        self.tracks: list[MediaTrack] = []
        self._syncing_props = False

        self._build_ui()
        self.files_dropped.connect(self.add_files)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # Top toolbar + drag hint
        top_bar = QHBoxLayout()
        btn_add = QPushButton("＋ 添加轨道 / 文件")
        btn_add.setObjectName("PrimaryButton")
        btn_add.clicked.connect(self._on_add_clicked)

        btn_up = QPushButton("↑ 上移")
        btn_up.clicked.connect(lambda: self._move_selected(-1))
        btn_down = QPushButton("↓ 下移")
        btn_down.clicked.connect(lambda: self._move_selected(1))
        btn_remove = QPushButton("移除选中")
        btn_remove.clicked.connect(self._remove_selected)
        btn_clear = QPushButton("清空")
        btn_clear.clicked.connect(self._clear_all)

        top_bar.addWidget(btn_add)
        top_bar.addWidget(btn_up)
        top_bar.addWidget(btn_down)
        top_bar.addWidget(btn_remove)
        top_bar.addWidget(btn_clear)

        hint = QLabel("💡 支持拖拽 MP4/MKV、音视频、字幕与章节")
        hint.setObjectName("MutedLabel")
        hint.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        top_bar.addWidget(hint, 1)
        root.addLayout(top_bar)

        # Track table
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["类型", "文件名", "轨道信息 (MediaInfo)", "延迟 (ms)", "语言", "PAR", "标题"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)

        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(1, 200)
        self.table.setColumnWidth(6, 120)
        root.addWidget(self.table, 1)

        # Selected track quick property editor card
        prop_group = QGroupBox("选中轨道属性设置 (Track Properties)")
        pg = QGridLayout(prop_group)
        pg.setHorizontalSpacing(12)
        pg.setVerticalSpacing(8)

        # FPS (for video)
        pg.addWidget(QLabel("帧率 (FPS)："), 0, 0)
        self.cmb_fps = ClickPopupComboBox()
        self.cmb_fps.addItems(PRESET_FPS)
        self.cmb_fps.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_fps.setMinimumContentsLength(10)
        self.cmb_fps.setMinimumWidth(135)
        pg.addWidget(self.cmb_fps, 0, 1)

        # Language
        pg.addWidget(QLabel("语言："), 0, 2)
        self.cmb_lang = QComboBox()
        for code, label in LANGUAGES:
            self.cmb_lang.addItem(label, code)
        self.cmb_lang.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_lang.setMinimumContentsLength(8)
        self.cmb_lang.setMinimumWidth(125)
        self.cmb_lang.currentIndexChanged.connect(self._apply_track_props)
        pg.addWidget(self.cmb_lang, 0, 3)

        # PAR
        pg.addWidget(QLabel("宽高比 (PAR)："), 0, 4)
        self.cmb_par = ClickPopupComboBox()
        for val, label in PAR_PRESETS:
            self.cmb_par.addItem(label, val)
        self.cmb_par.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_par.setMinimumContentsLength(10)
        self.cmb_par.setMinimumWidth(140)
        self.cmb_par.currentIndexChanged.connect(self._apply_track_props)
        self.cmb_par.editTextChanged.connect(self._apply_track_props)
        pg.addWidget(self.cmb_par, 0, 5)

        # Delay
        pg.addWidget(QLabel("延迟 (ms)："), 1, 0)
        delay_box = QHBoxLayout()
        self.spn_delay = QSpinBox()
        self.spn_delay.setRange(-30000, 30000)
        self.spn_delay.setSingleStep(50)
        self.spn_delay.setSuffix(" ms")
        self.sld_delay = QSlider(Qt.Orientation.Horizontal)
        self.sld_delay.setRange(-5000, 5000)
        self.sld_delay.setSingleStep(50)
        self.spn_delay.valueChanged.connect(self._on_delay_spin_changed)
        self.sld_delay.valueChanged.connect(self._on_delay_slider_changed)
        delay_box.addWidget(self.spn_delay)
        delay_box.addWidget(self.sld_delay, 1)
        pg.addLayout(delay_box, 1, 1, 1, 3)

        # Title
        pg.addWidget(QLabel("轨道名称："), 1, 4)
        self.txt_title = QLineEdit()
        self.txt_title.setPlaceholderText("留空使用默认名称")
        self.txt_title.textChanged.connect(self._apply_track_props)
        pg.addWidget(self.txt_title, 1, 5)

        self.prop_group = prop_group
        self._set_prop_enabled(False)
        root.addWidget(prop_group)

        # Output format selector + output file row
        fmt_row = QHBoxLayout()
        fmt_row.addWidget(QLabel("输出封装格式："))
        self.mux_fmt_group = QButtonGroup(self)
        self.rdo_mux_mp4 = QRadioButton("MP4 容器 (.mp4 · MP4Box)")
        self.rdo_mux_mkv = QRadioButton("MKV 容器 (.mkv · MKVToolNix)")
        self.rdo_mux_mp4.setChecked(True)
        self.mux_fmt_group.addButton(self.rdo_mux_mp4)
        self.mux_fmt_group.addButton(self.rdo_mux_mkv)
        self.rdo_mux_mp4.toggled.connect(self._on_output_format_changed)
        self.rdo_mux_mkv.toggled.connect(self._on_output_format_changed)

        self.lbl_mp4_sub_mode = QLabel("字幕方式：")
        self.cmb_mp4_sub_mode = QComboBox()
        self.cmb_mp4_sub_mode.addItem("硬字幕 (ASS 烧录 · 原分辨率)", "hard")
        self.cmb_mp4_sub_mode.addItem("软字幕 (纯文本无损 · 备用)", "soft")
        self.cmb_mp4_sub_mode.setToolTip(
            "硬字幕（默认）：有字幕轨时调用 FFmpeg 将 ASS 特效完整烧录进画面，保持原分辨率、原帧率与无损音频；无字幕轨时自动无损封装。\n"
            "软字幕（备用）：无损封装不重编码，将 ASS 转为 MP4 纯文本软字幕轨道（不保留 ASS 样式规则）。"
        )
        self.cmb_mp4_sub_mode.currentIndexChanged.connect(self._on_output_format_changed)

        self.lbl_mux_engine_hint = QLabel("")
        self.lbl_mux_engine_hint.setObjectName("MutedLabel")
        self.lbl_mux_engine_hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        fmt_row.addWidget(self.rdo_mux_mp4)
        fmt_row.addSpacing(10)
        fmt_row.addWidget(self.rdo_mux_mkv)
        fmt_row.addSpacing(14)
        fmt_row.addWidget(self.lbl_mp4_sub_mode)
        fmt_row.addWidget(self.cmb_mp4_sub_mode)
        fmt_row.addSpacing(12)
        fmt_row.addWidget(self.lbl_mux_engine_hint, 1)
        root.addLayout(fmt_row)

        out_row = QHBoxLayout()
        out_row.addWidget(QLabel("输出文件："))
        self.txt_output = QLineEdit()
        self.txt_output.setPlaceholderText("选择或自动生成输出 .mp4 / .mkv 文件路径...")
        btn_browse_out = QPushButton("另存为...")
        btn_browse_out.clicked.connect(self._browse_output)
        btn_open_out = QPushButton("打开目录")
        btn_open_out.clicked.connect(lambda: open_in_explorer(self.txt_output.text().strip()))
        out_row.addWidget(self.txt_output, 1)
        out_row.addWidget(btn_browse_out)
        out_row.addWidget(btn_open_out)
        root.addLayout(out_row)
        self._on_output_format_changed()

        # Action bar
        act_row = QHBoxLayout()
        btn_cmd = QPushButton("查看 / 编辑命令行")
        btn_cmd.clicked.connect(self._on_preview_cmd)
        btn_queue = QPushButton("加入任务队列 (Add To Queue)")
        btn_queue.clicked.connect(self._on_enqueue)
        btn_run = QPushButton("▶ 开始混流 (Mux)")
        btn_run.setObjectName("PrimaryButton")
        btn_run.clicked.connect(self._on_run)

        act_row.addWidget(btn_cmd)
        act_row.addStretch()
        act_row.addWidget(btn_queue)
        act_row.addWidget(btn_run)
        root.addLayout(act_row)

    def _set_prop_enabled(self, enabled: bool) -> None:
        self.cmb_lang.setEnabled(enabled)
        self.cmb_par.setEnabled(enabled)
        self.spn_delay.setEnabled(enabled)
        self.sld_delay.setEnabled(enabled)
        self.txt_title.setEnabled(enabled)

    def _on_add_clicked(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "添加混流轨道文件", self.get_last_dir(), MUX_FILE_FILTER)
        if files:
            self.set_last_dir(str(Path(files[0]).parent))
            self.add_files(files)

    def add_files(self, paths: list[str]) -> None:
        mi = MediaInfoBridge.instance()
        added_any = False
        has_video = any(t.kind == "video" for t in self.tracks)

        for path_str in paths:
            info = mi.analyze(path_str)
            if info.error:
                QMessageBox.warning(self, "无法解析文件", f"{Path(path_str).name}\n\n{info.error}")
                continue
            if not info.tracks:
                QMessageBox.warning(self, "未识别轨道", f"{Path(path_str).name}\n\n文件中未检测到已知的视频、音频、字幕或章节流。")
                continue

            for track in info.tracks:
                if track.kind == "video":
                    if has_video:
                        QMessageBox.information(
                            self,
                            "提示",
                            "混流模式仅支持单个视频轨道。\n如需拼接多个视频，请切换到“合并 (Join)”标签页。",
                        )
                        continue
                    has_video = True
                    # If raw video stream has no FPS, first try filename tag (e.g. _30fps), then sibling container (e.g. 604.mp4)
                    if not track.fps:
                        tag_fps = self._infer_fps_from_filename(path_str)
                        if tag_fps:
                            track.fps = tag_fps
                            self.cmb_fps.setCurrentText(tag_fps)
                            self.cmb_fps.setToolTip(f"已从文件名自动识别帧率：{tag_fps} fps")
                        else:
                            inferred_fps, ref_name = self._infer_fps_from_sibling(path_str, mi)
                            if inferred_fps:
                                track.fps = inferred_fps
                                self.cmb_fps.setCurrentText(inferred_fps)
                                self.cmb_fps.setToolTip(f"已从同目录原文件 {ref_name} 自动识别帧率：{inferred_fps} fps")
                    else:
                        self.cmb_fps.setCurrentText(track.fps)
                self.tracks.append(track)
                added_any = True

            if not self.txt_output.text().strip():
                p = Path(path_str)
                ext = ".mkv" if self.rdo_mux_mkv.isChecked() else ".mp4"
                self.txt_output.setText(str(p.with_name(f"{p.stem}-muxed{ext}")))

        if added_any:
            self._refresh_table()
            if self.table.rowCount() > 0 and self.table.currentRow() < 0:
                self.table.selectRow(0)

    def _refresh_table(self) -> None:
        cur = self.table.currentRow()
        self.table.setRowCount(len(self.tracks))
        for r, t in enumerate(self.tracks):
            self.table.setItem(r, 0, QTableWidgetItem(t.kind_label))
            name_item = QTableWidgetItem(Path(t.file_path).name)
            name_item.setToolTip(t.file_path)
            self.table.setItem(r, 1, name_item)
            self.table.setItem(r, 2, QTableWidgetItem(t.summary))
            self.table.setItem(r, 3, QTableWidgetItem(f"{t.delay_ms}"))
            lang_lbl = LANG_CODE_TO_LABEL.get(t.lang_code, t.lang_code or "默认")
            self.table.setItem(r, 4, QTableWidgetItem(lang_lbl))
            self.table.setItem(r, 5, QTableWidgetItem(t.par or "默认"))
            self.table.setItem(r, 6, QTableWidgetItem(t.title or ""))
        if 0 <= cur < len(self.tracks):
            self.table.selectRow(cur)

    def _on_selection_changed(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.tracks):
            self._set_prop_enabled(False)
            return
        t = self.tracks[row]
        self._syncing_props = True
        try:
            self._set_prop_enabled(t.kind != "chapter")
            self.cmb_par.setEnabled(t.kind == "video")
            # Language
            idx = self.cmb_lang.findData(t.lang_code)
            self.cmb_lang.setCurrentIndex(idx if idx >= 0 else 0)
            # PAR
            p_idx = self.cmb_par.findData(t.par)
            if p_idx >= 0:
                self.cmb_par.setCurrentIndex(p_idx)
            else:
                self.cmb_par.setEditText(t.par)
            # Delay
            self.spn_delay.setValue(t.delay_ms)
            self.sld_delay.setValue(max(-5000, min(5000, t.delay_ms)))
            # Title
            self.txt_title.setText(t.title)
        finally:
            self._syncing_props = False

    def _on_delay_spin_changed(self, val: int) -> None:
        if not self._syncing_props:
            self.sld_delay.blockSignals(True)
            self.sld_delay.setValue(max(-5000, min(5000, val)))
            self.sld_delay.blockSignals(False)
            self._apply_track_props()

    def _on_delay_slider_changed(self, val: int) -> None:
        if not self._syncing_props:
            self.spn_delay.blockSignals(True)
            self.spn_delay.setValue(val)
            self.spn_delay.blockSignals(False)
            self._apply_track_props()

    def _apply_track_props(self) -> None:
        if self._syncing_props:
            return
        row = self.table.currentRow()
        if row < 0 or row >= len(self.tracks):
            return
        t = self.tracks[row]
        t.lang_code = self.cmb_lang.currentData() or ""
        # PAR: either preset data or custom text like "16:9"
        par_data = self.cmb_par.currentData()
        par_text = self.cmb_par.currentText().strip()
        if par_data is not None and par_text == self.cmb_par.itemText(self.cmb_par.currentIndex()):
            t.par = par_data
        elif ":" in par_text and not par_text.startswith("不更改"):
            t.par = par_text.split()[0]
        else:
            t.par = ""
        t.delay_ms = self.spn_delay.value()
        t.title = self.txt_title.text().strip()
        self._refresh_table()

    def _move_selected(self, delta: int) -> None:
        row = self.table.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= len(self.tracks):
            return
        self.tracks[row], self.tracks[target] = self.tracks[target], self.tracks[row]
        self._refresh_table()
        self.table.selectRow(target)

    def _remove_selected(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self.tracks):
            self.tracks.pop(row)
            self._refresh_table()

    def _clear_all(self) -> None:
        self.tracks.clear()
        self.txt_output.clear()
        self.cmb_fps.setCurrentIndex(0)
        self._refresh_table()
        self._set_prop_enabled(False)

    def _show_context_menu(self, pos) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        menu = QMenu(self)
        act_reset_delay = QAction("重置延迟为 0 ms", self)
        act_reset_delay.triggered.connect(lambda: self.spn_delay.setValue(0))
        act_remove = QAction("移除此轨道", self)
        act_remove.triggered.connect(self._remove_selected)
        act_open = QAction("在资源管理器中定位源文件", self)
        act_open.triggered.connect(lambda: open_in_explorer(self.tracks[row].file_path))
        menu.addAction(act_reset_delay)
        menu.addAction(act_open)
        menu.addSeparator()
        menu.addAction(act_remove)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _current_output_format(self) -> str:
        return "mkv" if self.rdo_mux_mkv.isChecked() else "mp4"

    def _is_mp4_hardsub(self) -> bool:
        return self._current_output_format() == "mp4" and self.cmb_mp4_sub_mode.currentData() == "hard"

    def _on_output_format_changed(self) -> None:
        is_mkv = self.rdo_mux_mkv.isChecked()
        self.lbl_mp4_sub_mode.setVisible(not is_mkv)
        self.cmb_mp4_sub_mode.setVisible(not is_mkv)

        if is_mkv:
            self.lbl_mux_engine_hint.setText("引擎：MKVToolNix（MKV 原生支持 ASS 软字幕与全部特效）")
        elif self._is_mp4_hardsub():
            self.lbl_mux_engine_hint.setText("引擎：FFmpeg（含字幕时烧录 ASS 硬字幕·原分辨率；无字幕时无损封装）")
        else:
            self.lbl_mux_engine_hint.setText("引擎：MP4Box（纯文本软字幕·备用；保留 ASS 特效请用硬字幕或 MKV）")

        cur = self.txt_output.text().strip()
        if cur:
            p = Path(cur)
            target_ext = ".mkv" if is_mkv else ".mp4"
            if is_mkv and p.suffix.lower() not in MKV_EXTENSIONS:
                self.txt_output.setText(str(p.with_suffix(target_ext)))
            elif not is_mkv and p.suffix.lower() in MKV_EXTENSIONS:
                self.txt_output.setText(str(p.with_suffix(target_ext)))

    def _browse_output(self) -> None:
        start = self.txt_output.text().strip() or self.get_last_dir()
        flt = OUTPUT_FILE_FILTER_MKV if self.rdo_mux_mkv.isChecked() else OUTPUT_FILE_FILTER_MP4
        path, _ = QFileDialog.getSaveFileName(self, "选择输出文件", start, f"{flt};;{OUTPUT_FILE_FILTER}")
        if path:
            self.txt_output.setText(path)
            self.set_last_dir(str(Path(path).parent))
            if is_mkv_file(path) and not self.rdo_mux_mkv.isChecked():
                self.rdo_mux_mkv.setChecked(True)
            elif not is_mkv_file(path) and self.rdo_mux_mkv.isChecked():
                self.rdo_mux_mp4.setChecked(True)

    @staticmethod
    def _infer_fps_from_filename(raw_path: str) -> str:
        """Extract FPS tag like '_30fps' or '_23.976fps' from filename."""
        stem = Path(raw_path).stem
        m = re.search(r"[_\-\s](\d+(?:\.\d+)?)fps\b", stem, flags=re.IGNORECASE)
        return m.group(1) if m else ""

    @staticmethod
    def _infer_fps_from_sibling(raw_path: str, mi: MediaInfoBridge) -> tuple[str, str]:
        """Try to infer original FPS from sibling container file (e.g., 604_track1.h264 -> 604.mp4)."""
        p = Path(raw_path)
        base = re.sub(r"([_\-\s]\d+(?:\.\d+)?fps)?(_track\d+|_video|_v\d+)?$", "", p.stem, flags=re.IGNORECASE)
        candidates = []
        for ext in (".mp4", ".m4v", ".mov", ".mkv", ".avi", ".ts", ".3gp"):
            cand = p.with_name(base + ext)
            if cand.exists() and cand != p:
                candidates.append(cand)
        for cand in candidates:
            ref_info = mi.analyze(str(cand))
            if ref_info.video_tracks and ref_info.video_tracks[0].fps:
                return ref_info.video_tracks[0].fps, cand.name
        return "", ""

    def build_job(self) -> QueueJob | None:
        if not self.tracks:
            QMessageBox.information(self, "提示", "请先添加要混流的视频、音频或字幕轨道。")
            return None
        fps_text = self.cmb_fps.currentText().strip()
        fps_override = "" if fps_text.startswith("自动") else fps_text

        out_fmt = self._current_output_format()
        video_tracks = [t for t in self.tracks if t.kind == "video"]
        sub_tracks = [t for t in self.tracks if t.kind == "text"]
        # Use FFmpeg hardsub only when MP4 hardsub is selected AND there is at least one subtitle track;
        # when no subtitle track is present, fall through to lossless MP4Box muxing automatically.
        is_hardsub = self._is_mp4_hardsub() and bool(sub_tracks)

        if is_hardsub:
            if not get_ffmpeg_path():
                QMessageBox.warning(
                    self,
                    "未找到 FFmpeg",
                    "MP4 硬字幕压制需要 FFmpeg。\n请确认系统已安装 ffmpeg（并在 PATH 中），或将 ffmpeg.exe 放入软件的 Tools 目录。",
                )
                return None
            if not video_tracks:
                QMessageBox.information(self, "提示", "硬字幕压制需要包含至少一条视频轨道。")
                return None

        # Warn if trying to feed MKV container directly into legacy MP4Box (FFmpeg hardsub supports MKV natively)
        if out_fmt == "mp4" and not is_hardsub and any(is_mkv_file(t.file_path, t.container_format) for t in self.tracks):
            ans = QMessageBox.question(
                self,
                "MKV 源混流为 MP4 提醒",
                "当前输出格式为 MP4 (MP4Box)，但列表中包含直接拖入的 MKV 容器轨道。\n"
                "MP4Box 通常不支持直接读取 MKV 容器，建议：\n"
                "1) 先在“分离 (Demux)”中将 MKV 提取为裸流（.h264 / .aac 等），再拖入混流为 MP4；或\n"
                "2) 将输出封装格式切换为 MKV 容器。\n\n"
                "是否仍尝试直接执行？",
            )
            if ans != QMessageBox.StandardButton.Yes:
                return None

        # Warn if muxing a raw video stream with unknown FPS and no manual FPS set
        if video_tracks and not video_tracks[0].fps and not fps_override:
            engine_name = "FFmpeg" if is_hardsub else ("mkvmerge" if out_fmt == "mkv" else "MP4Box")
            ans = QMessageBox.question(
                self,
                "未检测到视频帧率 (FPS)",
                f"当前视频为原始裸流（不含帧率信息），且“视频帧率 (FPS)”仍为自动。\n"
                f"如果不指定帧率，{engine_name} 将默认使用 25 fps，若原视频不是 25 fps 会导致音画不同步。\n\n"
                "是否仍按默认 25 fps 继续？\n（建议点击“否”，在下方“视频帧率 (FPS)”中选择正确帧率如 23.976 / 29.970 / 30 / 60）",
            )
            if ans != QMessageBox.StandardButton.Yes:
                self.cmb_fps.setFocus()
                return None

        out = self.txt_output.text().strip()
        if not out:
            self._browse_output()
            out = self.txt_output.text().strip()
            if not out:
                return None

        if is_hardsub:
            cmd = build_mp4_hardsub_command(
                self.tracks,
                out,
                video_fps_override=fps_override,
            )
            dur_sec = (video_tracks[0].duration_ms / 1000.0) if video_tracks and video_tracks[0].duration_ms else 0.0
            return QueueJob(job_type="Mux (MP4 硬字幕)", commands=[cmd], output_target=out, duration_sec=dur_sec)

        cmd = build_mux_command(
            self.tracks,
            out,
            self.settings,
            video_fps_override=fps_override,
            output_format=out_fmt,
        )
        return QueueJob(job_type=f"Mux ({out_fmt.upper()})", commands=[cmd], output_target=out)

    def _on_preview_cmd(self) -> None:
        job = self.build_job()
        if job:
            self.preview_cmd_requested.emit(job)

    def _on_enqueue(self) -> None:
        job = self.build_job()
        if job:
            self.enqueue_job_requested.emit(job)

    def _on_run(self) -> None:
        job = self.build_job()
        if job:
            self.run_job_requested.emit(job)


# =============================================================================
# 2. DEMUX TAB
# =============================================================================
class DemuxTab(DropAwareWidget):
    run_job_requested = Signal(object)
    enqueue_job_requested = Signal(object)
    preview_cmd_requested = Signal(object)

    def __init__(self, settings: AppSettings, get_last_dir: Callable[[], str], set_last_dir: Callable[[str], None], parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.get_last_dir = get_last_dir
        self.set_last_dir = set_last_dir
        self.source_path = ""
        self._auto_outdir = ""
        self.tracks: list[MediaTrack] = []

        self._build_ui()
        self.files_dropped.connect(self._on_files_dropped)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # Source file row
        src_row = QHBoxLayout()
        src_row.addWidget(QLabel("源文件："))
        self.txt_source = QLineEdit()
        self.txt_source.setReadOnly(True)
        self.txt_source.setPlaceholderText("选择或直接拖入 MP4 / MKV / WebM / MOV / M4V / AVI / 3GP 等文件（自动识别源）...")
        btn_open = QPushButton("打开文件...")
        btn_open.setObjectName("PrimaryButton")
        btn_open.clicked.connect(self._browse_source)
        src_row.addWidget(self.txt_source, 1)
        src_row.addWidget(btn_open)
        root.addLayout(src_row)

        # Quick select bar
        sel_bar = QHBoxLayout()
        self.lbl_file_info = QLabel("未加载文件（支持直接拖入容器文件自动解析轨道）")
        self.lbl_file_info.setObjectName("MutedLabel")
        btn_all = QPushButton("全选")
        btn_all.clicked.connect(lambda: self._check_by_kind(None, True))
        btn_none = QPushButton("全不选")
        btn_none.clicked.connect(lambda: self._check_by_kind(None, False))
        btn_video = QPushButton("仅选视频")
        btn_video.clicked.connect(lambda: self._check_only_kind("video"))
        btn_audio = QPushButton("仅选音频")
        btn_audio.clicked.connect(lambda: self._check_only_kind("audio"))

        sel_bar.addWidget(self.lbl_file_info, 1)
        sel_bar.addWidget(btn_all)
        sel_bar.addWidget(btn_none)
        sel_bar.addWidget(btn_video)
        sel_bar.addWidget(btn_audio)
        root.addLayout(sel_bar)

        # Track checklist table
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["提取", "轨道 ID", "类型", "格式与详细信息 (MediaInfo)", "提取参数"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        root.addWidget(self.table, 1)

        # Output folder row
        out_row = QHBoxLayout()
        out_row.addWidget(QLabel("输出目录："))
        self.txt_outdir = QLineEdit()
        self.txt_outdir.setPlaceholderText("默认输出到源文件所在目录")
        btn_out_dir = QPushButton("选择目录...")
        btn_out_dir.clicked.connect(self._browse_outdir)
        btn_open_dir = QPushButton("打开目录")
        btn_open_dir.clicked.connect(self._open_outdir)
        out_row.addWidget(self.txt_outdir, 1)
        out_row.addWidget(btn_out_dir)
        out_row.addWidget(btn_open_dir)
        root.addLayout(out_row)

        self.chk_tag_fps = QCheckBox("分离裸视频流时在文件名中标记原帧率（如 _30fps.h264，重新混流自动识别免手选）")
        self.chk_tag_fps.setChecked(True)
        root.addWidget(self.chk_tag_fps)

        # Action bar
        act_row = QHBoxLayout()
        btn_cmd = QPushButton("查看 / 编辑命令行")
        btn_cmd.clicked.connect(self._on_preview_cmd)
        btn_queue = QPushButton("加入任务队列 (Add To Queue)")
        btn_queue.clicked.connect(self._on_enqueue)
        btn_run = QPushButton("▶ 开始分离 (Demux)")
        btn_run.setObjectName("PrimaryButton")
        btn_run.clicked.connect(self._on_run)

        act_row.addWidget(btn_cmd)
        act_row.addStretch()
        act_row.addWidget(btn_queue)
        act_row.addWidget(btn_run)
        root.addLayout(act_row)

    def _on_files_dropped(self, paths: list[str]) -> None:
        if paths:
            self.load_file(paths[0])

    def _browse_source(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择要分离的视频文件", self.get_last_dir(), DEMUX_FILE_FILTER)
        if path:
            self.set_last_dir(str(Path(path).parent))
            self.load_file(path)

    def load_file(self, path: str) -> None:
        mi = MediaInfoBridge.instance()
        info = mi.analyze(path)
        if info.error:
            QMessageBox.warning(self, "无法解析", info.error)
            return
        self.source_path = path
        self.tracks = info.tracks
        self.txt_source.setText(path)
        cur_out = self.txt_outdir.text().strip()
        src_parent = str(Path(path).parent)
        # Only auto-update output folder if user hasn't picked a custom folder
        if not cur_out or cur_out == self._auto_outdir:
            self.txt_outdir.setText(src_parent)
        self._auto_outdir = src_parent
        engine_tag = "MKVToolNix (mkvextract)" if info.is_mkv else "MP4Box"
        self.lbl_file_info.setText(
            f"自动引擎：{engine_tag}  |  容器：{info.container_format or '未知'}  |  "
            f"大小：{format_size(info.file_size_bytes)}  |  "
            f"时长：{info.duration_str or '未知'}  |  共 {len(self.tracks)} 条轨道"
        )
        self._populate_table()

    def _populate_table(self) -> None:
        self.table.setRowCount(len(self.tracks))
        for r, t in enumerate(self.tracks):
            chk_item = QTableWidgetItem()
            chk_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            chk_item.setCheckState(Qt.CheckState.Checked)
            self.table.setItem(r, 0, chk_item)
            self.table.setItem(r, 1, QTableWidgetItem(f"#{t.track_id}"))
            self.table.setItem(r, 2, QTableWidgetItem(t.kind_label))
            self.table.setItem(r, 3, QTableWidgetItem(t.summary))

            if t.demux_mode == "mkv_track":
                mode_label = f"mkvextract {t.track_id} → {t.mkv_ext or '.raw'}"
            elif t.demux_mode == "mkv_chapters":
                mode_label = "mkvextract chapters → .xml"
            else:
                mode_label = {
                    "raw": f"-raw {t.track_id}",
                    "srt": f"-srt {t.track_id}",
                    "aviraw_video": "-aviraw video",
                    "aviraw_audio": "-aviraw audio",
                }.get(t.demux_mode, f"-raw {t.track_id}")
            self.table.setItem(r, 4, QTableWidgetItem(mode_label))

    def _check_by_kind(self, kind: str | None, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for r, t in enumerate(self.tracks):
            if kind is None or t.kind == kind:
                item = self.table.item(r, 0)
                if item:
                    item.setCheckState(state)

    def _check_only_kind(self, kind: str) -> None:
        for r, t in enumerate(self.tracks):
            item = self.table.item(r, 0)
            if item:
                item.setCheckState(Qt.CheckState.Checked if t.kind == kind else Qt.CheckState.Unchecked)

    def _browse_outdir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "选择输出目录", self.txt_outdir.text().strip() or self.get_last_dir())
        if d:
            self.txt_outdir.setText(d)

    def _open_outdir(self) -> None:
        target = self.txt_outdir.text().strip() or (str(Path(self.source_path).parent) if self.source_path else "")
        open_in_explorer(target)

    def build_job(self) -> QueueJob | None:
        if not self.source_path or not self.tracks:
            QMessageBox.information(self, "提示", "请先打开一个包含音视频轨道的文件。")
            return None
        selected: list[MediaTrack] = []
        for r, t in enumerate(self.tracks):
            item = self.table.item(r, 0)
            if item and item.checkState() == Qt.CheckState.Checked:
                selected.append(t)
        if not selected:
            QMessageBox.information(self, "提示", "请至少勾选一条要分离的轨道。")
            return None

        outdir = self.txt_outdir.text().strip() or str(Path(self.source_path).parent)
        is_mkv = is_mkv_file(self.source_path, selected[0].container_format if selected else "")
        tag_fps = self.chk_tag_fps.isChecked()
        pairs = build_demux_commands(self.source_path, selected, outdir, tag_fps=tag_fps)
        cmds = [argv for _, argv in pairs]

        return QueueJob(
            job_type="Demux (MKV)" if is_mkv else "Demux (MP4)",
            commands=cmds,
            output_target=outdir,
            working_dir=outdir,
            post_rename_fps=None,
        )

    def _on_preview_cmd(self) -> None:
        job = self.build_job()
        if job:
            self.preview_cmd_requested.emit(job)

    def _on_enqueue(self) -> None:
        job = self.build_job()
        if job:
            self.enqueue_job_requested.emit(job)

    def _on_run(self) -> None:
        job = self.build_job()
        if job:
            self.run_job_requested.emit(job)


# =============================================================================
# 3. SPLIT TAB
# =============================================================================
class SplitTab(DropAwareWidget):
    run_job_requested = Signal(object)
    enqueue_job_requested = Signal(object)
    preview_cmd_requested = Signal(object)

    def __init__(self, settings: AppSettings, get_last_dir: Callable[[], str], set_last_dir: Callable[[str], None], parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.get_last_dir = get_last_dir
        self.set_last_dir = set_last_dir
        self.source_path = ""
        self.file_size_bytes = 0
        self.duration_sec = 0

        self._build_ui()
        self.files_dropped.connect(self._on_files_dropped)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        # Source file row
        src_row = QHBoxLayout()
        src_row.addWidget(QLabel("源文件："))
        self.txt_source = QLineEdit()
        self.txt_source.setReadOnly(True)
        self.txt_source.setPlaceholderText("选择或直接拖入要无损分割的 MP4 / MKV / WebM / M4V / MOV / 3GP 文件（自动识别源）...")
        btn_open = QPushButton("打开文件...")
        btn_open.setObjectName("PrimaryButton")
        btn_open.clicked.connect(self._browse_source)
        btn_open_dir = QPushButton("打开目录")
        btn_open_dir.clicked.connect(lambda: open_in_explorer(self.source_path))
        src_row.addWidget(self.txt_source, 1)
        src_row.addWidget(btn_open)
        src_row.addWidget(btn_open_dir)
        root.addLayout(src_row)

        self.lbl_meta = QLabel("未加载文件（支持直接拖拽文件到此页面）")
        self.lbl_meta.setObjectName("DropHint")
        root.addWidget(self.lbl_meta)

        # Split mode options
        grp = QGroupBox("分割方式 (Split Mode)")
        gl = QGridLayout(grp)
        gl.setVerticalSpacing(14)
        gl.setHorizontalSpacing(12)

        self.btn_group = QButtonGroup(self)

        # Mode 1: By size
        self.rdo_size = QRadioButton("按文件大小分割")
        self.spn_size = QSpinBox()
        self.spn_size.setRange(1, 102400)
        self.spn_size.setValue(self.settings.split_size_mb)
        self.spn_size.setSuffix(" MB")
        gl.addWidget(self.rdo_size, 0, 0)
        gl.addWidget(self.spn_size, 0, 1)
        gl.addWidget(QLabel("将视频按指定体积均分切段（MP4 / MKV 自动适配）"), 0, 2)

        # Mode 2: By duration (minutes)
        self.rdo_time = QRadioButton("按单段时长分割")
        self.spn_time = QSpinBox()
        self.spn_time.setRange(1, 1440)
        self.spn_time.setValue(self.settings.split_time_min)
        self.spn_time.setSuffix(" 分钟")
        gl.addWidget(self.rdo_time, 1, 0)
        gl.addWidget(self.spn_time, 1, 1)
        gl.addWidget(QLabel("每 N 分钟切分为一个独立分段文件"), 1, 2)

        # Mode 3: Extract by start-end time
        self.rdo_range = QRadioButton("按起止时间段截取")
        range_box = QHBoxLayout()
        self.time_start = QTimeEdit(QTime(0, 0, 0))
        self.time_start.setDisplayFormat("HH:mm:ss")
        self.time_end = QTimeEdit(QTime(0, 1, 0))
        self.time_end.setDisplayFormat("HH:mm:ss")
        range_box.addWidget(QLabel("开始："))
        range_box.addWidget(self.time_start)
        range_box.addWidget(QLabel("  结束："))
        range_box.addWidget(self.time_end)
        range_box.addStretch()
        gl.addWidget(self.rdo_range, 2, 0)
        gl.addLayout(range_box, 2, 1, 1, 2)

        self.btn_group.addButton(self.rdo_size)
        self.btn_group.addButton(self.rdo_time)
        self.btn_group.addButton(self.rdo_range)

        if self.settings.split_mode == "time":
            self.rdo_time.setChecked(True)
        elif self.settings.split_mode == "duration":
            self.rdo_range.setChecked(True)
        else:
            self.rdo_size.setChecked(True)

        root.addWidget(grp)
        root.addStretch(1)

        # Action bar
        act_row = QHBoxLayout()
        btn_cmd = QPushButton("查看 / 编辑命令行")
        btn_cmd.clicked.connect(self._on_preview_cmd)
        btn_queue = QPushButton("加入任务队列 (Add To Queue)")
        btn_queue.clicked.connect(self._on_enqueue)
        btn_run = QPushButton("▶ 开始分割 (Split)")
        btn_run.setObjectName("PrimaryButton")
        btn_run.clicked.connect(self._on_run)

        act_row.addWidget(btn_cmd)
        act_row.addStretch()
        act_row.addWidget(btn_queue)
        act_row.addWidget(btn_run)
        root.addLayout(act_row)

    def _on_files_dropped(self, paths: list[str]) -> None:
        if paths:
            self.load_file(paths[0])

    def _browse_source(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择要分割的视频文件", self.get_last_dir(), SPLIT_FILE_FILTER)
        if path:
            self.set_last_dir(str(Path(path).parent))
            self.load_file(path)

    def load_file(self, path: str) -> None:
        mi = MediaInfoBridge.instance()
        info = mi.analyze(path)
        if info.error:
            QMessageBox.warning(self, "无法解析", info.error)
            return
        self.source_path = path
        self.file_size_bytes = info.file_size_bytes
        self.duration_sec = info.duration_ms // 1000
        self.txt_source.setText(path)

        h = self.duration_sec // 3600
        m = (self.duration_sec % 3600) // 60
        s = self.duration_sec % 60
        if self.duration_sec > 0:
            self.time_end.setTime(QTime(min(23, h), m, s))
        engine_tag = "MKVToolNix (mkvmerge)" if info.is_mkv else "MP4Box"
        self.lbl_meta.setText(
            f"自动引擎：{engine_tag}   |   已加载：{Path(path).name}   |   大小：{format_size(info.file_size_bytes)}   |   "
            f"总时长：{info.duration_str or f'{h:02d}:{m:02d}:{s:02d}'}   |   视频轨：{len(info.video_tracks)}  音频轨：{len(info.audio_tracks)}"
        )

    @staticmethod
    def _qtime_to_sec(t: QTime) -> int:
        return t.hour() * 3600 + t.minute() * 60 + t.second()

    def build_job(self) -> QueueJob | None:
        if not self.source_path:
            QMessageBox.information(self, "提示", "请先选择要分割的文件。")
            return None

        if self.rdo_size.isChecked():
            size_mb = self.spn_size.value()
            if self.file_size_bytes > 0 and self.file_size_bytes <= size_mb * 1024 * 1024:
                QMessageBox.warning(self, "提示", "当前文件体积小于所设定的分割大小，请调小分割体积。")
                return None
            self.settings.split_mode = "size"
            self.settings.split_size_mb = size_mb
            cmd = build_split_command(self.source_path, "size", size_mb=size_mb)
        elif self.rdo_time.isChecked():
            time_min = self.spn_time.value()
            if self.duration_sec > 0 and self.duration_sec <= time_min * 60:
                QMessageBox.warning(self, "提示", "当前文件总时长短于所设定的分割时长，请调小分钟数。")
                return None
            self.settings.split_mode = "time"
            self.settings.split_time_min = time_min
            cmd = build_split_command(self.source_path, "time", time_min=time_min)
        else:
            start_s = self._qtime_to_sec(self.time_start.time())
            end_s = self._qtime_to_sec(self.time_end.time())
            if start_s >= end_s:
                QMessageBox.warning(self, "提示", "开始时间必须小于结束时间。")
                return None
            if self.duration_sec > 0 and end_s > self.duration_sec + 1:
                QMessageBox.warning(self, "提示", "结束时间超过了文件总时长。")
                return None
            self.settings.split_mode = "duration"
            cmd = build_split_command(self.source_path, "duration", start_sec=start_s, end_sec=end_s)

        out_dir = str(Path(self.source_path).parent)
        tag = "Split (MKV)" if is_mkv_file(self.source_path) else "Split (MP4)"
        return QueueJob(job_type=tag, commands=[cmd], output_target=out_dir, working_dir=out_dir)

    def _on_preview_cmd(self) -> None:
        job = self.build_job()
        if job:
            self.preview_cmd_requested.emit(job)

    def _on_enqueue(self) -> None:
        job = self.build_job()
        if job:
            self.enqueue_job_requested.emit(job)

    def _on_run(self) -> None:
        job = self.build_job()
        if job:
            self.run_job_requested.emit(job)


# =============================================================================
# 4. JOIN TAB
# =============================================================================
class JoinTab(DropAwareWidget):
    run_job_requested = Signal(object)
    enqueue_job_requested = Signal(object)
    preview_cmd_requested = Signal(object)

    def __init__(self, settings: AppSettings, get_last_dir: Callable[[], str], set_last_dir: Callable[[str], None], parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.get_last_dir = get_last_dir
        self.set_last_dir = set_last_dir
        self.items: list[dict] = []  # {"path", "format", "resolution", "duration"}

        self._build_ui()
        self.files_dropped.connect(self.add_files)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        top_bar = QHBoxLayout()
        btn_add = QPushButton("＋ 添加视频分段")
        btn_add.setObjectName("PrimaryButton")
        btn_add.clicked.connect(self._on_add_clicked)
        btn_up = QPushButton("↑ 上移")
        btn_up.clicked.connect(lambda: self._move_selected(-1))
        btn_down = QPushButton("↓ 下移")
        btn_down.clicked.connect(lambda: self._move_selected(1))
        btn_remove = QPushButton("移除")
        btn_remove.clicked.connect(self._remove_selected)
        btn_clear = QPushButton("清空")
        btn_clear.clicked.connect(self._clear_all)

        top_bar.addWidget(btn_add)
        top_bar.addWidget(btn_up)
        top_bar.addWidget(btn_down)
        top_bar.addWidget(btn_remove)
        top_bar.addWidget(btn_clear)
        top_bar.addStretch()

        hint = QLabel("💡 支持一次拖入多段视频，按列表顺序无损拼接")
        hint.setObjectName("MutedLabel")
        top_bar.addWidget(hint)
        root.addLayout(top_bar)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["顺序", "文件名", "格式", "分辨率", "时长"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        root.addWidget(self.table, 1)

        fmt_row = QHBoxLayout()
        fmt_row.addWidget(QLabel("输出封装格式："))
        self.join_fmt_group = QButtonGroup(self)
        self.rdo_join_mp4 = QRadioButton("MP4 容器 (.mp4 · MP4Box)")
        self.rdo_join_mkv = QRadioButton("MKV 容器 (.mkv · MKVToolNix)")
        self.rdo_join_mp4.setChecked(True)
        self.join_fmt_group.addButton(self.rdo_join_mp4)
        self.join_fmt_group.addButton(self.rdo_join_mkv)
        self.rdo_join_mp4.toggled.connect(self._on_join_format_changed)
        self.rdo_join_mkv.toggled.connect(self._on_join_format_changed)
        fmt_row.addWidget(self.rdo_join_mp4)
        fmt_row.addSpacing(12)
        fmt_row.addWidget(self.rdo_join_mkv)
        fmt_row.addStretch()
        root.addLayout(fmt_row)

        out_row = QHBoxLayout()
        out_row.addWidget(QLabel("输出文件："))
        self.txt_output = QLineEdit()
        self.txt_output.setPlaceholderText("选择或自动生成合并后的 .mp4 / .mkv 路径...")
        btn_save = QPushButton("另存为...")
        btn_save.clicked.connect(self._browse_output)
        btn_open_dir = QPushButton("打开目录")
        btn_open_dir.clicked.connect(lambda: open_in_explorer(self.txt_output.text().strip()))
        out_row.addWidget(self.txt_output, 1)
        out_row.addWidget(btn_save)
        out_row.addWidget(btn_open_dir)
        root.addLayout(out_row)

        act_row = QHBoxLayout()
        btn_cmd = QPushButton("查看 / 编辑命令行")
        btn_cmd.clicked.connect(self._on_preview_cmd)
        btn_queue = QPushButton("加入任务队列 (Add To Queue)")
        btn_queue.clicked.connect(self._on_enqueue)
        btn_run = QPushButton("▶ 开始合并 (Join)")
        btn_run.setObjectName("PrimaryButton")
        btn_run.clicked.connect(self._on_run)

        act_row.addWidget(btn_cmd)
        act_row.addStretch()
        act_row.addWidget(btn_queue)
        act_row.addWidget(btn_run)
        root.addLayout(act_row)

    def _on_add_clicked(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "选择要合并的视频文件", self.get_last_dir(), JOIN_FILE_FILTER)
        if files:
            self.set_last_dir(str(Path(files[0]).parent))
            self.add_files(files)

    def add_files(self, paths: list[str]) -> None:
        mi = MediaInfoBridge.instance()
        for p in paths:
            info = mi.analyze(p)
            if info.error or not info.tracks:
                QMessageBox.warning(self, "无法添加", f"{Path(p).name}\n\n{info.error or '未检测到音视频流'}")
                continue
            v = info.video_tracks[0] if info.video_tracks else None
            fmt = v.format_name if v else (info.container_format or "未知")
            res = v.resolution if v else "-"
            dur = info.duration_str or (v.duration_str if v else "-")

            # Warn if format or resolution mismatches existing items
            if self.items:
                first = self.items[0]
                if first["format"] != fmt or first["resolution"] != res:
                    ans = QMessageBox.question(
                        self,
                        "参数不一致提醒",
                        f"{Path(p).name} 的编码/分辨率 ({fmt} / {res}) 与首段 ({first['format']} / {first['resolution']}) 不一致，无损合并可能失败。\n\n是否仍要添加？",
                    )
                    if ans != QMessageBox.StandardButton.Yes:
                        continue

            was_empty = len(self.items) == 0
            self.items.append({"path": p, "format": fmt, "resolution": res, "duration": dur})
            if was_empty:
                # Auto-match default output container to the first added segment
                if info.is_mkv:
                    self.rdo_join_mkv.setChecked(True)
                else:
                    self.rdo_join_mp4.setChecked(True)
            if not self.txt_output.text().strip():
                fp = Path(p)
                ext = ".mkv" if self.rdo_join_mkv.isChecked() else ".mp4"
                self.txt_output.setText(str(fp.with_name(f"{fp.stem}-joined{ext}")))

        self._refresh_table()

    def _refresh_table(self) -> None:
        self.table.setRowCount(len(self.items))
        for r, item in enumerate(self.items):
            self.table.setItem(r, 0, QTableWidgetItem(str(r + 1)))
            name_cell = QTableWidgetItem(Path(item["path"]).name)
            name_cell.setToolTip(item["path"])
            self.table.setItem(r, 1, name_cell)
            self.table.setItem(r, 2, QTableWidgetItem(item["format"]))
            self.table.setItem(r, 3, QTableWidgetItem(item["resolution"]))
            self.table.setItem(r, 4, QTableWidgetItem(item["duration"]))

    def _move_selected(self, delta: int) -> None:
        row = self.table.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= len(self.items):
            return
        self.items[row], self.items[target] = self.items[target], self.items[row]
        self._refresh_table()
        self.table.selectRow(target)

    def _remove_selected(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self.items):
            self.items.pop(row)
            self._refresh_table()

    def _clear_all(self) -> None:
        self.items.clear()
        self.txt_output.clear()
        self._refresh_table()

    def _on_join_format_changed(self) -> None:
        is_mkv = self.rdo_join_mkv.isChecked()
        cur = self.txt_output.text().strip()
        if cur:
            p = Path(cur)
            target_ext = ".mkv" if is_mkv else ".mp4"
            if is_mkv and p.suffix.lower() not in MKV_EXTENSIONS:
                self.txt_output.setText(str(p.with_suffix(target_ext)))
            elif not is_mkv and p.suffix.lower() in MKV_EXTENSIONS:
                self.txt_output.setText(str(p.with_suffix(target_ext)))

    def _browse_output(self) -> None:
        start = self.txt_output.text().strip() or self.get_last_dir()
        flt = OUTPUT_FILE_FILTER_MKV if self.rdo_join_mkv.isChecked() else OUTPUT_FILE_FILTER_MP4
        path, _ = QFileDialog.getSaveFileName(self, "合并输出文件", start, f"{flt};;{OUTPUT_FILE_FILTER}")
        if path:
            self.txt_output.setText(path)
            self.set_last_dir(str(Path(path).parent))
            if is_mkv_file(path) and not self.rdo_join_mkv.isChecked():
                self.rdo_join_mkv.setChecked(True)
            elif not is_mkv_file(path) and self.rdo_join_mkv.isChecked():
                self.rdo_join_mp4.setChecked(True)

    def build_job(self) -> QueueJob | None:
        if len(self.items) < 2:
            QMessageBox.information(self, "提示", "请至少添加 2 个视频文件进行合并。")
            return None
        out = self.txt_output.text().strip()
        if not out:
            self._browse_output()
            out = self.txt_output.text().strip()
            if not out:
                return None
        out_fmt = "mkv" if self.rdo_join_mkv.isChecked() else "mp4"
        cmd = build_join_command([it["path"] for it in self.items], out, self.settings, output_format=out_fmt)
        return QueueJob(job_type=f"Join ({out_fmt.upper()})", commands=[cmd], output_target=out)

    def _on_preview_cmd(self) -> None:
        job = self.build_job()
        if job:
            self.preview_cmd_requested.emit(job)

    def _on_enqueue(self) -> None:
        job = self.build_job()
        if job:
            self.enqueue_job_requested.emit(job)

    def _on_run(self) -> None:
        job = self.build_job()
        if job:
            self.run_job_requested.emit(job)


# =============================================================================
# 5. QUEUE TAB
# =============================================================================
class QueueTab(QWidget):
    start_queue_requested = Signal()
    pause_toggle_requested = Signal()
    abort_queue_requested = Signal()
    queue_count_changed = Signal(int)

    def __init__(self, get_last_dir: Callable[[], str], parent=None) -> None:
        super().__init__(parent)
        self.get_last_dir = get_last_dir
        self.jobs: list[QueueJob] = []
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        top_bar = QHBoxLayout()
        self.btn_start = QPushButton("▶ 开始执行队列")
        self.btn_start.setObjectName("PrimaryButton")
        self.btn_start.clicked.connect(self.start_queue_requested.emit)

        self.btn_pause = QPushButton("⏸ 暂停")
        self.btn_pause.setEnabled(False)
        self.btn_pause.clicked.connect(self.pause_toggle_requested.emit)

        self.btn_abort = QPushButton("⏹ 中止")
        self.btn_abort.setObjectName("DangerButton")
        self.btn_abort.setEnabled(False)
        self.btn_abort.clicked.connect(self.abort_queue_requested.emit)

        btn_remove = QPushButton("移除选中")
        btn_remove.clicked.connect(self.remove_selected)
        btn_clear = QPushButton("清空队列")
        btn_clear.clicked.connect(self.clear_jobs)

        btn_load = QPushButton("导入队列...")
        btn_load.clicked.connect(self._load_queue)
        btn_save = QPushButton("保存队列...")
        btn_save.clicked.connect(self._save_queue)

        top_bar.addWidget(self.btn_start)
        top_bar.addWidget(self.btn_pause)
        top_bar.addWidget(self.btn_abort)
        top_bar.addSpacing(12)
        top_bar.addWidget(btn_remove)
        top_bar.addWidget(btn_clear)
        top_bar.addStretch()
        top_bar.addWidget(btn_load)
        top_bar.addWidget(btn_save)
        root.addLayout(top_bar)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["任务类型", "输出目标", "状态", "命令预览"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(1, 240)
        root.addWidget(self.table, 1)

    def add_job(self, job: QueueJob) -> None:
        self.jobs.append(job)
        self.refresh_table()

    def refresh_table(self) -> None:
        self.table.setRowCount(len(self.jobs))
        for r, job in enumerate(self.jobs):
            self.table.setItem(r, 0, QTableWidgetItem(job.job_type))
            out_item = QTableWidgetItem(Path(job.output_target).name if job.output_target else "-")
            out_item.setToolTip(job.output_target)
            self.table.setItem(r, 1, out_item)
            self.table.setItem(r, 2, QTableWidgetItem(job.status))
            preview = job.command_preview.replace("\n", "  &&  ")
            cmd_item = QTableWidgetItem(preview)
            cmd_item.setToolTip(job.command_preview)
            self.table.setItem(r, 3, cmd_item)
        pending = sum(1 for j in self.jobs if j.status == "等待中")
        self.queue_count_changed.emit(pending)

    def remove_selected(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self.jobs):
            self.jobs.pop(row)
            self.refresh_table()

    def clear_jobs(self) -> None:
        self.jobs.clear()
        self.refresh_table()

    def set_running_state(self, running: bool, paused: bool = False) -> None:
        self.btn_start.setEnabled(not running)
        self.btn_pause.setEnabled(running)
        self.btn_pause.setText("▶ 继续" if paused else "⏸ 暂停")
        self.btn_abort.setEnabled(running)

    def _save_queue(self) -> None:
        if not self.jobs:
            return
        path, _ = QFileDialog.getSaveFileName(self, "保存任务队列", self.get_last_dir(), QUEUE_FILE_FILTER)
        if not path:
            return
        data = [
            {
                "job_type": j.job_type,
                "commands": j.commands,
                "output_target": j.output_target,
                "working_dir": j.working_dir,
            }
            for j in self.jobs
        ]
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _load_queue(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "导入任务队列", self.get_last_dir(), QUEUE_FILE_FILTER)
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            for row in data:
                self.jobs.append(
                    QueueJob(
                        job_type=row.get("job_type", "Custom"),
                        commands=row.get("commands", []),
                        output_target=row.get("output_target", ""),
                        working_dir=row.get("working_dir", ""),
                    )
                )
            self.refresh_table()
        except Exception as exc:
            QMessageBox.warning(self, "导入失败", f"无法解析队列文件：{exc}")
