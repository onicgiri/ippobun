import os
import json
import sqlite3
import secrets
import re
import random
from datetime import datetime, timedelta, date
from pathlib import Path
from flask import Flask, request, jsonify, send_from_directory, g
import anthropic
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__, static_folder="static")
app.config["JSON_AS_ASCII"] = False

ANTHROPIC_CLIENT = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
APP_PASSWORD = os.environ.get("APP_PASSWORD", "nihongo2024")
DB_PATH = os.environ.get("DB_PATH", "japanese_practice.db")
SESSION_DAYS = 30

# PostgreSQL when DATABASE_URL is set (Railway), SQLite otherwise (local dev)
DATABASE_URL = os.environ.get("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
USE_PG = bool(DATABASE_URL)

# ============================================================
# VOCAB DATA
# ============================================================

VOCAB_BY_LESSON = {}


def parse_vocab_file(filepath):
    vocab = []
    try:
        with open(filepath, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                m = re.match(r"^(.+?)\s*\[(.+?)\]\s*/(.+?)/$", line)
                if m:
                    word = m.group(1).strip()
                    reading = m.group(2).strip()
                    meaning = m.group(3).strip()
                    # Skip phrases, sentences, particles, affixes
                    if len(word) <= 14 and "～" not in word and "。" not in word:
                        vocab.append({"word": word, "reading": reading, "meaning": meaning})
    except Exception:
        pass
    return vocab


_base = Path(__file__).parent / "vocab"
for _i in range(1, 26):
    _p = _base / "mnn1" / f"Minna_no_nihongo_1.{_i:02d}.txt"
    if _p.exists():
        VOCAB_BY_LESSON[_i] = parse_vocab_file(_p)
for _i in range(26, 51):
    _p = _base / "mnn2" / f"Minna_no_nihongo_2.{_i:02d}.txt"
    if _p.exists():
        VOCAB_BY_LESSON[_i] = parse_vocab_file(_p)

# ============================================================
# GRAMMAR DATA
# ============================================================

MNN_GRAMMAR = {
    1: "は～です/ではありません (copula is/is not), ～か (question marker), ～の～ (possessive/descriptive)",
    2: "これ/それ/あれ (this/that/that), ここ/そこ/あそこ (here/there), ～の (possessive)",
    3: "あります/います (existence verbs), ～に～があります/います (X is at Y), どこ (where)",
    4: "Time expressions (～時、～分、～から～まで), verb ます past/negative, ～で (at/by)",
    5: "～へ行きます/来ます/帰ります (directional verbs), ～で (transportation), ～と (with person)",
    6: "て-form introduction, ～てください (please do), ～て～て (sequence of actions)",
    7: "～ています (ongoing action/resultant state), counting (people, things, flat objects), もう/まだ",
    8: "Short/plain forms, ～と思います (I think that), が (subject/contrastive marker)",
    9: "～たいです (want to do), ～に行きます (go to do something), の (nominalization)",
    10: "～たことがあります (have done — experience), ～たり～たりします (do things like X and Y), いちばん (most)",
    11: "て/で form for reason/cause, ～し (listing reasons), degree adverbs (とても/あまり)",
    12: "い-adj → ～くなります, な-adj → ～になります (become), ～ほうがいいです (had better)",
    13: "Potential form ～られます/～えます (can do), ～し (furthermore/in addition), どんな (what kind of)",
    14: "てあげます/てもらいます/てくれます (giving/receiving actions), ～てほしいです (want someone to)",
    15: "～ので (because — soft reason), ～なければなりません (must/have to), ～てもいいです (may/okay to)",
    16: "～ても (even if/even though), ～なくてもいいです (don't have to), ～でしょうか (I wonder/probably)",
    17: "～そうです hearsay (I heard that), ～ようです (it seems like), ～でしょう (probably)",
    18: "～ようになります (come to/become able to), ～ようにします (try to/make sure to), ば-conditional",
    19: "～ていただけませんか (polite request), ～てしまいます (end up doing/completion), ～ておきます (do in advance)",
    20: "～ところです (just about to/just did/in the middle of), ～てから (after doing), ～間 (while/during)",
    21: "Plain form + と思います (reported thought), ～ながら (while doing simultaneously), ～てみます (try doing)",
    22: "と-conditional (if/when — natural result), たら-conditional (if/when — result), ～に対して (toward)",
    23: "Passive form ～られます, ～によって (by agent/depending on), ～として (as/in role of)",
    24: "Causative form ～させます (make/let do), ～てあります (has been done — result state)",
    25: "Causative-passive ～させられます (be made to do), ～ということ (the fact that)",
    26: "～かどうか (whether or not), indirect questions with か, ～によると (according to)",
    27: "～のに (even though — contrary expectation), ～のに (for the purpose of — with verb dictionary form)",
    28: "～ようにいいます (tell/ask someone to do), ～ように言われました (was told to), reported commands",
    29: "～そうです appearance (looks like/seems), ～らしい (apparently/seems based on evidence)",
    30: "～のです/んです (explanation/emphasis), explanatory context, どうしてですか (why is it)",
    31: "Humble ていただきます/てくださいますか (polite receiving), お/ご～します (humble service expressions)",
    32: "～ことになります (it has been decided — external), ～ことにします (I have decided — intentional)",
    33: "～ばよかったです (I wish I had done), ～たらどうですか (why don't you / how about)",
    34: "～という (called/named/that — introducing info), ～について (about/regarding — topic)",
    35: "～たばかりです (just did — very recently), ～ているところです (in the middle of doing)",
    36: "～ように見えます (looks/appears visually), ～ようです inference (seems/appears based on observation)",
    37: "～はずです (should be/supposed to be), ～に違いありません (must certainly be/no doubt)",
    38: "～ことにしています (have made it a rule to do — habitual), ～ことになっています (it is arranged that)",
    39: "～ようにしてください (please make sure to), ～ようにしています (making ongoing effort), ～てはいけません",
    40: "～ほど (as much as/to the extent that), ～ば～ほど (the more X, the more Y)",
    41: "たら-conditional nuance (completed if), ～なら conditional (if it's the case that)",
    42: "～ために purpose (in order to), ～ために cause (because of/due to), ～ように (so that/in order to)",
    43: "の nominalization (the act of doing), ～のが好きです (like doing), ～のは～です (it is X that)",
    44: "Advanced ～という + noun (something called), ～に関して (regarding/concerning — more formal)",
    45: "～てしまいました (regrettably did/have done), ～と思っています (am thinking/planning to)",
    46: "Quoted speech ～と言いました/聞きました, ～とか～とか (things like X and Y), ～によると (according to)",
    47: "～さえ～ば (if only/as long as), ～だけでなく～も (not only X but also Y)",
    48: "Casual speech patterns, shortened/contracted forms, ～じゃない/でしょ casual",
    49: "～に対して advanced (toward/compared to/in response to), ～にとって (for/from perspective of)",
    50: "Complex compound sentences, formal/informal register control, advanced expressions review",
}

TOBIRA_GRAMMAR = {
    1: "N + も (also), て-form + います (ongoing/resultant state nuance), ～のために (for the purpose of)",
    2: "と-quotation nuance, ～そうです hearsay review, ということです (it is said), indirect questions with か",
    3: "Complex て-form sequences, ～でも (even/even if), ～ながら review",
    4: "Conditional forms with nuance: たら (result/discovery), と (natural/habitual), ば (hypothetical), なら (topic-based)",
    5: "Passive forms expanded (indirect passive, adversative passive), ～によって (differs depending on), ～を通して (through/throughout)",
    6: "Causative review, causative-passive, ～させてください (please let me do)",
    7: "Inference patterns: ようです/らしいです/はずです/に違いありません with nuance distinctions",
    8: "の vs こと nominalization (nuance), ～わけです (that's why/naturally then), ～わけがありません",
    9: "～ことにしています (habitual personal rule), ～てばかりいます (doing nothing but X)",
    10: "敬語 keigo: お/ご～になります (honorific), お/ご～します (humble), special keigo verbs",
    11: "Complex keigo patterns, written vs spoken register",
    12: "～に反して (contrary to), ～に対して advanced contrast usage",
    13: "～として (as/in the capacity of), ～に基づいて (based on), ～によると advanced",
    14: "～において (in/at — formal context), ～に関して (regarding — formal), written language patterns",
    15: "Advanced compounds: ～かねません (might regrettably), ～ざるを得ない (cannot help but)",
}


# ============================================================
# GRAMMAR ROTATION POOL
# Each entry: (introduced_at_lesson, textbook_scope, short_label)
# textbook_scope: "mnn" = MNN lessons, "tobira" = Tobira chapters
# ============================================================

GRAMMAR_POOL = [
    # MNN1
    (1,  "mnn", "は～です / ではありません"),
    (2,  "mnn", "これ/それ/あれ demonstratives"),
    (2,  "mnn", "～の possessive / descriptive"),
    (3,  "mnn", "あります/います (existence)"),
    (3,  "mnn", "～に～があります/います (X is at Y)"),
    (4,  "mnn", "Verb ます-form + time expressions"),
    (4,  "mnn", "～から～まで (from X to Y)"),
    (5,  "mnn", "～へ行きます/来ます/帰ります"),
    (5,  "mnn", "～で (transportation/means)"),
    (6,  "mnn", "て-form sequence (～て～て)"),
    (6,  "mnn", "～てください (please do)"),
    (7,  "mnn", "～ています (ongoing action)"),
    (7,  "mnn", "～ています (resultant state)"),
    (8,  "mnn", "Plain form + ～と思います"),
    (9,  "mnn", "～たいです (want to do)"),
    (9,  "mnn", "～に行きます (go in order to)"),
    (10, "mnn", "～たことがあります (experience)"),
    (10, "mnn", "～たり～たりします"),
    (11, "mnn", "て/で (reason/cause linking)"),
    (11, "mnn", "～し～し (listing reasons)"),
    (12, "mnn", "～くなります / ～になります (become)"),
    (12, "mnn", "～ほうがいいです (had better)"),
    (13, "mnn", "Potential form ～られます/～えます"),
    (14, "mnn", "てあげます/もらいます/くれます"),
    (14, "mnn", "～てほしいです (want someone to)"),
    (15, "mnn", "～ので (because — soft reason)"),
    (15, "mnn", "～なければなりません (must)"),
    (15, "mnn", "～てもいいです (may/permission)"),
    (16, "mnn", "～ても (even if/even though)"),
    (16, "mnn", "～なくてもいいです (don't have to)"),
    (17, "mnn", "～そうです (hearsay — I heard that)"),
    (17, "mnn", "～ようです (it seems/appears)"),
    (18, "mnn", "～ようになります (come to / become able to)"),
    (18, "mnn", "～ようにします (try to / make sure to)"),
    (18, "mnn", "ば-conditional (if)"),
    (19, "mnn", "～てしまいます (end up doing / completion)"),
    (19, "mnn", "～ておきます (do in advance)"),
    (20, "mnn", "～たところです (just finished)"),
    (20, "mnn", "～ているところです (in the middle of)"),
    (20, "mnn", "～てから (after doing)"),
    (21, "mnn", "～ながら (while doing simultaneously)"),
    (21, "mnn", "～てみます (try doing)"),
    (22, "mnn", "と-conditional (natural/habitual result)"),
    (22, "mnn", "たら-conditional (when/if — result)"),
    (23, "mnn", "Passive form ～られます"),
    (23, "mnn", "～によって (by / depending on)"),
    (24, "mnn", "Causative form ～させます (make/let do)"),
    (24, "mnn", "～てあります (has been done — result)"),
    (25, "mnn", "Causative-passive ～させられます"),
    (25, "mnn", "～ということ (the fact that)"),
    # MNN2
    (26, "mnn", "～かどうか (whether or not)"),
    (26, "mnn", "Indirect question with か (what/when/where)"),
    (27, "mnn", "～のに (even though — contrary expectation)"),
    (28, "mnn", "～ようにいいます (tell someone to do)"),
    (29, "mnn", "～そうです (appearance — looks like)"),
    (29, "mnn", "～らしい (apparently / seems based on evidence)"),
    (30, "mnn", "～のです / ～んです (explanation/emphasis)"),
    (32, "mnn", "～ことになります (externally decided)"),
    (32, "mnn", "～ことにします (I have decided)"),
    (33, "mnn", "～ばよかったです (I wish I had done)"),
    (33, "mnn", "～たらどうですか (why don't you / how about)"),
    (34, "mnn", "～という (called / named / that)"),
    (34, "mnn", "～について (about / regarding)"),
    (35, "mnn", "～たばかりです (just did — very recent)"),
    (36, "mnn", "～ように見えます (looks/appears visually)"),
    (37, "mnn", "～はずです (should be / supposed to be)"),
    (37, "mnn", "～に違いありません (must certainly be)"),
    (38, "mnn", "～ことにしています (have made it a personal rule)"),
    (39, "mnn", "～ようにしてください (please make sure to)"),
    (39, "mnn", "～てはいけません (must not do)"),
    (40, "mnn", "～ほど (to the extent that / as much as)"),
    (40, "mnn", "～ば～ほど (the more X, the more Y)"),
    (41, "mnn", "～なら conditional (if it's the case that)"),
    (42, "mnn", "～ために (purpose — in order to)"),
    (42, "mnn", "～ために (cause — because of)"),
    (43, "mnn", "の nominalization (the act of doing)"),
    (43, "mnn", "～のが好き/上手/下手 (like/good at/bad at doing)"),
    (45, "mnn", "～てしまいました (regret / unfortunate completion)"),
    (46, "mnn", "Quoted speech ～と言いました/聞きました"),
    (46, "mnn", "～とか～とか (things like X and Y)"),
    (47, "mnn", "～さえ～ば (if only / as long as)"),
    (47, "mnn", "～だけでなく～も (not only X but also Y)"),
    (49, "mnn", "～にとって (for / from the perspective of)"),
    (49, "mnn", "～に対して (toward / in response to / compared with)"),
    # Tobira
    (1,  "tobira", "～のために (purpose) + も (also/too)"),
    (2,  "tobira", "ということです (it is said / reportedly)"),
    (2,  "tobira", "Indirect question embedding (何か/どこか/いつか)"),
    (3,  "tobira", "～でも (even / even if — concessive)"),
    (4,  "tobira", "Conditional nuance: たら vs と vs ば vs なら"),
    (5,  "tobira", "Indirect/adversative passive (suffering passive)"),
    (5,  "tobira", "～を通して (through / throughout / by means of)"),
    (5,  "tobira", "～によって (differs depending on)"),
    (6,  "tobira", "～させてください (please let me do)"),
    (7,  "tobira", "Inference nuance: ようです vs らしい vs はずです"),
    (8,  "tobira", "～わけです (that's why / it naturally follows)"),
    (9,  "tobira", "～てばかりいます (do nothing but / keep doing)"),
]


def get_grammar_pool(textbook, level):
    """Returns list of grammar target labels appropriate for the user's level."""
    pool = []
    if textbook in ("mnn1", "mnn2"):
        max_lesson = level
        for (lesson, scope, label) in GRAMMAR_POOL:
            if scope == "mnn" and lesson <= max_lesson:
                pool.append(label)
    elif textbook == "tobira":
        # All MNN + Tobira up to chapter
        for (lesson, scope, label) in GRAMMAR_POOL:
            if scope == "mnn":
                pool.append(label)
            elif scope == "tobira" and lesson <= level:
                pool.append(label)
    return pool


def pick_grammar_target(username, textbook, level):
    """Picks the next grammar target using rotation — avoids recently used ones."""
    pool = get_grammar_pool(textbook, level)
    if not pool:
        return None

    recent_rows = qall(
        "SELECT grammar_target FROM practice_history WHERE username=? AND grammar_target IS NOT NULL "
        "ORDER BY created_at DESC LIMIT 20",
        (username,),
    )
    recent = [r["grammar_target"] for r in recent_rows]

    # Prefer targets not in recent history
    unused = [t for t in pool if t not in recent]
    if unused:
        return random.choice(unused)

    # All targets used recently — pick least recently used
    for t in reversed(recent):
        if t in pool:
            return t
    return random.choice(pool)


def get_grammar_scope_text(textbook, level):
    lines = []
    if textbook == "mnn1":
        lines.append(f"Minna no Nihongo 1, Lessons 1–{level}:")
        for i in range(1, level + 1):
            if i in MNN_GRAMMAR:
                lines.append(f"  L{i}: {MNN_GRAMMAR[i]}")
    elif textbook == "mnn2":
        lines.append("Minna no Nihongo 1 (all 25 lessons — complete) + Minna no Nihongo 2:")
        lines.append("  MNN1 covers: basic copula, て-form, ～ています, potential, passive, causative, giving/receiving, conditionals, ので/のに, ておきます, ところです, plain form quotation, and more.")
        lines.append(f"\n  MNN2 Lessons 26–{level}:")
        for i in range(26, level + 1):
            if i in MNN_GRAMMAR:
                lines.append(f"  L{i}: {MNN_GRAMMAR[i]}")
    elif textbook == "tobira":
        lines.append("Minna no Nihongo 1 & 2 (all 50 lessons — complete, solid N4 foundation).")
        lines.append("Full MNN grammar: て-form sequences, all conditionals (たら/と/ば/なら), potential, passive, causative, causative-passive, giving/receiving, nominalization, quoted speech, indirect questions, ほうがいい, ようになる, てしまう, てばかり, formal/informal registers, and more.")
        lines.append(f"\n  Tobira Chapters 1–{level}:")
        for i in range(1, level + 1):
            if i in TOBIRA_GRAMMAR:
                lines.append(f"  Ch{i}: {TOBIRA_GRAMMAR[i]}")
    return "\n".join(lines)


def get_vocab_sample(textbook, level, n=28):
    pool = []
    if textbook == "mnn1":
        for i in range(1, level + 1):
            pool.extend(VOCAB_BY_LESSON.get(i, []))
    elif textbook == "mnn2":
        for i in range(1, level + 1):
            pool.extend(VOCAB_BY_LESSON.get(i, []))
    elif textbook == "tobira":
        for i in range(1, 51):
            pool.extend(VOCAB_BY_LESSON.get(i, []))
    if not pool:
        return ""
    sample = random.sample(pool, min(n, len(pool)))
    return "\n".join(f"  {v['word']} ({v['reading']}): {v['meaning']}" for v in sample)


def build_question_system_prompt(textbook, level, required_target, topic=None):
    level_label = {
        "mnn1": f"JLPT N5-N4, MNN1 Lesson {level}",
        "mnn2": f"JLPT N4, completed MNN1, MNN2 Lesson {level}",
        "tobira": f"JLPT N4→N3, completed MNN1+2, Tobira Chapter {level}",
    }.get(textbook, "N4")

    grammar_scope = get_grammar_scope_text(textbook, level)
    vocab_sample = get_vocab_sample(textbook, level)
    topic_line = f"\nPractice topic: {topic} — frame the scenario around this naturally." if topic else ""

    return f"""You are a Japanese language practice tutor generating sentence composition questions.

Student level: {level_label}

Grammar the student knows:
{grammar_scope}

Sample vocabulary the student has studied (use naturally when appropriate):
{vocab_sample}{topic_line}

=== TARGET GRAMMAR ===
The target grammar pattern for this question: {required_target}
A good answer will often use this pattern, but any fluent and contextually appropriate response is valid.

=== QUESTION FORMAT (follow this exactly) ===
Write a "situation + open question" in Japanese:
- 1–2 sentences setting up a realistic scenario in Japanese (a conversation, a context, a situation)
- End with a short open question in Japanese (どう思いますか？/ どうしますか？/ あなたならどう答えますか？/ etc.)
- Do NOT tell the student what specific content to say — they must decide for themselves
- The situation should make the target grammar pattern a natural fit for a response, without spelling it out

Example format (do not copy this — create your own):
Japanese: 友達が「最近、日本語の勉強が全然続かないんだよね」と相談してきました。あなたはどうアドバイスしますか？

=== ALSO PROVIDE ===
- english: the English translation of the Japanese situation/question (just translate — no instructions)
- guide_idea: one short English sentence suggesting a content direction the student could take (e.g. "You could suggest that doing a little bit every day is more effective than studying for hours once a week") — give the idea, not the Japanese
- guide_grammar: array of 2–4 grammar pattern labels from the student's scope that would fit naturally in a good response (include the target: {required_target})
- grammar_tags: array of grammar patterns that appear in the question prompt itself (2–4 items, can be empty list if the prompt is simple)

Respond ONLY in raw JSON — no markdown, no code fences, no extra text:
{{"japanese": "situation + open question in Japanese", "english": "English translation of the Japanese only", "grammar_primary": "{required_target}", "grammar_tags": ["grammar in the question prompt itself"], "guide_idea": "English content direction", "guide_grammar": ["grammar patterns for a good response"], "topic": "brief topic label"}}"""


def build_feedback_system_prompt(textbook, level):
    level_label = {
        "mnn1": f"JLPT N5-N4, MNN1 Lesson {level}",
        "mnn2": f"JLPT N4, MNN2 Lesson {level}",
        "tobira": f"JLPT N4→N3, Tobira Chapter {level}",
    }.get(textbook, "N4")

    return f"""You are an encouraging Japanese language tutor evaluating a student's sentence composition attempt.

Student level: {level_label}

When evaluating:
- Be warm and encouraging — acknowledge what was correct before addressing mistakes
- Explain errors clearly in simple English, not jargon
- Provide a natural model answer that sounds like real Japanese
- Score primarily on: (1) fluency and grammatical correctness, (2) whether the response fits the situation, (3) if the student provided their intended English meaning, whether their Japanese expressed it well
- Do NOT penalise for not using the target grammar pattern — any grammar from the student's scope that communicates the idea well is equally valid
- Score 0-100: 90+ fluent and natural, 70-89 clear with minor errors, 50-69 understandable but notable errors, below 50 significant errors that obscure meaning
- If the student provided their intended meaning in English, prioritise assessing whether their Japanese expressed that meaning — suggest how to phrase what they actually wanted to say

Respond ONLY in raw JSON — no markdown, no code fences, no extra text:
{{"correct": true/false, "feedback": "warm feedback in English — acknowledge correct parts then explain errors", "model_answer": "natural Japanese model answer", "grammar_target": "grammar point practiced", "score": 0-100}}"""


# ============================================================
# DATABASE — supports PostgreSQL (Railway) and SQLite (local)
# ============================================================

def get_db():
    if "db" not in g:
        if USE_PG:
            import psycopg2
            conn = psycopg2.connect(DATABASE_URL)
            g.db = conn
        else:
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db:
        if error and USE_PG:
            db.rollback()
        db.close()


def _q(sql):
    """Convert ? placeholders and SQLite-specific syntax for PostgreSQL."""
    if not USE_PG:
        return sql
    return sql.replace("?", "%s").replace("datetime('now')", "NOW()")


def qone(sql, params=()):
    """Fetch one row as a dict-like object."""
    db = get_db()
    if USE_PG:
        import psycopg2.extras
        cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(_q(sql), params)
        return cur.fetchone()
    return db.execute(sql, params).fetchone()


def qall(sql, params=()):
    """Fetch all rows."""
    db = get_db()
    if USE_PG:
        import psycopg2.extras
        cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(_q(sql), params)
        return cur.fetchall()
    return db.execute(sql, params).fetchall()


def qscalar(sql, params=()):
    """Fetch a single scalar value (e.g. COUNT, AVG)."""
    db = get_db()
    if USE_PG:
        cur = db.cursor()
        cur.execute(_q(sql), params)
        row = cur.fetchone()
        return row[0] if row else None
    row = db.execute(sql, params).fetchone()
    return row[0] if row else None


def qrun(sql, params=()):
    """Execute with no return value needed."""
    db = get_db()
    if USE_PG:
        cur = db.cursor()
        cur.execute(_q(sql), params)
        db.commit()
    else:
        db.execute(sql, params)
        db.commit()


def qinsert(sql, params=()):
    """Execute INSERT and return the new row id."""
    db = get_db()
    if USE_PG:
        cur = db.cursor()
        cur.execute(_q(sql) + " RETURNING id", params)
        row = cur.fetchone()
        db.commit()
        return row[0] if row else None
    cur = db.execute(sql, params)
    db.commit()
    return cur.lastrowid


def qinsert_ignore(table, col, val):
    """INSERT a single value, ignoring duplicates."""
    if USE_PG:
        qrun(f"INSERT INTO {table} ({col}) VALUES (%s) ON CONFLICT ({col}) DO NOTHING", (val,))
    else:
        qrun(f"INSERT OR IGNORE INTO {table} ({col}) VALUES (?)", (val,))


def init_db():
    db = get_db()
    if USE_PG:
        cur = db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                created_at TIMESTAMP DEFAULT NOW()
            )""")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                created_at TIMESTAMP DEFAULT NOW()
            )""")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_settings (
                username TEXT PRIMARY KEY,
                textbook TEXT NOT NULL DEFAULT 'tobira',
                level INTEGER NOT NULL DEFAULT 5
            )""")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS practice_history (
                id SERIAL PRIMARY KEY,
                username TEXT NOT NULL,
                question_json TEXT NOT NULL,
                answer TEXT,
                intent TEXT,
                feedback_json TEXT,
                score INTEGER,
                grammar_target TEXT,
                topic TEXT,
                textbook TEXT,
                level INTEGER,
                created_at TIMESTAMP DEFAULT NOW(),
                answered_at TIMESTAMP
            )""")
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_history_user
            ON practice_history(username, created_at)""")
        db.commit()
    else:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                created_at TEXT DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS user_settings (
                username TEXT PRIMARY KEY,
                textbook TEXT NOT NULL DEFAULT 'tobira',
                level INTEGER NOT NULL DEFAULT 5
            );
            CREATE TABLE IF NOT EXISTS practice_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                question_json TEXT NOT NULL,
                answer TEXT,
                intent TEXT,
                feedback_json TEXT,
                score INTEGER,
                grammar_target TEXT,
                topic TEXT,
                textbook TEXT,
                level INTEGER,
                created_at TEXT DEFAULT (datetime('now')),
                answered_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_history_user
            ON practice_history(username, created_at);
        """)


