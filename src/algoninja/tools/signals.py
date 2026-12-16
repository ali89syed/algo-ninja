import pandas as pd


def crossover(fast: pd.Series, slow: pd.Series) -> bool:
    """Detect a bullish crossover on the latest candle."""

    # 1. Check if both Series contain at least two values.
    #    If not, return False.
    if len(fast) < 2 or len(slow) < 2:
        return False

    # 2. Get the previous fast and slow values.
    #    Hint: .iloc[-2]
    prev_fast = fast.iloc[-2]
    prev_slow = slow.iloc[-2]

    # 3. Get the current fast and slow values.
    #    Hint: .iloc[-1]
    current_fast = fast.iloc[-1]
    current_slow = slow.iloc[-1]

    # 4. Check if the previous fast was <= previous slow
    #    AND current fast is > current slow.
    if prev_fast <= prev_slow and current_fast > current_slow:
        return True
    else:
        return False

def crossunder(fast: pd.Series, slow: pd.Series) -> bool:
    """Detect a bearish crossover on the latest candle."""

    # 1. Check if both Series contain at least two values.
    if len(fast) < 2 or len(slow) < 2:
        return False

    # 2. Retrieve previous and current values.
    prev_fast = fast.iloc[-2]
    prev_slow = slow.iloc[-2]
    current_fast = fast.iloc[-1]
    current_slow = slow.iloc[-1]

    # 3. Check if the previous fast was >= previous slow
    #    AND current fast is < current slow.
    # 4. Return the result as a Python bool.
    if prev_fast >= prev_slow and current_fast < current_slow:
        return True
    else:
        return False

  

def detect_trend(fast: pd.Series, slow: pd.Series) -> str:
    """Classify the current trend using moving averages."""

    # 1. Check if either Series is empty.
    #    If so, return "unknown".
    if len(fast) == 0 or len(slow) == 0:
        return "unknown"

    # 2. Retrieve the latest fast and slow values.
    latest_fast = fast.iloc[-1]
    latest_slow = slow.iloc[-1]

    # 3. If either value is NaN, return "unknown".
    #    Hint: pd.isna()
    if pd.isna(latest_fast) or pd.isna(latest_slow):
        return "unknown"

    # 4. If fast > slow, return "bullish".
    if latest_fast > latest_slow:
        return "bullish"

    # 5. If fast < slow, return "bearish".
    if latest_fast < latest_slow:
        return "bearish"

    # 6. Otherwise, return "neutral".
    return "neutral"


if __name__ == "__main__":

    print("========== CROSSOVER TEST ==========")

    fast = pd.Series([98, 102])
    slow = pd.Series([100, 101])

    print("Previous fast:", fast.iloc[-2])
    print("Previous slow:", slow.iloc[-2])
    print("Current fast:", fast.iloc[-1])
    print("Current slow:", slow.iloc[-1])

    print("Crossover:", crossover(fast, slow))

    assert crossover(fast, slow) is True
    assert crossover(slow, fast) is False

    print("PASS: Crossover")
    print("=" * 60)

    print("========== CROSSUNDER TEST ==========")

    fast = pd.Series([105, 98])
    slow = pd.Series([100, 101])

    print("Crossunder:", crossunder(fast, slow))

    assert crossunder(fast, slow) is True
    assert crossunder(slow, fast) is False

    print("PASS: Crossunder")
    print("=" * 60)

    print("========== TREND TEST ==========")

    fast = pd.Series([98, 102])
    slow = pd.Series([100, 101])

    print("Bullish:", detect_trend(fast, slow))
    print("Bearish:", detect_trend(slow, fast))
    print("Neutral:", detect_trend(fast, fast))

    assert detect_trend(fast, slow) == "bullish"
    assert detect_trend(slow, fast) == "bearish"
    assert detect_trend(fast, fast) == "neutral"

    print("PASS: Trend detection")
    print("=" * 60)

    print("========== EDGE CASE TEST ==========")

    empty = pd.Series([], dtype=float)
    single = pd.Series([100])
    missing = pd.Series([100, float("nan")])

    assert crossover(empty, slow) is False
    assert crossunder(single, slow) is False
    assert crossover(missing, slow) is False
    assert crossunder(missing, slow) is False
    assert detect_trend(empty, slow) == "unknown"
    assert detect_trend(missing, slow) == "unknown"

    print("PASS: Edge cases")

    print("\nALL SIGNAL TESTS PASSED")