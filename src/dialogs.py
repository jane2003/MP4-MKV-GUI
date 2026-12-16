from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .constants import (
    APP_NAME,
    APP_VERSION,
    get_mediainfo_dll_path,
    get_mkvextract_path,
    get_mkvmerge_path,
    get_mp4box_path,
)
from .mediainfo_wrapper import MediaInfoBridge
from .settings import AdvancedOptions


class AdvancedDialog(QDialog):
    """Complete replacement for original frmAdvanced (General / Importing / Hinting)."""

    def __init__(self, opts: AdvancedOptions, hint_enabled: bool, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("高级选项 (Advanced Options)")
        self.resize(700, 620)
        self._opts = opts
        self._hint_enabled = hint_enabled
        self._build_ui()
        self._load_values(opts)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(12)

        # 1. General
        grp_gen = QGroupBox("常规 (General)")
        g_gen = QGridLayout(grp_gen)
        g_gen.setVerticalSpacing(8)

        self.chk_tight = QCheckBox("-tight（按采样紧凑交错排列，优化流式加载）")
        self.chk_flat = QCheckBox("-flat（扁平存储，不创建临时文件）")
        self.chk_no_iod = QCheckBox("-no-iod（移除 InitialObjectDescriptor）")
        self.chk_no_sys = QCheckBox("-no-sys（移除所有 MPEG-4 系统轨道）")

        g_gen.addWidget(self.chk_tight, 0, 0)
        g_gen.addWidget(self.chk_flat, 0, 1)
        g_gen.addWidget(self.chk_no_iod, 1, 0)
        g_gen.addWidget(self.chk_no_sys, 1, 1)

        fmt_row = QHBoxLayout()
        fmt_row.addWidget(QLabel("封装标准："))
        self.rdo_none = QRadioButton("无 (None)")
        self.rdo_isma = QRadioButton("ISMA (-isma)")
        self.rdo_3gp = QRadioButton("3GP (-3gp)")
        fmt_row.addWidget(self.rdo_none)
        fmt_row.addWidget(self.rdo_isma)
        fmt_row.addWidget(self.rdo_3gp)
        fmt_row.addStretch()
        g_gen.addLayout(fmt_row, 2, 0, 1, 2)

        cprt_row = QHBoxLayout()
        self.chk_cprt = QCheckBox("版权信息 (-cprt)：")
        self.txt_cprt = QLineEdit()
        self.txt_cprt.setPlaceholderText("例如：Copyright 2026, My Studio")
        self.chk_cprt.toggled.connect(self.txt_cprt.setEnabled)
        cprt_row.addWidget(self.chk_cprt)
        cprt_row.addWidget(self.txt_cprt, 1)
        g_gen.addLayout(cprt_row, 3, 0, 1, 2)

        layout.addWidget(grp_gen)

        # 2. Importing
        grp_imp = QGroupBox("导入选项 (Importing)")
        g_imp = QGridLayout(grp_imp)
        g_imp.setVerticalSpacing(8)

        self.chk_dref = QCheckBox("-dref（保留外部数据引用而不复制）")
        self.chk_nodrop = QCheckBox("-nodrop（强制恒定帧率，不丢弃重复帧）")
        self.chk_sbr = QCheckBox("-sbr（隐式 HE-AAC / SBR 音频信号）")
        self.chk_sbrx = QCheckBox("-sbrx（显式 HE-AAC / SBR 音频信号）")
        self.chk_packed = QCheckBox("-packed（AVI Packed Bitstream 兼容导入）")
        self.chk_mpeg4 = QCheckBox("-mpeg4（强制使用 MPEG-4 流描述语法）")

        g_imp.addWidget(self.chk_dref, 0, 0)
        g_imp.addWidget(self.chk_nodrop, 0, 1)
        g_imp.addWidget(self.chk_sbr, 1, 0)
        g_imp.addWidget(self.chk_sbrx, 1, 1)
        g_imp.addWidget(self.chk_packed, 2, 0)
        g_imp.addWidget(self.chk_mpeg4, 2, 1)

        agg_row = QHBoxLayout()
        self.chk_agg = QCheckBox("-agg（聚合音频帧数，适用于 3GP AMR/QCELP，1~15）：")
        self.num_agg = QSpinBox()
        self.num_agg.setRange(1, 15)
        self.chk_agg.toggled.connect(self.num_agg.setEnabled)
        agg_row.addWidget(self.chk_agg)
        agg_row.addWidget(self.num_agg)
        agg_row.addStretch()
        g_imp.addLayout(agg_row, 3, 0, 1, 2)

        layout.addWidget(grp_imp)

        # 3. Hinting
        grp_hint = QGroupBox("流媒体提示轨选项 (Hinting — 需在“选项”菜单启用 Hint For RTP/RTSP)")
        grp_hint.setEnabled(self._hint_enabled)
        g_hint = QGridLayout(grp_hint)
        g_hint.setVerticalSpacing(8)

        self.chk_mtu = QCheckBox("-mtu (字节)：")
        self.num_mtu = QSpinBox()
        self.num_mtu.setRange(64, 65535)
        self.chk_mtu.toggled.connect(self.num_mtu.setEnabled)

        self.chk_multi = QCheckBox("-multi (毫秒)：")
        self.num_multi = QSpinBox()
        self.num_multi.setRange(1, 60000)
        self.chk_multi.toggled.connect(self.num_multi.setEnabled)

        self.chk_rate = QCheckBox("-rate (Hz)：")
        self.num_rate = QSpinBox()
        self.num_rate.setRange(1000, 1000000)
        self.chk_rate.toggled.connect(self.num_rate.setEnabled)

        r0 = QHBoxLayout()
        r0.addWidget(self.chk_mtu)
        r0.addWidget(self.num_mtu)
        r0.addSpacing(12)
        r0.addWidget(self.chk_multi)
        r0.addWidget(self.num_multi)
        r0.addSpacing(12)
        r0.addWidget(self.chk_rate)
        r0.addWidget(self.num_rate)
        r0.addStretch()
        g_hint.addLayout(r0, 0, 0, 1, 2)

        self.chk_copy = QCheckBox("-copy（复制提示数据到提示轨）")
        self.chk_unhint = QCheckBox("-unhint（重新提示前移除已有提示轨）")
        self.chk_hint_mpeg4 = QCheckBox("-mpeg4（使用 MPEG-4 通用负载）")
        self.chk_latm = QCheckBox("-latm（MPEG-4 AAC 使用 LATM 负载）")
        self.chk_static = QCheckBox("-static（使用静态 RTP 负载 ID）")
        self.chk_ocr = QCheckBox("-ocr（同步流时钟参考）")
        self.chk_iod = QCheckBox("-iod（禁用 SDP 中 ISMA IOD 生成）")
        self.chk_rap = QCheckBox("-rap（在负载中标记随机访问点）")
        self.chk_size = QCheckBox("-size（在负载中标记 AU 大小）")
        self.chk_idx = QCheckBox("-idx（在负载中标记 AU 序号）")

        hint_checks = [
            self.chk_copy, self.chk_unhint,
            self.chk_hint_mpeg4, self.chk_latm,
            self.chk_static, self.chk_ocr,
            self.chk_iod, self.chk_rap,
            self.chk_size, self.chk_idx,
        ]
        for i, cb in enumerate(hint_checks):
            g_hint.addWidget(cb, 1 + i // 2, i % 2)

        layout.addWidget(grp_hint)
        layout.addStretch()

        scroll.setWidget(container)
        root.addWidget(scroll, 1)

        # Bottom buttons
        btn_row = QHBoxLayout()
        btn_defaults = QPushButton("恢复默认 (Defaults)")
        btn_defaults.clicked.connect(lambda: self._load_values(AdvancedOptions()))
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("确定保存")
        btn_ok.setObjectName("PrimaryButton")
        btn_ok.clicked.connect(self.accept)

        btn_row.addWidget(btn_defaults)
        btn_row.addStretch()
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        root.addLayout(btn_row)

    def _load_values(self, o: AdvancedOptions) -> None:
        self.chk_tight.setChecked(o.tight)
        self.chk_flat.setChecked(o.flat)
        self.chk_no_iod.setChecked(o.no_iod)
        self.chk_no_sys.setChecked(o.no_sys)
        if o.format_mode == "isma":
            self.rdo_isma.setChecked(True)
        elif o.format_mode == "3gp":
            self.rdo_3gp.setChecked(True)
        else:
            self.rdo_none.setChecked(True)
        self.chk_cprt.setChecked(o.cprt_enabled)
        self.txt_cprt.setText(o.cprt_text)
        self.txt_cprt.setEnabled(o.cprt_enabled)

        self.chk_dref.setChecked(o.dref)
        self.chk_nodrop.setChecked(o.nodrop)
        self.chk_sbr.setChecked(o.sbr)
        self.chk_sbrx.setChecked(o.sbrx)
        self.chk_packed.setChecked(o.packed)
        self.chk_mpeg4.setChecked(o.mpeg4)
        self.chk_agg.setChecked(o.agg_enabled)
        self.num_agg.setValue(o.agg_value)
        self.num_agg.setEnabled(o.agg_enabled)

        self.chk_mtu.setChecked(o.mtu_enabled)
        self.num_mtu.setValue(o.mtu_value)
        self.num_mtu.setEnabled(o.mtu_enabled)
        self.chk_multi.setChecked(o.multi_enabled)
        self.num_multi.setValue(o.multi_value)
        self.num_multi.setEnabled(o.multi_enabled)
        self.chk_rate.setChecked(o.rate_enabled)
        self.num_rate.setValue(o.rate_value)
        self.num_rate.setEnabled(o.rate_enabled)
        self.chk_copy.setChecked(o.copy)
        self.chk_unhint.setChecked(o.unhint)
        self.chk_hint_mpeg4.setChecked(o.hint_mpeg4)
        self.chk_latm.setChecked(o.latm)
        self.chk_static.setChecked(o.hint_static)
        self.chk_ocr.setChecked(o.ocr)
        self.chk_iod.setChecked(o.iod)
        self.chk_rap.setChecked(o.rap)
        self.chk_size.setChecked(o.size)
        self.chk_idx.setChecked(o.idx)

    def get_options(self) -> AdvancedOptions:
        fmt = "isma" if self.rdo_isma.isChecked() else ("3gp" if self.rdo_3gp.isChecked() else "none")
        return AdvancedOptions(
            tight=self.chk_tight.isChecked(),
            flat=self.chk_flat.isChecked(),
            no_iod=self.chk_no_iod.isChecked(),
            no_sys=self.chk_no_sys.isChecked(),
            format_mode=fmt,
            cprt_enabled=self.chk_cprt.isChecked(),
            cprt_text=self.txt_cprt.text().strip(),
            dref=self.chk_dref.isChecked(),
            nodrop=self.chk_nodrop.isChecked(),
            sbr=self.chk_sbr.isChecked(),
            sbrx=self.chk_sbrx.isChecked(),
            packed=self.chk_packed.isChecked(),
            mpeg4=self.chk_mpeg4.isChecked(),
            agg_enabled=self.chk_agg.isChecked(),
            agg_value=self.num_agg.value(),
            mtu_enabled=self.chk_mtu.isChecked(),
            mtu_value=self.num_mtu.value(),
            multi_enabled=self.chk_multi.isChecked(),
            multi_value=self.num_multi.value(),
            rate_enabled=self.chk_rate.isChecked(),
            rate_value=self.num_rate.value(),
            copy=self.chk_copy.isChecked(),
            unhint=self.chk_unhint.isChecked(),
            hint_mpeg4=self.chk_hint_mpeg4.isChecked(),
            latm=self.chk_latm.isChecked(),
            hint_static=self.chk_static.isChecked(),
            ocr=self.chk_ocr.isChecked(),
            iod=self.chk_iod.isChecked(),
            rap=self.chk_rap.isChecked(),
            size=self.chk_size.isChecked(),
            idx=self.chk_idx.isChecked(),
        )


class CommandLineDialog(QDialog):
    """Preview, copy, or edit and run raw MP4Box command lines."""

    def __init__(self, command_text: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("命令行预览与编辑 (Command Line)")
        self.resize(720, 320)
        self.run_requested = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        hint = QLabel("下方是即将发送给底层引擎 (MP4Box / MKVToolNix) 的完整命令（每行一条命令）。你可以直接复制，或手动编辑后立即执行：")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.editor = QPlainTextEdit()
        self.editor.setObjectName("LogOutput")
        self.editor.setPlainText(command_text)
        layout.addWidget(self.editor, 1)

        btn_row = QHBoxLayout()
        btn_copy = QPushButton("复制命令 (Copy)")
        btn_copy.clicked.connect(self._copy)
        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.reject)
        btn_run = QPushButton("立即执行 (Run)")
        btn_run.setObjectName("PrimaryButton")
        btn_run.clicked.connect(self._run)

        btn_row.addWidget(btn_copy)
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        btn_row.addWidget(btn_run)
        layout.addLayout(btn_row)

    def _copy(self) -> None:
        QApplication.clipboard().setText(self.editor.toPlainText())

    def _run(self) -> None:
        self.run_requested = True
        self.accept()

    def get_command_lines(self) -> list[str]:
        return [line.strip() for line in self.editor.toPlainText().splitlines() if line.strip()]


class AboutDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"关于 {APP_NAME}")
        self.resize(520, 340)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        title = QLabel(f"<h2 style='margin:0'>{APP_NAME} v{APP_VERSION}</h2>")
        subtitle = QLabel("现代 Win11 风格 MP4 / MKV 双引擎无损封包与分离工具")
        subtitle.setObjectName("MutedLabel")

        mp4box = get_mp4box_path()
        mkvmerge = get_mkvmerge_path()
        mkvextract = get_mkvextract_path()
        mediainfo = get_mediainfo_dll_path()
        mi_ok = MediaInfoBridge.instance().available

        info = QLabel(
            f"<b>MP4Box.exe (MP4 引擎)：</b>{'✅ 已就绪' if mp4box.exists() else '❌ 缺失'}<br>"
            f"<span style='font-size:11px;color:#777'>{mp4box}</span><br><br>"
            f"<b>mkvmerge.exe (MKV 混流/分割/合并)：</b>{'✅ 已就绪' if mkvmerge.exists() else '❌ 缺失'}<br>"
            f"<span style='font-size:11px;color:#777'>{mkvmerge}</span><br><br>"
            f"<b>mkvextract.exe (MKV 分离)：</b>{'✅ 已就绪' if mkvextract.exists() else '❌ 缺失'}<br>"
            f"<span style='font-size:11px;color:#777'>{mkvextract}</span><br><br>"
            f"<b>MediaInfo.dll：</b>{'✅ 已就绪 (64-bit 原生调用)' if mi_ok else '❌ 未加载'}<br>"
            f"<span style='font-size:11px;color:#777'>{mediainfo}</span>"
        )
        info.setTextFormat(Qt.TextFormat.RichText)
        info.setWordWrap(True)

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(6)
        layout.addWidget(info)
        layout.addStretch()

        btn_ok = QPushButton("确定")
        btn_ok.setObjectName("PrimaryButton")
        btn_ok.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(btn_ok)
        layout.addLayout(row)
