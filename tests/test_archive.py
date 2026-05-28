from pathlib import Path
from datetime import datetime, timezone
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.modules.setdefault("requests", types.SimpleNamespace(Session=object))

from bili_archive.archive import archive_comments, archive_dir_name, maybe_send_summary_notification, render_markdown
from bili_archive.storage import write_json
from bili_archive.bili_api import BiliApi, CommentsDisabledError
from bili_archive.config import Video, get_bark_key, load_config


class CommentsDisabledApi:
    def comments_page(self, aid: int, page: int, page_size: int = 20) -> dict:
        raise CommentsDisabledError("当前页面评论功能已关闭", "https://api.bilibili.com/x/v2/reply")


class ArchiveTests(unittest.TestCase):
    def test_archive_comments_skips_disabled_comments(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir, patch(
            "bili_archive.archive.ARCHIVES_DIR", Path(tmpdir)
        ):
            count = archive_comments(CommentsDisabledApi(), Video("BVdisabled"), aid=1)

        self.assertEqual(count, 0)

    def test_get_bark_key_accepts_full_url(self) -> None:
        with patch.dict(
            "os.environ",
            {"BILI_PIPELINE_BARK_KEY": "https://api.day.app/example-key/title/body"},
            clear=False,
        ):
            self.assertEqual(get_bark_key(), "example-key")

    def test_get_json_classifies_comments_disabled(self) -> None:
        api = BiliApi.__new__(BiliApi)

        class Response:
            def raise_for_status(self) -> None:
                return None

            def json(self) -> dict:
                return {"code": 12061, "message": "当前页面评论功能已关闭"}

        class Session:
            def get(self, url: str, params: dict | None = None, timeout: int = 15) -> Response:
                return Response()

        api.session = Session()

        with self.assertRaises(CommentsDisabledError):
            api.get_json("https://api.bilibili.com/x/v2/reply")

    def test_archive_dir_name_keeps_title_and_bvid(self) -> None:
        self.assertEqual(
            archive_dir_name("标题 / with bad: chars?", "BV123"),
            "标题 _ with bad_ chars__BV123",
        )

    def test_render_markdown_migrates_old_bvid_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir, patch(
            "bili_archive.archive.ARCHIVES_DIR", Path(tmpdir)
        ):
            old_dir = Path(tmpdir) / "BV123"
            write_json(
                old_dir / "meta.json",
                {
                    "bvid": "BV123",
                    "title": "我的稿件",
                    "archived_at": "2026-05-27T00:00:00+00:00",
                },
            )

            render_markdown()

            new_dir = Path(tmpdir) / "我的稿件__BV123"
            self.assertTrue(new_dir.exists())
            self.assertTrue((new_dir / "README.md").exists())
            self.assertTrue((Path(tmpdir) / "README.md").exists())

    def test_summary_notification_sends_existing_pending_after_interval(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir, patch(
            "bili_archive.archive.NOTIFY_STATE_PATH", Path(tmpdir) / ".notify_state.json"
        ), patch(
            "bili_archive.archive.now_utc",
            return_value=datetime(2026, 5, 28, 4, 30, tzinfo=timezone.utc),
        ), patch("bili_archive.archive.bark") as bark:
            write_json(
                Path(tmpdir) / ".notify_state.json",
                {
                    "last_notified_at": "2026-05-27T16:15:00+00:00",
                    "pending_comments": 4,
                    "pending_danmaku": 15,
                },
            )

            maybe_send_summary_notification(0, 0)

            bark.assert_called_once()

    def test_load_config_uses_discover_uploads_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "videos.toml"
            path.write_text(
                "[discover_uploads]\nenabled = true\nmid = \"auto\"\nlimit = 12\n",
                encoding="utf-8",
            )

            config = load_config(path)

            self.assertTrue(config.discover_uploads.enabled)
            self.assertEqual(config.discover_uploads.limit, 12)


if __name__ == "__main__":
    unittest.main()
