# app.py - ROBBER - By Abhishek Pal - V9 FINAL FIXED - GITHUB READY
# Run: python app.py
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import sqlite3, requests, re, os, urllib.parse, math, time, threading, json, random, subprocess, gzip, io
from datetime import datetime, date
from collections import Counter, deque, defaultdict
import xml.etree.ElementTree as ET

app = Flask(__name__)
CORS(app)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", BASE_DIR)
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.environ.get("DB_PATH", os.path.join(DATA_DIR, 'robber.db'))
BACKUP_PATH = os.path.join(DATA_DIR, "robber.db.backup")
RESULTS_PER_PAGE = 10
MAX_PAGES_PER_DAY = 10000
CRAWL_DELAY = 0.2
LINKS_PER_PAGE = 5000
MAX_LINKS_PER_DOMAIN = 15
FRONTIER_MAX = 50000
BATCH_BACKUP = 200
crawler_stats = {"last_url": "", "last_time": "", "robot_abhi": "", "last_active": ""}

def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    try:
        conn.execute("PRAGMA journal_mode=WAL;"); conn.execute("PRAGMA synchronous=NORMAL;"); conn.execute("PRAGMA cache_size=10000;")
    except: pass
    conn.execute('''CREATE TABLE IF NOT EXISTS pages (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, url TEXT UNIQUE, text TEXT, lang TEXT, created_at TEXT, word_count INTEGER DEFAULT 0, rank_score REAL DEFAULT 0, thumbnail TEXT DEFAULT '', photos TEXT DEFAULT '', videos TEXT DEFAULT '', pagerank REAL DEFAULT 0.15)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS index_table (word TEXT, page_id INTEGER, count INTEGER, in_title INTEGER DEFAULT 0, tf_score REAL DEFAULT 0, source TEXT DEFAULT 'python')''')
    try: conn.execute("ALTER TABLE index_table ADD COLUMN source TEXT DEFAULT 'python'")
    except: pass
    conn.execute('''CREATE INDEX IF NOT EXISTS idx_word ON index_table(word)''')
    conn.execute('''CREATE INDEX IF NOT EXISTS idx_page ON index_table(page_id)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS crawl_log (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, status TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS frontier_table (url TEXT UNIQUE, added_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS companies (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, address TEXT, about TEXT, photo TEXT, link TEXT, phone TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS submitted_links (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT UNIQUE, submitted_at TEXT, status TEXT DEFAULT 'pending')''')
    conn.execute('''CREATE TABLE IF NOT EXISTS search_log (id INTEGER PRIMARY KEY AUTOINCREMENT, query TEXT, results INTEGER, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS links_table (from_id INTEGER, to_url TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS daily_stats (day TEXT PRIMARY KEY, crawled INTEGER DEFAULT 0, last_url TEXT, last_time TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS sitemap_done (domain TEXT PRIMARY KEY, last_crawled TEXT, total_urls INTEGER DEFAULT 0)''')
    conn.commit(); return conn

def update_robot_live(url):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S"); today = date.today().isoformat()
    crawler_stats.update({"last_url": url, "robot_abhi": url, "last_time": now, "last_active": now})
    try:
        conn = get_db()
        conn.execute("INSERT INTO daily_stats (day, crawled, last_url, last_time) VALUES (?,?,?,?) ON CONFLICT(day) DO UPDATE SET crawled=crawled+1, last_url=excluded.last_url, last_time=excluded.last_time", (today, 1, url, now))
        conn.commit(); conn.close()
    except: pass
def get_today_crawled():
    try:
        conn = get_db(); row = conn.execute("SELECT crawled FROM daily_stats WHERE day=?", (date.today().isoformat(),)).fetchone(); conn.close(); return row[0] if row else 0
    except: return 0
def backup_db():
    try:
        if not os.path.exists(DB_PATH): return
        src = sqlite3.connect(DB_PATH, timeout=30); dst = sqlite3.connect(BACKUP_PATH, timeout=30)
        src.backup(dst); dst.close(); src.close()
    except Exception as e: print("Backup Error:", e)
def safe_page():
    try:
        p = int(request.args.get('page', 1) or 1); return p if p>0 else 1
    except: return 1

class RobberVector:
    SYNONYMS = {"suraj": ["sun","tara","roshni","light"],"sun": ["suraj","light"],"chand": ["moon"],"moon": ["chand"],"paani": ["water"],"water": ["paani"],"bijli": ["electricity","power"],"electricity": ["bijli"],"roshni": ["light","suraj"],"light": ["roshni","suraj"],"ped": ["tree","plant"],"plant": ["ped"],"prithvi": ["earth"],"earth": ["prithvi"],"robber": ["search","engine"],"owner": ["malik","founder","abhishek","pal"],"abhishek": ["owner","founder","malik"],"gold": ["sona"],"sona": ["gold"],"cricket": ["ipl","match"],"news": ["khabar","samachar"],"price": ["daam","rate"],"daam": ["price"],"weather": ["mausam"],"mausam": ["weather"],"film": ["movie"],"movie": ["film"]}
    def expand(self, words):
        out=list(words)
        for w in words:
            if w in self.SYNONYMS: out.extend(self.SYNONYMS[w])
        return list(set(out))
    def vec(self, text):
        words=re.findall(r'\w+', text.lower()); cnt=Counter([w for w in words if len(w)>2]); total=len(words) or 1; return {w:c/total for w,c in cnt.items()}
    def cosine(self,v1,v2):
        common=set(v1.keys())&set(v2.keys())
        if not common: return 0
        dot=sum(v1[w]*v2[w] for w in common); m1=math.sqrt(sum(v*v for v in v1.values())) or 1; m2=math.sqrt(sum(v*v for v in v2.values())) or 1; return dot/(m1*m2)
