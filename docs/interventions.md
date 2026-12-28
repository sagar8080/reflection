# Milestone 11 · What changes when we change a control?

**Decision.** Keep hidden-force estimation and intervention prediction separate. A power sensor helped estimate a missing thrust reading. After changing the rotation speed we would also have to predict the new power reading, so neither branch of the intervention model uses it. For still air, the simpler fitted model did almost as well as the model with interaction terms.

Open `runs/interventions/review.html` after [building the report](#reproduce-and-check). Choose a run, compare the models and select **Reveal observations**. The slider moves among real settings from that sweep. Each point comes from a native Blood branch. Connecting lines are visual guides. **Restore scored pair** returns to the prespecified settings and hides the measurements. The report contains its own answers for offline use. The holdout is enforced during fitting, independently of this display.

## Evidence and causal question

We used the [UIUC Propeller Database](https://m-selig.ae.illinois.edu/props/propDB.html) by J. B. Brandt, R. W. Deters, G. K. Ananda, O. D. Dantsker and M. S. Selig, University of Illinois at Urbana-Champaign. [Volume 1](https://m-selig.ae.illinois.edu/props/volume-1/propDB-volume-1.html) reports still-air and wind-tunnel tests. [Brandt and Selig, AIAA 2011-1255](https://m-selig.ae.illinois.edu/pubs/BrandtSelig-2011-AIAA-2011-1255-LRN-Propellers.pdf) describe the thrust balance, separate torque transducer, rotation measurements and tunnel corrections. The online tables include later corrections. The loader pins each file by SHA-256.

Commit `b52af51` fixed the [protocol](../research/interventions/PROTOCOL.md) after inspecting the index, methods and sample training rows. Commit `b8f10c7` froze the [models](../research/interventions/models.json) before opening withheld outcomes. We used all listed APC Thin Electric 11-inch sweeps for five designs. The second size number is nominal pitch in inches per revolution.

| Group | Pitches | Sweeps | Still-air readings | Wind-on readings |
| --- | --- | ---: | ---: | ---: |
| [Training](../research/interventions/train.sha256) | 5.5, 8, 10 | 25 | 48 | 337 |
| [Comparison](../research/interventions/test.sha256) | 7, 8.5 | 17 | 32 | 234 |

The primary question is how much steady thrust changes when the experimenter changes rotation speed on the **same propeller in still air**. A branch holds the design fixed and evaluates one control setting. Subtract the lower-speed branch from the higher-speed branch. Compare that predicted difference to two recorded settings from the same sweep. The physical intervention supplies the contrast. Regression estimates how it transfers to another design.

This interpretation assumes a stable setup and negligible drift, hysteresis and carryover between settings. The tables do not establish randomized order. They report operating points, with no timestamped transient between them. The experiment cannot establish what would have happened at the exact same instant. A difference between two designs also cannot isolate pitch from blade shape.

## Estimating a missing force

Write n = RPM / 60 in revolutions per second and D = 0.2794 m. The standard coefficients relate airspeed V, thrust T and power P as follows.

```text
J  = V / (n D)
CT = T / (ρ n² D⁴)
CP = P / (ρ n³ D⁵)
T_reference = CT × 1.225 × n² × D⁴
```

We chose a common reference density of 1.225 kg/m³ so that all comparisons have an understandable force scale. Every N value in this report comes from that conversion. The downloadable tables do not give run-specific density or raw load-cell readings.

For the 234 wind-on comparison readings, hide CT, corrected advance ratio J and efficiency. Efficiency contains the answer through η = J CT / CP. Use the torque-derived power coefficient CP only when estimating contemporaneous thrust. The [hidden-force scores](../research/interventions/levels.csv) include every wind-on row, even from sweeps without a matched pair.

| Information available | Mean absolute CT error | Mean absolute error in reference N |
| --- | ---: | ---: |
| Pitch and rotation speed | 0.0288764 | 1.438 |
| Also power coefficient | 0.0073082 | 0.393 |

This is a supervised estimate of one missing force component. Power and thrust can change together when the operating conditions change. These results do not establish the effect of intervening on power.

## Predicting the change

We fit CT by ordinary least squares with equal weight per row. Let x = (pitch − 8) / 2 and r = (RPM − 4000) / 1000. The terms below are listed in [model file](../research/interventions/models.json) order. Unused coefficients are zero. All fits include 1, x, x² and r.

| Task | Additional terms | What the extra terms allow |
| --- | --- | --- |
| Hidden force | CP, CP², x CP, r CP | The relation between power and thrust can vary with the design and speed |
| Still air | xr | The slope of CT against speed can vary by pitch |
| Wind on | J and J² in both fits, then xr, xJ and rJ | The response to airflow can vary by pitch and speed |

Even the simpler models include the n² conversion from CT to force. We measure the mean absolute difference between **predicted and observed changes**, alongside errors in the two absolute branch levels. The first measure can hide equal offsets in both branches. [Full scores](../research/interventions/effects.csv) include both by design.

### Primary comparison in still air

Select the nearest available readings to 3,000 and 5,000 RPM, each within 300 RPM. The two designs qualify. Use the actual rotation speeds at those rows.

| Design | Actual RPM pair | Recorded change | With interaction | Without interaction | Squared speed |
| --- | --- | ---: | ---: | ---: | ---: |
| 11 × 7 | 2,869 → 4,879 | +3.524 N | +3.342 N | +3.341 N | +3.297 N |
| 11 × 8.5 | 3,115 → 5,027 | +3.415 N | +3.573 N | +3.577 N | +3.189 N |
| Mean absolute error | | | **0.170 N** | 0.173 N | 0.226 N |

The squared-speed baseline gets the measured initial thrust and assumes CT stays fixed. Neither learned model sees either thrust reading. Predicting no change misses by 3.470 N. The 0.003 N difference between learned models is weak evidence given just two designs. The average predicted increase was close to the observed average partly because opposite errors canceled.

### Secondary comparison with the tunnel running

At fixed run RPM we chose the nearest corrected advance ratios to J = 0.25 and 0.45 within 0.04. The lower setting breaks ties, then source row order. [Eight of 15 sweeps qualified](../research/interventions/coverage.csv), four per design. We excluded seven without both settings in tolerance. No missing outcome was interpolated.

Thrust fell in all eight comparisons. Both learned models predicted that direction every time. The interaction fit reduced mean absolute error in the change from 0.232 to 0.148 N. Predicting no change missed by 1.042 N. The interaction model's errors were much larger on 11 × 7 than 11 × 8.5, averaging 0.250 versus 0.047 N.

**Important limitation.** The paper's tunnel-wall correction uses thrust (section III.B, equation 16). Published J therefore carries information about measured thrust. This comparison checks a corrected response curve. It cannot validate a prediction solely from an upstream fan command. For that reason the still-air intervention is primary, and the missing-force estimator excludes J entirely.

## Execution and provenance

[Python](../research/interventions/fit.py) fits the coefficients and rounds them to billionths. The new [Blood executable](../kernel/response.blood) handles only the paired response equation. It receives no propeller names, observations or target labels. In both branches it evaluates the same quadratic with one changed control.

```text
id,x,r0,j0,r1,j1,b0,bx,bxx,br,bj,bjj,bxr,bxj,brj
```

The process expects a header and positive increasing IDs. Controls use thousandths with magnitude at most 4,000. Coefficient integers have magnitude at most 10¹⁰. The sum of nine bounded products fits in signed 64 bits. The process rejects simultaneous control changes and unchanged pairs. The output is `id,base,changed` with CT in units of 10⁻¹⁵. The [adapter](../research/interventions/native.py) checks every branch against integer Python arithmetic and applies the force scale outside the kernel. Existing replay and motion executables are unchanged.

Use DuckDB to find the largest errors. Each record identifies the source file and both one-based line numbers, settings and model fingerprint. The two model rows per pair share the same measurements. `hidden.parquet` stores the retrospective estimates and `coverage.parquet` retains the unmatched sweeps. Detailed results remain local.

```sql
SELECT source, line0, line1, rpm0, rpm1, j0, j1,
       round(predicted_change_n, 3) AS predicted_n,
       round(observed_change_n, 3) AS recorded_n
FROM read_parquet('runs/interventions/pairs.parquet')
WHERE method = 'interaction'
ORDER BY abs(predicted_change_n - observed_change_n) DESC, source
LIMIT 3
```

## Reproduce and check

We used macOS arm64, Blood 0.0.23, Python 3.13.5 in `pulse-venv`, NumPy 2.4.4 and DuckDB 2.0.1. Both `--fetch` flags download missing public tables into `local-data/tunnel` and verify the hashes. Omit them for offline replay. No new package is required.

```sh
set -e
source ../pulse-venv/bin/activate
export PYTHONPATH="$PWD/.local/python" REFLECTION_ENGINE="$PWD/kernel/build/packing"
(
  export PATH="$PWD/.local/blood:$PATH" HOME="$PWD/.local/home" BLOOD_HOME="$PWD/.local/home"
  cd kernel
  mkdir -p build
  blood check
  blood lint
  BLOOD_NO_VERDICT_CACHE=1 blood test
  BLOOD_NO_VERDICT_CACHE=1 blood test --release
  BLOOD_NO_VERDICT_CACHE=1 blood test --asan
  blood build --release kernel.response.main -o build/response
)
python3 -m research.interventions.fit --fetch
diff -u research/interventions/models.json runs/interventions/models.json
python3 -m research.interventions.evaluate --fetch
python3 -m research.interventions.audit
python3 -m research.interventions.review
for file in levels.csv effects.csv coverage.csv
do
  diff -u "research/interventions/$file" "runs/interventions/$file"
done
python3 -m unittest discover -s research/interventions -v
```

For all regression checks, also build the earlier [packing](kernel-evaluation.md), [motion](world-history.md) and [dynamics](dynamics.md) executables.

```sh
python3 tools/demo.py
python3 tools/demo.py --engine "$REFLECTION_ENGINE" --duckdb
for suite in tests studio research/droid research/stereo research/world research/dynamics research/learning research/forces research/interventions
do
  python3 -m unittest discover -s "$suite" -v
done
```

Both demos agreed and all 86 Python tests passed with no skips. All 12 Blood tests passed in development, release and AddressSanitizer configurations. The [tests](../research/interventions/test_interventions.py) vary interaction signs, reverse branch order, exercise 80 randomized pairs and reject malformed or unsupported inputs. The [real-data audit](../research/interventions/audit.py) reverses sweeps and blanks thrust and power. All 40 learned intervention branches stay identical. Blanking thrust and J also leaves all 468 retrospective predictions unchanged. The audit checks source lines, measured differences and all 17 coverage decisions. A repeat build reproduced the model file, score tables, Parquet files and viewer byte for byte. The browser check covered reveal, switching model and sweep, stepping the slider and restoring the scored pair.

**Next questions.** Does the airflow result survive with uncorrected commands, independent airspeed and measured density? How much does thrust vary when the same intervention is repeated in random order? Can a time-dependent model predict the transient after a step in rotation speed? The current steady-state measurements cannot answer these questions.
