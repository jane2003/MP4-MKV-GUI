from __future__ import annotations

import shutil
import sys
from pathlib import Path

APP_NAME = "MP4-mkv gui"
APP_VERSION = "1.1.0"
APP_TITLE = f"{APP_NAME}  v{APP_VERSION}"


def get_app_dir() -> Path:
    """Return the portable application root directory (works for both script and frozen exe)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    # src/constants.py -> project root
    return Path(__file__).resolve().parent.parent


def get_tools_dir() -> Path:
    return get_app_dir() / "Tools"


def get_mp4box_path() -> Path:
    return get_tools_dir() / "MP4Box.exe"


def get_mkvmerge_path() -> Path:
    return get_tools_dir() / "mkvmerge.exe"


def get_mkvextract_path() -> Path:
    return get_tools_dir() / "mkvextract.exe"


def get_ffmpeg_path() -> Path | None:
    """Locate ffmpeg.exe: prefer portable Tools/ffmpeg.exe, then system PATH."""
    local = get_tools_dir() / "ffmpeg.exe"
    if local.exists():
        return local
    found = shutil.which("ffmpeg")
    return Path(found) if found else None


def get_mediainfo_dll_path() -> Path:
    return get_tools_dir() / "MediaInfo.dll"


def get_settings_path() -> Path:
    return get_app_dir() / "settings.json"


def get_gui_log_path() -> Path:
    return get_app_dir() / "mp4mkv_gui.log"


def get_mp4box_log_path() -> Path:
    return get_app_dir() / "engine_log.log"


# Supported file filters (MP4 + MKV + common elementary streams)
MUX_FILE_FILTER = (
    "支持的媒体与轨道文件 (*.mp4 *.mkv *.m4v *.m4a *.mka *.mks *.webm *.264 *.h264 *.265 *.h265 *.hevc "
    "*.aac *.ac3 *.eac3 *.dts *.flac *.opus *.mp3 *.wav *.ogg *.srt *.ass *.ssa *.vtt *.sup *.ttxt *.idx "
    "*.avi *.mov *.ts *.m2t *.mpg *.mpeg *.vob *.m1v *.m2v *.263 *.h263 *.cmp *.ivf "
    "*.3gp *.3g2 *.ogm *.xml *.txt *.amr *.awb *.evc *.smv *.qcp *.flv *.f4v);;"
    "所有文件 (*.*)"
)

DEMUX_FILE_FILTER = (
    "支持的容器文件 (*.mp4 *.mkv *.m4v *.m4a *.mka *.webm *.mov *.avi *.ts *.3gp *.3g2);;"
    "MP4 系列 (*.mp4 *.m4v *.m4a *.mov *.3gp *.3g2);;"
    "MKV 系列 (*.mkv *.mka *.mks *.webm);;"
    "所有文件 (*.*)"
)

SPLIT_FILE_FILTER = (
    "支持的视频/音频容器 (*.mp4 *.mkv *.m4a *.m4b *.m4v *.mka *.webm *.mov *.3gp *.3g2);;"
    "所有文件 (*.*)"
)

JOIN_FILE_FILTER = (
    "支持合并的视频文件 (*.mp4 *.mkv *.m4v *.mka *.webm *.mov *.avi *.mpg *.mpeg *.3gp *.3g2);;"
    "所有文件 (*.*)"
)

OUTPUT_FILE_FILTER_MP4 = "MP4 视频 (*.mp4);;3GP 视频 (*.3gp);;3G2 视频 (*.3g2);;M4V 视频 (*.m4v);;M4A 音频 (*.m4a)"
OUTPUT_FILE_FILTER_MKV = "MKV 视频 (*.mkv);;MKA 音频 (*.mka);;WebM 视频 (*.webm)"
OUTPUT_FILE_FILTER = (
    "MP4 视频 (*.mp4);;MKV 视频 (*.mkv);;M4V 视频 (*.m4v);;M4A 音频 (*.m4a);;"
    "MKA 音频 (*.mka);;WebM 视频 (*.webm);;3GP 视频 (*.3gp);;3G2 视频 (*.3g2)"
)

QUEUE_FILE_FILTER = "任务队列文件 (*.mbq *.json);;所有文件 (*.*)"

# Preset FPS options
PRESET_FPS = ["自动 (保持原帧率)", "15", "23.976", "24", "25", "29.970", "30", "50", "59.940", "60"]

# Language options (code, display label) - includes all 26 original languages
LANGUAGES: list[tuple[str, str]] = [
    ("", "未指定 (默认)"),
    ("zh", "中文 (zh)"),
    ("en", "英语 (en)"),
    ("ja", "日语 (ja)"),
    ("ko", "韩语 (ko)"),
    ("fr", "法语 (fr)"),
    ("de", "德语 (de)"),
    ("es", "西班牙语 (es)"),
    ("ru", "俄语 (ru)"),
    ("it", "意大利语 (it)"),
    ("pt", "葡萄牙语 (pt)"),
    ("ar", "阿拉伯语 (ar)"),
    ("vi", "越南语 (vi)"),
    ("nl", "荷兰语 (nl)"),
    ("sv", "瑞典语 (sv)"),
    ("no", "挪威语 (no)"),
    ("da", "丹麦语 (da)"),
    ("cs", "捷克语 (cs)"),
    ("el", "希腊语 (el)"),
    ("hi", "印地语 (hi)"),
    ("hu", "匈牙利语 (hu)"),
    ("hr", "克罗地亚语 (hr)"),
    ("ro", "罗马尼亚语 (ro)"),
    ("ga", "爱尔兰语 (ga)"),
    ("is", "冰岛语 (is)"),
    ("so", "索马里语 (so)"),
    ("zu", "祖鲁语 (zu)"),
]

LANG_CODE_TO_LABEL = {code: label for code, label in LANGUAGES}

# ISO 639-2/B / 639-2/T normalization to 2-letter code used in UI
LANG_3_TO_2: dict[str, str] = {
    "chi": "zh", "zho": "zh",
    "eng": "en",
    "jpn": "ja",
    "kor": "ko",
    "fre": "fr", "fra": "fr",
    "ger": "de", "deu": "de",
    "spa": "es",
    "rus": "ru",
    "ita": "it",
    "por": "pt",
    "ara": "ar",
    "vie": "vi",
    "dut": "nl", "nld": "nl",
    "swe": "sv",
    "nor": "no",
    "dan": "da",
    "cze": "cs", "ces": "cs",
    "gre": "el", "ell": "el",
    "hin": "hi",
    "hun": "hu",
    "hrv": "hr",
    "rum": "ro", "ron": "ro",
    "gle": "ga",
    "ice": "is", "isl": "is",
    "som": "so",
    "zul": "zu",
}

# PAR presets (value passed to :par=, display label)
PAR_PRESETS: list[tuple[str, str]] = [
    ("", "不更改 (No Change)"),
    ("1:1", "1:1 (正方形像素)"),
    ("40:33", "16:9 NTSC (40:33)"),
    ("10:11", "4:3 NTSC (10:11)"),
    ("16:11", "16:9 PAL (16:11)"),
    ("12:11", "4:3 PAL (12:11)"),
    ("2.35:1", "2.35:1 (宽银幕)"),
]

# Windows process priority levels
PRIORITY_LEVELS: list[tuple[int, str, int]] = [
    (0, "空闲 (Idle)", 0x00000040),
    (1, "低于正常 (Below Normal)", 0x00004000),
    (2, "正常 (Normal)", 0x00000020),
    (3, "高于正常 (Above Normal)", 0x00008000),
    (4, "高 (High)", 0x00000080),
    (5, "实时 (Realtime)", 0x00000100),
]

MKV_EXTENSIONS = {".mkv", ".mka", ".mks", ".mk3d", ".webm"}
MP4_OUTPUT_EXTENSIONS = {".mp4", ".m4v", ".m4a", ".3gp", ".3g2"}
SUBTITLE_EXTENSIONS = {".srt", ".ttxt", ".idx", ".sub", ".ass", ".ssa", ".vtt", ".sup"}
CHAPTER_EXTENSIONS = {".xml", ".txt", ".ogm", ".ogg", ".chap"}
AUDIO_EXTENSIONS = {
    ".aac", ".ac3", ".eac3", ".mp3", ".mp2", ".m4a", ".mka", ".amr", ".awb",
    ".evc", ".smv", ".qcp", ".wav", ".flac", ".opus", ".dts", ".thd",
}
VIDEO_EXTENSIONS = {
    ".264", ".h264", ".265", ".h265", ".hevc", ".m4v", ".m1v", ".m2v",
    ".263", ".h263", ".26l", ".h26l", ".cmp", ".ivf",
}
CONTAINER_EXTENSIONS = {
    ".mp4", ".mov", ".avi", ".ts", ".m2t", ".mpg", ".mpeg", ".vob",
    ".3gp", ".3g2", ".flv", ".f4v", ".mkv", ".mka", ".mks", ".mk3d", ".webm",
}
