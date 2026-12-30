# Recording "Hello Ada"

These recordings show which sensitivity suits your voice, and whether the small wake model hears your pronunciation at all. Allow about 20 minutes. Use the phone's own **Voice Recorder** app.

## Before you start

- Turn off **Always listen for Hello Ada** so the phone does not react while you record.
- Say it the way you naturally would. Do not over-pronounce it, and vary the speed a little.
- Record only yourself, or people who have agreed to it.

## The phrase: 10 recordings, 100 phrases

In each recording say "Hello Ada" **10 times**, with about three seconds of silence after each one. If you lose count, add the number to the name, such as `tv 1 x12`.

| Name | Where |
|---|---|
| `quiet 1`, `quiet 2` | Quiet room, phone in your hand or on the desk in front of you |
| `room 1`, `room 2` | Phone on a table, you 2 to 3 metres away |
| `tv 1`, `tv 2` | TV or music playing at your usual volume |
| `pocket 1`, `pocket 2` | Phone in your pocket |
| `outside 1`, `outside 2` | Outdoors, or a noisy place |

Record all the `1` files first, then the `2` files later in the day. The `1` files choose the setting. The `2` files check it, so they must be separate takes and not copies.

In `quiet 2` and `room 2`, follow about half of the phrases with a question and no pause: "Hello Ada what time is it".

## Everything else: 20 minutes or more

Name these `other 1`, `other 2` and so on. Never say "Hello Ada" in them. They count how often ADA would open by mistake, so longer is better.

- 10 minutes of you talking normally, for example reading aloud or describing your day.
- 10 minutes of TV, a podcast or music.
- One minute of near misses: "Hello Adam", "hello there", "hello data", "Hello Ava", "hello at a distance", and "Ada" on its own.

## Getting them to the laptop

Copy the files over USB into a folder **outside** this repository, such as `C:\ADA-voice`. The repository is public, so the scoring script refuses a folder inside it. Do not use a folder that syncs to a cloud service. Then run this with the [speech environment](LAPTOP-SPEECH.md):

```powershell
$env:PYTHONPATH = 'src'
& '<speech environment>\Scripts\python.exe' scripts/score_wake_recordings.py '<main checkout>\build\private-voice\assets\speech-models' 'C:\ADA-voice'
```

It prints hits per place for eight settings, mistaken wakes in other speech and the model's spellings of the tuning phrases. Compare `everyday` with `natural` for the regular app. The latter corresponds to **Joined pronunciation**. It checks two blended spellings at a second timing offset. The `joined` row reproduces the earlier single-stream Preview option. Count false wakes as well as hits. If you use both takes to tune a setting, record a fresh take before judging its accuracy. The scorer saves and uploads no audio. Delete the folder when you no longer need it.

## What the result decides

- **Most phrases are caught by one setting:** use that setting. No training is needed.
- **Misses share a different spelling**, such as `HELLO EDA`: add that pronunciation to the keyword list and score again.
- **No setting works in most places:** train a separate detector. These recordings then become its test set, and more will be needed for training.

Voice Recorder may process sound differently from ADA's own microphone path. A good score here still needs the live check on the phone.
