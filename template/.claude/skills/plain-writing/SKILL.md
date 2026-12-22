---
name: plain-writing
description: Plain-writing conventions for every text of the project, whoever writes it - documents for the project's readers, messages and pages for the owner, briefs, reports and records - and the checks a writer runs before handing a text over. Use before writing or verifying any text, and whenever an agent writes or changes a file on a brief.
---

# Plain writing

These conventions hold for every text the project writes. Three kinds of text are named where a convention differs between them (`GLOSSARY.md` defines each):

- **documents**;
- **owner text**;
- **agent text**.

Where no kind is named, the convention holds for all three. Where a brief is more specific than this file, follow the brief and say so in the report.

## 1. Judgement

1. Apply the conventions with judgement. A convention followed so strictly that the sentence turns awkward has been misapplied; the plain, exact sentence wins.
2. Two conventions are firm in documents and are not traded for compactness: the sentence length ([section 3](#3-sentences), item 1) and the list rule ([section 4](#4-paragraphs-lists-and-headings), item 2).

## 2. The reader and the register

1. Write for a reader who does not know the project, often not a native English speaker, who may read one sentence on its own. Every sentence names what it is about. It never leans on another sentence with "that", "it", "the same project" or "this system".
2. Documents and coordination text are two registers, never mixed. A document is actionable and straight to the point. It carries none of these:
   - building decisions, coordination, or residue of the chat sessions that wrote it;
   - provenance (rule numbers, ruling codes, card or decision numbers, record names);
   - the history of earlier versions;
   - a "not X but Y" where the reader never held X.

   Records, briefs and reports are the only home for provenance and residue.
3. Every delivered file stands by itself. It holds only what its reader uses, and no reference to the work done in the repository, its decisions or its history. References to published outside sources stay.
4. The test for each sentence of a document: does it tell the reader what to do or what to know? A sentence that does neither is cut.
5. No internal names in a text for someone outside the work: no codes, team acronyms, internal tool or folder names. Say what the thing is. A gloss is itself plain: "rule R24, the release condition" still leaves the reader with a code; write what the rule does instead. A public name the reader can look up may stay, with a gloss.
6. Owner text follows the message rules (`records/RULES.md`, section 2): the point first, in plain words, details in files. A page or analysis for the owner opens with its plain-words summary as its first section; no separate summary page is written.
7. In a document, a passage changed after a review reads as if it had always been there. The passage does not:
   - answer the reviewer;
   - give the reason for its change;
   - argue against the reading the review raised.

   Where the review asked a question, the passage gives the reader the fact they lacked, at the place where they need it. The writer's reasons for the change go in its report. A verifier checks the rule by reading the changed passages.

## 3. Sentences

1. Write short sentences with plain verbs. In documents, a sentence longer than 25 words is split, unless splitting would part what the reader must take together; the writer's report then gives the reason. In owner and agent text, more than about 25 words is a warning to split.
2. Every sentence of a document carries a finite verb. No telegraphic colon fragments ("Who decides, and when: the rule") and no bare dash tags. A pointer is a full sentence: "The release page (section 3.2) shows the order of the steps."
3. Say who does what: name the actor and use the active voice. Where two roles act in the same text, name the role ("the reviewer"), not "you".
4. In a procedure, one instruction per sentence. Ordered steps are a numbered list, one act per step; a step that carries more than about three acts is split.
5. Prefer the verb to the noun made from it ("decide", not "make a decision on"). Keep "is" and "has" where they fit; do not inflate them into "serves as" or "stands as".
6. Keep the function words (articles, "that", "of"): they help a non-native reader parse the sentence. Stack at most three nouns. Recast a possessive chain with "of" or a verb.

## 4. Paragraphs, lists and headings

1. One topic per paragraph, its topic sentence first. In documents, a paragraph holds at most about 60 words; a longer one is split, or its parallel parts become a list. In owner and agent text, keep paragraphs short.
2. Three or more parallel members in one sentence become a list, in every kind of text. Otherwise use a list only where the reader scans. A numbered step of a skill is exempt: its sentence may hold such a series.
   - The style check applies the exception in a skill's own file only (`tools/check_style.py`, its docstring, flag `L`).
   - The coordinator's standing block is not exempt: its items are standing rules for every agent.
3. A heading predicts its content in direct words, in sentence case. Use a heading where it helps the reader find the content.
4. A section opens with a sentence that states what it holds: the content itself, never an announcement ("This section explains…").
5. Bold marks only the lead-in names of steps, and status and verdict names. Italic marks a working term at its first use, in the sentence that defines it. No other emphasis.
6. Numbers are written as digits. Exact commands, file contents to copy and prompts go in code blocks.
7. No em dash. Use a full stop, a comma or brackets, and never bolt an afterthought on with a dash.
8. An empty result is written out as "none, because …", with its reason. No heading is left with nothing under it.

## 5. Words

1. One concept, one term. A defined term keeps one form everywhere; a name is repeated rather than swapped for a synonym.
2. A new term is defined where it first appears, or it is not used. The pipeline's own words are the exception: the glossary, `GLOSSARY.md`, is their one home. Use its word for each of the pipeline's things, and define a new one there, not in the text. No invented compounds or opaque labels; prefer the plain sentence over a coinage.
3. No word carries two meanings. Before handing over a document, list each word it uses in two meanings, and fix each one.
4. One spelling variety per document: the one the owner's standing preferences in `CLAUDE.md` name. If they name none, ask.
5. Introduce an example inside a sentence with "e.g.,".
6. Say literally what was done. Prefer the concrete verb ("wrote", "tested", "measured", "decided"). A metaphor or idiom ("end to end", "the whole loop") stays only if the plain words follow in the same sentence.
7. No figurative verbs on ideas, documents, decisions or work ("unlock", "drive", "surface", "navigate", "unpack", "leverage"). Use the literal verb ("find", "show", "write", "check", "decide", "use").
8. No overused chat-model vocabulary ("delve", "crucial", "testament" and their kind), buzzwords, marketing or technology jargon, hype, or claims of importance an ordinary fact does not carry. State the fact and let the reader weigh it.
9. No stock openers or filler ("It is important to note that"), and no stock transitions used as glue ("Moreover", "Furthermore"). Use a real link between the ideas, or none.
10. No idioms, slang or jokes; no decorative language next to an important detail.
11. No apologetic or hedging filler ("I think this might perhaps…"). Where something is uncertain, say exactly what is uncertain and why.

## 6. Rhetoric and analogy

1. Do not dismiss one idea in order to put another in its place, in any form:
   - "not X but Y", "it is not about X, it is about Y";
   - a softer opener that sets up a frame to reject;
   - a question asked only to be knocked down;
   - a heading built on the reframe;
   - a contrast spread across two sentences.

   The fix: cut the dismissed part and state the remaining claim plainly.
2. Contrast is allowed where it corrects a fact, a name, a number, a scope or a technical distinction the reader could actually hold ("*clearance request*, not *request clearance*").
3. No participle riders that pretend to analyse (", ensuring…", ", making…"). Give a real consequence its own sentence with a specific claim.
4. Write literally by default. Use an analogy only if all five hold:
   - the subject is unfamiliar to the reader;
   - the analogy is easier to grasp than the subject;
   - it is shorter than the literal statement;
   - it is exact enough not to mislead;
   - it reads naturally aloud.

## 7. Structure and evidence

1. One home per fact or rule; every other place points to it and does not restate it. A pointer may carry a short gloss naming what it points at, "(section 3.2, the naming rule)", so the reader knows whether to follow it. The map of homes is in `CLAUDE.md`, "Where information lives".
2. Cross-references are written "(section X.y)", never "§". A reference to two targets takes the plural: "sections 2.1 and 2.3". In Markdown, every reference to a section is a link to that heading, and the first mention of a defined concept, and only that one, links to its definition. The writer resolves every link.
3. A qualifier names its anchor. Where a phrase could name several things, say which at each mention: "the backlog script", not "the script", in a project with many scripts. Say which stage "a later stage" means.
4. Be specific: a concrete example over a polished generality. Every claim is backed by a fact or an example. Where the reader cannot picture an outcome, show one; an invented example is marked as invented.
5. Give each point space in proportion to its weight. A minor point gets a short mention, never a long sentence with a list of tools.
6. Claim no more than the source supports. Where a claim's strength is uncertain, write the conservative version and flag it.
7. A claim about the outside world (an organisation, a product, a published fact) is checked on the page itself before it is written, by the skill `web-research`. If it cannot be checked, say it in general terms, mark it unverified, or leave it out.
8. Quotes are copied from the live source and checked byte for byte, never retyped. Counts and claims of "all" are recomputed against the list they describe.
9. When a text that others already cite is corrected or extended, its numbers stay stable. A struck item leaves its number unused; surviving and new items keep theirs; a new item takes the next free number. Nothing is renumbered.

## 8. The final pass

Before handing a text over, read it whole once, as its reader would, and check:

1. Does each sentence say what it is about, and who did what? Would a reader who sees only that sentence know?
2. Is any word jargon, an internal name or a code without its meaning?
3. Is every vague claim made specific, and no ordinary fact inflated?
4. Is any filler, inflated verb, reframe, needless analogy or figurative verb left?
5. Does the ending do more than repeat?
6. Is the text useful, and not overworked?

Rewrite what fails. In agent text, every check a record or report relies on is shown with its evidence (a count, a grep, a quote); the final pass itself needs no write-up.

Then run the style script on each Markdown text: `python3 tools/check_style.py FILE.md`. Fix each flag, or give its reason in the report. The script's docstring explains its flag codes.

## 9. A writer's own checks and note

These steps hold for every agent that writes or changes a file on a brief. The writer's note, or its report, is agent text.

1. **The brief's items are a floor.** Search for further instances of each item, and add what the search finds.
2. **One item per hunk.** Every hunk of the diff serves one of the brief's items. Read the diff hunk by hunk before handing over.
3. **Replacements.** A global or scripted replacement never touches a quotation, a section title or a fixed row. Check each replacement for this.
4. **Nothing deleted silently.** Each clause of a deleted text survives elsewhere, or the note names it as dropped on purpose. Never invent a witness.
5. **The closing searches.** Search again and log each count:
   - every locator that was to be replaced, each count now 0;
   - every one-line replacement string, each count now 1;
   - every forbidden residue the brief lists, each count expected 0.
6. **Two coverage passes.** From the source to the text, and from the text to the source. Nothing the source carries is missing without an account, and nothing the text carries lacks a source.
7. **A call the task leaves open.** Make it once, apply it uniformly, and disclose it.
8. **What the note discloses.**
   - every call the task did not fix, with the option not taken;
   - every departure from the brief or from a lean it states;
   - every tension between the inputs;
   - every open point;
   - every sentence that no source states in substance;
   - each reuse of another document's wording;
   - each claim whose only source is a document of lower authority.
9. **The final message.** It carries no status block and no recommendation beyond what the brief asks for.
