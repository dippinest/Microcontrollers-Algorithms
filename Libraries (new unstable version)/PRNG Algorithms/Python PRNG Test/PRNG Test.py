
# ===============================================================================
#
#  Скрипт для статистического тестирования ГПСЧ на малых выборках
#  (10 000 - 1 000 000 значений). Набор из 10 наиболее значимых тестов,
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
#  9. Pair Distribution (2D Histogram) Test
# 10. Linear Complexity Test (Berlekamp-Massey)
#
#  Внимание! Эти тесты (особенно на малой выборке)
#  показывают лишь базовые особенности исследуемого алгоритма ГПСЧ.
#  Для более глубокого анализа свойств ГПСЧ следует использовать более строгие
#  наборы тестов (например, NIST SP 800-22, TestU01 (BigCrush) или PractRand)
#
# -------------------------------------------------------------------------------
#
#  Script for statistical testing of a PRNG on small samples
#  (10 000 - 1 000 000 values). A set of 10 most significant tests,
#  including special tests for weaknesses of linear PRNGs
#  (XorShift, LFSR, etc.):
#
#  1. Frequency (Monobit) Test
#  2. Frequency Test within a Block
#  3. Runs Test
#  4. Test for the Longest Run of Ones in a Block
#  5. Chi-Square Uniformity Test
#  6. Kolmogorov-Smirnov Test
#  7. Autocorrelation Test (Ljung-Box Q-statistic)
#  8. Bit-Distribution per Position Test
#  9. Pair Distribution (2D Histogram) Test
# 10. Linear Complexity Test (Berlekamp-Massey)
#
#  Attention! These tests (especially on a small sample)
#  show only the basic features of the PRNG algorithm under study.
#  For a more in-depth analysis of the PRNG properties,
#  more rigorous sets of tests should be used
#  (for example, NIST SP 800-22, TestU01 (BigCrush), or PractRand)
#
# ===============================================================================



import numpy as np
import matplotlib

matplotlib.use('TkAgg')


import matplotlib.pyplot as plt
from scipy import stats
from scipy.special import erfc, gammaincc
import sys
import os
import time
from datetime import datetime
import warnings


warnings.filterwarnings("ignore")


# параметры (parameters)
ALPHA        = 0.01
COLOR_PASSED = '#2e8b57'
COLOR_FAILED = '#b22222'

# минимальные объёмы данных для каждого теста
# -------------------------------------------------------------------------------
# minimum data volumes for each test
#
MIN_VALUES_FOR_TESTS = 1000
MIN_BITS_FOR_TESTS   = 8000
CHI2_BINS            = 32
BLOCK_SIZE           = 128
MIN_BLOCKS           = 10
BM_MAX_N             = 2048
GAP_MAX_LAG          = 20
PAIR_GRID            = 16




# ===============================================================================
#                      ЗАГРУЗКА ДАННЫХ
# ===============================================================================
#                       DATA LOADING
# ===============================================================================


def load_data(filepath):

    '''загрузка данных (data loading)'''


    ext = os.path.splitext(filepath)[1].lower()
    t0  = time.perf_counter()


    try:

        if ext == '.npy':
            values = np.load(filepath)

        elif ext in ('.csv', '.txt'):
            values = np.loadtxt(
                filepath,
                delimiter=',' if ext == '.csv' else None,
                dtype=np.float64,
                ndmin=1
            )

        else:
            print(f"Неподдерживаемое расширение (unsupported extension): {ext}")
            sys.exit(1)


    except Exception as e:
        print(f"Ошибка загрузки (loading error): {e}")
        sys.exit(1)


    values = values.flatten()

    print(f"\nЗагружено (loaded): {len(values)} значений за {time.perf_counter() - t0:.3f} с")


    return values



def convert_csv_to_npy(filepath):

    '''конвертация CSV в NPY (CSV to NPY conversion)'''


    npy_path = os.path.splitext(filepath)[0] + '.npy'


    print(f"\nКонвертация (converting): {filepath} -> {npy_path}")

    t0 = time.perf_counter()

    values = np.loadtxt(filepath, delimiter=',', dtype=np.float64, ndmin=1)

    np.save(npy_path, values)


    print(f"\nГотово (done): {len(values)} значений за {time.perf_counter() - t0:.3f} с")


    return npy_path



def values_to_bits(values, bit_width):

    '''преобразование чисел в биты (numbers to bits)'''


    vmin, vmax = np.min(values), np.max(values)


    if vmax == vmin:
        return np.zeros(0, dtype=np.uint8)


    normalized = ((values - vmin) / (vmax - vmin) * ((1 << bit_width) - 1)).astype(np.uint32)

    shifts = np.arange(bit_width - 1, -1, -1, dtype=np.uint32)


    return ((normalized[:, None] >> shifts[None, :]) & 1).astype(np.uint8).flatten()



def values_to_raw_ints(values, bit_width):

    '''преобразование в целые без нормализации (raw ints)'''


    vmin, vmax = np.min(values), np.max(values)


    if vmax == vmin:
        return np.zeros(0, dtype=np.uint32)


    max_val = (1 << bit_width) - 1


    return np.clip(
        ((values - vmin) / (vmax - vmin) * max_val).round().astype(np.int64),
        0, max_val
    ).astype(np.uint32)




