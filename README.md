# Processed data center case inputs

Processed input data for **Learning-assisted model predictive control with adaptive temperature margins for renewable-integrated data center energy management**.

Both CSV files contain 35,040 rows, covering 365 simulation days at a 15-minute resolution. Join them on `simulation_slot`. These are processed case-study inputs, not observations of one jointly measured facility. This repository contains data only.

## Files and columns

### `case_inputs.csv`

| Column | Meaning / unit |
|---|---|
| `simulation_slot` | Zero-based simulation slot, 0–35,039 |
| `simulation_day` | One-based simulation day, 1–365 |
| `slot_of_day` | Zero-based slot within the day, 0–95 |
| `elapsed_h` | Hours elapsed from the simulation start |
| `solar_available_MW` | Available solar power, MW |
| `wind_available_MW` | Available wind power, MW |
| `renewable_available_MW` | Sum of solar and wind power, MW |
| `interactive_u` | Interactive CPU demand divided by total CPU capacity, dimensionless |
| `batch_arriving_DC_h` | Total deferrable work arriving in the slot, DC-h |
| `class1_arriving_DC_h` | Class 1 arrivals, DC-h; on-time execution window: 1 h |
| `class2_arriving_DC_h` | Class 2 arrivals, DC-h; on-time execution window: 2 h |
| `class3_arriving_DC_h` | Class 3 arrivals, DC-h; on-time execution window: 4 h |

One DC-h is the work completed by all servers operating at full CPU utilization for one hour. Class arrivals sum to total deferrable arrivals. The three classes are constructed case-study categories, not original Alibaba SLA labels.

### `thermal_disturbances.csv`

| Column | Meaning / unit |
|---|---|
| `simulation_slot` | Same zero-based simulation slot as above |
| `epsilon_next_C` | Additive disturbance in degrees Celsius applied to the next temperature after this slot |

The sequence is the one actually used in the annual comparison. It is a processed, resampled sequence derived from thermal-model residuals. Future disturbances are simulator inputs and are not supplied to the controller before the corresponding temperature is observed.

## Sources and reuse conditions

- Solar and wind inputs are processed from [Elia Open Data](https://opendata.elia.be/), with case-study scaling to 10 MW solar and 20 MW wind capacity. Elia data are provided under [CC BY 4.0](https://opendata.elia.be/pages/licence/). These files are modified from the source data; Elia does not endorse the study.
- Workload inputs are processed from the [Alibaba Cluster Trace Program](https://github.com/alibaba/clusterdata). The source permits use for research or study. Please retain that use condition and acknowledge Alibaba when using these derived workload series.
- Thermal disturbances are derived from Van Duc Le's **An Air-Cooled Tropical Data Center (TDC2.0) Dataset**, Nanyang Technological University, [doi:10.21979/N9/BLBQ2T](https://doi.org/10.21979/N9/BLBQ2T), licensed under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). The published sequence has been transformed into model residuals and resampled; retain source attribution and the noncommercial condition.

Electricity prices are **not redistributed** in this repository. Obtain the underlying price data directly from [PJM Data Miner](https://www.pjm.com/markets-and-operations/etools/data-miner-2), subject to its access and redistribution terms. No replacement or synthetic price series is included.

Source-specific terms continue to apply; this repository does not grant a blanket license that overrides them. This is a compact input-data release, not a complete code or results archive.
