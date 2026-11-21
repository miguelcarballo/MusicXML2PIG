# MusicXML to PIG Fingering TXT

This tool converts MusicXML files into symbolic piano
fingering TXT files compatible with the PIG Dataset fingering text format.
"Symbolic" means the converter works with score-level note events, pitch
spellings, timings, staff/hand assignment, and fingering labels rather than
audio or expressive MIDI performance data.

MusicXML files can come from any notation program that exports the required
score data. The converter expects score-partwise MusicXML with pitches,
durations, staff/hand information, and per-note fingering labels. Exported
content can vary between programs, so inspect the validation report and
piano-roll preview after conversion. The MuseScore instructions below are
one example of preparing a score.

PIG Dataset reference: https://beam.kisarazu.ac.jp/saito/research/PianoFingeringDataset/

Each output note line has exactly eight whitespace-separated fields:

```text
(note_id) (onset_time) (offset_time) (spelled_pitch) (onset_velocity) (offset_velocity) (channel) (finger_number)
```

Column meanings:

```text
note_id          Sequential integer note id within the file, starting at 0
onset_time       Note start time in seconds
offset_time      Note end time in seconds
spelled_pitch    Scientific pitch spelling, for example C4, F#3, or Bbb2
onset_velocity   Required PIG velocity field; defaults to 64 when unavailable
offset_velocity  Required PIG release velocity field; defaults to 64 when unavailable
channel          0 for right hand, 1 for left hand
finger_number    1..5 for right hand, -1..-5 for left hand, substitutions allowed
```

The velocity columns are included because this PIG TXT format requires them.
When a note has `dynamics` or `end-dynamics` attributes, the converter uses
those values for onset or release velocity, respectively. MusicXML expresses
these as percentages of a reference velocity of 90, so `dynamics="100"`
becomes velocity 90 and `end-dynamics="50"` becomes velocity 45. Values are
rounded to the nearest integer (halves upward) and capped at 127. Zero is
preserved. Each missing or invalid attribute uses its own configured default
(64 unless changed); invalid values are listed in the validation report.

