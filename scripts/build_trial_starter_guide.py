"""Pin the phone-friendly copy pages to the exact trial and public commits."""
import argparse
import re
import subprocess
from pathlib import Path
from urllib.parse import quote, urlencode

from build_life_plans import (
    ENGLISH_SHORT_PAGE, ENGLISH_SHORT_STARTER,
    GENERAL_SHORT_PAGE, GENERAL_SHORT_STARTER, PLAN_COPY_DIR, PLAN_FILES, PLAN_STARTER_FILES, ROOT,
    SCENE_COPY_PAGE, SCENE_FILES, SCENE_SHORT_FILES, SCENE_TITLES, WEIGHT_SHORT_PAGE,
)
from verify_candidate import REPOSITORY, SHORT_STARTER, read_candidate


def copied_blocks(markdown):
    blocks = {}
    for plan_id, title, text in re.findall(
        r"^## (P\d{2}) · ([^\n]+)\n\n(?:\[打开纯文本\]\(\./p\d{2}\.txt\)\n\n)?"
        r"```text\n(.*?)\n```$",
        markdown, re.MULTILINE | re.DOTALL,
    ):
        if plan_id in blocks:
            raise ValueError(f"Repeated copy block: {plan_id}")
        anchor = quote(f"{plan_id.lower()}--{title.lower().replace(' ', '-')}")
        blocks[plan_id] = (title, anchor, text)
    return blocks


def report_link(repository, starter_url):
    query = urlencode({"template": "seven-day-trial.yml", "candidate": starter_url})
    return f"[回报试用]({repository}/issues/new?{query})"


def make_guide(copies, candidate, public, repository):
    candidate_root = f"{repository}/blob/{candidate}"
    public_root = f"{repository}/blob/{public}"
    quick = f"{candidate_root}/{WEIGHT_SHORT_PAGE.relative_to(ROOT).as_posix()}#{quote('一个月减肥计划')}"
    custom = f"{candidate_root}/README.md#full-start"
    if (copies / SHORT_STARTER).read_bytes() != (ROOT / "prompts" / SHORT_STARTER).read_bytes():
        raise ValueError("Candidate quick start does not match its copyable text")
    quick_text = (copies / SHORT_STARTER).read_text(encoding="utf-8").rstrip("\n")
    if f"```text\n{quick_text}\n```" not in WEIGHT_SHORT_PAGE.read_text(encoding="utf-8"):
        raise ValueError("Candidate weight short page does not match its copyable text")
    lines = [
        "## 手机可复制的固定开局", "",
        "选一个目标，点开后复制对应代码块。把整段发到小豆独立 App 的新对话。",
        "「同版公开开局」表示该固定公开版本的代码块内容相同。",
        "发出开局后可自愿点「回报试用」，链接只代填开局来源。", "",
        f"[短开局 · 减肥示例]({quick}) · {report_link(repository, quick)}",
    ]
    general_copy = copies / GENERAL_SHORT_STARTER.name
    if general_copy.is_file():
        if general_copy.read_bytes() != GENERAL_SHORT_STARTER.read_bytes():
            raise ValueError("Candidate general short start does not match its copyable text")
        general = f"{candidate_root}/{GENERAL_SHORT_PAGE.relative_to(ROOT).as_posix()}#{quote('通用短开局')}"
        lines.append(f"[通用短开局 · 填一件想办的事]({general}) · {report_link(repository, general)}")
    english_copy = copies / ENGLISH_SHORT_STARTER.name
    if english_copy.is_file():
        english_text = english_copy.read_text(encoding="utf-8").rstrip("\n")
        if f"```text\n{english_text}\n```" not in ENGLISH_SHORT_PAGE.read_text(encoding="utf-8"):
            raise ValueError("Candidate English short page does not match its copyable text")
        english = f"{candidate_root}/{ENGLISH_SHORT_PAGE.relative_to(ROOT).as_posix()}"
        lines.append(f"[三分钟练英语]({english}) · {report_link(repository, english)}")
    lines.extend([
        f"[完整版通用开局 · 展开后自填目标]({custom}) · {report_link(repository, custom)}", "",
        "### 五个常用场景", "",
    ])
    scene_markdown = SCENE_COPY_PAGE.read_text(encoding="utf-8")
    scenes_page = SCENE_COPY_PAGE.relative_to(ROOT).as_posix()
    for suffix, scene_files in (("", SCENE_FILES), ("短开局", SCENE_SHORT_FILES)):
        for scene, source in scene_files.items():
            copied = copies / "life-plans" / source.name
            if suffix and not copied.is_file():
                continue
            title = f"{SCENE_TITLES[scene]}{suffix}"
            text = copied.read_text(encoding="utf-8").rstrip("\n")
            heading = f"## {title}\n\n[打开纯文本](./{source.name})\n\n"
            if f"{heading}\x60\x60\x60text\n{text}\n\x60\x60\x60" not in scene_markdown:
                raise ValueError(f"Scenario copy block does not match the checked text: {scene}")
            starter_url = f"{candidate_root}/{scenes_page}#{quote(title)}"
            lines.append(f"- [{title}]({starter_url}) · {report_link(repository, starter_url)}")
    lines.append("")

    covered = set()
    for chapter in PLAN_FILES:
        category = chapter.read_text(encoding="utf-8").splitlines()[0].removeprefix("# ")
        page = PLAN_COPY_DIR / chapter.name
        name = page.relative_to(ROOT).as_posix()
        candidate_blocks = copied_blocks(page.read_text(encoding="utf-8"))
        public_page = subprocess.run(
            ["git", "show", f"{public}:{name}"], cwd=ROOT, capture_output=True, check=False,
        )
        public_blocks = copied_blocks(public_page.stdout.decode("utf-8")) if not public_page.returncode else {}
        if len(candidate_blocks) != 6:
            raise ValueError(f"Expected six copy blocks: {name}")
        lines.extend([f"### {category}", ""])
        for plan_id, (title, anchor, text) in candidate_blocks.items():
            starter = PLAN_STARTER_FILES[plan_id].relative_to(PLAN_COPY_DIR).name
            if plan_id in covered or text + "\n" != (copies / "life-plans" / starter).read_text(encoding="utf-8"):
                raise ValueError(f"Candidate copy block does not match the checked text: {plan_id}")
            covered.add(plan_id)
            public_match = public_blocks.get(plan_id)
            starter_url = f"{candidate_root}/{name}#{anchor}"
            line = f"- [{plan_id} · {title}]({starter_url})"
            if public_match and public_match[2] == text:
                line += f" · [同版公开开局]({public_root}/{name}#{public_match[1]})"
            lines.append(f"{line} · {report_link(repository, starter_url)}")
        lines.append("")
    if covered != PLAN_STARTER_FILES.keys():
        raise ValueError("The trial guide must contain each life plan once")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--repository", default=REPOSITORY)
    args = parser.parse_args()
    directory = args.directory.resolve()
    candidate = read_candidate(directory)
    guide = make_guide(directory, candidate["candidate_commit"], candidate["public_readme_commit"],
                       args.repository.rstrip("/"))
    (directory / "STARTERS.md").write_text(guide, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