vec=RobberVector()
HINGLISH_MAP = {"kya hai": "", "kaise": "how", "kab": "when", "kahan": "where", "kaun": "who", "kyu": "why", "kyun": "why", "prakash": "light", "roshni": "light", "bijli": "electricity", "paani": "water", "ped": "plant", "prithvi": "earth", "chand": "moon", "suraj": "sun", "batao": "", "matlab": "meaning", "kya": "what", "hai": "", "ka": "", "ki": "", "ke": "", "me": "", "mai": "", "ko": "", "se": "", "par": "", "aur": "and", "mujhe": "", "bhai": "", "please": ""}
STOP = {"what","is","the","a","an","tell","me","about","please","explain"}
def clean_query(q):
    q=q.lower().strip()
    for ph,rep in HINGLISH_MAP.items():
        if " " in ph and ph in q: q=q.replace(ph," "+rep+" ")
    words=re.findall(r'\w+',q); out=[]
    for w in words:
        if w in HINGLISH_MAP:
            m=HINGLISH_MAP[w]
            if m: out.append(m)
        elif w not in STOP: out.append(w)
    return " ".join(out) if out else q
_words_cache={"time":0,"words":[]}
def did_you_mean(q,conn):
    try:
        if time.time()-_words_cache["time"]>600 or not _words_cache["words"]:
            _words_cache["words"]=[r[0] for r in conn.execute("SELECT DISTINCT word FROM index_table LIMIT 8000").fetchall()]; _words_cache["time"]=time.time()
        all_words=_words_cache["words"]; words=re.findall(r'\w+',q.lower()); fixed=[]
        for w in words:
            if len(w)<=3 or w in all_words: fixed.append(w); continue
            best=w; best_score=0
            for aw in all_words:
                if abs(len(aw)-len(w))>2: continue
                common=len(set(aw)&set(w))
                if common>best_score: best_score=common; best=aw
            fixed.append(best if best_score>=len(w)-1 else w)
        fq=" ".join(fixed); return fq if fq!=q.lower() else ""
    except: return ""
def highlight(text,words):
    out=text or ""
    for w in words:
        if len(w)<3: continue
        out=re.sub(r'(?i)('+re.escape(w)+r')',r'<b>\1</b>',out,count=3)
    return out
def make_snippet(text,words):
    text=text or ""
    if not text: return ""
    low=text.lower()
    for w in words:
        idx=low.find(w)
        if idx!=-1: return text[max(0,idx-180):idx+600]
    return text[:700]
def get_favicon(d): return f"https://www.google.com/s2/favicons?domain={d}&sz=32"
def get_breadcrumb(url):
    try:
        p=urllib.parse.urlparse(url); parts=[x for x in p.path.split("/") if x][:3]; crumb=p.netloc
        if parts: crumb+=" › "+" › ".join(parts[:2])
        return crumb
    except: return url

class GoogleJesaEngine:
    def search(self,q,top_k=10,page=1):
        q_clean=clean_query(q); words=[w for w in re.findall(r'\w+',q_clean.lower()) if len(w)>2]
        if not words: return [],q_clean,"",0,None
        expanded=vec.expand(words); q_vec=vec.vec(q_clean+" "+" ".join(expanded)); conn=get_db()
        try:
            total_docs=conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0] or 1
            scores={}
            for word in expanded:
                df=conn.execute("SELECT COUNT(DISTINCT page_id) FROM index_table WHERE word=?",(word,)).fetchone()[0] or 1
                idf=math.log(1+(total_docs-df+0.5)/(df+0.5))
                rows=conn.execute("SELECT page_id, count, in_title, tf_score FROM index_table WHERE word=?",(word,)).fetchall()
                for pid,cnt,in_title,tf in rows:
                    if pid not in scores: scores[pid]={"score":0,"matched":0}
                    k1=1.5; bm25=idf*((cnt*(k1+1))/(cnt+k1)); s=bm25*100+(200 if in_title else 0)+min(cnt*2,20)
                    if word not in words: s*=0.5
                    scores[pid]["score"]+=s
                    if word in words: scores[pid]["matched"]+=1
            if len(scores)<top_k:
                rows2=conn.execute("SELECT id, title, text FROM pages ORDER BY id DESC LIMIT 400").fetchall()
                for pid,title,text in rows2:
                    if pid in scores: continue
                    pv=vec.vec((title or "")+" "+(text or "")[:2000]); sim=vec.cosine(q_vec,pv)
                    if sim>0.02: scores[pid]={"score":sim*800,"matched":1}
            total_found=len(scores); suggestion=did_you_mean(q_clean,conn); knowledge=None; start=(page-1)*top_k; end=start+top_k*2; results=[]; today=date.today()
            pids=[pid for pid,_ in sorted(scores.items(),key=lambda x:x[1]["score"],reverse=True)[start:end]]
            if not pids: return [],q_clean,suggestion,total_found,None
            placeholders=",".join(["?"]*len(pids))
            rows_map={r[0]:r for r in conn.execute(f"SELECT id, title, url, text, created_at, word_count, thumbnail, photos, videos, pagerank FROM pages WHERE id IN ({placeholders})",pids).fetchall()}
            for pid in pids:
                if pid not in rows_map: continue
                _,title,url,text,created_at,word_count,thumb,photos_j,videos_j,pagerank=rows_map[pid]
                data=scores[pid]
                full=((title or "")+" "+(text or "")).lower(); score=data["score"]
                if q_clean.lower() in full: score+=1000
                if all(w in full for w in words): score+=500
                if data["matched"]==len(words): score+=200
                score+=(pagerank or 0.15)*500
                url_low=(url or "").lower()
                if any(d in url_low for d in ["wikipedia.org","bbc.com","nasa.gov","ndtv.com","indiatimes.com","gov.in"]): score+=80
                try:
                    created=datetime.strptime(str(created_at)[:10],"%Y-%m-%d").date(); days_old=(today-created).days
                    if days_old<=1: score+=300
                    elif days_old<=7: score+=100
                    elif days_old<=30: score+=30
                except: pass
                pv=vec.vec(full[:2000]); vs=vec.cosine(q_vec,pv)*500; score+=vs
                snippet=make_snippet(text or "",words)
                try: photos=json.loads(photos_j) if photos_j else []
                except: photos=[]
                try: videos=json.loads(videos_j) if videos_j else []
                except: videos=[]
                thumb2=thumb or (photos[0] if photos else "")
                try: domain=urllib.parse.urlparse(url).netloc
                except: domain=url
                if knowledge is None and page==1 and score>500: knowledge={"title":title,"subtitle":domain,"description":(text or "")[:500],"image":thumb2,"url":url,"domain":domain}
                results.append({"title":title,"url":url,"domain":domain,"displayLink":domain,"formattedUrl":url,"breadcrumb":get_breadcrumb(url),"favicon":get_favicon(domain),"snippet":snippet,"snippet_html":highlight(snippet,words),"title_html":highlight(title or "",words),"htmlTitle":highlight(title or "",words),"score":round(score,2),"vector_score":round(vs,2),"matched_words":data["matched"],"total_words":len(words),"word_count":word_count,"created_at":created_at,"photo":thumb2,"thumbnail":thumb2,"photos":photos,"videos":videos,"pagerank":round(pagerank or 0.15,3),"cache":f"/api/cache?url={urllib.parse.quote(url or '')}","similar":f"/api/search?q=related:{domain}"})
            results=sorted(results,key=lambda x:x["score"],reverse=True)[:top_k]
            return results,q_clean,suggestion,total_found,knowledge
        finally: conn.close()
