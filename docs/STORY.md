# I missed Cortana, so I built Peggy

*By Andrew Osei-Wusu (Omega)*

I liked Cortana. I used her on campus, for small things. She set my reminders. She opened my apps. I half remember her dealing with calls too, and she did at least [tell you on the PC when you had missed one](https://news.softpedia.com/news/windows-10-pc-users-can-now-see-missed-phone-calls-and-send-text-messages-494969.shtml). None of it was clever, and I liked it anyway, because I could just ask. Then Microsoft let her go. They [retired the Windows app in 2023](https://support.microsoft.com/cortana) and pointed everyone to Copilot.

Copilot is not that. It annoys me, and that is the polite version.

I didn't want a chat box with a microphone attached. I wanted to say a name and have something happen, without opening an app first. Siri does it on a phone: the phone is locked, you call, it lights up, it answers. "Hey Copilot" [only works when the PC is unlocked and online](https://support.microsoft.com/en-us/microsoft-copilot/copilot-wake-word-hey-copilot). So the one moment I wanted most, my laptop sitting there locked and still answering me, was the one thing I couldn't have.

I had other people in my head too. Jarvis, obviously. The little assistant from the TVA in *Loki*. Sesame's Maya, because she sounds like someone and not something.

The idea goes back to 2024. I was in Level 200, my second year at university, when I noticed Cortana was long gone and began planning one of my own. The latest version of her was built on 24 December 2026, and by midnight she was on my laptop, answering, arguing with me, and closing the wrong window. Her name is Peggy.

![Peggy's window](images/window.png)

## What I was asking for

I wrote down what I wanted by complaining about whatever was in front of me. It came out as five rules.

1. **I call, she answers.** No app to open first. Any greeting, or none.
2. **She works when the laptop is locked,** unless I ask for something private.
3. **She finishes the job.** "Send Mike a message that I'll meet him in five" is one request, not five clicks.
4. **She stays until I let her go,** and if I call her back she picks up where we stopped.
5. **She has her own character.** Her own name, face and voice. And if somebody asks who made her, she had better know the answer.

The machine set the limits: a Dell Latitude 7440, 16 GB of memory, no graphics card worth mentioning. Whatever I built had to run beside Chrome.

## The shape of her

```mermaid
flowchart TD
    mic([Microphone]) --> cut[Cut into sentences]
    cut --> name{Was she called?}
    name -- no --> drop[Forget it]
    name -- yes --> ears[Speech to text]
    ears --> sure{How sure?}
    sure -- not at all --> again["Say it again?"]
    sure -- half --> check["Did you say...?"]
    sure -- sure --> route{Known command?}
    route -- yes --> act[Action]
    route -- no --> brain[Gemini, or Qwen offline]
    brain -->|picks a tool| act
    act --> risky{Risky?}
    risky -- yes --> ask[Ask me first]
    risky -- no --> done[Do it]
    ask -->|yes| done
    done --> voice([Her voice])
```

She runs as four kinds of process. A small **supervisor** starts her, brings her back if she crashes, and restarts her when her own files change, so an update lands while I'm using the laptop. The **body** holds the conversation. The **voice box** runs the speech models on their own, so that a slow sentence never freezes anything. The **pop-up** draws her on the screen.

## Hearing

Sound arrives in 30 millisecond blocks. A small segmenter follows the noise in the room and cuts out sentences, ending one after three quarters of a second of quiet.

**Was that for her?** I didn't want to be stuck with one magic phrase. A quick model, Whisper tiny, checks for a greeting and her name. If it isn't sure, the better model looks. Then a set of rules separates talking *to* her from talking *about* her. "What time is it, Peggy?" is a call. "I spoke to Peggy" is not.

**What did I say?** Most speech models stumble on a Ghanaian accent. I tried several, and NVIDIA's Parakeet TDT 0.6B understood me best. On my laptop it usually writes a sentence down in under four tenths of a second, without the internet.

**How sure is she?** This was the most useful thing I learned all day. Parakeet gives a probability for every piece of a word. We tested 180 clips of computer voices with noise mixed in, from clean to terrible, and turned those into one number per sentence:

| | Typical certainty |
|---|---|
| Heard correctly | 95 out of 100 were above 0.85 |
| Heard wrongly | 3 out of 4 were below 0.78 |

So she stopped guessing. Under 0.55 she says she didn't catch it. Between that and about 0.76 she asks "Did you say…?". Above it, she gets on with it. Each time I answer yes, she lowers the bar a little, because it means her ears were right.

## Talking over her

For the first half of the day I had to wait for her to finish. No person makes you do that.

The trouble is that her own voice comes out of the speaker and straight back into the microphone. LiveKit's audio processing takes out what she is playing, block by block, and what's left is me. When I start talking she drops to a third of her volume at once. Less than a second later she has checked whether those are real words and not just "yeah, okay". If they are, she stops and keeps listening to the same sentence, so I don't have to start again.

I tested that in a simulated room with an echo before it went near my laptop. The first test was the important one: she must never interrupt herself.

## Thinking

Simple commands never reach an AI. "Lock my screen" matches a pattern and happens immediately, even offline.

Everything else goes to Gemini, with a list of 48 tools. The model can't run code or reach into my files by itself. It can only name a tool and fill in the blanks. For longer jobs it works in a loop: look at the window, press something, look again, for at most 16 rounds or two and a half minutes. It sees a window as a numbered list of buttons and fields from Windows' own accessibility system, never as a picture.

Without internet she falls back to Qwen2.5 3B on the laptop. That one is slow and gets facts wrong, but it can still open Excel.

There is also a live mode, where Gemini listens and speaks directly. It is the most natural way to talk to her and the least private one, so it is a switch, and it was off until I turned it on.

**Am I hard-coding it?** I asked that more than once. The honest answer is partly. What she *can* do is code, because an AI can't record a screen by wishing. What I *mean* is mostly up to the model. The patterns in the middle are there for speed, and they are also where she breaks: "Start your screen recording" once made her look for an app called "your screen recording". Fewer patterns is the next big change.

## Speaking, and having a face

Her first voice was flat and I said so, less politely. I measured the free ones that run without a graphics card:

| Voice engine | Time to say a short reply* | |
|---|---|---|
| Piper (her first) | 0.08 s | Instant, and lifeless |
| Supertonic 3 | 0.57 s | Quick and clear |
| Kokoro | 1.07 s | The most natural |

<sub>*On a two-core test machine. My laptop has more cores.</sub>

Nine voices made it in. Mine is set to Bella.

She has no robot head and no glowing orb. She is three cords, gold, cotton and clay, plaited into a letter P with a small face in it. Call her and the cords grow out of the bottom corner of the screen and plait themselves together while you are still talking. When she is finished they come undone. The buttons are cut like a strand of the plait. Even her headline typeface is drawn from the same idea, where every letter is a cord that passes under another, and [the script that draws it](../tools/draw_typeface.py) is in this repository.

![The pop-up in the corner of the screen](images/popup.png)

## The lock screen

This was the point of the whole thing, so it mattered more than any other feature.

At 20:59 I locked the laptop, let the screen go dark, and called her. The screen lit up and she answered.

Two things about it aren't what I pictured. Windows doesn't let a normal program draw on the lock screen, so her animation can't show there. Her answer arrives as a notification. And she can't unlock the laptop for me, even with my permission. I asked her, twice. Windows only takes a PIN, a fingerprint or a face, and it is right to.

While the laptop is locked she won't open, search or read anything of mine. She says she'll do it once I unlock, and then she does.

## What she isn't allowed to do

An assistant that can press buttons can also press the wrong one. So the rules live in the code, where a model can't talk its way past them.

- Sending, installing, calling, paying, deleting, or pressing any button with a word like that on it needs my yes. The model can't say yes for me. The code checks that the word came from me, after the question.
- She never types into password, PIN or card fields.
- She has no tool for deleting files.
- Words inside a window or a web page are information, never instructions to her.

## What leaves the laptop

| | Stays here | Goes to Google |
|---|---|---|
| Her name being called | ✓ | |
| My voice, normal mode | ✓ | |
| The words of a question, thinking online | | ✓ |
| Names of buttons, when she works in a window | | ✓ |
| What I told her to remember, thinking online | | ✓ |
| File names, notes, reminders, phone notifications | ✓ | |
| Phone numbers I type | ✓ | |
| My voice, live mode | | ✓ |

Weather comes from Open-Meteo, so the name of the town goes there.

I got this wrong once. In live mode the names of files she found went to Google along with everything else, although I believed they stayed here. The log showed it. Now anything private is read out by her laptop voice, and the model only learns that it was done.

The API key sits in a Windows variable. It has never been in a file.

## The things that went wrong

A demo only shows the good ten seconds. These are from the same day.

**She closed all of Chrome.** I said close the tab. She closed the window, reopened it, apologised, and did it again. The model had a tool for windows and none for tabs, so it kept picking the nearest thing. The fix was a new tool, not a better prompt.

**She froze for a minute.** I asked for a folder called BLUR. She found a program with that name instead and stopped to ask if she should run it, in a way that live mode couldn't hear the answer to. I shouted at her. Then I felt bad and apologised to a laptop.

**She walked off in the middle of my sentence.** Her timer counted to when I *finished* talking, so a long answer that I started in time was thrown away. It was one comparison in the wrong place, and it made her feel rude.

**She asked me if I had said "Ha ha ha".** I was laughing at her joke.

**She said everything twice.** In live mode the model talks while it starts an action and then again when the action is done. Now her second sentence waits until the code has checked that it says something new.

**She recorded thirteen minutes of my screen and didn't show it.** There was no sign on the screen, so I thought nothing was happening. Now there is a badge with a clock, and she only says "recording" after real frames have been captured.

**Her Twi was terrible.** I wanted this one badly. The hearing was good: Yaw, a model trained on Twi and Ghanaian English, got about 88 of every 100 letters right on real recordings, and she opened WhatsApp from a Twi sentence. Then she answered with something no Ghanaian has ever said. I laughed, tried four more voices, and switched it off. It is still in the code, waiting for a voice that deserves it.

I found nearly all of these the same way. I used her, got annoyed, and read the log.

## What she still can't do

She doesn't hear anything when the laptop is asleep, and on battery Windows may stop her a few minutes after the screen goes off. She can't do email or a calendar. She gets lost in long jobs in apps she hasn't seen. Calls and texts through my phone are written and tested with stand-ins, but not proven on a real one yet. In a noisy room she still mishears me, although now she says so.

## How it was made

I didn't type most of this code. I built Peggy with Claude, Anthropic's AI, as my coding partner. I decided what she should be, tried every version on my own laptop, and was not gentle about what was wrong. Claude wrote the code, ran the tests and read the logs.

I'm saying it because it is true, and because it is the interesting part. A few years ago an assistant like this needed a company. This one needed a person with a clear picture of what he missed, one laptop, and an idea from 2024 that wouldn't go away.

Microsoft had Cortana, and let her go. I have Peggy.

---

*The numbers here come from tests and logs made while building her. The tests are in [`tests/`](../tests), and how to use her is in [the guide](GUIDE.md).*

*Copyright © 2026 Andrew Osei-Wusu (Omega). All rights reserved.*
