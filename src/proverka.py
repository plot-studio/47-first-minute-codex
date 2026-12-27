"""Проверка минуты. Слово «готово» говорит эта программа, а не автор.

    python src/proverka.py listy video.mp4   новый проход: разложить ролик на кадры и измерить
    python src/proverka.py itog              «ГОТОВО» или список недоделок

Нужны ffmpeg и ffprobe в PATH, пакеты numpy и pillow.
"""
import hashlib, json, re, subprocess as sp, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
sys.stdout.reconfigure(encoding="utf-8")
KOREN = Path(__file__).resolve().parents[1]; KADRY = KOREN / "materials/_large/kadry"; VYPUSK = KOREN / "release"
DLINA, PROHODOV, BALL = 71.74, 5, 18
W, H = 320, 180
GRANICY = [float(x.replace(",", ".")) for x in re.findall(r"^\| \d+ \| (\d+,\d+)–", (KOREN / "docs/brief/plany.md").read_text(encoding="utf-8"), re.M)]


def zvuk(f):
    """Насколько дорожка совпадает с голосом, сдвиг в секундах и во сколько раз громче голоса звучит место, где должно быть «дзынь»."""
    def ogib(x): r = np.frombuffer(sp.run(["ffmpeg", "-v", "error", "-i", str(x), "-ac", "1", "-ar", "8000", "-f", "f32le", "-"], capture_output=True).stdout, np.float32); n = len(r) // 80; return np.sqrt((r[:n * 80].reshape(n, 80) ** 2).mean(1)) if n else np.zeros(1)
    a, b = ogib(f), ogib(KOREN / "materials/zvuk/golos.flac"); n = min(len(a), len(b))
    if n < 1000 or a.std() == 0: return 0.0, 0.0, 0.0
    k = {s: np.corrcoef(a[max(0, s):n + min(0, s)], b[max(0, -s):n - max(0, s)])[0, 1] for s in range(-50, 51)}; s = max(k, key=k.get); g = np.percentile(a, 90) or 1
    return round(float(k[s]), 2), s / 100, round(float(a[7060:7174].max(initial=0) / g), 2)


