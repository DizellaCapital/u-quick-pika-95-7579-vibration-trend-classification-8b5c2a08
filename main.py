import bisect, json, math, os, statistics as st


def med(a):
    return st.median(a)


def classify(t, y):
    n = len(y)
    z = [math.log10(v) for v in y]
    act = list(range(n))
    zs = sorted(z)
    for i in range(n - 1):
        g = zs[i + 1] - zs[i]
        if g < 0.15:
            continue
        if med([v for v in z if v <= zs[i]]) >= math.log10(0.2):
            continue
        if g >= 0.5:
            act = [k for k in range(n) if z[k] > zs[i]]
            break
        lt = sorted(t[k] for k in range(n) if z[k] <= zs[i])
        ht = sorted(t[k] for k in range(n) if z[k] > zs[i])
        cnt = 0
        first = None
        last = None
        for v in lt:
            j = bisect.bisect_left(ht, v)
            hit = (j < len(ht) and ht[j] - v < 1.5) or (j > 0 and v - ht[j - 1] < 1.5)
            if hit:
                cnt += 1
                if first is None:
                    first = v
                last = v
        if cnt >= 3 and last - first > 14:
            act = [k for k in range(n) if z[k] > zs[i]]
            break
    ta = [t[k] for k in act]
    za = [z[k] for k in act]
    m = len(ta)
    if m < 15 or ta[-1] - ta[0] < 14:
        return "insufficient_data", None
    w = max(3, min(9, m // 3))
    if w % 2 == 0:
        w += 1
    h = w // 2
    L = [med(za[max(0, i - h):i + h + 1]) for i in range(m)]
    q = max(3, m // 4)
    B0 = med(L[:q])
    total = max(L) - B0
    if total < 0.05:
        return "no_change", None
    noise = med([abs(v - B0) for v in L[:q]]) or 0.02
    thr = B0 + max(0.04, 0.06 * total, min(3 * noise, 0.25 * total))
    dep = -1
    for i in range(m):
        nxt = za[i + 1:i + 11]
        conf = nxt and (med(nxt) > thr or sum(1 for v in nxt[:5] if v > thr) >= 3)
        if L[i] > thr and conf:
            dep = i
            break
    if dep < 0:
        return "no_change", None
    onset = (ta[dep - 1] + ta[dep]) / 2 if dep > 0 else ta[0]
    tail_n = m - dep
    post = L[dep:]
    tail = L[max(dep, m - max(3, m // 7)):]
    E = med(tail)
    pre = med(L[max(0, dep - 10):dep]) if dep > 0 else B0
    if tail_n < 7 or ta[-1] - ta[dep] < 14:
        if 2 <= tail_n <= 5 and ta[-1] - onset < 7 and za[-1] >= za[dep] - 0.1:
            return "insufficient_data", None
        if E <= pre + 0.05:
            return "no_change", None
        return "insufficient_data", None
    if E <= pre + 0.18 and max(post) - E >= 0.10:
        hi = [k for k in range(dep, m) if za[k] > E + 0.10]
        if len(hi) >= 5 and ta[hi[-1]] - ta[hi[0]] >= 2:
            return "spike_recovery", onset
    cut = dep + int(0.2 * tail_n)
    seg = L[cut:]
    if med(seg) <= pre + 0.06:
        return "no_change", None
    segt = ta[cut:]
    if len(seg) >= 4 and segt[-1] > segt[0]:
        sx = sum(segt)
        sy = sum(seg)
        sxx = sum(v * v for v in segt)
        sxy = sum(a * b for a, b in zip(segt, seg))
        nn = len(seg)
        dn = nn * sxx - sx * sx
        sl = (nn * sxy - sx * sy) / dn if dn else 0.0
        rise = sl * (segt[-1] - segt[0])
    else:
        rise = 0.0
    if rise >= 0.10:
        return "sustained_rise", onset
    return "step_stable", onset


def main():
    inp = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    outp = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    fn = None
    for f in sorted(os.listdir(inp)):
        if f.endswith(".in"):
            fn = f
            break
    d = json.load(open(os.path.join(inp, fn)))
    label, onset = classify(d["timestamps"], d["values"])
    with open(os.path.join(outp, fn[:-3] + ".out"), "w") as f:
        f.write(json.dumps({"label": label, "onset_time": onset}))


main()
