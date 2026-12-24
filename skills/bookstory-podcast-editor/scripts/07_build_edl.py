r"""
07_build_edl.py  (moi, rut tu Tap 2) - dung edl_clean.json TU DONG theo "ai dang noi"
Dau vao (trong _render_tmp):  episode_config.json, sync_report.json, talk_map.npz (01b),
                              edit_plan.json (mau: examples/edit_plan_template.json),
                              highlights.json (tuy chon), shake_<cam>.json (10, tuy chon)
Quy tac (deu la loi khach da bat o Tap 2):
  * May quay dung nguoi DANG NOI (talk_map, tre 1.6 s de khong giat vi cau dem "u", "vang").
  * Dau chuong trinh: chi Host cho toi khi Khach noi cau dau tien (khong chen khach ngoi nhin khi chua gioi thieu).
  * Canh nguoi nghe = hinh THAT dung thoi diem (2.0-2.4 s), nguoi nghe phai IM trong luc do.
    KHONG dung kho canh tu thoi diem khac (gay "giong ma"). Canh bi loai khi duyet (rx.reject_ids) -> tro ve nguoi noi.
  * Canh chen 2 nguoi (goc may thu 3, chi lay HINH): dung nguoi - Host noi thi chen doan 2 nguoi ma Host dang noi,
    nguoi kia im; va chi dat vao cho chi 1 nguoi dang noi.
  * Doan may Khach rung (10_scan_camera_shake) -> canh 2 nguoi khop nguoi noi, hoac may Host.
  * Cau noi bat / chu duoi ten luon nam tren may cua chinh nguoi noi; khong canh nguoi nghe/chia doi de len.
  * Vi tri canh nguoi nghe KHONG phu thuoc cau noi bat -> so thu tu rx_id on dinh giua cac lan chay (duyet 1 lan).
  (Tu 12/2026)
  * Khong giu mot goc qua 15-20 s (cut_rules.max_hold): chen canh nguoi nghe that -> chia doi -> goc rong.
    Canh chen them de giu nhip co rx_id = 100000 + giay*10 (theo vi tri, on dinh; loai bang rx.reject_ids nhu thuong).
  * J-cut / L-cut khi doi nguoi noi (cut_rules.jl): J = tieng nguoi moi vao truoc, hinh doi sau 0.28-0.52 s;
    L = hinh nguoi moi vao truoc 0.20-0.40 s (chi khi nguoi do dang im).
  * Hai nguoi noi qua lai nhanh (>= 3 lan doi trong 8 s) -> goc rong (may rong quay CUNG luc neu co, cfg.wide) hoac chia doi.
  * Ca hai cung noi (chong tieng >= 0.8 s trong 2 s) -> chia doi khung hinh.
  * Canh may chinh dai >= 10 s duoc gan zoom dan vao 5-10 % (06 render bang zoompan muot, tam o mat).
Ket qua: edl_clean.json (+ edl_report.txt). Moi moc thoi gian = giay tren file MASTER, bam luoi 0.04 s.

  python 07_build_edl.py --config <cfg>
"""
import os, json, argparse
import numpy as np

ap = argparse.ArgumentParser(); ap.add_argument("--config", required=True); ap.add_argument("--plan", default=None)
ap.add_argument("--out", default=None, help="(3 video) ten file EDL ra, mac dinh edl_clean.json")
A = ap.parse_args()
cfg = json.load(open(A.config, encoding="utf-8"))
TMP = os.path.join(cfg["episode_dir"], "_render_tmp")
P = json.load(open(A.plan or os.path.join(TMP, "edit_plan.json"), encoding="utf-8"))
sync = json.load(open(os.path.join(TMP, "sync_report.json"), encoding="utf-8"))
tm = np.load(os.path.join(TMP, "talk_map.npz")); TH, TG = tm["host"].astype(bool), tm["guest"].astype(bool)
FPS = 25; N = len(TH)
F = lambda t: int(round(t * FPS)); q = lambda f: round(f / FPS, 2)
rng = np.random.default_rng(int(P.get("seed", 7)))
MASTER = cfg["master_audio_camera"]; GCAM = cfg["guest"].get("camera_file", MASTER)
lags = {c: (0.0 if c == MASTER else sync["cameras"][c]["lag_sec"]) for c in [MASTER] + list(sync["cameras"])}
WIDE = cfg.get("wide") or {}
WCAM = WIDE.get("camera_file")                      # may rong quay CUNG luc voi buoi noi chuyen (tuy chon)
if WCAM and WCAM not in lags:
    raise SystemExit(f"[DUNG] cfg.wide.camera_file={WCAM} chua duoc dong bo: them vao secondary_cameras roi chay lai 01.")
