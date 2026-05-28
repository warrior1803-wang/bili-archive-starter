import hashlib
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from .bili_api import BiliApi, CommentsDisabledError
from .config import ARCHIVES_DIR, ArchiveConfig, Video, load_config
from .notify import bark
from .storage import append_jsonl, count_jsonl, load_seen_ids, read_json, read_jsonl, write_json

NOTIFY_STATE_PATH = ARCHIVES_DIR / ".notify_state.json"
NOTIFY_INTERVAL = timedelta(hours=8)
BVID_PATTERN = re.compile(r"BV[0-9A-Za-z]+")
MAX_TITLE_LENGTH = 80


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return now_utc().isoformat()


def safe_path_title(title: str, fallback: str) -> str:
    title = title.strip() or fallback
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", title)
    title = re.sub(r"\s+", " ", title).strip(" ._")
    if not title:
        title = fallback
    return title[:MAX_TITLE_LENGTH].strip(" ._") or fallback


def archive_dir_name(title: str, bvid: str) -> str:
    safe_title = safe_path_title(title, bvid)
    return f"{safe_title}__{bvid}"


def find_archive_dir(bvid: str) -> Path | None:
    old_dir = ARCHIVES_DIR / bvid
    if old_dir.exists():
        return old_dir

    suffix = f"__{bvid}"
    for path in ARCHIVES_DIR.iterdir() if ARCHIVES_DIR.exists() else []:
        if path.is_dir() and path.name.endswith(suffix):
            return path
    return None


def video_dir(video: Video) -> Path:
    existing = find_archive_dir(video.bvid)
    if existing is not None:
        return existing
    return ARCHIVES_DIR / archive_dir_name(video.title, video.bvid)


