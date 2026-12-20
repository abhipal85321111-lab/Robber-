# app.py - ROBBER - By Abhishek Pal - Elexara Labs
# PART 1/80 - Neenv
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import sqlite3, requests, re, os, urllib.parse, math, time, threading, json, random, gzip
from datetime import datetime, date
from collections import Counter, deque
import xml.etree.ElementTree as ET

app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", BASE_DIR)
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.environ.get("DB_PATH", os.path.join(DATA_DIR, "robber.db"))
CONSOLE_KEY = os.environ.get("CONSOLE_KEY", "")

frontier = deque()
visited = set()
crawler_running = False
stats_live = {"robot_abhi": "", "last_active": ""}

def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("""CREATE TABLE IF NOT EXISTS pages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT, url TEXT UNIQUE, text TEXT, created_at TEXT,
        thumbnail TEXT DEFAULT '', photos TEXT DEFAULT '',
        videos TEXT DEFAULT '', pagerank REAL DEFAULT 0.15)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS index_table (
        word TEXT, page_id INTEGER, count INTEGER,
        in_title INTEGER DEFAULT 0)""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_word ON index_table(word)")
    conn.execute("""CREATE TABLE IF NOT EXISTS search_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query TEXT, results INTEGER, created_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS frontier_table (
        url TEXT UNIQUE, added_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS companies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT, address TEXT, about TEXT, photo TEXT,
        link TEXT, phone TEXT, created_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS daily_stats (
        day TEXT PRIMARY KEY, crawled INTEGER DEFAULT 0, last_url TEXT)""")
    conn.commit()
    return conn

# ===== PART 1 KHATAM =====
# ===== PART 2/80 - Seed URL =====
SEED_DOMAINS = """bbc.com ndtv.com thehindu.com indianexpress.com hindustantimes.com aajtak.in amarujala.com bhaskar.com jagran.com livehindustan.com cnn.com reuters.com aljazeera.com news18.com abplive.com indiatv.in patrika.com wikihow.com britannica.com khanacademy.org geeksforgeeks.org w3schools.com stackoverflow.com github.com medium.com quora.com reddit.com techcrunch.com theverge.com gadgets360.com gsmarena.com 91mobiles.com cricbuzz.com espncricinfo.com icc-cricket.com bcci.tv fifa.com olympics.com moneycontrol.com bseindia.com nseindia.com investing.com forbes.com livemint.com nasa.gov isro.gov.in sciencedaily.com nature.com who.int pib.gov.in irctc.co.in amazon.in flipkart.com myntra.com olx.in zomato.com swiggy.com makemytrip.com naukri.com linkedin.com indeed.com imdb.com goodreads.com ted.com coursera.org udemy.com healthline.com webmd.com carwale.com bikedekho.com housing.com magicbricks.com pinterest.com unsplash.com pexels.com weather.com bookmyshow.com spotify.com gaana.com sarkariresult.com freejobalert.com testbook.com unacademy.com byjus.com vedantu.com adda247.com theprint.in thewire.in scroll.in firstpost.com deccanherald.com telegraphindia.com tribuneindia.com dnaindia.com outlookindia.com""".split()

SEED_URLS = [
    "https://en.wikipedia.org/wiki/Main_Page",
    "https://hi.wikipedia.org/wiki/Main_Page",
    "https://timesofindia.indiatimes.com",
    "https://zeenews.india.com",
]
for d in SEED_DOMAINS:
    SEED_URLS.append("https://www." + d)
SEED_URLS = list(dict.fromkeys(SEED_URLS))

# ===== PART 2 KHATAM =====
# ===== PART 3/80 - Robots + Sitemap =====
def sitemaps_from_robots(site):
    base = f"{urllib.parse.urlparse(site).scheme}://{urllib.parse.urlparse(site).netloc}"
    found = []
    try:
        r = requests.get(base + "/robots.txt", timeout=8,
                         headers={"User-Agent": "RobberBot/1.0 - By Abhishek Pal"})
        if r.status_code == 200:
            for line in r.text.splitlines():
                if line.lower().strip().startswith("sitemap:"):
                    sm = line.split(":", 1)[1].strip()
                    if sm:
                        found.append(sm)
    except:
        pass
    if not found:
        found = [base + "/sitemap.xml"]
    return found

def fetch_sitemap(sm, depth=0):
    if depth > 2:
        return
    try:
        r = requests.get(sm, timeout=20,
                         headers={"User-Agent": "RobberBot/1.0 - By Abhishek Pal"})
        if r.status_code != 200:
            return
        content = gzip.decompress(r.content) if r.content[:2] == b'\x1f\x8b' else r.content
        text = content.decode('utf-8', errors='ignore')
        for u in re.findall(r'<loc>(https?://[^<]+)</loc>', text):
            u = u.strip()
            if u.endswith(".xml"):
                threading.Thread(target=fetch_sitemap, args=(u, depth + 1), daemon=True).start()
            elif u not in visited and len(frontier) < 50000:
                frontier.append(u)
    except Exception as e:
        print("Sitemap Error:", e)

# ===== PART 3 KHATAM =====
# ===== PART 4/80 - Crawler =====
STOP = {"the","is","are","and","or","a","an","in","on","at","to","of","for","with","by","ka","ki","ke","me","mai","ko","se","par","aur","hai"}

def strip_tags(s):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s or '')).strip()

def indexer(pid, title, text):
    conn = get_db()
    try:
        conn.execute("DELETE FROM index_table WHERE page_id=?", (pid,))
        title_words = set(re.findall(r'\w+', (title or "").lower()))
        words = [w for w in re.findall(r'\w+', (text or "").lower())
                 if len(w) > 2 and w not in STOP]
        for word, cnt in Counter(words).items():
            conn.execute("INSERT INTO index_table VALUES (?,?,?,?)",
                         (word, pid, cnt, 1 if word in title_words else 0))
        conn.commit()
    finally:
        conn.close()

def crawl_page(url):
    try:
        if url.endswith(".xml"):
            return None
        r = requests.get(url, timeout=15,
                         headers={"User-Agent": "RobberBot/1.0 - By Abhishek Pal"})
        if r.status_code != 200:
            return None
        html = r.text
        m = re.search(r'<title>(.*?)</title>', html, re.I | re.S)
        title = strip_tags(m.group(1))[:200] if m else url
        base = f"{urllib.parse.urlparse(url).scheme}://{urllib.parse.urlparse(url).netloc}"
        photos = []
        for im in re.findall(r'property=["\']og:image["\'] content=["\']([^"\']+)["\']', html) + \
                  re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html):
            if any(x in im.lower() for x in [".svg", "logo", "icon", "pixel", "blank"]):
                continue
            if im.startswith("//"):
                im = "https:" + im
            elif im.startswith("/"):
                im = base + im
            if im.startswith("http") and im not in photos:
                photos.append(im)
            if len(photos) >= 10:
                break
        videos = [f"https://www.youtube.com/watch?v={y}"
                  for y in re.findall(r'youtube\.com/embed/([^"/?&]+)', html)[:3]]
        text = re.sub(r'<script.*?</script>', ' ', html, flags=re.S | re.I)
        text = re.sub(r'<style.*?</style>', ' ', text, flags=re.S | re.I)
        text = strip_tags(text)[:10000]
        if len(text) < 100:
            text = title + " " + url
        links = []
        for full in re.findall(r'href=["\'](https?://[^"\']+)["\']', html):
            if any(x in full.lower() for x in [".jpg", ".png", ".pdf", ".css", ".js", ".svg", ".mp4", ".xml", ".zip"]):
                continue
            if any(x in full for x in ["facebook.com", "instagram.com", "twitter.com", "google.com/search"]):
                continue
            full = full.split("#")[0]
            if len(full) < 300 and full not in links:
                links.append(full)
            if len(links) >= 200:
                break
        random.shuffle(links)
        return {"title": title, "url": url, "text": text, "links": links[:100],
                "photos": photos, "videos": videos,
                "thumbnail": photos[0] if photos else ""}
    except Exception as e:
        print("Crawler Error:", e)
        return None

def add_page(url):
    if url in visited:
        return None
    visited.add(url)
    data = crawl_page(url)
    if not data:
        visited.discard(url)
        return None
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    stats_live.update({"robot_abhi": url, "last_active": now})
    conn = get_db()
    try:
        conn.execute("""INSERT OR REPLACE INTO pages
            (title,url,text,created_at,thumbnail,photos,videos)
            VALUES (?,?,?,?,?,?,?)""",
            (data["title"], url, data["text"], now, data["thumbnail"],
             json.dumps(data["photos"]), json.dumps(data["videos"])))
        pid = conn.execute("SELECT id FROM pages WHERE url=?", (url,)).fetchone()[0]
        conn.execute("""INSERT INTO daily_stats VALUES (?,?,?)
            ON CONFLICT(day) DO UPDATE SET crawled=crawled+1, last_url=excluded.last_url""",
            (date.today().isoformat(), 1, url))
        for link in data["links"]:
            if link not in visited and len(frontier) < 50000:
                frontier.append(link)
                conn.execute("INSERT OR IGNORE INTO frontier_table VALUES (?,?)", (link, now))
        conn.execute("DELETE FROM frontier_table WHERE url=?", (url,))
        conn.commit()
    finally:
        conn.close()
    indexer(pid, data["title"], data["title"] + " " + data["text"])
    return {"id": pid, "title": data["title"], "url": url}

# ===== PART 4 KHATAM =====
# ===== PART 5/80 - Crawler Loop =====
def crawler_loop():
    global crawler_running
    crawler_running = True
    print("ROBBER CRAWLER START, SEED:", len(SEED_URLS))

    conn = get_db()
    for (u,) in conn.execute("SELECT url FROM pages").fetchall():
        visited.add(u)
    for (u,) in conn.execute("SELECT url FROM frontier_table LIMIT 10000").fetchall():
        if u not in visited:
            frontier.append(u)
    conn.close()

    for seed in SEED_URLS:
        if seed not in visited:
            frontier.append(seed)

    for d in SEED_DOMAINS[:30]:
        for sm in sitemaps_from_robots("https://www." + d):
            threading.Thread(target=fetch_sitemap, args=(sm, 0), daemon=True).start()

    while True:
        try:
            if not frontier:
                for s in SEED_URLS:
                    frontier.append(s)
            url = frontier.popleft()
            if url not in visited:
                add_page(url)
            time.sleep(0.2)
        except Exception as e:
            print("Loop Error:", e)
            time.sleep(5)

threading.Thread(target=lambda: (time.sleep(5), crawler_loop()), daemon=True).start()

# ===== PART 5 KHATAM =====
# ===== PART 6/80 - Hinglish =====
HINGLISH = {
    "kya hai": "", "kaise": "how", "kab": "when", "kahan": "where",
    "kaun": "who", "kyu": "why", "kyun": "why", "roshni": "light",
    "bijli": "electricity", "paani": "water", "ped": "plant",
    "prithvi": "earth", "chand": "moon", "suraj": "sun",
    "sona": "gold", "mausam": "weather", "khabar": "news",
    "daam": "price", "batao": "", "kya": "", "hai": "",
    "ka": "", "ki": "", "ke": "", "me": "", "mai": "",
    "ko": "", "se": "", "par": "", "bhai": ""
}

SYN = {
    "suraj": ["sun", "light"], "sun": ["suraj"],
    "chand": ["moon"], "moon": ["chand"],
    "paani": ["water"], "water": ["paani"],
    "bijli": ["electricity"], "gold": ["sona"], "sona": ["gold"],
    "cricket": ["ipl", "match"], "news": ["khabar"],
    "weather": ["mausam"], "owner": ["abhishek", "pal", "founder"],
    "abhishek": ["owner", "founder"]
}

def clean_query(q):
    q = q.lower().strip()
    for ph, rep in HINGLISH.items():
        if " " in ph:
            q = q.replace(ph, " " + rep + " ")
    out = []
    for w in re.findall(r'\w+', q):
        if w in HINGLISH:
            if HINGLISH[w]:
                out.append(HINGLISH[w])
        else:
            out.append(w)
    return " ".join(out) if out else q

def expand(words):
    out = list(words)
    for w in words:
        out.extend(SYN.get(w, []))
    return list(set(out))

def snippet_of(text, words):
    low = (text or "").lower()
    for w in words:
        i = low.find(w)
        if i != -1:
            return text[max(0, i - 150):i + 550]
    return (text or "")[:650]

# ===== PART 6 KHATAM =====
# ===== PART 7/80 - Search Engine =====
def engine_search(q, page=1, top_k=10):
    cq = clean_query(q)
    words = [w for w in re.findall(r'\w+', cq) if len(w) > 2]
    if not words:
        return [], cq, 0, None
    exp = expand(words)
    conn = get_db()
    scores = {}
    try:
        total = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0] or 1
        for word in exp:
            df = conn.execute(
                "SELECT COUNT(DISTINCT page_id) FROM index_table WHERE word=?",
                (word,)).fetchone()[0] or 1
            idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
            rows = conn.execute(
                "SELECT page_id, count, in_title FROM index_table WHERE word=?",
                (word,)).fetchall()
            for pid, cnt, in_title in rows:
                s = idf * ((cnt * 2.5) / (cnt + 1.5)) * 100
                if in_title:
                    s += 200
                if word not in words:
                    s *= 0.5
                scores[pid] = scores.get(pid, 0) + s

        total_found = len(scores)
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        pids = [p for p, _ in ranked[(page - 1) * top_k:page * top_k]]

        results = []
        knowledge = None
        for pid in pids:
            row = conn.execute(
                """SELECT title,url,text,created_at,thumbnail,photos,videos,pagerank
                   FROM pages WHERE id=?""", (pid,)).fetchone()
            if not row:
                continue
            title, url, text, created, thumb, photos_j, videos_j, pr = row
            try:
                photos = json.loads(photos_j) if photos_j else []
            except:
                photos = []
            try:
                videos = json.loads(videos_j) if videos_j else []
            except:
                videos = []
            domain = urllib.parse.urlparse(url).netloc if url.startswith("http") else url
            score = scores[pid] + (pr or 0.15) * 500
            if cq in ((title or "") + " " + (text or "")).lower():
                score += 1000
            photo = thumb or (photos[0] if photos else "")
            item = {
                "title": title, "url": url, "domain": domain,
                "displayLink": domain, "breadcrumb": domain,
                "favicon": f"https://www.google.com/s2/favicons?domain={domain}&sz=32",
                "snippet": snippet_of(text, words),
                "score": round(score, 2),
                "photo": photo, "thumbnail": photo,
                "photos": photos, "videos": videos,
                "created_at": created
            }
            if knowledge is None:
                knowledge = {"title": title, "subtitle": domain,
                             "description": (text or "")[:500],
                             "image": photo, "url": url, "domain": domain}
            results.append(item)
        results = sorted(results, key=lambda x: x["score"], reverse=True)
        return results, cq, total_found, knowledge
    finally:
        conn.close()

# ===== PART 7 KHATAM =====
# ===== PART 8/80 - Search API =====
@app.route('/api/search')
def search():
    q = (request.args.get('q') or request.args.get('query') or '').strip()
    if not q:
        return jsonify({"error": "Kuch likho!", "results": []})
    try:
        page = max(1, int(request.args.get('page', 1)))
    except:
        page = 1

    t0 = time.time()
    results, cq, total, knowledge = engine_search(q, page)

    if len(results) < 3:
        try:
            r = requests.get(
                "https://en.wikipedia.org/w/api.php",
                params={"action": "query", "list": "search",
                        "srsearch": q, "srlimit": 8, "format": "json"},
                timeout=10, headers={"User-Agent": "RobberBot/1.0"})
            for it in r.json().get("query", {}).get("search", []):
                url = "https://en.wikipedia.org/wiki/" + \
                      urllib.parse.quote(it["title"].replace(" ", "_"))
                results.append({
                    "title": it["title"], "url": url,
                    "domain": "en.wikipedia.org",
                    "snippet": strip_tags(it.get("snippet", "")),
                    "photo": "", "thumbnail": "", "photos": [], "videos": []
                })
                if url not in visited:
                    frontier.append(url)
            total = max(total, len(results))
            if not knowledge and results:
                knowledge = {"title": results[0]["title"],
                             "subtitle": "en.wikipedia.org",
                             "description": results[0]["snippet"],
                             "image": "", "url": results[0]["url"],
                             "domain": "en.wikipedia.org"}
        except:
            pass

    try:
        conn = get_db()
        conn.execute("INSERT INTO search_log VALUES (NULL,?,?,?)",
                     (q, len(results), str(datetime.now())))
        conn.commit()
        conn.close()
    except:
        pass

    return jsonify({
        "query": q, "clean_query": cq, "page": page,
        "total_found": total,
        "total_pages": math.ceil(total / 10) if total else 1,
        "search_time": round(time.time() - t0, 2),
        "knowledge_panel": knowledge,
        "items": results, "results": results,
        "answer": results[0]["snippet"] if results else "Crawler ghum raha hai!",
        "source": "ROBBER",
        "videos_list": [{"title": q + " - YouTube",
                         "url": "https://www.youtube.com/results?search_query=" + urllib.parse.quote(q)}]
    })

# ===== PART 8 KHATAM =====
# ===== PART 9/80 - Discover News =====
_news = {"time": 0, "items": []}

def fetch_today_news():
    if time.time() - _news["time"] < 1800 and _news["items"]:
        return _news["items"]
    items = []
    try:
        r = requests.get(
            "https://news.google.com/rss?hl=hi&gl=IN&ceid=IN:hi",
            timeout=15, headers={"User-Agent": "RobberBot/1.0"})
        root = ET.fromstring(r.content)
        for it in root.findall(".//item")[:15]:
            title = it.findtext("title") or ""
            link = it.findtext("link") or ""
            pub = it.findtext("pubDate") or ""
            img = f"https://picsum.photos/seed/{urllib.parse.quote(title[:30])}/600/300"
            items.append({
                "title": title, "url": link, "snippet": pub,
                "photo": img, "thumbnail": img, "created_at": pub
            })
            if link and link not in visited and len(frontier) < 50000:
                frontier.append(link)
    except Exception as e:
        print("News Error:", e)
    if items:
        _news["time"] = time.time()
        _news["items"] = items
    return items

@app.route('/api/discover')
def api_discover():
    items = fetch_today_news()
    return jsonify({"discover": items, "results": items,
                    "items": items, "date": date.today().isoformat()})

@app.route('/api/news')
def api_news():
    items = fetch_today_news()
    return jsonify({"news": items, "results": items, "items": items})

# ===== PART 9 KHATAM =====
# ===== PART 10/80 - Site Chalu =====
@app.route('/sitemap.xml')
def sitemap_xml():
    conn = get_db()
    rows = conn.execute(
        "SELECT url,created_at FROM pages ORDER BY id DESC LIMIT 5000").fetchall()
    conn.close()
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for url, created in rows:
        xml += f"<url><loc>{url}</loc><lastmod>{str(created)[:10]}</lastmod></url>\n"
    xml += '</urlset>'
    return xml, 200, {'Content-Type': 'application/xml'}

@app.route('/robots.txt')
def robots_txt():
    return "User-agent: *\nAllow: /\nSitemap: /sitemap.xml\n", 200, \
           {'Content-Type': 'text/plain'}

@app.route('/health')
def health():
    return jsonify({"status": "OK", "engine": "ROBBER"})

@app.route('/')
def home():
    idx = os.path.join(BASE_DIR, 'index.html')
    if os.path.exists(idx):
        return send_file(idx)
    return '''<html><body style="text-align:center;padding-top:120px;font-family:Arial">
    <h1><span style="color:#FF2D2D">ROB</span>BER</h1>
    <p>Engine chal gaya dost. Ab index.html lagao.</p></body></html>'''
# ===== PART 11/80 - Spelling =====
_words_cache = {"time": 0, "words": []}

def all_index_words():
    if time.time() - _words_cache["time"] > 600 or not _words_cache["words"]:
        conn = get_db()
        try:
            rows = conn.execute(
                "SELECT DISTINCT word FROM index_table LIMIT 8000").fetchall()
            _words_cache["words"] = [r[0] for r in rows]
            _words_cache["time"] = time.time()
        finally:
            conn.close()
    return _words_cache["words"]

def did_you_mean(q):
    try:
        words = all_index_words()
        if not words:
            return ""
        fixed = []
        for w in re.findall(r'\w+', q.lower()):
            if len(w) <= 3 or w in words:
                fixed.append(w)
                continue
            best = w
            best_score = 0
            for aw in words:
                if abs(len(aw) - len(w)) > 2:
                    continue
                common = len(set(aw) & set(w))
                if common > best_score:
                    best_score = common
                    best = aw
            fixed.append(best if best_score >= len(w) - 1 else w)
        fq = " ".join(fixed)
        return fq if fq != q.lower() else ""
    except:
        return ""

@app.route('/api/spelling')
def api_spelling():
    q = (request.args.get('q') or '').strip()
    return jsonify({"query": q, "did_you_mean": did_you_mean(q)})

# ===== PART 11 KHATAM =====
# ===== PART 12/80 - Instant Answer =====
def instant_answer(q):
    t = q.lower().strip()

    m = re.search(r'([\d\.]+)\s*(?:ka|of)\s*([\d\.]+)\s*%', t)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return {"type": "calculator", "title": f"{a} ka {b}%",
                "answer": str(round(a * b / 100, 2))}

    if re.fullmatch(r'[\d\.\+\-\*\/\(\) ]+', t) and any(c in t for c in "+-*/"):
        try:
            ans = eval(t, {"__builtins__": {}}, {})
            return {"type": "calculator", "title": t,
                    "answer": str(round(ans, 4))}
        except:
            pass

    units = {("km", "mile"): 0.621371, ("mile", "km"): 1.60934,
             ("kg", "gram"): 1000, ("gram", "kg"): 0.001,
             ("meter", "feet"): 3.28084, ("feet", "meter"): 0.3048,
             ("liter", "ml"): 1000, ("ml", "liter"): 0.001}
    m = re.search(r'([\d\.]+)\s*(\w+)\s*(?:to|me|in)\s*(\w+)', t)
    if m and (m.group(2), m.group(3)) in units:
        a = float(m.group(1))
        f = units[(m.group(2), m.group(3))]
        return {"type": "unit", "title": f"{a} {m.group(2)}",
                "answer": f"{round(a * f, 4)} {m.group(3)}"}

    if any(w in t for w in ["aaj ki date", "today date", "aaj kya date"]):
        return {"type": "date", "title": "Aaj ki Date",
                "answer": date.today().strftime("%d %B %Y")}

    if any(w in t for w in ["time kya", "samay kya", "what is time"]):
        return {"type": "time", "title": "Abhi ka Time",
                "answer": datetime.now().strftime("%I:%M %p")}

    if "robber" in t and any(w in t for w in ["owner", "malik", "banaya", "founder"]):
        return {"type": "knowledge", "title": "ROBBER ke Founder",
                "answer": "Abhishek Pal, Elexara Labs, India"}

    return None

@app.route('/api/instant')
def api_instant():
    q = (request.args.get('q') or '').strip()
    return jsonify({"query": q, "instant": instant_answer(q)})

# ===== PART 12 KHATAM =====
# ===== PART 13/80 - Images =====
@app.route('/api/images')
def api_images():
    q = (request.args.get('q') or '').strip()
    if not q:
        return jsonify({"query": q, "images": [], "results": []})

    results, cq, total, _ = engine_search(q, 1, 20)
    imgs = []
    for r in results:
        for p in (r.get("photos") or []):
            imgs.append({"photo": p, "thumbnail": p,
                         "title": r["title"], "url": r["url"]})

    if not imgs:
        for i in range(1, 9):
            u = f"https://picsum.photos/seed/{urllib.parse.quote(q + str(i))}/500/350"
            imgs.append({"photo": u, "thumbnail": u, "title": q,
                         "url": "https://www.google.com/search?tbm=isch&q=" + urllib.parse.quote(q)})

    return jsonify({"query": q, "images": imgs[:20], "results": imgs[:20]})

# ===== PART 13 KHATAM =====
# ===== PART 14/80 - Videos =====
@app.route('/api/videos')
def api_videos():
    q = (request.args.get('q') or '').strip()
    if not q:
        return jsonify({"query": q, "videos": [], "results": []})

    results, cq, total, _ = engine_search(q, 1, 20)
    vids = []
    for r in results:
        u = r["url"]
        if any(s in u for s in ["youtube.com", "youtu.be", "vimeo.com",
                                "dailymotion.com", "instagram.com/reel"]):
            vids.append({"title": r["title"], "url": u,
                         "thumbnail": (r.get("photos") or [""])[0],
                         "domain": r.get("domain", ""), "snippet": r["snippet"]})

    if not vids:
        for r in results[:10]:
            vids.append({"title": r["title"], "url": r["url"],
                         "thumbnail": (r.get("photos") or [""])[0],
                         "domain": r.get("domain", ""), "snippet": r["snippet"]})

    return jsonify({"query": q, "videos": vids[:15], "results": vids[:15]})

# ===== PART 14 KHATAM =====
# ===== PART 15/80 - News =====
@app.route('/api/news')
def api_news():
    q = (request.args.get('q') or '').strip()
    lang = (request.args.get('lang') or 'hi').strip()
    results = []
    total = 0

    if q:
        rows, cq, total, _ = engine_search(q, 1, 20)
        for r in rows:
            if r.get("is_news") or r.get("published"):
                results.append(r)
        if not results:
            results = rows[:10]
    else:
        conn = get_db()
        try:
            rows = conn.execute("""
                SELECT url, title, snippet, domain, published, photos, views
                FROM pages WHERE is_news = 1 AND title != ''
                ORDER BY published DESC, id DESC LIMIT 30
            """).fetchall()
            for row in rows:
                results.append({
                    "url": row[0], "title": row[1], "snippet": row[2],
                    "domain": row[3], "published": row[4],
                    "photos": json.loads(row[5] or "[]"), "views": row[6],
                    "is_news": 1
                })
            total = len(results)
        finally:
            conn.close()

    return jsonify({"query": q, "lang": lang,
                    "total_results": total, "results": results})

# ===== PART 15 KHATAM =====
# ===== PART 16/80 - Knowledge Panel =====
def knowledge_panel(q, results):
    if not results:
        return None
    first = results[0]
    info = {
        "title": first["title"].split(" - ")[0].split(" | ")[0][:80],
        "description": first["snippet"][:350],
        "image": (first.get("photos") or [""])[0],
        "url": first["url"],
        "domain": first.get("domain", ""),
        "type": "Website"
    }
    d = first.get("domain", "")
    if "wikipedia" in d:
        info["type"] = "Wikipedia"
    elif any(s in d for s in ["ndtv", "aajtak", "bbc", "timesofindia"]):
        info["type"] = "News"
    elif "youtube" in d:
        info["type"] = "Video"
    elif "github" in d:
        info["type"] = "Code"
    return info

@app.route('/api/knowledge')
def api_knowledge():
    q = (request.args.get('q') or '').strip()
    if not q:
        return jsonify({"query": q, "knowledge": None})
    results, cq, total, _ = engine_search(q, 1, 5)
    return jsonify({"query": q, "knowledge": knowledge_panel(q, results)})

# ===== PART 16 KHATAM =====
# ===== PART 17/80 - Related Searches =====
def related_searches(q):
    q = q.strip()
    if not q:
        return []
    rel = [
        q + " news", q + " hindi me", q + " kya hai",
        q + " latest", q + " kaise kare", q + " price",
        q + " review", q + " wikipedia"
    ]
    try:
        conn = get_db()
        try:
            rows = conn.execute("""
                SELECT query FROM searches
                WHERE query LIKE ? AND query != ?
                GROUP BY query ORDER BY COUNT(*) DESC LIMIT 4
            """, ("%" + q.split()[0] + "%", q)).fetchall()
            for r in rows:
                if r[0] not in rel:
                    rel.insert(0, r[0])
        finally:
            conn.close()
    except:
        pass
    return rel[:8]

@app.route('/api/related')
def api_related():
    q = (request.args.get('q') or '').strip()
    return jsonify({"query": q, "related": related_searches(q)})

# ===== PART 17 KHATAM =====
# ===== PART 18/80 - People Also Ask =====
def people_also_ask(q, results):
    q = q.strip()
    if not q:
        return []
    qs = [
        f"{q} kya hai?",
        f"{q} kaise kare?",
        f"{q} ki latest news kya hai?",
        f"{q} ke baare me jankari kaha milegi?"
    ]
    paa = []
    for i, question in enumerate(qs):
        ans = ""
        url = ""
        if i < len(results):
            ans = results[i]["snippet"][:280]
            url = results[i]["url"]
        paa.append({"question": question, "answer": ans, "url": url})
    return paa

@app.route('/api/paa')
def api_paa():
    q = (request.args.get('q') or '').strip()
    if not q:
        return jsonify({"query": q, "paa": []})
    results, cq, total, _ = engine_search(q, 1, 5)
    return jsonify({"query": q, "paa": people_also_ask(q, results)})

# ===== PART 18 KHATAM =====
# ===== PART 19/80 - Trending =====
@app.route('/api/trending')
def api_trending():
    trends = []

    try:
        conn = get_db()
        try:
            rows = conn.execute("""
                SELECT query, COUNT(*) c FROM searches
                WHERE created_at >= datetime('now', '-1 day')
                GROUP BY query ORDER BY c DESC LIMIT 10
            """).fetchall()
            trends = [r[0] for r in rows]
        finally:
            conn.close()
    except:
        pass

    if len(trends) < 10:
        try:
            conn = get_db()
            try:
                rows = conn.execute("""
                    SELECT title FROM pages
                    WHERE is_news = 1 AND title != ''
                    ORDER BY published DESC, id DESC LIMIT 30
                """).fetchall()
                for r in rows:
                    t = r[0].split(" - ")[0].split(" | ")[0].strip()
                    if len(t) > 60:
                        t = t[:60]
                    if t and t not in trends:
                        trends.append(t)
                    if len(trends) >= 10:
                        break
            finally:
                conn.close()
        except:
            pass

    return jsonify({"trending": trends[:10]})

# ===== PART 19 KHATAM =====
# ===== PART 20/80 - Suggestions =====
@app.route('/api/suggest')
def api_suggest():
    q = (request.args.get('q') or '').strip().lower()
    if len(q) < 2:
        return jsonify({"query": q, "suggestions": []})

    sug = []

    try:
        conn = get_db()
        try:
            rows = conn.execute("""
                SELECT query, COUNT(*) c FROM searches
                WHERE query LIKE ?
                GROUP BY query ORDER BY c DESC LIMIT 6
            """, (q + "%",)).fetchall()
            sug = [r[0] for r in rows]

            if len(sug) < 6:
                rows = conn.execute("""
                    SELECT DISTINCT word FROM index_table
                    WHERE word LIKE ? LIMIT 10
                """, (q + "%",)).fetchall()
                for r in rows:
                    w = r[0]
                    if w not in sug:
                        sug.append(w)
                    if len(sug) >= 8:
                        break
        finally:
            conn.close()
    except:
        pass

    return jsonify({"query": q, "suggestions": sug[:8]})

# ===== PART 20 KHATAM =====
# ===== PART 21/80 - History =====
@app.route('/api/history')
def api_history():
    limit = request.args.get('limit', 30, type=int)
    items = []
    try:
        conn = get_db()
        try:
            rows = conn.execute("""
                SELECT query, COUNT(*) c, MAX(created_at) last_time
                FROM searches
                GROUP BY query
                ORDER BY last_time DESC LIMIT ?
            """, (limit,)).fetchall()
            for r in rows:
                items.append({"query": r[0], "count": r[1], "time": r[2]})
        finally:
            conn.close()
    except:
        pass
    return jsonify({"history": items})

@app.route('/api/history/clear', methods=['POST'])
def api_history_clear():
    try:
        conn = get_db()
        try:
            conn.execute("DELETE FROM searches")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})

# ===== PART 21 KHATAM =====
# ===== PART 22/80 - Click Tracking =====
@app.route('/api/click', methods=['POST'])
def api_click():
    data = request.get_json(silent=True) or {}
    url = (data.get('url') or request.args.get('url') or '').strip()
    q = (data.get('q') or request.args.get('q') or '').strip()
    if not url:
        return jsonify({"ok": False})

    try:
        conn = get_db()
        try:
            conn.execute(
                "UPDATE pages SET views = views + 1 WHERE url = ?", (url,))
            conn.commit()
        finally:
            conn.close()
    except:
        pass

    return jsonify({"ok": True, "url": url, "query": q})

# ===== PART 22 KHATAM =====
# ===== PART 23/80 - Stats =====
@app.route('/api/stats')
def api_stats():
    stats = {"pages": 0, "news": 0, "words": 0, "searches": 0,
             "domains": 0, "crawler_running": crawler_running,
             "engine": "ROBBER", "founder": "Abhishek Pal"}
    try:
        conn = get_db()
        try:
            stats["pages"] = conn.execute(
                "SELECT COUNT(*) FROM pages").fetchone()[0]
            stats["news"] = conn.execute(
                "SELECT COUNT(*) FROM pages WHERE is_news = 1").fetchone()[0]
            stats["words"] = conn.execute(
                "SELECT COUNT(*) FROM index_table").fetchone()[0]
            stats["searches"] = conn.execute(
                "SELECT COUNT(*) FROM searches").fetchone()[0]
            stats["domains"] = conn.execute(
                "SELECT COUNT(DISTINCT domain) FROM pages").fetchone()[0]
        finally:
            conn.close()
    except Exception as e:
        stats["error"] = str(e)
    return jsonify(stats)

# ===== PART 23 KHATAM =====
# ===== PART 24/80 - Health =====
@app.route('/health')
def health():
    return jsonify({"status": "ok", "engine": "ROBBER",
                    "crawler_running": crawler_running,
                    "time": datetime.now().isoformat()})

@app.route('/ping')
def ping():
    return "pong"

@app.route('/robots.txt')
def robots_txt():
    return Response(
        "User-agent: *\nAllow: /\nSitemap: /sitemap.xml\n",
        mimetype="text/plain")

# ===== PART 24 KHATAM =====
# ===== PART 25/80 - Sitemap =====
@app.route('/sitemap.xml')
def sitemap_xml():
    base = request.host_url.rstrip('/')
    urls = ["/", "/?tab=news", "/?tab=images", "/?tab=videos"]
    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        xml.append(f"<url><loc>{base}{u}</loc>"
                   f"<lastmod>{date.today().isoformat()}</lastmod></url>")
    xml.append("</urlset>")
    return Response("\n".join(xml), mimetype="application/xml")

# ===== PART 25 KHATAM =====
# ===== PART 26/80 - Weather =====
@app.route('/api/weather')
def api_weather():
    city = (request.args.get('city') or 'Delhi').strip()
    try:
        geo_url = ("https://geocoding-api.open-meteo.com/v1/search?name="
                   + urllib.parse.quote(city) + "&count=1&language=en")
        req = urllib.request.Request(geo_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            geo = json.loads(r.read().decode())
        if not geo.get("results"):
            return jsonify({"city": city, "error": "city nahi mili"})
        place = geo["results"][0]
        lat, lon = place["latitude"], place["longitude"]

        w_url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}"
                 f"&longitude={lon}&current=temperature_2m,relative_humidity_2m,"
                 f"weather_code,wind_speed_10m&timezone=Asia%2FKolkata")
        req = urllib.request.Request(w_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            w = json.loads(r.read().decode())
        cur = w.get("current", {})
        return jsonify({
            "city": place["name"], "state": place.get("admin1", ""),
            "temp": cur.get("temperature_2m"),
            "humidity": cur.get("relative_humidity_2m"),
            "wind": cur.get("wind_speed_10m"),
            "code": cur.get("weather_code")
        })
    except Exception as e:
        return jsonify({"city": city, "error": str(e)})

# ===== PART 26 KHATAM =====
# ===== PART 27/80 - Currency =====
@app.route('/api/currency')
def api_currency():
    amount = request.args.get('amount', 1, type=float)
    frm = (request.args.get('from') or 'USD').strip().upper()
    to = (request.args.get('to') or 'INR').strip().upper()
    try:
        url = f"https://api.exchangerate-api.com/v4/latest/{frm}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode())
        rate = data.get("rates", {}).get(to)
        if not rate:
            return jsonify({"error": "currency nahi mili"})
        return jsonify({
            "amount": amount, "from": frm, "to": to,
            "rate": rate, "result": round(amount * rate, 2),
            "date": data.get("date", "")
        })
    except Exception as e:
        return jsonify({"error": str(e)})

# ===== PART 27 KHATAM =====
# ===== PART 28/80 - Translate =====
@app.route('/api/translate')
def api_translate():
    text = (request.args.get('text') or '').strip()
    to = (request.args.get('to') or 'hi').strip()
    frm = (request.args.get('from') or 'en').strip()
    if not text:
        return jsonify({"error": "text khali hai"})
    try:
        url = ("https://api.mymemory.translated.net/get?q="
               + urllib.parse.quote(text)
               + f"&langpair={frm}|{to}")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode())
        translated = data.get("responseData", {}).get("translatedText", "")
        return jsonify({"text": text, "from": frm, "to": to,
                        "translated": translated})
    except Exception as e:
        return jsonify({"error": str(e)})

# ===== PART 28 KHATAM =====
# ===== PART 29/80 - Dictionary =====
@app.route('/api/dictionary')
def api_dictionary():
    word = (request.args.get('word') or '').strip().lower()
    if not word:
        return jsonify({"error": "word khali hai"})
    try:
        url = "https://api.dictionaryapi.dev/api/v2/entries/en/" + urllib.parse.quote(word)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode())
        entry = data[0]
        meanings = []
        for m in entry.get("meanings", [])[:3]:
            defs = m.get("definitions", [])
            if defs:
                meanings.append({
                    "type": m.get("partOfSpeech", ""),
                    "meaning": defs[0].get("definition", ""),
                    "example": defs[0].get("example", "")
                })
        return jsonify({"word": word,
                        "phonetic": entry.get("phonetic", ""),
                        "meanings": meanings})
    except Exception as e:
        return jsonify({"word": word, "error": "matlab nahi mila"})

# ===== PART 29 KHATAM =====
# ===== PART 30/80 - Wikipedia =====
@app.route('/api/wiki')
def api_wiki():
    q = (request.args.get('q') or '').strip()
    lang = (request.args.get('lang') or 'en').strip()
    if not q:
        return jsonify({"error": "query khali hai"})
    try:
        title = urllib.parse.quote(q.replace(" ", "_"))
        url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{title}"
        req = urllib.request.Request(url, headers={"User-Agent": "ROBBER/1.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode())
        return jsonify({
            "title": data.get("title", q),
            "description": data.get("description", ""),
            "extract": data.get("extract", ""),
            "image": (data.get("thumbnail") or {}).get("source", ""),
            "url": (data.get("content_urls", {}).get("desktop") or {}).get("page", "")
        })
    except Exception as e:
        return jsonify({"query": q, "error": "wikipedia pe nahi mila"})

# ===== PART 30 KHATAM =====
# ===== PART 31/80 - SafeSearch =====
BLOCKED_WORDS = ["porn", "xxx", "adult video", "sex video",
                 "nude", "escort", "casino bonus"]

def is_safe(text):
    t = (text or "").lower()
    return not any(w in t for w in BLOCKED_WORDS)

def filter_safe(results):
    return [r for r in results
            if is_safe(r.get("title", "") + " " + r.get("snippet", "")
                       + " " + r.get("url", ""))]

@app.route('/api/safesearch')
def api_safesearch():
    q = (request.args.get('q') or '').strip()
    return jsonify({"query": q, "safe": is_safe(q)})

# ===== PART 31 KHATAM =====
# ===== PART 32/80 - Time Filter =====
def time_filter(results, period):
    if not period or period == "any":
        return results
    days = {"day": 1, "week": 7, "month": 30, "year": 365}.get(period)
    if not days:
        return results
    limit = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    fresh = [r for r in results
             if (r.get("published") or "")[:10] >= limit]
    return fresh if fresh else results

@app.route('/api/filter')
def api_filter():
    q = (request.args.get('q') or '').strip()
    period = (request.args.get('time') or 'any').strip()
    if not q:
        return jsonify({"query": q, "results": []})
    results, cq, total, _ = engine_search(q, 1, 20)
    results = time_filter(results, period)
    return jsonify({"query": q, "time": period,
                    "total_results": len(results), "results": results})

# ===== PART 32 KHATAM =====
# ===== PART 33/80 - Language Filter =====
HINDI_DOMAINS = ["aajtak", "ndtv.in", "amarujala", "jagran",
                 "bhaskar", "patrika", "zeenews", "abplive",
                 "news18", "tv9", "prabhatkhabar", "livehindustan"]

def detect_lang(text, domain=""):
    if re.search(r'[\u0900-\u097F]', text or ""):
        return "hi"
    if any(d in (domain or "") for d in HINDI_DOMAINS):
        return "hi"
    return "en"

def lang_filter(results, lang):
    if not lang or lang == "any":
        return results
    picked = [r for r in results
              if detect_lang(r.get("title", "") + r.get("snippet", ""),
                             r.get("domain", "")) == lang]
    return picked if picked else results

@app.route('/api/langfilter')
def api_langfilter():
    q = (request.args.get('q') or '').strip()
    lang = (request.args.get('lang') or 'any').strip()
    if not q:
        return jsonify({"query": q, "results": []})
    results, cq, total, _ = engine_search(q, 1, 20)
    results = lang_filter(results, lang)
    return jsonify({"query": q, "lang": lang,
                    "total_results": len(results), "results": results})

# ===== PART 33 KHATAM =====
# ===== PART 34/80 - Pagination =====
@app.route('/api/page')
def api_page():
    q = (request.args.get('q') or '').strip()
    page = request.args.get('page', 1, type=int)
    if page < 1:
        page = 1
    if not q:
        return jsonify({"query": q, "page": page, "results": []})

    results, cq, total, _ = engine_search(q, page, 10)
    total_pages = max(1, (total + 9) // 10)

    return jsonify({
        "query": q, "page": page, "total_pages": total_pages,
        "total_results": total, "has_next": page < total_pages,
        "has_prev": page > 1, "results": results
    })

# ===== PART 34 KHATAM =====
# ===== PART 35/80 - Cache =====
_cache = {}

def cache_get(key):
    item = _cache.get(key)
    if not item:
        return None
    if time.time() - item["time"] > 300:
        del _cache[key]
        return None
    return item["data"]

def cache_set(key, data):
    if len(_cache) > 200:
        _cache.clear()
    _cache[key] = {"time": time.time(), "data": data}

@app.route('/api/cache/clear', methods=['POST'])
def api_cache_clear():
    _cache.clear()
    return jsonify({"ok": True})

# ===== PART 35 KHATAM =====
# ===== PART 36/80 - Rate Limit =====
_hits = {}

def rate_ok(ip, limit=60):
    now = time.time()
    hits = [t for t in _hits.get(ip, []) if now - t < 60]
    hits.append(now)
    _hits[ip] = hits
    if len(_hits) > 1000:
        _hits.clear()
    return len(hits) <= limit

@app.before_request
def check_rate():
    if request.path.startswith('/api/'):
        ip = request.headers.get('X-Forwarded-For', request.remote_addr)
        if not rate_ok(ip):
            return jsonify({"error": "bahut tez, thoda ruko"}), 429

# ===== PART 36 KHATAM =====
# ===== PART 37/80 - Error Handler =====
@app.errorhandler(404)
def not_found(e):
    if request.path.startswith('/api/'):
        return jsonify({"error": "ye page nahi hai"}), 404
    return redirect('/')

@app.errorhandler(500)
def server_error(e):
    if request.path.startswith('/api/'):
        return jsonify({"error": "kuch gadbad ho gayi, phir try karo"}), 500
    return redirect('/')

# ===== PART 37 KHATAM =====
# ===== PART 38/80 - CORS =====
@app.after_request
def add_cors(resp):
    resp.headers['Access-Control-Allow-Origin'] = '*'
    resp.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    return resp

# ===== PART 38 KHATAM =====
# ===== PART 39/80 - Admin Login =====
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "robber123")

def is_admin():
    key = (request.headers.get('X-Admin-Key')
           or request.args.get('key') or '')
    return key == ADMIN_PASSWORD

@app.route('/api/admin/check', methods=['POST'])
def api_admin_check():
    data = request.get_json(silent=True) or {}
    if data.get('password') == ADMIN_PASSWORD:
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "password galat hai"}), 401

# ===== PART 39 KHATAM =====
# ===== PART 40/80 - Admin Stats =====
@app.route('/api/admin/stats')
def api_admin_stats():
    if not is_admin():
        return jsonify({"error": "password chahiye"}), 401
    conn = get_db()
    try:
        data = {
            "pages": conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0],
            "news": conn.execute(
                "SELECT COUNT(*) FROM pages WHERE is_news=1").fetchone()[0],
            "searches": conn.execute(
                "SELECT COUNT(*) FROM searches").fetchone()[0],
            "today_searches": conn.execute("""
                SELECT COUNT(*) FROM searches
                WHERE created_at >= date('now')""").fetchone()[0],
            "top_searches": conn.execute("""
                SELECT query, COUNT(*) c FROM searches
                GROUP BY query ORDER BY c DESC LIMIT 10""").fetchall(),
            "top_domains": conn.execute("""
                SELECT domain, COUNT(*) c FROM pages
                GROUP BY domain ORDER BY c DESC LIMIT 10""").fetchall(),
            "crawler_running": crawler_running
        }
        data["top_searches"] = [{"query": r[0], "count": r[1]}
                                for r in data["top_searches"]]
        data["top_domains"] = [{"domain": r[0], "count": r[1]}
                               for r in data["top_domains"]]
    finally:
        conn.close()
    return jsonify(data)

# ===== PART 40 KHATAM =====
# ===== PART 41/80 - Admin Crawler Control =====
@app.route('/api/admin/crawler', methods=['POST'])
def api_admin_crawler():
    if not is_admin():
        return jsonify({"error": "password chahiye"}), 401
    data = request.get_json(silent=True) or {}
    action = data.get('action')
    if action == 'start':
        start_crawler()
    elif action == 'stop':
        stop_crawler()
    elif action == 'seed':
        start_crawler(force_seed=True)
    else:
        return jsonify({"error": "start, stop ya seed bolo"}), 400
    return jsonify({"ok": True, "running": crawler_running})

# ===== PART 41 KHATAM =====
# ===== PART 42/80 - Admin Delete =====
@app.route('/api/admin/delete', methods=['POST'])
def api_admin_delete():
    if not is_admin():
        return jsonify({"error": "password chahiye"}), 401
    data = request.get_json(silent=True) or {}
    conn = get_db()
    try:
        cur = conn.cursor()
        if data.get('url'):
            cur.execute("DELETE FROM pages WHERE url=?", (data['url'],))
        elif data.get('domain'):
            cur.execute("DELETE FROM pages WHERE domain=?",
                        (data['domain'],))
        elif data.get('old_days'):
            cur.execute("""
                DELETE FROM pages
                WHERE crawled_at < datetime('now', ?)
            """, (f"-{int(data['old_days'])} days",))
        else:
            return jsonify({"error": "url, domain ya old_days do"}), 400
        conn.commit()
        return jsonify({"ok": True, "deleted": cur.rowcount})
    finally:
        conn.close()

# ===== PART 42 KHATAM =====
# ===== PART 43/80 - Admin Seed =====
@app.route('/api/admin/seed', methods=['POST'])
def api_admin_seed():
    if not is_admin():
        return jsonify({"error": "password chahiye"}), 401
    data = request.get_json(silent=True) or {}
    urls = data.get('urls') or []
    if isinstance(urls, str):
        urls = [urls]
    added = 0
    for u in urls:
        u = clean_url(str(u).strip())
        if u and is_allowed(u):
            push_queue(u, depth=0)
            added += 1
    if added and not crawler_running:
        start_crawler()
    return jsonify({"ok": True, "added": added})

# ===== PART 43 KHATAM =====
# ===== PART 44/80 - Admin Add Page =====
@app.route('/api/admin/add', methods=['POST'])
def api_admin_add():
    if not is_admin():
        return jsonify({"error": "password chahiye"}), 401
    data = request.get_json(silent=True) or {}
    url = clean_url(data.get('url', '').strip())
    title = (data.get('title') or '').strip()
    if not url or not title:
        return jsonify({"error": "url aur title dono chahiye"}), 400
    save_page({
        'url': url, 'title': title,
        'description': (data.get('description') or '')[:500],
        'content': data.get('content') or '',
        'domain': get_domain(url),
        'favicon': get_favicon(url),
        'image': data.get('image') or '',
        'is_news': 1 if data.get('is_news') else 0,
        'lang': 'en', 'rank': 5
    })
    return jsonify({"ok": True})

# ===== PART 44 KHATAM =====
# ===== PART 45/80 - Admin Recent =====
@app.route('/api/admin/recent')
def api_admin_recent():
    if not is_admin():
        return jsonify({"error": "password chahiye"}), 401
    conn = get_db()
    try:
        rows = conn.execute("""
            SELECT url, title, domain, crawled_at FROM pages
            ORDER BY crawled_at DESC LIMIT 50
        """).fetchall()
    finally:
        conn.close()
    return jsonify({"pages": [
        {"url": r[0], "title": r[1], "domain": r[2], "at": r[3]}
        for r in rows]})

# ===== PART 45 KHATAM =====
# ===== PART 46/80 - Sitemap =====
@app.route('/sitemap.xml')
def sitemap():
    base = request.url_root.rstrip('/')
    urls = [base + '/', base + '/news']
    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        xml.append(f'<url><loc>{u}</loc></url>')
    xml.append('</urlset>')
    return Response('\n'.join(xml), mimetype='application/xml')

@app.route('/robots.txt')
def robots():
    base = request.url_root.rstrip('/')
    return Response(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n",
                    mimetype='text/plain')

# ===== PART 46 KHATAM =====
# ===== PART 47/80 - Health =====
@app.route('/health')
def health():
    try:
        conn = get_db()
        pages = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        conn.close()
        return jsonify({"ok": True, "pages": pages,
                        "crawler": crawler_running})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

@app.route('/ping')
def ping():
    return 'pong'

# ===== PART 47 KHATAM =====
# ===== PART 48/80 - Click Track =====
@app.route('/api/click', methods=['POST'])
def api_click():
    data = request.get_json(silent=True) or {}
    url = data.get('url', '')
    if url:
        conn = get_db()
        try:
            conn.execute("UPDATE pages SET clicks = clicks + 1 WHERE url=?",
                         (url,))
            conn.commit()
        finally:
            conn.close()
    return jsonify({"ok": True})

# ===== PART 48 KHATAM =====
# ===== PART 49/80 - Safe Columns =====
def ensure_columns():
    conn = get_db()
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(pages)")]
        if 'clicks' not in cols:
            conn.execute("ALTER TABLE pages ADD COLUMN clicks INTEGER DEFAULT 0")
        if 'image' not in cols:
            conn.execute("ALTER TABLE pages ADD COLUMN image TEXT DEFAULT ''")
        if 'lang' not in cols:
            conn.execute("ALTER TABLE pages ADD COLUMN lang TEXT DEFAULT 'en'")
        conn.commit()
    except Exception:
        pass
    finally:
        conn.close()

ensure_columns()

# ===== PART 49 KHATAM =====
# ===== PART 50/80 - Click Boost =====
def click_boost(url):
    try:
        conn = get_db()
        row = conn.execute("SELECT clicks FROM pages WHERE url=?",
                           (url,)).fetchone()
        conn.close()
        return min((row[0] or 0) * 0.1, 5) if row else 0
    except Exception:
        return 0

# ===== PART 50 KHATAM =====
# ===== PART 51/80 - Spelling Fix =====
SPELL_FIX = {
    'googel': 'google', 'youtub': 'youtube', 'facbook': 'facebook',
    'instgram': 'instagram', 'watsapp': 'whatsapp', 'crickt': 'cricket',
    'movis': 'movies', 'songs': 'songs', 'weathr': 'weather',
    'neews': 'news', 'jamshedpur': 'jamshedpur',
}

def fix_spelling(q):
    words = q.lower().split()
    return ' '.join(SPELL_FIX.get(w, w) for w in words)

# ===== PART 51 KHATAM =====
# ===== PART 52/80 - Suggestions =====
@app.route('/api/suggest')
def api_suggest():
    q = (request.args.get('q') or '').strip().lower()
    if len(q) < 2:
        return jsonify({"suggestions": []})
    conn = get_db()
    try:
        rows = conn.execute("""
            SELECT query, COUNT(*) c FROM searches
            WHERE query LIKE ? GROUP BY query
            ORDER BY c DESC LIMIT 8
        """, (q + '%',)).fetchall()
    finally:
        conn.close()
    return jsonify({"suggestions": [r[0] for r in rows]})

# ===== PART 52 KHATAM =====
# ===== PART 53/80 - Trending =====
@app.route('/api/trending')
def api_trending():
    conn = get_db()
    try:
        rows = conn.execute("""
            SELECT query, COUNT(*) c FROM searches
            WHERE created_at >= datetime('now', '-1 day')
            GROUP BY query ORDER BY c DESC LIMIT 10
        """).fetchall()
        if not rows:
            rows = conn.execute("""
                SELECT query, COUNT(*) c FROM searches
                GROUP BY query ORDER BY c DESC LIMIT 10
            """).fetchall()
    finally:
        conn.close()
    return jsonify({"trending": [
        {"query": r[0], "count": r[1]} for r in rows]})

# ===== PART 53 KHATAM =====
# ===== PART 54/80 - Image Search =====
@app.route('/api/images')
def api_images():
    q = (request.args.get('q') or '').strip()
    if not q:
        return jsonify({"results": []})
    words = [w for w in q.lower().split() if len(w) > 2]
    if not words:
        return jsonify({"results": []})
    like = ' AND '.join(["(title LIKE ? OR description LIKE ?)"] * len(words))
    params = []
    for w in words:
        params += [f'%{w}%', f'%{w}%']
    conn = get_db()
    try:
        rows = conn.execute(f"""
            SELECT url, title, image, domain FROM pages
            WHERE image != '' AND ({like})
            ORDER BY rank DESC LIMIT 40
        """, params).fetchall()
    finally:
        conn.close()
    return jsonify({"results": [
        {"url": r[0], "title": r[1], "image": r[2], "domain": r[3]}
        for r in rows]})

# ===== PART 54 KHATAM =====
# ===== PART 55/80 - Video Search =====
VIDEO_SITES = ('youtube.com', 'youtu.be', 'vimeo.com',
               'dailymotion.com', 'instagram.com/reel')

@app.route('/api/videos')
def api_videos():
    q = (request.args.get('q') or '').strip()
    if not q:
        return jsonify({"results": []})
    words = [w for w in q.lower().split() if len(w) > 2]
    if not words:
        return jsonify({"results": []})
    like = ' AND '.join(["title LIKE ?"] * len(words))
    params = [f'%{w}%' for w in words]
    sites = ' OR '.join(["url LIKE ?"] * len(VIDEO_SITES))
    params += [f'%{s}%' for s in VIDEO_SITES]
    conn = get_db()
    try:
        rows = conn.execute(f"""
            SELECT url, title, description, image, domain FROM pages
            WHERE ({like}) AND ({sites})
            ORDER BY rank DESC LIMIT 30
        """, params).fetchall()
    finally:
        conn.close()
    return jsonify({"results": [
        {"url": r[0], "title": r[1], "description": r[2],
         "image": r[3], "domain": r[4]} for r in rows]})

# ===== PART 55 KHATAM =====
# ===== PART 56/80 - News Search =====
@app.route('/api/news-search')
def api_news_search():
    q = (request.args.get('q') or '').strip()
    conn = get_db()
    try:
        if q:
            words = [w for w in q.lower().split() if len(w) > 2]
            like = ' AND '.join(["(title LIKE ? OR description LIKE ?)"] * len(words))
            params = []
            for w in words:
                params += [f'%{w}%', f'%{w}%']
            rows = conn.execute(f"""
                SELECT url, title, description, image, domain, crawled_at
                FROM pages WHERE is_news=1 AND ({like})
                ORDER BY crawled_at DESC LIMIT 30
            """, params).fetchall() if words else []
        else:
            rows = conn.execute("""
                SELECT url, title, description, image, domain, crawled_at
                FROM pages WHERE is_news=1
                ORDER BY crawled_at DESC LIMIT 30
            """).fetchall()
    finally:
        conn.close()
    return jsonify({"results": [
        {"url": r[0], "title": r[1], "description": r[2],
         "image": r[3], "domain": r[4], "at": r[5]} for r in rows]})

# ===== PART 56 KHATAM =====
# ===== PART 57/80 - Instant Answer =====
@app.route('/api/answer')
def api_answer():
    try:
        q = (request.args.get('q') or '').strip().lower()
        if not q:
            return jsonify({"answer": None})
        if q in ('time', 'samay', 'kitne baje'):
            return jsonify({"answer": time.strftime('%I:%M %p')})
        if q in ('date', 'tarikh', 'aaj ki date'):
            return jsonify({"answer": time.strftime('%d %B %Y')})
        if all(c in '0123456789+-*/(). ' for c in q) and any(c in '+-*/' for c in q):
            val = eval(q, {"__builtins__": {}}, {})
            return jsonify({"answer": f"{q} = {val}"})
        return jsonify({"answer": None})
    except Exception:
        return jsonify({"answer": None})

# ===== PART 57 KHATAM =====
# ===== PART 58/80 - Weather =====
@app.route('/api/weather')
def api_weather():
    try:
        city = (request.args.get('city') or 'Jamshedpur').strip()
        r = requests.get(f'https://wttr.in/{city}?format=j1', timeout=8)
        data = r.json()
        now = data['current_condition'][0]
        return jsonify({
            "city": city,
            "temp": now.get('temp_C'),
            "feels": now.get('FeelsLikeC'),
            "desc": now['weatherDesc'][0]['value'],
            "humidity": now.get('humidity')
        })
    except Exception:
        return jsonify({"error": "mausam nahi mila"}), 200

# ===== PART 58 KHATAM =====
# ===== PART 59/80 - Fallback Search =====
def fallback_search(q, limit=10):
    try:
        r = requests.get('https://html.duckduckgo.com/html/',
                         params={'q': q}, timeout=8,
                         headers={'User-Agent': 'Mozilla/5.0'})
        soup = BeautifulSoup(r.text, 'html.parser')
        out = []
        for a in soup.select('.result__a')[:limit]:
            url = clean_url(a.get('href', ''))
            if not url:
                continue
            out.append({
                'url': url, 'title': a.get_text(strip=True),
                'description': '', 'domain': get_domain(url),
                'favicon': get_favicon(url), 'image': ''
            })
        return out
    except Exception:
        return []

# ===== PART 59 KHATAM =====
# ===== PART 60/80 - Smart Search =====
def smart_search(q, limit=20):
    try:
        q = fix_spelling(q.strip())
        results = search_pages(q, limit=limit)
        seen = {r['url'] for r in results}
        if len(results) < 5:
            for r in fallback_search(q):
                if r['url'] not in seen:
                    results.append(r)
                    seen.add(r['url'])
        return results[:limit]
    except Exception:
        try:
            return search_pages(q, limit=limit)
        except Exception:
            return []

# ===== PART 60 KHATAM =====
# ===== PART 61/80 - Search API V2 =====
@app.route('/api/search2')
def api_search2():
    try:
        q = (request.args.get('q') or '').strip()
        page = max(1, int(request.args.get('page', 1)))
        if not q:
            return jsonify({"results": [], "query": q})
        try:
            log_search(q)
        except Exception:
            pass
        all_results = smart_search(q, limit=100)
        start = (page - 1) * 10
        return jsonify({
            "query": q, "page": page,
            "total": len(all_results),
            "results": all_results[start:start + 10]
        })
    except Exception:
        return jsonify({"results": [], "query": ""})

# ===== PART 61 KHATAM =====
# ===== PART 62/80 - Related =====
@app.route('/api/related')
def api_related():
    try:
        q = (request.args.get('q') or '').strip().lower()
        if not q:
            return jsonify({"related": []})
        first = q.split()[0]
        conn = get_db()
        try:
            rows = conn.execute("""
                SELECT query, COUNT(*) c FROM searches
                WHERE query LIKE ? AND query != ?
                GROUP BY query ORDER BY c DESC LIMIT 8
            """, (f'%{first}%', q)).fetchall()
        finally:
            conn.close()
        return jsonify({"related": [r[0] for r in rows]})
    except Exception:
        return jsonify({"related": []})

# ===== PART 62 KHATAM =====
# ===== PART 63/80 - Cache =====
_cache = {}

def cache_get(key):
    try:
        item = _cache.get(key)
        if item and time.time() - item[0] < 300:
            return item[1]
    except Exception:
        pass
    return None

def cache_set(key, value):
    try:
        if len(_cache) > 500:
            _cache.clear()
        _cache[key] = (time.time(), value)
    except Exception:
        pass

# ===== PART 63 KHATAM =====
# ===== PART 64/80 - Preview =====
@app.route('/api/preview')
def api_preview():
    try:
        url = (request.args.get('url') or '').strip()
        if not url:
            return jsonify({"error": "url do"})
        conn = get_db()
        try:
            row = conn.execute("""
                SELECT url, title, description, content, image, domain
                FROM pages WHERE url=?
            """, (url,)).fetchone()
        finally:
            conn.close()
        if not row:
            return jsonify({"error": "page nahi mila"})
        return jsonify({
            "url": row[0], "title": row[1], "description": row[2],
            "content": (row[3] or '')[:2000],
            "image": row[4], "domain": row[5]
        })
    except Exception:
        return jsonify({"error": "kuch gadbad"})

# ===== PART 64 KHATAM =====
# ===== PART 65/80 - Bookmarks Table =====
def ensure_bookmarks():
    try:
        conn = get_db()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bookmarks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_key TEXT, url TEXT, title TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_key, url)
            )""")
        conn.commit()
        conn.close()
    except Exception:
        pass

ensure_bookmarks()

@app.route('/api/bookmark', methods=['GET', 'POST', 'DELETE'])
def api_bookmark():
    try:
        key = request.headers.get('X-User-Key', 'guest')
        conn = get_db()
        try:
            if request.method == 'POST':
                d = request.get_json(silent=True) or {}
                conn.execute(
                    "INSERT OR IGNORE INTO bookmarks (user_key,url,title) VALUES (?,?,?)",
                    (key, d.get('url',''), d.get('title','')))
                conn.commit()
                return jsonify({"ok": True})
            if request.method == 'DELETE':
                d = request.get_json(silent=True) or {}
                conn.execute("DELETE FROM bookmarks WHERE user_key=? AND url=?",
                             (key, d.get('url','')))
                conn.commit()
                return jsonify({"ok": True})
            rows = conn.execute(
                "SELECT url, title FROM bookmarks WHERE user_key=? ORDER BY id DESC",
                (key,)).fetchall()
            return jsonify({"bookmarks": [
                {"url": r[0], "title": r[1]} for r in rows]})
        finally:
            conn.close()
    except Exception:
        return jsonify({"bookmarks": []})

# ===== PART 65 KHATAM =====
# ===== PART 66/80 - History =====
def ensure_history():
    try:
        conn = get_db()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_key TEXT, query TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )""")
        conn.commit()
        conn.close()
    except Exception:
        pass

ensure_history()

@app.route('/api/history', methods=['GET', 'POST', 'DELETE'])
def api_history():
    try:
        key = request.headers.get('X-User-Key', 'guest')
        conn = get_db()
        try:
            if request.method == 'POST':
                d = request.get_json(silent=True) or {}
                if d.get('query'):
                    conn.execute(
                        "INSERT INTO history (user_key,query) VALUES (?,?)",
                        (key, d['query']))
                    conn.commit()
                return jsonify({"ok": True})
            if request.method == 'DELETE':
                conn.execute("DELETE FROM history WHERE user_key=?", (key,))
                conn.commit()
                return jsonify({"ok": True})
            rows = conn.execute("""
                SELECT query, MAX(created_at) FROM history
                WHERE user_key=? GROUP BY query
                ORDER BY MAX(id) DESC LIMIT 20
            """, (key,)).fetchall()
            return jsonify({"history": [r[0] for r in rows]})
        finally:
            conn.close()
    except Exception:
        return jsonify({"history": []})

# ===== PART 66 KHATAM =====
# ===== PART 67/80 - Settings =====
@app.route('/api/settings', methods=['GET', 'POST'])
def api_settings():
    try:
        key = request.headers.get('X-User-Key', 'guest')
        conn = get_db()
        conn.execute("""CREATE TABLE IF NOT EXISTS settings (
            user_key TEXT PRIMARY KEY, theme TEXT DEFAULT 'light',
            lang TEXT DEFAULT 'en')""")
        if request.method == 'POST':
            d = request.get_json(silent=True) or {}
            conn.execute("""INSERT INTO settings (user_key,theme,lang)
                VALUES (?,?,?) ON CONFLICT(user_key) DO UPDATE
                SET theme=excluded.theme, lang=excluded.lang""",
                (key, d.get('theme','light'), d.get('lang','en')))
            conn.commit()
            conn.close()
            return jsonify({"ok": True})
        row = conn.execute(
            "SELECT theme, lang FROM settings WHERE user_key=?",
            (key,)).fetchone()
        conn.close()
        return jsonify({"theme": row[0] if row else 'light',
                        "lang": row[1] if row else 'en'})
    except Exception:
        return jsonify({"theme": "light", "lang": "en"})

# ===== PART 67 KHATAM =====
# ===== PART 68/80 - Feedback =====
@app.route('/api/feedback', methods=['POST', 'GET'])
def api_feedback():
    try:
        conn = get_db()
        conn.execute("""CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        if request.method == 'POST':
            d = request.get_json(silent=True) or {}
            msg = (d.get('message') or '').strip()[:500]
            if msg:
                conn.execute("INSERT INTO feedback (message) VALUES (?)", (msg,))
                conn.commit()
            conn.close()
            return jsonify({"ok": True})
        if not is_admin():
            conn.close()
            return jsonify({"error": "password chahiye"}), 401
        rows = conn.execute(
            "SELECT message, created_at FROM feedback ORDER BY id DESC LIMIT 50"
        ).fetchall()
        conn.close()
        return jsonify({"feedback": [
            {"message": r[0], "at": r[1]} for r in rows]})
    except Exception:
        return jsonify({"ok": False})

