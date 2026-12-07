# Metropolia Navigator

A small Flask app that answers practical study questions from Metropolia's public guides with a
local language model, and shows staff which topics the guides fail to answer.

**Unofficial student prototype, not affiliated with Metropolia.**

![Answer with sources](screenshots/answer.png)

## The problem

Practical study information at Metropolia is spread over OMA, Moodle, the IT Services wiki and the
Student's Guide. A student with a simple question ("how do I join a Moodle course?") has to know
which site to search. Staff have the opposite problem: they cannot see which questions the guides
leave unanswered.

## The solution

Two pages, one for each side of the problem.

- **Student page `/`**: a simple chat. Every answer shows the guide pages it came from, a
  "Contact Student Services" link, and 👍/👎 buttons. If the guides do not cover the question, the
  app says so instead of guessing.
- **Staff page `/gaps`**: topics ranked by how badly the guides served students, built from
  anonymous signals with one SQL query.

## How the AI is used

- `knowledge/` holds 11 short Markdown files. Each one summarises one public Metropolia page in my
  own words, with the page title and source URL at the top.
- For every question, all guides are placed in the system prompt of a local model running in
  [Ollama](https://ollama.com) (called through its OpenAI-compatible API with `requests`).
- The model must reply with JSON: `answer`, `sources` (URLs it used), `answered` (true/false) and
  `topic` (a 2-4 word label). Topic labels already in the database are sent along so the model
  can reuse them.
- The app does not trust the model with links: it keeps only source URLs that really belong to a
  guide file, and an answer without a valid source is treated as not answered.

### Why guides-in-the-prompt instead of fine-tuning

The guides change all the time (the course registration dates change every term). Here, updating
an answer means editing one `.md` file and restarting the app, and the answer can point to its
source page. A fine-tuned model would go stale with the next change, would need retraining, and
cannot say where an answer came from.

### Why a local model

The question never leaves the machine the app runs on. No API key and no outside service.
For a university this matters: student questions can contain personal details, and nothing is
sent to a third party.

## Privacy design

- The question text is **never stored**. Only three things are saved per event: a random visit
  id, a topic label and a signal name.
- The visit id is a random UUID kept in a JavaScript variable. No cookies, no login. Reloading
  the page gives a new id.
- A topic appears on `/gaps` only after `MIN_STUDENTS` different visits asked about it (default 3).

## The gap score

| Signal | Weight |
| --- | --- |
| The guides could not answer | 2 |
| Asked again (same visit, same topic, within 3 minutes) | 3 |
| Clicked "Contact Student Services" | 3 |
| 👎 | 3 |

Each signal counts once per visit and topic. Signals from the last 7 days count 1.5 times. The
whole ranking is the single query `GAPS_SQL` in `app.py`.

## How to run

```
# 1. Install Ollama (https://ollama.com), then:
ollama pull gemma3:4b

# 2. The guides need about 3,000 tokens of context, so start Ollama with a larger window:
OLLAMA_CONTEXT_LENGTH=8192 ollama serve

# 3. In another terminal:
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python app.py
```

Open http://127.0.0.1:5000 for the student page and http://127.0.0.1:5000/gaps for the staff page.

Settings (environment variables): `LLM_BASE_URL` (default `http://localhost:11434/v1`),
`LLM_MODEL` (default `gemma3:4b`), `MIN_STUDENTS` (default `3`), `DB_PATH` (default `signals.db`).

## Screenshots

A question the guides do not cover:

![Not in the guides](screenshots/not-in-guides.png)

The staff page. This screenshot was taken with `MIN_STUDENTS=1`, because the data comes from one
person asking about 15 questions in a few browser tabs. With the default of 3 most rows would be
hidden.

![Gaps page](screenshots/gaps.png)

## Honest limitations

- **Small test.** I tested with about 20 questions on one laptop. There is no accuracy measurement.
- **Model choice matters.** With `llama3.2:3b` the app invented answers to out-of-scope questions
  (it said there is a gym on the Karamalmi campus and gave a lunch price). `gemma3:4b` with a
  stricter prompt answered "not in the guides" for the same questions, so it is the default. A
  small model can still be wrong.
- **Slow.** On my machine (old 6 GB GPU, mostly running on CPU) an answer takes 20-70 seconds.
- **Topic labels are made by the model**, so they are not always consistent, and two different
  questions can get the same label. Then "asked again" can fire for a new question.
- **The guides are hand-written summaries** of pages as they were on 7 December 2026. They cover
  11 pages, not all of Metropolia's guidance, and they go out of date when the pages change.
- English only. No login on `/gaps`. Flask's development server, not a production setup.

## Next steps

- Sync the guide files automatically from the source pages.
- Use embeddings to pick the relevant guides once the material no longer fits in one prompt.
- Measure whether fixing a guide lowers its gap score afterwards. That would show if the signals
  really find the weak guides, and could be the basis of a research paper.
