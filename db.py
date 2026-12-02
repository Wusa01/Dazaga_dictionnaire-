import json
import shutil
import sqlite3
import unicodedata
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).parent
DB_PATH = BASE / "data" / "dhorga.db"
BACKUPS = BASE / "data" / "backups"
KEEP = 30


def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_conn() as c:
        c.executescript((BASE / "schema.sql").read_text(encoding="utf-8"))
        cols = [r["name"] for r in c.execute("PRAGMA table_info(words)")]
        if "image" not in cols:
            c.execute("ALTER TABLE words ADD COLUMN image TEXT NOT NULL DEFAULT ''")


def backup():
    if not DB_PATH.exists():
        return None
    BACKUPS.mkdir(parents=True, exist_ok=True)
    dest = BACKUPS / datetime.now().strftime("dhorga-%Y%m%d-%H%M%S.db")
    shutil.copy2(DB_PATH, dest)
    for old in sorted(BACKUPS.glob("dhorga-*.db"))[:-KEEP]:
        old.unlink()
    return dest


def import_parsed(parsed):
    """يضيف الكلمات الجديدة ويكمّل الخانات الفارغة فقط، ولا يمسح شيئًا."""
    backup()
    added = updated = skipped = 0
    with get_conn() as c:
        for w in parsed["words"]:
            cands = c.execute(
                "SELECT * FROM words WHERE word=? AND arabic=? ORDER BY id",
                (w["word"], w["arabic"])).fetchall()
            row = next((r for r in cands
                        if not (r["french"] and w["french"] and r["french"] != w["french"])),
                       None)
            if row is None:
                c.execute(
                    "INSERT INTO words(word,arabic,french,example,category,image) VALUES(?,?,?,?,?,?)",
                    (w["word"], w["arabic"], w["french"], w["example"], w["category"], w.get("image", "")))
                added += 1
                continue
            fill = {k: w[k] for k in ("french", "example", "category", "image")
                    if not row[k] and w[k]}
            if fill:
                sets = ", ".join(f"{k}=?" for k in fill)
                c.execute(f"UPDATE words SET {sets} WHERE id=?", (*fill.values(), row["id"]))
                updated += 1
            else:
                skipped += 1
        for n in parsed["notes"]:
            c.execute(
                "INSERT INTO notes(title,text) VALUES(?,?) "
                "ON CONFLICT(title) DO UPDATE SET text=excluded.text",
                (n["title"], n["text"]))
    return {"added": added, "updated": updated, "skipped": skipped,
            "notes": len(parsed["notes"])}


def fold(s):
    """توحيد النص للبحث: يتجاهل حالة الأحرف والتشكيل (Œil = oeil)."""
    s = (s or "").casefold().replace("œ", "oe").replace("æ", "ae")
    s = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def categories():
    with get_conn() as c:
        rows = c.execute(
            "SELECT category, COUNT(*) n FROM words GROUP BY category ORDER BY MIN(id)"
        ).fetchall()
    return [(r["category"] or "بدون تصنيف", r["category"], r["n"]) for r in rows]


def search_words(q="", cat=None):
    sql, args = "SELECT * FROM words", []
    if cat is not None:
        sql += " WHERE category=?"
        args.append(cat)
    sql += " ORDER BY category, word COLLATE NOCASE"
    with get_conn() as c:
        rows = c.execute(sql, args).fetchall()
    q = fold(q.strip())
    if q:
        rows = [r for r in rows
                if q in fold(" ".join((r["word"], r["arabic"], r["french"], r["example"])))]
    return rows


def get_word(wid):
    with get_conn() as c:
        return c.execute("SELECT * FROM words WHERE id=?", (wid,)).fetchone()


def save_word(wid, d):
    vals = (d["word"], d["arabic"], d["french"], d["example"], d["category"], d.get("image", ""))
    with get_conn() as c:
        if wid is None:
            return c.execute(
                "INSERT INTO words(word,arabic,french,example,category,image) VALUES(?,?,?,?,?,?)",
                vals).lastrowid
        c.execute("UPDATE words SET word=?,arabic=?,french=?,example=?,category=?,image=? WHERE id=?",
                  (*vals, wid))
        return wid


