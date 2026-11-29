"""Build the prompt library, mobile paste pack and portable Agent Skill."""
import json
import re
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build_life_plans import (
    APP_PACK_NAME, PLAN_FILES, PLAN_INDEX, PUBLIC_REPOSITORY, SHARE_CARDS,
    app_pack_files, copy_packs, packaged_plan_index, render_share_openers,
)

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "xiaodou-skill"
LIBRARY = SKILL / "references" / "prompts.md"
PASTE_PACK = ROOT / "prompts" / "xiaodou-paste-pack.txt"
QUICK_PACK = ROOT / "prompts" / "xiaodou-quick-pack.txt"
STARTER = ROOT / "prompts" / "xiaodou-start.txt"
PILOT_STARTER = ROOT / "prompts" / "xiaodou-pilot-start.txt"
PILOT_GUIDE = ROOT / "docs" / "field-tests" / "pilot-s0.md"
QUICK_IDS = ("G01", "H01", "09", "11", "36", "01", "07", "41", "42")
COURT_ROLES = ROOT / "docs" / "studio" / "roles.json"
COURT_REFERENCE = LIBRARY.parent / "court.md"
PLANNING_REFERENCE = LIBRARY.parent / "planning.md"
DIVINATION_REFERENCE = LIBRARY.parent / "divination.md"
CHART_TOOLS = SKILL / "scripts" / "birth-chart"
DIVINATION_UPSTREAM = SKILL / "vendor" / "ziwei-bazi"
DIVINATION_FILES = (
    DIVINATION_REFERENCE, LIBRARY.parent / "guandi-lots.json", CHART_TOOLS / "chart.cjs",
    CHART_TOOLS / "fortune.cjs", CHART_TOOLS / "package.json", CHART_TOOLS / "package-lock.json",
)


def build_court():
    roles = json.loads(COURT_ROLES.read_text(encoding="utf-8"))
    departments = {role["department"] for role in roles}
    expected = {"中书省", "门下省", "尚书省", "吏部", "户部", "礼部", "兵部", "刑部", "工部"}
    portraits = [COURT_ROLES.parent / "portraits" / role["portrait"] for role in roles]
    if departments != expected or len(roles) != len(expected):
        raise ValueError("The court must contain one profile per department")
    if len(set(portraits)) != len(roles) or not all(path.is_file() for path in portraits):
        raise ValueError("Each department must have its own portrait file")
    lines = ["# 三省六部人物志", "", "用户要求了解分工时再打开。人物均为虚构设计。", ""]
    for role in roles:
        lines.extend([
            f"## {role['department']} · {role['name']}", "",
            f"![{role['name']}](https://raw.githubusercontent.com/Fangx-AI/awesome-xiaodou/main/docs/studio/portraits/{role['portrait']})", "",
            f"- 职责：{role['duty']}。{role['deliverable']}。",
            f"- 性格：{role['personality']}。",
            f"- 举例：{role['example']}。", "",
        ])
    COURT_REFERENCE.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return portraits


def read_prompt(path):
    body = path.read_text(encoding="utf-8")
    blocks = re.findall(r"^\x60{3}text\n(.*?)\n\x60{3}$", body, re.M | re.S)
    if len(blocks) != 1 or not blocks[0].strip():
        raise ValueError(f"Expected one non-empty text prompt: {path}")
    return blocks[0].strip()


def write_zip(path, files):
    with ZipFile(path, "w") as bundle:
        for name, content in sorted(files.items()):
            # Use stable metadata independent of the checkout's timestamps and permissions.
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            bundle.writestr(entry, content, compress_type=ZIP_DEFLATED, compresslevel=6)


