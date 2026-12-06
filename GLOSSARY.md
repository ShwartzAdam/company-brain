# Glossary

**Forced lookup**: a tool call the code makes itself (in `brain/graph/forced.py`) because a rule or the plan says the answer needs it, as opposed to a call the model chooses in the gather loop. Each one is a step that reads the turn so far and returns the lookups still missing.

**Fallback**: the name recorded in a turn's `fallbacks` list whenever code overrides or repairs the model (a forced rule firing, a forced lookup running, `tool_failed:<tool>`, `answer_reasked`). Tests and Langfuse traces read these names, so renaming one is a behaviour change.
