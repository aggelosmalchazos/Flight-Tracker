"""The frontend's contract with the template and the API.

There is no bundler and no type checker here, so a mistyped element id fails
silently at runtime: getElementById returns null and the feature quietly does
nothing. These tests close that gap by checking the three places the frontend
and backend have to agree.
"""
import json
import os
import re

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(REPO, "templates", "index.html")
JS_DIR = os.path.join(REPO, "static", "js")
CSS = os.path.join(REPO, "static", "css", "app.css")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


@pytest.fixture(scope="module")
def html():
    return read(TEMPLATE)


@pytest.fixture(scope="module")
def js_sources():
    return {name: read(os.path.join(JS_DIR, name))
            for name in sorted(os.listdir(JS_DIR)) if name.endswith(".js")}


@pytest.fixture(scope="module")
def template_ids(html):
    return set(re.findall(r'\bid="([^"]+)"', html))


def test_every_referenced_element_id_exists(js_sources, template_ids):
    """getElementById('typo') returns null and fails silently."""
    # Ids the JS creates at runtime rather than reading from the template.
    runtime_ids = set()
    missing = {}
    for name, source in js_sources.items():
        for element_id in re.findall(r"getElementById\(\s*'([^']+)'\s*\)", source):
            if element_id not in template_ids and element_id not in runtime_ids:
                missing.setdefault(name, set()).add(element_id)
    assert not missing, f"ids referenced but not in the template: {missing}"


def test_every_referenced_css_id_selector_exists(js_sources, template_ids):
    for name, source in js_sources.items():
        for selector in re.findall(r"querySelector(?:All)?\(\s*'#([A-Za-z0-9_-]+)'", source):
            assert selector in template_ids, f"{name} queries #{selector}, not in template"


def test_canvas_ids_match_the_charts_module(js_sources, template_ids):
    """Each chart needs its canvas, and each canvas needs a chart."""
    charts = js_sources["charts.js"]
    referenced = set(re.findall(r"'(chart-[a-z-]+)'", charts))
    in_template = {i for i in template_ids if i.startswith("chart-")}
    assert referenced == in_template, (
        f"only in charts.js: {referenced - in_template}; "
        f"only in template: {in_template - referenced}")


def test_every_chart_canvas_has_a_caption_and_table_slot(html):
    """renderTable and the caption writer both look for these siblings."""
    blocks = re.findall(r'<div class="chart-wrapper">(.*?)</div>\s*(?=<div|<h2|</div>)',
                        html, re.S)
    assert len(blocks) >= 13
    for block in blocks:
        assert "<canvas" in block
        assert 'class="chart-caption"' in block
        assert 'class="table-view"' in block


def test_form_field_ids_match_the_form_module(js_sources, template_ids):
    """Every field the form reads must exist, or its value is silently lost."""
    fields = re.search(r"const FIELDS = \[(.*?)\];", js_sources["form.js"], re.S).group(1)
    for field in re.findall(r"'([a-z_]+)'", fields):
        assert field in template_ids, f"form.js reads '{field}' but it is not in the template"


def test_settings_controls_exist(js_sources, template_ids):
    controls = re.search(r"const CONTROLS = \{(.*?)\};",
                         js_sources["settings.js"], re.S).group(1)
    for element_id in re.findall(r"'([a-z-]+)'", controls):
        assert element_id in template_ids, f"settings.js uses #{element_id}"


def test_every_input_has_a_label(html):
    """A label with no `for` does not focus its field when clicked."""
    inputs = re.findall(r'<(?:input|select|textarea)\b[^>]*>', html)
    labelled = set(re.findall(r'<label[^>]*\bfor="([^"]+)"', html))
    unlabelled = []
    for tag in inputs:
        if re.search(r'type="(hidden|file|checkbox)"', tag):
            continue        # checkboxes are labelled in the switch-row markup
        if 'aria-label' in tag:
            continue
        match = re.search(r'\bid="([^"]+)"', tag)
        if not match:
            continue
        if match.group(1) not in labelled:
            unlabelled.append(match.group(1))
    assert not unlabelled, f"inputs with no associated label: {unlabelled}"