# ===============================================================================
#                      КЛАССИЧЕСКИЕ ТЕСТЫ
# ===============================================================================
#                      CLASSIC TESTS
# ===============================================================================


def test_frequency_monobit(bits):

    '''
    Frequency (Monobit) Test — баланс единиц и нулей
    (NIST SP 800-22, раздел 2.1)
    -------------------------------------------------------------------------------
    Frequency (Monobit) Test — balance of ones and zeros
    (NIST SP 800-22, section 2.1)
    '''


    if len(bits) < 100:
        return False, 0.0


    ones  = np.sum(bits)
    zeros = len(bits) - ones
    s_obs = abs(int(ones) - int(zeros)) / np.sqrt(len(bits))


    p = erfc(s_obs / np.sqrt(2))


    return p > ALPHA, float(p)



def test_frequency_within_block(bits, block_size=BLOCK_SIZE):

    '''
    Frequency Test within a Block — локальный баланс в блоках
    (NIST SP 800-22, раздел 2.2)
    -------------------------------------------------------------------------------
    Frequency Test within a Block — local balance in blocks
    (NIST SP 800-22, section 2.2)
    '''


    n = len(bits)
    num_blocks = n // block_size


    if num_blocks < MIN_BLOCKS:
        return False, 0.0


    blocks = bits[:num_blocks * block_size].reshape(num_blocks, block_size)
    pi_i   = np.mean(blocks, axis=1)


    chi2 = 4.0 * block_size * np.sum((pi_i - 0.5) ** 2)

    p = gammaincc(num_blocks / 2.0, chi2 / 2.0)


    return p > ALPHA, float(p)



def test_runs(bits):

    '''
    Runs Test — число серий
    (NIST SP 800-22, раздел 2.3)
    -------------------------------------------------------------------------------
    Runs Test — number of runs
    (NIST SP 800-22, section 2.3)
    '''


    n = len(bits)


    if n < 100:
        return False, 0.0


    pi = np.mean(bits)


    if abs(pi - 0.5) >= 2.0 / np.sqrt(n):
        return False, 0.0


    v_obs = 1 + np.sum(bits[1:] != bits[:-1])
    num   = abs(v_obs - 2.0 * n * pi * (1.0 - pi))
    den   = 2.0 * np.sqrt(2.0 * n) * pi * (1.0 - pi)

    p = erfc(num / den)


    return p > ALPHA, float(p)



def test_longest_run_of_ones(bits):

    '''
    Test for the Longest Run of Ones in a Block —
    самая длинная серия единиц в блоке
    (NIST SP 800-22, раздел 2.4)

    Адаптирован для малых выборок: если бит < 6272 — уменьшаем блок до 8.

    Классификация по бинам NIST:
      M = 8:     "≤1", "2", "3", "≥4"
      M = 128:   "≤4", "5", "6", "7", "8", "≥9"
      M = 10000: "≤10", "11", "12", "13", "14", "15", "≥16"
    -------------------------------------------------------------------------------
    Test for the Longest Run of Ones in a Block
    (NIST SP 800-22, section 2.4)

    Adapted for small samples: if bits < 6272, reduce block to 8.
    '''


    n = len(bits)


    if n < 1280:
        return False, 0.0


    # upper_bounds — верхние границы (включительно) для первых n-1 бинов;
    # последний бин — "больше последней границы"
    # ---------------------------------------------------------------------------
    # upper_bounds — inclusive upper bounds for the first n-1 bins;
    # the last bin is "greater than the last bound"
    #
    if n < 6272:
        M, upper_bounds = 8, [1, 2, 3]
        pi_expected = np.array([0.2148, 0.3672, 0.2305, 0.1875])

    elif n < 75000:
        M, upper_bounds = 128, [4, 5, 6, 7, 8]
        pi_expected = np.array([0.1174, 0.2430, 0.2493, 0.1752, 0.1027, 0.1124])

    else:
        M, upper_bounds = 10000, [10, 11, 12, 13, 14, 15]
        pi_expected = np.array([0.0882, 0.2092, 0.2483, 0.1933, 0.1208, 0.0675, 0.0727])


    num_blocks = n // M


    if num_blocks < MIN_BLOCKS:
        return False, 0.0


    trimmed  = bits[:num_blocks * M].reshape(num_blocks, M)
    v_counts = np.zeros(len(pi_expected), dtype=int)



    # векторизованный поиск самой длинной серии единиц в каждом блоке
    # ---------------------------------------------------------------------------
    # vectorized search of the longest run of ones in each block
    #
    for block in trimmed:

        diffs  = np.diff(np.concatenate(([0], block, [0])))

        starts = np.where(diffs == 1)[0]
        ends   = np.where(diffs == -1)[0]

        max_run = int(np.max(ends - starts)) if len(starts) > 0 else 0

        # классификация по бинам NIST
        # -----------------------------------------------------------------------
        # NIST bin classification
        #
        idx = len(upper_bounds)

        for i, ub in enumerate(upper_bounds):
            if max_run <= ub:
                idx = i
                break

        v_counts[idx] += 1


    chi2 = np.sum((v_counts - num_blocks * pi_expected) ** 2 /
                  (num_blocks * pi_expected))

    p = gammaincc(len(v_counts) / 2.0, chi2 / 2.0)


    return p > ALPHA, float(p)



