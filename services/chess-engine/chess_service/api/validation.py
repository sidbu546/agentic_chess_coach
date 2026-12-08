"""Request validation against the contract (openapi.yaml), before any endpoint logic runs.

The spec file is the single source of truth: schemas are read from it at startup
rather than restated in code, so the service cannot drift from the contract.
"""
from __future__ import annotations

import pathlib
import re
from functools import lru_cache

import yaml
from jsonschema import Draft202012Validator, ValidationError, validators
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

_URI = "urn:think64:openapi"


def _ecma_pattern(validator, pattern, instance, schema):
    """JSON Schema patterns are ECMA-262 regular expressions, where `$` matches only
    at the very end. Python's `$` also matches before a trailing newline, which would
    let "e2e4\\n" through as a UCI move. Anchor the end properly, and keep `\\d` ASCII."""
    if not validator.is_type(instance, "string"):
        return
    source = pattern[:-1] + r"\Z" if pattern.endswith("$") and not pattern.endswith(r"\$") else pattern
    if not re.search(source, instance, re.ASCII):
        yield ValidationError(f"{instance!r} does not match {pattern!r}")


def _shorten(message: str, limit: int = 400) -> str:
    """Cap a message by cutting out its middle. jsonschema puts the offending value first
    and the reason last ("[...] is too long"), so the end must survive."""
    if len(message) <= limit:
        return message
    keep = (limit - 5) // 2
    return f"{message[:keep]} ... {message[-keep:]}"


_Validator = validators.extend(Draft202012Validator, {"pattern": _ecma_pattern})


class Contract:
    """The loaded contract: validates JSON values against its named schemas."""

    def __init__(self, path: pathlib.Path):
        self.path = pathlib.Path(path)
        self.spec = yaml.safe_load(self.path.read_text())
        self.version: str = self.spec["info"]["version"]
        self._registry = Registry().with_resource(
            _URI, Resource.from_contents(self.spec, default_specification=DRAFT202012))
        self._validator = lru_cache(maxsize=None)(self._build)

    def _build(self, name: str):
        if name not in self.spec["components"]["schemas"]:
            raise KeyError(f"No schema named {name} in {self.path}")
        return _Validator({"$ref": f"{_URI}#/components/schemas/{name}"}, registry=self._registry)

    def errors(self, name: str, instance) -> list[str]:
        """Human-readable violations of schema `name`, ordered by where they are. Empty when valid."""
        def location(error: ValidationError) -> list:
            # Array indexes sort numerically and before object keys; never compares int with str.
            return [(0, part, "") if isinstance(part, int) else (1, 0, part) for part in error.absolute_path]

        found = sorted(self._validator(name).iter_errors(instance), key=location)
        return [_shorten(f"{'/'.join(str(part) for part in error.absolute_path) or '(root)'}: {error.message}")
                for error in found]
