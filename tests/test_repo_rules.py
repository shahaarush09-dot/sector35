"""Guards for the hard rules that apply to the repository itself."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout.splitlines()


def test_claude_md_under_120_lines():
    assert len((ROOT / "CLAUDE.md").read_text(encoding="utf-8").splitlines()) < 120


def test_env_example_has_no_values():
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    settings = [line for line in lines if line and not line.startswith("#")]
    assert settings
    assert [line for line in settings if not re.fullmatch(r"[A-Z0-9_]+=", line)] == []


def test_no_banned_summary_files():
    banned = re.compile(r"(_SUMMARY|_COMPLETE|_REPORT|_STATUS)\.md$", re.IGNORECASE)
    assert [f for f in tracked_files() if banned.search(f)] == []


def test_private_paths_are_ignored():
    paths = [".env", ".env.local", "private/x", "data/x", "prices.parquet"]
    out = subprocess.run(["git", "check-ignore", *paths], cwd=ROOT, capture_output=True, text=True)
    assert out.stdout.split() == paths


def test_workflow_actions_are_pinned_to_commits():
    loose = []
    for wf in (ROOT / ".github" / "workflows").glob("*.yml"):
        for ref in re.findall(r"uses:\s*(\S+)", wf.read_text(encoding="utf-8")):
            if not re.search(r"@[0-9a-f]{40}$", ref):
                loose.append(f"{wf.name}: {ref}")
    assert loose == []


def test_no_netlify_deploy_in_workflows():
    for wf in (ROOT / ".github" / "workflows").glob("*.yml"):
        assert "netlify" not in wf.read_text(encoding="utf-8").lower(), wf.name


def test_no_source_file_is_hidden_by_the_ignore_rules():
    """A rule like `data/` without a leading slash once hid site/src/data/ from Git."""
    out = subprocess.run(
        ["git", "status", "--ignored", "--porcelain", "site", "functions", "pipeline", "tests"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    hidden = [line[3:] for line in out.stdout.splitlines() if line.startswith("!!")]
    assert [path for path in hidden if "__pycache__" not in path] == []


def test_the_second_nightly_start_works_from_the_newest_files():
    """GitHub can release both starts at once. The default checkout would then miss the first run."""
    text = (ROOT / ".github/workflows/nightly-public.yml").read_text(encoding="utf-8")
    assert text.count("- cron:") == 2
    assert "cancel-in-progress: false" in text
    assert text.count("ref: ${{ github.ref_name }}") == text.count("uses: actions/checkout@")
    assert "--already-done" in text
