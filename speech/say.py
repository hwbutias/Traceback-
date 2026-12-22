"""Records the Twi clips that tbengine/speak.py plays. Run from the repository root; the app itself does not need this.

Voice: multilingual-tts/VITS-OpenBible-Twi-Asante (CC BY-SA 4.0). Listener: waxal-benchmarking/mms-300m-waxal-aka.
Each phrase is spoken up to TAKES times (NUMBER_TAKES for number words). The take the listener writes down most accurately, in the usual pitch, is kept.
Needs torch, torchaudio, torchcodec, transformers, coqui-tts and ffmpeg.

    python speech/say.py MODELS_FOLDER 0 4      # part 0 of 4; run the parts side by side

To record a phrase again, delete its line from the scores file in MODELS_FOLDER.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torchaudio
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
from TTS.utils.synthesizer import Synthesizer

START = time.time()
sys.path[:0] = [".", "speech"]
from number_check import margin  # noqa: E402
from tbengine.speak import FOLDER, everything, name  # noqa: E402

RATE, TAKES, NUMBER_TAKES, GOOD, PITCH = 22050, 8, 120, .1, 135
models, part, parts = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
torch.set_num_threads(1)
voice = Synthesizer(tts_checkpoint=str(models / "openbible/model_last.pth"), tts_config_path=str(models / "openbible/config.json"),
                    tts_speakers_file=str(models / "openbible/speakers.pth"), use_cuda=False)
voice.tts_model.speaker_manager = None          # the published model was not trained with separate speakers
ears, listener = Wav2Vec2Processor.from_pretrained(models / "asr"), Wav2Vec2ForCTC.from_pretrained(models / "asr").eval()


def plain(t):
    return re.sub(r"[^a-zɛɔ]", "", t.lower())


def wrong(said, heard):
    """Share of letters the listener got wrong."""
    a, b = plain(said), plain(heard)
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1] / max(1, len(a))


def take(words, seed):
    torch.manual_seed(seed)
    voice.tts_model.length_scale = (1, 1.15, .9)[seed // 40]       # later takes of a number are also tried slower and faster
    wav = torch.tensor(np.asarray(voice.tts(text=words + ".", split_sentences=False), dtype="float32"))
    with torch.no_grad():
        x = ears(torchaudio.functional.resample(wav, RATE, 16000).numpy(), sampling_rate=16000, return_tensors="pt")
        heard = ears.batch_decode(listener(**x).logits.argmax(-1))[0]
    hz = torchaudio.functional.detect_pitch_frequency(wav[None], RATE)[0]
    hz = hz[(hz > 60) & (hz < 400)]
    hz = float(hz.median()) if len(hz) else 0.0
    miss = wrong(words, heard)
    apart = margin(words, heard)                # a number must sound unlike every other number, so that comes first
    return (0 if apart is None else -min(apart, 3)) + miss + .3 * abs(hz - PITCH) / PITCH, miss, heard, wav


done = {w for f in models.glob("scores*.json") for w in json.loads(f.read_text())}       # so it can be stopped and started again
scores = {}
for words in [w for w in everything() if w not in done or not (FOLDER / name(w)).exists()][part::parts]:
    best = None
    number = margin(words, "") is not None
    for seed in range(NUMBER_TAKES if number else TAKES):
        t = take(words, seed)
        best = t if best is None or t[0] < best[0] else best
        if best[0] < (GOOD - 3 if number else GOOD):
            break
    _, miss, heard, wav = best
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-af",
                    "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                    "loudnorm=I=-18:TP=-2,aresample=22050,apad=pad_dur=0.08", "-b:a", "40k", str(FOLDER / name(words))],
                   input=wav.numpy().astype("<f4").tobytes(), check=True)
    scores[words] = {"file": name(words), "letters_wrong_pct": round(100 * miss), "heard": heard}
    print(round(miss, 2), words[:50], "|", heard[:50], flush=True)
    Path(models / f"scores-{int(START)}-{part}.json").write_text(json.dumps(scores, ensure_ascii=False))
