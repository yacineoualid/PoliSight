"""Local language-model layer (docs/SPEC.md, section 9).

The model receives evidence packs of released aggregate findings, never unit rows. Its
output is checked by guardrails and stays a draft until a reviewer accepts it. The whole
layer is optional: reports are produced without it.
"""
