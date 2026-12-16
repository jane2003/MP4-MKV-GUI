from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QStyle,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .constants import (
    APP_NAME,
    APP_TITLE,
    PRIORITY_LEVELS,
    get_gui_log_path,
    get_mkvextract_path,
    get_mkvmerge_path,
    get_mp4box_log_path,
    get_mp4box_path,
)
from .dialogs import AboutDialog, AdvancedDialog, CommandLineDialog
from .mp4box_engine import QueueJob, parse_command_string, strip_quotes
from .settings import AppSettings
from .tabs import DemuxTab, JoinTab, MuxTab, QueueTab, SplitTab, open_in_explorer
from .theme import get_stylesheet
from .worker import MP4BoxWorker


class MainWindow(QMainWindow):
    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
        self.worker: Optional[MP4BoxWorker] = None
        self._worker_is_queue = False
        self._paused = False
        self._last_output_target = ""

        self.setWindowTitle(APP_TITLE)
        self.resize(self.settings.window_width, self.settings.window_height)
        icon_base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
        icon_path = icon_base / "app.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        else:
            self.setWindowIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))

        self._build_menus()
        self._build_ui()
        self._build_tray()
        self._apply_theme(self.settings.theme)
        if self.settings.always_on_top:
            self._apply_always_on_top(True)
        self._check_tools_on_start()

    # ------------------------------------------------------------------
    # Menus
    # ------------------------------------------------------------------
    def _build_menus(self) -> None:
        mb = self.menuBar()

        # File
        m_file = mb.addMenu("文件 (&F)")
        act_open_tools = QAction("打开 Tools 目录", self)
        act_open_tools.triggered.connect(lambda: open_in_explorer(str(get_mp4box_path().parent)))
        act_exit = QAction("退出 (&X)", self)
        act_exit.triggered.connect(self.close)
        m_file.addAction(act_open_tools)
        m_file.addSeparator()
        m_file.addAction(act_exit)

        # Options
        m_opt = mb.addMenu("选项 (&O)")

        m_prio = m_opt.addMenu("进程优先级 (Priority)")
        self._prio_group = QActionGroup(self)
        self._prio_group.setExclusive(True)
        for idx, label, _ in PRIORITY_LEVELS:
            act = QAction(label, self, checkable=True)
            act.setData(idx)
            if idx == self.settings.priority:
                act.setChecked(True)
            act.triggered.connect(lambda checked, i=idx: self._set_priority(i))
            self._prio_group.addAction(act)
            m_prio.addAction(act)

        m_opt.addSeparator()

        self.act_hint = QAction("启用 RTP/RTSP 提示轨 (&Hint For RTP/RTSP)", self, checkable=True)
        self.act_hint.setChecked(self.settings.hint_track)
        self.act_hint.toggled.connect(lambda v: setattr(self.settings, "hint_track", v))

        self.act_keep_all = QAction("保留所有轨道 (Keep All Tracks / -keepall)", self, checkable=True)
        self.act_keep_all.setChecked(self.settings.keep_all)
        self.act_keep_all.toggled.connect(lambda v: setattr(self.settings, "keep_all", v))

        self.act_ios = QAction("Apple 兼容模式 (Apple Friendly / -ipod)", self, checkable=True)
        self.act_ios.setChecked(self.settings.ios_friendly)
        self.act_ios.toggled.connect(self._on_ios_toggled)

        self.act_sbtl = QAction("Apple 兼容模式 v2 (hdlr=sbtl / 分组与图层)", self, checkable=True)
        self.act_sbtl.setChecked(self.settings.use_sbtl)
        self.act_sbtl.toggled.connect(self._on_sbtl_toggled)

        m_opt.addAction(self.act_hint)
        m_opt.addAction(self.act_keep_all)
        m_opt.addAction(self.act_ios)
        m_opt.addAction(self.act_sbtl)
        m_opt.addSeparator()

        self.act_save_log = QAction("写入日志文件 (Write Log Files)", self, checkable=True)
        self.act_save_log.setChecked(self.settings.save_log)
        self.act_save_log.toggled.connect(lambda v: setattr(self.settings, "save_log", v))

        self.act_save_exit = QAction("退出时自动保存设置 (Save Settings On Exit)", self, checkable=True)
        self.act_save_exit.setChecked(self.settings.save_on_exit)
        self.act_save_exit.toggled.connect(lambda v: setattr(self.settings, "save_on_exit", v))

        m_opt.addAction(self.act_save_log)
        m_opt.addAction(self.act_save_exit)
        m_opt.addSeparator()

        act_adv = QAction("高级选项 (Advanced...)", self)
        act_adv.triggered.connect(self._open_advanced)
        m_opt.addAction(act_adv)

        # View
        m_view = mb.addMenu("视图 (&V)")
        act_queue = QAction("切换到任务队列 (&Queue)", self)
        act_queue.triggered.connect(lambda: self.tabs.setCurrentWidget(self.queue_tab))

        self.act_toggle_log = QAction("显示底部实时日志面板", self, checkable=True)
        self.act_toggle_log.setChecked(True)
        self.act_toggle_log.toggled.connect(self._toggle_log_panel)

        self.act_theme = QAction("深色模式 (Dark Mode)", self, checkable=True)
        self.act_theme.setChecked(self.settings.theme == "dark")
        self.act_theme.toggled.connect(self._on_theme_toggled)

        m_view.addAction(act_queue)
        m_view.addAction(self.act_toggle_log)
        m_view.addAction(self.act_theme)
        m_view.addSeparator()

        act_gui_log = QAction("打开 GUI 日志文件 (mp4mkv_gui.log)", self)
        act_gui_log.triggered.connect(lambda: self._open_log_file(get_gui_log_path()))
        act_mp4_log = QAction("打开引擎日志文件 (engine_log.log)", self)
        act_mp4_log.triggered.connect(lambda: self._open_log_file(get_mp4box_log_path()))
        m_view.addAction(act_gui_log)
        m_view.addAction(act_mp4_log)
        m_view.addSeparator()

        self.act_aot = QAction("窗口置顶 (Always On Top)", self, checkable=True)
        self.act_aot.setChecked(self.settings.always_on_top)
        self.act_aot.toggled.connect(self._apply_always_on_top)

        self.act_tray = QAction("最小化到系统托盘 (Minimize to Tray)", self, checkable=True)
        self.act_tray.setChecked(self.settings.minimize_to_tray)
        self.act_tray.toggled.connect(lambda v: setattr(self.settings, "minimize_to_tray", v))

        m_view.addAction(self.act_aot)
        m_view.addAction(self.act_tray)

        # Help
        m_help = mb.addMenu("帮助 (&H)")
        act_reset = QAction("恢复默认设置 (Revert to Defaults)", self)
        act_reset.triggered.connect(self._revert_defaults)
        act_clear_logs = QAction("清空日志文件 (Clear Log Files)", self)
        act_clear_logs.triggered.connect(self._clear_log_files)
        act_about = QAction("关于 (About)", self)
        act_about.triggered.connect(lambda: AboutDialog(self).exec())

        m_help.addAction(act_reset)
        m_help.addAction(act_clear_logs)
        m_help.addSeparator()
        m_help.addAction(act_about)

    # ------------------------------------------------------------------
    # Main UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("CentralRoot")
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(14, 10, 14, 10)
        main_layout.setSpacing(10)

        # Header bar
        header = QHBoxLayout()
        lbl_title = QLabel(f"<b>{APP_NAME}</b>")
        lbl_title.setStyleSheet("font-size: 16px;")
        lbl_sub = QLabel("MP4 / MKV 双引擎 · 自动识别分离 · 手选封装重混 · 无损分割与合并")
        lbl_sub.setObjectName("MutedLabel")

        self.btn_theme = QPushButton("🌙 深色" if self.settings.theme == "light" else "☀ 浅色")
        self.btn_theme.setFixedHeight(28)
        self.btn_theme.clicked.connect(self._toggle_theme_button)

        btn_adv_quick = QPushButton("⚙ 高级选项")
        btn_adv_quick.setFixedHeight(28)
        btn_adv_quick.clicked.connect(self._open_advanced)

        header.addWidget(lbl_title)
        header.addSpacing(8)
        header.addWidget(lbl_sub)
        header.addStretch()
        header.addWidget(btn_adv_quick)
        header.addWidget(self.btn_theme)
        main_layout.addLayout(header)

        # Tabs
        self.tabs = QTabWidget()
        self.mux_tab = MuxTab(self.settings, self._get_last_dir, self._set_last_dir)
        self.demux_tab = DemuxTab(self.settings, self._get_last_dir, self._set_last_dir)
        self.split_tab = SplitTab(self.settings, self._get_last_dir, self._set_last_dir)
        self.join_tab = JoinTab(self.settings, self._get_last_dir, self._set_last_dir)
        self.queue_tab = QueueTab(self._get_last_dir)

        self.tabs.addTab(self.mux_tab, "混流 (Mux)")
        self.tabs.addTab(self.demux_tab, "分离 (Demux)")
        self.tabs.addTab(self.split_tab, "分割 (Split)")
        self.tabs.addTab(self.join_tab, "合并 (Join)")
        self.tabs.addTab(self.queue_tab, "任务队列 (Queue)")

        for tab in (self.mux_tab, self.demux_tab, self.split_tab, self.join_tab):
            tab.run_job_requested.connect(self._run_single_job)
            tab.enqueue_job_requested.connect(self._enqueue_job)
            tab.preview_cmd_requested.connect(self._preview_command)

        self.queue_tab.start_queue_requested.connect(self._run_queue)
        self.queue_tab.pause_toggle_requested.connect(self._toggle_pause_queue)
        self.queue_tab.abort_queue_requested.connect(self._abort_worker)
        self.queue_tab.queue_count_changed.connect(self._update_queue_tab_title)

        main_layout.addWidget(self.tabs, 1)

        # Bottom live progress + log panel
        self.log_container = QWidget()
        log_layout = QVBoxLayout(self.log_container)
        log_layout.setContentsMargins(0, 0, 0, 0)
        log_layout.setSpacing(6)

        prog_row = QHBoxLayout()
        self.lbl_progress = QLabel("就绪")
        self.lbl_progress.setObjectName("MutedLabel")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedWidth(220)

        self.btn_abort_main = QPushButton("⏹ 中止")
        self.btn_abort_main.setObjectName("DangerButton")
        self.btn_abort_main.setEnabled(False)
        self.btn_abort_main.clicked.connect(self._abort_worker)

        self.btn_open_last = QPushButton("📂 打开输出位置")
        self.btn_open_last.setEnabled(False)
        self.btn_open_last.clicked.connect(lambda: open_in_explorer(self._last_output_target))

        btn_clear_log = QPushButton("清空输出")
        btn_clear_log.clicked.connect(lambda: self.log_output.clear())

        prog_row.addWidget(self.lbl_progress, 1)
        prog_row.addWidget(self.progress_bar)
        prog_row.addWidget(self.btn_abort_main)
        prog_row.addWidget(self.btn_open_last)
        prog_row.addWidget(btn_clear_log)
        log_layout.addLayout(prog_row)

        self.log_output = QPlainTextEdit()
        self.log_output.setObjectName("LogOutput")
        self.log_output.setReadOnly(True)
        self.log_output.setMaximumHeight(135)
        self.log_output.setPlaceholderText("MP4Box / MKVToolNix 实时执行日志将显示在此处...")
        log_layout.addWidget(self.log_output)

        main_layout.addWidget(self.log_container)

        self.statusBar().showMessage("就绪 — 支持直接拖拽文件到任意功能页")

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip(APP_TITLE)
        tray_menu = QMenu(self)
        act_show = QAction("显示窗口 (Show Window)", self)
        act_show.triggered.connect(self._restore_from_tray)
        act_quit = QAction("退出 (Exit)", self)
        act_quit.triggered.connect(self.close)
        tray_menu.addAction(act_show)
        tray_menu.addSeparator()
        tray_menu.addAction(act_quit)
        self.tray.setContextMenu(tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _check_tools_on_start(self) -> None:
        missing = []
        for label, path in (
            ("MP4Box.exe", get_mp4box_path()),
            ("mkvmerge.exe", get_mkvmerge_path()),
            ("mkvextract.exe", get_mkvextract_path()),
        ):
            if not path.exists():
                missing.append(label)
                self._append_log(f"⚠ 未在 Tools 目录找到 {label}：{path}")
        if missing:
            self.statusBar().showMessage(f"警告：缺少 Tools\\{', '.join(missing)}")

    # ------------------------------------------------------------------
    # Job execution & Queue
    # ------------------------------------------------------------------
    def _is_busy(self) -> bool:
        return self.worker is not None and self.worker.isRunning()

    def _run_single_job(self, job: QueueJob) -> None:
        if self._is_busy():
            QMessageBox.information(self, "任务执行中", "当前已有任务正在运行，请先将其加入任务队列或等待完成。")
            return
        self._start_worker([job], is_queue=False)

    def _enqueue_job(self, job: QueueJob) -> None:
        self.queue_tab.add_job(job)
        self.statusBar().showMessage(f"已添加 {job.job_type} 任务到队列（共 {len(self.queue_tab.jobs)} 项）", 4000)

    def _preview_command(self, job: QueueJob) -> None:
        dlg = CommandLineDialog(job.command_preview, self)
        if dlg.exec() and dlg.run_requested:
            lines = dlg.get_command_lines()
            if not lines:
                return
            cmds = [strip_quotes(parse_command_string(line)) for line in lines]
            custom_job = QueueJob(
                job_type=job.job_type,
                commands=cmds,
                output_target=job.output_target,
                working_dir=job.working_dir,
            )
            self._run_single_job(custom_job)

    def _run_queue(self) -> None:
        if self._is_busy():
            return
        pending = [j for j in self.queue_tab.jobs if j.status in ("等待中", "失败", "已中止")]
        if not pending:
            QMessageBox.information(self, "提示", "任务队列中没有待执行的任务。")
            return
        for j in pending:
            j.status = "等待中"
        self.queue_tab.refresh_table()
        self._start_worker(pending, is_queue=True)

    def _start_worker(self, jobs: list[QueueJob], is_queue: bool) -> None:
        self._worker_is_queue = is_queue
        self._paused = False
        self.progress_bar.setValue(0)
        self.btn_abort_main.setEnabled(True)
        self.queue_tab.set_running_state(True, False)
        if jobs and jobs[-1].output_target:
            self._last_output_target = jobs[-1].output_target
            self.btn_open_last.setEnabled(True)

        self.worker = MP4BoxWorker(
            jobs=jobs,
            priority=self.settings.priority,
            save_log=self.settings.save_log,
            parent=self,
        )
        self.worker.log_line.connect(self._append_log)
        self.worker.progress_changed.connect(self._on_progress)
        self.worker.job_started.connect(lambda _: self.queue_tab.refresh_table())
        self.worker.job_finished.connect(self._on_job_finished)
        self.worker.all_finished.connect(self._on_all_finished)
        self.worker.start()

    def _toggle_pause_queue(self) -> None:
        if not self._is_busy() or self.worker is None:
            return
        self._paused = not self._paused
        self.worker.set_paused(self._paused)
        self.queue_tab.set_running_state(True, self._paused)
        self.lbl_progress.setText("已暂停（当前命令结束后生效）" if self._paused else "继续执行中...")

    def _abort_worker(self) -> None:
        if self._is_busy() and self.worker is not None:
            self.worker.request_abort()
            self._append_log("⏹ 正在中止任务...")

    def _on_progress(self, pct: int, text: str) -> None:
        self.progress_bar.setValue(pct)
        self.lbl_progress.setText(text)
        self.statusBar().showMessage(text)

    def _on_job_finished(self, idx: int, ok: bool, msg: str) -> None:
        self.queue_tab.refresh_table()
        if ok:
            self._append_log(f"✅ 任务完成。")
        else:
            self._append_log(f"❌ 任务结束：{msg}")

    def _on_all_finished(self, ok: bool, summary: str) -> None:
        self.btn_abort_main.setEnabled(False)
        self.queue_tab.set_running_state(False, False)
        self.lbl_progress.setText(summary)
        self.statusBar().showMessage(summary)
        self.queue_tab.refresh_table()
        if ok:
            self.progress_bar.setValue(100)
        elif "失败" in summary:
            QMessageBox.warning(self, "执行出错", f"{summary}\n\n请查看底部实时日志了解详情。")

    def _append_log(self, text: str) -> None:
        self.log_output.appendPlainText(text)

    def _update_queue_tab_title(self, pending_count: int) -> None:
        idx = self.tabs.indexOf(self.queue_tab)
        if idx >= 0:
            label = f"任务队列 ({pending_count})" if pending_count > 0 else "任务队列 (Queue)"
            self.tabs.setTabText(idx, label)

    # ------------------------------------------------------------------
    # Settings & Helpers
    # ------------------------------------------------------------------
    def _get_last_dir(self) -> str:
        if self.settings.last_dir and Path(self.settings.last_dir).exists():
            return self.settings.last_dir
        return str(Path.home())

    def _set_last_dir(self, path: str) -> None:
        self.settings.last_dir = path

    def _set_priority(self, idx: int) -> None:
        self.settings.priority = idx

    def _on_ios_toggled(self, checked: bool) -> None:
        self.settings.ios_friendly = checked
        if checked and self.act_sbtl.isChecked():
            self.act_sbtl.setChecked(False)

    def _on_sbtl_toggled(self, checked: bool) -> None:
        self.settings.use_sbtl = checked
        if checked and self.act_ios.isChecked():
            self.act_ios.setChecked(False)

    def _open_advanced(self) -> None:
        dlg = AdvancedDialog(self.settings.advanced, self.settings.hint_track, self)
        if dlg.exec():
            self.settings.advanced = dlg.get_options()

    def _toggle_log_panel(self, visible: bool) -> None:
        self.log_container.setVisible(visible)

    def _on_theme_toggled(self, dark: bool) -> None:
        theme = "dark" if dark else "light"
        self._apply_theme(theme)

    def _toggle_theme_button(self) -> None:
        next_dark = self.settings.theme != "dark"
        self.act_theme.setChecked(next_dark)

    def _apply_theme(self, theme: str) -> None:
        self.settings.theme = theme
        QApplication.instance().setStyleSheet(get_stylesheet(theme))
        self.btn_theme.setText("☀ 浅色" if theme == "dark" else "🌙 深色")

    def _apply_always_on_top(self, on_top: bool) -> None:
        self.settings.always_on_top = on_top
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on_top)
        if was_visible:
            self.show()

    def _open_log_file(self, path: Path) -> None:
        if not path.exists():
            QMessageBox.information(self, "提示", f"日志文件尚不存在：\n{path}")
            return
        subprocess.Popen(["notepad.exe", str(path)])

    def _clear_log_files(self) -> None:
        ans = QMessageBox.question(self, "确认清空", "确定要清空 GUI 日志与引擎日志文件吗？")
        if ans != QMessageBox.StandardButton.Yes:
            return
        for p in (get_gui_log_path(), get_mp4box_log_path()):
            try:
                if p.exists():
                    p.unlink()
            except Exception as exc:
                QMessageBox.warning(self, "清理失败", f"无法删除 {p.name}：{exc}")
                return
        self.log_output.clear()
        self.statusBar().showMessage("日志文件已清空", 3000)

    def _revert_defaults(self) -> None:
        ans = QMessageBox.question(self, "恢复默认设置", "确定要将所有选项恢复为默认值吗？")
        if ans != QMessageBox.StandardButton.Yes:
            return
        fresh = AppSettings()
        self.settings.__dict__.update(fresh.__dict__)
        self.act_hint.setChecked(fresh.hint_track)
        self.act_keep_all.setChecked(fresh.keep_all)
        self.act_ios.setChecked(fresh.ios_friendly)
        self.act_sbtl.setChecked(fresh.use_sbtl)
        self.act_save_log.setChecked(fresh.save_log)
        self.act_save_exit.setChecked(fresh.save_on_exit)
        self.act_aot.setChecked(fresh.always_on_top)
        self.act_tray.setChecked(fresh.minimize_to_tray)
        self.act_theme.setChecked(fresh.theme == "dark")
        for act in self._prio_group.actions():
            if act.data() == fresh.priority:
                act.setChecked(True)
        self.statusBar().showMessage("已恢复默认设置", 3000)

    # ------------------------------------------------------------------
    # Tray & Close
    # ------------------------------------------------------------------
    def changeEvent(self, event) -> None:
        if event.type() == event.Type.WindowStateChange and self.isMinimized() and self.settings.minimize_to_tray:
            self.hide()
            self.tray.showMessage(APP_NAME, "已最小化到系统托盘，双击图标可恢复窗口。", QSystemTrayIcon.MessageIcon.Information, 2000)
        super().changeEvent(event)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._restore_from_tray()

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._is_busy():
            ans = QMessageBox.question(self, "任务正在运行", "当前有任务正在执行，确定要中止并退出吗？")
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._abort_worker()
            if self.worker:
                self.worker.wait(3000)

        if self.settings.save_on_exit:
            if not self.isMaximized():
                self.settings.window_width = self.width()
                self.settings.window_height = self.height()
            try:
                self.settings.save()
            except Exception:
                pass
        self.tray.hide()
        event.accept()
        QApplication.instance().quit()
