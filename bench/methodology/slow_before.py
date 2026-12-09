import random
random.seed(42)
names = []
for i in range(700):
    n = f"customer_{i:04d}"
    if random.random() < 0.33:
        p = random.randrange(len(n))
        n = n[:p] + random.choice("abcdefghij") + n[p+1:]
    names.append(n)

def levenshtein(a, b):
    if len(a) < len(b): a, b = b, a
    prev = list(range(len(b)+1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j]+1, cur[j-1]+1, prev[j-1]+(ca != cb)))
        prev = cur
    return prev[-1]

pairs = []
for i in range(len(names)):
    for j in range(i+1, len(names)):
        d = levenshtein(names[i], names[j])
        if d <= 2:
            pairs.append((names[i], names[j], d))
print(f"pairs={len(pairs)}")
