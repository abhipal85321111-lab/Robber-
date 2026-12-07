# app.py - ROBBER - By Abhishek Pal - V5 FIXED GOOGLE JESA
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import sqlite3, requests, re, os, urllib.parse, math, time, threading, json, shutil, random
from datetime import datetime, date
from collections import Counter, deque, defaultdict

app = Flask(__name__)
CORS(app)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# FIX 1: Koyeb / Render me DATA folder alag se - agar volume laga hai to wahi use hoga
DATA_DIR = os.environ.get("DATA_DIR", BASE_DIR)
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.environ.get("DB_PATH", os.path.join(DATA_DIR, 'robber.db'))
BACKUP_PATH = os.path.join(DATA_DIR, "robber.db.backup")

RESULTS_PER_PAGE = 10
MAX_PAGES_PER_DAY = 10000
CRAWL_DELAY = 0.2
LINKS_PER_PAGE = 5000
MAX_LINKS_PER_DOMAIN = 15
FRONTIER_MAX = 10000
BATCH_BACKUP = 200

# FIX 2: Stats ab memory me nahi, DB me rahenge
crawler_stats = {"last_url": "", "last_time": "", "robot_abhi": "", "last_active": ""}

def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA cache_size=10000;")
    except: pass
    conn.execute('''CREATE TABLE IF NOT EXISTS pages (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, url TEXT UNIQUE, text TEXT, lang TEXT, created_at TEXT, word_count INTEGER DEFAULT 0, rank_score REAL DEFAULT 0, thumbnail TEXT DEFAULT '', photos TEXT DEFAULT '', videos TEXT DEFAULT '', pagerank REAL DEFAULT 0.15)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS index_table (word TEXT, page_id INTEGER, count INTEGER, in_title INTEGER DEFAULT 0, tf_score REAL DEFAULT 0)''')
    conn.execute('''CREATE INDEX IF NOT EXISTS idx_word ON index_table(word)''')
    conn.execute('''CREATE INDEX IF NOT EXISTS idx_page ON index_table(page_id)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS crawl_log (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, status TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS frontier_table (url TEXT UNIQUE, added_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS companies (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, address TEXT, about TEXT, photo TEXT, link TEXT, phone TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS submitted_links (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT UNIQUE, submitted_at TEXT, status TEXT DEFAULT 'pending')''')
    conn.execute('''CREATE TABLE IF NOT EXISTS search_log (id INTEGER PRIMARY KEY AUTOINCREMENT, query TEXT, results INTEGER, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS links_table (from_id INTEGER, to_url TEXT)''')
    # FIX 3: Daily stats ke liye nayi table - isse Today Crawled kabhi 0 nahi hoga restart pe
    conn.execute('''CREATE TABLE IF NOT EXISTS daily_stats (day TEXT PRIMARY KEY, crawled INTEGER DEFAULT 0, last_url TEXT, last_time TEXT)''')
    conn.commit()
    return conn

def update_robot_live(url):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    today = date.today().isoformat()
    crawler_stats["last_url"] = url
    crawler_stats["robot_abhi"] = url
    crawler_stats["last_time"] = now
    crawler_stats["last_active"] = now
    # FIX: DB me save karo, memory me nahi
    try:
        conn = get_db()
        conn.execute("INSERT INTO daily_stats (day, crawled, last_url, last_time) VALUES (?,?,?,?) ON CONFLICT(day) DO UPDATE SET crawled=crawled+1, last_url=excluded.last_url, last_time=excluded.last_time", (today, 1, url, now))
        conn.commit(); conn.close()
    except: pass

def get_today_crawled():
    try:
        conn = get_db()
        row = conn.execute("SELECT crawled FROM daily_stats WHERE day=?", (date.today().isoformat(),)).fetchone()
        conn.close()
        return row[0] if row else 0
    except: return 0

def backup_db():
    # FIX 4: Copy se nahi, SQLite backup API se - corrupt nahi hoga
    try:
        if not os.path.exists(DB_PATH): return
        src = sqlite3.connect(DB_PATH, timeout=30)
        dst = sqlite3.connect(BACKUP_PATH, timeout=30)
        src.backup(dst)
        dst.close(); src.close()
    except Exception as e:
        print("Backup Error:", e)

# ============ VECTOR + SYNONYMS (Same - Tera wala sahi tha) ============
class RobberVector:
    SYNONYMS = {"suraj": ["sun","tara","roshni","light"],"sun": ["suraj","light"],"chand": ["moon"],"moon": ["chand"],"paani": ["water"],"water": ["paani"],"bijli": ["electricity","power"],"electricity": ["bijli"],"roshni": ["light","suraj"],"light": ["roshni","suraj"],"ped": ["tree","plant"],"plant": ["ped"],"prithvi": ["earth"],"earth": ["prithvi"],"robber": ["search","engine"],"owner": ["malik","founder","abhishek","pal"],"abhishek": ["owner","founder","malik"],"gold": ["sona"],"sona": ["gold"],"cricket": ["ipl","match"],"news": ["khabar","samachar"],"price": ["daam","rate"],"daam": ["price"],"weather": ["mausam"],"mausam": ["weather"],"film": ["movie"],"movie": ["film"]}
    def expand(self, words):
        out = list(words)
        for w in words:
            if w in self.SYNONYMS: out.extend(self.SYNONYMS[w])
        return list(set(out))
    def vec(self, text):
        words = re.findall(r'\w+', text.lower())
        cnt = Counter([w for w in words if len(w) > 2])
        total = len(words) or 1
        return {w: c/total for w, c in cnt.items()}
    def cosine(self, v1, v2):
        common = set(v1.keys()) & set(v2.keys())
        if not common: return 0
        dot = sum(v1[w]*v2[w] for w in common)
        m1 = math.sqrt(sum(v*v for v in v1.values())) or 1
        m2 = math.sqrt(sum(v*v for v in v2.values())) or 1
        return dot/(m1*m2)
