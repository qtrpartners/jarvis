"""Closed scalar parameters keep validation and widget work strictly bounded."""

import json
import math
import re

from jsonschema import Draft202012Validator


def schema(value, *, maximum=16):
    Draft202012Validator.check_schema(value)
    if (
        not isinstance(value, dict)
        or set(value) - {"type", "properties", "required", "additionalProperties"}
        or value.get("type") != "object"
        or value.get("additionalProperties") is not False
    ):
        raise ValueError("dashboard parameters require a closed object")
    properties = value.get("properties", {})
    required = value.get("required", [])
    if (
        not isinstance(properties, dict)
        or len(properties) > maximum
        or any(not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", key) for key in properties)
        or len(required) != len(set(required))
        or not set(required) <= set(properties)
    ):
        raise ValueError("dashboard parameter names or count exceed the approved envelope")
    for item in properties.values():
        if not isinstance(item, dict):
            raise ValueError("dashboard parameters must be bounded scalars")
        kind = item.get("type")
        allowed = {"type", "enum"}
        if kind in {"number", "integer"}:
            allowed |= {"minimum", "maximum"}
            low, high = item.get("minimum"), item.get("maximum")
            if not isinstance(low, (int, float)) or not isinstance(high, (int, float)):
                raise ValueError("dashboard numeric parameters require finite bounds")
            if (
                isinstance(low, bool)
                or isinstance(high, bool)
                or not math.isfinite(low)
                or not math.isfinite(high)
                or low > high
                or max(abs(low), abs(high)) > 1e15
            ):
                raise ValueError("dashboard numeric parameters require finite bounds")
        elif kind == "string":
            allowed |= {"maxLength", "minLength"}
            if type(item.get("maxLength")) is not int or not 1 <= item["maxLength"] <= 256:
                raise ValueError("dashboard strings require a bounded length")
        elif kind != "boolean":
            raise ValueError("dashboard parameters must be bounded scalars")
        if set(item) - allowed:
            raise ValueError("dashboard parameter schema contains unsupported rules")
        if "enum" in item:
            choices = item["enum"]
            if not isinstance(choices, list) or not 1 <= len(choices) <= 64:
                raise ValueError("dashboard enum exceeds its bounded size")
            single = Draft202012Validator({k: v for k, v in item.items() if k != "enum"})
            for choice in choices:
                single.validate(choice)
    return value


def validate(value, definition, *, byte_limit=32768):
    if not isinstance(value, dict):
        raise ValueError("dashboard parameters must be an object")
    raw = json.dumps(value, allow_nan=False, separators=(",", ":")).encode()
    if len(raw) > byte_limit:
        raise ValueError("dashboard parameter payload exceeds its byte ceiling")
    Draft202012Validator(schema(definition)).validate(value)
    return value
