# Training questions and answers

`wiki/train.jsonl` and `wiki/validation.jsonl` replace the 4,406 pairs in `instructions/` for training. Counts per type and topic are in `wiki/report.json`. The old files are unchanged.

Rebuild and check:

```
python3 scripts/build_training_data.py
python3 scripts/check_training_data.py
```

## Why the old pairs failed review

`scripts/validate_and_qa.py` made each question from the first 60 characters of its own answer, and another 967 questions only asked where a text came from. Articles were also given topics by search match, so films and Indian places ended up under Bangladesh topics.

`AUDIT.md` says no held-out article is in the training files. That is wrong: 121 of the 174 held-out articles are in `instructions/train.jsonl`. None are in the files here.

## How the new rows are made

- Answers are whole sentences from Bengali Wikipedia, lightly cleaned. No model wrote any fact. In some answers "এটি" is replaced by the article's name, and yes/no answers start with a short added phrase.
- `reserved_groups.json` lists the articles kept for testing. Those, and articles that share over 20% of their wording with one, are left out. Training and validation never share an article.
- `article_topics.json` holds the corrected topic of each article. `null` means off topic and unused.
- `rejected.json` lists sentences removed after reading.
- Statements about who holds an office now, rates without a year, and medical treatment sections are left out.

## Licence

Text comes from Bengali Wikipedia under CC BY-SA 4.0 (edits before June 2023 were made under 3.0). Keep the attribution and source link of each row, and share adapted data under the same licence.

Law text is not included. Bangladeshi Acts are government works under the Copyright Act 2023, and no open licence was found. `scripts/build_law_data.py` can build law rows locally; Git ignores its output.

## Known limits

- `review.json` records the review. It was done by Claude, not a person: 11 of 100 random rows missed, then 9 of 70 after fixes. Those patterns were fixed too, but no new sample was read afterwards.
- Facts match Wikipedia, but were not checked against a second source.
- Topic T43 (climate and disasters) has no rows. T22, T26 and T47 have fewer than 10.
- Census figures are often from 2011.
