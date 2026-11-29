"""Collect public headlines for the XiaoDou editorial queue."""
import json
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import escape, unescape
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "data/radar.json"
ALIAS_CACHE = ROOT / "data/radar-aliases.json"
PAGE = ROOT / "docs/radar.md"
CHINA = timezone(timedelta(hours=8))
SCAN_TRIGGERS = {"schedule": "自动定时", "push": "仓库更新", "workflow_dispatch": "手动运行"}
GITHUB_REPOS = "GitHub · 仓库搜索"
PRODUCT_NAME = re.compile(r"(?<!红)小豆(?!包|馅|沙|粥|糕|饼)")


def google(query):
    return "https://news.google.com/rss/search?" + urlencode(
        {"q": query, "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"}
    )


FEEDS = {
    "Google 新闻 · 实测": google('"小豆" "豆包" (实测 OR 体验 OR 玩法) when:7d'),
    "Google 新闻 · 工作流": google('"小豆" "豆包" (抖音 OR 飞书 OR 提示词) when:7d'),
    "Google 新闻 · 社区": google('"小豆" "豆包" (site:linux.do OR site:weibo.com OR site:watcha.cn OR site:github.com) when:7d'),
    "Google 新闻 · 知乎与视频社区": google(
        '"小豆" "豆包" (实测 OR 上手 OR 试用 OR 体验) '
        '(site:zhihu.com OR site:bilibili.com OR site:xiaohongshu.com OR site:x.com) when:7d'
    ),
    "Google 新闻 · 抖音与公众号": google(
        '"小豆" "豆包" (site:douyin.com OR site:mp.weixin.qq.com) when:7d'
    ),
    "Bing 新闻": "https://www.bing.com/news/search?" + urlencode(
        {"q": '"豆包" "小豆" 实测 玩法', "format": "rss"}
    ),
    GITHUB_REPOS: "https://api.github.com/search/repositories?" + urlencode(
        {"q": '"小豆" "豆包" in:name,description fork:false', "sort": "updated", "per_page": 50}
    ),
    "华尔街见闻": "https://dedicated.wallstreetcn.com/rss.xml",
    "IT之家": "https://www.ithome.com/rss/",
}


def canonical_url(url):
    parts = urlsplit(url.strip())
    if parts.hostname and parts.hostname.endswith(".bing.com"):
        destination = parse_qs(parts.query).get("url", [""])[0]
        if destination:
            parts = urlsplit(destination)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
        return ""
    params = parse_qs(parts.query, keep_blank_values=True)
    for name in list(params):
        if name.lower().startswith("utm_") or name in {"gclid", "fbclid", "oc"}:
            del params[name]
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or "/", urlencode(params, doseq=True), ""))


def normalize_title(title):
    return re.sub(r"[^\w]+", "", unicodedata.normalize("NFKC", title).casefold())


def article_key(url):
    parts = urlsplit(canonical_url(url))
    host = parts.hostname
    if host in {"www.sohu.com", "m.sohu.com"} and re.fullmatch(r"/a/\d+_\d+/?", parts.path):
        return "sohu:" + parts.path.rstrip("/")
    if host in {"www.nbd.com.cn", "m.nbd.com.cn"} and re.fullmatch(r"/articles/\d{4}-\d{2}-\d{2}/\d+\.html", parts.path):
        return "nbd:" + parts.path
    if host in {"laohu8.com", "www.laohu8.com"}:
        post = re.fullmatch(r"/(?:m/)?post/(\d+)/?", parts.path)
        if post:
            return "laohu:" + post[1]
    if host == "linux.do":
        post = re.fullmatch(r"/t/[^/]+/([0-9]+)(?:/([0-9]+))?/?", parts.path)
        if post:
            reply = post[2]
            return f"linux-do:{post[1]}:{reply}" if reply and reply != "1" else f"linux-do:{post[1]}"
    if host in {"weibo.com", "www.weibo.com", "m.weibo.cn", "sina.cn", "www.sina.cn"}:
        post = re.fullmatch(r"/(?:\d+/|news/)?detail/(\d+)(?:\.html)?/?", parts.path)
        if post:
            return "weibo:" + post[1]
    if host in {"x.com", "www.x.com", "twitter.com", "mobile.twitter.com", "www.twitter.com"}:
        post = re.fullmatch(r"/[^/]+/status/(\d+)/?", parts.path)
        if post:
            return "x:" + post[1]
    if host in {"douyin.com", "www.douyin.com", "m.douyin.com", "iesdouyin.com", "www.iesdouyin.com"}:
        video = re.fullmatch(r"/(?:share/)?video/([0-9]+)/?", parts.path)
        if video:
            return "douyin-video:" + video[1]
    if host in {"bilibili.com", "www.bilibili.com", "m.bilibili.com"}:
        video = re.fullmatch(r"/video/(BV[0-9A-Za-z]{10}|av[0-9]+)/?", parts.path)
        if video:
            part = parse_qs(parts.query).get("p", ["1"])[0]
            suffix = f":{part}" if re.fullmatch(r"(?:[2-9]|[1-9][0-9]+)", part) else ""
            return "bilibili-video:" + video[1] + suffix
    return parts.geturl()


