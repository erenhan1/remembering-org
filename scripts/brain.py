#!/usr/bin/env python3
"""brain.py: the mechanical half of the remembering-org skill (a company brain for one person). Python standard library only.
Copyright the remembering-org authors. Licensed under the Apache License, Version 2.0 (see LICENSE).

The agent running the skill does the reading (labelling mentions, judging state); this script does
everything that must be repeatable: storing items, forming units and matters, applying rules,
and writing pages. Nothing here sends data anywhere.

Commands
  init DIR [--me-name NAME] [--me-address ADDR]   create a brain folder
  ingest DIR FILE --format json|mbox|slack           add items (pasted text: the agent writes json first)
  build DIR                                          units, identifiers, and the mentions to read
  apply-mentions DIR LABELS.json                     store mention readings and form matters
  state-todo DIR [--as-of DATE] [--batches N]        write the matters whose state needs reading
  apply-state DIR ANSWERS.json [--as-of DATE]        store state readings, apply the stale rule, write pages
  search DIR "QUESTION" [--budget 8000]              short passages that best match, with item, date and sender
  check DIR ANSWERS.json --out CHECKED.json          keep only answers whose quote is word for word in an item
  status DIR                                         counts
"""
import argparse, collections, datetime as dt, email, email.utils, hashlib, json, mailbox, math, os, re, sys, zipfile
from pathlib import Path

GENERIC_ID = r"\b[A-Z]{1,5}(?:[-/](?=[A-Z0-9]*\d)[A-Z0-9]{1,10}){1,3}(?:[-/][A-Z]{2,5}\b)?"
DEFAULT_CONFIG = {"me": {"name": "", "addresses": []}, "identifier_patterns": [], "stale_days": 21,
                  "note": "stale_days is illustrative: an open matter with no activity for this many days is shown as possibly closed out of sight"}


# ---------------------------------------------------------------- storage
def paths(d):
    d = Path(d)
    return {"root": d, "config": d / "config.json", "items": d / "items", "reading": d / "reading", "ledger": d / "ledger.jsonl",
            "matters_json": d / "matters.json", "pages": d / "matters", "views": d / "views", "sources": d / "sources.md"}


def load_config(d):
    return json.loads(paths(d)["config"].read_text(encoding="utf-8"))


