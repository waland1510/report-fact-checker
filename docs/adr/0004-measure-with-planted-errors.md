# 4. Measure with planted errors

Each eval report marks every figure with its right verdict, and a test confirms each mark against the data. Three
numbers matter, in this order: planted errors marked supported, planted errors caught, and false alarms. A false alarm
is anything else marked contradicted, including limits.

A report used to fix the checker no longer measures it. `stations` was unseen for the first version, which caught 11 of
12 errors, marked one supported and raised 8 false alarms in 66. Its failures led to ADRs 1 to 3, so `verdun-memo` was
written before those changes ran, and the model first saw it once they were finished. The next change needs a new report.
