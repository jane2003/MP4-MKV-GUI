from __future__ import annotations

import ctypes
import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .constants import (
    AUDIO_EXTENSIONS,
    CHAPTER_EXTENSIONS,
    LANG_3_TO_2,
    MKV_EXTENSIONS,
    SUBTITLE_EXTENSIONS,
    VIDEO_EXTENSIONS,
    get_mediainfo_dll_path,
    get_mkvmerge_path,
)


class StreamKind:
    GENERAL = 0
    VIDEO = 1
    AUDIO = 2
    TEXT = 3
    CHAPTERS = 4
    IMAGE = 5
    MENU = 6


class InfoKind:
    NAME = 0
    TEXT = 1
    MEASURE = 2
    OPTIONS = 3
    NAME_TEXT = 4
    MEASURE_TEXT = 5
    INFO = 6
    HOWTO = 7


def guess_mkv_extract_ext(codec_id: str, kind: str) -> str:
    """Map Matroska CodecID to the standard lossless mkvextract file extension."""
    cid = (codec_id or "").upper()
    if kind == "video":
        if "AVC" in cid or "H264" in cid:
            return ".h264"
        if "HEVC" in cid or "H265" in cid:
            return ".hevc"
        if "MPEG4/ISO/ASP" in cid or "MPEG4/ISO/SP" in cid or "MPEG4/ISO/AP" in cid:
            return ".m4v"
        if "MPEG1" in cid or "MPEG2" in cid:
            return ".m2v"
        if "VP8" in cid or "VP9" in cid or "AV1" in cid:
            return ".ivf"
        if "MS/VFW/FOURCC" in cid:
            return ".avi"
        if "THEORA" in cid:
            return ".ogg"
        return ".h264"
    if kind == "audio":
        if cid.startswith("A_AAC"):
            return ".aac"
        if cid == "A_AC3":
            return ".ac3"
        if cid == "A_EAC3":
            return ".eac3"
        if cid.startswith("A_DTS"):
            return ".dts"
        if cid == "A_MPEG/L3":
            return ".mp3"
        if cid == "A_MPEG/L2":
            return ".mp2"
        if cid == "A_MPEG/L1":
            return ".mp1"
        if cid == "A_FLAC":
            return ".flac"
        if cid == "A_OPUS":
            return ".opus"
        if cid == "A_VORBIS":
            return ".ogg"
        if cid == "A_TRUEHD":
            return ".thd"
        if cid.startswith("A_PCM"):
            return ".wav"
        if cid == "A_ALAC":
            return ".caf"
        return ".mka"
    if kind == "text":
        if "UTF8" in cid or "SRT" in cid:
            return ".srt"
        if "ASS" in cid:
            return ".ass"
        if "SSA" in cid:
            return ".ssa"
        if "WEBVTT" in cid:
            return ".vtt"
        if "PGS" in cid:
            return ".sup"
        if "VOBSUB" in cid:
            return ".idx"
        if "USF" in cid:
            return ".usf"
        return ".mks"
    if kind == "chapter":
        return ".xml"
    return ".bin"


def normalize_lang_code(raw: str) -> str:
    """Convert 3-letter ISO-639-2 or tag like 'zh-CN' to 2-letter UI code."""
    if not raw:
        return ""
    code = raw.strip().lower().split("-")[0].split("_")[0]
    if code in ("und", "zxx", "mul"):
        return ""
    return LANG_3_TO_2.get(code, code if len(code) == 2 else "")


def probe_mkvmerge_json(file_path: str) -> dict | None:
    """Run `mkvmerge -J <file>` and return parsed JSON metadata, or None on failure."""
    mkvmerge = get_mkvmerge_path()
    if not mkvmerge.exists():
        return None
    try:
        proc = subprocess.run(
            [str(mkvmerge), "-J", file_path],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=15,
        )
        if proc.returncode not in (0, 1):
            return None
        text = proc.stdout.decode("utf-8", errors="replace")
        return json.loads(text)
    except Exception:
        return None


