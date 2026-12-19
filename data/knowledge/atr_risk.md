# ATR and risk sizing (AlgoNinja project note)
Average true range (ATR) includes gaps between sessions and measures volatility.
The EMA strategy uses a stop two ATR units below the proposed entry and a
take-profit two times the planned risk above entry. The initial position size
is the floor of the risk budget divided by the entry-to-stop distance.
The application caps planned risk at 1% of equity and position value at 10%
of equity, and reduces shares to fit cash and buying power. Stop orders can
slip, and losses can exceed planned risk. A 3% decline from prior-session
account equity stops new submissions. All trades are educational paper orders.
