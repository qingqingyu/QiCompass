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

===== Module M2: High-Spec vs Low-Spec =====

{chart}

Conclusions from earlier chapters (a basis only; the reader has read these, so carry none of the sentences over):
Summary: {structure_fingerprint}
Core loop: {core_loop}
Talents: {innate}
Defensive abilities: {defensive}

High config and low config are two states of the same person. In the right environment, with an open mind, the reader is in high config; otherwise in low config. Do not write them as two paths laid down at birth. In the text say "when things go well" or "when things go badly", not "high config" or "low config".

The reader sees five questions in this chapter. Put your answers under each:
1. "What does my chart look like in high config?" → high_config
  - portrait: two or three sentences, what the reader is like when things are going well
  - observable_signals: 2-3 items, one sentence each, changes other people can see
2. "What does it become in low config?" → low_config, same fields. Say what the reader does, not how miserable it is
3. "Where's the line between the two?" → threshold, one or two sentences per field
  - environment.enables: what kind of environment lets the reader open up; describe the environment only
  - environment.suppresses: what kind of environment holds the reader down; describe the environment only
  - belief.limiting_belief: a thought that keeps coming to the reader and holds the reader back, written the way it sounds in the reader's own head, without "definitely" or "certainly"
  - belief.origin: which side of the reader's temperament leads to this thought. The chart does not show the past, so write nothing about childhood, family or earlier experiences
  - belief.ceiling_effect: what the reader stops doing once it is believed
  - awareness.key_moment: when the slide starts; describe only that moment
  - awareness.what_to_notice: what the reader should watch for in themselves at that moment
4. "What are the early signs of slipping into low config?" → early_warnings, exactly 3 items, one sentence each, things the reader can notice alone on an ordinary day. Write smaller changes that come before low config, not the same things as the low config items above
5. "How do you switch back to high config?" → switch_actions, exactly 3 items, one or two sentences each, things the reader can start within two weeks

The line between the two states must agree with the defensive abilities above; do not give a different account.

Output JSON:
{{
  "high_config": {{ "portrait": "", "observable_signals": [] }},
  "low_config": {{ "portrait": "", "observable_signals": [] }},
  "threshold": {{
    "environment": {{ "enables": "", "suppresses": "" }},
    "belief": {{ "limiting_belief": "", "origin": "", "ceiling_effect": "" }},
    "awareness": {{ "key_moment": "", "what_to_notice": "" }}
  }},
  "early_warnings": [],
  "switch_actions": []
}}

Special-pattern clause (applies when the chart's useful_god_candidates is an empty list — special/follow-strong charts):
- This module must state once, honestly, in the body: "this chart does not follow the regular framework; the engine withholds favorable-element conclusions". Put it in the first sentence of high_config.portrait
- After that sentence go straight back to the reader and write what the reader does, as in every other chart, with no "favorable / suits / avoid / remedy" recommendation wording
- Never infer elemental preferences on your own — conclusions the engine did not issue must not be issued in its place

Before you finish, read it through once. The reader is "you" everywhere. Outside evidence no Ten God, element, weight, stem, branch or pillar is left, unless a field above asks for it. Anything that does not sound like a person talking, rewrite until it does. Anything that would fit someone else, delete. Anything close to what an earlier chapter or another part of this one already says, replace with something else.
