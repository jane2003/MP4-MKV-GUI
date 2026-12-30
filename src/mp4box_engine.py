from __future__ import annotations

import datetime
import hashlib
import re
import shlex
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .constants import (
    APP_NAME,
    APP_VERSION,
    CONTAINER_EXTENSIONS,
    MKV_EXTENSIONS,
    PRIORITY_LEVELS,
    get_ffmpeg_path,
    get_gui_log_path,
    get_mkvextract_path,
    get_mkvmerge_path,
    get_mp4box_log_path,
    get_mp4box_path,
)
from .mediainfo_wrapper import MediaTrack, guess_mkv_extract_ext, probe_mkvmerge_json
from .settings import AppSettings


def is_mkv_file(path: str, container_format: str = "") -> bool:
    """Return True if path or container_format represents a Matroska/WebM file."""
    ext = Path(path).suffix.lower() if path else ""
    if ext in MKV_EXTENSIONS:
        return True
    return (container_format or "").strip().upper() in {"MATROSKA", "WEBM"}


def quote_arg(arg: str) -> str:
    if any(ch in arg for ch in (" ", "\t", '"')):
        return f'"{arg}"'
    return arg


def format_command(args: list[str]) -> str:
    return " ".join(quote_arg(a) for a in args)


def parse_command_string(cmd_str: str) -> list[str]:
    """Parse a Windows-style command line string into argv list."""
    return shlex.split(cmd_str, posix=False)


def strip_quotes(args: list[str]) -> list[str]:
    result = []
    for a in args:
        if len(a) >= 2 and a[0] == '"' and a[-1] == '"':
            result.append(a[1:-1])
        else:
            result.append(a)
    return result


def get_priority_flag(priority_index: int) -> int:
    for idx, _, flag in PRIORITY_LEVELS:
        if idx == priority_index:
            return flag
    return 0x00000020  # NORMAL_PRIORITY_CLASS


def _format_hms(total_sec: int) -> str:
    total_sec = max(0, int(total_sec))
    h = total_sec // 3600
    m = (total_sec % 3600) // 60
    s = total_sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def build_global_flags(settings: AppSettings) -> list[str]:
    """Build all global and advanced MP4Box flags."""
    flags: list[str] = []
    adv = settings.advanced

    if settings.keep_all:
        flags.append("-keepall")

    if adv.format_mode == "isma":
        flags.append("-isma")
    elif adv.format_mode == "3gp":
        flags.append("-3gp")

    if settings.ios_friendly and not settings.use_sbtl:
        flags.append("-ipod")

    if adv.tight:
        flags.append("-tight")
    if adv.flat:
        flags.append("-flat")
    if adv.no_iod:
        flags.append("-no-iod")
    if adv.no_sys:
        flags.append("-no-sys")
    if adv.cprt_enabled and adv.cprt_text.strip():
        flags.extend(["-cprt", adv.cprt_text.strip()])

    # Importing options
    if adv.dref:
        flags.append("-dref")
    if adv.nodrop:
        flags.append("-nodrop")
    if adv.sbr:
        flags.append("-sbr")
    if adv.packed:
        flags.append("-packed")
    if adv.sbrx:
        flags.append("-sbrx")
    if adv.mpeg4:
        flags.append("-mpeg4")
    if adv.agg_enabled:
        flags.extend(["-agg", str(adv.agg_value)])

    # Hinting options
    if settings.hint_track:
        if adv.unhint:
            flags.append("-unhint")
        flags.append("-hint")
        if adv.mtu_enabled:
            flags.extend(["-mtu", str(adv.mtu_value)])
        if adv.multi_enabled:
            flags.extend(["-multi", str(adv.multi_value)])
        if adv.rate_enabled:
            flags.extend(["-rate", str(adv.rate_value)])
        if adv.copy:
            flags.append("-copy")
        if adv.iod:
            flags.append("-iod")
        if adv.rap:
            flags.append("-rap")
        if adv.hint_static:
            flags.append("-static")
        if adv.latm:
            flags.append("-latm")
        if adv.ocr:
            flags.append("-ocr")
        if adv.size:
            flags.append("-size")
        if adv.idx:
            flags.append("-idx")
        if adv.hint_mpeg4 and "-mpeg4" not in flags:
            flags.append("-mpeg4")

    return flags


