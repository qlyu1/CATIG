from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

SHA256_PATTERN = r"^[a-f0-9]{64}$"


class ManifestFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    entry_type: str
    role: str
    size: int = Field(ge=0)
    file_count: int | None = Field(default=None, ge=0)
    checksum_status: str
    sha256: str | None = None


class ReferenceSnapshotEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    resource_id: str
    kind: str
    version: str
    role: str
    entry_type: Literal["file", "directory"]
    path: str
    size_bytes: int = Field(ge=0)
    file_count: int | None = Field(default=None, ge=0)
    sha256: str = Field(pattern=SHA256_PATTERN)


class ReferenceSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["1.0"] = "1.0"
    snapshot_id: str = Field(pattern=r"^ref_[a-f0-9]{24}$")
    release_id: str
    manifest_sha256: str = Field(pattern=SHA256_PATTERN)
    species: Literal["human", "mouse"]
    assembly: Literal["hg38", "mm10"]
    resources: tuple[ReferenceSnapshotEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_snapshot_id(self) -> Self:
        expected = _reference_snapshot_id(self.model_dump(mode="json", exclude={"snapshot_id"}))
        if self.snapshot_id != expected:
            raise ValueError("reference snapshot ID does not match its contents")
        return self

    def canonical_json(self) -> str:
        return json.dumps(
            self.model_dump(mode="json"),
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )


class ManifestResource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    version: str
    species: list[str]
    assemblies: list[str] = Field(default_factory=list)
    files: list[ManifestFile]


class ResourceManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_uri: str | None = Field(default=None, alias="$schema")
    schema_version: int
    release_id: str
    resources: list[ManifestResource]


@dataclass(frozen=True)
class ResourceHealth:
    ready: bool
    release_id: str | None
    resource_count: int
    errors: tuple[str, ...]


class ResourceLookupError(LookupError):
    pass


class ReferenceRegistry:
    def __init__(self, reference_root: Path):
        self.reference_root = Path(reference_root).resolve()
        self.manifest_path = self.reference_root / "manifests" / "resources.json"

    def load(self) -> ResourceManifest:
        payload: dict[str, Any] = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        return ResourceManifest.model_validate(payload)

    def health(self) -> ResourceHealth:
        if not self.manifest_path.is_file():
            return ResourceHealth(False, None, 0, ("RESOURCE_MANIFEST_MISSING",))
        try:
            manifest = self.load()
        except (OSError, json.JSONDecodeError, ValueError):
            return ResourceHealth(False, None, 0, ("RESOURCE_MANIFEST_INVALID",))

        errors: list[str] = []
        for resource in manifest.resources:
            for entry in resource.files:
                try:
                    resource_path = self._safe_path(entry.path)
                except ValueError:
                    errors.append("RESOURCE_PATH_INVALID")
                    continue
                if not resource_path.exists():
                    errors.append("RESOURCE_FILE_MISSING")
                    continue
                known_type = entry.entry_type in {"file", "directory"}
                expected_type = (entry.entry_type == "file" and resource_path.is_file()) or (
                    entry.entry_type == "directory" and resource_path.is_dir()
                )
                if not known_type or not expected_type:
                    errors.append("RESOURCE_TYPE_INVALID")
        return ResourceHealth(not errors, manifest.release_id, len(manifest.resources), tuple(sorted(set(errors))))

    def supports(self, species: str, assembly: str) -> bool:
        manifest = self.load()
        return any(
            resource.kind == "reference_genome" and species in resource.species and assembly in resource.assemblies
            for resource in manifest.resources
        )

    def file_for(self, resource_id: str, role: str) -> Path:
        return self._entry_path(resource_id, role, expected_type="file")

    def directory_for(self, resource_id: str, role: str) -> Path:
        return self._entry_path(resource_id, role, expected_type="directory")

    def snapshot(
        self,
        *,
        species: Literal["human", "mouse"],
        assembly: Literal["hg38", "mm10"],
        requirements: tuple[tuple[str, str], ...],
    ) -> ReferenceSnapshot:
        """Freeze the manifest identities used by one scientific run."""

        if not requirements:
            raise ResourceLookupError("a reference snapshot requires at least one resource")
        manifest = self.load()
        manifest_by_id = {resource.id: resource for resource in manifest.resources}
        entries: list[ReferenceSnapshotEntry] = []
        for resource_id, role in sorted(set(requirements)):
            resource = manifest_by_id.get(resource_id)
            if resource is None:
                raise ResourceLookupError(f"resource is unavailable: {resource_id}")
            if species not in resource.species or (resource.assemblies and assembly not in resource.assemblies):
                raise ResourceLookupError(f"resource is incompatible with {species}/{assembly}: {resource_id}")
            manifest_entry = next((item for item in resource.files if item.role == role), None)
            if manifest_entry is None:
                raise ResourceLookupError(f"resource role is unavailable: {resource_id}/{role}")
            if manifest_entry.checksum_status != "verified" or manifest_entry.sha256 is None:
                raise ResourceLookupError(f"resource checksum is not verified: {resource_id}/{role}")
            resource_path = self._safe_path(manifest_entry.path)
            self._validate_snapshot_path(resource_path, manifest_entry)
            entries.append(
                ReferenceSnapshotEntry(
                    resource_id=resource.id,
                    kind=resource.kind,
                    version=resource.version,
                    role=manifest_entry.role,
                    entry_type=manifest_entry.entry_type,
                    path=manifest_entry.path,
                    size_bytes=manifest_entry.size,
                    file_count=manifest_entry.file_count,
                    sha256=manifest_entry.sha256,
                )
            )

        manifest_sha256 = hashlib.sha256(self.manifest_path.read_bytes()).hexdigest()
        identity = {
            "schema_version": "1.0",
            "release_id": manifest.release_id,
            "manifest_sha256": manifest_sha256,
            "species": species,
            "assembly": assembly,
            "resources": [entry.model_dump(mode="json") for entry in entries],
        }
        return ReferenceSnapshot(snapshot_id=_reference_snapshot_id(identity), **identity)

    def _entry_path(self, resource_id: str, role: str, *, expected_type: str) -> Path:
        manifest = self.load()
        for resource in manifest.resources:
            if resource.id != resource_id:
                continue
            for entry in resource.files:
                if entry.role != role:
                    continue
                path = self._safe_path(entry.path)
                type_matches = (expected_type == "file" and path.is_file()) or (
                    expected_type == "directory" and path.is_dir()
                )
                if entry.entry_type != expected_type or not type_matches:
                    raise ResourceLookupError(f"resource {expected_type} is unavailable: {resource_id}/{role}")
                return path
            raise ResourceLookupError(f"resource role is unavailable: {resource_id}/{role}")
        raise ResourceLookupError(f"resource is unavailable: {resource_id}")

    def _safe_path(self, relative_value: str) -> Path:
        relative = Path(relative_value)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("unsafe resource path")
        candidate = (self.reference_root / relative).resolve()
        if not candidate.is_relative_to(self.reference_root):
            raise ValueError("resource path escapes root")
        return candidate

    @staticmethod
    def _validate_snapshot_path(path: Path, entry: ManifestFile) -> None:
        if path.is_symlink():
            raise ResourceLookupError(f"resource path must not be a symlink: {entry.path}")
        type_matches = (entry.entry_type == "file" and path.is_file()) or (
            entry.entry_type == "directory" and path.is_dir()
        )
        if not type_matches:
            raise ResourceLookupError(f"resource path is unavailable: {entry.path}")
        if entry.entry_type == "file" and path.stat().st_size != entry.size:
            raise ResourceLookupError(f"resource size does not match its manifest: {entry.path}")


def _reference_snapshot_id(identity: dict[str, Any]) -> str:
    digest = hashlib.sha256(json.dumps(identity, separators=(",", ":"), sort_keys=True).encode("utf-8")).hexdigest()
    return f"ref_{digest[:24]}"
