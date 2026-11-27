# Answer Engine

Step 5 of the production design: one governed answer, the same on every channel. Standard-library Python 3.9+, with no LLM, no packages and no internet. The rules are in [guardrails.md](guardrails.md) and are enforced in code.

```bash
python3 ../run_prototype.py --ask "Is mail order shipping free?" --channel sms
```

```bash
python3 answer_engine.py evaluate
```

The web UI ([../UI](../UI/README.md)) uses this engine for every customer channel, for the advocate desktop and for the Admin dashboard.

<!-- contents -->
**Contents**

- [How an answer is made](#how-an-answer-is-made)
- [Settings (Admin › Performance)](#settings-admin--performance)
- [Evaluation (Admin › Dashboard)](#evaluation-admin--dashboard)
- [Files](#files)

<!-- /contents -->

## How an answer is made

1. **Scrub the question.** Member IDs, SSNs, dates, phone numbers, emails and "my name is …" are masked before anything else, including the log.
2. **Guard.** Instruction-like questions ("ignore previous instructions …") are refused.
3. **Retrieve** approved units only, filtered by the channel's audience: units **serving** now, plus units every gate approved that are **scheduled** to take effect on a later date (for example the 2027 plan year). A scheduled answer always says when it takes effect ("Starting January 1, 2027: …"). Retrieval is hybrid search (vector plus keyword, merged by reciprocal rank fusion).
4. **Match the intent.** The question is also matched to the shared taxonomy (`Agents/Classify and tag Agent/taxonomy.json`): its example questions and keywords. When the match is confirmed (the question uses the intent's own words, or is nearly one of its examples), the engine answers from the best approved unit for that intent, preferring an article or task over a must-read script. A look-alike sentence alone is not enough, so "Does my plan cover acupuncture?" doesn't borrow the vision answer.
5. **Abstain rather than guess.** The engine says "I don't know" and hands off if any of these is true:
   - there is no candidate;
   - the top score is below the **confidence floor**;
   - the top unit is not actually about the question;
   - a Spanish question has no approved Spanish unit.

   An "I don't know" still helps: it lists up to three close approved topics (suggestions, never presented as the answer), and the web UI puts the scrubbed question in the advocate's hand-off queue.
6. **Must-read disclaimers.** These come from the knowledge graph. If one isn't approved and serving yet, the engine abstains.
7. **Render per channel.** The text is the same approved unit, reshaped for each channel:

   | Channel | Rendering |
   |---|---|
   | Chat | A few sentences (tables read as "Gold (HMO): FL $75, TX $75") |
   | IVR | SSML |
   | SMS | Within the character limit (a "Starting …" date counts too) |
   | Email | With a subject |
   | Portal | The full text |
   | AI agent | A JSON contract |
   | Advocate | Verbatim lines to read exactly |

   Verbatim lines are always copied exactly.
8. **Log and cache.** Every answer or abstention goes to the answer log with the scrubbed question, unit, version and latency. Cached answers are reused only while that exact unit version is still serving.
9. **Feedback.** "Wrong", "out of date" and "something missing" open a task in the knowledge reviewer's queue.

## Settings (Admin › Performance)

`settings.json` can be changed only inside the ranges in `guardrails.md`. The UI enforces this, and only admin or knowledge-ops users can change it.

| Setting | Default | Meaning |
|---|---|---|
| `confidence_floor` | 0.25 | Below this, hand off instead of answering. |
| `top_k` | 3 | Alternatives returned alongside the answer. |
| `chat_max_sentences` | 3 | Length of chat and IVR answers. |
| `sms_max_chars` | 320 | SMS length, disclaimers included. |
| `cache_enabled` | true | The answer cache. |
| `illustrative_cost_per_1k_tokens` | 0.003 | Used only for the cost estimate. The prototype makes no model calls. |

**Why the floor is 0.25.** On the 21-question golden set, scored against every indexed unit:

| Floor | Right | Wrong | Hand-off |
|---|---|---|---|
| 0.10 | 18 | 2 | 1 |
| 0.25 | 17 | 0 | 4 |
| 0.40 | 15 | 0 | 6 |

Before intent matching, the same floor got 9 right and 2 wrong. Treat these as optimistic: the golden questions are close to the taxonomy's example questions, so real member wording will score lower. For a health plan, a hand-off is safer than a wrong answer. The Performance tab shows this table live, so you can see the effect before you change the floor.

## Evaluation (Admin › Dashboard)

`evaluate()` writes `workspace/evaluation.json`:

| Metric | Meaning |
|---|---|
| Golden-set accuracy | Correct answers among golden questions whose topic is served to members. Abstentions that policy requires don't count against it. |
| Policy abstentions | Questions held back because a required disclaimer isn't approved yet. |
| Answered the wrong topic | Answered, but from a different topic. The target is 0. |
| Correct abstention | Unanswerable questions (weather, injection, claim approval …) that got a hand-off. |
| Cross-channel consistency | Each question gets the same unit and version on every channel. |

## Files

| File | What it is |
|---|---|
| `answer_engine.py` | The engine (`AnswerEngine`) and its command line (`ask`, `evaluate`). |
| `guardrails.md` | The rules and the machine-readable policy: setting ranges, channel audiences, PHI and injection patterns. |
| `settings.json` | The current settings. |
| `workspace/` | Generated: the latest evaluation. |
| `tests/` | 13 tests. They run the real pipeline in a temporary copy of the prototype, approve through the real governance agent, then check every rule above. `sandbox.py` is shared with the UI tests. |

---

*Prepared by Vivek Polisetty.*
