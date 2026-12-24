# 5. Real articles are a different problem

Three published articles were marked by hand before the model saw them. Number words, "close" and showing the dateline
were added after reading them, so only the verdicts were unseen, not the kind of text.

| | False alarms | Right verdict |
|---|---|---|
| BIXI release, 30 figures | 15 of 90 | 72 of 90 |
| CBC story, 24 figures | 4 of 69 | 62 of 72 |
| Canadian Press story, 11 figures | 2 of 33 | 25 of 33 |

In the test reports nearly every figure can be checked. In these articles most cannot, and the model rarely says so when
a table looks related. It compared 1,080 stations open with 1,295 station names used over the year, 13 cities with 31
boroughs, crossings of a bicycle counter with BIXI departures nearby, and the "30" that ends a press release with all
trips of 2025. Two blind queries do not help, because both make the same stretch.

The next step is to ask, before calling a figure wrong, whether the query measures what the sentence is about, without
showing either value. These articles are now used up, so measuring that takes new ones.
