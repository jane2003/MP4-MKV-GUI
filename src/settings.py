from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .constants import get_settings_path


@dataclass
class AdvancedOptions:
    # General
    tight: bool = False
    flat: bool = False
    no_iod: bool = False
    no_sys: bool = False
    format_mode: str = "none"  # "none" | "isma" | "3gp"
    cprt_enabled: bool = False
    cprt_text: str = ""

    # Importing
    dref: bool = False
    nodrop: bool = False
    sbr: bool = False
    sbrx: bool = False
    packed: bool = False
    mpeg4: bool = False
    agg_enabled: bool = False
    agg_value: int = 1

    # Hinting (effective when hint_track is enabled)
    mtu_enabled: bool = False
    mtu_value: int = 1450
    multi_enabled: bool = False
    multi_value: int = 100
    rate_enabled: bool = False
    rate_value: int = 90000
    copy: bool = False
    unhint: bool = False
    hint_mpeg4: bool = False
    latm: bool = False
    hint_static: bool = False
    ocr: bool = False
    iod: bool = False
    rap: bool = False
    size: bool = False
    idx: bool = False


@dataclass
class AppSettings:
    # Window & UX
    theme: str = "light"  # "light" | "dark"
    always_on_top: bool = False
    minimize_to_tray: bool = False
    save_on_exit: bool = True
    save_log: bool = True
    last_dir: str = ""
    window_width: int = 1040
    window_height: int = 720

    # MP4Box global options
    priority: int = 2  # 2 = Normal
    hint_track: bool = False
    keep_all: bool = False
    ios_friendly: bool = False  # -ipod
    use_sbtl: bool = False  # Apple Friendly v2

    # Split defaults
    split_mode: str = "size"  # "size" | "time" | "duration"
    split_size_mb: int = 700
    split_time_min: int = 10

    # Advanced
    advanced: AdvancedOptions = field(default_factory=AdvancedOptions)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "AppSettings":
        adv_raw = data.get("advanced", {})
        adv_fields = {f.name for f in AdvancedOptions.__dataclass_fields__.values()}
        adv = AdvancedOptions(**{k: v for k, v in adv_raw.items() if k in adv_fields})

        top_fields = {f.name for f in cls.__dataclass_fields__.values() if f.name != "advanced"}
        kwargs = {k: v for k, v in data.items() if k in top_fields}
        kwargs["advanced"] = adv
        return cls(**kwargs)

    def save(self, path: Path | None = None) -> None:
        target = path or get_settings_path()
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path | None = None) -> "AppSettings":
        target = path or get_settings_path()
        if not target.exists():
            return cls()
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            return cls.from_dict(data)
        except Exception:
            return cls()
