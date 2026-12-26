"""SQLite FAQ storage and bilingual Whoosh retrieval."""
import csv
import re
import sqlite3
from pathlib import Path
from whoosh import index
from whoosh.analysis import RegexTokenizer
from whoosh.fields import Schema, ID, TEXT
from whoosh.query import Or, Term

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DB = DATA / "faqs.sqlite3"
INDEX = DATA / "whoosh_index"
FIELDS = ("id", "question_ar", "question_en", "keywords", "answer_ar", "answer_en", "source")

# Normalize Arabic spelling and filter conversational filler without translating.
STOP = set("""ما ماذا شو شنو اي ايش هل في عندكم عندك من عن على الى لي لدي عندي بدي اريد ممكن كيف كم متى اين وين هو هي هذا هاي هاد هذه ذلك ممكن لو سمحت ارجو جامعة جامعه الجامعه الجامعة بوليتكنك فلسطين ppu university palestine polytechnic please can could i you me my how what where is are the a an to for of in do does tell want need about and''""".split())
AR_MARKS = re.compile(r"[\u064b-\u065f\u0670\u06d6-\u06edـ]")
AR_TRANS = str.maketrans("أإآٱىةؤئ", "اااايهوي")
ARABIC = re.compile(r"[\u0600-\u06ff]")

def tokens(text):
    text = AR_MARKS.sub("", text.lower()).translate(AR_TRANS)
    stop = {w.translate(AR_TRANS) for w in STOP}
    words = re.findall(r"[a-z0-9\u0621-\u064a]+", text)
    out = []
    for w in words:
        if w in stop:
            continue
        if w.startswith("ال") and len(w) >= 5:
            w = w[2:]
        if w not in stop and len(w) >= 2:
            out.append(w)
    return list(dict.fromkeys(out))

def initialize():
    DATA.mkdir(exist_ok=True)
    with (ROOT / "faqs.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    with sqlite3.connect(DB) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS faqs (
            id TEXT PRIMARY KEY, question_ar TEXT NOT NULL, question_en TEXT NOT NULL,
            keywords TEXT NOT NULL, answer_ar TEXT NOT NULL, answer_en TEXT NOT NULL,
            source TEXT NOT NULL
        )""")
        con.execute("DELETE FROM faqs")
        con.executemany("INSERT INTO faqs VALUES (?,?,?,?,?,?,?)",
                        [tuple(row[f] for f in FIELDS) for row in rows])
        # Index from SQLite, rather than bypassing the table.
        con.row_factory = sqlite3.Row
        stored = con.execute("SELECT * FROM faqs").fetchall()
    INDEX.mkdir(exist_ok=True)
    schema = Schema(faq_id=ID(stored=True, unique=True),
                    search_text=TEXT(analyzer=RegexTokenizer(), stored=False))
    ix = index.create_in(INDEX, schema)
    writer = ix.writer()
    for row in stored:
        words = tokens(row["question_ar"] + " " + row["question_en"] + " " + row["keywords"])
        writer.add_document(faq_id=row["id"], search_text=" ".join(words))
    writer.commit()
    return ix

FALLBACK_AR = "عذراً، لم أجد إجابة مناسبة. جرّب السؤال عن القبول، التخصصات، الرسوم، المنح أو التسجيل. للتواصل الرسمي: info@ppu.edu."
FALLBACK_EN = "Sorry, I couldn't find a matching FAQ. Ask about admission, majors, fees, scholarships, or registration. Official contact: info@ppu.edu."
GREETING_AR = "أهلاً وسهلاً! 👋 أنا المساعد التجريبي لجامعة بوليتكنك فلسطين. اسألني عن القبول، التخصصات، الرسوم، المنح، التسجيل أو خدمات الطلبة."
GREETING_EN = "Hello! 👋 I'm the PPU student demo assistant. Ask about admission, programs, fees, scholarships, registration, or student services."

def answer_question(ix, question):
    ar = bool(ARABIC.search(question))
    suffix = "ar" if ar else "en"
    clean = AR_MARKS.sub("", question.lower()).translate(AR_TRANS)
    clean = re.sub(r"[^a-z\u0621-\u064a ]", "", clean).strip()
    if clean in {"مرحبا", "اهلا", "السلام عليكم", "سلام", "هاي", "hello", "hi", "hey", "start", "menu", "القائمه"}:
        return {"answer": GREETING_AR if ar else GREETING_EN, "matched": False, "topic": "greeting", "source": None}
    words = tokens(question[:1000])
    # Common short questions may consist entirely of generic words.
    if not words and clean in {"وين الجامعه", "اين الجامعه", "where is ppu", "where is the university"}:
        words = tokens("موقع campus location")
    if words:
        with ix.searcher() as searcher:
            results = searcher.search(Or([Term("search_text", word) for word in words]), limit=1)
            found = results[0]["faq_id"] if results else None
        if found:
            with sqlite3.connect(DB) as con:
                con.row_factory = sqlite3.Row
                row = con.execute("SELECT * FROM faqs WHERE id=?", (found,)).fetchone()
            if row:
                return {"answer": row["answer_" + suffix], "matched": True,
                        "topic": row["id"], "source": row["source"]}
    return {"answer": FALLBACK_AR if ar else FALLBACK_EN, "matched": False, "topic": "fallback", "source": None}
