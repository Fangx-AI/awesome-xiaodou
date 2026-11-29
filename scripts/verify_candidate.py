"""Verify a downloaded S0 candidate directory and its pinned source links."""
import argparse
import csv
import hashlib
import re
import subprocess
from pathlib import Path

from build_life_plans import (
    ENGLISH_SHORT_STARTER, GENERAL_SHORT_STARTER, PLAN_FILES, PLAN_PACK, PLAN_STARTER_FILES, SCENE_FILES, SCENE_SHORT_FILES,
)

REPOSITORY = "https://github.com/Fangx-AI/awesome-xiaodou"
STARTERS = ("xiaodou-start.txt", PLAN_PACK.name, *(f"life-plans/{path.stem}.txt" for path in PLAN_FILES))
SHORT_STARTER = "xiaodou-short-start.txt"
MODE_COMPARISON = "docs/field-tests/replan-comparison.md"
EXPECTED = {"xiaodou-skill.zip", "xiaodou-pilot-start.txt", "CANDIDATE.txt", "STARTERS.tsv", *STARTERS}
SCENE_STARTERS = tuple(f"life-plans/{path.name}" for path in SCENE_FILES.values())
SHORT_SCENE_STARTERS = tuple(f"life-plans/{path.name}" for path in SCENE_SHORT_FILES.values())
PLAN_STARTERS = tuple(f"life-plans/{path.name}" for path in PLAN_STARTER_FILES.values())


def verify_hashes(directory, expected_files):
    recorded = {}
    manifest = (directory / "SHA256SUMS").read_text(encoding="utf-8")
    for line in manifest.splitlines():
        match = re.fullmatch(r"([0-9a-f]{64}) [ *](.+)", line)
        if not match:
            raise ValueError("invalid checksum row")
        digest, name = match.groups()
        if name not in expected_files or name in recorded:
            raise ValueError(f"unexpected or duplicate checksum entry: {name}")
        recorded[name] = digest
    if recorded.keys() != expected_files:
        raise ValueError(f"missing checksum entries: {', '.join(sorted(expected_files - recorded.keys()))}")

    for name, digest in recorded.items():
        with (directory / name).open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != digest:
                raise ValueError(f"checksum mismatch: {name}")


def read_candidate(directory):
    fields = {}
    for line in (directory / "CANDIDATE.txt").read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition("=")
        if not separator or key in fields:
            raise ValueError("invalid or duplicate candidate metadata")
        fields[key] = value
    for key in ("candidate_commit", "public_readme_commit"):
        if not re.fullmatch(r"[0-9a-f]{40}", fields.get(key, "")):
            raise ValueError(f"missing or invalid pinned commit: {key}")
    return fields


def verify_checkout(directory, fields, statuses, checkout):
    def git(*args):
        result = subprocess.run(["git", *args], cwd=checkout, capture_output=True, check=False, timeout=20)
        if result.returncode:
            raise ValueError(f"cannot read Git source ({' '.join(args)}); check that the pinned commits are present")
        return result.stdout

    candidate = fields["candidate_commit"]
    public = fields["public_readme_commit"]
    public_files = set(git("ls-tree", "--full-tree", "-r", "-z", "--name-only", public,
                           "--", "README.md", "prompts/").split(b"\0"))
    if b"README.md" not in public_files:
        raise ValueError("the pinned public commit has no README.md")
    for path in ("README.md", "docs/field-tests/pilot-s0.md", "docs/field-tests/seven-day.md"):
        git("cat-file", "-e", f"{candidate}:{path}")
    if "mode_comparison" in fields:
        git("cat-file", "-e", f"{candidate}:{MODE_COMPARISON}")
    for name in (*statuses, "xiaodou-pilot-start.txt"):
        path = f"prompts/{name}"
        content = (directory / name).read_bytes()
        if git("show", f"{candidate}:{path}") != content:
            raise ValueError(f"candidate file differs from the pinned commit: {name}")
        if name not in statuses:
            continue
        status = "missing"
        if path.encode("utf-8") in public_files:
            status = "identical" if git("show", f"{public}:{path}") == content else "different"
        if statuses[name] != status:
            raise ValueError(f"public status differs from the pinned commit: {name} (expected {status})")


