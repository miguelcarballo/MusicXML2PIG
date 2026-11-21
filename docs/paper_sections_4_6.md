# Manuscript draft: Data representation, characteristics, and quality

> **Scope of this draft:** The exercise inventory was supplied by the dataset creator. Conversion details describe the current MusicXML2PIG implementation. Corpus-wide note counts, annotation coverage, and completed human review have not been established here. The manuscript text below avoids claiming those results. Author completion notes follow Section 6 and should be removed before submission.

## 4. DATA REPRESENTATION

### 4.1 Input Representation

The dataset is prepared from annotated piano scores represented in MusicXML. MusicXML provides a structured interchange representation of music notation, allowing the preparation workflow to use exports from different notation applications rather than depending on a single application's native format. [MusicXML introduction](https://www.w3.org/2021/06/musicxml40/tutorial/introduction/)

MusicXML2PIG accepts uncompressed `.musicxml` and `.xml` files and compressed `.mxl` files. For compressed input, the primary score is located through the archive's `META-INF/container.xml` descriptor and read directly from the ZIP container. Compression therefore changes the file packaging without changing the note representation used by the converter. [MusicXML compressed-file specification](https://www.w3.org/2021/06/musicxml40/tutorial/compressed-mxl-files/)

The supported score structure is score-partwise MusicXML. The conversion uses note pitch, octave, chromatic alteration, duration, temporal position, staff information, and fingering annotations. Fingering labels are read from MusicXML `<fingering>` elements attached to individual notes. Labels `1`–`5` identify the thumb, index, middle, ring, and little finger, respectively. A substitution can be encoded as an ordered pair, such as `3_1`, or using multiple fingering elements with a substitution attribute. For chords, each note requiring an output annotation must carry its own fingering label.

Hand information is derived primarily from the score's staff assignment: staff 1 is interpreted as the right hand and staff 2 as the left hand. This convention must agree with the source score. Where staff information is absent, the converter can infer a hand from recognizable part-name markers or, for a score with exactly two parts, from their order. These are preparation conventions and inference rules, rather than an explicit physical-hand measurement.

The input may also contain per-note playback attributes. MusicXML's `dynamics` and `end-dynamics` attributes specify onset and release velocity, respectively, as percentages of a reference MIDI velocity of 90. Their presence is optional, and the values available in an export depend on the source application and score. [MusicXML note attributes](https://www.w3.org/2021/06/musicxml40/musicxml-reference/elements/note/)

### 4.2 MusicXML2PIG Conversion

MusicXML2PIG converts the annotated score into a deterministic sequence of note records. The implementation uses Python and music21 for a preliminary parsing check, followed by direct reading of selected MusicXML elements. Direct reading retains the staff and fingering information used by the conversion, including underscore-encoded substitutions. This check is a parsing check, rather than comprehensive XML schema validation or verification of musical correctness.

Temporal positions are reconstructed within each part from MusicXML durations and divisions. A duration expressed in divisions is converted to quarter-note units. The parser processes `backup` and `forward` elements to track overlapping voices, while chord notes share the onset of the preceding non-chord note. Rests advance the score position but do not become output rows.

For a note with onset position \(q_i\) and duration \(d_i\), both measured in quarter-note units, the output times in seconds are

\[
t_i^{\mathrm{on}} = \frac{60q_i}{T},
\qquad
t_i^{\mathrm{off}} = \frac{60(q_i+d_i)}{T},
\]

where \(T\) is the conversion tempo in quarter notes per minute. An explicit tempo option takes precedence. Otherwise, the converter selects the first positive `sound` tempo encountered; if none is available, it uses the first interpretable metronome marking, accounting for its beat unit and dots. When neither source supplies a tempo, the default fallback is 120 quarter notes per minute. The validation report records the tempo and its source. One tempo is applied to the whole file, so these times describe a score-derived timeline rather than a reconstructed expressive performance.

Pitch is serialized using its MusicXML step, integer chromatic alteration, and octave. For example, `C#4` and `Db4` remain distinct spellings even though they correspond to the same MIDI pitch. Hand and fingering are normalized together: right-hand labels remain positive, while left-hand labels receive a minus sign. Thus a left-hand substitution written as `3_1` becomes `-3_-1`.

