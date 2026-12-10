---
name: foster-grill
description: Stress-tests a plan by questioning the user one decision at a time, starting with the assumption that would change the most work if it were wrong. Each question comes with why it is asked, concrete options and a recommendation, and every answer is logged. Use when the user asks to be grilled, to have a plan or idea stress-tested or challenged, or when another skill needs to put questions or decisions to the user.
license: MIT
compatibility: Works in any agent that can read the project's materials and ask the user questions.
---

# Grill me

## Before the first question

1. Read the current plan, tracker, and latest progress reports, where available. Resolve what you can from the project materials.
2. List the assumptions about the user experience (what people see and do), impact (what counts as success and when to stop), and implementation (what gets built and in what order).
3. Start with the assumption that would change the most work if it were wrong. Tell the user to expect about eight questions and adjust as you go.

## Ask one question at a time

1. **Question.** Ask the user to make one decision. Use plain language and end with a question mark.
2. **Why I ask.** In at most four sentences, explain what exists today, what the plan assumes, and what goes wrong if the assumption is false.
3. **Options.** Give three or four concrete options the user can act on, each with one advantage and one drawback. Put your recommendation first and label it. Use terms the user knows and ground the choices in the project at hand.

Use the platform's question tool if it can show the question, context, and options. Otherwise, put all three in chat. Accept answers in the user's own words and wait for the answer before asking the next question.

## After each answer

1. Keep a single decision log. Record the user's exact words, your interpretation, and what changes. In a project with `docs/foster/decisions.md`, that file is the log: answers go under **Decided**, and a lasting preference under **Standing rules**. If you cannot save a document, keep the log in chat.
2. Tell the user in one or two sentences how you understood the answer and what it changes. Use it to choose the next question and drop any questions it settled.
3. If the answer changes work in progress, tell whoever is doing that work in the same turn when a coordination channel is available. Start new implementation only if the selected option included starting it or the user explicitly asked you to start.

## When to stop

Stop when the user asks or when the remaining questions would no longer change what gets built. Briefly list what changed, what the user confirmed, and what's still open. Link the decision log if you saved it.
