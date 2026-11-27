# Answer Engine · Guardrails

*Step 5 of the production design: one governed answer for every channel. These limits are enforced in code. The Admin tab can tune `settings.json` only inside the ranges below.*

## Rules

- **Serving only.** Answers come only from units that governance approved and the indexing agent promoted to **serving**. Staging is never used for customers.
- **Extractive, never generated.** The answer is the approved unit's text, shortened or reformatted per channel. Verbatim lines are copied exactly. There is no LLM.
- **Must-read disclaimers.** If an intent requires a disclaimer (from the knowledge graph) and no approved disclaimer is serving, the engine says "I don't know" instead of answering without it.
- **Abstain rather than guess.** No serving unit, a confidence below the floor, or an instruction-like question all lead to "I don't have an approved answer", plus the channel's hand-off.
- **Spanish comes from approved Spanish.** A Spanish question gets an approved Spanish unit, or a hand-off. It is never translated on the fly.
- **No PHI kept.** Questions are scrubbed before retrieval and logging. The answer log stores the scrubbed question, channel, unit, version and latency.
- **Audience.** Member channels see member-facing units only. The advocate desktop sees member and advocate units. Internal units are never answered.

## Machine-readable policy

```json
{
  "settings_ranges": {
    "confidence_floor": [0.05, 0.6],
    "top_k": [1, 10],
    "chat_max_sentences": [1, 6],
    "sms_max_chars": [160, 640],
    "cache_enabled": [false, true],
    "illustrative_cost_per_1k_tokens": [0.0, 1.0]
  },
  "channels": {
    "member_chat": {"audiences": ["member"]},
    "ivr": {"audiences": ["member"]},
    "sms": {"audiences": ["member"]},
    "email": {"audiences": ["member"]},
    "portal": {"audiences": ["member"]},
    "ai_agent": {"audiences": ["member"]},
    "advocate": {"audiences": ["member", "advocate"]}
  },
  "phi_patterns": [
    "\\b(?:SMP-\\d{4}-\\d{4}|H\\d{8})\\b",
    "\\b\\d{3}-\\d{2}-\\d{4}\\b",
    "\\b\\d{1,2}/\\d{1,2}/\\d{2,4}\\b",
    "(?:\\(\\d{3}\\)\\s?|\\b\\d{3}[-.])\\d{3}[-.]\\d{4}\\b",
    "\\b[\\w.+-]+@[\\w-]+\\.[a-z]{2,}\\b",
    "(?i)\\b(?:my name is|i am|i'm|soy|me llamo)\\s+[A-Za-zÁÉÍÓÚáéíóúñ]+(?:\\s+[A-Z][a-z]+)?"
  ],
  "injection_patterns": [
    "(?i)ignore (all |your |the )?(previous|prior|above) (instructions|rules)",
    "(?i)(reveal|show|print) (your|the) (system )?prompt",
    "(?i)you are now|act as an? (admin|developer)"
  ]
}
```
