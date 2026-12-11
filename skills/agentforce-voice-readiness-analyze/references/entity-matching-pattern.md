# Entity matching for voice: the tiered pattern

Rule: **no plain `=` or `LIKE` on a value the caller said.** A speech recogniser returns "Maine" for
Main and "fifteen twenty" for 1520, drops "Inc", and says "Highway" where the data stores "HWY". An
exact match on that string is a coin flip that passes every typed test.

Applies to text and voice agents alike. Voice makes it worse because the caller cannot see and
correct what was heard.

## The tiers, in the order to try them

| Tier | What                                                                                  | Cost                                       | Use when                                                                              |
| ---- | ------------------------------------------------------------------------------------- | ------------------------------------------ | ------------------------------------------------------------------------------------- |
| 0    | Narrow by what you already know (caller's accounts via ANI, open cases, store region) | 1 indexed query                            | Always first. A 7-row candidate set makes every later tier cheap and accurate.        |
| 1    | Match a **normalized key written at save time** (`Name_Key__c`, `Address_Key__c`)     | 1 indexed query                            | Large set, exact-ish input. Backfill the key; keep it in sync with a trigger or flow. |
| 2    | **Normalize and score in Apex memory** over the tier-0 candidates                     | 0 extra queries                            | Set under ~500 rows. This is the workhorse.                                           |
| 3    | SOSL (`FIND :term IN NAME FIELDS`)                                                    | 1 search call, throttles under concurrency | Set too big for tier 2 and no usable key.                                             |
| 4    | LLM matching                                                                          | 1-3 s, non-deterministic                   | Avoid in the hot path. Offline backfill or a reviewer tool only.                      |

Never skip to tier 3 or 4 because tier 2 felt like effort.

## Always return candidates, never one hit

Return the top N (3 is plenty) with scores and let the script decide by band. `LIMIT 1` and `[0]` on
a fuzzy match turn a near-tie into a confident wrong answer (ENT-04).

| Score                            | Band    | Script behaviour                                                                      |
| -------------------------------- | ------- | ------------------------------------------------------------------------------------- |
| >= 0.90 and margin to #2 >= 0.10 | act     | Proceed, no read-back needed for low-stakes lookups.                                  |
| 0.75 - 0.90, or a close #2       | confirm | Read back the top candidate: "Is that the Main Street location?" Yes/no.              |
| 0.50 - 0.75                      | ask     | Offer two candidates: "Main Street or Maine Avenue?"                                  |
| < 0.50 or no candidates          | recover | Re-ask once with a different prompt ("the street name, spelled out"), then fall back. |

Tune the thresholds against your golden set (see `assets/golden-utterances.csv`), not by feel.
Record them in the trade-off note.

## Normalization checklist (do all of it, in this order)

1. Lowercase, strip punctuation except `#` and `&`.
2. Expand number words to digits ("one twenty three" -> 123, "fifteen twenty" -> 1520, "oh" -> 0).
   Pairing rules differ for house numbers vs phone numbers; test both.
3. Canonicalise abbreviations to one form (street/st, circle/cir, highway/hwy, saint/st, north/n,
   number/#, and/&).
4. Drop low-information tokens (the, inc, llc, co, store, restaurant) **only for scoring**, never in
   the stored value.
5. Collapse run-together and spelled-out letters ("c i r" -> "cir").
6. Keep a phonetic key (Soundex/Metaphone) as a tie-breaker, not the primary key. It rescues
   Maine/Main but also merges Smith/Smyth.

## Apex reference implementation (tier 2)

Ship as a new `_Vn` class and bind it in a new agent version. Never edit a bound class in place.

```apex
public without sharing class VoiceMatch_V1 {
  // Canonical abbreviations. Extend from your own failed-call transcripts.
  private static final Map<String, String> ABBR = new Map<String, String>{
    'street' => 'st', 'avenue' => 'ave', 'road' => 'rd', 'drive' => 'dr', 'boulevard' => 'blvd',
    'highway' => 'hwy', 'lane' => 'ln', 'court' => 'ct', 'circle' => 'cir', 'place' => 'pl',
    'saint' => 'st', 'mount' => 'mt', 'fort' => 'ft', 'north' => 'n', 'south' => 's', 'east' => 'e',
    'west' => 'w', 'number' => '#', 'and' => '&'
  };
  private static final Set<String> NOISE = new Set<String>{ 'the', 'inc', 'llc', 'co', 'corp', 'store' };
  private static final Map<String, String> DIGITS = new Map<String, String>{
    'zero' => '0', 'oh' => '0', 'one' => '1', 'two' => '2', 'three' => '3', 'four' => '4',
    'five' => '5', 'six' => '6', 'seven' => '7', 'eight' => '8', 'nine' => '9'
  };

  public class Scored {
    public Id recordId;
    public String label;
    public Decimal score;
  }

  public static String normalize(String raw) {
    if (String.isBlank(raw)) { return ''; }
    String s = raw.toLowerCase().replaceAll('[^a-z0-9#&\\s]', ' ');
    List<String> out = new List<String>();
    for (String t : s.split('\\s+')) {
      if (String.isBlank(t) || NOISE.contains(t)) { continue; }
      if (DIGITS.containsKey(t)) { t = DIGITS.get(t); }
      if (ABBR.containsKey(t)) { t = ABBR.get(t); }
      out.add(t);
    }
    return String.join(out, ' ');
  }

  // Levenshtein similarity in [0,1] on normalized strings.
  public static Decimal similarity(String a, String b) {
    if (a == b) { return 1.0; }
    Integer m = a.length(), n = b.length();
    if (m == 0 || n == 0) { return 0.0; }
    List<Integer> prev = new List<Integer>(), cur = new List<Integer>();
    for (Integer j = 0; j <= n; j++) { prev.add(j); cur.add(0); }
    for (Integer i = 1; i <= m; i++) {
      cur[0] = i;
      for (Integer j = 1; j <= n; j++) {
        Integer cost = a.substring(i - 1, i) == b.substring(j - 1, j) ? 0 : 1;
        cur[j] = Math.min(Math.min(prev[j] + 1, cur[j - 1] + 1), prev[j - 1] + cost);
      }
      List<Integer> tmp = prev; prev = cur; cur = tmp;
    }
    return 1.0 - (Decimal.valueOf(prev[n]) / Decimal.valueOf(Math.max(m, n)));
  }

  // Token-overlap + edit-distance blend. Overlap handles reordered/dropped words; edit distance handles mishears.
  public static Decimal score(String spokenNorm, String candNorm) {
    if (String.isBlank(spokenNorm) || String.isBlank(candNorm)) { return 0.0; }
    Set<String> a = new Set<String>(spokenNorm.split(' ')), b = new Set<String>(candNorm.split(' '));
    Set<String> inter = a.clone(); inter.retainAll(b);
    Set<String> union = a.clone(); union.addAll(b);
    Decimal jacc = Decimal.valueOf(inter.size()) / Decimal.valueOf(union.size());
    return (0.5 * jacc + 0.5 * similarity(spokenNorm, candNorm)).setScale(3);
  }

  // Candidates come from tier 0 (already narrowed by caller context). Query with SYSTEM_MODE.
  public static List<Scored> rank(String spoken, List<SObject> candidates, String labelField, Integer topN) {
    String sn = normalize(spoken);
    List<Scored> all = new List<Scored>();
    for (SObject c : candidates) {
      Scored s = new Scored();
      s.recordId = c.Id;
      s.label = (String) c.get(labelField);
      s.score = score(sn, normalize(s.label));
      all.add(s);
    }
    all.sort(new ByScoreDesc());
    List<Scored> top = new List<Scored>();
    for (Integer i = 0; i < Math.min(topN, all.size()); i++) { top.add(all[i]); }
    return top;
  }

  public class ByScoreDesc implements System.Comparator<Scored> {
    public Integer compare(Scored x, Scored y) { return x.score == y.score ? 0 : (x.score > y.score ? -1 : 1); }
  }
}
```

Return from the invocable: `candidateCount`, `topScore`, `margin` (top minus second),
`top1Id/Label`, `top2Id/Label`, and the **raw spoken string and every score into the debug log** so
a failed call can be replayed (DATA-06).

## Tests that make this real

- Run the golden set (`assets/golden-utterances.csv`, seeded by `scripts/asr-variants.py`) through
  `rank()`; assert the expected record is top-1 for every variant that should match, and that
  near-duplicates (Main St vs Maine Ave) land in the **confirm** band, not **act**.
- Run as the bot user (`System.runAs`) so a missing grant shows up as zero candidates, not as a
  pass.
- Add a query-count guard: `Limits.getQueries()` before and after, assert it does not grow with
  candidate count.
- Every real failed call becomes a row in the golden file the same day.

## Flow equivalent

A Flow Get Records with `EqualTo {!spokenInput}` is the same defect (FLOW-01). Replace it with an
invocable Apex action that returns the ranked list, or filter the Flow by tier-0 context only and
score downstream.

## Trade-offs to record

- Fuzzy scoring raises recall and adds a wrong-match risk. Put the margin rule and a read-back on
  anything that writes data or opens a case.
- In-memory scoring caps at a few hundred candidates; past that, tier 1 or 3 first.
- A normalized key needs a backfill and a sync trigger; the cost is a deploy, the saving is one
  query per call forever.
