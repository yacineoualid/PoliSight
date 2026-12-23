"""The assistant that installs the local language model (docs/SPEC_PHASE3.md, sections 5.2 and 5.3).

This package is the only one that downloads, and only after the person said yes. Nothing of the application
imports it: `polisight setup` is a program of its own, and a test checks it.
"""