vec = RobberVector()

HINGLISH_MAP = {"kya hai": "", "kaise": "how", "kab": "when", "kahan": "where", "kaun": "who", "kyu": "why", "kyun": "why", "prakash": "light", "roshni": "light", "bijli": "electricity", "paani": "water", "ped": "plant", "prithvi": "earth", "chand": "moon", "suraj": "sun", "batao": "", "matlab": "meaning", "kya": "what", "hai": "", "ka": "", "ki": "", "ke": "", "me": "", "mai": "", "ko": "", "se": "", "par": "", "aur": "and", "mujhe": "", "bhai": "", "please": ""}
STOP = {"what","is","the","a","an","tell","me","about","please","explain"}
def clean_query(q):
    q = q.lower().strip()
    for ph, rep in HINGLISH_MAP.items():
        if " " in ph and ph in q: q = q.replace(ph, " "+rep+" ")
    words = re.findall(r'\w+', q); out = []
    for w in words:
        if w in HINGLISH_MAP:
            m = HINGLISH_MAP[w]
            if m: out.append(m)
        elif w not in STOP: out.append(w)
    return " ".join(out) if out else q

# FIX 5: did_you_mean cache - har search pe 8000 words nahi nikalega
_words_cache = {"time": 0, "words": []}
def did_you_mean(q, conn):
    try:
        # 10 minute tak cache rahega
        if time.time() - _words_cache["time"] > 600 or not _words_cache["words"]:
            _words_cache["words"] = [r[0] for r in conn.execute("SELECT DISTINCT word FROM index_table LIMIT 8000").fetchall()]
            _words_cache["time"] = time.time()
        all_words = _words_cache["words"]
        words = re.findall(r'\w+', q.lower())
        fixed = []
        for w in words:
            if len(w) <= 3 or w in all_words: fixed.append(w); continue
            best = w; best_score = 0
            for aw in all_words:
                if abs(len(aw)-len(w)) > 2: continue
                common = len(set(aw) & set(w))
                if common > best_score: best_score = common; best = aw
            fixed.append(best if best_score >= len(w)-1 else w)
        fq = " ".join(fixed)
        return fq if fq != q.lower() else ""
    except: return ""

def highlight(text, words):
    out = text or ""
    for w in words:
        if len(w) < 3: continue
        out = re.sub(r'(?i)('+re.escape(w)+r')', r'<b>\1</b>', out, count=3)
    return out
def make_snippet(text, words):
    text = text or ""
    if not text: return ""
    low = text.lower()
    for w in words:
        idx = low.find(w)
        if idx != -1: return text[max(0, idx-180): idx+600]
    return text[:700]
def get_favicon(domain): return f"https://www.google.com/s2/favicons?domain={domain}&sz=32"
def get_breadcrumb(url):
    try:
        p = urllib.parse.urlparse(url)
        parts = [x for x in p.path.split("/") if x][:3]
        crumb = p.netloc
        if parts: crumb += " › " + " › ".join(parts[:2])
        return crumb
    except: return url

