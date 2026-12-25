# Value-Guided Model Predictive Control with Adaptive Temperature Bounds for Green Data Center Thermal Management and Power Dispatch

This repository provides the processed inputs and system parameters for the paper's 15-minute case study. It combines public data from different locations and years on a common simulation clock. The **365-day evaluation** uses **35,040 slots**, six deferrable workload classes, 25 MW of wind capacity and 12.5 MW of photovoltaic (PV) capacity.

[System and controller settings](config.py) · [Parameter table](config/parameters.csv) · [Thermal scenarios](config/thermal_scenarios.csv) · [Data sources and reuse](#data-sources-and-reuse)

## Quick start

Use Python 3.12 in a virtual environment. Run the following from the repository root. No optimizer is required for input preparation.

```sh
python -m pip install -r requirements.txt
python prepare.py check
python prepare.py thermal
python reprocess.py --thermal
```

The first check verifies the published checksums and input structure offline. The second command exports the baseline and nine stress cases to `local/thermal_annual.csv.gz`. The last command reconstructs the 21 arrays in `noise.npz` from the included 15-minute rack data. These commands require no external data.

**NYISO prices must be obtained from NYISO.** The case uses real-time zonal LBMP for N.Y.C. (PTID 61761). If you accept the applicable source terms, the following commands fetch the 36 monthly P-24A ZIP files from NYISO, prepare the 15-minute price series and assemble the two input matrices locally.

```sh
python nyiso.py --download
python prepare.py assemble
```

Alternatively, download January 2022 through December 2024 from the [official P-24A archive](https://mis.nyiso.com/public/P-24Alist.htm). Run `python nyiso.py --urls` to list the monthly URLs. Keep the original ZIP filenames in a directory such as `raw/nyiso` and run `python nyiso.py --archives raw/nyiso` followed by `python prepare.py assemble`. The scripts leave the downloaded files, prices and assembled matrices on your computer. Both `raw/` and `local/` are excluded from version control.

## Time alignment

Each time series uses the same zero-based `slot` over **105,024 intervals**. Join by slot. Intervals in the table include the first index and exclude the stop index.

| Period | Slot range | Days | Use |
|---|---:|---:|---|
| Warm-up | [0, 8,640) | 90 | Lagged features |
| Historical | [8,640, 69,888) | 638 | Final forecast and terminal value training |
| Evaluation | [69,888, 104,928) | 365 | Results reported in the paper |
| Look-ahead buffer | [104,928, 105,024) | 1 | Future inputs for horizons near the year end |

The 638 days include 365 days for initial fitting, 61 for forecast selection, 60 for controller calibration and 152 for development. The model refit uses the full history. For evaluation day `d` (1–365), the first global slot is `69888 + 96*(d-1)`. Each row in the annual thermal arrays uses local index `t = slot - 69888`.

| Source clock | Time corresponding to slot 0 | Convention |
|---|---|---|
| NYISO | 2022-01-03 05:00 UTC | Fixed UTC−05 schedule after resolving Eastern daylight saving time |
| Elia | 2022-01-02 23:00 UTC | Fixed UTC+01 schedule for Belgian production |
| Fugaku | 2021-03-03 00:00 JST | Work released at this time represents the preceding 15 minutes |

All three clocks advance in 900-second steps. The energy evaluation starts on 2024-01-01 in fixed standard time. The corresponding workload evaluation starts on 2023-03-01 JST. Thermal residuals are sampled separately.

## Published inputs

The compressed CSVs have headers and can be opened directly with pandas. For full floating-point precision use `pd.read_csv(path, float_precision="round_trip")`. A DC-h is the work all servers can complete in one hour at full utilization.

| File | Columns and units |
|---|---|
| [renewables.csv.gz](inputs/processed/renewables.csv.gz) | `slot`, available `wind_MW` and `pv_MW` (MW), `wind_cf` and `pv_cf` (capacity factors from 0 to 1). Sum the MW columns for total available generation. |
| [workload.csv.gz](inputs/processed/workload.csv.gz) | `slot`, `interactive_u` (fraction of full CPU capacity), `work_1h_DC_h`, `work_2h_DC_h`, `work_4h_DC_h`, `work_8h_DC_h`, `work_16h_DC_h`, `work_24h_DC_h` (deferrable work released in each slot, DC-h). Sum the six work columns for total arrivals. |
| [rack_15min.csv.gz](inputs/thermal/rack_15min.csv.gz) | 8,639 usable 15-minute TDC2.0 records. `time_local` is the interval start in Singapore local time. `outlet_start_C`, `outlet_end_C` and `inlet_mean_C` are rack air temperatures (°C). `it_kW` is mean IT power over the interval for the eight racks (kW). |
| [noise.npz](inputs/thermal/noise.npz) | NumPy archive of residual pools, moving-block draws, sample indices, historical thermal errors and three annual paths. Load with `np.load(path, allow_pickle=False)`. The paper uses key `"2026101601"`. |

### Workload construction

The class windows are case-study assumptions. The source records describe computing resources allocated on Fugaku. Each job contributes its allocated cores multiplied by seconds of overlap with the preceding slot. Divide the total in each size class by `158976 × 48 × 900` to get a capacity fraction. The interactive class uses this fraction directly. For deferrable classes multiply by 0.25 h to obtain DC-h.

| Nodes allocated | Class | Last on-time slot relative to release |
|---:|---|---:|
| 1–384 | Interactive | 0 |
| 385–576 | 1 h | 3 |
| 577–1,024 | 2 h | 7 |
| 1,025–2,048 | 4 h | 15 |
| 2,049–4,096 | 8 h | 31 |
| 4,097–9,856 | 16 h | 63 |
| 9,857 and above | 24 h | 95 |

### Locally assembled matrices

`nyiso.py` reads real-time interval **end** timestamps in Eastern time, resolves the repeated autumn hour in file order and converts to UTC. In every quarter hour it weights LBMP by actual interval seconds, divides by 900, then clips negative averages to zero. The first two days of 2022 are dropped to align the inputs. The local CSV contains `slot` and `price_USD_MWh` (USD/MWh).

Both matrices use NumPy float64 values. Their row index equals `slot`. Columns are numbered from zero.

| File | Shape | Columns |
|---|---|---|
| `local/D_observed.npy` | 105,024 × 12 | 0 price (USD/MWh), 1 wind (MW), 2 PV (MW), 3 interactive CPU fraction, 4 total deferrable CPU fraction, 5 wind plus PV (MW), 6–11 six deferrable arrivals (DC-h) in increasing window order. |
| `local/observed.npy` | 105,024 × 9 | Forecasting input with the same first six fields at the parent model's 20 MW wind and 10 MW PV ratings. Columns 6–8 pool adjacent classes (1+2, 4+8 and 16+24 h) in DC-h. The final case scales parent generation by 1.25. |

The total deferrable CPU fraction equals the sum of arrivals divided by 0.25 h. For each matrix, `x[69888:104928]` selects the evaluation year.

## Thermal disturbances

For December 2022, regress the end-of-slot outlet temperature on its starting value, IT power, mean rack inlet temperature and a constant. Use the fitted one-step residuals in °C for the January and February 2023 periods. Sample continuous blocks of 96 slots with replacement using NumPy's `default_rng`. The site model combines the TDC2.0 air-side response with incremental relationships calibrated using M100 measurements. The site coefficients in [config.py](config.py) use MW and chilled-water supply temperature. The rack regression uses kW and inlet air temperature.

| Keys in `noise.npz` | Meaning |
|---|---|
| `train`, `cal`, `dev`, `test` | Residuals (°C) for Jan 1–14, Jan 15–21, Jan 22–31 and February respectively. |
| `train_starts`, `cal_starts`, `dev_starts`, `test_starts` | Valid zero-based 96-slot block starts within each pool. |
| `mu`, `sigma` | Mean and population standard deviation of `train` (°C). |
| `cal_path`, `dev_path`, `cal_selected`, `dev_selected` | Sampled 60- and 152-day series (°C) and the selected block starts for each. |
| `2026101601`, `2026101602`, `2026101603` and corresponding `_idx` keys | Three 35,040-slot series (°C) and their 365 daily block starts. The first series is the common baseline. The other two paths are included in the original archive. |
| `errors` | Historical cumulative prediction errors (°C) for 1,249 block starts and 96 leads. Within a block, accumulate each residual plus the thermal inertia coefficient times the preceding accumulated error, starting at zero. |

For the nine added disturbances, let $x_t$ be the common baseline residual, $\mu$ and $\sigma$ the historical values above, $N=35{,}040$, $r_t=t/(N-1)$ and $s=0.5,1,1.5$ for mild, medium and strong levels. The following values replace $x_t$ in the simulated temperature update.

| Mode | Residual applied after slot $t$ (°C) |
|---|---|
| Baseline | $x_t$ |
| Random variability | $\mu+(1+0.5s)(x_t-\mu)$ |
| Seasonal shift | $x_t-s\sigma\cos(2\pi t/N)$ |
| Progressive drift | $\mu+(1+0.5sr_t)(x_t-\mu)+sr_t\sigma$ |

The generated thermal CSV uses global `slot` and one column in °C for each `scenario` in [thermal_scenarios.csv](config/thermal_scenarios.csv). The three other fields are `mode`, `level` and dimensionless `strength`. The controller observes the temperature outcome after acting. Only perfect-information comparisons use future realized disturbances. For the last horizon, draw 366 block starts with seed 2026101601 from `test_starts` and append the first 95 residuals of the final unmodified block.

## System and controller parameters

- [config.py](config.py) collects the system parameters, selected controller settings and evaluation protocol. It includes hardware-dependent worker settings and adjusts import paths and numerical-library thread limits when imported. The parameter table is suitable for readers who only need the values.
- [parameters.csv](config/parameters.csv) lists `section`, `parameter`, `value_json` and `unit`. Decode values with `json.loads`. Unit `1` indicates ratios, counts or indices. A dash indicates categorical or structured settings. Day ranges are zero-based and half-open. The proposed controller uses an adaptive margin, $H=8$, $\alpha=0.05$, $\beta=0.97$, 37 representative states and a 24 h proxy window. The fixed-margin comparison uses 0.005 °C. The offline aggregate omits room temperature dynamics.
- [representative_states.csv](config/representative_states.csv) gives the seven state sets. Filter on `state_count` (default 37), then use `state_index` (zero-based), `energy_MWh` and `backlog_DC_h`. Every successor query uses all states of its set.
- [forecast_choices.csv](config/forecast_choices.csv) gives XGBoost option indices 0 and 1 by `lead_slots` (1–95). Columns cover price, wind, PV, interactive demand, the three paired workload pools and six individual window forecasts. Their names use hours. The current slot is observed. The configuration includes model parameters, with trained predictors and controller outputs outside this input release.

The offline fit uses 61,248 historical slots. Partition price, available renewable power and reference server power into 16, 8 and 6 quantile intervals. Refine the price partition at the 95th, 99th and 99.9th percentiles and separate minimum and maximum prices. The study obtained 897 nonempty cells. Use within-cell arithmetic means of price, renewable power, interactive demand and total deferrable arrivals, with cell weights equal to empirical frequencies.

### Horizons and validation

A slot lasts 15 minutes. Every horizon includes the current observation. For example, a 2 h controller observes the current slot and forecasts the next seven. The reported horizons and the horizons used to select parameters serve different purposes.

| Controller | Reported horizons | Parameter selection on the 60-day validation period |
| --- | --- | --- |
| Proposed | 2 h (default), 8 h | The fixed-margin comparison uses the 2 h controller. Its selected margin is 0.005 °C. |
| Quantile MPC | 2, 8, 24 h | Select one common risk parameter over 2, 4, 8, 12, 16 and 24 h. The selected value of 0.10 gives the 90th percentile. |
| DAD-DPC | 2, 8, 24 h | Use the same six horizons. The selected parameter η is 0.01 and the slack penalty is 1,000 USD/°C². |
| SAC | 2 h | Select the temperature penalty weight at 2 h. The selected weight is 2. |
| MPC-ADP | 2 h | The storage value uses the training settings in the parameter table. |
| Nominal MPC and MPC with perfect forecasts | 2, 8, 24 h | No risk parameter is selected. |

For Quantile MPC and DAD-DPC, keep candidates whose temperature violation rate is at most 5% at **each** of the six validation horizons. Select the candidate with the lowest equally weighted mean validation cost across those horizons. Use the original candidate order to resolve equal scores. The fixed-margin comparison uses the lowest-cost feasible candidate at 2 h. Validation forecasts use earlier historical data. After selection, the final predictors and the proposed terminal value use all 638 historical days. The evaluation year is held out.

The selected values are in `FIXED_MARGIN` and `QUANTILE_RISK` in Python and in `experiments.fixed_reference_C` and `benchmarks.quantile_risk` in the CSV. The candidate lists include other tested values. The default controller adjusts its margin online. Its inactive fixed-margin field is separate from the calibrated fixed-margin comparison.

### Online decisions and timing

Each rolling optimization controller first minimizes its own window objective. A second linear program minimizes the sum of end-of-slot deferrable backlogs over that window while preserving the first optimum to numerical tolerance. For DAD-DPC, the second program fixes the optimal temperature slacks from the first stage. The solver resolves any remaining ties. The rule gives no further priority to battery charging or renewable energy use. SAC and the full-year optimum use separate procedures.

The initial cost allowance is zero. If necessary, the solver retries with allowances of 0, 0.00001 and 0.00005 USD, in that order. The absolute difference in the primary objective must be at most 0.0001 USD. Decision timing uses 96 warm-up slots followed by 1,056 measured slots with forecasts prepared in advance. The `calibration`, `tie_break` and `timing` rows in the CSV mirror these settings in Python.

## Optional preprocessing from upstream files

To verify the release from the original source files, use [reprocess.py](reprocess.py). It writes local copies under `local/rebuilt/` and compares them with the distributed inputs. The reference files remain unchanged.

1. **Elia**. Export historical [wind ODS031](https://opendata.elia.be/explore/dataset/ods031/) and [PV ODS032](https://opendata.elia.be/explore/dataset/ods032/) by UTC calendar year for 2022–2024. Save six semicolon-delimited files named `ods031_2022_UTC.csv` through `ods032_2024_UTC.csv` in `raw/elia/`. Use the 15-minute records with `datetime`, `measured`, `monitoredcapacity` and the PV `region` field. Retain all five wind groups per timestamp and the Belgium PV series. The script sums wind groups before clipping, forward-fills monitored capacity and sets missing nighttime PV at 23:45 Belgian time to zero. Capacity factors are bounded between zero and one.
2. **Fugaku**. Download the monthly Parquet files `21_03.parquet` through `24_04.parquet` from the [F-DATA release](https://doi.org/10.5281/zenodo.11467483) to `raw/fdata/`. Only `cnumat`, `sdt` and `edt` are read. Monthly projections containing those fields may also be named `YY_MM.occupancy.parquet`.
3. **Thermal data**. The released rack aggregates are the starting point for reproducing the residuals. Reuse the supplied full-site coefficients for the thermal and cooling models. The original equipment calibration files are available from the source projects.

```sh
python reprocess.py --elia raw/elia --fdata raw/fdata --thermal
```

Each option can run independently. Comparisons allow small numerical differences in the regression. Source operators may revise historical files.

## Data sources and reuse

Please credit the original providers and cite the linked publications. The files have been transformed as described above. Source-specific licenses apply separately. No blanket license supersedes those conditions.

| Source | What is provided and how it may be reused |
|---|---|
| [NYISO real-time zonal LBMP, P-24A](https://mis.nyiso.com/public/P-24Alist.htm) | Only the official URLs and local preprocessing code are supplied. Obtain prices directly from NYISO under its applicable terms. No original or aggregated NYISO price series is published here. |
| [Elia Open Data](https://opendata.elia.be/) | Belgian wind and PV observations normalized and scaled to the case. [Elia Open Data License](https://opendata.elia.be/pages/licence/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Elia does not endorse these modifications. |
| Francesco Antici, Andrea Bartolini, Jens Domke, Zeynep Kiziltan and Keiji Yamamoto, Fugaku F-DATA | [Data descriptor](https://doi.org/10.1038/s41597-025-05633-1) and [Zenodo data v1.0](https://doi.org/10.5281/zenodo.11467483). Aggregate workload classes derived from the dataset under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Job-level records are excluded. |
| Van Duc Le, Nanyang Technological University, [An Air-Cooled Tropical Data Center (TDC2.0) Dataset, v2.0](https://doi.org/10.21979/N9/BLBQ2T) | Processed rack records, residual pools and resampled thermal sequences under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Retain attribution and the noncommercial-use restriction for these data and derived scenarios. |
| Andrea Borghesi et al., [M100 ExaData](https://doi.org/10.1038/s41597-023-02174-3) | [Source project](https://gitlab.com/ecs-lab/exadata) and [September 2022 record](https://doi.org/10.5281/zenodo.7590583), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This release includes calibrated site parameters only. |
