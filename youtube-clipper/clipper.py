"""YouTube-Clipper: macht aus langen Videos automatisch Shorts (9:16, mit Untertiteln).

Ablauf pro Video:
  1. Ton herausziehen (ffmpeg)
  2. Sprache in Text mit Zeitstempeln umwandeln (faster-whisper, lokal)
  3. Die besten Stellen suchen (Lautstärke, Sprechtempo, Satzgrenzen, Ausrufe, Fragen)
  4. Clips schneiden, ins Hochformat bringen, Untertitel einbrennen

Beispiele:
  python clipper.py "C:\\Videos\\folge1.mp4"
  python clipper.py "C:\\Videos" --clips 8 --layout crop
  python clipper.py --render "clips\\folge1\\clips.json"   (nach dem Bearbeiten neu schneiden)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv", ".flv"}
OUT_W, OUT_H = 1080, 1920


# ---------------------------------------------------------------- Hilfen

def die(msg: str) -> None:
    print(f"\nFEHLER: {msg}")
    sys.exit(1)


def _ffmpeg_dirs() -> list[Path]:
    """Übliche Installationsorte unter Windows (winget, choco, scoop, manuell)."""
    dirs: list[Path] = [Path(__file__).parent / "ffmpeg" / "bin", Path(__file__).parent]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs.append(Path(local) / "Microsoft" / "WinGet" / "Links")
        pkgs = Path(local) / "Microsoft" / "WinGet" / "Packages"
        if pkgs.is_dir():
            dirs += sorted(pkgs.glob("*FFmpeg*/*/bin"), reverse=True)
    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramData"), "C:\\"):
        if root:
            dirs += [Path(root) / "ffmpeg" / "bin", Path(root) / "chocolatey" / "bin"]
    home = Path.home()
    dirs += [home / "scoop" / "shims", home / "ffmpeg" / "bin"]
    return dirs


def need_ffmpeg() -> None:
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return
    for d in _ffmpeg_dirs():
        if (d / "ffmpeg.exe").exists() and (d / "ffprobe.exe").exists():
            os.environ["PATH"] = str(d) + os.pathsep + os.environ.get("PATH", "")
            print(f"ffmpeg gefunden in: {d}")
            return
    die("ffmpeg wurde nicht gefunden.\n"
        "Bitte zuerst installieren.bat starten (oder in der PowerShell:\n"
        "  winget install -e --id Gyan.FFmpeg\n"
        ") und danach clips_erstellen.bat noch einmal starten.")


def run(cmd: list[str], cwd: Path | None = None) -> None:
    res = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        tail = "\n".join(res.stderr.strip().splitlines()[-15:])
        die(f"ffmpeg ist fehlgeschlagen:\n{tail}")


def fmt_time(sec: float) -> str:
    """123.4 -> '2:03.4'"""
    sec = max(0.0, sec)
    h, rest = divmod(sec, 3600)
    m, s = divmod(rest, 60)
    if h >= 1:
        return f"{int(h)}:{int(m):02d}:{s:04.1f}"
    return f"{int(m)}:{s:04.1f}"


def parse_time(val) -> float:
    """Akzeptiert 83.5, '83.5', '1:23.5' oder '0:01:23.5'."""
    if isinstance(val, (int, float)):
        return float(val)
    parts = str(val).strip().replace(",", ".").split(":")
    try:
        total = 0.0
        for p in parts:
            total = total * 60 + float(p)
        return total
    except ValueError:
        die(f"Zeitangabe nicht verstanden: {val!r} (Beispiel: 1:23.5)")
        return 0.0


def probe(video: Path) -> tuple[int, int, float]:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height:stream_tags=rotate:format=duration",
         "-of", "json", str(video)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    if res.returncode != 0:
        die(f"Video kann nicht gelesen werden: {video}")
    info = json.loads(res.stdout)
    st = (info.get("streams") or [{}])[0]
    w, h = int(st.get("width", 1920)), int(st.get("height", 1080))
    if str(st.get("tags", {}).get("rotate", "0")) in ("90", "270", "-90"):
        w, h = h, w
    dur = float(info.get("format", {}).get("duration", 0) or 0)
    return w, h, dur


# ---------------------------------------------------------------- 1. Ton

def extract_audio(video: Path, wav: Path) -> None:
    print("  Ton wird herausgezogen ...")
    run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vn", "-ac", "1",
         "-ar", "16000", "-c:a", "pcm_s16le", str(wav)])


def loudness_per_second(wav: Path) -> list[float]:
    import numpy as np
    with wave.open(str(wav), "rb") as wf:
        rate = wf.getframerate()
        data = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    if data.size == 0:
        return []
    n = data.size // rate
    sec = data[: n * rate].astype(np.float32).reshape(n, rate)
    rms = np.sqrt((sec ** 2).mean(axis=1)) + 1.0
    return (20 * np.log10(rms)).tolist()


# ---------------------------------------------------------------- 2. Text

def transcribe(wav: Path, duration: float, model_name: str, lang: str | None,
               gpu: bool) -> list[dict]:
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        die("faster-whisper fehlt. Bitte installieren.bat ausführen.")
    device, ctype = ("cuda", "float16") if gpu else ("cpu", "int8")
    print(f"  Spracherkennung lädt (Modell '{model_name}', {device}) ...")
    print("  (beim allerersten Mal wird das Modell heruntergeladen, das dauert etwas)")
    model = WhisperModel(model_name, device=device, compute_type=ctype)
    segments, info = model.transcribe(str(wav), language=lang, word_timestamps=True,
                                      vad_filter=True, beam_size=5)
    print(f"  Erkannte Sprache: {info.language}")
    out, t0 = [], time.time()
    for seg in segments:
        words = [{"start": round(w.start, 2), "end": round(w.end, 2), "word": w.word}
                 for w in (seg.words or [])]
        out.append({"start": round(seg.start, 2), "end": round(seg.end, 2),
                    "text": seg.text.strip(), "words": words})
        if duration:
            pct = min(100, seg.end / duration * 100)
            print(f"\r  Transkription: {pct:5.1f} %  ({fmt_time(seg.end)} von "
                  f"{fmt_time(duration)}, {time.time() - t0:.0f} s)", end="", flush=True)
    print()
    return out


# ---------------------------------------------------------------- 3. Beste Stellen

EMPHASIS = re.compile(r"[!?]|\b(haha|wow|krass|unglaublich|wahnsinn|wichtig|geheimnis|"
                      r"niemand|nie|immer|fehler|trick|tipp|achtung|ehrlich|lach)", re.I)


def _z(values: list[float]) -> list[float]:
    if not values:
        return values
    mean = sum(values) / len(values)
    var = sum((v - mean) ** 2 for v in values) / len(values)
    sd = var ** 0.5 or 1.0
    return [(v - mean) / sd for v in values]


def find_highlights(segs: list[dict], loud: list[float], n_clips: int,
                    min_len: float, max_len: float) -> list[dict]:
    segs = [s for s in segs if s["text"]]
    cands = []
    for i, first in enumerate(segs):
        for j in range(i, len(segs)):
            start, end = first["start"], segs[j]["end"]
            dur = end - start
            if dur > max_len:
                break
            if dur < min_len:
                continue
            window = segs[i: j + 1]
            text = " ".join(s["text"] for s in window)
            words = sum(max(1, len(s["text"].split())) for s in window)
            gaps = [b["start"] - a["end"] for a, b in zip(window, window[1:])]
            sec = loud[int(start): max(int(start) + 1, int(end))] if loud else []
            cands.append({
                "start": start, "end": end, "text": text,
                "rate": words / dur,
                "loud": (sum(sec) / len(sec)) if sec else 0.0,
                "peak": (max(sec) - min(sec)) if sec else 0.0,
                "emph": len(EMPHASIS.findall(text)) / dur * 30,
                "pause": sum(g for g in gaps if g > 1.5),
                "clean_end": 1.0 if text.rstrip()[-1:] in ".!?" else 0.0,
                "clean_start": 1.0 if (i == 0 or segs[i - 1]["text"].rstrip()[-1:] in ".!?")
                else 0.0,
                "dur": dur,
            })
    if not cands:
        return []
    zr, zl, zp, ze = (_z([c[k] for c in cands]) for k in ("rate", "loud", "peak", "emph"))
    sweet = (min_len + max_len) / 2
    for c, a, b, p, e in zip(cands, zr, zl, zp, ze):
        c["score"] = (1.0 * a + 1.2 * b + 0.5 * p + 0.9 * e
                      + 0.8 * c["clean_start"] + 0.8 * c["clean_end"]
                      - 0.4 * c["pause"]
                      - 0.6 * abs(c["dur"] - sweet) / (max_len - min_len + 1))
    cands.sort(key=lambda c: c["score"], reverse=True)

    chosen: list[dict] = []
    for c in cands:
        if all(c["end"] + 2 <= o["start"] or c["start"] >= o["end"] + 2 for o in chosen):
            chosen.append(c)
        if len(chosen) >= n_clips:
            break
    chosen.sort(key=lambda c: c["start"])
    return [{"start": fmt_time(max(0.0, c["start"] - 0.2)), "end": fmt_time(c["end"] + 0.3),
             "score": round(c["score"], 2), "vorschau": c["text"][:160]} for c in chosen]


def find_action(loud: list[float], n_clips: int, min_len: float, max_len: float,
                segs: list[dict]) -> list[dict]:
    """Für Gameplay ohne viel Sprache: Stellen mit Lautstärke-Spitzen (Schüsse,
    Explosionen, Crashes, Schreie) finden."""
    if len(loud) < min_len:
        return []
    length = int(min(max_len, max(min_len, 30)))
    # "Aufregung" pro Sekunde: wie viel lauter als die letzten 8 Sekunden + Grundlautstärke
    excite = []
    for t, v in enumerate(loud):
        prev = sorted(loud[max(0, t - 8): t] or [v])
        base = prev[len(prev) // 2]
        excite.append(max(0.0, v - base) * 1.5 + v * 0.1)
    zs = _z(excite)
    cands = []
    for s in range(0, len(loud) - length + 1):
        win = sorted(zs[s: s + length], reverse=True)
        top = win[: max(3, length // 4)]
        # Höhepunkt etwas nach der Mitte: Aufbau davor, Reaktion danach
        peak_pos = max(range(length), key=lambda k: zs[s + k])
        score = (sum(top) / len(top) + 0.3 * sum(win) / len(win)
                 - 1.5 * abs(peak_pos / length - 0.55))
        cands.append((score, s))
    cands.sort(reverse=True)
    chosen: list[tuple[float, int]] = []
    for score, s in cands:
        if all(s + length + 2 <= o or s >= o + length + 2 for _, o in chosen):
            chosen.append((score, s))
        if len(chosen) >= n_clips:
            break
    chosen.sort(key=lambda c: c[1])
    out = []
    for score, s in chosen:
        said = " ".join(x["text"] for x in segs if x["start"] < s + length and x["end"] > s)
        out.append({"start": fmt_time(s), "end": fmt_time(s + length),
                    "score": round(score, 2), "vorschau": said[:160] or "(Action, kaum Sprache)"})
    return out


def speech_share(segs: list[dict], duration: float) -> float:
    if not duration:
        return 0.0
    return sum(s["end"] - s["start"] for s in segs if s["text"]) / duration


# ---------------------------------------------------------------- 4. Schneiden

def ass_time(t: float) -> str:
    t = max(0.0, t)
    h, rest = divmod(t, 3600)
    m, s = divmod(rest, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def build_ass(segs: list[dict], start: float, end: float, path: Path,
              words_per_line: int = 3) -> bool:
    words = []
    for s in segs:
        if s["end"] < start or s["start"] > end:
            continue
        if s.get("words"):
            words += [w for w in s["words"] if w["end"] > start and w["start"] < end]
        else:  # ohne Wort-Zeitstempel: Segment gleichmäßig aufteilen
            toks = s["text"].split()
            step = (s["end"] - s["start"]) / max(1, len(toks))
            words += [{"start": s["start"] + k * step, "end": s["start"] + (k + 1) * step,
                       "word": t} for k, t in enumerate(toks)]
    if not words:
        return False
    header = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {OUT_W}\nPlayResY: {OUT_H}\nWrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Arial Black,86,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,"
        "-1,0,0,0,100,100,0,0,1,7,3,2,60,60,560,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text\n")
    lines = []
    for k in range(0, len(words), words_per_line):
        grp = words[k: k + words_per_line]
        a = grp[0]["start"] - start
        b = (words[k + words_per_line]["start"] if k + words_per_line < len(words)
             else grp[-1]["end"]) - start
        b = min(b, grp[-1]["end"] - start + 0.6, end - start)
        txt = " ".join(w["word"].strip() for w in grp).upper()
        txt = txt.replace("{", "(").replace("}", ")").replace("\\", "/")
        if b > a:
            lines.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Default,,0,0,0,,{txt}")
    path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    return True


def video_filter(w: int, h: int, layout: str) -> str:
    if layout == "crop" and w > h:
        return (f"scale=-2:{OUT_H},crop={OUT_W}:{OUT_H}")
    # "blur": ganzes Bild in der Mitte, verschwommener Hintergrund
    return (f"split[a][b];[a]scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,"
            f"crop={OUT_W}:{OUT_H},boxblur=25:5,eq=brightness=-0.08[bg];"
            f"[b]scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2")


def render(job_file: Path, only: list[int] | None = None) -> None:
    job = json.loads(job_file.read_text(encoding="utf-8"))
    folder = job_file.parent
    video = Path(job["video"])
    if not video.exists():
        die(f"Originalvideo nicht gefunden: {video}\n"
            f"Trage den richtigen Pfad in {job_file.name} bei \"video\" ein.")
    tfile = folder / "transcript.json"
    segs = json.loads(tfile.read_text(encoding="utf-8")) if tfile.exists() else []
    w, h, _ = probe(video)
    layout = job.get("layout", "blur")
    subs = job.get("untertitel", True)

    for n, clip in enumerate(job["clips"], 1):
        if only and n not in only:
            continue
        start, end = parse_time(clip["start"]), parse_time(clip["end"])
        if end <= start:
            print(f"  Clip {n}: Ende liegt vor dem Start, übersprungen.")
            continue
        name = f"clip_{n:02d}"
        out = folder / f"{name}.mp4"
        vf = video_filter(w, h, layout)
        ass = folder / f"{name}.ass"
        if subs and build_ass(segs, start, end, ass):
            vf += f",subtitles={ass.name}"  # relativer Pfad: umgeht Windows-Pfadprobleme
        vf += ",format=yuv420p"
        print(f"  Clip {n}: {fmt_time(start)} - {fmt_time(end)} "
              f"({end - start:.0f} s) -> {out.name}")
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.2f}", "-i", str(video.resolve()),
             "-t", f"{end - start:.2f}", "-filter_complex", vf,
             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", "30",
             "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart",
             out.name], cwd=folder)
        if ass.exists():
            ass.unlink()


# ---------------------------------------------------------------- Ablauf

def process(video: Path, args) -> None:
    print(f"\n=== {video.name} ===")
    folder = Path(args.out) / video.stem
    if (folder / "clips.json").exists() and (folder / "clip_01.mp4").exists() and not args.neu:
        print("  Schon erledigt, wird übersprungen (mit --neu nochmal machen).")
        return
    folder.mkdir(parents=True, exist_ok=True)
    w, h, duration = probe(video)
    print(f"  {w}x{h}, Länge {fmt_time(duration)}")

    wav = folder / "ton.wav"
    tfile = folder / "transcript.json"
    if not wav.exists():
        extract_audio(video, wav)
    if tfile.exists():
        print("  Vorhandene Transkription wird wiederverwendet.")
        segs = json.loads(tfile.read_text(encoding="utf-8"))
    elif args.mode == "action" and args.no_subs:
        segs = []  # keine Sprache nötig
    else:
        segs = transcribe(wav, duration, args.model, args.lang, args.gpu)
        tfile.write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
        (folder / "transcript.txt").write_text(
            "\n".join(f"[{fmt_time(s['start'])}] {s['text']}" for s in segs), encoding="utf-8")

    loud = loudness_per_second(wav)
    mode = args.mode
    if mode == "auto":
        share = speech_share(segs, duration)
        mode = "sprache" if share >= 0.25 else "action"
        print(f"  Sprachanteil {share * 100:.0f} % -> Modus '{mode}'")
    print("  Beste Stellen werden gesucht ...")
    if mode == "sprache":
        clips = find_highlights(segs, loud, args.clips, args.min, args.max)
    else:
        clips = find_action(loud, args.clips, args.min, args.max, segs)
    if not clips:
        print("  Keine passenden Stellen gefunden (zu wenig Sprache?).")
        return
    job = {"video": str(video.resolve()), "layout": args.layout,
           "untertitel": not args.no_subs, "clips": clips}
    job_file = folder / "clips.json"
    job_file.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
    render(job_file)
    if not args.keep_audio:
        wav.unlink(missing_ok=True)
    print(f"  Fertig: {folder.resolve()}")


def main() -> None:
    p = argparse.ArgumentParser(description="Macht aus langen Videos automatisch Shorts.")
    p.add_argument("inputs", nargs="*", help="Videodateien oder Ordner")
    p.add_argument("--clips", type=int, default=5, help="Clips pro Video (Standard 5)")
    p.add_argument("--min", type=float, default=20, help="Mindestlänge in Sekunden (20)")
    p.add_argument("--max", type=float, default=55, help="Höchstlänge in Sekunden (55)")
    p.add_argument("--mode", choices=["auto", "sprache", "action"], default="auto",
                   help="auto = selbst entscheiden, sprache = nach Gesagtem, "
                        "action = nach Lautstärke-Spitzen (Gameplay)")
    p.add_argument("--layout",choices=["blur", "crop"], default="blur",
                   help="blur = ganzes Bild + unscharfer Hintergrund, crop = Mitte ausschneiden")
    p.add_argument("--model", default="small",
                   help="Whisper-Modell: tiny, base, small, medium, large-v3 (Standard small)")
    p.add_argument("--lang", default=None, help="Sprache, z. B. de (Standard: automatisch)")
    p.add_argument("--gpu", action="store_true", help="NVIDIA-Grafikkarte verwenden")
    p.add_argument("--no-subs", action="store_true", help="keine Untertitel einbrennen")
    p.add_argument("--out", default=str(Path(__file__).parent / "clips"),
                   help="Ausgabeordner (Standard: clips neben diesem Skript)")
    p.add_argument("--render", metavar="CLIPS_JSON",
                   help="nur neu schneiden, nach Bearbeiten der clips.json")
    p.add_argument("--only", type=int, nargs="+", help="mit --render: nur diese Clip-Nummern")
    p.add_argument("--neu", action="store_true", help="auch schon erledigte Videos neu machen")
    p.add_argument("--keep-audio", action="store_true", help="ton.wav behalten")
    args = p.parse_args()
    need_ffmpeg()

    if args.render:
        render(Path(args.render), args.only)
        print("\nFertig.")
        return
    if args.max <= args.min:
        die("--max muss größer als --min sein.")

    videos: list[Path] = []
    for raw in args.inputs:
        path = Path(raw.strip('"'))
        if path.is_dir():
            videos += sorted(f for f in path.iterdir() if f.suffix.lower() in VIDEO_EXT)
        elif path.is_file():
            if path.suffix.lower() == ".json":
                render(path, args.only)
            else:
                videos.append(path)
        else:
            print(f"Nicht gefunden: {path}")
    if not videos and not any(Path(r.strip('"')).suffix.lower() == ".json"
                              for r in args.inputs):
        die("Keine Videos angegeben. Zieh eine Videodatei auf clips_erstellen.bat.")
    for v in videos:
        process(v, args)
    print("\nAlles fertig.")


if __name__ == "__main__":
    main()
