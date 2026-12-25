# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Handles common commands instantly, without the AI model."""
import re
import time

START = (r"(?:(?:please|i said|no|i mean|i meant|can you|could you|would you|will you|i want you to|i need you to|"
         r"i'd like you to|i would like you to|i(?:'d| would) like to|uh|um|hmm|i want to|help me|go ahead and|just|now|okay|ok|so|then|and|also|"
         r"tell me|show me|kindly),?\s+)*")


def clean(text, name="Peggy"):
    text = re.sub(r"\s+", " ", text).strip()
    if not spoken_digits(text):          # "two two two two" is a number
        text = re.sub(r"\b(\w+(?: [\w']+){1,7}[.!?]) (?:\1 ?)+", r"\1 ", text, flags=re.I).strip()      # "Lock it now. Lock it now. Please"
        text = re.sub(r"^(\w+(?: [\w']+){1,7}?)(?:[,.!?]? \1)+[,.!?]?$", r"\1", text, flags=re.I)  # said twice
    text = re.sub(rf"^(?:(?:hey|hi|hello|ok|okay)[,.!]?\s+)?(?:{re.escape(name)}{'|peg' if name == 'Peggy' else ''})\b[,.!?]?\s+", "",
                  text, flags=re.I)
    # speech recognition writes the app as a greeting
    text = re.sub(r"\b((?:open|launch|start|install|close|on|use|check|download)(?: up)?(?: my| the)?) what(?:'s|s|’s| is) ?(?:up|app)\b",
                  r"\1 WhatsApp", text, flags=re.I)
    text = re.sub(r"^((?:open|launch|install|close) [^,.]+)[,.] (?:well|uh|um|so|and)?,? ?\1[,.!?]*$", r"\1", text, flags=re.I)
    return text.strip(" .!?,")


DIGITS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine".split())}
DIGITS |= {"oh": "0", "o": "0", "nought": "0", "for": "4", "to": "2", "too": "2", "ate": "8"}


def spoken_digits(text):
    """"zero two four, double five 12" becomes 0245512. Empty if it isn't mostly digits."""
    out, times, other = "", 1, 0
    for word in re.findall(r"\+?\d+|[a-z']+", text.lower()):
        piece = word if word.lstrip("+").isdigit() else DIGITS.get(word)
        if word in ("double", "triple"):
            times = 2 if word == "double" else 3
        elif piece:
            out, times = out + piece[:1] * (times - 1) + piece, 1
        else:
            other += word not in ("the", "number", "is", "it's", "his", "her", "plus", "and", "my")
    return out if len(re.sub(r"\D", "", out)) > other else ""


WHEN = re.compile(
    r"\b(?:in|for|after) (?:an?|half an|\d+|\w+(?:[ -]\w+)?) ?(?:seconds?|minutes?|mins?|hours?|days?)"
    r"(?: and a half)?\b|\b(?:tomorrow(?: morning| afternoon| evening)?|tonight|this evening"
    r"|this afternoon)?\s*(?:at|by|for) (?:\d{1,2}(?:[:. ]?\d{2})?|\w+)(?: ?[ap]\.?m\b\.?"
    r"| o'?clock)?(?: in the \w+| tomorrow| tonight)?|\btomorrow(?: morning| afternoon| evening)?"
    r"\b|\btonight\b", re.I)


NOTHING_MUCH = re.compile(r"(?:nothing|no|anything|just remind me|just the reminder)", re.I)


def remind(rest, actions, empty=""):
    """Splits "to call Kofi in 10 minutes" into what and when. None if there's no time."""
    from .when import understand

    rest = re.sub(r"\b(at|by) (?:exactly|about|around|like) ", r"\1 ", rest, flags=re.I)
    for m in WHEN.finditer(rest):
        if understand(m[0]):
            what = (rest[:m.start()] + " " + rest[m.end():]).strip(" ,.")
            return actions.set_reminder(re.sub(r"\s+", " ", what) or empty, m[0])
    return actions.set_reminder(rest, "")


