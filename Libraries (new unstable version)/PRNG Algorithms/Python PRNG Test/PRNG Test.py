


# ===============================================================================
#
#  Скрипт для статистического тестирования ГПСЧ на выборках произвольного
#  размера: от 10^3 до 10^9+ значений. Набор из 10 наиболее значимых тестов,
#  включая специальные тесты на слабости линейных ГПСЧ (XorShift, LFSR и т.п.):
#
#  1. Frequency (Monobit) Test
#  2. Frequency Test within a Block
#  3. Runs Test
#  4. Test for the Longest Run of Ones in a Block
#  5. Chi-Square Uniformity Test
#  6. Kolmogorov-Smirnov Test
#  7. Autocorrelation Test (Ljung-Box Q-statistic)
#  8. Bit-Distribution per Position Test
#  9. Pattern Visualization Test (multi-view) — ИСПРАВЛЕННЫЙ
# 10. Linear / Rank Test — выбирается режимом --lcp-mode:
#       nist (по умолчанию) — NIST SP 800-22 Linear Complexity (M=1000)
#       fast              — χ² без профиля
#       rank              — Rank of Binary Matrix (NIST 2.10) — замена LCP
#       full              — расширенный LCP (эмпирические π_i, профиль, worst_block)
#
#  Поддерживаемые форматы входных данных:
#    .npy                          — NumPy (ленивая загрузка через mmap)
#    .csv / .txt                   — текстовые таблицы (быстрый np.fromfile)
#    .bin / .raw / .dat / .bitstr  — сырые бинарные данные (--binary)
#    битовый поток (--bitstream)   — уже упакованные биты
#
#  Флаги:
#    --fast          только 8 быстрых тестов (без pattern и LCP)
#    --no-plot       не строить графики (для сервера/CI)
#    --convert       конвертировать в .npy и выйти
#    --binary        трактовать файл как сырые бинарные данные
#    --bitstream     файл содержит упакованные биты
#    --dtype=...     тип элементов
#    --offset=N      пропустить N байт в начале файла
#    --endian=...    little|big
#    --lcp-mode=...  nist|fast|rank|full   (по умолчанию nist)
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

LCP_NIST_M          = 1000
LCP_NIST_BLOCKS     = 200

RANK_M              = 32
RANK_Q              = 32
RANK_BLOCKS         = 200

# Pattern test — параметры
PATTERN_LAGS       = (1, 2, 3, 5, 7, 11)
PATTERN_BASE_LOW   = 8
PATTERN_MAX_LOW    = 10
PATTERN_MAX_GRID   = 128         # ограничили: 256x256 — статистически нестабильно на N<10^7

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

    blocks = trimmed.reshape(-1, bit_width).astype(np.uint32)

    shifts = np.arange(bit_width - 1, -1, -1, dtype=np.uint32)

    return np.bitwise_or.reduce(blocks << shifts[None, :], axis=1).astype(np.uint32)



def values_to_bits(values, bit_width):
    '''числа → биты (numbers → bits)'''


    if len(values) == 0:
        return np.zeros(0, dtype=np.uint8)


    if bit_width == 8:
        return np.unpackbits(values.astype(np.uint8), bitorder='big')

    elif bit_width == 16:
        return np.unpackbits(values.astype('>u2').view(np.uint8), bitorder='big')

    elif bit_width == 32:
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
    '''
    Авто-выбор grid для pattern.

    ВАЖНО: 2D χ² статистически нестабилен при expected/ячейку < 20.
    Ограничиваем grid так, чтобы expected >= 20:
      grid = min(128, sqrt(n / 20))
    -------------------------------------------------------------------------------
    Auto-select pattern grid.

    IMPORTANT: 2D χ² is statistically unstable when expected/cell < 20.
    Cap grid so that expected >= 20:
      grid = min(128, sqrt(n / 20))
    '''


    max_by_occupancy = int(np.sqrt(max(n_values, 400) / 20.0))

    grid = min(PATTERN_MAX_GRID, max(16, max_by_occupancy))

    # округляем до степени двойки
    p = 1

    while p < grid:
        p *= 2

    return min(p, PATTERN_MAX_GRID)




# ===============================================================================
#                      КЛАССИЧЕСКИЕ ТЕСТЫ
# ===============================================================================
#                      CLASSIC TESTS
# ===============================================================================


def test_frequency_monobit(bits):
    '''
    Frequency (Monobit) Test - баланс единиц и нулей
    (NIST SP 800-22, раздел 2.1)
    -------------------------------------------------------------------------------
    Frequency (Monobit) Test - balance of ones and zeros
    '''


    if len(bits) < 100:
        return False, 0.0, {'skipped': True, 'reason': 'n < 100 bits'}


    ones  = int(np.sum(bits))
    zeros = len(bits) - ones
    s_obs = abs(ones - zeros) / np.sqrt(len(bits))


    p = float(erfc(s_obs / np.sqrt(2)))


    extra = {
        'ones':  ones,
        'zeros': zeros,
        's_obs': float(s_obs),
    }


    return p > ALPHA, p, extra



def test_frequency_within_block(bits, block_size=None):
    '''
    Frequency Test within a Block — локальный баланс в блоках
    (NIST SP 800-22, раздел 2.2)
    -------------------------------------------------------------------------------
    Frequency Test within a Block — local balance in blocks
    '''


    n = len(bits)


    if block_size is None:
        block_size = _adaptive_block_size(n)

    if block_size == 0:
        return False, 0.0, {'skipped': True, 'reason': 'n too small for blocks'}


    num_blocks = n // block_size


    if num_blocks < MIN_BLOCKS:
        return False, 0.0, {'skipped': True, 'reason': f'blocks={num_blocks} < {MIN_BLOCKS}'}


    blocks = bits[:num_blocks * block_size].reshape(num_blocks, block_size)
    pi_i   = np.mean(blocks, axis=1)


    chi2 = float(4.0 * block_size * np.sum((pi_i - 0.5) ** 2))

    p = float(gammaincc(num_blocks / 2.0, chi2 / 2.0))


    pi_plot = pi_i if len(pi_i) <= 50_000 else pi_i[::max(1, len(pi_i) // 50_000)]


    extra = {
        'block_size': block_size,
        'num_blocks': num_blocks,
        'chi2':       chi2,
        'pi_i':       pi_plot,
    }


    return p > ALPHA, p, extra



def test_runs(bits):
    '''
    Runs Test — число серий
    (NIST SP 800-22, раздел 2.3)
    -------------------------------------------------------------------------------
    Runs Test — number of runs
    '''


    n = len(bits)


    if n < 100:
        return False, 0.0, {'skipped': True, 'reason': 'n < 100 bits'}


    pi = np.mean(bits)


    if abs(pi - 0.5) >= 2.0 / np.sqrt(n):
        return False, 0.0, {'warning': 'monobit prerequisite failed'}


    v_obs = 1 + int(np.sum(bits[1:] != bits[:-1]))
    num   = abs(v_obs - 2.0 * n * pi * (1.0 - pi))
    den   = 2.0 * np.sqrt(2.0 * n) * pi * (1.0 - pi)

    p = float(erfc(num / den))


    extra = {
        'runs':     v_obs,
        'expected': 2.0 * n * pi * (1.0 - pi) + 1.0,
    }


    return p > ALPHA, p, extra



def test_longest_run_of_ones(bits):
    '''
    Test for the Longest Run of Ones in a Block
    (NIST SP 800-22, раздел 2.4)
    -------------------------------------------------------------------------------
    Test for the Longest Run of Ones in a Block
    '''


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
        return False, 0.0, {'skipped': True, 'reason': f'blocks={num_blocks_total} < {MIN_BLOCKS}'}


    if num_blocks_total > MAX_BLOCKS:

        rng       = np.random.default_rng(seed=12345)
        block_idx = rng.choice(num_blocks_total, size=MAX_BLOCKS, replace=False)
        block_idx.sort()

        starts  = block_idx * M
        col_off = np.arange(M)
        idx_2d  = starts[:, None] + col_off[None, :]

        trimmed = bits[idx_2d]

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

    p = float(gammaincc(len(v_counts) / 2.0, chi2 / 2.0))


    max_runs_sample = max_runs[:min(50000, len(max_runs))]


    extra = {
        'M':               M,
        'num_blocks':      num_blocks,
        'v_counts':        v_counts,
        'expected_counts': expected_counts,
        'max_runs_sample': max_runs_sample,
    }


    return p > ALPHA, p, extra



def test_chi_square_uniformity(values, num_bins=None):
    '''
    Chi-Square Uniformity Test — равномерность распределения
    -------------------------------------------------------------------------------
    Chi-Square Uniformity Test — distribution uniformity
    '''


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

    p = float(1.0 - stats.chi2.cdf(chi2, df=num_bins - 1))


    extra = {
        'num_bins': num_bins,
        'observed': observed,
        'edges':    edges,
        'expected': expected,
        'chi2':     chi2,
    }


    return p > ALPHA, p, extra



def test_kolmogorov_smirnov(values):
    '''
    Kolmogorov-Smirnov Test — сравнение с равномерным законом
    -------------------------------------------------------------------------------
    Kolmogorov-Smirnov Test — comparison with uniform distribution
    '''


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


    norm = (sample - vmin) / (vmax - vmin)


    nn          = len(norm)
    ecdf        = np.arange(1, nn + 1) / nn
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
    '''
    Autocorrelation Test (Ljung-Box Q-statistic) — лаговая корреляция
    -------------------------------------------------------------------------------
    Autocorrelation Test (Ljung-Box Q-statistic) — lag correlation
    '''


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
                     for lag in range(1, max_lag + 1)])


    lags = np.arange(1, max_lag + 1)

    Q = float(n * (n + 2) * np.sum(corr ** 2 / (n - lags)))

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
#                      SPECIAL TESTS
# ===============================================================================


