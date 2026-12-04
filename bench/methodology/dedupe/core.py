def levenshtein(a, b):
    if len(a) < len(b): a, b = b, a
    prev = list(range(len(b)+1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j]+1, cur[j-1]+1, prev[j-1]+(ca != cb)))
        prev = cur
    return prev[-1]

def find_pairs(names, max_dist=2):
    out = []
    for i in range(len(names)):
        a = names[i]
        for j in range(i+1, len(names)):
            d = levenshtein(a, names[j])
            if d <= max_dist:
                out.append((a, names[j], d))
    return out

def make_names(n=700, seed=42):
    import random
    r = random.Random(seed)
    names = []
    for i in range(n):
        s = f"customer_{i:04d}"
        if r.random() < 0.33:
            p = r.randrange(len(s))
            s = s[:p] + r.choice("abcdefghij") + s[p+1:]
        names.append(s)
    return names
