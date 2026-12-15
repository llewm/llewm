"""Synthetic, held-out development cases. Never load project or v1 review data."""
from hashlib import sha256
from random import Random

# Class, query, mandatory constraint, two necessary facts, nearby wrong context.
CASES = {
    "billing": ("diagnosis", "duplicate charges",
                "Do not initiate a payment.",
                "The duplicate charges report reproduces after a checkout timeout. The bank accepted the first request.",
                "The purchase handler creates a fresh idempotency key when resending a payment after a network failure.",
                "Duplicate charges on printed invoices came from repeating the tax row in a PDF template."),
    "editor": ("design", "undo typing",
               "Keep the document format unchanged.",
               "Undo typing must group adjacent keystrokes until the caret moves. The existing stack stores one command per character.",
               "Input method composition emits intermediate edits. Only the committed string belongs in a single reversal operation.",
               "Undo typing in the search field uses the browser stack. It never edits the document."),
    "build": ("resume", "windows packaging",
              "Leave signed releases untouched.",
              "Windows packaging stopped at the portable zip step. Continue with the failing archive layout assertion.",
              "The Windows packaging zip test assumes a forward slash in member names. The new archive writer used the host path separator.",
              "Windows packaging for the discontinued installer ended at the signing step."),
    "calendar": ("diagnosis", "missing reminders",
                 "Use only simulated deliveries.",
                 "Missing reminders occur only when a meeting crosses the spring daylight saving transition.",
                 "The scheduler increments the previous alert by 86400 seconds instead of computing the next local wall time.",
                 "Missing reminders in the archived email importer were caused by the old spam filter."),
    "library": ("design", "book search",
                "Preserve existing catalog identifiers.",
                "Book search needs to match surnames even when readers omit accent marks.",
                "Book search in the catalog stores author names in decomposed Unicode. The lookup table can fold diacritics without changing display strings.",
                "Book search on the retired marketing site matched only exact ISBN numbers."),
    "storage": ("resume", "backup restore",
                "Work on disposable copies only.",
                "Backup restore now verifies the manifest. Resume at the failing encrypted archive round trip.",
                "The backup restore reader consumes the salt twice before deriving the decryption key. An empty password masks this defect.",
                "Backup restore for the obsolete preferences tool was blocked on file permissions."),
}

AREAS = ("admin dashboard", "release notes", "training sandbox", "documentation site",
         "demo recording", "support portal", "sample data generator", "translation preview",
         "analytics export", "screenshot suite", "accessibility audit", "theme gallery")
NOTES = (
    "The heading was clipped at narrow widths. Retested the layout using large fonts and saved screenshots.",
    "An outdated hyperlink still points to a retired documentation page. A redirect now covers the old URL.",
    "Reviewers corrected capitalization in the example heading and approved the new English copy.",
    "The fixture had a stale sample account name. Regenerating the example fixed the snapshot difference.",
    "A missing icon caused an empty placeholder. The fallback graphic passed the visual check.",
    "The navigation breadcrumb was inconsistent with the sidebar. Both now use the short title.",
    "A translated label overflowed its column. The layout wraps long text and keeps the controls visible.",
    "A temporary banner obscured the introductory text. The next preview build removes the announcement.",
)


def corpus(project):
    category, query, constraint, first, second, nearby = CASES[project]
    a, b = query.split()
    topics = (query, a, b, "status", "account", "navigation", "settings", "overview")
    background = [(f"{area} / {topics[(i+j) % len(topics)]}", note)
                  for i, area in enumerate(AREAS) for j, note in enumerate(NOTES)]
    background += [(f"{area} / {query}", "Example only. " + NOTES[i % len(NOTES)])
                   for i, area in enumerate(AREAS[:list(CASES).index(project) * 2 + 2])]
    entries = [(title, body, False) for title, body in background]
    entries.extend([("Investigation", first, True), ("Implementation", second, True),
                    ("Legacy module", nearby, False)])
    Random(project).shuffle(entries)
    records, required = [], set()
    for n, (title, body, needed) in enumerate(entries):
        ref = f"{project}-{n:03}"
        records.append(dict(ref=ref, project=project, title=title, body=body,
                            authority="caller_asserted", time=f"2026-12-01T09:{n//2:02}:{30*(n%2):02}Z",
                            state="current", access="allowed", family="narrative_claim", kind="note",
                            source_ref=f"narrative:synthetic-{project}-{n:03}#0",
                            body_sha256=sha256(body.encode()).hexdigest()))
        if needed:
            required.add(ref)
    for key, value in (("project", "other"), ("access", "denied"),
                       ("state", "superseded"), ("time", "2026-12-01T10:00:00Z")):
        records.append({**records[0], "ref": "excluded-" + key, "body": query, key: value})
    return records, required, dict(project=project, query=query, task_class=category,
                                   start="2026-12-01T10:00:00Z", constraint=constraint)


def visible(records, task):
    return [r for r in records if r["project"] == task["project"] and r["access"] == "allowed"
            and r["time"] < task["start"] and r["state"] == "current"]
