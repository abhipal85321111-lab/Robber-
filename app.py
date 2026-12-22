# app.py - ROBBER - By Abhishek Pal - Elexara Labs
# Har robot alag site | Apna Elasticsearch | Apna Vector | Photo/Video asli
from flask import Flask,request,jsonify,send_file,Response
from flask_cors import CORS
import sqlite3,requests,re,os,urllib.parse,math,time,threading,json,random,gzip
from datetime import datetime,date
from collections import deque,Counter,defaultdict
import xml.etree.ElementTree as ET
app=Flask(__name__);CORS(app)
BASE=os.path.dirname(os.path.abspath(__file__))
DB=os.path.join(os.environ.get("DATA_DIR",BASE),"robber.db")
PAGE_ROBOTS=int(os.environ.get("PAGE_ROBOTS",30))
SITEMAP_ROBOTS=10;IMAGE_ROBOTS=5;VIDEO_ROBOTS=5
visited=set();visited_sitemaps=set();dead=set()
domain_queues=defaultdict(deque);domain_busy=set();queued=set()
sitemap_queue=deque();sitemap_set=set()
image_queue=deque();video_queue=deque()
lock=threading.Lock();known_domains=set();robots_cache={}
stats={"padha":0,"link":0,"error":0,"dead":0,"photo":0,"video":0,"abhi":""}
NEWS=["news","khabar","aajtak","ndtv","bhaskar","jagran","amarujala","patrika","hindustan","abplive","indiatv","news18","zeenews"]
STOP=set("the and for with that this from are was were has have had not but you your can will just hai hain tha thi ka ki ke me mai ko se par aur bhi nahi kya ye woh is us ek do".split())
MATLAB={"suraj":["sun","solar"],"sun":["suraj"],"chand":["moon"],"moon":["chand"],"paani":["water"],"water":["paani"],"bijli":["electricity","power"],"sona":["gold"],"gold":["sona"],"mausam":["weather"],"weather":["mausam"],"khabar":["news"],"news":["khabar"],"daam":["price"],"price":["daam"],"ped":["plant","tree"],"prithvi":["earth"],"earth":["prithvi"],"roshni":["light"],"light":["roshni"],"khel":["sports","game"],"cricket":["ipl","match"],"film":["movie"],"movie":["film"],"gaana":["song","music"],"song":["gaana"]}
def clean_url(u):
 try:
  p=urllib.parse.urlparse((u or "").strip())
  if p.scheme not in ("http","https") or not p.netloc:return ""
  q=[(k,v) for k,v in urllib.parse.parse_qsl(p.query) if not k.lower().startswith(("utm_","fbclid","gclid"))]
  return urllib.parse.urlunparse((p.scheme,p.netloc.lower(),re.sub(r"/+$","",p.path) or "/","",urllib.parse.urlencode(q),""))
 except Exception:return ""
def get_db():
 c=sqlite3.connect(DB,timeout=30,check_same_thread=False)
 c.execute("PRAGMA journal_mode=WAL;");c.execute("PRAGMA busy_timeout=30000;")
 return c
def init_db():
 c=get_db()
 try:
  c.execute("CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,url TEXT UNIQUE,text TEXT,created_at TEXT,thumbnail TEXT DEFAULT '',photos TEXT DEFAULT '[]',videos TEXT DEFAULT '[]')")
  c.execute("CREATE TABLE IF NOT EXISTS frontier_table(url TEXT UNIQUE)")
  c.execute("CREATE TABLE IF NOT EXISTS search_log(id INTEGER PRIMARY KEY AUTOINCREMENT,query TEXT,results INTEGER,created_at TEXT)")
  c.execute("CREATE TABLE IF NOT EXISTS index_table(word TEXT,page_id INTEGER,count INTEGER,in_title INTEGER DEFAULT 0)")
  c.execute("CREATE INDEX IF NOT EXISTS idx_word ON index_table(word)")
  c.execute("CREATE INDEX IF NOT EXISTS idx_page ON index_table(page_id)")
  c.execute("CREATE TABLE IF NOT EXISTS images(id INTEGER PRIMARY KEY AUTOINCREMENT,page_url TEXT,image_url TEXT UNIQUE,size INTEGER DEFAULT 0,width INTEGER DEFAULT 0,height INTEGER DEFAULT 0)")
  c.execute("CREATE TABLE IF NOT EXISTS videos_table(id INTEGER PRIMARY KEY AUTOINCREMENT,page_url TEXT,video_url TEXT UNIQUE,title TEXT DEFAULT '')")
  c.commit()
 finally:c.close()
