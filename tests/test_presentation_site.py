"""Statik sunum prova sitesi, tek kaynak uyumu ve GitHub Pages iş akışı testleri."""

from __future__ import annotations

import html
import importlib.util
import json
import re
from html.parser import HTMLParser
from pathlib import Path

from ui.presentation import PRESENTATION_SECTIONS

ROOT = Path(__file__).resolve().parents[1]
PRESENTATION_DIR = ROOT / "presentation"


def _load_builder():
    spec = importlib.util.spec_from_file_location(
        "build_presentation_site",
        ROOT / "scripts" / "build_presentation_site.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _LinkCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.refs: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if tag in {"a", "link"} and attr_map.get("href"):
            self.refs.append((tag, str(attr_map["href"])))
        if tag in {"script", "img"} and attr_map.get("src"):
            self.refs.append((tag, str(attr_map["src"])))


def test_generated_presentation_json_matches_canonical_sections(tmp_path: Path) -> None:
    builder = _load_builder()
    builder.generate_site(tmp_path, root=ROOT)

    committed = json.loads(
        (PRESENTATION_DIR / "data" / "presentation.json").read_text(encoding="utf-8")
    )
    rebuilt = json.loads(
        (tmp_path / "data" / "presentation.json").read_text(encoding="utf-8")
    )
    assert committed == rebuilt

    assert len(committed["sections"]) == len(PRESENTATION_SECTIONS) == 5
    for expected, actual in zip(
        PRESENTATION_SECTIONS, committed["sections"], strict=True
    ):
        assert actual["index"] == expected.index
        assert actual["key"] == expected.key
        assert actual["tab_label"] == expected.tab_label
        assert actual["full_title"] == expected.full_title
        assert actual["presenter"] == expected.presenter
        assert actual["data_badge"] == expected.data_badge
        assert actual["purpose"] == expected.purpose
        assert actual["user_action"] == expected.user_action
        assert actual["expected_result"] == expected.expected_result
        assert actual["speaker_cue"] == expected.speaker_cue


def test_all_presenter_pages_have_canonical_content_and_navigation() -> None:
    expected_pages = [
        "index.html",
        "full-flow.html",
        *[f"{sec.key}.html" for sec in PRESENTATION_SECTIONS],
    ]
    for name in expected_pages:
        assert (PRESENTATION_DIR / name).is_file(), f"Eksik sayfa: {name}"
    assert (PRESENTATION_DIR / ".nojekyll").is_file()
    assert (PRESENTATION_DIR / "styles.css").is_file()
    assert (PRESENTATION_DIR / "app.js").is_file()
    assert (PRESENTATION_DIR / "assets" / "favicon.svg").is_file()

    full_flow_html = (PRESENTATION_DIR / "full-flow.html").read_text(encoding="utf-8")
    for idx, sec in enumerate(PRESENTATION_SECTIONS):
        page_html = (PRESENTATION_DIR / f"{sec.key}.html").read_text(encoding="utf-8")
        unescaped = html.unescape(page_html)
        assert sec.presenter in unescaped
        assert sec.full_title in unescaped
        assert sec.data_badge in unescaped
        assert sec.purpose in unescaped
        assert sec.user_action in unescaped
        assert sec.expected_result in unescaped
        assert sec.speaker_cue in unescaped
        assert "STATİK PROVA REHBERİ" in unescaped
        assert "Şematik Diyagram · Ekran Görüntüsü Değildir" in unescaped
        assert f"Bölüm {sec.index} / 5" in unescaped

        expected_prev = (
            f"./{PRESENTATION_SECTIONS[idx - 1].key}.html"
            if idx > 0
            else "./index.html"
        )
        expected_next = (
            f"./{PRESENTATION_SECTIONS[idx + 1].key}.html"
            if idx + 1 < len(PRESENTATION_SECTIONS)
            else "./full-flow.html"
        )
        assert f'data-prev-href="{expected_prev}"' in page_html
        assert f'data-next-href="{expected_next}"' in page_html
        assert f'href="{expected_prev}"' in page_html
        assert f'href="{expected_next}"' in page_html

        assert sec.presenter in html.unescape(full_flow_html)
        assert sec.speaker_cue in html.unescape(full_flow_html)


def test_local_links_and_assets_are_valid_for_github_pages_subpath() -> None:
    html_files = sorted(PRESENTATION_DIR.glob("*.html"))
    assert len(html_files) == 7

    for html_file in html_files:
        parser = _LinkCollector()
        parser.feed(html_file.read_text(encoding="utf-8"))
        for _tag, ref in parser.refs:
            if ref.startswith(("https://", "http://", "mailto:", "#")):
                continue
            # Kök göreli (/...) yollar GitHub Pages proje yolunda kırılır.
            assert not ref.startswith("/"), (
                f"GitHub Pages uyumlu olmayan kök yol ({html_file.name}): {ref}"
            )
            target_rel = ref.split("#", 1)[0].split("?", 1)[0]
            target = (html_file.parent / target_rel).resolve()
            assert target.is_file(), f"Kırık yerel bağlantı ({html_file.name}): {ref}"


def test_static_site_has_no_live_api_requests() -> None:
    app_js = (PRESENTATION_DIR / "app.js").read_text(encoding="utf-8")
    forbidden_patterns = [
        r"\bfetch\s*\(",
        r"\bXMLHttpRequest\b",
        r"\bWebSocket\b",
        r"127\.0\.0\.1",
        r"localhost",
    ]
    for pattern in forbidden_patterns:
        assert not re.search(pattern, app_js), f"app.js içinde yasak desen: {pattern}"


def test_deploy_pages_workflow_is_minimal_and_valid() -> None:
    wf_text = (ROOT / ".github" / "workflows" / "deploy-pages.yml").read_text(
        encoding="utf-8"
    )
    assert "workflow_dispatch:" in wf_text
    assert "branches:" in wf_text
    assert "- main" in wf_text
    assert "contents: read" in wf_text
    assert "pages: write" in wf_text
    assert "id-token: write" in wf_text
    assert "actions/configure-pages@" in wf_text
    assert "actions/upload-pages-artifact@" in wf_text
    assert "actions/deploy-pages@" in wf_text
    assert "path: presentation" in wf_text
    assert "python scripts/build_presentation_site.py" in wf_text
    assert "secrets." not in wf_text
