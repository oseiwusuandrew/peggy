# Using Peggy

Everything you can say, switch on and fix. The story and the technical side are in [STORY.md](STORY.md).

## Set up (once)

1. Unzip the folder somewhere permanent, such as Documents or another drive like `D:`.
2. Double-click `setup.bat`. It downloads about 5 GB. If Ollama is missing, it installs that too.
3. Double-click `start.bat`. The first start downloads her voice, about 200 MB.

Windows may warn you about the `.bat` files because they came from the internet. You can open them in Notepad to see what they do.

## Talk to her

Everything you can switch on or off is in the list on the left of her window: Listening, Voice and thinking, Permissions, Memory and This laptop.

- **Tap her P**, or press the space bar, and speak. She stops listening when you stop talking.
- **Or turn on "Answer when I call Peggy"** in Listening and just call her. Any greeting works, or none: "Hello Peggy", "Good morning Peg", "Peggy, open Excel", "What time is it, Peggy?". Her name can come first or last. She stays quiet when you only talk about her, as in "I spoke to Peggy". For about 10 seconds after an answer, or 30 after a question of hers, you can carry on without her name.
- **Or type.** Tap the P or press Esc to stop her talking.
- **Teach her my voice:** read three lines and she'll ignore other people calling her. This is a filter, not a lock. A recording or a similar voice could still get through, so never use it to protect anything.

- **Save conversations:** off by default. Turn it on to keep what you both say in `conversations.txt` in this folder. Delete the file whenever you like.
- **She appears when called:** no window needs to be open. Her threads grow out of the bottom right corner and plait into her P while you are still talking, and come undone when she has finished. Tap her to talk, or tap her words to open the full window.
- **When the laptop is locked:** she turns the screen on, answers out loud, and her answer shows as a notification. Windows doesn't let programs like her draw on its lock screen, so her animation can't show there. For anything private she asks you to unlock, and does it once you have, within a minute and a half.
- **On battery:** many newer laptops stop programs a few minutes after the screen goes off, and Windows doesn't let her prevent it. Plugged in, she keeps listening.
- **Stay awake:** while this and "Answer when I call Peggy" are on, the laptop won't go to sleep by itself (on battery, only above 25 percent), so she can still hear you with the screen off. She can't hear anything while the laptop is asleep. While Windows is locked she won't open things, search or read your notes.

- **Start with Windows:** she is always there: she starts in the background when you log in, without opening her window. If "Answer when I call Peggy" is on, the microphone opens then too.

Closing her window leaves her running in the background. "Goodbye" sends her away, and she keeps listening. "Close yourself" stops her completely, in live voice too.

| Say | What happens |
|---|---|
| Open Excel / open Downloads / open YouTube | Opens the app, folder or site |
| Open my budget report | Finds the file and opens it, or lists the matches |
| Find my thesis pdf, then open 2 | Lists files, then opens the second |
| Search for rainfall data in Ghana | Searches Google in your browser |
| Volume up / set volume to 40 / mute | Changes the sound |
| Take a note that the meeting moved to Friday | Saves to `Peggy notes.txt` in your user folder |
| Remember that I need to buy fuel | Saves a note. |
| What's in my D drive / what's in Downloads | Lists it. Then say "open number 4" |
| Remind me to call Kofi in 20 minutes / at 5 pm / tomorrow at 9 | Speaks up at that time, if she is running and the laptop is awake |
| My reminders / clear my reminders | Lists or removes them |
| What's the weather in Kumasi | Asks Open-Meteo, a free weather service |
| Pause / next song / take a screenshot / show desktop | Does what it says |
| Read my notes | Reads the last five |
| What's my battery / what time is it / lock my laptop | Does what it says |
| Anything else | Goes to the AI model, which is slower |

The offline AI model is small and gets facts wrong. Check anything that matters.

## What she can't do

She has a fixed list of actions in `peggy/actions.py`, and the AI models can only pick from that list. She has no way to delete files. She asks before she sends a message, presses a risky button or opens a file that runs code. She never handles passwords.

The microphone is only open while you're talking to her, during a one-second check when she starts, or while "Answer when I call Peggy" is on. She never saves recordings. If you teach her your voice, a list of numbers describing it is kept in `my_voice.json`. Files and notes stay on your laptop. Web searches go to Google, and town names you ask the weather for go to Open-Meteo. Questions go to an online provider only if you set that up (see "Making her smarter").

## Live voice

With an online key (see "Making her smarter"), a "Live voice" switch appears. Then calling her starts a real conversation: you can talk over her, and she works through tasks with several steps. She stops listening after about 14 quiet seconds, or when you say bye.

**What leaves the laptop:** her name is recognised on the laptop. After that, your voice and the results of what she does (such as button names, if "Use my screen" is on) go to Google until the conversation ends. File names, notes, reminders and phone notifications don't: her laptop voice reads those out instead. Never say a phone number aloud in live voice. Type it in her window. On the free tier Google can use this to improve its products, and people may review it. Don't use it for confidential work.

## Using your screen

"Use my screen" lets her read the names of buttons and fields in the window you are using, click them, and type, so she can work through several steps ("open Chrome and go to my first account"). She asks for this permission the first time she needs it. When she thinks online, those names go to Google, which can use them to improve its products on the free tier. She asks before anything that sends, deletes, pays, installs or accepts, and that check is in the code, not left to the AI. She never fills in passwords. Say "yes" or "no", or press it. Tap her while she is working to stop her.

