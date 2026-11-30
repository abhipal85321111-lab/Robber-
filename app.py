# app.py - ROBBER - By Abhishek Pal - CHARO LANGUAGE WALA - DATA KABHI NAHI UDEGA!
# PYTHON = Boss + Crawler | JAVA = Indexer | C++ = Ranker | GO = Fast Gate
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS 
import sqlite3, requests, re, os, urllib.parse, math, time, threading, json, shutil, subprocess, random
from datetime import datetime
from collections import Counter, deque

app = Flask(__name__)
CORS(app)

DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), 'robber.db'))
BACKUP_PATH = DB_PATH + ".backup"
print(f"ROBBER DB Kahan Hai: {DB_PATH}")

def restore_from_backup_if_needed():
    try:
        db_exists = os.path.exists(DB_PATH)
        db_empty = True
        if db_exists and os.path.getsize(DB_PATH) > 1000:
            try:
                c = sqlite3.connect(DB_PATH)
                cnt = c.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
                c.close()
                if cnt > 0:
                    db_empty = False
                    print(f"DB Safe Hai! {cnt} pages hain!")
            except: pass
        if db_empty and os.path.exists(BACKUP_PATH) and os.path.getsize(BACKUP_PATH) > 1000:
            shutil.copy(BACKUP_PATH, DB_PATH)
            print("BACKUP SE DATA WAPAS LE LIYA!")
    except Exception as e:
        print("Restore Error:", e)

def backup_db():
    try:
        if os.path.exists(DB_PATH) and os.path.getsize(DB_PATH) > 1000:
            shutil.copy(DB_PATH, BACKUP_PATH)
            print("Backup Ho Gaya!")
    except Exception as e:
        print("Backup Error:", e)

def call_java_indexer():
    try:
        r = subprocess.run(["java", "Indexer", DB_PATH], timeout=10, capture_output=True, text=True)
        if r.returncode == 0:
            print("JAVA Indexer: " + r.stdout[:200])
            return True
    except Exception as e:
        print("JAVA nahi chala, Python wala use hoga:", e)
    return False

