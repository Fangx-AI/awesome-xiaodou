"""Check the staged Skill ZIP, clipboard entry, and README links."""
import json
import posixpath
import re
import sys
from functools import cache
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from zipfile import ZipFile

from build_life_plans import (
    APP_PACK_NAME, APP_SCENE_DIR, CUSTOM_GOAL_HEADING, ENGLISH_SHORT_PAGE, GENERAL_SHORT_PAGE, GENERAL_SHORT_STARTER, LOT_START_PAGE,
    PLAN_COPY_DIR, PLAN_FILES,
    PLAN_INDEX, PLAN_PACK_PAGE, SCENE_COPY_PAGE, SCENE_FILES, SCENE_SHORT_FILES, SCENE_TITLES,
    SHARE_CARDS, WEIGHT_SHORT_PAGE, WEIGHT_SHORT_STARTER, app_pack_files, copy_packs, packaged_plan_index,
    render_share_openers,
)

ROOT = Path(__file__).resolve().parents[1]


def text(path):
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def check_reader_links(pages):
    """Check Markdown routes, headings and this project's issue templates."""
    @cache
    def body(page):
        return re.sub(r"^```[^\n]*\n.*?^```[ \t]*$", "", text(page), flags=re.M | re.S)

    @cache
    def headings(page):
        anchors = set(re.findall(r'<a\s+name="([^"]+)"', body(page)))
        used_slugs = set()
        for heading in re.findall(r"^#{1,6}\s+([^\n]+)", body(page), re.M):
            slug = re.sub(r"[^\w -]", "", heading.strip().lower()).replace(" ", "-")
            anchor = slug
            suffix = 0
            while anchor in used_slugs:
                suffix += 1
                anchor = f"{slug}-{suffix}"
            used_slugs.add(anchor)
        return anchors | used_slugs

    for page in pages:
        markdown = body(page)
        targets = [link or image for link, image in re.findall(r"\]\(([^)]+)\)|\bsrc=\"([^\"]+)\"", markdown)]
        targets.extend(re.findall(r"^\[[^\]\n]+\]:[ \t]+(\S+)", markdown, re.M))
        for link in targets:
            target = urlsplit(link)
            if target.hostname == "github.com" and target.path == "/Fangx-AI/awesome-xiaodou/issues/new":
                for template in parse_qs(target.query).get("template", []):
                    template_path = ROOT / ".github/ISSUE_TEMPLATE" / Path(template).name
                    assert template_path.name == template != "config.yml" and template_path.is_file(), (
                        f"{page.relative_to(ROOT)} links to missing issue template: {template}"
                    )
            if target.scheme or target.netloc:
                continue
            dest = (page.parent / unquote(target.path)).resolve() if target.path else page
            assert dest.is_file(), f"{page.relative_to(ROOT)} links to missing file: {link}"
            if not target.fragment or dest.suffix.lower() != ".md":
                continue
            assert unquote(target.fragment) in headings(dest), f"{page.relative_to(ROOT)} links to missing heading: {link}"