engine=GoogleJesaEngine()

SEED_URLS=[
"https://www.bbc.com/news","https://www.bbc.com/sport","https://www.bbc.com","https://www.ndtv.com","https://timesofindia.indiatimes.com","https://www.thehindu.com","https://indianexpress.com","https://www.hindustantimes.com","https://www.cnn.com","https://www.reuters.com","https://www.aljazeera.com","https://www.aajtak.in","https://www.amarujala.com","https://www.bhaskar.com","https://www.jagran.com","https://www.livehindustan.com",
"https://en.wikipedia.org/wiki/Main_Page","https://www.wikihow.com/Main-Page","https://www.britannica.com",
"https://techcrunch.com","https://www.wired.com","https://www.theverge.com","https://news.ycombinator.com","https://www.geeksforgeeks.org","https://stackoverflow.com","https://github.com/explore","https://www.w3schools.com","https://www.khanacademy.org","https://www.forbes.com","https://www.economictimes.com","https://www.moneycontrol.com","https://www.cricbuzz.com","https://www.espncricinfo.com",
"https://www.nasa.gov","https://www.isro.gov.in","https://www.sciencedaily.com","https://www.nature.com","https://www.sciencenews.org",
"https://www.reddit.com/r/popular","https://www.quora.com","https://medium.com","https://dev.to","https://www.producthunt.com",
"https://www.youtube.com/feed/trending","https://www.imdb.com/chart/top","https://www.goodreads.com",
"https://www.amazon.in","https://www.flipkart.com","https://www.myntra.com","https://www.olx.in",
"https://www.gov.in","https://www.pib.gov.in","https://www.india.gov.in","https://data.gov.in",
"https://www.education.gov.in","https://www.who.int","https://www.unicef.org","https://www.weather.com","https://www.accuweather.com",
"https://www.zomato.com","https://www.swiggy.com","https://www.makemytrip.com","https://www.irctc.co.in",
"https://www.icc-cricket.com","https://www.bcci.tv","https://www.fifa.com","https://www.olympics.com",
"https://www.ted.com","https://www.coursera.org","https://www.udemy.com","https://www.edx.org",
"https://www.bseindia.com","https://www.nseindia.com","https://www.investing.com","https://coinmarketcap.com",
"https://www.healthline.com","https://www.webmd.com","https://www.mayoclinic.org",
"https://www.autocarindia.com","https://www.carwale.com","https://www.bikedekho.com",
"https://www.housing.com","https://www.magicbricks.com","https://www.99acres.com",
"https://www.naukri.com","https://www.linkedin.com/jobs","https://www.indeed.com",
"https://www.pinterest.com","https://www.flickr.com","https://www.unsplash.com","https://www.pexels.com",
]
frontier=deque(SEED_URLS); visited=set(); crawler_running=False; robots_cache={}
def is_allowed_by_robots(url):
    try:
        parsed=urllib.parse.urlparse(url); base=f"{parsed.scheme}://{parsed.netloc}"
        if base not in robots_cache:
            try:
                r=requests.get(base+"/robots.txt",timeout=5,headers={"User-Agent":"RobberBot/1.0"}); robots_cache[base]=r.text if r.status_code==200 else ""
            except: robots_cache[base]=""
        for line in robots_cache[base].splitlines():
            if line.lower().startswith("disallow:"):
                dis=line.split(":",1)[1].strip()
                if dis and dis!="/" and parsed.path.startswith(dis): return False
        return True
    except: return True

def parse_sitemap_xml(content, base_url):
    urls=[]
    try:
        if content[:2]==b'\x1f\x8b':
            content=gzip.decompress(content)
        root=ET.fromstring(content)
        ns={'s':'http://www.sitemaps.org/schemas/sitemap/0.9'}
        for sm in root.findall('.//s:sitemap/s:loc', ns):
            if sm.text: urls.append(('sitemap', sm.text.strip()))
        for sm in root.findall('.//sitemap/loc'):
            if sm.text: urls.append(('sitemap', sm.text.strip()))
        for u in root.findall('.//s:url/s:loc', ns):
            if u.text: urls.append(('page', u.text.strip()))
        for u in root.findall('.//url/loc'):
            if u.text: urls.append(('page', u.text.strip()))
        if not urls:
            txt=content.decode('utf-8', errors='ignore') if isinstance(content, bytes) else content
            for m in re.findall(r'https?://[^\s<>"\'\)]+', txt):
                if '.xml' in m: urls.append(('sitemap', m))
                else: urls.append(('page', m))
    except Exception as e:
        print("Sitemap Parse Error:", e)
    return urls