with app.app_context():
    init_db()


# ============================================================
# AUTH HELPERS
# ============================================================

def get_current_user():
    auth = request.headers.get("Authorization", "")
    token = auth.replace("Bearer ", "").strip()
    if not token:
        return None
    now = datetime.utcnow().isoformat()
    if USE_PG:
        row = qone("SELECT username FROM sessions WHERE token=%s AND expires_at > NOW()", (token,))
    else:
        row = qone("SELECT username FROM sessions WHERE token=? AND expires_at > ?", (token, now))
    return row["username"] if row else None


def require_user():
    user = get_current_user()
    if not user:
        return None, (jsonify({"error": "Unauthorized"}), 401)
    return user, None


# ============================================================
# STATS HELPERS
# ============================================================

def calculate_streak(username):
    rows = qall(
        "SELECT DATE(created_at) as day FROM practice_history "
        "WHERE username=? AND answer IS NOT NULL "
        "GROUP BY DATE(created_at) ORDER BY day DESC",
        (username,),
    )
    if not rows:
        return 0
    today = datetime.utcnow().date()
    streak = 0
    expected = today
    for row in rows:
        raw = row["day"]
        day = raw if isinstance(raw, date) else datetime.fromisoformat(str(raw)).date()
        if streak == 0 and day == today - timedelta(days=1):
            expected = today - timedelta(days=1)
        if day == expected:
            streak += 1
            expected = expected - timedelta(days=1)
        elif day == today and streak == 0:
            streak += 1
            expected = today - timedelta(days=1)
        else:
            break
    return streak