def google_article(url):
    parts = urlsplit(url)
    return parts.hostname == "news.google.com" and parts.path.startswith(("/rss/articles/", "/articles/"))


def classify_headline(title, publisher=""):
    if publisher == GITHUB_REPOS:
        return "GitHub 开源项目线索"
    if "小豆" in title and not PRODUCT_NAME.search(title):
        return None
    if re.search(
        r"抓码站|买码|卖码|邀请码(出售|交易|接力|互助|主要靠)|求.{0,8}邀请码|"
        r"邀请码.{0,12}(元|块|套利|炒|卖到|被抢疯)|邀请码\s*[:：]\s*[A-Z0-9]{5,12}\b|"
        r"一码难求.{0,10}(全是黄牛|黄牛开价)",
        title,
    ):
        return None
    if re.search(r"内测招募|内测名额.{0,15}(手慢无|申请|招募)", title):
        return None
    if re.search(r"帮大家梳理.{0,18}实测|一手评测来了.{0,8}这个说|转述.{0,12}(测评|实测)|转载.{0,12}(测评|实测)", title):
        return "其他公开线索"
    if publisher.casefold() == "x" and not re.search(
        r"^实测|试用[了过]|试完|我.{0,12}(用小豆|让小豆|实测|刚用|刚试|测了)",
        title,
    ):
        return None
    if re.search(r"实测|上手|测评|玩法|复盘|搭建|整理|试用|体验(?:小豆|[:：])|怎么用|教程", title):
        return "上手体验线索"
    if re.search(r"公测|上线|发布", title):
        return None
    return "其他公开线索"


def read_feed(request):
    for attempt in range(2):
        try:
            with urlopen(request, timeout=18) as response:
                return response.read(8_000_001)
        except (URLError, TimeoutError, ConnectionResetError) as error:
            if isinstance(error, HTTPError):
                retry = error.code in {500, 502, 503, 504} and not (error.headers and error.headers.get("Retry-After"))
            else:
                reason = error.reason if isinstance(error, URLError) else error
                retry = isinstance(reason, (TimeoutError, ConnectionResetError))
            if attempt or not retry:
                raise
            sleep(2)


def collect(label, url, now):
    if label == GITHUB_REPOS:
        return collect_repositories(url, now)
    request = Request(url, headers={"User-Agent": "AwesomeXiaodou-Radar/1.0"})
    body = read_feed(request)
    if len(body) > 8_000_000 or b"<!DOCTYPE" in body.upper():
        raise ValueError("unsupported feed document")
    tree = ET.fromstring(body)
    channel = tree.find("channel")
    if channel is None:
        raise ValueError("expected an RSS channel")
    candidates = []
    for item in channel.findall("item"):
        headline = " ".join(unescape(item.findtext("title", "")).split())
        publisher = " ".join(item.findtext("source", "").split())
        suffix = " - " + publisher
        if publisher and headline.endswith(suffix):
            headline = headline[:-len(suffix)]
        description = item.findtext("description", "")[:1500]
        text = headline + " " + description
        if not PRODUCT_NAME.search(headline) or not any(term in text for term in ("豆包", "字节", "个人助理", "Personal Agent")):
            continue
        try:
            link = canonical_url(item.findtext("link", ""))
            published = parsedate_to_datetime(item.findtext("pubDate", "")).astimezone(CHINA)
        except (ValueError, TypeError, OverflowError):
            continue
        if not publisher and article_key(link).startswith("x:"):
            publisher = "X"
        if classify_headline(headline, publisher) is None:
            continue
        if link and now - timedelta(days=7) <= published <= now + timedelta(hours=1):
            candidates.append({"title": headline[:140], "url": link,
                               "published": published.isoformat(timespec="minutes"),
                               "first_seen": now.isoformat(timespec="minutes"),
                               "feed": label, "publisher": publisher[:80]})
    return candidates


