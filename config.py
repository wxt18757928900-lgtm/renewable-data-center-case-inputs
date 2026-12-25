"""论文算例的系统参数及实际采用的控制设置。时间切片均为左闭右开，功率 MW、电量 MWh、工作量 DC-h。"""
import os
from pathlib import Path
import site
import sys

# 本机使用与已冻结计算相同的包搜索顺序。不会改动用户的 Python 安装。
ROOT = Path(__file__).resolve().parent
CORE = ROOT / 'core'
INPUT = ROOT / 'inputs'
BASE = ROOT / 'outputs'
for var in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS',
            'VECLIB_MAXIMUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[var] = '1'
sys.dont_write_bytecode = True
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
user_site = site.getusersitepackages()
sys.path[:] = [p for p in sys.path if p != user_site]
sys.path[:0] = [str(ROOT), str(CORE), str(ROOT / '.runtime')]
sys.path.append(user_site)
if not __debug__:
    raise RuntimeError('请用正常的 Python 运行，请勿加 -O。')

# 主设置。S24 是标量积压的代理时限，P8 是包含当前观测的在线时域。
ANCHORS = 37
BETA = .97
PROXY_HOURS = 24
ALPHA = .05
GAIN = 1.
HORIZON = 8
WINDOWS = (1, 2, 4, 8, 16, 24)
NODE_CUTS = (384, 576, 1024, 2048, 4096, 9856)
SLOTS_PER_DAY = 96
START, CAL, DEV, TEST, END = (day*96 for day in (90,516,576,728,1093))
SEED = 2026101601
# Tables 2 and 3. Each horizon includes the current 15-minute slot.
PROPOSED_HORIZONS = (HORIZON,32)
HORIZONS = (8,32,96)  # Reported multi-horizon benchmarks
BENCHMARK_CAL_HORIZONS = (8,16,32,48,64,96)  # Quantile MPC and DAD-DPC
CALIBRATION = dict(cost_aggregation='equal_mean_across_horizons',
                   violation_target_per_horizon=ALPHA,
                   fixed_margin_horizon_slots=HORIZON, sac_horizon_slots=HORIZON)
# Secondary LP for rolling optimization controllers. The primary objective comes first.
TIE_BREAK = dict(secondary_objective='min_sum_end_of_slot_deferrable_backlog',
                 initial_allowance_USD=0., retry_allowances_USD=(0.,1e-5,5e-5),
                 max_abs_objective_gap_USD=1e-4, dad_fix_optimal_slacks=True,
                 remaining_ties='solver_returned_allocation')
TIMING = dict(warmup_slots=96, measured_slots=1056, forecasts_precomputed=True)
DAY = 352
STRESS_LEVELS = {'mild':.5,'medium':1.,'strong':1.5}
STRESS_MODES = ('random','seasonal','progressive')
THERMAL_CASES = {f'{mode}_{level}':(mode,s) for level,s in STRESS_LEVELS.items() for mode in STRESS_MODES}
ENVIRONMENTS = ('T0',*THERMAL_CASES)
FIXED_MARGIN = .005
QUANTILE_RISK = .10
DAD_PARAMS = dict(eta=.01,slack_penalty_USD_C2=1000.)
SAC_WEIGHT = 2.
MARGIN_CAP = .5
BIAS = .02
GAIN_EXPONENT, BIAS_EXPONENT = 2/3, 1/3

# Section 5.5, including the proxy-window sensitivity in the text.
ANCHOR_GRID = (16,19,22,32,37,47,57)
BETA_GRID = (.95,.96,.9625,.965,.9675,.97,.9725,.975,.9775,.98,.985,.99,.9925,.995)
ALPHA_GRID = (.01,.025,.05,.075,.1)
GAIN_GRID = (.25,1.,4.)
CONTRACT_GRID = (.5,1.,2.)
PROXY_GRID = WINDOWS
PRICE_SPLITS = (.95,.99,.999)
SCENARIO_BINS = (16,8,6)
FIXED_MARGINS = (0.,.0025,.005,.01,.02,.03,.05,.1,.25,.5)
C_RISKS = (.01,.025,.05,.1,.2,.4,.6,.8,1.)
D_ETAS = (.001,.01,.1)
D_PENALTIES = (1000.,10000.,100000.)
XGB_PARAMETERS = (
    dict(max_depth=4,n_estimators=96,learning_rate=.078,min_child_weight=12,reg_lambda=2.),
    dict(max_depth=6,n_estimators=132,learning_rate=.058,min_child_weight=24,reg_lambda=4.))