# ===== PART 68 KHATAM =====
# ===== PART 69/80 - Submit Site =====
@app.route('/api/submit', methods=['POST'])
def api_submit():
    try:
        d = request.get_json(silent=True) or {}
        url = clean_url((d.get('url') or '').strip())
        if not url or not is_allowed(url):
            return jsonify({"ok": False, "error": "sahi link do"})
        push_queue(url, depth=0)
        if not crawler_running:
            start_crawler()
        return jsonify({"ok": True,
                        "message": "mil gaya, jald search me aayega"})
    except Exception:
        return jsonify({"ok": False, "error": "phir try karo"})

# ===== PART 69 KHATAM =====
# ===== PART 70-72 MIX - Trending + Stats + Robots =====
@app.route('/api/trending')
def api_trending():
    try:
        conn = get_db()
        rows = conn.execute("""
            SELECT query, COUNT(*) c FROM history
            GROUP BY LOWER(query) ORDER BY c DESC LIMIT 10
        """).fetchall()
        conn.close()
        return jsonify({"trending": [r[0] for r in rows]})
    except Exception:
        return jsonify({"trending": []})

@app.route('/api/stats')
def api_stats():
    try:
        conn = get_db()
        pages = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        queue = conn.execute("SELECT COUNT(*) FROM queue WHERE done=0").fetchone()[0]
        searches = conn.execute("SELECT COUNT(*) FROM history").fetchone()[0]
        conn.close()
        return jsonify({"pages": pages, "queue": queue,
                        "searches": searches, "crawling": crawler_running})
    except Exception:
        return jsonify({"pages": 0, "queue": 0, "searches": 0})

