# Stress comparison with EnergyPlus (144 cases)

## Free-floating air temperature

### All (72 cases)

| Model | Median RMSE K | Worst RMSE K | Bias K | Summer bias | Winter bias | Daily swing ratio | r | Peak T error K | Hours >27 °C ratio |
|---|---|---|---|---|---|---|---|---|---|
| 5R1C | 1.24 | 2.10 | +0.01 | +0.23 | -0.24 | 0.94 | 0.992 | +1.28 | 1.02 |
| 52016 (operative, area weighted) | 0.86 | 2.08 | -0.37 | -0.16 | -0.72 | 1.01 | 0.997 | -0.62 | 0.97 |
| 52016 (air, area weighted) | 0.86 | 2.08 | -0.37 | -0.16 | -0.72 | 1.01 | 0.997 | -0.62 | 0.97 |
| 52016 (air, beam to floor) | 0.87 | 2.08 | -0.35 | -0.16 | -0.72 | 0.95 | 0.997 | -0.82 | 0.97 |

### climate = chicago (12 cases)

| Model | Median RMSE K | Worst RMSE K | Bias K | Summer bias | Winter bias | Daily swing ratio | r | Peak T error K | Hours >27 °C ratio |
|---|---|---|---|---|---|---|---|---|---|
| 5R1C | 1.47 | 1.65 | +0.02 | +0.34 | -0.06 | 0.91 | 0.993 | +1.00 | 1.00 |
| 52016 (operative, area weighted) | 0.87 | 1.22 | -0.45 | -0.17 | -0.79 | 1.01 | 0.998 | -0.62 | 0.96 |
| 52016 (air, area weighted) | 0.87 | 1.22 | -0.45 | -0.17 | -0.79 | 1.01 | 0.998 | -0.62 | 0.96 |
| 52016 (air, beam to floor) | 0.86 | 1.22 | -0.44 | -0.16 | -0.78 | 0.94 | 0.998 | -0.67 | 0.96 |

### climate = golden (12 cases)

| Model | Median RMSE K | Worst RMSE K | Bias K | Summer bias | Winter bias | Daily swing ratio | r | Peak T error K | Hours >27 °C ratio |
|---|---|---|---|---|---|---|---|---|---|
| 5R1C | 1.91 | 2.10 | -1.10 | -0.71 | -0.82 | 0.96 | 0.986 | +0.19 | 0.91 |
| 52016 (operative, area weighted) | 1.59 | 1.84 | -1.51 | -1.38 | -1.31 | 1.05 | 0.998 | -1.46 | 0.84 |
| 52016 (air, area weighted) | 1.59 | 1.84 | -1.51 | -1.38 | -1.31 | 1.05 | 0.998 | -1.46 | 0.84 |
| 52016 (air, beam to floor) | 1.56 | 1.84 | -1.48 | -1.35 | -1.29 | 0.96 | 0.998 | -1.64 | 0.84 |

### climate = goteborg (12 cases)

| Model | Median RMSE K | Worst RMSE K | Bias K | Summer bias | Winter bias | Daily swing ratio | r | Peak T error K | Hours >27 °C ratio |
|---|---|---|---|---|---|---|---|---|---|
| 5R1C | 1.12 | 1.53 | +0.44 | +0.84 | +0.24 | 0.94 | 0.994 | +1.85 | 1.18 |
| 52016 (operative, area weighted) | 0.70 | 0.91 | +0.05 | +0.50 | -0.30 | 1.01 | 0.997 | +0.06 | 1.09 |
| 52016 (air, area weighted) | 0.70 | 0.91 | +0.05 | +0.50 | -0.30 | 1.01 | 0.997 | +0.06 | 1.09 |
| 52016 (air, beam to floor) | 0.69 | 0.91 | +0.07 | +0.52 | -0.29 | 0.92 | 0.997 | -0.19 | 1.09 |

### climate = kiruna (12 cases)

| Model | Median RMSE K | Worst RMSE K | Bias K | Summer bias | Winter bias | Daily swing ratio | r | Peak T error K | Hours >27 °C ratio |
|---|---|---|---|---|---|---|---|---|---|
| 5R1C | 1.60 | 1.95 | +0.02 | -0.10 | +0.15 | 0.99 | 0.992 | +2.57 | 1.34 |
| 52016 (operative, area weighted) | 1.30 | 2.08 | -0.42 | -0.27 | -1.06 | 0.97 | 0.994 | -0.62 | 0.89 |
| 52016 (air, area weighted) | 1.30 | 2.08 | -0.42 | -0.27 | -1.06 | 0.97 | 0.994 | -0.62 | 0.89 |
| 52016 (air, beam to floor) | 1.30 | 2.08 | -0.41 | -0.23 | -1.07 | 0.92 | 0.994 | -0.88 | 0.89 |

