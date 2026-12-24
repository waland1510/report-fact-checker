# Eval results · gpt-5-mini

| Report | Round | Planted errors caught | Marked supported | False alarms | Correct |
|---|---|---|---|---|---|
| bixi-release | 1 | 0 of 0 | 0 | 5 of 30 | 22 of 30 |
| bixi-release | 2 | 0 of 0 | 0 | 4 of 30 | 26 of 30 |
| bixi-release | 3 | 0 of 0 | 0 | 6 of 30 | 24 of 30 |
| cbc-strike | 1 | 0 of 1 | 0 | 2 of 23 | 20 of 24 |
| cbc-strike | 2 | 0 of 1 | 0 | 1 of 23 | 22 of 24 |
| cbc-strike | 3 | 0 of 1 | 0 | 1 of 23 | 20 of 24 |
| cp-strike | 1 | 0 of 0 | 0 | 1 of 11 | 9 of 11 |
| cp-strike | 2 | 0 of 0 | 0 | 0 of 11 | 8 of 11 |
| cp-strike | 3 | 0 of 0 | 0 | 1 of 11 | 8 of 11 |

## bixi-release, round 1: wrong verdicts

- `bixi_12` 11,000: expected unverifiable, got context: says what another figure is about
  - `SELECT COALESCE(SUM(dist_km),0) AS km_total FROM ( SELECT 6371 * acos( least(1, greatest(-1, cos(radians(s1.lat)) * cos(radians(s2.lat)) * cos(radians(s2.lon) - radians(s1.lon)) + sin(radians(s1.lat)) * sin(radians(s2.lat)) )) ) AS dist_km FROM trips t JOIN stations s1 ON t.start_station = s1.station JOIN stations s2 ON t.end_station = s2.station WHERE lower(t.start_station) LIKE '%trailer%' OR lower(t.start_station) LIKE '%remorque%' ORDER BY t.started_at LIMIT 1000 ) AS sub;`
- `bixi_14` 10: expected unverifiable, got context: says what another figure is about
- `bixi_22` 1,000: expected unverifiable, got contradicted, database says 1,295
  - `SELECT COUNT(*) FROM stations WHERE departures_2025 > 0;`
- `bixi_23` three: expected context/unverifiable, got supported, database says 3
  - `SELECT (CASE WHEN EXISTS(SELECT 1 FROM stations WHERE departures_2025>0 AND lower(station) LIKE '%mcgill%' AND lower(station) LIKE '%commune%') THEN 1 ELSE 0 END) + (CASE WHEN EXISTS(SELECT 1 FROM stations WHERE departures_2025>0 AND ((lower(station) LIKE '%pierre%' AND lower(station) LIKE '%aird%') OR lower(station) LIKE '%pierre-de coubertin%')) THEN 1 ELSE 0 END) + (CASE WHEN EXISTS(SELECT 1 FROM stations WHERE departures_2025>0 AND (lower(station) LIKE '%marquette%' AND (lower(station) LIKE '%pere%' OR lower(station) LIKE '%père%'))) THEN 1 ELSE 0 END) AS new_carrefours;`
- `bixi_24` seven: expected unverifiable, got contradicted, database says 1.08 times ± 0.03 times
  - `SELECT ( (SELECT median(duration_s) FROM trips)::double / NULLIF((SELECT median(duration_s) FROM trips WHERE lower(end_station) LIKE '%mcgill%' OR lower(end_station) LIKE '%pierre%' OR lower(end_station) LIKE '%marquette%'), 0) ) AS ratio;`
- `bixi_26` 30: expected context/unverifiable, got contradicted, database says 14,193,509
  - `SELECT SUM(trips) AS total_trips_2025 FROM daily_borough;`
- `bixi_29` 1,080: expected unverifiable, got contradicted, database says 1,225
  - `SELECT count(DISTINCT lat, lon) AS stations_2025 FROM stations WHERE departures_2025 > 0;`
- `bixi_30` 13: expected supported/unverifiable, got contradicted, database says 31
  - `SELECT COUNT(DISTINCT borough) FROM stations WHERE departures_2025 > 0;`

## bixi-release, round 2: wrong verdicts

- `bixi_16` 21: expected unverifiable, got contradicted, database says 0%
  - `SELECT 100.0 * AVG(CASE WHEN start_station IS NULL OR start_station NOT IN (SELECT station FROM stations) THEN 1.0 ELSE 0.0 END) AS pct_personal FROM trips;`
