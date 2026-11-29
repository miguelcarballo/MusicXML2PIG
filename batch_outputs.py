"""Shared naming and ZIP downloads for multi-score conversion runs."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def score_stem(stem: str) -> str:
    """Remove an existing fingering suffix before allocating output names."""
    while stem.casefold().endswith("_fingering") and len(stem) > len("_fingering"):
        stem = stem[:-len("_fingering")]
    return stem


def fingering_stem(stem: str) -> str:
    """Return the PIG-compatible output stem for an allocated score stem."""
    return f"{stem}_fingering"


class OutputNames:
    """Allocate score names without collisions with TXT or report filenames."""

    def __init__(self) -> None:
        self._reserved: set[str] = set()

    def allocate(self, stem: str) -> str:
        stem = score_stem(stem)
        candidate = stem
        index = 2
        while {candidate.casefold(), f"{candidate}.validation".casefold()} & self._reserved:
            candidate = f"{stem}_{index}"
            index += 1
        self._reserved.update({candidate.casefold(), f"{candidate}.validation".casefold()})
        return candidate


def write_zip(target: Path, files: list[Path], root: Path | None = None) -> None:
    """Bundle explicit outputs, using flat names or paths relative to root."""

    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, arcname=path.relative_to(root) if root else path.name)
