"""Typed plugin manifest and safe YAML loading.

Manifests describe trusted, repository-installed plugins. They are metadata, not a
mechanism for importing or executing code. Entry points are resolved by an explicit
core-owned allowlist in :mod:`openresearch.plugins.registry`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from openresearch.plugins.errors import PluginManifestError

PLUGIN_ID_PATTERN = re.compile(r"^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)+$")
CAPABILITY_PATTERN = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)+$")
_PRERELEASE_IDENTIFIER = r"(?:0|[1-9]\d*|[0-9A-Za-z-]*[A-Za-z-][0-9A-Za-z-]*)"
_BUILD_IDENTIFIER = r"[0-9A-Za-z-]+"
SEMVER_PATTERN = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    rf"(?:-({_PRERELEASE_IDENTIFIER}(?:\.{_PRERELEASE_IDENTIFIER})*))?"
    rf"(?:\+({_BUILD_IDENTIFIER}(?:\.{_BUILD_IDENTIFIER})*))?$"
)


class _ManifestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


def parse_semver(value: str) -> tuple[int, int, int, tuple[str, ...]]:
    match = SEMVER_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError("must be a semantic version (MAJOR.MINOR.PATCH)")
    prerelease = tuple((match.group(4) or "").split(".")) if match.group(4) else ()
    return int(match.group(1)), int(match.group(2)), int(match.group(3)), prerelease


def _compare_versions(left: str, right: str) -> int:
    """Compare two semantic versions, including SemVer prerelease precedence."""
    left_parts = parse_semver(left)
    right_parts = parse_semver(right)
    left_core, right_core = left_parts[:3], right_parts[:3]
    if left_core != right_core:
        return (left_core > right_core) - (left_core < right_core)

    left_pre, right_pre = left_parts[3], right_parts[3]
    if not left_pre and not right_pre:
        return 0
    if not left_pre:
        return 1
    if not right_pre:
        return -1
    for left_item, right_item in zip(left_pre, right_pre, strict=False):
        if left_item == right_item:
            continue
        left_numeric = left_item.isdigit()
        right_numeric = right_item.isdigit()
        if left_numeric and right_numeric:
            return (int(left_item) > int(right_item)) - (int(left_item) < int(right_item))
        if left_numeric != right_numeric:
            return -1 if left_numeric else 1
        return (left_item > right_item) - (left_item < right_item)
    return (len(left_pre) > len(right_pre)) - (len(left_pre) < len(right_pre))


_VERSION_CONSTRAINT_PATTERN = re.compile(
    r"(>=|<=|>|<|==|!=|=)?"
    r"(v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?)"
)


def _version_constraints(value: str) -> list[re.Match[str]]:
    matches: list[re.Match[str]] = []
    for token in (item for item in re.split(r"[\s,]+", value.strip()) if item):
        match = _VERSION_CONSTRAINT_PATTERN.fullmatch(token)
        if match is None:
            raise ValueError(
                "unsupported version range; use '*', or comma/space-separated "
                "semantic-version comparators such as '>=0.2.0 <1.0.0'"
            )
        parse_semver(match.group(2).removeprefix("v"))
        matches.append(match)
    if not matches:
        raise ValueError("version range cannot be empty")
    return matches


def validate_version_range(value: str) -> str:
    """Validate the supported comparator syntax (e.g. ``>=0.2.0 <1.0.0``)."""
    if value == "*":
        return value
    _version_constraints(value)
    return value


def version_satisfies(version: str, version_range: str) -> bool:
    """Return whether *version* satisfies the framework's comparator range."""
    parse_semver(version)
    validate_version_range(version_range)
    if version_range == "*":
        return True
    for match in _version_constraints(version_range):
        operator = match.group(1) or "=="
        target = match.group(2).removeprefix("v")
        comparison = _compare_versions(version, target)
        accepted = {
            ">": comparison > 0,
            ">=": comparison >= 0,
            "<": comparison < 0,
            "<=": comparison <= 0,
            "=": comparison == 0,
            "==": comparison == 0,
            "!=": comparison != 0,
        }[operator]
        if not accepted:
            return False
    return True


class PluginDependency(_ManifestModel):
    """A dependency on another installed plugin and its supported version range."""

    id: str
    version: str = "*"

    @field_validator("id")
    @classmethod
    def validate_id(cls, value: str) -> str:
        if not PLUGIN_ID_PATTERN.fullmatch(value):
            raise ValueError("dependency id must be a reverse-DNS plugin identifier")
        return value

    @field_validator("version")
    @classmethod
    def validate_version(cls, value: str) -> str:
        return validate_version_range(value)