### climate = malmo (12 cases)

| Model | Median RMSE K | Worst RMSE K | Bias K | Summer bias | Winter bias | Daily swing ratio | r | Peak T error K | Hours >27 °C ratio |
|---|---|---|---|---|---|---|---|---|---|
| 5R1C | 1.07 | 1.40 | +0.19 | +0.63 | -0.25 | 0.95 | 0.994 | +2.19 | 1.20 |
| 52016 (operative, area weighted) | 0.94 | 1.35 | -0.15 | +0.14 | -0.86 | 1.03 | 0.994 | -0.60 | 1.07 |
| 52016 (air, area weighted) | 0.94 | 1.35 | -0.15 | +0.14 | -0.86 | 1.03 | 0.994 | -0.60 | 1.07 |
| 52016 (air, beam to floor) | 0.94 | 1.35 | -0.14 | +0.15 | -0.86 | 0.94 | 0.994 | -0.64 | 1.08 |

### climate = tampa (12 cases)

| Model | Median RMSE K | Worst RMSE K | Bias K | Summer bias | Winter bias | Daily swing ratio | r | Peak T error K | Hours >27 °C ratio |
|---|---|---|---|---|---|---|---|---|---|
| 5R1C | 0.95 | 1.15 | +0.14 | +0.16 | -0.04 | 0.90 | 0.987 | +0.35 | 1.00 |
| 52016 (operative, area weighted) | 0.53 | 0.70 | -0.17 | -0.27 | -0.12 | 1.02 | 0.997 | -0.43 | 0.98 |
| 52016 (air, area weighted) | 0.53 | 0.70 | -0.17 | -0.27 | -0.12 | 1.02 | 0.997 | -0.43 | 0.98 |
| 52016 (air, beam to floor) | 0.54 | 0.71 | -0.15 | -0.25 | -0.10 | 0.94 | 0.997 | -0.50 | 0.99 |

### archetype = mf_se02 (24 cases)

| Model | Median RMSE K | Worst RMSE K | Bias K | Summer bias | Winter bias | Daily swing ratio | r | Peak T error K | Hours >27 °C ratio |
|---|---|---|---|---|---|---|---|---|---|
| 5R1C | 1.44 | 2.10 | +0.04 | +0.30 | -0.26 | 1.02 | 0.993 | +1.51 | 1.02 |
| 52016 (operative, area weighted) | 0.94 | 1.84 | -0.44 | -0.19 | -0.83 | 1.04 | 0.998 | -0.42 | 0.96 |
| 52016 (air, area weighted) | 0.94 | 1.84 | -0.44 | -0.19 | -0.83 | 1.04 | 0.998 | -0.42 | 0.96 |
| 52016 (air, beam to floor) | 0.94 | 1.84 | -0.43 | -0.16 | -0.82 | 0.95 | 0.998 | -0.61 | 0.96 |

### archetype = office_se06 (24 cases)

| Model | Median RMSE K | Worst RMSE K | Bias K | Summer bias | Winter bias | Daily swing ratio | r | Peak T error K | Hours >27 °C ratio |
|---|---|---|---|---|---|---|---|---|---|
| 5R1C | 1.51 | 2.01 | -0.09 | +0.13 | -0.35 | 0.80 | 0.988 | +0.95 | 1.01 |
| 52016 (operative, area weighted) | 1.16 | 2.08 | -0.35 | -0.09 | -0.97 | 0.70 | 0.995 | -0.82 | 0.99 |
| 52016 (air, area weighted) | 1.16 | 2.08 | -0.35 | -0.09 | -0.97 | 0.70 | 0.995 | -0.82 | 0.99 |
| 52016 (air, beam to floor) | 1.16 | 2.08 | -0.34 | -0.07 | -0.95 | 0.68 | 0.995 | -0.86 | 0.99 |

### archetype = sf_se05 (24 cases)

