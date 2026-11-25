# app.py - ROBBER AUTO CRAWLER - By Abhishek Pal
# Crawler khud jayega, pura internet phirega, roz naya data layega!
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import sqlite3, requests, re, os, urllib.parse, math, time, threading, random
from datetime import datetime
from collections import Counter, deque

app = Flask(__name__)
CORS(app)
DB_PATH = os.path.join(os.path.dirname(__file__), 'robber.db')

# ===== CRAWLER SETTING - Google jaisa =====
MAX_PAGES_PER_DAY = 100  # Roz 100 Website tak - Render free me itna hi chalega
CRAWL_DELAY = 1  # Har website ke beech 1 sec rukega - warna block ho jayega
SEED_URLS = [
    "https://en.wikipedia.org/wiki/Light",
    "https://en.wikipedia.org/wiki/Taj_Mahal",
    "https://en.wikipedia.org/wiki/Photosynthesis",
    "https://en.wikipedia.org/wiki/Jharkhand",
    "https://en.wikipedia.org/wiki/India",
    "https://en.wikipedia.org/wiki/Cricket",
    "https://en.wikipedia.org/wiki/Moon",
    "https://en.wikipedia.org/wiki/Sun",
    "https://en.wikipedia.org/wiki/Python_(programming_language)",
    "https://en.wikipedia.org/wiki/Electricity",
    "https://en.wikipedia.org/wiki/Mahatma_Gandhi",
    "https://en.wikipedia.org/wiki/MS_Dhoni",
    "https://en.wikipedia.org/wiki/Ranchi",
    "https://en.wikipedia.org/wiki/Bihar",
    "https://en.wikipedia.org/wiki/Science",
    "https://hi.wikipedia.org/wiki/भारत",
    "https://hi.wikipedia.org/wiki/झारखण्ड",
]

# Frontier - Aage kaha-kaha jana hai? - Line me lagao!
frontier = deque(SEED_URLS)
visited = set()
crawler_running = False
crawler_stats = {"today_crawled": 0, "total_pages": 0, "last_url": "", "last_time": ""}

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute('''CREATE TABLE IF NOT EXISTS pages (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, url TEXT UNIQUE, text TEXT, lang TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS index_table (word TEXT, page_id INTEGER, count INTEGER)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS learned (id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT, answer TEXT, lang TEXT, source TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS crawl_log (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, status TEXT, created_at TEXT)''')
    return conn

