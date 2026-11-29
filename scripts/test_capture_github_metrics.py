import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import capture_github_metrics as metrics


class GithubMetricsTests(unittest.TestCase):
    def test_public_report_keeps_counts_and_dates_without_publishing_referrers(self):
        app, skill = metrics.DOWNLOAD_ASSETS
        bucket = {"timestamp": "2026-11-27T00:00:00Z"}
        prior = {
            "observed_at_utc": "2026-11-29T09:14:00+00:00", "stars": 2, "forks": 0,
            "traffic": {
                "views": {"count": 68, "uniques": 31, "views": [bucket]},
                "clones": {"count": 271, "uniques": 115, "clones": [bucket]},
                "popular_paths": [
                    {"path": f"/{metrics.REPOSITORY}", "count": 44, "uniques": 26},
                    {"path": "/unrelated/raw/path", "count": 1, "uniques": 1},
                ],
                "popular_referrers": [{"referrer": "unshared.test"}],
            },
            "latest_release": {"tag": "skill-v2.6.85", "asset_downloads": {app: 0, skill: 2}},
            "public_feedback_issues": {label: {"open": 0, "closed": 0} for label in metrics.FEEDBACK_LABELS},
        }
        latest = {**prior, "observed_at_utc": "2026-11-29T10:56:00+00:00"}
        report = metrics.summarize({"snapshots": {"prior": prior, "latest": latest}})
        output = metrics.render_public(report)
        self.assertIn("2026-11-29 18:56（北京时间）", output)
        self.assertIn("44 次，26 个独立访客", output)
        self.assertIn("2026-11-27 至 2026-11-27（UTC）", output)
        self.assertIn("手机开局包 0，完整技能包 2", output)
        self.assertIn("7 个反馈标签均为 0 帖", output)
        self.assertIn("返回日期及总计均相同", output)
        self.assertNotIn("unshared.test", output)
        self.assertNotIn("/unrelated/raw/path", output)

    def test_capture_keeps_assets_from_all_published_release_pages(self):
        stable = {
            "tag_name": "skill-v2.2.0", "id": 11, "published_at": "2026-11-28T08:30:00Z",
            "prerelease": False, "draft": False,
            "assets": [{"name": "xiaodou-skill.zip", "id": 301, "download_count": 4}],
        }
        previous = {
            **stable, "tag_name": "skill-v2.1.0", "id": 10,
            "assets": [{"name": "xiaodou-skill.zip", "id": 201, "download_count": 9}],
        }
        draft = {**stable, "tag_name": "private-draft", "draft": True}
        trial_issue = {"number": 1, "state": "closed", "labels": [{"name": "seven-day-trial"}]}
        access_issue = {"number": 2, "state": "open", "labels": [{"name": "app-access"}, {"name": "unrelated"}]}
        pull_request = {**trial_issue, "number": 3, "pull_request": {}}
        responses = {
            "": {"stargazers_count": 2, "forks_count": 0},
            "/traffic/views": {"uniques": 31},
            "/traffic/clones": {"uniques": 100},
            "/traffic/popular/paths": [],
            "/traffic/popular/referrers": [],
            "/releases/latest": stable,
            "/releases?per_page=100": [[stable, draft], [previous]],
            "/issues?state=all&sort=created&direction=asc&per_page=100": [[trial_issue], [trial_issue, access_issue, pull_request]],
        }
        with patch.object(metrics, "github", side_effect=lambda path="", **_: responses[path]) as github:
            observation = metrics.capture()
        github.assert_any_call("/releases?per_page=100", paginate=True)
        self.assertEqual(observation["latest_release"], {
            "tag": "skill-v2.2.0", "asset_downloads": {"xiaodou-skill.zip": 4},
        })
        releases = observation["published_releases"]
        self.assertEqual(set(releases), {"skill-v2.1.0", "skill-v2.2.0"})
        self.assertEqual(releases["skill-v2.1.0"]["assets"]["xiaodou-skill.zip"], {
            "id": 201, "download_count": 9,
        })
        feedback = observation["public_feedback_issues"]
        self.assertEqual(set(feedback), set(metrics.FEEDBACK_LABELS))
        self.assertEqual(feedback["seven-day-trial"], {"open": 0, "closed": 1})
        self.assertEqual(feedback["app-access"], {"open": 1, "closed": 0})
        self.assertEqual(feedback["mode-comparison"], {"open": 0, "closed": 0})

    def test_review_queue_uses_latest_metadata_and_lists_each_issue_once(self):
        trial = {
            "number": 41, "created_at": "2026-11-28T12:00:00Z", "updated_at": "2026-11-29T10:00:00Z",
            "state": "closed", "comments": 1, "title": "private title", "body": "private body",
            "user": {"login": "private author"},
            "labels": [{"name": "Seven-Day-Trial"}, {"name": "prompt-feedback"}, {"name": "unrelated"}],
        }
        unlabelled = {**trial, "number": 42, "labels": []}
        pull = {**trial, "number": 43, "pull_request": {}}
        stale = {**trial, "comments": 0}
        with patch.object(metrics, "github", return_value=[[stale], [trial, unlabelled, pull]]) as github:
            issues = metrics.feedback_issues()
        github.assert_called_once_with(
            "/issues?state=all&sort=created&direction=asc&per_page=100", paginate=True
        )
        first = metrics.feedback_queue(issues, {})
        self.assertEqual(first["pending"], [{
            "number": 41, "url": f"{metrics.GITHUB}/issues/41", "created_at": trial["created_at"],
            "reason": "first_review",
            "review_marker": {
                "updated_at": trial["updated_at"], "state": "closed", "comments": 1,
                "labels": ["prompt-feedback", "seven-day-trial"],
            },
        }])
        review = {"41": first["pending"][0]["review_marker"]}
        self.assertEqual(metrics.feedback_queue(issues, review)["pending"], [])
        for change in ({"comments": 2}, {"state": "open"}, {"updated_at": "2026-11-29T11:00:00Z"}):
            pending = metrics.feedback_queue({41: {**trial, **change}}, review)["pending"]
            self.assertEqual([row["reason"] for row in pending], ["changed"])

    def test_review_file_does_not_accept_cursors_from_another_repository(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "local-reviews.json"
            path.write_text(json.dumps({"repository": "elsewhere/repo", "reviewed": {}}), encoding="utf-8")
            with self.assertRaises(ValueError):
                metrics.read_feedback_reviews(path)
            path.write_text(json.dumps({"repository": metrics.REPOSITORY, "reviewed": {}}), encoding="utf-8-sig")
            self.assertEqual(metrics.read_feedback_reviews(path), {})

    def test_save_preserves_legacy_snapshots(self):
        old = {
            "observed_at_utc": "2026-11-27T13:30:00+00:00", "stars": 2,
            "latest_release": {"tag": "skill-v2.1.0", "asset_downloads": {"xiaodou-skill.zip": 1}},
        }
        new = {
            "observed_at_utc": "2026-11-28T08:30:00+00:00", "stars": 2,
            "latest_release": {"tag": "skill-v2.2.0", "asset_downloads": {"xiaodou-skill.zip": 1}},
            "published_releases": {"skill-v2.2.0": {"assets": {}}},
        }
        with TemporaryDirectory() as folder:
            path = Path(folder) / "metrics.json"
            path.write_text(json.dumps({"repository": metrics.REPOSITORY, "snapshots": {"2026-11-27": old}}), encoding="utf-8")
            metrics.save(path, new)
            snapshots = json.loads(path.read_text(encoding="utf-8"))["snapshots"]
            self.assertEqual(snapshots, {"2026-11-27": old, new["observed_at_utc"]: new})

    def test_same_day_release_observations_remain_comparable(self):
        app, _ = metrics.DOWNLOAD_ASSETS
        old = {"observed_at_utc": "2026-11-29T03:00:00+00:00", "stars": 2,
               "traffic": {"views": {"count": 68, "uniques": 31}},
               "published_releases": {"v1": {"published_at_utc": "2026-11-29T02:55:00Z", "assets": {
                   app: {"id": 1, "download_count": 0},
               }}}}
        latest = {**old, "observed_at_utc": "2026-11-29T08:00:00+00:00",
                  "published_releases": {"v1": {"published_at_utc": "2026-11-29T02:55:00Z", "assets": {
                      app: {"id": 1, "download_count": 2},
                  }}}}
        with TemporaryDirectory() as folder:
            path = Path(folder) / "metrics.json"
            metrics.save(path, latest)
            metrics.save(path, old)
            metrics.save(path, latest)
            history = metrics.read_history(path)
        self.assertEqual(len(history["snapshots"]), 2)
        summary = metrics.summarize(history)
        self.assertEqual(summary["previous_observed_at_utc"], old["observed_at_utc"])
        self.assertEqual(summary["zip_downloads"][0]["download_change"], 2)
        self.assertIsNone(summary["public_feedback_issues"])
        self.assertIsNone(metrics.summarize(history, date(2026, 11, 28))["previous_observed_at_utc"])

    def test_summary_compares_only_matching_asset_ids(self):
        app, skill = metrics.DOWNLOAD_ASSETS
        old = {
            "observed_at_utc": "2026-11-27T13:30:00+00:00", "stars": 3,
            "published_releases": {"v1": {"assets": {
                app: {"id": 4, "download_count": 5}, skill: {"id": 7, "download_count": 2},
            }}},
        }
        new = {
            "observed_at_utc": "2026-11-28T08:30:00+00:00", "stars": 2,
            "traffic": {"views": {"count": 68, "uniques": 31}},
            "published_releases": {
                "v1": {"published_at_utc": "2026-11-26", "assets": {
                    app: {"id": 4, "download_count": 8}, skill: {"id": 9, "download_count": 1},
                }},
                "v2": {"published_at_utc": "2026-11-28", "assets": {
                    app: {"id": 11, "download_count": 0},
                }},
            },
        }
        output = metrics.summarize({"snapshots": {"2026-11-27": old, "2026-11-28": new}})
        self.assertEqual(output["star_change"], -1)
        self.assertEqual(output["repository_traffic_window"], {"views": 68, "unique_visitors": 31})
        self.assertEqual([asset["download_change"] for asset in output["zip_downloads"]], [None, 3, None])
        self.assertEqual([asset["download_change_status"] for asset in output["zip_downloads"]],
                         ["no_baseline", "comparable", "asset_replaced"])
        output = metrics.summarize({"snapshots": {"2026-11-28": new}})
        self.assertIsNone(output["star_change"])
        self.assertTrue(all(asset["download_change"] is None for asset in output["zip_downloads"]))

    def test_traffic_comparison_checks_every_reported_day(self):
        first, middle, last = ({"timestamp": f"2026-11-{day}T00:00:00Z"} for day in (24, 25, 26))
        views = {"count": 4, "uniques": 3, "views": [last, middle, first]}
        old = {"observed_at_utc": "2026-11-29T08:00:00+00:00", "stars": 2,
               "traffic": {"views": views, "clones": {"count": 9, "uniques": 8, "clones": [first, last]}}}
        latest = {"observed_at_utc": "2026-11-29T09:00:00+00:00", "stars": 2,
                  "traffic": {"views": {**views, "views": [first, middle, last]},
                              "clones": {"count": 9, "uniques": 8, "clones": [first, middle, last]}}}
        history = {"snapshots": {"old": old, "latest": latest}}
        self.assertEqual(metrics.summarize(history)["traffic_comparison"], {
            "views": {"status": "same_reported_days", "totals_unchanged": True},
            "clones": {"status": "different_reported_days", "totals_unchanged": None},
        })
        latest["traffic"]["views"]["count"] += 1
        self.assertFalse(metrics.summarize(history)["traffic_comparison"]["views"]["totals_unchanged"])

    def test_reports_bucket_bounds_and_counter_decrease_separately(self):
        app, _ = metrics.DOWNLOAD_ASSETS
        old = {"observed_at_utc": "2026-11-27T13:30:00+00:00", "stars": 2,
               "published_releases": {"v1": {"assets": {app: {"id": 4, "download_count": 5}}}}}
        new = {
            "observed_at_utc": "2026-11-28T08:30:00+00:00", "stars": 2,
            "traffic": {
                "views": {"count": 4, "uniques": 2, "views": [
                    {"timestamp": "2026-11-26T00:00:00Z"}, {"timestamp": "2026-11-24T00:00:00Z"},
                ]},
                "clones": {"count": 0, "uniques": 0, "clones": []},
            },
            "published_releases": {"v1": {"published_at_utc": "2026-11-26", "assets": {
                app: {"id": 4, "download_count": 3},
            }}},
        }
        summary = metrics.summarize({"snapshots": {"2026-11-27": old, "2026-11-28": new}})
        self.assertEqual(summary["traffic_bucket_dates"], {
            "views": {"first_utc": "2026-11-24", "last_utc": "2026-11-26"}, "clones": None,
        })
        self.assertEqual(summary["repository_clone_window"], {"clones": 0, "unique_cloners": 0})
        self.assertIsNone(summary["zip_downloads"][0]["download_change"])
        self.assertEqual(summary["zip_downloads"][0]["download_change_status"], "counter_decreased")

    def test_summary_selects_the_actual_snapshot_at_or_before_the_requested_date(self):
        app, _ = metrics.DOWNLOAD_ASSETS
        snapshots = {}
        for day, stars, downloads in (("2026-11-20", 1, 3), ("2026-11-24", 2, 5), ("2026-11-29", 2, 9)):
            snapshots[day] = {
                "observed_at_utc": f"{day}T01:30:00+00:00",
                "stars": stars,
                "traffic": {"views": {"count": 40, "uniques": 20}},
                "published_releases": {"v1": {"published_at_utc": "2026-11-19", "assets": {
                    app: {"id": 1, "download_count": downloads},
                }}},
            }
        history = {"snapshots": snapshots}
        weekly = metrics.summarize(history, date(2026, 11, 22))
        self.assertEqual(weekly["previous_observed_at_utc"], "2026-11-20T01:30:00+00:00")
        self.assertEqual(weekly["star_change"], 1)
        self.assertEqual(weekly["zip_downloads"][0]["download_change"], 6)
        self.assertEqual(metrics.summarize(history)["star_change"], 0)
        self.assertIsNone(metrics.summarize(history, date(2026, 11, 19))["star_change"])


if __name__ == "__main__":
    unittest.main()