init_db()
SEEDS="wikipedia.org wikihow.com britannica.com khanacademy.org coursera.org udemy.com geeksforgeeks.org w3schools.com stackoverflow.com github.com medium.com quora.com reddit.com bbc.com cnn.com reuters.com aljazeera.com ndtv.com thehindu.com indianexpress.com hindustantimes.com aajtak.in amarujala.com bhaskar.com jagran.com livehindustan.com news18.com abplive.com indiatv.in patrika.com theprint.in scroll.in firstpost.com deccanherald.com techcrunch.com theverge.com gadgets360.com gsmarena.com 91mobiles.com cricbuzz.com espncricinfo.com icc-cricket.com fifa.com olympics.com moneycontrol.com bseindia.com nseindia.com forbes.com livemint.com groww.in zerodha.com nasa.gov isro.gov.in nature.com who.int pib.gov.in irctc.co.in makemytrip.com amazon.in flipkart.com meesho.com myntra.com ajio.com zomato.com swiggy.com naukri.com indeed.com linkedin.com imdb.com bookmyshow.com hotstar.com netflix.com spotify.com gaana.com sarkariresult.com freejobalert.com unacademy.com healthline.com webmd.com cardekho.com bikewale.com olx.in 99acres.com magicbricks.com weather.com timeanddate.com pinterest.com unsplash.com pexels.com ted.com youtube.com".split()
SEED_URLS=list(dict.fromkeys(["https://en.wikipedia.org/wiki/Main_Page","https://hi.wikipedia.org/wiki/Main_Page","https://timesofindia.indiatimes.com","https://zeenews.india.com"]+["https://www."+d for d in SEEDS]))
HDR={"User-Agent":"Mozilla/5.0 (compatible; RobberBot/1.0; By Abhishek Pal)","Accept-Language":"hi-IN,hi;q=0.9,en;q=0.8"}
session=requests.Session();session.headers.update(HDR)
def words_of(text):
 return [w for w in re.findall(r'\w+',(text or '').lower()) if len(w)>2 and w not in STOP]
# ---------- APNA ELASTICSEARCH + VECTOR ----------
def index_page(c,pid,title,text):
 c.execute("DELETE FROM index_table WHERE page_id=?",(pid,))
 title_words=set(words_of(title));counts=Counter(words_of(title+" "+text))
 rows=[(w,pid,cnt,1 if w in title_words else 0) for w,cnt in counts.most_common(500)]
 c.executemany("INSERT INTO index_table VALUES (?,?,?,?)",rows)
def apna_search(q,top=10):
 words=words_of(q)
 if not words:return []
 expanded=list(words)
 for w in words:expanded+=MATLAB.get(w,[])
 expanded=list(dict.fromkeys(expanded))
 c=get_db();scores={}
 try:
  total=c.execute("SELECT COUNT(*) FROM pages").fetchone()[0] or 1
  for w in expanded:
   rows=c.execute("SELECT page_id,count,in_title FROM index_table WHERE word=?",(w,)).fetchall()
   if not rows:continue
   idf=math.log(1+(total-len(rows)+0.5)/(len(rows)+0.5))
   for pid,cnt,in_title in rows:
    s=idf*((cnt*2.5)/(cnt+1.5))*100
    if in_title:s+=200
    if w not in words:s*=0.6
    scores[pid]=scores.get(pid,0)+s
  ranked=sorted(scores.items(),key=lambda x:x[1],reverse=True)[:top]
  out=[]
  for pid,score in ranked:
   row=c.execute("SELECT title,url,text,created_at,thumbnail,photos,videos FROM pages WHERE id=?",(pid,)).fetchone()
   if not row:continue
   title,url,text,created,thumb,pj,vj=row
   try:photos=json.loads(pj or "[]")
   except Exception:photos=[]
   try:videos=json.loads(vj or "[]")
   except Exception:videos=[]
   low=(text or "").lower()
   i=min([low.find(w) for w in words if low.find(w)!=-1] or [0])
   out.append({"title":title,"url":url,"domain":urllib.parse.urlparse(url).netloc,"snippet":(text or "")[max(0,i-120):i+500],"score":round(score,2),"photo":thumb or "","thumbnail":thumb or "","photos":photos,"videos":videos,"created_at":created})
  return out
 except Exception as e:
  print("Search Error:",e,flush=True);return []
 finally:c.close()
