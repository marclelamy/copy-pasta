#!/usr/bin/env python3
"""One-off importer: real Paste.app (Setapp) Core Data store -> Pastey SQLite.

Imports text/link items only. Paste stores the full payload encrypted; the
cleartext JSON *preview* caps text at 500 chars, so longer items import
truncated (reported at the end). Images live in the encrypted blob and are
skipped. Idempotent: re-running dedupes on content_hash.

Steps:
  1. Pastey › Settings › General › Keep History: Forever. Imported items keep
     their original dates, and Pastey prunes anything older than that setting.
  2. Quit Paste.
  3. Edit WANTED_BOARDS below to the Paste pinboards you want, then run:
       python3 scripts/import_paste.py [--history-limit N]

Paste's store is read in place (read-only, copied into memory), so no copy of
your history is left on disk. Pastey keeps at most 10,000 history items, so by
default this imports just enough text items to fill the room left.
"""
import sqlite3, json, hashlib, os, sys, subprocess, urllib.parse

COCOA_EPOCH = 978307200  # 2001-01-01 -> unix
PASTE_DB = os.path.expanduser("~/Library/Application Support/com.wiheads.paste-setapp/db.sqlite")
PASTEY_DB = os.path.expanduser("~/Library/Application Support/Pastey/pastey.db")

# Paste pinboards to import (name -> Paste list ZIDENTIFIER prefix is irrelevant; match by name)
WANTED_BOARDS = ["Prompts", "Code", "Useful Links"]
HISTORY_CAP = 10000  # Pastey's DB.historyCap: trims history past this on every copy


def keep_history_is_forever():
    """Step 1 above. Unset means Pastey's default (a month)."""
    out = subprocess.run(["defaults", "read", "com.marclamy.pastey", "keepHistory"],
                         capture_output=True, text=True).stdout.strip()
    return out == "4"  # KeepHistory.forever