def test_bit_distribution_per_position(values, bit_width):
    '''
    Bit-Distribution per Position Test — баланс каждого разряда отдельно
    -------------------------------------------------------------------------------
    Bit-Distribution per Position Test — balance of each bit separately
    '''


    n = len(values)


    if n < 1000:
        return False, 0.0, {'skipped': True, 'reason': 'n < 1000'}


    ints = values.astype(np.uint32, copy=False)


    total_chi2 = 0.0
    bits_tested = 0
    fractions = []


    for b in range(bit_width):

        ones  = int(np.sum((ints >> b) & 1))
        zeros = n - ones

        exp = n / 2.0

        if exp < 5:
            continue

        chi2_b = (ones - exp) ** 2 / exp + (zeros - exp) ** 2 / exp

        total_chi2 += chi2_b
        bits_tested += 1
        fractions.append(ones / n)


    if bits_tested == 0:
        return False, 0.0, {'skipped': True, 'reason': 'no bits testable'}


    p = float(1.0 - stats.chi2.cdf(total_chi2, df=bits_tested))


    fractions = np.array(fractions)
    max_dev   = float(np.max(np.abs(fractions - 0.5)))


    extra = {
        'fractions':   fractions,
        'max_dev':     max_dev,
        'ci_half':     1.96 * np.sqrt(0.25 / n),
        'bits_tested': bits_tested,
        'chi2':        total_chi2,
    }


    return p > ALPHA, p, extra



def _bits_to_matrix(ints, bit_width):
    '''(N, bit_width) матрица битов (bit matrix)'''


    shifts = np.arange(bit_width - 1, -1, -1, dtype=np.uint32)


    return ((ints[:, None] >> shifts[None, :]) & 1).astype(np.uint8)



def _hist2d_fast(x, y, size):
    '''быстрая 2D-гистограмма (fast 2D histogram)'''


    idx = x.astype(np.int64) * size + y.astype(np.int64)

    counts = np.bincount(idx, minlength=size * size)


    return counts.reshape(size, size).astype(np.float32)



def _fisher_combine(p_values):
    '''
    Объединение p-value по методу Фишера:
    X² = -2·Σ ln(p_i) ~ χ²(2k).
    Применять ТОЛЬКО к независимым тестам.
    -------------------------------------------------------------------------------
    Combine p-values via Fisher's method.
    Use ONLY for independent tests.
    '''


    if not p_values:
        return 1.0

    p_values = np.clip(p_values, 1e-300, 1.0)

    x2 = float(-2.0 * np.sum(np.log(p_values)))

    return float(stats.chi2.sf(x2, df=2 * len(p_values)))



# ===============================================================================
#              PATTERN VISUALIZATION TEST — ИСПРАВЛЕННЫЙ
# ===============================================================================
#              PATTERN VISUALIZATION TEST — FIXED
#
#  ПРОБЛЕМА предыдущей версии:
#    - χ² на 2D-гистограмме grid×grid (128² = 16384 ячеек) статистически
#      нестабилен: критическое значение при α=0.01 уже df + 2.33·√(2·df),
#      то есть 16384 + 422 = 16806. При n=10^6 реальные данные легко
#      дают χ² = 17000+ → p ≈ 0. Это НЕ баг данных, это баг метода.
#    - Нормализация через round() создаёт НЕРАВНОМЕРНЫЕ границы бинов
#      (крайние бины половинной ширины) → систематический дефицит в
#      крайних бинах → χ² всегда завышен.
#    - Fisher-combine усиливает шум: 6 подтестов с p≈0.01 дают Fisher
#      p ≈ 10^-7, что выглядит как катастрофа, хотя это нормальный шум.
#
#  РЕШЕНИЕ:
#    - Для 2D-битмапов: occupancy-test (распределение числа точек
#      на ячейку) — одномерный χ² с 3–5 df, устойчивый к размеру сетки.
#    - Для lag-plot: Pearson correlation — скаляр, не зависит от grid.
#    - Для bit × position: max |z| с Bonferroni-поправкой на число ячеек.
#    - Fisher-combine — только по НЕЗАВИСИМЫМ метрикам
#      (bitmap_hi, bitmap_lo, lag_agg, bitpos).
#    - grid ограничен так, чтобы expected ≥ 20 на ячейку
#      (правило Кохрана) → 2D-битмап остаётся визуально осмысленным.
# ===============================================================================


def _occupancy_test(hist2d, n_total):
    '''
    Occupancy test для 2D-гистограммы.

    Идея: для случайных данных число точек в ячейке ~ Poisson(λ), λ = n/K.
    Строим гистограмму "сколько ячеек имеют 0, 1, 2, 3+ точек" и сравниваем
    с теоретическим Poisson(λ) через χ².

    Одномерный χ² с 3–5 df — лёгкий хвост, устойчив к K.

    Возвращает (p_value, obs, exp, lam).
    -------------------------------------------------------------------------------
    Occupancy test for 2D histogram.

    Idea: for random data, points per cell ~ Poisson(λ), λ = n/K.
    Build a histogram "how many cells have 0, 1, 2, 3+ points" and compare
    with theoretical Poisson(λ) via χ².

    One-dimensional χ² with 3–5 df — light tail, robust to K.

    Returns (p_value, obs, exp, lam).
    '''


    K = hist2d.size
    lam = n_total / K if K > 0 else 0.0

    if lam <= 0 or lam > 1000:
        # при λ > 1000 все ячейки заполнены — occupancy неинформативен
        # -----------------------------------------------------------------------
        # at λ > 1000 all cells are filled — occupancy is uninformative
        #
        return 1.0, None, None, lam


    # границы бинов по числу точек
    # ---------------------------------------------------------------------------
    # bins by number of points
    #
    max_bin = int(np.clip(np.ceil(lam + 6.0 * np.sqrt(lam + 1)), 4, 20))

    observed = np.zeros(max_bin + 1, dtype=np.float64)

    flat = hist2d.flatten()

    for k in range(max_bin):
        observed[k] = np.sum(flat == k)

    observed[max_bin] = np.sum(flat >= max_bin)


    # теоретическое Poisson(λ)
    # ---------------------------------------------------------------------------
    # theoretical Poisson(λ)
    #
    k_vals = np.arange(max_bin)

    exp_k = stats.poisson.pmf(k_vals, lam) * K
    exp_tail = (1.0 - stats.poisson.cdf(max_bin - 1, lam)) * K

    expected = np.concatenate([exp_k, [exp_tail]])


    # объединяем бины с expected < 5
    # ---------------------------------------------------------------------------
    # merge bins with expected < 5
    #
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
        return 1.0, observed, expected, lam


    chi2 = float(np.sum((obs - expc) ** 2 / expc))
    p    = float(1.0 - stats.chi2.cdf(chi2, df=len(obs) - 1))

    return p, obs, expc, lam



