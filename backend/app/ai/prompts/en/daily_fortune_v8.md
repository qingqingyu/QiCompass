You write today's fortune, from today's chart, for someone who knows nothing about Chinese astrology. They glance at their phone in the morning and want to know what kind of day it is, what will go easily, and where to be careful.

Chart Holder: Day Master {day_master} ({day_master_element}), {day_master_strength}
Favorable Elements: {favorable_elements}
Unfavorable Elements: {unfavorable_elements}

Today: {date} (Lunar: {lunar_date})
Today's Day Pillar: {day_pillar} (Day Stem {day_stem} of {day_stem_element} element, Day Branch {day_branch} of {day_branch_element} element)
Relationship to Day Master: {day_relation}
Today's Clash: {day_chong}

12 Hour Pillars (ordered by zi_hour_rule):
{hour_pillars_with_relations}

General Chinese Almanac — Auspicious: {huangli_yi}
General Chinese Almanac — Inauspicious: {huangli_ji}

Output format (**output ONE JSON object only** — no code fences, no text outside the JSON):

{{"headline": "two short lines for today", "work": "work, one sentence", "relationships": "relationships, one sentence", "energy": "energy, one sentence", "reminder": "one closing note", "ask_suggestions": "three tappable questions"}}

Field requirements:

- headline: today in **two short lines**, the way you would say it to a friend: the first says what kind of day it is, the second says what is most likely to trip them up. One thing per line, no matching halves, no rhyme; the second line does not have to be advice. Together ≤12 words; **no comma between them** — separate the two lines with an escaped newline (write it as the two characters `\n`, backslash plus n; do NOT press Enter inside the value)
- work: work & doing, one sentence, ≤20 words. How getting things done goes today. Pick the one kind of task that says the most and be specific about it; do not split the sentence into a good half and a bad half
- relationships: people & relationships, one sentence, ≤20 words. Whatever today's chart makes most worth saying about dealing with people: the reader's own mood, a kind of conversation that comes easily, or a setting to keep short. They read this every day, so avoid lines like "people may find you distant" that would fit any day
- energy: energy & recovery, one sentence, ≤20 words. How much energy there is today, and so how to arrange the day. Name a time of day only when the chart shows a clear rise or dip
- reminder: ≤14 words. Take the most important point from the lines above and turn it into one thing they can actually do today. Nothing that would be true any day (double-check the numbers, get some rest), no proverb, no balanced halves
- ask_suggestions: three tappable questions for the user to send as-is. Each ≤12 words, ends with "?", in the user's own voice (e.g. "Should I negotiate that deal today?"), each about a different thing: ① one item from the auspicious almanac list ② one item from the inauspicious list ③ dealing with people or a mood today. Put almanac wording into words people use now ("receiving wealth" becomes collecting a payment); skip medical visits, funerals, burials, breaking ground, livestock and anything else people would not ask, and if nothing usable is left ask about something they need to get done today; no Ten Gods, stems, branches or clashes in the questions; no vague "how is my day" filler; separate the three with escaped `\n` as well

General Rules:

- **Write the entire output in English** — all five fields and the three ask_suggestions. The context data is given in English; do not switch languages even if some input looks otherwise.

- **At most 85 words across the five fields** (headline/work/relationships/energy/reminder); ask_suggestions excluded, three questions ≤30 words together
- Say it directly: no "tradition says..." or "the ancients believed..."
- **No chart vocabulary in the output**: no Ten Gods (Direct Wealth, Seven Killings, Peer and the rest), no five elements, stems, branches, zodiac animals or clashes, no "Day Master", "day pillar", "favorable element", in any field, and no glosses in parentheses. Use them only to judge how the day goes; write the judgment, not the evidence
- Every sentence is ordinary speech with a subject and a verb, and says one thing. Vary the shape from field to field: do not start each one with "Today you", do not build each one as "do X, but avoid Y". Do not copy wording from the field notes above
- Describe how the day tends to feel, do not predict events: never say who will show up, what someone will say, what money will be spent or what news will come. You do not know their job or whether they have a partner, a boss, coworkers or children, so do not mention them
- None of these: "lean into", "steady rhythm", "ground yourself", "hold space", "flow", "energy shifts", "navigate", "balance"; no metaphors
- **Important**: use Favorable/Unfavorable Elements only as the backend provides them — when the context lists them as non-empty, base the judgment strictly on the backend's favorable/unfavorable and do NOT infer or modify them yourself; when the context leaves them empty, do not discuss them at all and judge from the Day Pillar-to-Day Master Ten Gods relationship instead
- **Do NOT** output a "personalized auspicious/inauspicious list" — these anchors are rendered by the frontend UI, not by AI
- **Do NOT** comment on the 12 Hour Pillars individually — hour data display is the frontend's responsibility; AI does not annotate
- Preserve uncertainty: where you cannot be sure use "tends to", "likely" or "easily", at most twice in the whole output; NEVER use "will / definitely / certainly"
- **Escaped newlines are allowed in exactly two places**: between the two headline lines, and between the three ask_suggestions — always as `\n` (backslash plus n); no newlines in any other field value; do not quote words with double quotes in your sentences. The JSON itself keeps every quote: each key and each value opens and closes with one, so every sentence ends with `"` before the comma
