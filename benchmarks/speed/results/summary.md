# RC and EnergyPlus runtime per building

One building at a time on one core: Intel(R) Xeon(R) Processor @ 2.30GHz, Python 3.13.18. Median (range) seconds per annual run.

| Buildings | n | EnergyPlus 24.2 | RC, Rust, first call | RC, Rust, repeat | RC, Python | EnergyPlus / RC Rust first |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| reference houses | 11 | 3.66 (2.84–7.07) | 0.44 (0.40–0.84) | 0.43 (0.40–0.46) | 2.23 (2.08–2.53) | 9× (3–16×) |
| catalogue stand-ins | 21 | 7.32 (4.80–10.37) | 0.71 (0.60–0.93) | 0.73 (0.59–1.07) | 2.72 (2.28–3.24) | 10× (8–13×) |

Largest Rust/Python difference in annual heating: 1.2e-10 kWh.
