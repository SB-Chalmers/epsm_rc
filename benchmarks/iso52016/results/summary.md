# Cooling and heating vs EnergyPlus (38 cases)

Cooling is the EnergyPlus sensible coil energy, the boundary of both RC models.
Latent cooling, 11% of the E+ total, is excluded.

## Cooling

| Model | Total / E+ | Median case ratio | Cases within ±20 % | Mean abs error kWh/m² | Median peak ratio | Median hourly CV(RMSE) % | Median hourly r | Median hours ratio |
|---|---|---|---|---|---|---|---|---|
| 5R1C, constant SHGC | 3.75 | 3.77 | 0/38 | 5.24 | 1.45 | 920 | 0.75 | 1.70 |
| 5R1C, angular optics | 2.85 | 2.93 | 0/38 | 3.52 | 1.35 | 630 | 0.79 | 1.47 |
| 52016, constant SHGC | 3.65 | 3.71 | 0/38 | 5.06 | 1.44 | 780 | 0.77 | 1.68 |
| 52016, angular optics | 2.69 | 2.81 | 6/38 | 3.24 | 1.35 | 590 | 0.81 | 1.36 |
| 5R1C, constant SHGC, HR when beneficial | 2.02 | 2.06 | 0/38 | 1.94 | 1.42 | 617 | 0.90 | 1.02 |
| 5R1C, angular optics, HR when beneficial | 1.38 | 1.47 | 4/38 | 0.72 | 1.31 | 400 | 0.92 | 0.75 |
| 52016, constant SHGC, HR when beneficial | 1.90 | 1.81 | 0/38 | 1.72 | 1.40 | 506 | 0.94 | 0.97 |
| 52016 air control, constant SHGC, HR when beneficial | 1.54 | 1.48 | 1/38 | 1.02 | 1.16 | 286 | 0.97 | 1.02 |
| 52016, angular optics, HR when beneficial | 1.20 | 1.21 | 19/38 | 0.41 | 1.31 | 282 | 0.96 | 0.65 |

## Heating

| Model | Total / E+ | Median case ratio | Cases within ±20 % | Mean abs error kWh/m² | Median peak ratio | Median hourly CV(RMSE) % | Median hourly r | Median hours ratio |
|---|---|---|---|---|---|---|---|---|
| 5R1C, constant SHGC | 0.97 | 0.96 | 38/38 | 2.09 | 1.09 | 29 | 0.97 | 0.83 |
| 5R1C, angular optics | 1.00 | 0.99 | 38/38 | 1.49 | 1.10 | 26 | 0.97 | 0.86 |
| 52016, constant SHGC | 0.97 | 0.94 | 38/38 | 2.73 | 1.08 | 21 | 0.98 | 0.83 |
| 52016, angular optics | 1.01 | 0.98 | 38/38 | 2.28 | 1.09 | 20 | 0.99 | 0.85 |
| 5R1C, constant SHGC, HR when beneficial | 1.01 | 1.01 | 38/38 | 1.72 | 1.10 | 38 | 0.95 | 0.91 |
| 5R1C, angular optics, HR when beneficial | 1.04 | 1.05 | 38/38 | 2.27 | 1.10 | 37 | 0.96 | 0.94 |
| 52016, constant SHGC, HR when beneficial | 0.98 | 0.95 | 38/38 | 2.52 | 1.08 | 21 | 0.98 | 0.84 |
| 52016 air control, constant SHGC, HR when beneficial | 0.97 | 0.95 | 38/38 | 2.22 | 1.05 | 16 | 0.99 | 0.89 |
| 52016, angular optics, HR when beneficial | 1.01 | 0.99 | 38/38 | 2.07 | 1.09 | 19 | 0.99 | 0.87 |

## Cooling total / E+ by group

