# Items: the format the brain stores

One item is one message, comment, meeting record, document version or system record. When you convert pasted text or what you read through a connector, write a JSON list of items like this:

```json
[
 {"source": "email", "at": "2025-03-04T09:12:00",
  "from": {"name": "A. Person", "address": "a.person@example.com"},
  "to": [{"name": "B. Person", "address": "b.person@example.com"}], "cc": [],
  "subject": "Supplier invoice 4471", "text": "the message body, word for word",
  "message_id": "<abc@example.com>", "in_reply_to": "<xyz@example.com>"},
 {"source": "chat", "at": "2025-03-04T10:02:00", "from": {"name": "C. Person"},
  "channel": "#orders", "thread": "1741082520.0012", "message_id": "1741082600.0031", "text": "..."},
 {"source": "ticket", "at": "2025-03-05T08:00:00", "from": {"name": "D. Person"}, "ticket": "HELP-212",
  "title": "Laptop will not start", "text": "..."},
 {"source": "meeting", "at": "2025-03-06T14:00:00", "title": "Weekly operations meeting",
  "text": "D. Person: ...\nE. Person: ..."},
 {"source": "document", "at": "2025-03-07T11:30:00", "from": {"name": "F. Person"},
  "document": "Returns procedure", "version": 2, "text": "the note or comment"},
 {"source": "record", "at": "2025-03-08T16:00:00", "system": "order system",
  "text": "order 5512: status shipped, quantity 40"}
]
```

**Required:** `source` (email, chat, ticket, meeting, document, record or note), `at` (date and time; use the time shown, or 12:00 if only the day is known), and `text`.

**Keep the original wording.** Do not summarize, translate or tidy. One message is one item, even if it is short.

**Quoted history.** A reply often repeats earlier messages below an "On ... wrote:" line or as lines starting with `>`.
- If the quoted message is also pasted as a message of its own, leave the quote out of the reply's text. It is already an item.
- If an earlier message appears only as a quote, make it an item of its own from the quoted text, with `"quoted_only": true`. Use its date and sender from the "On ... wrote:" line, and give it the reply's `thread`.

**Connections, when known:**
- `message_id` and `in_reply_to` for mail;
- `thread` for chat replies (the id of the thread's first message) and `message_id` for each message;
- `ticket` for every comment of a ticket;
- `document` and `version` for documents.

These are what tie a conversation together. Leave a field out if it is not known; never invent one.

**Pasted text** rarely shows message ids. Then give each message in one pasted conversation the same `thread` value (for example `"paste-2025-03-04-orders"`), so the brain keeps them together.