def merge_archive_dirs(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        destination = target / item.name
        if destination.exists():
            continue
        item.rename(destination)
    try:
        source.rmdir()
    except OSError:
        pass


def migrate_archive_dirs() -> None:
    if not ARCHIVES_DIR.exists():
        return

    for path in sorted(ARCHIVES_DIR.iterdir()):
        if not path.is_dir():
            continue
        meta = read_json(path / "meta.json")
        bvid = str(meta.get("bvid") or "").strip()
        if not bvid:
            match = BVID_PATTERN.search(path.name)
            bvid = match.group(0) if match else ""
        if not bvid:
            continue
        target = ARCHIVES_DIR / archive_dir_name(str(meta.get("title") or ""), bvid)
        if path == target:
            continue
        if target.exists():
            merge_archive_dirs(path, target)
        else:
            path.rename(target)


def normalize_comment(reply: dict, bvid: str, parent_rpid: int | None = None) -> dict:
    member = reply.get("member") or {}
    content = reply.get("content") or {}
    return {
        "archived_at": now_iso(),
        "bvid": bvid,
        "rpid": reply.get("rpid"),
        "parent_rpid": parent_rpid,
        "ctime": reply.get("ctime"),
        "like": reply.get("like"),
        "message": content.get("message", ""),
        "mid": member.get("mid"),
        "uname": member.get("uname"),
        "raw": reply,
    }


def archive_comments(api: BiliApi, video: Video, aid: int) -> int:
    path = video_dir(video) / "comments.jsonl"
    seen = load_seen_ids(path, "rpid")
    new_rows = []
    page = 1

    while True:
        try:
            data = api.comments_page(aid, page)
        except CommentsDisabledError as exc:
            print(f"[archive] {video.bvid}: comments disabled; skip comments ({exc.message})")
            return append_jsonl(path, new_rows)
        replies = data.get("replies") or []
        if not replies:
            break

        for reply in replies:
            rpid = reply.get("rpid")
            if rpid is not None and str(rpid) not in seen:
                new_rows.append(normalize_comment(reply, video.bvid))
                seen.add(str(rpid))

            reply_count = int(reply.get("rcount") or 0)
            if reply_count > 0 and rpid is not None:
                try:
                    children = api.comment_replies(aid, int(rpid))
                except CommentsDisabledError as exc:
                    print(
                        f"[archive] {video.bvid}: replies disabled for {rpid}; "
                        f"skip replies ({exc.message})"
                    )
                    children = []
                for child in children:
                    child_rpid = child.get("rpid")
                    if child_rpid is not None and str(child_rpid) not in seen:
                        new_rows.append(normalize_comment(child, video.bvid, int(rpid)))
                        seen.add(str(child_rpid))

        page_info = data.get("page") or {}
        total = int(page_info.get("count") or 0)
        if page * 20 >= total:
            break
        page += 1
        time.sleep(0.5)

    return append_jsonl(path, new_rows)


def parse_danmaku_xml(xml_text: str, bvid: str) -> list[dict]:
    rows = []
    root = ET.fromstring(xml_text)
    for node in root.findall("d"):
        params = (node.attrib.get("p") or "").split(",")
        text = node.text or ""
        fingerprint = hashlib.sha1(
            f"{bvid}|{node.attrib.get('p', '')}|{text}".encode("utf-8")
        ).hexdigest()
        rows.append(
            {
                "archived_at": now_iso(),
                "bvid": bvid,
                "dmid": fingerprint,
                "progress": params[0] if len(params) > 0 else None,
                "mode": params[1] if len(params) > 1 else None,
                "fontsize": params[2] if len(params) > 2 else None,
                "color": params[3] if len(params) > 3 else None,
                "ctime": params[4] if len(params) > 4 else None,
                "pool": params[5] if len(params) > 5 else None,
                "hash": params[6] if len(params) > 6 else None,
                "row_id": params[7] if len(params) > 7 else None,
                "text": text,
                "raw_p": node.attrib.get("p", ""),
            }
        )
    return rows


def archive_danmaku(api: BiliApi, video: Video, cid: int) -> int:
    path = video_dir(video) / "danmaku.jsonl"
    seen = load_seen_ids(path, "dmid")
    rows = [
        row
        for row in parse_danmaku_xml(api.danmaku_xml(cid), video.bvid)
        if str(row["dmid"]) not in seen
    ]
    return append_jsonl(path, rows)


def archive_one(api: BiliApi, video: Video) -> tuple[int, int]:
    view = api.view(video.bvid)
    aid = int(video.aid or view["aid"])
    cid = int(video.cid or view["cid"])
    resolved_video = Video(
        bvid=video.bvid,
        title=video.title or view.get("title", ""),
        aid=aid,
        cid=cid,
    )

    write_json(
        video_dir(resolved_video) / "meta.json",
        {
            "archived_at": now_iso(),
            "bvid": resolved_video.bvid,
            "aid": aid,
            "cid": cid,
            "title": resolved_video.title,
            "owner": view.get("owner", {}),
            "stat": view.get("stat", {}),
            "pubdate": view.get("pubdate"),
            "raw_view": view,
        },
    )
    migrate_archive_dirs()
    comments = archive_comments(api, resolved_video, aid)
    danmaku = archive_danmaku(api, resolved_video, cid)
    return comments, danmaku


def resolve_discovered_upload_videos(api: BiliApi, config: ArchiveConfig) -> list[Video]:
    discover_uploads = config.discover_uploads
    if not discover_uploads.enabled:
        return []

    mid = api.current_user_mid() if discover_uploads.mid == "auto" else int(discover_uploads.mid)
    rows = api.uploaded_videos(mid, discover_uploads.limit)
    videos = []
    for row in rows:
        bvid = str(row.get("bvid", "")).strip()
        if not bvid:
            continue
        videos.append(
            Video(
                bvid=bvid,
                title=str(row.get("title", "")).strip(),
                aid=row.get("aid"),
            )
        )
    print(f"[archive] discovered {len(videos)} uploaded videos from mid {mid}")
    return videos


def merge_videos(*groups: list[Video]) -> list[Video]:
    merged = []
    seen = set()
    for group in groups:
        for video in group:
            if video.bvid in seen:
                continue
            merged.append(video)
            seen.add(video.bvid)
    return merged


def parse_iso_datetime(value: str | None, fallback: datetime) -> datetime:
    if not value:
        return fallback
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return fallback


def load_notify_state(now: datetime) -> dict:
    if not NOTIFY_STATE_PATH.exists():
        return {
            "last_notified_at": now.isoformat(),
            "pending_comments": 0,
            "pending_danmaku": 0,
        }
    try:
        return json.loads(NOTIFY_STATE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {
            "last_notified_at": now.isoformat(),
            "pending_comments": 0,
            "pending_danmaku": 0,
        }


def maybe_send_summary_notification(total_comments: int, total_danmaku: int) -> None:
    now = now_utc()
    state = load_notify_state(now)
    pending_comments = int(state.get("pending_comments") or 0) + total_comments
    pending_danmaku = int(state.get("pending_danmaku") or 0) + total_danmaku
    if not pending_comments and not pending_danmaku:
        return

    last_notified_at = parse_iso_datetime(state.get("last_notified_at"), now)

    if now - last_notified_at >= NOTIFY_INTERVAL:
        bark(
            "Bili archive summary",
            f"past 8h new comments: {pending_comments}, new danmaku: {pending_danmaku}",
        )
        state = {
            "last_notified_at": now.isoformat(),
            "pending_comments": 0,
            "pending_danmaku": 0,
        }
    else:
        state = {
            "last_notified_at": last_notified_at.isoformat(),
            "pending_comments": pending_comments,
            "pending_danmaku": pending_danmaku,
        }

    write_json(NOTIFY_STATE_PATH, state)


def markdown_escape(value: object) -> str:
    text = str(value or "")
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ").strip()


def format_epoch(value: object) -> str:
    try:
        timestamp = int(value)
    except (TypeError, ValueError):
        return ""
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def format_progress(value: object) -> str:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return ""
    minutes = int(seconds // 60)
    seconds = int(seconds % 60)
    return f"{minutes:02d}:{seconds:02d}"


def newest_rows(rows: list[dict], limit: int) -> list[dict]:
    return list(reversed(rows[-limit:]))


def render_video_readme(path: Path) -> None:
    meta = read_json(path / "meta.json")
    if not meta:
        return

    comments = read_jsonl(path / "comments.jsonl")
    danmaku = read_jsonl(path / "danmaku.jsonl")
    title = str(meta.get("title") or meta.get("bvid") or path.name)
    bvid = str(meta.get("bvid") or "")
    owner = (meta.get("owner") or {}).get("name", "")
    pubdate = format_epoch(meta.get("pubdate"))
    archived_at = str(meta.get("archived_at") or "")

    lines = [
        f"# {title}",
        "",
        f"- BV: `{bvid}`",
        f"- UP: {owner or '-'}",
        f"- 发布时间: {pubdate or '-'}",
        f"- 最近归档: {archived_at or '-'}",
        f"- 评论数: {len(comments)}",
        f"- 弹幕数: {len(danmaku)}",
        "",
        "## 最新评论",
        "",
    ]

    recent_comments = newest_rows(comments, 30)
    if recent_comments:
        for row in recent_comments:
            when = format_epoch(row.get("ctime")) or str(row.get("archived_at") or "")
            uname = markdown_escape(row.get("uname") or row.get("mid") or "unknown")
            message = markdown_escape(row.get("message"))
            lines.append(f"- {when} @{uname}: {message}")
    else:
        lines.append("- 暂无评论归档。")

    lines.extend(["", "## 最新弹幕", ""])
    recent_danmaku = newest_rows(danmaku, 50)
    if recent_danmaku:
        for row in recent_danmaku:
            progress = format_progress(row.get("progress"))
            text = markdown_escape(row.get("text"))
            lines.append(f"- {progress or '--:--'} {text}")
    else:
        lines.append("- 暂无弹幕归档。")

    (path / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def archive_entries() -> list[dict]:
    entries = []
    if not ARCHIVES_DIR.exists():
        return entries

    for path in sorted(ARCHIVES_DIR.iterdir(), key=lambda item: item.name.lower()):
        if not path.is_dir():
            continue
        meta = read_json(path / "meta.json")
        if not meta:
            continue
        entries.append(
            {
                "path": path,
                "title": str(meta.get("title") or path.name),
                "bvid": str(meta.get("bvid") or ""),
                "comments": count_jsonl(path / "comments.jsonl"),
                "danmaku": count_jsonl(path / "danmaku.jsonl"),
                "archived_at": str(meta.get("archived_at") or ""),
            }
        )
    return entries


def render_archive_index(entries: list[dict]) -> None:
    lines = [
        "# Bili Archive",
        "",
        f"最后更新：{now_iso()}",
        "",
        "| 视频 | BV | 评论数 | 弹幕数 | 最近归档 |",
        "|---|---:|---:|---:|---|",
    ]
    for entry in entries:
        title = markdown_escape(entry["title"])
        path_name = quote(entry["path"].name)
        lines.append(
            f"| [{title}]({path_name}/) | `{entry['bvid']}` | "
            f"{entry['comments']} | {entry['danmaku']} | {markdown_escape(entry['archived_at'])} |"
        )
    if not entries:
        lines.append("| 暂无归档 |  | 0 | 0 |  |")

    (ARCHIVES_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def render_markdown() -> None:
    migrate_archive_dirs()
    entries = archive_entries()
    for entry in entries:
        render_video_readme(entry["path"])
    render_archive_index(entries)


def main() -> int:
    config = load_config()
    api = BiliApi()
    videos = merge_videos(resolve_discovered_upload_videos(api, config), config.videos)
    if not videos:
        print("[archive] no videos configured")
        return 0

    failures = []
    total_comments = 0
    total_danmaku = 0

    for video in videos:
        try:
            comments, danmaku = archive_one(api, video)
            total_comments += comments
            total_danmaku += danmaku
            print(f"[archive] {video.bvid}: +{comments} comments, +{danmaku} danmaku")
        except Exception as exc:
            failures.append(f"{video.bvid}: {exc}")
            print(f"[archive] failed {video.bvid}: {exc}", file=sys.stderr)

    if failures:
        render_markdown()
        return 1
    maybe_send_summary_notification(total_comments, total_danmaku)
    render_markdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