def discover_sitemaps_from_robots(domain_url):
    sitemaps=[]
    try:
        parsed=urllib.parse.urlparse(domain_url); base=f"{parsed.scheme}://{parsed.netloc}"
        r=requests.get(base+"/robots.txt",timeout=8,headers={"User-Agent":"RobberBot/1.0 - Google Jesa"})
        if r.status_code==200:
            for line in r.text.splitlines():
                if line.lower().strip().startswith("sitemap:"):
                    sm=line.split(":",1)[1].strip()
                    if sm: sitemaps.append(sm)
    except: pass
    parsed=urllib.parse.urlparse(domain_url); base=f"{parsed.scheme}://{parsed.netloc}"
    for guess in ["/sitemap.xml","/sitemap_index.xml","/sitemap1.xml","/sitemaps.xml","/wp-sitemap.xml","/sitemap-news.xml"]:
        sitemaps.append(base+guess)
    return list(dict.fromkeys(sitemaps))

def fetch_sitemap_and_fill(sitemap_url, depth=0):
    if depth>3: return 0
    try:
        print(f"SITEMAP: Khola {sitemap_url}")
        r=requests.get(sitemap_url,timeout=20,headers={"User-Agent":"RobberBot/1.0 - Google Jesa"})
        if r.status_code!=200: return 0
        items=parse_sitemap_xml(r.content, sitemap_url)
        added=0
        conn=get_db()
        try:
            for typ, u in items:
                if typ=='sitemap':
                    threading.Thread(target=fetch_sitemap_and_fill,args=(u,depth+1),daemon=True).start()
                else:
                    if u.endswith('.xml'): continue
                    if u not in visited:
                        frontier.append(u); added+=1
                        try: conn.execute("INSERT OR IGNORE INTO frontier_table (url, added_at) VALUES (?,?)",(u,str(datetime.now())))
                        except: pass
                        if added>5000: break
            conn.commit()
        finally: conn.close()
        print(f"SITEMAP DONE: {sitemap_url} se {added} link mile!")
        return added
    except Exception as e:
        print("Sitemap Fetch Error:", e); return 0

def viral_sitemap_for_new_domain(page_url):
    try:
        parsed=urllib.parse.urlparse(page_url); domain=f"{parsed.scheme}://{parsed.netloc}"
        conn=get_db(); row=conn.execute("SELECT domain FROM sitemap_done WHERE domain=?",(domain,)).fetchone(); conn.close()
        if row: return
        conn=get_db(); conn.execute("INSERT OR REPLACE INTO sitemap_done (domain, last_crawled, total_urls) VALUES (?,?,?)",(domain,str(datetime.now()),0)); conn.commit(); conn.close()
        sitemaps=discover_sitemaps_from_robots(domain)
        for sm in sitemaps[:3]:
            threading.Thread(target=fetch_sitemap_and_fill,args=(sm,0),daemon=True).start()
            time.sleep(0.3)
    except Exception as e: print("Viral Sitemap Error:", e)

STOP_WORDS={"the","is","are","was","were","and","or","a","an","in","on","at","to","of","for","with","by","from","as","it","its","this","that","these","those","be","been","has","have","had","will","would","can","could","should","ka","ki","ke","me","mai","ko","se","par","aur","hai","hain","tha","thi"}
def indexer(page_id,title,text):
    conn=get_db()
    try:
        conn.execute("DELETE FROM index_table WHERE page_id=? AND source='python'",(page_id,))
        title_words=set(re.findall(r'\w+',(title or "").lower())); words=re.findall(r'\w+',(text or "").lower()); words=[w for w in words if len(w)>2 and w not in STOP_WORDS]
        counts=Counter(words); wc=len(words)
        for word,cnt in counts.items():
            in_title=1 if word in title_words else 0; tf=cnt/wc if wc else 0
            conn.execute("INSERT INTO index_table (word, page_id, count, in_title, tf_score, source) VALUES (?,?,?,?,?,'python')",(word,page_id,cnt,in_title,tf))
        conn.execute("UPDATE pages SET word_count=? WHERE id=?",(wc,page_id)); conn.commit()
    finally: conn.close()
def update_pagerank():
    try:
        conn=get_db(); pages=conn.execute("SELECT id, url FROM pages").fetchall(); url_to_id={u:i for i,u in pages}; links=conn.execute("SELECT from_id, to_url FROM links_table").fetchall()
        out_count=Counter([f for f,t in links]); incoming=defaultdict(list)
        for f,to in links:
            target=url_to_id.get(to)
            if target: incoming[target].append(f)
        pr={i:0.15 for i,u in pages}
        for _ in range(3):
            new_pr={}
            for pid in pr:
                s=0.15
                for f in incoming.get(pid,[]):
                    out=out_count.get(f,1) or 1; s+=0.85*(pr.get(f,0.15)/out)
                new_pr[pid]=s
            pr=new_pr
        for pid,score in pr.items(): conn.execute("UPDATE pages SET pagerank=? WHERE id=?",(score,pid))
        conn.commit(); conn.close()
    except Exception as e: print("Pagerank Error:",e)