def verify(archive, source_commit=None):
    readme = text(ROOT / "README.md")
    starter = text(ROOT / "prompts/xiaodou-start.txt").strip()
    first_use = readme.split("## 一句话在小豆里开始", 1)[1].split("## 朕要减肥", 1)[0]
    install_short = text(ROOT / "docs/install.md").split('<a name="short-start"></a>', 1)[1]
    code_block = r"^`{3}text\n(.*?)\n`{3}$"
    quick, full = re.findall(code_block, first_use, re.MULTILINE | re.DOTALL)
    short = re.search(code_block, install_short, re.MULTILINE | re.DOTALL)
    assert short and quick == short[1], "README quick start must match the install guide"
    assert quick + "\n" == text(WEIGHT_SHORT_STARTER), "README quick start must match its copyable text"
    general = re.search(code_block, install_short.split('<a name="short-start-any-goal"></a>', 1)[1], re.MULTILINE | re.DOTALL)
    assert general and general[1] + "\n" == text(GENERAL_SHORT_STARTER), "General short start must match its copyable text"
    general_target = f"({GENERAL_SHORT_PAGE.relative_to(ROOT).as_posix()})"
    assert general_target in first_use, "README needs the standalone general short opener"
    assert '<a name="full-start"></a>\n\n<details>' in first_use, "README full starter needs its own entry point"
    assert full == starter, "README full starter must match its copyable text"
    guide = text(ROOT / "docs/field-tests/pilot-s0.md")
    sample = re.search(r"^```text\n(.*?)\n```$", guide, re.MULTILINE | re.DOTALL)
    pilot = text(ROOT / "prompts/xiaodou-pilot-start.txt").strip()
    assert sample and sample[1] == pilot, "S0 guide opening must match the staged pilot text"
    assert pilot.startswith(starter + "\n\n"), "S0 opening must include the current starter"
    intro = readme.split("## 一句话在小豆里开始", maxsplit=1)[0]
    assert intro.startswith("# 小豆皇帝模拟器\n"), "README must identify the Skill at the top"
    assert f"({GENERAL_SHORT_PAGE.relative_to(ROOT).as_posix()}#通用短开局)" in intro, (
        "README intro must jump to the standalone general short opener"
    )
    weight_target = f"({WEIGHT_SHORT_PAGE.relative_to(ROOT).as_posix()}#一个月减肥计划)"
    assert weight_target in intro, "README intro needs the standalone weight opener"
    assert all(role in intro for role in ("中书省", "门下省", "尚书省", "六部")), "the court workflow belongs in the README intro"
    assert "(#pick-up-your-plan)" in intro and "(#pick-up-your-plan)" in first_use, (
        "README intro and opener need a route to the copyable follow-up messages"
    )
    weight_story = readme.split("## 朕要减肥", 1)[1].split("## 30 个生活计划", 1)[0]
    follow_up = readme.split('name="pick-up-your-plan"', 1)[1].split('name="daily-check-in"', 1)[0]
    install_follow_up = text(ROOT / "docs/install.md").split('name="continue-in-chat"', 1)[1].split('name="pause-and-return"', 1)[0]
    report, replan = re.findall(code_block, follow_up, re.MULTILINE | re.DOTALL)[:2]
    install_messages = re.findall(code_block, install_follow_up, re.MULTILINE | re.DOTALL)
    for message in (report, replan):
        assert f"**皇上**「{message}」" in weight_story and message in install_messages, (
            "Copyable follow-ups must match the weight example and the install guide"
        )

    copies = copy_packs()
    assert text(WEIGHT_SHORT_PAGE) == copies[WEIGHT_SHORT_PAGE], "Standalone weight opener must match its generated page"
    assert text(GENERAL_SHORT_PAGE) == copies[GENERAL_SHORT_PAGE], "Standalone short opener must match its generated page"
    assert text(LOT_START_PAGE) == copies[LOT_START_PAGE], "Fortune opener must match its generated page"
    assert text(ENGLISH_SHORT_PAGE) == copies[ENGLISH_SHORT_PAGE], "English short opener must match its generated page"
    share_page = text(SHARE_CARDS)
    assert share_page == render_share_openers(share_page), "Share cards must link to the scene openers"
    gallery_path = SCENE_COPY_PAGE.relative_to(ROOT).as_posix()
    for title in SCENE_TITLES.values():
        target = f"{gallery_path}#{title})"
        assert target in share_page, f"Missing share card route for the full {title} opener"
    assert f"({gallery_path})" in first_use, "README needs a way to open the full scene gallery"
    for scene in SCENE_SHORT_FILES:
        assert f"({gallery_path}#{SCENE_TITLES[scene]}短开局)" in intro, f"Missing short scene route for {scene}"
    english_target = f"({ENGLISH_SHORT_PAGE.relative_to(ROOT).as_posix()})"
    assert english_target in intro, "README intro needs the three-minute English opener"
    share_drafts = re.findall(
        r"<summary>复制转发文案</summary>\s+`{3}text\n([^\n]+)\n(https://[^\n]+)\n`{3}\s+"
        r"\[在 X 打开同一份转发草稿\]\((https://[^)]+)\)",
        share_page,
    )
    headings = set(re.findall(r"^## (.+)$", share_page, re.M))
    share_anchors = set()
    for message, link, intent in share_drafts:
        target = urlsplit(link)
        anchor = unquote(target.fragment)
        assert target.netloc == "github.com" and target.path == "/Fangx-AI/awesome-xiaodou/blob/main/docs/share-cards.md"
        assert anchor in headings, f"Missing share card heading: {anchor}"
        assert parse_qs(urlsplit(intent).query) == {"text": [message], "url": [link]}, f"Share drafts differ: {anchor}"
        share_anchors.add(anchor)
    expected_share_anchors = {"制定减肥计划", "健身", "自律", "学英语", "留学", "只有二十分钟", "每周回顾"}
    assert len(share_drafts) == len(expected_share_anchors) and share_anchors == expected_share_anchors, (
        "Each share card needs a matching share draft"
    )

    plan_index = text(PLAN_INDEX)
    for chapter in PLAN_FILES:
        gallery = (PLAN_COPY_DIR / chapter.name).relative_to(ROOT).as_posix()
        target = f"{gallery}#{CUSTOM_GOAL_HEADING})"
        assert target in readme and target in plan_index, f"Missing mobile custom-goal route: {chapter.name}"
    pack_target = PLAN_PACK_PAGE.relative_to(ROOT).as_posix() + ")"
    assert pack_target in readme and pack_target in plan_index, "Missing mobile life-plan pack route"

    check_reader_links([
        ROOT / "README.md", ROOT / "docs/install.md", ROOT / "docs/catalog.md", SHARE_CARDS, ROOT / "docs/weight-first-week.md",
        ROOT / "CONTRIBUTING.md", ROOT / "docs/failures.md",
        ROOT / "docs/field-tests/README.md", ROOT / "docs/field-tests/seven-day.md", ROOT / "docs/field-tests/replan-comparison.md",
        WEIGHT_SHORT_PAGE, GENERAL_SHORT_PAGE, ENGLISH_SHORT_PAGE, LOT_START_PAGE, SCENE_COPY_PAGE, PLAN_INDEX,
        *(PLAN_COPY_DIR / chapter.name for chapter in PLAN_FILES),
    ])

    counters = ("xiaodou-quick-pack.txt", "xiaodou-paste-pack.txt")
    prompt_ids = []
    for name in counters:
        contents = text(ROOT / "prompts" / name)
        ids = re.findall(r"^([A-Z]?\d{2}) · ", contents, re.MULTILINE)
        assert ids and len(ids) == len(set(ids)), f"duplicate or absent prompt ID in {name}"
        prompt_ids.append(ids)
    quick, full = prompt_ids
    catalog = json.loads(text(ROOT / "data/playbooks.json"))
    assert set(full) == {c["id"] for c in catalog} | {"G01", "H01"}
    assert set(quick) <= set(full)
    for count, label in [(len(quick), " 条常用指令"), (len(full), " 条提示词"), (len(catalog), " 个社区案例")]:
        assert f"{count}{label}" in readme, f"README count does not match {label}"

    skill = ROOT / "skills/xiaodou-skill"
    roles = json.loads(text(ROOT / "docs/studio/roles.json"))
    with ZipFile(archive.with_name(APP_PACK_NAME)) as app:
        assert app.testzip() is None, "damaged App starter ZIP"
        offline_guide = app.read("先读这里.txt").decode("utf-8")
        source_line = re.search(r"^开局包来源 https://github.com/Fangx-AI/awesome-xiaodou/tree/([0-9a-f]{40})$", offline_guide, re.M)
        archived_commit = source_line[1] if source_line else None
        if source_commit is not None:
            assert archived_commit == source_commit, "App starter pack source commit mismatch"
        expected_app = app_pack_files(copies, archived_commit)
        assert sorted(app.namelist()) == sorted(expected_app), "App starter ZIP entries do not match the index"
        for name, expected in expected_app.items():
            assert app.read(name).decode("utf-8") == expected, f"App starter ZIP content differs: {name}"
        assert f"「{APP_SCENE_DIR}」" in offline_guide, "Offline guide must surface the starter folder"
        for scene, title in SCENE_TITLES.items():
            packaged_scene = app.read(f"{APP_SCENE_DIR}/{title}.txt").decode("utf-8")
            assert title in offline_guide, f"Offline guide is missing {title}"
            assert packaged_scene == text(SCENE_FILES[scene]), f"{title} differs from the online starter"
        for scene, path in SCENE_SHORT_FILES.items():
            short_title = f"{SCENE_TITLES[scene]}短开局"
            short = text(path)
            assert f"「{short_title}.txt」" in offline_guide, f"Offline guide is missing {short_title}"
            assert len(short) < len(text(SCENE_FILES[scene])), f"{short_title} must be shorter than the full opener"
            assert f"## {short_title}\n\n[打开纯文本](./{path.name})\n\n```text\n{short.rstrip()}\n```" in text(SCENE_COPY_PAGE)
    with ZipFile(archive) as bundle:
        assert bundle.testzip() is None, "damaged ZIP contents"
        for path, expected in copies.items():
            assert text(path) == expected, f"{path.name}: App copy text must match the Skill reference"
        tracked_files = [
            "SKILL.md", "references/prompts.md", "references/court.md", "references/planning.md", "references/prompt-sources.md",
            "references/divination.md", "references/guandi-lots.json", "scripts/birth-chart/chart.cjs",
            "scripts/birth-chart/fortune.cjs",
            "scripts/birth-chart/package.json",
            "scripts/birth-chart/package-lock.json",
        ]
        upstream = skill / "vendor" / "ziwei-bazi"
        upstream_files = [
            "LICENSE", "README.md", "SKILL.md", "references/quality-audit-checklist.md",
            "references/translation-dictionary.md", "scripts/dynamic_layer.py", "scripts/paipan_verify.py",
            "scripts/sihua_lookup.py", "scripts/ziwei_chart.py", "tests/test_dynamic_layer.py",
            "tests/test_paipan_verify.py", "tests/test_sihua_lookup.py", "tests/test_ziwei_chart.py",
        ]
        tracked_files.extend((upstream / name).relative_to(skill).as_posix() for name in upstream_files)
        tracked_files.extend(path.relative_to(skill).as_posix() for path in PLAN_FILES)
        packed_index = "xiaodou-skill/" + PLAN_INDEX.relative_to(skill).as_posix()
        assert bundle.read(packed_index).decode("utf-8") == packaged_plan_index(archived_commit), "plan links must use the packed source version"
        lots = json.loads(text(skill / "references" / "guandi-lots.json"))["lots"]
        assert [lot["number"] for lot in lots] == list(range(1, 101))
        assert all(len(lot["verse"]) == 4 and lot["traditionalCommentary"] for lot in lots)
        for path in tracked_files:
            assert bundle.read("xiaodou-skill/" + path).decode().replace("\r\n", "\n") == text(skill / path), path
        archive_paths = set(bundle.namelist())
        for path in ("xiaodou-skill/SKILL.md", "xiaodou-skill/references/planning.md",
                     "xiaodou-skill/references/divination.md", packed_index):
            content = bundle.read(path).decode("utf-8")
            directory = posixpath.dirname(path)
            for target in re.findall(r"\]\(([^)]+)\)", content):
                if "://" not in target and not target.startswith("#"):
                    linked_path = posixpath.normpath(posixpath.join(directory, target.split("#")[0]))
                    assert linked_path in archive_paths, f"{path} refers to missing file: {target}"
        assert bundle.read("xiaodou-skill/LICENSE") == (ROOT / "LICENSE").read_bytes()
        library = bundle.read("xiaodou-skill/references/prompts.md").decode()
        zip_ids = re.findall(r"^### ([A-Z]?\d{2}) · ", library, re.MULTILINE)
        assert zip_ids == full, "ZIP prompt IDs do not match the full copy pack"
        for role in roles:
            name = role["portrait"]
            assert bundle.read(f"xiaodou-skill/assets/roles/{name}") == (ROOT / "docs/studio/portraits" / name).read_bytes(), name
    print(f"README, {len(quick)} quick prompts, {len(full)} full prompts, and {len(roles)} portraits verified.")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("Usage: python scripts/check_release.py PATH_TO_SKILL_ZIP [SOURCE_COMMIT]")
    verify(Path(sys.argv[1]), *sys.argv[2:])