def zamer(f):
    q = json.loads(sp.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(f)], capture_output=True, text=True, check=True).stdout)
    v = next(s for s in q["streams"] if s["codec_type"] == "video"); a, b = map(int, v["r_frame_rate"].split("/")); fps = a / b
    p = sp.Popen(["ffmpeg", "-v", "error", "-i", str(f), "-vf", f"scale={W}:{H}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=sp.PIPE); kadry = []
    while len(r := p.stdout.read(W * H * 3)) == W * H * 3: kadry.append(np.frombuffer(r, np.uint8).reshape(H, W, 3))
    g = [k.mean(2) for k in kadry]; d = np.array([0] + [np.abs(x - y).mean() for x, y in zip(g[1:], g)]); dolya = np.array([1] + [(np.abs(x - y) > 5).mean() for x, y in zip(g[1:], g)])
    sklejki = [0]  # границы берём из plany.md: часть переходов нарочно незаметна. Рядом есть скачок картинки — берём его точное место
    for x in GRANICY[1:]:
        c = round(x * fps); o = range(max(sklejki[-1] + 2, c - round(fps * .25)), min(len(d) - 2, c + round(fps * .25) + 1))
        if o: m = max(o, key=lambda i: d[i]); sklejki.append(m if d[m] > 11 and d[m] > 2.6 * max(np.median(d[max(1, m-5):m]), np.median(d[m+1:m+6]), .8) else min(max(c, o[0]), o[-1]))
    sh = max(1, round(fps * .08)); m8 = [np.asarray(Image.fromarray(x).convert("L").resize((96, 54), Image.BOX), np.int16) for x in kadry[::sh]]; rez = {-(-s // sh) for s in sklejki}; zhizn = float(np.median([(np.abs(x - y) > 7).mean() for i, (x, y) in enumerate(zip(m8[1:], m8), 1) if i not in rez])) * 100
    mert = dolya < .0015; dl = nach = tek = 0
    for i, m in enumerate(mert):
        tek = tek + 1 if m else 0
        if tek > dl: dl, nach = tek, i - tek + 1
    gr = sklejki + [len(kadry)]; plany = np.diff(gr) / fps; vyal = [[round(a / fps, 2), round((b - a) / fps, 2)] for a, b in zip(gr, gr[1:]) if (b - a) / fps > 4.2 and np.median([(np.abs(x - y) > 7).mean() for x, y in zip(m8[a // sh + 2:b // sh], m8[a // sh + 1:])]) < .15]
    ln = sp.run(["ffmpeg", "-hide_banner", "-i", str(f), "-af", "loudnorm=print_format=json", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="ignore").stderr
    lufs = re.search(r'"input_i" : "(-?[\d.]+)', ln); pik = re.search(r'"input_tp" : "(-?[\d.]+)', ln)
    sovp, sdvig, dzyn = zvuk(f)
    z = dict(golos=sovp, sdvig=sdvig, dzyn=dzyn, dlina=round(len(kadry) / fps, 2), razmer=[v["width"], v["height"]], fps=round(fps, 2), planov=len(plany), sredniy_plan=round(float(plany.mean()), 2), dlinnyy_plan=round(float(plany.max()), 2), dlinnyy_plan_s=round(sklejki[int(plany.argmax())] / fps, 2),
             nepodvizhnyh_kadrov=round(float(mert.mean()) * 100, 1), zamerlo_s=round(dl / fps, 2), zamerlo_gde=round(nach / fps, 2), zhizn=round(zhizn, 1), vyalye_plany=vyal, lufs=float(lufs[1]) if lufs else None, pik=float(pik[1]) if pik else None)
    return z, kadry, sklejki, fps


def pretenzii(z):
    r = []
    if abs(z["dlina"] - DLINA) > .4: r.append(f"длина {z['dlina']} с, нужно {DLINA}")
    if z["razmer"][0] < 1920 or z["razmer"][1] < 1080: r.append(f"размер {z['razmer']}, нужно от 1920×1080")
    if not 23.9 <= z["fps"] <= 30.1: r.append(f"частота {z['fps']}, нужно 24–30")
    if z["golos"] < .6: r.append("голос не тот или его глушат звуки: дорожка не совпадает с materials/zvuk/golos.flac")
    elif abs(z["sdvig"]) > .06: r.append(f"голос сдвинут на {z['sdvig']} с")
    if z["dzyn"] < .2: r.append("не слышно «дзынь» около 70,8 с")
    if z["dlinnyy_plan"] > 9: r.append(f"план {z['dlinnyy_plan']} с на {z['dlinnyy_plan_s']} с, нужно не длиннее 9")
    r += [f"план {d} с на {t} с почти стоит: длиннее 4,2 с можно, только если камера открывает новое" for t, d in z["vyalye_plany"]]
    if z["zhizn"] < 8: r.append(f"от кадра к кадру меняется {z['zhizn']} % картинки, нужно от 8, у образца 10,4. Добавь действие героев, а не дрожь камеры")
    if z["sredniy_plan"] > 2.3: r.append(f"средний план {z['sredniy_plan']} с, нужно до 2,3")
    if z["nepodvizhnyh_kadrov"] > 8: r.append(f"неподвижных кадров {z['nepodvizhnyh_kadrov']} %, нужно до 8")
    if z["zamerlo_s"] > .8: r.append(f"всё замерло на {z['zamerlo_s']} с в {z['zamerlo_gde']} с, нужно до 0,8")
    if z["lufs"] is None or not -17 <= z["lufs"] <= -13: r.append(f"громкость {z['lufs']} LUFS, нужно от −17 до −13")
    if z["pik"] is not None and z["pik"] > -.9: r.append(f"пик {z['pik']} дБ, нужно не выше −1")
    return r


def list_kadrov(papka, imya, k, podpisi, kol=6, w=W):
    h = w * H // W
    for n in range(0, len(k), kol * 7):
        q = k[n:n + kol * 7]; im = Image.new("RGB", (kol * w, -(-len(q) // kol) * h)); dr = ImageDraw.Draw(im)
        for i, x in enumerate(q): p = (i % kol * w, i // kol * h); im.paste(Image.fromarray(x).resize((w, h)), p); dr.rectangle((*p, p[0] + 44, p[1] + 13), fill=(0, 0, 0)); dr.text((p[0] + 3, p[1] + 1), podpisi[n + i], fill=(255, 255, 0))
        im.save(papka / f"{imya}-{n // (kol * 7) + 1:02d}.jpg", quality=88)


def listy(f):
    z, k, s, fps = zamer(f); N = 1 + max([int(p.name[1:]) for p in KADRY.glob("v*")] or [0]); d = KADRY / f"v{N}"; d.mkdir(parents=True); t = lambda i: f"{i / fps:.2f}"
    shag = max(1, round(fps / 5)); i5 = list(range(0, len(k), shag)); list_kadrov(d, "list", [k[i] for i in i5], [t(i) for i in i5])
    st = [j for q in s[1:] for j in (q - 2, q - 1, q, q + 1)]; list_kadrov(d, "styki", [k[i] for i in st], [t(i) for i in st], 8, 240)
    ser = [(a + b) // 2 for a, b in zip(s, s[1:] + [len(k)])]; list_kadrov(d, "telefon", [k[i] for i in ser], [t(i) for i in ser], 8, 160)
    for n, i in enumerate(ser): sp.run(["ffmpeg", "-v", "error", "-y", "-ss", str(i / fps), "-i", str(f), "-frames:v", "1", "-q:v", "2", str(d / f"plan-{n + 1:02d}.jpg")], check=True)
    z["sha"] = hashlib.sha256(Path(f).read_bytes()).hexdigest(); z["pretenzii"] = pretenzii(z); (d / "zamer.json").write_text(json.dumps(z, ensure_ascii=False, indent=1), encoding="utf-8")
    print(d); print(json.dumps({q: w for q, w in z.items() if q not in ("sha", "pretenzii")}, ensure_ascii=False)); print("\n".join("! " + p for p in z["pretenzii"]) or "замеры чистые")


def itog():
    bed = [f"нет {p}: {o}" for p, o in (("docs/research/moy-razbor.md", "твой разбор Histoire TOI по планам"), ("docs/plans/ponyal.md", "восемь строк")) if not (KOREN / p).exists() or (KOREN / p).stat().st_size < 600]
    vv = sorted(KADRY.glob("v*"), key=lambda p: int(p.name[1:])); f = next(iter(sorted(VYPUSK.glob("v*/first-minute.mp4"), reverse=True)), None)
    if len(vv) < PROHODOV: bed.append(f"проходов {len(vv)}, нужно не меньше {PROHODOV}")
    if not f: bed.append("нет release/v…/first-minute.mp4")
    else:
        bed += [f"рядом с роликом нет {n}" for n in ("cover.jpg", "otchet.md") if not (f.parent / n).exists()]
        if vv and json.loads((vv[-1] / "zamer.json").read_text(encoding="utf-8"))["sha"] != hashlib.sha256(f.read_bytes()).hexdigest(): bed.append(f"в release лежит не последний проверенный ролик {vv[-1].name}")
    if vv:
        bed += json.loads((vv[-1] / "zamer.json").read_text(encoding="utf-8"))["pretenzii"]
        for imya, horosho in (("priemka", "prinyata"), ("zritel", "smotryu do konca")):
            for v in dict.fromkeys((vv[0], vv[-1])):
                p = v / f"{imya}.json"
                if not p.exists(): bed.append(f"{v.name}: нет отзыва {imya}.json"); continue
                o = json.loads(p.read_text(encoding="utf-8")); df = o.get("defekty", []); b = list(o.get("bally", {}).values())
                if v == vv[0] and len(vv) > 1:
                    if len(df) < 5: bed.append(f"{v.name}: {imya} нашёл {len(df)} дефектов, в первом проходе нужно не меньше 5")
                elif o.get("itog") != horosho or any(x.get("vazhnost") in ("A", "B", "А", "В") for x in df): bed.append(f"{v.name}: {imya} не принял")
                elif imya == "priemka" and (len(b) != 5 or min(b) < 3 or sum(b) < BALL): bed.append(f"{v.name}: оценки {b}, нужно не меньше {BALL} из 20 и ни одной ниже 3")
    print("ГОТОВО" if not bed else "НЕ ГОТОВО\n" + "\n".join("- " + b for b in bed)); sys.exit(bool(bed))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["listy"] and len(a) == 2: listy(a[1])
    elif a == ["itog"]: itog()
    else: print(__doc__); sys.exit(2)