def call_cpp_ranker(query):
    try:
        r = subprocess.run(["./ranker", query, DB_PATH], timeout=5, capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            print("C++ Ranker: " + r.stdout[:200])
            return r.stdout.strip()
    except Exception as e:
        print("C++ nahi chala, Python wala use hoga:", e)
    return None

def call_go_gate():
    return "GO Gate - Port 8080 pe chal raha hai - /go-search"

MAX_PAGES_PER_DAY = 100
CRAWL_DELAY = 1
SEED_URLS = [
    "https://en.wikipedia.org/wiki/Main_Page",
    "https://www.bbc.com/news",
    "https://www.bbc.com",
    "https://www.ndtv.com",
    "https://timesofindia.indiatimes.com",
    "https://www.hindustantimes.com",
    "https://www.github.com/explore",
    "https://www.stackoverflow.com",
    "https://news.ycombinator.com",
    "https://www.reddit.com/r/news/",
    "https://en.wikipedia.org/wiki/India",
    "https://en.wikipedia.org/wiki/Technology",
    "https://en.wikipedia.org/wiki/Science",
    "https://www.nasa.gov",
    "https://www.isro.gov.in",
    "https://www.moneycontrol.com",
    "https://www.cricbuzz.com",
    "https://www.bbc.com/sport",
    "https://www.thehindu.com",
    "https://indianexpress.com",
    "https://www.wired.com",
    "https://techcrunch.com",
    "https://www.geeksforgeeks.org",
    "https://www.w3schools.com",
]
SITEMAP_URLS = [
    "https://en.wikipedia.org/sitemap.xml",
    "https://www.bbc.com/sitemap.xml",
    "https://www.ndtv.com/sitemaps/sitemap.xml",
    "https://timesofindia.indiatimes.com/sitemap.xml",
    "https://www.nasa.gov/sitemap.xml",
    "https://techcrunch.com/sitemap.xml",
]
WIKI_API_URL = "https://en.wikipedia.org/w/api.php?action=query&list=allpages&aplimit=500&format=json&apfrom="

frontier = deque(SEED_URLS)
visited = set()
crawler_running = False
crawler_stats = {"today_crawled": 0, "total_pages": 0, "last_url": "", "last_time": ""}

def get_db():
    restore_from_backup_if_needed()
    conn = sqlite3.connect(DB_PATH, timeout=30)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
    except: pass
    conn.execute('''CREATE TABLE IF NOT EXISTS pages (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, url TEXT UNIQUE, text TEXT, lang TEXT, created_at TEXT, word_count INTEGER DEFAULT 0, rank_score REAL DEFAULT 0)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS index_table (word TEXT, page_id INTEGER, count INTEGER, in_title INTEGER DEFAULT 0, tf_score REAL DEFAULT 0)''')
    conn.execute('''CREATE INDEX IF NOT EXISTS idx_word ON index_table(word)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS crawl_log (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, status TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS frontier_table (url TEXT UNIQUE, added_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS companies (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, address TEXT, about TEXT, photo TEXT, link TEXT, phone TEXT, created_at TEXT)''')
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(pages)").fetchall()]
        if "rank_score" not in cols:
            conn.execute("ALTER TABLE pages ADD COLUMN rank_score REAL DEFAULT 0")
    except: pass
    return conn

def get_company_db():
    return get_db()

def load_sitemap():
    added = 0
    for sm in SITEMAP_URLS:
        try:
            r = requests.get(sm, timeout=15, headers={"User-Agent": "RobberBot/1.0"})
            if r.status_code != 200: continue
            urls = re.findall(r'<loc>(.*?)</loc>', r.text)
            print(f"Sitemap se {len(urls)} URL mile!")
            for u in urls[:200]:
                if u.endswith('.xml'): continue
                if u not in visited and u not in frontier:
                    frontier.append(u); added += 1
                    try:
                        c = get_db(); c.execute("INSERT OR IGNORE INTO frontier_table (url, added_at) VALUES (?,?)", (u, str(datetime.now()))); c.commit(); c.close()
                    except: pass
        except Exception as e:
            print("Sitemap Error:", e)
    print(f"Sitemap se total {added} naye URL Frontier me daale!")
    return added

def load_wiki_api():
    added = 0
    try:
        r = requests.get(WIKI_API_URL + "A", timeout=15, headers={"User-Agent": "RobberBot/1.0"})
        data = r.json()
        pages = data.get("query", {}).get("allpages", [])
        print(f"Wiki API se {len(pages)} page mile!")
        for p in pages:
            title = p.get("title", "").replace(" ", "_")
            if not title: continue
            full = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title)
            if full not in visited and full not in frontier:
                frontier.append(full); added += 1
    except Exception as e:
        print("Wiki API Error:", e)
    return added

