# 3. Calling a figure wrong takes two queries

False alarms make people stop reading the results. When a query contradicts a figure, the same blind question is asked
again. If the second query does not contradict it, the verdict is "could not be checked" and both readings are shown.

This turned two kinds of false alarm into questions for a person: "the slowest day" read as the day with the longest
trips, and "Ville-Marie has the most, with 224" read as departures instead of stations.

A value from a sample contradicts a figure only outside its margin of error, measured by running the query on ten slices
of the sample. When the margin is wide, it takes twice that.

A miss of 1% or less is "close", not "contradicted". BIXI's published counts are 0.5% to 0.8% above its open data as
used here, which leaves out trips without a valid end.