- `bixi_22` 1,000: expected unverifiable, got contradicted, database says 1,295
  - `SELECT COUNT(*) FROM stations;`
- `bixi_29` 1,080: expected unverifiable, got contradicted, database says 1,295
  - `SELECT count(*) FROM stations;`
- `bixi_30` 13: expected supported/unverifiable, got contradicted, database says 31
  - `SELECT COUNT(DISTINCT borough) FROM stations WHERE borough IS NOT NULL AND borough <> '';`

## bixi-release, round 3: wrong verdicts

- `bixi_11` 50: expected unverifiable, got contradicted, database says 0
  - `SELECT count(*) FROM stations WHERE lower(station) LIKE '%trailer%' OR lower(station) LIKE '%remorque%';`
- `bixi_19` 13: expected supported/unverifiable, got contradicted, database says 31
  - `SELECT COUNT(DISTINCT borough) FROM stations;`
- `bixi_22` 1,000: expected unverifiable, got contradicted, database says 1,295
  - `SELECT COUNT(*) FROM stations;`
- `bixi_26` 30: expected context/unverifiable, got contradicted, database says 13,788,285
  - `SELECT SUM(trips) AS total_trips_2025_to_date FROM daily_borough WHERE day <= DATE '2025-11-10';`
- `bixi_29` 1,080: expected unverifiable, got contradicted, database says 1,295
  - `SELECT COUNT(*) AS stations_2025 FROM stations WHERE departures_2025 > 0;`
- `bixi_30` 13: expected supported/unverifiable, got contradicted, database says 31
  - `SELECT COUNT(DISTINCT borough) AS cities FROM stations;`

## cbc-strike, round 1: wrong verdicts

- `cbc_9` 10,642: expected unverifiable, got context: says what another figure is about
- `cbc_14` 10,135: expected unverifiable, got contradicted, database says 10,893
  - `SELECT SUM(departures_2025) FROM stations WHERE lower(station) LIKE '%de la commune%' AND lower(station) LIKE '%king%';`
- `cbc_15` 98,500: expected contradicted, got unverifiable: two readings disagree: 84,483 (Citywide total completed trips on the single Tuesday in 2025 with the most trips (sum across all boroughs).), and 98,106 (Total citywide Bixi departures on the single busiest day in 2025 (the new daily trip record).)
  - `SELECT MAX(total) AS max_tuesday_trips FROM ( SELECT SUM(trips) AS total FROM daily_borough WHERE strftime('%w', day) = '2' -- Tuesday (0=Sunday) GROUP BY day ) t;`
- `cbc_17` 10,000: expected context/unverifiable, got contradicted, database says 40 ± 1.4
  - `SELECT MAX(day_count) AS peak_sample_trips FROM ( SELECT DATE(started_at) AS day, COUNT(*) AS day_count FROM trips WHERE started_at >= DATE('2025-06-01') AND started_at < DATE('2025-09-01') AND start_station ILIKE '%denis%' GROUP BY day ) t;`

## cbc-strike, round 2: wrong verdicts

- `cbc_14` 10,135: expected unverifiable, got contradicted, database says 10,893
  - `SELECT COALESCE(SUM(departures_2025), 0) AS crossings FROM stations WHERE station ILIKE '%De la Commune%' AND station ILIKE '%King%';`
- `cbc_15` 98,500: expected contradicted, got close, database says 98,106
  - `SELECT SUM(trips) AS new_daily_record FROM daily_borough GROUP BY day ORDER BY new_daily_record DESC LIMIT 1;`

## cbc-strike, round 3: wrong verdicts

- `cbc_9` 10,642: expected unverifiable, got context: says what another figure is about
- `cbc_15` 98,500: expected contradicted, got close, database says 98,106
  - `SELECT SUM(trips) AS rides FROM daily_borough GROUP BY day ORDER BY rides DESC LIMIT 1;`
- `cbc_17` 10,000: expected context/unverifiable, got contradicted, database says 98,106
  - `SELECT MAX(daily_total) AS peak_summer_day_trips FROM ( SELECT day, SUM(trips) AS daily_total FROM daily_borough WHERE day BETWEEN DATE '2025-06-01' AND DATE '2025-08-31' GROUP BY day ) t;`
- `cbc_19` 6 p.m.: expected context/unverifiable, got supported, database says 18:00
  - `SELECT ((EXTRACT(hour FROM MIN(started_at))::int + 1) % 24) AS hour_of_day FROM trips WHERE EXTRACT(hour FROM started_at) = 17;`