def delete_word(wid):
    backup()
    with get_conn() as c:
        c.execute("DELETE FROM words WHERE id=?", (wid,))


def all_notes():
    with get_conn() as c:
        return c.execute("SELECT * FROM notes ORDER BY id").fetchall()


def export_markdown():
    cell = lambda s: (s or "").replace("|", "/").replace("\n", " ")
    out = ["# قاموس لغة الدزقا", ""]
    with get_conn() as c:
        words = c.execute("SELECT * FROM words ORDER BY id").fetchall()
    cats = list(dict.fromkeys(w["category"] for w in words))
    for i, cat in enumerate(cats, 1):
        out += [f"## {i}. {cat or 'بدون تصنيف'}",
                "| الدزقا | العربية | Français | مثال |", "|---|---|---|---|"]
        out += [f"| {cell(w['word'])} | {cell(w['arabic'])} | {cell(w['french'])} | {cell(w['example'])} |"
                for w in words if w["category"] == cat]
        out.append("")
    for n in all_notes():
        out += [f"## {n['title']}", n["text"], ""]
    return "\n".join(out)


def export_json():
    with get_conn() as c:
        data = {
            "words": [dict(r) for r in c.execute("SELECT * FROM words ORDER BY id")],
            "notes": [dict(r) for r in c.execute("SELECT * FROM notes ORDER BY id")],
        }
    return json.dumps(data, ensure_ascii=False, indent=1)


DICT_FILE = BASE / "dictionary" / "dazaga.md"


def write_dictionary():
    """يكتب نسخة نصية من القاموس ليُرفعها git."""
    DICT_FILE.parent.mkdir(parents=True, exist_ok=True)
    DICT_FILE.write_text(export_markdown(), encoding="utf-8")


def load_dictionary_if_empty():
    """عند أول تشغيل بعد clone: يحمّل القاموس من الملف إن كانت القاعدة فارغة."""
    import parser
    if not DICT_FILE.exists():
        return 0
    parsed = parser.parse(DICT_FILE.read_text(encoding="utf-8"))
    with get_conn() as c:
        if c.execute("SELECT COUNT(*) FROM words").fetchone()[0]:
            return 0
        for w in parsed["words"]:
            c.execute("INSERT INTO words(word,arabic,french,example,category,image) VALUES(?,?,?,?,?,?)",
                      (w["word"], w["arabic"], w["french"], w["example"], w["category"], w.get("image", "")))
        for n in parsed["notes"]:
            c.execute("INSERT OR REPLACE INTO notes(title,text) VALUES(?,?)", (n["title"], n["text"]))
    return len(parsed["words"])


if __name__ == "__main__":
    init_db()
    print("تم إنشاء القاعدة:", DB_PATH)


def export_markdown():
    cell = lambda s: (s or "").replace("|", "/").replace("\n", " ")
    with get_conn() as c:
        words = c.execute("SELECT * FROM words ORDER BY id").fetchall()
    has_img = any(w["image"] for w in words)
    head = "| الدزقا | العربية | Français | مثال |" + (" صورة |" if has_img else "")
    sep = "|---|---|---|---|" + ("---|" if has_img else "")
    out = ["# قاموس لغة الدزقا", ""]
    for i, cat in enumerate(dict.fromkeys(w["category"] for w in words), 1):
        out += [f"## {i}. {cat or 'بدون تصنيف'}", head, sep]
        for w in words:
            if w["category"] == cat:
                row = f"| {cell(w['word'])} | {cell(w['arabic'])} | {cell(w['french'])} | {cell(w['example'])} |"
                if has_img:
                    row += f" {cell(w['image'])} |"
                out.append(row)
        out.append("")
    for n in all_notes():
        out += [f"## {n['title']}", n["text"], ""]
    return "\n".join(out)
