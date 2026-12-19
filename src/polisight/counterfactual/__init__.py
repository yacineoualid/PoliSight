"""Counterfactual-readiness module (thesis §7.4.4): materials of a later impact evaluation.

Separate from the analysis. It reads a finished run, writes to `<run>/counterfactual/` only,
and none of its outputs is a finding, enters the exports or reaches a language model.
"""

from polisight.counterfactual.design import DIRECTORY, CounterfactualError, assess, write_design

__all__ = ["DIRECTORY", "CounterfactualError", "assess", "write_design"]
