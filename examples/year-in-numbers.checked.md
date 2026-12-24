# Fact check: year-in-numbers.md

7 contradicted · 0 close, but not equal · 2 could not be checked · 15 supported · 4 not claims

## Contradicted

- **3,251,715** should be **3,521,715** (Total number of trips in 2025 that started in the borough Ville-Marie (exact count from daily_borough).)
  > Ville-Marie followed with 3,251,715.
  - `SELECT SUM(trips) AS ville_marie_trips_2025 FROM daily_borough WHERE borough = 'Ville-Marie';`
- **twice** should be **1.32 times** (Ratio: total 2025 trips in Le Plateau-Mont-Royal divided by total 2025 trips in Ville-Marie (how many times as many).)
  > Le Plateau-Mont-Royal had twice as many trips as Ville-Marie.
  - `SELECT ( SUM(CASE WHEN borough = 'Le Plateau-Mont-Royal' THEN trips ELSE 0 END) * 1.0 ) / NULLIF(SUM(CASE WHEN borough = 'Ville-Marie' THEN trips ELSE 0 END), 0) AS ratio FROM daily_borough;`
- **224,281** should be **321,376** (Total number of trips in 2025 that started in the Verdun borough (sum of daily_borough.trips for Verdun).)
  > Verdun recorded 224,281 trips.
  - `SELECT COALESCE(SUM(trips),0) AS verdun_trips FROM daily_borough WHERE borough = 'Verdun';`
- **February 16** should be **2025-02-17** (The date of the quietest day in 2025 (the day with the fewest total trips across all boroughs).)
  > The quietest was February 16.
  - `SELECT day FROM daily_borough GROUP BY day ORDER BY SUM(trips) ASC LIMIT 1;`
- **991,360** should be **99,136** (Total number of trips that started in December 2025 (sum across all days and boroughs).)
  > Ridership in December fell to 991,360 trips.
  - Likely cause: too high by a factor of 10
  - `SELECT SUM(trips) AS december_trips FROM daily_borough WHERE day >= DATE '2025-12-01' AND day <= DATE '2025-12-31';`
- **631** should be **11 minutes ± 0.49 minutes**, from a sample (Median trip duration in 2025 across sampled trips, in minutes)
  > The median trip lasted 631 minutes.
  - A second query also contradicts it, but says 10.52 minutes ± 0.08 minutes
  - `SELECT ROUND(median(duration_s) / 60.0) AS median_minutes FROM trips;`
- **24.5** should be **15.3 minutes** (Average trip duration in minutes for summer (June–August 2025), weighted by trips using daily_borough exact data.)
  > Summer trips, from June to August, averaged 24.5 minutes.
  - `SELECT SUM(avg_duration_s * trips) / SUM(trips) / 60.0 FROM daily_borough WHERE day BETWEEN DATE '2025-06-01' AND DATE '2025-08-31';`

## Could not be checked

- **12**: The database only contains 2025 data (daily_borough, stations, trips are for 2025). There is no 2024 total trips value in the tables, so the percent change from 2024 cannot be computed.
  > That is up 12% from 2024.
- **62 million**: The provided tables contain trip counts, station departures and a trips sample, but no fare amounts, pricing rules, pass or membership data, or any monetary fields. Revenue cannot be computed from these tables alone.
  > BIXI earned $62 million in fares over the year.

## Supported

- **14.2 million**: the data says 14,193,509 (Total completed BIXI trips in 2025 (exact), summed across all start boroughs and days.)
- **39,000**: the data says 38,886 (Average number of BIXI trips per day in 2025 (total trips in daily_borough divided by number of distinct days))
- **4,643,362**: the data says 4,643,362 (Total trips starting in Le Plateau-Mont-Royal in 2025 (exact, from daily_borough))
- **32.7**: the data says 32.71% (Percent of all 2025 trips that started in Le Plateau-Mont-Royal (percentage 0–100).)
- **1.8 million**: the data says 1,800,294 (Total number of completed BIXI trips in 2025 that started in the borough Rosemont - La Petite-Patrie (exact count from daily_borough).)
- **three**: the data says 3 (Number of busiest start-boroughs whose combined 2025 trips (by start borough) make up at least 70% of all trips.)
- **70**: the data says 70.21% (Share of 2025 trips that started in the three named boroughs (Le Plateau-Mont-Royal, Ville-Marie, Rosemont - La Petite-Patrie).)
- **June 11**: the data says 2025-06-11 (Date of the single busiest day in 2025 by total trips (summing all boroughs).)
- **98,106**: the data says 98,106 (Number of trips on the single busiest day in 2025 (total across all boroughs))
- **2.3 million**: the data says 2,321,461 (Total number of BIXI trips that started in July 2025 (sum of daily trips in July))
- **5 p.m.**: the data says 17:00, from a sample (Hour of day (0–23) when the most sampled trips in 2025 started)
- **40,299**: the data says 40,299 (Average daily trips on weekdays in 2025 (mean of total trips per weekday))
- **35,341**: the data says 35,341 (Average number of trips per weekend day in 2025 (sum over all boroughs))
- **8.4**: the data says 8.43% ± 0.12%, from a sample (Percent of sampled 2025 trips with duration > 30 minutes (30 min = 1800 seconds).)
- **15.5**: the data says 15.4 minutes ± 0.33 minutes, from a sample (Average trip duration on weekend days (Saturday and Sunday), in minutes, computed from the trips sample.)

## Not claims

- **2025**: a year, read as the period the text is about
- **2025**: a year, read as the period the text is about
- **2024**: a year, read as the period the text is about
- **30**: says what another figure is about

## Sentences with no figure, not checked

- Riders were very happy with the service.
