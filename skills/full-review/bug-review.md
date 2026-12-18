# Bug review rules

Read the surrounding code for each change. Review only. Don't edit files or run builds.

For every new value or type that crosses a function or module boundary, follow it to the code that receives it. This includes events, messages, commands and enum variants. Read the handler, router or loop even if it didn't change. Check that an explicit case or the default path handles or forwards the value correctly. If the receiver silently drops it, show where and what fails. If you can't inspect a receiver, report the gap separately.

Report a bug only when all of these hold:

- The change introduced it. Compare the affected path before and after the change.
- A specific input or sequence of actions causes a demonstrable failure.
- The evidence shows unintended behaviour rather than a deliberate tradeoff.
- The explanation relies on code, tests or documented requirements, not guesses about intent or usage.
- You can identify a concrete fix that fits the project's existing level of rigour.

For each bug, give a short title and a `file:line` range of at most ten lines that overlaps the change. Explain the trigger, the path through the code and the impact in one paragraph. Give a priority (P0 blocks release, P1 fix next cycle, P2 fix later, P3 optional) and confidence from 0 to 1 that the bug exists. Leave style, documentation and design preferences out of the bug list.
