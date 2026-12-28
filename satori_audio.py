#!/usr/bin/env python3
"""Add Azure text-to-speech audio to Satori Reader notes in Anki.

Needs Anki running with the AnkiConnect add-on. Standard library only.
"""
import argparse
import base64
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from xml.sax.saxutils import escape, quoteattr

ANKI_URL = os.environ.get("ANKICONNECT_URL", "http://127.0.0.1:8765")
KEYCHAIN_SERVICE = "azure-speech"
OUTPUT_FORMAT = "audio-24khz-96kbitrate-mono-mp3"
FREE_TIER_DELAY = 3.1  # the F0 tier allows 20 requests per 60 seconds
WORD, READING, SENTENCE = "Expression", "Expression-ReadingsOnly", "Context1"
WORD_AUDIO, SENTENCE_AUDIO = "ExpressionAudio", "Context1Audio"
# audio field -> template text the player is placed after
PLAYERS = {
    WORD_AUDIO: "{{furigana:Expression-ReadingsInline}}</span>",
    SENTENCE_AUDIO: "{{furigana:Context1-PerYourPreferencesReadingsInline}}</span>",
}
JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff々]")
KANJI = re.compile(r"[\u3400-\u9fff]")


def anki(action, **params):
    body = json.dumps({"action": action, "version": 6, "params": params}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(ANKI_URL, body), timeout=60) as r:
            reply = json.load(r)
    except urllib.error.URLError as e:
        sys.exit(f"Cannot reach AnkiConnect at {ANKI_URL}. Is Anki open? ({e})")
    if reply["error"]:
        sys.exit(f"AnkiConnect error in {action}: {reply['error']}")
    return reply["result"]


def azure_key():
    key = os.environ.get("AZURE_SPEECH_KEY")
    if not key and sys.platform == "darwin":
        found = subprocess.run(
            ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
            capture_output=True, text=True)
        key = found.stdout.strip()
    return key or sys.exit("No Azure key found. See the README (AZURE_SPEECH_KEY or Keychain).")


def synthesize(text, voice, region, key):
    ssml = (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="ja-JP">'
            f"<voice name={quoteattr(voice)}>{escape(text)}</voice></speak>")
    url = os.environ.get("AZURE_SPEECH_ENDPOINT",
                         f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1")
    request = urllib.request.Request(url, ssml.encode(), {
        "Ocp-Apim-Subscription-Key": key,
        "Content-Type": "application/ssml+xml",
        "X-Microsoft-OutputFormat": OUTPUT_FORMAT,
        "User-Agent": "satori-reader-anki-audio",
    })
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as r:
                audio = r.read()
            if not audio:
                sys.exit(f"Azure returned empty audio for: {text}")
            return audio
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                time.sleep(20 * (attempt + 1))
                continue
            hint = {401: " Check the key and the region.",
                    429: " Rate limit or monthly quota reached."}.get(e.code, "")
            sys.exit(f"Azure error {e.code} {e.reason}.{hint}")
        except urllib.error.URLError as e:
            sys.exit(f"Cannot reach Azure: {e.reason}. Check the region.")


def clean(value):
    return html.unescape(re.sub(r"<[^>]+>", "", value)).strip()


def setup(args):
    existing = anki("modelFieldNames", modelName=args.model)
    for field in PLAYERS:
        if field in existing:
            print(f"Field {field}: already there")
        else:
            # Appended last, so the columns of Satori's CSV keep lining up.
            anki("modelFieldAdd", modelName=args.model, fieldName=field)
            print(f"Field {field}: added")
    templates = anki("modelTemplates", modelName=args.model)
    changed = {}
    for name, sides in templates.items():
        back = sides["Back"]
        for field, anchor in PLAYERS.items():
            tag = "{{" + field + "}}"
            if tag in back:
                continue
            if anchor in back:
                back = back.replace(anchor, f"{anchor} {tag}", 1)
            else:
                back += f"\n{tag}"
        if back != sides["Back"]:
            changed[name] = {"Front": sides["Front"], "Back": back}
    if changed:
        anki("updateModelTemplates", model={"name": args.model, "templates": changed})
    print("Card backs updated:", ", ".join(changed) or "none needed")


def add(args):
    missing = set(PLAYERS) - set(anki("modelFieldNames", modelName=args.model))
    if missing:
        sys.exit(f"Missing fields: {', '.join(sorted(missing))}. Run the setup command first.")
    jobs = []
    notes = anki("notesInfo", notes=sorted(anki("findNotes", query=f'note:"{args.model}"')))
    picked = 0
    for note in notes:
        value = {k: clean(v["value"]) for k, v in note["fields"].items()}
        redo = value[WORD] in args.redo
        if args.redo and not redo:
            continue
        found = []
        word = value[READING] if args.kana else value[WORD]
        # Text without Japanese is a placeholder or an imported CSV header.
        if JAPANESE.search(word) and (redo or not value[WORD_AUDIO]):
            found.append((note["noteId"], WORD_AUDIO, word))
        if JAPANESE.search(value[SENTENCE]) and not value[SENTENCE_AUDIO]:
            found.append((note["noteId"], SENTENCE_AUDIO, value[SENTENCE]))
        if found:
            jobs += found
            picked += 1
            if args.limit and picked >= args.limit:
                break
    # Azure bills each kanji as two characters.
    billed = sum(len(t) + len(KANJI.findall(t)) for _, _, t in jobs)
    print(f"{len(jobs)} clips for {picked} notes, about {billed} billed characters")
    if args.dry_run:
        for _, field, text in jobs:
            print(f"  {field}: {text}")
        return
    if not jobs:
        return
    key = azure_key()
    if not args.region:
        sys.exit("Set AZURE_SPEECH_REGION or pass --region (for example westeurope).")
    for i, (note_id, field, text) in enumerate(jobs):
        if i:
            time.sleep(args.delay)
        audio = synthesize(text, args.voice, args.region, key)
        digest = hashlib.sha256(f"{args.voice}|{text}".encode()).hexdigest()[:20]
        name = anki("storeMediaFile", filename=f"satori_tts_{digest}.mp3",
                    data=base64.b64encode(audio).decode())
        anki("updateNoteFields", note={"id": note_id, "fields": {field: f"[sound:{name}]"}})
        print(f"[{i + 1}/{len(jobs)}] {text}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="Satori Reader", help="note type name")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="add the audio fields and players").set_defaults(run=setup)
    p = commands.add_parser("add", help="add audio to notes that have none")
    p.add_argument("--dry-run", action="store_true", help="only list what would be generated")
    p.add_argument("--limit", type=int, help="stop after this many notes")
    p.add_argument("--redo", action="append", default=[], metavar="WORD",
                   help="regenerate the word audio of this note (repeatable)")
    p.add_argument("--kana", action="store_true", help="with --redo, read the kana, not the kanji")
    p.add_argument("--voice", default=os.environ.get("AZURE_SPEECH_VOICE", "ja-JP-NanamiNeural"))
    p.add_argument("--region", default=os.environ.get("AZURE_SPEECH_REGION"))
    p.add_argument("--delay", type=float, default=FREE_TIER_DELAY,
                   help="seconds between requests (default suits the free tier)")
    p.set_defaults(run=add)
    args = parser.parse_args()
    if getattr(args, "kana", False) and not args.redo:
        parser.error("--kana needs --redo WORD")
    args.run(args)


if __name__ == "__main__":
    main()
