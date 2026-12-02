# Labelled roles

`roles.json` holds 78 real job postings collected on 2026-11-23 from the boards jobwatch reads, each with the
full posting text as it was fetched and a label answering one question: **can someone living in Czechia take
this role remotely?** (`yes`, `no` or `unclear`, with a confidence, the sentence the answer rests on and a note).

The labels were written on 2026-11-23 by a second Claude model, separate from the one jobwatch uses, and every
case where it disagreed with jobwatch was checked by hand. A role that is not remote at all is labelled `no`.
12 roles are labelled `yes`.

`run_eval.py` scores jobwatch against these labels. The question it asks is the one the report exists for: how
many of the open roles reach the top group (`europe-remote`), and how many closed ones get there too. A role
labelled `unclear` is counted separately and is neither a hit nor a miss.

## Running it

```bash
python eval/run_eval.py rules             # the rules alone; offline, free, about a second
python eval/run_eval.py model --runs 2    # rules plus the model reading; needs ANTHROPIC_API_KEY
```

Both print one line per group with its open, closed and unclear counts, then the top-group score. Model mode
prints that table for each reading, with the number of roles the model could not read, and then how many roles
landed in the same group in every reading, listing the ones that moved. Each reading is saved to
`eval/results/<UTC time>-<n>.json` (not committed).

Model mode sends each role the rules would pass to the model (most of the 78) to `claude-haiku-5-5` once per
reading: about 3 US cents per reading. Without a key, or without the `anthropic` package, it exits with status 2
and writes nothing. The test suite never calls the model.

`tests/test_eval.py` pins the rules' score, so a change to the rules that loses an open role, or lets a closed one
into the top group, fails the suite.

## Measured on 2026-11-23

| | open roles in the top group | top group size | closed in top group | unclear in top group | same group in both readings |
|---|---|---|---|---|---|
| Rules alone | 8 of 12 | 9 | 0 | 1 | — |
| Rules alone, 2026-12-02 (hiring outside the US as a contractor counts) | 9 of 12 | 11 | 0 | 2 | — |
| Rules plus model, reading 1 | 12 of 12 | 16 | 1 | 3 | 72 of 78 |
| Rules plus model, reading 2 | 12 of 12 | 18 | 2 | 4 | |

The model rows were measured with the production prompt and schema through the Claude Code command line, before
this script existed; the first run through the API is still to be recorded here.

## The rule for changes

A change to `READ_PROMPT`, `READ_SCHEMA` or the place tables in `jobwatch.py` (the country, city and region
patterns) is not merged without a model-mode run of two readings, with its numbers in the commit message.
Do not edit the labels to make a change pass; if a label looks wrong, say so in the commit and leave it.