def collect_repositories(url, now):
    headers = {"User-Agent": "AwesomeXiaodou-Radar/1.0", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}
    request = Request(url, headers=headers)
    if token := os.environ.get("GH_TOKEN"):
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    body = read_feed(request)
    if len(body) > 8_000_000:
        raise ValueError("GitHub repository response is too large")
    result = json.loads(body)
    if (not isinstance(result, dict) or result.get("incomplete_results") is not False
            or not isinstance(result.get("items"), list)):
        raise ValueError("GitHub repository search did not finish")

    candidates = []
    current_repo = os.environ.get("GITHUB_REPOSITORY", "Fangx-AI/awesome-xiaodou").lower()
    for item in result["items"]:
        name, description = item.get("full_name", ""), item.get("description") or ""
        if (not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", name)
                or name.lower() == current_repo or item.get("archived") or item.get("fork")):
            continue
        if not PRODUCT_NAME.search(description) or "豆包" not in description or "邀请码" in description:
            continue
        try:
            pushed = datetime.fromisoformat(item["pushed_at"]).astimezone(CHINA)
        except (KeyError, TypeError, ValueError):
            continue
        if now - timedelta(days=7) <= pushed <= now:
            candidates.append({"title": name, "url": f"https://github.com/{name}",
                               "published": pushed.isoformat(timespec="minutes"),
                               "first_seen": now.isoformat(timespec="minutes"),
                               "feed": GITHUB_REPOS, "publisher": GITHUB_REPOS})
    return candidates


def markdown_text(value):
    return re.sub(r'([\\`*_\[\]~!|@])', r'\\\1', escape(value))


def output_page(rows, now, failures, candidate_counts=None, schedule_report=""):
    lines = [
        "# 小豆玩法雷达", "",
        "这里收集近 7 天的公开新闻和社区线索。GitHub 每 15 分钟排程，可能延迟或跳过。首页、玩法或来源更新也会触发扫描。"
        "线索和扫描结果未变时，页面保留最近的快照。扫描运行记录列出每一轮实际触发的时间和结果。"
        "文章标索引发布时间，GitHub 项目标最近推送时间（北京时间）。已读仓库在核对日期之后再有推送，会重新进入待整理列表。"
        "已识别为同一篇文章的标题与链接会在七天内继续用于去重。"
        "抖音和 B 站公开链接带有明确视频编号时，按视频编号去重，B 站不同分 P 分别保留。"
        "LINUX DO 同一主题的不同语言链接合并，独立楼层链接保留。"
        "遇到 Google 新闻的跳转链接，可以用旁边的标题搜索找原文。"
        "已读原文并纳入玩法的报道可在来源登记里查到。", "",
        "[回到玩法库](../README.md) · [查看扫描运行记录](https://github.com/Fangx-AI/awesome-xiaodou/actions/workflows/radar.yml)"
        " · [仅看自动定时扫描](https://github.com/Fangx-AI/awesome-xiaodou/actions/workflows/radar.yml?query=event%3Aschedule)"
        " · [分享一个玩法](https://github.com/Fangx-AI/awesome-xiaodou/issues/new?template=submit-playbook.yml)", "",
        "社区讨论：[观猹 · 小豆产品页](https://watcha.cn/products/xiao-dou) · [已整理的玩法更新](updates.md) · [来源登记](source-ledger.md)", "",
    ]
    succeeded = len(FEEDS) - len(failures)
    lines.extend([f"生成快照时读到 {succeeded}/{len(FEEDS)} 个检索入口。", ""])
    scan = f"快照扫描时间：{now:%Y-%m-%d %H:%M}（北京时间）"
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    if re.fullmatch(r"[0-9]+", run_id):
        scan += f" · [生成此快照的扫描](https://github.com/Fangx-AI/awesome-xiaodou/actions/runs/{run_id})"
    lines.extend([scan, ""])
    if schedule_report:
        lines.extend(["### 快照时的自动定时扫描", "", schedule_report.strip(), ""])
    if failures:
        labels = "、".join(markdown_text(name) for name in failures)
        lines.extend([f"生成快照时未读到：{labels}。", ""])
    if candidate_counts is not None:
        lines.extend(["<details>", "<summary>查看各入口本轮命中的候选数</summary>", "",
                      "候选数为去重前的数量。读到 0 条表示本轮没有匹配，不代表平台上没有内容。", ""])
        for label in FEEDS:
            count = candidate_counts.get(label)
            status = "未读到" if count is None else f"{count} 条"
            lines.append(f"- {markdown_text(label)}　{status}")
        lines.extend(["", "</details>", ""])
    if not succeeded:
        lines.extend(["所有来源均未读到，以下保留上一次线索。", ""])
    groups = {"上手体验线索": [], "GitHub 开源项目线索": [], "其他公开线索": []}
    for row in rows:
        category = classify_headline(row["title"], row["publisher"])
        if category:
            groups[category].append(row)
    latest = max((row["first_seen"] for leads in groups.values() for row in leads), default=None)
    if latest:
        lines.extend([f"最新入列：{latest[:16].replace('T', ' ')}（北京时间）", ""])
    for category, leads in groups.items():
        if not leads:
            continue
        lines.extend([f"## {category}", ""])
        for row in leads:
            link = quote(row["url"], safe=":/?&=%+-._~#")
            source = markdown_text(row["publisher"] or row["feed"])
            title = markdown_text(row["title"])
            entry = f'- {row["published"][:16].replace("T", " ")} · [{title}](<{link}>) · {source}'
            if google_article(row["url"]):
                query = " ".join(filter(None, (row["title"][:90], row["publisher"])))
                search = "https://cn.bing.com/search?" + urlencode({"q": query})
                entry += f" · [搜标题找原文](<{search}>)"
            lines.append(entry)
        lines.append("")
    if not latest and not failures:
        lines.append("近 7 天暂无新线索。")
    elif not latest:
        lines.append("目前没有可展示的线索，仍有来源待检查。")
    return "\n".join(lines) + "\n"


