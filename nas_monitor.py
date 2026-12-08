import os, time, glob, subprocess, threading
from collections import deque
from PIL import Image, ImageDraw, ImageFont, ImageOps
from library.lcd.lcd_comm_rev_a import LcdCommRevA
from library.lcd.lcd_comm import Orientation

COM_PORT = "/dev/ttyTuring"
BG_PATH = "/opt/turing-screen/bg.png"
ROUTER_IP = "192.168.100.1"
NIC_PORTS = [("LAN", "eno1"), ("SFP1", "enp1s0f0np0"), ("SFP2", "enp1s0f1np1")]

router_data = {"cpu": 0.0, "nic": 0.0, "rs": "0 B/s", "ts": "0 B/s", "ok": False}

def fmt_spd(bps):
    if bps >= 1073741824: return f"{bps / 1073741824:.2f} G/s"
    if bps >= 1048576: return f"{bps / 1048576:.1f} M/s"
    if bps >= 1024: return f"{bps / 1024:.0f} K/s"
    return f"{bps:.0f} B/s"

def router_worker():
    cmd = 'while read _; do for d in /sys/class/hwmon/hwmon*; do [ -f "$d/name" ] && [ -f "$d/temp1_input" ] && echo "$(cat $d/name):$(cat $d/temp1_input)"; done; echo ---; cat /sys/class/net/eth0/statistics/rx_bytes /sys/class/net/eth0/statistics/tx_bytes; echo ===; done'
    while True:
        proc = None
        try:
            proc = subprocess.Popen(
                ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=2", f"root@{ROUTER_IP}", cmd],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1
            )
            hist, buf = deque(maxlen=8), []
            while True:
                time.sleep(0.15)
                proc.stdin.write(chr(10))
                proc.stdin.flush()
                buf.clear()
                while True:
                    line = proc.stdout.readline()
                    if not line: raise EOFError()
                    line = line.strip()
                    if line == "===": break
                    buf.append(line)
                raw = chr(10).join(buf)
                t_part, n_part = [x.strip().splitlines() for x in raw.split("---")]
                rcpu, rnic = 0.0, 0.0
                for item in t_part:
                    if ":" in item:
                        nm, vl = item.split(":", 1)
                        val = int(vl) / 1000.0
                        if nm == "coretemp" and rcpu == 0.0: rcpu = val
                        if nm == "mlx5" and val > rnic: rnic = val
                rrx, rtx = int(n_part[0]), int(n_part[1])
                nt = time.monotonic()
                hist.append((nt, rrx, rtx))
                if len(hist) >= 2:
                    ot, orx, otx = hist[0]
                    dt = max(nt - ot, 0.1)
                    router_data["rs"] = fmt_spd(max(rrx - orx, 0) / dt)
                    router_data["ts"] = fmt_spd(max(rtx - otx, 0) / dt)
                router_data["cpu"], router_data["nic"], router_data["ok"] = rcpu, rnic, True
        except Exception:
            router_data["ok"] = False
        finally:
            if proc:
                try: proc.kill()
                except Exception: pass
        time.sleep(1)
def read_temp(name):
    res = []
    for f in glob.glob("/sys/class/hwmon/hwmon*/name"):
        try:
            if open(f).read().strip() == name:
                res.append(int(open(f.replace("/name", "/temp1_input")).read().strip()) / 1000.0)
        except Exception:
            pass
    return res

def nic_stat(iface):
    try:
        if open(f"/sys/class/net/{iface}/operstate").read().strip().lower() != "up":
            return "DOWN", False
        spd = int(open(f"/sys/class/net/{iface}/speed").read().strip())
        return (f"{spd // 1000}G UP" if spd >= 1000 else (f"{spd}M UP" if spd > 0 else "UP")), True
    except Exception:
        return "DOWN", False

def net_bytes(iface):
    try:
        return int(open(f"/sys/class/net/{iface}/statistics/rx_bytes").read()), int(open(f"/sys/class/net/{iface}/statistics/tx_bytes").read())
    except Exception:
        return 0, 0

def load_bg():
    if os.path.exists(BG_PATH):
        try:
            bg = ImageOps.fit(Image.open(BG_PATH).convert("RGBA"), (480, 320), method=Image.Resampling.LANCZOS)
            ov = Image.new("RGBA", (480, 320), (0, 0, 0, 0))
            ImageDraw.Draw(ov).rounded_rectangle([(10, 10), (470, 310)], radius=16, fill=(10, 12, 16, 165), outline=(255, 255, 255, 40), width=1)
            return Image.alpha_composite(bg, ov).convert("RGB")
        except Exception:
            pass
    return Image.new("RGB", (480, 320), (10, 10, 12))