# ---------- CRAWLER: HAR SITE KI APNI LINE ----------
def push(u):
 u=clean_url(u)
 if not u or u in visited or u in dead:return
 d=urllib.parse.urlparse(u).netloc
 if not d:return
 with lock:
  if u in queued:return
  queued.add(u);stats["link"]+=1
  if any(w in u for w in NEWS):domain_queues[d].appendleft(u)
  else:domain_queues[d].append(u)
  if d not in known_domains:
   known_domains.add(d)
   if d not in sitemap_set:sitemap_set.add(d);sitemap_queue.append(d)
   print("Nayi site:",d,"Total site:",len(known_domains),flush=True)
  if stats["link"]%50000==0:
   line=sum(len(v) for v in domain_queues.values())
   print("Link bhare:",stats["link"],"Line me:",line,"Padha:",stats["padha"],"Site:",len(known_domains),flush=True)
def line_total():
 with lock:return sum(len(v) for v in domain_queues.values())
def allowed(url):
 try:
  d=urllib.parse.urlparse(url).netloc
  if d not in robots_cache:
   dis=[]
   try:
    r=session.get("https://"+d+"/robots.txt",timeout=6)
    if r.status_code==200:
     agent=False
     for line in r.text.splitlines():
      line=line.strip().lower()
      if line.startswith("user-agent:"):agent=line.split(":",1)[1].strip() in ("*","robberbot")
      elif agent and line.startswith("disallow:"):
       p=line.split(":",1)[1].strip()
       if p and p!="/":dis.append(p)
   except Exception:pass
   robots_cache[d]=dis
  path=urllib.parse.urlparse(url).path
  return not any(path.startswith(p) for p in robots_cache.get(d,[]))
 except Exception:return True
def sitemaps_of(domain):
 found=[]
 try:
  r=session.get("https://"+domain+"/robots.txt",timeout=8)
  if r.status_code==200:
   for line in r.text.splitlines():
    if line.lower().strip().startswith("sitemap:"):
     sm=line.split(":",1)[1].strip()
     if sm:found.append(sm)
 except Exception:stats["error"]+=1
 return found or ["https://"+domain+"/sitemap.xml","https://"+domain+"/sitemap_index.xml"]
def fetch_sitemap(sm,depth=0):
 if depth>4 or sm in visited_sitemaps:return
 visited_sitemaps.add(sm)
 try:
  r=session.get(sm,timeout=20)
  if r.status_code!=200:return
  data=gzip.decompress(r.content) if r.content[:2]==b'\x1f\x8b' else r.content
  urls=re.findall(r'<loc>(https?://[^<]+)</loc>',data.decode('utf-8',errors='ignore'))
  print("Sitemap khula:",sm,"Link mile:",len(urls),"Line me:",line_total(),flush=True)
  for u in urls:
   u=u.strip()
   if u.endswith((".xml",".xml.gz")):fetch_sitemap(u,depth+1)
   else:push(u)
 except Exception as e:
  stats["error"]+=1;print("Sitemap nahi khula:",sm,e,flush=True)
def sitemap_robot():
 while True:
  try:
   domain=None
   with lock:
    if sitemap_queue:domain=sitemap_queue.popleft()
   if not domain:time.sleep(2);continue
   for sm in sitemaps_of(domain):fetch_sitemap(sm)
  except Exception:stats["error"]+=1;time.sleep(2)