| Group | E+ kWh/m² | 5R1C, constant SHGC | 5R1C, angular optics | 52016, constant SHGC | 52016, angular optics | 5R1C, constant SHGC, HR when beneficial | 5R1C, angular optics, HR when beneficial | 52016, constant SHGC, HR when beneficial | 52016 air control, constant SHGC, HR when beneficial | 52016, angular optics, HR when beneficial |
|---|---|---|---|---|---|---|---|---|---|---|
| mf | 2.4 | 3.51 | 2.54 | 3.40 | 2.39 | 2.20 | 1.41 | 2.11 | 1.70 | 1.25 |
| office | 2.3 | 3.24 | 2.60 | 3.20 | 2.50 | 1.77 | 1.29 | 1.70 | 1.39 | 1.16 |
| school | 0.9 | 5.70 | 4.35 | 5.50 | 4.05 | 2.11 | 1.51 | 1.78 | 1.41 | 1.14 |
| advanced | 2.3 | 4.43 | 3.49 | 4.41 | 3.44 | 1.81 | 1.26 | 1.77 | 1.47 | 1.16 |
| existing | 1.9 | 3.38 | 2.48 | 3.23 | 2.26 | 2.19 | 1.48 | 2.03 | 1.62 | 1.26 |
| standard | 1.6 | 3.29 | 2.43 | 3.15 | 2.23 | 2.07 | 1.40 | 1.89 | 1.52 | 1.17 |

## Per case cooling (kWh/m²)

