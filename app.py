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

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get("PORT", 5000)), threaded=True)

# ===== PART 10 KHATAM =====