For a valid per-note velocity percentage \(p\), the conversion is

\[
v = \left\lfloor \min(127, 0.9p) + 0.5 \right\rfloor.
\]

This maps the percentage representation to an integer in the MIDI range, rounds half values upward, and preserves zero. Onset and release are handled independently. A missing or invalid attribute uses its corresponding configured default, which is 64 unless changed; invalid attributes are recorded in the validation report. The converter does not infer velocities from printed dynamic markings or from `sound` dynamics directions.

Notes without a valid pitch or resolvable hand are excluded from the note output. Invalid fingering labels are also excluded and reported. By default, notes without fingering are omitted. An alternative configuration retains otherwise convertible notes with missing fingering as `0`, indicating an unspecified finger rather than an additional finger class.

The retained notes are sorted by onset time, hand channel, numerical pitch, and source order. Sequential integer note identifiers are then assigned from zero within each file. Consequently, identifiers refer to the exported note sequence and may change if the source score or conversion settings change.

The same conversion pipeline is accessible through the command line and a web interface. Multiple inputs remain separate exercises, each producing its own TXT file and validation report. Optional HTML piano rolls and MIDI files support inspection. Batch ZIP downloads collect the separate outputs without merging the pieces into a single note sequence; naming collisions are resolved with distinct filename suffixes.

### 4.3 Output Format and Compatibility

