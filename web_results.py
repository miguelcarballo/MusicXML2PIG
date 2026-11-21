"""Serializable results shared by single-file and batch upload pages."""

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class WebArtifact:
    """One downloadable or embeddable file produced by a web job."""

    label: str
    relative_path: str
    kind: str


@dataclass(frozen=True)
class WebFileResult:
    """The status, downloads, and preview for one uploaded score."""

    source_name: str
    output_name: str
    status: str
    notes: int
    artifacts: list[WebArtifact]
    preview_path: str | None = None
    message: str = ""


@dataclass(frozen=True)
class WebJobResult:
    """Persisted metadata for a single upload or a whole batch."""

    job_id: str
    title: str
    mode: str
    summary: str
    preview_path: str | None
    artifacts: list[WebArtifact]
    warnings: list[str]
    files: list[WebFileResult] = field(default_factory=list)
    bundles: list[WebArtifact] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "WebJobResult":
        """Read new batch metadata and existing single-file job metadata."""

        values = dict(data)
        for key in ("artifacts", "bundles"):
            values[key] = [WebArtifact(**item) for item in data.get(key, [])]
        values["files"] = [
            WebFileResult(**{**item, "artifacts": [WebArtifact(**a) for a in item["artifacts"]]})
            for item in data.get("files", [])
        ]
        values.setdefault("warnings", [])
        values.setdefault("preview_path", None)
        return cls(**values)