# ============ SEARCH ENGINE - Same Logic, Thoda Fast ============
class GoogleJesaEngine:
    def search(self, q, top_k=10, page=1):
        q_clean = clean_query(q)
        words = [w for w in re.findall(r'\w+', q_clean.lower()) if len(w) > 2]
        if not words: return [], q_clean, "", 0, None
        expanded = vec.expand(words)
        q_vec = vec.vec(q_clean + " " + " ".join(expanded))
        conn = get_db()
        try:
            total_docs = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0] or 1
            avg_len = conn.execute("SELECT AVG(word_count) FROM pages").fetchone()[0] or 500
            if not avg_len: avg_len = 500
            scores = {}
            for word in expanded:
                df = conn.execute("SELECT COUNT(DISTINCT page_id) FROM index_table WHERE word=?", (word,)).fetchone()[0] or 1
                idf = math.log(1 + (total_docs - df + 0.5) / (df + 0.5))
                rows = conn.execute("SELECT page_id, count, in_title, tf_score FROM index_table WHERE word=?", (word,)).fetchall()
                for pid, cnt, in_title, tf in rows:
                    if pid not in scores: scores[pid] = {"score": 0, "matched": 0}
                    k1 = 1.5
                    bm25 = idf * ((cnt * (k1+1)) / (cnt + k1))
                    s = bm25 * 100 + (200 if in_title else 0) + min(cnt*2, 20)
                    if word not in words: s *= 0.5
                    scores[pid]["score"] += s
                    if word in words: scores[pid]["matched"] += 1
            if len(scores) < top_k:
                rows2 = conn.execute("SELECT id, title, text FROM pages ORDER BY id DESC LIMIT 400").fetchall()
                for pid, title, text in rows2:
                    if pid in scores: continue
                    pv = vec.vec((title or "") + " " + (text or "")[:2000])
                    sim = vec.cosine(q_vec, pv)
                    if sim > 0.02: scores[pid] = {"score": sim*800, "matched": 1}
            total_found = len(scores)
            suggestion = did_you_mean(q_clean, conn)
            knowledge = None
            start = (page-1)*top_k; end = start + top_k*2
            results = []; today = date.today()
            for pid, data in sorted(scores.items(), key=lambda x: x[1]["score"], reverse=True)[start:end]:
                row = conn.execute("SELECT title, url, text, created_at, word_count, thumbnail, photos, videos, pagerank FROM pages WHERE id=?", (pid,)).fetchone()
                if not row: continue
                title, url, text, created_at, word_count, thumb, photos_j, videos_j, pagerank = row
                full = ((title or "")+" "+(text or "")).lower()
                score = data["score"]
                if q_clean.lower() in full: score += 1000
                if all(w in full for w in words): score += 500
                if data["matched"] == len(words): score += 200
                score += (pagerank or 0.15) * 500
                url_low = (url or "").lower()
                if any(d in url_low for d in ["wikipedia.org","bbc.com","nasa.gov","ndtv.com","indiatimes.com","gov.in"]): score += 80
                try:
                    created = datetime.strptime(str(created_at)[:10], "%Y-%m-%d").date()
                    days_old = (today - created).days
                    if days_old <= 1: score += 300
                    elif days_old <= 7: score += 100
                    elif days_old <= 30: score += 30
                except: pass
                pv = vec.vec(full[:2000]); vs = vec.cosine(q_vec, pv) * 500; score += vs
                snippet = make_snippet(text or "", words)
                try: photos = json.loads(photos_j) if photos_j else []
                except: photos = []
                try: videos = json.loads(videos_j) if videos_j else []
                except: videos = []
                thumb2 = thumb or (photos[0] if photos else "")
                try: domain = urllib.parse.urlparse(url).netloc
                except: domain = url
                if knowledge is None and page == 1 and score > 500:
                    knowledge = {"title": title, "subtitle": domain, "description": (text or "")[:500], "image": thumb2, "url": url, "domain": domain}
                results.append({"title": title, "url": url, "domain": domain, "displayLink": domain, "formattedUrl": url, "breadcrumb": get_breadcrumb(url), "favicon": get_favicon(domain), "snippet": snippet, "snippet_html": highlight(snippet, words), "title_html": highlight(title or "", words), "htmlTitle": highlight(title or "", words), "score": round(score, 2), "vector_score": round(vs, 2), "matched_words": data["matched"], "total_words": len(words), "word_count": word_count, "created_at": created_at, "photo": thumb2, "thumbnail": thumb2, "photos": photos, "videos": videos, "pagerank": round(pagerank or 0.15, 3), "cache": f"/api/cache?url={urllib.parse.quote(url or '')}", "similar": f"/api/search?q=related:{domain}"})
            results = sorted(results, key=lambda x: x["score"], reverse=True)[:top_k]
            return results, q_clean, suggestion, total_found, knowledge
        finally: conn.close()
engine = GoogleJesaEngine()

# ============ CRAWLER ============
SEED_URLS = ["https://www.bbc.com/news","https://www.ndtv.com","https://timesofindia.indiatimes.com","https://www.thehindu.com","https://indianexpress.com","https://www.hindustantimes.com","https://techcrunch.com","https://www.wired.com","https://www.theverge.com","https://news.ycombinator.com","https://www.geeksforgeeks.org","https://stackoverflow.com","https://github.com/explore","https://www.nasa.gov","https://www.isro.gov.in","https://www.sciencedaily.com","https://www.cricbuzz.com","https://www.moneycontrol.com","https://www.bbc.com/sport","https://www.bbc.com","https://www.w3schools.com","https://www.khanacademy.org","https://www.forbes.com","https://www.economictimes.com","https://www.cnn.com","https://www.aljazeera.com","https://www.reuters.com","https://en.wikipedia.org/wiki/Main_Page"]
SITEMAP_URLS = ["https://www.bbc.com/sitemap.xml","https://www.nasa.gov/sitemap.xml","https://techcrunch.com/sitemap.xml"]
frontier = deque(SEED_URLS)
visited = set()
crawler_running = False
robots_cache = {}

def is_allowed_by_robots(url):
    try:
        parsed = urllib.parse.urlparse(url); base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in robots_cache:
            try:
                r = requests.get(base+"/robots.txt", timeout=5, headers={"User-Agent":"RobberBot/1.0"})
                robots_cache[base] = r.text if r.status_code==200 else ""
            except: robots_cache[base] = ""
        txt = robots_cache[base]
        for line in txt.splitlines():
            if line.lower().startswith("disallow:"):
                dis = line.split(":",1)[1].strip()
                if dis and dis != "/" and parsed.path.startswith(dis): return False
        return True
    except: return True