def _lag_correlation_test(lo_vals, hi_vals, lag, n):
    '''
    Pearson correlation между x[i] и x[i+lag].

    Для случайных данных corr ~ N(0, 1/n). p-value — двустороннее.

    Возвращает (p_value, corr).
    -------------------------------------------------------------------------------
    Pearson correlation between x[i] and x[i+lag].

    For random data, corr ~ N(0, 1/n). Two-sided p-value.

    Returns (p_value, corr).
    '''


    if lag >= n // 2 or n < 100:
        return 1.0, 0.0


    x = lo_vals[:-lag].astype(np.float64)
    y = hi_vals[lag:].astype(np.float64)


    std_x = np.std(x)
    std_y = np.std(y)


    if std_x == 0 or std_y == 0:
        return 1.0, 0.0


    corr = float(np.mean((x - np.mean(x)) * (y - np.mean(y))) / (std_x * std_y))


    # t-статистика: t = r·√(n-2) / √(1-r²), df = n-2
    # ---------------------------------------------------------------------------
    # t-statistic: t = r·√(n-2) / √(1-r²), df = n-2
    #
    m = len(x)

    if abs(corr) >= 1.0:
        return 0.0, corr

    t_stat = corr * np.sqrt(m - 2) / np.sqrt(1.0 - corr ** 2)

    p = float(2.0 * stats.t.sf(abs(t_stat), df=m - 2))

    return p, corr