| Case | E+ | 5R1C, constant SHGC | 5R1C, angular optics | 52016, constant SHGC | 52016, angular optics | 5R1C, constant SHGC, HR when beneficial | 5R1C, angular optics, HR when beneficial | 52016, constant SHGC, HR when beneficial | 52016 air control, constant SHGC, HR when beneficial | 52016, angular optics, HR when beneficial |
|---|---|---|---|---|---|---|---|---|---|---|
| mf_se02-advanced-000 | 3.12 | 14.24 | 10.88 | 14.05 | 10.66 | 6.25 | 4.11 | 6.13 | 5.06 | 3.70 |
| mf_se02-advanced-090 | 4.38 | 16.07 | 12.71 | 15.85 | 12.57 | 7.62 | 5.44 | 7.64 | 6.41 | 5.22 |
| mf_se02-existing-000 | 1.84 | 5.07 | 3.08 | 4.74 | 2.56 | 5.07 | 3.08 | 4.74 | 3.60 | 2.56 |
| mf_se02-existing-090 | 2.91 | 6.51 | 4.42 | 6.40 | 4.05 | 6.51 | 4.42 | 6.40 | 4.94 | 4.05 |
| mf_se02-standard-000 | 0.86 | 2.65 | 1.44 | 2.07 | 0.84 | 2.65 | 1.44 | 2.07 | 1.57 | 0.84 |
| mf_se02-standard-090 | 1.41 | 3.51 | 2.16 | 2.96 | 1.57 | 3.51 | 2.16 | 2.96 | 2.30 | 1.57 |
| mf_se05-advanced-000 | 3.24 | 15.03 | 11.58 | 15.03 | 11.54 | 6.49 | 4.24 | 6.60 | 5.50 | 4.08 |
| mf_se05-advanced-090 | 4.55 | 16.89 | 13.44 | 16.88 | 13.50 | 7.90 | 5.65 | 8.16 | 6.90 | 5.66 |
| mf_se05-existing-000 | 1.55 | 4.60 | 2.63 | 4.09 | 2.06 | 4.60 | 2.63 | 4.09 | 3.16 | 2.06 |
| mf_se05-existing-090 | 2.56 | 5.95 | 3.88 | 5.61 | 3.33 | 5.95 | 3.88 | 5.61 | 4.41 | 3.33 |
| mf_se05-standard-000 | 0.95 | 2.98 | 1.54 | 2.70 | 1.20 | 2.98 | 1.54 | 2.70 | 2.11 | 1.20 |
| mf_se05-standard-090 | 1.63 | 3.93 | 2.39 | 3.70 | 2.08 | 3.93 | 2.39 | 3.70 | 2.96 | 2.08 |
| mf_se07-existing-000 | 1.59 | 8.61 | 6.15 | 8.44 | 5.84 | 4.05 | 2.28 | 3.91 | 3.14 | 2.03 |
| mf_se07-existing-090 | 2.49 | 10.00 | 7.61 | 9.96 | 7.39 | 5.16 | 3.34 | 5.15 | 4.19 | 3.13 |
| office_se03-advanced-000 | 1.34 | 6.51 | 5.03 | 6.20 | 4.61 | 2.38 | 1.56 | 2.04 | 1.61 | 1.11 |
| office_se03-advanced-090 | 1.84 | 7.42 | 5.98 | 7.13 | 5.55 | 2.99 | 2.07 | 2.65 | 2.12 | 1.65 |
| office_se03-existing-000 | 0.68 | 1.90 | 1.29 | 1.14 | 0.61 | 1.90 | 1.29 | 1.14 | 0.89 | 0.61 |
| office_se03-existing-090 | 0.99 | 2.44 | 1.71 | 1.61 | 0.95 | 2.44 | 1.71 | 1.61 | 1.22 | 0.95 |
| office_se03-standard-000 | 1.62 | 3.20 | 2.17 | 2.68 | 1.58 | 3.20 | 2.17 | 2.68 | 2.11 | 1.58 |
| office_se03-standard-090 | 2.23 | 3.98 | 2.87 | 3.44 | 2.28 | 3.98 | 2.87 | 3.44 | 2.75 | 2.28 |
| office_se06-advanced-000 | 2.34 | 9.48 | 7.68 | 10.15 | 8.14 | 3.95 | 2.75 | 4.28 | 3.57 | 2.88 |
| office_se06-advanced-090 | 3.02 | 10.45 | 8.72 | 11.18 | 9.23 | 4.68 | 3.49 | 5.10 | 4.29 | 3.68 |
| office_se06-existing-000 | 3.32 | 11.45 | 9.28 | 11.46 | 9.08 | 6.09 | 4.51 | 6.14 | 5.10 | 4.28 |
| office_se06-existing-090 | 4.35 | 12.78 | 10.70 | 12.89 | 10.58 | 7.16 | 5.60 | 7.38 | 6.16 | 5.52 |
| office_se06-standard-000 | 2.74 | 10.12 | 8.17 | 10.33 | 8.15 | 4.96 | 3.57 | 5.06 | 4.22 | 3.44 |
| office_se06-standard-090 | 3.58 | 11.26 | 9.38 | 11.56 | 9.44 | 5.86 | 4.48 | 6.09 | 5.10 | 4.44 |
| school_se04-advanced-000 | 0.67 | 5.12 | 3.84 | 4.83 | 3.47 | 1.37 | 0.96 | 1.03 | 0.84 | 0.59 |
| school_se04-advanced-090 | 0.84 | 5.86 | 4.60 | 5.64 | 4.28 | 1.67 | 1.20 | 1.34 | 1.08 | 0.85 |
| school_se04-existing-000 | 0.79 | 3.12 | 2.16 | 2.67 | 1.67 | 1.76 | 1.27 | 1.33 | 1.06 | 0.85 |
| school_se04-existing-090 | 1.00 | 3.84 | 2.78 | 3.44 | 2.30 | 2.18 | 1.58 | 1.73 | 1.35 | 1.15 |
| school_se04-standard-000 | 0.88 | 3.80 | 2.69 | 3.52 | 2.32 | 1.86 | 1.31 | 1.48 | 1.18 | 0.92 |
| school_se04-standard-090 | 1.12 | 4.54 | 3.41 | 4.36 | 3.09 | 2.26 | 1.66 | 1.94 | 1.52 | 1.27 |
| school_se06-advanced-000 | 0.75 | 5.99 | 4.61 | 5.83 | 4.35 | 1.61 | 1.12 | 1.31 | 1.06 | 0.78 |
| school_se06-advanced-090 | 0.96 | 6.78 | 5.42 | 6.67 | 5.22 | 1.95 | 1.41 | 1.68 | 1.35 | 1.09 |
| school_se06-existing-000 | 0.85 | 5.42 | 4.05 | 5.30 | 3.79 | 1.93 | 1.35 | 1.61 | 1.26 | 0.99 |
| school_se06-existing-090 | 1.10 | 6.30 | 4.93 | 6.25 | 4.76 | 2.34 | 1.72 | 2.08 | 1.62 | 1.39 |
| school_se06-standard-000 | 1.03 | 6.50 | 4.99 | 6.46 | 4.83 | 2.26 | 1.59 | 2.03 | 1.60 | 1.28 |
| school_se06-standard-090 | 1.37 | 7.43 | 5.95 | 7.47 | 5.87 | 2.73 | 2.03 | 2.64 | 2.08 | 1.75 |