STOP_WORDS = {"the","is","are","was","were","and","or","a","an","in","on","at","to","of","for","with","by","from","as","it","its","this","that","these","those","be","been","has","have","had","will","would","can","could","should","ka","ki","ke","me","mai","ko","se","par","aur","hai","hain","tha","thi"}
def indexer(page_id, title, text):
    conn = get_db()
    try:
        conn.execute("DELETE FROM index_table WHERE page_id=?", (page_id,))
        title_words = set(re.findall(r'\w+', (title or "").lower()))
        words = re.findall(r'\w+', (text or "").lower())
        words = [w for w in words if len(w) > 2 and w not in STOP_WORDS]
        counts = Counter(words); wc = len(words)
        for word, cnt in counts.items():
            in_title = 1 if word in title_words else 0
            tf = cnt / wc if wc else 0
            conn.execute("INSERT INTO index_table (word, page_id, count, in_title, tf_score) VALUES (?,?,?,?,?)", (word, page_id, cnt, in_title, tf))
        conn.execute("UPDATE pages SET word_count=? WHERE id=?", (wc, page_id))
        conn.commit()
    finally: conn.close()

def update_pagerank():
    # FIX 6: Pagerank ab O(n^2) nahi, O(n) hai - hang nahi hoga
    try:
        conn = get_db()
        pages = conn.execute("SELECT id, url FROM pages").fetchall()
        url_to_id = {u: i for i, u in pages}
        links = conn.execute("SELECT from_id, to_url FROM links_table").fetchall()
        out_count = Counter([f for f, t in links])
        # Har page ko kitna vote mila - ek baar me gin lo
        incoming = defaultdict(list)
        for f, to in links:
            target = url_to_id.get(to)
            if target: incoming[target].append(f)
        pr = {i: 0.15 for i, u in pages}
        for _ in range(3):
            new_pr = {}
            for pid in pr:
                s = 0.15
                for f in incoming.get(pid, []):
                    out = out_count.get(f, 1) or 1
                    s += 0.85 * (pr.get(f, 0.15) / out)
                new_pr[pid] = s
            pr = new_pr
        for pid, score in pr.items():
            conn.execute("UPDATE pages SET pagerank=? WHERE id=?", (score, pid))
        conn.commit(); conn.close()
    except Exception as e: print("Pagerank Error:", e)

def crawler(url):
    try:
        if url.endswith('.xml'): return None
        if not is_allowed_by_robots(url): return None
        headers = {"User-Agent": "RobberBot/1.0 - By Abhishek Pal - Google Jesa"}
        r = requests.get(url, timeout=15, headers=headers)
        if r.status_code != 200: return None
        html = r.text
        desc_m = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
        meta_desc = desc_m.group(1) if desc_m else ""
        title_match = re.search(r'<title>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
        title = re.sub(r'<[^>]+>', '', title_match.group(1)).strip()[:200] if title_match else url
        photos = []
        og = re.findall(r'property=["\']og:image["\'] content=["\']([^"\']+)["\']', html); photos.extend(og)
        imgs = re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html)
        parsed = urllib.parse.urlparse(url); base_domain = f"{parsed.scheme}://{parsed.netloc}"
        for im in imgs:
            if any(x in im.lower() for x in [".svg","logo","icon","avatar","1x1","pixel","blank"]): continue
            im = im.strip()
            if not im: continue
            if im.startswith("//"): im = "https:" + im
            elif im.startswith("/"): im = base_domain + im
            elif not im.startswith("http"): continue
            if im not in photos: photos.append(im)
            if len(photos) >= 10: break
        videos = []
        ogv = re.findall(r'property=["\']og:video["\'] content=["\']([^"\']+)["\']', html); videos.extend(ogv)
        vids = re.findall(r'<video[^>]+src=["\']([^"\']+)["\']', html)
        for v in vids:
            if v.startswith("/"): v = base_domain + v
            if v.startswith("http") and v not in videos: videos.append(v)
        yt = re.findall(r'youtube\.com/embed/([^"/?&]+)', html)
        for y in yt[:3]: videos.append(f"https://www.youtube.com/watch?v={y}")
        videos = videos[:5]; thumbnail = photos[0] if photos else ""
        text = re.sub(r'<script.*?</script>', ' ', html, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<style.*?</style>', ' ', text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<[^>]+>', ' ', text); text = re.sub(r'\s+', ' ', text).strip(); text = text[:10000]
        if meta_desc: text = meta_desc + " " + text
        if len(text) < 100:
            if title and title != url: return {"title": title, "url": url, "text": title+" "+url, "links": [], "photos": photos, "videos": videos, "thumbnail": thumbnail}
            return None
        links = []; seen = set()
        all_links = re.findall(r'href=["\'](https?://[^"\']+)["\']', html)
        for full in all_links[:2000]:
            if any(x in full.lower() for x in [".jpg",".png",".pdf",".css",".js",".svg",".mp4",".webp",".xml",".zip",".gif",".ico"]): continue
            if "google.com/search" in full: continue
            if "facebook.com" in full or "instagram.com" in full or "twitter.com" in full: continue
            full = full.split("#")[0]
            if len(full) > 300: continue
            if full not in visited and full not in seen: seen.add(full); links.append(full)
            if len(links) >= LINKS_PER_PAGE*2: break
        try:
            rel_links = re.findall(r'href=["\'](/[^"/][^"\']*)["\']', html)
            for l in rel_links[:500]:
                if any(x in l for x in [".jpg",".png",".css",".js",".xml"]): continue
                full = base_domain + l
                if full not in visited and full not in seen: seen.add(full); links.append(full)
        except: pass
        domain_count = Counter(); filtered = []; random.shuffle(links)
        for link in links:
            try: domain = urllib.parse.urlparse(link).netloc
            except: domain = "unknown"
            limit = 2 if "wikipedia.org" in domain else MAX_LINKS_PER_DOMAIN
            if "wikipedia.org" in domain and "/wiki/" in link and domain_count[domain] >= 2: continue
            if domain_count[domain] < limit:
                filtered.append(link); domain_count[domain] += 1
            if len(filtered) >= LINKS_PER_PAGE: break
        return {"title": title, "url": url, "text": text, "links": filtered, "photos": photos, "videos": videos, "thumbnail": thumbnail}
    except Exception as e:
        print("Crawler Error:", e); return None

