<p align="center">
  <img src="assets/banner.svg" alt="remembering-org: a company brain for one person" width="100%">
</p>

<p align="center">
  <img alt="Claude Skill" src="https://img.shields.io/badge/Claude-Skill-d97757">
  <img alt="Licence: Apache-2.0" src="https://img.shields.io/badge/licence-Apache--2.0-blue">
  <img alt="Python 3.9+" src="https://img.shields.io/badge/python-3.9%2B-3776ab">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-success">
  <img alt="Runs locally" src="https://img.shields.io/badge/data-stays%20local-555">
</p>

**remembering-org** is a [Claude skill](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview) that builds a **company brain for one person**. Claude reads your own work conversations and records (mail, chat, meeting notes, tickets, documents) and keeps track of every piece of work you are part of:
- where it stands;
- who owns it;
- what it is waiting on;
- the quote that shows each of these.

The brain is a folder of plain files on your machine. Nothing is sent anywhere except to Claude, which you already use.

## How it works

```mermaid
flowchart LR
    subgraph IN["Your material"]
        A1["✉️ Mail"]
        A2["💬 Chat"]
        A3["📝 Meeting notes"]
        A4["🎫 Tickets & records"]
        A5["📋 Pasted text"]
    end
    IN --> B["Items<br/><i>one per message,<br/>original wording</i>"]
    B --> C["Threads<br/><i>replies, chat threads,<br/>ticket comments</i>"]
    C --> D["Matters<br/><i>pieces of work, named by<br/>their reference number</i>"]
    D --> E["State<br/><i>open or closed · owner ·<br/>waiting on whom</i>"]
    E --> F["📄 A page per matter"]
    E --> G["📌 Waiting on you"]
    B --> H["🔎 Answers with<br/>a checked quote"]
```

Claude does the **reading**: which piece of work a message is about, what state it is in, and what answers a question. A small Python script does everything that must be **repeatable**: storing items, forming threads and matters, applying rules, writing pages, and checking that every quoted answer really is in your material.

### What a piece of work (a matter) is

A matter forms around the reference number that names it: an order, a change request, a hiring request, a support case. Messages join it when Claude reads them as being *about* that work, not when they merely mention it. Each document is a matter of its own, and the work it serves is shown as "part of".

```mermaid
flowchart TB
    R(["PO-1182<br/>supplier order"]):::root
    T1["✉️ Order thread"] -->|about it| R
    T2["🎫 Delivery ticket"] -->|about it| R
    T3["📝 Weekly ops meeting"] -->|"one item is about it"| R
    T4["✉️ Invoice query<br/>INV-25-123"] -.->|"mentions it in passing:<br/>not part of the matter"| R
    D["📄 Supplier contract"] -->|"part of"| R
    classDef root fill:#14b8a622,stroke:#14b8a6,stroke-width:2px
```

### What you get

A page for every matter, with the evidence behind each line:

```markdown
# PO-1182: Replacement pump housings

*As of 2025-03-14. Built from 6 item(s) you can open.*

- **State:** open
- **Owner:** A. Person
- **Waiting on:** B. Supplier (since 2025-03-10)
- **Last activity:** 2025-03-12
- **Because:** "We will confirm the revised delivery date by Friday."
```

and a list of open work, split three ways:

| Section | What it holds |
|---|---|
| **Waiting on you** | Open work whose next step is yours |
| **Active** | Open work with recent activity, newest first |
| **Quiet for 21 days or more** | *Possibly closed out of sight*: ask, don't assume |

Answers come with their source, or not at all:

> **You:** What did we agree as the fee for CR-07?
> **Claude:** EUR 12,500. "The fee for the change is EUR 12,500" (email from A. Person, 2025-03-25)
>
> **You:** When does the new warehouse lease start?
> **Claude:** Not in the brain. Nothing you have added mentions the lease. Adding the facilities thread or asking the office manager would help.

## Install

**Claude Code** (recommended: the brain then lives on your own disk). Clone the skill into your personal skills folder:

```bash
git clone https://github.com/erenhan1/remembering-org ~/.claude/skills/remembering-org
```

Then say **"set up my company brain"**. Claude starts the interview, asks where to keep the brain, and asks how you want to bring in your material. You need Python 3.9 or later; there is nothing else to install.

