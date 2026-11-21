import io
import json
import os
import tempfile
import textwrap
import unittest
import zipfile
from pathlib import Path

from app import create_app
from test_converter import SIMPLE_MUSICXML, compressed_musicxml
from test_visualize_pig_txt import PIG_TEXT


class FlaskAppTest(unittest.TestCase):
    def make_client(self, storage_root: Path):
        app = create_app(storage_root=storage_root)
        app.config.update(TESTING=True)
        return app.test_client()

    def test_home_page_loads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(Path(tmp) / "runs")

            response = client.get("/")

            self.assertEqual(response.status_code, 200)
            self.assertIn(b"MusicXML to PIG", response.data)
            self.assertIn(b"PIG TXT visualizer", response.data)
            self.assertIn(b"Advanced defaults", response.data)
            self.assertIn(b"Used only if no readable MusicXML tempo is found", response.data)
            self.assertIn(b"Default onset velocity", response.data)
            self.assertIn(b"Each line represents one note", response.data)
            self.assertIn(b"note_id onset_time offset_time", response.data)
            self.assertIn(b"Default offset velocity", response.data)
            self.assertIn(b"About the PIG Dataset", response.data)


    def test_old_web_jobs_are_cleaned_on_startup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage_root = Path(tmp) / "runs"
            old_job = storage_root / ("a" * 32)
            old_job.mkdir(parents=True)
            (old_job / "result.json").write_text("{}", encoding="utf-8")
            old_timestamp = 946684800
            os.utime(old_job / "result.json", (old_timestamp, old_timestamp))
            os.utime(old_job, (old_timestamp, old_timestamp))

            self.make_client(storage_root)

            self.assertFalse(old_job.exists())

    def test_musicxml_upload_creates_pig_and_embedded_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage_root = Path(tmp) / "runs"
            client = self.make_client(storage_root)
            data = {
                "musicxml_file": (
                    io.BytesIO(textwrap.dedent(SIMPLE_MUSICXML).encode("utf-8")),
                    "piece.musicxml",
                ),
                "fallback_tempo": "120",
                "default_on_velocity": "64",
                "default_off_velocity": "64",
                "missing_fingering": "skip",
            }

            response = client.post(
                "/convert-musicxml",
                data=data,
                content_type="multipart/form-data",
                follow_redirects=True,
            )

            self.assertEqual(response.status_code, 200)
            self.assertIn(b"piece.txt", response.data)
            self.assertIn(b"piece.validation.txt", response.data)
            self.assertIn(b"piece.html", response.data)
            self.assertEqual(len(list(storage_root.glob("*/output/pig_txt/piece.txt"))), 1)
            self.assertEqual(len(list(storage_root.glob("*/output/visualizations/piece.html"))), 1)

    def test_upload_uses_note_velocity_before_form_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "runs"
            xml = SIMPLE_MUSICXML.replace(
                '<note>', '<note dynamics="100" end-dynamics="50">', 1,
            )
            response = self.make_client(root).post("/convert-musicxml", data={
                "musicxml_file": (io.BytesIO(xml.encode()), "piece.xml"),
                "default_on_velocity": "70", "default_off_velocity": "30",
            }, content_type="multipart/form-data", follow_redirects=True)
            self.assertEqual(response.status_code, 200)
            rows = next(root.glob("*/output/pig_txt/piece.txt")).read_text().splitlines()
            self.assertEqual(rows[0].split()[4:6], ["90", "45"])
            self.assertEqual(rows[1].split()[4:6], ["70", "30"])

    def test_mxl_upload_creates_pig_and_embedded_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage_root = Path(tmp) / "runs"
            client = self.make_client(storage_root)
            response = client.post(
                "/convert-musicxml",
                data={"musicxml_file": (
                    io.BytesIO(compressed_musicxml(SIMPLE_MUSICXML)), "piece.mxl",
                )},
                content_type="multipart/form-data",
                follow_redirects=True,
            )

            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Converted 3 note(s)", response.data)
            self.assertEqual(len(list(storage_root.glob("*/output/pig_txt/piece.txt"))), 1)
            self.assertEqual(len(list(storage_root.glob("*/output/visualizations/piece.html"))), 1)

    def test_batch_upload_downloads_and_preview_selection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "runs"
            client = self.make_client(root)
            response = client.post("/convert-musicxml", data={
                "musicxml_file": [
                    (io.BytesIO(SIMPLE_MUSICXML.encode()), "piece.musicxml"),
                    (io.BytesIO(compressed_musicxml(SIMPLE_MUSICXML)), "piece.mxl"),
                    (io.BytesIO(SIMPLE_MUSICXML.encode()), "piece.musicxml"),
                    (io.BytesIO(b"not xml"), "broken.xml"),
                    (io.BytesIO(b"not a score"), "wrong.pdf"),
                ],
                "midi": "on",
            }, content_type="multipart/form-data", follow_redirects=True)
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Processed 5 files; converted 9 notes; 2 failed", response.data)
            self.assertIn(b"Results by score", response.data)
            self.assertIn(b"Saved as piece_2.txt", response.data)
            job = next(root.iterdir())
            job_url = f"/jobs/{job.name}"
            download = client.get(job_url + "/files/pig_txt.zip?download=1")
            self.assertEqual(download.status_code, 200)
            with zipfile.ZipFile(io.BytesIO(download.data)) as archive:
                self.assertEqual(set(archive.namelist()), {"piece.txt", "piece_2.txt", "piece_3.txt"})
                for name in archive.namelist():
                    self.assertTrue(archive.read(name).startswith(b"0 "))
            download.close()
            with zipfile.ZipFile(job / "all_results.zip") as archive:
                names = archive.namelist()
                self.assertIn("pig_txt/broken.validation.txt", names)
                self.assertIn("visualizations/piece.mid", names)
                self.assertIn("visualizations/piece.html", names)
                self.assertFalse(any(name.startswith("input") for name in names))
            preview = client.get(job_url + "?score=1")
            self.assertIn(b'visualizations/piece_2.html', preview.data)
            self.assertIn(b'value="1" selected', preview.data)
            fallback = client.get(job_url + "?score=999")
            self.assertEqual(fallback.status_code, 200)
            self.assertIn(b'value="0" selected', fallback.data)

    def test_failed_batch_has_errors_and_no_download_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(Path(tmp) / "runs")
            response = client.post("/convert-musicxml", data={"musicxml_file": [
                (io.BytesIO(b"bad xml"), "bad.xml"),
                (io.BytesIO(b"bad zip"), "bad.mxl"),
            ]}, content_type="multipart/form-data", follow_redirects=True)
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"2 failed", response.data)
            self.assertNotIn(b"Download all PIG TXT", response.data)
            self.assertNotIn(b'<iframe', response.data)
            self.assertIn(b"Validation report", response.data)

    def test_existing_job_metadata_still_loads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "runs"
            client = self.make_client(root)
            job = root / ("a" * 32)
            job.mkdir()
            (job / "result.json").write_text(json.dumps({
                "job_id": job.name, "title": "Existing result", "mode": "musicxml",
                "summary": "Previously converted score", "preview_path": "score.html",
                "artifacts": [{"label": "PIG TXT", "relative_path": "score.txt", "kind": "txt"}],
                "warnings": [],
            }))
            response = client.get(f"/jobs/{job.name}")
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Previously converted score", response.data)
            self.assertIn(b"score.html", response.data)
            self.assertIn(b"score.txt", response.data)

    def test_empty_batch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            response = self.make_client(Path(tmp) / "runs").post("/convert-musicxml")
            self.assertEqual(response.status_code, 400)
            self.assertIn(b"Please choose one or more files", response.data)

    def test_pig_upload_creates_visualizer_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage_root = Path(tmp) / "runs"
            client = self.make_client(storage_root)
            data = {
                "pig_file": (io.BytesIO(PIG_TEXT.encode("utf-8")), "piece.txt"),
            }

            response = client.post(
                "/visualize-pig",
                data=data,
                content_type="multipart/form-data",
                follow_redirects=True,
            )

            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Uploaded PIG TXT", response.data)
            self.assertIn(b"piece.html", response.data)
            self.assertEqual(len(list(storage_root.glob("*/output/visualizations/piece.html"))), 1)


if __name__ == "__main__":
    unittest.main()