def crawler(url):
    try:
        if url.endswith('.xml'): return None
        if not is_allowed_by_robots(url): return None
        headers={"User-Agent":"RobberBot/1.0 - By Abhishek Pal - Google Jesa"}
        r=requests.get(url,timeout=15,headers=headers)
        if r.status_code!=200: return None
        html=r.text; desc_m=re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']',html,re.I); meta_desc=desc_m.group(1) if desc_m else ""
        title_match=re.search(r'<title>(.*?)</title>',html,re.IGNORECASE|re.DOTALL); title=re.sub(r'<[^>]+>','',title_match.group(1)).strip()[:200] if title_match else url
        photos=[]; og=re.findall(r'property=["\']og:image["\'] content=["\']([^"\']+)["\']',html); photos.extend(og)
        imgs=re.findall(r'<img[^>]+src=["\']([^"\']+)["\']',html); parsed=urllib.parse.urlparse(url); base_domain=f"{parsed.scheme}://{parsed.netloc}"
        for im in imgs:
            if any(x in im.lower() for x in [".svg","logo","icon","avatar","1x1","pixel","blank"]): continue
            im=im.strip()
            if not im: continue
            if im.startswith("//"): im="https:"+im
            elif im.startswith("/"): im=base_domain+im
            elif not im.startswith("http"): continue
            if im not in photos: photos.append(im)
            if len(photos)>=10: break
        videos=[]; ogv=re.findall(r'property=["\']og:video["\'] content=["\']([^"\']+)["\']',html); videos.extend(ogv)
        vids=re.findall(r'<video[^>]+src=["\']([^"\']+)["\']',html)
        for v in vids:
            if v.startswith("/"): v=base_domain+v
            if v.startswith("http") and v not in videos: videos.append(v)
        yt=re.findall(r'youtube\.com/embed/([^"/?&]+)',html)
        for y in yt[:3]: videos.append(f"https://www.youtube.com/watch?v={y}")
        videos=videos[:5]; thumbnail=photos[0] if photos else ""
        text=re.sub(r'<script.*?</script>',' ',html,flags=re.DOTALL|re.IGNORECASE); text=re.sub(r'<style.*?</style>',' ',text,flags=re.DOTALL|re.IGNORECASE); text=re.sub(r'<[^>]+>',' ',text); text=re.sub(r'\s+',' ',text).strip(); text=text[:10000]
        if meta_desc: text=meta_desc+" "+text
        if len(text)<100:
            if title and title!=url: return {"title":title,"url":url,"text":title+" "+url,"links":[],"photos":photos,"videos":videos,"thumbnail":thumbnail}
            return None
        links=[]; seen=set(); all_links=re.findall(r'href=["\'](https?://[^"\']+)["\']',html)
        for full in all_links[:2000]:
            if any(x in full.lower() for x in [".jpg",".png",".pdf",".css",".js",".svg",".mp4",".webp",".xml",".zip",".gif",".ico"]): continue
            if "google.com/search" in full: continue
            if "facebook.com" in full or "instagram.com" in full or "twitter.com" in full: continue
            full=full.split("#")[0]
            if len(full)>300: continue
            if full not in visited and full not in seen: seen.add(full); links.append(full)
            if len(links)>=LINKS_PER_PAGE*2: break
        try:
            rel_links=re.findall(r'href=["\'](/[^"/][^"\']*)["\']',html)
            for l in rel_links[:500]:
                if any(x in l for x in [".jpg",".png",".css",".js",".xml"]): continue
                full=base_domain+l
                if full not in visited and full not in seen: seen.add(full); links.append(full)
        except: pass
        domain_count=Counter(); filtered=[]; random.shuffle(links)
        for link in links:
            try: domain=urllib.parse.urlparse(link).netloc
            except: domain="unknown"
            limit=2 if "wikipedia.org" in domain else MAX_LINKS_PER_DOMAIN
            if "wikipedia.org" in domain and "/wiki/" in link and domain_count[domain]>=2: continue
            if domain_count[domain]<limit: filtered.append(link); domain_count[domain]+=1
            if len(filtered)>=LINKS_PER_PAGE: break
        return {"title":title,"url":url,"text":text,"links":filtered,"photos":photos,"videos":videos,"thumbnail":thumbnail}
    except Exception as e: print("Crawler Error:",e); return None
def add_page(url):
    if url in visited: return None
    visited.add(url); data=crawler(url)
    if not data: visited.discard(url); return None
    update_robot_live(url)
    threading.Thread(target=viral_sitemap_for_new_domain,args=(url,),daemon=True).start()
    photos_json=json.dumps(data.get("photos",[])[:10]); videos_json=json.dumps(data.get("videos",[])[:5]); thumbnail=data.get("thumbnail","")
    conn=get_db()
    try:
        row=conn.execute("SELECT id FROM pages WHERE url=?",(url,)).fetchone()
        if row: page_id=row[0]; conn.execute("UPDATE pages SET title=?, text=?, thumbnail=?, photos=?, videos=? WHERE id=?",(data["title"],data["text"],thumbnail,photos_json,videos_json,page_id))
        else: cur=conn.execute("INSERT INTO pages (title, url, text, lang, created_at, word_count, thumbnail, photos, videos) VALUES (?,?,?,?,?,?,?,?,?)",(data["title"],url,data["text"],"hinglish",str(datetime.now()),0,thumbnail,photos_json,videos_json)); page_id=cur.lastrowid
        conn.execute("INSERT INTO crawl_log (url, status, created_at) VALUES (?,?,?)",(url,"OK",str(datetime.now()))); conn.execute("DELETE FROM frontier_table WHERE url=?",(url,))
        for link in data["links"][:50]: conn.execute("INSERT INTO links_table (from_id, to_url) VALUES (?,?)",(page_id,link))
        conn.commit()
    finally: conn.close()
    indexer(page_id,data["title"],data["title"]+" "+data["text"])
    conn2=get_db()
    try:
        for link in data["links"]:
            if len(frontier)>=FRONTIER_MAX: break
            if link not in visited:
                frontier.append(link)
                try: conn2.execute("INSERT OR IGNORE INTO frontier_table (url, added_at) VALUES (?,?)",(link,str(datetime.now())))
                except: pass
        conn2.commit()
    finally: conn2.close()
    if get_today_crawled()%BATCH_BACKUP==0: backup_db()
    return {"id":page_id,"title":data["title"],"url":url,"thumbnail":thumbnail,"photos":data.get("photos",[]),"videos":data.get("videos",[])}
def ping_google_and_robber(new_url):
    try: requests.get(f"https://www.google.com/ping?sitemap={urllib.parse.quote(new_url)}",timeout=5)
    except: pass
    try:
        if new_url not in visited and new_url not in frontier:
            frontier.append(new_url); conn=get_db(); conn.execute("INSERT OR IGNORE INTO frontier_table (url, added_at) VALUES (?,?)",(new_url,str(datetime.now()))); conn.commit(); conn.close()
    except: pass
    return True
def load_all_sitemaps_at_start():
    print("SITEMAP VIRAL START...")
    for seed in SEED_URLS[:20]:
        try:
            for sm in discover_sitemaps_from_robots(seed)[:2]:
                threading.Thread(target=fetch_sitemap_and_fill,args=(sm,0),daemon=True).start()
        except: pass
    print("SITEMAP VIRAL: Start ho gaya!")