def strip_tags(s):return re.sub(r'\s+',' ',re.sub(r'<[^>]+>',' ',s or '')).strip()
def crawl_page(url):
 try:
  if not allowed(url):return None
  r=session.get(url,timeout=10)
  if r.status_code!=200 or "text/html" not in r.headers.get("Content-Type","text/html"):return None
  html=r.text or "";url=clean_url(r.url) or url
  m=re.search(r'<title>(.*?)</title>',html,re.I|re.S)
  og=re.search(r'property=["\']og:title["\'] content=["\']([^"\']+)["\']',html)
  title=strip_tags(og.group(1) if og else (m.group(1) if m else url))[:200]
  photos=[]
  raw=re.findall(r'property=["\'](?:og:image|twitter:image)["\'] content=["\']([^"\']+)["\']',html)
  raw+=re.findall(r'<img[^>]+(?:src|data-src|data-lazy-src)=["\']([^"\']+)["\']',html)
  for im in raw:
   if any(x in im.lower() for x in [".svg","logo","icon","pixel","data:"]):continue
   im=urllib.parse.urljoin(url,im)
   if im.startswith("http") and im not in photos:photos.append(im)
   if len(photos)>=20:break
  videos=[]
  for y in re.findall(r'youtube\.com/(?:embed/|watch\?v=)([A-Za-z0-9_-]{6,})',html)+re.findall(r'youtu\.be/([A-Za-z0-9_-]{6,})',html):
   v="https://www.youtube.com/watch?v="+y
   if v not in videos:videos.append(v)
  for v in re.findall(r'["\']([^"\']+\.mp4[^"\']*)["\']',html):
   v=urllib.parse.urljoin(url,v)
   if v not in videos:videos.append(v)
  text=strip_tags(re.sub(r'<(script|style).*?</\1>',' ',html,flags=re.S|re.I))[:15000]
  if len(text)<100:text=title+" "+url
  links=[]
  for href in re.findall(r'href=["\']([^"\']+)["\']',html):
   if href.startswith(("#","javascript:","mailto:","tel:")):continue
   full=clean_url(urllib.parse.urljoin(url,href))
   if full and len(full)<300 and not any(x in full.lower() for x in [".jpg",".png",".pdf",".css",".js",".svg",".mp4",".xml",".zip"]):links.append(full)
   if len(links)>=300:break
  random.shuffle(links)
  return {"title":title,"url":url,"text":text,"links":links[:150],"photos":photos,"videos":videos[:10]}
 except Exception:
  stats["error"]+=1;return None
def add_page(url):
 if url in visited or url in dead:return
 visited.add(url);data=crawl_page(url)
 if not data:
  visited.discard(url);dead.add(url);stats["dead"]+=1;return
 url=data["url"];visited.add(url);stats["padha"]+=1;stats["abhi"]=url
 now=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
 c=get_db()
 try:
  c.execute("INSERT INTO pages(title,url,text,created_at,thumbnail,photos,videos) VALUES (?,?,?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET title=excluded.title,text=excluded.text,created_at=excluded.created_at,thumbnail=excluded.thumbnail,photos=excluded.photos,videos=excluded.videos",
   (data["title"],url,data["text"],now,data["photos"][0] if data["photos"] else "",json.dumps(data["photos"]),json.dumps(data["videos"])))
  row=c.execute("SELECT id FROM pages WHERE url=?",(url,)).fetchone()
  if row:index_page(c,row[0],data["title"],data["text"])
  c.execute("DELETE FROM frontier_table WHERE url=?",(url,));c.commit()
 except Exception as e:print("Godam Error:",e,flush=True)
 finally:c.close()
 for p in data["photos"]:image_queue.append((url,p))
 for v in data["videos"]:video_queue.append((url,v,data["title"]))
 for link in data["links"]:push(link)
 if stats["padha"]%100==0:print("Padha:",stats["padha"],"Line me:",line_total(),"Site:",len(known_domains),"Photo:",stats["photo"],"Video:",stats["video"],"Error:",stats["error"],flush=True)
def page_robot(robot_no):
 my_domain=None
 while True:
  try:
   url=None
   with lock:
    if my_domain and domain_queues.get(my_domain):
     url=domain_queues[my_domain].popleft();queued.discard(url)
    else:
     if my_domain:domain_busy.discard(my_domain);my_domain=None
     best=None;best_len=0
     for d,q in domain_queues.items():
      if d not in domain_busy and len(q)>best_len:best=d;best_len=len(q)
     if best:
      my_domain=best;domain_busy.add(best)
      url=domain_queues[best].popleft();queued.discard(url)
      print("Robot",robot_no,"ne site pakdi:",best,"uski line me:",best_len,flush=True)
   if not url:time.sleep(1);continue
   add_page(url);time.sleep(1)
  except Exception as e:stats["error"]+=1;print("Robot Error:",e,flush=True);time.sleep(1)
