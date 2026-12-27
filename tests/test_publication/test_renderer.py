"""Real HTML/PDF rendering, immutable provenance and source closure."""

import base64
import hashlib
import io
import json
from datetime import UTC, date, datetime, timedelta

import pytest
from pypdf import PdfReader

from ctl.research.scaffold import initialize
from jobs.common.data_access.contracts import canonical_json
from jobs.common.research.api import prepare
from jobs.common.research.fixture import seed
from jobs.common.research.models import OutputReference, RunManifest
from jobs.common.research.project import source_contract
from jobs.common.research.publication_models import ReportDraft, ReportSpec, ReviewProvenance
from jobs.common.research.report_renderer import render, renderer_identity, verify_bundle
from jobs.common.research.reports import restore_source
from jobs.common.research.runner import evaluate, runtime_identity


@pytest.fixture
def draft(tmp_path, monkeypatch):
    project = tmp_path / "project"
    initialize(project, "alpha", "alice")
    for key, value in seed(tmp_path / "fixture", "alpha", "alice").items():
        monkeypatch.setenv(key, value)
    request = prepare(project, date(2026, 12, 20), image_digest="sha256:" + "a" * 64, seed=17)
    build = source_contract(project)
    result = evaluate(request, project, build)
    runtime, runtime_hash = runtime_identity()
    raw = canonical_json({"metrics": result})
    now = datetime.now(UTC)
    manifest = RunManifest(
        request=request,
        code=build,
        started_at=now,
        completed_at=now,
        runtime=runtime,
        runtime_hash=runtime_hash,
        inputs=request.inputs,
        metrics=result,
        outputs=(
            OutputReference(
                uri="/synthetic/result.json", sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw)
            ),
        ),
    )
    spec = ReportSpec.model_validate(json.loads((project / "report.json").read_text()))
    source = {
        name: base64.b64encode((project / name).read_bytes()).decode()
        for name in build.source_files
    }
    return ReportDraft(
        manifest=manifest,
        spec=spec,
        source=source,
        renderer=renderer_identity(),
        author="alice",
        author_login="alice_login",
    )


def review(draft):
    return ReviewProvenance(
        review_id="b" * 32,
        draft_sha256=hashlib.sha256(canonical_json(draft.model_dump(mode="json"))).hexdigest(),
        reviewer="reviewer",
        reviewer_login="reviewer_login",
        reviewed_at=draft.manifest.completed_at + timedelta(seconds=1),
    )


def test_real_pdf_and_html_have_values_and_required_provenance(draft):
    bundle = render(draft, review(draft))
    _, _, files = verify_bundle(bundle)
    pdf = PdfReader(io.BytesIO(files["report.pdf"]))
    text = "\n".join(page.extract_text() for page in pdf.pages)
    html = files["report.html"].decode()
    for value in [
        "Research results",
        "11.5000",
        "alice",
        "reviewer",
        draft.manifest.request.run_id,
        draft.manifest.request.code_commit,
        draft.manifest.request.dependency_lock_hash,
        "synthetic_v1",
        "Required provenance",
    ]:
        assert value in html and value in text
    assert len(pdf.pages) >= 1
    assert "Content-Security-Policy" in html
    assert bundle == render(draft, review(draft))


def test_custom_content_order_charts_and_escaping_require_new_review(draft):
    spec = ReportSpec.model_validate(
        {
            "title": "Custom report <script>alert(1)</script>",
            "page_size": "Letter",
            "accent": "#345678",
            "sections": [
                {
                    "id": "chart",
                    "title": "Selected results",
                    "kind": "bar_chart",
                    "metrics": [{"key": "instrument_count", "label": "Instruments", "decimals": 0}],
                },
                {
                    "id": "notes",
                    "title": "Notes",
                    "kind": "text",
                    "text": "<img src='https://invalid.example/track'>",
                },
            ],
        }
    )
    altered = draft.model_copy(update={"spec": spec})
    with pytest.raises(ValueError, match="exact report draft"):
        render(altered, review(draft))
    bundle = render(altered, review(altered))
    _, _, files = verify_bundle(bundle)
    text = files["report.html"].decode()
    assert "<script>" not in text and "<img " not in text
    assert "&lt;script&gt;" in text and "&lt;img" in text
    assert "<svg" in text and text.index("Selected results") < text.index("Notes")
    assert "Required provenance" in text
    assert PdfReader(io.BytesIO(files["report.pdf"])).pages


