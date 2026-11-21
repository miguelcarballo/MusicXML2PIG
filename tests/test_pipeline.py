import io
import os
import tempfile
import textwrap
import unittest
import zipfile
from contextlib import redirect_stdout
from unittest.mock import patch
from pathlib import Path

from convert_and_visualize import MusicXMLToPigPipeline, PipelineOptions, main
from test_converter import SIMPLE_MUSICXML, compressed_musicxml
from visualize_pig_txt import PigVisualizationTool


class PipelineTest(unittest.TestCase):
    def test_cli_batch_zip_preserves_distinct_outputs_and_skips_failed_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "in"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            (input_dir / "piece.musicxml").write_text(SIMPLE_MUSICXML)
            (input_dir / "piece.mxl").write_bytes(compressed_musicxml(SIMPLE_MUSICXML))
            (input_dir / "piece.validation.xml").write_text(SIMPLE_MUSICXML)
            (input_dir / "broken.xml").write_text("not xml")
            # A prior run's failed output must not enter this batch's ZIP or preview.
            (output_dir / "pig_txt").mkdir(parents=True)
            (output_dir / "pig_txt/broken.txt").write_text("stale output")
            with redirect_stdout(io.StringIO()):
                status = main(["--input_dir", str(input_dir), "--output_dir", str(output_dir), "--zip"])
            self.assertEqual(status, 0)
            with zipfile.ZipFile(output_dir / "pig_txt.zip") as archive:
                self.assertEqual(set(archive.namelist()), {"piece.txt", "piece_2.txt", "piece.validation_2.txt"})
                self.assertTrue(all(archive.read(name).startswith(b"0 ") for name in archive.namelist()))
            self.assertFalse((output_dir / "visualizations/broken.html").exists())
            self.assertTrue((output_dir / "pig_txt/broken.validation.txt").exists())
            self.assertTrue((output_dir / "pig_txt/piece.validation.txt").read_text().startswith("Validation report"))

    def test_visualization_failure_keeps_txt_and_continues_batch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "in"
            input_dir.mkdir()
            for name in ("first.xml", "second.xml"):
                (input_dir / name).write_text(SIMPLE_MUSICXML)
            original_run = PigVisualizationTool.run

            def fail_first(tool):
                if tool.options.input_file.stem == "first":
                    raise ValueError("preview failed")
                return original_run(tool)

            with patch.object(PigVisualizationTool, "run", fail_first):
                result = MusicXMLToPigPipeline(PipelineOptions(
                    input_dir=input_dir, output_dir=Path(tmp) / "out",
                )).run()
            self.assertEqual(result.converted_notes, 6)
            self.assertEqual(result.visualized_files, 1)
            self.assertIn("preview failed", result.skipped_visualizations[0])
            self.assertTrue((Path(tmp) / "out/pig_txt/first.txt").exists())
            self.assertTrue((Path(tmp) / "out/visualizations/second.html").exists())

    def test_pipeline_converts_and_writes_html_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "musicxml"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            (input_dir / "piece.musicxml").write_text(
                textwrap.dedent(SIMPLE_MUSICXML), encoding="utf-8"
            )

            result = MusicXMLToPigPipeline(
                PipelineOptions(input_dir=input_dir, output_dir=output_dir)
            ).run()

            self.assertEqual(result.converted_notes, 3)
            self.assertEqual(result.visualized_files, 1)
            self.assertTrue((output_dir / "pig_txt" / "piece.txt").exists())
            self.assertTrue((output_dir / "pig_txt" / "piece.validation.txt").exists())
            self.assertTrue((output_dir / "visualizations" / "piece.html").exists())
            self.assertFalse((output_dir / "visualizations" / "piece.mid").exists())


    def test_pipeline_options_default_output_dir_is_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                input_dir = Path("musicxml")
                input_dir.mkdir()
                (input_dir / "piece.musicxml").write_text(
                    textwrap.dedent(SIMPLE_MUSICXML), encoding="utf-8"
                )

                result = MusicXMLToPigPipeline(
                    PipelineOptions(input_dir=input_dir)
                ).run()

                self.assertEqual(result.visualized_files, 1)
                self.assertTrue(Path("output/pig_txt/piece.txt").exists())
                self.assertTrue(Path("output/visualizations/piece.html").exists())
            finally:
                os.chdir(old_cwd)

    def test_pipeline_writes_midi_when_requested(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "musicxml"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            (input_dir / "piece.musicxml").write_text(
                textwrap.dedent(SIMPLE_MUSICXML), encoding="utf-8"
            )

            result = MusicXMLToPigPipeline(
                PipelineOptions(input_dir=input_dir, output_dir=output_dir, make_midi=True)
            ).run()

            self.assertEqual(result.visualized_files, 1)
            self.assertTrue((output_dir / "visualizations" / "piece.html").exists())
            self.assertTrue((output_dir / "visualizations" / "piece.mid").exists())

    def test_pipeline_validate_only_skips_visualization(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "musicxml"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            (input_dir / "piece.musicxml").write_text(
                textwrap.dedent(SIMPLE_MUSICXML), encoding="utf-8"
            )

            result = MusicXMLToPigPipeline(
                PipelineOptions(
                    input_dir=input_dir, output_dir=output_dir, validate_only=True
                )
            ).run()

            self.assertEqual(result.visualized_files, 0)
            self.assertFalse((output_dir / "pig_txt" / "piece.txt").exists())
            self.assertTrue((output_dir / "pig_txt" / "piece.validation.txt").exists())
            self.assertFalse((output_dir / "visualizations").exists())


if __name__ == "__main__":
    unittest.main()