HOST_FILES = [c for c in lags if c not in (GCAM, WCAM)]
CR = P.get("cut_rules", {})
MAXH = CR.get("max_hold", [15, 20])                  # giu 1 goc toi da [muc tieu, tran cung] giay
JL = CR.get("jl", {"j_ratio": 0.6, "j_sec": [0.28, 0.52], "l_sec": [0.20, 0.40]})
RAPID = CR.get("rapid", {"window": 8.0, "min_turns": 3, "min_turn_sec": 0.6, "min_dur": 3.0})
OVL = CR.get("overlap_split", {"win": 2.0, "min_overlap": 0.8, "min_dur": 2.5})
ZOOM = CR.get("zoom", {"min_sec": 10.0, "range": [0.05, 0.10], "pivot_y": 0.30})
dur_of = {c: sync["cameras"][c]["duration"] for c in sync["cameras"]}
if MASTER not in dur_of: dur_of[MASTER] = float(sync.get("master_duration", N / FPS))
rngs = lambda key: [tuple(x) for x in P.get(key, [])]

# ---------- 1. than chuong trinh & vung may Host ----------
body = np.zeros(N, bool); body[F(P["body_start"]):F(P["body_end"])] = True
for a, b in rngs("cuts"): body[F(a):F(b)] = False
host_file = np.array([None] * N, dtype=object)
for c in HOST_FILES:
    a = lags[c] + 0.5; b = lags[c] + dur_of[c] - 0.5
    sl = slice(max(0, F(a)), min(N, F(b))); host_file[sl] = np.where(host_file[sl] == None, c, host_file[sl])
host_ok = host_file != None
wide_ok = np.zeros(N, bool)
if WCAM:
    wide_ok[max(0, F(lags[WCAM] + 0.5)):min(N, F(lags[WCAM] + dur_of[WCAM] - 0.5))] = True

# ---------- 2. nguoi noi theo khung (tre 1.6 s) ----------
spk = np.array(['G'] * N); cur = 'H'
for i in range(N):
    if TH[i] and not TG[i]: cur = 'H'
    elif TG[i] and not TH[i]: cur = 'G'
    spk[i] = cur
MINRUN = int(P.get("switch_min_sec", 1.6) * FPS)
base = np.array([''] * N, dtype=object)
i0 = F(P["body_start"]); f1 = F(P["body_end"]); cur = spk[i0]; i = i0
while i < f1:
    if spk[i] != cur:
        j = i
        while j < f1 and spk[j] != cur: j += 1
        if j - i >= MINRUN or j >= f1: cur = spk[i]; base[i:j] = 'HOST' if cur == 'H' else 'GUEST'; i = j; continue
        base[i:j] = 'HOST' if cur == 'H' else 'GUEST'; i = j
    else:
        base[i] = 'HOST' if cur == 'H' else 'GUEST'; i += 1
# chi Host cho toi khi Khach noi cau dau tien
hou = P.get("host_only_until")
if hou is None:
    g_run = np.convolve((TG & ~TH)[i0:f1].astype(int), np.ones(MINRUN, int), "valid")
    hou = q(i0 + int(np.argmax(g_run >= MINRUN * 0.8)))
base[i0:F(hou)] = 'HOST'
forced = np.zeros(N, bool)
for a, b, c in rngs("force_cam"): base[F(a):F(b)] = c; forced[F(a):F(b)] = True
talking = lambda who, a, b: (TH if who == 'HOST' else TG)[F(a):F(b)].mean() if F(b) > F(a) else 0.0

# ---------- 2a. J-cut / L-cut tai cho doi nguoi noi ----------
jl_log = {"J": 0, "L": 0}
sw = [k for k in range(max(i0 + 1, F(hou) + 1), f1) if base[k] != base[k - 1]
      and base[k] in ('HOST', 'GUEST') and base[k - 1] in ('HOST', 'GUEST') and not forced[k - 30:k + 30].any()]