| Model | Median RMSE K | Worst RMSE K | Bias K | Summer bias | Winter bias | Daily swing ratio | r | Peak T error K | Hours >27 °C ratio |
|---|---|---|---|---|---|---|---|---|---|
| 5R1C | 1.04 | 1.63 | +0.07 | +0.21 | +0.08 | 1.08 | 0.996 | +1.23 | 1.02 |
| 52016 (operative, area weighted) | 0.77 | 1.74 | -0.27 | -0.23 | -0.47 | 1.07 | 0.997 | -0.56 | 0.95 |
| 52016 (air, area weighted) | 0.77 | 1.74 | -0.27 | -0.23 | -0.47 | 1.07 | 0.997 | -0.56 | 0.95 |
| 52016 (air, beam to floor) | 0.75 | 1.73 | -0.26 | -0.21 | -0.46 | 1.02 | 0.997 | -0.76 | 0.95 |

### form = reference (36 cases)

| Model | Median RMSE K | Worst RMSE K | Bias K | Summer bias | Winter bias | Daily swing ratio | r | Peak T error K | Hours >27 °C ratio |
|---|---|---|---|---|---|---|---|---|---|
| 5R1C | 1.01 | 2.10 | -0.26 | -0.18 | -0.50 | 0.91 | 0.992 | +0.82 | 0.99 |
| 52016 (operative, area weighted) | 1.07 | 2.08 | -0.50 | -0.43 | -0.97 | 0.97 | 0.996 | -0.87 | 0.93 |
| 52016 (air, area weighted) | 1.07 | 2.08 | -0.50 | -0.43 | -0.97 | 0.97 | 0.996 | -0.87 | 0.93 |
| 52016 (air, beam to floor) | 1.08 | 2.08 | -0.50 | -0.43 | -0.97 | 0.90 | 0.997 | -0.93 | 0.93 |

### form = tall_glazed (36 cases)

| Model | Median RMSE K | Worst RMSE K | Bias K | Summer bias | Winter bias | Daily swing ratio | r | Peak T error K | Hours >27 °C ratio |
|---|---|---|---|---|---|---|---|---|---|
| 5R1C | 1.41 | 2.05 | +0.39 | +0.64 | +0.24 | 1.13 | 0.992 | +2.46 | 1.04 |
| 52016 (operative, area weighted) | 0.73 | 1.61 | -0.09 | +0.08 | -0.55 | 1.07 | 0.998 | -0.05 | 0.99 |
| 52016 (air, area weighted) | 0.73 | 1.61 | -0.09 | +0.08 | -0.55 | 1.07 | 0.998 | -0.05 | 0.99 |
| 52016 (air, beam to floor) | 0.75 | 1.56 | -0.06 | +0.10 | -0.53 | 0.97 | 0.998 | -0.30 | 1.00 |

## Conditioned loads

\* over cases where E+ needs more than 1 kWh/m² of that load.

Cooling is the EnergyPlus sensible coil energy. The latent share below is
excluded because both RC models are sensible only.

| Climate | E+ sensible cooling kWh/m² | Latent share of E+ total |
|---|---|---|
| chicago | 25.0 | 25% |
| golden | 22.9 | 1% |
| goteborg | 9.9 | 7% |
| kiruna | 2.3 | 0% |
| malmo | 6.7 | 9% |
| tampa | 75.3 | 37% |

### All: cooling (72 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.15 | 1.18 | 32/63 | 3.21 | 1.29 | 0.95 |
| 52016 (operative, area weighted) | 1.13 | 1.14 | 40/63 | 2.74 | 1.33 | 0.94 |
| 52016 (air, area weighted) | 1.01 | 1.00 | 54/63 | 1.48 | 1.10 | 0.97 |
| 52016 (air, beam to floor) | 1.00 | 0.96 | 58/63 | 1.50 | 1.07 | 0.98 |

### climate = chicago: cooling (12 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.16 | 1.09 | 10/12 | 3.03 | 1.22 | 0.96 |
| 52016 (operative, area weighted) | 1.14 | 1.08 | 11/12 | 2.59 | 1.27 | 0.95 |
| 52016 (air, area weighted) | 1.01 | 0.98 | 12/12 | 1.08 | 1.11 | 0.98 |
| 52016 (air, beam to floor) | 1.01 | 0.97 | 12/12 | 1.06 | 1.08 | 0.99 |

### climate = golden: cooling (12 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.10 | 0.99 | 10/12 | 2.69 | 1.28 | 0.95 |
| 52016 (operative, area weighted) | 1.05 | 0.97 | 12/12 | 2.03 | 1.31 | 0.94 |
| 52016 (air, area weighted) | 0.92 | 0.87 | 8/12 | 2.03 | 1.10 | 0.97 |
| 52016 (air, beam to floor) | 0.90 | 0.86 | 8/12 | 2.29 | 1.09 | 0.97 |