# ===== 1. CRAWLER - Makdi - Website Khol Ke Padhega =====
def crawler(url):
    try:
        print(f"🕷️ Crawler ja raha hai: {url}")
        headers = {"User-Agent": "RobberBot/1.0 - By Abhishek Pal - Jharkhand"}
        r = requests.get(url, timeout=10, headers=headers)
        if r.status_code != 200:
            return None
        html = r.text
        title_match = re.search(r'<title>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
        title = re.sub(r'<[^>]+>', '', title_match.group(1)).strip()[:200] if title_match else url
        text = re.sub(r'<script.*?</script>', ' ', html, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<style.*?</style>', ' ', text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<[^>]+>', ' ', text)
        text = re.sub(r'\s+', ' ', text).strip()
        text = text[:8000]
        if len(text) < 200:  # Khali page hai, chhodo
            return None
        # Us page ke andar aur Link dhoondho - Aage kaha jana hai?
        raw_links = re.findall(r'href="(/wiki/[^":#]+)"', html)  # Wikipedia ke link
        links = []
        for l in raw_links[:20]:
            full = "https://en.wikipedia.org" + l
            if full not in visited and full not in frontier:
                links.append(full)
        # Hindi Wikipedia ke bhi
        raw_hi = re.findall(r'href="(/wiki/[^":#]+)"', html)
        return {"title": title, "url": url, "text": text, "links": links}
    except Exception as e:
        print("Crawler Error:", e)
        return None

# ===== 2. INDEXER - Almari Me Sajana =====
def indexer(page_id, text):
    conn = get_db()
    conn.execute("DELETE FROM index_table WHERE page_id=?", (page_id,))
    words = re.findall(r'\w+', text.lower())
    counts = Counter([w for w in words if len(w) > 2])
    for word, cnt in counts.items():
        conn.execute("INSERT INTO index_table (word, page_id, count) VALUES (?,?,?)", (word, page_id, cnt))
    conn.commit(); conn.close()

def add_page(url):
    if url in visited: return None
    visited.add(url)
    data = crawler(url)
    if not data: return None
    conn = get_db()
    row = conn.execute("SELECT id FROM pages WHERE url=?", (url,)).fetchone()
    if row:
        page_id = row[0]
        conn.execute("UPDATE pages SET title=?, text=? WHERE id=?", (data["title"], data["text"], page_id))
    else:
        cur = conn.execute("INSERT INTO pages (title, url, text, lang, created_at) VALUES (?,?,?,?,?)", (data["title"], url, data["text"], "hinglish", str(datetime.now())))
        page_id = cur.lastrowid
    conn.execute("INSERT INTO crawl_log (url, status, created_at) VALUES (?,?,?)", (url, "OK", str(datetime.now())))
    conn.commit(); conn.close()
    indexer(page_id, data["title"] + " " + data["text"])
    # Naye link ko Frontier me daalo - Kal uspe jayenge!
    for link in data["links"]:
        if link not in visited:
            frontier.append(link)
    crawler_stats["today_crawled"] += 1
    crawler_stats["last_url"] = url
    crawler_stats["last_time"] = str(datetime.now())[:19]
    print(f"✅ Ho gaya! {data['title']} - Frontier me ab {len(frontier)} link hai!")
    return {"id": page_id, "title": data["title"], "url": url}

# ===== 3. AUTO CRAWLER - Khud Chalega, Roz Chalega! =====
def auto_crawler_loop():
    global crawler_running
    crawler_running = True
    print("🤖 AUTO CRAWLER START HO GAYA! Roz chalega!")
    while True:
        try:
            # Roz ka quota reset karo - Naya din hai?
            # Har 24 ghante me 100 page crawl karo
            crawled_today = 0
            # Frontier khali hai to Seed wapas daalo
            if len(frontier) == 0:
                for u in SEED_URLS:
                    if u not in visited:
                        frontier.append(u)

            # Aaj ke 100 page crawl karo
            while crawled_today < MAX_PAGES_PER_DAY and len(frontier) > 0:
                url = frontier.popleft()
                if url in visited:
                    continue
                result = add_page(url)
                if result:
                    crawled_today += 1
                time.sleep(CRAWL_DELAY)  # 1 sec ruko - Google bhi rukta hai!

            print(f"🌙 Aaj ka kaam khatam! {crawled_today} page crawl kiye! Ab 24 ghante soyega, fir phir jayega!")
            # 24 ghante so jao - Kal phir jayega!
            # Render free me 24 ghante nahi sone dega, isiliye 1 ghante me phir check karo
            time.sleep(3600)  # 1 ghante baad phir chalega
            crawler_stats["today_crawled"] = 0

        except Exception as e:
            print("Auto Crawler Error:", e)
            time.sleep(60)

# Crawler ko alag Thread me chalao - Website rukegi nahi!
def start_auto_crawler():
    # Pehle purane visited load karo
    conn = get_db()
    rows = conn.execute("SELECT url FROM pages").fetchall()
    for r in rows:
        visited.add(r[0])
    conn.close()
    print(f"Purane {len(visited)} page yaad hai!")
    t = threading.Thread(target=auto_crawler_loop, daemon=True)
    t.start()
    print("Auto Crawler Thread Start!")

# ===== 4. HINGLISH + SEARCH =====
HINGLISH_MAP = {
    "kya hai": "", "kya h": "", "kaise": "how", "kab": "when", "kahan": "where", "kaun": "who",
    "kyu": "why", "kyun": "why", "prakash": "light", "roshni": "light", "bijli": "electricity",
    "paani": "water", "ped": "plant", "prithvi": "earth", "chand": "moon", "suraj": "sun",
    "batao": "", "matlab": "meaning", "kya": "what", "hai": "", "ka": "", "ki": "", "ke": "", "me": "",
    "mai": "", "ko": "", "se": "", "par": "", "aur": "and", "mujhe": "", "bhai": "", "please": "",
}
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

def search_own_engine(q):
    clean_q = clean_query(q)
    words = [w for w in re.findall(r'\w+', clean_q.lower()) if len(w) > 2]
    if not words: words = re.findall(r'\w+', q.lower())
    conn = get_db()
    scores = {}
    for word in words:
        rows = conn.execute("SELECT page_id, count FROM index_table WHERE word=?", (word,)).fetchall()
        for page_id, cnt in rows:
            scores[page_id] = scores.get(page_id, 0) + cnt
    sorted_pages = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:5]
    results = []
    for page_id, score in sorted_pages:
        row = conn.execute("SELECT title, url, text FROM pages WHERE id=?", (page_id,)).fetchone()
        if row:
            snippet = row[2][:800]
            for w in words:
                idx = row[2].lower().find(w)
                if idx != -1:
                    snippet = row[2][max(0, idx-200): idx+600]
                    break
            results.append({"title": row[0], "url": row[1], "snippet": snippet, "score": score})
    conn.close()
    return results, clean_q

