"""Tests for the Cloudflare Pages deploy step.

Nothing here talks to Cloudflare: staging is checked on a temp directory and
the wrangler call is captured.
"""

import subprocess

import build


def make_repo(root):
    """A directory shaped like this repo: site files plus things that must stay private."""
    (root / "index.html").write_text("<html></html>")
    (root / "style.css").write_text("body{}")
    (root / "build.py").write_text("print('secret')")
    (root / "test_archive.py").write_text("")
    (root / "README.md").write_text("")
    co = root / "nichesignal"
    co.mkdir()
    (co / "2026-12-12.html").write_text("<html></html>")
    (co / "meme_1.PNG").write_bytes(b"png")
    for hidden in (".git", ".claude", ".wrangler", "__pycache__"):
        d = root / hidden
        d.mkdir()
        (d / "settings.local.json").write_text("{}")
        (d / "leak.html").write_text("<html></html>")


def staged_files(dest):
    return sorted(str(p.relative_to(dest)) for p in dest.rglob("*") if p.is_file())


def test_stage_site_copies_only_public_site_files(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    monkeypatch.setattr(build, "OUTPUT_DIR", repo)

    dest = build.stage_site(tmp_path / "site")

    assert staged_files(dest) == [
        "index.html",
        "nichesignal/2026-12-12.html",
        "nichesignal/meme_1.PNG",
        "style.css",
    ]


def test_deploy_runs_wrangler_on_the_staged_copy(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    monkeypatch.setattr(build, "OUTPUT_DIR", repo)
    calls = []

    def fake_run(cmd, **kwargs):
        from pathlib import Path
        calls.append((cmd, staged_files(Path(cmd[5]))))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert build.deploy_to_cloudflare() is True

    (cmd, uploaded), = calls
    assert cmd[1:5] == ["--yes", "wrangler", "pages", "deploy"]
    assert cmd[5] != str(repo)
    assert cmd[6:] == ["--project-name", "cephra-daily", "--branch", "main", "--commit-dirty=true"]
    assert "build.py" not in uploaded
    assert "index.html" in uploaded


def test_deploy_failure_is_reported_not_raised(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    monkeypatch.setattr(build, "OUTPUT_DIR", repo)

    def failing_run(cmd, **kwargs):
        raise subprocess.CalledProcessError(1, cmd)

    monkeypatch.setattr(subprocess, "run", failing_run)

    assert build.deploy_to_cloudflare() is False