def test_chi_square_uniformity(values, num_bins=CHI2_BINS):

    '''
    Chi-Square Uniformity Test — равномерность распределения
    (классический тест)

    Для малых выборок используем меньше бинов (32 вместо 256).
    -------------------------------------------------------------------------------
    Chi-Square Uniformity Test — distribution uniformity
    (classic test)

    For small samples, we use fewer bins (32 instead of 256).
    '''


    if len(values) < num_bins * 5:
        return False, 0.0


    observed, _ = np.histogram(values, bins=num_bins)
    expected    = len(values) / num_bins


    chi2 = np.sum((observed - expected) ** 2 / expected)

    p = 1.0 - stats.chi2.cdf(chi2, df=num_bins - 1)


    return p > ALPHA, float(p)



def test_kolmogorov_smirnov(values):

    '''
    Kolmogorov-Smirnov Test — сравнение с равномерным законом
    (классический тест)
    -------------------------------------------------------------------------------
    Kolmogorov-Smirnov Test — comparison with uniform distribution
    (classic test)
    '''


    if len(values) < 100:
        return False, 0.0


    vmin, vmax = np.min(values), np.max(values)


    if vmax == vmin:
        return False, 0.0

    _, p = stats.kstest((values - vmin) / (vmax - vmin), 'uniform')


    return p > ALPHA, float(p)