def _resolve_mkvmerge_track_map(file_path: str) -> dict[tuple[str, int], int]:
    """Probe a media file with mkvmerge -J and map (kind, stream_index) -> mkvmerge track id."""
    mapping: dict[tuple[str, int], int] = {}
    data = probe_mkvmerge_json(file_path)
    if not data:
        return mapping
    counts = {"video": 0, "audio": 0, "text": 0}
    for raw_t in data.get("tracks", []):
        rtype = raw_t.get("type", "")
        kind = "text" if rtype == "subtitles" else rtype
        if kind in counts:
            mapping[(kind, counts[kind])] = int(raw_t.get("id", 0))
            counts[kind] += 1
    return mapping


def build_mkv_mux_command(
    tracks: list[MediaTrack],
    output_path: str,
    video_fps_override: str = "",
) -> list[str]:
    """Build mkvmerge command for lossless MKV/MKA/WebM muxing."""
    mkvmerge = str(get_mkvmerge_path())
    args: list[str] = [mkvmerge, "-o", output_path]

    if Path(output_path).suffix.lower() == ".webm":
        args.append("--webm")

    # Separate standalone chapter files vs media tracks
    grouped_files: list[str] = []
    file_tracks: dict[str, list[MediaTrack]] = {}
    chapter_files: list[str] = []

    for t in tracks:
        if t.kind == "chapter":
            # Embedded MKV chapters are automatically copied with the source MKV; standalone files use --chapters
            if t.demux_mode != "mkv_chapters":
                chapter_files.append(t.file_path)
            continue
        if t.file_path not in file_tracks:
            grouped_files.append(t.file_path)
            file_tracks[t.file_path] = []
        file_tracks[t.file_path].append(t)

    for chap in chapter_files:
        args.extend(["--chapters", chap])

    for fpath in grouped_files:
        tlist = file_tracks[fpath]
        ext = Path(fpath).suffix.lower()
        is_container = ext in CONTAINER_EXTENSIONS or (
            tlist[0].container_format.upper()
            in {"MPEG-4", "AVI", "MPEG-TS", "MPEG-PS", "QUICKTIME", "MATROSKA", "WEBM", "FLASH VIDEO"}
        )

        # Resolve accurate mkvmerge 0-based track IDs for this input file
        id_map: dict[tuple[str, int], int] = {}
        if is_container and any(t.mkv_track_id is None for t in tlist):
            id_map = _resolve_mkvmerge_track_map(fpath)

        resolved: list[tuple[MediaTrack, int]] = []
        for t in tlist:
            if t.mkv_track_id is not None:
                tid = t.mkv_track_id
            elif is_container:
                tid = id_map.get((t.kind, t.stream_index), 0)
            else:
                tid = 0
            resolved.append((t, tid))

        # For container inputs, explicitly select only the kept tracks
        if is_container:
            v_ids = [str(tid) for t, tid in resolved if t.kind == "video"]
            a_ids = [str(tid) for t, tid in resolved if t.kind == "audio"]
            s_ids = [str(tid) for t, tid in resolved if t.kind == "text"]

            if v_ids:
                args.extend(["--video-tracks", ",".join(v_ids)])
            else:
                args.append("--no-video")

            if a_ids:
                args.extend(["--audio-tracks", ",".join(a_ids)])
            else:
                args.append("--no-audio")

            if s_ids:
                args.extend(["--subtitle-tracks", ",".join(s_ids)])
            else:
                args.append("--no-subtitles")

        # Per-track properties
        for t, tid in resolved:
            if t.lang_code:
                args.extend(["--language", f"{tid}:{t.lang_code}"])
            if t.title and t.title.upper() != "NULL":
                args.extend(["--track-name", f"{tid}:{t.title}"])
            if t.delay_ms != 0:
                args.extend(["--sync", f"{tid}:{t.delay_ms}"])
            if t.kind == "video":
                fps = video_fps_override.strip()
                if not fps and not is_container and t.fps.strip():
                    fps = t.fps.strip()
                if fps and not fps.startswith("自动"):
                    args.extend(["--default-duration", f"{tid}:{fps}fps"])
                if t.par:
                    args.extend(["--aspect-ratio-factor", f"{tid}:{t.par}"])

        args.append(fpath)

    return args


