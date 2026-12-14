# The setup interview

Ask these one or two at a time, in plain words. Skip any the person has already answered. Write the answers to `BRAIN/profile.md` under the same headings. The person can read and edit the profile at any time.

1. **The organization.** What does it do, roughly how many people work there, and in which places?
2. **Your role.** What is your position, and which teams or people do you work with most?
3. **Kinds of work.** What do you handle day to day? For example customer orders, supplier invoices, hiring requests, access requests, projects, cases or tickets.
4. **Reference numbers.** What numbers or codes name a piece of work? For example "PO-1234", "case 5512" or "INV/2025/017". Give one example of each. If a format would not be caught by the generic rule (a capital prefix, a dash or slash, then digits), add a pattern for it to `identifier_patterns` in `config.json`.
5. **Systems.** Where does work get recorded? For example an order system, a ticket tool, a shared drive or an HR system. Which of these can you export from or connect to?
6. **Words.** Are there words your organization uses in its own way? Abbreviations, team names, names for stages of work?
7. **Where conversation happens.** Mail, chat, meetings, phone? Which of these can you export, connect or paste?
8. **What the brain is for.** Which decisions or questions should it help you with? For example "what am I waiting on", "what did we promise this customer", or "where does this order stand". This is the steering question; keep it at the top of the profile.
9. **What to leave out.** Any channels, people or topics that must never be ingested: personal, legal or HR matters, for example.
10. **Quiet work.** After how many days of silence should a piece of work be flagged as "possibly closed out of sight"? The default is 21 days, an illustrative setting. Write the answer to `stale_days` in `config.json`.

End by repeating the ground rules in SKILL.md, point 3: local only, other people's words, and the employer's policy.
