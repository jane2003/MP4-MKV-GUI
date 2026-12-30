# MP4-mkv gui v1.1.0

基于 **PySide6 (Qt6)** 打造的现代 Windows 11 风格 **MP4 / MKV 双引擎无损封包与分离工具**，将 `MP4Box` 与 `MKVToolNix`（`mkvmerge` / `mkvextract`）整合于一个轻量界面中，无需来回切换软件。

## ✨ 核心特性

- **分离 (Demux) — 自动识别源**：
  - 拖入 `MP4 / M4V / MOV / AVI / 3GP` 等自动调用 `MP4Box` 分离。
  - 拖入 `MKV / MKA / MKS / WebM` 自动调用 `MKVToolNix (mkvmerge -J + mkvextract)` 精准识别 0-based 轨道 ID 与内嵌章节，按原编码无损提取。
  - 支持自由更改输出目录、自动在裸视频流文件名中标记原帧率（如 `_30fps.h264`）。
- **重混 (Mux) — 手动选择输出封装**：
  - 一键切换 **MP4 容器 (`MP4Box`)** 或 **MKV 容器 (`mkvmerge`)**，自动联动输出后缀。
  - **MP4 ASS 硬字幕压制（默认）与软字幕备用**：拖入 MP4/MKV 与 `.ass`/`.ssa`/`.srt` 字幕时，默认调用 `FFmpeg (libass)` 将 ASS 特效完整烧录进 MP4 画面，**保持原分辨率、原帧率与无损音频 (`-c:a copy`)**，无字幕轨时自动无损封装；同时保留 MP4 纯文本软字幕（`sbtl:tx3g`）作为备用选项。
  - **MKV 跨容器直转**：支持直接拖入 MP4（含 YouTube AV1 + Opus）无损转封装为 MKV，完整保留轨道与色彩元数据。
  - 完整支持帧率（FPS）、延迟（ms）、26 种语言、PAR 像素宽高比与轨道名称快捷编辑。
- **分割 (Split) & 合并 (Join) — MP4 / MKV 全支持**：
  - 支持按文件体积、单段时长、起止时间段无损分割（自动识别 MP4 / MKV）。
  - 支持多段视频无损拼接，可手动选择输出 MP4 或 MKV。
- **任务队列与现代体验**：
  - 独立任务队列（暂停 / 继续 / 中止 / 导入导出）、命令行预览编辑、浅色 / 深色模式切换、窗口置顶与系统托盘。

## 📦 下载即用（免安装便携版）

直接前往本仓库右侧 **[Releases](../../releases)** 页面下载 `MP4-mkv-gui-v1.1.0-win64-portable.zip`，解压后双击 `MP4-mkv gui.exe` 即可运行（已内置 `MP4Box.exe`、`mkvmerge.exe`、`mkvextract.exe`、`MediaInfo.dll` 及全部依赖 DLL；MP4 硬字幕压制会自动调用系统 `ffmpeg` 或 `Tools\ffmpeg.exe`）。

## 🛠️ 从源码运行与打包

```bash
pip install -r requirements.txt
python main.py
```

将 `MP4Box.exe`、`mkvmerge.exe`、`mkvextract.exe` 与 `MediaInfo.dll` 放入 `Tools\` 目录后，使用 PyInstaller 打包：

```bash
python -m PyInstaller --noconfirm --clean --onefile --windowed --icon app.ico --add-data "app.ico;." --name "MP4-mkv gui" main.py
```

## 📄 开源协议

本项目 GUI 源码采用 MIT License 发布；内置的 `MP4Box.exe` (GPAC)、`MKVToolNix` (`mkvmerge.exe` / `mkvextract.exe`) 与 `MediaInfo.dll` 遵循各自原有开源协议。
