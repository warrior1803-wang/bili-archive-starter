# Bili Archive Starter

Archive comments, nested replies, and danmaku from Bilibili videos on a schedule with GitHub Actions.

This template is meant to be copied into your own **private** archive repository. The code can be public, but the generated archive data may contain usernames, comments, danmaku text, and other interaction context.

## What It Saves

Each archived video is stored under:

```text
archives/<safe title>__<BV id>/
```

Inside each video folder:

- `meta.json`: video metadata and the raw view API payload.
- `comments.jsonl`: comments and nested replies, one JSON object per line.
- `danmaku.jsonl`: danmaku, one JSON object per line.
- `README.md`: a readable summary with recent comments and danmaku.

The archive also generates:

- `archives/README.md`: an overview table for all archived videos.

JSONL is kept as the source of truth because it is append-friendly, resilient, and easy to process later. Markdown is regenerated after each run for reading on GitHub.

## Video Sources

Copy the example config:

```bash
cp videos.example.toml videos.toml
```

`videos.toml` is gitignored by default so you do not accidentally publish your real video list.

### Discover Your Published Videos

The template can discover already-published videos from the Bilibili account behind `BILI_COOKIE`:

```toml
[discover_uploads]
enabled = true
mid = "auto"
limit = 50
```

This only reads your published video list. It does **not** upload, publish, edit, or delete videos.

### Add Extra Videos Manually

You can also archive specific videos:

```toml
[[videos]]
bvid = "BVxxxxxxxxxx"
title = "Optional title"
```

Manual videos and discovered videos are merged and deduplicated by BV id.

## Local Use

Create a virtual environment and install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a local `.env` file:

```bash
BILI_COOKIE='SESSDATA=xxx; bili_jct=xxx; DedeUserID=xxx'
BILI_PIPELINE_BARK_KEY='optional Bark key or full Bark URL'
```

Run the archiver:

```bash
python -m bili_archive.archive
```

## GitHub Actions

1. Create a private GitHub repository from this template.
2. Add repository secrets under `Settings -> Secrets and variables -> Actions`.
3. Required secret:

```text
BILI_COOKIE
```

4. Optional secret:

```text
BILI_PIPELINE_BARK_KEY
```

5. Open `Actions`, choose `Archive Bilibili Interactions`, and run it manually once.

The workflow runs hourly by default. If new comments or danmaku are found, Bark sends at most one summary notification every 8 hours. Failed workflow runs are left to GitHub Actions email notifications.

## Privacy Notes

- Do not commit `.env`, cookies, or secrets.
- Prefer a private repository for generated archives.
- Comments include usernames and user ids because that is part of the comment context.
- Danmaku is stored with text, timing, and raw danmaku metadata; this template does not try to deanonymize danmaku users.
- If you publish this code as a template, keep `archives/` empty except for `.gitkeep`.

## Tests

Run:

```bash
python -m unittest discover -s tests
```
