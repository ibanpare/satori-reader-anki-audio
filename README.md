# Satori Reader Anki audio

Adds Azure text-to-speech audio to the notes you import into Anki from
[Satori Reader](https://www.satorireader.com): one clip for the word, one for the
first context sentence. Notes that already have audio are skipped, so you can run
it again after every import.

Not affiliated with Satori Reader. The audio is synthetic, not Satori's recordings.

## Requirements

- Python 3.9 or later, no packages to install
- Anki, open, with the [AnkiConnect](https://ankiweb.net/shared/info/2055492159) add-on
- Notes using the "Satori Reader" note type (pass `--model "Name"` before the command if yours differs)
- An Azure Speech resource. The free F0 tier includes
  [0.5 million neural characters a month](https://azure.microsoft.com/en-us/pricing/details/cognitive-services/speech-services/);
  each kanji [counts as two](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/text-to-speech).

## Set up

1. Sync all your devices and export a backup of your deck. Adding fields can make Anki
   ask for a full sync; choose **Upload** on this computer.
2. Add the `ExpressionAudio` and `Context1Audio` fields, and players on the card backs:

   ```bash
   python3 satori_audio.py setup
   ```

3. Provide the key. On macOS, store it in the Keychain (it asks for the key):

   ```bash
   security add-generic-password -a "$USER" -s azure-speech -w
   ```

   Elsewhere, set the `AZURE_SPEECH_KEY` environment variable.
4. Set your resource's region:

   ```bash
   export AZURE_SPEECH_REGION=westeurope
   ```

## Use

```bash
python3 satori_audio.py add --dry-run   # list what would be generated
python3 satori_audio.py add --limit 3   # try three notes
python3 satori_audio.py add             # everything still missing audio
```

When you import from Satori again, leave the two audio fields unmapped.
Don't keep a note open in Anki's editor while the script updates it.

If a word is read wrongly, regenerate it from its kana. This fixes the reading but
can make the pitch accent worse:

```bash
python3 satori_audio.py add --redo 昨夜 --kana
```

The default voice is `ja-JP-NanamiNeural`. Use `--voice ja-JP-KeitaNeural`, or
`AZURE_SPEECH_VOICE`, for [another one](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=tts).
Requests are spaced for the free tier's limit of 20 a minute; `--delay` changes that.

## Test

```bash
python3 -m unittest
```

The test uses fake servers and does not touch Anki or Azure.
