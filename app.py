# app.py - ROBBER - By Abhishek Pal - FINAL GOOGLE JESA + USSE MAST - V2 GOOGLE WALA
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import sqlite3, requests, re, os, urllib.parse, math, time, threading, json, shutil, subprocess, random
from datetime import datetime, date
from collections import Counter, deque
from functools import lru_cache

app = Flask(__name__)
CORS(app)
DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), 'robber.db'))
BACKUP_PATH = DB_PATH + ".backup"
print(f"ROBBER DB: {DB_PATH}")
MAX_PAGES_PER_DAY = 10000
CRAWL_DELAY = 0.2
LINKS_PER_PAGE = 5000
MAX_LINKS_PER_DOMAIN = 15
FRONTIER_MAX = 10000
BATCH_BACKUP = 200

# ===== GOOGLE JESA - ROBOT ABHI + LAST ACTIVE =====
crawler_stats = {"today_crawled": 0, "total_pages": 0, "last_url": "", "last_time": "", "robot_abhi": "", "last_active": ""}

def update_robot_live(url):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    crawler_stats["last_url"] = url
    crawler_stats["robot_abhi"] = url
    crawler_stats["last_time"] = now
    crawler_stats["last_active"] = now
    crawler_stats["today_crawled"] += 1

# ===== VECTOR =====
class RobberVector:
    SYNONYMS = {"suraj": ["sun","tara","roshni","prakash","light","star"],"sun": ["suraj","tara","roshni","light"],"chand": ["moon"],"moon": ["chand"],"paani": ["water"],"water": ["paani"],"bijli": ["electricity","power"],"electricity": ["bijli"],"roshni": ["light","prakash","suraj"],"light": ["roshni","prakash","suraj"],"ped": ["plant","tree"],"plant": ["ped"],"prithvi": ["earth"],"earth": ["prithvi"],"robber": ["search","engine"],"owner": ["malik","founder","abhishek","pal"],"malik": ["owner"],"abhishek": ["owner","founder","malik","pal"],"gold": ["sona","sone"],"sona": ["gold"],"cricket": ["ipl","match"],"news": ["khabar","samachar"],"khabar": ["news"],"price": ["daam","rate","kimat"],"daam": ["price","rate"],"weather": ["mausam"],"mausam": ["weather"],"film": ["movie","picture"],"movie": ["film"]}
    def expand_query(self, words):
        out = list(words)
        for w in words:
            if w in self.SYNONYMS: out.extend(self.SYNONYMS[w])
        return list(set(out))
    def get_vector(self, text):
        words = re.findall(r'\w+', text.lower())
        cnt = Counter([w for w in words if len(w) > 2])
        total = len(words) or 1
        return {w: c/total for w, c in cnt.items()}
    def cosine(self, v1, v2):
        common = set(v1.keys()) & set(v2.keys())
        if not common: return 0
        dot = sum(v1[w]*v2[w] for w in common)
        mag1 = math.sqrt(sum(v*v for v in v1.values())) or 1
        mag2 = math.sqrt(sum(v*v for v in v2.values())) or 1
        return dot/(mag1*mag2)
robber_vec = RobberVector()

# ===== HINGLISH CLEAN - GOOGLE JESA =====
HINGLISH_MAP = {"kya hai": "", "kaise": "how", "kab": "when", "kahan": "where", "kaun": "who", "kyu": "why", "kyun": "why", "prakash": "light", "roshni": "light", "bijli": "electricity", "paani": "water", "ped": "plant", "prithvi": "earth", "chand": "moon", "suraj": "sun", "batao": "", "matlab": "meaning", "kya": "what", "hai": "", "ka": "", "ki": "", "ke": "", "me": "", "mai": "", "ko": "", "se": "", "par": "", "aur": "and", "mujhe": "", "bhai": "", "please": ""}
STOP = {"what","is","the","a","an","tell","me","about","please","explain"}
def clean_query(q):
    q = q.lower().strip()
    # "kya hai" jaise phrase pehle hatao
    for ph, rep in HINGLISH_MAP.items():
        if " " in ph and ph in q:
            q = q.replace(ph, " "+rep+" ")
    words = re.findall(r'\w+', q); out = []
    for w in words:
        if w in HINGLISH_MAP:
            m = HINGLISH_MAP[w]
            if m: out.append(m)
        elif w not in STOP: out.append(w)
    return " ".join(out) if out else q

