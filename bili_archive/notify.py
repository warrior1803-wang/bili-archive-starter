from urllib.parse import quote

import requests

from .config import get_bark_key


def bark(title: str, body: str) -> None:
    key = get_bark_key()
    if not key:
        print("[notify] BILI_PIPELINE_BARK_KEY not set; skip Bark notification")
        return

    url = f"https://api.day.app/{quote(key, safe='')}/{quote(title, safe='')}/{quote(body, safe='')}"
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        print(f"[notify] sent: {title}")
    except Exception as exc:
        print(f"[notify] failed: {exc}")