def add_page(url):
    if url in visited: return None
    visited.add(url)
    data = crawler(url)
    if not data: visited.discard(url); return None
    update_robot_live(url)
    photos_json = json.dumps(data.get("photos", [])[:10]); videos_json = json.dumps(data.get("videos", [])[:5]); thumbnail = data.get("thumbnail", "")
    conn = get_db()
    try:
        row = conn.execute("SELECT id FROM pages WHERE url=?", (url,)).fetchone()
        if row:
            page_id = row[0]; conn.execute("UPDATE pages SET title=?, text=?, thumbnail=?, photos=?, videos=? WHERE id=?", (data["title"], data["text"], thumbnail, photos_json, videos_json, page_id))
        else:
            cur = conn.execute("INSERT INTO pages (title, url, text, lang, created_at, word_count, thumbnail, photos, videos) VALUES (?,?,?,?,?,?,?,?,?)", (data["title"], url, data["text"], "hinglish", str(datetime.now()), 0, thumbnail, photos_json, videos_json)); page_id = cur.lastrowid
        conn.execute("INSERT INTO crawl_log (url, status, created_at) VALUES (?,?,?)", (url, "OK", str(datetime.now())))
        conn.execute("DELETE FROM frontier_table WHERE url=?", (url,))
        for link in data["links"][:50]:
            conn.execute("INSERT INTO links_table (from_id, to_url) VALUES (?,?)", (page_id, link))
        conn.commit()
    finally: conn.close()
    indexer(page_id, data["title"], data["title"] + " " + data["text"])
    conn2 = get_db()
    try:
        for link in data["links"]:
            if len(frontier) >= FRONTIER_MAX: break
            if link not in visited:
                frontier.append(link)
                try: conn2.execute("INSERT OR IGNORE INTO frontier_table (url, added_at) VALUES (?,?)", (link, str(datetime.now())))
                except: pass
        conn2.commit()
    finally: conn2.close()
    if get_today_crawled() % BATCH_BACKUP == 0: backup_db()
    return {"id": page_id, "title": data["title"], "url": url, "thumbnail": thumbnail, "photos": data.get("photos", []), "videos": data.get("videos", [])}

def ping_google_and_robber(new_url):
    try: requests.get(f"https://www.google.com/ping?sitemap={urllib.parse.quote(new_url)}", timeout=5)
    except: pass
    try:
        if new_url not in visited and new_url not in frontier:
            frontier.append(new_url)
            conn = get_db(); conn.execute("INSERT OR IGNORE INTO frontier_table (url, added_at) VALUES (?,?)", (new_url, str(datetime.now()))); conn.commit(); conn.close()
    except: pass
    return True
def load_sitemap():
    added = 0
    for sm in SITEMAP_URLS:
        try:
            r = requests.get(sm, timeout=15, headers={"User-Agent": "RobberBot/1.0"})
            if r.status_code != 200: continue
            urls = re.findall(r'<loc>(.*?)</loc>', r.text)
            for u in urls[:1000]:
                if u.endswith('.xml'): continue
                if u not in visited and u not in frontier:
                    if len(frontier) >= FRONTIER_MAX: break
                    frontier.append(u); added += 1
        except: pass
    return added
def load_frontier_from_db():
    conn = get_db()
    try:
        for u in SEED_URLS:
            if u not in visited and u not in frontier: frontier.append(u)
        rows = conn.execute("SELECT url FROM frontier_table LIMIT 10000").fetchall()
        for r in rows:
            if len(frontier) >= FRONTIER_MAX: break
            if r[0] not in visited and r[0] not in frontier: frontier.append(r[0])
    finally: conn.close()
def auto_crawler_loop():
    global crawler_running; crawler_running = True
    print("AUTO CRAWLER START! GOOGLE JESA V5 FIXED!")
    try: load_sitemap()
    except: pass
    while True:
        try:
            crawled_today = 0; last_domains = []
            if len(frontier) == 0:
                load_frontier_from_db()
                if len(frontier) == 0: load_sitemap()
            while crawled_today < MAX_PAGES_PER_DAY and len(frontier) > 0:
                url = None
                for _ in range(20):
                    if len(frontier) == 0: break
                    temp = frontier.popleft()
                    try: d = urllib.parse.urlparse(temp).netloc
                    except: d = "unknown"
                    if d not in last_domains: url = temp; break
                    else: frontier.append(temp)
                if url is None and len(frontier) > 0: url = frontier.popleft()
                try: d = urllib.parse.urlparse(url).netloc
                except: d = "unknown"
                last_domains.append(d)
                if len(last_domains) > 5: last_domains.pop(0)
                try:
                    conn = get_db(); conn.execute("DELETE FROM frontier_table WHERE url=?", (url,)); conn.commit(); conn.close()
                except: pass
                if url in visited: continue
                result = add_page(url)
                if result:
                    crawled_today += 1
                    if crawled_today % 20 == 0:
                        new_seed = random.choice(SEED_URLS)
                        if new_seed not in visited and new_seed not in frontier: frontier.append(new_seed)
                time.sleep(CRAWL_DELAY)
            update_pagerank(); backup_db(); time.sleep(60)
            # FIX: Yaha pehle today_crawled = 0 hota tha, ab nahi hoga - DB me hi rahega
        except Exception as e: print("Auto Crawler Error:", e); time.sleep(60)