### climate = goteborg: cooling (12 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.43 | 1.39 | 0/12 | 3.43 | 1.35 | 0.94 |
| 52016 (operative, area weighted) | 1.40 | 1.37 | 2/12 | 3.10 | 1.35 | 0.94 |
| 52016 (air, area weighted) | 1.18 | 1.13 | 9/12 | 1.41 | 1.12 | 0.97 |
| 52016 (air, beam to floor) | 1.17 | 1.11 | 11/12 | 1.33 | 1.08 | 0.97 |

### climate = kiruna: cooling (12 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.71 | 1.70 | 0/6 | 1.25 | 1.42 | 0.92 |
| 52016 (operative, area weighted) | 1.30 | 1.31 | 0/6 | 0.54 | 1.44 | 0.95 |
| 52016 (air, area weighted) | 0.99 | 0.99 | 6/6 | 0.06 | 1.10 | 0.98 |
| 52016 (air, beam to floor) | 0.95 | 0.96 | 6/6 | 0.11 | 1.05 | 0.98 |

### climate = malmo: cooling (12 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.49 | 1.48 | 0/9 | 2.63 | 1.31 | 0.93 |
| 52016 (operative, area weighted) | 1.40 | 1.38 | 3/9 | 2.07 | 1.35 | 0.94 |
| 52016 (air, area weighted) | 1.17 | 1.17 | 7/9 | 0.94 | 1.09 | 0.97 |
| 52016 (air, beam to floor) | 1.15 | 1.16 | 9/9 | 0.87 | 1.06 | 0.98 |

### climate = tampa: cooling (12 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.08 | 1.04 | 12/12 | 6.24 | 1.22 | 0.96 |
| 52016 (operative, area weighted) | 1.09 | 1.05 | 12/12 | 6.13 | 1.28 | 0.93 |
| 52016 (air, area weighted) | 1.00 | 0.97 | 12/12 | 3.36 | 1.07 | 0.98 |
| 52016 (air, beam to floor) | 0.99 | 0.97 | 12/12 | 3.34 | 1.03 | 0.98 |

### archetype = mf_se02: cooling (24 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.15 | 1.16 | 12/21 | 3.85 | 1.32 | 0.94 |
| 52016 (operative, area weighted) | 1.14 | 1.15 | 13/21 | 3.43 | 1.42 | 0.94 |
| 52016 (air, area weighted) | 0.99 | 1.01 | 18/21 | 1.77 | 1.13 | 0.97 |
| 52016 (air, beam to floor) | 0.99 | 0.96 | 19/21 | 1.80 | 1.08 | 0.98 |

### archetype = office_se06: cooling (24 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.12 | 1.15 | 12/22 | 2.73 | 1.26 | 0.94 |
| 52016 (operative, area weighted) | 1.11 | 1.12 | 14/22 | 2.48 | 1.30 | 0.96 |
| 52016 (air, area weighted) | 1.01 | 0.98 | 22/22 | 1.54 | 1.07 | 0.99 |
| 52016 (air, beam to floor) | 1.01 | 0.98 | 22/22 | 1.57 | 1.05 | 0.99 |

### archetype = sf_se05: cooling (24 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.20 | 1.25 | 8/20 | 3.05 | 1.24 | 0.97 |
| 52016 (operative, area weighted) | 1.15 | 1.16 | 13/20 | 2.32 | 1.28 | 0.94 |
| 52016 (air, area weighted) | 1.02 | 0.99 | 14/20 | 1.12 | 1.10 | 0.97 |
| 52016 (air, beam to floor) | 1.00 | 0.94 | 17/20 | 1.12 | 1.07 | 0.97 |

### All: heating (72 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.10 | 1.09 | 48/66 | 6.35 | 1.13 | 0.97 |
| 52016 (operative, area weighted) | 1.14 | 1.11 | 50/66 | 8.26 | 1.18 | 0.98 |
| 52016 (air, area weighted) | 1.09 | 1.06 | 48/66 | 5.50 | 1.07 | 0.99 |
| 52016 (air, beam to floor) | 1.08 | 1.06 | 52/66 | 5.27 | 1.06 | 0.99 |

### climate = chicago: heating (12 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.09 | 1.09 | 12/12 | 5.51 | 1.14 | 0.98 |
| 52016 (operative, area weighted) | 1.12 | 1.11 | 12/12 | 7.21 | 1.13 | 0.98 |
| 52016 (air, area weighted) | 1.08 | 1.07 | 12/12 | 4.61 | 1.04 | 0.99 |
| 52016 (air, beam to floor) | 1.07 | 1.07 | 12/12 | 4.41 | 1.04 | 0.99 |

