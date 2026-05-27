import hashlib
import time
from typing import Any
from urllib.parse import quote

import requests

from .config import get_cookie_header


BASE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Referer": "https://www.bilibili.com/",
}

WBI_MIXIN_KEY_TABLE = [
    46,
    47,
    18,
    2,
    53,
    8,
    23,
    32,
    15,
    50,
    10,
    31,
    58,
    3,
    45,
    35,
    27,
    43,
    5,
    49,
    33,
    9,
    42,
    19,
    29,
    28,
    14,
    39,
    12,
    38,
    41,
    13,
    37,
    48,
    7,
    16,
    24,
    55,
    40,
    61,
    26,
    17,
    0,
    1,
    60,
    51,
    30,
    4,
    22,
    25,
    54,
    21,
    56,
    59,
    6,
    63,
    57,
    62,
    11,
    36,
    20,
    34,
    44,
    52,
]


class BiliApiError(RuntimeError):
    def __init__(self, message: str, url: str, code: int | None = None) -> None:
        super().__init__(f"{message}: {url}")
        self.message = message
        self.url = url
        self.code = code


class CommentsDisabledError(BiliApiError):
    pass


class BiliApi:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update(BASE_HEADERS)
        self.session.headers["Cookie"] = get_cookie_header()
        self._wbi_key: str | None = None

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> dict:
        response = self.session.get(url, params=params, timeout=15)
        response.raise_for_status()
        data = response.json()
        if data.get("code") not in (0, None):
            message = data.get("message") or data.get("msg") or "Bilibili API error"
            code = data.get("code")
            if "评论功能已关闭" in message:
                raise CommentsDisabledError(message, url, code)
            raise BiliApiError(message, url, code)
        return data

    def nav(self) -> dict:
        data = self.get_json("https://api.bilibili.com/x/web-interface/nav")
        return data.get("data") or {}

    def current_user_mid(self) -> int:
        nav = self.nav()
        if not nav.get("isLogin"):
            raise RuntimeError("Bilibili cookie is not logged in")
        mid = int(nav.get("mid") or 0)
        if not mid:
            raise RuntimeError("Could not read current Bilibili user mid")
        return mid

    def wbi_key(self) -> str:
        if self._wbi_key is not None:
            return self._wbi_key

        wbi_img = self.nav().get("wbi_img") or {}
        img_key = self._file_stem(wbi_img.get("img_url", ""))
        sub_key = self._file_stem(wbi_img.get("sub_url", ""))
        raw_key = img_key + sub_key
        if not raw_key:
            raise RuntimeError("Could not read Bilibili WBI keys")

        self._wbi_key = "".join(raw_key[index] for index in WBI_MIXIN_KEY_TABLE)[:32]
        return self._wbi_key

    def signed_wbi_params(self, params: dict[str, Any]) -> dict[str, Any]:
        signed = {key: value for key, value in params.items() if value is not None}
        signed["wts"] = int(time.time())
        clean = {
            key: "".join(char for char in str(value) if char not in "!'()*")
            for key, value in signed.items()
        }
        query = "&".join(
            f"{quote(str(key), safe='')}={quote(clean[key], safe='')}"
            for key in sorted(clean)
        )
        clean["w_rid"] = hashlib.md5((query + self.wbi_key()).encode()).hexdigest()
        return clean

    def get_wbi_json(self, url: str, params: dict[str, Any]) -> dict:
        return self.get_json(url, self.signed_wbi_params(params))

    @staticmethod
    def _file_stem(url: str) -> str:
        filename = url.rsplit("/", 1)[-1].split("?", 1)[0]
        return filename.split(".", 1)[0]

    def view(self, bvid: str) -> dict:
        data = self.get_json(
            "https://api.bilibili.com/x/web-interface/view",
            {"bvid": bvid},
        )
        return data.get("data") or {}

    def uploaded_videos(self, mid: int, limit: int = 50) -> list[dict]:
        videos = []
        page = 1
        page_size = min(max(limit, 1), 50)
        while len(videos) < limit:
            data = self.get_wbi_json(
                "https://api.bilibili.com/x/space/wbi/arc/search",
                {
                    "mid": mid,
                    "pn": page,
                    "ps": min(page_size, limit - len(videos)),
                    "order": "pubdate",
                    "platform": "web",
                    "web_location": 1550101,
                },
            ).get("data") or {}
            batch = ((data.get("list") or {}).get("vlist")) or []
            if not batch:
                return videos
            videos.extend(batch)
            page_info = data.get("page") or {}
            total = int(page_info.get("count") or len(videos))
            if len(videos) >= total:
                return videos[:limit]
            page += 1
            time.sleep(0.3)
        return videos[:limit]

    def comments_page(self, aid: int, page: int, page_size: int = 20) -> dict:
        data = self.get_json(
            "https://api.bilibili.com/x/v2/reply",
            {
                "type": 1,
                "oid": aid,
                "pn": page,
                "ps": page_size,
                "sort": 2,
            },
        )
        return data.get("data") or {}

    def comment_replies(self, aid: int, root_rpid: int, page_size: int = 20) -> list[dict]:
        replies = []
        page = 1
        while True:
            data = self.get_json(
                "https://api.bilibili.com/x/v2/reply/reply",
                {
                    "type": 1,
                    "oid": aid,
                    "root": root_rpid,
                    "pn": page,
                    "ps": page_size,
                },
            ).get("data") or {}
            batch = data.get("replies") or []
            replies.extend(batch)
            page_info = data.get("page") or {}
            total = int(page_info.get("count") or len(replies))
            if not batch or len(replies) >= total:
                return replies
            page += 1
            time.sleep(0.3)

    def danmaku_xml(self, cid: int) -> str:
        response = self.session.get(
            "https://api.bilibili.com/x/v1/dm/list.so",
            params={"oid": cid},
            timeout=15,
        )
        response.raise_for_status()
        response.encoding = "utf-8"
        return response.text
