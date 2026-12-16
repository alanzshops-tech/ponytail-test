# YouTube-Clipper – Anleitung (Windows)

Das Tool macht aus deinen langen Videos automatisch **Shorts**:
Hochformat 9:16, 20–55 Sekunden lang, mit großen Untertiteln, wenn gesprochen wird.
Alles läuft auf deinem eigenen PC. Die Größe der Videos ist egal, nichts wird hochgeladen.

## 1. Einmalig einrichten

1. Diesen Ordner `youtube-clipper` irgendwo auf deinen PC legen, z. B. auf den Desktop.
2. Doppelklick auf **`installieren.bat`**.
   - Fehlt Python oder ffmpeg, wird es automatisch installiert. Danach das Fenster
     schließen und `installieren.bat` **noch einmal** starten.
   - Bei „Fertig!“ ist alles eingerichtet.

## 2. Clips erstellen

- **Ganzer Ordner:** Doppelklick auf **`clips_erstellen.bat`**. Es nimmt automatisch
  `C:\Users\49163\Dropbox\PC\Desktop\Homeeins\gta`.
- **Einzelnes Video:** das Video mit der Maus **auf `clips_erstellen.bat` ziehen**.

Die fertigen Clips landen im Ordner `clips\<Videoname>\` (`clip_01.mp4`, `clip_02.mp4`, …).
Videos, die schon erledigt sind, werden beim nächsten Start übersprungen.
Neue Videos einfach in den gta-Ordner legen und nochmal starten.

**Dauer:** Beim allerersten Mal wird das Spracherkennungs-Modell heruntergeladen (ca. 500 MB).
Die Spracherkennung braucht ohne Grafikkarte grob so lange wie das Video.

## 3. Wie werden die Stellen ausgesucht?

| Modus | Wofür | Wie |
|---|---|---|
| `action` | Gameplay (GTA) ohne viel Reden | Lautstärke-Spitzen: Schüsse, Explosionen, Crashes, Schreie. Der Höhepunkt liegt etwa in der Mitte des Clips. |
| `sprache` | Videos mit viel Kommentar | Lebhaftes Sprechen, Ausrufe, Fragen, ganze Sätze |
| `auto` (Standard) | – | Wird mehr als 25 % der Zeit gesprochen, gilt `sprache`, sonst `action`. |

## 4. Einstellungen ändern

`clips_erstellen.bat` mit Rechtsklick → **Bearbeiten** öffnen und die Zeile `OPTIONEN` ändern:

| Option | Bedeutung |
|---|---|
| `--clips 8` | 8 Clips pro Video statt 5 |
| `--mode action` | immer nach Action suchen |
| `--layout crop` | Mitte des Bildes ausschneiden, füllt den ganzen Bildschirm. Standard `blur` zeigt das ganze Bild mit unscharfem Rand. |
| `--min 15 --max 40` | Clip-Länge in Sekunden |
| `--gpu` | NVIDIA-Grafikkarte nutzen, deutlich schneller |
| `--no-subs` | keine Untertitel; im Action-Modus fällt dann auch die Spracherkennung weg (viel schneller) |
| `--lang de` | Sprache festlegen statt automatisch erkennen |
| `--model medium` | genauere Untertitel, aber langsamer |
| `--neu` | schon erledigte Videos nochmal machen |

## 5. Einen Clip anpassen

Gefällt dir ein Clip nicht ganz?

1. `clips\<Videoname>\clips.json` mit dem Editor öffnen.
2. Bei dem Clip `start` und `end` ändern, z. B. `"start": "12:05.0"`, `"end": "12:40.0"`.
   Man kann auch Clips löschen oder neue hinzufügen.
3. Die `clips.json` auf **`neu_schneiden.bat`** ziehen.

Das geht schnell, weil die Spracherkennung nicht nochmal läuft.

## Probleme?

- **„ffmpeg wurde nicht gefunden“:** `installieren.bat` erneut ausführen und danach ein
  neues Fenster öffnen bzw. den PC neu starten.
- **`--gpu` gibt einen Fehler:** ohne `--gpu` starten. Für die Grafikkarte braucht man
  zusätzlich die NVIDIA-CUDA-Bibliotheken.
