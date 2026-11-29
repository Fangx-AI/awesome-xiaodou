"""Capture GitHub traffic and show public feedback awaiting review."""
import argparse
import json
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote


REPOSITORY = "Fangx-AI/awesome-xiaodou"
GITHUB = f"https://github.com/{REPOSITORY}"
BEIJING = timezone(timedelta(hours=8))
DOWNLOAD_ASSETS = ("xiaodou-app-starters.zip", "xiaodou-skill.zip")
FEEDBACK_LABELS = (
    "app-access", "cold-read", "mode-comparison", "playbook-submission",
    "prompt-feedback", "s0-pilot", "seven-day-trial",
)


def github(path="", *, paginate=False):
    endpoint = f"repos/{REPOSITORY}{path}"
    command = ["gh", "api"]
    if paginate:
        command.extend(("--paginate", "--slurp"))
    result = subprocess.run(
        [*command, endpoint], capture_output=True, text=True, encoding="utf-8", timeout=30, check=True,
    )
    return json.loads(result.stdout)


def feedback_issues():
    pages = github("/issues?state=all&sort=created&direction=asc&per_page=100", paginate=True)
    issues = {issue["number"]: issue for page in pages for issue in page if "pull_request" not in issue}
    return {
        number: issue for number, issue in issues.items()
        if any(label["name"].lower() in FEEDBACK_LABELS for label in issue["labels"])
    }


def feedback_queue(issues, reviewed):
    pending = []
    for number, issue in issues.items():
        marker = {
            "updated_at": issue["updated_at"],
            "comments": issue["comments"],
            "state": issue["state"],
            "labels": sorted({label["name"].lower() for label in issue["labels"]} & set(FEEDBACK_LABELS)),
        }
        key = str(number)
        if marker != reviewed.get(key):
            pending.append({
                "number": number,
                "url": f"{GITHUB}/issues/{number}",
                "created_at": issue["created_at"],
                "reason": "changed" if key in reviewed else "first_review",
                "review_marker": marker,
            })
    pending.sort(key=lambda row: (row["review_marker"]["updated_at"], row["number"]))
    return {"repository": REPOSITORY, "pending": pending}


def read_feedback_reviews(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if (not isinstance(data, dict) or data.get("repository") != REPOSITORY
            or not isinstance(data.get("reviewed"), dict)):
        raise ValueError("Feedback review file must contain this repository and a reviewed object")
    return data["reviewed"]


def capture():
    repo = github()
    views = github("/traffic/views")
    clones = github("/traffic/clones")
    release = github("/releases/latest")
    release_pages = github("/releases?per_page=100", paginate=True)
    feedback = {label: {"open": 0, "closed": 0} for label in FEEDBACK_LABELS}
    for issue in feedback_issues().values():
        for label in {item["name"].lower() for item in issue["labels"]} & feedback.keys():
            feedback[label][issue["state"]] += 1
    published_releases = {
        item["tag_name"]: {
            "id": item["id"],
            "published_at_utc": item["published_at"],
            "prerelease": item["prerelease"],
            "assets": {
                asset["name"]: {"id": asset["id"], "download_count": asset["download_count"]}
                for asset in item["assets"]
            },
        }
        for page in release_pages for item in page if not item["draft"]
    }
    return {
        "observed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "stars": repo["stargazers_count"],
        "forks": repo["forks_count"],
        "traffic": {
            "views": views,
            "clones": clones,
            "popular_paths": github("/traffic/popular/paths"),
            "popular_referrers": github("/traffic/popular/referrers"),
        },
        "latest_release": {
            "tag": release["tag_name"],
            "asset_downloads": {asset["name"]: asset["download_count"] for asset in release["assets"]},
        },
        "published_releases": published_releases,
        "public_feedback_issues": feedback,
    }


def read_history(path):
    history = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(history, dict) or history.get("repository") != REPOSITORY
            or not isinstance(history.get("snapshots"), dict)):
        raise ValueError("Output does not contain this repository's metrics history")
    return history


def save(path, observation):
    history = read_history(path) if path.exists() else {"repository": REPOSITORY, "snapshots": {}}

    observed_at = observation["observed_at_utc"]
    history["snapshots"][observed_at] = observation
    path.parent.mkdir(parents=True, exist_ok=True)
    out = NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False)
    partial = Path(out.name)
    try:
        with out:
            json.dump(history, out, ensure_ascii=False, indent=2, sort_keys=True)
            out.write("\n")
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)
    return observed_at