def load_frontier_from_db():
    conn=get_db()
    try:
        for u in SEED_URLS:
            if u not in visited and u not in frontier: frontier.append(u)
        rows=conn.execute("SELECT url FROM frontier_table LIMIT 50000").fetchall()
        for r in rows:
            if len(frontier)>=FRONTIER_MAX: break
            if r[0] not in visited and r[0] not in frontier: frontier.append(r[0])
    finally: conn.close()
def auto_crawler_loop():
    global crawler_running; crawler_running=True; print("AUTO CRAWLER START! V9!")
    try: load_all_sitemaps_at_start()
    except: pass
    while True:
        try:
            crawled_today=0; last_domains=[]
            if len(frontier)==0:
                load_frontier_from_db()
                if len(frontier)==0: load_all_sitemaps_at_start()
            while crawled_today<MAX_PAGES_PER_DAY and len(frontier)>0:
                url=None
                for _ in range(20):
                    if len(frontier)==0: break
                    temp=frontier.popleft()
                    try: d=urllib.parse.urlparse(temp).netloc
                    except: d="unknown"
                    if d not in last_domains: url=temp; break
                    else: frontier.append(temp)
                if url is None and len(frontier)>0: url=frontier.popleft()
                try: d=urllib.parse.urlparse(url).netloc
                except: d="unknown"
                last_domains.append(d)
                if len(last_domains)>5: last_domains.pop(0)
                try: conn=get_db(); conn.execute("DELETE FROM frontier_table WHERE url=?",(url,)); conn.commit(); conn.close()
                except: pass
                if url in visited: continue
                result=add_page(url)
                if result:
                    crawled_today+=1
                    if crawled_today%20==0:
                        new_seed=random.choice(SEED_URLS)
                        if new_seed not in visited and new_seed not in frontier: frontier.append(new_seed)
                time.sleep(CRAWL_DELAY)
            update_pagerank(); backup_db(); time.sleep(60)
        except Exception as e: print("Auto Crawler Error:",e); time.sleep(60)
def start_crawler_late():
    time.sleep(5)
    try:
        conn=get_db(); c=conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; conn.close()
        if c==0:
            for u in SEED_URLS[:3]:
                try: add_page(u)
                except: pass
        load_frontier_from_db(); conn=get_db(); rows=conn.execute("SELECT url FROM pages").fetchall()
        for r in rows: visited.add(r[0])
        conn.close(); t=threading.Thread(target=auto_crawler_loop,daemon=True); t.start()
    except Exception as e: print("Late Crawler Error:",e)
threading.Thread(target=start_crawler_late,daemon=True).start()

# ============ API ============
@app.route('/api/search')
def search():
    q=request.args.get('q','').strip() or request.args.get('query','').strip(); page=safe_page()
    if not q: return jsonify({"error":"Kuch likho!"})
    start_time=time.time()
    try: results,clean_q,suggestion,total_found,knowledge=engine.search(q,top_k=RESULTS_PER_PAGE,page=page)
    except Exception as e: return jsonify({"error":str(e),"results":[]}),500
    search_time=round(time.time()-start_time,2)
    try: conn=get_db(); conn.execute("INSERT INTO search_log (query, results, created_at) VALUES (?,?,?)",(q,len(results),str(datetime.now()))); conn.commit(); conn.close()
    except: pass
    total_pages=math.ceil(total_found/RESULTS_PER_PAGE) if total_found else 1
    return jsonify({"kind":"customsearch#search","searchInformation":{"searchTime":search_time,"totalResults":str(total_found),"formattedTotalResults":f"{total_found:,}"},"did_you_mean":suggestion,"clean_query":clean_q,"query":q,"page":page,"total_pages":total_pages,"total_found":total_found,"search_time":search_time,"knowledge_panel":knowledge,"items":results,"results":results,"title":results[0]["title"] if results else q,"answer":results[0]["snippet"] if results else "Ye wala mere Engine me abhi nahi hai. Crawler ghum raha hai!","source":"ROBBER V9 FIXED","url":results[0]["url"] if results else "","photo":results[0].get("photo","") if results else "","videos_list":[{"title":f"{q} - YouTube par dekho","url":f"https://www.youtube.com/results?search_query={urllib.parse.quote(q)}","thumb":""}]})
@app.route('/complete/search')
@app.route('/api/suggest')
def suggest():
    q=request.args.get('q','').strip().lower()
    if not q: return jsonify({"suggestions":[]})
    conn=get_db()
    try:
        rows=conn.execute("SELECT query, COUNT(*) c FROM search_log WHERE query LIKE ? GROUP BY query ORDER BY c DESC LIMIT 5",(f"%{q}%",)).fetchall(); sug=[r[0] for r in rows]
        rows2=conn.execute("SELECT DISTINCT word FROM index_table WHERE word LIKE ? LIMIT 5",(f"{q}%",)).fetchall()
        for r in rows2:
            if r[0] not in sug: sug.append(r[0])
        if request.path=='/complete/search': return jsonify([q,sug[:8]])
        return jsonify({"suggestions":sug[:8],"query":q})
    finally: conn.close()
@app.route('/api/trending')
def trending():
    conn=get_db()
    try:
        rows=conn.execute("SELECT query, COUNT(*) c FROM search_log WHERE created_at >= datetime('now','-1 day') GROUP BY query ORDER BY c DESC LIMIT 10").fetchall(); return jsonify({"trending":[r[0] for r in rows] or ["Cricket","Gold Price","Weather","News","Bijli"]})
    finally: conn.close()

