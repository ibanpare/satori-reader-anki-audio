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

## Set up (once)

1. Download the script:

   ```bash
   git clone https://github.com/ibanpare/satori-reader-anki-audio.git
   cd satori-reader-anki-audio
   ```

2. Sync all your devices and export a backup of your deck. Adding fields can make Anki
   ask for a full sync; choose **Upload** on this computer.
3. Add the `ExpressionAudio` and `Context1Audio` fields, and players on the card backs:

   ```bash
   python3 satori_audio.py setup
   ```

4. Provide the key (KEY 1 on the resource's keys page in the Azure portal). On macOS, store it in the Keychain (it asks for the key):

   ```bash
   security add-generic-password -a "$USER" -s azure-speech -w
   ```

   Elsewhere, set the `AZURE_SPEECH_KEY` environment variable.
5. Save your resource's region, replacing `westeurope` with yours. For zsh, the macOS default:

   ```bash
   echo 'export AZURE_SPEECH_REGION=westeurope' >> ~/.zshrc
   ```

   Then open a new terminal window.
6. Try three notes and listen to them in Anki:

   ```bash
   python3 satori_audio.py add --limit 3
   ```

## After every import

1. Import the Satori Reader file into Anki, leaving the two audio fields unmapped.
2. Keep Anki open, but close any note you have open in its editor.
3. From the script's folder, run:

   ```bash
   python3 satori_audio.py add
   ```

4. Sync Anki to get the audio on your other devices.

Only notes without audio are processed. On the free tier, expect about 6 seconds per note.
If it stops halfway, run it again and it picks up where it left off.
To see what would be generated without calling Azure, add `--dry-run`.

## Fix a reading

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