def get_stats(username):
    total = qscalar(
        "SELECT COUNT(*) FROM practice_history WHERE username=? AND answer IS NOT NULL",
        (username,),
    ) or 0
    streak = calculate_streak(username)
    avg = qscalar(
        "SELECT AVG(score) FROM practice_history WHERE username=? AND score IS NOT NULL",
        (username,),
    )
    return {"total": total, "streak": streak, "avg_score": round(avg) if avg else 0}


# ============================================================
# ROUTES
# ============================================================

@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.post("/api/login")
def login():
    data = request.get_json() or {}
    username = data.get("username", "").strip().lower()
    password = data.get("password", "")
    if not username or not password:
        return jsonify({"error": "Username and password are required"}), 400
    if not re.match(r"^[a-z0-9_\-\.]{1,30}$", username):
        return jsonify({"error": "Username must be 1-30 alphanumeric characters"}), 400
    if password != APP_PASSWORD:
        return jsonify({"error": "Incorrect password"}), 401

    qinsert_ignore("users", "username", username)
    qinsert_ignore("user_settings", "username", username)

    token = secrets.token_hex(32)
    expires = (datetime.utcnow() + timedelta(days=SESSION_DAYS)).isoformat()
    qrun("INSERT INTO sessions (token, username, expires_at) VALUES (?,?,?)", (token, username, expires))

    settings = dict(qone("SELECT * FROM user_settings WHERE username=?", (username,)))
    stats = get_stats(username)
    return jsonify({"token": token, "username": username, "settings": settings, "stats": stats})