# === FIXED DISCOVER + NEWS - ROZ NAYA - V9 ===
@app.route('/api/discover')
def api_discover():
    try:
        conn=get_db()
        today=date.today().isoformat()
        rows=conn.execute("SELECT title, url, text, thumbnail, photos, created_at FROM pages ORDER BY id DESC LIMIT 50").fetchall()
        conn.close()
        items=[]
        for r in rows:
            title,url,text,thumb,photos_j,created=r
            try: photos=json.loads(photos_j) if photos_j else []
            except: photos=[]
            img=thumb or (photos[0] if photos else f"https://picsum.photos/seed/{urllib.parse.quote(title or 'robber')}/600/300")
            items.append({"title":title,"url":url,"snippet":(text or "")[:200],"photo":img,"thumbnail":img,"created_at":created})
        random.seed(today)
        random.shuffle(items)
        if not items:
            items=[
                {"title":"Cricket Live - Aaj ka Match","url":"https://www.cricbuzz.com","snippet":"Live Score dekho","photo":"https://picsum.photos/seed/cricket/600/300","thumbnail":"https://picsum.photos/seed/cricket/600/300"},
                {"title":"Gold Price Aaj - Live","url":"https://www.moneycontrol.com/commodity/gold-price.html","snippet":"Aaj ka Sona ka daam","photo":"https://picsum.photos/seed/gold/600/300","thumbnail":"https://picsum.photos/seed/gold/600/300"},
                {"title":"Aaj ki Badi Khabar","url":"https://www.bbc.com/news","snippet":"BBC News - Aaj ki khabar","photo":"https://picsum.photos/seed/news/600/300","thumbnail":"https://picsum.photos/seed/news/600/300"},
            ]
        return jsonify({"discover": items[:10], "results": items[:10], "items": items[:10], "date": today})
    except Exception as e:
        return jsonify({"discover": [], "error": str(e)})
@app.route('/api/news')
def api_news():
    try:
        conn=get_db()
        rows=conn.execute("SELECT title, url, text, thumbnail, photos FROM pages WHERE title LIKE '%news%' OR text LIKE '%news%' OR url LIKE '%news%' OR url LIKE '%bbc%' OR url LIKE '%ndtv%' ORDER BY id DESC LIMIT 20").fetchall()
        conn.close()
        items=[]
        for r in rows:
            title,url,text,thumb,photos_j=r
            try: photos=json.loads(photos_j) if photos_j else []
            except: photos=[]
            img=thumb or (photos[0] if photos else f"https://picsum.photos/seed/{urllib.parse.quote(title or 'news')}/600/300")
            items.append({"title":title,"url":url,"snippet":(text or "")[:200],"photo":img,"thumbnail":img})
        if not items:
            items=[{"title":"BBC News - Aaj ki Khabar","url":"https://www.bbc.com/news","snippet":"Aaj ki badi khabar padho","photo":"https://picsum.photos/seed/bbc/600/300","thumbnail":"https://picsum.photos/seed/bbc/600/300"}]
        return jsonify({"news": items, "results": items, "items": items})
    except Exception as e:
        return jsonify({"news": [], "error": str(e)})
@app.route('/api/cricket')
def api_cricket():
    return jsonify({"cricket": [], "results": [], "items": []})
@app.route('/api/gold')
def api_gold():
    return jsonify({"gold": "Live", "price": "75000", "results": [], "items": []})
@app.route('/api/weather')
def api_weather():
    return jsonify({"weather": "Sunny", "results": []})
@app.route('/api/cache')
def api_cache():
    u=request.args.get('url','')
    return jsonify({"url": u, "cached": False, "msg": "Cache me nahi hai, Crawler se lao!"})

@app.route('/api/submit-link', methods=['POST'])
def submit_link():
    d=request.json or request.form or {}; url=(d.get('url') or d.get('link') or "").strip()
    if not url: return jsonify({"ok":False,"msg":"Link to do!"})
    if not url.startswith("http"): url="https://"+url
    conn=get_db(); conn.execute("INSERT OR IGNORE INTO submitted_links (url, submitted_at, status) VALUES (?,?,?)",(url,str(datetime.now()),"pending")); conn.commit(); conn.close()
    ping_google_and_robber(url); threading.Thread(target=lambda: add_page(url) if url not in visited else None,daemon=True).start()
    return jsonify({"ok":True,"msg":f"Ho Gaya! Robot Abhi {url} Pe Ja Raha Hai!","url":url})
@app.route('/api/fetch-sitemap', methods=['POST'])
def fetch_sitemap_api():
    d=request.json or {}; url=d.get('url','') or d.get('sitemap','')
    if not url: return jsonify({"ok":False,"msg":"Sitemap URL do!"})
    threading.Thread(target=fetch_sitemap_and_fill,args=(url,0),daemon=True).start()
    return jsonify({"ok":True,"msg":f"Sitemap khol raha hoon: {url} - Thodi der me 1000s link aa jayenge!"})
@app.route('/sitemap.xml')
def sitemap_xml():
    conn=get_db(); rows=conn.execute("SELECT url, created_at FROM pages ORDER BY id DESC LIMIT 5000").fetchall(); conn.close()
    xml='<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for url,created in rows: xml+=f"<url><loc>{url}</loc><lastmod>{str(created)[:10]}</lastmod></url>\n"
    xml+='</urlset>'; return xml,200,{'Content-Type':'application/xml'}
@app.route('/robots.txt')
def robots_txt(): return "User-agent: *\nAllow: /\nSitemap: /sitemap.xml\n",200,{'Content-Type':'text/plain'}
@app.route('/api/engine-info')
def engine_info(): return jsonify({"boss":"PYTHON + JAVA + C++ + GO + SITEMAP VIRAL","search":"BM25 + PAGERANK + COSINE + FRESH","status":"V9 FIXED - GITHUB READY","db":DB_PATH,"seeds":len(SEED_URLS)})
@app.route('/api/crawler-status')
def crawler_status():
    conn=get_db(); p=conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; w=conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]; total_index=conn.execute("SELECT COUNT(*) FROM index_table").fetchone()[0]; logs=conn.execute("SELECT url, created_at FROM crawl_log ORDER BY id DESC LIMIT 10").fetchall(); conn.close()
    return jsonify({"running":crawler_running,"total_pages":p,"total_words":w,"total_index_entries":total_index,"frontier_left":len(frontier),"today_crawled":get_today_crawled(),"last_url":crawler_stats["last_url"],"robot_abhi":crawler_stats["robot_abhi"],"last_time":crawler_stats["last_time"],"last_active":crawler_stats["last_active"],"db_path":DB_PATH,"backup_exists":os.path.exists(BACKUP_PATH)})