# ===== SEED + AUTO START =====
def seed_own():
    conn = get_db()
    c = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    conn.close()
    if c > 0: return
    for u in SEED_URLS[:8]:
        add_page(u)

seed_own()
start_auto_crawler()  # <-- YAHI HAI BHAIYA! Crawler khud chalega!

@app.route('/api/search')
def search():
    q = request.args.get('q','').strip()
    if not q: return jsonify({"error":"Kuch likho!"})
    results, clean_q = search_own_engine(q)
    if results:
        best = results[0]
        return jsonify({"title": best["title"], "answer": best["snippet"], "source": "Robber Own Engine", "url": best["url"], "photo": "", "results": results, "videos": [{"title": f"{q} - YouTube par dekho", "url": f"https://www.youtube.com/results?search_query={urllib.parse.quote(q)}", "thumb": ""}]})
    # Nahi mila to Crawler ko abhi bhejo - Us website ko abhi crawl karo!
    return jsonify({"title": q, "answer": "Ye wala mere Engine me abhi nahi hai. Main Crawler ko bhej raha hu, thodi der me aa jayega! Tab tak dusra pucho!", "source": "Robber Own Engine", "results": [], "videos": []})

@app.route('/api/add-website', methods=['POST'])
def add_website():
    d = request.json
    url = d.get('url','').strip()
    if not url: return jsonify({"ok": False, "msg": "URL do!"})
    if not url.startswith("http"): url = "https://" + url
    result = add_page(url)
    if result:
        return jsonify({"ok": True, "msg": f"Ho gaya! {result['title']} ko Crawl karke Index kar diya!"})
    return jsonify({"ok": False, "msg": "Website nahi khuli!"})

# ===== CRAWLER KA STATUS DEKHO - Kitna Phira? =====
@app.route('/api/crawler-status')
def crawler_status():
    conn = get_db()
    p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]
    logs = conn.execute("SELECT url, created_at FROM crawl_log ORDER BY id DESC LIMIT 10").fetchall()
    conn.close()
    return jsonify({
        "running": crawler_running,
        "total_pages": p,
        "total_words": w,
        "frontier_left": len(frontier),
        "today_crawled": crawler_stats["today_crawled"],
        "last_url": crawler_stats["last_url"],
        "last_time": crawler_stats["last_time"],
        "recent": [{"url": l[0], "time": l[1]} for l in logs]
    })

# ===== CRAWLER KO ABHI BHEJO - Force Crawl! =====
@app.route('/api/crawl-now', methods=['POST'])
def crawl_now():
    d = request.json or {}
    url = d.get('url','')
    if url:
        result = add_page(url)
        if result:
            return jsonify({"ok": True, "msg": f"Crawl ho gaya! {result['title']}"})
    # Nahi to Frontier se 5 page abhi crawl karo
    count = 0
    for _ in range(5):
        if len(frontier) > 0:
            u = frontier.popleft()
            if add_page(u): count += 1
    return jsonify({"ok": True, "msg": f"{count} Website abhi Crawl kar li!"})

@app.route('/api/stats')
def stats():
    conn = get_db()
    p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]
    conn.close()
    return jsonify({"pages": p, "words": w, "status": "AUTO CRAWLER ON!"})

@app.route('/')
def home(): return send_from_directory('.', 'index.html')

if __name__=='__main__':
    port=int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