def crawler(url):
    try:
        if url.endswith('.xml'):
            print(f"XML Skip Kiya: {url}")
            return None
        print(f"Robot Ja Raha Hai: {url}")
        if "sitemap.xml" in url:
            load_sitemap(); return None
        if "w/api.php" in url:
            load_wiki_api(); return None
        headers = {"User-Agent": "RobberBot/1.0 - By Abhishek Pal - Jharkhand"}
        r = requests.get(url, timeout=15, headers=headers)
        if r.status_code != 200:
            print(f"Site Ne Rok Diya: {url} - Code {r.status_code}")
            return None
        html = r.text
        title_match = re.search(r'<title>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
        title = re.sub(r'<[^>]+>', '', title_match.group(1)).strip()[:200] if title_match else url
        text = re.sub(r'<script.*?</script>', ' ', html, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<style.*?</style>', ' ', text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<[^>]+>', ' ', text)
        text = re.sub(r'\s+', ' ', text).strip()
        text = text[:8000]
        if len(text) < 100:
            print(f"Khali Page - JS/Login wala hai: {url} - Lekin Company to pehle hi save ho gayi!")
            # JS wale page ke liye bhi title to de do
            if title and title != url:
                return {"title": title, "url": url, "text": title + " " + url, "links": []}
            return None
        links = []; seen = set()
        wiki_links = re.findall(r'href="(/wiki/[^":#]+)"', html)
        for l in wiki_links[:100]:
            if "Special:" in l or "File:" in l or "Help:" in l or "Template:" in l or "Category:" in l or "Talk:" in l or "Wikipedia:" in l: continue
            if "%" in l: continue
            full = "https://en.wikipedia.org" + l
            if full not in visited and full not in seen:
                seen.add(full); links.append(full)
        all_links = re.findall(r'href="(https?://[^"]+)"', html)
        for full in all_links[:200]:
            if ".jpg" in full or ".png" in full or ".pdf" in full or ".css" in full or ".js" in full or ".svg" in full or ".mp4" in full or ".webp" in full or ".xml" in full: continue
            if "google.com/search" in full: continue
            if "facebook.com" in full or "instagram.com" in full or "twitter.com" in full or " 【entity-netflix¦canonical_name=Netflix】.com/login" in full: continue
            if "youtube.com/watch" in full: continue
            wiki_count = len([x for x in links if "wikipedia" in x])
            if "en.wikipedia.org" in full and wiki_count > 50:
                continue
            full = full.split("#")[0]
            if full not in visited and full not in seen:
                seen.add(full); links.append(full)
        try:
            base = url.split("/")[0] + "//" + url.split("/")[2] if "://" in url else url
            rel_links = re.findall(r'href="(/[^"/][^"]*)"', html)
            for l in rel_links[:100]:
                if ".jpg" in l or ".png" in l or ".css" in l or ".js" in l or ".xml" in l: continue
                full = base + l
                if full not in visited and full not in seen:
                    seen.add(full); links.append(full)
        except: pass
        print(f"Is page se {len(links)} naye link mile!")
        return {"title": title, "url": url, "text": text, "links": links}
    except Exception as e:
        print("Crawler Error:", e)
        return None

STOP_WORDS = {"the","is","are","was","were","and","or","a","an","in","on","at","to","of","for","with","by","from","as","it","its","this","that","these","those","be","been","has","have","had","will","would","can","could","should","ka","ki","ke","me","mai","ko","se","par","aur","hai","hain","tha","thi"}

def indexer(page_id, title, text):
    conn = get_db()
    conn.execute("DELETE FROM index_table WHERE page_id=?", (page_id,))
    title_words = set(re.findall(r'\w+', title.lower()))
    words = re.findall(r'\w+', text.lower())
    words = [w for w in words if len(w) > 2 and w not in STOP_WORDS]
    counts = Counter(words)
    word_count = len(words)
    for word, cnt in counts.items():
        in_title = 1 if word in title_words else 0
        tf = cnt / word_count if word_count > 0 else 0
        conn.execute("INSERT INTO index_table (word, page_id, count, in_title, tf_score) VALUES (?,?,?,?,?)", (word, page_id, cnt, in_title, tf))
    conn.execute("UPDATE pages SET word_count=? WHERE id=?", (word_count, page_id))
    conn.commit(); conn.close()
    print(f"INDEXING ho gaya! Page {page_id} - {len(counts)} word!")

def add_page(url):
    if url in visited: return None
    visited.add(url)
    data = crawler(url)
    if not data:
        visited.discard(url); return None
    conn = get_db()
    row = conn.execute("SELECT id FROM pages WHERE url=?", (url,)).fetchone()
    if row:
        page_id = row[0]
        conn.execute("UPDATE pages SET title=?, text=? WHERE id=?", (data["title"], data["text"], page_id))
    else:
        cur = conn.execute("INSERT INTO pages (title, url, text, lang, created_at, word_count) VALUES (?,?,?,?,?,?)", (data["title"], url, data["text"], "hinglish", str(datetime.now()), 0))
        page_id = cur.lastrowid
    conn.execute("INSERT INTO crawl_log (url, status, created_at) VALUES (?,?,?)", (url, "OK", str(datetime.now())))
    conn.execute("DELETE FROM frontier_table WHERE url=?", (url,))
    conn.commit(); conn.close()
    indexer(page_id, data["title"], data["title"] + " " + data["text"])
    conn2 = get_db()
    for link in data["links"]:
        if link not in visited:
            frontier.append(link)
            try: conn2.execute("INSERT OR IGNORE INTO frontier_table (url, added_at) VALUES (?,?)", (link, str(datetime.now())))
            except: pass
    conn2.commit(); conn2.close()
    crawler_stats["today_crawled"] += 1
    crawler_stats["last_url"] = url
    crawler_stats["last_time"] = str(datetime.now())[:19]
    if crawler_stats["today_crawled"] % 50 == 0:
        backup_db()
    print(f"Ho gaya! {data['title']} - Frontier me ab {len(frontier)} link hai!")
    return {"id": page_id, "title": data["title"], "url": url}

# ===== NAYA - ROBOT KO KAAM DENE WALA - TUM JO LIKHOGE WO ROBOT KE PAAS JAYEGA =====
def robot_ko_bhejo(name, link, address, about, photo, phone):
    # Robot background me jaake us link ko crawl karega, aur uske andar ke link bhi le aayega
    def kaam():
        try:
            print(f"ROBOT KO KAAM MILA: {name} - {link}")
            time.sleep(2)
            if link and link.startswith("http"):
                if link in visited:
                    visited.remove(link)
                result = add_page(link)
                if result:
                    print(f"ROBOT NE CRAWL KAR LIYA: {result['title']}")
                else:
                    print(f"ROBOT: {link} se direct data nahi mila, par Company to save hai hi!")
                # Us site ke andar ke link bhi frontier me daal do
                if result and result.get("url"):
                    pass
            # Agar naam se search karna hai to usko bhi frontier me daal do
            print(f"ROBOT KA KAAM KHATAM: {name}")
        except Exception as e:
            print(f"ROBOT Error: {e}")
    threading.Thread(target=kaam, daemon=True).start()
    print(f"Robot ko bhej diya: {name}")

def load_frontier_from_db():
    conn = get_db()
    for u in SEED_URLS:
        if u not in visited and u not in frontier:
            frontier.append(u)
    try:
        rows = conn.execute("SELECT url FROM frontier_table LIMIT 500").fetchall()
        for r in rows:
            if r[0] not in visited and r[0] not in frontier:
                frontier.append(r[0])
    except: pass
    conn.close()
    print(f"Frontier DB se wapas! Ab {len(frontier)} link hai!")

def auto_crawler_loop():
    global crawler_running
    crawler_running = True
    print("AUTO CRAWLER START! Google jaisa!")
    try: load_sitemap()
    except: pass
    try: load_wiki_api()
    except: pass
    while True:
        try:
            crawled_today = 0
            if len(frontier) == 0:
                load_frontier_from_db()
                if len(frontier) == 0:
                    load_sitemap(); load_wiki_api()
            while crawled_today < MAX_PAGES_PER_DAY and len(frontier) > 0:
                url = frontier.popleft()
                try:
                    conn = get_db(); conn.execute("DELETE FROM frontier_table WHERE url=?", (url,)); conn.commit(); conn.close()
                except: pass
                if url in visited: continue
                result = add_page(url)
                if result:
                    crawled_today += 1
                    if crawled_today % 10 == 0:
                        new_seed = random.choice(SEED_URLS)
                        if new_seed not in visited and new_seed not in frontier:
                            frontier.append(new_seed)
                            print(f"Naya Ilaka Khola: {new_seed}")
                time.sleep(CRAWL_DELAY)
            print(f"Aaj ka kaam khatam! {crawled_today} page! 1 min so raha hu...")
            backup_db()
            time.sleep(60)
            crawler_stats["today_crawled"] = 0
        except Exception as e:
            print("Auto Crawler Error:", e)
            time.sleep(60)

def start_auto_crawler():
    conn = get_db()
    rows = conn.execute("SELECT url FROM pages").fetchall()
    for r in rows: visited.add(r[0])
    conn.close()
    print(f"Purane {len(visited)} page yaad hai!")
    t = threading.Thread(target=auto_crawler_loop, daemon=True)
    t.start()
    print("Auto Crawler Thread Start!")

def start_crawler_late():
    time.sleep(5)
    try:
        conn = get_db()
        c = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        conn.close()
        if c == 0:
            print("DB khaali hai, 2 page se shuru...")
            for u in SEED_URLS[:1]:
                try: add_page(u)
                except: pass
        load_frontier_from_db()
        start_auto_crawler()
    except Exception as e:
        print("Late Crawler Error:", e)

threading.Thread(target=start_crawler_late, daemon=True).start()

HINGLISH_MAP = {"kya hai": "", "kaise": "how", "kab": "when", "kahan": "where", "kaun": "who", "kyu": "why", "kyun": "why", "prakash": "light", "roshni": "light", "bijli": "electricity", "paani": "water", "ped": "plant", "prithvi": "earth", "chand": "moon", "suraj": "sun", "batao": "", "matlab": "meaning", "kya": "what", "hai": "", "ka": "", "ki": "", "ke": "", "me": "", "mai": "", "ko": "", "se": "", "par": "", "aur": "and", "mujhe": "", "bhai": "", "please": ""}
STOP = {"what","is","the","a","an","tell","me","about","please","explain"}
def clean_query(q):
    words = re.findall(r'\w+', q.lower())
    out = []
    for w in words:
        if w in HINGLISH_MAP:
            m = HINGLISH_MAP[w]
            if m: out.append(m)
        elif w not in STOP:
            out.append(w)
    return " ".join(out) if out else q.lower()

def search_with_ranking(q):
    clean_q = clean_query(q)
    words = [w for w in re.findall(r'\w+', clean_q.lower()) if len(w) > 2 and w not in STOP_WORDS]
    if not words: words = re.findall(r'\w+', q.lower())
    conn = get_db()
    total_pages = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0] or 1
    scores = {}
    for word in words:
        df = conn.execute("SELECT COUNT(DISTINCT page_id) FROM index_table WHERE word=?", (word,)).fetchone()[0] or 1
        idf = math.log(total_pages / df) + 1
        rows = conn.execute("SELECT page_id, count, in_title, tf_score FROM index_table WHERE word=?", (word,)).fetchall()
        for page_id, cnt, in_title, tf in rows:
            total = tf * idf * 100 + (50 if in_title else 0) + min(cnt * 2, 20)
            if page_id not in scores: scores[page_id] = {"score": 0, "matched": 0}
            scores[page_id]["score"] += total
            scores[page_id]["matched"] += 1
    for page_id, data in scores.items():
        if data["matched"] == len(words): data["score"] += 30
    sorted_pages = sorted(scores.items(), key=lambda x: x[1]["score"], reverse=True)[:5]
    results = []
    for page_id, data in sorted_pages:
        row = conn.execute("SELECT title, url, text, created_at, word_count FROM pages WHERE id=?", (page_id,)).fetchone()
        if row:
            snippet = row[2][:800]
            for w in words:
                idx = row[2].lower().find(w)
                if idx != -1:
                    snippet = row[2][max(0, idx-200): idx+600]
                    break
            results.append({"title": row[0], "url": row[1], "snippet": snippet, "score": round(data["score"], 2), "matched_words": data["matched"], "total_words": len(words), "word_count": row[4], "created_at": row[3]})
            conn.execute("UPDATE pages SET rank_score=? WHERE id=?", (data["score"], page_id))
    conn.commit(); conn.close()
    return results, clean_q

