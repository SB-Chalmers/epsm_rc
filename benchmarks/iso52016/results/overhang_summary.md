# Overhang response against EnergyPlus

54 conditioned cases: 3 Swedish climates, 3 archetypes, 2 forms, overhang depth 0, 0.5, 1 m. Changes are relative to the same building without an overhang, in kWh/m².

| Depth | Quantity | E+ change, median | RC change, median | Same sign | RC / E+ change |
|---|---|---|---|---|---|
| 0.5 m | heating | +3.87 | +4.79 | 18/18 | 1.25 |
| 0.5 m | cooling | -1.57 | -1.36 | 15/16 | 0.88 |
| 1 m | heating | +7.07 | +8.74 | 18/18 | 1.22 |
| 1 m | cooling | -2.06 | -1.77 | 15/16 | 0.91 |

Same sign and the ratio count cases where EnergyPlus changes by more than 0.1 kWh/m².
These are model-to-model comparisons, not validation.
