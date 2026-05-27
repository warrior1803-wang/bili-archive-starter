import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
VIDEOS_FILE = ROOT / "videos.toml"
ARCHIVES_DIR = ROOT / "archives"


@dataclass(frozen=True)
class Video:
    bvid: str
    title: str = ""
    aid: int | None = None
    cid: int | None = None


@dataclass(frozen=True)
class DiscoverUploadsConfig:
    enabled: bool = False
    mid: str = "auto"
    limit: int = 50


@dataclass(frozen=True)
class ArchiveConfig:
    videos: list[Video]
    discover_uploads: DiscoverUploadsConfig


def load_local_env(env_path: Path | str = ROOT / ".env") -> None:
    path = Path(env_path)
    if not path.exists():
        return

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def get_cookie_header() -> str:
    load_local_env()
    cookie = os.environ.get("BILI_COOKIE", "").strip()
    if not cookie:
        raise RuntimeError(
            "Missing BILI_COOKIE. Set it in .env locally or GitHub Actions Secrets."
        )
    return cookie


def get_bark_key() -> str | None:
    load_local_env()
    key = os.environ.get("BILI_PIPELINE_BARK_KEY", "").strip().strip("/")
    if key.startswith("http://") or key.startswith("https://"):
        parts = [part for part in urlparse(key).path.split("/") if part]
        key = parts[0] if parts else ""
    return key or None


def load_config(path: Path = VIDEOS_FILE) -> ArchiveConfig:
    if not path.exists():
        raise FileNotFoundError(f"Missing {path.name}. Copy videos.example.toml first.")

    data = tomllib.loads(path.read_text(encoding="utf-8"))
    videos = []
    for item in data.get("videos", []):
        bvid = str(item.get("bvid", "")).strip()
        if not bvid or bvid == "BVxxxxxxxxxx":
            continue
        videos.append(
            Video(
                bvid=bvid,
                title=str(item.get("title", "")).strip(),
                aid=item.get("aid"),
                cid=item.get("cid"),
            )
        )

    discover_uploads_data = data.get("discover_uploads") or data.get("uploads") or {}
    discover_uploads = DiscoverUploadsConfig(
        enabled=bool(discover_uploads_data.get("enabled", False)),
        mid=str(discover_uploads_data.get("mid", "auto")).strip() or "auto",
        limit=int(discover_uploads_data.get("limit", 50) or 50),
    )
    return ArchiveConfig(videos=videos, discover_uploads=discover_uploads)


def load_videos(path: Path = VIDEOS_FILE) -> list[Video]:
    return load_config(path).videos
