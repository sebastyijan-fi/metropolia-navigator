# Metropolia Navigator

A small Flask app that answers practical study questions from Metropolia's public guides with an
AI model running on your own computer, and shows staff which topics the guides fail to answer.

**Unofficial student prototype, not affiliated with Metropolia.**
It is a working demo not a finished service.

![Answer with sources](screenshots/answer.png)

## The problem

Practical study information is spread over OMA, Moodle, the IT wiki and the Student's Guide.
Students do not know where to look. Staff cannot see which questions the guides leave unanswered.

## What it does

- **Student page `/`**: a chat. Each answer shows the guide page it came from, a link to Student
  Services, and 👍/👎 buttons. If the guides do not cover the question, the app says so.
- **Staff page `/gaps`**: topics ranked by how badly the guides served students.

## How it works

- `knowledge/` has 11 short text files. Each one summarises one public Metropolia page in my own
  words and names its source URL.
- For every question, all the guides are sent to the model together with the question.
- The model runs locally in [Ollama](https://ollama.com), a free program for running AI models
  on your own machine.
- The model must reply in JSON (a simple structured format): the answer, the source URLs, whether
  the guides answered it, and a short topic label.
- The app checks every source URL against the guide files. Unknown links are dropped, and an
  answer without a real source counts as not answered.

## Privacy

- The question text is never stored. The database holds only a random visit id, a topic label,
  a signal (for example "not answered") and a time.
- No cookies and no login. Each page load gets a random id that lives only in the browser tab.
- The model is local, so questions are not sent to any outside service.

The staff ranking uses four signals: not answered, asked again, clicked contact, and 👎. More
different visits with these signals means higher priority. A topic is shown only after
`MIN_STUDENTS` different visits (default 3). The details are in `GAPS_SQL` in `app.py`.

## How to run

### Linux: one command

```
./run.sh
```

When the terminal shows `Running on http://127.0.0.1:5000`, type that address into your web
browser. Leave the terminal open while you use the app, and press Ctrl+C in it to stop.

The first run downloads about 5 GB (Ollama and the model), so it takes a few minutes. Everything
goes inside this folder: no sudo, nothing installed on the system. Delete the folder and it is
all gone. It needs `python3`, `curl` and `zstd`.

### Windows or macOS: by hand

1. Install Ollama from https://ollama.com/download.
2. In a terminal, in this folder:

```
ollama pull gemma3:4b
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python app.py
```

Then go to http://127.0.0.1:5000 in your web browser, as above.

On Windows the last two lines are `venv\Scripts\pip ...` and `venv\Scripts\python app.py`.
I have only tested on Linux.

### Options

Put these before the command, for example `MIN_STUDENTS=1 ./run.sh`.

| Setting | Default | What it does |
| --- | --- | --- |
| `MIN_STUDENTS` | `3` | Visits needed before a topic shows on the staff page |
| `LLM_MODEL` | `gemma3:4b` | Which model answers. `llama3.2:3b` is smaller but invented answers in my test |

## Screenshots

A question the guides do not cover:

![Not in the guides](screenshots/not-in-guides.png)

The staff page, taken with `MIN_STUDENTS=1` because all the data is from my own 16 test questions
in the browser. The top topic is inflated: an earlier version of the prompt filed unrelated
questions under the Moodle label.

![Gaps page](screenshots/gaps.png)

## Limitations

- **The model matters.** `llama3.2:3b` invented answers (a campus gym, a lunch price). `gemma3:4b`
  with a stricter prompt said "not in the guides" for the gym question every time, so it is the
  default. It is still not fully stable: the lunch question was refused in one run and answered
  loosely in another.
- **Slow.** 20-70 seconds per answer on my machine, where the model runs mostly on the CPU.
- **Small test.** About 20 questions on one computer. No accuracy measurement.
- **Topic labels come from the model**, so two different questions can get the same label.