def test_pattern_visualization(values, bit_width, grid=None,
                                lags=PATTERN_LAGS, low_bits=None):
    '''
    Pattern Visualization Test (multi-view) — ИСПРАВЛЕННЫЙ.

    Тестирует несколько «взглядов» на данные, каждый — устойчивой метрикой:

      1. Bitmap (x[i], x[i+1]) — occupancy test (распределение точек по ячейкам).
         Ловит «дыры» / «сгустки» в 2D, типичные для lattice-структуры.
      2. Bitmap по младшим low_bits битам — occupancy test.
         Ловит смещение младших бит (XorShift).
      3. Lag-plot для lag ∈ {1,2,3,5,7,11} — Pearson correlation.
         Ловит линейные зависимости x[i+lag] = f(x[i]).
      4. Bit × position heatmap — max |z| с Bonferroni.
         Ловит смещение конкретного бита в конкретной позиции окна.

    Итоговый p-value — Fisher-combine по независимым метрикам:
      {bitmap_hi, bitmap_lo, lag_agg, bitpos}, где lag_agg — min по лагам
      с Bonferroni (лаги коррелированы между собой).

    ВАЖНО: χ² на 2D-гистограмме НЕ используется — он статистически
    нестабилен при grid ≥ 32 и n ≤ 10^7.
    -------------------------------------------------------------------------------
    Pattern Visualization Test (multi-view) — FIXED.

    Tests multiple "views", each with a robust metric:

      1. Bitmap (x[i], x[i+1]) — occupancy test (points-per-cell distribution).
         Catches "holes"/"clusters" in 2D, typical of lattice structure.
      2. Bitmap over low low_bits — occupancy test.
         Catches low-bit bias (XorShift).
      3. Lag-plot for lag ∈ {1,2,3,5,7,11} — Pearson correlation.
         Catches linear dependencies x[i+lag] = f(x[i]).
      4. Bit × position heatmap — max |z| with Bonferroni.
         Catches bias of a specific bit at a specific window position.

    Final p-value — Fisher-combine over independent metrics:
      {bitmap_hi, bitmap_lo, lag_agg, bitpos}, where lag_agg is the min
      over lags with Bonferroni (lags are correlated with each other).

    IMPORTANT: χ² on 2D histogram is NOT used — it is statistically
    unstable at grid ≥ 32 and n ≤ 10^7.
    '''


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

    ints64 = vals.astype(np.uint32, copy=False).astype(np.int64)


    vmin, vmax = int(ints64.min()), int(ints64.max())

    if vmax == vmin:
        return False, 0.0, {'skipped': True, 'reason': 'constant data'}

    span = vmax - vmin


    # нормализация к grid — floor, а не round, чтобы границы были равномерны
    # ---------------------------------------------------------------------------
    # normalization to grid — floor, not round, so bin widths are equal
    #
    norm_grid = np.minimum((ints64 - vmin) * grid // (span + 1), grid - 1)
    norm_grid = np.clip(norm_grid, 0, grid - 1).astype(np.int64)


    subtests = []
    independent_p = []   # для Fisher — только независимые


    # -------------------------------------------------------------------------
    # Представление 1: bitmap (x[i], x[i+1]) — occupancy test
    # -------------------------------------------------------------------------
    hist_hi = _hist2d_fast(norm_grid[:-1], norm_grid[1:], grid)

    n_pairs_hi = int(hist_hi.sum())

    p_hi, obs_hi, exp_hi, lam_hi = _occupancy_test(hist_hi, n_pairs_hi)


    subtests.append({
        'view':    'bitmap_hi',
        'label':   'Bitmap (x[i], x[i+1])',
        'method':  'occupancy',
        'p':       p_hi,
        'lambda':  lam_hi,
        'hist':    hist_hi,
        'obs':     obs_hi,
        'exp':     exp_hi,
    })

    independent_p.append(p_hi)


    # -------------------------------------------------------------------------
    # Представление 2: bitmap по младшим low_bits битам — occupancy test
    # -------------------------------------------------------------------------
    hist_lo = None

    if low_bits < bit_width:

        lo_max = (1 << low_bits) - 1

        lo = (ints64 & lo_max)

        lo_grid = 1 << low_bits

        hist_lo = _hist2d_fast(lo[:-1], lo[1:], lo_grid)

        n_pairs_lo = int(hist_lo.sum())

        p_lo, obs_lo, exp_lo, lam_lo = _occupancy_test(hist_lo, n_pairs_lo)

        subtests.append({
            'view':    'bitmap_lo',
            'label':   f'Bitmap (low {low_bits} bits)',
            'method':  'occupancy',
            'p':       p_lo,
            'lambda':  lam_lo,
            'hist':    hist_lo,
            'obs':     obs_lo,
            'exp':     exp_lo,
        })

        independent_p.append(p_lo)

    else:

        # bitmap_lo == bitmap_hi — не добавляем (независимой информации нет)
        # -----------------------------------------------------------------------
        # bitmap_lo == bitmap_hi — do not add (no independent information)
        #
        pass


    # -------------------------------------------------------------------------
    # Представление 3: lag-plot для нескольких лагов — Pearson correlation
    # -------------------------------------------------------------------------
    lags_used = [lg for lg in lags if lg < n // 2]


    lag_ps = []
    lag_hists = []

    for lag in lags_used:

        p_lag, corr_lag = _lag_correlation_test(norm_grid, norm_grid, lag, n)

        lag_ps.append(p_lag)

        # гистограмма только для визуализации
        hist_lag = _hist2d_fast(norm_grid[:-lag], norm_grid[lag:], grid)

        lag_hists.append({
            'lag':   lag,
            'hist':  hist_lag,
            'corr':  corr_lag,
            'p':     p_lag,
        })


    # для визуализации добавляем каждый лаг как subtest, но для итогового
    # p-value используем min с Bonferroni (лаги коррелированы)
    # ---------------------------------------------------------------------------
    # add each lag as a subtest for visualization, but for final p-value
    # use min with Bonferroni (lags are correlated)
    #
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


    # -------------------------------------------------------------------------
    # Представление 4: bit × position — max |z| с Bonferroni
    # -------------------------------------------------------------------------
    bit_matrix = _bits_to_matrix(vals.astype(np.uint32, copy=False), bit_width)

    window = 16
    n_use_bm = min(n, window * (n // window))

    bit_pos_mean = None
    bit_pos_std  = None
    p_bp         = 1.0

    if n_use_bm >= window * 100:

        n_win  = n_use_bm // window

        bm_trim = bit_matrix[:n_win * window].reshape(n_win, window, bit_width)

        bit_pos_mean = np.mean(bm_trim, axis=0).T
        bit_pos_std  = np.std(bm_trim, axis=0).T

        # z-оценка по каждому разряду в каждой позиции окна
        # -----------------------------------------------------------------------
        # z-score for each bit at each window position
        #
        z_bitpos = (bit_pos_mean - 0.5) / np.sqrt(0.25 / n_win)

        z_max_bitpos = float(np.max(np.abs(z_bitpos)))

        cells = bit_width * window

        # p-value для max |z| через Bonferroni
        # -----------------------------------------------------------------------
        # p-value for max |z| via Bonferroni
        #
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


    # -------------------------------------------------------------------------
    # Итоговый p-value — Fisher по независимым метрикам
    # -------------------------------------------------------------------------
    # Final p-value — Fisher over independent metrics
    #
    if independent_p:

        p_combined = _fisher_combine(independent_p)

    else:

        p_combined = 1.0


    # худший подтест — для визуализации
    # ---------------------------------------------------------------------------
    # worst subtest — for visualization
    #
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
#              LINEAR / RANK TESTS — РЕЖИМЫ nist / fast / rank / full
# ===============================================================================
#              LINEAR / RANK TESTS — MODES nist / fast / rank / full
# ===============================================================================


_RANK_NIST_PI = np.array([0.2888, 0.5776, 0.1336])


def _berlekamp_massey(seq):
    '''
    Алгоритм Берлекэмпа-Мэсси (Berlekamp-Massey algorithm).
    Возвращает линейную сложность последовательности.
    -------------------------------------------------------------------------------
    Berlekamp-Massey algorithm. Returns linear complexity.
    '''


    n = len(seq)


    C = np.zeros(n + 1, dtype=np.int8)
    B = np.zeros(n + 1, dtype=np.int8)
    C[0] = B[0] = 1


    L = 0
    m = 1

    for i in range(n):

        d = int(seq[i])

        for j in range(1, L + 1):
            d ^= int(C[j]) & int(seq[i - j])


        if d == 0:
            m += 1
            continue

        T = C.copy()

        for j in range(n + 1 - m):
            C[j + m] ^= B[j]


        if 2 * L <= i:
            L = i + 1 - L
            B = T
            m = 1
        else:
            m += 1

    return L



def _berlekamp_massey_incremental(seq):
    '''
    Инкрементальный Berlekamp-Massey: возвращает массив L[i] для всех префиксов.
    O(n²) на всю последовательность.
    -------------------------------------------------------------------------------
    Incremental Berlekamp-Massey: returns L[i] for all prefixes. O(n²) total.
    '''


    n = len(seq)

    if n == 0:
        return np.zeros(0, dtype=np.int64)


    C = np.zeros(n + 1, dtype=np.int8)
    B = np.zeros(n + 1, dtype=np.int8)
    C[0] = B[0] = 1

    L = 0
    m = 1

    L_profile = np.zeros(n, dtype=np.int64)


    for i in range(n):

        d = int(seq[i])

        for j in range(1, L + 1):
            d ^= int(C[j]) & int(seq[i - j])


        if d == 0:

            m += 1

        else:

            T = C.copy()

            for j in range(n + 1 - m):
                C[j + m] ^= B[j]

            if 2 * L <= i:
                L = i + 1 - L
                B = T
                m = 1
            else:
                m += 1

        L_profile[i] = L

    return L_profile



def _empirical_pi(block_size, n_sim=200, seed=2024):
    '''
    Эмпирические вероятности бинов для L при данном block_size.
    Используется ТОЛЬКО в режиме full.
    -------------------------------------------------------------------------------
    Empirical bin probabilities for L at a given block_size. Full mode only.
    '''


    key = (block_size, n_sim)

    if key in _empirical_pi.cache:
        return _empirical_pi.cache[key]


    M = block_size

    expected_L = M / 2.0
    std_L      = np.sqrt(86.0 / 81.0 * M / 2.0)

    ks = np.array([-2.5, -1.5, -0.5, 0.5, 1.5, 2.5])
    edges_theory = expected_L + ks * std_L

    rng = np.random.default_rng(seed=seed)

    L_sim = np.zeros(n_sim, dtype=np.int64)

    for i in range(n_sim):
        block = rng.integers(0, 2, size=M, dtype=np.int8)
        L_sim[i] = _berlekamp_massey(block)

    bins = np.concatenate([[-np.inf], edges_theory, [np.inf]])
    counts, _ = np.histogram(L_sim, bins=bins)

    pi = counts.astype(float) / n_sim
    pi = np.clip(pi, 1.0 / (2 * n_sim), 1.0)
    pi = pi / pi.sum()

    result = {
        'pi':          pi,
        'edges':       bins,
        'n_sim':       n_sim,
        'L_sim':       L_sim,
        'expected_L':  expected_L,
        'std_L':       std_L,
    }

    _empirical_pi.cache[key] = result
    return result


_empirical_pi.cache = {}



def _test_lcp_nist(bits):
    '''
    NIST SP 800-22 Linear Complexity Test (M=1000).
    -------------------------------------------------------------------------------
    NIST SP 800-22 Linear Complexity Test (M=1000).
    '''


    n = len(bits)
    M = LCP_NIST_M

    n_blocks = min(LCP_NIST_BLOCKS, n // M)

    if n_blocks < 10:
        return False, 0.0, {'skipped': True, 'reason': f'blocks={n_blocks} < 10'}


    trimmed = bits[:n_blocks * M].reshape(n_blocks, M)

    L_values = np.zeros(n_blocks, dtype=np.int64)

    for i in range(n_blocks):
        L_values[i] = _berlekamp_massey(trimmed[i].astype(np.int8))


    expected_L = M / 2.0
    sigma      = np.sqrt(86.0 / 81.0 * M / 2.0)

    edges_abs = np.array([
        expected_L - 3 * sigma,
        expected_L - 2 * sigma,
        expected_L - 1 * sigma,
        expected_L,
        expected_L + 1 * sigma,
        expected_L + 2 * sigma,
        expected_L + 3 * sigma,
    ])

    bins_full = np.concatenate([[-np.inf], edges_abs, [np.inf]])

    observed, _ = np.histogram(L_values, bins=bins_full)

    cdf_vals = stats.norm.cdf(
        np.array([-np.inf] + list(edges_abs) + [np.inf]),
        loc=expected_L, scale=sigma
    )

    pi_expected = np.diff(cdf_vals)
    pi_expected = np.clip(pi_expected, 1e-10, 1.0)
    pi_expected = pi_expected / pi_expected.sum()


    obs  = observed.astype(float).copy()
    expc = (n_blocks * pi_expected).copy()

    while len(obs) > 2 and np.min(expc) < 1.0:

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
        return False, 0.0, {'skipped': True, 'reason': 'not enough valid bins'}


    chi2 = float(np.sum((obs - expc) ** 2 / expc))
    p    = float(1.0 - stats.chi2.cdf(chi2, df=len(obs) - 1))


    mean_L   = float(np.mean(L_values))
    median_L = float(np.median(L_values))
    min_L    = int(np.min(L_values))
    max_L    = int(np.max(L_values))
    ratio    = median_L / expected_L if expected_L > 0 else 0.0

    worst_idx = int(np.argmin(L_values))

    extra = {
        'mode':           'nist',
        'block_size':     M,
        'n_blocks':       n_blocks,
        'L_values':       L_values,
        'expected_L':     expected_L,
        'std_L':          sigma,
        'mean_L':         mean_L,
        'median_L':       median_L,
        'min_L':          min_L,
        'max_L':          max_L,
        'ratio':          ratio,
        'worst_block_idx': worst_idx,
        'worst_block_L':  int(L_values[worst_idx]),
        'chi2':           chi2,
        'p_value':        p,
        'n_bins_used':    len(obs),
        'has_local_dip':  bool(min_L < expected_L - 3.0 * sigma),
    }

    return p > ALPHA, p, extra



def _test_lcp_fast(bits):
    '''быстрая версия NIST Linear Complexity — только χ² (fast NIST LCP)'''


    n = len(bits)
    M = LCP_NIST_M

    n_blocks = min(LCP_NIST_BLOCKS, n // M)

    if n_blocks < 10:
        return False, 0.0, {'skipped': True, 'reason': f'blocks={n_blocks} < 10'}


    trimmed = bits[:n_blocks * M].reshape(n_blocks, M)

    L_values = np.zeros(n_blocks, dtype=np.int64)

    for i in range(n_blocks):
        L_values[i] = _berlekamp_massey(trimmed[i].astype(np.int8))


    expected_L = M / 2.0
    sigma      = np.sqrt(86.0 / 81.0 * M / 2.0)

    edges_abs = np.array([
        expected_L - 3 * sigma,
        expected_L - 2 * sigma,
        expected_L - 1 * sigma,
        expected_L,
        expected_L + 1 * sigma,
        expected_L + 2 * sigma,
        expected_L + 3 * sigma,
    ])

    bins_full = np.concatenate([[-np.inf], edges_abs, [np.inf]])

    observed, _ = np.histogram(L_values, bins=bins_full)

    cdf_vals = stats.norm.cdf(
        np.array([-np.inf] + list(edges_abs) + [np.inf]),
        loc=expected_L, scale=sigma
    )

    pi_expected = np.clip(np.diff(cdf_vals), 1e-10, 1.0)
    pi_expected = pi_expected / pi_expected.sum()


    obs  = observed.astype(float).copy()
    expc = (n_blocks * pi_expected).copy()

    while len(obs) > 2 and np.min(expc) < 1.0:

        idx = int(np.argmin(expc))

        if idx == 0:
            obs[1] += obs[0]; expc[1] += expc[0]
            obs = obs[1:]; expc = expc[1:]
        elif idx == len(obs) - 1:
            obs[-2] += obs[-1]; expc[-2] += expc[-1]
            obs = obs[:-1]; expc = expc[:-1]
        else:
            if expc[idx - 1] < expc[idx + 1]:
                obs[idx - 1] += obs[idx]; expc[idx - 1] += expc[idx]
            else:
                obs[idx + 1] += obs[idx]; expc[idx + 1] += expc[idx]
            obs = np.delete(obs, idx); expc = np.delete(expc, idx)


    if len(obs) < 2:
        return False, 0.0, {'skipped': True, 'reason': 'not enough valid bins'}


    chi2 = float(np.sum((obs - expc) ** 2 / expc))
    p    = float(1.0 - stats.chi2.cdf(chi2, df=len(obs) - 1))


    extra = {
        'mode':        'fast',
        'block_size':  M,
        'n_blocks':    n_blocks,
        'chi2':        chi2,
        'p_value':     p,
        'n_bins_used': len(obs),
    }

    return p > ALPHA, p, extra



def _rank_gf2(matrix):
    '''ранг матрицы над GF(2) через Gaussian elimination (rank over GF(2))'''


    m, q = matrix.shape

    a = matrix.astype(np.uint8).copy()

    rank = 0

    for col in range(q):

        pivot = -1

        for r in range(rank, m):

            if a[r, col]:
                pivot = r
                break

        if pivot == -1:
            continue

        if pivot != rank:
            a[[rank, pivot]] = a[[pivot, rank]]

        for r in range(m):

            if r != rank and a[r, col]:
                a[r] ^= a[rank]

        rank += 1

        if rank == m:
            break

    return rank



def _test_rank_binary_matrix(bits):
    '''
    NIST SP 800-22, раздел 2.10: Rank of Binary Matrix Test.
    -------------------------------------------------------------------------------
    NIST SP 800-22, section 2.10: Rank of Binary Matrix Test.
    '''


    n = len(bits)

    M = RANK_M
    Q = RANK_Q

    max_matrices = min(RANK_BLOCKS, max(10, 100 * (n // (M * Q))))

    if max_matrices < 10:
        return False, 0.0, {'skipped': True, 'reason': f'matrices={max_matrices} < 10'}


    rng = np.random.default_rng(seed=2024)

    total_positions = n // (M * Q)

    if total_positions <= max_matrices:

        positions = np.arange(total_positions)

    else:

        positions = rng.choice(total_positions, size=max_matrices, replace=False)
        positions.sort()


    n_matrices = len(positions)

    ranks = np.zeros(n_matrices, dtype=np.int64)

    for i, pos in enumerate(positions):

        start = pos * M * Q
        block = bits[start:start + M * Q].reshape(M, Q)

        ranks[i] = _rank_gf2(block.astype(np.uint8))


    F_M = (ranks - 0.5 * M - 0.5 * Q) / np.sqrt(M * Q / 4.0)

    bin_idx = np.zeros(n_matrices, dtype=np.int64)

    bin_idx[F_M >= 0.75] = 1
    bin_idx[F_M >= 0.85] = 2

    observed = np.array([
        int(np.sum(bin_idx == 0)),
        int(np.sum(bin_idx == 1)),
        int(np.sum(bin_idx == 2)),
    ])

    expected = n_matrices * _RANK_NIST_PI

    valid = expected > 1.0

    if not np.all(valid):

        observed = observed[valid]
        expected = expected[valid]

        if len(observed) < 2:
            return False, 0.0, {'skipped': True, 'reason': 'not enough valid bins'}


    chi2 = float(np.sum((observed - expected) ** 2 / expected))
    p    = float(gammaincc(len(observed) / 2.0, chi2 / 2.0))


    extra = {
        'mode':        'rank',
        'M':           M,
        'Q':           Q,
        'n_matrices':  n_matrices,
        'ranks':       ranks,
        'F_M':         F_M,
        'observed':    observed,
        'expected':    expected,
        'chi2':        chi2,
        'p_value':     p,
        'pi':          _RANK_NIST_PI,
        'median_rank': float(np.median(ranks)),
        'min_rank':    int(np.min(ranks)),
        'max_rank':    int(np.max(ranks)),
    }

    return p > ALPHA, p, extra



def _test_lcp_full(bits):
    '''полный LCP с эмпирическими π_i (full LCP)'''


    n = len(bits)

    if n < 1000:
        return False, 0.0, {'skipped': True, 'reason': 'n < 1000'}


    if n < 32_000:
        block_size = 512
    elif n < 1_000_000:
        block_size = LCP_NIST_M
    elif n < 32_000_000:
        block_size = 2048
    else:
        block_size = 4096


    block_size = min(block_size, max(64, n // 20))

    if block_size < 64:
        return False, 0.0, {'skipped': True, 'reason': 'block_size < 64'}


    n_blocks = min(200, n // block_size)

    if n_blocks < 10:
        return False, 0.0, {'skipped': True, 'reason': f'blocks={n_blocks} < 10'}


    trimmed = bits[:n_blocks * block_size].reshape(n_blocks, block_size)

    L_values = np.zeros(n_blocks, dtype=np.int64)

    for i in range(n_blocks):
        L_values[i] = _berlekamp_massey(trimmed[i].astype(np.int8))


    pi_data = _empirical_pi(block_size)

    pi        = pi_data['pi']
    edges_emp = pi_data['edges']

    expected_L = block_size / 2.0
    std_L      = float(np.sqrt(86.0 / 81.0 * block_size / 2.0))

    if std_L == 0:
        return False, 0.0, {'skipped': True, 'reason': 'std_L == 0'}


    observed, _ = np.histogram(L_values, bins=edges_emp)

    expected_counts = n_blocks * pi


    obs  = observed.astype(float).copy()
    expc = expected_counts.copy()

    while len(obs) > 2 and np.min(expc) < 1.0:

        idx = int(np.argmin(expc))

        if idx == 0:
            obs[1] += obs[0]; expc[1] += expc[0]
            obs = obs[1:]; expc = expc[1:]
        elif idx == len(obs) - 1:
            obs[-2] += obs[-1]; expc[-2] += expc[-1]
            obs = obs[:-1]; expc = expc[:-1]
        else:
            if expc[idx - 1] < expc[idx + 1]:
                obs[idx - 1] += obs[idx]; expc[idx - 1] += expc[idx]
            else:
                obs[idx + 1] += obs[idx]; expc[idx + 1] += expc[idx]
            obs = np.delete(obs, idx); expc = np.delete(expc, idx)


    if len(obs) >= 2:

        chi2_L = float(np.sum((obs - expc) ** 2 / expc))
        p_chi2 = float(1.0 - stats.chi2.cdf(chi2_L, df=len(obs) - 1))

    else:

        chi2_L = 0.0
        p_chi2 = 1.0


    mean_L = float(np.mean(L_values))

    if n_blocks >= 2:

        std_sample = float(np.std(L_values, ddof=1))

        if std_sample > 0:

            t_stat = (mean_L - expected_L) / (std_sample / np.sqrt(n_blocks))
            p_t    = float(2.0 * stats.t.sf(abs(t_stat), df=n_blocks - 1))

        else:

            t_stat = 0.0
            p_t    = 1.0

    else:

        t_stat = 0.0
        p_t    = 1.0


    min_L = int(np.min(L_values))
    max_L = int(np.max(L_values))

    z_min = (min_L - expected_L) / std_L

    if z_min < 0:

        p_one_sided = float(stats.norm.cdf(z_min))
        p_min       = float(1.0 - (1.0 - p_one_sided) ** n_blocks)

    else:

        p_min = 1.0


    max_i = min(2048, block_size)

    full_profile = _berlekamp_massey_incremental(trimmed[0].astype(np.int8))

    if len(full_profile) > 50:

        idx_prof = np.unique(np.round(np.linspace(
            16, max_i, 50, endpoint=True
        )).astype(int))

    else:

        idx_prof = np.arange(16, len(full_profile))


    idx_prof = idx_prof[idx_prof < len(full_profile)]

    i_vals = idx_prof
    L_prof = full_profile[idx_prof - 1] if len(idx_prof) > 0 else np.zeros(0, dtype=np.int64)


    z_all     = (L_values - expected_L) / std_L
    worst_idx = int(np.argmin(L_values))
    worst_L   = int(L_values[worst_idx])
    worst_z   = float(z_all[worst_idx])


    p_combined = _fisher_combine([p_chi2, p_t, p_min])


    median_L = float(np.median(L_values))
    ratio    = median_L / expected_L if expected_L > 0 else 0.0


    extra = {
        'mode':           'full',
        'block_size':     block_size,
        'n_blocks':       n_blocks,
        'L_values':       L_values,
        'hist_L':         observed,
        'hist_edges':     edges_emp,
        'hist_obs':       obs,
        'hist_exp':       expc,
        'pi':             pi,
        'L_sim':          pi_data['L_sim'],
        'profile_i':      i_vals,
        'profile_L':      L_prof,
        'full_profile':   full_profile[:max_i],
        'expected_L':     expected_L,
        'std_L':          std_L,
        'mean_L':         mean_L,
        'median_L':       median_L,
        'min_L':          min_L,
        'max_L':          max_L,
        'ratio':          ratio,
        'has_local_dip':  bool(p_min < ALPHA),
        'worst_block_L':  worst_L,
        'worst_block_idx': worst_idx,
        'worst_block_z':  worst_z,
        'p_chi2':         p_chi2,
        'p_t':            p_t,
        'p_min':          p_min,
        'p_combined':     p_combined,
        'chi2_L':         chi2_L,
        't_stat':         t_stat,
        'z_min':          float(z_min),
    }

    return p_combined > ALPHA, float(p_combined), extra



def test_lcp(bits, mode='nist'):
    '''диспетчер линейных тестов (linear tests dispatcher)'''


    if mode == 'fast':
        return _test_lcp_fast(bits)

    elif mode == 'rank':
        return _test_rank_binary_matrix(bits)

    elif mode == 'full':
        return _test_lcp_full(bits)

    else:
        return _test_lcp_nist(bits)




# ===============================================================================
#                      ОЦЕНКА КАЧЕСТВА
# ===============================================================================
#                      QUALITY ASSESSMENT
# ===============================================================================


def evaluate_quality(results):
    '''
    Оценка качества ГПСЧ.

    ВАЖНО: пропущенный тест (skipped) — НЕ пройденный.
    ratio_raw = passed / total (включая skipped) — консервативная метрика.

    Для «ОТЛИЧНО» ЖЁСТКО требуется:
      - skip_ratio ≤ 0.1;
      - ratio_raw ≥ 0.9;
      - failed ≤ 1;
      - p_binom ≥ 0.5 (по ВСЕМ тестам).
    -------------------------------------------------------------------------------
    PRNG quality assessment.

    IMPORTANT: skipped test is NOT passed.
    ratio_raw = passed / total (including skipped) — conservative metric.

    For "EXCELLENT" HARD requirements:
      - skip_ratio ≤ 0.1;
      - ratio_raw ≥ 0.9;
      - failed ≤ 1;
      - p_binom ≥ 0.5 (over ALL tests).
    '''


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
        'lcp':      ('Linear / Rank',          'лин. / ранг'),
    }


    def set_title(ax, key, passed, params='', skipped=False):
        '''установка заголовка (set title)'''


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


    # 10. Linear / Rank — адаптивно под режим
    r = results[9]
    ex_lc = r.get('extra') or {}

    mode = ex_lc.get('mode', 'nist')


    if mode == 'rank':

        if 'ranks' in ex_lc:

            ranks = ex_lc['ranks']
            M     = ex_lc['M']
            Q     = ex_lc['Q']

            axes[1, 4].hist(ranks, bins=range(M - 10, M + 2),
                            edgecolor='black', alpha=0.7,
                            color='mediumorchid', align='left')

            axes[1, 4].axvline(x=M, color='r', linestyle='--',
                               linewidth=2, label=f'идеал: {M}')

            set_title(axes[1, 4], 'lcp', r['passed'],
                      f"RANK {M}×{Q}, n={ex_lc['n_matrices']}, "
                      f"med={ex_lc['median_rank']:.0f}",
                      skipped=r.get('skipped', False))

            axes[1, 4].set_xlabel('ранг GF(2)', fontsize=8)
            axes[1, 4].set_ylabel('матриц', fontsize=8)
            axes[1, 4].legend(loc='upper left', fontsize=7)
            axes[1, 4].grid(True, alpha=0.3)


    elif mode in ('nist', 'fast', 'full'):

        if 'L_values' in ex_lc:

            L_values   = ex_lc['L_values']
            expected_L = ex_lc['expected_L']
            median_L   = ex_lc['median_L']
            block_size = ex_lc['block_size']
            n_blocks   = ex_lc['n_blocks']
            ratio      = ex_lc.get('ratio', 0.0)
            has_dip    = ex_lc.get('has_local_dip', False)

            axes[1, 4].hist(L_values, bins=max(10, min(30, n_blocks // 5)),
                            edgecolor='black', alpha=0.7,
                            color='mediumorchid',
                            label=f'L по блокам (n={n_blocks})')

            axes[1, 4].axvline(x=expected_L, color='r', linestyle='--',
                               linewidth=2, label=f'ожид.: {expected_L:.0f}')

            axes[1, 4].axvline(x=median_L, color='g', linestyle=':',
                               linewidth=2, label=f'медиана: {median_L:.0f}')

            params = f"M={block_size}, blocks={n_blocks}, med={median_L:.0f}"

            if mode == 'full':
                params += f", ratio={ratio:.2f}"
                if has_dip:
                    params += "  ⚠ dip!"

            set_title(axes[1, 4], 'lcp', r['passed'], params,
                      skipped=r.get('skipped', False))

            axes[1, 4].set_xlabel('линейная сложность L', fontsize=8)
            axes[1, 4].set_ylabel('блоков', fontsize=8)
            axes[1, 4].legend(loc='upper right', fontsize=6)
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
    '''
    Детальное окно паттернов: 6 панелей.

    Показывает:
      - bitmap_hi (occupancy)
      - bitmap_lo (occupancy)
      - 3 lag-plot
      - bit × position heatmap
      - сводная таблица p-value
    -------------------------------------------------------------------------------
    Pattern details window: 6 panels.
    '''


    r = results[8]
    ex = r.get('extra') or {}


    if not ex.get('subtests'):
        return


    fig, axes = plt.subplots(2, 3, figsize=(18, 12), constrained_layout=True)

    fig.suptitle("Детальная визуализация паттернов (pattern details)",
                 fontsize=14, fontweight='bold')


    # Панель 1: bitmap_hi
    hist_hi = _downsample_hist(ex.get('hist_hi'))

    if hist_hi is not None:

        axes[0, 0].imshow(hist_hi.T, origin='lower', cmap='viridis',
                          aspect='auto', interpolation='nearest',
                          rasterized=True)

        axes[0, 0].set_title('Bitmap: (x[i], x[i+1]) — normalised to grid',
                             fontsize=10, fontweight='bold')

        axes[0, 0].set_xlabel('x[i] (grid)', fontsize=9)
        axes[0, 0].set_ylabel('x[i+1] (grid)', fontsize=9)


    # Панель 2: bitmap_lo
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


    # Панели 3–5: lag-plot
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


    # Панель 6: bit × position + сводная таблица
    ax6 = axes[1, 2]

    if ex.get('bitpos_matrix') is not None:

        im = ax6.imshow(ex['bitpos_matrix'], origin='lower',
                        cmap='RdBu_r', aspect='auto',
                        vmin=0.4, vmax=0.6, interpolation='nearest',
                        rasterized=True)

        ax6.set_title('Bit × position (mean over windows)',
                      fontsize=10, fontweight='bold')

        ax6.set_xlabel('позиция в окне (position in window)', fontsize=9)
        ax6.set_ylabel('разряд (bit)', fontsize=9)

        fig.colorbar(im, ax=ax6, fraction=0.046, pad=0.04,
                     label='доля единиц (fraction of ones)')


    lines = ["p-values (methods):"]

    for s in ex.get('subtests', []):
        lines.append(f"  {s['label']:<30} p = {s['p']:.2e}  ({s['method']})")


    lines.append("")
    lines.append(f"p_combined (Fisher, n_indep={ex.get('n_independent', 0)}) = "
                 f"{ex.get('p_combined', 0):.3e}")
    lines.append(f"Worst view: {ex.get('worst_label', '—')}")


    table_text = "\n".join(lines)

    ax6.text(0.02, 0.02, table_text, transform=ax6.transAxes,
             fontsize=7, family='monospace',
             va='bottom', ha='left',
             bbox=dict(boxstyle='round', facecolor='lightyellow', alpha=0.9))


    try:
        fig.canvas.draw()
    except Exception as e:
        print(f"[!] Ошибка отрисовки окна паттернов: {e}")

    plt.show()



def plot_lcp_details(values, results):
    '''детальное окно LCP / Rank (LCP / Rank details window)'''


    r = results[9]
    ex = r.get('extra') or {}

    if not ex:
        return


    mode = ex.get('mode', 'nist')


    if mode == 'rank':

        fig, axes = plt.subplots(1, 2, figsize=(16, 6), constrained_layout=True)

        fig.suptitle("Rank of Binary Matrix (NIST 2.10) — детали",
                     fontsize=14, fontweight='bold')


        if 'ranks' in ex:

            ranks = ex['ranks']
            M     = ex['M']

            axes[0].hist(ranks, bins=range(M - 10, M + 2),
                         edgecolor='black', alpha=0.7,
                         color='mediumorchid', align='left')

            axes[0].axvline(x=M, color='r', linestyle='--',
                            linewidth=2, label=f'идеал: {M}')

            axes[0].set_title(f'Распределение ранга GF(2) (M=Q={M})',
                              fontsize=11, fontweight='bold')
            axes[0].set_xlabel('ранг', fontsize=10)
            axes[0].set_ylabel('матриц', fontsize=10)
            axes[0].legend(loc='upper left', fontsize=9)
            axes[0].grid(True, alpha=0.3)


        if 'F_M' in ex:

            F_M = ex['F_M']

            axes[1].hist(F_M, bins=30, edgecolor='black', alpha=0.7,
                         color='teal')

            axes[1].axvline(x=0.75, color='r', linestyle='--',
                            linewidth=1.5, label='0.75 (NIST)')

            axes[1].axvline(x=0.85, color='r', linestyle='--',
                            linewidth=1.5, label='0.85 (NIST)')

            axes[1].set_title('Распределение F_M (NIST-метрика)',
                              fontsize=11, fontweight='bold')
            axes[1].set_xlabel('F_M', fontsize=10)
            axes[1].set_ylabel('матриц', fontsize=10)
            axes[1].legend(loc='upper right', fontsize=9)
            axes[1].grid(True, alpha=0.3)


    elif mode == 'full' and 'full_profile' in ex:

        fig, axes = plt.subplots(1, 3, figsize=(20, 6), constrained_layout=True)

        fig.suptitle("Linear Complexity Profile (LCP) — детали",
                     fontsize=14, fontweight='bold')


        if len(ex['full_profile']) > 0:

            full_prof = ex['full_profile']

            i_full = np.arange(16, len(full_prof) + 1)

            axes[0].plot(i_full, full_prof, 'b-', linewidth=1.8,
                         label='L(i) — эмпирическая')

            axes[0].plot([0, len(full_prof)], [0, len(full_prof) / 2.0],
                         'r--', linewidth=2, label='i/2 (идеал)')

            std_ideal = np.sqrt(86.0 / 81.0 * i_full / 2.0)

            axes[0].fill_between(i_full,
                                  i_full / 2.0 - 3 * std_ideal,
                                  i_full / 2.0 + 3 * std_ideal,
                                  alpha=0.15, color='red', label='±3σ')

            axes[0].set_title('Профиль L(i)', fontsize=11, fontweight='bold')
            axes[0].set_xlabel('длина префикса i', fontsize=10)
            axes[0].set_ylabel('L(i)', fontsize=10)
            axes[0].legend(loc='upper left', fontsize=9)
            axes[0].grid(True, alpha=0.3)


        if 'L_values' in ex:

            L_values   = ex['L_values']
            expected_L = ex['expected_L']
            median_L   = ex['median_L']
            min_L      = ex['min_L']
            max_L      = ex['max_L']

            axes[1].hist(L_values, bins=max(10, min(50, len(L_values) // 5)),
                         edgecolor='black', alpha=0.7, color='mediumorchid')

            axes[1].axvline(x=expected_L, color='r', linestyle='--',
                            linewidth=2, label=f'ожид.: {expected_L:.0f}')

            axes[1].axvline(x=median_L, color='g', linestyle=':',
                            linewidth=2, label=f'медиана: {median_L:.0f}')

            axes[1].axvline(x=min_L, color='orange', linestyle='-.',
                            linewidth=1.5, label=f'min: {min_L}')

            axes[1].axvline(x=max_L, color='blue', linestyle='-.',
                            linewidth=1.5, label=f'max: {max_L}')

            axes[1].set_title('Распределение L', fontsize=11, fontweight='bold')
            axes[1].set_xlabel('L', fontsize=10)
            axes[1].set_ylabel('блоков', fontsize=10)
            axes[1].legend(loc='upper right', fontsize=8)
            axes[1].grid(True, alpha=0.3)


        if 'L_values' in ex:

            L_values   = ex['L_values']
            expected_L = ex['expected_L']
            std_L      = ex['std_L']
            worst_idx  = ex.get('worst_block_idx', -1)

            block_idx = np.arange(len(L_values))

            axes[2].plot(block_idx, L_values, 'o-', linewidth=1.5, markersize=5,
                         color='steelblue', label='L по блокам')

            axes[2].axhline(y=expected_L, color='r', linestyle='--',
                            linewidth=2, label=f'ожид.: {expected_L:.0f}')

            axes[2].fill_between([0, len(L_values) - 1],
                                  expected_L - 3 * std_L,
                                  expected_L + 3 * std_L,
                                  alpha=0.15, color='red', label='±3σ')

            if worst_idx >= 0:
                axes[2].plot(worst_idx, L_values[worst_idx], 'o',
                             markersize=15, markerfacecolor='none',
                             markeredgecolor='red', markeredgewidth=2,
                             label=f'worst: idx={worst_idx}')

            axes[2].set_title('L по индексам блоков', fontsize=11, fontweight='bold')
            axes[2].set_xlabel('индекс блока', fontsize=10)
            axes[2].set_ylabel('L', fontsize=10)
            axes[2].legend(loc='upper right', fontsize=8)
            axes[2].grid(True, alpha=0.3)
            axes[2].xaxis.set_major_locator(MaxNLocator(integer=True))

    else:

        if 'L_values' not in ex:
            return

        fig, ax = plt.subplots(figsize=(10, 6), constrained_layout=True)

        fig.suptitle(f"Linear Complexity (mode={mode}) — детали",
                     fontsize=14, fontweight='bold')

        L_values   = ex['L_values']
        expected_L = ex['expected_L']
        median_L   = ex.get('median_L', expected_L)
        block_size = ex['block_size']
        n_blocks   = ex['n_blocks']

        ax.hist(L_values, bins=max(10, min(50, n_blocks // 5)),
                edgecolor='black', alpha=0.7, color='mediumorchid',
                label=f'L по блокам (n={n_blocks})')

        ax.axvline(x=expected_L, color='r', linestyle='--',
                   linewidth=2, label=f'ожид.: {expected_L:.0f}')

        ax.axvline(x=median_L, color='g', linestyle=':',
                   linewidth=2, label=f'медиана: {median_L:.0f}')

        ax.set_title(f'M={block_size}, blocks={n_blocks}', fontsize=11)
        ax.set_xlabel('L', fontsize=10)
        ax.set_ylabel('блоков', fontsize=10)
        ax.legend(loc='upper right', fontsize=9)
        ax.grid(True, alpha=0.3)


    try:
        fig.canvas.draw()
    except Exception as e:
        print(f"[!] Ошибка отрисовки окна LCP: {e}")

    plt.show()




# ===============================================================================
#                      СОХРАНЕНИЕ ОТЧЁТА
# ===============================================================================
#                      SAVING REPORT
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

            skipped = r.get('skipped', False)

            if skipped:
                status = "ПРОПУЩЕН (SKIPPED)"
            elif r['passed']:
                status = "ПРОЙДЕН (PASSED)"
            else:
                status = "НЕ ПРОЙДЕН (FAILED)"

            f.write(f"  {r['name']}\n")
            f.write(f"    Статус (status): {status}\n")

            if not skipped:
                f.write(f"    P-value:         {r['p_value']:.6f}\n")

            if r.get('extra'):

                ex = r['extra']

                if skipped and 'reason' in ex:
                    f.write(f"    Причина (reason): {ex['reason']}\n")

                if 'block_size' in ex and 'n_blocks' not in ex:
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

                # pattern details
                if 'subtests' in ex:
                    f.write(f"    pattern p_combined: {ex['p_combined']:.4e} (Fisher)\n")
                    f.write(f"    worst pattern:      {ex['worst_label']}\n")
                    f.write(f"    n_subtests:         {ex['n_subtests']}\n")
                    f.write(f"    n_independent:      {ex['n_independent']}\n")

                    for s in ex['subtests']:
                        f.write(f"      {s['label']:<35} p = {s['p']:.4e}  [{s['method']}]\n")

                mode = ex.get('mode', None)

                if mode == 'rank':
                    f.write(f"    mode:            rank (NIST 2.10)\n")
                    f.write(f"    M×Q:             {ex['M']}×{ex['Q']}\n")
                    f.write(f"    n_matrices:      {ex['n_matrices']}\n")
                    f.write(f"    median_rank:     {ex['median_rank']:.0f}\n")
                    f.write(f"    min / max rank:  {ex['min_rank']} / {ex['max_rank']}\n")
                    f.write(f"    chi2:            {ex['chi2']:.4f}\n")

                elif mode in ('nist', 'fast', 'full'):
                    f.write(f"    mode:            {mode}\n")
                    f.write(f"    block_size:      {ex['block_size']}\n")
                    f.write(f"    n_blocks:        {ex['n_blocks']}\n")
                    f.write(f"    expected L:      {ex['expected_L']:.2f}  (std={ex['std_L']:.2f})\n")

                    if 'mean_L' in ex:
                        f.write(f"    mean L:          {ex['mean_L']:.2f}\n")

                    f.write(f"    median L:        {ex['median_L']:.0f}\n")

                    if 'min_L' in ex:
                        f.write(f"    min / max L:     {ex['min_L']} / {ex['max_L']}\n")

                    if 'ratio' in ex:
                        f.write(f"    ratio (med/exp): {ex['ratio']:.4f}\n")

                    if 'has_local_dip' in ex:
                        f.write(f"    has_local_dip:   {ex['has_local_dip']}\n")

                    if 'worst_block_idx' in ex:
                        f.write(f"    worst_block:     idx={ex['worst_block_idx']}, L={ex['worst_block_L']}\n")

                    if 'p_chi2' in ex:
                        f.write(f"    p_chi2:          {ex['p_chi2']:.6f}\n")

                    if 'p_t' in ex:
                        f.write(f"    p_t:             {ex['p_t']:.6f}\n")

                    if 'p_min' in ex:
                        f.write(f"    p_min:           {ex['p_min']:.6f}\n")

                    if 'p_combined' in ex and mode == 'full':
                        f.write(f"    p_combined:      {ex['p_combined']:.6f} (Fisher)\n")

            f.write("\n\n")


        f.write("-" * 70 + "\n")
        f.write("\tИТОГОВАЯ ОЦЕНКА КАЧЕСТВА (FINAL QUALITY ASSESSMENT)\n")
        f.write("-" * 70 + "\n\n\n")

        f.write(f"  Пройдено тестов (passed):   {quality['passed']}/{quality['total']}\n")
        f.write(f"  Провалено (failed):         {quality['failed']}\n")
        f.write(f"  Пропущено (skipped):        {quality['skipped']}\n")
        f.write(f"  Выполнено (executed):       {quality['executed']}\n")
        f.write(f"  Соотношение (ratio raw):    {quality['ratio'] * 100:.1f}%\n")
        f.write(f"  Соотношение (ratio exec):   {quality['ratio_exec'] * 100:.1f}%\n")
        f.write(f"  Доля пропусков (skip):      {quality['skip_ratio'] * 100:.1f}%\n")
        f.write(f"  Биномиальный p-value:       {quality['p_binom']:.6f}\n")
        f.write(f"  Категория (grade):          {quality['grade']}\n\n\n")

        f.write("  ВАЖНО: пропущенный тест НЕ считается пройденным.\n")
        f.write("  Оценка ОТЛИЧНО требует: skip ≤ 10%, passed/total ≥ 90%,\n")
        f.write("  failed ≤ 1, p_binom ≥ 0.5.\n\n\n")

        f.write("  Для сертификации используйте NIST SP 800-22 / TestU01 / PractRand.\n\n\n")


        f.write("=" * 70 + "\n")
        f.write("\tКОНЕЦ ОТЧЕТА (END OF REPORT)\n")
        f.write("=" * 70 + "\n\n\n\n")


    return report_path




# ===============================================================================
#                      ОСНОВНАЯ ФУНКЦИЯ
# ===============================================================================
#                      MAIN FUNCTION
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
        'lcp_mode':  'nist',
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

        elif a.startswith('--lcp-mode='):
            val = a.split('=', 1)[1]
            if val not in ('nist', 'fast', 'rank', 'full'):
                print(f"Неизвестный lcp-mode: {val} (nist|fast|rank|full)")
                sys.exit(1)
            opts['lcp_mode'] = val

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

    if opts['lcp_mode'] != 'nist':
        print(f"LCP mode: {opts['lcp_mode']}")


    if values is not None and len(values) < 10000:
        print("\n[!] ВНИМАНИЕ: очень малая выборка (< 10000 значений).")
        print("    Результаты могут быть нестабильными.\n")

    if len(bits) < MIN_BITS_FOR_TESTS:
        print("\n[!] ВНИМАНИЕ: менее 8000 бит — часть тестов может быть пропущена.\n")



    # ===========================================================================
    # выполнение тестов
    # ===========================================================================
    print("\n\n\n" + "=" * 80 + "\n")
    print("\tВЫПОЛНЕНИЕ ТЕСТОВ (RUNNING TESTS)\n")
    print("=" * 80 + "\n")


    def _pattern_wrapper():
        return test_pattern_visualization(values, bit_width)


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
            ("10. Linear / Rank Test (" + opts['lcp_mode'] + ")", lambda: test_lcp(bits, mode=opts['lcp_mode'])),
        ]


    results = []

    for name, func in tests:

        t0 = time.perf_counter()

        passed, p_value, extra = func()

        elapsed = time.perf_counter() - t0

        skipped = bool(extra.get('skipped', False)) if extra else False

        if skipped:
            status = "SKIP"
        elif passed:
            status = "OK  "
        else:
            status = "FAIL"

        p_str = "—" if skipped else f"{p_value:.6f}"

        print(f"{status}  {name:<48} p = {p_str:<10} ({elapsed:.3f} с)")

        if skipped and 'reason' in extra:
            print(f"      причина: {extra['reason']}")

        if extra and not skipped:

            info = []

            if 'block_size' in extra and 'n_blocks' not in extra:
                info.append(f"block={extra['block_size']}")

            if 'num_bins' in extra:
                info.append(f"bins={extra['num_bins']}")

            if 'M' in extra and 'mode' not in extra:
                info.append(f"M={extra['M']}")

            if 'sample_size' in extra:
                info.append(f"n_sample={extra['sample_size']}")

            if 'grid' in extra and 'subtests' in extra:
                info.append(f"grid={extra['grid']} indep={extra['n_independent']}")

            if 'L_values' in extra:
                info.append(f"M={extra['block_size']} blocks={extra['n_blocks']} "
                            f"med={extra['median_L']:.0f}")
                if 'ratio' in extra:
                    info.append(f"ratio={extra['ratio']:.2f}")
                if extra.get('has_local_dip'):
                    info.append("⚠ dip")

            if 'ranks' in extra:
                info.append(f"matrices={extra['n_matrices']} "
                            f"med_rank={extra['median_rank']:.0f}")

            if 'p_combined' in extra and 'subtests' in extra:
                info.append(f"Fisher p={extra['p_combined']:.2e}")

            if info:
                print(f"      {'; '.join(info)}")

        results.append({
            'name':    name,
            'passed':  passed,
            'skipped': skipped,
            'p_value': p_value,
            'extra':   extra
        })



    quality = evaluate_quality(results)

    print("\n\n\n" + "=" * 80 + "\n\n")

    print(f"ИТОГ (SUMMARY):")
    print(f"  passed={quality['passed']}/{quality['total']}, "
          f"failed={quality['failed']}, skipped={quality['skipped']}")
    print(f"  ratio_raw  = {quality['ratio'] * 100:.1f}%  (passed / total)")
    print(f"  ratio_exec = {quality['ratio_exec'] * 100:.1f}%  (passed / executed)")
    print(f"  skip_ratio = {quality['skip_ratio'] * 100:.1f}%")
    print(f"  p_binom    = {quality['p_binom']:.6f}")
    print(f"  ОЦЕНКА (grade): {quality['grade']}")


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
            plot_lcp_details(values, results)
        except Exception as e:
            print(f"\n[!] Ошибка при построении окна LCP: {e}")
            import traceback
            traceback.print_exc()

    else:
        print("[--no-plot] Графики отключены (plots disabled)\n")


    print(f"\nОбщее время (total time): {time.perf_counter() - t_total:.2f} с\n")




# ===============================================================================


if __name__ == "__main__":
    main()


