def test_checkbox_inputs_are_labelled(html):
    for tag in re.findall(r'<input\b[^>]*type="checkbox"[^>]*>', html):
        element_id = re.search(r'\bid="([^"]+)"', tag).group(1)
        assert f'for="{element_id}"' in html


def test_tabs_follow_the_aria_pattern(html):
    tabs = re.findall(r'<button[^>]*role="tab"[^>]*>', html)
    assert len(tabs) == 3
    for tab in tabs:
        assert "aria-selected" in tab
        assert "aria-controls" in tab
        assert "data-tab" in tab
    panels = re.findall(r'role="tabpanel"', html)
    assert len(panels) == 3


def test_toast_container_is_a_live_region(html):
    """Without this a screen reader never hears an error message."""
    assert re.search(r'id="toast-container"[^>]*aria-live="polite"', html)


def test_no_inline_event_handlers(html):
    """The old template wired everything with inline onclick attributes."""
    assert not re.search(r'\son(click|change|input|submit)=', html)


def test_vendored_assets_are_referenced_locally(html):
    """The offline claim depends on nothing being pulled from a CDN."""
    for url in re.findall(r'(?:src|href)="([^"]+)"', html):
        assert not url.startswith(("http://", "https://", "//")), \
            f"{url} is remote; the app must run offline"
    assert "/static/vendor/globe.gl.min.js" in html
    assert "/static/vendor/chart.umd.min.js" in html


def test_no_remote_urls_in_the_javascript(js_sources):
    for name, source in js_sources.items():
        for url in re.findall(r"""['"](https?:)?//[^'"]+['"]""", source):
            raise AssertionError(f"{name} references a remote URL: {url}")


def test_vendored_files_are_present_and_look_right():
    vendor = os.path.join(REPO, "static", "vendor")
    globe = os.path.join(vendor, "globe.gl.min.js")
    chart = os.path.join(vendor, "chart.umd.min.js")
    assert os.path.getsize(globe) > 500_000
    assert os.path.getsize(chart) > 100_000
    assert "globe.gl" in read(globe)[:200]
    assert "Chart.js" in read(chart)[:200]

    textures = os.path.join(vendor, "textures")
    for name in ("earth-blue-marble.jpg", "earth-night.jpg", "earth-day.jpg",
                 "earth-dark.jpg", "earth-topology.png", "night-sky.png"):
        path = os.path.join(textures, name)
        assert os.path.exists(path), f"missing texture {name}"
        # A CDN 404 page is a few dozen bytes of text; a real texture is not.
        assert os.path.getsize(path) > 50_000, f"{name} looks like an error page"
        with open(path, "rb") as handle:
            magic = handle.read(4)
        assert magic[:3] == b"\xff\xd8\xff" or magic[:4] == b"\x89PNG", \
            f"{name} is not a JPEG or PNG"


def test_globe_textures_match_the_template_options(js_sources, html):
    """Each texture offered in the UI must exist in the TEXTURES map."""
    declared = set(re.findall(r"^\s{4}'?([a-z-]+)'?: \{$",
                              js_sources["globe.js"], re.M))
    options = set(re.findall(r'<option value="(blue-marble|night|topology|dark)"', html))
    assert options <= declared, f"template offers textures globe.js lacks: {options - declared}"


def test_css_tokens_used_by_the_javascript_are_defined(js_sources):
    css = read(CSS)
    defined = set(re.findall(r"(--[a-z0-9-]+):", css))
    for name, source in js_sources.items():
        for token in re.findall(r"var\((--[a-z0-9-]+)\)", source):
            assert token in defined, f"{name} uses {token}, not defined in app.css"


def test_palette_matches_the_validated_values(js_sources):
    """These exact hexes were run through the data-viz palette validator."""
    palette = js_sources["palette.js"]
    expected = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300"]
    found = re.search(r"export const SERIES = \[(.*?)\];", palette, re.S).group(1)
    assert re.findall(r"'(#[0-9a-f]{6})'", found) == expected


def test_example_history_file_is_valid_and_importable(db):
    """The documented example must actually load."""
    from flight_tracker.importer import run
    with open(os.path.join(REPO, "flight_history.example.json"), encoding="utf-8") as handle:
        payload = json.load(handle)
    _, report = run(payload, [], db)
    assert report["added"] == len(payload)
    assert report["failed"] == 0
