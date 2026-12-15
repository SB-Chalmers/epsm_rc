# Catalogue stand-in cohorts

`compare_energyplus.py` compares RC's default engine with EnergyPlus 24.2 (Kiva
ground) on 144 buildings assembled through EPSM's `ubem_v1` record policy. They
stand in for the two real-stock cohorts in
[the agreement page](../../docs/energyplus-agreement.md): single-family houses
of 2006–2021 and multifamily blocks of 1986–1995, in the Existing, Standard and
Advanced states. The case grid is fixed, so a rerun gives the same buildings.

```sh
python benchmarks/catalogue/compare_energyplus.py --directory outputs/catalogue \
    --energyplus /path/to/energyplus --workers 4
python benchmarks/catalogue/compare_energyplus.py --summarise outputs/catalogue
```

After a change to RC alone, `--reuse-energyplus` takes each case's EnergyPlus
heating from an earlier `results.json` and reruns RC only, in about two minutes:

```sh
python benchmarks/catalogue/compare_energyplus.py --directory outputs/rerun \
    --reuse-energyplus benchmarks/catalogue/results/results.json --workers 4
```

It needs epsm (with `record_assembly`), epsm_db and EnergyPlus 24.2. With four
workers it takes about 15 minutes. `results/` holds the latest run:
`results.json` per case (EnergyPlus heating, RC heating and ratio with the
default and with the conductance multiplier, and the ground method RC used),
and `summary.md` / `summary.json` per cohort and state. These are model-to-model
comparisons, not validation against measured buildings.