def test_workspace_source_restore_recomputes_original_values_and_identical_pdf(draft, tmp_path):
    target = tmp_path / "recovered"
    restore_source(draft, target)
    result = evaluate(draft.manifest.request, target, draft.manifest.code, cache_mode="bypass")
    assert result == draft.manifest.metrics
    first = render(draft, review(draft))
    restored = ReportDraft.model_validate(json.loads(canonical_json(draft.model_dump(mode="json"))))
    assert render(restored, review(draft)) == first
    with pytest.raises(Exception, match="empty destination"):
        restore_source(draft, target)


def test_tampered_pdf_or_provenance_and_unrelated_reviewer_are_rejected(draft):
    bundle = render(draft, review(draft))
    bundle["pdf"] = base64.b64encode(b"tampered").decode()
    with pytest.raises(ValueError, match="artifact identity"):
        verify_bundle(bundle)
    changed = render(draft, review(draft))
    changed["draft"]["spec"]["title"] = "not reviewed"
    with pytest.raises(ValueError, match="changed after review"):
        verify_bundle(changed)
    with pytest.raises(ValueError, match="independent"):
        render(draft, review(draft).model_copy(update={"reviewer": "alice"}))


def test_source_tampering_missing_metric_and_unsupported_pdf_text_fail(draft, tmp_path):
    changed = draft.model_copy(deep=True)
    name = next(iter(changed.source))
    changed.source[name] = base64.b64encode(b"corrupt source").decode()
    with pytest.raises(Exception, match="source identity"):
        restore_source(changed, tmp_path / "bad-source")
    raw = draft.model_dump(mode="json")
    raw["spec"]["sections"][1]["metrics"][0]["key"] = "absent"
    with pytest.raises(ValueError, match="missing run metric"):
        ReportDraft.model_validate(raw)
    unsupported = draft.model_copy(
        update={"spec": draft.spec.model_copy(update={"title": "Unsupported \x00"})}
    )
    with pytest.raises(ValueError, match="unsupported"):
        render(unsupported, review(unsupported))


def test_maximum_chart_selection_paginates_without_losing_metrics(draft):
    values = {f"metric_{i:02d}": float(i - 15) for i in range(30)}
    selected = ReportSpec.model_validate(
        {
            "title": "Thirty selected metrics",
            "sections": [
                {
                    "id": "chart",
                    "title": "Complete chart",
                    "kind": "bar_chart",
                    "metrics": [{"key": key, "label": key} for key in values],
                }
            ],
        }
    )
    configured = draft.model_copy(
        update={
            "manifest": draft.manifest.model_copy(update={"metrics": values}),
            "spec": selected,
        }
    )
    _, _, files = verify_bundle(render(configured, review(configured)))
    pdf = PdfReader(io.BytesIO(files["report.pdf"]))
    text = "\n".join(page.extract_text() for page in pdf.pages)
    assert len(pdf.pages) >= 3 and all(key in text for key in values)


@pytest.mark.parametrize("name", ["C:/escape.py", "folder/file.py:stream", "folder/CON"])
def test_retained_windows_drive_stream_and_device_paths_are_denied_before_write(
    draft, tmp_path, name
):
    from jobs.common.research.models import ResearchError

    malicious = draft.model_copy(update={"source": {name: "eA=="}})
    destination = tmp_path / "restore"
    with pytest.raises(ResearchError, match="unsafe retained source path"):
        restore_source(malicious, destination)
    assert not destination.exists()
