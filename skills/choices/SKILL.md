---
name: choices
description: Walk the user through the open decisions in the current conversation one at a time, using the AskUserQuestion choice dialog, with enough context on each that they can decide without having read the text above. Use on "/choices", "give me the choices", "walk me through the decisions", "ask me one at a time", "just let me pick", or whenever a long reply has piled up options, open questions or recommendations that need their call and they want to decide rather than read.
---

# /choices: decide one thing at a time

The user types `/choices` when the conversation has produced a wall of text (a plan, a review, a list of options, a set of open questions) and they want to make the calls without reading it all closely. Your job is to turn that text into a short run of choice dialogs, one decision per dialog, each one understandable on its own.

Assume they have **not** read the material. Every dialog has to carry its own context.

## 1. Find the decisions

Read back through the conversation, mostly the recent long replies, and pull out everything that needs their judgment:

- explicit questions you or they left open ("should we…?", "A or B?")
- options or alternatives you listed
- recommendations you made that they haven't accepted yet
- assumptions you made on their behalf that they might reasonably want to overrule
- trade-offs you flagged as "up to you"

If `/choices` came with an argument (`/choices the migration stuff`), only cover that area.

Then filter hard. Leave out:

- things you can settle yourself from the code, docs or sensible defaults. Asking those wastes their time; decide them and list them in the recap at the end.
- pure FYI bullets with nothing to choose.
- decisions they already made earlier in the conversation.

Order what's left so that decisions that change other decisions come first (scope before details, "do we do X at all" before "how do we do X"). Merge near-duplicates.

If nothing needs their call, say so in one or two lines and name what you'd decide for them. Don't invent choices to fill a dialog.

## 2. Ask, one per dialog

Call AskUserQuestion with **one** question per call, so each answer can change what comes next. After every answer, look at the remaining list again: drop anything the answer made moot, and adjust options the answer changed.

For each question:

- **question**: start with where we are, e.g. "(2 of 5)". Then give the context in plain sentences: what the thing is, why it came up, and what actually changes depending on the answer. Two to four sentences is usually right. End with the actual question. Write it so that someone who only sees this dialog, and has read nothing else, can answer it. Name the specific file, ticket, feature or person rather than saying "the approach above".
- **header**: a short label for the topic (12 characters max), like "Migration" or "Retry logic".
- **options**: 2 to 4 real choices. Put your recommendation first and add "(Recommended)" to its label. Each description says what happens if they pick it, plus the main cost or risk, in a sentence or two. Don't add an "Other" option; the dialog provides one.
- **preview**: use it when the options are concrete things they'd want to compare side by side, like code snippets, config, a UI sketch or message wording. Skip it for plain preference questions.
- **multiSelect**: only when the choices really aren't exclusive (e.g. "which of these follow-ups do you want?").

Keep the wording plain and direct. If a term from the conversation is jargon they might not have registered, explain it in a few words.

If they answer with "Other" and free text, take it as the decision. Only ask a follow-up if the answer is truly ambiguous.

If there are more than about 6 decisions, ask the ones that matter most first. Once those are done, say how many small ones are left and offer to take your recommendation on all of them.

## 3. Recap and carry on

When the dialogs are done, give a short recap, one line per decision:

```
Decided:
- Migration: backfill in a background job, not in the migration
- Retry logic: 3 attempts with backoff
- I decided myself: kept the existing column name (nothing depends on renaming it)
```

Then pick the work back up with those decisions applied, the same way you would have if they'd typed the answers themselves. If the decisions don't unblock any work (they were only deciding, not asking you to do anything), stop after the recap.