@app.route('/robots.txt')
def robots_txt():
    return Response("User-agent: *\nAllow: /\n", mimetype='text/plain')

@app.route('/sitemap.xml')
def sitemap_xml():
    try:
        conn = get_db()
        rows = conn.execute(
            "SELECT url FROM pages ORDER BY id DESC LIMIT 500").fetchall()
        conn.close()
        items = "".join(f"<url><loc>{r[0]}</loc></url>" for r in rows)
        xml = f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>'
        return Response(xml, mimetype='application/xml')
    except Exception:
        return Response("", mimetype='application/xml')
# ===== PART 70-72 MIX KHATAM =====
# ===== PART 73-75 MIX - Lucky + Recent + Share =====
@app.route('/api/lucky')
def api_lucky():
    try:
        q = (request.args.get('q') or '').strip()
        conn = get_db()
        if q:
            row = conn.execute("""
                SELECT url, title FROM pages
                WHERE title LIKE ? OR content LIKE ?
                ORDER BY id DESC LIMIT 1
            """, (f"%{q}%", f"%{q}%")).fetchone()
        else:
            row = conn.execute(
                "SELECT url, title FROM pages ORDER BY RANDOM() LIMIT 1"
            ).fetchone()
        conn.close()
        if row:
            return jsonify({"url": row[0], "title": row[1]})
        return jsonify({"url": "", "title": ""})
    except Exception:
        return jsonify({"url": "", "title": ""})

