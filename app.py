# app.py - ROBBER ENGINE ONLY - By Abhishek Pal
# Sirf Engine - Crawler + Indexing + Ranking - NO ADMIN!
# Admin ka alag app banega - admin.py me!
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import sqlite3, requests, re, os, urllib.parse, math, time, threading
from datetime import datetime
from collections import Counter, deque

app = Flask(__name__)
CORS(app)
DB_PATH = os.path.join(os.path.dirname(__file__), 'robber.db')

# ===== CRAWLER SETTING =====
MAX_PAGES_PER_DAY = 100
CRAWL_DELAY = 1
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

frontier = deque(SEED_URLS)
visited = set()
crawler_running = False
crawler_stats = {"today_crawled": 0, "total_pages": 0, "last_url": "", "last_time": ""}

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute('''CREATE TABLE IF NOT EXISTS pages (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, url TEXT UNIQUE, text TEXT, lang TEXT, created_at TEXT, word_count INTEGER DEFAULT 0, rank_score REAL DEFAULT 0)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS index_table (word TEXT, page_id INTEGER, count INTEGER, in_title INTEGER DEFAULT 0, tf_score REAL DEFAULT 0)''')
    conn.execute('''CREATE INDEX IF NOT EXISTS idx_word ON index_table(word)''')
    conn.execute('''CREATE INDEX IF NOT EXISTS idx_page ON index_table(page_id)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS learned (id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT, answer TEXT, lang TEXT, source TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS crawl_log (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, status TEXT, created_at TEXT)''')
    return conn

# ===== 1. CRAWLER =====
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
        if len(text) < 200:
            return None
        raw_links = re.findall(r'href="(/wiki/[^":#]+)"', html)
        links = []
        for l in raw_links[:20]:
            full = "https://en.wikipedia.org" + l
            if full not in visited and full not in frontier:
                links.append(full)
        return {"title": title, "url": url, "text": text, "links": links}
    except Exception as e:
        print("Crawler Error:", e)
        return None

# ===== 2. INDEXING =====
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
    print(f"📚 INDEXING ho gaya! Page {page_id} - {len(counts)} word!")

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
        cur = conn.execute("INSERT INTO pages (title, url, text, lang, created_at, word_count) VALUES (?,?,?,?,?,?)", (data["title"], url, data["text"], "hinglish", str(datetime.now()), 0))
        page_id = cur.lastrowid
    conn.execute("INSERT INTO crawl_log (url, status, created_at) VALUES (?,?,?)", (url, "OK", str(datetime.now())))
    conn.commit(); conn.close()
    indexer(page_id, data["title"], data["title"] + " " + data["text"])
    for link in data["links"]:
        if link not in visited:
            frontier.append(link)
    crawler_stats["today_crawled"] += 1
    crawler_stats["last_url"] = url
    crawler_stats["last_time"] = str(datetime.now())[:19]
    print(f"✅ Ho gaya! {data['title']} - Frontier me ab {len(frontier)} link hai!")
    return {"id": page_id, "title": data["title"], "url": url}

# ===== 3. AUTO CRAWLER =====
def auto_crawler_loop():
    global crawler_running
    crawler_running = True
    print("🤖 AUTO CRAWLER START HO GAYA!")
    while True:
        try:
            crawled_today = 0
            if len(frontier) == 0:
                for u in SEED_URLS:
                    if u not in visited:
                        frontier.append(u)
            while crawled_today < MAX_PAGES_PER_DAY and len(frontier) > 0:
                url = frontier.popleft()
                if url in visited:
                    continue
                result = add_page(url)
                if result:
                    crawled_today += 1
                time.sleep(CRAWL_DELAY)
            print(f"🌙 Aaj ka kaam khatam! {crawled_today} page crawl kiye!")
            time.sleep(3600)
            crawler_stats["today_crawled"] = 0
        except Exception as e:
            print("Auto Crawler Error:", e)
            time.sleep(60)

def start_auto_crawler():
    conn = get_db()
    rows = conn.execute("SELECT url FROM pages").fetchall()
    for r in rows:
        visited.add(r[0])
    conn.close()
    print(f"Purane {len(visited)} page yaad hai!")
    t = threading.Thread(target=auto_crawler_loop, daemon=True)
    t.start()
    print("Auto Crawler Thread Start!")

