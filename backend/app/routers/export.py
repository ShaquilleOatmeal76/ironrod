"""Download my notes: everything one person wrote, as a zip they can keep.

Inside the zip:
  notes.md       every note, in scripture order, then notes on talks and lessons
  highlights.md  every highlight, grouped by label
  journal.md     only if the journal is unlocked right now (it's encrypted otherwise)
  data.json      the same things as plain data, for moving to another app someday
  README.txt     what each file is

Markdown opens in any text editor, Obsidian, Notion, Google Docs and more.
"""

import io
import json
import re
import zipfile
from datetime import datetime, timezone

from bs4 import BeautifulSoup, NavigableString
from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

from app import audit, security
from app.deps import current_session, get_conn, get_refs
from app.routers.highlights import excerpt

router = APIRouter(prefix="/api/me", tags=["export"])


# --- HTML (from the note editor) to Markdown -------------------------------------
def html_to_md(html: str | None) -> str:
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    out = "".join(_block(el) for el in soup.contents)
    return re.sub(r"\n{3,}", "\n\n", out).strip()


def _inline(el) -> str:
    if isinstance(el, NavigableString):
        return str(el).replace("\n", " ")
    inner = "".join(_inline(c) for c in el.children)
    name = el.name
    if name in ("strong", "b"):
        return f"**{inner}**" if inner.strip() else inner
    if name in ("em", "i"):
        return f"*{inner}*" if inner.strip() else inner
    if name == "s":
        return f"~~{inner}~~"
    if name == "code":
        return f"`{inner}`"
    if name == "br":
        return "  \n"
    if name == "a" and el.get("href"):
        href = el["href"]
        return f"[{inner}]({href})" if not href.startswith("javascript:") else inner
    if name == "mark":
        return f"=={inner}=="
    return inner


def _block(el, depth: int = 0) -> str:
    if isinstance(el, NavigableString):
        t = str(el).strip()
        return f"{t}\n\n" if t else ""
    name = el.name
    if name in ("h1", "h2", "h3", "h4", "h5", "h6"):
        level = min(int(name[1]) + 2, 6)   # stay below the file's own headings
        return f"{'#' * level} {_inline(el).strip()}\n\n"
    if name in ("ul", "ol"):
        lines = []
        for i, li in enumerate(el.find_all("li", recursive=False), 1):
            bullet = f"{i}." if name == "ol" else "-"
            text, nested = [], []
            for c in li.children:
                if getattr(c, "name", None) in ("ul", "ol"):
                    nested.append(_block(c, depth + 1).rstrip("\n"))
                elif getattr(c, "name", None) == "p":
                    text.append(_inline(c).strip())
                else:
                    text.append(_inline(c).strip())
            lines.append(f"{'  ' * depth}{bullet} {' '.join(t for t in text if t)}")
            lines += nested
        return "\n".join(lines) + ("\n\n" if depth == 0 else "\n")
    if name == "blockquote":
        inner = "".join(_block(c) for c in el.children).strip()
        return "\n".join(f"> {line}" if line else ">" for line in inner.split("\n")) + "\n\n"
    if name == "pre":
        return f"```\n{el.get_text()}\n```\n\n"
    if name == "hr":
        return "---\n\n"
    if name in ("p", "div"):
        text = _inline(el).strip()
        return f"{text}\n\n" if text else ""
    return f"{_inline(el).strip()}\n\n"


# --- gathering ---------------------------------------------------------------
def _tags(conn, note_id: int) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT t.name FROM note_tags nt JOIN tags t ON t.id = nt.tag_id WHERE nt.note_id = ? ORDER BY t.name",
        (note_id,))]


def _para(conn, para_id: int):
    return conn.execute("SELECT p.text, d.title, d.author, d.source_url FROM doc_paras p JOIN docs d ON d.id = p.doc_id"
                        " WHERE p.id = ?", (para_id,)).fetchone()


def _short(text: str, n: int = 220) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[:n - 1].rsplit(" ", 1)[0] + "…"


