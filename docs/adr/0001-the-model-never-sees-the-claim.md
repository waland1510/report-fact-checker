# 1. The model never sees the claim

A model that is told "the report says 224,281" can find a query that returns 224,281. So the figure being checked is
hidden, the model writes the query, and code compares.

The other findings in the passage are hidden too. At first they were visible, and the model worked backwards from them:
in "17 stations had more than 50,000 departures" it used the 17 to compute the 50,000. Telling it not to had no effect;
hiding the 17 did.

If a query is unusable, the model is told why, but never that its value did not match.