for n_sw, k in enumerate(sw):
    prev_k = sw[n_sw - 1] if n_sw else i0
    next_k = sw[n_sw + 1] if n_sw + 1 < len(sw) else f1
    new, old = base[k], base[k - 1]
    want_L = rng.uniform() >= JL.get("j_ratio", 0.6) and n_sw > 0          # cau dau cua Khach luon J (giu "chi Host" truoc do)
    l = int(round(rng.uniform(*JL.get("l_sec", [0.2, 0.4])) * FPS)); j = int(round(rng.uniform(*JL.get("j_sec", [0.28, 0.52])) * FPS))
    if want_L and k - l > prev_k + 25 and talking(new, q(k - l), q(k)) < 0.2:
        base[k - l:k] = new; jl_log["L"] += 1
    elif k + j < next_k - 25:
        base[k:k + j] = old; jl_log["J"] += 1
base[(base == 'HOST') & ~host_ok] = 'GUEST'

# ---------- 2b. noi qua lai nhanh -> goc rong / chia doi;  ca hai cung noi -> chia doi ----------
def runs_of(mask):
    out = []; k = 0
    while k < len(mask):
        if mask[k]:
            j = k
            while j < len(mask) and mask[j]: j += 1
            out.append((k, j)); k = j
        else: k += 1
    return out
excl = forced.copy(); excl[:F(hou) + 25] = True; excl[~body] = True
auto_mw = []                                    # [(a_f, b_f, 'SPLIT'|'WIDE', ly do)]
lab = np.where(TH & ~TG, 1, np.where(TG & ~TH, 2, 0))
for a, b in runs_of(lab == 0):                  # lap khoang lang ngan (<= 0.5 s) bang nguoi vua noi
    if a > 0 and b - a <= 12: lab[a:b] = lab[a - 1]
tt = []                                         # luot noi >= min_turn_sec, gop luot cung nguoi
for a, b in runs_of(lab == 1) + runs_of(lab == 2):
    if (b - a) >= RAPID.get("min_turn_sec", 0.6) * FPS: tt.append((a, b, lab[a]))
tt.sort()
merged = []
for a, b, w in tt:
    if merged and merged[-1][2] == w: merged[-1] = (merged[-1][0], b, w)
    else: merged.append((a, b, w))
sw_t = [merged[x][0] for x in range(1, len(merged))]
win = int(RAPID.get("window", 8.0) * FPS); mt = RAPID.get("min_turns", 3)
rapid = np.zeros(N, bool)
for x in range(len(sw_t)):
    y = x
    while y + 1 < len(sw_t) and sw_t[y + 1] - sw_t[x] <= win: y += 1
    if y - x + 1 >= mt: rapid[max(0, sw_t[x] - 15):min(N, sw_t[y] + 15)] = True
both = np.convolve((TH & TG).astype(float), np.ones(int(OVL.get("win", 2.0) * FPS)) / FPS, "same") >= OVL.get("min_overlap", 0.8)
mw_kind = np.array([''] * N, dtype=object)
for mask, kind_pref, why, mind in [(rapid, 'WIDE', "noi qua lai nhanh", RAPID.get("min_dur", 3.0)),
                                   (both, 'SPLIT', "ca hai cung noi", OVL.get("min_dur", 2.5))]:
    for a, b in runs_of(mask):
        a, b = max(a - 10, i0), min(b + 10, f1)
        if b - a < mind * FPS: continue
        sel = np.arange(a, b); sel = sel[~excl[sel]]
        if len(sel) < mind * FPS: continue
        if kind_pref == 'WIDE' and WCAM and wide_ok[sel].all(): kind = 'WIDE'
        elif host_ok[sel].all(): kind = 'SPLIT'
        else: continue
        mw_kind[sel] = kind; auto_mw.append((q(sel[0]), q(sel[-1] + 1), kind, why))
base = np.where(mw_kind != '', mw_kind, base)
base[~body] = ''

# ---------- 3. canh nguoi nghe (hinh that, nguoi nghe im) - vi tri on dinh ----------
RX = P.get("rx", {}); EV = RX.get("every", [MAXH[0] - 2, MAXH[1] - 4]); LN = RX.get("len", [2.0, 2.4])
no_rx = {"GUEST": rngs("guest_no_rx"), "HOST": rngs("host_no_rx")}
cam = base.copy(); rxid = np.zeros(N, int); reactions = []
def stretches(arr, lo, hi):
    out = []; s = lo
    for k in range(lo + 1, hi + 1):
        if k == hi or arr[k] != arr[s]: out.append((s, k, arr[s])); s = k
    return out
