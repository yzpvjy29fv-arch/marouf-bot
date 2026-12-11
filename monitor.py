import os, sys, json, re, datetime as dt
import requests
from bs4 import BeautifulSoup

STATE_FILE = "state.json"
CAREERS_URL = "https://maroufcoffee.com/ar/%d8%a7%d9%84%d9%88%d8%b8%d8%a7%d8%a6%d9%81/"
IG_USER = "maroufcoffeeofficial"
JOB_RE = re.compile(
    r"مطلوب|توظيف|التوظيف|فرص عمل|فرصة عمل|وظائف|وظيفة|شاغر|انضم|انضمام|"
    r"للتقديم|سيرة ذاتية|cv|hiring|we're hiring|we are hiring|join our team|careers|vacanc",
    re.I,
)
PHONE = os.environ.get("CALLMEBOT_PHONE")
APIKEY = os.environ.get("CALLMEBOT_APIKEY")


def load():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {"init": False, "ig_seen": [], "careers_lines": [], "log": [], "failures": []}


def save(st):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


def send(text):
    print("SEND:", text[:200])
    if not (PHONE and APIKEY):
        print("!! CALLMEBOT_PHONE / CALLMEBOT_APIKEY not set")
        return
    try:
        r = requests.get(
            "https://api.callmebot.com/whatsapp.php",
            params={"phone": PHONE, "text": text[:1500], "apikey": APIKEY},
            timeout=30,
        )
        print("callmebot:", r.status_code)
    except Exception as e:
        print("send failed:", e)


def now():
    return dt.datetime.utcnow() + dt.timedelta(hours=3)


def check_careers(st):
    r = requests.get(CAREERS_URL, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    for t in soup(["script", "style", "nav", "footer", "header"]):
        t.decompose()
    lines = [l.strip() for l in soup.get_text("\n").split("\n") if len(l.strip()) > 3]
    old = set(st["careers_lines"])
    new = [l for l in lines if l not in old]
    st["careers_lines"] = lines
    if new and st["init"]:
        body = "\n".join(new)[:900]
        send(f"🚨 تغيير بصفحة الوظائف الرسمية\n{body}\n{CAREERS_URL}")
        st["log"].append({"t": str(now()), "src": "careers", "job": True, "text": body[:200], "url": CAREERS_URL})


def check_instagram(st):
    import instaloader
    L = instaloader.Instaloader(quiet=True, download_pictures=False, download_videos=False,
                                download_video_thumbnails=False, save_metadata=False)
    prof = instaloader.Profile.from_username(L.context, IG_USER)
    for i, p in enumerate(prof.get_posts()):
        if i >= 6:
            break
        if p.shortcode in st["ig_seen"]:
            continue
        st["ig_seen"].append(p.shortcode)
        if not st["init"]:
            continue
        cap = p.caption or "(بدون نص)"
        job = bool(JOB_RE.search(cap))
        url = f"https://www.instagram.com/p/{p.shortcode}/"
        head = "🚨💼 إعلان توظيف محتمل" if job else "📸 منشور جديد"
        send(f"{head} - انستغرام\n{p.date_utc + dt.timedelta(hours=3)}\n{cap[:700]}\n{url}")
        st["log"].append({"t": str(now()), "src": "instagram", "job": job, "text": cap[:200], "url": url})
    st["ig_seen"] = st["ig_seen"][-100:]


def report(st):
    today = str(now().date())
    items = [x for x in st["log"] if x["t"].startswith(today)]
    jobs = [x for x in items if x["job"]]
    msg = f"📋 تقرير بن معروف {today}\nمنشورات/تغييرات: {len(items)}\nفرص توظيف: {len(jobs)}\n"
    for x in items[:10]:
        msg += f"\n- [{x['src']}] {x['text'][:80]}\n{x['url']}"
    fails = [f for f in st["failures"] if f.startswith(today)]
    if fails:
        msg += f"\n\n⚠️ تعذر الفحص {len(fails)} مرة اليوم"
    send(msg)
    st["log"] = [x for x in st["log"] if not x["t"].startswith(today)]
    st["failures"] = []


def main():
    st = load()
    if len(sys.argv) > 1 and sys.argv[1] == "report":
        report(st)
        save(st)
        return
    for name, fn in (("careers", check_careers), ("instagram", check_instagram)):
        try:
            fn(st)
        except Exception as e:
            print(f"{name} failed:", e)
            st["failures"].append(f"{now()} {name}: {str(e)[:80]}")
    if not st["init"]:
        st["init"] = True
        send("✅ بوت بن معروف اشتغل. من هلأ رح توصلك المنشورات الجديدة.")
    save(st)


if __name__ == "__main__":
    main()
