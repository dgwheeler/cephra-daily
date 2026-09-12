"""Tests for the site-wide archive of concluded companies.

The archive is driven entirely off the HTML already built into this repo —
no MongoDB — so that companies whose source editions live on another box
(or were never on this one) still appear.
"""

import pytest

import build


EDITION_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
    <title>THE {upper} SIGNAL</title>
    <meta property="og:title" content="THE {upper} SIGNAL">
    <meta property="og:description" content="{name} — Autonomous AI Execution Log — {date}">
</head>
<body></body>
</html>"""


def make_company(root, slug, name, dates):
    """Write a company dir the way build.py's live path would leave it."""
    co_dir = root / slug
    co_dir.mkdir()
    for d in dates:
        (co_dir / f"{d}.html").write_text(
            EDITION_TEMPLATE.format(upper=name.upper(), name=name, date=d),
            encoding="utf-8",
        )
    # Every built company also gets these two — neither is an edition.
    (co_dir / "index.html").write_text("<html></html>", encoding="utf-8")
    (co_dir / "archive.html").write_text("<html></html>", encoding="utf-8")
    return co_dir


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "OUTPUT_DIR", tmp_path)
    return tmp_path


class TestScanBuiltCompanies:
    def test_finds_company_with_editions(self, site):
        make_company(site, "trove", "Trove", ["2026-05-05", "2026-05-07"])

        found = build.scan_built_companies()

        assert [c["slug"] for c in found] == ["trove"]

    def test_extracts_display_name_from_og_description(self, site):
        make_company(site, "tidalbridge-imports", "TidalBridge Imports", ["2026-04-03"])

        (found,) = build.scan_built_companies()

        assert found["name"] == "TidalBridge Imports"

    def test_reports_edition_count_and_date_range(self, site):
        make_company(site, "trove", "Trove", ["2026-05-05", "2026-05-06", "2026-05-07"])

        (found,) = build.scan_built_companies()

        assert found["count"] == 3
        assert found["first_date"] == "2026-05-05"
        assert found["last_date"] == "2026-05-07"

    def test_index_and_archive_pages_are_not_editions(self, site):
        make_company(site, "trove", "Trove", ["2026-05-05"])

        (found,) = build.scan_built_companies()

        assert found["count"] == 1

    def test_falls_back_to_slug_when_og_description_missing(self, site):
        co_dir = site / "chain-pulse"
        co_dir.mkdir()
        (co_dir / "2026-04-04.html").write_text("<html><head></head></html>", encoding="utf-8")

        (found,) = build.scan_built_companies()

        assert found["name"] == "Chain Pulse"

    def test_ignores_directories_without_editions(self, site):
        (site / "__pycache__").mkdir()
        (site / "__pycache__" / "build.cpython-313.pyc").write_bytes(b"")
        make_company(site, "trove", "Trove", ["2026-05-07"])

        found = build.scan_built_companies()

        assert [c["slug"] for c in found] == ["trove"]

    def test_sorts_most_recently_active_first(self, site):
        make_company(site, "chain-pulse", "Chain Pulse", ["2026-04-04", "2026-04-23"])
        make_company(site, "papersprout", "PaperSprout", ["2026-07-16", "2026-07-31"])
        make_company(site, "trove", "Trove", ["2026-05-05", "2026-05-07"])

        found = build.scan_built_companies()

        assert [c["slug"] for c in found] == ["papersprout", "trove", "chain-pulse"]

    def test_name_containing_an_em_dash_is_kept_whole(self, site):
        make_company(site, "acme-co", "Acme — Holdings", ["2026-04-01"])

        (found,) = build.scan_built_companies()

        assert found["name"] == "Acme — Holdings"


class TestRenderSiteArchive:
    def test_lists_each_company_with_counts_and_link(self, site):
        make_company(site, "trove", "Trove", ["2026-05-05", "2026-05-07"])

        html = build.render_site_archive(build.scan_built_companies())

        assert "Trove" in html
        assert "2 editions" in html
        assert 'href="/trove/archive.html"' in html

    def test_shows_the_date_range(self, site):
        make_company(site, "trove", "Trove", ["2026-05-05", "2026-05-07"])

        html = build.render_site_archive(build.scan_built_companies())

        assert "2026-05-05" in html and "2026-05-07" in html

    def test_single_edition_is_not_pluralised(self, site):
        make_company(site, "cephra-signal-advisory", "Cephra Signal Advisory", ["2026-04-03"])

        html = build.render_site_archive(build.scan_built_companies())

        assert "1 edition" in html
        assert "1 editions" not in html

    def test_renders_a_page_when_nothing_is_archived(self, site):
        html = build.render_site_archive([])

        assert html.startswith("<!DOCTYPE html>")
        assert "No concluded companies yet" in html


class TestBuildWiring:
    def test_archive_excludes_companies_that_are_still_live(self, site, monkeypatch):
        make_company(site, "trove", "Trove", ["2026-05-07"])
        make_company(site, "papersprout", "PaperSprout", ["2026-07-31"])
        monkeypatch.setattr(
            build, "get_active_companies",
            lambda: [{"id": "x", "slug": "papersprout", "name": "PaperSprout", "worker_names": []}],
        )
        # Keeps the live path off the real filesystem and MongoDB.
        monkeypatch.setattr(build, "get_editions", lambda *a, **k: [])

        build.build()

        archive_html = (site / "archive.html").read_text(encoding="utf-8")
        assert 'href="/trove/archive.html"' in archive_html
        assert 'href="/papersprout/archive.html"' not in archive_html

    def test_landing_page_links_to_the_archive(self, site, monkeypatch):
        monkeypatch.setattr(build, "get_active_companies", lambda: [])
        monkeypatch.setattr(build, "get_editions", lambda *a, **k: [])

        build.build()

        assert 'href="/archive.html"' in (site / "index.html").read_text(encoding="utf-8")