# ===== SPELL / DID YOU MEAN =====
def did_you_mean(q, conn):
    words = re.findall(r'\w+', q.lower())
    if not words: return ""
    # DB ke words me se sabse paas wala dhoondo
    try:
        all_words = [r[0] for r in conn.execute("SELECT DISTINCT word FROM index_table LIMIT 5000").fetchall()]
        fixed = []
        for w in words:
            if len(w) <= 3 or w in all_words:
                fixed.append(w); continue
            # simple edit distance 1
            best = w; best_score = 0
            for aw in all_words:
                if abs(len(aw)-len(w)) > 2: continue
                common = len(set(aw) & set(w))
                if common > best_score:
                    best_score = common; best = aw
            fixed.append(best if best_score >= len(w)-1 else w)
        fixed_q = " ".join(fixed)
        return fixed_q if fixed_q != q.lower() else ""
    except:
        return ""

def highlight(text, words):
    # Google jesa <b> bold
    out = text
    for w in words:
        if len(w) < 3: continue
        out = re.sub(r'(?i)('+re.escape(w)+r')', r'<b>\1</b>', out, count=3)
    return out

# ===== ELASTIC + VECTOR + GOOGLE JESA FRESH BOOST + PAGERANK JESA =====
class RobberElastic:
    def __init__(self, db_path): self.db_path = db_path
    def search(self, q, top_k=10, page=1):
        original_q = q
        q = clean_query(q)
        words = [w for w in re.findall(r'\w+', q.lower()) if len(w) > 2]
        if not words: return [], q, "", 0
        expanded = robber_vec.expand_query(words)
        q_vec = robber_vec.get_vector(q + " " + " ".join(expanded))
        conn = sqlite3.connect(self.db_path, timeout=30)
        try:
            total = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0] or 1
            scores = {}
            for word in expanded:
                df = conn.execute("SELECT COUNT(DISTINCT page_id) FROM index_table WHERE word=?", (word,)).fetchone()[0] or 1
                idf = math.log(total / df) + 1
                rows = conn.execute("SELECT page_id, count, in_title, tf_score FROM index_table WHERE word=?", (word,)).fetchall()
                for pid, cnt, in_title, tf in rows:
                    s = tf * idf * 100 + (150 if in_title else 0) + min(cnt*2, 20)
                    if word not in words: s = s * 0.5
                    if pid not in scores: scores[pid] = {"score": 0, "matched": 0}
                    scores[pid]["score"] += s
                    if word in words: scores[pid]["matched"] += 1
            if len(scores) < top_k:
                rows2 = conn.execute("SELECT id, title, text FROM pages ORDER BY id DESC LIMIT 300").fetchall()
                for pid, title, text in rows2:
                    if pid in scores: continue
                    page_vec = robber_vec.get_vector((title or "") + " " + (text or "")[:2000])
                    sim = robber_vec.cosine(q_vec, page_vec)
                    if sim > 0.02: scores[pid] = {"score": sim*1000, "matched": 1}
            # Total count for pagination
            total_found = len(scores)
            # Pagination - Google jesa
            start = (page-1)*top_k
            end = start + top_k*2
            results = []
            today = date.today()
            suggestion = did_you_mean(q, conn)
            for pid, data in sorted(scores.items(), key=lambda x: x[1]["score"], reverse=True)[start:end]:
                row = conn.execute("SELECT title, url, text, created_at, word_count, thumbnail, photos, videos FROM pages WHERE id=?", (pid,)).fetchone()
                if not row: continue
                full = (row[0]+" "+row[2]).lower()
                score = data["score"]
                if q.lower() in full: score += 1000
                if all(w in full for w in words): score += 500
                if data["matched"] == len(words): score += 200
                # Domain authority - bade site upar
                url_low = row[1].lower()
                if any(d in url_low for d in ["【entity-wikipedia¦canonical_name=Wikipedia】.org","【entity-bbc¦canonical_name=BBC】.com","【entity-nasa¦canonical_name=NASA】.gov","ndtv.com","indiatimes.com"]): score += 80
                # Fresh boost
                try:
                    created = datetime.strptime(str(row[3])[:10], "%Y-%m-%d").date()
                    days_old = (today - created).days
                    if days_old <= 1: score += 300
                    elif days_old <= 7: score += 100
                    elif days_old <= 30: score += 30
                except: pass
                page_vec = robber_vec.get_vector(full[:2000])
                vec_score = robber_vec.cosine(q_vec, page_vec) * 500
                score += vec_score
                snippet = row[2][:800]
                for w in words:
                    idx = row[2].lower().find(w)
                    if idx != -1: snippet = row[2][max(0, idx-200): idx+600]; break
                try: photos = json.loads(row[6]) if row[6] else []
                except: photos = []
                try: videos = json.loads(row[7]) if row[7] else []
                except: videos = []
                thumb = row[5] or (photos[0] if photos else "")
                # Google jesa domain nikalna
                try: domain = urllib.parse.urlparse(row[1]).netloc
                except: domain = row[1]
                results.append({"title": row[0], "url": row[1], "domain": domain, "snippet": snippet, "snippet_html": highlight(snippet, words), "title_html": highlight(row[0], words), "score": round(score,2), "vector_score": round(vec_score,2), "matched_words": data["matched"], "total_words": len(words), "word_count": row[4], "created_at": row[3], "photo": thumb, "thumbnail": thumb, "photos": photos, "videos": videos})
            results = sorted(results, key=lambda x: x["score"], reverse=True)[:top_k]
            return results, q, suggestion, total_found
        finally: conn.close()