rid = 0
for s, e, c in stretches(base, i0, f1):
    if c not in ('HOST', 'GUEST') or (e - s) / FPS < RX.get("min_stretch", MAXH[1]): continue
    t = s / FPS + MAXH[0] - 4.0 + rng.uniform(0, 4)
    while t < e / FPS - 6.0:
        d = q(F(LN[0] + 0.04 * rng.integers(0, int((LN[1] - LN[0]) / 0.04) + 1)))
        a = q(F(t)); b = q(F(a + d)); L = 'GUEST' if c == 'HOST' else 'HOST'
        ok = (not forced[F(a) - 25:F(b) + 25].any() and a > hou + 3
              and talking(L, a, b) < 0.10
              and not any(x - 1 < b and a < y + 1 for x, y in no_rx[L])
              and (L == 'GUEST' or host_ok[F(a):F(b)].all()))
        if ok:
            rid += 1; cam[F(a):F(b)] = L; rxid[F(a):F(b)] = rid
            reactions.append({"rx_id": rid, "cam": L, "t_start": a, "t_end": b})
            t = b + EV[0] + rng.uniform(0, EV[1] - EV[0])
        else:
            t += 3.0
def drop_rx(a_f, b_f):
    for r in {int(x) for x in rxid[a_f:b_f] if x}:
        m = rxid == r; cam[m] = base[m]; rxid[m] = 0
for r in RX.get("reject_ids", []):
    m = rxid == r; cam[m] = base[m]; rxid[m] = 0

# ---------- 4. chia doi man hinh ----------
manual_split = np.zeros(N, bool)
for a, b in rngs("splits"):
    if host_ok[F(a):F(b)].all(): drop_rx(F(a) - 50, F(b) + 50); cam[F(a):F(b)] = 'SPLIT'; manual_split[F(a):F(b)] = True

# ---------- 5. cau noi bat & chu duoi ten: luon tren may nguoi noi ----------
HL = []
hp = P.get("highlights") and os.path.join(TMP, P["highlights"])
if hp and os.path.exists(hp):
    for h in json.load(open(hp, encoding="utf-8")):
        who = h.get("who") or ('HOST' if talking('HOST', h["start"], h["end"]) > talking('GUEST', h["start"], h["end"]) else 'GUEST')
        HL.append((h["id"], h["start"], h["end"], who))
        a_f, b_f = F(h["start"]) - 12, F(h["end"]) + 6
        drop_rx(a_f, b_f)
        sel = np.arange(a_f, b_f); sel = sel[~manual_split[sel]]; cam[sel] = who
LT = P["lower_thirds"] if "lower_thirds" in P else [["lt_host.png", q(i0 + 19), q(i0 + 19 + 145)], ["lt_guest.png", q(F(hou) + 25), q(F(hou) + 25 + 150)]]
for fn, a, b in LT:
    drop_rx(F(a) - 12, F(b) + 12); cam[F(a):F(b)] = 'GUEST' if 'guest' in fn else 'HOST'
spk_cam = lambda f: 'HOST' if (spk[f] == 'H' and host_ok[f]) else 'GUEST'
for c in ('SPLIT', 'WIDE'):                    # manh chia doi / goc rong tu dong bi cat con < 2 s -> tro ve nguoi noi
    for a, b in runs_of((cam == c) & ~manual_split):
        if b - a < 50:
            for f in range(a, b): cam[f] = spk_cam(f)

# ---------- 6. may Khach rung ----------
shake_iv = []
SH = P.get("shake")
if SH and os.path.exists(os.path.join(TMP, SH["file"])):
    d = np.array(json.load(open(os.path.join(TMP, SH["file"]))))
    d = d[np.argsort(d[:, 0])]; tt = d[:, 0]; mm = np.hypot(d[:, 1], d[:, 2]); thr = SH.get("threshold", 0.3)
    for x in tt[mm > thr]:
        if shake_iv and x - shake_iv[-1][1] <= 1.5: shake_iv[-1][1] = x; shake_iv[-1][2] += 1
        else: shake_iv.append([x, x, 1])
    shake_iv = [(a - 0.5, b + 0.5) for a, b, n in shake_iv
                if n >= 3 or mm[(tt >= a - 0.5) & (tt <= b + 0.5)].max() > 1.5]
    shake_iv = [(a, b) for a, b in shake_iv if body[F(a):F(b)].any() and not forced[F(a):F(b)].all()]