def main():
    threading.Thread(target=router_worker, daemon=True).start()
    lcd = LcdCommRevA(com_port=COM_PORT, display_width=320, display_height=480)
    lcd.Reset()
    lcd.InitializeComm()
    lcd.ScreenOn()
    lcd.SetBrightness(level=60)
    lcd.SetOrientation(orientation=Orientation.PORTRAIT)
    lcd.Clear()

    f_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    f_lbl = ImageFont.truetype(f_path, 14)
    f_val = ImageFont.truetype(f_path, 32)
    f_sub = ImageFont.truetype(f_path, 21)
    f_net = ImageFont.truetype(f_path, 15)

    base = load_bg()
    db = ImageDraw.Draw(base)
    db.text((24, 16), "CPU i5-10500", fill=(185, 190, 200), font=f_lbl)
    db.text((255, 16), "NIC MCX4121B", fill=(185, 190, 200), font=f_lbl)
    db.line([(24, 84), (456, 84)], fill=(255, 255, 255, 45), width=1)
    db.text((24, 94), "NVMe OS", fill=(185, 190, 200), font=f_lbl)
    db.text((180, 94), "SATA SSD 3x", fill=(185, 190, 200), font=f_lbl)
    db.line([(24, 152), (456, 152)], fill=(255, 255, 255, 45), width=1)
    for i, (lbl, _) in enumerate(NIC_PORTS):
        db.text((24 + i * 148, 162), lbl, fill=(185, 190, 200), font=f_lbl)
    db.line([(24, 260), (456, 260)], fill=(255, 255, 255, 45), width=1)

    lcd.Clear()
    lcd.DisplayPILImage(base.rotate(270, expand=True))

    def push_crop(im, box):
        x0, y0, x1, y1 = box
        lcd.DisplayPILImage(im.crop((x0, y0, x1, y1)).rotate(270, expand=True), x=320 - y1, y=x0)

    nhist = {iface: deque([(time.monotonic(), *net_bytes(iface))], maxlen=8) for _, iface in NIC_PORTS}
    tick, cache = 0, {}

    while True:
        time.sleep(0.15)
        nt = time.monotonic()
        img = base.copy()
        d = ImageDraw.Draw(img)

        if tick % 10 == 0:
            ct, mt = read_temp("coretemp"), read_temp("mlx5")
            cv, mv = (ct[0] if ct else 0.0), (max(mt) if mt else 0.0)
            if cache.get("t1") != f"{cv:.1f}|{mv:.1f}":
                cache["t1"] = f"{cv:.1f}|{mv:.1f}"
                d.text((24, 38), f"{cv:.1f} °C", fill=(255, 110, 90) if cv >= 75 else (255, 255, 255), font=f_val)
                d.text((255, 38), f"{mv:.1f} °C", fill=(255, 140, 60) if mv >= 80 else (100, 220, 255), font=f_val)
                push_crop(img, (22, 36, 458, 78))

            nvt, st = read_temp("nvme"), read_temp("drivetemp")
            nv_s = f"{nvt[0]:.0f}°C" if nvt else "N/A"
            sa_s = " / ".join([f"{t:.0f}°C" for t in st]) if st else "N/A"
            if cache.get("t2") != f"{nv_s}|{sa_s}":
                cache["t2"] = f"{nv_s}|{sa_s}"
                d.text((24, 116), nv_s, fill=(180, 230, 140), font=f_sub)
                d.text((180, 116), sa_s, fill=(120, 235, 170), font=f_sub)
                push_crop(img, (22, 114, 458, 146))

        for i, (_, iface) in enumerate(NIC_PORTS):
            st_txt, up = nic_stat(iface)
            crx, ctx = net_bytes(iface)
            nhist[iface].append((nt, crx, ctx))
            ot, prx, ptx = nhist[iface][0]
            wdt = max(nt - ot, 0.1)
            rs = fmt_spd(max(crx - prx, 0) / wdt)
            ts = fmt_spd(max(ctx - ptx, 0) / wdt)
            nk = f"{st_txt}|{up}|{rs}|{ts}"
            if cache.get(f"net_{i}") != nk:
                cache[f"net_{i}"] = nk
                x = 24 + i * 148
                d.text((x, 185), f"↓ {rs}", fill=(130, 215, 255) if up else (95, 100, 110), font=f_net)
                d.text((x, 208), f"↑ {ts}", fill=(240, 195, 120) if up else (95, 100, 110), font=f_net)
                d.text((x, 233), st_txt, fill=(120, 240, 160) if up else (120, 125, 135), font=f_lbl)
                push_crop(img, (x - 2, 183, min(x + 138, 464), 254))

        if router_data["ok"]:
            rcpu, rnic, rrs, rts = router_data["cpu"], router_data["nic"], router_data["rs"], router_data["ts"]
            rt_k = f"{rcpu:.0f}|{rnic:.0f}"
            if cache.get("btm_t") != rt_k:
                cache["btm_t"] = rt_k
                c_col = (255, 110, 90) if rcpu >= 75 else (255, 255, 255)
                n_col = (255, 140, 60) if rnic >= 80 else (100, 220, 255)
                d.text((24, 275), "ROUTER", fill=(185, 190, 200), font=f_lbl)
                d.text((94, 275), "CPU", fill=(185, 190, 200), font=f_lbl)
                d.text((131, 275), f"{rcpu:.0f}°", fill=c_col, font=f_lbl)
                d.text((166, 275), "NIC", fill=(185, 190, 200), font=f_lbl)
                d.text((197, 275), f"{rnic:.0f}°", fill=n_col, font=f_lbl)
                push_crop(img, (22, 270, 228, 298))
            rn_k = f"{rrs}|{rts}"
            if cache.get("btm_n") != rn_k:
                cache["btm_n"] = rn_k
                d.text((232, 275), "WAN", fill=(185, 190, 200), font=f_lbl)
                d.text((274, 274), f"↓{rrs}", fill=(130, 215, 255), font=f_net)
                d.text((368, 274), f"↑{rts}", fill=(240, 195, 120), font=f_net)
                push_crop(img, (230, 270, 466, 298))
            rn_k = f"{rrs}|{rts}"
            if cache.get("btm_n") != rn_k:
                cache["btm_n"] = rn_k
                d.text((216, 275), "WAN", fill=(185, 190, 200), font=f_lbl)
                d.text((258, 274), f"↓{rrs}", fill=(130, 215, 255), font=f_net)
                d.text((362, 274), f"↑{rts}", fill=(240, 195, 120), font=f_net)
                push_crop(img, (214, 270, 466, 298))

        tick += 1

if __name__ == "__main__":
    main()