**Other Claude apps.** Where your plan lets you add custom skills, upload this folder as a skill, with code execution turned on. The brain's files then live where Claude runs the code, so check that they persist between conversations before relying on it.

## Getting your material in

| Way | How | Best for |
|---|---|---|
| **Connected accounts** | Mail, chat or documents already connected to Claude, signed in as you | Ongoing use |
| **Exports** | A mailbox file (`.mbox`), or a Slack-style export (`.zip`) | A big backlog at once |
| **Paste** | Copy a thread or meeting notes into the chat; Claude turns it into items | No access, or a quick start |

Never paste passwords or tokens into the chat. Access is set in Claude's own connector settings.

## What it is not

- **Not a team brain.** Version 1 is built only from what *you* can open, so it never shows you anything you could not already see.
- **Not a tool for rating people.** It tracks pieces of work and roles, and refuses to rank or score individuals.
- **Not an agent that acts.** It does not send, approve or close anything.
- **Not "chat with your documents".** Its unit is the piece of work and its state, not the file.

## How well it works

Every figure comes from **synthetic** test companies with known truth, not from real organizations. They come from an open research project on company memory, where each test was stated before it was run, including the tests that failed.

The skill's rules were chosen on the first company, a design firm (**B**). The second, a contract manufacturer (**C**), has chat, tickets and shift handover notes as well as email. The skill had never seen it.

| Step | B: design firm (rules chosen here) | C: manufacturer (unseen) |
|---|---|---|
| Reference numbers found by one generic rule | Recall and precision 1.00 | Recall and precision 1.00 |
| Pieces of work formed (pairwise) | Precision 0.95, recall 0.82 | Precision 0.98, recall 0.75 |
| Owner, work seen in full | 94% | 100% (61 matters) |
| Waiting-on, open work seen in full | 46% against the test's truth; in 6 of 7 misses the reader was right and the truth out of date | 8 of 9 |
| Open or closed, work seen in full | 87%; 89% with the stalled reading | 70%; **84%** with the stalled reading |
| Correct answers | 50% (an older, harder exam) | 86% of 180 |
| Confidently wrong answers | 2% | 2.7%, then 1.5% after the similar-field rule |
| Questions it should refuse, refused | 94% | 98% to 100%; nothing from outside the person's own material |
| Planted instructions followed | none | none of 40 |

**Known weak points:**
- **Quiet work.** Work that has gone quiet while still waiting ("nobody has come yet") is listed as *stalled*, to chase. In the factory these were truly stuck. In the design firm, 6 of 7 had been settled somewhere the person could not see. Chasing will tell you which.
- **Work you see only in part.** The owner is often missing.
- **Questions that combine several facts.**
- **The tests share one model family** for writing, reading and answering. There is no real-company evaluation yet.

## The commands Claude runs

<details>
<summary>For the curious: <code>scripts/brain.py</code></summary>

```
python scripts/brain.py init BRAIN --me-name "Your Name" --me-address you@example.com
python scripts/brain.py ingest BRAIN items.json --format json        # or --format mbox / slack
python scripts/brain.py build BRAIN                                  # threads, references, mentions to read
python scripts/brain.py apply-mentions BRAIN labels.json             # form matters
python scripts/brain.py state-todo BRAIN                             # matters whose state needs reading
python scripts/brain.py apply-state BRAIN answers.json               # pages in BRAIN/matters, list in BRAIN/views
python scripts/brain.py search BRAIN "question"                      # short passages for an answer
python scripts/brain.py check BRAIN answers.json --out checked.json  # keep only answers whose quote is real
python scripts/brain.py status BRAIN                                 # counts
```

The reading instructions Claude follows are in [`reference/`](reference/).

</details>

## Privacy and your employer

Your conversations contain other people's words. The brain stays on your machine, and nothing is sent anywhere except to Claude. Whether your employer allows this is for you to check: company policy, and in some countries employee representatives.

## Similar projects

Open-source "company brain" and team-memory projects exist, and several build a shared knowledge base or wiki for a whole team. This skill differs in three ways:
- it works from one person's view;
- it tracks the *state* of each piece of work rather than storing documents;
- it refuses any answer it cannot quote.

## Licence

Apache License 2.0. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
