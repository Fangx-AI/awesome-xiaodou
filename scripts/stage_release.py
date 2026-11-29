"""Build and verify the files published together in a Xiaodou release."""

import sys
from hashlib import file_digest
from pathlib import Path

from build_life_plans import APP_PACK_NAME, GENERAL_SHORT_STARTER, PLAN_PACK, SCENE_FILES
from build_skill import PASTE_PACK, QUICK_PACK, ROOT, main as build_skill
from check_release import verify


def stage_release(output, source_commit=None):
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use an empty directory for the release files")

    build_skill(output, source_commit)
    skill_zip = output / "xiaodou-skill.zip"
    verify(skill_zip, source_commit)

    text_sources = (
        ROOT / "prompts/xiaodou-start.txt", GENERAL_SHORT_STARTER,
        PLAN_PACK, QUICK_PACK, PASTE_PACK, *SCENE_FILES.values(),
    )
    assets = [skill_zip, output / APP_PACK_NAME]
    for source in text_sources:
        asset = output / source.name
        asset.write_text(source.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        assets.append(asset)

    checksums = []
    for asset in sorted(assets):
        with asset.open("rb") as content:
            digest = file_digest(content, "sha256").hexdigest()
        checksums.append(f"{digest}  {asset.name}\n")
    (output / "SHA256SUMS").write_text("".join(checksums), encoding="ascii", newline="\n")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("Usage: python scripts/stage_release.py OUTPUT_DIRECTORY [SOURCE_COMMIT]")
    stage_release(Path(sys.argv[1]), *sys.argv[2:])