def image_robot():
 while True:
  try:
   if not image_queue:time.sleep(2);continue
   page_url,img=image_queue.popleft()
   r=session.head(img,timeout=8,allow_redirects=True)
   if r.status_code!=200:continue
   if "image" not in r.headers.get("Content-Type",""):continue
   size=int(r.headers.get("Content-Length",0) or 0)
   if size and size<3000:continue
   c=get_db()
   try:
    c.execute("INSERT OR IGNORE INTO images(page_url,image_url,size) VALUES (?,?,?)",(page_url,img,size));c.commit()
    stats["photo"]+=1
   finally:c.close()
  except Exception:time.sleep(1)
def video_robot():
 while True:
  try:
   if not video_queue:time.sleep(2);continue
   page_url,vid,title=video_queue.popleft()
   ok=False
   if "youtube.com/watch" in vid:
    try:
     r=session.get("https://www.youtube.com/oembed",params={"url":vid,"format":"json"},timeout=8)
     if r.status_code==200:title=r.json().get("title",title);ok=True
    except Exception:ok=False
   else:
    try:
     r=session.head(vid,timeout=8,allow_redirects=True)
     ok=r.status_code==200
    except Exception:ok=False
   if not ok:continue
   c=get_db()
   try:
    c.execute("INSERT OR IGNORE INTO videos_table(page_url,video_url,title) VALUES (?,?,?)",(page_url,vid,title));c.commit()
    stats["video"]+=1
   finally:c.close()
  except Exception:time.sleep(1)
_news={"day":"","items":[]}
def fetch_news():
 if _news["day"]==date.today().isoformat() and _news["items"]:return _news["items"]
 items=[]
 try:
  r=session.get("https://news.google.com/rss?hl=hi&gl=IN&ceid=IN:hi",timeout=15)
  root=ET.fromstring(r.content)
  for it in root.findall(".//item")[:20]:
   title=it.findtext("title") or "";link=it.findtext("link") or ""
   items.append({"title":title,"url":link,"snippet":it.findtext("pubDate") or "","photo":"","thumbnail":"","domain":"news.google.com"})
   if link:push(link)
 except Exception as e:print("News Error:",e,flush=True)
 if items:_news["day"]=date.today().isoformat();_news["items"]=items
 return items
def news_robot():
 while True:
  try:fetch_news()
  except Exception:pass
  time.sleep(3600)
def save_frontier():
 while True:
  time.sleep(60)
  try:
   sample=[]
   with lock:
    for q in domain_queues.values():
     sample+=list(q)[:2000]
     if len(sample)>=50000:break
   c=get_db()
   c.executemany("INSERT OR IGNORE INTO frontier_table VALUES (?)",[(u,) for u in sample[:50000]])
   c.commit();c.close();print("Line save ho gayi:",min(len(sample),50000),flush=True)
  except Exception as e:print("Line save Error:",e,flush=True)
def start_crawler():
 c=get_db()
 try:
  for (u,) in c.execute("SELECT url FROM pages").fetchall():
   if clean_url(u):visited.add(clean_url(u))
  for (u,) in c.execute("SELECT url FROM frontier_table LIMIT 50000").fetchall():push(u)
 except Exception as e:print("Purana data Error:",e,flush=True)
 finally:c.close()
 for s in SEED_URLS:push(s)
 print("ROBBER START | Page robot:",PAGE_ROBOTS,"har robot alag site | Sitemap:",SITEMAP_ROBOTS,"Photo:",IMAGE_ROBOTS,"Video:",VIDEO_ROBOTS,"News:1",flush=True)
 for _ in range(SITEMAP_ROBOTS):threading.Thread(target=sitemap_robot,daemon=True).start()
 for i in range(1,PAGE_ROBOTS+1):threading.Thread(target=page_robot,args=(i,),daemon=True).start()
 for _ in range(IMAGE_ROBOTS):threading.Thread(target=image_robot,daemon=True).start()
 for _ in range(VIDEO_ROBOTS):threading.Thread(target=video_robot,daemon=True).start()
 threading.Thread(target=news_robot,daemon=True).start()
 threading.Thread(target=save_frontier,daemon=True).start()
threading.Thread(target=lambda:(time.sleep(3),start_crawler()),daemon=True).start()
@app.route('/api/search')
def api_search():
 q=(request.args.get('q') or '').strip()
 if not q:return jsonify({"error":"Kuch likho!","results":[],"items":[]})
 t0=time.time();results=apna_search(q,10)
 try:
  c=get_db();c.execute("INSERT INTO search_log VALUES (NULL,?,?,?)",(q.lower(),len(results),str(datetime.now())));c.commit();c.close()
 except Exception:pass
 return jsonify({"query":q,"total_found":len(results),"search_time":round(time.time()-t0,2),"results":results,"items":results,"answer":results[0]["snippet"] if results else "Crawler ghum raha hai!"})
