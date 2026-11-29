import unittest

from collect_store_status import apple_metadata, merge, render, xiaomi_metadata


class AppStoreTests(unittest.TestCase):
    def test_apple_selects_exact_product_and_omits_legacy_rating(self):
        payload = '''{"resultCount": 2, "results": [{"trackId": 5, "version": "1.0"},
            {"trackId": 6815582077, "version": "15.9.0",
             "minimumOsVersion": "15.0", "contentAdvisoryRating": "17+"}]}'''
        self.assertEqual(apple_metadata(payload), {"version": "15.9.0", "minimum_ios": "15.0"})
        with self.assertRaises(ValueError):
            apple_metadata('{"resultCount": 1, "results": [{"trackId": 5}]}')

    def test_store_version_dates_are_distinct_from_scan_dates(self):
        payload = '''{"resultCount":1,"results":[{"trackId":6815582077,"version":"15.9.0","minimumOsVersion":"15.0",
                                  "currentVersionReleaseDate":"2026-11-24T19:30:00Z"}]}'''
        self.assertEqual(apple_metadata(payload)["version_date"], "2026-11-25")
        self.assertNotIn("version_date", apple_metadata(payload.replace("Z", "")))
        listing = "<div>com.larus.doubaom</div><div>版本号</div><div>16.0.0</div>"
        updated = "<div>更新时间</div><div>2026-11-27</div>"
        self.assertEqual(xiaomi_metadata(listing + updated)["version_date"], "2026-11-27")
        self.assertNotIn("version_date", xiaomi_metadata(listing + updated.replace("11-27", "11-31")))

    def test_xiaomi_needs_both_package_identity_and_structured_version(self):
        entry = '<div>com.larus.doubaom</div><div>版本号</div>\n<div style="float:right">16.0.0</div>'
        button = '<a id="maintenanceDownloadBtn" class="download">维护中</a>'
        self.assertEqual(xiaomi_metadata(entry + button), {"version": "16.0.0", "download_maintenance": True})
        self.assertFalse(xiaomi_metadata(entry + '<p>评论说维护中</p>')["download_maintenance"])
        with self.assertRaises(ValueError):
            xiaomi_metadata(entry.replace("com.larus.doubaom", "example.app"))

    def test_unavailable_check_preserves_last_success_without_claiming_a_new_read(self):
        yesterday = {"version": "15.9.0", "minimum_ios": "15.0"}
        android = {"version": "16.0.0", "download_maintenance": True, "version_date": "2026-11-27"}
        before = merge({}, {"apple": yesterday}, "2026-11-27")
        after = merge(before, {"xiaomi": android}, "2026-11-28")
        self.assertEqual(after["apple"], {"check": "unavailable", "observed_on": "2026-11-27", "listing": yesterday})
        self.assertEqual(merge(after, {"xiaomi": android}, "2026-11-28"), after)
        page = render(after)
        self.assertIn("15.9.0 · 最低 iOS 15.0 | 暂无 | 2026-11-27 | 暂未读到", page)
        self.assertIn("16.0.0 · 网页显示维护中 | 2026-11-27 | 2026-11-28 | 已读到", page)
        self.assertNotIn("可安装", page)

    def test_region_empty_result_and_connection_failure_have_different_evidence(self):
        empty = apple_metadata('{"resultCount": 0, "results": []}')
        self.assertEqual(empty, {"listed": False})
        with self.assertRaises(ValueError):
            apple_metadata('{"resultCount": 1, "results": []}')
        listing = {"version": "15.9.0", "minimum_ios": "15.0"}
        first = merge({}, {"apple": listing, "hk": empty}, "2026-11-29")
        self.assertIn("country=hk) | 目录未返回小豆条目 | 2026-11-29 | 已查询", render(first))
        later = merge(first, {"apple": empty, "tw": listing}, "2026-11-30")
        content = render(later)
        self.assertIn("country=cn) | 目录未返回小豆条目 | 2026-11-30 | 已查询", content)
        self.assertIn("country=hk) | 目录未返回小豆条目 | 2026-11-29 | 暂未读到", content)
        self.assertIn("country=tw) | 查到小豆条目 | 2026-11-30 | 已查询", content)
        self.assertIn("country=us) | 暂无可核对的版本 | 暂无 | 暂未读到", content)


if __name__ == "__main__":
    unittest.main()