XGB_COMMON = dict(n_jobs=1,random_state=120031,tree_method='hist',max_bin=128,objective='reg:squarederror')
SAC_SEEDS, SAC_WEIGHTS = (1,2,3), (.5,1.,2.)
SAC_UPDATES, SAC_WARMUP = 300000, 4096
SAC_MODEL = dict(learning_rate=3e-4, buffer_size=120000, batch_size=128, tau=.005,
                 gamma=.99, width=128, ent_coef='auto_0.1')
LI_DAYS, LI_DAY_SEED, LI_NOISE_SEED = 2000, 2026122022, 2026122023

# 独立年测最多 16 路，求解器单线程。
CORE_ORDER = (2,4,6,8,10,12,14,0,16,17,18,19,20,21,22,23)
WORKERS = min(16,len(CORE_ORDER),os.cpu_count() or 1)
FIT_WORKERS = 4
FIT_THREADS = 3
# 早期复用的一个网格点以 4 线程训练，其余各点为 3 线程。
FIT_THREAD_OVERRIDES = {'S19_p9900':4}
SEPARATE_TIMING_CORE = 8


# 冻结站点。下层的独立外部方法也按同一设备和合同建模。
CAPACITY = dict(reference_peak_MW=15., solar_MW=12.5, wind_MW=25., grid_MW=20.,
                server_idle_MW=2.6, server_max_MW=9., cooling_max_MW=6.,
                battery_charge_MW=5., battery_discharge_MW=5.,
                battery_min_MWh=0., battery_max_MWh=20.,
                charge_efficiency=.97, discharge_efficiency=.98, compute_capacity=1.)
PHYSICS = dict(slot_hours=.25, cooling_server_coefficient=.4066, cooling_water_coefficient=-.044,
               cooling_intercept_MW=1.12, thermal_inertia=.8899319321823314,
               thermal_server_coefficient=.1699247599232454,
               thermal_water_coefficient=.057781759603768273, thermal_intercept_C=1.6759914217469876,
               water_min_C=16., water_max_C=20., water_ramp_C_per_hour=4.,
               temperature_limit_C=36., offline_temperature_lower_C=25.)
INITIAL = dict(battery_energy_MWh=10., outlet_temperature_C=30., previous_water_temperature_C=18.,
               historical_backlog_DC_h=[0.]*6, internal_margin_state=0., applied_margin_C=0.)
WORKLOAD = dict(class_names=[f'{h}h' for h in WINDOWS], completion_windows_hours=list(WINDOWS),
                deadline_offsets_slots=[4*h-1 for h in WINDOWS], due_fee_USD_per_DC_h=9000.,
                late_fee_USD_per_DC_h_per_hour=2250., group_rate_limit_enabled=False)
CONTROL = dict(horizon_slots=HORIZON, temperature_violation_target=ALPHA, margin_cap_C=MARGIN_CAP,
               kappa_initial_C=GAIN, delta_initial=BIAS, kappa_decay_exponent=GAIN_EXPONENT,
               delta_decay_exponent=BIAS_EXPONENT, objective_mode='undiscounted', terminal_coefficient=1.,
               terminal_method='energy_queue', terminal_profile='standard', adaptive_margin_enabled=True,
               fixed_margin_C=0., learned_terminal_enabled=True, infeasibility_recovery_enabled=True,
               terminal_thermal_enabled=False)
SOLVER = dict(method=1, threads=1, feasibility_tolerance=1e-8, optimality_tolerance=1e-8,
              audit_tolerance=1e-6, objective_scale_USD=1000.)
DISTURBANCE = dict(method='moving_block_resampling', block_length_slots=96, seed=SEED, scale_factor=1.)
OFFLINE = dict(discount_factor=BETA,train_start=START,train_end_slot_exclusive=TEST,
               bins=list(SCENARIO_BINS),solver_threads=FIT_THREADS)
PERIOD_DAYS = dict(preheat=[0,90], train=[90,728], selector_fit=[90,455], validation=[455,516],
                   calibration=[516,576], dev=[576,728], test=[728,1093], buffer=[1093,1094])
STATION = dict(capacity=CAPACITY, physics=PHYSICS, initial_state=INITIAL, workload=WORKLOAD,
               control=CONTROL, online_solver=SOLVER, disturbance=DISTURBANCE,
               offline_training=OFFLINE, time_windows_days=PERIOD_DAYS)
SCALE = {'D':CAPACITY['wind_MW']/20.}

def value_name(n,beta):
    return f'S{int(n)}_p{round(beta*10000):04d}'
PRIMARY_VALUE = value_name(ANCHORS,BETA)

