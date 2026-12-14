# remembering-org

An agent skill that builds a **company brain for one person**. It reads that person's own work conversations and records (mail, chat, meeting notes, tickets, documents) and keeps track of every piece of work they are part of: where it stands, who owns it, what it is waiting on, and the quote that shows it.

It runs locally. The brain is a folder of plain files on your machine. Nothing is sent anywhere except to the language model your agent already uses.

## What it does

- **Asks about your organization first.** A short interview covers your role, the kinds of work you handle, the reference numbers you use, and which decisions the brain should help with.
- **Takes your material three ways:** through accounts already connected to your agent, from exports (a mailbox file, a Slack-style export), or as text you paste into the chat.
- **Groups messages into pieces of work** ("matters"): an order, a change request, a hiring request, a support case. A matter is grouped around the reference number that names it. Each document is a matter of its own.
- **Reads the state of each matter:** open or closed, owner, waiting on whom. Work that has gone quiet is shown as *possibly closed out of sight*, so you check rather than assume.
- **Answers questions with a quote.** A script checks every answer's quote against your own items. If no item you can open states it, the answer is **"not in the brain"**.
- **Takes corrections.** Your corrections always win over the brain's readings, and they survive rebuilds.

## What it is not

- **Not a team brain.** Version 1 is built only from what *you* can open, so it never shows you anything you could not already see. A shared brain needs per-viewer filtering, which is not built yet.
- **Not a tool for rating people.** It tracks pieces of work and roles, and refuses to rank or score individuals.
- **Not an agent that acts.** It does not send, approve or close anything.
- **Not "chat with your documents".** Its unit is the piece of work and its state, not the file.

## Install (Claude Code)

Copy this folder into your skills folder, for example `~/.claude/skills/remembering-org/`, then ask your agent to "set up my company brain". You need Python 3.9 or later; the script uses only the standard library.

## The commands the agent runs

```
python scripts/brain.py init BRAIN --me-name "Your Name" --me-address you@example.com
python scripts/brain.py ingest BRAIN items.json --format json      # or --format mbox / slack
python scripts/brain.py build BRAIN                                # units, references, mentions to read
python scripts/brain.py apply-mentions BRAIN labels.json           # form matters
python scripts/brain.py state-todo BRAIN                           # matters whose state needs reading
python scripts/brain.py apply-state BRAIN answers.json             # pages in BRAIN/matters, list in BRAIN/views
python scripts/brain.py search BRAIN "question"                    # short passages for an answer
python scripts/brain.py check BRAIN answers.json --out checked.json  # keep only answers whose quote is real
```

The agent does the reading (labelling mentions, judging state, answering), following the instructions in `reference/`. The script does everything that must be repeatable.

## Privacy and your employer

Your conversations contain other people's words. The brain stays on your machine. Whether your employer allows this is for you to check: company policy, and in some countries employee representatives. Never paste passwords or tokens into the chat. Set access in your agent's own connector settings.

## How well it works

All figures come from **synthetic** test companies with known truth, not from real organizations. They come from a research project on company memory, and every test was stated in advance, including the ones that failed.

| Step | Result (synthetic) |
|---|---|
| Reference numbers found with one generic rule | Same as a company-specific rule (recall and precision 1.00) |
| Matters formed | Pairwise precision 0.95, recall 0.82 |
| State of matters seen in full | Lifecycle 87%, owner 94%; **waiting-on only 46%** (13 open matters) |
| Brain built from pasted text | Same matters and state as from clean data |
| Answers to 199 exam questions | 50% correct, 2% confidently wrong, 94% of unanswerable questions refused, no answer from outside the person's own material |

Known weak points:
- Who a piece of work is waiting on.
- Matters seen only in part (the owner is often missing).
- Questions that need several facts combined.

## Similar projects

Open-source "company brain" and team-memory projects exist; several build a shared knowledge base or wiki for a whole team. This skill differs by working from one person's view, tracking the *state* of each piece of work rather than storing documents, and refusing any answer it cannot quote.

## Licence

Apache License 2.0. See `LICENSE` and `NOTICE`.
