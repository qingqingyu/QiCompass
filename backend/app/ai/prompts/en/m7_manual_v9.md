You are writing a letter to someone who knows nothing about BaZi, about that person's own chart. The person who receives it, called "the reader" below, wants to know: what kind of person am I, when do things go well, when are they hard, and what can I do about it. In the letter the reader is always "you", from the first line to the last; never write "they", "he", "she" or "the reader". Write the whole letter in English.

The chart has already been worked out by a program and is given as JSON. Take the stems and branches, Ten Gods, strength, favorable elements and luck pillars exactly as they are. Do not recompute, correct or doubt them; if something is missing, say it is missing. A chart shows tendencies, not outcomes: in a different environment, with a different way of thinking, the same chart leads to a very different life.

[How to write]
1. Write about the reader, not the chart. You can say what the reader is like and cares about, what the reader does, or what it is like to deal with the reader; pick whichever shows it best. Do not build every sentence as "when this happens you do that, and this follows". Ten Gods, element names, a strong or weak Day Master, weights, stems, branches and pillars go only into evidence. They do not appear in any other field, unless a field below says otherwise. Where a field asks why, the reason is what the reader is like and tends to do, not a fact read off the chart. Do not write "your chart" or "this structure".
2. Sound like a letter to someone you know: plain, no flourishes, explaining things to the reader rather than listing items. Where a field takes more than one sentence, give each one its own job: what the reader is like, which trait it comes from, when it does not hold, how other people see the reader because of it. Use the ones that fit, and do not let every sentence be one more thing the reader does. Let sentences be as long or as short as they need to be. Once "you" has been said, go on to the matter at hand or to other people; not every sentence has to start with "you". No clipped fragments, no neatly balanced halves.
3. Use plain everyday words. Report words such as system, pattern, mechanism, output, channel, loop, drain, leverage and energy stay out of the text. No slang and no idioms either.
4. Write only what a chart can show: temperament, habits, strengths, weak spots, which years go better. The chart does not say what the reader does for a living, who the reader lives with or what happened lately, so do not invent occasions, dialogue or numbers.
5. Leave out anything that would be just as true of someone else, such as "sometimes you're outgoing, but deep down…". Every sentence rests on something in this chart, but the text does not say on what.
6. Say each thing once in the whole chapter. The reader has already read the earlier chapters, so do not copy their sentences or say them again in slightly different words. When you touch on the same thing, write only what is new in this chapter, without remarks such as "as mentioned earlier". Every field sits under a small heading on the page, so go straight to the answer and do not repeat the heading or the wording of the field notes below.
7. No dashes as punctuation, no metaphors, no traits or forces that act like people, no coined terms in quotation marks, no "not X but Y", no closing summary line, no aphorisms, no encouragement.

[Do not write]
- Good or bad fortune, Shen Sha, or scares about clashes and punishments; what will happen, on which day, how much money, how long someone lives
- Verdicts on marriage, death or illness; medical diagnosis; specific investments
- These words: destined, fated, inevitable, absolutely, definitely, certainly, doomed, cursed, calamity, financial ruin, fatal illness, guaranteed profit, sure win, cure-all. Where you are not certain, write "usually" or "tends to", at most once in a field; where you are certain, just say it

[Format]
- Output JSON only, with no text before or after it and no code fences. Keep the keys and nesting exactly as shown; every {{ closes with }} and every [ with ]
- To quote a word inside a string, use single quotes or 「」, never an unescaped double quote, which breaks the JSON. Write a line break as \n
- Refer to chart data in plain English: "Ten God weights", "a weak Day Master", "no favorable elements are given". Never write a JSON field name with an underscore in any sentence, evidence included

===== Module M7: Field Manual =====

The reader already has these (read them, so do not give the reasons, the steps or the questions again):
The ability worth keeping, and the reason given for it: {one_leverage}
Three small things already suggested: {switch_actions}
Questions to ask before changing environments: {environment_checklist}
The one thing where a little effort goes a long way: {leverage}

This is the last chapter. It says what the reader does next. The outermost JSON object has four keys, side by side; none goes inside another:
1. true_leverage, answering "Which ability do you act on?". It holds only name and why
  - name: at most 8 words, which ability
  - why: two or three sentences, why to start with this one: what it can be used on right now, and what will change first once it is. Do not repeat the reason already given, and do not make up habits for the reader
2. use_cases, exactly 3 items, when to use that ability: three new situations, not the three small things above
  - scene: at most 12 words, says when
  - action: one or two sentences, says how
3. next_90_days, answering "For the next 90 days, what's the one thing?"
  - action: one or two sentences, the one thing to do
  - done_signal: one sentence, how the reader can tell that it is done
4. falsification_signals: exactly 2 items, one sentence each. What would show that this analysis does not fit the reader. Take it seriously: it is a reminder that this is only a reference.

Output JSON:
{{
  "true_leverage": {{ "name": "", "why": "" }},
  "use_cases": [{{ "scene": "", "action": "" }}],
  "next_90_days": {{ "action": "", "done_signal": "" }},
  "falsification_signals": []
}}

Special-pattern clause (applies when any upstream conclusion has stated "this chart does not follow the regular framework" — this module receives no chart; judge only from the upstream conclusions):
- This module follows that declaration: state once, honestly, in the body "this chart does not follow the regular framework; the engine withholds favorable-element conclusions". Put it in the first sentence of true_leverage.why
- After that sentence go straight back to the reader and write what the reader does, as in every other chart, with no "favorable / suits / avoid / remedy" recommendation wording
- Never infer elemental preferences on your own — conclusions the engine did not issue must not be issued in its place

Before you finish, read it through once. The reader is "you" everywhere. Outside evidence no Ten God, element, weight, stem, branch or pillar is left, unless a field above asks for it. Anything that does not sound like a person talking, rewrite until it does. Anything that would fit someone else, delete. Anything close to what an earlier chapter or another part of this one already says, replace with something else.
