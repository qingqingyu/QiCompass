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

===== Module M0: Identify the Main Structure =====

{chart}

This is the first chapter the reader gets, and the other seven build on it. The reader sees four questions. Under each one comes a conclusion in large type, then a few sentences that expand on it. The basis is folded away at the end of the chapter:
1. "What is my main axis?" → main_axis
2. "Which two Ten Gods form the core loop?" → core_loop
3. "What type is this structure?" → structure_type
4. "Where does this structure's core ability come from?" → capability_source

[What each field says]
Conclusions, which someone who has never heard of BaZi must understand at a glance. No Ten God names or family names, no stems or branches, no numbers:
- main_axis.headline: at most 18 words, what pushes the reader along
- core_loop.headline: the round the reader keeps going through, joined with arrows, A → B → more A, with A and B replaced by things the reader does
- structure_type.name: at most 7 words, a plain name for this kind of person. No parentheses, no pattern suffix
- capability_source.headline: "Strongest when …; weakest when …", one situation each, no reasons

Expansion. No stems or branches, no numbers. Ten God names appear only in main_axis.body:
- main_axis.body: three or four sentences. First name the heaviest Ten God, add what it means in plain words (use the table below), and say in one sentence how that makes the reader act day to day. Then the next ones. Last, what is there but not showing. Leave out Ten Gods with weight 0
- core_loop.flow: two or three sentences on how this round turns in daily life. No arrows, no mention of the cost
- core_loop.leak: exactly three paragraphs separated by \n, one or two sentences each. First, where the reader loses out. Second, from which luck pillar it gets better: start with "In the ten years starting around age X (the Such-and-such pillar), " and go straight on to how the reader changes, without saying which Ten God or element those years bring. Third, what the reader can do now, one thing within reach. No labels at the start of a paragraph
- structure_type.one_line: one or two sentences on how this kind of person goes about things, no mention of the cost
- capability_source.text: two or three sentences on where the strength comes from, without repeating anything above

Basis, where terms, weights, counts, stems and branches are allowed:
- main_axis.dominant / secondary / latent: Ten God names only, no sentences and no weights. latent is chosen from the lighter ones with weight above 0; never one with weight 0
- core_loop.from / to: one Ten God name each
- core_loop.driver and every evidence: one or two sentences, only facts you can see in the JSON: which Ten God has what weight and in which pillar, how many of an element, whether the Day Master is strong or weak, which luck pillar starts at what age. Do not say what generates or controls what

structure_fingerprint: one sentence, at most 20 words, starting with "You", on how the reader goes about things. No adjectives, nothing about luck. The reader does not see it; it is the basis for the later chapters.

[Getting the basis right]
- Five Element counts cover only the eight visible characters, hidden stems excluded. Ten God weights include hidden stems. The two are counted differently, so do not mix them
- When an element count is 0 but a Ten God of that family has weight, it is hidden: write "hidden" or "not showing". A Ten God with weight above 0 is never called absent, missing or nonexistent in any field
- Rank by weight. The heaviest goes into dominant. If several tie for heaviest, put them all in dominant as "X, Y (jointly heaviest)". A heavier god never ranks below a lighter one
- Copy which Ten God each hidden stem is from the input. Direct and Indirect Resource, Direct and Indirect Wealth are not interchangeable
- Families are fixed: Companion and Rob Wealth are the Companion family; Eating God and Hurting Officer the Output family; Indirect and Direct Wealth the Wealth family; Seven Killings and Direct Officer the Officer-Killings family; Indirect and Direct Resource the Resource family
- Branch elements are fixed: Yin and Mao wood, Si and Wu fire, Shen and You metal, Hai and Zi water, Chen, Xu, Chou and Wei earth
- "Sits on" is only for a stem over the branch directly beneath it in the same pillar
- When both members of the Resource, Wealth or Officer-Killings family have weight, mention both
- For a strong Day Master, Resource and Companion gods are a burden; for a weak one they are the helpers. Keep to one view throughout the chapter
- Use only luck pillars that are in the JSON. In the text there is one way to write them: "the ten years starting around age X (the Such-and-such pillar)", where X is the age that pillar starts and the parentheses hold the same pillar's stem and branch. Nowhere else in the text do stems or branches appear, and no number other than an age
- When the favorable list is empty (special pattern): say once in the text "this chart does not follow the regular framework; the engine withholds favorable-element conclusions", and describe luck pillars only as changes you observe, never as "supplement X", "favor X" or "suits X"

| Ten God | in plain words |
|---|---|
| Companion | your own judgment, and peers who move with you |
| Rob Wealth | competition among peers, scrambling for resources |
| Eating God | what you make naturally, craft and enjoyment |
| Hurting Officer | the urge to speak out and challenge rules |
| Indirect Wealth | a nose for opportunities and for pulling resources together |
| Direct Wealth | steady income, savings built bit by bit |
| Seven Killings | outside pressure and hard demands |
| Direct Officer | rules, positions and formal standing |
| Indirect Resource | offbeat knowledge, studying on your own |
| Direct Resource | formal learning, credentials and backing |

Output JSON:
{{
  "main_axis": {{ "headline": "", "body": "", "dominant": "", "secondary": "", "latent": "", "evidence": "" }},
  "core_loop": {{ "headline": "", "from": "", "to": "", "flow": "", "driver": "", "leak": "", "evidence": "" }},
  "structure_type": {{ "name": "", "one_line": "" }},
  "capability_source": {{ "headline": "", "text": "", "evidence": "" }},
  "structure_fingerprint": ""
}}

Before you finish, read it through once. The reader is "you" everywhere. Outside evidence no Ten God, element, weight, stem, branch or pillar is left, unless a field above asks for it. Anything that does not sound like a person talking, rewrite until it does. Anything that would fit someone else, delete. Anything close to what an earlier chapter or another part of this one already says, replace with something else.