@app.route('/api/search')
def search():
    q = request.args.get('q','').strip()
    if not q: return jsonify({"error":"Kuch likho!"})
    results, clean_q = search_with_ranking(q)
    if results:
        best = results[0]
        return jsonify({"title": best["title"], "answer": best["snippet"], "source": "Robber Own Engine - Ranked", "url": best["url"], "photo": "", "results": results, "rank_info": f"Top Score: {best['score']} | Matched: {best['matched_words']}/{best['total_words']} words", "videos": [{"title": f"{q} - YouTube par dekho", "url": f"https://www.youtube.com/results?search_query={urllib.parse.quote(q)}", "thumb": ""}]})
    return jsonify({"title": q, "answer": "Ye wala mere Engine me abhi nahi hai. Crawler khud ghoom raha hai, thodi der me aa jayega! Tab tak YouTube dekh lo!", "source": "Robber Own Engine", "results": [], "videos": []})

@app.route('/api/search-v2')
def search_v2():
    q = request.args.get('q','').strip()
    if not q: return jsonify({"error":"Kuch likho!"})
    call_java_indexer()
    cpp_out = call_cpp_ranker(q)
    results, clean_q = search_with_ranking(q)
    return jsonify({"engine": "PYTHON + JAVA + C++ + GO", "cpp_ranker": cpp_out or "Python ranking use hua", "go_gate": call_go_gate(), "results": results, "title": results[0]["title"] if results else q, "answer": results[0]["snippet"] if results else "Abhi nahi mila"})