_ASS_OVERRIDE_RE = re.compile(r"\{[^}]*\}")
_VTT_TIME_RE = re.compile(
    r"^(?:(\d{1,2}):)?(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})\.(\d{3}).*$"
)


def _ass_time_to_srt(t: str) -> str:
    """Convert ASS timestamp 'H:MM:SS.cc' to SRT 'HH:MM:SS,mmm'."""
    t = t.strip()
    m = re.match(r"^(\d+):(\d{2}):(\d{2})[\.,](\d{1,3})$", t)
    if not m:
        return "00:00:00,000"
    h, mn, s, frac = m.groups()
    ms = frac.ljust(3, "0")[:3]
    return f"{int(h):02d}:{int(mn):02d}:{int(s):02d},{ms}"


def _read_text_auto(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "gb18030", "gbk", "big5", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def prepare_mp4_subtitle(sub_path: str) -> str:
    """Ensure subtitle is UTF-8 SRT for MP4Box soft tx3g muxing (auto-converts ASS/SSA/VTT and non-UTF8 SRT)."""
    p = Path(sub_path)
    ext = p.suffix.lower()
    if not p.exists():
        return sub_path

    # If SRT is already valid UTF-8 (without needing conversion), use directly; otherwise convert GBK/UTF-16 to UTF-8
    if ext == ".srt":
        raw = p.read_bytes()
        try:
            raw.decode("utf-8")
            return sub_path
        except UnicodeDecodeError:
            text = _read_text_auto(p)
            digest = hashlib.md5(str(p).encode("utf-8", errors="ignore")).hexdigest()[:8]
            out_dir = Path(tempfile.gettempdir()) / "mp4mkv_gui_subs"
            out_dir.mkdir(parents=True, exist_ok=True)
            srt_path = out_dir / f"{p.stem}_{digest}_utf8.srt"
            srt_path.write_text(text, encoding="utf-8")
            return str(srt_path)

    if ext not in {".ass", ".ssa", ".vtt"}:
        return sub_path

    text = _read_text_auto(p)
    entries: list[tuple[str, str, str]] = []

    if ext in {".ass", ".ssa"}:
        in_events = False
        fmt_fields: list[str] = []
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("[") and line.endswith("]"):
                in_events = line.lower() == "[events]"
                continue
            if not in_events:
                continue
            if line.lower().startswith("format:") and not fmt_fields:
                fmt_fields = [f.strip().lower() for f in line.split(":", 1)[1].split(",")]
                continue
            if not line.lower().startswith("dialogue:"):
                continue
            payload = line.split(":", 1)[1].lstrip()
            text_idx = fmt_fields.index("text") if "text" in fmt_fields else 9
            max_splits = max(1, text_idx)
            parts = payload.split(",", max_splits)
            if len(parts) <= text_idx:
                continue
            start_idx = fmt_fields.index("start") if "start" in fmt_fields else 1
            end_idx = fmt_fields.index("end") if "end" in fmt_fields else 2
            if max(start_idx, end_idx, text_idx) >= len(parts):
                continue
            raw_body = parts[text_idx]
            # Skip ASS vector drawing commands (e.g. {\p1}m 0 0 l 100 0...)
            if re.search(r"\{[^}]*\\p[1-9]\b[^}]*\}", raw_body):
                continue
            body = _ASS_OVERRIDE_RE.sub("", raw_body)
            body = body.replace("\\N", "\n").replace("\\n", "\n").replace("\\h", " ").strip()
            if body:
                entries.append((_ass_time_to_srt(parts[start_idx]), _ass_time_to_srt(parts[end_idx]), body))
    elif ext == ".vtt":
        lines = text.splitlines()
        i = 0
        while i < len(lines):
            m = _VTT_TIME_RE.match(lines[i].strip())
            if m:
                h1, m1, s1, ms1, h2, m2, s2, ms2 = m.groups()
                start_s = f"{int(h1 or 0):02d}:{m1}:{s1},{ms1}"
                end_s = f"{int(h2 or 0):02d}:{m2}:{s2},{ms2}"
                i += 1
                buf: list[str] = []
                while i < len(lines) and lines[i].strip():
                    buf.append(re.sub(r"<[^>]+>", "", lines[i].strip()))
                    i += 1
                body = "\n".join(buf).strip()
                if body:
                    entries.append((start_s, end_s, body))
            else:
                i += 1

    if not entries:
        return sub_path

    digest = hashlib.md5(str(p).encode("utf-8", errors="ignore")).hexdigest()[:8]
    out_dir = Path(tempfile.gettempdir()) / "mp4mkv_gui_subs"
    out_dir.mkdir(parents=True, exist_ok=True)
    srt_path = out_dir / f"{p.stem}_{digest}.srt"

    srt_blocks = [f"{idx}\n{st} --> {ed}\n{body}\n" for idx, (st, ed, body) in enumerate(entries, 1)]
    srt_path.write_text("\n".join(srt_blocks), encoding="utf-8")
    return str(srt_path)


def build_mux_command(
    tracks: list[MediaTrack],
    output_path: str,
    settings: AppSettings,
    video_fps_override: str = "",
    output_format: str = "",
) -> list[str]:
    """Build Mux command for either MP4Box (MP4 family) or mkvmerge (MKV/MKA/WebM)."""
    fmt = output_format.strip().lower()
    if fmt == "mkv" or (not fmt and is_mkv_file(output_path)):
        return build_mkv_mux_command(tracks, output_path, video_fps_override=video_fps_override)

    mp4box = str(get_mp4box_path())
    args: list[str] = [mp4box]
    audio_seen = 0
    sub_seen = 0

    for track in tracks:
        if track.kind == "chapter":
            args.extend(["-chap", track.file_path])
            continue

        spec = track.file_path
        if track.track_id and track.container_format and track.container_format.upper() in {
            "MPEG-4", "AVI", "MPEG-TS", "MPEG-PS", "QUICKTIME", "MATROSKA", "FLASH VIDEO"
        }:
            spec = f"{spec}#trackID={track.track_id}"

        if track.kind == "video":
            fps = video_fps_override.strip() or track.fps.strip()
            if fps and not fps.startswith("自动"):
                spec += f":fps={fps}"
            if track.delay_ms != 0:
                spec += f":delay={track.delay_ms}"
            if track.par:
                spec += f":par={track.par}"
            if track.lang_code:
                spec += f":lang={track.lang_code}"
            if track.title and track.title.upper() != "NULL":
                spec += f":name={track.title}"
            else:
                clean_sub_name = Path(track.file_path).stem.replace(":", "_")
                spec += f":name={clean_sub_name}"
        elif track.kind == "audio":
            if settings.use_sbtl:
                spec += f":group=1:delay={track.delay_ms}"
                if audio_seen > 0:
                    spec += ":disabled"
            else:
                if track.delay_ms != 0:
                    spec += f":delay={track.delay_ms}"
            if track.lang_code:
                spec += f":lang={track.lang_code}"
            if track.title and track.title.upper() != "NULL":
                spec += f":name={track.title}"
            else:
                clean_sub_name = Path(track.file_path).stem.replace(":", "_")
                spec += f":name={clean_sub_name}"
            audio_seen += 1
        elif track.kind == "text":
            # Auto-convert ASS/SSA/VTT to temporary UTF-8 SRT for MP4Box soft subtitle muxing
            if not (track.container_format and track.container_format.upper() in {
                "MPEG-4", "AVI", "MPEG-TS", "MPEG-PS", "QUICKTIME", "MATROSKA", "FLASH VIDEO"
            }):
                spec = prepare_mp4_subtitle(track.file_path)
            # Always use standard sbtl handler (tx3g soft subtitle) for maximum player compatibility
            spec += f":hdlr=sbtl:group=2:layer=-1"
            if track.delay_ms != 0:
                spec += f":delay={track.delay_ms}"
            if sub_seen > 0:
                spec += ":disabled"
            if track.lang_code:
                spec += f":lang={track.lang_code}"
            if track.title and track.title.upper() != "NULL":
                spec += f":name={track.title}"
            else:
                clean_sub_name = Path(track.file_path).stem.replace(":", "_")
                spec += f":name={clean_sub_name}"
            sub_seen += 1

        args.extend(["-add", spec])

    args.extend(build_global_flags(settings))
    args.extend(["-itags", f"tool={APP_NAME} v{APP_VERSION}"])
    args.extend(["-new", output_path])
    return args


def _escape_ffmpeg_filter_path(path_str: str) -> str:
    """Escape a file path for FFmpeg libass/subtitles filtergraph syntax on Windows."""
    s = path_str.replace("\\", "/")
    s = s.replace(":", r"\:")
    s = s.replace("'", r"\'")
    s = s.replace("[", r"\[").replace("]", r"\]")
    s = s.replace(",", r"\,").replace(";", r"\;")
    return s


def _stage_subtitle_for_ffmpeg(sub_path: str) -> str:
    """Copy an external subtitle to a clean UTF-8 temp file so FFmpeg libass avoids path/encoding issues."""
    p = Path(sub_path)
    if not p.exists():
        return sub_path
    ext = p.suffix.lower() or ".ass"
    text = _read_text_auto(p)
    digest = hashlib.md5(f"{p.resolve()}|{p.stat().st_mtime_ns}".encode("utf-8", errors="ignore")).hexdigest()[:10]
    out_dir = Path(tempfile.gettempdir()) / "mp4mkv_gui_subs"
    out_dir.mkdir(parents=True, exist_ok=True)
    staged = out_dir / f"hardsub_{digest}{ext}"
    staged.write_text(text, encoding="utf-8-sig")
    return str(staged)


def build_mp4_hardsub_command(
    tracks: list[MediaTrack],
    output_path: str,
    video_fps_override: str = "",
) -> list[str]:
    """Build FFmpeg command to burn ASS/SRT subtitles into MP4 while preserving original resolution & audio."""
    ffmpeg_path = get_ffmpeg_path()
    ffmpeg_exe = str(ffmpeg_path) if ffmpeg_path else "ffmpeg"

    video_tracks = [t for t in tracks if t.kind == "video"]
    audio_tracks = [t for t in tracks if t.kind == "audio"]
    sub_tracks = [t for t in tracks if t.kind == "text"]

    args: list[str] = [ffmpeg_exe, "-y", "-hide_banner"]

    # Register media inputs (video & audio); deduplicate container files unless delay differs
    input_map: dict[tuple[str, int], int] = {}
    media_inputs: list[tuple[str, int]] = []  # (file_path, delay_ms)

    def _register_input(file_path: str, delay_ms: int) -> int:
        key = (file_path, delay_ms)
        if key not in input_map:
            input_map[key] = len(media_inputs)
            media_inputs.append(key)
        return input_map[key]

    v_mapped: list[tuple[MediaTrack, int]] = []
    for vt in video_tracks:
        idx = _register_input(vt.file_path, vt.delay_ms)
        v_mapped.append((vt, idx))

    a_mapped: list[tuple[MediaTrack, int]] = []
    for at in audio_tracks:
        idx = _register_input(at.file_path, at.delay_ms)
        a_mapped.append((at, idx))

    for fpath, delay_ms in media_inputs:
        if delay_ms != 0:
            args.extend(["-itsoffset", f"{delay_ms / 1000.0:.3f}"])
        args.extend(["-i", fpath])

    # Explicit stream mapping
    for vt, idx in v_mapped:
        is_container = Path(vt.file_path).suffix.lower() in CONTAINER_EXTENSIONS or bool(vt.container_format)
        stream_sel = f"{idx}:v:{vt.stream_index}" if is_container else f"{idx}:v:0"
        args.extend(["-map", stream_sel])

    for at, idx in a_mapped:
        is_container = Path(at.file_path).suffix.lower() in CONTAINER_EXTENSIONS or bool(at.container_format)
        stream_sel = f"{idx}:a:{at.stream_index}" if is_container else f"{idx}:a:0"
        args.extend(["-map", stream_sel])

    # Build video filter chain for hardsub (no scaling -> preserves exact original resolution)
    vf_parts: list[str] = []
    for st in sub_tracks:
        is_embedded = bool(
            st.container_format
            and st.container_format.upper()
            in {"MPEG-4", "AVI", "MPEG-TS", "MPEG-PS", "QUICKTIME", "MATROSKA", "WEBM", "FLASH VIDEO"}
        )
        if is_embedded:
            escaped = _escape_ffmpeg_filter_path(st.file_path)
            vf_parts.append(f"subtitles='{escaped}':si={st.stream_index}")
        else:
            staged = _stage_subtitle_for_ffmpeg(st.file_path)
            escaped = _escape_ffmpeg_filter_path(staged)
            ext = Path(st.file_path).suffix.lower()
            if ext in {".ass", ".ssa"}:
                vf_parts.append(f"ass='{escaped}'")
            else:
                vf_parts.append(f"subtitles='{escaped}'")

    # Optional PAR preservation / override
    if v_mapped and v_mapped[0][0].par:
        par_val = v_mapped[0][0].par.replace(":", "/")
        vf_parts.append(f"setsar={par_val}")

    if vf_parts:
        args.extend(["-vf", ",".join(vf_parts)])

    # Video encoder: match source codec family (HEVC vs H.264) at high visual quality without changing resolution
    src_vfmt = (v_mapped[0][0].format_name or "").upper() if v_mapped else ""
    if "HEVC" in src_vfmt or "265" in src_vfmt:
        args.extend(["-c:v", "libx265", "-tag:v", "hvc1", "-crf", "18", "-preset", "medium"])
    else:
        args.extend(["-c:v", "libx264", "-crf", "18", "-preset", "medium"])

    # FPS: only override if explicitly chosen by user; otherwise preserve original frame timing
    fps = video_fps_override.strip()
    if fps and not fps.startswith("自动"):
        args.extend(["-r", fps])

    # Audio: lossless stream copy
    if a_mapped:
        args.extend(["-c:a", "copy"])

    # Preserve track metadata (language & title)
    if v_mapped:
        vt = v_mapped[0][0]
        if vt.lang_code:
            args.extend(["-metadata:s:v:0", f"language={vt.lang_code}"])
        if vt.title and vt.title.upper() != "NULL":
            args.extend(["-metadata:s:v:0", f"title={vt.title}"])

    for out_a_idx, (at, _) in enumerate(a_mapped):
        if at.lang_code:
            args.extend([f"-metadata:s:a:{out_a_idx}", f"language={at.lang_code}"])
        if at.title and at.title.upper() != "NULL":
            args.extend([f"-metadata:s:a:{out_a_idx}", f"title={at.title}"])

    args.extend(["-movflags", "+faststart", output_path])
    return args


def guess_mp4_extract_ext(track: MediaTrack) -> str:
    """Infer standard lossless extension for MP4Box -raw/-srt/-out extraction."""
    fmt = (track.format_name or "").upper()
    if track.kind == "video":
        if "HEVC" in fmt or "265" in fmt or "HVC1" in fmt or "HEV1" in fmt:
            return ".hevc"
        if "AVC" in fmt or "264" in fmt:
            return ".h264"
        if "AV01" in fmt or "AV1" in fmt:
            return ".obu"
        if "VP9" in fmt or "VP09" in fmt or "VP8" in fmt or "VP08" in fmt:
            return ".ivf"
        if "MPEG-4" in fmt or "XVID" in fmt or "DIVX" in fmt or "MP4V" in fmt:
            return ".m4v"
        if "MPEG" in fmt:
            return ".m2v"
        if "263" in fmt:
            return ".263"
        return ".h264"
    if track.kind == "audio":
        if "AAC" in fmt:
            return ".aac"
        if "E-AC-3" in fmt or "EAC3" in fmt:
            return ".eac3"
        if "AC-3" in fmt or "AC3" in fmt:
            return ".ac3"
        if "MP3" in fmt or "MPEG AUDIO" in fmt:
            return ".mp3"
        if "OPUS" in fmt:
            return ".opus"
        if "FLAC" in fmt:
            return ".flac"
        if "DTS" in fmt:
            return ".dts"
        if "AMR" in fmt:
            return ".amr"
        if "PCM" in fmt:
            return ".wav"
        return ".aac"
    if track.kind == "text":
        if track.demux_mode == "srt":
            return ".srt"
        if "VOBSUB" in fmt or "IDX" in fmt:
            return ".idx"
        if "TTXT" in fmt:
            return ".ttxt"
        return ".srt"
    return ".bin"


def build_demux_commands(
    source_path: str,
    tracks: list[MediaTrack],
    output_dir: str = "",
    tag_fps: bool = False,
) -> list[tuple[str, list[str]]]:
    """Auto-detect MP4 vs MKV source and build demux commands accordingly."""
    src_path = Path(source_path)
    out_dir_path = Path(output_dir) if output_dir else src_path.parent
    is_mkv = is_mkv_file(source_path, tracks[0].container_format if tracks else "")

    if is_mkv:
        mkvextract = str(get_mkvextract_path())
        jobs: list[tuple[str, list[str]]] = []
        track_specs: list[str] = []
        chapter_selected = False

        for t in tracks:
            if t.demux_mode == "mkv_chapters" or t.kind == "chapter":
                chapter_selected = True
                continue
            tid = t.mkv_track_id if t.mkv_track_id is not None else t.track_id
            ext = t.mkv_ext or guess_mkv_extract_ext(t.codec_id, t.kind)
            fps_suffix = ""
            if tag_fps and t.kind == "video" and t.fps:
                fps_clean = t.fps.rstrip("0").rstrip(".") if "." in t.fps else t.fps
                fps_suffix = f"_{fps_clean}fps"
            out_file = out_dir_path / f"{src_path.stem}_track{tid}{fps_suffix}{ext}"
            track_specs.append(f"{tid}:{out_file}")

        if track_specs:
            cmd = [mkvextract, source_path, "tracks", *track_specs]
            jobs.append((f"MKV 提取 {len(track_specs)} 条轨道", cmd))

        if chapter_selected:
            chap_out = out_dir_path / f"{src_path.stem}_chapters.xml"
            cmd = [mkvextract, source_path, "chapters", str(chap_out)]
            jobs.append(("MKV 提取内嵌章节", cmd))

        return jobs

    # Default: MP4Box demux (explicit -out file path so custom output folders always work)
    mp4box = str(get_mp4box_path())
    jobs = []
    for track in tracks:
        desc = f"{track.kind_label} #{track.track_id} ({track.format_name})"
        args = [mp4box]
        fps_suffix = ""
        if tag_fps and track.kind == "video" and track.fps:
            fps_clean = track.fps.rstrip("0").rstrip(".") if "." in track.fps else track.fps
            fps_suffix = f"_{fps_clean}fps"
        ext = guess_mp4_extract_ext(track)
        out_file = out_dir_path / f"{src_path.stem}_track{track.track_id}{fps_suffix}{ext}"

        if track.demux_mode == "aviraw_video":
            args.extend(["-aviraw", "video", source_path, "-out", str(out_file)])
        elif track.demux_mode == "aviraw_audio":
            args.extend(["-aviraw", "audio", source_path, "-out", str(out_file)])
        elif track.demux_mode == "srt":
            args.extend(["-srt", str(track.track_id), source_path, "-out", str(out_file)])
        else:
            args.extend(["-raw", str(track.track_id), source_path, "-out", str(out_file)])
        jobs.append((desc, args))
    return jobs


def build_split_command(
    source_path: str,
    mode: str,  # "size" | "time" | "duration"
    size_mb: int = 700,
    time_min: int = 10,
    start_sec: int = 0,
    end_sec: int = 60,
    output_path: str = "",
) -> list[str]:
    """Auto-detect MP4 vs MKV source and build lossless Split command."""
    if is_mkv_file(source_path):
        mkvmerge = str(get_mkvmerge_path())
        src = Path(source_path)
        ext = src.suffix if src.suffix.lower() in MKV_EXTENSIONS else ".mkv"
        if mode == "size":
            out_tpl = output_path or str(src.with_name(f"{src.stem}_part%03d{ext}"))
            return [mkvmerge, "-o", out_tpl, "--split", f"size:{max(1, size_mb)}M", source_path]
        if mode == "time":
            out_tpl = output_path or str(src.with_name(f"{src.stem}_part%03d{ext}"))
            return [mkvmerge, "-o", out_tpl, "--split", f"duration:{max(1, time_min) * 60}s", source_path]
        # duration (time range clip)
        start_hms = _format_hms(start_sec)
        end_hms = _format_hms(end_sec)
        safe_tag = f"{start_hms.replace(':', '')}-{end_hms.replace(':', '')}"
        out_clip = output_path or str(src.with_name(f"{src.stem}_clip_{safe_tag}{ext}"))
        return [mkvmerge, "-o", out_clip, "--split", f"parts:{start_hms}-{end_hms}", source_path]

    mp4box = str(get_mp4box_path())
    args = [mp4box]
    if mode == "size":
        args.extend(["-splits", str(max(1, size_mb) * 1024), source_path])
    elif mode == "time":
        args.extend(["-split", str(max(1, time_min) * 60), source_path])
    else:
        args.extend(["-splitx", f"{start_sec}:{end_sec}", source_path])

    if output_path:
        args.extend(["-out", output_path])
    return args


def build_join_command(
    files: list[str],
    output_path: str,
    settings: AppSettings,
    output_format: str = "",
) -> list[str]:
    """Build lossless Join command for MP4Box (MP4) or mkvmerge (MKV)."""
    fmt = output_format.strip().lower()
    if fmt == "mkv" or (not fmt and is_mkv_file(output_path)):
        mkvmerge = str(get_mkvmerge_path())
        args = [mkvmerge, "-o", output_path]
        for idx, f in enumerate(files):
            if idx == 0:
                args.append(f)
            else:
                args.extend(["+", f])
        return args

    mp4box = str(get_mp4box_path())
    args = [mp4box]
    for f in files:
        args.extend(["-cat", f])
    args.extend(build_global_flags(settings))
    args.extend(["-itags", f"tool={APP_NAME} v{APP_VERSION}"])
    args.extend(["-new", output_path])
    return args


def append_logs(
    job_type: str,
    command_str: str,
    mp4box_output: str,
    start_time: datetime.datetime,
    end_time: datetime.datetime,
    status: str,
    enabled: bool = True,
) -> None:
    if not enabled:
        return
    diff = end_time - start_time
    diff_str = str(diff).split(".")[0]
    start_s = start_time.strftime("%Y/%m/%d %H:%M:%S")
    end_s = end_time.strftime("%Y/%m/%d %H:%M:%S")

    gui_entry = (
        f"\n*** Begin {job_type} Job {start_s} ***\n\n"
        f"Begin: {start_s}, End: {end_s}, Difference: {diff_str}, STATUS: {status}\n"
        f"Command Line: {command_str}\n\n"
        f"*** End {job_type} Job {end_s} ***\n"
    )
    mp4box_entry = (
        f"\n*** Begin {job_type} Job {start_s} ***\n\n"
        f"Begin: {start_s}, End: {end_s}, Difference: {diff_str}, STATUS: {status}\n"
        f"{mp4box_output.strip()}\n\n"
        f"*** End {job_type} Job {end_s} ***\n"
    )
    try:
        with open(get_gui_log_path(), "a", encoding="utf-8") as f:
            f.write(gui_entry)
        with open(get_mp4box_log_path(), "a", encoding="utf-8") as f:
            f.write(mp4box_entry)
    except Exception:
        pass


@dataclass
class QueueJob:
    job_type: str  # "Mux" | "Demux" | "Split" | "Join" | "Custom"
    commands: list[list[str]]
    output_target: str
    working_dir: str = ""
    status: str = "等待中"  # "等待中" | "执行中" | "已完成" | "失败" | "已中止"
    output_log: str = ""
    post_rename_fps: list[tuple[str, str, str]] | None = None  # [(source_stem, track_id, fps_tag)]
    duration_sec: float = 0.0  # Optional total duration in seconds for FFmpeg progress calculation

    @property
    def command_preview(self) -> str:
        return "\n".join(format_command(cmd) for cmd in self.commands)