robber_es = RobberElastic(DB_PATH)
print("ROBBER ELASTIC + VECTOR + GOOGLE FRESH BOOST + PAGINATION ON!")

# ===== DB =====
def restore_from_backup_if_needed():
    try:
        db_empty = True
        if os.path.exists(DB_PATH) and os.path.getsize(DB_PATH) > 1000:
            try:
                c = sqlite3.connect(DB_PATH); cnt = c.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; c.close()
                if cnt > 0: db_empty = False
            except: pass
        if db_empty and os.path.exists(BACKUP_PATH) and os.path.getsize(BACKUP_PATH) > 1000:
            shutil.copy(BACKUP_PATH, DB_PATH); print("BACKUP SE WAPAS!")
    except Exception as e: print("Restore Error:", e)
def backup_db():
    try:
        if os.path.exists(DB_PATH) and os.path.getsize(DB_PATH) > 1000: shutil.copy(DB_PATH, BACKUP_PATH); print("Backup Ho Gaya!")
    except: pass
def call_java_indexer():
    try:
        r = subprocess.run(["java", "Indexer", DB_PATH], timeout=10, capture_output=True, text=True); return r.returncode == 0
    except: return False
def call_cpp_ranker(query):
    try:
        r = subprocess.run(["./ranker", query, DB_PATH], timeout=5, capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip(): return r.stdout.strip()
    except: pass
    return None
def call_go_gate(): return "GO Gate - Port 8080 - /go-search"

SEED_URLS = ["https://www.bbc.com/news","https://www.ndtv.com","https://timesofindia.indiatimes.com","https://www.thehindu.com","https://indianexpress.com","https://www.hindustantimes.com","https://techcrunch.com","https://www.wired.com","https://www.theverge.com","https://news.ycombinator.com","https://www.geeksforgeeks.org","https://stackoverflow.com","https://github.com/explore","https://www.nasa.gov","https://www.isro.gov.in","https://www.sciencedaily.com","https://www.cricbuzz.com","https://www.moneycontrol.com","https://www.bbc.com/sport","https://www.reddit.com/r/news/","https://www.bbc.com","https://www.w3schools.com","https://www.khanacademy.org","https://www.forbes.com","https://www.economictimes.com","https://www.cnn.com","https://www.aljazeera.com","https://www.reuters.com","https://en.wikipedia.org/wiki/Main_Page"]
SITEMAP_URLS = ["https://www.bbc.com/sitemap.xml","https://www.nasa.gov/sitemap.xml","https://techcrunch.com/sitemap.xml","https://eleksora.com/sitemap.xml"]
frontier = deque(SEED_URLS)
visited = set()
crawler_running = False
robots_cache = {}

def is_allowed_by_robots(url):
    try:
        parsed = urllib.parse.urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in robots_cache:
            try:
                r = requests.get(base+"/robots.txt", timeout=5, headers={"User-Agent":"RobberBot/1.0"})
                robots_cache[base] = r.text if r.status_code==200 else ""
            except: robots_cache[base] = ""
        txt = robots_cache[base]
        # Simple Disallow check
        for line in txt.splitlines():
            if line.lower().startswith("disallow:"):
                dis = line.split(":",1)[1].strip()
                if dis and dis != "/" and parsed.path.startswith(dis):
                    return False
        return True
    except: return True

def get_db():
    restore_from_backup_if_needed()
    conn = sqlite3.connect(DB_PATH, timeout=30)
    try: conn.execute("PRAGMA journal_mode=WAL;"); conn.execute("PRAGMA synchronous=NORMAL;")
    except: pass
    conn.execute('''CREATE TABLE IF NOT EXISTS pages (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, url TEXT UNIQUE, text TEXT, lang TEXT, created_at TEXT, word_count INTEGER DEFAULT 0, rank_score REAL DEFAULT 0, thumbnail TEXT DEFAULT '', photos TEXT DEFAULT '', videos TEXT DEFAULT '')''')
    conn.execute('''CREATE TABLE IF NOT EXISTS index_table (word TEXT, page_id INTEGER, count INTEGER, in_title INTEGER DEFAULT 0, tf_score REAL DEFAULT 0)''')
    conn.execute('''CREATE INDEX IF NOT EXISTS idx_word ON index_table(word)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS crawl_log (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, status TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS frontier_table (url TEXT UNIQUE, added_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS companies (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, address TEXT, about TEXT, photo TEXT, link TEXT, phone TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS submitted_links (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT UNIQUE, submitted_at TEXT, status TEXT DEFAULT 'pending')''')
    conn.execute('''CREATE TABLE IF NOT EXISTS search_log (id INTEGER PRIMARY KEY AUTOINCREMENT, query TEXT, results INTEGER, created_at TEXT)''')
    return conn

def ping_google_and_robber(new_url):
    try: requests.get(f"https://www.google.com/ping?sitemap={urllib.parse.quote(new_url)}", timeout=5)
    except: pass
    try:
        if new_url not in visited and new_url not in frontier:
            frontier.append(new_url)
            conn = get_db(); conn.execute("INSERT OR IGNORE INTO frontier_table (url, added_at) VALUES (?,?)", (new_url, str(datetime.now()))); conn.commit(); conn.close()
    except: pass
    print(f"🔥 NAYA LINK - Google + Robber Dono Ko Bata Diya: {new_url}")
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

def load_wiki_api(): return 0

def crawler(url):
    try:
        if url.endswith('.xml'): return None
        if not is_allowed_by_robots(url): return None
        headers = {"User-Agent": "RobberBot/1.0 - By Abhishek Pal - Jharkhand"}
        r = requests.get(url, timeout=15, headers=headers)
        if r.status_code != 200: return None
        html = r.text
        # Meta description bhi lo - Google jesa snippet ke liye
        desc_m = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
        meta_desc = desc_m.group(1) if desc_m else ""
        title_match = re.search(r'<title>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
        title = re.sub(r'<[^>]+>', '', title_match.group(1)).strip()[:200] if title_match else url
        photos = []
        og = re.findall(r'property=["\']og:image["\'] content=["\']([^"\']+)["\']', html); photos.extend(og)
        imgs = re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html)
        base_domain = url.split("/")[0] + "//" + url.split("/")[2] if "://" in url else url
        for im in imgs:
            if any(x in im.lower() for x in [".svg", "logo", "icon", "avatar", "1x1", "pixel", "blank"]): continue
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
        sources = re.findall(r'<source[^>]+src=["\']([^"\']+)["\']', html)
        for s in sources[:5]:
            if ".mp4" in s or ".webm" in s or ".m3u8" in s:
                if s.startswith("/"): s = base_domain + s
                if s.startswith("http") and s not in videos: videos.append(s)
        yt = re.findall(r'youtube\.com/embed/([^"/?&]+)', html)
        for y in yt[:3]: videos.append(f"https://www.youtube.com/watch?v={y}")
        videos = videos[:5]
        thumbnail = photos[0] if photos else ""
        text = re.sub(r'<script.*?</script>', ' ', html, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<style.*?</style>', ' ', text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<[^>]+>', ' ', text); text = re.sub(r'\s+', ' ', text).strip(); text = text[:10000]
        if meta_desc: text = meta_desc + " " + text
        if len(text) < 100:
            if title and title != url: return {"title": title, "url": url, "text": title + " " + url, "links": [], "photos": photos, "videos": videos, "thumbnail": thumbnail}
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
            if len(links) >= LINKS_PER_PAGE * 2: break
        try:
            rel_links = re.findall(r'href=["\'](/[^"/][^"\']*)["\']', html)
            for l in rel_links[:500]:
                if any(x in l for x in [".jpg",".png",".css",".js",".xml"]): continue
                full = base_domain + l
                if full not in visited and full not in seen: seen.add(full); links.append(full)
        except: pass
        domain_count = Counter(); filtered = []; random.shuffle(links)
        for link in links:
            try: domain = link.split("/")[2]
            except: domain = "unknown"
            limit = 2 if "wikipedia.org" in domain else MAX_LINKS_PER_DOMAIN
            if "wikipedia.org" in domain and "/wiki/" in link and domain_count[domain] >= 2: continue
            if domain_count[domain] < limit:
                filtered.append(link); domain_count[domain] += 1
            if len(filtered) >= LINKS_PER_PAGE: break
        print(f"Is page se {len(filtered)} link + {len(photos)} photo + {len(videos)} video mile!")
        return {"title": title, "url": url, "text": text, "links": filtered, "photos": photos, "videos": videos, "thumbnail": thumbnail}
    except Exception as e:
        print("Crawler Error:", e); return None

STOP_WORDS = {"the","is","are","was","were","and","or","a","an","in","on","at","to","of","for","with","by","from","as","it","its","this","that","these","those","be","been","has","have","had","will","would","can","could","should","ka","ki","ke","me","mai","ko","se","par","aur","hai","hain","tha","thi"}
def indexer(page_id, title, text):
    conn = get_db()
    conn.execute("DELETE FROM index_table WHERE page_id=?", (page_id,))
    title_words = set(re.findall(r'\w+', title.lower()))
    words = re.findall(r'\w+', text.lower())
    words = [w for w in words if len(w) > 2 and w not in STOP_WORDS]
    counts = Counter(words); word_count = len(words)
    for word, cnt in counts.items():
        in_title = 1 if word in title_words else 0
        tf = cnt / word_count if word_count > 0 else 0
        conn.execute("INSERT INTO index_table (word, page_id, count, in_title, tf_score) VALUES (?,?,?,?,?)", (word, page_id, cnt, in_title, tf))
    conn.execute("UPDATE pages SET word_count=? WHERE id=?", (word_count, page_id))
    conn.commit(); conn.close()

def add_page(url):
    if url in visited: return None
    visited.add(url)
    data = crawler(url)
    if not data: visited.discard(url); return None
    update_robot_live(url)
    photos_json = json.dumps(data.get("photos", [])[:10]); videos_json = json.dumps(data.get("videos", [])[:5]); thumbnail = data.get("thumbnail", "")
    conn = get_db()
    row = conn.execute("SELECT id FROM pages WHERE url=?", (url,)).fetchone()
    if row:
        page_id = row[0]; conn.execute("UPDATE pages SET title=?, text=?, thumbnail=?, photos=?, videos=? WHERE id=?", (data["title"], data["text"], thumbnail, photos_json, videos_json, page_id))
    else:
        cur = conn.execute("INSERT INTO pages (title, url, text, lang, created_at, word_count, thumbnail, photos, videos) VALUES (?,?,?,?,?,?,?,?,?)", (data["title"], url, data["text"], "hinglish", str(datetime.now()), 0, thumbnail, photos_json, videos_json)); page_id = cur.lastrowid
    conn.execute("INSERT INTO crawl_log (url, status, created_at) VALUES (?,?,?)", (url, "OK", str(datetime.now())))
    conn.execute("DELETE FROM frontier_table WHERE url=?", (url,)); conn.commit(); conn.close()
    indexer(page_id, data["title"], data["title"] + " " + data["text"])
    conn2 = get_db()
    for link in data["links"]:
        if len(frontier) >= FRONTIER_MAX: break
        if link not in visited:
            frontier.append(link)
            try: conn2.execute("INSERT OR IGNORE INTO frontier_table (url, added_at) VALUES (?,?)", (link, str(datetime.now())))
            except: pass
    conn2.commit(); conn2.close()
    if crawler_stats["today_crawled"] % BATCH_BACKUP == 0: backup_db()
    print(f"Ho gaya! {data['title']}")
    return {"id": page_id, "title": data["title"], "url": url, "thumbnail": thumbnail, "photos": data.get("photos", []), "videos": data.get("videos", [])}

def robot_ko_bhejo(name, link, address, about, photo, phone):
    def kaam():
        try:
            time.sleep(2)
            if link and link.startswith("http"):
                if link in visited: visited.remove(link)
                add_page(link)
        except Exception as e: print(f"ROBOT Error: {e}")
    threading.Thread(target=kaam, daemon=True).start()

def load_frontier_from_db():
    conn = get_db()
    for u in SEED_URLS:
        if u not in visited and u not in frontier: frontier.append(u)
    try:
        rows = conn.execute("SELECT url FROM frontier_table LIMIT 10000").fetchall()
        for r in rows:
            if len(frontier) >= FRONTIER_MAX: break
            if r[0] not in visited and r[0] not in frontier: frontier.append(r[0])
    except: pass
    conn.close(); print(f"Frontier DB se wapas! Ab {len(frontier)} link hai!")

def auto_crawler_loop():
    global crawler_running; crawler_running = True
    print("AUTO CRAWLER START! 10000/Din - GOOGLE JESA!")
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
                    try: d = temp.split("/")[2]
                    except: d = "unknown"
                    if d not in last_domains: url = temp; break
                    else: frontier.append(temp)
                if url is None and len(frontier) > 0: url = frontier.popleft()
                try: d = url.split("/")[2]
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
            print(f"Aaj ka kaam khatam! {crawled_today} page!"); backup_db(); time.sleep(60); crawler_stats["today_crawled"] = 0
        except Exception as e: print("Auto Crawler Error:", e); time.sleep(60)

def start_auto_crawler():
    conn = get_db(); rows = conn.execute("SELECT url FROM pages").fetchall()
    for r in rows: visited.add(r[0])
    conn.close(); print(f"Purane {len(visited)} page yaad hai!")
    t = threading.Thread(target=auto_crawler_loop, daemon=True); t.start()
def start_crawler_late():
    time.sleep(5)
    try:
        conn = get_db(); c = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; conn.close()
        if c == 0:
            for u in SEED_URLS[:3]:
                try: add_page(u)
                except: pass
        load_frontier_from_db(); start_auto_crawler()
    except Exception as e: print("Late Crawler Error:", e)
threading.Thread(target=start_crawler_late, daemon=True).start()

def search_with_ranking(q, page=1): return robber_es.search(q, top_k=10, page=page)

# ===== GOOGLE JESA - NAYE API =====
@app.route('/api/search')
def search():
    q = request.args.get('q','').strip()
    page = int(request.args.get('page', 1) or 1)
    if not q: return jsonify({"error":"Kuch likho!"})
    results, clean_q, suggestion, total_found = search_with_ranking(q, page=page)
    # Search log - trending ke liye
    try:
        conn = get_db(); conn.execute("INSERT INTO search_log (query, results, created_at) VALUES (?,?,?)", (q, len(results), str(datetime.now()))); conn.commit(); conn.close()
    except: pass
    if results:
        best = results[0]
        return jsonify({"title": best["title"], "answer": best["snippet"], "source": "ROBBER ELASTIC + VECTOR - Google Jesa", "url": best["url"], "photo": best.get("photo",""), "thumbnail": best.get("thumbnail",""), "photos": best.get("photos",[]), "videos": best.get("videos",[]), "results": results, "total_found": total_found, "page": page, "total_pages": math.ceil(total_found/10) or 1, "clean_query": clean_q, "did_you_mean": suggestion, "rank_info": f"Top Score: {best['score']} | Vector: {best.get('vector_score',0)}", "videos_list": [{"title": f"{q} - YouTube par dekho", "url": f"https://www.youtube.com/results?search_query={urllib.parse.quote(q)}", "thumb": ""}]})
    return jsonify({"title": q, "answer": "Ye wala mere Engine me abhi nahi hai. Crawler 10000/Din ghum raha hai!", "source": "ROBBER ELASTIC + VECTOR", "results": [], "videos": [], "did_you_mean": suggestion, "total_found": 0})

@app.route('/api/suggest')
def suggest():
    q = request.args.get('q','').strip().lower()
    if not q: return jsonify({"suggestions": []})
    conn = get_db()
    try:
        # Pehle search_log se - jo log search karte hai
        rows = conn.execute("SELECT query, COUNT(*) c FROM search_log WHERE query LIKE ? GROUP BY query ORDER BY c DESC LIMIT 5", (f"%{q}%",)).fetchall()
        sug = [r[0] for r in rows]
        # Fir index words se
        rows2 = conn.execute("SELECT DISTINCT word FROM index_table WHERE word LIKE ? LIMIT 5", (f"{q}%",)).fetchall()
        for r in rows2:
            if r[0] not in sug: sug.append(r[0])
        return jsonify({"suggestions": sug[:8]})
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
    call_java_indexer(); cpp_out = call_cpp_ranker(q); results, clean_q, suggestion, total = search_with_ranking(q)
    return jsonify({"engine": "PYTHON + JAVA + C++ + GO + ROBBER ELASTIC + VECTOR", "cpp_ranker": cpp_out or "ROBBER ELASTIC Ranking use hua", "go_gate": call_go_gate(), "results": results, "title": results[0]["title"] if results else q, "answer": results[0]["snippet"] if results else "Abhi nahi mila"})

@app.route('/api/search-v3')
def search_v3():
    q = request.args.get('q','').strip()
    page = int(request.args.get('page', 1) or 1)
    if not q: return jsonify({"error":"Kuch likho!"})
    results, clean_q, suggestion, total = search_with_ranking(q, page=page)
    return jsonify({"engine": "PYTHON + JAVA + C++ + GO + ROBBER ELASTIC + VECTOR + 10000 CRAWL + PHOTO VIDEO", "query": q, "clean_query": clean_q, "did_you_mean": suggestion, "total_found": total, "results": results, "title": results[0]["title"] if results else q, "answer": results[0]["snippet"] if results else "Abhi nahi mila", "es_on": True, "vector_on": True, "es_type": "ROBBER ELASTIC + VECTOR", "photo": results[0].get("photo","") if results else ""})

@app.route('/api/discover')
def discover():
    today = date.today().isoformat()
    results,_,_,_ = robber_es.search("news today India cricket gold weather "+today, top_k=12)
    return jsonify({"date": today, "discover": results, "trending": ["Cricket","Gold Price","Weather","News","Bijli"], "gold": "₹1,28,775", "weather": "Chaibasa 23°C"})

@app.route('/api/elastic-size')
def elastic_size():
    size = os.path.getsize(DB_PATH) if os.path.exists(DB_PATH) else 0
    conn = get_db(); p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; conn.close()
    return jsonify({"elastic_name": "ROBBER ELASTIC", "size_bytes": size, "size_KB": round(size/1024,2), "size_MB": round(size/1024/1024,2), "size_GB": round(size/1024/1024/1024,4), "pages": p})

@app.route('/api/submit-link', methods=['POST'])
def submit_link():
    d = request.json or request.form or {}
    url = d.get('url') or d.get('link') or ""
    url = url.strip()
    if not url: return jsonify({"ok": False, "msg": "Link to do!"})
    if not url.startswith("http"): url = "https://" + url
    conn = get_db(); conn.execute("INSERT OR IGNORE INTO submitted_links (url, submitted_at, status) VALUES (?,?,?)", (url, str(datetime.now()), "pending")); conn.commit(); conn.close()
    ping_google_and_robber(url)
    threading.Thread(target=lambda: add_page(url) if url not in visited else None, daemon=True).start()
    return jsonify({"ok": True, "msg": f"✅ Ho Gaya! Google Ko Bhi Bata Diya, Robber Ko Bhi Bata Diya! Robot Abhi {url} Pe Ja Raha Hai!", "url": url})

@app.route('/sitemap.xml')
def sitemap_xml():
    conn = get_db(); rows = conn.execute("SELECT url, created_at FROM pages ORDER BY id DESC LIMIT 5000").fetchall(); conn.close()
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for url, created in rows:
        xml += f"<url><loc>{url}</loc><lastmod>{str(created)[:10]}</lastmod></url>\n"
    xml += '</urlset>'
    return xml, 200, {'Content-Type': 'application/xml'}

@app.route('/robots.txt')
def robots_txt():
    return "User-agent: *\nAllow: /\nSitemap: /sitemap.xml\n", 200, {'Content-Type': 'text/plain'}

@app.route('/api/engine-info')
def engine_info():
    return jsonify({"boss": "PYTHON - Crawler + API + Elastic + Vector", "indexer": "JAVA - Indexer.java", "ranker": "C++ - ranker.cpp", "gate": "GO - server.go Port 8080", "search": "ROBBER ELASTIC + VECTOR - Google Jesa - TF-IDF + Cosine + Fresh Boost", "crawl": "10000 Pages/Din - Pura Internet - Photo+Video", "status": "GOOGLE JESA + USSE MAST!", "db": DB_PATH, "es_on": True, "vector_on": True})

@app.route('/api/crawler-status')
def crawler_status():
    conn = get_db(); p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]; total_index = conn.execute("SELECT COUNT(*) FROM index_table").fetchone()[0]; logs = conn.execute("SELECT url, created_at FROM crawl_log ORDER BY id DESC LIMIT 10").fetchall(); conn.close()
    return jsonify({"running": crawler_running, "total_pages": p, "total_words": w, "total_index_entries": total_index, "frontier_left": len(frontier), "frontier_max": FRONTIER_MAX, "today_crawled": crawler_stats["today_crawled"], "max_per_day": MAX_PAGES_PER_DAY, "last_url": crawler_stats["last_url"], "robot_abhi": crawler_stats["robot_abhi"], "last_time": crawler_stats["last_time"], "last_active": crawler_stats["last_active"], "db_path": DB_PATH, "backup_exists": os.path.exists(BACKUP_PATH), "es_on": True, "vector_on": True, "es_type": "ROBBER ELASTIC + VECTOR", "recent": [{"url": l[0], "time": l[1]} for l in logs]})