def test_autocorrelation(values, max_lag=GAP_MAX_LAG):

    '''
    Autocorrelation Test (Ljung-Box Q-statistic) — лаговая корреляция
    (классический тест на независимость)

    В отличие от проверки каждого лага отдельно (что при 20 лагах и уровне
    α = 0.01 даёт ~64% ложных срабатываний даже у идеального ГПСЧ), здесь
    используется суммарная Q-статистика Льюнга-Бокса, которая корректно
    агрегирует все лаги и даёт осмысленный p-value.
    -------------------------------------------------------------------------------
    Autocorrelation Test (Ljung-Box Q-statistic) — lag correlation
    (classic independence test)

    Unlike checking each lag separately (which for 20 lags and α = 0.01
    gives ~64% false positives even for an ideal PRNG), here the aggregate
    Ljung-Box Q-statistic is used, which correctly aggregates all lags and
    gives a meaningful p-value.
    '''


    n = len(values)
    max_lag = min(max_lag, n // 10)

    if max_lag < 1:
        return False, 0.0


    std_val = np.std(values)


    if std_val == 0:
        return False, 0.0


    norm = (values - np.mean(values)) / std_val

    corr = np.array([np.mean(norm[:-lag] * norm[lag:])
                     for lag in range(1, max_lag + 1)])

    # Q-статистика Льюнга-Бокса
    # ---------------------------------------------------------------------------
    # Ljung-Box Q-statistic
    #
    lags = np.arange(1, max_lag + 1)

    Q = n * (n + 2) * np.sum(corr ** 2 / (n - lags))

    p = 1.0 - stats.chi2.cdf(Q, df=max_lag)


    return p > ALPHA, float(p)




# ===============================================================================
#                      СПЕЦИАЛЬНЫЕ ТЕСТЫ ДЛЯ EMBEDDED-ГПСЧ
# ===============================================================================
#                      SPECIAL TESTS FOR EMBEDDED PRNGS
# ===============================================================================


def test_bit_distribution_per_position(values, bit_width):

    '''
    Bit-Distribution per Position Test — баланс каждого разряда отдельно

    Xorshift (и XORShift16 в особенности) часто имеет смещённые младшие биты.
    Тест проверяет каждый разряд независимо.
    -------------------------------------------------------------------------------
    Bit-Distribution per Position Test — balance of each bit separately

    Xorshift (especially XORShift16) often has biased low bits.
    The test checks each bit independently.
    '''


    n = len(values)


    if n < 1000:
        return False, 0.0


    vmin, vmax = np.min(values), np.max(values)

    if vmax == vmin:
        return False, 0.0


    ints = ((values - vmin) / (vmax - vmin) * ((1 << bit_width) - 1)).round().astype(np.uint32)


    # χ2 по всем разрядам сразу (сумма)
    # ---------------------------------------------------------------------------
    # χ2 over all bits at once (sum)
    #
    total_chi2 = 0.0
    bits_tested = 0


    for b in range(bit_width):

        ones  = np.sum((ints >> b) & 1)
        zeros = n - ones

        exp = n / 2.0

        if exp < 5:
            continue

        chi2_b = (ones - exp) ** 2 / exp + (zeros - exp) ** 2 / exp

        total_chi2 += chi2_b
        bits_tested += 1


    if bits_tested == 0:
        return False, 0.0


    # сумма χ2 по независимым разрядам ~ χ2(bits_tested)
    # ---------------------------------------------------------------------------
    # sum of χ2 over independent bits ~ χ2(bits_tested)
    #
    p = 1.0 - stats.chi2.cdf(total_chi2, df=bits_tested)


    return p > ALPHA, float(p)



def test_pair_distribution(values, grid=PAIR_GRID):

    '''
    Pair Distribution (2D Histogram) Test — многомерные зависимости

    Строит 2D-гистограмму пар (x[i], x[i+1]) и проверяет равномерность.
    Ловит линейные зависимости между соседними значениями (Xorshift!).
    -------------------------------------------------------------------------------
    Pair Distribution (2D Histogram) Test — multidimensional dependencies

    Builds a 2D histogram of pairs (x[i], x[i+1]) and checks uniformity.
    Catches linear dependencies between adjacent values (Xorshift!).
    '''


    n = len(values)


    if n < grid * grid * 5:
        return False, 0.0


    vmin, vmax = np.min(values), np.max(values)

    if vmax == vmin:
        return False, 0.0


    ints = ((values - vmin) / (vmax - vmin) * (grid - 1)).round().astype(np.int64)
    ints = np.clip(ints, 0, grid - 1)


    # 2D-гистограмма пар
    # ---------------------------------------------------------------------------
    # 2D histogram of pairs
    #
    pairs = np.stack([ints[:-1], ints[1:]], axis=1)

    hist, _, _ = np.histogram2d(pairs[:, 0], pairs[:, 1],
                                 bins=[np.arange(grid + 1), np.arange(grid + 1)])


    # χ2 по ячейкам
    # ---------------------------------------------------------------------------
    # χ2 over cells
    #
    total    = hist.sum()
    expected = total / (grid * grid)


    if expected < 5:
        return False, 0.0


    chi2 = np.sum((hist - expected) ** 2 / expected)
    p = 1.0 - stats.chi2.cdf(chi2, df=grid * grid - 1)


    return p > ALPHA, float(p)



def _berlekamp_massey(seq):

    '''алгоритм Берлекэмпа-Мэсси (Berlekamp-Massey algorithm)'''


    n = len(seq)


    C = np.zeros(n + 1, dtype=np.int8)
    B = np.zeros(n + 1, dtype=np.int8)
    C[0] = B[0] = 1


    L = 0
    m = 1
    b = 1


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
            b = d
            m = 1
        else:
            m += 1


    return L



def test_linear_complexity(bits):

    '''
    Linear Complexity Test (Berlekamp-Massey)
    (NIST SP 800-22, раздел 2.10)

    Xorshift линеен над GF(2). Его линейная сложность растёт медленно
    (для XORShift16 — ~16–32 вместо ~n/2 для случайной последовательности).
    Это САМЫЙ мощный тест против Xorshift.
    -------------------------------------------------------------------------------
    Linear Complexity Test (Berlekamp-Massey)
    (NIST SP 800-22, section 2.10)

    Xorshift is linear over GF(2). Its linear complexity grows slowly
    (for XORShift16 — ~16–32 instead of ~n/2 for a random sequence).
    This is the MOST powerful test against Xorshift.
    '''


    n = len(bits)


    if n < 1000:
        return False, 0.0


    # ограничиваем длину для O(n^2)
    # ---------------------------------------------------------------------------
    # limit length for O(n^2)
    #
    n_use = min(n, BM_MAX_N)

    seq = bits[:n_use].astype(np.int8)


    L = _berlekamp_massey(seq)


    # для случайной последовательности L ~ n/2
    # стандартное отклонение ~ sqrt(86/81 * n / 2)
    # ---------------------------------------------------------------------------
    # for a random sequence, L ~ n/2
    # standard deviation ~ sqrt(86/81 * n / 2)
    #
    expected_L = n_use / 2.0
    std_L      = np.sqrt(86.0 / 81.0 * n_use / 2.0)


    if std_L == 0:
        return False, 0.0


    z = (L - expected_L) / std_L


    # двусторонний p-value
    # ---------------------------------------------------------------------------
    # two-sided p-value
    #
    p = erfc(abs(z) / np.sqrt(2))


    return p > ALPHA, float(p)




# ===============================================================================
#                      ОЦЕНКА КАЧЕСТВА
# ===============================================================================
#                      QUALITY ASSESSMENT
# ===============================================================================


def evaluate_quality(results):

    '''оценка качества ГПСЧ (PRNG quality assessment)'''


    passed = sum(1 for r in results if r['passed'])
    total  = len(results)
    ratio  = passed / total if total else 0.0


    if ratio >= 0.95:
        grade = "ОТЛИЧНО (EXCELLENT)"
    elif ratio >= 0.80:
        grade = "ХОРОШО (GOOD)"
    elif ratio >= 0.60:
        grade = "УДОВЛЕТВОРИТЕЛЬНО (SATISFACTORY)"
    elif ratio >= 0.40:
        grade = "ПЛОХО (BAD)"
    else:
        grade = "ОЧЕНЬ ПЛОХО (VERY BAD)"


    return {
        'passed': passed,
        'total':  total,
        'ratio':  ratio,
        'grade':  grade
    }




# ===============================================================================
#                      ВИЗУАЛИЗАЦИЯ
# ===============================================================================
#                      VISUALIZATION
# ===============================================================================


def plot_results(values, bits, results, quality):

    '''визуализация результатов (results visualization)'''


    fig, axes = plt.subplots(2, 5, figsize=(22, 10), constrained_layout=True)

    fig.suptitle("Статистический анализ ГПСЧ (PRNG statistical analysis)",
                 fontsize=15, fontweight='bold')


    # короткие имена тестов для заголовков
    # ---------------------------------------------------------------------------
    # short test names for titles
    #
    names = {
        'monobit':  ('Frequency (Monobit)',    'баланс битов'),
        'block':    ('Frequency in a Block',   'блочный баланс'),
        'runs':     ('Runs Test',              'серии'),
        'longest':  ('Longest Run of Ones',    'длинная серия'),
        'chi2':     ('Chi-Square Uniformity',  'равномерность'),
        'ks':       ('Kolmogorov-Smirnov',     'Колмогоров-Смирнов'),
        'autocorr': ('Autocorrelation (LB)',   'автокорреляция'),
        'bitpos':   ('Bit Distribution',       'распр. по битам'),
        'pair':     ('Pair Distribution',      'распр. пар'),
        'lincomp':  ('Linear Complexity',      'лин. сложность'),
    }


    def set_title(ax, key, passed):

        '''установка заголовка с цветом (setting title with color)'''


        en, ru = names[key]
        color  = COLOR_PASSED if passed else COLOR_FAILED
        status = 'ПРОЙДЕН (PASSED)' if passed else 'НЕ ПРОЙДЕН (FAILED)'

        ax.set_title(f"{en}\n({ru})\n{status}",
                     fontsize=8, fontweight='bold', color=color, pad=6)



    # ----------------------------------------------------------------
    # 1. Гистограмма (Chi-Square Uniformity)
    # ----------------------------------------------------------------
    r = results[4]

    axes[0, 0].hist(values, bins=CHI2_BINS, edgecolor='black', alpha=0.7, color='skyblue')

    expected = len(values) / CHI2_BINS

    axes[0, 0].axhline(y=expected, color='r', linestyle='--',
                       linewidth=1.5, label=f'ожид. (exp.): {expected:.1f}')

    set_title(axes[0, 0], 'chi2', r['passed'])

    axes[0, 0].set_xlabel('значение (value)', fontsize=8)
    axes[0, 0].set_ylabel('частота (frequency)', fontsize=8)
    axes[0, 0].legend(loc='upper left', fontsize=7)
    axes[0, 0].grid(True, alpha=0.3)



    # ----------------------------------------------------------------
    # 2. Q-Q plot (Kolmogorov-Smirnov)
    # ----------------------------------------------------------------
    r = results[5]
    vmin, vmax = np.min(values), np.max(values)


    if vmax > vmin:

        norm        = (values - vmin) / (vmax - vmin)
        sorted_vals = np.sort(norm)
        theoretical = np.linspace(0, 1, len(sorted_vals))
        step        = max(1, len(sorted_vals) // 5000)

        axes[0, 1].plot(theoretical[::step], sorted_vals[::step],
                        'bo', alpha=0.5, markersize=2, label='данные (data)')

        axes[0, 1].plot([0, 1], [0, 1], 'r--',
                        linewidth=2, label='идеал (ideal)')

        set_title(axes[0, 1], 'ks', r['passed'])

        axes[0, 1].set_xlabel('теор. квантили (theor. quant.)', fontsize=8)
        axes[0, 1].set_ylabel('эмпир. квантили (empir. quant.)', fontsize=8)
        axes[0, 1].set_xlim(0, 1)
        axes[0, 1].set_ylim(0, 1)
        axes[0, 1].legend(loc='lower right', fontsize=7)
        axes[0, 1].grid(True, alpha=0.3)



    # ----------------------------------------------------------------
    # 3. Автокорреляция (Ljung-Box)
    # ----------------------------------------------------------------
    r = results[6]
    n = len(values)


    std_val = np.std(values)


    if std_val > 0 and n >= 10:

        max_lag = min(20, n // 10)

        norm = (values - np.mean(values)) / std_val

        corr = np.array([np.mean(norm[:-lag] * norm[lag:])
                         for lag in range(1, max_lag + 1)])

        axes[0, 2].bar(range(1, max_lag + 1), corr,
                       color='orange', alpha=0.7, edgecolor='black')

        critical = 1.96 / np.sqrt(n)

        axes[0, 2].axhline(y=critical, color='r', linestyle='--',
                           linewidth=1.2, label=f'95%: ±{critical:.3f}')

        axes[0, 2].axhline(y=-critical, color='r', linestyle='--',
                           linewidth=1.2)

        set_title(axes[0, 2], 'autocorr', r['passed'])

        axes[0, 2].set_xlabel('лаг (lag)', fontsize=8)
        axes[0, 2].set_ylabel('корреляция (correlation)', fontsize=8)
        axes[0, 2].legend(loc='upper left', fontsize=7)
        axes[0, 2].grid(True, alpha=0.3)



    # ----------------------------------------------------------------
    # 4. Баланс битов (Frequency Monobit)
    # ----------------------------------------------------------------
    r = results[0]


    if len(bits) > 0:

        ones  = int(np.sum(bits))
        zeros = len(bits) - ones

        axes[0, 3].bar([0, 1], [zeros, ones],
                       color=['steelblue', 'orange'],
                       alpha=0.8, edgecolor='black')

        expected = len(bits) / 2.0

        axes[0, 3].axhline(y=expected, color='r', linestyle='--',
                           linewidth=2, label=f'ожид. (exp.): {expected:.0f}')

        axes[0, 3].text(0, zeros, f'{zeros}', ha='center', va='bottom',
                        fontsize=8, fontweight='bold')

        axes[0, 3].text(1, ones, f'{ones}', ha='center', va='bottom',
                        fontsize=8, fontweight='bold')

        set_title(axes[0, 3], 'monobit', r['passed'])

        axes[0, 3].set_xticks([0, 1])
        axes[0, 3].set_xticklabels(['нули (zeros)', 'единицы (ones)'], fontsize=8)
        axes[0, 3].set_ylabel('количество (count)', fontsize=8)
        axes[0, 3].set_ylim(0, max(zeros, ones) * 1.15)
        axes[0, 3].legend(loc='upper right', fontsize=7)
        axes[0, 3].grid(True, alpha=0.3, axis='y')



    # ----------------------------------------------------------------
    # 5. Блочный баланс (Frequency within a Block)
    # ----------------------------------------------------------------
    r = results[1]


    if len(bits) >= BLOCK_SIZE * MIN_BLOCKS:

        block_size = BLOCK_SIZE
        num_blocks = len(bits) // block_size

        blocks = bits[:num_blocks * block_size].reshape(num_blocks, block_size)

        pi_i = np.mean(blocks, axis=1)

        axes[0, 4].hist(pi_i, bins=30, edgecolor='black',
                        alpha=0.7, color='teal')

        axes[0, 4].axvline(x=0.5, color='r', linestyle='--',
                           linewidth=1.5, label='0.5')

        set_title(axes[0, 4], 'block', r['passed'])

        axes[0, 4].set_xlabel('доля единиц (fraction of ones)', fontsize=8)
        axes[0, 4].set_ylabel('блоков (blocks)', fontsize=8)
        axes[0, 4].legend(loc='upper right', fontsize=7)
        axes[0, 4].grid(True, alpha=0.3)



    # ----------------------------------------------------------------
    # 6. Число серий (Runs Test)
    # ----------------------------------------------------------------
    r = results[2]


    if len(bits) >= 2:

        transitions = np.sum(bits[1:] != bits[:-1])
        runs        = transitions + 1

        n        = len(bits)
        pi       = np.mean(bits)
        exp_runs = 2.0 * n * pi * (1.0 - pi) + 1.0

        axes[1, 0].bar(['серий (runs)', 'ожидание (expected)'],
                       [runs, exp_runs],
                       color=['steelblue', 'lightgray'],
                       alpha=0.8, edgecolor='black')

        axes[1, 0].text(0, runs, f'{runs}', ha='center', va='bottom',
                        fontsize=8, fontweight='bold')

        axes[1, 0].text(1, exp_runs, f'{exp_runs:.0f}', ha='center', va='bottom',
                        fontsize=8, fontweight='bold')

        set_title(axes[1, 0], 'runs', r['passed'])

        axes[1, 0].set_ylabel('количество (count)', fontsize=8)
        axes[1, 0].set_ylim(0, max(runs, exp_runs) * 1.15)
        axes[1, 0].grid(True, alpha=0.3, axis='y')



    # ----------------------------------------------------------------
    # 7. Самая длинная серия (Longest Run of Ones)
    # ----------------------------------------------------------------
    r = results[3]


    if len(bits) >= 128:

        block_size = 128
        num_blocks = len(bits) // block_size

        blocks = bits[:num_blocks * block_size].reshape(num_blocks, block_size)


        max_runs = []

        for block in blocks:

            diffs  = np.diff(np.concatenate(([0], block, [0])))

            starts = np.where(diffs == 1)[0]
            ends   = np.where(diffs == -1)[0]

            max_run = int(np.max(ends - starts)) if len(starts) > 0 else 0

            max_runs.append(max_run)

        axes[1, 1].hist(max_runs, bins=range(0, max(max_runs) + 2),
                        edgecolor='black', alpha=0.7, color='purple',
                        align='left')

        set_title(axes[1, 1], 'longest', r['passed'])

        axes[1, 1].set_xlabel('длина макс. серии (max run length)', fontsize=8)
        axes[1, 1].set_ylabel('блоков (blocks)', fontsize=8)
        axes[1, 1].grid(True, alpha=0.3, axis='y')



    # ----------------------------------------------------------------
    # 8. Bit-Distribution per Position
    # ----------------------------------------------------------------
    r = results[7]


    if len(values) >= 1000:

        vmin, vmax = np.min(values), np.max(values)

        if vmax > vmin:

            bit_width = 8 if vmax < 256 else 16 if vmax < 65536 else 32

            ints = ((values - vmin) / (vmax - vmin) * ((1 << bit_width) - 1)).round().astype(np.uint32)

            fractions = []

            for b in range(bit_width):
                fractions.append(np.mean((ints >> b) & 1))

            axes[1, 2].bar(range(bit_width), fractions,
                           color='mediumseagreen', alpha=0.8, edgecolor='black')

            axes[1, 2].axhline(y=0.5, color='r', linestyle='--',
                               linewidth=1.5, label='0.5')

            set_title(axes[1, 2], 'bitpos', r['passed'])

            axes[1, 2].set_xlabel('разряд (bit position)', fontsize=8)
            axes[1, 2].set_ylabel('доля единиц (fraction of ones)', fontsize=8)
            axes[1, 2].legend(loc='upper right', fontsize=7)
            axes[1, 2].grid(True, alpha=0.3, axis='y')



    # ----------------------------------------------------------------
    # 9. Pair Distribution (2D Histogram)
    # ----------------------------------------------------------------
    r = results[8]


    if len(values) >= PAIR_GRID * PAIR_GRID * 5:

        vmin, vmax = np.min(values), np.max(values)

        if vmax > vmin:

            ints = ((values - vmin) / (vmax - vmin) * (PAIR_GRID - 1)).round().astype(np.int64)
            ints = np.clip(ints, 0, PAIR_GRID - 1)

            axes[1, 3].hist2d(ints[:-1], ints[1:],
                              bins=[np.arange(PAIR_GRID + 1), np.arange(PAIR_GRID + 1)],
                              cmap='viridis')

            set_title(axes[1, 3], 'pair', r['passed'])

            axes[1, 3].set_xlabel('x[i]', fontsize=8)
            axes[1, 3].set_ylabel('x[i+1]', fontsize=8)



    # ----------------------------------------------------------------
    # 10. Linear Complexity (Berlekamp-Massey)
    # ----------------------------------------------------------------
    r = results[9]


    if len(bits) >= 1000:

        n_use = min(len(bits), BM_MAX_N)
        seq   = bits[:n_use].astype(np.int8)

        # строим график нарастания линейной сложности
        L_values = []

        for k in range(32, n_use + 1, max(32, n_use // 100)):
            L_values.append(_berlekamp_massey(seq[:k]))

        axes[1, 4].plot(np.linspace(32, n_use, len(L_values)), L_values,
                        'b-', linewidth=2, label='L (эмпир./empir.)')

        axes[1, 4].plot([0, n_use], [0, n_use / 2.0],
                        'r--', linewidth=2, label='n/2 (идеал/ideal)')

        set_title(axes[1, 4], 'lincomp', r['passed'])

        axes[1, 4].set_xlabel('длина (length)', fontsize=8)
        axes[1, 4].set_ylabel('лин. сложность (linear complexity)', fontsize=8)
        axes[1, 4].legend(loc='upper left', fontsize=7)
        axes[1, 4].grid(True, alpha=0.3)



    # ----------------------------------------------------------------
    # Общая оценка в заголовке
    # ----------------------------------------------------------------
    passed = quality['passed']
    total  = quality['total']
    ratio  = quality['ratio']


    fig.suptitle(
        f"Статистический анализ ГПСЧ "
        f"(PRNG statistical analysis) — "
        f"{passed}/{total} ({ratio * 100:.1f}%) : {quality['grade']}",
        fontsize=14, fontweight='bold'
    )


    plt.show()




# ===============================================================================
#                      СОХРАНЕНИЕ ОТЧЁТА
# ===============================================================================
#                      SAVING REPORT
# ===============================================================================


def save_report(filepath, values, bits, results, quality):

    '''
    сохранение отчёта о тестировании в текстовый файл
    -------------------------------------------------------------------------------
    saving the testing report to a text file
    '''


    report_path = os.path.splitext(filepath)[0] + "_test_report.txt"


    with open(report_path, 'w', encoding='utf-8') as f:

        f.write("=" * 70 + "\n")

        f.write("\tОТЧЕТ О ТЕСТИРОВАНИИ ГЕНЕРАТОРА ПСЕВДОСЛУЧАЙНЫХ ЧИСЕЛ\n")

        f.write("\t(PRNG TESTING REPORT)\n")

        f.write("=" * 70 + "\n\n\n")



        # общая информация
        # -----------------------------------------------------------------------
        # general information
        #
        f.write(f"Дата и время (date and time):  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

        f.write(f"Исходный файл (source file):   {filepath}\n")

        f.write(f"Количество чисел (count):      {len(values)}\n")

        f.write(f"Количество битов (bits):       {len(bits)}\n")

        f.write(f"Уровень значимости (alpha):    {ALPHA}\n")

        f.write(f"Бинов Chi-Square (bins):       {CHI2_BINS}\n")

        f.write(f"Размер блока (block size):     {BLOCK_SIZE}\n")

        f.write(f"Сетка 2D (pair grid):          {PAIR_GRID}\n\n\n")



        # основная статистика
        # -----------------------------------------------------------------------
        # basic statistics
        #
        f.write("-" * 70 + "\n")

        f.write("\tОСНОВНАЯ СТАТИСТИКА (BASIC STATISTICS)\n")

        f.write("-" * 70 + "\n\n\n")

        f.write(f"\tМинимум (min):               {np.min(values):.6f}\n")

        f.write(f"\tМаксимум (max):              {np.max(values):.6f}\n")

        f.write(f"\tСреднее (mean):              {np.mean(values):.6f}\n")

        f.write(f"\tМедиана (median):            {np.median(values):.6f}\n")

        f.write(f"\tСтандартное отклонение (std):       {np.std(values):.6f}\n")

        f.write(f"\tАсимметрия (skewness):       {stats.skew(values):.6f}\n")

        f.write(f"\tЭксцесс (kurtosis):          {stats.kurtosis(values):.6f}\n\n\n")



        # результаты тестов
        # -----------------------------------------------------------------------
        # test results
        #
        f.write("-" * 70 + "\n")

        f.write("\tРЕЗУЛЬТАТЫ ТЕСТОВ (TEST RESULTS)\n")

        f.write("-" * 70 + "\n\n\n")



        for r in results:

            status = "ПРОЙДЕН (PASSED)" if r['passed'] else "НЕ ПРОЙДЕН (FAILED)"

            f.write(f"  {r['name']}\n")

            f.write(f"    Статус (status): {status}\n")

            f.write(f"    P-value:         {r['p_value']:.6f}\n\n\n")



        # итоговая оценка
        # -----------------------------------------------------------------------
        # final assessment
        #
        f.write("-" * 70 + "\n")

        f.write("\tИТОГОВАЯ ОЦЕНКА КАЧЕСТВА (FINAL QUALITY ASSESSMENT)\n")

        f.write("-" * 70 + "\n\n\n")

        f.write(f"  Пройдено тестов (passed):   {quality['passed']}/{quality['total']}\n")

        f.write(f"  Соотношение (ratio):        {quality['ratio'] * 100:.1f}%\n")

        f.write(f"  Категория (grade):          {quality['grade']}\n\n\n")

        f.write("  ВНИМАНИЕ! Это базовая оценка на малой выборке.\n")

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


def main():
    
    '''основная функция (main function)'''


    print("\n\n" + "=" * 80 + "\n")
    print("\tТЕСТ ГПСЧ (PRNG TEST)\n")
    print("=" * 80 + "\n\n")



    # разбор аргументов командной строки
    # ---------------------------------------------------------------------------
    # parsing command line arguments
    #
    args    = sys.argv[1:]
    convert = '--convert' in args


    args = [a for a in args if not a.startswith('--')]

    filepath = args[0] if args else input("Путь к файлу (file path): ").strip()


    if not os.path.exists(filepath):
        print(f"Файл не найден (file not found): {filepath}")
        sys.exit(1)



    # конвертация CSV -> NPY при необходимости
    # ---------------------------------------------------------------------------
    # converting CSV -> NPY if needed
    #
    if convert and os.path.splitext(filepath)[1].lower() == '.csv':
        filepath = convert_csv_to_npy(filepath)



    # загрузка данных
    # ---------------------------------------------------------------------------
    # data loading
    #
    values = load_data(filepath)

    if len(values) < MIN_VALUES_FOR_TESTS:
        print(f"Недостаточно данных (insufficient data): нужно ≥ {MIN_VALUES_FOR_TESTS}")
        sys.exit(1)



    # определение разрядности и преобразование в биты
    # ---------------------------------------------------------------------------
    # determining bit width and converting to bits
    #
    vmax = np.max(values)

    bit_width = 8 if vmax < 256 else 16 if vmax < 65536 else 32

    bits = values_to_bits(values, bit_width)

    print(f"\nБитов для тестов (bits for tests): {len(bits)}")



    # предупреждения о малом объёме
    # ---------------------------------------------------------------------------
    # warnings about small volume
    #
    if len(values) < 10000:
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


    tests = [
        ("1.  Frequency (Monobit) Test",                 lambda: test_frequency_monobit(bits)),
        ("2.  Frequency Test within a Block",            lambda: test_frequency_within_block(bits)),
        ("3.  Runs Test",                                lambda: test_runs(bits)),
        ("4.  Test for the Longest Run of Ones",         lambda: test_longest_run_of_ones(bits)),
        ("5.  Chi-Square Uniformity Test",               lambda: test_chi_square_uniformity(values)),
        ("6.  Kolmogorov-Smirnov Test",                  lambda: test_kolmogorov_smirnov(values)),
        ("7.  Autocorrelation Test (Ljung-Box)",         lambda: test_autocorrelation(values)),
        ("8.  Bit-Distribution per Position Test",       lambda: test_bit_distribution_per_position(values, bit_width)),
        ("9.  Pair Distribution (2D Histogram) Test",    lambda: test_pair_distribution(values)),
        ("10. Linear Complexity Test (Berlekamp-Massey)", lambda: test_linear_complexity(bits)),
    ]



    results = []

    for name, func in tests:

        t0 = time.perf_counter()

        passed, p_value = func()

        elapsed = time.perf_counter() - t0

        status = "OK  " if passed else "FAIL"

        print(f"{status}  {name:<48} p = {p_value:.6f}  ({elapsed:.3f} с)")

        results.append({
            'name':    name,
            'passed':  passed,
            'p_value': p_value
        })



    # оценка качества
    # ---------------------------------------------------------------------------
    # quality assessment
    #
    quality = evaluate_quality(results)

    print("\n\n\n" + "=" * 80 + "\n\n")

    print(f"ИТОГ (SUMMARY): {quality['passed']}/{quality['total']} "
          f"({quality['ratio'] * 100:.1f}%) : {quality['grade']}")



    # сохранение отчёта
    # ---------------------------------------------------------------------------
    # saving report
    #
    report_path = save_report(filepath, values, bits, results, quality)

    print(f"\nОтчет сохранен в файл (report saved to file): {report_path} \n\n")

    print("=" * 80 + "\n\n")



    # визуализация
    # ---------------------------------------------------------------------------
    # visualization
    #
    plot_results(values, bits, results, quality)






# ===============================================================================


if __name__ == "__main__":
    main()








