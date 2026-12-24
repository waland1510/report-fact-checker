# Fact check: year-in-numbers.md

7 contradicted · 2 could not be checked · 14 supported · 4 not claims

## Contradicted

- **3,251,715** should be **3,521,715** (Total number of trips in 2025 that started in the borough Ville-Marie)
  > Ville-Marie followed with 3,251,715.
  - `SELECT SUM(trips) AS ville_marie_trips FROM daily_borough WHERE borough = 'Ville-Marie';`
- **twice** should be **1.32 times** (Ratio: how many times as many trips Le Plateau-Mont-Royal had compared to Ville-Marie in 2025 (Plateau / Ville-Marie).)
  > Le Plateau-Mont-Royal had twice as many trips as Ville-Marie.
  - `SELECT (SELECT SUM(trips) FROM daily_borough WHERE borough = 'Le Plateau-Mont-Royal')::DOUBLE / NULLIF((SELECT SUM(trips) FROM daily_borough WHERE borough = 'Ville-Marie')::DOUBLE, 0) AS ratio;`
- **224,281** should be **321,376** (Total number of trips in 2025 that started in the borough Verdun)
  > Verdun recorded 224,281 trips.
  - `SELECT SUM(trips) AS verdun_trips_2025 FROM daily_borough WHERE borough = 'Verdun';`
- **February 16** should be **2025-02-17** (Date of the quietest day in 2025 (the day with the fewest total trips across all boroughs).)
  > The quietest was February 16.
  - `SELECT day FROM ( SELECT day, SUM(trips) AS total_trips FROM daily_borough GROUP BY day ) t ORDER BY total_trips ASC, day ASC LIMIT 1;`
- **991,360** should be **99,136** (Total number of completed BIXI trips that started in December 2025 (sum across all boroughs and days).)
  > Ridership in December fell to 991,360 trips.
  - Likely cause: too high by a factor of 10
  - `SELECT SUM(trips) AS december_trips FROM daily_borough WHERE day BETWEEN DATE '2025-12-01' AND DATE '2025-12-31';`
- **631** should be **10.5 minutes ± 0.08 minutes**, from a sample (Median trip duration in minutes (median of trips.duration_s from the sample, converted to minutes))
  > The median trip lasted 631 minutes.
  - A second query also contradicts it, but says 10.52 minutes ± 0.08 minutes
  - `SELECT ROUND(median(duration_s) / 60.0, 1) AS median_minutes FROM trips;`
- **24.5** should be **15.3 minutes** (Average duration (mean) in minutes of all trips that started in June–August 2025 (summer trips).)
  > Summer trips, from June to August, averaged 24.5 minutes.
  - `SELECT (SUM(avg_duration_s * trips)::DOUBLE / SUM(trips)) / 60.0 FROM daily_borough WHERE EXTRACT(MONTH FROM day) BETWEEN 6 AND 8;`

## Could not be checked

- **12**: The database only contains exact counts for 2025 (daily_borough, stations.departures_2025) and a 2025 trip sample (trips). There are no 2024 totals or counts in any table, so the percentage change from 2024 to 2025 cannot be computed from these tables.
  > That is up 12% from 2024.
- **62 million**: None of the provided tables contain monetary amounts, fares, payment or revenue information. The tables give trip counts, durations, station departures and a sampled trips dataset, but there is no fare per trip, subscription revenue, or payments table from which to compute yearly earnings. To answer this would require pricing and payment data (fares per trip or aggregated revenue), which are not present.
  > BIXI earned $62 million in fares over the year.

## Supported

- **14.2 million**: the data says 14,193,509 (Total completed BIXI trips in 2025 (sum of daily_borough.trips))
- **39,000**: the data says 38,886 (Average BIXI trips per day in 2025 (total 2025 trips divided by number of distinct days in daily_borough))
- **4,643,362**: the data says 4,643,362 (Total number of trips starting in Le Plateau-Mont-Royal in 2025)
- **32.7**: the data says 32.71% (Percentage of all 2025 trips that started in Le Plateau-Mont-Royal)
- **1.8 million**: the data says 1,800,294 (Total number of trips that started in Rosemont - La Petite-Patrie during 2025)
- **70**: the data says 70.21% (Share of all 2025 trips that started in Le Plateau-Mont-Royal, Ville-Marie, or Rosemont - La Petite-Patrie)
- **June 11**: the data says 2025-06-11 (Date of the single busiest day in 2025 (the day with the largest total trips across all boroughs).)
- **98,106**: the data says 98,106 (Total number of trips on the single busiest day in 2025 (sum across all boroughs).)
- **2.3 million**: the data says 2,321,461 (Total number of trips in July 2025 (sum over all days and boroughs))
- **5 p.m.**: the data says 17:00, from a sample (Hour of day (0–23) when the most sampled trips started)
- **40,299**: the data says 40,299 (Average number of trips per weekday (Mon–Fri) in 2025, computed from daily_borough totals.)
- **35,341**: the data says 35,341 (Average trips per weekend day in 2025 (average daily trips on Saturdays and Sundays).)
- **8.4**: the data says 8.43% ± 0.12%, from a sample (Percentage of sampled trips in 2025 that lasted more than 30 minutes)
- **15.5**: the data says 15.5 minutes (Average duration of trips that started on weekends (Saturday and Sunday) in 2025, weighted by trips, in minutes.)

## Not claims

- **2025**: a year, read as the period the text is about
- **2025**: a year, read as the period the text is about
- **2024**: a year, read as the period the text is about
- **30**: says what another figure is about

## Sentences with no figure, not checked

- Riders were very happy with the service.