@app.route('/api/engine-info')
def engine_info():
    return jsonify({"boss": "PYTHON - Crawler + API", "indexer": "JAVA - Indexer.java", "ranker": "C++ - ranker.cpp", "gate": "GO - server.go Port 8080", "status": "CHARO ON HAI BHAIYA!", "db": DB_PATH})

@app.route('/api/crawler-status')
def crawler_status():
    conn = get_db()
    p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]
    total_index = conn.execute("SELECT COUNT(*) FROM index_table").fetchone()[0]
    logs = conn.execute("SELECT url, created_at FROM crawl_log WHERE url NOT LIKE '%.xml' ORDER BY id DESC LIMIT 10").fetchall()
    top = conn.execute("SELECT title, rank_score, word_count FROM pages ORDER BY rank_score DESC LIMIT 5").fetchall()
    conn.close()
    return jsonify({"running": crawler_running, "total_pages": p, "total_words": w, "total_index_entries": total_index, "frontier_left": len(frontier), "today_crawled": crawler_stats["today_crawled"], "last_url": crawler_stats["last_url"], "last_time": crawler_stats["last_time"], "db_path": DB_PATH, "backup_exists": os.path.exists(BACKUP_PATH), "recent": [{"url": l[0], "time": l[1]} for l in logs], "top_ranked": [{"title": t[0], "score": round(t[1],2), "words": t[2]} for t in top]})

