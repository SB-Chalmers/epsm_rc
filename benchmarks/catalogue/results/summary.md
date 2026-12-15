# Catalogue cohort benchmark

RC heating over EnergyPlus 24.2 (Kiva) heating, Gothenburg 2023 weather.
`total` is summed RC over summed EnergyPlus; `median` is the median case ratio.

| Cohort | State | Cases | RC default total | Median | Within ±20 % | Multiplier total |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| single_family_2006_2021 | all | 48 | 0.98 | 0.98 | 48 | 0.84 |
| single_family_2006_2021 | existing | 16 | 0.99 | 0.98 | 16 | 0.85 |
| single_family_2006_2021 | standard | 16 | 0.99 | 0.99 | 16 | 0.87 |
| single_family_2006_2021 | advanced | 16 | 0.97 | 0.97 | 16 | 0.77 |
| multi_family_1986_1995 | all | 96 | 0.97 | 0.96 | 96 | 0.96 |
| multi_family_1986_1995 | existing | 32 | 1.00 | 1.00 | 32 | 0.99 |
| multi_family_1986_1995 | standard | 32 | 0.96 | 0.96 | 32 | 0.94 |
| multi_family_1986_1995 | advanced | 32 | 0.87 | 0.87 | 32 | 0.82 |

Cases not complete: 0. Cases where the default fell back to the multiplier: 0.