@app.post("/api/logout")
def logout():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    if token:
        qrun("DELETE FROM sessions WHERE token=?", (token,))
    return jsonify({"ok": True})


@app.get("/api/me")
def me():
    user, err = require_user()
    if err:
        return err
    settings = dict(qone("SELECT * FROM user_settings WHERE username=?", (user,)))
    stats = get_stats(user)
    return jsonify({"username": user, "settings": settings, "stats": stats})


@app.post("/api/settings")
def update_settings():
    user, err = require_user()
    if err:
        return err
    data = request.get_json() or {}
    textbook = data.get("textbook", "tobira")
    level = int(data.get("level", 5))
    if textbook not in ("mnn1", "mnn2", "tobira"):
        return jsonify({"error": "Invalid textbook"}), 400
    qrun("UPDATE user_settings SET textbook=?, level=? WHERE username=?", (textbook, level, user))
    return jsonify({"ok": True, "textbook": textbook, "level": level})


@app.post("/api/question")
def generate_question():
    user, err = require_user()
    if err:
        return err

    data = request.get_json() or {}
    topic = data.get("topic") or None

    settings = qone("SELECT * FROM user_settings WHERE username=?", (user,))
    textbook, level = settings["textbook"], settings["level"]

    required_target = pick_grammar_target(user, textbook, level)
    system = build_question_system_prompt(textbook, level, required_target, topic)

    try:
        msg = ANTHROPIC_CLIENT.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=600,
            system=system,
            messages=[{"role": "user", "content": "Generate a new sentence practice question. Return raw JSON only, no markdown."}],
        )
        text = msg.content[0].text.strip()
        text = re.sub(r"```(?:json)?", "", text).strip().strip("`").strip()
        q = json.loads(text)
    except json.JSONDecodeError as e:
        return jsonify({"error": f"Could not parse AI response: {e}"}), 500
    except Exception as e:
        return jsonify({"error": f"Failed to generate question: {e}"}), 500

    grammar_target = q.get("grammar_primary") or q.get("grammar_target") or required_target
    new_id = qinsert(
        "INSERT INTO practice_history (username, question_json, grammar_target, topic, textbook, level) VALUES (?,?,?,?,?,?)",
        (user, json.dumps(q, ensure_ascii=False), grammar_target, q.get("topic"), textbook, level),
    )
    return jsonify({"id": new_id, **q})