@dataclass
class MediaTrack:
    file_path: str
    kind: str  # "video" | "audio" | "text" | "chapter"
    track_id: str = "1"
    stream_index: int = 0
    format_name: str = ""
    format_info: str = ""
    codec_profile: str = ""
    duration_ms: int = 0
    duration_str: str = ""
    fps: str = ""
    bitrate_str: str = ""
    width: str = ""
    height: str = ""
    channels: str = ""
    sampling_rate: str = ""
    lang_code: str = ""
    title: str = ""
    delay_ms: int = 0
    par: str = ""
    container_format: str = ""
    demux_mode: str = "raw"  # "raw" | "aviraw_video" | "aviraw_audio" | "srt" | "mkv_track" | "mkv_chapters"
    mkv_track_id: Optional[int] = None
    codec_id: str = ""
    mkv_ext: str = ""

    @property
    def resolution(self) -> str:
        if self.width and self.height:
            return f"{self.width}x{self.height}"
        return ""

    @property
    def summary(self) -> str:
        parts: list[str] = []
        if self.kind == "video":
            fmt = self.format_name or "Video"
            if self.codec_profile:
                fmt = f"{fmt} ({self.codec_profile})"
            parts.append(fmt)
            if self.resolution:
                parts.append(f"{self.width} x {self.height}")
            if self.fps:
                parts.append(f"{self.fps} fps")
            if self.bitrate_str:
                parts.append(self.bitrate_str)
            if self.duration_str:
                parts.append(self.duration_str)
        elif self.kind == "audio":
            fmt = self.format_name or "Audio"
            if self.codec_profile:
                fmt = f"{fmt} ({self.codec_profile})"
            parts.append(fmt)
            if self.channels:
                parts.append(self.channels)
            if self.sampling_rate:
                parts.append(self.sampling_rate)
            if self.bitrate_str:
                parts.append(self.bitrate_str)
            if self.duration_str:
                parts.append(self.duration_str)
        elif self.kind == "text":
            parts.append(self.format_name or "字幕")
            if self.format_info:
                parts.append(self.format_info)
            if self.title:
                parts.append(self.title)
        elif self.kind == "chapter":
            parts.append(self.format_info or "章节文件 (Chapter)")
        return " · ".join([p for p in parts if p])

    @property
    def kind_label(self) -> str:
        return {
            "video": "视频",
            "audio": "音频",
            "text": "字幕",
            "chapter": "章节",
        }.get(self.kind, self.kind)


@dataclass
class MediaFileInfo:
    file_path: str
    file_size_bytes: int = 0
    container_format: str = ""
    duration_ms: int = 0
    duration_str: str = ""
    tracks: list[MediaTrack] = field(default_factory=list)
    error: str = ""

    @property
    def video_tracks(self) -> list[MediaTrack]:
        return [t for t in self.tracks if t.kind == "video"]

    @property
    def audio_tracks(self) -> list[MediaTrack]:
        return [t for t in self.tracks if t.kind == "audio"]

    @property
    def text_tracks(self) -> list[MediaTrack]:
        return [t for t in self.tracks if t.kind == "text"]

    @property
    def is_mkv(self) -> bool:
        ext = Path(self.file_path).suffix.lower()
        return ext in MKV_EXTENSIONS or self.container_format.upper() in {"MATROSKA", "WEBM"}


