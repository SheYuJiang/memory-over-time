# tools/fact_extract.py: dated facts from a talk

## The pain

"Last week I moved to Porto", said on a call, does not reach memory by itself. If somebody writes it down, the date is lost, and a year later nobody knows since when it was true. If a model writes it, "I used to live in Bergen" easily becomes "lives in Bergen".

## The command

```bash
FACT_EXTRACT_ASK="claude -p" python3 tools/fact_extract.py talk.txt --date 2026-03-10 --root facts          # plan
FACT_EXTRACT_ASK="claude -p" python3 tools/fact_extract.py talk.txt --date 2026-03-10 --root facts --apply  # write
```

`FACT_EXTRACT_ASK` is any command that reads a prompt on stdin and prints the answer. `--root` is the folder of the fact log from `code/fact_history.py`. `--answer FILE` takes a saved answer instead of calling a model.

## Real output

The talk and the model answer are invented and lie in `examples/`. The last item of the answer is a fact that nobody said.

```
$ python3 tools/fact_extract.py examples/talk.txt --date 2026-03-10 --root facts --answer examples/answer.json --apply
ADD     Anna.residence = Porto  [2026-03-03 .. now]  new
REVIEW  Anna.residence = Bergen  [? .. now]  sounds like an ended state without an end date
ADD     Ben.role = head baker  [2026-03-10 .. now]  new
REVIEW  Anna.plan = open a second shop in spring  [2026-03-10 .. now]  confidence: medium
REFUSED Ben.employer = Harbour Bakery  [? .. now]  the quote is not in the talk
written: 2
```

A second run prints `NOOP ... already known` for both facts and writes nothing.

## How it works

1. The model gets the talk with its date and a closed list of fields.
2. The code checks each answer: the quote must be in the talk word for word, the dates must be real dates, an ended state must have a start and an end.
3. The fact is compared with what the log says about that day: `ADD` new, `UPDATE` another value was true, `NOOP` the same value, `REVIEW` a person should look, `REFUSED` unusable.
4. Only `ADD` and `UPDATE` are written, and only with `--apply`. The log is append-only: the old value is not deleted, it gets an end date when the log is read.

## Limits

- A name is the identity. Two people called Anna become one.
- The quote check proves that the words were said, and that the value is among them. It does not prove that the fact follows. A value in other words goes to `REVIEW`.
- "I" and "we" count only for the person whose name stands at the start of the line (`Anna: ...`). A talk without names gives `REVIEW` for every such sentence.
- `REVIEW` lines are printed, not stored. Read them when they appear.
- A repeated fact is not written, so the log does not learn that it was confirmed again (this makes `fact_card.py` call it stale sooner than needed).
- How often a real model extracts facts correctly was not measured here.
- Past-tense words are checked in English and Russian only.

## How to undo

`python code/fact_history.py --root facts retract ID --reason "wrong"`. The previous value becomes current again.