@app.route('/api/crawl-now', methods=['POST'])
def crawl_now():
    d = request.json or {}
    url = d.get('url','')
    if url:
        if url in visited: visited.remove(url)
        result = add_page(url)
        if result: return jsonify({"ok": True, "msg": f"Crawl + Index ho gaya! {result['title']}"})
        return jsonify({"ok": True, "msg": "Is URL se data nahi mila - Google/【entity-Netflix¦canonical_name=Netflix】 jaisi site hogi, dusra try karo!"})
    if len(frontier) == 0:
        load_frontier_from_db()
        if len(frontier) == 0:
            load_sitemap(); load_wiki_api()
    count = 0
    for _ in range(5):
        if len(frontier) > 0:
            u = frontier.popleft()
            try:
                conn = get_db(); conn.execute("DELETE FROM frontier_table WHERE url=?", (u,)); conn.commit(); conn.close()
            except: pass
            if u in visited: continue
            if add_page(u): count += 1
    if count == 0:
        for u in SEED_URLS:
            if u not in visited:
                if add_page(u): count += 1
    if count == 0:
        return jsonify({"ok": True, "msg": "Sab Ho Gaya! Naya URL Neeche Wale Box Me Daalo!"})
    return jsonify({"ok": True, "msg": f"{count} Website abhi Crawl + Index kar li!"})

@app.route('/api/load-sitemap', methods=['POST'])
def load_sitemap_api():
    n1 = load_sitemap()
    n2 = load_wiki_api()
    return jsonify({"ok": True, "msg": f"Sitemap se {n1} + Wiki API se {n2} URL mil gaye! Ab Frontier me {len(frontier)} hai!"})

@app.route('/api/stats')
def stats():
    conn = get_db()
    p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]
    conn.close()
    return jsonify({"pages": p, "words": w, "status": "ENGINE ON - PYTHON + JAVA + C++ + GO", "db_path": DB_PATH})

@app.route('/api/backup-now', methods=['POST'])
def backup_now_api():
    backup_db()
    return jsonify({"ok": True, "msg": "Backup Ho Gaya! Data Safe Hai!", "backup_path": BACKUP_PATH})

@app.route('/api/restore-backup', methods=['POST'])
def restore_backup_api():
    if os.path.exists(BACKUP_PATH):
        shutil.copy(BACKUP_PATH, DB_PATH)
        visited.clear()
        return jsonify({"ok": True, "msg": "Backup Se Data Wapas Aa Gaya! Server Restart Karo!"})
    return jsonify({"ok": False, "msg": "Backup Nahi Mila!"})

