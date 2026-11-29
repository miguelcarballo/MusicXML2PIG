#!/usr/bin/env python3
"""Flask UI for MusicXML -> PIG conversion and PIG piano-roll visualization."""

from __future__ import annotations

import json
import os
import shutil
import time
import uuid
from pathlib import Path

from flask import (
    Flask,
    abort,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from batch_outputs import OutputNames, fingering_stem, write_zip
from web_results import WebArtifact, WebFileResult, WebJobResult

from convert_and_visualize import MusicXMLToPigPipeline, PipelineOptions
from visualize_pig_txt import PigVisualizationTool, VisualizationOptions


ALLOWED_MUSICXML_EXTENSIONS = {".musicxml", ".xml", ".mxl"}
ALLOWED_PIG_EXTENSIONS = {".txt"}
DEFAULT_MAX_CONTENT_LENGTH = 20 * 1024 * 1024
DEFAULT_JOB_RETENTION_HOURS = 24.0


class WebJobService:
    """Create isolated upload/output folders and run the existing tools."""

    def __init__(self, storage_root: Path, job_retention_hours: float) -> None:
        self.storage_root = storage_root
        self.job_retention_seconds = max(0.0, job_retention_hours * 60 * 60)
        self.storage_root.mkdir(parents=True, exist_ok=True)
        self.cleanup_old_jobs()

    def cleanup_old_jobs(self) -> None:
        """Remove old generated jobs so public deployments do not accumulate files."""

        if self.job_retention_seconds <= 0:
            return
        cutoff = time.time() - self.job_retention_seconds
        for child in self.storage_root.iterdir():
            if not child.is_dir():
                continue
            try:
                if child.stat().st_mtime < cutoff:
                    shutil.rmtree(child)
            except OSError:
                # A cleanup failure should not block a user's conversion job.
                continue

    def convert_musicxml(
        self, uploads: FileStorage | list[FileStorage], form: dict[str, str]
    ) -> WebJobResult:
        """Convert uploads independently and collect a batch with ZIP downloads."""

        if not isinstance(uploads, list):
            uploads = [uploads] if uploads else []
        if not uploads or not any(upload.filename for upload in uploads):
            raise ValueError("Please choose one or more files to upload.")
        job_id, job_dir = self._create_job_dir()
        input_dir = job_dir / "input_musicxml"
        output_dir = job_dir / "output"
        input_dir.mkdir(parents=True, exist_ok=True)
        settings = dict(
            tempo=self._optional_float(form.get("tempo")),
            fallback_tempo=self._float_or_default(form.get("fallback_tempo"), 120.0),
            default_on_velocity=self._int_or_default(form.get("default_on_velocity"), 64),
            default_off_velocity=self._int_or_default(form.get("default_off_velocity"), 64),
            missing_fingering=form.get("missing_fingering", "zero"),
            make_midi=form.get("midi") == "on",
        )
        names = OutputNames()
        files = [
            self._convert_musicxml_upload(upload, index, input_dir, output_dir, job_dir, names, settings)
            for index, upload in enumerate(uploads, start=1)
        ]

        artifacts = [artifact for file in files for artifact in file.artifacts]
        pig_files = [job_dir / a.relative_path for a in artifacts if a.label == "PIG TXT"]
        bundles: list[WebArtifact] = []
        if pig_files:
            write_zip(job_dir / "pig_txt.zip", pig_files)
            bundles.append(WebArtifact("Download all PIG TXT", "pig_txt.zip", "zip"))
        if artifacts:
            write_zip(job_dir / "all_results.zip", [job_dir / a.relative_path for a in artifacts], output_dir)
            bundles.append(WebArtifact("Download all results", "all_results.zip", "zip"))
        notes = sum(file.notes for file in files)
        visualized = sum(file.preview_path is not None for file in files)
        if len(files) == 1:
            title = f"MusicXML conversion: {files[0].source_name}"
            summary = f"Converted {notes} note(s) from {files[0].source_name}; visualized {visualized} file(s)."
        else:
            title = f"MusicXML conversion: {len(files)} files"
            failed = sum(file.status == "Failed" for file in files)
            summary = f"Processed {len(files)} files; converted {notes} notes; {failed} failed."
        return self._write_result(job_dir, WebJobResult(
            job_id=job_id, title=title, mode="musicxml", summary=summary,
            preview_path=next((file.preview_path for file in files if file.preview_path), None),
            artifacts=artifacts,
            warnings=[f"{f.source_name}: {f.message}" for f in files if f.message]
            if len(files) == 1 else [],
            files=files, bundles=bundles,
        ))

    def _convert_musicxml_upload(
        self, upload: FileStorage, index: int, input_dir: Path, output_dir: Path,
        job_dir: Path, names: OutputNames, settings: dict,
    ) -> WebFileResult:
        """Run one score and retain a readable result even when conversion fails."""

        source_name = upload.filename or "Unnamed file"
        artifacts: list[WebArtifact] = []
        preview = None
        notes = 0
        output_name = ""
        try:
            # A separate input directory lets each file finish or fail independently.
            file_input = input_dir / str(index)
            file_input.mkdir()
            source = self._save_upload(upload, file_input, ALLOWED_MUSICXML_EXTENSIONS)
            stem = names.allocate(source.stem)
            renamed = source.with_name(stem + source.suffix)
            if renamed != source:
                source.rename(renamed)
            output_name = fingering_stem(stem) + ".txt"
            result = MusicXMLToPigPipeline(PipelineOptions(
                input_dir=file_input, output_dir=output_dir, **settings,
            )).run()
            report = result.reports[0]
            notes = report.converted_notes
            artifacts = self._pipeline_artifacts(job_dir, stem, settings["make_midi"])
            preview = self._first_existing(job_dir, [f"output/visualizations/{fingering_stem(stem)}.html"])
            has_txt = any(a.label == "PIG TXT" for a in artifacts)
            status = "Converted" if notes else ("No converted notes" if has_txt else "Failed")
            messages = report.details + result.skipped_visualizations
            if result.visualization_warnings:
                messages.append(f"{result.visualization_warnings} visualization warning(s)")
            if messages and notes:
                status = "Converted with warnings"
            message = "; ".join(messages)
        except Exception as exc:
            status = "Failed"
            message = str(exc)
        return WebFileResult(
            source_name, output_name, status, notes, artifacts, preview, message,
        )

    def visualize_pig(self, upload: FileStorage, form: dict[str, str]) -> WebJobResult:
        """Render a piano-roll verifier for one uploaded PIG TXT file."""

        job_id, job_dir = self._create_job_dir()
        input_dir = job_dir / "input_pig"
        output_dir = job_dir / "output" / "visualizations"
        input_dir.mkdir(parents=True, exist_ok=True)
        source_file = self._save_upload(upload, input_dir, ALLOWED_PIG_EXTENSIONS)

        options = VisualizationOptions(
            input_file=source_file,
            output_dir=output_dir,
            midi_output_dir=job_dir / "output" / "midi",
            make_midi=form.get("midi") == "on",
            make_html=True,
        )
        result = PigVisualizationTool(options).run()
        artifacts = self._pig_visualizer_artifacts(job_dir, source_file, options.make_midi)
        preview = self._first_existing(job_dir, [f"output/visualizations/{source_file.stem}.html"])
        summary = f"Visualized {len(result.notes)} note(s) from {source_file.name}."

        return self._write_result(
            job_dir,
            WebJobResult(
                job_id=job_id,
                title=f"PIG visualizer: {source_file.name}",
                mode="pig_txt",
                summary=summary,
                preview_path=preview,
                artifacts=artifacts,
                warnings=result.warnings,
            ),
        )

    def load_result(self, job_id: str) -> WebJobResult | None:
        metadata_path = self._job_dir(job_id) / "result.json"
        if not metadata_path.exists():
            return None
        return WebJobResult.from_json(json.loads(metadata_path.read_text(encoding="utf-8")))

    def job_dir(self, job_id: str) -> Path:
        return self._job_dir(job_id)

    def _create_job_dir(self) -> tuple[str, Path]:
        self.cleanup_old_jobs()
        job_id = uuid.uuid4().hex
        job_dir = self._job_dir(job_id)
        job_dir.mkdir(parents=True, exist_ok=False)
        return job_id, job_dir

    def _job_dir(self, job_id: str) -> Path:
        # Keep job IDs opaque and path-safe before using them in filesystem paths.
        if not job_id or any(char not in "0123456789abcdef" for char in job_id):
            abort(404)
        return self.storage_root / job_id

    def _save_upload(
        self, upload: FileStorage, destination: Path, allowed_extensions: set[str]
    ) -> Path:
        if not upload or not upload.filename:
            raise ValueError("Please choose a file to upload.")
        filename = secure_filename(upload.filename)
        suffix = Path(filename).suffix.lower()
        if suffix not in allowed_extensions:
            allowed = ", ".join(sorted(allowed_extensions))
            raise ValueError(f"Unsupported file type {suffix!r}. Expected: {allowed}.")
        target = destination / filename
        upload.save(target)
        return target

    def _pipeline_artifacts(self, job_dir: Path, stem: str, include_midi: bool) -> list[WebArtifact]:
        output_stem = fingering_stem(stem)
        candidates = [
            WebArtifact("PIG TXT", f"output/pig_txt/{output_stem}.txt", "txt"),
            WebArtifact("Validation report", f"output/validation/{stem}.validation.txt", "txt"),
            WebArtifact("Piano-roll HTML", f"output/visualizations/{output_stem}.html", "html"),
        ]
        if include_midi:
            candidates.append(WebArtifact("MIDI", f"output/midi/{output_stem}.mid", "midi"))
        return [artifact for artifact in candidates if (job_dir / artifact.relative_path).exists()]

    def _pig_visualizer_artifacts(
        self, job_dir: Path, source_file: Path, include_midi: bool
    ) -> list[WebArtifact]:
        candidates = [
            WebArtifact("Uploaded PIG TXT", f"input_pig/{source_file.name}", "txt"),
            WebArtifact("Piano-roll HTML", f"output/visualizations/{source_file.stem}.html", "html"),
        ]
        if include_midi:
            candidates.append(WebArtifact("MIDI", f"output/midi/{source_file.stem}.mid", "midi"))
        warnings = WebArtifact("Warnings", f"output/visualizations/{source_file.stem}.warnings.txt", "txt")
        candidates.append(warnings)
        return [artifact for artifact in candidates if (job_dir / artifact.relative_path).exists()]

    def _first_existing(self, job_dir: Path, relative_paths: list[str]) -> str | None:
        for relative_path in relative_paths:
            if (job_dir / relative_path).exists():
                return relative_path
        return None

    def _write_result(self, job_dir: Path, result: WebJobResult) -> WebJobResult:
        (job_dir / "result.json").write_text(
            json.dumps(result.to_json(), indent=2), encoding="utf-8"
        )
        return result

    def _optional_float(self, value: str | None) -> float | None:
        if value is None or not value.strip():
            return None
        return float(value)

    def _float_or_default(self, value: str | None, default: float) -> float:
        parsed = self._optional_float(value)
        return default if parsed is None else parsed

    def _int_or_default(self, value: str | None, default: int) -> int:
        if value is None or not value.strip():
            return default
        return int(value)


def _env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return int(value)


def _env_float(name: str, default: float) -> float:
    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return float(value)


def create_app(storage_root: Path | None = None) -> Flask:
    """Create the Flask app, optionally using a test-specific storage root."""

    app = Flask(__name__, template_folder="web/templates", static_folder="web/static")
    app.config["MAX_CONTENT_LENGTH"] = _env_int("MAX_UPLOAD_MB", 20) * 1024 * 1024
    app.config["WEB_STORAGE_ROOT"] = storage_root or Path(os.environ.get("WEB_STORAGE_ROOT", "web_runs"))
    app.config["WEB_JOB_RETENTION_HOURS"] = _env_float(
        "WEB_JOB_RETENTION_HOURS", DEFAULT_JOB_RETENTION_HOURS
    )
    service = WebJobService(
        Path(app.config["WEB_STORAGE_ROOT"]),
        job_retention_hours=app.config["WEB_JOB_RETENTION_HOURS"],
    )

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/examples/<name>")
    def example_file(name: str):
        if name not in {"demo.musicxml", "demo_fingering.txt"}:
            abort(404)
        return send_from_directory(Path(app.root_path) / "examples", name, as_attachment=True)

    @app.post("/convert-musicxml")
    def convert_musicxml():
        try:
            result = service.convert_musicxml(request.files.getlist("musicxml_file"), request.form)
        except Exception as exc:
            return render_template("index.html", error=str(exc)), 400
        return redirect(url_for("job_result", job_id=result.job_id))

    @app.post("/visualize-pig")
    def visualize_pig():
        try:
            result = service.visualize_pig(request.files.get("pig_file"), request.form)
        except Exception as exc:
            return render_template("index.html", error=str(exc)), 400
        return redirect(url_for("job_result", job_id=result.job_id))

    @app.get("/jobs/<job_id>")
    def job_result(job_id: str):
        result = service.load_result(job_id)
        if result is None:
            abort(404)
        preview_path = result.preview_path
        selected_score = None
        if result.files:
            available = [i for i, file in enumerate(result.files) if file.preview_path]
            selected_score = request.args.get("score", type=int)
            if selected_score not in available:
                selected_score = available[0] if available else None
            preview_path = result.files[selected_score].preview_path if selected_score is not None else None
        return render_template("result.html", result=result,
                               preview_path=preview_path, selected_score=selected_score)

    @app.get("/jobs/<job_id>/files/<path:relative_path>")
    def job_file(job_id: str, relative_path: str):
        download = request.args.get("download") == "1"
        return send_from_directory(
            service.job_dir(job_id), relative_path, as_attachment=download
        )

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)