def summarize(history, compare_from=None):
    by_time = {datetime.fromisoformat(row["observed_at_utc"]): row for row in history["snapshots"].values()}
    times = sorted(by_time)
    if not times:
        raise ValueError("No GitHub observations have been saved")
    latest = by_time[times[-1]]
    baseline_times = times[:-1]
    if compare_from is not None:
        baseline_times = [
            observed_at for observed_at in baseline_times
            if observed_at.astimezone(timezone.utc).date() <= compare_from
        ]
    prior = by_time[baseline_times[-1]] if baseline_times else None
    traffic = latest["traffic"]
    view = traffic["views"]
    clone = traffic.get("clones")
    bucket_dates = {}
    traffic_comparison = {}
    for kind in ("views", "clones"):
        current = traffic.get(kind, {})
        baseline = prior.get("traffic", {}).get(kind, {}) if prior else {}
        days = {row["timestamp"][:10] for row in current.get(kind, ())}
        prior_days = {row["timestamp"][:10] for row in baseline.get(kind, ())}
        bucket_dates[kind] = {"first_utc": min(days), "last_utc": max(days)} if days else None
        status = "unavailable"
        unchanged = None
        if days and prior_days:
            status = "same_reported_days" if days == prior_days else "different_reported_days"
            if days == prior_days:
                unchanged = all(current[field] == baseline[field] for field in ("count", "uniques"))
        traffic_comparison[kind] = {"status": status, "totals_unchanged": unchanged}
    output = {
        "observed_at_utc": latest["observed_at_utc"],
        "previous_observed_at_utc": prior["observed_at_utc"] if prior else None,
        "stars": latest["stars"],
        "forks": latest.get("forks"),
        "star_change": latest["stars"] - prior["stars"] if prior else None,
        "repository_traffic_window": {"views": view["count"], "unique_visitors": view["uniques"]},
        "repository_clone_window": {"clones": clone["count"], "unique_cloners": clone["uniques"]} if clone else None,
        "traffic_bucket_dates": bucket_dates,
        "traffic_comparison": traffic_comparison,
        "public_feedback_issues": latest.get("public_feedback_issues"),
        "latest_release_tag": latest.get("latest_release", {}).get("tag"),
        "latest_release_downloads": {name: latest.get("latest_release", {}).get("asset_downloads", {}).get(name)
                                     for name in DOWNLOAD_ASSETS},
        "homepage_traffic": next(({
            "views": row["count"], "unique_visitors": row["uniques"],
        } for row in traffic.get("popular_paths", ())
            if row["path"].rstrip("/").casefold() == f"/{REPOSITORY}".casefold()), None),
        "zip_downloads": [],
    }
    prior_releases = prior.get("published_releases", {}) if prior else {}
    for tag, release in sorted(latest.get("published_releases", {}).items(),
                               key=lambda pair: pair[1]["published_at_utc"], reverse=True):
        previous_assets = prior_releases.get(tag, {}).get("assets", {})
        for name in DOWNLOAD_ASSETS:
            asset = release["assets"].get(name)
            if asset is None:
                continue
            previous = previous_assets.get(name, {})
            change = None
            if previous.get("id") is None:
                change_status = "no_baseline"
            elif previous["id"] != asset["id"]:
                change_status = "asset_replaced"
            elif asset["download_count"] < previous["download_count"]:
                change_status = "counter_decreased"
            else:
                change = asset["download_count"] - previous["download_count"]
                change_status = "comparable"
            output["zip_downloads"].append({
                "tag": tag, "file": name, "asset_id": asset["id"],
                "total_downloads": asset["download_count"], "download_change": change,
                "download_change_status": change_status,
            })
    return output


