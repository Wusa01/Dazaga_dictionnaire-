import db
import parser as p

db.init_db()
parsed = p.parse(db.DICT_FILE.read_text(encoding="utf-8"))
r = db.import_parsed(parsed)
print(f"أُضيفت: {r['added']} | كُمّلت: {r['updated']} | موجودة: {r['skipped']}")
