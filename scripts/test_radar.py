import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from email.message import Message
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import collect_radar as radar


class RadarTests(unittest.TestCase):
    def test_transient_feed_errors_get_one_retry(self):
        source = 'https://example.com/news.rss'
        now = datetime(2026, 11, 29, 16, 0, tzinfo=radar.CHINA)
        for error in (URLError(TimeoutError()), HTTPError(source, 503, 'unavailable', Message(), None)):
            with self.subTest(error=error), patch.object(radar, 'urlopen', side_effect=[
                error, io.BytesIO(b'<rss><channel /></rss>'),
            ]) as open_feed, patch.object(radar, 'sleep') as wait:
                self.assertEqual(radar.collect('Feed', source, now), [])
                self.assertEqual(open_feed.call_count, 2)
                wait.assert_called_once_with(2)

    def test_feed_respects_explicit_retry_after_and_does_not_repeat_client_errors(self):
        source = 'https://example.com/news.rss'
        wait_headers = Message()
        wait_headers['Retry-After'] = '120'
        for status, headers in ((403, Message()), (429, Message()), (503, wait_headers)):
            error = HTTPError(source, status, 'unavailable', headers, None)
            with self.subTest(status=status), patch.object(radar, 'urlopen', side_effect=error) as open_feed:
                with self.assertRaises(HTTPError):
                    radar.read_feed(radar.Request(source))
                open_feed.assert_called_once()

    def test_invite_code_boards_are_removed_without_hiding_experiences(self):
        self.assertIsNone(radar.classify_headline("小豆邀请码抓码站（社区收集）"))
        self.assertIsNone(radar.classify_headline("求小豆邀请码"))
        self.assertIsNone(radar.classify_headline("豆包小豆邀请码被抢疯了"))
        self.assertIsNone(radar.classify_headline("小豆实测：邀请码：DEMO123 有效至明天"))
        self.assertIsNone(radar.classify_headline("豆包小豆怎么注册：买码别交押金"))
        self.assertIsNone(radar.classify_headline("豆包小豆 500 个内测名额，自己填表申请"))
        self.assertIsNone(radar.classify_headline("豆包新 AI 助理小豆一码难求！全是黄牛！"))
        self.assertEqual(radar.classify_headline("试用了豆包小豆，读取授权账号概况"), "上手体验线索")
        self.assertEqual(radar.classify_headline("小豆首发实测：一码难求但玩法不少"), "上手体验线索")
        self.assertEqual(radar.classify_headline("体验小豆App：支持主动AI"), "上手体验线索")
        self.assertEqual(radar.classify_headline("小豆 · 官方邀请开通说明"), "其他公开线索")

    def test_x_retains_hands_on_reports_over_reactions(self):
        self.assertIsNone(radar.classify_headline("豆包小豆来了，试用名额很多", "X"))
        self.assertIsNone(radar.classify_headline("小豆邀请码都卖到了80块，附深度测评", "X"))
        self.assertEqual(radar.classify_headline("试用了小豆，总结抖音私信还不行", "X"), "上手体验线索")
        self.assertEqual(radar.classify_headline("实测小豆：替我打电话", "X"), "上手体验线索")
        self.assertEqual(radar.classify_headline("小豆帮大家梳理一下别人文章里的实测", "X"), "其他公开线索")

    def test_product_name_does_not_match_food_in_the_feed_or_existing_queue(self):
        self.assertIsNone(radar.classify_headline("三婶家包豆包，红小豆馅劲道粘糯吃着香"))
        self.assertEqual(radar.classify_headline("实测豆包小豆：安排红小豆备餐"), "上手体验线索")
        now = datetime(2026, 11, 29, 16, 0, tzinfo=radar.CHINA)
        row = {"title": "豆包和红小豆馅", "url": "https://example.com/recipe", "publisher": "示例",
               "published": now.isoformat(), "first_seen": now.isoformat(), "feed": "新闻"}
        self.assertEqual(radar.merge_queue([row], [], [], now), ([], []))

    def test_github_search_lists_recent_peer_repositories_and_keeps_first_seen(self):
        now = datetime(2026, 11, 29, 16, 0, tzinfo=radar.CHINA)
        label = radar.GITHUB_REPOS
        peer = {"full_name": "Example/Plan-Skill", "description": "豆包旗下小豆的生活计划资料",
                "pushed_at": "2026-11-29T07:00:00Z"}
        data = {"incomplete_results": False, "items": [
            peer, {**peer, "full_name": "fangx-ai/awesome-xiaodou"},
            {**peer, "full_name": "Example/invite", "description": "豆包旗下小豆邀请码"},
            {**peer, "full_name": "Example/food", "description": "豆包和红小豆馅"},
            {**peer, "full_name": "Example/archive", "archived": True},
            {**peer, "full_name": "Example/old", "pushed_at": "2026-11-20T07:00:00Z"},
        ]}
        with patch.object(radar, 'read_feed', return_value=json.dumps(data).encode()):
            rows = radar.collect(label, radar.FEEDS[label], now)
        self.assertEqual([row['title'] for row in rows], ['Example/Plan-Skill'])
        self.assertEqual(rows[0]['published'], '2026-11-29T15:00+08:00')
        self.assertIn('## GitHub 开源项目线索', radar.output_page(rows, now, []))
        later = {**rows[0], 'published': now.isoformat(), 'first_seen': (now + timedelta(minutes=10)).isoformat()}
        merged, _ = radar.merge_queue(rows, [later], [], now + timedelta(minutes=10))
        self.assertEqual(merged, [{**later, 'first_seen': rows[0]['first_seen']}])
        reviewed = [{'url': 'https://github.com/example/plan-skill/', 'checked': '2026-11-29'}]
        self.assertEqual(radar.merge_queue(rows, [later], reviewed, now + timedelta(minutes=10)), ([], []))
        next_day = now + timedelta(days=1)
        updated = {**rows[0], 'published': next_day.isoformat(), 'first_seen': next_day.isoformat()}
        self.assertEqual(radar.merge_queue([], [updated], reviewed, next_day), ([updated], []))
        with patch.object(radar, 'read_feed', return_value=b'{"incomplete_results":true,"items":[]}'):
            with self.assertRaisesRegex(ValueError, 'did not finish'):
                radar.collect(label, radar.FEEDS[label], now)

    def test_mobile_urls_and_already_cataloged_headlines_are_deduplicated(self):
        now = datetime(2026, 11, 28, 12, 10, tzinfo=radar.CHINA)
        reviewed = [{"url": "https://www.sohu.com/a/1105688835_161795",
                     "title": "豆包个人AI助理“小豆”公测，记者实测下达定时提醒任务"}]
        sources = [
            {"title": "豆包个人AI助理「小豆」公测：记者实测下达定时提醒任务",
             "url": "https://news.google.com/rss/articles/test"},
            {"title": "另一标题：实测小豆定时提醒", "url": "https://m.sohu.com/a/1105688835_161795?utm_source=test"},
            {"title": "小豆实测总结", "url": "https://m.sohu.com/a/1105688836_161795"},
        ]
        rows = [{**row, "first_seen": now.isoformat(), "published": now.isoformat(), "publisher": "Sohu"} for row in sources]
        queue, _ = radar.merge_queue(rows, [], reviewed, now)
        self.assertEqual(queue, rows[-1:])

    def test_prefers_the_direct_link_and_preserves_the_original_detection_time(self):
        now = datetime(2026, 11, 28, 12, 10, tzinfo=radar.CHINA)
        detected = (now - timedelta(hours=1)).isoformat()
        previous = {"title": "实测小豆：替我打电话", "url": "https://news.google.com/rss/articles/test",
                    "published": detected, "first_seen": detected, "publisher": "X", "feed": "Google"}
        new_link = {**previous, "url": "https://x.com/example/status/1234", "first_seen": now.isoformat(), "feed": "Bing"}
        mirror = {**new_link, "title": "实测小豆电话", "url": "https://twitter.com/example/status/1234?s=20"}
        result, aliases = radar.merge_queue([previous], [new_link, mirror], [], now)
        self.assertEqual(result, [{**new_link, "first_seen": detected}])
        self.assertEqual(radar.merge_queue(result, [previous], [], now, aliases), (result, aliases))

    def test_video_keys_merge_share_links_but_keep_same_title_videos_and_parts(self):
        now = datetime(2026, 11, 29, 14, 0, tzinfo=radar.CHINA)
        row = {"title": "实测豆包小豆购物", "published": now.isoformat(), "first_seen": now.isoformat(),
               "publisher": "", "feed": "公开索引"}
        desktop = "https://www.douyin.com/video/7713255251571082596"
        share = "https://www.iesdouyin.com/share/video/7713255251571082596/?utm_source=copy"
        other = "https://www.douyin.com/video/7713255251571082597"
        direct_bv = "https://www.bilibili.com/video/BV1oAj66nEGe/"
        mobile_bv = "https://m.bilibili.com/video/BV1oAj66nEGe?p=1&t=10"
        second_part = "https://m.bilibili.com/video/BV1oAj66nEGe?p=2&t=10"
        rows = [{**row, "url": url} for url in (desktop, share, other, direct_bv, mobile_bv, second_part)]
        queue, _ = radar.merge_queue(rows, [], [], now)
        self.assertEqual({item["url"] for item in queue}, {desktop, other, direct_bv, second_part})
        reviewed, _ = radar.merge_queue(rows, [], [{**row, "url": share}], now)
        self.assertEqual({item["url"] for item in reviewed}, {other, direct_bv, second_part})

    def test_author_post_matches_mobile_and_search_links_without_dropping_another_post(self):
        now = datetime(2026, 11, 29, 11, 5, tzinfo=radar.CHINA)
        title = "小豆不认生：实测字节Personal Agent，先有记忆后有助理"
        desktop = "https://www.laohu8.com/post/633124981347360"
        mobile = "https://www.laohu8.com/m/post/633124981347360?utm_source=test"
        indexed = "https://news.google.com/rss/articles/from-search"
        defaults = {"published": now.isoformat(), "first_seen": now.isoformat(),
                    "publisher": "新立场", "feed": "公开索引"}
        rows = [
            {**defaults, "title": title, "url": indexed},
            {**defaults, "title": "新立场体验小豆的日程和文档", "url": mobile},
            {**defaults, "title": "实测豆包小豆的另一条记录", "url": "https://www.laohu8.com/m/post/633124981347361"},
        ]
        self.assertEqual(radar.article_key(desktop), radar.article_key(mobile))
        queue, _ = radar.merge_queue(rows, [], [{"url": desktop, "title": title}], now)
        self.assertEqual(queue, [rows[-1]])

    def test_reviewed_aliases_and_mirrors_stay_out_of_the_queue(self):
        now = datetime(2026, 11, 28, 12, 10, tzinfo=radar.CHINA)
        reviewed = [
            {"url": "https://weibo.com/2/detail/5368835221753457"},
            {"url": "https://original.ifeng.com/c/8yLT38Uc7Ug",
             "mirror": "https://www.huxiu.com/article/4908495.html"},
        ]
        common = {"first_seen": now.isoformat(), "published": now.isoformat(), "publisher": ""}
        sources = [
            {**common, "title": "作者体验小豆收藏工作流", "url": "https://sina.cn/news/detail/5368835221753457.html"},
            {**common, "title": "小豆深度实测转载", "url": "https://www.huxiu.com/article/4908495.html?utm_medium=rss"},
            {**common, "title": "实测小豆生活服务", "url": "https://m.weibo.cn/detail/5368835221753458"},
        ]
        result, _ = radar.merge_queue([], sources, reviewed, now)
        self.assertEqual(result, [sources[2]])
        self.assertEqual(radar.article_key("https://m.weibo.cn/detail/5368835221753457"),
                         radar.article_key(reviewed[0]["url"]))

    def test_linux_do_merges_localized_thread_urls_and_preserves_a_specific_reply(self):
        now = datetime(2026, 11, 29, 12, 10, tzinfo=radar.CHINA)
        thread = "https://linux.do/t/topic/3254314"
        first = "https://linux.do/t/another-slug/3254314/1?tl=zh_CN"
        reply = "https://linux.do/t/topic/3254314/9?tl=en"
        original = {"title": "实测小豆处理表格", "publisher": "LINUX DO", "feed": "社区",
                    "first_seen": now.isoformat(), "published": now.isoformat(), "url": first}
        response = {**original, "url": reply}
        indexed = {**original, "url": "https://news.google.com/rss/articles/known-title"}
        self.assertEqual(radar.article_key(thread), radar.article_key(first))
        queue, _ = radar.merge_queue([], [original, response, indexed], [{"url": thread, "title": original["title"]}], now)
        self.assertEqual(queue, [response])

    def test_google_news_wrapper_includes_title_search_fallback(self):
        now = datetime(2026, 11, 29, 12, 10, tzinfo=radar.CHINA)
        wrapper = {"title": "实测小豆整理行程 & 事项", "publisher": "媒体", "feed": "新闻",
                   "first_seen": now.isoformat(), "published": now.isoformat(),
                   "url": "https://news.google.com/rss/articles/bridge"}
        direct = {**wrapper, "url": "https://example.com/story"}
        page = radar.output_page([wrapper, direct], now, [])
        self.assertEqual(page.count("[搜标题找原文]"), 1)
        self.assertIn("https://cn.bing.com/search?q=" + radar.quote("实测小豆整理行程 & 事项 媒体").replace("%20", "+"), page)

    def test_later_feed_can_join_existing_headline_and_url_groups(self):
        now = datetime(2026, 11, 29, 3, 20, tzinfo=radar.CHINA)
        earlier = (now - timedelta(hours=2)).isoformat()
        indirect = {"title": "实测小豆安排补货", "url": "https://news.google.com/rss/articles/test",
                    "published": earlier, "first_seen": earlier, "publisher": "测试媒体", "feed": "Google"}
        direct = {**indirect, "title": "小豆能提醒买猫粮吗", "url": "https://example.com/restock",
                  "first_seen": now.isoformat(), "feed": "Bing"}
        bridge = {**direct, "title": indirect["title"]}
        unrelated = {**direct, "title": "实测小豆安排会议", "url": "https://example.com/meeting"}
        queue, _ = radar.merge_queue([indirect, direct], [bridge, unrelated], [], now)
        self.assertEqual(len(queue), 2)
        self.assertIn({**direct, "first_seen": earlier}, queue)
        self.assertIn(unrelated, queue)

        reviewed = [{"url": direct["url"]}]
        queue, _ = radar.merge_queue([indirect, direct], [bridge, unrelated], reviewed, now)
        self.assertEqual(queue, [unrelated])

    def test_recognized_alias_survives_when_the_bridge_is_absent(self):
        now = datetime(2026, 11, 29, 9, 20, tzinfo=radar.CHINA)
        earlier = (now - timedelta(hours=1)).isoformat()
        base = {"first_seen": earlier, "published": earlier, "publisher": "测试媒体", "feed": "Google"}
        indirect = {**base, "title": "实测小豆半天看展", "url": "https://news.google.com/rss/articles/test"}
        direct = {**base, "title": "小豆用展馆公告安排半日行程", "url": "https://example.com/exhibition",
                  "first_seen": now.isoformat(), "feed": "Bing"}
        bridge = {**direct, "title": indirect["title"]}
        merged, aliases = radar.merge_queue([], [indirect, direct, bridge], [], now)
        self.assertEqual(len(merged), 1)

        # The bridge appeared only once. A later index now has another wrapper for the old title.
        next_scan = now + timedelta(minutes=15)
        later_copy = {**indirect, "url": "https://news.google.com/rss/articles/region-two",
                      "first_seen": next_scan.isoformat()}
        unrelated = {**later_copy, "title": "实测小豆安排近郊骑行", "url": "https://example.com/cycling"}
        result, aliases = radar.merge_queue(merged, [later_copy, unrelated], [], next_scan,
                                            json.loads(json.dumps(aliases)))
        self.assertEqual(len(result), 2)
        exhibition = next(row for row in result if row["url"] == direct["url"])
        self.assertEqual(exhibition["first_seen"], earlier)
        self.assertIn(unrelated, result)

        reappearing, _ = radar.merge_queue([], [later_copy], [], next_scan, aliases)
        self.assertEqual(reappearing, [{**later_copy, "first_seen": earlier}])

        reviewed = [{"url": indirect["url"]}]
        result, aliases = radar.merge_queue(result, [], reviewed, next_scan, aliases)
        self.assertEqual(result, [unrelated])
        # After the reviewer removes the item from the active queue, its other links still match.
        result, aliases = radar.merge_queue(result, [later_copy], reviewed, next_scan, aliases)
        self.assertEqual(result, [unrelated])
        self.assertEqual(radar.merge_queue(result, [], reviewed, next_scan + timedelta(days=8), aliases),
                         ([], []))

    def test_empty_results_distinguish_failed_sources(self):
        now = datetime.now(radar.CHINA)
        clean = radar.output_page([], now, [])
        counts = {label: 0 for label in radar.FEEDS if label != "Bing 新闻"}
        counts["Google 新闻 · 实测"] = 2
        partial = radar.output_page([], now, ["Bing 新闻"], counts)
        self.assertIn("Google 新闻 · 实测　2 条", partial)
        self.assertIn("Google 新闻 · 抖音与公众号　0 条", partial)
        self.assertIn("Bing 新闻　未读到", partial)
        self.assertIn("近 7 天暂无新线索", clean)
        self.assertIn("生成快照时未读到：Bing 新闻", partial)
        self.assertNotIn("近 7 天暂无新线索", partial)
        self.assertIn("仅看自动定时扫描", clean)

    def test_snapshot_updates_only_on_new_day_or_changed_content(self):
        now = datetime(2026, 11, 28, 12, 10, tzinfo=radar.CHINA)
        with TemporaryDirectory() as folder:
            page = Path(folder) / "radar.md"
            with patch.object(radar, "PAGE", page):
                with patch.dict(radar.os.environ, {"GITHUB_RUN_ID": "101"}):
                    radar.write_page([], now, [])
                first = page.read_text(encoding="utf-8")
                self.assertIn("12:10", first)
                self.assertIn("/runs/101)", first)
                with patch.dict(radar.os.environ, {"GITHUB_RUN_ID": "102"}):
                    radar.write_page([], now + timedelta(minutes=15), [])
                    self.assertEqual(page.read_text(encoding="utf-8"), first)
                    radar.write_page([], now + timedelta(minutes=15), ["Bing 新闻"])
                    second = page.read_text(encoding="utf-8")
                    self.assertIn("12:25", second)
                    self.assertIn("/runs/102)", second)
                    radar.write_page([], now + timedelta(days=1), ["Bing 新闻"])
                self.assertIn("2026-11-29", page.read_text(encoding="utf-8"))

    def test_total_failure_refreshes_status_without_rewriting_queue(self):
        now = datetime.now(radar.CHINA).isoformat(timespec="minutes")
        old_rows = [{"title": "小豆已有体验笔记", "url": "https://example.invalid/old",
                     "published": now, "first_seen": now, "feed": "Bing 新闻", "publisher": ""}]
        baseline = json.dumps(old_rows, ensure_ascii=False)
        with TemporaryDirectory() as folder:
            queue = Path(folder) / "radar.json"
            page = Path(folder) / "radar.md"
            aliases = Path(folder) / "radar-aliases.json"
            queue.write_text(baseline, encoding="utf-8")
            aliases.write_text('[{"saved": true}]', encoding="utf-8")
            with patch.multiple(radar, QUEUE=queue, PAGE=page, ALIAS_CACHE=aliases), redirect_stdout(io.StringIO()):
                with patch.object(radar, "collect", side_effect=OSError), self.assertRaises(SystemExit):
                    radar.main()
            self.assertEqual(queue.read_text(encoding="utf-8"), baseline)
            self.assertEqual(aliases.read_text(encoding="utf-8"), '[{"saved": true}]')
            status = page.read_text(encoding="utf-8")
            self.assertIn("生成快照时读到 0/", status)
            self.assertIn("所有来源均未读到", status)
            self.assertIn("小豆已有体验笔记", status)

    def test_run_summary_counts_raw_candidates_and_deduplicated_queue(self):
        now = datetime.now(radar.CHINA).isoformat(timespec="minutes")
        row = {"title": "实测小豆安排读书会", "url": "https://example.com/reading",
               "published": now, "first_seen": now, "feed": "测试索引", "publisher": "示例"}
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "data").mkdir()
            (root / "data/sources.json").write_text("[]", encoding="utf-8")
            summary = root / "summary.md"
            schedule = root / "schedule.md"
            schedule.write_text("近 24 小时 GitHub 登记了 3 次定时运行，其中 2 次成功。\n", encoding="utf-8")
            with patch.multiple(radar, ROOT=root, QUEUE=root / "queue.json", PAGE=root / "radar.md",
                                ALIAS_CACHE=root / "aliases.json", FEEDS={"测试索引": "unused"}), \
                    patch.object(radar, "collect", return_value=[row, row]), \
                    patch.dict(radar.os.environ, {"GITHUB_STEP_SUMMARY": str(summary), "GITHUB_EVENT_NAME": "push",
                                                 "RADAR_SCHEDULE_REPORT": str(schedule)}), \
                    redirect_stdout(io.StringIO()):
                radar.main()
                radar.main()
            report = summary.read_text(encoding="utf-8")
            self.assertIn("3 次定时运行，其中 2 次成功", (root / "radar.md").read_text(encoding="utf-8"))
            self.assertIn("触发方式为仓库更新", report)
            self.assertIn("读到 1/1 个入口", report)
            self.assertIn("检索候选 2 条", report)
            self.assertIn("近 7 天待整理 1 条", report)
            self.assertIn("线索列表有变动", report)
            self.assertIn("线索列表无变动", report)


if __name__ == "__main__":
    unittest.main()
