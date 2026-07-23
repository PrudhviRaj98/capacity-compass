"""Contract drift between the API and the frontend's type definitions.

The TypeScript interfaces in ``frontend/src/api/types.ts`` are hand-written to
mirror the Pydantic response models. Hand-written means they can silently fall
out of step - a renamed field compiles fine on both sides and only fails in a
browser. This test parses both and compares them, so drift breaks CI instead.

It is deliberately structural rather than a full type-checker: it compares
field names per model, which is where the mistakes actually happen.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

TYPES_FILE = Path(__file__).resolve().parents[2] / "frontend" / "src" / "api" / "types.ts"

# Pydantic model -> TypeScript interface. Only models the frontend consumes.
MODEL_TO_INTERFACE = {
    "Meta": "Meta",
    "Overview": "Overview",
    "TrendPoint": "TrendPoint",
    "WindDownRow": "WindDownRow",
    "ExpiryBucket": "ExpiryBucket",
    "CountySummary": "CountySummary",
    "CountyDetail": "CountyDetail",
    "AgeGapRow": "AgeGapRow",
    "FlowRow": "FlowRow",
    "ProviderRow": "ProviderRow",
    "ProviderPage": "ProviderPage",
    "RecruitmentTarget": "RecruitmentTarget",
    "RecruitmentSummary": "RecruitmentSummary",
}

INTERFACE_PATTERN = re.compile(r"export interface (\w+)\s*\{(.*?)\n\}", re.DOTALL)
FIELD_PATTERN = re.compile(r"^\s{2}(\w+)\??:", re.MULTILINE)


@pytest.fixture(scope="module")
def typescript_interfaces() -> dict[str, set[str]]:
    source = TYPES_FILE.read_text(encoding="utf-8")
    return {
        name: set(FIELD_PATTERN.findall(body))
        for name, body in INTERFACE_PATTERN.findall(source)
    }


@pytest.fixture(scope="module")
def pydantic_models() -> dict[str, set[str]]:
    from app import schemas

    return {
        name: set(getattr(schemas, name).model_fields)
        for name in MODEL_TO_INTERFACE
        if hasattr(schemas, name)
    }


def test_the_types_file_exists():
    assert TYPES_FILE.exists(), f"expected frontend types at {TYPES_FILE}"


def test_every_mapped_model_is_declared_on_both_sides(pydantic_models, typescript_interfaces):
    assert set(pydantic_models) == set(MODEL_TO_INTERFACE)
    missing = [ts for ts in MODEL_TO_INTERFACE.values() if ts not in typescript_interfaces]
    assert not missing, f"TypeScript interfaces missing: {missing}"


@pytest.mark.parametrize(("model", "interface"), sorted(MODEL_TO_INTERFACE.items()))
def test_field_names_match(model, interface, pydantic_models, typescript_interfaces):
    api_fields = pydantic_models[model]
    ui_fields = typescript_interfaces[interface]

    only_in_api = api_fields - ui_fields
    only_in_ui = ui_fields - api_fields

    assert not only_in_api, f"{interface} is missing field(s) the API returns: {sorted(only_in_api)}"
    assert not only_in_ui, f"{interface} declares field(s) the API does not return: {sorted(only_in_ui)}"


def test_triage_tiers_agree(typescript_interfaces):
    """The tier strings are used as filter values, so a mismatch breaks filtering."""
    from app.schemas import TriageTier

    source = TYPES_FILE.read_text(encoding="utf-8")
    declared = set(re.findall(r"'(Act now|Reach out|Confirm renewal|Routine)'", source))
    assert declared == {tier.value for tier in TriageTier}
