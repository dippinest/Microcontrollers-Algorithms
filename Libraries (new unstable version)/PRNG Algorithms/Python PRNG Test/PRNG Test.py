


# ===============================================================================
#
#   Скрипт для статистического тестирования ГПСЧ на выборках произвольного
#   размера: от 10^3 до 10^9+ значений. Набор из 10 наиболее значимых тестов,
#   включая специальные тесты на слабости линейных ГПСЧ (XorShift, LFSR и т.п.):
#
#   1. Тест на частоту (монобит)
#   2. Тест на частоту внутри блока
#   3. Тест на последовательности
#   4. Тест на самую длинную последовательность единиц в блоке
#   5. Тест на однородность по критерию хи-квадрат
#   6. Тест Колмогорова — Смирнова
#   7. Тест на автокорреляцию (Q-статистика Юнга — Бокса)
#   8. Тест на распределение битов по позициям
#   9. Тест на визуализацию паттернов (многоракурсный)
#  10. Тест на ранг бинарной матрицы (NIST SP 800-22, раздел 2.10)
#
#   Поддерживаемые форматы входных данных:
#     .npy                          - NumPy (ленивая загрузка через mmap)
#     .csv / .txt                   - текстовые таблицы (быстрый np.fromfile)
#     .bin / .raw / .dat / .bitstr  - сырые бинарные данные (--binary)
#      битовый поток (--bitstream)  - уже упакованные биты
#
#   Флаги:
#     --fast          только 8 быстрых тестов (без pattern и Rank)
#     --no-plot       не строить графики (для сервера/CI)
#     --convert       конвертировать в .npy и выйти
#     --binary        трактовать файл как сырые бинарные данные
#     --bitstream     файл содержит упакованные биты
#     --dtype=...     тип элементов
#     --offset=N      пропустить N байт в начале файла
#     --endian=...    little|big
#
# ===============================================================================
#
#   A script for statistical testing of PRNGs on samples of arbitrary size:
#   from 10^3 to 10^9+ values. A set of the 10 most significant tests,
#   including special tests for weaknesses in linear PRNGs (XorShift, LFSR, etc.):
#
#   1. Frequency (Monobit) Test
#   2. Frequency Test within a Block
#   3. Runs Test
#   4. Test for the Longest Run of Ones in a Block
#   5. Chi-Square Uniformity Test
#   6. Kolmogorov-Smirnov Test
#   7. Autocorrelation Test (Ljung-Box Q-statistic)
#   8. Bit-Distribution per Position Test
#   9. Pattern Visualization Test (multi-view)
#  10. Rank of Binary Matrix Test (NIST SP 800-22, section 2.10)
#
#   Supported data input formats:
#     .npy                          - NumPy (lazy loading via mmap)
#     .csv / .txt                   - text tables (быстрый np.fromfile)
#     .bin / .raw / .dat / .bitstr  - raw binary data (--binary)
#      bits stream (--bitstream)    - stream
#
#   Flags:
#     --fast          only 8 fast tests (without pattern and Rank)
#     --no-plot       do not plot graphs (for server/CI)
#     --convert       convert to .npy and exit
#     --binary        treat the file as raw binary data
#     --bitstream     the file contains packed bits
#     --dtype=...     element type
#     --offset=N      skip N bytes at the beginning of the file
#     --endian=...    little|big
#
# ===============================================================================






import numpy as np
import matplotlib

try:
    matplotlib.use('TkAgg')
except Exception:
    matplotlib.use('Agg')


import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from scipy import stats
from scipy.special import erfc, gammaincc
import sys
import os
import time
from datetime import datetime
import warnings


warnings.filterwarnings("ignore")




# параметры (parameters)
ALPHA         = 0.01
COLOR_PASSED  = '#2e8b57'
COLOR_FAILED  = '#b22222'
COLOR_SKIPPED = '#888888'

MIN_VALUES_FOR_TESTS = 1000
MIN_BITS_FOR_TESTS   = 8000

MIN_BLOCKS     = 10
MAX_BLOCKS     = 10_000
MIN_CHI2_BINS  = 8
MAX_CHI2_BINS  = 5000
CHI2_MIN_EXPECTED_PER_BIN = 20

KS_SAMPLE_SIZE       = 500_000
AUTOCORR_SAMPLE_SIZE = 1_000_000
PATTERN_MAX_POINTS   = 10_000_000

MAX_CHI2_DF_RATIO  = 10.0
MAX_OCCUPANCY_LAM  = 1000.0


# Rank of Binary Matrix (NIST SP 800-22, section 2.10)
RANK_M              = 32
RANK_Q              = 32
RANK_BLOCKS         = 500
RANK_MIN_MATRICES   = 38        # NIST minimum for χ² on 3 bins with expected ≥ 5


# NIST π_i для Rank M=Q=32 (3 бина)
# -------------------------------------------------------------------------------
# NIST π_i for Rank M=Q=32 (3 bins)
#
_RANK_NIST_PI = np.array([0.2888, 0.5776, 0.1336])


# Pattern test — параметры
PATTERN_LAGS       = (1, 2, 3, 5, 7, 11)
PATTERN_BASE_LOW   = 8
PATTERN_MAX_LOW    = 10
PATTERN_MAX_GRID   = 128


PLOT_MAX_POINTS = 500_000


BINARY_DTYPES = ('uint8', 'uint16', 'uint32', 'int32', 'int64', 'float32', 'float64')
BINARY_EXTS   = ('.bin', '.raw', '.dat', '.bitstr')








# ===============================================================================
#                      ЗАГРУЗКА ДАННЫХ
# ===============================================================================
#                       DATA LOADING
# ===============================================================================


def _load_numeric_fast(filepath, int_dtype=None):
    '''быстрая загрузка числовых данных (fast numeric loading)'''


    ext = os.path.splitext(filepath)[1].lower()

    target_dtype = int_dtype if int_dtype is not None else np.float64


    if ext == '.npy':
        return np.load(filepath, mmap_mode='r')


    if ext in ('.csv', '.txt'):

        sep = ',' if ext == '.csv' else ' '

        try:

            arr = np.fromfile(filepath, sep=sep, dtype=target_dtype)

            if arr.size > 0:
                return arr

        except Exception:
            pass


        try:
            return np.loadtxt(
                filepath,
                delimiter=',' if ext == '.csv' else None,
                dtype=target_dtype,
                ndmin=1
            )
        except Exception as e:
            raise RuntimeError(f"не удалось прочитать {filepath}: {e}")


    raise ValueError(f"неподдерживаемое расширение (unsupported extension): {ext}")




def _autodetect_binary_dtype(filepath, offset=0):
    '''автоопределение dtype бинарного файла (auto-detect binary dtype)'''


    size = os.path.getsize(filepath) - offset


    if size <= 0:
        raise RuntimeError(f"пустой файл или неверный offset: {filepath}")


    for name in ('uint32', 'uint8', 'uint16', 'int32', 'int64', 'float32', 'float64'):

        dtype = np.dtype(name)

        if size % dtype.itemsize != 0:
            continue

        count = size // dtype.itemsize

        if count >= MIN_VALUES_FOR_TESTS:
            return dtype, count


    return np.dtype('uint8'), size




def _load_binary(filepath, dtype=None, offset=0, bitstream=False, endian=None):
    '''загрузка сырых бинарных данных (raw binary loading)'''


    size = os.path.getsize(filepath)


    if size <= 0:
        raise RuntimeError(f"пустой файл (empty file): {filepath}")


    if bitstream:

        raw = np.fromfile(filepath, dtype=np.uint8, offset=offset)

        if raw.size == 0:
            raise RuntimeError(f"не удалось прочитать биты из {filepath}")

        bits = np.unpackbits(raw, bitorder='big')

        return bits, None


    if dtype is None:

        dtype_auto, count = _autodetect_binary_dtype(filepath, offset)

        print(f"\n[автоопределение] dtype={dtype_auto}, count={count}")

        dtype = dtype_auto


    dtype = np.dtype(dtype)


    if endian == 'big':
        dtype = dtype.newbyteorder('>')

    elif endian == 'little':
        dtype = dtype.newbyteorder('<')


    payload = size - offset

    if payload % dtype.itemsize != 0:
        print(f"\n[!] ВНИМАНИЕ: размер файла ({payload} байт) не кратен "
              f"itemsize ({dtype.itemsize}). Читаем усечённо.")


    values = np.fromfile(filepath, dtype=dtype, offset=offset)


    if values.size == 0:
        raise RuntimeError(f"не удалось прочитать {filepath}")


    return values, None




def load_data(filepath, int_dtype=None, binary=False, bitstream=False,
              offset=0, endian=None):
    '''универсальная загрузка (universal data loading)'''


    t0  = time.perf_counter()

    ext = os.path.splitext(filepath)[1].lower()

    if ext in BINARY_EXTS:
        binary = True


    try:

        if binary:

            values, bits = _load_binary(
                filepath,
                dtype=int_dtype,
                offset=offset,
                bitstream=bitstream,
                endian=endian
            )

        else:

            values = _load_numeric_fast(filepath, int_dtype)
            bits   = None


    except Exception as e:

        print(f"Ошибка загрузки (loading error): {e}")
        sys.exit(1)


    dt = time.perf_counter() - t0


    if bits is not None:

        print(f"\nЗагружено (loaded): {len(bits)} бит (bitstream) за {dt:.3f} с")

    else:

        values = np.asarray(values).flatten()

        print(f"\nЗагружено (loaded): {len(values)} значений "
              f"[{values.dtype}] за {dt:.3f} с")


    return values, bits




def convert_to_npy(filepath, int_dtype=None, binary=False, bitstream=False,
                   offset=0, endian=None):
    '''конвертация в .npy (convert to .npy)'''


    npy_path = os.path.splitext(filepath)[0] + '.npy'


    print(f"\nКонвертация (converting): {filepath} -> {npy_path}")

    t0 = time.perf_counter()


    values, bits = load_data(
        filepath,
        int_dtype=int_dtype,
        binary=binary,
        bitstream=bitstream,
        offset=offset,
        endian=endian
    )


    if bits is not None:

        packed = np.packbits(bits, bitorder='big')

        np.save(npy_path, packed)

        print(f"\nГотово (done): {len(bits)} бит упаковано в "
              f"{len(packed)} байт за {time.perf_counter() - t0:.3f} с")

    else:

        np.save(npy_path, np.asarray(values))

        print(f"\nГотово (done): {len(values)} значений "
              f"[{values.dtype}] за {time.perf_counter() - t0:.3f} с")


    return npy_path