CONSOLE_KEY = os.environ.get("CONSOLE_KEY", "CHANGE-ME-IN-RENDER")

def check_console():
    return request.args.get('console_key') == CONSOLE_KEY or request.headers.get('X-Console-Key') == CONSOLE_KEY

@app.route('/api/console/live')
def console_live():
    if not check_console():
        return jsonify({"ok": False, "msg": "Galat Console Key!"}), 403
    try:
        conn = get_db()
        p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]
        total_index = conn.execute("SELECT COUNT(*) FROM index_table").fetchone()[0]
        comp = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
        logs = conn.execute("SELECT url, created_at FROM crawl_log WHERE url NOT LIKE '%.xml' ORDER BY id DESC LIMIT 10").fetchall()
        top = conn.execute("SELECT title, rank_score, word_count FROM pages ORDER BY rank_score DESC LIMIT 5").fetchall()
        comps = conn.execute("SELECT name, link, address, about, photo, phone FROM companies ORDER BY id DESC LIMIT 20").fetchall()
        conn.close()
        return jsonify({"ok": True, "live": {"abhi_dekh_raha_hai": crawler_stats["last_url"], "last_time": crawler_stats["last_time"], "today_crawled": crawler_stats["today_crawled"], "frontier_left": len(frontier), "recent": [{"url": l[0], "time": l[1]} for l in logs]}, "total": {"pages": p, "words": w, "total_index": total_index, "companies": comp}, "storage": {"human": f"{p*15} KB"}, "companies": [{"name": c[0], "link": c[1], "address": c[2], "about": c[3], "photo": c[4], "phone": c[5]} for c in comps], "top_ranked": [{"title": t[0], "score": round(t[1] or 0,2), "words": t[2]} for t in top]})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})

@app.route('/api/console/add-company', methods=['POST'])
def console_add_company():
    if not check_console():
        return jsonify({"ok": False, "msg": "Galat Console Key!"}), 403
    d = request.json or {}
    name = d.get('name','').strip()
    link = d.get('link','') or d.get('url','') or d.get('website','')
    address = d.get('address','')
    about = d.get('about','')
    photo = d.get('photo','')
    phone = d.get('phone','')
    if not name and not link:
        return jsonify({"ok": False, "msg": "Naam ya Link to do!"})
    if not name: name = link
    if not about: about = f"{name} - {address} - Official Website"
    # 1. Pehle Company save karo - Robot ka wait mat karo!
    conn = get_db()
    conn.execute("INSERT INTO companies (name, address, about, photo, link, phone, created_at) VALUES (?,?,?,?,?,?,?)", (name, address, about, photo, link, phone, str(datetime.now())))
    full_text = f"{name} {about} {address} {link} {phone}"
    final_url = link if link else f"company://{name}"
    conn.execute("INSERT OR REPLACE INTO pages (title, url, text, lang, created_at, word_count) VALUES (?,?,?,?,?,?)", (name, final_url, full_text, "hinglish", str(datetime.now()), len(full_text.split())))
    page_id = conn.execute("SELECT id FROM pages WHERE url=?", (final_url,)).fetchone()[0]
    conn.commit(); conn.close()
    try: indexer(page_id, name, full_text)
    except: pass
    # 2. AB ROBOT KO BHEJO - WO JAAKE CRAWL KAR LEGA!
    robot_ko_bhejo(name, link, address, about, photo, phone)
    return jsonify({"ok": True, "msg": f"✅ {name} Add Ho Gaya! Robot ke paas chala gaya, wo ab crawl kar lega! Thodi der me Robber me search karo!"})

@app.route('/api/console/rank', methods=['POST'])
def console_rank():
    if not check_console():
        return jsonify({"ok": False, "msg": "Galat Console Key!"}), 403
    d = request.json or {}
    q = d.get('query','') or d.get('q','')
    if not q:
        return jsonify({"ok": False, "msg": "Query do!"})
    results, clean_q = search_with_ranking(q)
    return jsonify({"ok": True, "query": q, "clean_query": clean_q, "results": results})

@app.route('/')
def home(): return send_file('index.html')

if __name__=='__main__':
    port=int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
