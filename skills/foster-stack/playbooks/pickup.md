# Pickup

Starting work that another session, thread or agent began.

1. Run **foster-handoff** in read mode. It reads `docs/foster/handoff.md`, checks it against the branch, the open pull requests and the last commits, and lists what no longer matches.
2. Re-run the last verification the handoff names. Don't trust a green result you didn't see.
3. Restate the next step in one line, then continue with the **make-progress** playbook from step 3.
