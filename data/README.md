# Data

`bixi/` holds three files derived from the BIXI Montréal open data, 2025 yearly export
(https://bixi.com/en/open-data/): exact trips per day and borough, one row per station, and a random sample of 200,000
of the 14,193,509 completed trips. Days and times are Montréal local time.

`bixi/catalog.json` is all the model is told about them. `sample` gives a table's values a margin of error, and
`pre_averaged` lists columns that must not be averaged again.