def write_page(rows, now, failures, candidate_counts=None, schedule_report=""):
    page = output_page(rows, now, failures, candidate_counts, schedule_report)
    previous_page = PAGE.read_text(encoding="utf-8") if PAGE.exists() else ""
    stamp = r"^快照扫描时间：(\d{4}-\d{2}-\d{2})[^\n]*"
    if re.sub(stamp, r"\1", page, flags=re.M) != re.sub(stamp, r"\1", previous_page, flags=re.M):
        PAGE.write_text(page, encoding="utf-8")


def link_aliases(groups, keys):
    group = set(keys)
    for key in keys:
        group.update(groups.get(key, ()))
    for key in group:
        groups[key] = group


def merge_queue(previous, scanned, existing, now, known_aliases=()):
    reviewed_urls = {
        article_key(url)
        for source in existing
        for url in (source["url"], source.get("mirror"))
        if url
    }
    reviewed_titles = {normalize_title("豆包推出小豆，大厂争夺个人AI入口")}
    video_keys = ("douyin-video:", "bilibili-video:")
    unique_post_keys = (*video_keys, "linux-do:")
    reviewed_titles.update(normalize_title(source["title"]) for source in existing
                           if source.get("title") and not article_key(source["url"]).startswith(video_keys))
    reviewed = {("url", url) for url in reviewed_urls} | {("title", title) for title in reviewed_titles}
    review_days = {}
    for source in existing:
        if source.get("checked"):
            key = article_key(source["url"]).lower().rstrip("/")
            review_days[key] = max(review_days.get(key, ""), source["checked"])
    cutoff = now - timedelta(days=7)
    aliases, observations, candidates = {}, [], []
    for entry in known_aliases:
        if datetime.fromisoformat(entry["published"]) >= cutoff:
            keys = tuple(map(tuple, entry["keys"]))
            link_aliases(aliases, keys)
            observations.append((keys[0], entry["published"], entry["first_seen"]))
    for row in previous + scanned:
        if datetime.fromisoformat(row["published"]) < cutoff:
            continue
        title = normalize_title(row["title"])
        url = article_key(row["url"])
        publisher = "X" if url.startswith("x:") else row["publisher"]
        if classify_headline(row["title"], publisher) is None:
            continue
        title_key, url_key = ("title", title), ("url", url)
        keys = (url_key,) if url.startswith(unique_post_keys) else (title_key, url_key)
        link_aliases(aliases, keys)
        observations.append((url_key, row["published"], row["first_seen"]))
        candidates.append((url_key, {**row, "publisher": publisher}))

    # Keep proven aliases even after a reviewed article leaves the visible queue.
    history = {}
    for key, published, first_seen in observations:
        group = aliases[key]
        if len(group) > 2:
            identifier = min(group)
            latest, earliest = history.get(identifier, (published, first_seen))
            history[identifier] = (max(latest, published), min(earliest, first_seen))
    recent_aliases = [{"keys": sorted(aliases[key]), "published": latest, "first_seen": earliest}
                      for key, (latest, earliest) in sorted(history.items())]

    by_group = {}
    for key, row in candidates:
        group = aliases[key]
        review_day = review_days.get(key[1].lower().rstrip("/")) if row["publisher"] == GITHUB_REPOS else None
        if review_day and row["published"][:10] <= review_day:
            continue
        if review_day is None and not group.isdisjoint(reviewed):
            continue
        identifier = min(group)
        current = by_group.get(identifier)
        if current is None:
            by_group[identifier] = row
        else:
            best = row if (row["publisher"] == GITHUB_REPOS and (
                               current["publisher"] != GITHUB_REPOS or row["published"] > current["published"])
                           or google_article(current["url"]) and not google_article(row["url"])) else current
            by_group[identifier] = {**best, "first_seen": min(current["first_seen"], row["first_seen"])}
    queue = [{**row, "first_seen": history.get(key, (None, row["first_seen"]))[1]}
             for key, row in by_group.items()]
    queue.sort(key=lambda row: (row["published"], row["url"]), reverse=True)
    return queue[:80], recent_aliases