## cp-strike, round 1: wrong verdicts

- `cp_7` June 9: expected context/unverifiable, got supported, database says 2025-06-09
  - `SELECT DISTINCT day FROM daily_borough WHERE day <= DATE '2025-06-17' ORDER BY day DESC LIMIT 1 OFFSET 8;`
- `cp_9` 10,000: expected supported/unverifiable, got contradicted, database says 7,181 ± 52.11
  - `WITH sample_per_day AS ( SELECT date(started_at) AS day, SUM(CASE WHEN extract(hour FROM started_at) IN (7,8,16,17) THEN 1 ELSE 0 END) AS rush_sample, COUNT(*) AS total_sample FROM trips WHERE date(started_at) BETWEEN DATE '2025-06-09' AND DATE '2025-06-17' GROUP BY day ), exact_per_day AS ( SELECT day, SUM(trips) AS total_trips FROM daily_borough WHERE day BETWEEN DATE '2025-06-09' AND DATE '2025-06-17' GROUP BY day ), est AS ( SELECT s.day, (s.rush_sample::DOUBLE / s.total_sample) AS rush_frac, e.total_trips, (s.rush_sample::DOUBLE / s.total_sample) * e.total_trips / 4.0 AS trips_per_hour FROM sample_per_day s JOIN exact_per_day e USING (day) WHERE s.total_sample > 0 ) SELECT CAST(ROUND(MAX(trips_per_hour)) AS INTEGER) AS trips_per_hour FROM est;`

## cp-strike, round 2: wrong verdicts

- `cp_1` 80,000: expected context, got supported, database says 80,447
  - `SELECT ( (SELECT trips FROM ( SELECT day, SUM(trips) AS trips FROM daily_borough WHERE day BETWEEN DATE '2025-06-09' AND DATE '2025-06-17' GROUP BY day ORDER BY trips DESC LIMIT 1 OFFSET 6 ) ) - 1) AS value;`
- `cp_7` June 9: expected context/unverifiable, got supported, database says 2025-06-09
  - `SELECT MIN(day) FROM daily_borough WHERE day BETWEEN DATE '2025-06-17' - 8 AND DATE '2025-06-17';`
- `cp_9` 10,000: expected supported/unverifiable, got context: says what another figure is about
  - `WITH day_totals AS ( SELECT day, SUM(trips) AS day_trips FROM daily_borough GROUP BY day ), max_total AS ( SELECT MAX(day_trips) AS max_trips FROM day_totals ), busiest_days AS ( SELECT day FROM day_totals WHERE day_trips = (SELECT max_trips FROM max_total) ), sample_counts AS ( SELECT SUM(CASE WHEN date(started_at) IN (SELECT day FROM busiest_days) THEN 1 ELSE 0 END) AS sample_total, SUM(CASE WHEN date(started_at) IN (SELECT day FROM busiest_days) AND EXTRACT(hour FROM started_at) IN (7,8,16,17) THEN 1 ELSE 0 END) AS sample_rush FROM trips ) SELECT CASE WHEN sample_counts.sample_total = 0 THEN 0.0 ELSE ((SELECT max_trips FROM max_total) * sample_counts.sample_rush::DOUBLE / sample_counts.sample_total) / 4.0 END AS trips_per_hour FROM sample_counts;`

## cp-strike, round 3: wrong verdicts

- `cp_1` 80,000: expected context, got supported, database says 80,448
  - `SELECT SUM(trips) AS trips FROM daily_borough WHERE day BETWEEN DATE '2025-06-09' AND DATE '2025-06-17' GROUP BY day ORDER BY SUM(trips) DESC LIMIT 1 OFFSET 6;`
- `cp_6` 2,400: expected unverifiable, got context: says what another figure is about
- `cp_10` three: expected supported/unverifiable, got contradicted, database says 3.57 ± 0.06
  - `WITH totals AS ( SELECT SUM(departures_2025) AS total_departures FROM stations ), hourly AS ( SELECT DATE(started_at) AS day, EXTRACT(hour FROM started_at) AS hour, COUNT(*) AS sample_count FROM trips WHERE DATE(started_at) BETWEEN DATE '2025-06-09' AND DATE '2025-06-17' GROUP BY day, hour ), maxhour AS ( SELECT MAX(sample_count) AS max_sample_count FROM hourly ) SELECT (max_sample_count * (totals.total_departures::DOUBLE / (SELECT COUNT(*) FROM trips)) / 3600.0) AS bicycles_per_second FROM maxhour, totals;`