@app.route('/api/suggest')
def api_suggest():
 q=(request.args.get('q') or '').strip().lower()
 if len(q)<2:return jsonify({"query":q,"suggestions":[]})
 sug=[];c=get_db()
 try:
  sug=[r[0] for r in c.execute("SELECT query FROM search_log WHERE query LIKE ? GROUP BY query ORDER BY COUNT(*) DESC LIMIT 6",(q+"%",)).fetchall()]
  if len(sug)<8:
   for (w,) in c.execute("SELECT word FROM index_table WHERE word LIKE ? GROUP BY word ORDER BY COUNT(*) DESC LIMIT 10",(q+"%",)).fetchall():
    if w not in sug:sug.append(w)
    if len(sug)>=8:break
 except Exception:pass
 finally:c.close()
 return jsonify({"query":q,"suggestions":sug[:8]})
@app.route('/api/trending')
def api_trending():
 trends=[];c=get_db()
 try:trends=[r[0] for r in c.execute("SELECT query FROM search_log WHERE created_at>=datetime('now','-1 day') GROUP BY query ORDER BY COUNT(*) DESC LIMIT 10").fetchall()]
 except Exception:pass
 finally:c.close()
 return jsonify({"trending":trends})
@app.route('/api/discover')
def api_discover():
 items=fetch_news();return jsonify({"discover":items,"results":items,"items":items,"date":date.today().isoformat()})
@app.route('/api/news')
def api_news():
 items=fetch_news();return jsonify({"news":items,"results":items,"items":items})
@app.route('/api/images')
def api_images():
 q=(request.args.get('q') or '').strip();imgs=[]
 for r in apna_search(q,20):
  for p in r["photos"]:imgs.append({"photo":p,"thumbnail":p,"title":r["title"],"url":r["url"],"domain":r["domain"]})
 return jsonify({"query":q,"images":imgs[:20],"results":imgs[:20]})
@app.route('/api/videos')
def api_videos():
 q=(request.args.get('q') or '').strip();vids=[]
 for r in apna_search(q,20):
  for v in r["videos"]:vids.append({"title":r["title"],"url":v,"thumbnail":r["thumbnail"],"domain":urllib.parse.urlparse(v).netloc,"snippet":r["snippet"]})
 return jsonify({"query":q,"videos":vids[:15],"results":vids[:15]})
@app.route('/api/stats')
def api_stats():
 pages=photos=videos=words=0;c=get_db()
 try:
  pages=c.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
  photos=c.execute("SELECT COUNT(*) FROM images").fetchone()[0]
  videos=c.execute("SELECT COUNT(*) FROM videos_table").fetchone()[0]
  words=c.execute("SELECT COUNT(*) FROM index_table").fetchone()[0]
 except Exception:pass
 finally:c.close()
 return jsonify({"pages":pages,"frontier":line_total(),"link_total":stats["link"],"padha_total":stats["padha"],"sites":len(known_domains),"robot_site_pe":len(domain_busy),"sitemaps":len(visited_sitemaps),"shabd_index_me":words,"photo_check_hui":photos,"video_check_hui":videos,"error_total":stats["error"],"mara_page":stats["dead"],"robot_abhi":stats["abhi"],"engine":"ROBBER APNA","founder":"Abhishek Pal"})
@app.route('/health')
def health():return jsonify({"status":"ok","engine":"ROBBER","time":datetime.now().isoformat()})
@app.route('/ping')
def ping():return "pong"
@app.route('/robots.txt')
def robots_txt():return Response("User-agent: *\nAllow: /\n",mimetype="text/plain")
@app.route('/')
def home():
 idx=os.path.join(BASE,'index.html')
 if os.path.exists(idx):return send_file(idx)
 return '<html><body style="text-align:center;padding-top:120px;font-family:Arial"><h1><span style="color:#FF2D2D">ROB</span>BER</h1><p>Engine chal gaya dost.</p></body></html>'
@app.errorhandler(404)
def not_found(e):
 if request.path.startswith('/api/'):return jsonify({"error":"ye page nahi hai"}),404
 return home()
if __name__=='__main__':
 app.run(host='0.0.0.0',port=int(os.environ.get('PORT',5000)))