### climate = golden: heating (12 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.40 | 1.39 | 0/12 | 15.51 | 1.30 | 0.95 |
| 52016 (operative, area weighted) | 1.41 | 1.38 | 0/12 | 15.56 | 1.38 | 0.96 |
| 52016 (air, area weighted) | 1.35 | 1.33 | 0/12 | 13.69 | 1.22 | 0.98 |
| 52016 (air, beam to floor) | 1.34 | 1.33 | 0/12 | 13.15 | 1.22 | 0.98 |

### climate = goteborg: heating (12 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.04 | 1.04 | 12/12 | 2.26 | 1.13 | 0.98 |
| 52016 (operative, area weighted) | 1.08 | 1.06 | 12/12 | 4.86 | 1.17 | 0.98 |
| 52016 (air, area weighted) | 1.03 | 1.03 | 12/12 | 2.28 | 1.06 | 0.99 |
| 52016 (air, beam to floor) | 1.03 | 1.02 | 12/12 | 2.12 | 1.05 | 0.99 |

### climate = kiruna: heating (12 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.08 | 1.08 | 12/12 | 11.12 | 1.10 | 0.99 |
| 52016 (operative, area weighted) | 1.12 | 1.11 | 12/12 | 16.41 | 1.16 | 0.99 |
| 52016 (air, area weighted) | 1.07 | 1.06 | 12/12 | 9.63 | 1.08 | 0.99 |
| 52016 (air, beam to floor) | 1.07 | 1.06 | 12/12 | 9.40 | 1.08 | 1.00 |

### climate = malmo: heating (12 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.04 | 1.04 | 12/12 | 2.94 | 1.11 | 0.97 |
| 52016 (operative, area weighted) | 1.08 | 1.07 | 12/12 | 5.25 | 1.13 | 0.98 |
| 52016 (air, area weighted) | 1.04 | 1.04 | 12/12 | 2.49 | 1.04 | 0.99 |
| 52016 (air, beam to floor) | 1.03 | 1.03 | 12/12 | 2.29 | 1.03 | 0.99 |

### climate = tampa: heating (12 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.64 | 1.55 | 0/6 | 0.73 | 1.25 | 0.96 |
| 52016 (operative, area weighted) | 1.25 | 1.30 | 2/6 | 0.29 | 1.24 | 0.95 |
| 52016 (air, area weighted) | 1.24 | 1.22 | 0/6 | 0.31 | 1.14 | 0.97 |
| 52016 (air, beam to floor) | 1.16 | 1.17 | 4/6 | 0.23 | 1.13 | 0.97 |

### archetype = mf_se02: heating (24 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.10 | 1.09 | 16/22 | 8.10 | 1.17 | 0.97 |
| 52016 (operative, area weighted) | 1.17 | 1.13 | 16/22 | 12.69 | 1.24 | 0.98 |
| 52016 (air, area weighted) | 1.11 | 1.09 | 16/22 | 8.13 | 1.09 | 0.99 |
| 52016 (air, beam to floor) | 1.10 | 1.09 | 16/22 | 7.81 | 1.09 | 1.00 |

### archetype = office_se06: heating (24 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.13 | 1.10 | 16/20 | 4.59 | 1.13 | 0.93 |
| 52016 (operative, area weighted) | 1.07 | 1.05 | 16/20 | 2.50 | 1.13 | 0.98 |
| 52016 (air, area weighted) | 1.05 | 1.04 | 16/20 | 1.81 | 1.05 | 0.99 |
| 52016 (air, beam to floor) | 1.04 | 1.03 | 16/20 | 1.75 | 1.05 | 0.99 |

### archetype = sf_se05: heating (24 cases)

| Model | Total / E+ | Median ratio* | Within ±20 %* | MAE kWh/m² | Peak ratio* | r* |
|---|---|---|---|---|---|---|
| 5R1C | 1.09 | 1.07 | 16/24 | 6.35 | 1.10 | 0.98 |
| 52016 (operative, area weighted) | 1.13 | 1.11 | 18/24 | 9.60 | 1.15 | 0.97 |
| 52016 (air, area weighted) | 1.09 | 1.07 | 16/24 | 6.56 | 1.07 | 0.99 |
| 52016 (air, beam to floor) | 1.08 | 1.07 | 20/24 | 6.23 | 1.07 | 0.99 |