def gather(conn, refs, user_id: int, journal_key: bytes | None) -> dict:
    notes = []
    for n in conn.execute("SELECT * FROM notes WHERE owner_id = ? ORDER BY start_verse_id IS NULL, start_verse_id,"
                          " created_at", (user_id,)):
        item = {"id": n["id"], "created": n["created_at"], "updated": n["updated_at"], "tags": _tags(conn, n["id"]),
                "markdown": html_to_md(n["body_html"]), "html": n["body_html"],
                "shared_with": "everyone" if n["share_everyone"] else ("household" if n["share_household"] else None)}
        if n["start_verse_id"]:
            item["on"] = refs.label(n["start_verse_id"], n["end_verse_id"])
        elif n["para_id"]:
            p = _para(conn, n["para_id"])
            if p:
                item["on"] = p["title"] + (f" ({p['author']})" if p["author"] else "")
                item["quote"] = _short(p["text"])
                item["link"] = p["source_url"]
        item["mentions"] = [refs.label(r[0], r[1]) for r in conn.execute(
            "SELECT start_verse_id, end_verse_id FROM note_refs WHERE note_id = ? ORDER BY start_verse_id", (n["id"],))]
        notes.append(item)

    labels = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM highlight_labels WHERE owner_id = ?",
                                                        (user_id,))}
    highlights = []
    for h in conn.execute("SELECT * FROM highlights WHERE owner_id = ? ORDER BY start_verse_id", (user_id,)):
        text = " ".join(r[0] for r in conn.execute("SELECT text FROM verses WHERE id BETWEEN ? AND ? ORDER BY id",
                                                   (h["start_verse_id"], h["end_verse_id"])))
        words = excerpt(conn, h)
        highlights.append({"label": labels.get(h["label_id"], "Highlight"), "created": h["created_at"],
                           "on": refs.label(h["start_verse_id"], h["end_verse_id"]),
                           "text": f"“{words}”" if words else _short(text, 600)})
    for h in conn.execute("SELECT * FROM para_highlights WHERE owner_id = ? ORDER BY created_at", (user_id,)):
        p = _para(conn, h["para_id"])
        if p:
            highlights.append({"label": labels.get(h["label_id"], "Highlight"), "created": h["created_at"],
                               "on": p["title"], "text": _short(p["text"], 600), "link": p["source_url"]})

    journal = None
    if journal_key:
        journal = []
        for e in conn.execute("SELECT day, ciphertext FROM journal_entries WHERE owner_id = ? ORDER BY day", (user_id,)):
            try:
                html = security.decrypt_entry(journal_key, user_id, e["day"], e["ciphertext"])
            except Exception:
                continue
            journal.append({"day": e["day"], "markdown": html_to_md(html), "html": html})
    return {"notes": notes, "highlights": highlights, "journal": journal}


# --- writing the files ---------------------------------------------------------
def notes_md(name: str, notes: list[dict]) -> str:
    lines = [f"# {name}'s notes", ""]
    if not notes:
        lines.append("_No notes yet._")
    for n in notes:
        lines.append(f"## {n.get('on') or 'Note'}")
        meta = [f"written {n['created'][:10]}"]
        if n["updated"] and n["updated"][:10] != n["created"][:10]:
            meta.append(f"edited {n['updated'][:10]}")
        if n["shared_with"]:
            meta.append(f"shared with {n['shared_with']}")
        if n["tags"]:
            meta.append("tags: " + ", ".join(f"#{t}" for t in n["tags"]))
        lines.append(f"_{' · '.join(meta)}_")
        lines.append("")
        if n.get("quote"):
            lines += [f"> {n['quote']}", ""]
        lines += [n["markdown"] or "_(empty)_", ""]
        if n["mentions"]:
            lines += ["Mentions: " + "; ".join(n["mentions"]), ""]
    return "\n".join(lines).rstrip() + "\n"


def highlights_md(name: str, items: list[dict]) -> str:
    lines = [f"# {name}'s highlights", ""]
    if not items:
        lines.append("_No highlights yet._")
    groups: dict[str, list] = {}
    for h in items:
        groups.setdefault(h["label"], []).append(h)
    for label, hs in groups.items():
        lines += [f"## {label} ({len(hs)})", ""]
        for h in hs:
            lines.append(f"- **{h['on']}**: {h['text']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def journal_md(name: str, entries: list[dict]) -> str:
    lines = [f"# {name}'s journal", ""]
    for e in entries:
        lines += [f"## {e['day']}", "", e["markdown"] or "_(empty)_", ""]
    return "\n".join(lines).rstrip() + "\n"


README = """Your Iron Rod notes, downloaded {when}.

notes.md       every note you wrote, in scripture order, then notes on talks and lessons
highlights.md  every highlight, grouped by label
journal.md     {journal}
data.json      the same things as plain data, for moving to another app someday

The .md files are plain text ("Markdown"). They open in any text editor, and
apps like Obsidian, Notion and Google Docs can import them.
"""


@router.get("/export")
def export(request: Request, s=Depends(current_session), conn=Depends(get_conn), refs=Depends(get_refs)):
    key = request.app.state.journal_keys.get(s["token_hash"])
    data = gather(conn, refs, s["user_id"], key)
    has_journal = conn.execute("SELECT COUNT(*) FROM journal_entries WHERE owner_id = ?",
                               (s["user_id"],)).fetchone()[0] > 0
    name = s["display_name"] or s["username"]
    now = datetime.now(timezone.utc)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        folder = f"ironrod-{s['username']}-{now:%Y-%m-%d}"
        z.writestr(f"{folder}/notes.md", notes_md(name, data["notes"]))
        z.writestr(f"{folder}/highlights.md", highlights_md(name, data["highlights"]))
        if data["journal"] is not None:
            z.writestr(f"{folder}/journal.md", journal_md(name, data["journal"]))
            jnote = "your journal (it was unlocked when you downloaded)"
        elif has_journal:
            jnote = "not included: your journal was locked. Unlock it in Iron Rod, then download again"
        else:
            jnote = "not included: you have no journal entries"
        z.writestr(f"{folder}/data.json", json.dumps({"exported": now.strftime("%Y-%m-%d %H:%M:%S"),
                                                      "user": s["username"], "name": name, **data}, indent=1))
        z.writestr(f"{folder}/README.txt", README.format(when=now.strftime("%Y-%m-%d"), journal=jnote))
    audit.record(conn, request, "export", user_id=s["user_id"], username=s["username"],
                 notes=len(data["notes"]), highlights=len(data["highlights"]), journal=data["journal"] is not None)
    filename = f"ironrod-{s['username']}-{now:%Y-%m-%d}.zip"
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})
