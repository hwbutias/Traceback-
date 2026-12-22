# Twi speech test

**Question:** can any available tool understand Twi customers well enough to use? Our rule, set beforehand in `docs/safety.md`, is at least 90%.

**Answer:** no ready-made tool we tested passed at phone quality. A small recogniser we trained for six banking commands did. It runs behind the **Speak Twi** button in `tbengine/voice.py`, which gives the same answers as the trained network.

## Results at phone quality

Same 152 command clips from speakers the recogniser never trained on:

| Tool | Commands understood |
|---|---|
| **Our recogniser** | **94%** (97% on clear audio) |
| MMS fine-tuned on Akan (`waxal-benchmarking/mms-300m-waxal-aka`) | 62% (88% on clear audio) |
| Gemini 3.5 Flash-Lite | 43% of the 129 it answered; the rest failed because the service was busy |
| Whisper small fine-tuned on Akan (`teckedd/whisper_small-waxal_akan-asr-v1`) | 58% of 45; stopped early because it was slow |

The general tools write down any sentence. Ours only chooses between six commands, which is a much easier job. Their text was matched to the nearest command, so a better matcher could raise their scores.

In this set no tool mixed up yes and no.

## Larger test of our recogniser

2,246 command clips, each tested as clear audio and at phone quality, from 153 held-out speaker IDs:

| Phone quality | Understood | Asked to repeat | Accepted but wrong |
|---|---|---|---|
| Yes (aane, yiw) | 96.4% | 4.3% | 0.12% |
| No (daabi) | 97.6% | 2.6% | 0.43% |
| 5 cedis | 98.7% | 3.9% | 0% |
| 10 cedis | 95.5% | 5.5% | 0% |
| Balance question | 93.0% | 8.3% | 0% |
| Asking for help | 96.1% | 4.5% | 0% |

- All commands: 96.4% (95% range 96 to 97).
- Yes taken as no, or no as yes: 2 of 1,316.
- Phrases it had never heard, wrongly taken as a command: 1.0%, and as "yes": 0.54%. The usual cause was "Nsuo" (water).
- For one speaker in ten, it understood 87% or less.

"Understood" counts its best guess. In use, guesses under 65% confidence are asked again, and the customer confirms every command before anything happens. Amounts are not used in the app.

## Not proven

- **Dates, times and any amount except 5 and 10 cedis.** The recordings have none, so the 90% rule is only met for these commands. Customers must still use the keypad for amounts.
- Real phone calls. We imitated them: 8 kHz, narrow band, compressed, added noise.
- Free conversation. People read set phrases.
- That speakers are fully separate. We split by the ID in each file name, and one person might have two IDs.

## Method

Data: Financial Inclusion Speech Dataset, Ashesi University and Nokwary Technologies, funded by Lacuna Fund, https://github.com/Ashesi-Org/Financial-Inclusion-Speech-Dataset (licence: CC BY 4.0). Asante and Akuapem Twi. No recordings are stored here.

A 281,000-parameter convolutional network over 40 mel bands, trained on 19,438 examples. The confidence cut-off was chosen on separate validation speakers. `tbengine/twi_commands.npz` holds the weights (about 1 MB).

These are the experiment scripts as run, in this order: `prep.py`, `asr.py` and `gem.py` (other tools), `score.py`, `feats.py`, `train.py`, `big.py`, `final.py`. They expect the dataset's parquet files in the working folder and need torch, transformers, librosa, pyarrow, scipy and soundfile, which the app does not.

## The Twi voice

TraceBack also speaks Twi on calls. `say.py` made 156 short clips once, on a computer, and the app only plays them (`tbengine/speak.py`, `tbengine/web/twi/`). No speech model runs on the server.

- **Voice:** [VITS Open Bible Twi-Asante](https://huggingface.co/multilingual-tts/VITS-OpenBible-Twi-Asante). Its page says "trained from scratch on the Open Bible corpus" and gives the licence CC BY-SA 4.0. The [recordings' page](https://huggingface.co/datasets/davidguzmanr/open-bible-resources) states no licence that we could find, so confirm that with [open.bible](https://open.bible/) before real use. [Licence of the clips](../tbengine/web/twi/LICENSE.md).
- **Choosing the best take:** each phrase was spoken up to 12 times, and each number word up to 120 times. The Akan listener `waxal-benchmarking/mms-300m-waxal-aka` wrote down every take, and we kept the best one.
- **Numbers:** a wrong amount is the worst mistake here. In our first try the listener could take 44 of 100 number clips for another number. So we now record each number word once and join them, as in "aduonu" + "enum", and keep the take least like any other number. `number_check.py` tests this.
- **Three words it will not say:** 50 (aduonum), 90 (aduɔkron) and 4 o'clock (nnɔn nnan) stayed too close to other numbers. If an amount or time needs one, the voice leaves out that amount or time and says the rest. The screen still shows it. **Ask a person to record these three first.** Then take them off `UNSURE` in `tbengine/speak.py` and add their lines to `say-scores.json`.
- **Result:** judged on spelling, the middle score was 17% of letters wrong. 115 of 156 clips had a quarter or less wrong. 17 had more than a third wrong, so check those first. No number word the app says was nearer to a different number. Every score is in [`say-scores.json`](say-scores.json).
- **What that does not prove:** we chose the takes with the same listener that scored them, it makes mistakes of its own, and no person has checked the voice yet. A fluent speaker must listen to every clip before a customer does.
- **Never spoken:** account numbers, PINs and the case number. If any part of a message has no clip, nothing plays and the text stays on screen.
- **To replace a clip with a real person:** save the recording over the same file name in `tbengine/web/twi/`. `say-scores.json` shows which words are in which file.