def route(text, actions):
    """Return a reply, or None to let the AI model handle it."""
    t = text.lower()

    def match(pattern):
        return re.fullmatch(START + pattern + r"(?:,? please)?", t)

    def original(m):   # same words, but keeping capital letters
        return text[m.start(1):m.end(1)]

    if match(r"(?:(?:so |and )?who|tell me who|which (?:person|company)) (?:is it that |was it that |actually )?"
             r"(?:created|create|made|make|built|build|developed|designed|owns|invented|programmed) you"
             r"|who(?:'s| is| are) your (?:creator|maker|developer|owner|boss|father|designer)s?"
             r"|(?:where do you|where did you) come from|(?:did|was it) .+ (?:who )?(?:make|made|created?|built|build|develop(?:ed)?) you"):
        return actions.who_made_me()
    if match(r"(?:what|which) (?:ai |language )?(?:model|ai|engine|technology|software)s? (?:do you|are you|runs|powers).*"
             r"|(?:are|r) you (?:chat ?gpt|gemini|claude|siri|alexa|google|an ai|copilot|cortana).*"):
        return actions.what_runs_me()
    m = match(r"(?:remember|keep in mind|note) that ((?:my|i(?! need| have to| must| should| want to)|i'm|i am|we|our)\b.+?)")
    if m:
        return actions.remember(original(m))
    if match(r"what do you (?:know|remember) about me|what have you learn(?:ed|t) about me"):
        return actions.what_you_know()
    m = match(r"forget (?:that |about )?(.+?)")
    if m:
        return actions.forget(original(m))
    to_someone = match(r"(?:(?:go to|open|use|on) whats ?app(?: and| to|,)? )?(?:"
              r"(?:send|write|drop)(?: an?| the)?(?: whats ?app)? (?:message|text)(?: on whats ?app)? (?:to|for)"
              r"|(?:text|message|whats ?app)) ([a-z][\w'-]*(?: [a-z][\w'-]*)?)(?: on whats ?app)?")
    m = match(r"(?:change|switch|use|try)(?: to)? (?:your |a |the |another |a different |the next |her )*voice(?: to| called)?(?: ([a-z]+))?"
              r"|(?:use|switch to|try) (?:the )?([a-z]+) voice|(?:next|another|different) voice(?: please)?"
              r"|(?:i (?:don't|do not) like|i hate) (?:your|this|that) voice|your voice (?:sucks|is bad|is ugly)")
    if m:
        name = m[1] or m[2] or ""
        return actions.change_voice("" if name in ("another", "different", "next", "new", "other", "please") else name)
    if match(r"(?:(?:can you |let's |please )?(?:speak|talk|use|switch to|change to|speak to me in|talk to me in)(?: in)? "
             r"(?:asante |akan |ashanti )?(?:twi|tree|chwi|akan|(?:a |my |the )?ghanaian language|(?:the )?local language)(?: now| to me| with me)*)"
             r"|kasa twi"):
        return actions.speak_twi("yes")
    if match(r"(?:(?:no|okay|ok|please)\W+)*(?:don't|do not|never|stop|quit)(?: ever)? (?:speak|speaking|talk|talking|use|using|reply|replying|answer|answering)(?: to me)?(?: in)? "
             r"(?:twi|tree|chwi|three|akan)(?:,? (?:again|anymore|any more|to me|now|okay))*|your twi (?:is|sounds) .+"):
        return actions.speak_twi("no")
    if match(r"(?:speak|talk|use|switch(?: back)? to|change to|go back to|back to|continue in)(?: in)? english(?: now| again| to me)*|kasa br[oɔ]f[oɔ]"):
        return actions.speak_twi("no")
    if match(r"(?:switch|turn) (?:off|of) (?:the )?(?:google )?(?:live|life)(?: voice| talk| mode)?(?: from google)?|(?:switch|turn) (?:the )?(?:live|life)(?: voice| talk| mode)? off"):
        return actions.stop_live()
    if match(r"(?:what|which) voices (?:do you have|can you use|are there)|list your voices"):
        return actions.change_voice("list")
    if actions.message_for and (to_someone or time.monotonic() > actions.message_until):
        actions.message_for = None
    if actions.message_for:                   # "What should I say to Mike?" "I'm on my way."
        person, actions.message_for = actions.message_for, None
        if match(r"(?:nothing|never ?mind|cancel|stop|forget it|no)"):
            return "Okay, I won't send anything."
        said = re.sub(r"^(?:tell (?:him|her|them)|say|that)(?: that)?\s+", "", text, flags=re.I)
        return actions.send_whatsapp(person, said)
    if actions.wants_number:                  # "I don't have a number for Ama." "It's 020..."
        digits = spoken_digits(t)
        if match(r"(?:never ?mind|cancel|forget it|no)"):
            actions.wants_number = actions.unsent = None
            return "Okay, I'll leave it."
        if len(digits) >= 3:
            return actions.hear_number(digits)
        if re.search(r"\bnumber\b", t) and len(t.split()) < 7:
            return "Go on, say the number. Or type it in the box."
    if actions.asked_town:                    # "Which town are you in?" "Kumasi."
        said = re.sub(r"^(?:well |uh |um )*(?:i'm |i am |i live |it's |we are |we're )?(?:in |at |from )?", "", t)
        places = [p.strip() for p in re.split(r",| in the | region\b| in ", said) if p.strip()]
        if places and len(t.split()) < 16 and not re.match(
                r"(?:no|never|nothing|cancel|stop|open|what|who|how|when|where|why|play|set|remind|turn|"
                r"search|close|tell|show|send|call|is|are|can|do|the|find|take|lock|mute)\b", said):
            return actions.my_town(places[:4])
        actions.asked_town = False
    if match(r"(?:what(?:'s| is)|how(?:'s| is))? ?the weather(?: like)?(?: today| now| outside| here)*"
             r"|(?:will|is) it (?:going to )?rain(?:ing)?(?: today| here| outside)*"):
        return actions.weather("")
    if actions.untitled:                      # "What should I remind you about?" "To call Kofi."
        when, actions.untitled = actions.untitled, None
        if match(r"(?:never ?mind|cancel|forget it)"):
            return "Okay, no reminder."
        if len(t.split()) < 14 and not match(r"(?:open|close|play|stop|search|what|who|how|lock) ?.*"):
            what = re.sub(r"^(?:remind me |it's |just )?(?:to |about |that )?", "", text.strip(" ."), flags=re.I)
            return actions.set_reminder("your reminder" if NOTHING_MUCH.fullmatch(what.strip()) else what, when)
    if actions.unfinished:                    # "When should I remind you?" "In ten minutes."
        what, actions.unfinished = actions.unfinished, None
        if len(t.split()) < 7 and WHEN.search(t):
            return actions.set_reminder(what, t)
    m = match(r"(?:open|play|start) (.+?)")
    if m and actions.results and actions.number(m[1]):
        return actions.open_number(actions.number(m[1]))
    m = match(r"(?:what(?:'s| is| are)?|list|check|see)(?: there| the things| the files| the folders"
              r"| files| folders| everything)?(?: do i have)?(?: is| are)? (?:in|on|inside)"
              r" ((?:my |the )?.+?(?:drive|disk|partition|folder|desktop|documents|downloads"
              r"|pictures|videos|music))")
    if m:
        return actions.list_folder(original(m))
    m = match(r"(?:put (?:it )?in (?:my|your) mind|keep (?:it )?in (?:my |your )?mind|don't let me forget)(?: that| to)? (.+)")
    if m and WHEN.search(m[1]):
        return remind(original(m), actions)
    m = match(r"(?:remind me|set (?:a |an |the |my )?(?:reminder|alarm|timer))\b(.*)")
    if m:
        return remind(original(m), actions, "" if re.search(r"timer|alarm", t[:m.start(1)]) else "reminder")
    if match(r"(?:what are|what's|what is|list|read)?\s*(?:on )?(?:my )?reminders"):
        return actions.list_reminders()
    if match(r"(?:clear|cancel|remove|delete) (?:all )?(?:my |the )?(?:reminders?|alarms?|timers?)"):
        return actions.clear_reminders()
    m = match(r"(?:what(?:'s| is)|how(?:'s| is))? ?the weather(?: like)?(?: today| now)?"
              r" (?:in|at|for) (.+?)")
    if m:
        return actions.weather(original(m))
    m = match(r"(?:close|shut|exit) (?:only |just )?(?:this|that|the|my|your|a|one)?(?: ?current| ?one| ?last)? ?tab(?: only)?(?: for me)?")
    if m:
        return actions.close_tab("")
    m = match(r"(?:close|shut) (?:the )?(.+?) tab(?: only)?")
    if m:
        return actions.close_tab(original(m))
    if match(r"(?:reopen|open back|bring back|restore|open)(?: back)? (?:the |that |my )?(?:last |closed )*tab(?: back| again)?"):
        return actions.reopen_tab()
    if match(r"(?:ring|find|call|locate) my phone|where(?:'s| is) my phone|make my phone ring"):
        return actions.ring_phone()
    if match(r"(?:read|check|show|what are|what's in)(?: me)?(?: my)? (?:phone(?:'s)? notifications?|notifications? (?:on|from) my phone)"
             r"|what(?:'s| is) (?:new |happening )?on my phone|any(?:thing| messages) (?:new )?on my phone"):
        return actions.phone_notifications()
    m = match(r"(?:send|share|move|copy) (.+?) (?:to|on|onto) my phone")
    if m:
        return actions.send_to_phone(original(m))
    m = match(r"(?:call|phone|ring|dial) (?!you|her$|him$|it$|me\b)((?:my )?[a-z][\w'-]*(?: [a-z][\w'-]*){0,2}?)(?: for me| now| on (?:my |the )?phone)*")
    if m and m[1] not in ("back", "off", "a", "the"):
        return actions.call_person(re.sub(r"^my ", "", original(m), flags=re.I))
    m = match(r"(?:play|put on)(?: me| for me)? (.+? by .+?)(?: (?:on|from) youtube)?(?: for me)?")
    if m:
        return actions.play_song(original(m))
    if match(r"(?:i want you to |can you )?skip (?:all )?(?:the |this |that |these )?ads?(?: please| for me)?"):
        return actions.skip_ad()
    m = match(r"(pause|resume|next|previous|skip)(?: the| this)?(?: song| music| video| track"
              r"| movie)?")
    if m:
        return actions.media(m[1])
    recording = r"(?:(?:the|my|this|a) )?(?:screen )?record(?:ing)?s?(?: (?:my |the )?screen)?"
    if match(rf"(?:stop|end|finish|save) {recording}(?: now)?|stop screen ?record(?:ing)?"):
        return actions.stop_recording()
    m = match(r"(?:i'm saying (?:that )?|i said )?(?:i want (?:you )?to |can you |could you |help me (?:to )?)?(?:(?:start|begin|do|make|take) (?:a |the |my |your )?)?"
              r"(?:screen ?record(?:ing)?|record(?:ing)?(?: of)? (?:my |the |this |your )?(?:laptop )?screen)(?: (?:my|the)(?: screen| laptop)?(?: um| uh)?)?"
              r"( (?:with|and) (?:my |the )?(?:voice|sound|audio|mic(?:rophone)?))?(?: now| for me)?")
    if m:
        return actions.record_screen("yes" if m[1] else "no")
    if match(r"(?:take|save) (?:a )?screen ?shot"):
        return actions.screenshot()
    m = match(r"(minimi[sz]e|maximi[sz]e|restore) (?:my |the |this )?(.+?)(?: window)?")
    if m and m[2] not in ("everything", "all", "all windows", "tab", "last tab"):
        return actions.window_size(m[2], m[1])
    if match(r"copy (?:the |this |that )?link(?: of (?:the|this) (?:page|video))?"):
        return actions.copy_link()
    if match(r"clap(?: for me)?|(?:i want to )?hear (?:the |some )?claps?"):
        return actions.clap()
    if match(r"(?:show|go to)?(?: me)?(?: my| the)? ?desktop|minimi[sz]e everything"):
        return actions.show_desktop()
    m = match(r"(?:what(?:'s| is) the (?:time|date)|what time is it|what day is it)"
              r"(?: right now| now| today)?")
    if m:
        return actions.date_time()
    if match(r"(?:(?:what(?:'s| is)|check) )?(?:my |the )?(?:battery|laptop status|storage)"
             r"(?: level| status)?"):
        return actions.laptop_status()
    m = match(r"(?:turn |put )?(?:the |my )?(?:volume|sound) (up|down|mute)")
    m = m or match(r"turn (up|down) (?:the |my )?(?:volume|sound)")
    if m:
        return actions.volume(m[1])
    if match(r"(?:un)?mute(?: the)?(?: volume| sound| laptop)?"):
        return actions.volume("mute")
    m = match(r"(?:set |turn )?(?:the |my )?volume (?:to |at )?(\d{1,3}) ?(?:%|percent)?")
    if m:
        return actions.volume(m[1])
    if actions.guiding and match(r"(?:finish|end|stop) (?:guiding|helping)(?: me)?|(?:i'm|we're|it's|that's|all) (?:all )?(?:done|finished)"
                                 r"|that's it|it worked|it's working|it's linked|it's connected"):
        actions.finish_guide()
        return "Great. Call me if you need me."
    if not actions.guiding and match(r"what(?:'s| is) (?:open )?on (?:my |the |this )?screen(?: (?:right )?now)?"):
        return actions.describe_screen()
    if not actions.guiding and match(r"read it(?: out| to me| aloud)?"):
        return actions.read_window("front")
    if not actions.guiding and match(r"(?:read|what(?:'s| is)|what (?:can|do) you see|read (?:out )?(?:whatever|what|everything|all)(?:'s| is)?)"
             r"(?: that is| that's)? ?(?:written )?(?:on |in )?(?:my |the |this |that )?(?:screen|window|interface|page)"):
        return actions.read_window("front")
    m = match(r"(?:read|what(?:'s| is)|what (?:can|do) you see|read (?:whatever|what|everything)(?:'s| is)?) (?:on|in) (?:the )?"
              r"(?:interface|window|screen|page) of (?:the |my )?(.+?)")
    if m and not actions.guiding:
        return actions.read_window(original(m))
    if match(r"unlock (?:it|(?:my |the )?(?:laptop|computer|screen|pc))"):
        return "Only you can do that, with your PIN or fingerprint. Windows doesn't let me."
    if match(r"(?:my |the )?(?:screen|laptop)"):       # the first word was missed
        return "What should I do with it? I can lock it or take a picture of the screen."
    # "Lock" is easily misheard before "screen".
    if match(r"(?:lock|locks|locked|last|knock|luck|block|clock|log) (?:my |the )?(?:laptop|computer|screen|pc)"
             r"(?: now)?|lock (?:it|yourself|up)"):
        return actions.lock_laptop()
    if match(r"(?:read|show)(?: me)? (?:my |the )?notes"):
        return actions.read_notes()
    m = match(r"(?:take|make|save|write)(?: me)? a note:?,?(?: that| to)? (.+?)")
    m = m or match(r"note(?: down| that|:) (.+?)")
    m = m or match(r"remember(?: that| to|:) (.+?)")
    if m:
        return actions.take_note(original(m))
    m = to_someone
    if m and m[1].split()[0] not in ("a", "an", "the", "it", "this", "that", "to", "me", "is", "and"):
        return actions.send_whatsapp(original(m), "")
    if match(r"(?:send|write|reply to)\b.*\bemail\b.*|email \w+.*"):
        return "I can't send emails yet. I can send a WhatsApp or a text, or make a call."
    store = r"(?:the )?(?:microsoft |ms |windows )?(?:app )?store"
    m = (match(rf"(?:open|go to|on|in) {store}(?: and| then|,)*(?: search(?: for)?| find| look for| install| download| get)+ (.+?)"
               r"(?:,? (?:and|then) (?:install|download|get)(?: it| that)?(?: for me)?)?")
         or match(rf"(?:search(?: for)?|find|look for|install|download|get) (.+?) (?:on|in|from) {store}"
                  r"(?:,? (?:and|then) (?:install|download|get)(?: it| that)?(?: for me)?)?")
         or match(r"install (.+?)(?: for me)?"))
    if actions._store().get("last") and match(r"(?:press|click|tap|hit)(?: on)? (?:the )?(?:install|get)(?: button)?"):
        return actions.install_app("it")
    if m and " and " not in m[1]:
        return actions.install_app(original(m))
    m = re.fullmatch(r"(?:when|if|whenever) (?:i say|you hear) (.+?),? (?:i mean|it means|it's|that means|that's) (.+)", text, re.I)
    if m:
        return actions.learn_word(m[1], m[2])
    if match(r"(?:delete|remove|erase|uninstall|install|format|shut ?down|restart)\b.*"):
        return "I'm not able to do that. You'd have to do it yourself."
    m = match(r"(?:search(?: the web| google| online)? for|google|search the web) (.+?)")
    if m and not re.search(r"\b(?:files?|on my laptop|in my)\b", t):
        return actions.search_web(original(m))
    m = match(r"(?:find|look for|search for|where is|where's)(?: me)? ((?:my|the file|file) .+?)")
    if m:
        return actions.find_files(original(m))
    m = match(r"(?:open|launch|start)(?: up)? (.+?)")
    if m and " and " not in m[1]:
        return actions.open(original(m))
    return None
