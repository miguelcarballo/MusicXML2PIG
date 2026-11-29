import io
import tempfile
import textwrap
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path

from convert_musicxml_to_pig import (
    ConverterOptions, PigFingeringConverter, read_musicxml_root,
    RawMusicXMLNote, ValidationReport,
)


SIMPLE_MUSICXML = """\
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1">
      <part-name>Piano</part-name>
    </score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>1</divisions>
        <key><fifths>0</fifths></key>
        <time><beats>4</beats><beat-type>4</beat-type></time>
        <staves>2</staves>
        <clef number="1"><sign>G</sign><line>2</line></clef>
        <clef number="2"><sign>F</sign><line>4</line></clef>
      </attributes>
      <note>
        <pitch><step>C</step><octave>4</octave></pitch>
        <duration>1</duration>
        <type>quarter</type>
        <staff>1</staff>
        <notations><technical><fingering>1</fingering></technical></notations>
      </note>
      <note>
        <chord/>
        <pitch><step>E</step><octave>4</octave></pitch>
        <duration>1</duration>
        <type>quarter</type>
        <staff>1</staff>
        <notations><technical><fingering>3</fingering></technical></notations>
      </note>
      <note>
        <pitch><step>C</step><octave>3</octave></pitch>
        <duration>1</duration>
        <type>quarter</type>
        <staff>2</staff>
        <notations><technical><fingering>3_1</fingering></technical></notations>
      </note>
      <note>
        <rest/>
        <duration>1</duration>
        <type>quarter</type>
        <staff>2</staff>
      </note>
    </measure>
  </part>
</score-partwise>
"""


MISSING_FINGER_MUSICXML = SIMPLE_MUSICXML.replace(
    "<notations><technical><fingering>3</fingering></technical></notations>", ""
)


SOUND_TEMPO_MUSICXML = SIMPLE_MUSICXML.replace(
    "      <note>\n",
    '      <direction><sound tempo="60"/></direction>\n      <note>\n',
    1,
)


METRONOME_TEMPO_MUSICXML = SIMPLE_MUSICXML.replace(
    "      <note>\n",
    """      <direction>
        <direction-type>
          <metronome>
            <beat-unit>half</beat-unit>
            <per-minute>30</per-minute>
          </metronome>
        </direction-type>
      </direction>
      <note>
""",
    1,
)


DOTTED_METRONOME_TEMPO_MUSICXML = SIMPLE_MUSICXML.replace(
    "      <note>\n",
    """      <direction>
        <direction-type>
          <metronome>
            <beat-unit>half</beat-unit>
            <beat-unit-dot/>
            <per-minute>20</per-minute>
          </metronome>
        </direction-type>
      </direction>
      <note>
""",
    1,
)


TWO_PART_MUSICXML = """\
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Piano RH</part-name></score-part>
    <score-part id="P2"><part-name>Piano LH</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>1</divisions>
        <key><fifths>0</fifths></key>
        <time><beats>4</beats><beat-type>4</beat-type></time>
        <clef><sign>G</sign><line>2</line></clef>
      </attributes>
      <note>
        <pitch><step>G</step><octave>4</octave></pitch>
        <duration>1</duration>
        <type>quarter</type>
        <notations><technical><fingering>5</fingering></technical></notations>
      </note>
    </measure>
  </part>
  <part id="P2">
    <measure number="1">
      <attributes>
        <divisions>1</divisions>
        <key><fifths>0</fifths></key>
        <time><beats>4</beats><beat-type>4</beat-type></time>
        <clef><sign>F</sign><line>4</line></clef>
      </attributes>
      <note>
        <pitch><step>G</step><octave>2</octave></pitch>
        <duration>1</duration>
        <type>quarter</type>
        <notations><technical><fingering>5</fingering></technical></notations>
      </note>
    </measure>
  </part>
</score-partwise>
"""


