#!/usr/bin/env python3
"""P3 staff view: score code -> MusicXML (music21) -> SVG pages (Verovio).

Usage:
    .venv\\Scripts\\python.exe tools\\build_staff.py --id clean01

Reads  曲目/<id>/60_score_code.json (+ 41_structure.json for the key)
Writes 曲目/<id>/43_score_hands.musicxml
       曲目/<id>/60_staff_pages.json   (list of SVG strings for the page)

This is the P3 v1 staff view.  The quantized score is stored with
music21 at exact tick/480 quarter lengths, then engraved by Verovio.
For readability the two staves are split by pitch at MIDI 60 (C4): this is
a DISPLAY split only, not the independently estimated left/right hand assignment.  No VexFlow
runtime is needed in the final page.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _verovio_resource_path() -> Path:
    """Verovio on Windows fails to load its fonts from the Chinese project path.

    Copy the packaged font/data folder to an ASCII temporary path and point
    the toolkit there explicitly.  (This is only a build-time detail.)
    """
    import verovio

    src = Path(verovio.__file__).resolve().parent / "data"
    # ``tempfile.gettempdir()`` may silently fall back to the current project
    # directory when the system temp is temporarily unwritable (for example
    # under a restricted process sandbox).  This project path contains Chinese
    # characters, which makes Verovio fail to load its fonts.  Prefer explicit
    # ASCII temp/cache roots and never trust a directory just because its
    # top-level Bravura.xml happens to exist.
    expected = {p.relative_to(src): p.stat().st_size for p in src.rglob("*") if p.is_file()}

    def complete(path: Path) -> bool:
        try:
            if not str(path).isascii() or not path.is_dir():
                return False
            return all((path / rel).is_file() and (path / rel).stat().st_size == size
                       for rel, size in expected.items())
        except OSError:
            return False

    candidates: list[Path] = []
    override = os.environ.get("SONORA_VEROVIO_DATA_DIR", "")
    if override:
        candidates.append(Path(override))
    for name in ("TEMP", "TMP"):
        raw = os.environ.get(name, "")
        if raw:
            candidates.append(Path(raw) / "dsh_verovio_data_v641")
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        candidates.append(Path(local) / "Sonora" / "cache" / "verovio_data_v641")
    # A Unicode Windows profile (e.g. C:\Users\张三\AppData\Local\Temp) cannot
    # be passed to Verovio directly.  The Public/ProgramData roots are normally
    # writable by ordinary users and have ASCII locations on standard Windows.
    for name in ("PUBLIC", "PROGRAMDATA"):
        raw = os.environ.get(name, "")
        if raw:
            candidates.append(Path(raw) / "Sonora" / "cache" / "verovio_data_v641")
    candidates.append(Path(tempfile.gettempdir()) / "dsh_verovio_data_v641")

    seen: set[str] = set()
    errors: list[str] = []
    for dst in candidates:
        key = str(dst).lower()
        if key in seen:
            continue
        seen.add(key)
        if not str(dst).isascii():
            errors.append(f"{dst}: 路径含非 ASCII 字符")
            continue
        if complete(dst):
            return dst
        staging = dst.with_name(dst.name + f".new-{os.getpid()}")
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if staging.exists():
                shutil.rmtree(staging)
            shutil.copytree(src, staging)
            # Atomic on the same volume; retry after removing a stale partial
            # directory if another process left an incomplete cache.
            try:
                os.replace(staging, dst)
            except OSError:
                if dst.exists():
                    shutil.rmtree(dst)
                os.replace(staging, dst)
            if complete(dst):
                return dst
            errors.append(f"{dst}: 复制后校验不完整")
        except OSError as exc:
            errors.append(f"{dst}: {exc}")
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
    raise RuntimeError("无法准备 ASCII Verovio 字体缓存：" + "；".join(errors))


def build_guitar_musicxml(score_doc: dict, structure: dict, out_path: Path) -> dict:
    """One octave-transposing guitar treble staff (sounding pitch = written - 12).

    Every note is written one octave higher than its sounding MIDI (for example
    sounding E4 / MIDI 64 -> written E5), under Treble8vbClef (MusicXML G clef
    with clef-octave-change -1).  Each note also carries standard MusicXML
    technical string/fret data and a compact lyric label ``G2`` = G string,
    fret 2 (string letters follow standard tuning low E -> high e, and 0 is
    open).  This is one guitar staff, not the piano's treble+bass split.
    """
    from music21 import articulations, clef, instrument
    from music21 import key as m21key
    from music21 import metadata, meter, note, stream, tempo

    positions = (score_doc.get("guitar") or {}).get("positions") or []
    if len(positions) != len(score_doc["code"]):
        raise SystemExit("guitar staff needs one string/fret position per score event")
    part = stream.Part()
    part.id = "P1"
    part.insert(0, clef.Treble8vbClef())
    part.insert(0, instrument.Guitar())
    pickup_ticks = int(score_doc.get("pickupTicks") or 0)
    if pickup_ticks:
        pickup_ts = meter.TimeSignature(
            f"{pickup_ticks // score_doc['div']}/{score_doc['timeSigNum'][1]}")
        full_ts = meter.TimeSignature(score_doc["timeSig"])
        part.insert(0, pickup_ts)
        part.insert(pickup_ticks / float(score_doc["div"]), full_ts)
    else:
        part.insert(0, meter.TimeSignature(score_doc["timeSig"]))
    part.insert(0, tempo.MetronomeMark(number=float(score_doc["bpm"])))
    try:
        part.insert(0, m21key.Key(structure["key"]["tonic"], structure["key"]["mode"]))
    except Exception as exc:
        print(f"  [warn] could not add guitar key signature: {exc}")

    labels = ("E", "A", "D", "G", "B", "e")  # low E -> high e; same order as positions.string
    tick = 0
    for i, (dt, midi, dur, vel, _hand) in enumerate(score_doc["code"]):
        tick += int(dt)
        pos = positions[i]
        string_index, fret = int(pos["string"]), int(pos["fret"])
        if not (0 <= string_index < 6 and 0 <= fret <= 22):
            raise SystemExit(f"illegal guitar string/fret at event {i}: {string_index}/{fret}")
        n = note.Note(int(midi) + 12)  # written pitch, one octave above sounding
        n.quarterLength = int(dur) / float(score_doc["div"])
        try:
            n.volume.velocity = int(vel)
        except Exception:
            pass
        n.articulations.append(articulations.StringIndication(int(pos["stringNumber"])))
        n.articulations.append(articulations.FretIndication(fret))
        n.lyric = f"{labels[string_index]}{fret}"
        part.insert(tick / float(score_doc["div"]), n)

    part.makeNotation(inPlace=True)
    part.id = "P1"
    n_measures = len(part.getElementsByClass("Measure"))
    if n_measures < score_doc["measureCount"]:
        while len(part.getElementsByClass("Measure")) < score_doc["measureCount"]:
            extra = stream.Measure(number=len(part.getElementsByClass("Measure")) + 1)
            extra.append(note.Rest(quarterLength=score_doc["timeSigNum"][0] * 4.0 /
                                   score_doc["timeSigNum"][1]))
            part.append(extra)
        n_measures = len(part.getElementsByClass("Measure"))
    if n_measures != score_doc["measureCount"]:
        raise SystemExit(f"guitar staff layout count mismatch: measures {n_measures}")
    # Do not compare part.recurse().notes here: makeNotation splits a note at
    # barlines with ties, so a 60-note score can contain 65 tied note objects.
    # The input loop above already verified exactly one inserted note per code.

    score = stream.Score()
    score.insert(0, metadata.Metadata(title=score_doc.get("title", ""),
                                      composer=score_doc.get("artist", "")))
    score.insert(0, part)
    score.write("musicxml", fp=str(out_path))
    xml_text = out_path.read_text(encoding="utf-8")
    part_ids = re.findall(r'<score-part id="([^"]+)"', xml_text)
    if len(part_ids) == 1 and part_ids[0] != "P1":
        xml_text = xml_text.replace(f'id="{part_ids[0]}"', 'id="P1"')
        out_path.write_text(xml_text, encoding="utf-8")
    return {"notes": score_doc["noteCount"], "treble": score_doc["noteCount"], "bass": 0,
            "clef": "Treble8vb", "writtenPitchOffset": 12, "displaySplitPitch": None}


def build_musicxml(score_doc: dict, structure: dict, out_path: Path) -> dict:
    from music21 import clef
    from music21 import duration as m21duration
    from music21 import key as m21key
    from music21 import metadata, meter, note, stream, tempo
    from music21.layout import StaffGroup

    top = stream.Part()
    bottom = stream.Part()
    top.id = "P1"
    bottom.id = "P2"
    top.insert(0, clef.TrebleClef())
    bottom.insert(0, clef.BassClef())
    pickup_ticks = int(score_doc.get("pickupTicks") or 0)
    if pickup_ticks:
        pickup_ts = meter.TimeSignature(
            f"{pickup_ticks // score_doc['div']}/{score_doc['timeSigNum'][1]}")
        full_ts = meter.TimeSignature(score_doc["timeSig"])
        top.insert(0, pickup_ts)
        bottom.insert(0, pickup_ts)
        top.insert(pickup_ticks / float(score_doc["div"]), full_ts)
        bottom.insert(pickup_ticks / float(score_doc["div"]), full_ts)
    else:
        top.insert(0, meter.TimeSignature(score_doc["timeSig"]))
    top.insert(0, tempo.MetronomeMark(number=float(score_doc["bpm"])))
    try:
        top.insert(0, m21key.Key(structure["key"]["tonic"], structure["key"]["mode"]))
        bottom.insert(0, m21key.Key(structure["key"]["tonic"], structure["key"]["mode"]))
    except Exception as exc:
        print(f"  [warn] could not add key signature: {exc}")

    tick = 0
    n_top = n_bottom = 0
    ornaments = score_doc.get("ornaments") or {}
    event_ids = score_doc.get("eventIds") or []
    for i, (dt, midi, dur, vel, hand) in enumerate(score_doc["code"]):
        tick += int(dt)
        n = note.Note(int(midi))
        ornament = ornaments.get(event_ids[i]) if i < len(event_ids) else None
        if isinstance(ornament, dict) and ornament.get("kind") == "grace":
            # Real MusicXML grace note: zero measured duration, slash flag and
            # attached to the principal that follows. The code tick gap only
            # gives the roll/MIDI a short visible/audible lead-in.
            n.duration = m21duration.GraceDuration()
        else:
            n.quarterLength = int(dur) / float(score_doc["div"])
        try:
            n.volume.velocity = int(vel)
        except Exception:
            pass
        if int(midi) >= 60:
            top.insert(tick / float(score_doc["div"]), n)
            n_top += 1
        else:
            bottom.insert(tick / float(score_doc["div"]), n)
            n_bottom += 1

    # makeNotation isolates overlapping notes into voices, splits at barlines
    # with ties, and fills rests.  makeMeasures/makeRests alone would lose the
    # polyphonic note relationships when MusicXML is written.
    for part in (top, bottom):
        part.makeNotation(inPlace=True)
    # makeNotation can regenerate ids; set stable ones again before writing.
    top.id = "P1"
    bottom.id = "P2"

    # makeNotation drops trailing silent measures independently for each
    # staff.  A short selected interval can leave the treble line complete
    # but the bass line with a shorter final bar (for example 3 vs 2 measures).
    # Pad BOTH staves to the same grid, taking any overhang into account.
    top_measures = len(top.getElementsByClass("Measure"))
    bottom_measures = len(bottom.getElementsByClass("Measure"))
    target_measures = max(int(score_doc["measureCount"]), top_measures, bottom_measures)
    for part in (top, bottom):
        while len(part.getElementsByClass("Measure")) < target_measures:
            extra = stream.Measure(number=len(part.getElementsByClass("Measure")) + 1)
            extra.append(note.Rest(quarterLength=score_doc["timeSigNum"][0] * 4.0 /
                                   score_doc["timeSigNum"][1]))
            part.append(extra)
    n_measures = len(top.getElementsByClass("Measure"))
    if n_measures != target_measures or len(bottom.getElementsByClass("Measure")) != target_measures:
        raise SystemExit(f"top/bottom staves have different measure counts: top {top_measures}, bottom {bottom_measures}")
    if n_measures < int(score_doc["measureCount"]) or n_top + n_bottom != score_doc["noteCount"]:
        raise SystemExit(f"staff layout count mismatch: measures {n_measures}, notes {n_top}+{n_bottom}")

    score = stream.Score()
    score.insert(0, metadata.Metadata(title=score_doc.get("title", ""),
                                      composer=score_doc.get("artist", "")))
    score.insert(0, top)
    score.insert(0, bottom)
    staff_group = StaffGroup([top, bottom])
    staff_group.symbol = "brace"
    score.insert(0, staff_group)
    score.write("musicxml", fp=str(out_path))
    # music21 10.5.2 ignores Part.id and writes random 32-hex part ids. Replace
    # them in order with P1/P2 so the MusicXML is byte-stable across runs.
    xml_text = out_path.read_text(encoding="utf-8")
    part_ids = re.findall(r'<score-part id="([^"]+)"', xml_text)
    if len(part_ids) == 2:
        for i, old in enumerate(part_ids, 1):
            xml_text = xml_text.replace(f'id="{old}"', f'id="P{i}"')
        out_path.write_text(xml_text, encoding="utf-8")
    return {"treble": n_top, "bass": n_bottom, "displaySplitPitch": 60}


def render_svg_pages(musicxml_path: Path, page_count_out: dict) -> list[str]:
    import verovio

    tk = verovio.toolkit(False)
    if not tk.setResourcePath(str(_verovio_resource_path())):
        raise SystemExit("could not initialise Verovio resources")
    # A fixed xmlIdSeed is required for reproducible SVG ids/bytes.
    tk.setOptions({"inputFrom": "musicxml", "xmlIdSeed": 20261218})
    ok = tk.loadData(musicxml_path.read_text(encoding="utf-8"))
    if not ok:
        raise SystemExit(f"Verovio could not load {musicxml_path}")
    tk.setOptions({
        "pageWidth": 2100,
        "scale": 55,
        "adjustPageHeight": True,
        "pageMarginTop": 30,
        "pageMarginBottom": 30,
        "pageMarginLeft": 40,
        "pageMarginRight": 40,
        "svgViewBox": True,
    })
    tk.redoLayout()
    n = int(tk.getPageCount())
    page_count_out["pages"] = n
    return [tk.renderToSVG(i) for i in range(1, n + 1)]


def main() -> int:
    parser = argparse.ArgumentParser(description="Build staff SVG pages from score code.")
    parser.add_argument("--id", default="clean01")
    args = parser.parse_args()
    folder = ROOT / "曲目" / args.id
    score_doc = json.loads((folder / "60_score_code.json").read_text(encoding="utf-8"))
    structure = json.loads((folder / "41_structure.json").read_text(encoding="utf-8"))

    xml_path = folder / "43_score_hands.musicxml"
    guitar_mode = score_doc.get("transcriptionMode") == "guitar"
    if guitar_mode:
        split_info = build_guitar_musicxml(score_doc, structure, xml_path)
    else:
        split_info = build_musicxml(score_doc, structure, xml_path)
    info: dict = {}
    pages = render_svg_pages(xml_path, info)
    out = {
        "schemaVersion": "2.1",
        "id": args.id,
        "source": "43_score_hands.musicxml",
        "renderer": "Verovio 6.4.1 (build-time; MusicXML from music21 10.5.2)",
        "pageCount": info["pages"],
        "pages": pages,
        "displaySplitPitch": split_info["displaySplitPitch"],
        "displaySplitNote": "Display-only treble/bass split at MIDI 60 (C4); it is not the rule-based left/right hand estimate.",
        "notesOnTop": split_info["treble"],
        "notesOnBottom": split_info["bass"],
    }
    if guitar_mode:
        out.update({
            "transcriptionMode": "guitar",
            "staffKind": "guitar_octave_transposing_treble",
            "clef": "Treble8vb",
            "writtenPitchOffsetSemitones": 12,
            "soundingPitchNote": "实际发声音高；谱面按吉他惯例高写一个八度（+12 半音），使用高音谱号下方带 8 的 Treble8vb 谱号。",
            "annotationNote": "每个音下方的小字是弦名+品：G2 = G弦2品，0 为空弦；同一数据也写入 MusicXML technical string/fret。",
            "displaySplitPitch": None,
            "displaySplitNote": "Guitar staff: one octave-transposing treble clef, no piano treble/bass pitch split.",
            "notesOnTop": split_info["notes"], "notesOnBottom": 0,
            "guitar": {
                "tuning": score_doc["guitar"].get("tuning"),
                "stringLabelsLowToHigh": ["E", "A", "D", "G", "B", "e"],
                "annotation": "string_letter+dot+fret; 0 means open; high e is lowercase",
            },
        })
    (folder / "60_staff_pages.json").write_text(
        json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{args.id}: wrote {xml_path.name} ({xml_path.stat().st_size} bytes)")
    if guitar_mode:
        print(f"  guitar staff: {split_info['notes']} notes, Treble8vb (written +12 semitones), string+fret lyrics")
    else:
        print(f"  display split at MIDI 60: top {split_info['treble']} notes, bottom {split_info['bass']} notes (not hand)")
    print(f"  rendered {info['pages']} SVG page(s), total {sum(len(p) for p in pages)} chars -> 60_staff_pages.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