class MediaInfoBridge:
    """Native ctypes wrapper around Tools/MediaInfo.dll (64-bit Unicode API) + mkvmerge -J for MKV."""

    _instance: Optional["MediaInfoBridge"] = None

    def __init__(self, dll_path: Path | None = None) -> None:
        self.dll_path = dll_path or get_mediainfo_dll_path()
        self._dll = None
        self._load_error = ""
        self._load()

    @classmethod
    def instance(cls) -> "MediaInfoBridge":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _load(self) -> None:
        if not self.dll_path.exists():
            self._load_error = f"未找到 MediaInfo.dll：{self.dll_path}"
            return
        try:
            dll = ctypes.WinDLL(str(self.dll_path))
            dll.MediaInfo_New.restype = ctypes.c_void_p
            dll.MediaInfo_New.argtypes = []

            dll.MediaInfo_Delete.restype = None
            dll.MediaInfo_Delete.argtypes = [ctypes.c_void_p]

            dll.MediaInfo_Open.restype = ctypes.c_size_t
            dll.MediaInfo_Open.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]

            dll.MediaInfo_Close.restype = None
            dll.MediaInfo_Close.argtypes = [ctypes.c_void_p]

            dll.MediaInfo_Count_Get.restype = ctypes.c_size_t
            dll.MediaInfo_Count_Get.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t]

            dll.MediaInfo_Get.restype = ctypes.c_wchar_p
            dll.MediaInfo_Get.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                ctypes.c_size_t,
                ctypes.c_wchar_p,
                ctypes.c_int,
                ctypes.c_int,
            ]
            self._dll = dll
        except Exception as exc:
            self._load_error = f"加载 MediaInfo.dll 失败：{exc}"

    @property
    def available(self) -> bool:
        return self._dll is not None

    def _get(self, handle: int, stream_kind: int, stream_num: int, param: str) -> str:
        val = self._dll.MediaInfo_Get(handle, stream_kind, stream_num, param, InfoKind.TEXT, InfoKind.NAME)
        return (val or "").strip()

    def analyze(self, file_path: str) -> MediaFileInfo:
        p = Path(file_path)
        info = MediaFileInfo(file_path=str(p))
        if not p.exists():
            info.error = "文件不存在"
            return info
        info.file_size_bytes = p.stat().st_size
        ext = p.suffix.lower()

        # Direct subtitle / chapter files
        if ext in SUBTITLE_EXTENSIONS:
            if ext == ".sub":
                idx_pair = p.with_suffix(".idx")
                if idx_pair.exists():
                    info.error = "请加载对应的 .idx 文件而不是 .sub 文件。"
                    return info
            fmt_map = {
                ".srt": ("SRT", "SubRip 文本字幕"),
                ".ttxt": ("TTXT", "GPAC Timed Text 字幕"),
                ".idx": ("IDX/SUB", "VobSub DVD 字幕"),
                ".ass": ("ASS", "Advanced SubStation Alpha 字幕"),
                ".ssa": ("SSA", "SubStation Alpha 字幕"),
                ".vtt": ("VTT", "WebVTT 字幕"),
                ".sup": ("PGS", "Blu-ray PGS 图形字幕"),
            }
            fname, finfo = fmt_map.get(ext, (ext.lstrip(".").upper(), "字幕文件"))
            info.container_format = fname
            info.tracks.append(
                MediaTrack(
                    file_path=str(p),
                    kind="text",
                    track_id="1",
                    format_name=fname,
                    format_info=finfo,
                    container_format=fname,
                )
            )
            return info

        if ext in CHAPTER_EXTENSIONS:
            info.container_format = ext.lstrip(".").upper()
            info.tracks.append(
                MediaTrack(
                    file_path=str(p),
                    kind="chapter",
                    track_id="1",
                    format_name=ext.lstrip(".").upper(),
                    format_info="章节文件 (Chapter)",
                    container_format=ext.lstrip(".").upper(),
                )
            )
            return info

        # Run MediaInfo first (gives duration, bitrates, exact FPS, container format)
        mi_video: list[MediaTrack] = []
        mi_audio: list[MediaTrack] = []
        mi_text: list[MediaTrack] = []
        container_fmt = ""

        if self.available:
            handle = self._dll.MediaInfo_New()
            try:
                self._dll.MediaInfo_Open(handle, str(p))
                container_fmt = self._get(handle, StreamKind.GENERAL, 0, "Format")
                info.container_format = container_fmt
                dur_raw = self._get(handle, StreamKind.GENERAL, 0, "Duration")
                info.duration_ms = self._parse_int(dur_raw)
                info.duration_str = self._get(handle, StreamKind.GENERAL, 0, "Duration/String")

                is_avi = container_fmt.upper() == "AVI" or ext == ".avi"

                # Video tracks
                v_count = self._dll.MediaInfo_Count_Get(handle, StreamKind.VIDEO, ctypes.c_size_t(-1))
                for i in range(v_count):
                    tid = self._get(handle, StreamKind.VIDEO, i, "ID") or str(i + 1)
                    fmt = self._get(handle, StreamKind.VIDEO, i, "Format")
                    if fmt == "MPEG-4 Visual":
                        codec_id = self._get(handle, StreamKind.VIDEO, i, "CodecID/Hint")
                        if codec_id:
                            fmt = codec_id
                    dur_ms = self._parse_int(self._get(handle, StreamKind.VIDEO, i, "Duration")) or info.duration_ms
                    mi_video.append(
                        MediaTrack(
                            file_path=str(p),
                            kind="video",
                            track_id=tid,
                            stream_index=i,
                            format_name=fmt or "Video",
                            format_info=self._get(handle, StreamKind.VIDEO, i, "Format/Info"),
                            codec_profile=self._get(handle, StreamKind.VIDEO, i, "Codec_Profile"),
                            duration_ms=dur_ms,
                            duration_str=self._get(handle, StreamKind.VIDEO, i, "Duration/String") or info.duration_str,
                            fps=self._get(handle, StreamKind.VIDEO, i, "FrameRate"),
                            bitrate_str=self._get(handle, StreamKind.VIDEO, i, "BitRate/String"),
                            width=self._get(handle, StreamKind.VIDEO, i, "Width"),
                            height=self._get(handle, StreamKind.VIDEO, i, "Height"),
                            lang_code=normalize_lang_code(self._get(handle, StreamKind.VIDEO, i, "Language/String2")),
                            title=self._get(handle, StreamKind.VIDEO, i, "Title"),
                            container_format=container_fmt,
                            demux_mode="aviraw_video" if is_avi else "raw",
                        )
                    )

                # Audio tracks
                a_count = self._dll.MediaInfo_Count_Get(handle, StreamKind.AUDIO, ctypes.c_size_t(-1))
                for i in range(a_count):
                    tid = self._get(handle, StreamKind.AUDIO, i, "ID") or str(v_count + i + 1)
                    fmt = self._get(handle, StreamKind.AUDIO, i, "Format")
                    if fmt == "MPEG Audio":
                        fmt = "MP3"
                    dur_ms = self._parse_int(self._get(handle, StreamKind.AUDIO, i, "Duration")) or info.duration_ms
                    mi_audio.append(
                        MediaTrack(
                            file_path=str(p),
                            kind="audio",
                            track_id=tid,
                            stream_index=i,
                            format_name=fmt or "Audio",
                            format_info=self._get(handle, StreamKind.AUDIO, i, "Format/Info"),
                            codec_profile=self._get(handle, StreamKind.AUDIO, i, "Codec_Profile"),
                            duration_ms=dur_ms,
                            duration_str=self._get(handle, StreamKind.AUDIO, i, "Duration/String") or info.duration_str,
                            bitrate_str=self._get(handle, StreamKind.AUDIO, i, "BitRate/String"),
                            channels=self._get(handle, StreamKind.AUDIO, i, "Channel(s)/String"),
                            sampling_rate=self._get(handle, StreamKind.AUDIO, i, "SamplingRate/String"),
                            lang_code=normalize_lang_code(self._get(handle, StreamKind.AUDIO, i, "Language/String2")),
                            title=self._get(handle, StreamKind.AUDIO, i, "Title"),
                            container_format=container_fmt,
                            demux_mode="aviraw_audio" if is_avi else "raw",
                        )
                    )

                # Text / Subtitle tracks
                t_count = self._dll.MediaInfo_Count_Get(handle, StreamKind.TEXT, ctypes.c_size_t(-1))
                for i in range(t_count):
                    tid = self._get(handle, StreamKind.TEXT, i, "ID") or str(v_count + a_count + i + 1)
                    fmt = self._get(handle, StreamKind.TEXT, i, "Format") or "Text"
                    is_timed_text = "TIMED TEXT" in fmt.upper() or "TX3G" in fmt.upper() or fmt.upper() == "UTF-8"
                    mi_text.append(
                        MediaTrack(
                            file_path=str(p),
                            kind="text",
                            track_id=tid,
                            stream_index=i,
                            format_name=fmt,
                            format_info=self._get(handle, StreamKind.TEXT, i, "Format/Info"),
                            lang_code=normalize_lang_code(self._get(handle, StreamKind.TEXT, i, "Language/String2")),
                            title=self._get(handle, StreamKind.TEXT, i, "Title"),
                            container_format=container_fmt,
                            demux_mode="srt" if is_timed_text else "raw",
                        )
                    )
            finally:
                self._dll.MediaInfo_Close(handle)
                self._dll.MediaInfo_Delete(handle)

        # If Matroska / WebM, use mkvmerge -J to get exact 0-based track IDs & CodecIDs
        is_mkv_container = ext in MKV_EXTENSIONS or container_fmt.upper() in {"MATROSKA", "WEBM"}
        if is_mkv_container:
            mkv_data = probe_mkvmerge_json(str(p))
            if mkv_data and mkv_data.get("container", {}).get("recognized"):
                self._populate_from_mkvmerge(info, mkv_data, mi_video, mi_audio, mi_text)
                return info

        if not self.available and not is_mkv_container:
            info.error = self._load_error or "MediaInfo.dll 不可用"
            return info

        info.tracks.extend(mi_video)
        info.tracks.extend(mi_audio)
        info.tracks.extend(mi_text)

        # Fallback for raw elementary streams if legacy MediaInfo.dll missed them
        if not info.tracks:
            if ext in VIDEO_EXTENSIONS:
                info.tracks.append(
                    MediaTrack(
                        file_path=str(p),
                        kind="video",
                        track_id="1",
                        format_name=ext.lstrip(".").upper(),
                        container_format=info.container_format or ext.lstrip(".").upper(),
                    )
                )
            elif ext in AUDIO_EXTENSIONS:
                info.tracks.append(
                    MediaTrack(
                        file_path=str(p),
                        kind="audio",
                        track_id="1",
                        format_name=ext.lstrip(".").upper(),
                        container_format=info.container_format or ext.lstrip(".").upper(),
                    )
                )

        return info

    def _populate_from_mkvmerge(
        self,
        info: MediaFileInfo,
        mkv_data: dict,
        mi_video: list[MediaTrack],
        mi_audio: list[MediaTrack],
        mi_text: list[MediaTrack],
    ) -> None:
        container_type = mkv_data.get("container", {}).get("type", "Matroska")
        if not info.container_format:
            info.container_format = container_type

        c_props = mkv_data.get("container", {}).get("properties", {})
        if not info.duration_ms and c_props.get("duration"):
            info.duration_ms = int(c_props["duration"] // 1_000_000)
            info.duration_str = self._format_duration_ms(info.duration_ms)

        v_idx = a_idx = t_idx = 0
        for raw_t in mkv_data.get("tracks", []):
            raw_type = raw_t.get("type", "")
            tid_int = int(raw_t.get("id", 0))
            codec_name = raw_t.get("codec", "")
            props = raw_t.get("properties", {}) or {}
            codec_id = props.get("codec_id", "")
            lang = normalize_lang_code(props.get("language_ietf") or props.get("language", ""))
            title = props.get("track_name", "") or ""

            if raw_type == "video":
                mi_ref = mi_video[v_idx] if v_idx < len(mi_video) else None
                w, h = "", ""
                px = props.get("pixel_dimensions", "")
                if "x" in px:
                    w, h = px.split("x", 1)
                fps = mi_ref.fps if (mi_ref and mi_ref.fps) else ""
                if not fps and props.get("default_duration"):
                    dd = props["default_duration"]
                    if dd > 0:
                        fps_val = 1_000_000_000.0 / dd
                        fps = f"{fps_val:.3f}".rstrip("0").rstrip(".")
                track = MediaTrack(
                    file_path=info.file_path,
                    kind="video",
                    track_id=str(tid_int),
                    stream_index=v_idx,
                    format_name=(mi_ref.format_name if mi_ref else codec_name) or "Video",
                    format_info=mi_ref.format_info if mi_ref else codec_id,
                    codec_profile=mi_ref.codec_profile if mi_ref else "",
                    duration_ms=mi_ref.duration_ms if mi_ref else info.duration_ms,
                    duration_str=(mi_ref.duration_str if mi_ref else "") or info.duration_str,
                    fps=fps,
                    bitrate_str=mi_ref.bitrate_str if mi_ref else "",
                    width=w or (mi_ref.width if mi_ref else ""),
                    height=h or (mi_ref.height if mi_ref else ""),
                    lang_code=lang or (mi_ref.lang_code if mi_ref else ""),
                    title=title or (mi_ref.title if mi_ref else ""),
                    container_format=info.container_format or "Matroska",
                    demux_mode="mkv_track",
                    mkv_track_id=tid_int,
                    codec_id=codec_id,
                    mkv_ext=guess_mkv_extract_ext(codec_id, "video"),
                )
                info.tracks.append(track)
                v_idx += 1
            elif raw_type == "audio":
                mi_ref = mi_audio[a_idx] if a_idx < len(mi_audio) else None
                ch_val = props.get("audio_channels")
                ch_str = f"{ch_val} channels" if ch_val else (mi_ref.channels if mi_ref else "")
                sr_val = props.get("audio_sampling_frequency")
                sr_str = f"{sr_val / 1000:.1f} kHz" if sr_val else (mi_ref.sampling_rate if mi_ref else "")
                track = MediaTrack(
                    file_path=info.file_path,
                    kind="audio",
                    track_id=str(tid_int),
                    stream_index=a_idx,
                    format_name=(mi_ref.format_name if mi_ref else codec_name) or "Audio",
                    format_info=mi_ref.format_info if mi_ref else codec_id,
                    codec_profile=mi_ref.codec_profile if mi_ref else "",
                    duration_ms=mi_ref.duration_ms if mi_ref else info.duration_ms,
                    duration_str=(mi_ref.duration_str if mi_ref else "") or info.duration_str,
                    bitrate_str=mi_ref.bitrate_str if mi_ref else "",
                    channels=mi_ref.channels if (mi_ref and mi_ref.channels) else ch_str,
                    sampling_rate=mi_ref.sampling_rate if (mi_ref and mi_ref.sampling_rate) else sr_str,
                    lang_code=lang or (mi_ref.lang_code if mi_ref else ""),
                    title=title or (mi_ref.title if mi_ref else ""),
                    container_format=info.container_format or "Matroska",
                    demux_mode="mkv_track",
                    mkv_track_id=tid_int,
                    codec_id=codec_id,
                    mkv_ext=guess_mkv_extract_ext(codec_id, "audio"),
                )
                info.tracks.append(track)
                a_idx += 1
            elif raw_type == "subtitles":
                mi_ref = mi_text[t_idx] if t_idx < len(mi_text) else None
                track = MediaTrack(
                    file_path=info.file_path,
                    kind="text",
                    track_id=str(tid_int),
                    stream_index=t_idx,
                    format_name=(mi_ref.format_name if mi_ref else codec_name) or "Subtitle",
                    format_info=mi_ref.format_info if mi_ref else codec_id,
                    lang_code=lang or (mi_ref.lang_code if mi_ref else ""),
                    title=title or (mi_ref.title if mi_ref else ""),
                    container_format=info.container_format or "Matroska",
                    demux_mode="mkv_track",
                    mkv_track_id=tid_int,
                    codec_id=codec_id,
                    mkv_ext=guess_mkv_extract_ext(codec_id, "text"),
                )
                info.tracks.append(track)
                t_idx += 1

        # Include embedded MKV chapters if present (great for Demux)
        chapters = mkv_data.get("chapters", [])
        if chapters:
            num_entries = sum(int(c.get("num_entries", 0)) for c in chapters)
            info.tracks.append(
                MediaTrack(
                    file_path=info.file_path,
                    kind="chapter",
                    track_id="chapters",
                    format_name="XML Chapters",
                    format_info=f"内嵌章节 ({num_entries} 项)",
                    container_format=info.container_format or "Matroska",
                    demux_mode="mkv_chapters",
                    mkv_ext=".xml",
                )
            )

    @staticmethod
    def _format_duration_ms(ms: int) -> str:
        if ms <= 0:
            return ""
        total_sec = ms // 1000
        h = total_sec // 3600
        m = (total_sec % 3600) // 60
        s = total_sec % 60
        if h > 0:
            return f"{h} h {m} min {s} s"
        if m > 0:
            return f"{m} min {s} s"
        return f"{s} s"

    @staticmethod
    def _parse_int(val: str) -> int:
        if not val:
            return 0
        try:
            return int(float(val))
        except ValueError:
            return 0