def main(output_folder, source_commit=None):
    copies = copy_packs()
    share_page = SHARE_CARDS.read_text(encoding="utf-8")
    rendered_share_page = render_share_openers(share_page)
    if rendered_share_page != share_page:
        SHARE_CARDS.write_text(rendered_share_page, encoding="utf-8", newline="\n")
    for path, content in copies.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    cases = json.loads((ROOT / "data/playbooks.json").read_text(encoding="utf-8"))
    cases.append({"id": "H01", "path": "prompts/41-weight-plan.md",
                  "title": "一个月减肥计划与每周复盘", "category": "健康与习惯"})
    cases.append({"id": "G01", "path": "prompts/emperor-simulator.md",
                  "title": "小豆皇帝模拟器", "category": "个人治理"})
    groups = {}
    for case in cases:
        groups.setdefault(case["category"], []).append(case)

    public_docs = f"{PUBLIC_REPOSITORY}/blob/main"
    markdown = [
        "# 小豆提示词库", "",
        f"选一条，复制整个代码块到**小豆独立 App**的新对话。这里有 {len(cases)} 条指令。", "",
        f"[下载与开通小豆]({public_docs}/docs/install.md#下载和开通) · "
        f"[用自己的目标开始]({public_docs}/prompts/xiaodou-general-short-start.md#通用短开局) · "
        "[30 个生活计划](life-plans/README.md#选一个你想做的计划)", "",
        " · ".join(f"[{category}](#{category})" for category in groups), "",
    ]
    routing = (SKILL / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[2].strip()
    routing = routing.replace("[提示词库](references/prompts.md)", "下方的提示词库")
    routing = routing.replace("[30 个生活计划](references/life-plans/README.md)", "当前对话已加载的生活计划资料（如有）")
    routing = routing.replace("[三省六部人物志](references/court.md)", "G01 中的角色分工")
    routing = routing.replace("[计划手册](references/planning.md)", "G01 的常见奏请")
    routing = routing.replace("[礼部 · 传统术数](references/divination.md)", "G01 的「御前问签」规则")
    intro = [
        "请在本次对话中启用下面的小豆 Skill。",
        routing,
        "已经收到目标就直接按 G01 办理。没有目标时问：皇上，今天想先办哪件事？",
        "以下是提示词库：",
    ]
    paste = intro.copy()
    by_id = {}
    for category, entries in groups.items():
        markdown.extend([f"## {category}", ""])
        paste.append(f"【{category}】")
        for case in entries:
            heading = f"{case['id']} · {case['title']}"
            prompt = read_prompt(ROOT / case["path"])
            markdown.extend([f"### {heading}", "", "\x60\x60\x60text", prompt, "\x60\x60\x60", ""])
            entry = f"{heading}\n{prompt}"
            paste.append(entry)
            if case["id"] in by_id:
                raise ValueError(f"Duplicate prompt ID: {case['id']}")
            by_id[case["id"]] = entry

    LIBRARY.parent.mkdir(parents=True, exist_ok=True)
    LIBRARY.write_text("\n".join(markdown), encoding="utf-8", newline="\n")
    PASTE_PACK.write_text("\n\n".join(paste) + "\n", encoding="utf-8", newline="\n")
    quick = intro + [by_id[prompt_id] for prompt_id in QUICK_IDS]
    QUICK_PACK.write_text("\n\n".join(quick) + "\n", encoding="utf-8", newline="\n")
    example = re.search(r"^```text\n(.*?)\n```$", PILOT_GUIDE.read_text(encoding="utf-8"), re.M | re.S)
    if not example or not example[1].strip():
        raise ValueError("Missing first message in the S0 guide")
    pilot_text = example[1].strip()
    if not pilot_text.startswith(STARTER.read_text(encoding="utf-8").strip() + "\n\n"):
        raise ValueError("The first message in the S0 guide must start with the current starter")
    PILOT_STARTER.write_text(pilot_text + "\n", encoding="utf-8", newline="\n")
    output_folder.mkdir(parents=True, exist_ok=True)
    portraits = build_court()
    archive = output_folder / "xiaodou-skill.zip"
    if not (DIVINATION_UPSTREAM / "SKILL.md").is_file():
        raise ValueError("Missing vendored ziwei-bazi Skill")
    upstream_files = [
        path for path in DIVINATION_UPSTREAM.rglob("*")
        if path.is_file() and (path.suffix in {".md", ".py"} or path.name == "LICENSE")
    ]
    skill_files = {
        path.relative_to(SKILL.parent).as_posix(): path.read_bytes()
        for path in (SKILL / "SKILL.md", LIBRARY, LIBRARY.parent / "prompt-sources.md", COURT_REFERENCE, PLANNING_REFERENCE,
                     *PLAN_FILES, *DIVINATION_FILES, *upstream_files)
    }
    skill_files[PLAN_INDEX.relative_to(SKILL.parent).as_posix()] = packaged_plan_index(source_commit)
    for portrait in portraits:
        skill_files[f"xiaodou-skill/assets/roles/{portrait.name}"] = portrait.read_bytes()
    skill_files["xiaodou-skill/LICENSE"] = (ROOT / "LICENSE").read_bytes()
    write_zip(archive, skill_files)
    app_archive = output_folder / APP_PACK_NAME
    write_zip(app_archive, app_pack_files(copies, source_commit))
    print(f"{len(cases)} prompts; archives: {archive}, {app_archive}")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("Usage: python scripts/build_skill.py OUTPUT_DIRECTORY [SOURCE_COMMIT]")
    main(Path(sys.argv[1]), *sys.argv[2:])