# ---------- 7. canh chen 2 nguoi khop nguoi noi ----------
BR = P.get("broll") or {}
clips = {'HOST': [], 'GUEST': []}
for a, b in [tuple(w) for w in BR.get("windows", [])]:
    for who, mine, other in [('HOST', TH, TG), ('GUEST', TG, TH)]:
        f = F(a)
        while f < F(b) - 58:
            g = f + 58
            if mine[f:g].mean() >= 0.8 and other[f:g].mean() < 0.1:
                while g < F(b) and g - f < 95 and mine[g - 10:g + 1].mean() >= 0.6 and other[f:g + 1].mean() < 0.1: g += 1
                name = f"br{'H' if who == 'HOST' else 'G'}_{len(clips[who]) + 1:02d}"
                if name not in BR.get("reject", []): clips[who].append([name, q(f), q(g - f)])
                f = g + 25
            else:
                f += 5
use = {'HOST': [], 'GUEST': []}; placed = []
def pick(who, t):
    for c in sorted(clips[who], key=lambda c: len([u for u in use[who] if u[0] == c[0]])):
        if all(abs(t - ut) >= 120 for nm, ut in use[who] if nm == c[0]):
            use[who].append((c[0], t)); return c
    return None
def free_for_broll(a, b):
    sl = slice(F(a) - 25, F(b) + 25)
    return (body[sl].all() and not forced[sl].any() and not np.isin(cam[sl], ['SPLIT', 'WIDE']).any() and not rxid[sl].any()
            and a > hou + 3 and not any(s - 1 < b and a < e + 1.5 for _, s, e, _ in HL)
            and not any(x - 1 < b and a < y + 1 for _, x, y in LT))
def place(a, b, who, clip, why):
    cam[F(a):F(b)] = 'BROLL'; rxid[F(a):F(b)] = 0
    placed.append({"t": a, "end": b, "who": who, "clip": clip[0] + ".mp4", "why": why})
for a0, b0 in shake_iv:                       # rung: thay hinh may Khach
    sel = np.arange(max(F(a0), i0), min(F(b0), f1)); sel = sel[((cam[sel] == 'GUEST') | (cam[sel] == 'SPLIT')) & ~forced[sel]]
    if not len(sel): continue
    a, b = q(sel[0]), q(sel[-1] + 1)
    if b - a < 2.0: b = q(F(a + 2.0))
    who = 'GUEST' if talking('GUEST', a, b) > talking('HOST', a, b) else 'HOST'
    c = pick(who, a) if talking('HOST' if who == 'GUEST' else 'GUEST', a, b) < 0.1 else None
    if c and b - a <= c[2] + 0.2: place(a, b, who, c, "may rung")
    else: drop_rx(F(a), F(b)); cam[F(a):F(b)] = 'HOST' if host_ok[F(a):F(b)].all() else cam[F(a):F(b)]
every = BR.get("every_sec", 240); t = P["body_start"] + every * 0.6
while t < P["body_end"] - 30 and (clips['HOST'] or clips['GUEST']):
    best = None
    for k in range(-250, 251, 2):
        a = q(F(t) + k)
        for who in ('HOST', 'GUEST'):
            if not clips[who]: continue
            dmax = min(3.2, max(c[2] for c in clips[who])); b = q(F(a + dmax))
            if not free_for_broll(a, b) or not (cam[F(a):F(b)] == who).all(): continue
            pur = talking(who, a, b) - 3 * talking('HOST' if who == 'GUEST' else 'GUEST', a, b)
            if pur > 0.6 and (best is None or pur > best[0]): best = (pur, a, who)
    if best:
        _, a, who = best; c = pick(who, a)
        if c:
            b = q(F(a + min(3.2, c[2]))); place(a, b, who, c, "goc may 3")
    t += every

# ---------- 8. gop canh qua ngan ----------
ovr = np.array([None] * N, dtype=object)
for p in placed: ovr[F(p["t"]):F(p["end"])] = p["clip"]
for _ in range(3):
    S = stretches(np.array([f"{c}|{r}|{o}" for c, r, o in zip(cam, rxid, ovr)], dtype=object), i0, f1)
    for k, (s, e, key) in enumerate(S):
        if e - s < 25 and cam[s] in ('HOST', 'GUEST') and not rxid[s] and ovr[s] is None:
            plain = lambda f: cam[f] in ('HOST', 'GUEST') and not rxid[f] and ovr[f] is None
            if k > 0 and plain(S[k - 1][0]): cam[s:e] = cam[S[k - 1][0]]
            elif k + 1 < len(S) and plain(S[k + 1][0]): cam[s:e] = cam[S[k + 1][0]]

