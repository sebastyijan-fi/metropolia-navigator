"""Metropolia Navigator: answers study questions from public guides and shows staff where the guides fail."""
import glob
import json
import os
import sqlite3

import requests
from flask import Flask, jsonify, render_template, request

BASE_URL = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
MODEL = os.environ.get("LLM_MODEL", "gemma3:4b")
MIN_STUDENTS = int(os.environ.get("MIN_STUDENTS", "3"))
DB = os.environ.get("DB_PATH", "signals.db")
CONTACT_URL = "https://opiskelijan.metropolia.fi/en/study-facilities-and-tools/student-services"

app = Flask(__name__)


def load_guides():
    """Read knowledge/*.md. Each file starts with '---', 'title: ..', 'source: ..', '---'."""
    guides = []
    folder = os.path.join(os.path.dirname(__file__), "knowledge")  # works from any directory
    for path in sorted(glob.glob(os.path.join(folder, "*.md"))):
        _, header, body = open(path, encoding="utf-8").read().split("---", 2)
        meta = dict(line.split(": ", 1) for line in header.strip().splitlines())
        guides.append({"title": meta["title"], "source": meta["source"], "text": body.strip()})
    return guides


GUIDES = load_guides()
SOURCES = {g["source"]: g["title"] for g in GUIDES}  # URL -> page title


def db():
    con = sqlite3.connect(DB)
    # No question text, no IP, no user id: only a random visit id, a topic label and a signal name.
    con.execute("CREATE TABLE IF NOT EXISTS signals (visit TEXT, topic TEXT, signal TEXT,"
                " ts TEXT DEFAULT CURRENT_TIMESTAMP)")
    return con


def system_prompt():
    """Rules + every guide. It is the same for every question, so Ollama can cache it."""
    guides = "\n\n".join(f"## {g['title']}\nURL: {g['source']}\n{g['text']}" for g in GUIDES)
    return f"""You help Metropolia students find practical study information.
Use ONLY the guides below. Never invent URLs, dates, prices, rules or contact details.
Answer only when a guide states the fact directly. Do not guess from related text.
If the guides do not state it, set "answered" to false, leave "sources" empty and
write in "answer" that the guides do not cover this.

Reply with one JSON object and nothing else, with these four keys:
"topic": a 2-4 word label for what the QUESTION is about (also when you cannot answer)
"answered": true if the guides state the answer, otherwise false
"answer": one to four full sentences for the student, in plain English
"sources": a list with the URL of each guide you used

GUIDES

{guides}"""


def parse_json(text):
    """Small models sometimes wrap JSON in ``` fences or add text around it: keep the outer {...}."""
    text = text.replace("```json", "").replace("```", "")
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def ask_llm(question, topics):
    reply = requests.post(f"{BASE_URL}/chat/completions", timeout=300, json={
        "model": MODEL, "temperature": 0, "response_format": {"type": "json_object"},
        "keep_alive": "30m",  # keep the model in memory between questions
        "messages": [{"role": "system", "content": system_prompt()},
                     {"role": "user", "content": f"Question: {question}\n\nTopic labels used so far: "
                      f"{', '.join(topics) or 'none'}. Reuse one ONLY if it means the same thing "
                      f"as this question. Otherwise write a new label."}]})
    reply.raise_for_status()
    return parse_json(reply.json()["choices"][0]["message"]["content"])


@app.get("/")
def index():
    return render_template("index.html", contact_url=CONTACT_URL)


@app.post("/ask")
def ask():
    data = request.get_json()
    visit, question = data["visit"], data["question"].strip()[:500]
    con = db()
    topics = [row[0] for row in con.execute("SELECT DISTINCT topic FROM signals ORDER BY topic")]
    try:
        result = ask_llm(question, topics)
        answer = str(result["answer"])
        topic = str(result["topic"]).strip().lower()[:40]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return jsonify(error="The language model did not give a usable answer. Please try again."), 502
    # Do not trust the model with links: keep only URLs that really are guide sources.
    sources = [{"url": url, "title": SOURCES[url]} for url in result.get("sources") or []
               if url in SOURCES]
    answered = result.get("answered") is True and bool(sources)
    again = con.execute("SELECT 1 FROM signals WHERE visit=? AND topic=? AND signal='asked'"
                        " AND ts > datetime('now', '-3 minutes')", (visit, topic)).fetchone()
    names = ["asked"] + ["unanswered"] * (not answered) + ["asked_again"] * bool(again)
    con.executemany("INSERT INTO signals (visit, topic, signal) VALUES (?, ?, ?)",
                    [(visit, topic, name) for name in names])
    con.commit()
    return jsonify(answer=answer, sources=sources if answered else [], answered=answered, topic=topic)


@app.post("/signal")
def signal():
    data = request.get_json()
    if data["signal"] not in ("contact", "thumbs_down", "thumbs_up"):
        return jsonify(error="unknown signal"), 400
    con = db()
    con.execute("INSERT INTO signals (visit, topic, signal) VALUES (?, ?, ?)",
                (data["visit"], data["topic"][:40], data["signal"]))
    con.commit()
    return jsonify(ok=True)


# Inner query: one row per visit + topic + signal, so repeating a signal does not count twice.
# Outer query: weighted sum per topic; visits from the last 7 days count 1.5 times.
GAPS_SQL = """
SELECT topic,
       COUNT(DISTINCT visit) AS students,
       SUM(signal = 'unanswered') AS unanswered,
       SUM(signal = 'asked_again') AS asked_again,
       SUM(signal = 'contact') AS contact,
       SUM(signal = 'thumbs_down') AS thumbs_down,
       DATE(MAX(last_ts)) AS last_asked,
       ROUND(SUM(CASE signal WHEN 'unanswered' THEN 2 WHEN 'asked_again' THEN 3
                             WHEN 'contact' THEN 3 WHEN 'thumbs_down' THEN 3 ELSE 0 END
                 * CASE WHEN last_ts > datetime('now', '-7 days') THEN 1.5 ELSE 1 END), 1) AS score
FROM (SELECT visit, topic, signal, MAX(ts) AS last_ts FROM signals GROUP BY visit, topic, signal)
GROUP BY topic
HAVING students >= ? AND score > 0
ORDER BY score DESC, students DESC
"""


# Totals for the four number cards at the top of the staff page.
STATS_SQL = """
SELECT COALESCE(SUM(signal = 'asked'), 0) AS asked,
       COALESCE(SUM(signal = 'unanswered'), 0) AS unanswered,
       COUNT(DISTINCT visit) AS visits,
       COUNT(DISTINCT CASE WHEN signal = 'contact' THEN visit END) AS contacted
FROM signals
"""


@app.get("/gaps")
def gaps():
    con = db()
    con.row_factory = sqlite3.Row
    return render_template("gaps.html", rows=con.execute(GAPS_SQL, (MIN_STUDENTS,)).fetchall(),
                           stats=con.execute(STATS_SQL).fetchone(), min_students=MIN_STUDENTS)


if __name__ == "__main__":
    app.run(debug=True)