@app.route('/api/crawl-now', methods=['POST'])
def crawl_now():
    d = request.json or {}; url = d.get('url','')
    if url:
        if url in visited: visited.remove(url)
        result = add_page(url)
        if result: return jsonify({"ok": True, "msg": f"Crawl + Index + Elastic + Vector + Photo Video ho gaya! {result['title']}", "photos": result.get("photos",[]), "videos": result.get("videos",[])})
        return jsonify({"ok": True, "msg": "Is URL se data nahi mila!"})
    if len(frontier) == 0: load_frontier_from_db()
    count = 0
    for _ in range(10):
        if len(frontier) > 0:
            u = frontier.popleft()
            if u in visited: continue
            if add_page(u): count += 1
    return jsonify({"ok": True, "msg": f"{count} Website abhi Crawl + Photo + Video kar li!"})

@app.route('/api/load-sitemap', methods=['POST'])
def load_sitemap_api():
    n1 = load_sitemap(); n2 = load_wiki_api()
    return jsonify({"ok": True, "msg": f"Sitemap se {n1} + Wiki API se {n2} URL mil gaye! Frontier me {len(frontier)} hai!"})

@app.route('/api/stats')
def stats():
    conn = get_db(); p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]; conn.close()
    return jsonify({"pages": p, "words": w, "status": "ENGINE ON - GOOGLE JESA", "db_path": DB_PATH, "es_on": True, "vector_on": True, "robot_abhi": crawler_stats["robot_abhi"], "last_active": crawler_stats["last_active"]})