This reads explicit per-note playback attributes. It does not infer velocity
from printed dynamic markings such as `p` or `f`, or from `<sound dynamics>`
directions. See the [MusicXML note specification](https://www.w3.org/2021/06/musicxml40/musicxml-reference/elements/note/).

The converter is for symbolic fingering data, not MIDI generation. Timing is
derived from MusicXML quarter lengths. By default, the converter reads the
first tempo it can find in the MusicXML file and falls back to 120 BPM only
when no readable tempo is present.

## Install

Use Python 3. Required Python packages are listed in `requirements.txt`.

```bash
python3 -m pip install -r requirements.txt
```

## Prepare Fingerings

In your notation program, attach fingering labels to individual notes and
ensure they are included in the MusicXML export. Use `1` through `5`, or
underscore notation such as `3_1` for finger substitutions.

### Example: Enter Fingerings In MuseScore

1. Open the score in MuseScore.
2. Select a note.
3. Add a fingering from the palette, or use MuseScore's fingering text entry.
4. Use labels `1`, `2`, `3`, `4`, or `5`.
5. For finger substitutions, enter underscore notation such as `3_1`.

Right-hand notes should be on staff 1. Left-hand notes should be on staff 2.
The converter writes right-hand fingers as positive values and left-hand
fingers as negative values, so staff 2 `3_1` becomes `-3_-1`.

For chords, add fingering to each note head that needs a line in the output.
Chord notes without individual fingering are called out in the validation
report.

## Export MusicXML

Use your notation program's MusicXML export option and save a `.musicxml`,
`.xml`, or compressed `.mxl` file in your input folder. Check that the export
includes the fingering annotations.

### Example: Export From MuseScore

1. Open the finished MuseScore file.
2. Choose `File > Export`.
3. Select `MusicXML`, `Compressed MusicXML`, or `Uncompressed MusicXML`.
4. Save the exported `.musicxml`, `.xml`, or `.mxl` file into your input folder.

Compressed `.mxl` files are read directly; there is no need to unzip them first.


## Run The Web App Locally

The Flask web app gives you two browser workflows:

```text
MusicXML upload -> PIG TXT + validation report + embedded piano-roll HTML
PIG TXT upload  -> embedded piano-roll HTML
```

Start it with:

```bash
python3 app.py
```

Then open this local development URL on the same computer:

```text
http://127.0.0.1:5000
```

`127.0.0.1` means "this computer". It is useful for local testing, but it is not the public website URL. For public access, deploy the app with Render or another Python web host.

The MusicXML form accepts `.musicxml`, `.xml`, and compressed `.mxl` files. The PIG visualizer form accepts `.txt` files. Both forms can optionally create MIDI files. Web outputs are stored under `web_runs/`, with one isolated folder per upload batch. Old web jobs are cleaned automatically; by default, generated files are kept for 24 hours.

Select one or many MusicXML files in the same upload. Each score keeps its own PIG TXT file. On the results page:

- **Download all PIG TXT (ZIP)** bundles only converted score TXT files, without validation reports.
- **Download all results (ZIP)** includes TXT files, validation reports, piano-roll HTML, and optional MIDI.
- For a batch, the results table shows each score's status and individual downloads. Use **Score to preview** and **Show score**, or a row's **Preview** link, to switch the piano roll.

A failed file does not stop the other scores. Names that would collide receive suffixes such as `_2` and `_3`; the results table shows the saved name. Settings apply to all uploaded files, with tempo detected separately for each score unless overridden. The upload size limit applies to the entire batch.

Useful web environment variables:

```text
MAX_UPLOAD_MB=20              # maximum upload size in MB
WEB_JOB_RETENTION_HOURS=24    # how long generated web jobs are kept
WEB_STORAGE_ROOT=web_runs     # folder for temporary web uploads/results
```

## Deploy On Render

This repository includes `render.yaml` for a Render web service. The production start command is:

```bash
gunicorn app:app
```

Recommended GitHub + Render workflow:

1. Create a GitHub repository, for example `MusicXML2PIG`.
2. Push this project to that repository.
3. In Render, choose `New > Web Service` and connect the GitHub repo.
4. Use the included `render.yaml`, or set these manually:

```text
Build Command: pip install -r requirements.txt
Start Command: gunicorn app:app
```

On Render free instances, the app can spin down after inactivity and generated local files can disappear when the service restarts or spins down. Users should download results immediately. For long-term saved jobs, use persistent storage outside the app filesystem.

Before publishing for the scientific community, choose a license and add citation metadata such as `CITATION.cff`.

## One-Step Convert And Visualize

For the normal workflow, run the full pipeline. It converts every MusicXML file to PIG TXT and creates an HTML piano-roll verifier for each result.

```bash
python3 convert_and_visualize.py \
  --input_dir data/musicxml
```

This writes to `./output` by default:

```text
output/pig_txt/example.txt
output/pig_txt/example.validation.txt
output/visualizations/example.html
```

Use `--output_dir data/output` if you want a different root output folder.

The command already processes all supported files directly inside the input folder. Existing output folders stay the same. To also collect all PIG TXT files from the current run in one ZIP, add `--zip`:

```bash
python3 convert_and_visualize.py --input_dir data/musicxml --zip
```

This adds `output/pig_txt.zip` containing only score TXT files. Validation reports remain alongside their TXT files in `output/pig_txt/`. Files with conflicting base names receive distinct suffixes so every score keeps its own outputs.

Add `--midi` when you also want a MIDI listening file:

```bash
python3 convert_and_visualize.py \
  --input_dir data/musicxml \
  --midi
```

## Run Only The Converter

Use the converter directly when you only need PIG TXT files and validation reports.

```bash
python3 convert_musicxml_to_pig.py \
  --input_dir data/musicxml \
  --output_dir data/pig_txt
```

Useful options for the converter and pipeline:

```text
--tempo 120              # optional override; otherwise auto-detected from MusicXML
--fallback_tempo 120     # used only when MusicXML has no readable tempo
--default_on_velocity 64 # default PIG value when performance velocity is unavailable
--default_off_velocity 64 # default PIG value when release velocity is unavailable
--validate_only
--missing_fingering skip
--missing_fingering zero
--midi                  # pipeline/visualizer: also write MIDI files
--zip                   # pipeline: bundle current-run PIG TXT in pig_txt.zip
--no_html               # pipeline/visualizer: skip HTML output
```

By default, notes with missing or invalid fingering are kept with
`finger_number=0`, meaning unknown fingering. The validation report counts
missing and invalid labels separately. Use `--missing_fingering skip` to omit
these notes. Treat 0 as unknown when filtering or evaluating fingerings, and
mask it from fingering loss and accuracy calculations. Each validation report also lists the tempo used and whether
it came from MusicXML, `--tempo`, or the fallback tempo.

The fallback tempo is not used when the MusicXML contains a readable tempo; it
only gives the converter a safe way to turn quarter-note offsets into seconds
when the export has no tempo marking. The default velocity values fill required
PIG TXT fields only when the corresponding per-note velocity attribute is
missing or invalid. Changing a default does not override a valid velocity
provided by the source note.

## Output

For each input file, the converter writes:

```text
example.txt
example.validation.txt
```

The TXT file uses the same base filename as the MusicXML file.

## Inspect Validation Reports

Each validation report includes:

```text
total notes
converted notes
skipped rests
notes missing fingering
notes with ambiguous staff/hand
invalid finger labels
chord notes without individual fingering
substitutions detected
```

If a note cannot be converted, the report includes details such as part,
measure, offset, pitch, and staff. Start by fixing missing staff values,
missing fingerings, and invalid labels in your notation program, then export MusicXML again.


## Visualize Existing PIG TXT Results

Use `visualize_pig_txt.py` directly when you already have a PIG fingering TXT file and only want to create the verifier. MIDI output is optional.

```bash
python3 visualize_pig_txt.py \
  --input examples/001-1_fingering.txt \
  --output_dir pig_visualizations
```

This writes:

```text
pig_visualizations/001-1_fingering.html
```

Add `--midi` when you also want a playable MIDI file for quick listening checks. The HTML file keeps the piano-roll style from the local `piano_roll` templates and shows note timing, pitch, hand, and fingering labels. Right-hand labels stay positive, such as `4` or `4_1`, while left-hand labels preserve the PIG minus signs, such as `-4` or `-4_-1`. Finger colors are shared between hands, so `4` and `-4` use the same color while the sign identifies the hand.


## Project Layout

```text
app.py                         # Flask web UI
convert_and_visualize.py       # One-step MusicXML -> PIG TXT -> verifier HTML
convert_musicxml_to_pig.py     # MusicXML folder -> PIG TXT files
visualize_pig_txt.py           # PIG TXT -> piano-roll HTML verifier, optional MIDI
template_renderer.py           # Minimal Jinja2 renderer for the verifier
piano_roll/                    # Template, CSS, and JS for the verifier HTML
web/templates/                 # Flask page templates
web/static/                    # Flask UI styles
examples/                      # Small sample PIG TXT input
tests/                         # Unit tests for CLI tools and Flask app
```