def render_public(report):
    def local_time(timestamp):
        return datetime.fromisoformat(timestamp).astimezone(BEIJING).strftime("%Y-%m-%d %H:%M")

    def date_range(kind):
        dates = report["traffic_bucket_dates"][kind]
        return f"{dates['first_utc']} 至 {dates['last_utc']}（UTC）" if dates else "接口无按日记录"

    def count(value):
        return f"{value:,}" if value is not None else "暂无读数"

    viewed = report["repository_traffic_window"]
    cloned = report["repository_clone_window"] or {}
    lines = [
        f"GitHub 快照采集于 {local_time(report['observed_at_utc'])}（北京时间）。", "",
        "| 观测项 | 接口结果 |", "| --- | --- |",
        f"| Star 与 Fork | {count(report['stars'])} Star，{count(report['forks'])} Fork。 [仓库 Star]({GITHUB}/stargazers) |",
        f"| 仓库浏览 | {count(viewed['views'])} 次，{count(viewed['unique_visitors'])} 个独立访客。{date_range('views')} |",
        f"| 仓库克隆 | {count(cloned.get('clones'))} 次，{count(cloned.get('unique_cloners'))} 个独立克隆者。"
        f"{date_range('clones')} |",
    ]
    if home := report["homepage_traffic"]:
        lines.append(f"| 首页浏览 | {count(home['views'])} 次，{count(home['unique_visitors'])} 个独立访客。"
                     f"取 GitHub 热门页面列表的仓库首页一项。 [仓库首页]({GITHUB}#readme) |")
    if tag := report["latest_release_tag"]:
        assets = report["latest_release_downloads"]
        tag_text = quote(tag, safe=".-_")
        lines.append(f"| 最新版附件下载 | 手机开局包 {count(assets.get(DOWNLOAD_ASSETS[0]))}，"
                     f"完整技能包 {count(assets.get(DOWNLOAD_ASSETS[1]))}。 [发布版本 {tag_text}]({GITHUB}/releases/tag/{tag_text}) |")
    if feedback := report["public_feedback_issues"]:
        totals = {label: sum(feedback[label].values()) for label in FEEDBACK_LABELS if label in feedback}
        if len(totals) == len(FEEDBACK_LABELS) and not any(totals.values()):
            trial_counts = f"已检查的 {len(totals)} 个反馈标签均为 0 帖。"
        else:
            trial_counts = (f"冷读 {count(totals.get('cold-read'))} 帖，七天试用 {count(totals.get('seven-day-trial'))} 帖，"
                            f"模式对照 {count(totals.get('mode-comparison'))} 帖。")
        lines.append(f"| 公开反馈 | {trial_counts}统计范围包含已关闭的帖子。"
                     f" [试用回报]({GITHUB}/issues?q=is%3Aissue+label%3Aseven-day-trial) |")
    lines.append("")
    before = report["previous_observed_at_utc"]
    if before and all(row["totals_unchanged"] is True for row in report["traffic_comparison"].values()):
        lines.extend([f"与 {local_time(before)}（北京时间）的快照相比，浏览和克隆的返回日期及总计均相同。", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path, nargs="?", help="History file, normally kept outside the public checkout")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--report", action="store_true", help="Print aggregate counts from the saved snapshots")
    output.add_argument("--public-markdown", action="store_true", help="Render only the GitHub aggregate for the public roadmap")
    output.add_argument("--feedback-queue", action="store_true", help="List public feedback for manual review without writing records")
    parser.add_argument("--reviewed-feedback", type=Path, help="Local file with the GitHub markers already reviewed")
    parser.add_argument("--compare-from", type=date.fromisoformat, metavar="YYYY-MM-DD",
                        help="Compare to the most recent earlier UTC snapshot on or before this date")
    args = parser.parse_args()
    if args.compare_from is not None and not (args.report or args.public_markdown):
        parser.error("--compare-from requires --report or --public-markdown")
    if args.feedback_queue and args.history is not None:
        parser.error("--feedback-queue does not use a traffic history file")
    if not args.feedback_queue and args.history is None:
        parser.error("a history file is required outside --feedback-queue")
    if args.reviewed_feedback is not None and not args.feedback_queue:
        parser.error("--reviewed-feedback requires --feedback-queue")
    try:
        if args.feedback_queue:
            reviewed = read_feedback_reviews(args.reviewed_feedback) if args.reviewed_feedback else {}
            print(json.dumps(feedback_queue(feedback_issues(), reviewed), ensure_ascii=False, indent=2))
            return
        if args.report or args.public_markdown:
            report = summarize(read_history(args.history), args.compare_from)
            print(render_public(report) if args.public_markdown else json.dumps(report, ensure_ascii=False, indent=2))
            return
        observation = capture()
        observed_at = save(args.history, observation)
    except subprocess.CalledProcessError as exc:
        parser.exit(2, f"GitHub API request failed for {exc.cmd[-1]} (exit {exc.returncode}). History unchanged.\n")
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        if args.feedback_queue:
            parser.exit(2, f"Feedback queue could not be read ({type(exc).__name__}).\n")
        parser.exit(2, f"Metrics could not be saved ({type(exc).__name__}).\n")

    print(f"{observed_at} | {observation['stars']} stars | "
          f"{observation['traffic']['views']['uniques']} unique repository visitors in the traffic window")


if __name__ == "__main__":
    main()
