"""Project configuration and Yoto MYO planning limits."""

from dataclasses import asdict, dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Working paths. The source is strictly read-only; output is staged in-repo.
DEFAULT_SOURCE = Path(r"C:\Users\Noah\Documents\Soulseek Downloads\complete")
DEFAULT_OUTPUT = PROJECT_ROOT / "output"
DEFAULT_MANIFEST_DIR = DEFAULT_OUTPUT / "manifests"
DEFAULT_ICON_REFERENCE = Path(r"C:\Users\Noah\Documents\Soulseek Downloads\icons")
FINAL_DESTINATION = Path(r"C:\Users\Noah\Documents\Yoto-Music")

# Audio target for future conversion.
TARGET_CONTAINER = "mp3"
TARGET_CODEC = "mp3"
TARGET_BITRATE_BPS = 224_000
TARGET_SAMPLE_RATE_HZ = 44_100
TARGET_CHANNELS = 2

# Decimal megabytes (1 MB = 1,000,000 bytes), kept conservative.
MB = 1_000_000
SOFT_STORAGE_CEILING_BYTES = 475 * MB
TARGET_TRACK_COUNT = 70


@dataclass(frozen=True)
class YotoLimits:
    """Planning limits supplied for Yoto MYO cards."""

    max_tracks: int = 100
    max_track_size_bytes: int = 100 * MB
    max_track_duration_seconds: float = 60 * 60
    max_total_bytes: int = 500 * MB
    max_total_duration_seconds: float = 5 * 60 * 60
    soft_total_bytes: int = SOFT_STORAGE_CEILING_BYTES
    target_track_count: int = TARGET_TRACK_COUNT

    def to_dict(self) -> dict:
        data = asdict(self)
        data.update(
            {
                "max_track_size_mb": self.max_track_size_bytes / MB,
                "max_track_duration_minutes": self.max_track_duration_seconds / 60,
                "max_total_mb": self.max_total_bytes / MB,
                "max_total_duration_hours": self.max_total_duration_seconds / 3600,
                "soft_total_mb": self.soft_total_bytes / MB,
            }
        )
        return data


# Re-verify official Yoto MYO limits before final packaging. These defaults come
# from the project brief and are not fetched from Yoto at runtime.
YOTO_LIMITS = YotoLimits()

# Common audio extensions considered during discovery. Files must also probe as
# audio via FFprobe; unsupported/corrupt candidates are reported as failures.
AUDIO_EXTENSIONS = frozenset(
    {
        ".mp3",
        ".flac",
        ".wav",
        ".wave",
        ".m4a",
        ".m4b",
        ".aac",
        ".ogg",
        ".oga",
        ".opus",
        ".wma",
        ".aiff",
        ".aif",
        ".aifc",
        ".ape",
        ".alac",
        ".wv",
        ".mpc",
        ".mka",
        ".dsf",
        ".dff",
        ".caf",
        ".amr",
    }
)

INCOMPLETE_SUFFIXES = frozenset(
    {
        ".part",
        ".partial",
        ".tmp",
        ".temp",
        ".crdownload",
        ".download",
        ".opdownload",
        ".bc!",
        ".!qb",
    }
)

# Never descend into directories with these names (case-insensitive).
EXCLUDED_DIR_NAMES = frozenset({"downloading"})

LOSSLESS_CODECS = frozenset(
    {
        "flac",
        "alac",
        "wavpack",
        "ape",
        "tta",
        "tak",
        "als",
        "shorten",
        "mlp",
        "truehd",
        "wmalossless",
        "dsd_lsbf",
        "dsd_msbf",
        "dsd_lsbf_planar",
        "dsd_msbf_planar",
    }
)