@app.route('/api/recent')
def api_recent():
    try:
        conn = get_db()
        rows = conn.execute("""
            SELECT url, title FROM pages
            ORDER BY id DESC LIMIT 20
        """).fetchall()
        conn.close()
        return jsonify({"recent": [
            {"url": r[0], "title": r[1]} for r in rows]})
    except Exception:
        return jsonify({"recent": []})

@app.route('/api/share')
def api_share():
    try:
        q = (request.args.get('q') or '').strip()
        base = request.host_url.rstrip('/')
        link = f"{base}/?q={q}" if q else base
        return jsonify({"link": link,
                        "text": f"Robber pe dekho: {q} {link}"})
    except Exception:
        return jsonify({"link": "", "text": ""})
# ===== PART 73-75 MIX KHATAM =====
# ===== PART 76-78 MIX - Health + Top Sites + Recrawl =====
@app.route('/api/health')
def api_health():
    try:
        conn = get_db()
        conn.execute("SELECT 1")
        conn.close()
        return jsonify({"ok": True, "crawling": crawler_running})
    except Exception:
        return jsonify({"ok": False}), 500

@app.route('/api/topsites')
def api_topsites():
    try:
        conn = get_db()
        rows = conn.execute("SELECT url FROM pages").fetchall()
        conn.close()
        from collections import Counter
        from urllib.parse import urlparse
        c = Counter(urlparse(r[0]).netloc for r in rows if r[0])
        return jsonify({"sites": [
            {"domain": d, "pages": n} for d, n in c.most_common(10)]})
    except Exception:
        return jsonify({"sites": []})