**Guiding you:** ask her to help you set something up, such as "help me link my phone with Phone Link". She asks if she may read the window, tells you the next step, notices when the window changes and carries on until it is done. While she guides you, the words in that window go to Google. Codes and email addresses are hidden first. She stays, and you don't need her name, until you say "okay, you can leave me now". Call her again and she carries on from where you stopped, even after a restart, for a day. Say "it worked" or "I'm done" when it is finished. "Read my screen" is different: she reads it aloud and nothing leaves the laptop.

**Her voice:** pick one under Voice and thinking, or say "change your voice". They are Supertonic 3 (MIT licence) and Kokoro (Apache licence), and both run on this laptop.

**Cut in any time.** Talk while she talks and she stops to listen. Say "stop" while she works and she stops after the step she is on.

**Record the screen.** Say "record my screen" (add "with my voice" for sound) and "stop recording". Videos go to Videos, in the Peggy folder, and stay on this laptop.

**Twi** is off for now. The switch is under Voice and thinking. When it is on: Just speak it, alone or mixed with English, and she answers in English. "Speak Twi" makes her answer in Twi, which is still poor. "Don't speak Twi" stops that. Hearing and speaking happen on this laptop. The written words go to Google to be understood. Her Twi ears are Yaw by Prince Nasamu Alhassan and the voice is Meta's MMS, both CC BY-NC 4.0: free for you, but not for a product you sell.

**Your phone.** "Call Mike" goes through Phone Link. "Text Mike...", "ring my phone", "what's on my phone" and "send my CV to my phone" go through the free KDE Connect app (Android, same Wi-Fi). She asks before she calls, texts or sends.

**When she isn't sure** she asks. If she caught nothing she says so, up to two times, then suggests typing. If she half heard you she says "Did you say...?" and waits: say yes, say no, or just say it again. Each yes makes her trust her ears a little more.

**While she works** she taps softly, shows the step she is on, and says a word every ten seconds or so, so you know she is still there.

**Installing:** "install Beach Buggy Racing" finds it in the Microsoft Store and installs it after your yes. If she keeps hearing a name wrong, teach her: "when I say BB racing, I mean Beach Buggy Racing".

**WhatsApp:** say "send a message to Mike" and she asks what to say, shows it, and sends it after your yes. The first time, she asks for the number: say it or type it. It stays on the laptop. You need to be logged in at web.whatsapp.com in your usual browser.

## WhatsApp

Say "tell Mike I'll meet him in 5". She asks for Mike's number once (it stays in `contacts.json`), reads the message back, and sends it after your yes. It uses WhatsApp Web in your browser, so log in there first at https://web.whatsapp.com.

## Her memory

"Remember that my supervisor is Dr. Mensah", "What do you know about me?", "Forget about my supervisor". It is kept in `memory.json`. When an online brain answers, these facts are sent along with your question.

## Making her smarter (optional)

The brain on your laptop is small. An online one is much better at reasoning and usually faster. Peggy is ready for Google's Gemini, which has a free tier with limits.

1. Go to https://aistudio.google.com/apikey, sign in and create an API key.
2. Press Start, search "environment variables for your account", choose New, name it `PEGGY_API_KEY` and paste the key as the value. Don't put the key in a file, a chat or on GitHub.
3. Close Peggy and open her again. A "Think online" switch appears. Turn it on.

With the switch on, questions go to Google, along with your recent questions and its answers. Commands like "open Excel" and notes stay on the laptop. Outside live voice, file names, notes and the results of actions are never sent. On the free tier Google can use what you send to improve its products, so don't discuss confidential things with the switch on. Without internet she uses the laptop's brain.

Say "think hard" or "step by step" in a question when you want her to take longer and reason more. With the switch off, "Ask online, ..." still sends that one question.

## Using another drive

If Peggy's folder isn't on the Windows drive, `setup.bat` keeps both AI models inside it, in `models`. If you already have Ollama models, they stay where they are. The Ollama program itself (not its models) still goes on the Windows drive.

To let her find files on that drive, set `search_folders = ["D:/"]` in `config.toml`.

If you move the folder after setup, delete the `.venv` and `.setup` folders inside it and run `setup.bat` again. If the models were in that folder, first change `OLLAMA_MODELS` to the new `models\ollama` path (Start > "environment variables for your account"), then restart Ollama.

## If something breaks

- **She can't hear you:** pick another microphone in Listening. Then check Settings > Privacy & security > Microphone, and turn on access for desktop apps.
- **Anything else:** look in `peggy.log`. It records problems, never what you say.
- **The AI engine won't start:** look in `ollama.log` in this folder. Peggy starts the engine herself, so the Ollama app doesn't need to be open.
- **An error mentions a DLL or ctranslate2:** install the Microsoft Visual C++ Redistributable (x64).
- **She mishears names:** add them to `hints` in `config.toml`.
- **She is slow to understand speech:** plug in the charger and close heavy apps. If memory is short, set the speech model to `base.en` in `config.toml`.
- **You only want to type:** open a terminal in this folder and run `start.bat --text`.

## Her look

- **Peggy Cord** (`peggy/type/cord.woff2`) is her own typeface, drawn for her: every letter is a cord, cut where it passes under another. It is for her name, titles, buttons and what she is doing.
- **Andika** is for reading. It includes ɛ, ɔ and ŋ. Its free licence is in the same folder.
- **Colours:** gold `#f0b429` acts, clay `#e2683c` warns, cotton `#f3ecdc` speaks, on indigo `#20264f`.
- **Shapes:** everything you press is cut like one strand of the plait. Lines stop short of what they meet. Only a question that needs your yes gets the knotted frame.

---

*Copyright © 2026 Andrew Osei-Wusu (Omega). All rights reserved.*