# ===== 4. HINGLISH =====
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

# ===== 5. RANKING =====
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
            tf_idf_score = tf * idf * 100
            title_bonus = 50 if in_title else 0
            count_bonus = min(cnt * 2, 20)
            total = tf_idf_score + title_bonus + count_bonus
            if page_id not in scores:
                scores[page_id] = {"score": 0, "matched": 0}
            scores[page_id]["score"] += total
            scores[page_id]["matched"] += 1
    for page_id, data in scores.items():
        if data["matched"] == len(words):
            data["score"] += 30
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
    for r in results:
        print(f"🏆 RANK: {r['title']} | Score: {r['score']} | Matched: {r['matched_words']}/{r['total_words']}")
    return results, clean_q

def seed_own():
    conn = get_db()
    c = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    conn.close()
    if c > 0: return
    for u in SEED_URLS[:8]:
        add_page(u)

seed_own()
start_auto_crawler()

# ===== ENGINE KE API - Sirf Ye Rahenge! =====
@app.route('/api/search')
def search():
    q = request.args.get('q','').strip()
    if not q: return jsonify({"error":"Kuch likho!"})
    results, clean_q = search_with_ranking(q)
    if results:
        best = results[0]
        return jsonify({"title": best["title"], "answer": best["snippet"], "source": "Robber Own Engine - Ranked", "url": best["url"], "photo": "", "results": results, "rank_info": f"Top Score: {best['score']} | Matched: {best['matched_words']}/{best['total_words']} words", "videos": [{"title": f"{q} - YouTube par dekho", "url": f"https://www.youtube.com/results?search_query={urllib.parse.quote(q)}", "thumb": ""}]})
    return jsonify({"title": q, "answer": "Ye wala mere Engine me abhi nahi hai. Main Crawler ko bhej raha hu, thodi der me aa jayega!", "source": "Robber Own Engine", "results": [], "videos": []})

@app.route('/api/add-website', methods=['POST'])
def add_website():
    d = request.json
    url = d.get('url','').strip()
    if not url: return jsonify({"ok": False, "msg": "URL do!"})
    if not url.startswith("http"): url = "https://" + url
    result = add_page(url)
    if result:
        return jsonify({"ok": True, "msg": f"Ho gaya! {result['title']} ko Crawl + Index kar diya!"})
    return jsonify({"ok": False, "msg": "Website nahi khuli!"})

@app.route('/api/crawler-status')
def crawler_status():
    conn = get_db()
    p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]
    total_index = conn.execute("SELECT COUNT(*) FROM index_table").fetchone()[0]
    logs = conn.execute("SELECT url, created_at FROM crawl_log ORDER BY id DESC LIMIT 10").fetchall()
    top = conn.execute("SELECT title, rank_score, word_count FROM pages ORDER BY rank_score DESC LIMIT 5").fetchall()
    conn.close()
    return jsonify({"running": crawler_running, "total_pages": p, "total_words": w, "total_index_entries": total_index, "frontier_left": len(frontier), "today_crawled": crawler_stats["today_crawled"], "last_url": crawler_stats["last_url"], "last_time": crawler_stats["last_time"], "recent": [{"url": l[0], "time": l[1]} for l in logs], "top_ranked": [{"title": t[0], "score": round(t[1],2), "words": t[2]} for t in top]})

@app.route('/api/crawl-now', methods=['POST'])
def crawl_now():
    d = request.json or {}
    url = d.get('url','')
    if url:
        result = add_page(url)
        if result:
            return jsonify({"ok": True, "msg": f"Crawl + Index ho gaya! {result['title']}"})
    count = 0
    for _ in range(5):
        if len(frontier) > 0:
            u = frontier.popleft()
            if add_page(u): count += 1
    return jsonify({"ok": True, "msg": f"{count} Website abhi Crawl + Index kar li!"})

@app.route('/api/stats')
def stats():
    conn = get_db()
    p = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    w = conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]
    conn.close()
    return jsonify({"pages": p, "words": w, "status": "ENGINE ON - CRAWLER + INDEXING + RANKING"})

@app.route('/')
def home(): return send_from_directory('.', 'index.html')

if __name__=='__main__':
    port=int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
