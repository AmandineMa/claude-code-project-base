---
name: cards
description: "Saved cards for the owner's questions: one decision per card with a recommended option, saved as JSON in the task folder and checked before it is shown; the checklist for a proposal; delivering work to the owner; recording the owner's review. Use when you put a question, a proposal or a lean to the owner, deliver a file, report or page to them, or capture their review."
---

# cards

Use this skill when you do one of these acts:

- put a question, a proposal or a lean to the owner;
- deliver work to them;
- record their review of a document.

The basic rules for every message to the owner (the point first, plain words with no internal code, details in files, what waits on them) live in `records/RULES.md`, section 2, and their steps in the skill `coordinator`, section 11. This skill adds the cards and does not repeat those rules. A private folder, when the project sets one, holds the work folder and the register of principles (`tools/project_paths.py`). Then `work/<task>/` and `records/PRINCIPLES.md` below lie in it.

## 1. A question card

1. **Every decision put to the owner is a question card**; the skill `coordinator`, section 11, item 10, says which questions stay in the chat. One card, one decision, with its lean: a recommended option and why it beats the strongest other option (`records/RULES.md`, section 1.6). Do not fuse several decisions, and do not rest the lean on a premise not yet ruled; name such a premise.
2. **The card carries its own context.** "Details in files" does not apply to a card. In plain words it says:
   - what the question is about, in its own words, never by what only another card or the plan defines;
   - what each option changes;
   - where an option stands on a test, the tests already run;
   - the ruling or file the question touches.
3. **Order.** Ask first what the work should be; ask last when and how to build it.
4. **Batch.** Put the questions of a milestone as one set of cards, at its delivery. Instructions the owner gives during a round go into the next round.

## 2. Saving and checking a card

In this project, a question card also gets:

- its saved card, the file below;
- its answers to the proposal checklist ([section 4](#4-before-a-proposal-or-a-lean));
- a fresh agent's check of its facts.

1. Save the card as `work/<task>/cards/CARD_<name>.json`, in the task folder it concerns.
2. Run `python3 tools/check_card.py work/<task>/cards/CARD_<name>.json` until it exits 0. For each flag, rewrite the text in plain words.
3. Have a fresh agent check the card's facts once, unless they already passed such a check. There is no second round on its wording.
5. Ask the owner exactly the questions of a saved card under `work/<task>/cards/`, and only once the card passes the check of item 2.

## 3. The card format

A card is one JSON object:

```json
{
  "questions": [
    {
      "question": "Should the export keep the old column names for one more release?",
      "header": "Column names",
      "multiSelect": false,
      "options": [
        {"label": "Keep them (recommended)", "description": "Old reports keep working; the rename moves to the next release."},
        {"label": "Rename now", "description": "Old reports break until their owners update them."}
      ]
    }
  ],
  "pf5": [
    {
      "prior_art": "the search run and what it found, the owner's recorded words, preferences and principles included",
      "goal": "the goal the proposal serves, quoted with file and line",
      "single": "one decision, one lean",
      "narrowing": "whether it narrows a ruled rule or order, and if so that it is put as its own decision",
      "reversal": "what reverses it if the owner later disagrees"
    }
  ]
}
```

1. `questions` is the payload of AskUserQuestion: each question has `question`, `header`, `multiSelect` and `options`, each option a `label` and a `description`. The hook compares these fields, with surrounding spaces trimmed, to the question asked.
2. Fill `pf5` with your answers to the proposal checklist (section 4), for each question. The docstring of `tools/check_card.py` gives the form of `pf5`, and what a question that asks no lean puts in it. Such a question also writes "(no recommendation)" in its question text.
3. The docstring of `tools/check_card.py` names its flags and its exit codes. The docstring of the code detector that the script calls (`tools/detect_codes.py`) gives what the detector flags and the allow list of words that pass.
4. Mark the lean with `(recommended)` in its option's label, as in the example above. `tools/check_card.py` calls the lean check, `tools/lean_check.py`, whose docstring gives the test that the lean's description must pass.
5. Check a draft message to the owner the same way: save it as plain text or Markdown, and run `tools/check_card.py` on it.

## 4. Before a proposal or a lean

Run this checklist before you put a proposal, a lean or a recommendation, in the chat or on a card. Write its answers in the job record and, on a card, in `pf5`.

- [ ] **Prior art.** Search the rules file, the skills, `CLAUDE.md`, the job records and earlier analyses for what already rules or proposed this ground. Search also Claude's documentation, Anthropic's guidance and the web where they bear on it. For each hit, say whether the proposal extends it, conflicts with it or is already ruled. Quote the goal it serves, with file and line, from the owner's recorded words or a standing rule. Read the lean against the owner's standing preferences in `CLAUDE.md`, and against `records/PRINCIPLES.md` if the project has it, and say how each bears (`records/RULES.md`, section 1.7).
- [ ] **The home of a rule.** For a proposal that would add or change a rule, run the item "The proposal names the home" of the skill `coordinator`, section 10.
- [ ] **No folded narrowing.** A narrowing of a ruled rule or order is its own decision, on its own card.
- [ ] **One decision.** Exactly one decision with one lean.
- [ ] **Its reason.** The lean says, in at least one sentence, why it beats the strongest other option (`records/RULES.md`, section 1.6).
- [ ] **The reversal.** One line on what reverses the proposal if the owner later disagrees. If it is hard to reverse, say so.
- [ ] **Read again.** Name what the lean depends on (a test, a ruling, another lean) and its state now. A lean whose ground was answered since it was written is read again before it is put.

## 5. Delivering to the owner

Run this checklist before you send a report, a page, an analysis or a deliverable.

- [ ] **Checked before delivered.** The checks of the job's check level ran on this version (`records/RULES.md`, section 4.6); read the verdict line of each (the skill `verification`). A clean build, parse or compile is not a check.
- [ ] **Claims carry their sources** (the skill `coordinator`, section 11, item 5).
- [ ] **Version honesty.** Show by diff or hash that the delivered content is exactly what its version promises. A change after delivery raises the version (`records/RULES.md`, section 8, the version rule).
- [ ] **Post as soon as ready.** Post each file's card as soon as the file is ready; do not wait for the whole batch. An approval goes with the file: its card says what the file does and what the owner decides.

## 6. The owner's review

1. Every delivery for review posts the file in the chat, where the owner comments on it.
2. While a review is open, nothing is executed. Each comment gets one lean, is ruled and is held.
3. The whole batch is executed as one change when the owner closes the review.
4. Record each answer and each comment of the owner word for word in the job record, the same day. After a set of cards is answered, check that each card shown was saved and each answer is recorded.