# chia doi / goc rong tu dong dai qua tran -> xen nguoi dang noi 4 s (hoac doi WIDE <-> SPLIT neu co may rong)
for c in ('SPLIT', 'WIDE'):
    for a, b in runs_of((cam == c) & ~manual_split):
        f = a + int(MAXH[0] * FPS)
        while b - f > 50 and (f - a) > 0 and b - a > MAXH[1] * FPS:
            g = min(b, f + 100)
            if b - g < 75: g = b                                     # khong de duoi chia doi < 3 s
            alt = 'SPLIT' if (c == 'WIDE' and host_ok[f:g].all()) else ('WIDE' if (c == 'SPLIT' and WCAM and wide_ok[f:g].all()) else None)
            one = alt or spk_cam(f)                                  # mot goc duy nhat, khong giat theo tung "vang/u"
            cam[f:g] = one
            f = g + int(MAXH[0] * FPS)


# ---------- 8b. KHONG giu mot goc qua MAXH[1] s ----------
# Thu tu: (1) canh nguoi nghe THAT  (2) chia doi / goc rong 3 s  (3) "punch-in": cung may, khung chat hon ~12 %
# (dung cho doan mo dau chi Host, duoi cau noi bat... noi khong duoc chen goc khac).
hl_mask = np.zeros(N, bool)
for _, a, b, _ in HL: hl_mask[max(0, F(a) - 12):F(b) + 6] = True
lt_mask = np.zeros(N, bool)
for _, a, b in LT: lt_mask[max(0, F(a) - 12):F(b) + 12] = True
punch = np.zeros(N, bool)
PUNCH = CR.get("punch_in", 1.12)
rej = set(RX.get("reject_ids", []))
hold_fix = {"rx": 0, "split": 0, "wide": 0, "punch": 0}
def key_arr():
    return np.array([f"{c}|{r}|{o}|{int(pn)}" for c, r, o, pn in zip(cam, rxid, ovr, punch)], dtype=object)
