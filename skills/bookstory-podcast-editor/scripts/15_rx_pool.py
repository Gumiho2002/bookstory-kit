"""15_rx_pool.py - loc CANH NGUOI NGHE "dep" (nhin ve phia nguoi dang noi, dau dung yen, khong cui/ngoanh) tu face_track.npz
va ghi vao plan: PLAN["rx_pool"][WHO] = [[a, b], ...] (giay master). calm_camera trong v3_build chi chen nguoi nghe trong cac cua so nay.
python 15_rx_pool.py --config <cfg> --plan <video_plan.json> --who HOST [--yaw-max -0.3] [--toward left]
Nguong (Tap 1, 14/12): yaw <= -0.3 (anh Binh nhin sang trai anh = ve phia khach), pitch <= 0.63, trong 3 s: do lech yaw < 0.4,
tam mat xe dich < 16 px (anh 640). Kiem tra bang mat mot to anh mau truoc khi dung (dau tap moi phai do lai nguong yaw/huong).
"""
import os, json, argparse
import numpy as np
ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True); ap.add_argument("--plan", required=True); ap.add_argument("--who", default="HOST")
ap.add_argument("--toward", default="left", help="khach ngoi phia nao trong khung cua nguoi nghe: left|right")
ap.add_argument("--yaw", type=float, default=0.3); ap.add_argument("--pitch", type=float, default=0.63)
ap.add_argument("--win", type=float, default=3.0)
A = ap.parse_args()
CFG = json.load(open(A.config, encoding="utf-8")); TMP = os.path.join(CFG["episode_dir"], "_render_tmp")
ft = np.load(os.path.join(TMP, "face_track.npz"))["host" if A.who == "HOST" else "guest"]
if ft.shape[1] < 8: raise SystemExit("[DUNG] face_track.npz cu (khong co yaw/pitch) -> chay lai 14_face_track.py")
t, cx, cy, w, yaw, pitch = ft[:, 0], ft[:, 1], ft[:, 2], ft[:, 3], ft[:, 6], ft[:, 7]
k = 6.0                                                    # 4K -> anh 640 (de dung nguong px)
look = (yaw <= -A.yaw) if A.toward == "left" else (yaw >= A.yaw)
ok = look & (pitch <= A.pitch) & ~np.isnan(yaw)
step = float(np.median(np.diff(t))); W = max(2, int(round(A.win / step)))
iv = []
for i in range(len(t) - W):
    sl = slice(i, i + W)
    if ok[sl].all() and np.ptp(yaw[sl]) < 0.4 and np.ptp(cx[sl]) / k < 16 and np.ptp(cy[sl]) / k < 10:
        a, b = round(float(t[i]), 2), round(float(t[i + W - 1] + step), 2)
        if iv and a <= iv[-1][1]: iv[-1][1] = b
        else: iv.append([a, b])
pl = json.load(open(A.plan, encoding="utf-8"))
pl.setdefault("rx_pool", {})[A.who] = iv
json.dump(pl, open(A.plan, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"[XONG] {A.who}: {len(iv)} cua so, {sum(b - a for a, b in iv):.0f} s -> {A.plan}")