def h(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def color_hex(code):
    """Paste colorCode int -> #RRGGBB (drops alpha byte if present)."""
    return "#%06X" % (code & 0xFFFFFF)


def is_link(t):
    """Same rule as Pastey's ClipItem.Kind(text:): one http(s) URL, no whitespace."""
    t = t.strip()
    return (not any(c.isspace() for c in t)
            and (t.startswith("http://") or t.startswith("https://")))


def preview_text(blob):
    """Return (text, full_length) from a Paste preview blob, or None if not text."""
    if not blob:
        return None
    b = bytes(blob)
    if b[:1] != b"{":
        return None  # bplist == image, or other
    try:
        j = json.loads(b.decode("utf-8", "replace"))
    except Exception:
        return None
    if j.get("type") != "text" or not isinstance(j.get("text"), str):
        return None
    return j["text"], (j.get("textLength") or len(j["text"]))


def main():
    if not keep_history_is_forever():
        sys.exit("Set Pastey › Settings › General › Keep History to Forever first: imported "
                 "items keep their original dates, and anything older than that setting "
                 "would be deleted on the next copy.")
    if not os.path.exists(PASTE_DB):
        sys.exit(f"No Paste store at {PASTE_DB}.")

    # A consistent snapshot without writing anything to disk (or to Paste's files).
    src = sqlite3.connect(":memory:")
    live = sqlite3.connect(f"file:{urllib.parse.quote(PASTE_DB)}?mode=ro", uri=True)
    live.backup(src)
    live.close()
    dst = sqlite3.connect(PASTEY_DB)

    # Past the cap, the next copy trims the oldest history, i.e. what this imports.
    existing = dst.execute("SELECT COUNT(*) FROM items WHERE board_id IS NULL").fetchone()[0]
    history_limit = max(0, HISTORY_CAP - existing)
    if "--history-limit" in sys.argv:
        history_limit = int(sys.argv[sys.argv.index("--history-limit") + 1])

    # source-app lookup
    apps = {pk: (name, bid) for pk, name, bid in
            src.execute("SELECT Z_PK, ZNAME, ZBUNDLEIDENTIFIER FROM ZAPPLICATIONENTITY")}

    stats = {"boards": 0, "board_items": 0, "history": 0,
             "truncated": 0, "images_skipped": 0, "noprev_skipped": 0, "dup": 0}

    def insert_item(text, full_len, ts, src_app_pk, board_id):
        name, bid = apps.get(src_app_pk, (None, None))
        kind = "link" if is_link(text) else "text"
        base = h(text)
        content_hash = base + (f":b{board_id}" if board_id else "")
        try:
            # char_count stays 0: Pastey counts these itself (len() counts code points,
            # not characters, so é as e + accent or 👍🏽 would be 2).
            dst.execute(
                """INSERT INTO items (created_at, kind, plain_text, content_hash,
                                      source_bundle_id, source_app_name, board_id)
                   VALUES (?,?,?,?,?,?,?)""",
                (ts, kind, text, content_hash, bid, name, board_id))
            if full_len > 500:
                stats["truncated"] += 1
            return True
        except sqlite3.IntegrityError:
            stats["dup"] += 1
            return False

    # --- pinboards (two Paste lists with one name both go into that Pastey board) ---
    boards = []  # (Paste list pk, Pastey board id)
    for pk, name, attr in src.execute(
            "SELECT Z_PK, ZNAME, ZRAWATTRIBUTES FROM ZLISTENTITY WHERE ZRAWTYPE=2"):
        if name not in WANTED_BOARDS:
            continue
        chex = "#4D8DFF"
        if attr:
            try:
                chex = color_hex(json.loads(bytes(attr).decode("utf-8", "replace"))["colorCode"])
            except Exception:
                pass
        row = dst.execute("SELECT id FROM boards WHERE name=?", (name,)).fetchone()
        if row:
            bid = row[0]  # keep its color: it may have been changed in Pastey since
        else:
            dst.execute(
                "INSERT INTO boards (name, color, sort_order) VALUES (?,?,(SELECT IFNULL(MAX(sort_order),0)+1 FROM boards))",
                (name, chex))
            bid = dst.execute("SELECT last_insert_rowid()").fetchone()[0]
            stats["boards"] += 1
        boards.append((pk, bid))

    for paste_pk, bid in boards:
        for prev, ts_c, ts_t, src_app in src.execute(
                "SELECT ZRAWPREVIEW, ZCREATEDAT, ZTIMESTAMP, ZSOURCEAPPLICATION "
                "FROM ZITEMENTITY WHERE ZLIST=? ORDER BY ZDISPLAYORDERINPINBOARD", (paste_pk,)):
            pt = preview_text(prev)
            if pt is None:
                stats["images_skipped"] += 1 if prev else 0
                stats["noprev_skipped"] += 0 if prev else 1
                continue
            text, full = pt
            ts = (ts_t or ts_c or 0) + COCOA_EPOCH
            if insert_item(text, full, ts, src_app, bid):
                stats["board_items"] += 1

    # --- history (ZLIST IS NULL), newest first, until history_limit text items are in ---
    for prev, ts_c, ts_t, src_app in src.execute(
            "SELECT ZRAWPREVIEW, ZCREATEDAT, ZTIMESTAMP, ZSOURCEAPPLICATION "
            "FROM ZITEMENTITY WHERE ZLIST IS NULL "
            "ORDER BY COALESCE(ZTIMESTAMP, ZCREATEDAT) DESC"):
        if stats["history"] >= history_limit:
            break
        pt = preview_text(prev)
        if pt is None:
            if prev:
                stats["images_skipped"] += 1
            else:
                stats["noprev_skipped"] += 1
            continue
        text, full = pt
        ts = (ts_t or ts_c or 0) + COCOA_EPOCH
        if insert_item(text, full, ts, src_app, None):
            stats["history"] += 1

    dst.commit()
    dst.close()
    src.close()

    print("Import complete:")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    print(f"  (history limit was {history_limit}: Pastey keeps {HISTORY_CAP:,} history items, "
          f"{existing} were already there)")


if __name__ == "__main__":
    main()