for _ in range(6):
    changed = False
    for s, e, kk in stretches(key_arr(), i0, f1):
        c = cam[s]
        if c not in ('HOST', 'GUEST') or rxid[s] or ovr[s] is not None or (e - s) <= MAXH[1] * FPS: continue
        changed = True
        L = 'GUEST' if c == 'HOST' else 'HOST'
        lo, mid_lo, hi = s + 150, s + int(MAXH[0] * FPS) - 50, s + int(MAXH[1] * FPS) - 60
        pref = sorted(range(mid_lo, hi + 1, 5), key=lambda f: abs(f - (mid_lo + hi) // 2))
        order = pref + list(range(mid_lo - 5, lo - 1, -5))          # uu tien 13-17.6 s, roi lui dan ve 6 s
        done = False
        for f in order:                                              # (1) nguoi nghe that
            d = int(round(rng.uniform(*LN) * FPS)); a_f, b_f = f, f + d
            rid = 100000 + int(round(q(a_f) * 10))
            if b_f > e - 25 or rid in rej: continue
            a, b = q(a_f), q(b_f)
            if (not forced[max(0, a_f - 25):b_f + 25].any() and not hl_mask[a_f:b_f].any() and not lt_mask[a_f:b_f].any()
                    and body[a_f:b_f].all() and a > hou + 3 and talking(L, a, b) < 0.10
                    and not any(x - 1 < b and a < y + 1 for x, y in no_rx[L])
                    and (L == 'GUEST' or host_ok[a_f:b_f].all())):
                cam[a_f:b_f] = L; rxid[a_f:b_f] = rid
                reactions.append({"rx_id": rid, "cam": L, "t_start": a, "t_end": b, "why": "giu nhip <= %ds" % MAXH[1]})
                hold_fix["rx"] += 1; done = True; break
        if not done:                                                 # (2) chia doi / goc rong 3 s (khong o doan chi Host)
            for f in order:
                a_f, b_f = f, f + 75
                if (b_f > e - 25 or a_f < F(hou) + 75 or forced[a_f:b_f].any() or hl_mask[a_f:b_f].any()
                        or lt_mask[a_f:b_f].any() or not body[a_f:b_f].all()): continue
                if WCAM and wide_ok[a_f:b_f].all(): cam[a_f:b_f] = 'WIDE'; hold_fix["wide"] += 1
                elif host_ok[a_f:b_f].all(): cam[a_f:b_f] = 'SPLIT'; hold_fix["split"] += 1
                else: continue
                done = True; break
        if not done:                                                 # (3) punch-in tren cung may (khong cat giua cau noi bat)
            f = next((f for f in order if not lt_mask[f] and not hl_mask[f]), next((f for f in order if not lt_mask[f]), order[0]))
            g = min(e, f + int(MAXH[0] * FPS))
            if e - g < 125: g = e                                    # khong de lai duoi < 5 s
            punch[f:g] = ~punch[s]; hold_fix["punch"] += 1
    if not changed: break
# ---------- 9. chia doan (piece) theo cat & theo file may Host ----------
segs = []; s = None
for k in range(i0, f1 + 1):
    if k < f1 and body[k] and s is None: s = k
    if (k == f1 or not body[k]) and s is not None: segs.append((s, k)); s = None
pieces = []
for s, e in segs:
    cuts_at = []
    files = [host_file[k] for k in range(s, e)]
    k = s
    while k < e:
        if files[k - s] is None and k > s and files[k - s - 1] is not None:     # bat dau khoang trong giua 2 file Host
            j = k
            while j < e and files[j - s] is None: j += 1
            if j < e:
                mid = (k + j) // 2; quiet = [x for x in range(k, j) if not TH[x] and not TG[x]]
                cuts_at.append(min(quiet, key=lambda x: abs(x - mid)) if quiet else mid)
            k = j
        elif k > s and files[k - s] is not None and files[k - s - 1] is not None and files[k - s] != files[k - s - 1]:
            cuts_at.append(k); k += 1
        else:
            k += 1
    bounds = [s] + cuts_at + [e]
    for a, b in zip(bounds, bounds[1:]):
        hf = next((x for x in host_file[a:b] if x is not None), HOST_FILES[0])
        shots = []
        for x, y, _ in stretches(key_arr(), a, b):
            c = cam[x]
            if c == 'BROLL': shots.append([q(x), q(y), 'GUEST', True, ovr[x]])
            else:
                if c in ('HOST', 'SPLIT') and host_file[x] != hf: c = 'GUEST'
                dur = (y - x) / FPS; zm = None
                zb = PUNCH if punch[x] else 1.0
                if c in ('HOST', 'GUEST') and not rxid[x] and dur >= ZOOM.get("min_sec", 10.0):
                    z0, z1 = ZOOM.get("range", [0.05, 0.10])
                    dz = z0 + (z1 - z0) * min(1.0, (dur - ZOOM.get("min_sec", 10.0)) / 10.0)
                    zm = {"z": [zb, round(zb + dz, 3)], "py": ZOOM.get("pivot_y", 0.30)}
                elif punch[x] and c in ('HOST', 'GUEST'):
                    zm = {"z": [zb, zb], "py": ZOOM.get("pivot_y", 0.30)}
                shots.append([q(x), q(y), c, bool(rxid[x]), None] + ([zm] if zm else []))
        ovs = [{"file": fn, "s": a2, "e": b2, "type": ("mkv" if fn.endswith(".mkv") else "png")} for fn, a2, b2 in LT if a <= F(a2) < b]
        ovs += [dict(o) for o in P.get("extra_overlays", []) if a <= F(o["s"]) < b]      # (3 video) the ghi chu, thanh chuong
        ovs += [{"file": f"{hid}.mkv", "s": a2, "e": b2, "type": "mkv"} for hid, a2, b2, _ in HL if a <= F(a2) < b]
        pieces.append({"start": q(a), "end": q(b), "host_file": hf, "shots": shots, "overlays": ovs})

live = {int(x) for x in rxid if x}
rx_out = []
for r in reactions:
    if r["rx_id"] in live:
        r["host_file"] = host_file[F(r["t_start"])] or HOST_FILES[0]; rx_out.append(r)
intro_dur = P.get("intro_dur", cfg.get("intro_dur"))
edl = {"episode": cfg["episode_number"], "intro_dur": intro_dur, "outro_card_dur": P.get("outro_card_dur", 3.52),
       "lags": {c: lags[c] for c in HOST_FILES}, "pieces": pieces, "reactions": rx_out,
       "broll": {"src": BR.get("src", GCAM), "crop": BR.get("crop", "crop=3840:2160:0:0"),
                 "clips": [{"file": c[0] + ".mp4", "t": c[1], "dur": c[2], "who": w} for w in clips for c in clips[w]]},
       "broll_slots": placed, "shake_intervals": shake_iv,
       "wide": ({"file": WCAM, "lag": lags[WCAM], "crop": WIDE.get("crop", "crop=3840:2160:0:0"),
                 "grade": WIDE.get("grade", "male")} if WCAM else None),
       "cut_rules": {"max_hold": MAXH, "jl": JL, "auto_split_wide": auto_mw}}
OUT_EDL = os.path.join(TMP, A.out or "edl_clean.json")
json.dump(edl, open(OUT_EDL, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ---------- 10. bao cao + tu kiem "giong ma" ----------
allsh = [x for p in pieces for x in p["shots"]]
body_s = sum(x[1] - x[0] for x in allsh)
ghost = [x for x in allsh if x[4] and talking('HOST' if 'brG' in x[4] else 'GUEST', x[0], x[1]) > 0.1]
wrong = sum(((cam == 'GUEST') & TH & ~TG & (rxid == 0) & (ovr == None))[i0:f1]) / FPS
lines = [f"Than chuong trinh: {body_s/60:.2f} phut ({len(pieces)} doan) | ca tap ~{(body_s + (intro_dur or 0) + 3.52)/60:.2f} phut",
         f"Chi Host den {hou:.2f}s (khach noi cau dau)",
         f"Canh nguoi nghe (hinh that): {len(rx_out)} | bi loai sau duyet: {len(RX.get('reject_ids', []))}",
         f"Canh 2 nguoi: {len(placed)} (kho: Host {len(clips['HOST'])}, Khach {len(clips['GUEST'])})",
         *[f"   {p['t']/60:5.1f}' {p['who']:5s} {p['clip']:10s} {p['why']}" for p in placed],
         f"Doan may Khach rung: {len(shake_iv)} -> " + ", ".join(f"{a/60:.1f}'" for a, b in shake_iv),
         f"Canh 2 nguoi sai nguoi noi (giong ma): {len(ghost)}  (phai = 0)",
         f"Giay hinh Khach luc Host noi cau dem ngan (<{MINRUN/FPS:.1f}s, binh thuong): {wrong:.0f}s",
         f"Canh ngan nhat: {min(x[1]-x[0] for x in allsh):.2f}s"]
plain = [x for x in allsh if x[2] in ('HOST', 'GUEST') and not x[3] and not x[4]]
longh = [x for x in plain if x[1] - x[0] > MAXH[1] + 0.05]
lines += [f"Giu 1 goc lau nhat: {max(x[1]-x[0] for x in plain):.1f}s (tran {MAXH[1]}s) | qua tran: {len(longh)}"
          + ("" if not longh else " -> " + ", ".join(f"{x[0]/60:.1f}'({x[1]-x[0]:.0f}s)" for x in longh[:12]) + "  (thuong do cau noi bat/chu duoi ten/uong nuoc)"),
          f"Chen them de giu nhip: nguoi nghe {hold_fix['rx']}, chia doi {hold_fix['split']}, goc rong {hold_fix['wide']}, punch-in {hold_fix['punch']}",
          f"J-cut {jl_log['J']} | L-cut {jl_log['L']}",
          f"Tu dong chia doi/goc rong: {len(auto_mw)} -> " + ", ".join(f"{a/60:.1f}'{k[0]}({w.split()[0]})" for a, b, k, w in auto_mw[:15]),
          f"Canh co zoom dan (>= {ZOOM.get('min_sec', 10)}s): {sum(1 for x in allsh if len(x) > 5 and x[5])}",
          f"Goc rong (WIDE): {sum(x[1]-x[0] for x in allsh if x[2]=='WIDE'):.0f}s | chia doi: {sum(x[1]-x[0] for x in allsh if x[2]=='SPLIT'):.0f}s"]
open(OUT_EDL.replace(".json", "_report.txt") if A.out else os.path.join(TMP, "edl_report.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines)); print(f"[DONE] {OUT_EDL}")
