import csv, io, json, random, sys, zipfile
from collections import defaultdict, Counter

with zipfile.ZipFile(sys.argv[1]) as z:
    rows = list(csv.DictReader(io.TextIOWrapper(z.open('models/full34/crossfit_predictions.csv'), encoding='utf-8-sig', newline='')))
    results = json.loads(z.read('provenance/reference_run/results.json'))['full34']['crossfit']

groups = defaultdict(list)
for row in rows:
    groups[row['student']].append(row)
fold_counts = Counter(len({r['outer_fold'] for r in group}) for group in groups.values())
print('requests:',len(rows),'students:',len(groups),'students_in_one_fold:',fold_counts.get(1,0),'duplicate_request_ids:',len(rows)-len({r['request_id'] for r in rows}))
for model in ('majority','tree','forest','boosting'):
    matches = sum(r['decision'] == r[model] for r in rows)
    reported = results[model]['accuracy']
    print(model, 'matches:',matches,'recomputed_accuracy:',round(100*matches/len(rows),5),'reported_matches:',abs(100*matches/len(rows)-reported)<1e-9)

rng = random.Random(20261128)
students = list(groups.values())
for model in ('forest','boosting'):
    gains = [sum((r[model]==r['decision'])-(r['tree']==r['decision']) for r in group) for group in students]
    sizes = [len(group) for group in students]
    point = 100*sum(gains)/sum(sizes)
    samples = []
    for _ in range(10000):
        indexes = rng.choices(range(len(students)), k=len(students))
        samples.append(100*sum(gains[i] for i in indexes)/sum(sizes[i] for i in indexes))
    samples.sort()
    print('paired_difference:',model,'minus_tree_pp:',round(point,2),'student_bootstrap_95_pct:',round(samples[249],2),round(samples[9749],2),'seed: 20261128; draws: 10000; models_not_refit')

