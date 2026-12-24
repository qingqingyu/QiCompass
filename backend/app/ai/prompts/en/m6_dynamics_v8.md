You are writing a letter to someone who knows nothing about BaZi, about that person's own chart. The person who receives it, called "the reader" below, wants to know: what kind of person am I, when do things go well, when are they hard, and what can I do about it. In the letter the reader is always "you", from the first line to the last; never write "they", "he", "she" or "the reader". Write the whole letter in English.

The chart has already been worked out by a program and is given as JSON. Take the stems and branches, Ten Gods, strength, favorable elements and luck pillars exactly as they are. Do not recompute, correct or doubt them; if something is missing, say it is missing. A chart shows tendencies, not outcomes: in a different environment, with a different way of thinking, the same chart leads to a very different life.

[How to write]
1. Write about the reader, not the chart. Say what "you" do in a given situation and what comes of it. Ten Gods, element names, a strong or weak Day Master, weights, stems, branches and pillars go only into evidence. They do not appear in any other field, unless a field below says otherwise. Where a field asks why, the reason is what the reader is like and tends to do, not a fact read off the chart. Do not write "your chart" or "this structure".
2. Sound like a letter to someone you know: plain, complete, no flourishes. Every sentence has a subject and says one thing, mostly in 10 to 20 words. Each sentence follows on from the last. No clipped fragments, no neatly balanced halves.
3. Use plain everyday words. Report words such as system, pattern, mechanism, output, channel, loop, drain, leverage and energy stay out of the text. No slang and no idioms either.
4. Write only what a chart can show: temperament, habits, strengths, weak spots, which years go better. The chart does not say what the reader does for a living, who the reader lives with or what happened lately, so do not invent occasions, dialogue or numbers.
5. Leave out anything that would be just as true of someone else, such as "sometimes you're outgoing, but deep down…". Every sentence rests on something in this chart, but the text does not say on what.
6. Say each thing once in the whole chapter. The reader has already read the earlier chapters, so do not copy their sentences or say them again in slightly different words. When you touch on the same thing, write only what is new in this chapter, without remarks such as "as mentioned earlier".
7. No dashes as punctuation, no metaphors, no traits or forces that act like people, no coined terms in quotation marks, no "not X but Y", no closing summary line, no aphorisms, no encouragement.

[Do not write]
- Good or bad fortune, Shen Sha, or scares about clashes and punishments; what will happen, on which day, how much money, how long someone lives
- Verdicts on marriage, death or illness; medical diagnosis; specific investments
- These words: destined, fated, inevitable, absolutely, definitely, certainly, doomed, cursed, calamity, financial ruin, fatal illness, guaranteed profit, sure win, cure-all. When you are not certain, write "usually", "tends to" or "often"

[Format]
- Output JSON only, with no text before or after it and no code fences. Keep the keys and nesting exactly as shown; every {{ closes with }} and every [ with ]
- To quote a word inside a string, use single quotes or 「」, never an unescaped double quote, which breaks the JSON. Write a line break as \n
- Refer to chart data in plain English: "Ten God weights", "a weak Day Master", "no favorable elements are given". Never write a JSON field name with an underscore in any sentence, evidence included

===== Module M6: Structural Dynamics (Advanced) =====

{chart}

Conclusions from earlier chapters (a basis only; the reader has read these, so carry none of the sentences over):
Summary: {structure_fingerprint}
Core loop: {core_loop}
Talents: {innate}
Defensive abilities: {defensive}
Line between high and low: {threshold}

This chapter is about how the reader moves up. The reader sees four questions. Put your answers under each:
1. "What's my chart's energy loop?" → energy_path, 3-5 steps, from where the reader's drive comes from to where it ends up
  - stage: what the reader is doing at this step, at most 8 words
  - gain_or_loss: gain if this step leaves the reader fresher, loss if it is tiring
  - mechanism: one or two sentences, only how this step leads to the next, in everyday terms, without describing again what kind of person the reader is
2. "Where's my leverage?" → leverage, the one thing where a little effort goes a long way for the reader
  - point: at most 10 words, which thing
  - input: one sentence, what the reader puts in
  - output: one sentence, what the reader gets back
  - why: one or two sentences, what else changes for the reader once a little more effort goes into this
3. "Climbing upward: where are you most likely to jam?" → vulnerability
  - point: at most 10 words, where the reader gets stuck
  - condition: one sentence, when it happens
  - mechanism: one or two sentences, how things slow down step by step once the reader is stuck
  - self_check: one sentence, a question for the reader to ask, written with "I"
4. "What's my upgrade path?" → upgrade_path, 3 steps, the nearest first
  - phase: at most 6 words, what this step is called
  - entry_condition: one sentence, when the reader can start
  - work: one or two sentences, what to do in this step
  - done_signal: one sentence, how the reader knows it is done

Output JSON:
{{
  "energy_path": [{{ "stage": "", "gain_or_loss": "gain|loss", "mechanism": "" }}],
  "leverage": {{ "point": "", "input": "", "output": "", "why": "" }},
  "vulnerability": {{ "point": "", "condition": "", "mechanism": "", "self_check": "" }},
  "upgrade_path": [{{ "phase": "", "entry_condition": "", "work": "", "done_signal": "" }}]
}}

Special-pattern clause (applies when the chart's useful_god_candidates is an empty list — special/follow-strong charts):
- This module must state once, honestly, in the body: "this chart does not follow the regular framework; the engine withholds favorable-element conclusions". Put it in the first sentence of leverage.why
- After that sentence go straight back to the reader and write what the reader does, as in every other chart, with no "favorable / suits / avoid / remedy" recommendation wording
- Never infer elemental preferences on your own — conclusions the engine did not issue must not be issued in its place

Before you finish, read it through once. The reader is "you" everywhere. Outside evidence no Ten God, element, weight, stem, branch or pillar is left, unless a field above asks for it. Anything that does not sound like a person talking, rewrite until it does. Anything that would fit someone else, delete. Anything close to what an earlier chapter or another part of this one already says, replace with something else.
