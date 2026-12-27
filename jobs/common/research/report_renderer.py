"""Escaped HTML and invariant PDF from typed content; no external resource fetch."""

from __future__ import annotations

import base64
import hashlib
import html
import io
from pathlib import Path
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from jobs.common.data_access.contracts import canonical_json
from jobs.common.research.publication_models import (
    RendererIdentity,
    ReportBundle,
    ReportDraft,
    ReviewProvenance,
)

FONT = Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"


def renderer_identity() -> RendererIdentity:
    from jobs.common.research.runner import runtime_identity

    runtime, runtime_hash = runtime_identity()
    return RendererIdentity(
        reportlab_version=reportlab.Version,
        font_sha256=hashlib.sha256(FONT.read_bytes()).hexdigest(),
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        runtime_hash=runtime_hash,
        runtime=runtime,
    )


def _font(text: str) -> None:
    if "JarvisVera" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("JarvisVera", str(FONT)))
    supported = pdfmetrics.getFont("JarvisVera").face.charToGlyph
    if any(
        (ord(c) < 32 and c not in "\n\r\t") or (ord(c) not in supported and c not in "\n\r\t")
        for c in text
    ):
        raise ValueError("report text contains characters unsupported by the pinned PDF font")


class Bars(Flowable):
    def __init__(self, values: list[tuple[str, float]], accent: str, maximum: float | None = None):
        Flowable.__init__(self)
        self.values, self.accent = values, accent
        self.width, self.height = 460, 26 * len(values) + 12
        self.maximum = maximum or max((abs(v) for _, v in values), default=1) or 1

    def split(self, availWidth, availHeight):
        count = min(len(self.values), max(0, int((availHeight - 12) // 26)))
        if not count or count == len(self.values):
            return []
        return [
            Bars(self.values[:count], self.accent, self.maximum),
            Bars(self.values[count:], self.accent, self.maximum),
        ]

    def draw(self):
        maximum = self.maximum
        for index, (label, value) in enumerate(self.values):
            y = self.height - 26 * (index + 1)
            self.canv.setFont("JarvisVera", 8)
            self.canv.setFillColor(colors.black)
            self.canv.drawString(0, y + 3, label[:50])
            self.canv.setFillColor(colors.HexColor(self.accent))
            self.canv.rect(
                220 if value >= 0 else 220 - abs(value / maximum) * 150,
                y,
                abs(value / maximum) * 150,
                12,
                stroke=0,
                fill=1,
            )


def render(draft: ReportDraft, review: ReviewProvenance) -> dict:
    if (
        hashlib.sha256(canonical_json(draft.model_dump(mode="json"))).hexdigest()
        != review.draft_sha256
    ):
        raise ValueError("review does not identify this exact report draft")
    if renderer_identity() != draft.renderer:
        raise ValueError("report renderer differs from the retained renderer identity")
    if review.reviewed_at < draft.manifest.completed_at:
        raise ValueError("report review precedes the completed research run")
    if (
        draft.author in {review.reviewer, review.reviewer_login}
        or draft.author_login == review.reviewer_login
    ):
        raise ValueError("independent report reviewer required")
    request = draft.manifest.request
    provenance = [
        ("Author", draft.author),
        ("Author login", draft.author_login),
        ("Reviewer", review.reviewer),
        ("Reviewer login", review.reviewer_login),
        ("Reviewed at (UTC)", review.reviewed_at.isoformat()),
        ("Review", review.review_id),
        ("Reviewed content SHA-256", review.draft_sha256),
        ("Project / environment", request.project + " / " + request.environment),
        ("Run", request.run_id),
        ("Run started", draft.manifest.started_at.isoformat()),
        ("Run completed", draft.manifest.completed_at.isoformat()),
        ("Code commit", request.code_commit),
        ("Code tree SHA-256", request.code_tree_hash),
        ("Dependency lock SHA-256", request.dependency_lock_hash),
        ("Image", request.image_reference),
        ("Runtime SHA-256", draft.manifest.runtime_hash),
        ("Renderer", draft.renderer.format + " / reportlab " + draft.renderer.reportlab_version),
        ("Renderer font SHA-256", draft.renderer.font_sha256),
        ("Renderer source SHA-256", draft.renderer.source_sha256),
        ("Renderer runtime SHA-256", draft.renderer.runtime_hash),
        ("Parameters", canonical_json(request.parameters).decode()),
        ("Seed", str(request.seed)),
        ("Knowledge mode / cutoff", request.mode + " / " + request.known_at.isoformat()),
    ]
    for pin in draft.manifest.inputs:
        provenance.extend(
            [
                ("Input role / dataset", pin.role + " / " + pin.dataset),
                ("Partition / known at", str(pin.partition) + " / " + pin.known_at.isoformat()),
                ("Snapshot / revision", pin.snapshot_id + " / " + pin.source_revision),
                ("Snapshot SHA-256", pin.checksum),
                ("Contract SHA-256", pin.contract_hash),
                ("Mapping SHA-256", pin.mapping_hash),
            ]
        )
    _font(draft.spec.title + draft.spec.subtitle + "".join(k + v for k, v in provenance))
    style = ParagraphStyle(
        "report", fontName="JarvisVera", fontSize=9, leading=13, spaceAfter=8, splitLongWords=True
    )
    heading = ParagraphStyle("heading", parent=style, fontSize=14, leading=19, spaceBefore=16)
    title_style = ParagraphStyle("title", parent=heading, fontSize=20, leading=27)
    small = ParagraphStyle("provenance", parent=style, fontSize=7, leading=10)

    def paragraph(text: str, selected=style):
        _font(text)
        return Paragraph(escape(text).replace("\n", "<br/>"), selected)

    story: list = [paragraph(draft.spec.title, title_style)]
    html_parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" content="'
        "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'\">",
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>" + html.escape(draft.spec.title) + "</title><style>",
        "body{max-width:1000px;margin:3rem auto;padding:0 1.5rem;"
        "font:16px/1.55 system-ui;color:#18212b}",
        "h1,h2{color:"
        + draft.spec.accent
        + "}table{border-collapse:collapse;width:100%;margin:1rem 0}",
        "th,td{text-align:left;vertical-align:top;border-bottom:1px solid #dce3e8;"
        "padding:.55rem;overflow-wrap:anywhere}",
        "p{white-space:pre-wrap}svg{max-width:100%;height:auto}.provenance{font-size:.8rem}",
        "</style></head><body><main><h1>" + html.escape(draft.spec.title) + "</h1>",
    ]
    if draft.spec.subtitle:
        story.append(paragraph(draft.spec.subtitle))
        html_parts.append("<p>" + html.escape(draft.spec.subtitle) + "</p>")
    for section in draft.spec.sections:
        story.append(paragraph(section.title, heading))
        html_parts.append("<section><h2>" + html.escape(section.title) + "</h2>")
        if section.kind == "text":
            story.append(paragraph(section.text))
            html_parts.append("<p>" + html.escape(section.text) + "</p>")
        else:
            rows = [["Metric", "Value"]]
            for item in section.metrics:
                value = draft.manifest.metrics[item.key]
                rendered = f"{value:.{item.decimals}f}" + (" " + item.unit if item.unit else "")
                _font(item.label + rendered)
                rows.append([item.label, rendered])
            table = Table(
                [[paragraph(x) for x in r] for r in rows], colWidths=[285, 175], repeatRows=1
            )
            table.setStyle(
                TableStyle(
                    [
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#edf2f6")),
                        ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#dce3e8")),
                    ]
                )
            )
            story.extend([table, Spacer(1, 8)])
            html_parts.append("<table><thead><tr><th>Metric</th><th>Value</th></tr></thead><tbody>")
            html_parts.extend(
                "<tr><td>" + html.escape(r[0]) + "</td><td>" + html.escape(r[1]) + "</td></tr>"
                for r in rows[1:]
            )
            html_parts.append("</tbody></table>")
            if section.kind == "bar_chart":
                values = [(m.label, draft.manifest.metrics[m.key]) for m in section.metrics]
                story.append(Bars(values, draft.spec.accent))
                maximum = max((abs(v) for _, v in values), default=1) or 1
                html_parts.append(
                    f'<svg role="img" aria-label="{html.escape(section.title, quote=True)}" '
                    f'viewBox="0 0 650 {len(values) * 28 + 10}">'
                )
                for index, (label, value) in enumerate(values):
                    x = 400 if value >= 0 else 400 - abs(value / maximum) * 200
                    html_parts.append(
                        f'<text x="0" y="{index * 28 + 18}">{html.escape(label)}</text>'
                        f'<rect x="{x:.4f}" y="{index * 28 + 3}" '
                        f'width="{abs(value / maximum) * 200:.4f}" '
                        f'height="18" fill="{draft.spec.accent}"/>'
                    )
                html_parts.append("</svg>")
        html_parts.append("</section>")
    story.append(paragraph("Required provenance", heading))
    html_parts.append('<section class="provenance"><h2>Required provenance</h2><table>')
    for key, provenance_value in provenance:
        story.append(paragraph(key + ": " + provenance_value, small))
        html_parts.append(
            "<tr><th>"
            + html.escape(key)
            + "</th><td>"
            + html.escape(provenance_value)
            + "</td></tr>"
        )
    html_parts.append("</table></section></main></body></html>")
    html_bytes = "".join(html_parts).encode()
    target = io.BytesIO()

    class BoundedCanvas(Canvas):
        def showPage(self):
            if self.getPageNumber() > 200:
                raise ValueError("report exceeds the PDF page ceiling")
            super().showPage()

    def canvas(*args, **kwargs):
        kwargs.update(invariant=1, pageCompression=1)
        return BoundedCanvas(*args, **kwargs)

    document = SimpleDocTemplate(
        target,
        pagesize=A4 if draft.spec.page_size == "A4" else LETTER,
        title=draft.spec.title,
        author=draft.author,
        subject="Immutable reviewed research report",
        leftMargin=54,
        rightMargin=54,
        topMargin=54,
        bottomMargin=54,
    )
    document.build(story, canvasmaker=canvas)
    pdf_bytes = target.getvalue()
    if len(html_bytes) + len(pdf_bytes) > 8_000_000:
        raise ValueError("rendered report exceeds the byte ceiling")
    bundle = {
        "schema_version": 1,
        "draft": draft.model_dump(mode="json"),
        "publication": review.model_dump(mode="json"),
        "html": base64.b64encode(html_bytes).decode(),
        "pdf": base64.b64encode(pdf_bytes).decode(),
        "artifacts": {
            name: {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
            for name, raw in (("report.html", html_bytes), ("report.pdf", pdf_bytes))
        },
    }
    ReportBundle.model_validate(bundle)
    if len(canonical_json(bundle)) > 16_000_000:
        raise ValueError("report bundle exceeds its byte ceiling")
    return bundle


def verify_bundle(value: dict) -> tuple[ReportDraft, ReviewProvenance, dict[str, bytes]]:
    ReportBundle.model_validate(value)
    draft = ReportDraft.model_validate(value["draft"])
    review = ReviewProvenance.model_validate(value["publication"])
    if hashlib.sha256(canonical_json(value["draft"])).hexdigest() != review.draft_sha256:
        raise ValueError("report draft changed after review")
    files = {
        "report.html": base64.b64decode(value["html"], validate=True),
        "report.pdf": base64.b64decode(value["pdf"], validate=True),
    }
    for name, raw in files.items():
        if value["artifacts"][name] != {
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
        }:
            raise ValueError("report artifact identity mismatch")
    return draft, review, files