@app.route('/api/backup-now', methods=['POST'])
def backup_now_api():
    backup_db(); return jsonify({"ok": True, "msg": "Backup Ho Gaya! Data Safe Hai!", "backup_path": BACKUP_PATH})

CONSOLE_KEY = os.environ.get("CONSOLE_KEY", "CHANGE-ME-IN-RENDER")
def check_console(): return request.args.get('console_key') == CONSOLE_KEY or request.headers.get('X-Console-Key') == CONSOLE_KEY
@app.route('/api/console/live')
def console_live():
    if not check_console(): return jsonify({"ok": False, "msg": "Galat Console Key!"}), 403
    try:
        conn = get_db(); p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]; total_index = conn.execute("SELECT COUNT(*) FROM index_table").fetchone()[0]; comp = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]; logs = conn.execute("SELECT url, created_at FROM crawl_log ORDER BY id DESC LIMIT 10").fetchall(); comps = conn.execute("SELECT name, link, address, about, photo, phone FROM companies ORDER BY id DESC LIMIT 20").fetchall(); conn.close()
        return jsonify({"ok": True, "live": {"abhi_dekh_raha_hai": crawler_stats["robot_abhi"], "robot_abhi": crawler_stats["robot_abhi"], "last_time": crawler_stats["last_time"], "last_active": crawler_stats["last_active"], "today_crawled": crawler_stats["today_crawled"], "frontier_left": len(frontier), "recent": [{"url": l[0], "time": l[1]} for l in logs]}, "total": {"pages": p, "words": w, "total_index": total_index, "companies": comp}, "companies": [{"name": c[0], "link": c[1], "address": c[2], "about": c[3], "photo": c[4], "phone": c[5]} for c in comps]})
    except Exception as e: return jsonify({"ok": False, "msg": str(e)})

