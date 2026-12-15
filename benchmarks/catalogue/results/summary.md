# Catalogue cohort benchmark

RC heating over EnergyPlus 24.2 (Kiva) heating, Gothenburg 2023 weather.
`total` is summed RC over summed EnergyPlus; `median` is the median case ratio.

| Cohort | State | Cases | RC default total | Median | Within ±20 % | Multiplier total |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| single_family_2006_2021 | all | 48 | 1.10 | 1.10 | 48 | 0.87 |
| single_family_2006_2021 | existing | 16 | 1.09 | 1.10 | 16 | 0.88 |
| single_family_2006_2021 | standard | 16 | 1.07 | 1.08 | 16 | 0.89 |
| single_family_2006_2021 | advanced | 16 | 1.15 | 1.14 | 16 | 0.84 |
| multi_family_1986_1995 | all | 96 | 1.02 | 1.02 | 96 | 0.97 |
| multi_family_1986_1995 | existing | 32 | 1.02 | 1.02 | 32 | 0.99 |
| multi_family_1986_1995 | standard | 32 | 0.99 | 0.99 | 32 | 0.94 |
| multi_family_1986_1995 | advanced | 32 | 1.16 | 1.16 | 32 | 1.01 |

Cases not complete: 0. Cases where the default fell back to the multiplier: 0.