def start_crawler_late():
    time.sleep(5)
    try:
        conn = get_db(); c = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; conn.close()
        if c == 0:
            for u in SEED_URLS[:3]:
                try: add_page(u)
                except: pass
        load_frontier_from_db()
        conn = get_db(); rows = conn.execute("SELECT url FROM pages").fetchall()
        for r in rows: visited.add(r[0])
        conn.close()
        t = threading.Thread(target=auto_crawler_loop, daemon=True); t.start()
    except Exception as e: print("Late Crawler Error:", e)
threading.Thread(target=start_crawler_late, daemon=True).start()

# ============ API ============
def safe_page():
    try:
        p = int(request.args.get('page', 1) or request.args.get('start', 1) or 1)
        return p if p > 0 else 1
    except: return 1

@app.route('/api/search')
def search():
    q = request.args.get('q','').strip() or request.args.get('query','').strip()
    page = safe_page()
    if not q: return jsonify({"error":"Kuch likho!"})
    start_time = time.time()
    try: results, clean_q, suggestion, total_found, knowledge = engine.search(q, top_k=RESULTS_PER_PAGE, page=page)
    except Exception as e: return jsonify({"error": str(e), "results": []}), 500
    search_time = round(time.time() - start_time, 2)
    try:
        conn = get_db(); conn.execute("INSERT INTO search_log (query, results, created_at) VALUES (?,?,?)", (q, len(results), str(datetime.now()))); conn.commit(); conn.close()
    except: pass
    total_pages = math.ceil(total_found / RESULTS_PER_PAGE) if total_found else 1
    return jsonify({"kind": "customsearch#search", "searchInformation": {"searchTime": search_time, "formattedSearchTime": f"{search_time}", "totalResults": str(total_found), "formattedTotalResults": f"{total_found:,}"}, "queries": {"request": [{"title": f"ROBBER Search - {q}", "totalResults": str(total_found), "searchTerms": q, "count": RESULTS_PER_PAGE, "startIndex": (page-1)*RESULTS_PER_PAGE+1}]}, "spelling": {"correctedQuery": suggestion, "htmlCorrectedQuery": f"<b><i>{suggestion}</i></b>"} if suggestion else None, "did_you_mean": suggestion, "clean_query": clean_q, "query": q, "page": page, "total_pages": total_pages, "total_found": total_found, "search_time": search_time, "knowledge_panel": knowledge, "items": results, "results": results, "title": results[0]["title"] if results else q, "answer": results[0]["snippet"] if results else "Ye wala mere Engine me abhi nahi hai. Crawler ghum raha hai!", "source": "ROBBER GOOGLE JESA - BM25 + PAGERANK", "url": results[0]["url"] if results else "", "photo": results[0].get("photo","") if results else "", "videos_list": [{"title": f"{q} - YouTube par dekho", "url": f"https://www.youtube.com/results?search_query={urllib.parse.quote(q)}", "thumb": ""}]})

@app.route('/complete/search')
@app.route('/api/suggest')
def suggest():
    q = request.args.get('q','').strip().lower() or request.args.get('client','')
    if not q: return jsonify({"suggestions": []})
    conn = get_db()
    try:
        rows = conn.execute("SELECT query, COUNT(*) c FROM search_log WHERE query LIKE ? GROUP BY query ORDER BY c DESC LIMIT 5", (f"%{q}%",)).fetchall()
        sug = [r[0] for r in rows]
        rows2 = conn.execute("SELECT DISTINCT word FROM index_table WHERE word LIKE ? LIMIT 5", (f"{q}%",)).fetchall()
        for r in rows2:
            if r[0] not in sug: sug.append(r[0])
        if request.path == '/complete/search': return jsonify([q, sug[:8]])
        return jsonify({"suggestions": sug[:8], "query": q})
    finally: conn.close()

@app.route('/api/trending')
def trending():
    conn = get_db()
    try:
        rows = conn.execute("SELECT query, COUNT(*) c FROM search_log WHERE created_at >= datetime('now','-1 day') GROUP BY query ORDER BY c DESC LIMIT 10").fetchall()
        return jsonify({"trending": [r[0] for r in rows] or ["Cricket","Gold Price","Weather","News","Bijli"]})
    finally: conn.close()

@app.route('/api/search-v2')
def search_v2():
    q = request.args.get('q','').strip()
    if not q: return jsonify({"error":"Kuch likho!"})
    results, clean_q, suggestion, total, knowledge = engine.search(q)
    return jsonify({"engine": "ROBBER GOOGLE JESA - BM25 + PAGERANK", "results": results, "items": results, "knowledge_panel": knowledge, "title": results[0]["title"] if results else q, "answer": results[0]["snippet"] if results else "Abhi nahi mila"})