def verify(directory, expected_commit=None, repository=REPOSITORY, *, expected_public_readme_commit=None, checkout=None):
    fields = read_candidate(directory)
    starters = set(STARTERS)
    for field, files in (("short_starter", (SHORT_STARTER,)), ("general_short_starter", (GENERAL_SHORT_STARTER.name,)),
                         ("english_short_starter", (ENGLISH_SHORT_STARTER.name,)),
                         ("scene_starters", SCENE_STARTERS),
                         ("short_scene_starters", SHORT_SCENE_STARTERS),
                         ("plan_starters", PLAN_STARTERS)):
        if fields.get(field) not in (None, "true"):
            raise ValueError(f"invalid {field} metadata")
        if fields.get(field) == "true":
            starters.update(files)
    guide = fields.get("starter_guide")
    if guide is not None and (guide != "STARTERS.md" or fields.get("plan_starters") != "true"):
        raise ValueError("invalid starter guide metadata")
    guide_files = {guide} if guide else set()
    app_pack = fields.get("app_pack")
    if app_pack not in (None, "xiaodou-app-starters.zip"):
        raise ValueError("invalid app pack metadata")
    app_files = {app_pack} if app_pack else set()
    verify_hashes(directory, EXPECTED | starters | guide_files | app_files)
    candidate_commit = fields["candidate_commit"]
    if expected_commit is not None and candidate_commit != expected_commit:
        raise ValueError("candidate commit does not match the expected commit")
    if expected_public_readme_commit is not None and fields["public_readme_commit"] != expected_public_readme_commit:
        raise ValueError("public README commit does not match the expected commit")
    base = repository.rstrip("/") + "/blob/"
    candidate = base + candidate_commit
    public = base + fields["public_readme_commit"]
    links = {"readme": f"{candidate}/README.md", "public_readme": f"{public}/README.md",
             "pilot": f"{candidate}/docs/field-tests/pilot-s0.md",
             "seven_day": f"{candidate}/docs/field-tests/seven-day.md", "starter_versions": "STARTERS.tsv"}
    for key, expected in links.items():
        if fields.get(key) != expected:
            raise ValueError(f"missing or mismatched candidate metadata: {key}")
    public_home = f"{repository.rstrip('/')}/tree/{fields['public_readme_commit']}#readme"
    if "public_repository_readme" in fields and fields["public_repository_readme"] != public_home:
        raise ValueError("public_repository_readme must point to the pinned public README commit")
    if "mode_comparison" in fields and fields["mode_comparison"] != f"{candidate}/{MODE_COMPARISON}":
        raise ValueError("mode_comparison must point to the pinned candidate commit")

    statuses = {}
    with (directory / "STARTERS.tsv").open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file, delimiter="\t")
        if reader.fieldnames != ["file", "candidate_url", "public_url", "public_status"]:
            raise ValueError("invalid starter table header")
        for row in reader:
            name, status = row["file"], row["public_status"]
            if None in row or name not in starters or name in statuses or status not in ("identical", "different", "missing"):
                raise ValueError("invalid or duplicate starter table row")
            if row["candidate_url"] != f"{candidate}/prompts/{name}":
                raise ValueError(f"candidate starter link does not match: {name}")
            expected_public = "" if status == "missing" else f"{public}/prompts/{name}"
            if row["public_url"] != expected_public:
                raise ValueError(f"public starter link does not match: {name}")
            statuses[name] = status
    if statuses.keys() != starters:
        raise ValueError("starter table must contain every public starter")
    opener_matches = "true" if statuses[STARTERS[0]] == "identical" else "false"
    if fields.get("public_starter_matches_candidate") != opener_matches:
        raise ValueError("public starter status conflicts with the candidate metadata")
    if checkout is not None:
        verify_checkout(directory, fields, statuses, checkout)
    return candidate_commit, statuses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--commit", help="Expected full commit from the Actions run")
    parser.add_argument("--repository", default=REPOSITORY)
    parser.add_argument("--checkout", type=Path, help="Also compare starter bytes with the pinned commits in this Git checkout")
    args = parser.parse_args()
    try:
        commit, statuses = verify(args.directory, args.commit, args.repository, checkout=args.checkout)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        parser.exit(2, f"Candidate verification failed: {exc}\n")
    files = (args.directory / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    print(f"Verified {len(files)} checksummed files for {commit}.")
    if args.checkout is not None:
        print(f"Compared {len(statuses)} starter files and the pilot text with their pinned Git sources.")
    for name, status in statuses.items():
        print(f"{name}: {status}")


if __name__ == "__main__":
    main()