@app.post("/api/answer/<int:question_id>")
def submit_answer(question_id):
    user, err = require_user()
    if err:
        return err

    data = request.get_json() or {}
    answer = data.get("answer", "").strip()
    intent = data.get("intent", "").strip()
    if not answer:
        return jsonify({"error": "Answer is required"}), 400

    row = qone("SELECT * FROM practice_history WHERE id=? AND username=?", (question_id, user))
    if not row:
        return jsonify({"error": "Question not found"}), 404
    if row["answer"] is not None:
        return jsonify({"error": "Already answered"}), 409

    question = json.loads(row["question_json"])
    system = build_feedback_system_prompt(row["textbook"], row["level"])
    user_msg = (
        f"The student was asked to compose a sentence for this prompt:\n"
        f"Prompt (Japanese): {question.get('japanese')}\n"
        f"English hint: {question.get('english')}\n"
        f"Grammar target: {question.get('grammar_primary') or question.get('grammar_target')}\n\n"
        f"Student's answer: {answer}"
    )
    if intent:
        user_msg += f"\nWhat the student intended to express in English: {intent}"
    user_msg += "\n\nEvaluate the answer and provide feedback. Return raw JSON only, no markdown."

    try:
        msg = ANTHROPIC_CLIENT.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=800,
            system=system,
            messages=[{"role": "user", "content": user_msg}],
        )
        text = msg.content[0].text.strip()
        text = re.sub(r"```(?:json)?", "", text).strip().strip("`").strip()
        feedback = json.loads(text)
    except json.JSONDecodeError as e:
        return jsonify({"error": f"Could not parse AI feedback: {e}"}), 500
    except Exception as e:
        return jsonify({"error": f"Failed to check answer: {e}"}), 500

    score = feedback.get("score", 0)
    now = datetime.utcnow().isoformat()
    qrun(
        "UPDATE practice_history SET answer=?, intent=?, feedback_json=?, score=?, answered_at=? WHERE id=?",
        (answer, intent or None, json.dumps(feedback, ensure_ascii=False), score, now, question_id),
    )
    return jsonify(feedback)


@app.get("/api/history")
def get_history():
    user, err = require_user()
    if err:
        return err

    limit = min(int(request.args.get("limit", 20)), 50)
    offset = int(request.args.get("offset", 0))

    rows = qall(
        "SELECT * FROM practice_history WHERE username=? AND answer IS NOT NULL "
        "ORDER BY created_at DESC LIMIT ? OFFSET ?",
        (user, limit, offset),
    )
    history = []
    for row in rows:
        q = json.loads(row["question_json"])
        f = json.loads(row["feedback_json"]) if row["feedback_json"] else {}
        history.append({
            "id": row["id"],
            "japanese": q.get("japanese"),
            "english": q.get("english"),
            "grammar_target": row["grammar_target"],
            "topic": row["topic"],
            "answer": row["answer"],
            "model_answer": f.get("model_answer"),
            "feedback": f.get("feedback"),
            "score": row["score"],
            "created_at": str(row["created_at"]),
        })

    total = qscalar(
        "SELECT COUNT(*) FROM practice_history WHERE username=? AND answer IS NOT NULL",
        (user,),
    ) or 0
    return jsonify({"history": history, "total": total, "offset": offset})


if __name__ == "__main__":
    app.run(debug=True, port=5001)
