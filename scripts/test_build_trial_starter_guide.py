import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, unquote, urlsplit

from build_life_plans import GENERAL_SHORT_STARTER, PLAN_STARTER_FILES, ROOT, SCENE_FILES, SCENE_SHORT_FILES, SCENE_TITLES
from build_trial_starter_guide import copied_blocks, make_guide
from verify_candidate import REPOSITORY, SHORT_STARTER


class TrialStarterGuideTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.copies = Path(self.folder.name)
        (self.copies / "life-plans").mkdir()
        (self.copies / SHORT_STARTER).write_bytes((ROOT / "prompts" / SHORT_STARTER).read_bytes())
        for path in (*PLAN_STARTER_FILES.values(), *SCENE_FILES.values()):
            (self.copies / "life-plans" / path.name).write_bytes(path.read_bytes())

    def test_only_public_blocks_with_the_same_text_get_the_same_version_link(self):
        def public_page(command, **kwargs):
            name = command[-1].split(":", 1)[1]
            if name.endswith("/learning.md"):
                return subprocess.CompletedProcess(command, 128, stdout=b"")
            text = (ROOT / name).read_text(encoding="utf-8")
            text = text.replace("我的目标：帮我从搬家日期往前倒排", "我的目标：帮我重新安排搬家")
            return subprocess.CompletedProcess(command, 0, stdout=text.encode("utf-8"))

        with patch("build_trial_starter_guide.subprocess.run", side_effect=public_page):
            doc = make_guide(self.copies, "a" * 40, "b" * 40, REPOSITORY)
        self.assertEqual(sum(line.startswith("- [P") for line in doc.splitlines()), 30)
        self.assertEqual(doc.count("[同版公开开局]"), 23)
        p23 = next(line for line in doc.splitlines() if line.startswith("- [P23"))
        self.assertIn(f"/blob/{'a' * 40}/prompts/life-plans/household.md#p23--", p23)
        self.assertNotIn("同版公开开局", p23)

    def test_report_link_only_prefills_the_exact_opener(self):
        with patch("build_trial_starter_guide.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 128, stdout=b"")):
            doc = make_guide(self.copies, "a" * 40, "b" * 40, REPOSITORY)
        routes = [line for line in doc.splitlines() if "[回报试用]" in line]
        self.assertEqual(len(routes), 37)
        self.assertIn("/prompts/xiaodou-short-start.md#一个月减肥计划", unquote(routes[0]))
        self.assertIn("/README.md#full-start", routes[1])
        for line in routes:
            opener = line.split("](", 1)[1].split(")", 1)[0]
            form = line.rsplit("[回报试用](", 1)[1].removesuffix(")")
            target = urlsplit(form)
            source = urlsplit(opener)
            self.assertEqual(target.netloc, source.netloc)
            self.assertEqual(target.path, "/Fangx-AI/awesome-xiaodou/issues/new")
            self.assertIn(f"/blob/{'a' * 40}/", source.path)
            self.assertEqual(parse_qs(target.query), {"template": ["seven-day-trial.yml"], "candidate": [opener]})
        scene = next(line for line in routes if line.startswith("- [学英语]("))
        self.assertIn("/prompts/life-plans/scenes.md#学英语", unquote(scene))

    def test_scenario_has_to_match_the_plain_text_copy(self):
        (self.copies / "life-plans" / "scene-english.txt").write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "checked text: english"):
            make_guide(self.copies, "a" * 40, "b" * 40, REPOSITORY)

    def test_short_scenarios_link_each_checked_opener_and_prefill_the_right_source(self):
        for path in SCENE_SHORT_FILES.values():
            (self.copies / "life-plans" / path.name).write_bytes(path.read_bytes())
        with patch("build_trial_starter_guide.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 128, stdout=b"")):
            doc = make_guide(self.copies, "a" * 40, "b" * 40, REPOSITORY)
        for scene in SCENE_SHORT_FILES:
            title = f"{SCENE_TITLES[scene]}短开局"
            line = next(line for line in doc.splitlines() if line.startswith(f"- [{title}]("))
            opener = line.split("](", 1)[1].split(")", 1)[0]
            form = line.rsplit("[回报试用](", 1)[1].removesuffix(")")
            self.assertTrue(unquote(opener).endswith(f"/prompts/life-plans/scenes.md#{title}"))
            self.assertEqual(parse_qs(urlsplit(form).query)["candidate"], [opener])
        (self.copies / "life-plans" / SCENE_SHORT_FILES["fitness"].name).write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "checked text: fitness"):
            make_guide(self.copies, "a" * 40, "b" * 40, REPOSITORY)

    def test_general_short_opener_is_linked_only_when_present_in_the_candidate(self):
        with patch("build_trial_starter_guide.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 128, stdout=b"")):
            old_guide = make_guide(self.copies, "a" * 40, "b" * 40, REPOSITORY)
            self.assertNotIn("xiaodou-general-short-start.md", old_guide)
            copy = self.copies / GENERAL_SHORT_STARTER.name
            copy.write_bytes(GENERAL_SHORT_STARTER.read_bytes())
            guide = make_guide(self.copies, "a" * 40, "b" * 40, REPOSITORY)
            self.assertIn(f"/blob/{'a' * 40}/prompts/xiaodou-general-short-start.md#通用短开局", unquote(guide))
            copy.write_text("changed", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "general short start"):
                make_guide(self.copies, "a" * 40, "b" * 40, REPOSITORY)

    def test_candidate_has_to_match_the_plain_text_copy(self):
        (self.copies / "life-plans" / "p01.txt").write_text("changed", encoding="utf-8")
        with patch("build_trial_starter_guide.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 128, stdout=b"")):
            with self.assertRaisesRegex(ValueError, "checked text: P01"):
                make_guide(self.copies, "a" * 40, "b" * 40, REPOSITORY)

    def test_copy_block_parser_supports_published_pages_without_the_text_link(self):
        heading = "## P01 · 测试\n\n"
        starter = "```text\n开局内容\n```\n"
        legacy = copied_blocks(heading + starter)
        self.assertEqual(legacy["P01"][2], "开局内容")
        self.assertEqual(copied_blocks(heading + "[打开纯文本](./p01.txt)\n\n" + starter), legacy)


if __name__ == "__main__":
    unittest.main()
