from __future__ import annotations

import datetime
import re
import subprocess
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread, Signal

from .mp4box_engine import (
    QueueJob,
    append_logs,
    format_command,
    get_priority_flag,
)

# Match MP4Box "(45/100)" and MP4Box / MKVToolNix "45%" / "Progress: 45%"
_PROGRESS_FRAC_RE = re.compile(r"\((\d{1,3})/100\)")
_PROGRESS_PCT_RE = re.compile(r"\b(\d{1,3})%")
# Match FFmpeg "Duration: HH:MM:SS.xx" and progress "time=HH:MM:SS.xx"
_FFMPEG_DUR_RE = re.compile(r"Duration:\s*(\d{2}):(\d{2}):(\d{2}(?:\.\d+)?)")
_FFMPEG_TIME_RE = re.compile(r"time=(\d{2}):(\d{2}):(\d{2}(?:\.\d+)?)")
_FFMPEG_SPEED_RE = re.compile(r"speed=\s*([\d\.]+x)")


def _hms_to_sec(h: str, m: str, s: str) -> float:
    return int(h) * 3600 + int(m) * 60 + float(s)


class MP4BoxWorker(QThread):
    """Runs MP4Box / mkvmerge / mkvextract commands asynchronously without freezing the UI."""

    log_line = Signal(str)
    progress_changed = Signal(int, str)  # (percent 0..100, status_text)
    job_started = Signal(int)  # job index
    job_finished = Signal(int, bool, str)  # (job index, success, message)
    all_finished = Signal(bool, str)

    def __init__(
        self,
        jobs: list[QueueJob],
        priority: int = 2,
        save_log: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.jobs = jobs
        self.priority = priority
        self.save_log = save_log
        self._abort = False
        self._paused = False
        self._current_proc: Optional[subprocess.Popen] = None
        self._ffmpeg_total_sec: float = 0.0

    def request_abort(self) -> None:
        self._abort = True
        self._paused = False
        proc = self._current_proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass

    def set_paused(self, paused: bool) -> None:
        self._paused = paused

    def run(self) -> None:
        all_ok = True

        for idx, job in enumerate(self.jobs):
            while self._paused and not self._abort:
                self.msleep(150)

            if self._abort:
                job.status = "已中止"
                self.job_finished.emit(idx, False, "任务已中止")
                all_ok = False
                break

            job.status = "执行中"
            self.job_started.emit(idx)
            start_time = datetime.datetime.now()
            collected_output: list[str] = []
            job_ok = True
            err_msg = ""

            total_cmds = max(1, len(job.commands))
            for cmd_idx, cmd in enumerate(job.commands):
                if self._abort:
                    job_ok = False
                    err_msg = "用户中止"
                    break

                exe_name = Path(cmd[0]).name if cmd else "Engine"
                is_mkvmerge = exe_name.lower() == "mkvmerge.exe"
                is_ffmpeg = "ffmpeg" in exe_name.lower()
                self._ffmpeg_total_sec = job.duration_sec if job.duration_sec > 0 else 0.0

                cmd_str = format_command(cmd)
                self.log_line.emit(f"▶ [{job.job_type} · {exe_name}] ({cmd_idx + 1}/{total_cmds}) {cmd_str}")
                self.progress_changed.emit(
                    int((cmd_idx / total_cmds) * 100),
                    f"正在执行 {job.job_type} ({cmd_idx + 1}/{total_cmds})...",
                )

                creation_flags = subprocess.CREATE_NO_WINDOW | get_priority_flag(self.priority)
                cwd = job.working_dir or None
                try:
                    proc = subprocess.Popen(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        cwd=cwd,
                        creationflags=creation_flags,
                    )
                    self._current_proc = proc
                except Exception as exc:
                    job_ok = False
                    err_msg = f"无法启动 {exe_name}：{exc}"
                    collected_output.append(err_msg)
                    self.log_line.emit(f"✖ {err_msg}")
                    break

                buf = bytearray()
                assert proc.stdout is not None
                while True:
                    ch = proc.stdout.read(1)
                    if not ch:
                        break
                    if ch in (b"\r", b"\n"):
                        if buf:
                            line = self._decode_bytes(bytes(buf)).strip()
                            buf.clear()
                            if line:
                                collected_output.append(line)
                                self._handle_line(line, cmd_idx, total_cmds, job.job_type, is_ffmpeg)
                    else:
                        buf.extend(ch)
                if buf:
                    line = self._decode_bytes(bytes(buf)).strip()
                    if line:
                        collected_output.append(line)
                        self._handle_line(line, cmd_idx, total_cmds, job.job_type, is_ffmpeg)

                rc = proc.wait()
                self._current_proc = None

                if self._abort:
                    job_ok = False
                    err_msg = "任务已中止"
                    break

                # mkvmerge returns 0 for OK, 1 for OK with warnings, 2 for fatal error
                if is_mkvmerge and rc == 1:
                    self.log_line.emit("   ⚠ mkvmerge 已完成（带有警告信息，请按需查看上方日志）")
                elif rc != 0:
                    job_ok = False
                    err_msg = f"{exe_name} 返回错误代码 {rc}"
                    self.log_line.emit(f"✖ {err_msg}")
                    break

            end_time = datetime.datetime.now()
            full_out = "\n".join(collected_output)
            job.output_log = full_out

            if self._abort:
                job.status = "已中止"
                status_en = "Aborted"
            elif job_ok:
                if job.post_rename_fps and job.output_target:
                    self._apply_fps_renames(Path(job.output_target), job.post_rename_fps)
                job.status = "已完成"
                status_en = "Complete"
            else:
                job.status = "失败"
                status_en = "Error"
                all_ok = False

            append_logs(
                job_type=job.job_type,
                command_str=job.command_preview,
                mp4box_output=full_out,
                start_time=start_time,
                end_time=end_time,
                status=status_en,
                enabled=self.save_log,
            )

            self.progress_changed.emit(100 if job_ok else 0, f"{job.job_type} {job.status}")
            self.job_finished.emit(idx, job_ok, err_msg or "完成")

        summary = (
            "所有任务已完成"
            if all_ok and not self._abort
            else ("任务已中止" if self._abort else "部分任务执行失败，请查看日志")
        )
        self.all_finished.emit(all_ok and not self._abort, summary)

    def _handle_line(self, line: str, cmd_idx: int, total_cmds: int, job_type: str, is_ffmpeg: bool = False) -> None:
        if is_ffmpeg:
            if self._ffmpeg_total_sec <= 0:
                dm = _FFMPEG_DUR_RE.search(line)
                if dm:
                    self._ffmpeg_total_sec = _hms_to_sec(dm.group(1), dm.group(2), dm.group(3))
            tm = _FFMPEG_TIME_RE.search(line)
            if tm and ("frame=" in line or "size=" in line):
                cur_sec = _hms_to_sec(tm.group(1), tm.group(2), tm.group(3))
                sm = _FFMPEG_SPEED_RE.search(line)
                spd = f" · {sm.group(1)}" if sm else ""
                if self._ffmpeg_total_sec > 0:
                    pct = min(99, max(0, int((cur_sec / self._ffmpeg_total_sec) * 100)))
                    overall = int(((cmd_idx + pct / 100.0) / total_cmds) * 100)
                    self.progress_changed.emit(overall, f"{job_type}：{pct}% ({tm.group(1)}:{tm.group(2)}:{tm.group(3)}{spd})")
                else:
                    self.progress_changed.emit(0, f"{job_type}：{tm.group(1)}:{tm.group(2)}:{tm.group(3)}{spd}")
                return

        m = _PROGRESS_FRAC_RE.search(line)
        if not m:
            m = _PROGRESS_PCT_RE.search(line)
        if m:
            pct = min(100, max(0, int(m.group(1))))
            overall = int(((cmd_idx + pct / 100.0) / total_cmds) * 100)
            self.progress_changed.emit(overall, f"{job_type}：{line}")
        else:
            self.log_line.emit(f"   {line}")

    def _apply_fps_renames(self, out_dir: Path, items: list[tuple[str, str, str]]) -> None:
        raw_video_exts = (".h264", ".264", ".h265", ".265", ".hevc", ".m4v", ".cmp", ".m2v", ".m1v", ".263", ".h263")
        for stem, tid, fps_tag in items:
            if not fps_tag:
                continue
            prefix = f"{stem}_track{tid}"
            for ext in raw_video_exts:
                src = out_dir / f"{prefix}{ext}"
                if src.exists():
                    dst = out_dir / f"{prefix}_{fps_tag}fps{ext}"
                    try:
                        if dst.exists():
                            dst.unlink()
                        src.rename(dst)
                        self.log_line.emit(f"   🏷 已标记帧率文件名：{dst.name}")
                    except Exception as exc:
                        self.log_line.emit(f"   ⚠ 重命名标记帧率失败：{exc}")
                    break

    @staticmethod
    def _decode_bytes(raw: bytes) -> str:
        for enc in ("utf-8", "gbk", "cp936", "latin-1"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")
