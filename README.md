# Bili Archive Starter

[English](#english) | [中文](#中文)

## English

Archive comments, nested replies, and danmaku from Bilibili videos on a schedule with GitHub Actions.

This template is meant to be copied into your own **private** archive repository. The code can be public, but generated archive data may contain usernames, comments, danmaku text, and other interaction context.

### What It Saves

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

### Video Sources

Copy the example config:

```bash
cp videos.example.toml videos.toml
```

`videos.toml` is gitignored by default so you do not accidentally publish your real video list.

#### Discover Your Published Videos

The template can discover already-published videos from the Bilibili account behind `BILI_COOKIE`:

```toml
[discover_uploads]
enabled = true
mid = "auto"
limit = 50
```

This only reads your published video list. It does **not** upload, publish, edit, or delete videos.

#### Add Extra Videos Manually

You can also archive specific videos:

```toml
[[videos]]
bvid = "BVxxxxxxxxxx"
title = "Optional title"
```

Manual videos and discovered videos are merged and deduplicated by BV id.

### Local Use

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

### GitHub Actions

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

### Privacy Notes

- Do not commit `.env`, cookies, or secrets.
- Prefer a private repository for generated archives.
- Comments include usernames and user ids because that is part of the comment context.
- Danmaku is stored with text, timing, and raw danmaku metadata; this template does not try to deanonymize danmaku users.
- If you publish this code as a template, keep `archives/` empty except for `.gitkeep`.

### Tests

```bash
python -m unittest discover -s tests
```

## 中文

用 GitHub Actions 定时归档 B 站视频的评论、楼中楼和弹幕。

这个模板适合复制到你自己的**私有**归档仓库里使用。代码可以公开，但生成的归档数据可能包含用户名、评论内容、弹幕文本和互动语境，因此不建议把真实归档数据公开。

### 会保存什么

每个视频会保存在：

```text
archives/<清洗后的标题>__<BV号>/
```

每个视频目录里会有：

- `meta.json`：视频元数据和接口原始返回。
- `comments.jsonl`：评论和楼中楼，一行一个 JSON。
- `danmaku.jsonl`：弹幕，一行一个 JSON。
- `README.md`：方便在 GitHub 上阅读的视频摘要。

归档根目录还会生成：

- `archives/README.md`：所有视频的总览表。

JSONL 会作为完整数据源保留，因为它适合增量追加、不容易因为单条坏数据损坏整份文件，也方便之后统计或转换。Markdown 会在每次运行后重新生成，用来阅读。

### 视频来源

复制示例配置：

```bash
cp videos.example.toml videos.toml
```

`videos.toml` 默认会被 `.gitignore` 忽略，避免你不小心公开真实视频列表。

#### 自动发现已发布视频

模板可以根据 `BILI_COOKIE` 对应的账号自动读取已经发布过的视频列表：

```toml
[discover_uploads]
enabled = true
mid = "auto"
limit = 50
```

这里的 `discover_uploads` 只是“发现已发布稿件”。它只读取视频列表，不会上传、发布、编辑或删除任何视频。

#### 手动添加额外视频

你也可以手动指定视频：

```toml
[[videos]]
bvid = "BVxxxxxxxxxx"
title = "可选标题"
```

自动发现的视频和手动添加的视频会按 BV 号合并去重。

### 本地使用

创建虚拟环境并安装依赖：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

创建本地 `.env` 文件：

```bash
BILI_COOKIE='SESSDATA=xxx; bili_jct=xxx; DedeUserID=xxx'
BILI_PIPELINE_BARK_KEY='可选 Bark key 或完整 Bark URL'
```

运行归档：

```bash
python -m bili_archive.archive
```

### GitHub Actions

1. 用这个模板创建一个私有 GitHub 仓库。
2. 进入 `Settings -> Secrets and variables -> Actions` 添加仓库 secrets。
3. 必填：

```text
BILI_COOKIE
```

4. 可选：

```text
BILI_PIPELINE_BARK_KEY
```

5. 打开 `Actions`，选择 `Archive Bilibili Interactions`，手动运行一次。

默认每小时运行一次。如果发现新评论或新弹幕，Bark 最多每 8 小时发送一次汇总提醒。归档失败时交给 GitHub Actions 邮件通知。

### 隐私说明

- 不要提交 `.env`、Cookie 或任何密钥。
- 生成真实归档数据的仓库建议保持私有。
- 评论会保存用户名和用户 ID，因为这些是评论语境的一部分。
- 弹幕会保存文本、时间点和接口里的原始弹幕元数据；本模板不会尝试反查弹幕用户身份。
- 如果你把这个项目作为公开模板发布，请保持 `archives/` 目录为空，只保留 `.gitkeep`。

### 测试

```bash
python -m unittest discover -s tests
```
