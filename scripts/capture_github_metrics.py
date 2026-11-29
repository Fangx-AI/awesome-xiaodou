"""Capture aggregate GitHub traffic and distribution data for the project."""
import argparse
import json
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile


REPOSITORY = "Fangx-AI/awesome-xiaodou"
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


def capture():
    repo = github()
    views = github("/traffic/views")
    clones = github("/traffic/clones")
    release = github("/releases/latest")
    release_pages = github("/releases?per_page=100", paginate=True)
    issue_pages = github("/issues?state=all&sort=created&direction=asc&per_page=100", paginate=True)
    feedback = {label: {"open": 0, "closed": 0} for label in FEEDBACK_LABELS}
    issues = {issue["number"]: issue for page in issue_pages for issue in page if "pull_request" not in issue}
    for issue in issues.values():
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
        "star_change": latest["stars"] - prior["stars"] if prior else None,
        "repository_traffic_window": {"views": view["count"], "unique_visitors": view["uniques"]},
        "repository_clone_window": {"clones": clone["count"], "unique_cloners": clone["uniques"]} if clone else None,
        "traffic_bucket_dates": bucket_dates,
        "traffic_comparison": traffic_comparison,
        "public_feedback_issues": latest.get("public_feedback_issues"),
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path, help="History file, normally kept outside the public checkout")
    parser.add_argument("--report", action="store_true", help="Print aggregate counts from the saved snapshots")
    parser.add_argument("--compare-from", type=date.fromisoformat, metavar="YYYY-MM-DD",
                        help="Compare to the most recent earlier UTC snapshot on or before this date")
    args = parser.parse_args()
    if args.compare_from is not None and not args.report:
        parser.error("--compare-from requires --report")
    try:
        if args.report:
            print(json.dumps(summarize(read_history(args.history), args.compare_from), ensure_ascii=False, indent=2))
            return
        observation = capture()
        observed_at = save(args.history, observation)
    except subprocess.CalledProcessError as exc:
        parser.exit(2, f"GitHub API request failed for {exc.cmd[-1]} (exit {exc.returncode}). History unchanged.\n")
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        parser.exit(2, f"Metrics could not be saved ({type(exc).__name__}).\n")

    print(f"{observed_at} | {observation['stars']} stars | "
          f"{observation['traffic']['views']['uniques']} unique repository visitors in the traffic window")


if __name__ == "__main__":
    main()