@app.route('/api/crawl-now', methods=['POST'])
def crawl_now():
    d=request.json or {}; url=d.get('url','')
    if url:
        if url in visited: visited.remove(url)
        result=add_page(url)
        if result: return jsonify({"ok":True,"msg":f"Crawl + Index ho gaya! {result['title']}","photos":result.get("photos",[]),"videos":result.get("videos",[])})
        return jsonify({"ok":True,"msg":"Is URL se data nahi mila!"})
    if len(frontier)==0: load_frontier_from_db()
    count=0
    for _ in range(10):
        if len(frontier)>0:
            u=frontier.popleft()
            if u in visited: continue
            if add_page(u): count+=1
    return jsonify({"ok":True,"msg":f"{count} Website abhi Crawl kar li!"})
@app.route('/api/stats')
def stats():
    conn=get_db(); p=conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; w=conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]; conn.close()
    return jsonify({"pages":p,"words":w,"status":"ENGINE ON - V9 FIXED","db_path":DB_PATH,"robot_abhi":crawler_stats["robot_abhi"],"last_active":crawler_stats["last_active"]})
@app.route('/api/backup-now', methods=['POST'])
def backup_now_api(): backup_db(); return jsonify({"ok":True,"msg":"Backup Ho Gaya!","backup_path":BACKUP_PATH})
CONSOLE_KEY=os.environ.get("CONSOLE_KEY","")
def check_console():
    if not CONSOLE_KEY: return False
    return request.args.get('console_key')==CONSOLE_KEY or request.headers.get('X-Console-Key')==CONSOLE_KEY
@app.route('/api/console/live')
def console_live():
    if not check_console(): return jsonify({"ok":False,"msg":"Galat Console Key!"}),403
    try:
        conn=get_db(); p=conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]; w=conn.execute("SELECT COUNT(DISTINCT word) FROM index_table").fetchone()[0]; total_index=conn.execute("SELECT COUNT(*) FROM index_table").fetchone()[0]; comp=conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]; logs=conn.execute("SELECT url, created_at FROM crawl_log ORDER BY id DESC LIMIT 10").fetchall(); comps=conn.execute("SELECT name, link, address, about, photo, phone FROM companies ORDER BY id DESC LIMIT 20").fetchall(); conn.close()
        return jsonify({"ok":True,"live":{"robot_abhi":crawler_stats["robot_abhi"],"last_time":crawler_stats["last_time"],"last_active":crawler_stats["last_active"],"today_crawled":get_today_crawled(),"frontier_left":len(frontier),"recent":[{"url":l[0],"time":l[1]} for l in logs]},"total":{"pages":p,"words":w,"total_index":total_index,"companies":comp},"companies":[{"name":c[0],"link":c[1],"address":c[2],"about":c[3],"photo":c[4],"phone":c[5]} for c in comps]})
    except Exception as e: return jsonify({"ok":False,"msg":str(e)})
@app.route('/api/console/add-company', methods=['POST'])
def console_add_company():
    if not check_console(): return jsonify({"ok":False,"msg":"Galat Console Key!"}),403
    d=request.json or {}; name=d.get('name','').strip(); link=d.get('link','') or d.get('url','') or d.get('website',''); address=d.get('address',''); about=d.get('about',''); photo=d.get('photo',''); phone=d.get('phone','')
    if not name and not link: return jsonify({"ok":False,"msg":"Naam ya Link to do!"})
    if not name: name=link
    if not about: about=f"{name} - {address} - Official Website"
    conn=get_db()
    try:
        conn.execute("INSERT INTO companies (name, address, about, photo, link, phone, created_at) VALUES (?,?,?,?,?,?,?)",(name,address,about,photo,link,phone,str(datetime.now())))
        full_text=f"{name} {about} {address} {link} {phone}"; final_url=link if link else f"company://{name}"; photos_json=json.dumps([photo] if photo else [])
        conn.execute("INSERT OR REPLACE INTO pages (title, url, text, lang, created_at, word_count, thumbnail, photos, videos) VALUES (?,?,?,?,?,?,?,?,?)",(name,final_url,full_text,"hinglish",str(datetime.now()),len(full_text.split()),photo,photos_json,"[]"))
        row=conn.execute("SELECT id FROM pages WHERE url=?",(final_url,)).fetchone(); page_id=row[0] if row else 0; conn.commit()
    finally: conn.close()
    try: indexer(page_id,name,full_text)
    except: pass
    if link: ping_google_and_robber(link)
    return jsonify({"ok":True,"msg":f"{name} Add Ho Gaya!"})
@app.route('/api/console/rank', methods=['POST'])
def console_rank():
    if not check_console(): return jsonify({"ok":False,"msg":"Galat Console Key!"}),403
    d=request.json or {}; q=d.get('query','') or d.get('q','')
    if not q: return jsonify({"ok":False,"msg":"Query do!"})
    results,clean_q,suggestion,total,knowledge=engine.search(q)
    return jsonify({"ok":True,"query":q,"clean_query":clean_q,"results":results,"items":results,"knowledge_panel":knowledge})
@app.route('/')
def home():
    idx=os.path.join(BASE_DIR,'index.html')
    if os.path.exists(idx): return send_file(idx)
    return '''<html><head><title>ROBBER</title></head><body style="text-align:center;padding-top:120px;font-family:Arial"><h1>ROBBER</h1><form action="/api/search"><input name="q" placeholder="ROBBER me search karo..."><button>Search</button></form><p>By Abhishek Pal - V9 FIXED</p></body></html>'''
@app.route('/health')
def health(): return jsonify({"status":"OK","engine":"ROBBER V9 FIXED"})
if __name__=='__main__':
    port=int(os.environ.get("PORT",5000)); app.run(host='0.0.0.0',port=port,threaded=True)