@app.route('/api/search-v3')
def search_v3():
    q = request.args.get('q','').strip(); page = safe_page()
    if not q: return jsonify({"error":"Kuch likho!"})
    results, clean_q, suggestion, total, knowledge = engine.search(q, page=page)
    return jsonify({"engine": "ROBBER GOOGLE JESA", "query": q, "clean_query": clean_q, "did_you_mean": suggestion, "total_found": total, "results": results, "items": results, "knowledge_panel": knowledge, "title": results[0]["title"] if results else q, "answer": results[0]["snippet"] if results else "Abhi nahi mila", "es_on": True, "vector_on": True, "pagerank_on": True})
@app.route('/api/discover')
def discover():
    today = date.today().isoformat()
    results,_,_,_,_ = engine.search("news today India cricket gold weather "+today, top_k=12)
    return jsonify({"date": today, "discover": results, "items": results, "trending": ["Cricket","Gold Price","Weather","News","Bijli"]})
@app.route('/api/elastic-size')
def elastic_size():
    size = os.path.getsize(DB_PATH) if os.path.exists(DB_PATH) else 0
    conn = get_db(); p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; conn.close()
    return jsonify({"elastic_name": "ROBBER GOOGLE JESA", "size_bytes": size, "size_KB": round(size/1024,2), "size_MB": round(size/1024/1024,2), "pages": p})
@app.route('/api/submit-link', methods=['POST'])
def submit_link():
    d = request.json or request.form or {}
    url = (d.get('url') or d.get('link') or "").strip()
    if not url: return jsonify({"ok": False, "msg": "Link to do!"})
    if not url.startswith("http"): url = "https://" + url
    conn = get_db(); conn.execute("INSERT OR IGNORE INTO submitted_links (url, submitted_at, status) VALUES (?,?,?)", (url, str(datetime.now()), "pending")); conn.commit(); conn.close()
    ping_google_and_robber(url)
    threading.Thread(target=lambda: add_page(url) if url not in visited else None, daemon=True).start()
    return jsonify({"ok": True, "msg": f"Ho Gaya! Google Ko Bhi Bata Diya! Robot Abhi {url} Pe Ja Raha Hai!", "url": url})
@app.route('/sitemap.xml')
def sitemap_xml():
    conn = get_db(); rows = conn.execute("SELECT url, created_at FROM pages ORDER BY id DESC LIMIT 5000").fetchall(); conn.close()
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for url, created in rows: xml += f"<url><loc>{url}</loc><lastmod>{str(created)[:10]}</lastmod></url>\n"
    xml += '</urlset>'
    return xml, 200, {'Content-Type': 'application/xml'}
@app.route('/robots.txt')
def robots_txt(): return "User-agent: *\nAllow: /\nSitemap: /sitemap.xml\n", 200, {'Content-Type': 'text/plain'}
@app.route('/api/engine-info')
def engine_info(): return jsonify({"boss": "PYTHON - Crawler + API", "search": "GOOGLE JESA - BM25 + TF-IDF + PAGERANK + COSINE + FRESH BOOST", "crawl": "10000 Pages/Din - Photo+Video", "status": "PURA GOOGLE JESA! V5 FIXED", "db": DB_PATH, "es_on": True, "vector_on": True, "pagerank_on": True})
@app.route('/api/crawler-status')
def crawler_status():
    conn = get_db(); p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]; total_index = conn.execute("SELECT COUNT(*) FROM index_table").fetchone()[0]; logs = conn.execute("SELECT url, created_at FROM crawl_log ORDER BY id DESC LIMIT 10").fetchall(); conn.close()
    return jsonify({"running": crawler_running, "total_pages": p, "total_words": w, "total_index_entries": total_index, "frontier_left": len(frontier), "today_crawled": get_today_crawled(), "last_url": crawler_stats["last_url"], "robot_abhi": crawler_stats["robot_abhi"], "last_time": crawler_stats["last_time"], "last_active": crawler_stats["last_active"], "db_path": DB_PATH, "backup_exists": os.path.exists(BACKUP_PATH)})
@app.route('/api/crawl-now', methods=['POST'])
def crawl_now():
    d = request.json or {}; url = d.get('url','')
    if url:
        if url in visited: visited.remove(url)
        result = add_page(url)
        if result: return jsonify({"ok": True, "msg": f"Crawl + Index ho gaya! {result['title']}", "photos": result.get("photos",[]), "videos": result.get("videos",[])})
        return jsonify({"ok": True, "msg": "Is URL se data nahi mila!"})
    if len(frontier) == 0: load_frontier_from_db()
    count = 0
    for _ in range(10):
        if len(frontier) > 0:
            u = frontier.popleft()
            if u in visited: continue
            if add_page(u): count += 1
    return jsonify({"ok": True, "msg": f"{count} Website abhi Crawl kar li!"})
@app.route('/api/stats')
def stats():
    conn = get_db(); p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]; conn.close()
    return jsonify({"pages": p, "words": w, "status": "ENGINE ON - PURA GOOGLE JESA V5 FIXED", "db_path": DB_PATH, "robot_abhi": crawler_stats["robot_abhi"], "last_active": crawler_stats["last_active"]})