@app.route('/api/console/add-company', methods=['POST'])
def console_add_company():
    if not check_console(): return jsonify({"ok": False, "msg": "Galat Console Key!"}), 403
    d = request.json or {}; name = d.get('name','').strip(); link = d.get('link','') or d.get('url','') or d.get('website',''); address = d.get('address',''); about = d.get('about',''); photo = d.get('photo',''); phone = d.get('phone','')
    if not name and not link: return jsonify({"ok": False, "msg": "Naam ya Link to do!"})
    if not name: name = link
    if not about: about = f"{name} - {address} - Official Website"
    conn = get_db(); conn.execute("INSERT INTO companies (name, address, about, photo, link, phone, created_at) VALUES (?,?,?,?,?,?,?)", (name, address, about, photo, link, phone, str(datetime.now()))); full_text = f"{name} {about} {address} {link} {phone}"; final_url = link if link else f"company://{name}"; photos_json = json.dumps([photo] if photo else []); conn.execute("INSERT OR REPLACE INTO pages (title, url, text, lang, created_at, word_count, thumbnail, photos, videos) VALUES (?,?,?,?,?,?,?,?,?)", (name, final_url, full_text, "hinglish", str(datetime.now()), len(full_text.split()), photo, photos_json, "[]")); page_id = conn.execute("SELECT id FROM pages WHERE url=?", (final_url,)).fetchone()[0]; conn.commit(); conn.close()
    try: indexer(page_id, name, full_text)
    except: pass
    robot_ko_bhejo(name, link, address, about, photo, phone)
    ping_google_and_robber(link) if link else None
    return jsonify({"ok": True, "msg": f"✅ {name} Add Ho Gaya! Robot + ROBBER ELASTIC + VECTOR + Photo me chala gaya! Google Ko Bhi Bata Diya!"})

@app.route('/api/console/rank', methods=['POST'])
def console_rank():
    if not check_console(): return jsonify({"ok": False, "msg": "Galat Console Key!"}), 403
    d = request.json or {}; q = d.get('query','') or d.get('q','')
    if not q: return jsonify({"ok": False, "msg": "Query do!"})
    results, clean_q, suggestion, total = search_with_ranking(q)
    return jsonify({"ok": True, "query": q, "clean_query": clean_q, "results": results, "vector_results": results})

@app.route('/')
def home(): return send_file('index.html')
if __name__=='__main__':
    port=int(os.environ.get("PORT", 5000)); app.run(host='0.0.0.0', port=port)
