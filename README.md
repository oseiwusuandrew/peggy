# Peggy

**A voice assistant for Windows that you call by name. She answers, even when the screen is locked, and does the job on your laptop.**

![Peggy's window: her face is a letter P made of three plaited cords, next to a conversation where she asks before sending a WhatsApp message](docs/images/window.png)

I liked Cortana. Microsoft stopped making her. Copilot annoyed me. So I built my own.

- **Read the story and the technical side:** [docs/STORY.md](docs/STORY.md)
- **Everything you can say and switch on:** [docs/GUIDE.md](docs/GUIDE.md)

## What she does

- Answers to "Hey Peggy", "Good morning Peg", "What time is it, Peggy?" and stays quiet when you only talk *about* her.
- Works from the lock screen. She lights the screen up and answers, and asks you to unlock for anything private.
- Opens apps, files, folders, sites and songs, finds files, closes tabs, sets reminders, installs from the Microsoft Store, records the screen.
- Works through longer jobs by reading the buttons in a window, or stays beside you and guides you through one.
- Asks before she sends, installs, pays or presses anything risky. That check is in the code, not left to the AI.
- Lets you talk over her, asks when she didn't catch you, and says "Did you say…?" when she isn't sure.

![The pop-up in the corner of the screen, answering a reminder](docs/images/popup.png)

## How she is put together

| Part | What runs it | Where |
|---|---|---|
| Hearing | Parakeet TDT 0.6B, with Whisper tiny for a quick check of her name | On the laptop |
| Voice | Kokoro or Supertonic 3, nine voices to pick from | On the laptop |
| Knowing it is you | WeSpeaker voice prints | On the laptop |
| Everyday thinking | Gemini 3.5 Flash-Lite, and Gemini 3.8 Flash for harder questions | Google |
| Live conversation (optional) | Gemini 4 Live | Google |
| Thinking without internet | Qwen2.5 3B through Ollama | On the laptop |

About 7,300 lines of Python and HTML, 42 actions the AI may choose from, and 212 tests.

## Set her up

You need Windows 11, 16 GB of memory, about 10 GB of space and a microphone. No graphics card is needed.

1. Download this repository and put the folder somewhere permanent.
2. Run `setup.bat` once. It downloads about 5 GB.
3. Run `start.bat`.
4. Change `owner` in `config.toml` to your own name.
5. Optional: add a free Gemini key as the Windows variable `PEGGY_API_KEY`. [The guide](docs/GUIDE.md#making-her-smarter-optional) has the steps. Never put the key in a file.

To run the tests: `python -m pytest`.

## Know this first

- She is a personal project, built and tried on one laptop, a Dell Latitude 7440.
- When she thinks online, your words go to Google. In live voice, your voice does too. [What leaves the laptop](docs/STORY.md#what-leaves-the-laptop) says exactly what.
- Teaching her your voice is a filter, not a lock.

## Who owns this

**Peggy is made and owned by Andrew Osei-Wusu, known as Omega.** Copyright © 2026. All rights reserved.

You may read this code. You may not copy, change, share, sell or present any of it as your own without his written permission. That covers the code, her name, her face, the Peggy Cord typeface and the story. The full terms are in [LICENSE](LICENSE). To ask, write to him through [his GitHub profile](https://github.com/oseiwusuandrew).

## Credits

Built by Omega ([Andrew Osei-Wusu](https://github.com/oseiwusuandrew)), with Claude as the coding partner.

She stands on other people's work: [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), NVIDIA Parakeet, [faster-whisper](https://github.com/SYSTRAN/faster-whisper), Kokoro, Supertonic 3, WeSpeaker, [Ollama](https://ollama.com) and Qwen, LiveKit's echo removal, PySide6, ffmpeg and [Open-Meteo](https://open-meteo.com). The reading typeface is Andika by SIL, under the Open Font License. The parked Twi experiment uses Yaw by Prince Nasamu Alhassan and Meta's MMS, both for non-commercial use only.