@app.route('/api/backup-now', methods=['POST'])
def backup_now_api(): backup_db(); return jsonify({"ok": True, "msg": "Backup Ho Gaya!", "backup_path": BACKUP_PATH})

# FIX 7: Console Key ab env se aayega, default wala khatam
CONSOLE_KEY = os.environ.get("CONSOLE_KEY", "")
def check_console():
    if not CONSOLE_KEY: return False
    return request.args.get('console_key') == CONSOLE_KEY or request.headers.get('X-Console-Key') == CONSOLE_KEY

@app.route('/api/console/live')
def console_live():
    if not check_console(): return jsonify({"ok": False, "msg": "Galat Console Key! Koyeb me CONSOLE_KEY set karo!"}), 403
    try:
        conn = get_db(); p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]; total_index = conn.execute("SELECT COUNT(*) FROM index_table").fetchone()[0]; comp = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]; logs = conn.execute("SELECT url, created_at FROM crawl_log ORDER BY id DESC LIMIT 10").fetchall(); comps = conn.execute("SELECT name, link, address, about, photo, phone FROM companies ORDER BY id DESC LIMIT 20").fetchall(); conn.close()
        return jsonify({"ok": True, "live": {"robot_abhi": crawler_stats["robot_abhi"], "last_time": crawler_stats["last_time"], "last_active": crawler_stats["last_active"], "today_crawled": get_today_crawled(), "frontier_left": len(frontier), "recent": [{"url": l[0], "time": l[1]} for l in logs]}, "total": {"pages": p, "words": w, "total_index": total_index, "companies": comp}, "companies": [{"name": c[0], "link": c[1], "address": c[2], "about": c[3], "photo": c[4], "phone": c[5]} for c in comps]})
    except Exception as e: return jsonify({"ok": False, "msg": str(e)})

@app.route('/api/console/add-company', methods=['POST'])
def console_add_company():
    if not check_console(): return jsonify({"ok": False, "msg": "Galat Console Key!"}), 403
    d = request.json or {}; name = d.get('name','').strip(); link = d.get('link','') or d.get('url','') or d.get('website',''); address = d.get('address',''); about = d.get('about',''); photo = d.get('photo',''); phone = d.get('phone','')
    if not name and not link: return jsonify({"ok": False, "msg": "Naam ya Link to do!"})
    if not name: name = link
    if not about: about = f"{name} - {address} - Official Website"
    conn = get_db()
    try:
        conn.execute("INSERT INTO companies (name, address, about, photo, link, phone, created_at) VALUES (?,?,?,?,?,?,?)", (name, address, about, photo, link, phone, str(datetime.now())))
        full_text = f"{name} {about} {address} {link} {phone}"; final_url = link if link else f"company://{name}"; photos_json = json.dumps([photo] if photo else [])
        conn.execute("INSERT OR REPLACE INTO pages (title, url, text, lang, created_at, word_count, thumbnail, photos, videos) VALUES (?,?,?,?,?,?,?,?,?)", (name, final_url, full_text, "hinglish", str(datetime.now()), len(full_text.split()), photo, photos_json, "[]"))
        row = conn.execute("SELECT id FROM pages WHERE url=?", (final_url,)).fetchone()
        page_id = row[0] if row else 0; conn.commit()
    finally: conn.close()
    try: indexer(page_id, name, full_text)
    except: pass
    if link: ping_google_and_robber(link)
    return jsonify({"ok": True, "msg": f"{name} Add Ho Gaya!"})
@app.route('/api/console/rank', methods=['POST'])
def console_rank():
    if not check_console(): return jsonify({"ok": False, "msg": "Galat Console Key!"}), 403
    d = request.json or {}; q = d.get('query','') or d.get('q','')
    if not q: return jsonify({"ok": False, "msg": "Query do!"})
    results, clean_q, suggestion, total, knowledge = engine.search(q)
    return jsonify({"ok": True, "query": q, "clean_query": clean_q, "results": results, "items": results, "knowledge_panel": knowledge})
@app.route('/')
def home():
    idx = os.path.join(BASE_DIR, 'index.html')
    if os.path.exists(idx): return send_file(idx)
    return '''<html><head><title>ROBBER</title><style>body{font-family:Arial;text-align:center;padding-top:120px}input{width:500px;max-width:90%;padding:12px;border-radius:24px;border:1px solid #ccc;font-size:16px}button{padding:10px 20px;border-radius:20px;border:none;background:#4285f4;color:white}</style></head><body><h1 style="font-size:64px"><span style="color:#4285f4">R</span><span style="color:#ea4335">O</span><span style="color:#fbbc05">B</span><span style="color:#4285f4">B</span><span style="color:#34a853">E</span><span style="color:#ea4335">R</span></h1><form action="/api/search"><input name="q" placeholder="ROBBER me search karo..."><br><br><button>ROBBER Search</button></form><p>By Abhishek Pal - ELEXARA LABS - V5 FIXED</p></body></html>'''
@app.route('/health')
def health(): return jsonify({"status": "OK", "engine": "ROBBER - PURA GOOGLE JESA V5 FIXED"})

if __name__=='__main__':
    port=int(os.environ.get("PORT", 5000)); app.run(host='0.0.0.0', port=port, threaded=True)
