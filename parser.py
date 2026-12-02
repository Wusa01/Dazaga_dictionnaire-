import re
import unicodedata

AR = re.compile(r"عرب|arab", re.I)
FR = re.compile(r"فرنس|fran|fren", re.I)
EX = re.compile(r"مثال|exem|exam", re.I)
WD = re.compile(r"ذرقا|دزقا|دازقا|ذزقا|dhorga|dazaga|word|كلمة", re.I)
IM = re.compile(r"صور|image|img|photo", re.I)
SEP = re.compile(r"^:?-{2,}:?$")


def norm(s):
    return unicodedata.normalize("NFC", s).strip()


def img_name(s):
    m = re.search(r"\(([^)]*)\)", s)
    s = m.group(1) if m else s
    return s.strip().split("/")[-1]


def split_row(line):
    cells = [c.strip() for c in line.strip().split("|")]
    if cells and cells[0] == "":
        cells.pop(0)
    if cells and cells[-1] == "":
        cells.pop()
    return cells


def map_header(cells):
    m = {}
    for i, t in enumerate(cells):
        if AR.search(t):
            m["arabic"] = i
        elif FR.search(t):
            m["french"] = i
        elif EX.search(t):
            m["example"] = i
        elif IM.search(t):
            m["image"] = i
        elif WD.search(t):
            m["word"] = i
    return m if "word" in m and "arabic" in m else None


def parse(text):
    words, notes = [], {}
    cat, header_map, in_table = "", None, False

    def add_note(line):
        notes.setdefault(cat or "عام", []).append(line)

    for raw in text.splitlines():
        line = raw.strip()

        h = re.match(r"^(#{1,6})\s+(.*)$", line)
        if h:
            in_table, header_map = False, None
            if len(h.group(1)) > 1:
                cat = norm(re.sub(r"^\d+[.\-)]\s*", "", h.group(2)))
                if cat == "بدون تصنيف":
                    cat = ""
            continue

        if line.startswith("|"):
            cells = split_row(line)
            if cells and all(SEP.match(c) for c in cells):
                continue
            if not in_table:
                in_table = True
                header_map = map_header(cells)
                continue
            if header_map:
                def get(k):
                    i = header_map.get(k)
                    return norm(cells[i]) if i is not None and i < len(cells) else ""
                if get("word"):
                    words.append({
                        "word": get("word"), "arabic": get("arabic"),
                        "french": get("french"), "example": get("example"),
                        "category": cat, "image": img_name(get("image")),
                    })
            else:
                add_note("  ←→  ".join(cells))
            continue

        in_table, header_map = False, None
        if line and cat:
            add_note(line)

    return {
        "words": words,
        "notes": [{"title": k, "text": "\n".join(v)} for k, v in notes.items()],
    }
