# Example plug-in: a randomisation test

A method that PoliSight does not ship, added without touching it. `docs/PLUGINS.md` explains
how it is made and what PoliSight guarantees about it.

From the root of the repository:

```bash
pip install --no-deps ./examples/plugin_method
```

```bash
polisight methods list --pack packs/reminder_letter_trial
```

`permutation.trial` is now in the list, with the distribution that provides it. The advisor
lists it as well, and it runs from a plan like any other method:

```yaml
entries:
  - question: EQ1
    method: permutation.trial
    dataset: study
    primary_outcome: IND1
    parameters: {draws: 5000}
```

To remove it:

```bash
pip uninstall polisight-permutation
```