def compressed_musicxml(xml: str) -> bytes:
    """Build an MXL with a nested primary score and an unrelated XML file."""

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("mimetype", "application/vnd.recordare.musicxml")
        archive.writestr("unrelated.xml", "<unrelated/>")
        archive.writestr(
            "META-INF/container.xml",
            '<container><rootfiles><rootfile full-path="scores/score.musicxml" '
            'media-type="application/vnd.recordare.musicxml+xml"/>'
            '</rootfiles></container>',
            compress_type=zipfile.ZIP_DEFLATED,
        )
        archive.writestr(
            "scores/score.musicxml", textwrap.dedent(xml),
            compress_type=zipfile.ZIP_DEFLATED,
        )
    return buffer.getvalue()


class ConverterTest(unittest.TestCase):
    def test_ties_do_not_cross_voice_staff_or_gaps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            options = ConverterOptions(input_dir=Path(tmp), output_dir=Path(tmp))
            converter = PigFingeringConverter(options)
            start = RawMusicXMLNote(
                source_index=0, part_id="P1", part_name="Piano", part_index=0,
                total_parts=1, onset_quarters=0, duration_quarters=1,
                pitch_name="D4", midi_pitch=62, staff=1, fingering_label="2",
                is_rest=False, is_chord_note=False, measure_number="1",
                voice="1", tie_start=True,
            )
            for changes in ({"voice": "2"}, {"staff": 2}, {"onset_quarters": 2}):
                with self.subTest(changes=changes):
                    continuation = replace(start, source_index=1, onset_quarters=1,
                                           tie_start=False, tie_stop=True)
                    continuation = replace(continuation, **changes)
                    report = ValidationReport(source_file=Path("piece.xml"))
                    events = converter._merge_ties([start, continuation], report)
                    self.assertEqual(len(events), 2)
                    self.assertTrue(any("unmatched tie stop" in detail for detail in report.details))
                    self.assertTrue(any("unmatched tie start" in detail for detail in report.details))

    def test_ties_across_measures_form_one_event_but_repeated_notes_do_not(self) -> None:
        for notation in (False, True):
            for mode in ("zero", "skip"):
                with self.subTest(notation=notation, mode=mode), tempfile.TemporaryDirectory() as tmp:
                    def note(ties: str, finger: str = "") -> str:
                        marks = "".join(f'<tie type="{kind}"/>' for kind in ties.split())
                        if notation:
                            marks = "<notations>" + "".join(
                                f'<tied type="{kind}"/>' for kind in ties.split()
                            ) + (f'<technical><fingering>{finger}</fingering></technical>' if finger else "") + "</notations>"
                            finger = ""
                        return (f'<note><pitch><step>D</step><octave>4</octave></pitch>'
                                f'<duration>1</duration>{marks}<voice>1</voice><type>quarter</type><staff>1</staff>'
                                + (f'<notations><technical><fingering>{finger}</fingering></technical></notations>' if finger else "")
                                + '</note>')
                    xml = ('<score-partwise version="3.1"><part-list><score-part id="P1">'
                           '<part-name>Piano</part-name></score-part></part-list><part id="P1">'
                           '<measure number="1"><attributes><divisions>1</divisions></attributes>'
                           + note('start', '2') + '</measure><measure number="2">'
                           + note('stop start') + '</measure><measure number="3">'
                           + note('stop') + note('', '4') + '</measure></part></score-partwise>')
                    input_dir, output_dir = Path(tmp) / "in", Path(tmp) / "out"
                    input_dir.mkdir()
                    (input_dir / "piece.musicxml").write_text(xml, encoding="utf-8")
                    report = PigFingeringConverter(ConverterOptions(
                        input_dir=input_dir, output_dir=output_dir, missing_fingering=mode
                    )).convert_directory()[0]
                    self.assertEqual(report.tied_continuations_merged, 2)
                    self.assertEqual(report.notes_missing_fingering, 0)
                    self.assertEqual((output_dir / "piece_fingering.txt").read_text().splitlines(), [
                        '0 0.000000 1.500000 D4 64 64 0 2',
                        '1 1.500000 2.000000 D4 64 64 0 4',
                    ])

    def test_note_velocities_are_converted_independently_with_defaults(self) -> None:
        cases = [
            ('dynamics="100" end-dynamics="50"', (90, 45)),
            ('dynamics="80"', (72, 23)),
            ('end-dynamics="60"', (81, 54)),
            ('dynamics="0" end-dynamics="0"', (0, 0)),
            ('dynamics="200" end-dynamics="300"', (127, 127)),
            ('dynamics="5" end-dynamics="75"', (5, 68)),
            ('', (81, 23)),
        ]
        for extension in (".musicxml", ".mxl"):
            for attributes, expected in cases:
                with self.subTest(extension=extension, attributes=attributes), tempfile.TemporaryDirectory() as tmp:
                    input_dir = Path(tmp) / "in"
                    output_dir = Path(tmp) / "out"
                    input_dir.mkdir()
                    xml = SIMPLE_MUSICXML.replace('<note>', f'<note {attributes}>', 1)
                    source = input_dir / ("piece" + extension)
                    if extension == ".mxl":
                        source.write_bytes(compressed_musicxml(xml))
                    else:
                        source.write_text(xml)
                    report = PigFingeringConverter(ConverterOptions(
                        input_dir=input_dir, output_dir=output_dir,
                        default_on_velocity=81, default_off_velocity=23,
                    )).convert_directory()[0]
                    self.assertEqual(report.converted_notes, 3)
                    rows = (output_dir / "piece_fingering.txt").read_text().splitlines()
                    self.assertEqual(tuple(map(int, rows[0].split()[4:6])), expected)
                    # Other chord notes do not inherit this note's velocities.
                    self.assertEqual(rows[1].split()[4:6], ["81", "23"])
                    self.assertEqual(rows[2].split()[4:6], ["81", "23"])

    def test_invalid_velocity_attributes_use_defaults_and_report_details(self) -> None:
        for value in ("bad", "-1", "NaN", "Infinity", ""):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp:
                input_dir = Path(tmp) / "in"
                output_dir = Path(tmp) / "out"
                input_dir.mkdir()
                xml = SIMPLE_MUSICXML.replace(
                    '<note>', f'<note dynamics="{value}" end-dynamics="50">', 1,
                )
                (input_dir / "piece.xml").write_text(xml)
                report = PigFingeringConverter(ConverterOptions(
                    input_dir=input_dir, output_dir=output_dir,
                )).convert_directory()[0]
                self.assertEqual(report.converted_notes, 3, report.details)
                row = (output_dir / "piece_fingering.txt").read_text().splitlines()[0]
                self.assertEqual(row.split()[4:6], ["64", "45"])
                self.assertTrue(any("invalid dynamics" in detail for detail in report.details))

    def test_invalid_release_velocity_does_not_discard_valid_onset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "in"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            xml = SIMPLE_MUSICXML.replace(
                '<note>', '<note dynamics="100" end-dynamics="bad">', 1,
            )
            (input_dir / "piece.mxl").write_bytes(compressed_musicxml(xml))
            report = PigFingeringConverter(ConverterOptions(
                input_dir=input_dir, output_dir=output_dir, default_off_velocity=37,
            )).convert_directory()[0]
            self.assertEqual(report.converted_notes, 3)
            row = (output_dir / "piece_fingering.txt").read_text().splitlines()[0]
            self.assertEqual(row.split()[4:6], ["90", "37"])
            self.assertTrue(any("invalid end-dynamics" in d for d in report.details))

    def test_compressed_musicxml_matches_plain_conversion(self) -> None:
        for xml in (SIMPLE_MUSICXML, SOUND_TEMPO_MUSICXML, METRONOME_TEMPO_MUSICXML):
            with self.subTest(xml=xml), tempfile.TemporaryDirectory() as tmp:
                input_dir = Path(tmp) / "in"
                output_dir = Path(tmp) / "out"
                input_dir.mkdir()
                (input_dir / "plain.musicxml").write_text(xml, encoding="utf-8")
                (input_dir / "compressed.MXL").write_bytes(compressed_musicxml(xml))

                reports = PigFingeringConverter(
                    ConverterOptions(input_dir=input_dir, output_dir=output_dir)
                ).convert_directory()

                self.assertEqual(len(reports), 2)
                self.assertEqual([r.converted_notes for r in reports], [3, 3])
                self.assertEqual(reports[0].tempo_used, reports[1].tempo_used)
                self.assertEqual(reports[0].tempo_source, reports[1].tempo_source)
                self.assertEqual(
                    (output_dir / "compressed_fingering.txt").read_text(),
                    (output_dir / "plain_fingering.txt").read_text(),
                )

    def test_mxl_missing_primary_score_has_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.mxl"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr(
                    "META-INF/container.xml",
                    '<container><rootfiles><rootfile full-path="missing.xml"/>'
                    '</rootfiles></container>',
                )
            with self.assertRaisesRegex(ValueError, "missing a required file"):
                read_musicxml_root(path)

    def test_converts_chords_staffs_and_substitutions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "in"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            (input_dir / "piece.musicxml").write_text(
                textwrap.dedent(SIMPLE_MUSICXML), encoding="utf-8"
            )

            options = ConverterOptions(input_dir=input_dir, output_dir=output_dir)
            reports = PigFingeringConverter(options).convert_directory()

            self.assertEqual(len(reports), 1)
            self.assertEqual(reports[0].total_notes, 3)
            self.assertEqual(reports[0].converted_notes, 3)
            self.assertEqual(reports[0].skipped_rests, 1)
            self.assertEqual(reports[0].substitutions_detected, 1)

            output_lines = (output_dir / "piece_fingering.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual(
                output_lines,
                [
                    "0 0.000000 0.500000 C4 64 64 0 1",
                    "1 0.000000 0.500000 E4 64 64 0 3",
                    "2 0.500000 1.000000 C3 64 64 1 -3_-1",
                ],
            )

    def test_validate_only_writes_report_without_txt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "in"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            (input_dir / "piece.musicxml").write_text(
                textwrap.dedent(SIMPLE_MUSICXML), encoding="utf-8"
            )

            options = ConverterOptions(
                input_dir=input_dir, output_dir=output_dir, validate_only=True
            )
            PigFingeringConverter(options).convert_directory()

            self.assertFalse((output_dir / "piece_fingering.txt").exists())
            self.assertTrue((output_dir / "validation" / "piece.validation.txt").exists())

    def test_missing_fingering_defaults_to_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "in"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            (input_dir / "piece.musicxml").write_text(
                textwrap.dedent(MISSING_FINGER_MUSICXML), encoding="utf-8"
            )

            options = ConverterOptions(
                input_dir=input_dir,
                output_dir=output_dir,
            )
            report = PigFingeringConverter(options).convert_directory()[0]

            self.assertEqual(report.notes_missing_fingering, 1)
            self.assertEqual(report.chord_notes_without_individual_fingering, 1)
            output_lines = (output_dir / "piece_fingering.txt").read_text(encoding="utf-8").splitlines()
            self.assertIn("1 0.000000 0.500000 E4 64 64 0 0", output_lines)

    def test_invalid_fingering_is_unknown_or_skipped(self) -> None:
        for mode in ("zero", "skip"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                input_dir = Path(tmp) / "in"
                output_dir = Path(tmp) / "out"
                input_dir.mkdir()
                xml = SIMPLE_MUSICXML.replace("<fingering>3</fingering>", "<fingering>9</fingering>")
                (input_dir / "piece.musicxml").write_text(textwrap.dedent(xml), encoding="utf-8")
                report = PigFingeringConverter(ConverterOptions(
                    input_dir=input_dir, output_dir=output_dir, missing_fingering=mode
                )).convert_directory()[0]
                self.assertEqual(report.invalid_finger_labels, 1)
                output = (output_dir / "piece_fingering.txt").read_text(encoding="utf-8")
                self.assertEqual(" E4 64 64 0 0" in output, mode == "zero")
                self.assertEqual(" E4 " in output, mode == "zero")

    def test_uses_musicxml_sound_tempo_when_tempo_is_omitted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "in"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            (input_dir / "piece.musicxml").write_text(
                textwrap.dedent(SOUND_TEMPO_MUSICXML), encoding="utf-8"
            )

            report = PigFingeringConverter(
                ConverterOptions(input_dir=input_dir, output_dir=output_dir)
            ).convert_directory()[0]

            self.assertEqual(report.tempo_used, 60.0)
            self.assertEqual(report.tempo_source, "MusicXML")
            output_lines = (output_dir / "piece_fingering.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual(output_lines[2], "2 1.000000 2.000000 C3 64 64 1 -3_-1")

    def test_uses_musicxml_metronome_tempo_when_sound_tempo_is_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "in"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            (input_dir / "piece.musicxml").write_text(
                textwrap.dedent(METRONOME_TEMPO_MUSICXML), encoding="utf-8"
            )

            report = PigFingeringConverter(
                ConverterOptions(input_dir=input_dir, output_dir=output_dir)
            ).convert_directory()[0]

            self.assertEqual(report.tempo_used, 60.0)
            self.assertEqual(report.tempo_source, "MusicXML")
            output_lines = (output_dir / "piece_fingering.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual(output_lines[2], "2 1.000000 2.000000 C3 64 64 1 -3_-1")

    def test_uses_musicxml_dotted_metronome_tempo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "in"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            (input_dir / "piece.musicxml").write_text(
                textwrap.dedent(DOTTED_METRONOME_TEMPO_MUSICXML), encoding="utf-8"
            )

            report = PigFingeringConverter(
                ConverterOptions(input_dir=input_dir, output_dir=output_dir)
            ).convert_directory()[0]

            self.assertEqual(report.tempo_used, 60.0)
            self.assertEqual(report.tempo_source, "MusicXML")
            output_lines = (output_dir / "piece_fingering.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual(output_lines[2], "2 1.000000 2.000000 C3 64 64 1 -3_-1")

    def test_tempo_option_overrides_musicxml_tempo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "in"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            (input_dir / "piece.musicxml").write_text(
                textwrap.dedent(SOUND_TEMPO_MUSICXML), encoding="utf-8"
            )

            report = PigFingeringConverter(
                ConverterOptions(input_dir=input_dir, output_dir=output_dir, tempo=120.0)
            ).convert_directory()[0]

            self.assertEqual(report.tempo_used, 120.0)
            self.assertEqual(report.tempo_source, "--tempo override")
            output_lines = (output_dir / "piece_fingering.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual(output_lines[2], "2 0.500000 1.000000 C3 64 64 1 -3_-1")

    def test_infers_hands_from_two_part_exports_without_staff_tags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "in"
            output_dir = Path(tmp) / "out"
            input_dir.mkdir()
            (input_dir / "piece.musicxml").write_text(
                textwrap.dedent(TWO_PART_MUSICXML), encoding="utf-8"
            )

            options = ConverterOptions(input_dir=input_dir, output_dir=output_dir)
            report = PigFingeringConverter(options).convert_directory()[0]

            self.assertEqual(report.ambiguous_staff_hand, 0)
            output_lines = (output_dir / "piece_fingering.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual(
                output_lines,
                [
                    "0 0.000000 0.500000 G4 64 64 0 5",
                    "1 0.000000 0.500000 G2 64 64 1 -5",
                ],
            )


if __name__ == "__main__":
    unittest.main()