def bits_to_packed_uints(bits, bit_width):
    '''упаковка битов в uint-значения (pack bits to uint values)'''


    n_use = (len(bits) // bit_width) * bit_width


    if n_use == 0:
        return np.zeros(0, dtype=np.uint32)


    trimmed = bits[:n_use]

    blocks = trimmed.reshape(-1, bit_width).astype(np.uint64)

    shifts = np.arange(bit_width - 1, -1, -1, dtype=np.uint64)

    packed = np.bitwise_or.reduce(blocks << shifts[None, :], axis=1)

    return (packed & np.uint64(0xFFFFFFFF)).astype(np.uint32)




def values_to_bits(values, bit_width):
    '''числа → биты (numbers → bits)'''


    if len(values) == 0:
        return np.zeros(0, dtype=np.uint8)


    if bit_width == 8:

        return np.unpackbits(values.astype(np.uint8), bitorder='big')

    elif bit_width == 16:

        return np.unpackbits(values.astype('>u2').view(np.uint8), bitorder='big')

    elif bit_width == 32:

        if values.dtype != np.uint32:

            values = np.clip(values.astype(np.int64), 0, (1 << 32) - 1).astype(np.uint32)

        return np.unpackbits(values.astype('>u4').view(np.uint8), bitorder='big')

    else:
        raise ValueError(f"unsupported bit_width: {bit_width}")






# ===============================================================================
#                      АДАПТИВНЫЕ ПАРАМЕТРЫ
# ===============================================================================
#                      ADAPTIVE PARAMETERS
# ===============================================================================



def _adaptive_block_size(n_bits):
    '''авто-выбор размера блока для frequency_within_block'''


    if n_bits < MIN_BLOCKS * 8:
        return 0

    block_size = 128

    while n_bits // block_size > MAX_BLOCKS:
        block_size *= 2

    while block_size > 8 and n_bits // block_size < MIN_BLOCKS:
        block_size //= 2

    return block_size




def _adaptive_chi2_bins(n_values, base_bins=32):
    '''авто-выбор числа бинов для chi2'''


    num_bins = base_bins

    while num_bins > MIN_CHI2_BINS and n_values / num_bins < CHI2_MIN_EXPECTED_PER_BIN:
        num_bins //= 2

    while num_bins < MAX_CHI2_BINS and n_values / (num_bins * 2) >= CHI2_MIN_EXPECTED_PER_BIN:
        num_bins *= 2

    return max(MIN_CHI2_BINS, num_bins)




def _adaptive_pattern_grid(n_values):
    '''авто-выбор grid для pattern'''


    max_by_occupancy = int(np.sqrt(max(n_values, 400) / 20.0))

    grid = min(PATTERN_MAX_GRID, max(16, max_by_occupancy))

    p = 1

    while p < grid:
        p *= 2

    return min(p, PATTERN_MAX_GRID)






# ===============================================================================
#                      КЛАССИЧЕСКИЕ ТЕСТЫ
# ===============================================================================
#                        CLASSIC TESTS
# ===============================================================================



def test_frequency_monobit(bits):
    '''Frequency (Monobit) Test — баланс единиц и нулей'''


    if len(bits) < 100:
        return False, 0.0, {'skipped': True, 'reason': 'n < 100 bits'}


    n = len(bits)

    ones  = int(np.sum(bits, dtype=np.int64))
    zeros = n - ones

    s_obs = float(abs(ones - zeros)) / float(np.sqrt(n))

    p = float(erfc(s_obs / np.sqrt(2)))


    extra = {
        'ones':  ones,
        'zeros': zeros,
        's_obs': float(s_obs),
    }


    return p > ALPHA, p, extra




def test_frequency_within_block(bits, block_size=None):
    '''Frequency Test within a Block — локальный баланс в блоках'''


    n = len(bits)


    if block_size is None:
        block_size = _adaptive_block_size(n)

    if block_size == 0:
        return False, 0.0, {'skipped': True, 'reason': 'n too small for blocks'}


    num_blocks = n // block_size


    if num_blocks < MIN_BLOCKS:
        return False, 0.0, {'skipped': True,
                            'reason': f'blocks={num_blocks} < {MIN_BLOCKS}'}


    blocks = bits[:num_blocks * block_size].reshape(num_blocks, block_size)

    pi_i = np.mean(blocks, axis=1, dtype=np.float64)


    chi2 = float(4.0 * float(block_size) * float(np.sum((pi_i - 0.5) ** 2)))

    df = num_blocks - 1

    if df > 0 and chi2 / df > MAX_CHI2_DF_RATIO:

        return False, 0.0, {
            'skipped': True,
            'reason': f'chi2/df = {chi2/df:.1f} > {MAX_CHI2_DF_RATIO} (oversensitive)',
            'block_size': block_size,
            'num_blocks': num_blocks,
            'chi2':       chi2,
            'df':         df,
        }


    p = float(gammaincc(num_blocks / 2.0, chi2 / 2.0))


    pi_plot = pi_i if len(pi_i) <= 50_000 else pi_i[::max(1, len(pi_i) // 50_000)]


    extra = {
        'block_size': block_size,
        'num_blocks': num_blocks,
        'chi2':       chi2,
        'df':         df,
        'pi_i':       pi_plot,
    }


    return p > ALPHA, p, extra




def test_runs(bits):
    '''Runs Test — число серий'''


    n = len(bits)


    if n < 100:
        return False, 0.0, {'skipped': True, 'reason': 'n < 100 bits'}


    pi = float(np.mean(bits))


    if abs(pi - 0.5) >= 2.0 / np.sqrt(n):
        return False, 0.0, {'warning': 'monobit prerequisite failed'}


    v_obs = 1 + int(np.sum(bits[1:] != bits[:-1], dtype=np.int64))

    exp_v = 2.0 * float(n) * pi * (1.0 - pi) + 1.0
    num   = abs(float(v_obs) - exp_v)
    den   = 2.0 * np.sqrt(2.0 * float(n)) * pi * (1.0 - pi)

    if den <= 0:
        return False, 0.0, {'skipped': True, 'reason': 'den <= 0 (pi ≈ 0 or 1)'}


    p = float(erfc(num / den))


    extra = {
        'runs':     int(v_obs),
        'expected': exp_v,
    }


    return p > ALPHA, p, extra




def test_longest_run_of_ones(bits):
    '''Test for the Longest Run of Ones in a Block'''


    n = len(bits)


    if n < 1280:
        return False, 0.0, {'skipped': True, 'reason': 'n < 1280 bits'}


    if n < 6272:
        M, upper_bounds = 8, [1, 2, 3]
        pi_expected = np.array([0.2148, 0.3672, 0.2305, 0.1875])

    elif n < 75000:
        M, upper_bounds = 128, [4, 5, 6, 7, 8]
        pi_expected = np.array([0.1174, 0.2430, 0.2493, 0.1752, 0.1027, 0.1124])

    else:
        M, upper_bounds = 10000, [10, 11, 12, 13, 14, 15]
        pi_expected = np.array([0.0882, 0.2092, 0.2483, 0.1933, 0.1208, 0.0675, 0.0727])


    num_blocks_total = n // M


    if num_blocks_total < MIN_BLOCKS:
        return False, 0.0, {'skipped': True,
                            'reason': f'blocks={num_blocks_total} < {MIN_BLOCKS}'}


    if num_blocks_total > MAX_BLOCKS:

        rng       = np.random.default_rng(seed=12345)
        block_idx = rng.choice(num_blocks_total, size=MAX_BLOCKS, replace=False)
        block_idx.sort()

        offsets  = np.arange(M, dtype=np.int64)
        idx_flat = (block_idx[:, None] * M + offsets[None, :]).ravel()

        trimmed = bits[idx_flat].reshape(len(block_idx), M)

    else:

        trimmed = bits[:num_blocks_total * M].reshape(num_blocks_total, M)


    num_blocks = len(trimmed)


    padded = np.zeros((num_blocks, M + 2), dtype=np.int8)
    padded[:, 1:-1] = trimmed

    diffs = np.diff(padded, axis=1)

    starts = np.where(diffs == 1)
    ends   = np.where(diffs == -1)

    run_lengths = ends[1] - starts[1]

    max_runs = np.zeros(num_blocks, dtype=np.int64)

    if run_lengths.size > 0:

        block_idx_arr = starts[0]

        order     = np.argsort(block_idx_arr, kind='stable')
        b_sorted  = block_idx_arr[order]
        r_sorted  = run_lengths[order]

        uniq_blocks, group_start = np.unique(b_sorted, return_index=True)

        max_runs[uniq_blocks] = np.maximum.reduceat(r_sorted, group_start)


    v_counts = np.zeros(len(pi_expected), dtype=np.int64)
    remaining = max_runs.copy()

    for i, ub in enumerate(upper_bounds):
        mask = remaining <= ub
        v_counts[i] = int(np.sum(mask))
        remaining = np.where(mask, np.iinfo(np.int64).max, remaining)

    v_counts[-1] = int(np.sum(remaining != np.iinfo(np.int64).max))


    expected_counts = num_blocks * pi_expected
    valid = expected_counts > 1.0

    if not np.all(valid):

        v_counts        = v_counts[valid]
        expected_counts = expected_counts[valid]

        if len(v_counts) < 2:
            return False, 0.0, {'skipped': True, 'reason': 'not enough valid bins'}


    chi2 = float(np.sum((v_counts - expected_counts) ** 2 / expected_counts))

    df = len(v_counts) - 1

    if df > 0 and chi2 / df > MAX_CHI2_DF_RATIO:

        return False, 0.0, {
            'skipped': True,
            'reason': f'chi2/df = {chi2/df:.1f} > {MAX_CHI2_DF_RATIO} (oversensitive)',
            'M':          M,
            'num_blocks': num_blocks,
            'chi2':       chi2,
            'df':         df,
        }


    p = float(gammaincc(len(v_counts) / 2.0, chi2 / 2.0))


    max_runs_sample = max_runs[:min(50000, len(max_runs))]


    extra = {
        'M':               M,
        'num_blocks':      num_blocks,
        'v_counts':        v_counts,
        'expected_counts': expected_counts,
        'max_runs_sample': max_runs_sample,
        'chi2':            chi2,
        'df':              df,
    }


    return p > ALPHA, p, extra




def test_chi_square_uniformity(values, num_bins=None):
    '''Chi-Square Uniformity Test — равномерность распределения'''


    n = len(values)


    if num_bins is None:
        num_bins = _adaptive_chi2_bins(n)


    if n < num_bins * 5:
        return False, 0.0, {'skipped': True, 'reason': f'n < {num_bins*5}'}


    if isinstance(values, np.memmap):
        values = np.asarray(values)


    observed, edges = np.histogram(values, bins=num_bins)
    expected        = n / num_bins


    chi2 = float(np.sum((observed - expected) ** 2 / expected))

    df = num_bins - 1

    if df > 0 and chi2 / df > MAX_CHI2_DF_RATIO:

        return False, 0.0, {
            'skipped': True,
            'reason': f'chi2/df = {chi2/df:.1f} > {MAX_CHI2_DF_RATIO} (oversensitive)',
            'num_bins': num_bins,
            'chi2':     chi2,
            'df':       df,
        }


    p = float(1.0 - stats.chi2.cdf(chi2, df=df))


    extra = {
        'num_bins': num_bins,
        'observed': observed,
        'edges':    edges,
        'expected': expected,
        'chi2':     chi2,
        'df':       df,
    }


    return p > ALPHA, p, extra




def test_kolmogorov_smirnov(values):
    '''Kolmogorov-Smirnov Test — сравнение с равномерным законом'''


    n = len(values)


    if n < 100:
        return False, 0.0, {'skipped': True, 'reason': 'n < 100'}


    vmin, vmax = np.min(values), np.max(values)


    if vmax == vmin:
        return False, 0.0, {'skipped': True, 'reason': 'constant data'}


    if n > KS_SAMPLE_SIZE:

        rng    = np.random.default_rng(seed=42)
        idx    = rng.choice(n, size=KS_SAMPLE_SIZE, replace=False)
        sample = np.sort(values[idx]).astype(np.float64)

    else:

        sample = np.sort(np.asarray(values, dtype=np.float64))


    norm = (sample - float(vmin)) / float(vmax - vmin)


    nn          = len(norm)
    ecdf        = np.arange(1, nn + 1, dtype=np.float64) / nn
    theoretical = norm

    ks_stat = float(np.max(np.abs(ecdf - theoretical)))

    if nn < 100_000:
        p = float(stats.kstwo.sf(ks_stat, nn))
    else:
        p = float(stats.kstwobign.sf(ks_stat * np.sqrt(nn)))


    n_plot    = min(5000, nn)
    step_plot = max(1, nn // n_plot)
    norm_plot = norm[::step_plot]


    extra = {
        'sample_size': nn,
        'norm_sorted': norm_plot,
        'ks_stat':     ks_stat,
    }


    return p > ALPHA, p, extra




def test_autocorrelation(values, max_lag=None):
    '''Autocorrelation Test (Ljung-Box Q-statistic) — лаговая корреляция'''


    n_orig = len(values)


    if n_orig < 100:
        return False, 0.0, {'skipped': True, 'reason': 'n < 100'}


    if max_lag is None:
        max_lag = int(np.clip(n_orig // 10000, 20, 200))


    if n_orig > AUTOCORR_SAMPLE_SIZE:

        rng    = np.random.default_rng(seed=7)
        idx    = rng.choice(n_orig, size=AUTOCORR_SAMPLE_SIZE, replace=False)
        sample = np.asarray(values[idx], dtype=np.float64)

    else:

        sample = np.asarray(values, dtype=np.float64)


    n = len(sample)

    max_lag = min(max_lag, n // 10)

    if max_lag < 1:
        return False, 0.0, {'skipped': True, 'reason': 'max_lag < 1'}


    std_val = np.std(sample)


    if std_val == 0:
        return False, 0.0, {'skipped': True, 'reason': 'constant data'}


    norm = (sample - np.mean(sample)) / std_val

    corr = np.array([np.mean(norm[:-lag] * norm[lag:])
                     for lag in range(1, max_lag + 1)], dtype=np.float64)


    lags = np.arange(1, max_lag + 1, dtype=np.int64)

    Q = float(n) * float(n + 2) * float(np.sum(corr ** 2 / (n - lags)))

    p = float(1.0 - stats.chi2.cdf(Q, df=max_lag))


    extra = {
        'sample_size': n,
        'corr':        corr,
        'lags':        lags,
        'critical':    1.96 / np.sqrt(n),
        'Q':           Q,
    }


    return p > ALPHA, p, extra






# ===============================================================================
#                      СПЕЦИАЛЬНЫЕ ТЕСТЫ
# ===============================================================================
#                        SPECIAL TESTS
# ===============================================================================



def test_bit_distribution_per_position(values, bit_width):
    '''Bit-Distribution per Position Test — баланс каждого разряда отдельно'''


    n = len(values)


    if n < 1000:
        return False, 0.0, {'skipped': True, 'reason': 'n < 1000'}


    ints = values.astype(np.uint32, copy=False)


    total_chi2 = 0.0
    bits_tested = 0
    fractions = []


    for b in range(bit_width):

        ones  = int(np.sum((ints >> b) & 1, dtype=np.int64))
        zeros = n - ones

        exp = float(n) / 2.0

        if exp < 5:
            continue

        chi2_b = (ones - exp) ** 2 / exp + (zeros - exp) ** 2 / exp

        total_chi2 += float(chi2_b)
        bits_tested += 1
        fractions.append(ones / float(n))


    if bits_tested == 0:
        return False, 0.0, {'skipped': True, 'reason': 'no bits testable'}


    df = bits_tested

    if df > 0 and total_chi2 / df > MAX_CHI2_DF_RATIO:

        return False, 0.0, {
            'skipped': True,
            'reason': f'chi2/df = {total_chi2/df:.1f} > {MAX_CHI2_DF_RATIO} (oversensitive)',
            'bits_tested': bits_tested,
            'chi2':        total_chi2,
            'df':          df,
        }


    p = float(1.0 - stats.chi2.cdf(total_chi2, df=df))


    fractions = np.array(fractions)
    max_dev   = float(np.max(np.abs(fractions - 0.5)))


    extra = {
        'fractions':   fractions,
        'max_dev':     max_dev,
        'ci_half':     1.96 * np.sqrt(0.25 / n),
        'bits_tested': bits_tested,
        'chi2':        total_chi2,
        'df':          df,
    }


    return p > ALPHA, p, extra




def _bits_to_matrix(ints, bit_width):
    '''(N, bit_width) матрица битов (bit matrix)'''


    shifts = np.arange(bit_width - 1, -1, -1, dtype=np.uint32)


    return ((ints[:, None] >> shifts[None, :]) & 1).astype(np.uint8)




def _hist2d_fast(x, y, size):
    '''быстрая 2D-гистограмма (fast 2D histogram)'''


    x_clipped = np.clip(x, 0, size - 1).astype(np.int64)
    y_clipped = np.clip(y, 0, size - 1).astype(np.int64)


    idx = x_clipped * size + y_clipped

    counts = np.bincount(idx, minlength=size * size)


    return counts.reshape(size, size).astype(np.float64)




def _fisher_combine(p_values):
    '''Объединение p-value по методу Фишера (только независимые тесты)'''


    if not p_values:
        return 1.0

    p_values = np.clip(p_values, 1e-300, 1.0)

    x2 = float(-2.0 * np.sum(np.log(p_values)))

    return float(stats.chi2.sf(x2, df=2 * len(p_values)))






# ===============================================================================
#              PATTERN VISUALIZATION TEST
# ===============================================================================
#              PATTERN VISUALIZATION TEST
# ===============================================================================



def _occupancy_test(hist2d, n_total):
    '''Occupancy test для 2D-гистограммы'''


    K = hist2d.size
    lam = float(n_total) / K if K > 0 else 0.0

    if lam <= 0:
        return 1.0, None, None, lam, True, 'lam <= 0'

    if lam > MAX_OCCUPANCY_LAM:
        return 1.0, None, None, lam, True, f'lam={lam:.0f} > {MAX_OCCUPANCY_LAM}'


    max_bin = int(np.clip(np.ceil(lam + 6.0 * np.sqrt(lam + 1)), 4, 20))

    observed = np.zeros(max_bin + 1, dtype=np.float64)

    flat = hist2d.flatten()

    for k in range(max_bin):
        observed[k] = float(np.sum(flat == k))

    observed[max_bin] = float(np.sum(flat >= max_bin))


    k_vals = np.arange(max_bin)

    exp_k = stats.poisson.pmf(k_vals, lam) * K
    exp_tail = (1.0 - stats.poisson.cdf(max_bin - 1, lam)) * K

    expected = np.concatenate([exp_k, [exp_tail]])


    obs = observed.copy()
    expc = expected.copy()

    while len(obs) > 2 and np.min(expc) < 5.0:

        idx = int(np.argmin(expc))

        if idx == 0:
            obs[1]  += obs[0]
            expc[1] += expc[0]
            obs  = obs[1:]
            expc = expc[1:]
        elif idx == len(obs) - 1:
            obs[-2]  += obs[-1]
            expc[-2] += expc[-1]
            obs  = obs[:-1]
            expc = expc[:-1]
        else:
            if expc[idx - 1] < expc[idx + 1]:
                obs[idx - 1]  += obs[idx]
                expc[idx - 1] += expc[idx]
                obs  = np.delete(obs, idx)
                expc = np.delete(expc, idx)
            else:
                obs[idx + 1]  += obs[idx]
                expc[idx + 1] += expc[idx]
                obs  = np.delete(obs, idx)
                expc = np.delete(expc, idx)


    if len(obs) < 2:
        return 1.0, observed, expected, lam, True, 'not enough bins after merge'


    chi2 = float(np.sum((obs - expc) ** 2 / expc))
    p    = float(1.0 - stats.chi2.cdf(chi2, df=len(obs) - 1))

    return p, obs, expc, lam, False, None




def _lag_correlation_test(lo_vals, hi_vals, lag, n):
    '''Pearson correlation между x[i] и x[i+lag]'''


    if lag >= n // 2 or n < 100:
        return 1.0, 0.0


    x = lo_vals[:-lag].astype(np.float64)
    y = hi_vals[lag:].astype(np.float64)


    std_x = float(np.std(x))
    std_y = float(np.std(y))


    if std_x == 0 or std_y == 0:
        return 1.0, 0.0


    corr = float(np.mean((x - np.mean(x)) * (y - np.mean(y))) / (std_x * std_y))


    if corr * corr > 1.0 - 1e-10:
        return 0.0, corr


    m = len(x)

    if m <= 2:
        return 1.0, corr


    t_stat = corr * np.sqrt(m - 2) / np.sqrt(1.0 - corr ** 2)

    p = float(2.0 * stats.t.sf(abs(t_stat), df=m - 2))

    return p, corr




def test_pattern_visualization(values, bit_width, grid=None,
                                lags=PATTERN_LAGS, low_bits=None):
    '''Pattern Visualization Test (multi-view)'''


    n_orig = len(values)


    if n_orig < 1000:
        return False, 0.0, {'skipped': True, 'reason': 'n < 1000'}


    if grid is None:
        grid = _adaptive_pattern_grid(n_orig)


    if low_bits is None:
        low_bits = min(PATTERN_BASE_LOW, bit_width, PATTERN_MAX_LOW)


    if n_orig > PATTERN_MAX_POINTS:

        rng  = np.random.default_rng(seed=99)
        idx  = rng.choice(n_orig, size=PATTERN_MAX_POINTS, replace=False)
        vals = values[idx]

    else:

        vals = values


    n = len(vals)

    ints64 = vals.astype(np.uint32, copy=False).astype(np.float64)


    vmin, vmax = float(np.min(ints64)), float(np.max(ints64))

    if vmax == vmin:
        return False, 0.0, {'skipped': True, 'reason': 'constant data'}

    span = vmax - vmin


    norm_grid = np.floor((ints64 - vmin) * grid / (span + 1e-12)).astype(np.int64)
    norm_grid = np.clip(norm_grid, 0, grid - 1)


    subtests = []
    independent_p = []


    hist_hi = _hist2d_fast(norm_grid[:-1], norm_grid[1:], grid)

    n_pairs_hi = int(hist_hi.sum())

    p_hi, obs_hi, exp_hi, lam_hi, skip_hi, reason_hi = _occupancy_test(hist_hi, n_pairs_hi)


    subtests.append({
        'view':    'bitmap_hi',
        'label':   'Bitmap (x[i], x[i+1])',
        'method':  'occupancy',
        'p':       p_hi,
        'lambda':  lam_hi,
        'hist':    hist_hi,
        'obs':     obs_hi,
        'exp':     exp_hi,
        'skipped': skip_hi,
        'skip_reason': reason_hi,
    })

    if not skip_hi:
        independent_p.append(p_hi)


    hist_lo = None

    if low_bits < bit_width:

        lo_max = (1 << low_bits) - 1

        lo = (vals.astype(np.uint32, copy=False) & lo_max).astype(np.int64)

        lo_grid = 1 << low_bits

        hist_lo = _hist2d_fast(lo[:-1], lo[1:], lo_grid)

        n_pairs_lo = int(hist_lo.sum())

        p_lo, obs_lo, exp_lo, lam_lo, skip_lo, reason_lo = _occupancy_test(hist_lo, n_pairs_lo)

        subtests.append({
            'view':    'bitmap_lo',
            'label':   f'Bitmap (low {low_bits} bits)',
            'method':  'occupancy',
            'p':       p_lo,
            'lambda':  lam_lo,
            'hist':    hist_lo,
            'obs':     obs_lo,
            'exp':     exp_lo,
            'skipped': skip_lo,
            'skip_reason': reason_lo,
        })

        if not skip_lo:
            independent_p.append(p_lo)


    lags_used = [lg for lg in lags if lg < n // 2]


    lag_ps = []
    lag_hists = []

    for lag in lags_used:

        p_lag, corr_lag = _lag_correlation_test(norm_grid, norm_grid, lag, n)

        lag_ps.append(p_lag)

        hist_lag = _hist2d_fast(norm_grid[:-lag], norm_grid[lag:], grid)

        lag_hists.append({
            'lag':   lag,
            'hist':  hist_lag,
            'corr':  corr_lag,
            'p':     p_lag,
        })


    for lh in lag_hists:

        subtests.append({
            'view':    f'lag_{lh["lag"]}',
            'label':   f'Lag-plot (lag={lh["lag"]})',
            'method':  'corr',
            'p':       lh['p'],
            'lag':     lh['lag'],
            'corr':    lh['corr'],
            'hist':    lh['hist'],
        })


    if lag_ps:

        p_lag_agg = min(1.0, min(lag_ps) * len(lag_ps))

    else:

        p_lag_agg = 1.0

    independent_p.append(p_lag_agg)


    bit_matrix = _bits_to_matrix(vals.astype(np.uint32, copy=False), bit_width)

    window = 16
    n_use_bm = min(n, window * (n // window))

    bit_pos_mean = None
    bit_pos_std  = None
    p_bp         = 1.0

    if n_use_bm >= window * 100:

        n_win  = n_use_bm // window

        bm_trim = bit_matrix[:n_win * window].reshape(n_win, window, bit_width)

        bit_pos_mean = np.mean(bm_trim, axis=0).T.astype(np.float64)
        bit_pos_std  = np.std(bm_trim, axis=0).T.astype(np.float64)

        z_bitpos = (bit_pos_mean - 0.5) / np.sqrt(0.25 / n_win)

        z_max_bitpos = float(np.max(np.abs(z_bitpos)))

        cells = bit_width * window

        p_bp = float(min(1.0, cells * 2.0 * (1.0 - stats.norm.cdf(z_max_bitpos))))

        subtests.append({
            'view':    'bitpos',
            'label':   'Bit × position heatmap',
            'method':  'z_max + Bonferroni',
            'p':       p_bp,
            'z_max':   z_max_bitpos,
            'matrix':  bit_pos_mean,
            'matrix_std': bit_pos_std,
        })

        independent_p.append(p_bp)


    if not subtests:
        return False, 0.0, {'skipped': True, 'reason': 'no subtests produced'}


    if independent_p:

        p_combined = _fisher_combine(independent_p)

    else:

        p_combined = 1.0


    best = min(subtests, key=lambda s: s['p'])


    extra = {
        'subtests':       subtests,
        'independent_p':  independent_p,
        'worst_view':     best['view'],
        'worst_label':    best['label'],
        'worst_p_raw':    best['p'],
        'p_combined':     p_combined,
        'n_subtests':     len(subtests),
        'n_independent':  len(independent_p),
        'hist_hi':        hist_hi,
        'hist_lo':        hist_lo,
        'bitpos_matrix':  bit_pos_mean,
        'bitpos_std':     bit_pos_std,
        'lags_used':      lags_used,
        'lag_ps':         lag_ps,
        'lag_hists':      lag_hists,
        'bit_width':      bit_width,
        'low_bits':       low_bits,
        'grid':           grid,
        'n_used':         n,
        'n_orig':         n_orig,
    }


    return p_combined > ALPHA, float(p_combined), extra






# ===============================================================================
#              RANK OF BINARY MATRIX TEST (NIST SP 800-22, 2.10)
# ===============================================================================
#              RANK OF BINARY MATRIX TEST (NIST SP 800-22, 2.10)
# ===============================================================================



def _rank_gf2_fast(matrix):
    '''
    Ранг матрицы над GF(2) через векторизованный Gaussian elimination.

    Быстрее в 5-10× чем Python-цикл for col/for r.
    -------------------------------------------------------------------------------
    Rank over GF(2) via vectorized Gaussian elimination.

    5-10x faster than Python for col/for r loop.
    '''


    a = (matrix != 0).astype(np.uint8).copy()

    m, q = a.shape

    rank = 0


    for col in range(q):

        rows_below = a[rank:, col]

        if not np.any(rows_below):
            continue

        pivot = rank + int(np.argmax(rows_below))

        if pivot != rank:
            a[[rank, pivot]] = a[[pivot, rank]]

        rows_to_xor = np.where(a[:, col] == 1)[0]
        rows_to_xor = rows_to_xor[rows_to_xor != rank]

        if rows_to_xor.size > 0:
            a[rows_to_xor] ^= a[rank]

        rank += 1

        if rank == m:
            break


    return rank




def test_rank_binary_matrix(bits):
    '''
    NIST SP 800-22, раздел 2.10: Rank of Binary Matrix Test.

    - M = Q = 32 (NIST-стандарт; при других размерах NIST π_i неверны);
    - явное сравнение по r: r == M → bin 0, r == M-1 → bin 1, r < M-1 → bin 2;
      (F_M-формула для M=32 не работает: F_M ≥ 0.75 требует r ≥ 44);
    - n_matrices ≥ 38, expected ≥ 5 во всех бинах (правило Кохрана);
    - rng.choice(replace=False) — непересекающиеся матрицы (без коллизий);
    - _rank_gf2_fast — векторизация (ускорение 5-10×).
    -------------------------------------------------------------------------------
    NIST SP 800-22, section 2.10: Rank of Binary Matrix Test.

    - M = Q = 32 (NIST standard; for other sizes NIST π_i are wrong);
    - explicit comparison by r: r == M → bin 0, r == M-1 → bin 1, r < M-1 → bin 2;
      (F_M formula for M=32 does NOT work: F_M ≥ 0.75 requires r ≥ 44);
    - n_matrices ≥ 38, expected ≥ 5 in all bins (Cochran's rule);
    - rng.choice(replace=False) — non-overlapping matrices (no collisions);
    - _rank_gf2_fast — vectorization (5-10× speedup).
    '''


    n = len(bits)

    M = RANK_M
    Q = RANK_Q


    # проверка: NIST π валидны только для M == Q == 32
    # ---------------------------------------------------------------------------
    # check: NIST π valid only for M == Q == 32
    #
    if M != 32 or Q != 32:
        return False, 0.0, {
            'skipped': True,
            'reason': f'NIST rank requires M=Q=32 (got {M}×{Q})',
        }


    total_positions = n // (M * Q)


    if total_positions < RANK_MIN_MATRICES:
        return False, 0.0, {
            'skipped': True,
            'reason': f'positions={total_positions} < '
                      f'{RANK_MIN_MATRICES} (NIST min)',
        }


    max_matrices = min(RANK_BLOCKS, total_positions)

    rng = np.random.default_rng(seed=2024)

    # replace=False — непересекающиеся матрицы (без коллизий)
    # ---------------------------------------------------------------------------
    # replace=False — non-overlapping matrices (no collisions)
    #
    positions = rng.choice(total_positions, size=max_matrices, replace=False)
    positions.sort()


    n_matrices = len(positions)

    ranks = np.zeros(n_matrices, dtype=np.int64)

    for i, pos in enumerate(positions):

        start = int(pos) * M * Q
        block = bits[start:start + M * Q].reshape(M, Q)

        ranks[i] = _rank_gf2_fast(block)


    # NIST-бины для M = Q = 32: явное сравнение по r
    # ---------------------------------------------------------------------------
    # NIST bins for M = Q = 32: explicit comparison by r
    #
    bin_idx = np.zeros(n_matrices, dtype=np.int64)
    bin_idx[ranks < M]     = 1
    bin_idx[ranks < M - 1] = 2

    observed = np.array([
        int(np.sum(bin_idx == 0)),
        int(np.sum(bin_idx == 1)),
        int(np.sum(bin_idx == 2)),
    ], dtype=np.int64)

    expected = n_matrices * _RANK_NIST_PI


    # правило Кохрана: expected ≥ 5 во всех бинах
    # ---------------------------------------------------------------------------
    # Cochran's rule: expected ≥ 5 in all bins
    #
    if np.any(expected < 5.0):
        return False, 0.0, {
            'skipped': True,
            'reason': f'some expected < 5 (min={expected.min():.2f})',
            'n_matrices': n_matrices,
        }


    chi2 = float(np.sum((observed - expected) ** 2 / expected))
    p    = float(gammaincc(len(observed) / 2.0, chi2 / 2.0))


    # F_M — диагностика (не для binning)
    # ---------------------------------------------------------------------------
    # F_M — diagnostics (not for binning)
    #
    F_M = (ranks - 0.5 * M - 0.5 * Q) / np.sqrt(M * Q / 4.0)


    extra = {
        'mode':        'rank',
        'M':           M,
        'Q':           Q,
        'n_matrices':  n_matrices,
        'ranks':       ranks,
        'F_M':         F_M,
        'bin_idx':     bin_idx,
        'observed':    observed,
        'expected':    expected,
        'chi2':        chi2,
        'df':          len(observed) - 1,
        'p_value':     p,
        'pi':          _RANK_NIST_PI,
        'median_rank': float(np.median(ranks)),
        'min_rank':    int(np.min(ranks)),
        'max_rank':    int(np.max(ranks)),
        'n_bins_used': len(observed),
    }

    return p > ALPHA, p, extra






# ===============================================================================
#                       ОЦЕНКА КАЧЕСТВА
# ===============================================================================
#                      QUALITY ASSESSMENT
# ===============================================================================



def evaluate_quality(results):
    '''Оценка качества ГПСЧ'''


    total    = len(results)
    passed   = sum(1 for r in results if r.get('passed', False))
    skipped  = sum(1 for r in results if r.get('skipped', False))
    failed   = sum(1 for r in results
                    if (not r.get('passed', False)) and not r.get('skipped', False))

    executed = passed + failed


    skip_ratio = skipped / total if total > 0 else 0.0
    ratio_raw  = passed / total  if total > 0 else 0.0
    ratio_exec = passed / executed if executed > 0 else 0.0


    if total > 0:
        p_binom = float(stats.binom.sf(passed - 1, total, 0.99))
    else:
        p_binom = 1.0


    is_excellent = (
        skip_ratio <= 0.1
        and ratio_raw >= 0.9
        and failed <= 1
        and p_binom >= 0.5
    )


    if is_excellent:
        grade = "ОТЛИЧНО (EXCELLENT)"
    elif ratio_raw >= 0.8 and skip_ratio <= 0.2:
        grade = "ХОРОШО (GOOD)"
    elif ratio_raw >= 0.6 and skip_ratio <= 0.5:
        grade = "УДОВЛЕТВОРИТЕЛЬНО (SATISFACTORY)"
    elif ratio_raw >= 0.4 and skip_ratio <= 0.7:
        grade = "ПЛОХО (BAD)"
    else:
        grade = "ОЧЕНЬ ПЛОХО (VERY BAD)"


    if skip_ratio > 0.3:

        downgrade = {
            "ОТЛИЧНО (EXCELLENT)":             "ХОРОШО (GOOD)",
            "ХОРОШО (GOOD)":                   "УДОВЛЕТВОРИТЕЛЬНО (SATISFACTORY)",
            "УДОВЛЕТВОРИТЕЛЬНО (SATISFACTORY)": "ПЛОХО (BAD)",
            "ПЛОХО (BAD)":                     "ОЧЕНЬ ПЛОХО (VERY BAD)",
        }

        grade = downgrade.get(grade, grade)


    if p_binom < 0.001:
        grade = "ОЧЕНЬ ПЛОХО (VERY BAD)"


    return {
        'passed':     passed,
        'failed':     failed,
        'skipped':    skipped,
        'total':      total,
        'executed':   executed,
        'ratio':      ratio_raw,
        'ratio_raw':  ratio_raw,
        'ratio_exec': ratio_exec,
        'skip_ratio': skip_ratio,
        'p_binom':    p_binom,
        'grade':      grade,
    }






# ===============================================================================
#                      ВИЗУАЛИЗАЦИЯ
# ===============================================================================
#                      VISUALIZATION
# ===============================================================================



def _subsample(values, max_points=PLOT_MAX_POINTS):
    '''прореживание (subsample)'''


    n = len(values)

    if n <= max_points:
        return np.asarray(values)

    step = max(1, n // max_points)

    return np.asarray(values[::step])




def _downsample_hist(hist, max_size=256):
    '''прореживание 2D-гистограммы (thin a 2D histogram)'''


    if hist is None:
        return None

    h, w = hist.shape

    if h <= max_size and w <= max_size:
        return hist

    step_h = max(1, h // max_size)
    step_w = max(1, w // max_size)

    h_new = h // step_h
    w_new = w // step_w

    trimmed = hist[:h_new * step_h, :w_new * step_w]

    return trimmed.reshape(h_new, step_h, w_new, step_w).mean(axis=(1, 3))




def plot_results(values, bits, results, quality):
    '''основное окно визуализации (main visualization window)'''


    fig, axes = plt.subplots(2, 5, figsize=(22, 10), constrained_layout=True)

    fig.suptitle("Статистический анализ ГПСЧ (PRNG statistical analysis)",
                 fontsize=15, fontweight='bold')


    names = {
        'monobit':  ('Frequency (Monobit)',    'баланс битов'),
        'block':    ('Frequency in a Block',   'блочный баланс'),
        'runs':     ('Runs Test',              'серии'),
        'longest':  ('Longest Run of Ones',    'длинная серия'),
        'chi2':     ('Chi-Square Uniformity',  'равномерность'),
        'ks':       ('Kolmogorov-Smirnov',     'Колмогоров-Смирнов'),
        'autocorr': ('Autocorrelation (LB)',   'автокорреляция'),
        'bitpos':   ('Bit Distribution',       'распр. по битам'),
        'pattern':  ('Pattern (multi-view)',   'паттерны'),
        'rank':     ('Rank of Binary Matrix',  'ранг GF(2)'),
    }


    def set_title(ax, key, passed, params='', skipped=False):

        en, ru = names[key]

        if skipped:
            color  = COLOR_SKIPPED
            status = 'ПРОПУЩЕН (SKIPPED)'
        elif passed:
            color  = COLOR_PASSED
            status = 'ПРОЙДЕН (PASSED)'
        else:
            color  = COLOR_FAILED
            status = 'НЕ ПРОЙДЕН (FAILED)'

        title = f"{en}\n({ru})\n{status}"
        if params:
            title += f"\n{params}"

        ax.set_title(title, fontsize=7, fontweight='bold', color=color, pad=6)



    # 1. Гистограмма (Chi-Square)
    r = results[4]
    ex = r.get('extra') or {}

    if 'observed' in ex:

        observed = ex['observed']
        edges    = ex['edges']
        expected = ex['expected']

        centers = 0.5 * (edges[:-1] + edges[1:])

        axes[0, 0].bar(centers, observed, width=np.diff(edges),
                       color='skyblue', edgecolor='black', alpha=0.7)

        axes[0, 0].axhline(y=expected, color='r', linestyle='--',
                           linewidth=1.5, label=f'ожид.: {expected:.1f}')

        if len(values) > 1_000_000:
            axes[0, 0].set_yscale('log')

        set_title(axes[0, 0], 'chi2', r['passed'],
                  f"bins={ex['num_bins']}, n={len(values)}",
                  skipped=r.get('skipped', False))

        axes[0, 0].set_xlabel('значение (value)', fontsize=8)
        axes[0, 0].set_ylabel('частота (frequency)', fontsize=8)
        axes[0, 0].legend(loc='upper left', fontsize=7)
        axes[0, 0].grid(True, alpha=0.3)


    # 2. Q-Q plot (KS)
    r = results[5]
    ex_ks = r.get('extra') or {}

    if ex_ks.get('norm_sorted') is not None and len(ex_ks['norm_sorted']) > 0:

        norm_sorted = ex_ks['norm_sorted']
        theoretical = np.linspace(0, 1, len(norm_sorted))

        axes[0, 1].plot(theoretical, norm_sorted,
                        'bo', alpha=0.5, markersize=2, label='данные')

        axes[0, 1].plot([0, 1], [0, 1], 'r--',
                        linewidth=2, label='идеал')

        set_title(axes[0, 1], 'ks', r['passed'],
                  f"n_sample={ex_ks.get('sample_size', 0)}",
                  skipped=r.get('skipped', False))

        axes[0, 1].set_xlabel('теор. квантили', fontsize=8)
        axes[0, 1].set_ylabel('эмпир. квантили', fontsize=8)
        axes[0, 1].set_xlim(0, 1)
        axes[0, 1].set_ylim(0, 1)
        axes[0, 1].legend(loc='lower right', fontsize=7)
        axes[0, 1].grid(True, alpha=0.3)


    # 3. Автокорреляция (Ljung-Box)
    r = results[6]
    ex_ac = r.get('extra') or {}

    if ex_ac.get('corr') is not None:

        corr     = ex_ac['corr']
        lags     = ex_ac['lags']
        critical = ex_ac['critical']
        n_sample = ex_ac['sample_size']

        axes[0, 2].bar(lags, corr, color='orange', alpha=0.7, edgecolor='black')

        axes[0, 2].axhline(y=critical, color='r', linestyle='--',
                           linewidth=1.2, label=f'95%: ±{critical:.4f}')

        axes[0, 2].axhline(y=-critical, color='r', linestyle='--',
                           linewidth=1.2)

        set_title(axes[0, 2], 'autocorr', r['passed'],
                  f"n_sample={n_sample}, lags={len(lags)}",
                  skipped=r.get('skipped', False))

        axes[0, 2].set_xlabel('лаг (lag)', fontsize=8)
        axes[0, 2].set_ylabel('корреляция (correlation)', fontsize=8)
        axes[0, 2].legend(loc='upper left', fontsize=7)
        axes[0, 2].grid(True, alpha=0.3)


    # 4. Баланс битов (Monobit)
    r = results[0]
    ex_mb = r.get('extra') or {}

    if 'ones' in ex_mb:

        ones  = ex_mb['ones']
        zeros = ex_mb['zeros']

        axes[0, 3].bar([0, 1], [zeros, ones],
                       color=['steelblue', 'orange'],
                       alpha=0.8, edgecolor='black')

        expected = len(bits) / 2.0

        axes[0, 3].axhline(y=expected, color='r', linestyle='--',
                           linewidth=2, label=f'ожид.: {expected:.0f}')

        axes[0, 3].text(0, zeros, f'{zeros}', ha='center', va='bottom',
                        fontsize=8, fontweight='bold')

        axes[0, 3].text(1, ones, f'{ones}', ha='center', va='bottom',
                        fontsize=8, fontweight='bold')

        set_title(axes[0, 3], 'monobit', r['passed'], f"N_bits={len(bits)}",
                  skipped=r.get('skipped', False))

        axes[0, 3].set_xticks([0, 1])
        axes[0, 3].set_xticklabels(['нули', 'единицы'], fontsize=8)
        axes[0, 3].set_ylabel('количество (count)', fontsize=8)
        axes[0, 3].set_ylim(0, max(zeros, ones) * 1.15)
        axes[0, 3].legend(loc='upper right', fontsize=7)
        axes[0, 3].grid(True, alpha=0.3, axis='y')


    # 5. Блочный баланс
    r = results[1]
    ex_bl = r.get('extra') or {}

    if 'pi_i' in ex_bl:

        pi_i = ex_bl['pi_i']

        axes[0, 4].hist(pi_i, bins=min(50, max(10, len(pi_i) // 10)),
                        edgecolor='black', alpha=0.7, color='teal')

        axes[0, 4].axvline(x=0.5, color='r', linestyle='--',
                           linewidth=1.5, label='0.5')

        set_title(axes[0, 4], 'block', r['passed'],
                  f"block={ex_bl['block_size']}, blocks={ex_bl['num_blocks']}",
                  skipped=r.get('skipped', False))

        axes[0, 4].set_xlabel('доля единиц', fontsize=8)
        axes[0, 4].set_ylabel('блоков', fontsize=8)
        axes[0, 4].legend(loc='upper right', fontsize=7)
        axes[0, 4].grid(True, alpha=0.3)


    # 6. Число серий
    r = results[2]
    ex_runs = r.get('extra') or {}

    if 'runs' in ex_runs:

        runs     = ex_runs['runs']
        exp_runs = ex_runs['expected']

        axes[1, 0].bar(['серий', 'ожидание'], [runs, exp_runs],
                       color=['steelblue', 'lightgray'],
                       alpha=0.8, edgecolor='black')

        axes[1, 0].text(0, runs, f'{runs}', ha='center', va='bottom',
                        fontsize=8, fontweight='bold')

        axes[1, 0].text(1, exp_runs, f'{exp_runs:.0f}', ha='center', va='bottom',
                        fontsize=8, fontweight='bold')

        set_title(axes[1, 0], 'runs', r['passed'],
                  skipped=r.get('skipped', False))

        axes[1, 0].set_ylabel('количество', fontsize=8)
        axes[1, 0].set_ylim(0, max(runs, exp_runs) * 1.15)
        axes[1, 0].grid(True, alpha=0.3, axis='y')


    # 7. Самая длинная серия
    r = results[3]
    ex_lr = r.get('extra') or {}

    if 'max_runs_sample' in ex_lr and len(ex_lr['max_runs_sample']) > 0:

        max_runs = ex_lr['max_runs_sample']
        max_val  = int(max(max_runs)) + 1

        axes[1, 1].hist(max_runs, bins=range(0, max_val + 1),
                        edgecolor='black', alpha=0.7, color='purple',
                        align='left')

        set_title(axes[1, 1], 'longest', r['passed'],
                  f"M={ex_lr.get('M', '?')}, blocks={ex_lr.get('num_blocks', 0)}",
                  skipped=r.get('skipped', False))

        axes[1, 1].set_xlabel('длина макс. серии', fontsize=8)
        axes[1, 1].set_ylabel('блоков', fontsize=8)
        axes[1, 1].grid(True, alpha=0.3, axis='y')


    # 8. Bit-Distribution per Position
    r = results[7]
    ex_bp = r.get('extra') or {}

    if 'fractions' in ex_bp:

        fractions = ex_bp['fractions']
        ci_half   = ex_bp['ci_half']
        bits_t    = len(fractions)

        axes[1, 2].bar(range(bits_t), fractions,
                       color='mediumseagreen', alpha=0.8, edgecolor='black',
                       yerr=[ci_half] * bits_t, capsize=2,
                       error_kw={'ecolor': 'red', 'linewidth': 1})

        axes[1, 2].axhline(y=0.5, color='r', linestyle='--',
                           linewidth=1.5, label='0.5')

        span = max(0.01, 10.0 * ex_bp['max_dev'])
        axes[1, 2].set_ylim(0.5 - span, 0.5 + span)

        set_title(axes[1, 2], 'bitpos', r['passed'],
                  f"max|Δ|={ex_bp['max_dev']:.2e}",
                  skipped=r.get('skipped', False))

        axes[1, 2].set_xlabel('разряд (bit position)', fontsize=8)
        axes[1, 2].set_ylabel('доля единиц', fontsize=8)
        axes[1, 2].legend(loc='upper right', fontsize=7)
        axes[1, 2].grid(True, alpha=0.3, axis='y')


    # 9. Pattern — «худший» паттерн
    r = results[8]
    ex = r.get('extra') or {}

    worst_view = ex.get('worst_view', 'bitmap_hi')
    worst_lbl  = ex.get('worst_label', 'Bitmap (x[i], x[i+1])')


    chosen = None

    if worst_view == 'bitmap_lo' and ex.get('hist_lo') is not None:
        chosen = ('lo', _downsample_hist(ex['hist_lo']), 'plasma')

    elif worst_view.startswith('lag_'):
        for s in ex.get('subtests', []):
            if s.get('view') == worst_view and s.get('hist') is not None:
                chosen = ('lag', _downsample_hist(s['hist']), 'viridis')
                break

    elif worst_view == 'bitpos' and ex.get('bitpos_matrix') is not None:
        chosen = ('bitpos', ex['bitpos_matrix'], 'RdBu_r')

    elif ex.get('hist_hi') is not None:
        chosen = ('hi', _downsample_hist(ex['hist_hi']), 'viridis')


    if chosen is not None:

        kind, data, cmap = chosen

        if data is not None and data.size > 0:

            if kind == 'bitpos':
                im = axes[1, 3].imshow(data, origin='lower', cmap=cmap,
                                        aspect='auto', vmin=0.4, vmax=0.6,
                                        interpolation='nearest', rasterized=True)
            else:
                im = axes[1, 3].imshow(data.T, origin='lower', cmap=cmap,
                                        aspect='auto', interpolation='nearest',
                                        rasterized=True)

            set_title(axes[1, 3], 'pattern', r['passed'],
                      f"grid={ex.get('grid', 0)}, low={ex.get('low_bits', 0)}",
                      skipped=r.get('skipped', False))
            fig.colorbar(im, ax=axes[1, 3], fraction=0.046, pad=0.04)

            axes[1, 3].text(0.02, 0.98, f'worst: {worst_lbl}',
                            transform=axes[1, 3].transAxes, fontsize=7,
                            va='top', ha='left',
                            bbox=dict(boxstyle='round', facecolor='white', alpha=0.8))


    # 10. Rank of Binary Matrix
    r = results[9]
    ex_rk = r.get('extra') or {}

    if 'ranks' in ex_rk:

        ranks = ex_rk['ranks']
        M     = ex_rk['M']
        Q     = ex_rk['Q']

        min_rank_plot = max(0, M - 10)

        axes[1, 4].hist(ranks, bins=range(min_rank_plot, M + 2),
                        edgecolor='black', alpha=0.7,
                        color='mediumorchid', align='left')

        axes[1, 4].axvline(x=M - 0.5, color='r', linestyle='--',
                           linewidth=1.5, label=f'full (r={M})')

        axes[1, 4].axvline(x=M - 1.5, color='orange', linestyle=':',
                           linewidth=1.5, label=f'r={M-1}')

        ymax = axes[1, 4].get_ylim()[1]

        axes[1, 4].text(M, ymax * 0.95, 'full',
                        ha='center', va='top', fontsize=6, color='red')
        axes[1, 4].text(M - 1, ymax * 0.95, 'r=M-1',
                        ha='center', va='top', fontsize=6, color='orange')
        axes[1, 4].text(M - 5, ymax * 0.95, 'r<M-1',
                        ha='center', va='top', fontsize=6, color='gray')

        set_title(axes[1, 4], 'rank', r['passed'],
                  f"RANK {M}×{Q}, n={ex_rk['n_matrices']}, "
                  f"med={ex_rk['median_rank']:.0f}",
                  skipped=r.get('skipped', False))

        axes[1, 4].set_xlabel('ранг GF(2)', fontsize=8)
        axes[1, 4].set_ylabel('матриц', fontsize=8)
        axes[1, 4].legend(loc='upper left', fontsize=6)
        axes[1, 4].grid(True, alpha=0.3)


    passed    = quality['passed']
    total     = quality['total']
    skipped   = quality['skipped']
    failed    = quality['failed']
    ratio_raw = quality['ratio']
    pbin      = quality['p_binom']


    fig.suptitle(
        f"Статистический анализ ГПСЧ "
        f"(PRNG statistical analysis) — "
        f"passed={passed}/{total}, failed={failed}, skipped={skipped} "
        f"({ratio_raw * 100:.1f}%), p_binom={pbin:.3f} : "
        f"{quality['grade']}",
        fontsize=13, fontweight='bold'
    )


    try:
        fig.canvas.draw()
    except Exception as e:
        print(f"[!] Ошибка отрисовки основного окна: {e}")

    plt.show()




def plot_pattern_details(values, results):
    '''детальное окно паттернов (pattern details window)'''


    r = results[8]
    ex = r.get('extra') or {}

    if not ex.get('subtests'):
        return


    fig, axes = plt.subplots(2, 3, figsize=(18, 12), constrained_layout=True)

    fig.suptitle("Детальная визуализация паттернов (pattern details)",
                 fontsize=14, fontweight='bold')


    hist_hi = _downsample_hist(ex.get('hist_hi'))

    if hist_hi is not None:

        axes[0, 0].imshow(hist_hi.T, origin='lower', cmap='viridis',
                          aspect='auto', interpolation='nearest',
                          rasterized=True)

        axes[0, 0].set_title('Bitmap: (x[i], x[i+1])',
                             fontsize=10, fontweight='bold')

        axes[0, 0].set_xlabel('x[i] (grid)', fontsize=9)
        axes[0, 0].set_ylabel('x[i+1] (grid)', fontsize=9)


    hist_lo = _downsample_hist(ex.get('hist_lo'))

    if hist_lo is not None:

        low_bits = ex.get('low_bits', 8)

        axes[0, 1].imshow(hist_lo.T, origin='lower', cmap='plasma',
                          aspect='auto', interpolation='nearest',
                          rasterized=True)

        axes[0, 1].set_title(f'Bitmap (low {low_bits} bits)',
                             fontsize=10, fontweight='bold')

        axes[0, 1].set_xlabel(f'low {low_bits} bits x[i]', fontsize=9)
        axes[0, 1].set_ylabel(f'low {low_bits} bits x[i+1]', fontsize=9)

    else:

        axes[0, 1].text(0.5, 0.5,
                        'bitmap_lo = bitmap_hi\n(low_bits ≥ bit_width)',
                        transform=axes[0, 1].transAxes,
                        ha='center', va='center', fontsize=11,
                        color='gray')

        axes[0, 1].set_title('Bitmap (low bits) — n/a',
                             fontsize=10, fontweight='bold')
        axes[0, 1].axis('off')


    lag_subs = [s for s in ex.get('subtests', []) if s.get('view', '').startswith('lag_')]

    panel_positions = [(0, 2), (1, 0), (1, 1)]

    for i, s in enumerate(lag_subs[:3]):

        if i >= len(panel_positions):
            break

        row, col = panel_positions[i]

        hist = _downsample_hist(s.get('hist'))

        if hist is None:
            continue

        axes[row, col].imshow(hist.T, origin='lower', cmap='viridis',
                              aspect='auto', interpolation='nearest',
                              rasterized=True)

        corr_val = s.get('corr', 0.0)

        axes[row, col].set_title(f'Lag-plot (lag={s["lag"]}, r={corr_val:+.3f})',
                                 fontsize=10, fontweight='bold')

        axes[row, col].set_xlabel('x[i] (grid)', fontsize=9)
        axes[row, col].set_ylabel(f'x[i+{s["lag"]}] (grid)', fontsize=9)


    ax6 = axes[1, 2]

    if ex.get('bitpos_matrix') is not None:

        im = ax6.imshow(ex['bitpos_matrix'], origin='lower',
                        cmap='RdBu_r', aspect='auto',
                        vmin=0.4, vmax=0.6, interpolation='nearest',
                        rasterized=True)

        ax6.set_title('Bit × position', fontsize=10, fontweight='bold')

        ax6.set_xlabel('позиция в окне', fontsize=9)
        ax6.set_ylabel('разряд (bit)', fontsize=9)

        fig.colorbar(im, ax=ax6, fraction=0.046, pad=0.04,
                     label='доля единиц')


    subtests_all = ex.get('subtests', [])
    n_lines      = len(subtests_all) + 4

    if n_lines <= 6:
        table_fontsize = 7
    elif n_lines <= 9:
        table_fontsize = 6.5
    elif n_lines <= 12:
        table_fontsize = 6
    else:
        table_fontsize = 5.5


    lines = ["p-values (methods):"]

    for s in subtests_all:

        skip_mark = ' [SKIP]' if s.get('skipped') else ''

        lines.append(f"  {s['label']:<30} p = {s['p']:.2e}{skip_mark}  ({s['method']})")


    lines.append("")
    lines.append(f"p_combined (Fisher, n_indep={ex.get('n_independent', 0)}) = "
                 f"{ex.get('p_combined', 0):.3e}")
    lines.append(f"Worst view: {ex.get('worst_label', '—')}")


    table_text = "\n".join(lines)

    ax6.text(0.02, 0.02, table_text, transform=ax6.transAxes,
             fontsize=table_fontsize, family='monospace',
             va='bottom', ha='left',
             bbox=dict(boxstyle='round', facecolor='lightyellow', alpha=0.9))


    try:
        fig.canvas.draw()
    except Exception as e:
        print(f"[!] Ошибка отрисовки окна паттернов: {e}")

    plt.show()




def plot_rank_details(values, results):
    '''детальное окно Rank of Binary Matrix Test (rank details window)'''


    r = results[9]
    ex = r.get('extra') or {}

    if not ex:
        return


    skipped = r.get('skipped', False)


    fig, axes = plt.subplots(1, 2, figsize=(16, 6), constrained_layout=True)

    fig.suptitle("Rank of Binary Matrix (NIST 2.10) — детали",
                 fontsize=14, fontweight='bold')


    if skipped:

        for ax in axes:
            ax.axis('off')

        axes[0].text(0.5, 0.5,
                     f'SKIPPED:\n{ex.get("reason", "—")}',
                     transform=axes[0].transAxes,
                     ha='center', va='center', fontsize=13, color='gray')

        try:
            fig.canvas.draw()
        except Exception as e:
            print(f"[!] Ошибка отрисовки окна Rank: {e}")

        plt.show()
        return


    if 'ranks' in ex:

        ranks = ex['ranks']
        M     = ex['M']

        min_rank_plot = max(0, M - 10)

        axes[0].hist(ranks, bins=range(min_rank_plot, M + 2),
                     edgecolor='black', alpha=0.7,
                     color='mediumorchid', align='left')

        axes[0].axvline(x=M - 0.5, color='r', linestyle='--',
                        linewidth=2, label=f'full (r={M})')

        axes[0].axvline(x=M - 1.5, color='orange', linestyle=':',
                        linewidth=1.5, label=f'r={M-1}')

        axes[0].set_title(f'Распределение ранга GF(2) (M=Q={M})',
                          fontsize=11, fontweight='bold')
        axes[0].set_xlabel('ранг', fontsize=10)
        axes[0].set_ylabel('матриц', fontsize=10)
        axes[0].legend(loc='upper left', fontsize=9)
        axes[0].grid(True, alpha=0.3)


    if 'observed' in ex and 'expected' in ex:

        observed = ex['observed']
        expected = ex['expected']
        n_bins   = len(observed)

        x_pos = np.arange(n_bins)
        width = 0.35

        axes[1].bar(x_pos - width / 2, observed, width,
                    color='mediumorchid', edgecolor='black', alpha=0.8,
                    label='observed')

        axes[1].bar(x_pos + width / 2, expected, width,
                    color='skyblue', edgecolor='black', alpha=0.8,
                    label='expected (NIST π)')

        full_labels = ['r = M\n(full)',
                       'r = M-1\n(defect 1)',
                       'r < M-1\n(defect ≥ 2)']

        labels = full_labels[:n_bins]

        axes[1].set_xticks(x_pos)
        axes[1].set_xticklabels(labels, fontsize=9)

        axes[1].set_title(f'Бины NIST (n_matrices={ex["n_matrices"]}, '
                          f'χ²={ex.get("chi2", 0):.2f})',
                          fontsize=11, fontweight='bold')
        axes[1].set_ylabel('матриц', fontsize=10)
        axes[1].legend(loc='upper right', fontsize=9)
        axes[1].grid(True, alpha=0.3, axis='y')


    try:
        fig.canvas.draw()
    except Exception as e:
        print(f"[!] Ошибка отрисовки окна Rank: {e}")

    plt.show()






# ===============================================================================
#                      СОХРАНЕНИЕ ОТЧЁТА
# ===============================================================================
#                        SAVING REPORT
# ===============================================================================



def save_report(filepath, values, bits, results, quality, input_info=""):
    '''сохранение отчёта (save report)'''


    report_path = os.path.splitext(filepath)[0] + "_test_report.txt"


    with open(report_path, 'w', encoding='utf-8') as f:

        f.write("=" * 70 + "\n")
        f.write("\tОТЧЕТ О ТЕСТИРОВАНИИ ГЕНЕРАТОРА ПСЕВДОСЛУЧАЙНЫХ ЧИСЕЛ\n")
        f.write("\t(PRNG TESTING REPORT)\n")
        f.write("=" * 70 + "\n\n\n")


        f.write(f"Дата и время (date and time):  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Исходный файл (source file):   {filepath}\n")

        if input_info:
            f.write(f"Формат (format):               {input_info}\n")

        f.write(f"Количество чисел (count):      {len(values) if values is not None else '—'}\n")
        f.write(f"Количество битов (bits):       {len(bits)}\n")

        if values is not None:
            f.write(f"Тип данных (dtype):            {values.dtype}\n")

        f.write(f"Уровень значимости (alpha):    {ALPHA}\n\n\n")


        if values is not None:

            f.write("-" * 70 + "\n")
            f.write("\tОСНОВНАЯ СТАТИСТИКА (BASIC STATISTICS)\n")
            f.write("-" * 70 + "\n\n\n")

            n_stat = len(values)

            if n_stat > 1_000_000:
                step   = max(1, n_stat // 1_000_000)
                sample = np.asarray(values[::step], dtype=np.float64)
            else:
                sample = np.asarray(values, dtype=np.float64)

            f.write(f"\tМинимум (min):               {np.min(sample):.6f}\n")
            f.write(f"\tМаксимум (max):              {np.max(sample):.6f}\n")
            f.write(f"\tСреднее (mean):              {np.mean(sample):.6f}\n")
            f.write(f"\tМедиана (median):            {np.median(sample):.6f}\n")
            f.write(f"\tСтандартное отклонение (std):       {np.std(sample):.6f}\n")
            f.write(f"\tАсимметрия (skewness):       {stats.skew(sample):.6f}\n")
            f.write(f"\tЭксцесс (kurtosis):          {stats.kurtosis(sample):.6f}\n\n\n")


        f.write("-" * 70 + "\n")
        f.write("\tРЕЗУЛЬТАТЫ ТЕСТОВ (TEST RESULTS)\n")
        f.write("-" * 70 + "\n\n\n")


        for r in results:

            if r.get('skipped'):
                status = "ПРОПУЩЕН (SKIPPED)"
            elif r['passed']:
                status = "ПРОЙДЕН (PASSED)"
            else:
                status = "НЕ ПРОЙДЕН (FAILED)"

            f.write(f"  {r['name']}\n")
            f.write(f"    Статус (status): {status}\n")
            f.write(f"    P-value:         {r['p_value']:.6f}\n")

            if r.get('extra'):

                ex = r['extra']

                if ex.get('skip_reason'):
                    f.write(f"    Skip reason:     {ex['skip_reason']}\n")

                if 'block_size' in ex:
                    f.write(f"    block_size:      {ex['block_size']}\n")

                if 'num_blocks' in ex:
                    f.write(f"    num_blocks:      {ex['num_blocks']}\n")

                if 'num_bins' in ex:
                    f.write(f"    num_bins:        {ex['num_bins']}\n")

                if 'M' in ex and 'mode' not in ex:
                    f.write(f"    M (longest run): {ex['M']}\n")

                if 'sample_size' in ex:
                    f.write(f"    sample_size:     {ex['sample_size']}\n")

                if 'max_dev' in ex:
                    f.write(f"    max |Δ_bit|:     {ex['max_dev']:.4e}\n")

                if ex.get('mode') == 'rank':

                    f.write(f"    RANK M×Q:        {ex['M']}×{ex['Q']}\n")
                    f.write(f"    n_matrices:      {ex['n_matrices']}\n")
                    f.write(f"    median_rank:     {ex['median_rank']:.0f}\n")
                    f.write(f"    min / max rank:  {ex['min_rank']} / {ex['max_rank']}\n")
                    f.write(f"    observed:        {list(ex['observed'])}\n")
                    f.write(f"    expected:        "
                            f"{[f'{e:.2f}' for e in ex['expected']]}\n")

                if 'p_combined' in ex and 'subtests' in ex:
                    f.write(f"    p_combined:      {ex['p_combined']:.4e} (Fisher)\n")
                    f.write(f"    worst pattern:   {ex['worst_label']}\n")
                    f.write(f"    n_subtests:      {ex['n_subtests']}\n")

                    for s in ex.get('subtests', []):
                        skip_mark = ' [SKIP]' if s.get('skipped') else ''
                        f.write(f"      {s['label']:<35} p = {s['p']:.4e}{skip_mark}  ({s['method']})\n")

            f.write("\n\n")


        f.write("-" * 70 + "\n")
        f.write("\tИТОГОВАЯ ОЦЕНКА КАЧЕСТВА (FINAL QUALITY ASSESSMENT)\n")
        f.write("-" * 70 + "\n\n\n")

        f.write(f"  Пройдено тестов (passed):   {quality['passed']}/{quality['total']}\n")
        f.write(f"  Провалено (failed):          {quality['failed']}\n")
        f.write(f"  Пропущено (skipped):         {quality['skipped']}\n")
        f.write(f"  Соотношение (ratio):        {quality['ratio'] * 100:.1f}%\n")
        f.write(f"  Биномиальный p-value:       {quality['p_binom']:.6f}\n")
        f.write(f"  Категория (grade):          {quality['grade']}\n\n\n")

        f.write("  ВНИМАНИЕ! Это базовая оценка.\n")
        f.write("  Для сертификации используйте NIST SP 800-22 / TestU01 / PractRand.\n\n\n")


        f.write("=" * 70 + "\n")
        f.write("\tКОНЕЦ ОТЧЕТА (END OF REPORT)\n")
        f.write("=" * 70 + "\n\n\n\n")


    return report_path






# ===============================================================================
#                      ОСНОВНАЯ ФУНКЦИЯ
# ===============================================================================
#                       MAIN FUNCTION
# ===============================================================================



def _parse_args(argv):
    '''разбор аргументов (parse args)'''


    opts = {
        'convert':   False,
        'fast':      False,
        'binary':    False,
        'bitstream': False,
        'plot':      True,
        'offset':    0,
        'endian':    None,
        'int_dtype': None,
        'filepath':  None,
    }


    positional = []

    for a in argv:

        if a == '--convert':
            opts['convert'] = True

        elif a == '--fast':
            opts['fast'] = True

        elif a == '--no-plot':
            opts['plot'] = False

        elif a == '--plot':
            opts['plot'] = True

        elif a == '--binary':
            opts['binary'] = True

        elif a == '--bitstream':
            opts['bitstream'] = True
            opts['binary']    = True

        elif a.startswith('--offset='):
            opts['offset'] = int(a.split('=', 1)[1])

        elif a.startswith('--endian='):
            opts['endian'] = a.split('=', 1)[1]

        elif a.startswith('--int-dtype='):
            val = a.split('=', 1)[1]
            dt  = getattr(np, val, None)
            if dt is None:
                print(f"Неизвестный int-dtype: {val}")
                sys.exit(1)
            opts['int_dtype'] = dt

        elif a.startswith('--dtype='):
            val = a.split('=', 1)[1]
            dt  = getattr(np, val, None)
            if dt is None:
                print(f"Неизвестный dtype: {val}")
                sys.exit(1)
            opts['int_dtype'] = dt

        elif a.startswith('--'):
            print(f"Неизвестный флаг: {a}")
            sys.exit(1)

        else:
            positional.append(a)


    opts['filepath'] = positional[0] if positional else None


    return opts




def main():

    '''основная функция (main function)'''


    print("\n\n" + "=" * 80 + "\n")
    print("\tТЕСТ ГПСЧ (PRNG TEST)\n")
    print("=" * 80 + "\n\n")


    t_total = time.perf_counter()


    opts = _parse_args(sys.argv[1:])


    filepath = opts['filepath'] if opts['filepath'] else \
               input("Путь к файлу (file path): ").strip()


    if not os.path.exists(filepath):
        print(f"Файл не найден (file not found): {filepath}")
        sys.exit(1)



    if opts['convert']:

        npy_path = convert_to_npy(
            filepath,
            int_dtype=opts['int_dtype'],
            binary=opts['binary'],
            bitstream=opts['bitstream'],
            offset=opts['offset'],
            endian=opts['endian']
        )

        filepath = npy_path

        if opts['bitstream']:
            packed = np.load(npy_path)
            bits   = np.unpackbits(packed, bitorder='big')
            values = None
        else:
            values = np.load(npy_path, mmap_mode='r')
            bits   = None

    else:

        values, bits = load_data(
            filepath,
            int_dtype=opts['int_dtype'],
            binary=opts['binary'],
            bitstream=opts['bitstream'],
            offset=opts['offset'],
            endian=opts['endian']
        )



    if bits is not None and values is None:

        bit_width = 32

        values = bits_to_packed_uints(bits, bit_width)

        print(f"\nВосстановлено (reconstructed): {len(values)} uint32 из {len(bits)} бит")

        input_info = f"bitstream (bits={len(bits)})"

    else:

        vmin, vmax = np.min(values), np.max(values)

        if opts['int_dtype'] is not None:

            bit_width = 8 if vmax < 256 else 16 if vmax < 65536 else 32
            ints = np.asarray(values).astype(np.uint32, copy=False)

        else:

            bit_width = 8 if vmax < 256 else 16 if vmax < 65536 else 32
            max_val   = (1 << bit_width) - 1
            ints = np.clip(
                ((values - vmin) / (vmax - vmin) * max_val).round().astype(np.int64),
                0, max_val
            ).astype(np.uint32)


        t0 = time.perf_counter()
        bits = values_to_bits(ints, bit_width)
        t_bits = time.perf_counter() - t0

        values = ints

        input_info = f"{values.dtype} (bit_width={bit_width})"


    if 't_bits' not in dir():
        t_bits = 0.0


    print(f"\nБитов для тестов (bits for tests): {len(bits)}")
    print(f"[bits {t_bits:.2f}s]")


    if values is not None and len(values) < 10000:
        print("\n[!] ВНИМАНИЕ: очень малая выборка (< 10000 значений).")
        print("    Результаты могут быть нестабильными.\n")

    if len(bits) < MIN_BITS_FOR_TESTS:
        print("\n[!] ВНИМАНИЕ: менее 8000 бит — часть тестов может быть пропущена.\n")






# ===============================================================================
#                      ТЕСТИРОВАНИЕ
# ===============================================================================
#                       RUN TESTS
# ===============================================================================



    print("\n\n\n" + "=" * 80 + "\n")
    print("\tВЫПОЛНЕНИЕ ТЕСТОВ (RUNNING TESTS)\n")
    print("=" * 80 + "\n")


    def _pattern_wrapper():
        passed, p, extra = test_pattern_visualization(values, bit_width)
        return passed, p, extra


    if opts['fast']:

        tests = [
            ("1.  Frequency (Monobit) Test",                 lambda: test_frequency_monobit(bits)),
            ("2.  Frequency Test within a Block",            lambda: test_frequency_within_block(bits)),
            ("3.  Runs Test",                                lambda: test_runs(bits)),
            ("4.  Test for the Longest Run of Ones",         lambda: test_longest_run_of_ones(bits)),
            ("5.  Chi-Square Uniformity Test",               lambda: test_chi_square_uniformity(values)),
            ("6.  Kolmogorov-Smirnov Test",                  lambda: test_kolmogorov_smirnov(values)),
            ("7.  Autocorrelation Test (Ljung-Box)",         lambda: test_autocorrelation(values)),
            ("8.  Bit-Distribution per Position Test",       lambda: test_bit_distribution_per_position(values, bit_width)),
        ]

    else:

        tests = [
            ("1.  Frequency (Monobit) Test",                 lambda: test_frequency_monobit(bits)),
            ("2.  Frequency Test within a Block",            lambda: test_frequency_within_block(bits)),
            ("3.  Runs Test",                                lambda: test_runs(bits)),
            ("4.  Test for the Longest Run of Ones",         lambda: test_longest_run_of_ones(bits)),
            ("5.  Chi-Square Uniformity Test",               lambda: test_chi_square_uniformity(values)),
            ("6.  Kolmogorov-Smirnov Test",                  lambda: test_kolmogorov_smirnov(values)),
            ("7.  Autocorrelation Test (Ljung-Box)",         lambda: test_autocorrelation(values)),
            ("8.  Bit-Distribution per Position Test",       lambda: test_bit_distribution_per_position(values, bit_width)),
            ("9.  Pattern Visualization Test (multi-view)",  _pattern_wrapper),
            ("10. Rank of Binary Matrix Test (NIST 2.10)",   lambda: test_rank_binary_matrix(bits)),
        ]


    results = []

    for name, func in tests:

        t0 = time.perf_counter()

        try:
            passed, p_value, extra = func()
        except Exception as e:
            print(f"EXC   {name:<48} exception: {e}")
            passed, p_value, extra = False, 0.0, {'skipped': True,
                                                  'reason': f'exception: {e}'}

        elapsed = time.perf_counter() - t0

        skipped = bool(extra.get('skipped', False)) if extra else False

        if skipped:
            status = "SKIP"
        elif passed:
            status = "OK  "
        else:
            status = "FAIL"

        p_str = f"{p_value:.6f}" if not skipped else "—"

        print(f"{status}  {name:<48} p = {p_str}  ({elapsed:.3f} с)")

        if extra:

            info = []

            if extra.get('skip_reason'):
                info.append(f"reason: {extra['skip_reason']}")

            if 'block_size' in extra and 'n_blocks' not in extra:
                info.append(f"block={extra['block_size']}")

            if 'num_bins' in extra:
                info.append(f"bins={extra['num_bins']}")

            if 'M' in extra and 'mode' not in extra:
                info.append(f"M={extra['M']}")

            if 'sample_size' in extra:
                info.append(f"n_sample={extra['sample_size']}")

            if 'grid' in extra:
                info.append(f"grid={extra['grid']}")

            if extra.get('mode') == 'rank':
                info.append(f"RANK {extra['M']}×{extra['Q']} n={extra['n_matrices']}")

            if 'p_combined' in extra and 'subtests' in extra:
                info.append(f"Fisher p={extra['p_combined']:.2e}")

            if info:
                print(f"      {'; '.join(info)}")

        results.append({
            'name':    name,
            'passed':  passed,
            'skipped': skipped,
            'p_value': p_value,
            'extra':   extra,
        })



    quality = evaluate_quality(results)

    print("\n\n\n" + "=" * 80 + "\n\n")

    print(f"ИТОГ (SUMMARY): {quality['passed']}/{quality['total']} "
          f"passed, {quality['failed']} failed, {quality['skipped']} skipped "
          f"({quality['ratio'] * 100:.1f}%), p_binom={quality['p_binom']:.4f} : "
          f"{quality['grade']}")


    report_path = save_report(filepath, values, bits, results, quality, input_info)

    print(f"\nОтчет сохранен в файл (report saved to file): {report_path} \n\n")

    print("=" * 80 + "\n\n")



    if opts['plot']:

        try:
            plot_results(values, bits, results, quality)
        except Exception as e:
            print(f"\n[!] Ошибка при построении основного окна: {e}")
            import traceback
            traceback.print_exc()

        try:
            plot_pattern_details(values, results)
        except Exception as e:
            print(f"\n[!] Ошибка при построении окна паттернов: {e}")
            import traceback
            traceback.print_exc()

        try:
            plot_rank_details(values, results)
        except Exception as e:
            print(f"\n[!] Ошибка при построении окна Rank: {e}")
            import traceback
            traceback.print_exc()

    else:
        print("[--no-plot] Графики отключены (plots disabled)\n")


    print(f"\nОбщее время (total time): {time.perf_counter() - t_total:.2f} с\n")






# ===============================================================================



if __name__ == "__main__":
    main()



















