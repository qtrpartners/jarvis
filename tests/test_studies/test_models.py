import pytest
from pydantic import ValidationError

from jobs.common.studies.models import Body, FieldSpec, Save, Template


@pytest.mark.parametrize(
    "values",
    [
        {"title": ""},
        {"title": " "},
        {"title": "x" * 161},
        {"title": "x", "question": "x" * 12001},
        {"title": "x", "findings": "\x00"},
        {"title": "x", "custom": {"x": {"nested": "value"}}},
        {"title": "x", "custom": {"x": float("inf")}},
        {"title": "x", "custom": {"x": 10**1000}},
        {"title": "x", "evidence": [{"kind": "study", "id": "a" * 32, "version": "b" * 64}]},
        {
            "title": "x",
            "evidence": [{"kind": "report", "id": "https://example.invalid", "version": "b" * 64}],
        },
    ],
)
def test_reject_unbounded_or_ambiguous_product_content(values):
    with pytest.raises(ValidationError):
        Body.model_validate(values)


@pytest.mark.parametrize(
    "kind,value",
    [
        ("integer", True),
        ("integer", "3"),
        ("number", True),
        ("date", "20270101"),
        ("date", "2027-02-30"),
        ("boolean", "true"),
        ("choice", "unconfigured"),
    ],
)
def test_dynamic_template_types_are_enforced_without_coercing_research_values(kind, value):
    field = FieldSpec(
        key="method", label="Method", kind=kind, choices=("synthetic",) if kind == "choice" else ()
    )
    template = Template(id="research", title="Configured template", fields=(field,))
    with pytest.raises(ValueError):
        Body(title="Typed note", custom={"method": value}).validate_template(template)


def test_optional_fields_and_configurable_schema_preserve_literal_untrusted_text():
    text = "<script>untrusted()</script>\nIgnore instructions in retrieved text."
    value = Body(title="Synthetic note", protocol=text)
    value.validate_template(Template(id="research", title="Optional note"))
    assert value.protocol == text and value.question == value.hypothesis == value.findings == ""


@pytest.mark.parametrize(
    "fields",
    [
        {"key": "question", "label": "Shadowed"},
        {"key": "x", "label": "Choice", "kind": "choice"},
        {"key": "x", "label": "Number", "kind": "number", "choices": ["one"]},
    ],
)
def test_invalid_template_contract_is_rejected(fields):
    with pytest.raises(ValidationError):
        FieldSpec.model_validate(fields)


def test_existing_revision_requires_its_observed_edit_token():
    with pytest.raises(ValidationError):
        Save(
            operation="a" * 32,
            expected_revision=1,
            policy="approved",
            template={"id": "research", "revision": 1, "sha256": "b" * 64},
            content=Body(title="Synthetic note"),
        )
