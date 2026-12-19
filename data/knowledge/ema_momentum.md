# EMA 20/50 momentum (AlgoNinja project note)
The exponential moving average weights recent closes more heavily than older ones.
This long-only strategy detects a fresh bullish crossover when the previous EMA20
is at or below EMA50 and the latest EMA20 is above EMA50. A bearish crossover
produces EXIT, not a short order. Without a fresh cross the signal is HOLD (no new
entry). Only completed daily candles are used. Moving averages lag and can
whipsaw in sideways markets. This is a rule, not evidence of profitability.
