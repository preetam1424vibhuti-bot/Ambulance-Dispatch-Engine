import csv, collections, os
path = os.path.join('test_outputs', 'trip_history.csv')
counts = collections.Counter()
with open(path, newline='') as f:
    reader = csv.DictReader(f)
    for row in reader:
        counts[row['call_id']] += 1
print('Total distinct calls with rows:', len(counts))
print('Total data rows:', sum(counts.values()))
# distribution of row count per call
dist = collections.Counter(counts.values())
print('Distribution (rows per call -> number of calls):')
for rows_per_call, num_calls in sorted(dist.items()):
    print(f'  {rows_per_call}: {num_calls}')
# show a few sample calls with max rows
max_rows = max(counts.values())
print('Calls with max rows (', max_rows, '):')
for cid, cnt in counts.items():
    if cnt == max_rows:
        print(' ', cid)