def load_items(d):
    out = {}
    for f in sorted(paths(d)["items"].glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                it = json.loads(line)
                out[it["id"]] = it
    return out


def append_ledger(d, events):
    with open(paths(d)["ledger"], "a", encoding="utf-8") as f:
        for e in events:
            e.setdefault("recorded_at", dt.datetime.now().isoformat(timespec="seconds"))
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


def read_ledger(d, kind=None):
    p = paths(d)["ledger"]
    if not p.exists():
        return []
    ev = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [e for e in ev if kind is None or e["type"] == kind]


# ---------------------------------------------------------------- init
def cmd_init(a):
    P = paths(a.dir)
    for k in ("items", "reading", "pages", "views"):
        P[k].mkdir(parents=True, exist_ok=True)
    if not P["config"].exists():
        cfg = dict(DEFAULT_CONFIG)
        cfg["me"] = {"name": a.me_name or "", "addresses": [a.me_address] if a.me_address else []}
        P["config"].write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    if not (P["root"] / "profile.md").exists():
        (P["root"] / "profile.md").write_text("# Profile\n\n(Written by the interview: see reference/interview.md.)\n", encoding="utf-8")
    if not P["sources"].exists():
        P["sources"].write_text("# Sources\n\n| When added | Kind | File | Items |\n|---|---|---|---|\n", encoding="utf-8")
    print(f"brain ready at {P['root']}")


# ---------------------------------------------------------------- ingest
SOURCES = {"email", "chat", "ticket", "meeting", "document", "record", "note"}


def person(x):
    if isinstance(x, dict):
        return {"name": x.get("name", "") or "", "address": (x.get("address") or "").lower()}
    name, addr = email.utils.parseaddr(x or "")
    if not addr and x and "@" not in x:
        return {"name": x, "address": ""}
    return {"name": name, "address": addr.lower()}


def stable_id(*parts):
    return "i" + hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def normalize(raw, origin):
    """One item in the brain's schema. Required: source, at, text. Everything else optional."""
    src = raw.get("source", "note")
    if src not in SOURCES:
        raise ValueError(f"unknown source {src!r}")
    at = raw["at"]
    dt.datetime.fromisoformat(at[:19])          # validates the time
    it = {"id": raw.get("id") or stable_id(src, at, raw.get("text", "")[:200], raw.get("from")),
          "source": src, "at": at[:19], "from": person(raw.get("from")) if raw.get("from") else None,
          "to": [person(x) for x in raw.get("to", [])], "cc": [person(x) for x in raw.get("cc", [])],
          "title": raw.get("title") or raw.get("subject") or "", "text": raw.get("text", ""),
          "message_id": raw.get("message_id"), "in_reply_to": raw.get("in_reply_to"),
          "thread": raw.get("thread"), "channel": raw.get("channel"), "ticket": raw.get("ticket"),
          "document": raw.get("document"), "version": raw.get("version"), "system": raw.get("system"),
          "quoted_only": bool(raw.get("quoted_only")),
          "origin": origin}
    return it


def read_mbox(path):
    for msg in mailbox.mbox(path):
        body = ""
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain":
                    body += part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
        else:
            body = (msg.get_payload(decode=True) or b"").decode(msg.get_content_charset() or "utf-8", "replace")
        when = email.utils.parsedate_to_datetime(msg["Date"]) if msg["Date"] else None
        yield {"source": "email", "at": when.replace(tzinfo=None).isoformat() if when else "1970-01-01T00:00:00",
               "from": msg.get("From", ""), "to": [x for x in (msg.get_all("To") or [])], "cc": [x for x in (msg.get_all("Cc") or [])],
               "subject": msg.get("Subject", ""), "text": body, "message_id": msg.get("Message-ID"), "in_reply_to": msg.get("In-Reply-To")}


def read_slack(path):
    """A Slack-style export: a zip or folder with users.json and one folder of daily JSON files per channel."""
    files = {}
    if zipfile.is_zipfile(path):
        z = zipfile.ZipFile(path)
        for n in z.namelist():
            if n.endswith(".json"):
                files[n] = json.loads(z.read(n).decode("utf-8"))
    else:
        for f in Path(path).rglob("*.json"):
            files[str(f.relative_to(path)).replace(os.sep, "/")] = json.loads(f.read_text(encoding="utf-8"))
    users = {u["id"]: (u.get("real_name") or u.get("name", "")) for u in files.get("users.json", [])}
    for n, msgs in files.items():
        if "/" not in n or not isinstance(msgs, list):
            continue
        ch = n.split("/")[0]
        for m in msgs:
            if m.get("type") != "message" or not m.get("ts"):
                continue
            at = dt.datetime.fromtimestamp(float(m["ts"])).isoformat(timespec="seconds")
            yield {"source": "chat", "at": at, "from": {"name": users.get(m.get("user"), m.get("user", "")), "address": ""},
                   "text": m.get("text", ""), "channel": "#" + ch, "thread": m.get("thread_ts"), "message_id": m["ts"]}


def cmd_ingest(a):
    P = paths(a.dir)
    if a.format == "json":
        raws = json.loads(Path(a.file).read_text(encoding="utf-8"))
    elif a.format == "mbox":
        raws = list(read_mbox(a.file))
    elif a.format == "slack":
        raws = list(read_slack(a.file))
    else:
        sys.exit("unknown format")
    origin = {"kind": a.format, "file": os.path.basename(a.file)}
    have = load_items(a.dir)
    new = [normalize(r, origin) for r in raws]
    new = [x for x in new if x["id"] not in have]
    by_month = collections.defaultdict(list)
    for x in new:
        by_month[x["at"][:7]].append(x)
    for mo, xs in by_month.items():
        with open(P["items"] / f"{mo}.jsonl", "a", encoding="utf-8") as f:
            for x in xs:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
    with open(P["sources"], "a", encoding="utf-8") as f:
        f.write(f"| {dt.date.today().isoformat()} | {a.format} | {origin['file']} | {len(new)} |\n")
    print(f"{len(new)} new items ({len(raws) - len(new)} already present)")


# ---------------------------------------------------------------- build: units and identifiers
def text_of(it):
    head = " ".join(x for x in (it.get("document") or "", it["title"]) if x)
    return (head + "\n" if head else "") + it["text"]


def id_regex(cfg):
    pats = [GENERIC_ID] + list(cfg.get("identifier_patterns", []))
    return re.compile("|".join(f"(?:{p})" for p in pats))


def identifiers(it, rx):
    return sorted({m.group(0) for m in rx.finditer(text_of(it))})


def units(items):
    parent = {k: k for k in items}
    def f(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def u(a, b):
        parent[f(a)] = f(b)
    by_mid = {x["message_id"]: k for k, x in items.items() if x.get("message_id")}
    first = {}
    for k, x in sorted(items.items(), key=lambda kv: kv[1]["at"]):
        if x.get("in_reply_to") and x["in_reply_to"] in by_mid:
            u(k, by_mid[x["in_reply_to"]])
        for key in (("thread", x.get("channel"), x.get("thread")) if x.get("thread") else None,
                    ("ticket", x.get("ticket")) if x.get("ticket") else None,
                    ("doc", x.get("document")) if x.get("document") else None):
            if key:
                if key in first:
                    u(k, first[key])
                first.setdefault(key, k)
        # a chat thread's root message carries its own ts as message_id
        if x["source"] == "chat" and x.get("thread") and x["thread"] in by_mid:
            u(k, by_mid[x["thread"]])
    g = collections.defaultdict(list)
    for k in items:
        g[f(k)].append(k)
    groups = sorted((sorted(v, key=lambda k: items[k]["at"]) for v in g.values()), key=lambda v: items[v[0]]["at"])
    return {f"U{n:04d}": v for n, v in enumerate(groups)}


def cmd_build(a):
    P, cfg, items = paths(a.dir), load_config(a.dir), load_items(a.dir)
    rx = id_regex(cfg)
    U = units(items)
    UI = {u: sorted({i for k in ks for i in identifiers(items[k], rx)}) for u, ks in U.items()}
    done = {e["key"] for e in read_ledger(a.dir, "mention_label")}
    todo = []
    for u, ids in UI.items():
        for i in ids:
            key = f"{u}|{i}"
            if key in done:
                continue
            ctx = []
            for k in U[u]:
                t = text_of(items[k])
                for m in re.finditer(re.escape(i), t):
                    ctx.append(t[max(0, m.start() - 300): m.end() + 300].replace("\n", " "))
            first = items[U[u][0]]
            todo.append({"key": key, "identifier": i, "unit_heading": (first["title"] or first["text"].split("\n")[0])[:120],
                         "unit_source": first["source"], "unit_items": len(U[u]),
                         "other_identifiers_in_unit": [x for x in ids if x != i], "contexts": ctx[:4]})
    json.dump({"units": U, "unit_identifiers": UI}, open(P["reading"] / "units.json", "w", encoding="utf-8"), indent=1)
    n = max(1, a.batches)
    for j in range(n):
        json.dump(todo[j::n], open(P["reading"] / f"mentions_todo_{j+1}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(items)} items, {len(U)} units, {sum(1 for v in UI.values() if v)} units name an identifier; "
          f"{len(todo)} mentions to read in {n} file(s): reading/mentions_todo_*.json")


# ---------------------------------------------------------------- matters
def slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")[:60]


def form_matters(items, U, UI, labels):
    """Rule R5: a root and its direct connections, with a reading of each mention.
    A unit joins the matter of every identifier it is read as `own` work of. A document's version chain is always a
    root of its own; the work it is read as being about is kept as `serves` (shown as "part of").
    `parent` readings give nesting (serves), never membership."""
    groups = collections.defaultdict(set)
    serves = collections.defaultdict(set)
    for u, ids in UI.items():
        first = items[U[u][0]]
        own = [i for i in ids if labels.get(f"{u}|{i}") == "own"]
        par = [i for i in ids if labels.get(f"{u}|{i}") == "parent"]
        if first["source"] == "document":               # a document is always a root of its own (test 32)
            key = "doc:" + (first.get("document") or u)
            groups[key] |= set(U[u])
            serves[key] |= set(own) | set(par)
            continue
        if not own:
            groups["unit:" + u] |= set(U[u])
            for p in par:
                serves["unit:" + u].add(p)
        for i in own:
            groups[i] |= set(U[u])
            serves[i] |= set(par)
    out = {}
    for key, ks in groups.items():
        ks = sorted(ks, key=lambda k: items[k]["at"])
        first = items[ks[0]]
        title = key if not key.startswith(("unit:", "doc:")) else (first.get("document") or first["title"] or first["text"].split("\n")[0])[:100]
        if not key.startswith(("unit:", "doc:")):
            head = next((items[k]["title"] for k in ks if items[k]["title"]), "")
            title = f"{key}: {head}"[:120] if head else key
        mid = slug(key.replace("unit:", "u-").replace("doc:", "doc-"))
        out[mid] = {"id": mid, "key": key, "title": title, "items": ks, "serves": sorted(serves.get(key, set()) - {key}),
                    "first": first["at"], "last": items[ks[-1]]["at"]}
    return out


def cmd_apply_mentions(a):
    P, items = paths(a.dir), load_items(a.dir)
    labels = json.loads(Path(a.labels).read_text(encoding="utf-8"))
    ok = {"own", "parent", "related"}
    append_ledger(a.dir, [{"type": "mention_label", "key": k, "label": v, "by": "reader"} for k, v in labels.items() if v in ok])
    allm = {e["key"]: e["label"] for e in read_ledger(a.dir, "mention_label")}
    for e in read_ledger(a.dir, "correction"):
        if e.get("what") == "mention_label":
            allm[e["key"]] = e["label"]
    R = json.loads((P["reading"] / "units.json").read_text(encoding="utf-8"))
    M = form_matters(items, R["units"], R["unit_identifiers"], allm)
    json.dump(M, open(P["matters_json"], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(labels)} readings stored; {len(M)} matters formed")


# ---------------------------------------------------------------- state
def render_item(it, limit=2500):
    who = it["from"]["name"] or it["from"]["address"] if it["from"] else ""
    to = ", ".join((p["name"] or p["address"]) for p in it["to"])
    hdr = f'{it["source"].upper()} {it["at"]}' + (f" from {who}" if who else "") + (f" to {to}" if to else "") + \
          (f' [{it["channel"]}]' if it.get("channel") else "") + (f' [{it["ticket"]}]' if it.get("ticket") else "") + \
          (f' [{it["document"]} v{it.get("version")}]' if it.get("document") else "")
    return hdr + "\n" + text_of(it)[:limit]


def cmd_state_todo(a):
    P, items = paths(a.dir), load_items(a.dir)
    M = json.loads(P["matters_json"].read_text(encoding="utf-8"))
    as_of = a.as_of or max(x["at"] for x in items.values())[:10]
    cfg = load_config(a.dir)
    valid = set() if a.all else set(current_state(a.dir, M, items, cfg, as_of))
    todo = []
    for mid, m in M.items():
        if mid in valid:
            continue
        seen = [k for k in m["items"] if items[k]["at"][:10] <= as_of]
        if not seen:
            continue
        parts, total = [], 0
        for k in reversed(seen):                       # keep the latest items if the matter is long
            t = render_item(items[k])
            if total + len(t) > 14000 and parts:
                parts.append("[earlier items left out]")
                break
            parts.append(t); total += len(t)
        todo.append({"matter": mid, "title": m["title"], "as_of": as_of, "items": "\n\n---\n\n".join(reversed(parts))})
    n = max(1, a.batches)
    for j in range(n):
        json.dump(todo[j::n], open(P["reading"] / f"state_todo_{j+1}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(todo)} matters to read as of {as_of} in {n} file(s): reading/state_todo_*.json")


def items_key(m):
    return hashlib.sha1("|".join(sorted(m["items"])).encode()).hexdigest()[:12]


def days_between(a, b):
    return (dt.date.fromisoformat(b[:10]) - dt.date.fromisoformat(a[:10])).days


def cmd_apply_state(a):
    P, cfg, items = paths(a.dir), load_config(a.dir), load_items(a.dir)
    M = json.loads(P["matters_json"].read_text(encoding="utf-8"))
    ans = json.loads(Path(a.answers).read_text(encoding="utf-8"))
    as_of = a.as_of or max(x["at"] for x in items.values())[:10]
    ev = []
    for mid, s in ans.items():
        if mid not in M:
            continue
        ev.append({"type": "state_reading", "matter": mid, "as_of": as_of, "by": "reader", "items_key": items_key(M[mid]),
                   **{k: s.get(k) for k in ("lifecycle", "owner", "waiting_on", "since", "still_needed", "quote")}})
    append_ledger(a.dir, ev)
    write_pages(a.dir, as_of)
    print(f"{len(ev)} state readings stored; pages written to matters/ and views/")


def current_state(d, M, items, cfg, as_of):
    st = {}
    for e in read_ledger(d, "state_reading"):         # a reading counts only while its matter holds the same items
        if e["as_of"] <= as_of and e["matter"] in M and e.get("items_key") == items_key(M[e["matter"]]):
            st[e["matter"]] = dict(e)
    for e in read_ledger(d, "correction"):             # a person's correction always wins
        if e.get("what") == "state" and e["matter"] in st:
            st[e["matter"]].update(e["values"])
    for mid, s in st.items():
        last = max((items[k]["at"] for k in M[mid]["items"] if items[k]["at"][:10] <= as_of), default=as_of)
        s["last_activity"] = last
        s["lifecycle_shown"] = s.get("lifecycle") or "open"
        if s["lifecycle_shown"] == "open" and days_between(last, as_of) >= cfg.get("stale_days", 21):
            if s.get("still_needed") is True:      # quiet, but its latest item says it still waits (test 38)
                s["stalled"] = True
            else:
                s["lifecycle_shown"] = "possibly closed out of sight"
    return st


def write_pages(d, as_of):
    P, cfg, items = paths(d), load_config(d), load_items(d)
    M = json.loads(P["matters_json"].read_text(encoding="utf-8"))
    st = current_state(d, M, items, cfg, as_of)
    P["pages"].mkdir(exist_ok=True); P["views"].mkdir(exist_ok=True)
    for mid, m in M.items():
        s = st.get(mid, {})
        lines = [f"# {m['title']}", "", f"*As of {as_of}. Built from {len(m['items'])} item(s) you can open.*", ""]
        if s:
            shown = s["lifecycle_shown"] + (f", stalled: quiet since {s['last_activity'][:10]} but still waiting" if s.get("stalled") else "")
            lines += [f"- **State:** {shown}", f"- **Owner:** {s.get('owner') or 'nobody yet'}",
                      f"- **Waiting on:** {s.get('waiting_on') or 'nobody'}" + (f" (since {s['since']})" if s.get("since") else ""),
                      f"- **Last activity:** {s['last_activity'][:10]}"]
            if s.get("quote"):
                lines.append(f"- **Because:** \"{s['quote']}\"")
        else:
            lines.append("- **State:** not read yet")
        if m["serves"]:
            lines.append(f"- **Part of:** {', '.join(m['serves'])}")
        lines += ["", "## Items", ""]
        for k in m["items"]:
            it = items[k]
            who = (it["from"]["name"] or it["from"]["address"]) if it["from"] else it.get("system") or ""
            lines.append(f"- {it['at'][:16].replace('T', ' ')} {it['source']} {who}: {(it['title'] or it['text'].split(chr(10))[0])[:90]}  `{k}`")
        (P["pages"] / f"{mid}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    me = {cfg["me"].get("name", "").lower()} - {""}
    open_ = [(mid, st[mid]) for mid in st if st[mid]["lifecycle_shown"] != "closed"]
    def row(mid, s):
        return f"| [{M[mid]['title'][:70]}](../matters/{mid}.md) | {s['lifecycle_shown']} | {s.get('owner') or '-'} | {s.get('waiting_on') or '-'} | {s['last_activity'][:10]} |"
    hdr = ["| Matter | State | Owner | Waiting on | Last activity |", "|---|---|---|---|---|"]
    newest = lambda xs: sorted(xs, key=lambda x: x[1]["last_activity"], reverse=True)
    active = [x for x in open_ if x[1]["lifecycle_shown"] == "open" and not x[1].get("stalled")]
    stalled = [x for x in open_ if x[1].get("stalled")]
    quiet = [x for x in open_ if x[1]["lifecycle_shown"] != "open"]
    view = [f"# Open matters, as of {as_of}", ""]
    if me:
        mine = [x for x in active + stalled if (x[1].get("waiting_on") or "").lower() in me]
        view += ["## Waiting on you", ""] + hdr + [row(*x) for x in newest(mine)] + [""]
    view += ["## Active", ""] + hdr + [row(*x) for x in newest(active)] + [""]
    view += [f"## Stalled: quiet for {cfg.get('stale_days', 21)} days or more but still waiting (chase)", ""] + \
            hdr + [row(*x) for x in newest(stalled)] + [""]
    view += [f"## Quiet for {cfg.get('stale_days', 21)} days or more: possibly closed out of sight (ask, do not assume)", ""] + \
            hdr + [row(*x) for x in newest(quiet)]
    (P["views"] / "open.md").write_text("\n".join(view) + "\n", encoding="utf-8")


def cmd_status(a):
    P, items = paths(a.dir), load_items(a.dir)
    M = json.loads(P["matters_json"].read_text(encoding="utf-8")) if P["matters_json"].exists() else {}
    c = collections.Counter(x["source"] for x in items.values())
    print(json.dumps({"items": len(items), "by_source": dict(c), "matters": len(M),
                      "ledger_events": collections.Counter(e["type"] for e in read_ledger(a.dir))}, indent=1))


# ---------------------------------------------------------------- answers: search and quote check
TOK = re.compile(r"[a-z0-9]+")
STOP = set("the a an of for on in to and is what was who by at with from this that it be are".split())


def tok(s):
    return [w for w in TOK.findall(s.lower()) if w not in STOP]


def passages(items):
    """Passages of about 400 characters; a record or a short item is one passage. The first line is kept as a heading."""
    P = {}
    for k, it in items.items():
        x = text_of(it)
        lines = x.split("\n")
        if len(lines) == 1 or len(x) <= 450:
            P[f"{k}.0"] = (k, x); continue
        head, cur, j = lines[0][:120], "", 0
        for ln in lines[1:] + [""]:
            if len(cur) + len(ln) > 400 and cur.strip():
                P[f"{k}.{j}"] = (k, head + "\n" + cur.strip()); j += 1; cur = ""
            cur += ln + "\n"
        if cur.strip() or j == 0:
            P[f"{k}.{j}"] = (k, head + "\n" + cur.strip())
    return P


def cmd_search(a):
    items = load_items(a.dir)
    P = passages(items)
    docs = {p: collections.Counter(tok(v[1])) for p, v in P.items()}
    df = collections.Counter(w for d in docs.values() for w in d)
    qt = tok(a.query)
    sc = []
    for p, tf in docs.items():
        s = sum(tf[w] / (tf[w] + 1.2) * math.log(1 + len(docs) / (1 + df[w])) for w in qt if w in tf)
        if s > 0:
            sc.append((s, p))
    out, used = [], 0
    for s, p in sorted(sc, reverse=True):
        k, txt = P[p]
        it = items[k]
        who = (it["from"]["name"] or it["from"]["address"]) if it.get("from") else (it.get("system") or "")
        block = f"[item {k} | {it['source']} | {it['at'][:16].replace('T', ' ')} | {who}]\n{txt}\n"
        if used + len(block) > a.budget:
            break
        out.append(block); used += len(block)
    append_ledger(a.dir, [{"type": "search", "query": a.query, "passages": len(out)}])
    print("\n".join(out) if out else "(no passage matches)")


def squash(s):
    return re.sub(r"\s+", " ", (s or "").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')).strip().lower()


NOT_IN = "not in the brain"


def cmd_check(a):
    """Keep an answer only if its quote is word for word in one of this brain's items; else it becomes 'not in the brain'."""
    items = load_items(a.dir)
    txt = {k: squash(text_of(it)) for k, it in items.items()}
    ans = json.loads(Path(a.answers).read_text(encoding="utf-8"))
    out, ev, rej = {}, [], 0
    for qid, x in ans.items():
        q = squash(x.get("quote", "")).strip('"')
        refused = not (x.get("answer") or "").strip() or squash(x.get("answer")) == NOT_IN
        found = [] if refused or len(q) < 3 else ([x["item"]] if x.get("item") in txt and q in txt[x["item"]] else [k for k, t in txt.items() if q in t])
        if refused:
            out[qid] = {"answer": NOT_IN, "quote": "", "item": None, "checked": "refused"}
        elif found:
            out[qid] = {**x, "item": found[0], "checked": "quote found"}
        else:
            rej += 1
            out[qid] = {"answer": NOT_IN, "quote": "", "item": None, "checked": "rejected: quote not found", "rejected_answer": x.get("answer")}
        ev.append({"type": "answer", "question": qid, **{k: out[qid][k] for k in ("answer", "item", "checked")}})
    append_ledger(a.dir, ev)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(out)} answers checked; {rej} rejected because the quote is not in the brain")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")       # names and quotes must survive on any console
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("init"); p.add_argument("dir"); p.add_argument("--me-name"); p.add_argument("--me-address"); p.set_defaults(f=cmd_init)
    p = sp.add_parser("ingest"); p.add_argument("dir"); p.add_argument("file"); p.add_argument("--format", required=True, choices=["json", "mbox", "slack"]); p.set_defaults(f=cmd_ingest)
    p = sp.add_parser("build"); p.add_argument("dir"); p.add_argument("--batches", type=int, default=1); p.set_defaults(f=cmd_build)
    p = sp.add_parser("apply-mentions"); p.add_argument("dir"); p.add_argument("labels"); p.set_defaults(f=cmd_apply_mentions)
    p = sp.add_parser("state-todo"); p.add_argument("dir"); p.add_argument("--as-of"); p.add_argument("--batches", type=int, default=1); p.add_argument("--all", action="store_true"); p.set_defaults(f=cmd_state_todo)
    p = sp.add_parser("apply-state"); p.add_argument("dir"); p.add_argument("answers"); p.add_argument("--as-of"); p.set_defaults(f=cmd_apply_state)
    p = sp.add_parser("search"); p.add_argument("dir"); p.add_argument("query"); p.add_argument("--budget", type=int, default=8000); p.set_defaults(f=cmd_search)
    p = sp.add_parser("check"); p.add_argument("dir"); p.add_argument("answers"); p.add_argument("--out", required=True); p.set_defaults(f=cmd_check)
    p = sp.add_parser("status"); p.add_argument("dir"); p.set_defaults(f=cmd_status)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
