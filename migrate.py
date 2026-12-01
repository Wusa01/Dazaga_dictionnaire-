import db

db.backup()
with db.get_conn() as c:
    c.executescript("""
    CREATE TABLE words_new (
      id         INTEGER PRIMARY KEY,
      word       TEXT NOT NULL,
      arabic     TEXT NOT NULL DEFAULT '',
      french     TEXT NOT NULL DEFAULT '',
      example    TEXT NOT NULL DEFAULT '',
      category   TEXT NOT NULL DEFAULT '',
      created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    INSERT INTO words_new SELECT id,word,arabic,french,example,category,created_at FROM words;
    DROP TABLE words;
    ALTER TABLE words_new RENAME TO words;
    CREATE INDEX IF NOT EXISTS idx_words_word ON words(word);
    """)
    print("عدد الكلمات بعد الترحيل:", c.execute("SELECT COUNT(*) FROM words").fetchone()[0])
