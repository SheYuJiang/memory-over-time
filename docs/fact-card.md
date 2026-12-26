# tools/fact_card.py: a "what is true now" note that expires by itself

## The pain

A hand-written note "Anna is in Porto" is right for a week. Then she leaves, nobody edits the note, and the agent repeats it for months with full confidence.

## The command

```bash
python3 tools/fact_card.py --root facts --subject Anna --attribute residence --out anna.md          # print
python3 tools/fact_card.py --root facts --subject Anna --attribute residence --out anna.md --apply  # write
```

Run it once a day.

## Real output

```
$ python3 tools/fact_card.py --root facts --subject Anna --attribute residence --out anna.md
---
subject: "Anna"
attribute: "residence"
value: "Porto"
valid_from: 2026-12-26
valid_to: 2026-12-27
valid_to_kind: rolling
fact_id: "33ea27ac066a"
source: "talk.txt"
generated_by: fact_card.py
---

Now: Anna, residence = Porto.
Do not edit: add a fact to the log instead.
<!-- digest 9dd24f2f20c6a73e -->
```

## How it works

The value comes from the fact log (`code/fact_history.py`). The note says until when to trust it:

| `valid_to_kind` | When | `valid_to` |
|---|---|---|
| `known` | the fact has a known end | that day |
| `rolling` | no known end, confirmed within `--stale-days` | tomorrow |
| `stale` | no news for `--stale-days` (14) | the day it became stale |

`rolling` is the point of the tool. If the daily job stops, the note expires within a day instead of lying quietly. A reader only has to compare `valid_to` with today.

If the same value was recorded several times in a row, `valid_from` is the first time and the freshness is counted from the last one.

## Limits

- It knows the log, not the world.
- The reader must look at `valid_to`. An agent that ignores the header will still trust a stale note, therefore the text itself also says `Last known, NOT confirmed since`.
- For an attribute with several values at once only the latest one is shown.
- One backup copy, `NOTE.md.bak`.

## How to undo

Copy `anna.md.bak` over `anna.md`. A note that was written or edited by hand is never overwritten: the tool refuses with exit code 1.
