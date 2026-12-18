# Study pack: start-up label scheme (Algeria)

The case of the thesis. Four administrative sources:

| Id | Source | Read as |
|---|---|---|
| `b1` (+ renewals, scale-ups, exemptions) | Consolidated registry of labelled entities, four sheets | population, one row per labelled firm |
| `b2` | Statistical base of the ministry's platform | enrichment by label number |
| `b3` | Participations of the public start-up fund | enrichment by normalised name |
| `b4` | Financial base (tax declarations), two-level header | enrichment by normalised name, read by position |

Files of the pack:

- `pack.yaml`: sources, cleaning, linkage, variables, spaces, dictionary, replication switches.
- `mappings/sector_families.yaml`: 32 official sectors to 9 families.
- `mappings/regions.yaml`: provinces to regions.
- `reference_lists/stage.yaml`, `reference_lists/legal_form.yaml`: closed lists with ordinal codes.

The real data are restricted and are never in this repository. A synthetic
dataset with the same structure comes from:

```bash
polisight synth --pack dz_startup_label --out <directory>
```

Replication of the published values on the real data, by the author only:

```bash
polisight replicate --pack packs/dz_startup_label --data <directory outside the repository>
```