def main():
    now = datetime.now(CHINA)
    summary = []
    scanned = []
    failures = []
    candidate_counts = {}
    with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        jobs = {label: pool.submit(collect, label, url, now) for label, url in FEEDS.items()}
        for label, job in jobs.items():
            try:
                rows = job.result()
                scanned.extend(rows)
                candidate_counts[label] = len(rows)
                summary.append(f"- {label}：{len(rows)} 条候选")
            except (OSError, ValueError, ET.ParseError) as error:
                failures.append(label)
                detail = f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__
                summary.append(f"- {label}：失败 ({detail})")
    print("\n".join(summary))
    previous = json.loads(QUEUE.read_text(encoding="utf-8")) if QUEUE.exists() else []
    all_failed = len(failures) == len(FEEDS)
    if all_failed:
        queue = previous
        result = f"入口均未读到，沿用上次保留的 {len(previous)} 条线索。"
    else:
        existing = json.loads((ROOT / "data/sources.json").read_text(encoding="utf-8"))
        known_aliases = json.loads(ALIAS_CACHE.read_text(encoding="utf-8")) if ALIAS_CACHE.exists() else []
        queue, recent_aliases = merge_queue(previous, scanned, existing, now, known_aliases)
        QUEUE.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        ALIAS_CACHE.write_text(json.dumps(recent_aliases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        change = "线索列表有变动。" if queue != previous else "线索列表无变动。"
        result = f"检索候选 {len(scanned)} 条，合并重复项并排除已登记来源后，近 7 天待整理 {len(queue)} 条。{change}"
    if summary_path := os.environ.get("GITHUB_STEP_SUMMARY"):
        trigger = SCAN_TRIGGERS.get(os.environ.get("GITHUB_EVENT_NAME"), "来源未记录")
        with open(summary_path, "a", encoding="utf-8") as log:
            log.write(f"## 数据源扫描\n\n实际检查时间 {now:%Y-%m-%d %H:%M}（北京时间）。"
                      f"触发方式为{trigger}。读到 {len(FEEDS) - len(failures)}/{len(FEEDS)} 个入口。\n\n"
                      f"{result}\n\n" + "\n".join(summary) + "\n")
    schedule_report = os.environ.get("RADAR_SCHEDULE_REPORT")
    schedule = Path(schedule_report).read_text(encoding="utf-8") if schedule_report else ""
    write_page(queue, now, failures, candidate_counts, schedule)
    if all_failed:
        raise SystemExit("All feed requests failed; preserved the existing queue.")
    print(result)


if __name__ == "__main__":
    main()
