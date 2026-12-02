import sqlite3
import unicodedata
from flask import (Response, Flask, render_template, request, redirect,
                   url_for, flash, abort)
import db
import parser as p

app = Flask(__name__)
app.secret_key = "dhorga-local"
db.init_db()
db.load_dictionary_if_empty()


def clean(s):
    return unicodedata.normalize("NFC", (s or "")).strip()


@app.route("/")
def index():
    q = request.args.get("q", "")
    cat = request.args.get("cat")
    return render_template("index.html", words=db.search_words(q, cat),
                           q=q, cat=cat, cats=db.categories())


@app.route("/import", methods=["GET", "POST"])
def import_page():
    if request.method == "POST":
        text = request.form.get("md", "")
        parsed = p.parse(text)
        if not parsed["words"] and not parsed["notes"]:
            flash("لم أجد جدول كلمات في النص. تأكد أن الجدول فيه عمودا «الذرقا» و«العربية».")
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
        if not d["word"]:
            flash("اكتب الكلمة أولًا.")
            return render_template("edit.html", w=d, wid=wid, cats=db.categories())
        try:
            db.save_word(wid, d)
            db.write_dictionary()
        except sqlite3.IntegrityError:
            flash("هذه الكلمة موجودة بنفس المعنى العربي.")
            return render_template("edit.html", w=d, wid=wid, cats=db.categories())
        flash("✅ تم الحفظ.")
        return redirect(url_for("index", q=d["word"]))
    return render_template("edit.html", w=row or {"word": request.args.get("word", "")}, wid=wid, cats=db.categories())


@app.route("/word/<int:wid>/delete", methods=["POST"])
def delete(wid):
    db.delete_word(wid)
    db.write_dictionary()
    flash("🗑️ حُذفت الكلمة (توجد نسخة احتياطية قبل الحذف).")
    return redirect(url_for("index"))


@app.route("/notes")
def notes():
    return render_template("notes.html", notes=db.all_notes())


def _download(text, name, mime):
    return Response(text, mimetype=mime + "; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={name}"})


@app.route("/export.md")
def export_md():
    return _download(db.export_markdown(), "dhorga.md", "text/markdown")


@app.route("/export.json")
def export_json():
    return _download(db.export_json(), "dhorga.json", "application/json")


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


@app.route("/export.html")
def export_html():
    from datetime import date
    groups, total = _groups()
    html = render_template("read.html", groups=groups, total=total,
                           notes=db.all_notes(), standalone=True,
                           today=date.today().isoformat())
    return _download(html, "dazaga.html", "text/html")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