class BackendManifest(_ManifestModel):
    entrypoint: str

    @field_validator("entrypoint")
    @classmethod
    def validate_entrypoint(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*:[A-Za-z_][A-Za-z0-9_]*", value):
            raise ValueError("backend entrypoint must use 'module:function' notation")
        return value


class NavigationManifest(_ManifestModel):
    label: str
    icon: str
    slot: str


class FrontendManifest(_ManifestModel):
    entrypoint: str
    navigation: NavigationManifest | None = None


class ConfigurationManifest(_ManifestModel):
    schema_ref: str = Field(alias="schema")

    @field_validator("schema_ref")
    @classmethod
    def validate_schema_reference(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*:[A-Za-z_][A-Za-z0-9_]*", value):
            raise ValueError("configuration schema must use 'module:class' notation")
        return value


class ResourceManifest(_ManifestModel):
    cpu_class: Literal["light", "medium", "heavy"] = "light"
    memory_mb: int = Field(default=256, ge=1, le=1_048_576)
    network: Literal["none", "provider_required", "restricted", "internet"] = "none"
    max_execution_seconds: int = Field(default=30, ge=1, le=86_400)


class DataHandlingManifest(_ManifestModel):
    data_classes: tuple[str, ...] = ()
    external_destinations: tuple[str, ...] = ()

    @field_validator("data_classes", "external_destinations")
    @classmethod
    def validate_declarations(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("data-handling declarations must be unique")
        if any(not CAPABILITY_PATTERN.fullmatch(value) for value in values):
            raise ValueError("data-handling declarations must use stable identifiers")
        return values


class PluginManifest(_ManifestModel):
    """Validated metadata for a trusted built-in backend plugin."""

    manifest_version: Literal[1]
    id: str
    name: str = Field(min_length=1, max_length=100)
    version: str
    api_version: int = Field(ge=1, strict=True)
    description: str = Field(min_length=1, max_length=500)
    kind: Literal["platform", "research_capability", "domain_pack"]
    core_compatibility: str
    backend: BackendManifest
    frontend: FrontendManifest
    capabilities: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    dependencies: tuple[PluginDependency, ...] = ()
    configuration: ConfigurationManifest
    resources: ResourceManifest = Field(default_factory=ResourceManifest)
    data_handling: DataHandlingManifest = Field(default_factory=DataHandlingManifest)
    enabled_by_default: bool = False

    @field_validator("id")
    @classmethod
    def validate_plugin_id(cls, value: str) -> str:
        if not PLUGIN_ID_PATTERN.fullmatch(value):
            raise ValueError("id must be a reverse-DNS identifier such as 'openresearch.voice'")
        return value

    @field_validator("version")
    @classmethod
    def validate_plugin_version(cls, value: str) -> str:
        parse_semver(value)
        return value

    @field_validator("core_compatibility")
    @classmethod
    def validate_core_range(cls, value: str) -> str:
        return validate_version_range(value)

    @field_validator("capabilities", "permissions")
    @classmethod
    def validate_identifiers(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("identifiers must be unique")
        for value in values:
            if not CAPABILITY_PATTERN.fullmatch(value):
                raise ValueError(f"invalid capability or permission identifier: {value}")
        return values

    @field_validator("dependencies")
    @classmethod
    def validate_dependencies(
        cls, values: tuple[PluginDependency, ...]
    ) -> tuple[PluginDependency, ...]:
        ids = [item.id for item in values]
        if len(ids) != len(set(ids)):
            raise ValueError("dependency plugin ids must be unique")
        return values


def load_manifest(path: str | Path) -> PluginManifest:
    """Load and validate one YAML manifest without constructing Python objects."""
    manifest_path = Path(path)
    try:
        with manifest_path.open("r", encoding="utf-8") as stream:
            payload = yaml.safe_load(stream)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise PluginManifestError(
            f"Unable to read plugin manifest '{manifest_path.name}'."
        ) from exc
    if not isinstance(payload, dict):
        raise PluginManifestError("Plugin manifest must contain a YAML mapping at its root.")
    try:
        return PluginManifest.model_validate(payload)
    except ValidationError as exc:
        raise PluginManifestError(f"Invalid plugin manifest '{manifest_path.name}': {exc}") from exc
