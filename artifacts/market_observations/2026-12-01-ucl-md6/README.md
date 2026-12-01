# Matchday 6 early market benchmark

The frozen 18-fixture forecast now has regulation-time 1X2 quotes for
18/18 fixtures from Kalshi and 9/18 from Polymarket. Polymarket has both
Over/Under 2.5 order books for 9/18. No Kalshi totals were captured; the
December 9 Polymarket catalog request was reset and no quote was filled in.
The packet retains the quote timestamps, spreads and ask depth, and the
hash of the frozen forecast.

In the nine paired totals, the model and the no-vig Polymarket consensus
both favored Over in all nine. The model averaged 67.0% for Over, compared
with the market's 70.6%. The direction is shared, and the model is actually
less bullish on the priced sample. Neither this agreement nor the difference
in probability establishes an executable edge or validated performance.

After settlement, score the model, the prior-only 62/90 Over base rate and
Polymarket on the same nine fixtures. Also score the model versus the
prior-only rate on all 18, and compare 1X2 with Kalshi on all 18. Report
Brier, log loss and hit rate. This is early market data, not closing
data, paper accounting or a real-capital signal.
