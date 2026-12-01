import sys
import db
import parser as p

if len(sys.argv) < 2:
    sys.exit("الاستخدام: python import_cli.py imports/ملف.md")

db.init_db()
text = open(sys.argv[1], encoding="utf-8").read()
parsed = p.parse(text)
r = db.import_parsed(parsed)
print(f"أُضيفت: {r['added']} | كُمّلت: {r['updated']} | "
      f"متجاهلة (موجودة): {r['skipped']} | ملاحظات: {r['notes']}")