Each converted exercise is represented by a plain-text file containing one note per line and eight whitespace-separated fields. The structure follows the PIG-style piano-fingering representation, facilitating reuse with software that consumes this note-level format. The original PIG dataset also represents annotated pieces using text files containing note timing, pitch, and fingering information. [PIG dataset description](https://beam.kisarazu.ac.jp/saito/research/PianoFingeringDataset/)

| Field | Representation | Meaning |
| --- | --- | --- |
| `note_id` | Integer starting at `0` | Identifier unique within the exported exercise file |
| `onset_time` | Decimal seconds | Score-derived note start time |
| `offset_time` | Decimal seconds | Score-derived note end time |
| `spelled_pitch` | Pitch name, accidental, and octave | Pitch spelling, for example `C4`, `F#3`, or `Bb2` |
| `onset_velocity` | Integer, `0`–`127` | Converted per-note onset value or configured default |
| `offset_velocity` | Integer, `0`–`127` | Converted per-note release value or configured default |
| `channel` | `0` or `1` | Right-hand or left-hand assignment, respectively |
| `finger_number` | Signed finger label or substitution | Positive for the right hand and negative for the left hand; `0` can represent missing annotation when enabled |

The following lines illustrate the syntax; they are not measured excerpts from the new corpus:

```text
0 0.000000 0.500000 C4 90 45 0 1
1 0.000000 0.500000 C3 64 64 1 -5
2 0.500000 1.000000 D4 64 64 0 2
3 1.000000 1.500000 E4 64 64 0 3_1
```

Times are written to six decimal places. This precision is a serialization choice and does not imply microsecond measurement accuracy. Exercise identifiers, such as `C1-001` or `SC-013`, identify corpus entries; the integer `note_id` identifies a note only within its exercise. Pairing the exercise identifier with the local note identifier provides a corpus-level reference.

Compatibility here concerns the field structure and label conventions. It does not establish equivalence to the annotation procedures, performance timing, or evaluation splits of the original PIG dataset. External readers should be checked for their handling of substitutions, unspecified fingers, and any required file headers. The current converter writes note rows without a PIG version-comment header. The eight-column representation also omits much of the original score structure, including measure identifiers, voice labels, and layout; retaining the MusicXML sources enables later reinspection of these details.

## 5. DATA CHARACTERISTICS

The dataset inventory comprises 156 piano exercises organized into three principal groups: 82 Czerny–Germer studies, 50 scale exercises, and 24 arpeggio exercises. The Czerny–Germer group contains 50 exercises from Part I and 32 from Part II. The scale group includes major, natural minor, harmonic minor, melodic minor, and chromatic exercises. The arpeggio group contains major and minor exercises. Table 1 summarizes the identifiers and exercise counts.

**Table 1. Exercise inventory and identifier ranges.**

| Category | Identifiers | Exercises |
| --- | --- | ---: |
| Czerny–Germer, Part I | C1-001 to C1-050 | 50 |
| Czerny–Germer, Part II | C2-001 to C2-032 | 32 |
| Major scales | SC-001 to SC-012 | 12 |
| Natural minor scales | SC-013 to SC-024 | 12 |
| Harmonic minor scales | SC-025 to SC-036 | 12 |
| Melodic minor scales | SC-037 to SC-048 | 12 |
| Chromatic scales | SC-049 to SC-050 | 2 |
| Major arpeggios | AR-001 to AR-012 | 12 |
| Minor arpeggios | AR-013 to AR-024 | 12 |
| **Total** | — | **156** |

The unit of organization is the exercise, and the unit of annotation in the converted representation is the individual note. Exercise counts therefore describe the corpus inventory, not the number of note events or independent fingering decisions. Exercises can differ in length, register, rhythmic structure, and number of simultaneous notes; their contributions to a note-level training set need not be equal.

The collection focuses on pedagogical piano material. The scale and arpeggio categories provide structured sequences for studying recurring fingering patterns, while the Czerny–Germer studies supply an additional exercise context. This organization supports analyses by exercise family as well as by individual note. The supplied inventory alone does not establish a difficulty distribution, the key associated with each identifier, or the number of octaves and direction of each scale or arpeggio.

The representation supports hand-specific analysis through channels and signed fingering labels. It can also encode simultaneous notes, enharmonic pitch spellings, and finger substitutions when those features occur in the source annotations. These are representational capabilities; their prevalence in the released corpus must be measured separately. Corpus-wide summaries should distinguish exercise counts from total notes, annotated notes, hand balance, finger frequencies, substitution counts, pitch ranges, and the proportion of velocities filled by defaults.

Related technical exercises may share substantial melodic or fingering structure, including transposed or repeated patterns. Evaluation splits should therefore consider exercise families and related variants, rather than relying only on random note-level partitioning. Otherwise, training and test sets may contain near-duplicate patterns, making generalization results difficult to interpret. No particular train/validation/test split is assumed here.

## 6. DATA QUALITY AND LIMITATIONS

MusicXML2PIG provides automated diagnostics and inspection artifacts to support data preparation. For each input, the validation report records the number of parsed non-rest notes, converted notes, skipped rests, missing fingerings, ambiguous staff/hand assignments, invalid finger labels, chord notes without individual fingering, and detected substitutions. The counters can overlap: a missing fingering on a chord note, for example, contributes to more than one diagnostic category. These figures should not be added as if they were mutually exclusive error counts.

The report also records the selected tempo and localized diagnostic details, such as part, measure, pitch, staff, and score position. The HTML piano roll displays note timing, pitch, hand, and fingering, providing a way to compare exported events against the source score. Optional MIDI supports a listening check of the generated sequence. These facilities make conversion behavior reviewable, but successful parsing and visualization do not demonstrate that every source annotation is musically correct or that the entire corpus has undergone human verification.

Annotation coverage is a central quality consideration. The default omission of notes without fingering can produce a technically valid TXT file containing only part of the source exercise. A release intended to provide complete fingerings should therefore report source-note and exported-note counts and explain any omissions. If the `0` policy is used, unspecified labels should be distinguished from annotated finger classes during training and evaluation. Notes rejected because of invalid labels or unresolved hands also require review.

Hand assignment is another potential source of error. Staff position does not always identify the performing hand, particularly in passages involving hand crossing or cross-staff notation. Missing staff information may invoke part-name or part-order heuristics. Such passages should be checked against the intended fingering rather than accepted solely because the output contains a valid channel number.

The output preserves score-derived pitch and rhythm for supported constructs, but it is not a complete realization of MusicXML playback. Tempo changes, expressive timing, note-level attack/release timing adjustments, articulation-dependent durations, and pedal effects are not applied. Repeats are not unfolded into performed repetitions, and tied note segments are not merged into a single sustained event. Grace notes without an explicit duration receive zero duration in the raw parser. Scores containing these constructs, complex overlapping voices, or unequal chord durations warrant targeted checks before timing is used analytically. Fractional chromatic alterations are not faithfully supported by the current integer-based pitch conversion, so the pipeline should be restricted to conventional semitone-based pitch notation unless extended.

Velocity fields also require careful interpretation. A value read from MusicXML is a playback annotation supplied by the score export, not evidence of a measured keystroke. Missing values are replaced by configured defaults, and the TXT format does not mark whether an individual value was read or filled. Consequently, a value of 64 cannot by itself establish its provenance. Velocity should not be treated as recorded expressive performance data without additional source information.

Fingering labels represent the annotations provided in the input. The converter does not estimate their ergonomic suitability or determine whether they are optimal for a particular pianist. Alternative fingerings may depend on hand size, technique, tempo, and pedagogical objectives. Multiple fingering elements are not retained as a complete set of alternatives: the parser selects a label or a substitution according to its supported rules. Claims about annotation authority, annotator agreement, or the availability of alternative solutions must therefore be supported by the dataset's annotation protocol rather than inferred from the converted files.

Finally, the pedagogical focus limits claims about generalization to broader piano repertoire or expressive performances. Reproducible release documentation should identify the score editions and annotation sources, preserve exercise-to-file mappings, and record the converter version and conversion settings. Automated checks and human score comparisons should be reported separately, including the number of exercises reviewed and the corrections made. The present inventory and software behavior do not establish a corpus-wide annotation error rate.

---

## Author completion notes — remove before submission

The prose above describes the supplied inventory and current software. Before finalizing the paper, establish the following from the released files and preparation records:

- **Release inventory:** Confirm that all 156 exercises are present, and distinguish planned entries from successfully converted and released entries.
- **Annotation provenance:** State the source edition for each exercise group, who supplied or transcribed the fingerings, whether annotations are editorial or newly authored, and how alternatives and substitutions were resolved.
- **Preparation settings:** Record the MusicXML2PIG revision, relevant dependency versions, missing-fingering policy, tempo options, and onset/release defaults actually used. The software defaults described above are not confirmation of the settings used for the release.
- **Corpus statistics:** Measure total source and exported notes, annotation coverage, counts by hand and finger, substitution frequency, pitch range, exercise-length distribution, and prevalence of source-derived versus default velocities. Default-velocity provenance may require a separate audit of the MusicXML inputs.
- **Human review:** State the review protocol, reviewers, number of exercises inspected, disagreement resolution, and observed corrections. Do not describe a proposed review as already completed.
- **Exercise metadata:** Supply the key, register or octave span, direction, repetitions, and difficulty labels only where documented; do not infer them from identifier ranges.
- **Evaluation protocol:** Document any partitions and how related or transposed exercise variants are kept from leaking across splits.
- **Release materials:** Specify which MusicXML sources, TXT files, metadata, reports, and inspection artifacts will actually accompany the dataset.
- **Compatibility evidence:** Name the external PIG readers or analysis tools tested, if any. Internal format checks alone do not prove universal interoperability.

### Reference candidates

1. W3C Music Notation Community Group. *MusicXML 4.0: Introduction*. [Official tutorial](https://www.w3.org/2021/06/musicxml40/tutorial/introduction/).
2. W3C Music Notation Community Group. *MusicXML 4.0: Compressed .MXL Files*. [Official specification](https://www.w3.org/2021/06/musicxml40/tutorial/compressed-mxl-files/).
3. W3C Music Notation Community Group. *MusicXML 4.0: The note element*. [Official reference](https://www.w3.org/2021/06/musicxml40/musicxml-reference/elements/note/).
4. Nakamura, E., Saito, Y., and Yoshii, K. (2020). *Statistical Learning and Estimation of Piano Fingering*. Information Sciences, 517, 68–85. [Author-maintained PIG dataset page](https://beam.kisarazu.ac.jp/saito/research/PianoFingeringDataset/); [preprint](https://arxiv.org/abs/1904.10237).
