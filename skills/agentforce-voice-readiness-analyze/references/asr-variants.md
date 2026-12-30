# asr-variants.py

Generate ASR-style variants of a spoken entity so a golden-utterance set holds more than the clean
string. Deterministic (no randomness), so the output can be committed and diffed.

## Usage

```bash
python3 -I "scripts/asr-variants.py" "123 Main Street" "Acme Mart #4521" [--csv] [--max N]
python3 -I "scripts/asr-variants.py" --file entities.txt --csv > golden.csv
```

## Flags

| Flag       | Meaning                                         |
| ---------- | ----------------------------------------------- |
| `--csv`    | CSV output with columns `expected,variant,kind` |
| `--max N`  | Cap the variants per entity                     |
| `--file F` | Read one entity per line from F                 |

## Variant kinds

Abbreviation swaps, number words, homophones, dropped filler words, run-together letters,
spelled-out letters and disfluencies. The script does not know your domain: add the mishears your
real failed calls produce (for example "HWY" for Highway, "Maine" for Main) to
`assets/golden-utterances.csv`, with the call or ticket id in the notes column.

## Using the output

Feed each variant to the lookup and assert the expected record is top-1. Near-duplicates (Main St vs
Maine Ave) must land in the `confirm` band, not `act`. The pattern and thresholds are in
`references/entity-matching-pattern.md`.