@app.route('/api/recrawl', methods=['POST'])
def api_recrawl():
    try:
        if not is_admin():
            return jsonify({"error": "password chahiye"}), 401
        d = request.get_json(silent=True) or {}
        url = clean_url((d.get('url') or '').strip())
        if url:
            push_queue(url, depth=0)
        if not crawler_running:
            start_crawler()
        return jsonify({"ok": True})
    except Exception:
        return jsonify({"ok": False})
# ===== PART 76-78 MIX KHATAM =====
# ===== PART 79-80 MIX - Error Page + Final Start =====
@app.errorhandler(404)
def not_found(e):
    if request.path.startswith('/api/'):
        return jsonify({"error": "nahi mila"}), 404
    return redirect('/')

@app.errorhandler(500)
def server_error(e):
    if request.path.startswith('/api/'):
        return jsonify({"error": "kuch gadbad hui, phir try karo"}), 500
    return redirect('/')

@app.route('/api/about')
def api_about():
    return jsonify({
        "name": "Robber",
        "version": "1.0",
        "parts": "80/80 complete"
    })

def final_init():
    try:
        ensure_bookmarks()
        ensure_history()
        print("Robber ready hai bhai, 80/80 complete")
    except Exception:
        pass

final_init()
# ===== PART 79-80 MIX KHATAM - ROBBER COMPLETE =====

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get("PORT", 5000)), threaded=True)

# ===== PART 10 KHATAM =====
