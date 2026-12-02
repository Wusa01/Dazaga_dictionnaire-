import base64
import mimetypes
import sqlite3
import unicodedata
import uuid
from datetime import date
from pathlib import Path
from flask import (Flask, Response, abort, flash, redirect, render_template,
                   request, send_from_directory, url_for)
import db
import parser as p

app = Flask(__name__)
app.secret_key = "dazaga-local"
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
IMG_DIR = db.BASE / "dictionary" / "images"
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
db.init_db()
db.load_dictionary_if_empty()


def clean(s):
    return unicodedata.normalize("NFC", (s or "")).strip()


def drop_image(name, except_id=None):
    """يحذف ملف الصورة إن لم تستعمله كلمة أخرى."""
    if not name:
        return
    with db.get_conn() as c:
        used = c.execute("SELECT 1 FROM words WHERE image=? AND id IS NOT ?",
                         (name, except_id)).fetchone()
    if not used:
        (IMG_DIR / name).unlink(missing_ok=True)


def save_upload(f):
    """يرجع اسم الملف الجديد، أو '' إن لم تُرفع صورة، أو None إن كانت الصيغة غير مدعومة."""
    if not f or not f.filename:
        return ""
    ext = Path(f.filename).suffix.lower()
    if ext not in EXTS:
        return None
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex[:12] + ext
    f.save(IMG_DIR / name)
    return name


def img_src(name, embed=False):
    if not embed:
        return url_for("img", name=name)
    path = IMG_DIR / name
    if not path.exists():
        return ""
    mime = mimetypes.guess_type(name)[0] or "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


@app.context_processor
def inject():
    return {"img_src": img_src}


@app.route("/img/<path:name>")
def img(name):
    return send_from_directory(IMG_DIR, name)


@app.route("/")
def index():
    q = request.args.get("q", "")
    cat = request.args.get("cat")
    return render_template("index.html", words=db.search_words(q, cat),
                           q=q, cat=cat, cats=db.categories())


@app.route("/import", methods=["GET", "POST"])
def import_page():
    if request.method == "POST":
        parsed = p.parse(request.form.get("md", ""))
        if not parsed["words"] and not parsed["notes"]:
            flash("لم أجد جدول كلمات في النص. تأكد أن الجدول فيه عمودا «الدزقا» و«العربية».")
            return redirect(url_for("import_page"))
        r = db.import_parsed(parsed)
        db.write_dictionary()
        flash(f"✅ أُضيفت {r['added']} كلمة، وكُمّلت {r['updated']}، "
              f"وتُجوهلت {r['skipped']} (موجودة)، وحُفظت {r['notes']} ملاحظة.")
        return redirect(url_for("index"))
    return render_template("import.html")


@app.route("/word/new", methods=["GET", "POST"])
@app.route("/word/<int:wid>/edit", methods=["GET", "POST"])
def edit(wid=None):
    row = db.get_word(wid) if wid else None
    if wid and row is None:
        abort(404)
    if request.method == "POST":
        d = {k: clean(request.form.get(k)) for k in
             ("word", "arabic", "french", "example", "category")}
        old = row["image"] if row else ""
        d["image"] = old

        def back(msg):
            flash(msg)
            return render_template("edit.html", w=d, wid=wid, cats=db.categories())

        if not d["word"]:
            return back("اكتب الكلمة أولًا.")
        new = save_upload(request.files.get("image"))
        if new is None:
            return back("صيغة الصورة غير مدعومة (jpg, png, webp, gif).")
        if new:
            d["image"] = new
        elif request.form.get("remove_image"):
            d["image"] = ""
        db.save_word(wid, d)
        if d["image"] != old:
            drop_image(old, wid)
        db.write_dictionary()
        flash("✅ تم الحفظ.")
        return redirect(url_for("index", q=d["word"]))
    return render_template("edit.html",
                           w=row or {"word": request.args.get("word", "")},
                           wid=wid, cats=db.categories())


@app.route("/word/<int:wid>/delete", methods=["POST"])
def delete(wid):
    row = db.get_word(wid)
    db.delete_word(wid)
    if row:
        drop_image(row["image"], wid)
    db.write_dictionary()
    flash("🗑️ حُذفت الكلمة (توجد نسخة احتياطية قبل الحذف).")
    return redirect(url_for("index"))


@app.route("/notes")
def notes():
    return render_template("notes.html", notes=db.all_notes())


def _groups():
    with db.get_conn() as c:
        rows = c.execute("SELECT * FROM words ORDER BY id").fetchall()
    g = {}
    for r in rows:
        g.setdefault(r["category"], []).append(r)
    return [{"title": k or "بدون تصنيف", "rows": v} for k, v in g.items()], len(rows)


@app.route("/read")
def read():
    groups, total = _groups()
    return render_template("read.html", groups=groups, total=total,
                           notes=db.all_notes(), standalone=False)


def _download(text, name, mime):
    return Response(text, mimetype=mime + "; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={name}"})


@app.route("/export.md")
def export_md():
    return _download(db.export_markdown(), "dazaga.md", "text/markdown")


@app.route("/export.json")
def export_json():
    return _download(db.export_json(), "dazaga.json", "application/json")


@app.route("/export.html")
def export_html():
    groups, total = _groups()
    html = render_template("read.html", groups=groups, total=total,
                           notes=db.all_notes(), standalone=True,
                           today=date.today().isoformat())
    return _download(html, "dazaga.html", "text/html")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
