# app.py - ROBBER BRAHMASTRA - By Abhishek Pal - Elexara Labs
# Python = Crawler + API | Java = Indexer | C++ = Ranker | Go = Darwaza
# RobberBot/1.0 - Sitemap se link, page se link, 200 robot alag alag site pe
from flask import Flask,request,jsonify,send_file,Response,redirect
from flask_cors import CORS
import sqlite3,requests,re,os,urllib.parse,math,time,threading,json,random,gzip,hashlib,subprocess
from datetime import datetime,date
from collections import Counter,deque
import xml.etree.ElementTree as ET
app=Flask(__name__);CORS(app)
BASE=os.path.dirname(os.path.abspath(__file__))
DB=os.path.join(os.environ.get("DATA_DIR",BASE),"robber.db")
ROBOTS=int(os.environ.get("ROBOTS",200))
FRONTIER_MAX=int(os.environ.get("FRONTIER_MAX",5000000))
SITEMAP_DEPTH=4
frontier=deque();frontier_set=set();visited=set();visited_sitemaps=set();dead=set()
crawler_running=False
frontier_lock=threading.Lock();known_domains=set();domain_lock={};domain_time={}
sitemap_sem=threading.Semaphore(50)
stats_live={"robot_abhi":"","last_active":"","padha_total":0,"error_total":0,"dead_total":0,"link_total":0}
NEWS_WORDS=["news","khabar","aajtak","ndtv","bhaskar","jagran","amarujala","patrika","hindustan","abplive","indiatv","news18","zeenews","timesofindia"]
def clean_url(url):
 try:
  p=urllib.parse.urlparse(url.strip())
  if p.scheme not in ("http","https") or not p.netloc:return ""
  q=[(k,v) for k,v in urllib.parse.parse_qsl(p.query) if not k.lower().startswith(("utm_","fbclid","gclid","ref","source"))]
  path=re.sub(r"/+$","",p.path) or "/"
  return urllib.parse.urlunparse((p.scheme,p.netloc.lower(),path,"",urllib.parse.urlencode(q),""))
 except:return ""
def note_new_site(url):
 d=urllib.parse.urlparse(url).netloc
 if d and d not in known_domains:
  known_domains.add(d);print("Nayi site mili:",d,"Total site:",len(known_domains),flush=True)
def push_frontier(url):
 url=clean_url(url)
 if not url or url in visited or url in dead or len(frontier)>=FRONTIER_MAX:return
 with frontier_lock:
  if url in frontier_set:return
  frontier_set.add(url)
  stats_live["link_total"]+=1
  if stats_live["link_total"]%50000==0:print("Link line me bhare:",stats_live["link_total"],"Abhi line me:",len(frontier),"Padha:",stats_live["padha_total"],"Site:",len(known_domains),flush=True)
  if any(w in url for w in NEWS_WORDS):frontier.appendleft(url)
  else:frontier.append(url)
 note_new_site(url)
def get_db():
 c=sqlite3.connect(DB,timeout=30,check_same_thread=False)
 c.execute("PRAGMA journal_mode=WAL;");c.execute("PRAGMA busy_timeout=30000;");c.execute("PRAGMA synchronous=NORMAL;")
 return c
def init_db():
 conn=get_db()
 conn.execute("CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,url TEXT UNIQUE,text TEXT,created_at TEXT,thumbnail TEXT DEFAULT '',photos TEXT DEFAULT '',videos TEXT DEFAULT '',pagerank REAL DEFAULT 0.15)")
 conn.execute("CREATE TABLE IF NOT EXISTS index_table(word TEXT,page_id INTEGER,count INTEGER,in_title INTEGER DEFAULT 0)")
 conn.execute("CREATE INDEX IF NOT EXISTS idx_word ON index_table(word)")
 conn.execute("CREATE TABLE IF NOT EXISTS search_log(id INTEGER PRIMARY KEY AUTOINCREMENT,query TEXT,results INTEGER,created_at TEXT)")
 conn.execute("CREATE TABLE IF NOT EXISTS frontier_table(url TEXT UNIQUE,added_at TEXT)")
 conn.execute("CREATE TABLE IF NOT EXISTS daily_stats(day TEXT PRIMARY KEY,crawled INTEGER DEFAULT 0,last_url TEXT)")
 conn.execute("CREATE TABLE IF NOT EXISTS click_log(id INTEGER PRIMARY KEY AUTOINCREMENT,query TEXT,url TEXT,created_at TEXT)")
 for sql in ["ALTER TABLE pages ADD COLUMN content_hash TEXT DEFAULT ''","ALTER TABLE index_table ADD COLUMN source TEXT DEFAULT 'python'","ALTER TABLE index_table ADD COLUMN tf_score REAL DEFAULT 0"]:
  try:conn.execute(sql)
  except:pass
 conn.commit();conn.close()
init_db()
SEED_DOMAINS="bbc.com ndtv.com thehindu.com indianexpress.com hindustantimes.com aajtak.in amarujala.com bhaskar.com jagran.com livehindustan.com cnn.com reuters.com aljazeera.com news18.com abplive.com indiatv.in patrika.com wikihow.com britannica.com khanacademy.org geeksforgeeks.org w3schools.com stackoverflow.com github.com medium.com quora.com reddit.com techcrunch.com theverge.com gadgets360.com gsmarena.com 91mobiles.com cricbuzz.com espncricinfo.com icc-cricket.com fifa.com olympics.com moneycontrol.com bseindia.com nseindia.com forbes.com livemint.com nasa.gov isro.gov.in nature.com who.int pib.gov.in irctc.co.in amazon.in flipkart.com zomato.com swiggy.com naukri.com imdb.com ted.com coursera.org healthline.com carwale.com pinterest.com unsplash.com pexels.com weather.com bookmyshow.com spotify.com sarkariresult.com freejobalert.com unacademy.com byjus.com theprint.in scroll.in firstpost.com deccanherald.com outlookindia.com youtube.com".split()
SEED_URLS=list(dict.fromkeys(["https://en.wikipedia.org/wiki/Main_Page","https://hi.wikipedia.org/wiki/Main_Page","https://timesofindia.indiatimes.com","https://zeenews.india.com"]+["https://www."+d for d in SEED_DOMAINS]))
HDR={"User-Agent":"Mozilla/5.0 (compatible; RobberBot/1.0; By Abhishek Pal)","Accept-Language":"hi-IN,hi;q=0.9,en;q=0.8"}
session=requests.Session();session.headers.update(HDR)
def sitemaps_from_robots(site):
 base=f"{urllib.parse.urlparse(site).scheme}://{urllib.parse.urlparse(site).netloc}";found=[]
 try:
  r=session.get(base+"/robots.txt",timeout=8)
  if r.status_code==200:
   for line in r.text.splitlines():
    if line.lower().strip().startswith("sitemap:"):
     sm=line.split(":",1)[1].strip()
     if sm:found.append(sm)
 except:stats_live["error_total"]+=1
 return found or [base+"/sitemap.xml"]
def fetch_sitemap(sm,depth=0):
 if depth>SITEMAP_DEPTH or sm in visited_sitemaps:return
 visited_sitemaps.add(sm)
 with sitemap_sem:
  for try_no in range(3):
   try:
    r=session.get(sm,timeout=15)
    if r.status_code!=200:return
    content=gzip.decompress(r.content) if r.content[:2]==b'\x1f\x8b' else r.content
    urls=re.findall(r'<loc>(https?://[^<]+)</loc>',content.decode('utf-8',errors='ignore'))
    print("Sitemap khula:",sm,"Link mile:",len(urls),"Line me total:",len(frontier),flush=True)
    for u in urls:
     u=u.strip()
     if u.endswith(".xml") or u.endswith(".xml.gz"):
      threading.Thread(target=fetch_sitemap,args=(u,depth+1),daemon=True).start()
     else:push_frontier(u)
    return
   except Exception:
    stats_live["error_total"]+=1;time.sleep(2)
  print("Sitemap nahi khula, chhod diya:",sm,flush=True)
def strip_tags(s):return re.sub(r'\s+',' ',re.sub(r'<[^>]+>',' ',s or '')).strip()
def crawl_page(url):
 for try_no in range(3):
  try:
   if url.endswith(".xml"):return None
   r=session.get(url,timeout=8)
   if r.status_code in (403,404,410):return None
   if r.status_code!=200:time.sleep(1);continue
   if "text/html" not in r.headers.get("Content-Type","text/html"):return None
   html=r.text;url=clean_url(r.url) or url
   m=re.search(r'<title>(.*?)</title>',html,re.I|re.S)
   og=re.search(r'property=["\']og:title["\'] content=["\']([^"\']+)["\']',html)
   title=strip_tags(og.group(1) if og else (m.group(1) if m else url))[:200]
   photos=[];raw=re.findall(r'property=["\'](?:og:image|twitter:image)["\'] content=["\']([^"\']+)["\']',html)
   raw+=re.findall(r'<img[^>]+(?:src|data-src|data-lazy-src)=["\']([^"\']+)["\']',html)
   for ss in re.findall(r'srcset=["\']([^"\']+)["\']',html):
    raw+=[p.strip().split(" ")[0] for p in ss.split(",")]
   for im in raw:
    if any(x in im.lower() for x in [".svg","logo","icon","pixel","blank","data:"]):continue
    im=urllib.parse.urljoin(url,im)
    if im.startswith("http") and im not in photos:photos.append(im)
    if len(photos)>=20:break
   videos=[]
   for y in re.findall(r'youtube\.com/(?:embed/|watch\?v=)([A-Za-z0-9_-]{6,})',html)+re.findall(r'youtu\.be/([A-Za-z0-9_-]{6,})',html):
    v=f"https://www.youtube.com/watch?v={y}"
    if v not in videos:videos.append(v)
   for v in re.findall(r'https?://(?:www\.)?(?:instagram\.com/(?:reel|p)/[A-Za-z0-9_-]+|facebook\.com/[^"\']+/videos/\d+|fb\.watch/[A-Za-z0-9_-]+|vimeo\.com/\d+)',html):
    if v not in videos:videos.append(v)
   for v in re.findall(r'["\']([^"\']+\.mp4[^"\']*)["\']',html):
    v=urllib.parse.urljoin(url,v)
    if v not in videos:videos.append(v)
   if any(s in url for s in ["youtube.com/watch","youtu.be/","instagram.com/reel","instagram.com/p/","facebook.com"]):
    if url not in videos:videos.insert(0,url)
   text=re.sub(r'<script.*?</script>',' ',html,flags=re.S|re.I)
   text=re.sub(r'<style.*?</style>',' ',text,flags=re.S|re.I)
   text=strip_tags(text)[:15000]
   if len(text)<100:text=title+" "+url
   links=[]
   for href in re.findall(r'href=["\']([^"\']+)["\']',html):
    if href.startswith(("#","javascript:","mailto:","tel:")):continue
    full=clean_url(urllib.parse.urljoin(url,href))
    if not full:continue
    if any(x in full.lower() for x in [".jpg",".png",".pdf",".css",".js",".svg",".mp4",".xml",".zip",".gif"]):continue
    if "google.com/search" in full:continue
    if len(full)<300 and full not in links:links.append(full)
    if len(links)>=300:break
   random.shuffle(links)
   return {"title":title,"url":url,"text":text,"links":links[:150],"photos":photos,"videos":videos[:10],"thumbnail":photos[0] if photos else ""}
  except Exception:
   stats_live["error_total"]+=1;time.sleep(1+try_no)
 return None
def add_page(url):
 url=clean_url(url)
 if not url or url in visited or url in dead:return None
 visited.add(url);data=crawl_page(url)
 if not data:
  visited.discard(url);dead.add(url);stats_live["dead_total"]+=1;return None
 url=data["url"];visited.add(url)
 now=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
 stats_live.update({"robot_abhi":url,"last_active":now});stats_live["padha_total"]+=1
 if stats_live["padha_total"]%100==0:
  print("Padha total:",stats_live["padha_total"],"Line me:",len(frontier),"Link bhare total:",stats_live["link_total"],"Site:",len(known_domains),"Error:",stats_live["error_total"],"Mara page:",stats_live["dead_total"],flush=True)
 conn=get_db()
 try:
  conn.execute("INSERT INTO pages(title,url,text,created_at,thumbnail,photos,videos) VALUES (?,?,?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET title=excluded.title,text=excluded.text,created_at=excluded.created_at,thumbnail=excluded.thumbnail,photos=excluded.photos,videos=excluded.videos",(data["title"],url,data["text"],now,data["thumbnail"],json.dumps(data["photos"]),json.dumps(data["videos"])))
  pid=conn.execute("SELECT id FROM pages WHERE url=?",(url,)).fetchone()[0]
  conn.execute("DELETE FROM index_table WHERE page_id=?",(pid,))
  conn.execute("INSERT INTO daily_stats VALUES (?,?,?) ON CONFLICT(day) DO UPDATE SET crawled=crawled+1,last_url=excluded.last_url",(date.today().isoformat(),1,url))
  conn.commit()
 except Exception as e:
  stats_live["error_total"]+=1;print("Godam Error:",e,flush=True);return None
 finally:conn.close()
 for link in data["links"]:push_frontier(link)
 return {"id":pid,"title":data["title"],"url":url}
def robot_worker():
 while True:
  try:
   url=None
   with frontier_lock:
    for i,u in enumerate(list(frontier)[:2000]):
     d=urllib.parse.urlparse(u).netloc
     if d not in domain_lock and time.time()-domain_time.get(d,0)>0.5:
      url=u;del frontier[i];frontier_set.discard(u);domain_lock[d]=1;break
   if not url:
    time.sleep(0.3);continue
   d=urllib.parse.urlparse(url).netloc
   try:add_page(url)
   except Exception as e:stats_live["error_total"]+=1;print("Loop Error:",e,flush=True)
   finally:
    domain_time[d]=time.time();domain_lock.pop(d,None)
  except Exception:
   stats_live["error_total"]+=1;time.sleep(2)
def robot_amar():
 while True:
  try:robot_worker()
  except Exception:
   stats_live["error_total"]+=1;print("Robot gira, fir khada ho raha hai",flush=True);time.sleep(2)
def seed_all():
 for seed in SEED_URLS:push_frontier(seed)
 for seed in SEED_URLS:
  def go(s=seed):
   try:
    for sm in sitemaps_from_robots(s):fetch_sitemap(sm,0)
   except:stats_live["error_total"]+=1
  threading.Thread(target=go,daemon=True).start()
def crawler_loop():
 global crawler_running;crawler_running=True
 print("ROBBER CRAWLER START, SEED:",len(SEED_URLS),"ROBOT:",ROBOTS,"LINE MAX:",FRONTIER_MAX,flush=True)
 try:
  conn=get_db()
  for (u,) in conn.execute("SELECT url FROM pages").fetchall():
   cu=clean_url(u)
   if cu:visited.add(cu)
  conn.close()
 except Exception as e:print("Purana data nahi mila:",e,flush=True)
 seed_all()
 for i in range(ROBOTS):threading.Thread(target=robot_amar,daemon=True).start()
threading.Thread(target=lambda:(time.sleep(5),crawler_loop()),daemon=True).start()
def pehredaar_loop():
 while True:
  time.sleep(300)
  try:
   if len(frontier)<100:
    print("Line khali hai, fir se seed aur sitemap khol raha hu",flush=True)
    visited_sitemaps.clear();seed_all()
    try:fetch_today_news()
    except:pass
   else:
    print("Pehredaar: Line me",len(frontier),"page hai, sab thik hai",flush=True)
  except Exception as e:
   stats_live["error_total"]+=1;print("Pehredaar Error:",e,flush=True)
threading.Thread(target=pehredaar_loop,daemon=True).start()
sitemap_done_domains=set()
def link_factory_loop():
 while True:
  try:
   nayi_site=[d for d in list(known_domains) if d not in sitemap_done_domains]
   for d in nayi_site[:50]:
    sitemap_done_domains.add(d)
    def go(domain=d):
     try:
      for sm in sitemaps_from_robots("https://"+domain):fetch_sitemap(sm,0)
     except:stats_live["error_total"]+=1
    threading.Thread(target=go,daemon=True).start()
   if nayi_site:
    print("Link Factory: nayi site ke sitemap khole:",min(50,len(nayi_site)),"Line me:",len(frontier),flush=True)
  except Exception as e:
   stats_live["error_total"]+=1;print("Link Factory Error:",e,flush=True)
  time.sleep(60)
threading.Thread(target=link_factory_loop,daemon=True).start()
HINGLISH={"kya hai":"","kaise":"how","kab":"when","kahan":"where","kaun":"who","kyu":"why","kyun":"why","roshni":"light","bijli":"electricity","paani":"water","ped":"plant","prithvi":"earth","chand":"moon","suraj":"sun","sona":"gold","mausam":"weather","khabar":"news","daam":"price","batao":"","kya":"","hai":"","ka":"","ki":"","ke":"","me":"","mai":"","ko":"","se":"","par":"","bhai":""}
SYN={"suraj":["sun","light"],"sun":["suraj"],"chand":["moon"],"moon":["chand"],"paani":["water"],"water":["paani"],"bijli":["electricity"],"gold":["sona"],"sona":["gold"],"cricket":["ipl","match"],"news":["khabar"],"weather":["mausam"],"owner":["abhishek","pal","founder"],"abhishek":["owner","founder"]}
def clean_query(q):
 q=q.lower().strip()
 for ph,rep in HINGLISH.items():
  if " " in ph:q=q.replace(ph," "+rep+" ")
 out=[]
 for w in re.findall(r'\w+',q):
  if w in HINGLISH:
   if HINGLISH[w]:out.append(HINGLISH[w])
  else:out.append(w)
 return " ".join(out) if out else q
def expand(words):
 out=list(words)
 for w in words:out.extend(SYN.get(w,[]))
 return list(set(out))
def snippet_of(text,words):
 low=(text or "").lower()
 for w in words:
  i=low.find(w)
  if i!=-1:return text[max(0,i-150):i+550]
 return (text or "")[:650]
def cpp_rank(q):
 exe=os.path.join(BASE,"ranker")
 if not os.path.exists(exe):return None
 try:
  out=subprocess.run([exe,q,DB,"json"],capture_output=True,text=True,timeout=5)
  data=json.loads(out.stdout.strip() or "[]")
  return {int(x["id"]):float(x["score"]) for x in data}
 except Exception:
  return None
def engine_search(q,page=1,top_k=10):
 cq=clean_query(q);words=[w for w in re.findall(r'\w+',cq) if len(w)>2]
 if not words:return [],cq,0,None
 conn=get_db();scores=cpp_rank(q)
 try:
  if not scores:
   scores={};exp=expand(words)
   total=conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0] or 1
   for word in exp:
    df=conn.execute("SELECT COUNT(DISTINCT page_id) FROM index_table WHERE word=?",(word,)).fetchone()[0] or 1
    idf=math.log(1+(total-df+0.5)/(df+0.5))
    for pid,cnt,in_title in conn.execute("SELECT page_id,MAX(count),MAX(in_title) FROM index_table WHERE word=? GROUP BY page_id",(word,)).fetchall():
     s=idf*((cnt*2.5)/(cnt+1.5))*100
     if in_title:s+=200
     if word not in words:s*=0.5
     scores[pid]=scores.get(pid,0)+s
  total_found=len(scores);ranked=sorted(scores.items(),key=lambda x:x[1],reverse=True)
  pids=[p for p,_ in ranked[(page-1)*top_k:page*top_k]];results=[];knowledge=None
  for pid in pids:
   row=conn.execute("SELECT title,url,text,created_at,thumbnail,photos,videos,pagerank FROM pages WHERE id=?",(pid,)).fetchone()
   if not row:continue
   title,url,text,created,thumb,photos_j,videos_j,pr=row
   try:photos=json.loads(photos_j) if photos_j else []
   except:photos=[]
   try:videos=json.loads(videos_j) if videos_j else []
   except:videos=[]
   domain=urllib.parse.urlparse(url).netloc if url.startswith("http") else url
   score=scores[pid]
   photo=thumb or (photos[0] if photos else "")
   item={"title":title,"url":url,"domain":domain,"displayLink":domain,"favicon":f"https://www.google.com/s2/favicons?domain={domain}&sz=32","snippet":snippet_of(text,words),"score":round(score,2),"photo":photo,"thumbnail":photo,"photos":photos,"videos":videos,"created_at":created}
   if knowledge is None:knowledge={"title":title,"subtitle":domain,"description":(text or "")[:500],"image":photo,"url":url,"domain":domain}
   results.append(item)
  return results,cq,total_found,knowledge
 finally:conn.close()
TRUST={"wikipedia.org":100,"bbc.com":90,"ndtv.com":85,"thehindu.com":85,"indianexpress.com":85,"aajtak.in":80,"bhaskar.com":80,"jagran.com":80,"amarujala.com":80,"gov.in":95,"nic.in":95,"isro.gov.in":95,"nasa.gov":90,"who.int":90}
SPAM_WORDS=["casino","betting","free money","lottery winner","click here to earn"]
_search_cache={}
def content_hash(text):
 words=re.findall(r'\w+',(text or "").lower())[:200]
 return hashlib.md5(" ".join(words).encode()).hexdigest()
def pagerank_loop():
 while True:
  time.sleep(3600)
  try:
   conn=get_db();rows=conn.execute("SELECT id,url FROM pages LIMIT 20000").fetchall()
   domain_count=Counter(urllib.parse.urlparse(u).netloc for _,u in rows)
   for pid,url in rows:
    d=urllib.parse.urlparse(url).netloc
    pr=0.15+min(2.0,domain_count.get(d,0)/500.0)
    for t,score in TRUST.items():
     if d.endswith(t):pr+=score/100.0
    conn.execute("UPDATE pages SET pagerank=? WHERE id=?",(pr,pid))
   conn.commit();conn.close();print("PageRank ho gaya",flush=True)
  except Exception as e:print("PageRank Error:",e,flush=True)
threading.Thread(target=pagerank_loop,daemon=True).start()
def freshness_score(created):
 try:
  dt=datetime.strptime(str(created)[:19],"%Y-%m-%d %H:%M:%S")
  hours=max(0,(datetime.now()-dt).total_seconds()/3600)
  if hours<6:return 300
  if hours<24:return 200
  if hours<24*7:return 100
  if hours<24*30:return 30
  return 0
 except:return 0
def brahmastra_rerank(q,results):
 conn=get_db();clicks={}
 try:
  for url,cnt in conn.execute("SELECT url,COUNT(*) FROM click_log WHERE query=? GROUP BY url",(q.lower(),)).fetchall():clicks[url]=cnt
 except:pass
 finally:conn.close()
 seen_hash=set();out=[]
 shopping=any(w in q.lower() for w in ["daam","price","kharid","buy","offer","sasta"])
 video_want=any(w in q.lower() for w in ["video","reel","youtube","dekho"])
 photo_want=any(w in q.lower() for w in ["photo","tasveer","image","wallpaper"])
 for r in results:
  h=content_hash(r.get("snippet","")+" "+r.get("title",""))
  if h in seen_hash:continue
  seen_hash.add(h);score=r.get("score",0)
  score+=freshness_score(r.get("created_at",""));score+=clicks.get(r["url"],0)*150
  d=r.get("domain","")
  for t,s in TRUST.items():
   if d.endswith(t):score+=s*2
  if any(w in (r.get("title","")+" "+r.get("snippet","")).lower() for w in SPAM_WORDS):score-=1000
  if shopping and any(s in d for s in ["amazon","flipkart","meesho","myntra"]):score+=400
  if video_want and r.get("videos"):score+=400
  if photo_want and r.get("photos"):score+=400
  if r.get("photos"):score+=20
  if r.get("videos"):score+=20
  r["brahmastra_score"]=round(score,2);out.append(r)
 return sorted(out,key=lambda x:x["brahmastra_score"],reverse=True)
@app.route('/api/click',methods=['POST','GET'])
def api_click():
 data=request.get_json(silent=True) or {}
 q=(request.args.get('q') or data.get('q','')).strip()
 url=(request.args.get('url') or data.get('url','')).strip()
 if q and url:
  try:
   conn=get_db();conn.execute("INSERT INTO click_log VALUES (NULL,?,?,?)",(q.lower(),url,str(datetime.now())));conn.commit();conn.close()
   _search_cache.pop(q.lower(),None)
  except:pass
 return jsonify({"ok":True})
@app.route('/api/search')
def search():
 q=(request.args.get('q') or request.args.get('query') or '').strip()
 if not q:return jsonify({"error":"Kuch likho!","results":[]})
 try:page=max(1,int(request.args.get('page',1)))
 except:page=1
 t0=time.time();results,cq,total,knowledge=engine_search(q,page,30)
 results=brahmastra_rerank(q,results)[:10]
 if len(results)<3:
  try:
   r=session.get("https://en.wikipedia.org/w/api.php",params={"action":"query","list":"search","srsearch":q,"srlimit":8,"format":"json"},timeout=10)
   for it in r.json().get("query",{}).get("search",[]):
    url="https://en.wikipedia.org/wiki/"+urllib.parse.quote(it["title"].replace(" ","_"))
    results.append({"title":it["title"],"url":url,"domain":"en.wikipedia.org","snippet":strip_tags(it.get("snippet","")),"photo":"","thumbnail":"","photos":[],"videos":[]})
    push_frontier(url)
   total=max(total,len(results))
   if not knowledge and results:knowledge={"title":results[0]["title"],"subtitle":"en.wikipedia.org","description":results[0]["snippet"],"image":"","url":results[0]["url"],"domain":"en.wikipedia.org"}
  except:pass
 try:
  conn=get_db();conn.execute("INSERT INTO search_log VALUES (NULL,?,?,?)",(q,len(results),str(datetime.now())));conn.commit();conn.close()
 except:pass
 return jsonify({"query":q,"clean_query":cq,"page":page,"total_found":total,"total_pages":math.ceil(total/10) if total else 1,"search_time":round(time.time()-t0,2),"knowledge_panel":knowledge,"items":results,"results":results,"answer":results[0]["snippet"] if results else "Crawler ghum raha hai!","source":"ROBBER BRAHMASTRA","did_you_mean":did_you_mean(q),"instant":instant_answer(q)})
_news={"time":0,"items":[]}
def fetch_today_news():
 if time.time()-_news["time"]<1800 and _news["items"]:return _news["items"]
 items=[]
 try:
  r=session.get("https://news.google.com/rss?hl=hi&gl=IN&ceid=IN:hi",timeout=15)
  root=ET.fromstring(r.content)
  for it in root.findall(".//item")[:15]:
   title=it.findtext("title") or "";link=it.findtext("link") or "";pub=it.findtext("pubDate") or ""
   items.append({"title":title,"url":link,"snippet":pub,"photo":"","thumbnail":"","created_at":pub,"domain":"news.google.com"})
   if link:push_frontier(link)
 except Exception as e:print("News Error:",e)
 if items:_news["time"]=time.time();_news["items"]=items
 return items
@app.route('/api/discover')
def api_discover():
 items=fetch_today_news();return jsonify({"discover":items,"results":items,"items":items,"date":date.today().isoformat()})
@app.route('/api/news')
def api_news():
 q=(request.args.get('q') or '').strip()
 if q:
  rows,cq,total,_=engine_search(q,1,20);return jsonify({"query":q,"results":brahmastra_rerank(q,rows),"items":rows,"total_found":total})
 items=fetch_today_news();return jsonify({"news":items,"results":items,"items":items})
@app.route('/api/images')
def api_images():
 q=(request.args.get('q') or '').strip()
 if not q:return jsonify({"query":q,"images":[],"results":[]})
 results,cq,total,_=engine_search(q,1,20);imgs=[]
 for r in results:
  for p in (r.get("photos") or []):imgs.append({"photo":p,"thumbnail":p,"title":r["title"],"url":r["url"],"domain":r.get("domain","")})
 return jsonify({"query":q,"images":imgs[:20],"results":imgs[:20]})
@app.route('/api/videos')
def api_videos():
 q=(request.args.get('q') or '').strip()
 if not q:return jsonify({"query":q,"videos":[],"results":[]})
 results,cq,total,_=engine_search(q,1,20);vids=[];seen=set()
 for r in results:
  for v in (r.get("videos") or []):
   if v in seen:continue
   seen.add(v);vids.append({"title":r["title"],"url":v,"thumbnail":(r.get("photos") or [""])[0],"domain":urllib.parse.urlparse(v).netloc,"snippet":r["snippet"]})
 return jsonify({"query":q,"videos":vids[:15],"results":vids[:15]})
_words_cache={"time":0,"words":[]}
def all_index_words():
 if time.time()-_words_cache["time"]>600 or not _words_cache["words"]:
  conn=get_db()
  try:
   _words_cache["words"]=[r[0] for r in conn.execute("SELECT DISTINCT word FROM index_table LIMIT 8000").fetchall()];_words_cache["time"]=time.time()
  finally:conn.close()
 return _words_cache["words"]
def did_you_mean(q):
 try:
  words=all_index_words()
  if not words:return ""
  fixed=[]
  for w in re.findall(r'\w+',q.lower()):
   if len(w)<=3 or w in words:fixed.append(w);continue
   best=w;best_score=0
   for aw in words:
    if abs(len(aw)-len(w))>2:continue
    common=len(set(aw)&set(w))
    if common>best_score:best_score=common;best=aw
   fixed.append(best if best_score>=len(w)-1 else w)
  fq=" ".join(fixed);return fq if fq!=q.lower() else ""
 except:return ""
def instant_answer(q):
 t=q.lower().strip()
 m=re.search(r'([\d\.]+)\s*(?:ka|of)\s*([\d\.]+)\s*%',t)
 if m:
  a,b=float(m.group(1)),float(m.group(2));return {"type":"calculator","title":f"{a} ka {b}%","answer":str(round(a*b/100,2))}
 if re.fullmatch(r'[\d\.\+\-\*\/\(\) ]+',t) and any(c in t for c in "+-*/"):
  try:return {"type":"calculator","title":t,"answer":str(round(eval(t,{"__builtins__":{}},{}),4))}
  except:pass
 units={("km","mile"):0.621371,("mile","km"):1.60934,("kg","gram"):1000,("gram","kg"):0.001,("meter","feet"):3.28084,("feet","meter"):0.3048,("liter","ml"):1000,("ml","liter"):0.001}
 m=re.search(r'([\d\.]+)\s*(\w+)\s*(?:to|me|in)\s*(\w+)',t)
 if m and (m.group(2),m.group(3)) in units:
  a=float(m.group(1));f=units[(m.group(2),m.group(3))];return {"type":"unit","title":f"{a} {m.group(2)}","answer":f"{round(a*f,4)} {m.group(3)}"}
 if any(w in t for w in ["aaj ki date","today date","aaj kya date"]):return {"type":"date","title":"Aaj ki Date","answer":date.today().strftime("%d %B %Y")}
 if any(w in t for w in ["time kya","samay kya","what is time"]):return {"type":"time","title":"Abhi ka Time","answer":datetime.now().strftime("%I:%M %p")}
 if "robber" in t and any(w in t for w in ["owner","malik","banaya","founder"]):return {"type":"knowledge","title":"ROBBER ke Founder","answer":"Abhishek Pal, Elexara Labs, India"}
 return None
@app.route('/api/suggest')
def api_suggest():
 q=(request.args.get('q') or '').strip().lower()
 if len(q)<2:return jsonify({"query":q,"suggestions":[]})
 sug=[];conn=get_db()
 try:
  sug=[r[0] for r in conn.execute("SELECT query FROM search_log WHERE query LIKE ? GROUP BY query ORDER BY COUNT(*) DESC LIMIT 6",(q+"%",)).fetchall()]
  if len(sug)<6:
   for (w,) in conn.execute("SELECT DISTINCT word FROM index_table WHERE word LIKE ? LIMIT 10",(q+"%",)).fetchall():
    if w not in sug:sug.append(w)
    if len(sug)>=8:break
 finally:conn.close()
 return jsonify({"query":q,"suggestions":sug[:8]})
@app.route('/api/trending')
def api_trending():
 trends=[];conn=get_db()
 try:
  trends=[r[0] for r in conn.execute("SELECT query FROM search_log WHERE created_at>=datetime('now','-1 day') GROUP BY query ORDER BY COUNT(*) DESC LIMIT 10").fetchall()]
  if len(trends)<10:
   for (t,) in conn.execute("SELECT title FROM pages WHERE title!='' ORDER BY id DESC LIMIT 30").fetchall():
    t=t.split(" - ")[0].split(" | ")[0].strip()[:60]
    if t and t not in trends:trends.append(t)
    if len(trends)>=10:break
 finally:conn.close()
 return jsonify({"trending":trends[:10]})
@app.route('/api/weather')
def api_weather():
 city=(request.args.get('city') or 'Delhi').strip()
 try:
  geo=session.get("https://geocoding-api.open-meteo.com/v1/search",params={"name":city,"count":1,"language":"en"},timeout=8).json()
  if not geo.get("results"):return jsonify({"city":city,"error":"city nahi mili"})
  place=geo["results"][0]
  w=session.get("https://api.open-meteo.com/v1/forecast",params={"latitude":place["latitude"],"longitude":place["longitude"],"current":"temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m","timezone":"Asia/Kolkata"},timeout=8).json()
  cur=w.get("current",{})
  return jsonify({"city":place["name"],"state":place.get("admin1",""),"temp":cur.get("temperature_2m"),"humidity":cur.get("relative_humidity_2m"),"wind":cur.get("wind_speed_10m"),"code":cur.get("weather_code")})
 except Exception as e:return jsonify({"city":city,"error":str(e)})
@app.route('/api/currency')
def api_currency():
 amount=request.args.get('amount',1,type=float);frm=(request.args.get('from') or 'USD').strip().upper();to=(request.args.get('to') or 'INR').strip().upper()
 try:
  data=session.get(f"https://api.exchangerate-api.com/v4/latest/{frm}",timeout=8).json()
  rate=data.get("rates",{}).get(to)
  if not rate:return jsonify({"error":"currency nahi mili"})
  return jsonify({"amount":amount,"from":frm,"to":to,"rate":rate,"result":round(amount*rate,2),"date":data.get("date","")})
 except Exception as e:return jsonify({"error":str(e)})
@app.route('/api/dictionary')
def api_dictionary():
 word=(request.args.get('word') or '').strip().lower()
 if not word:return jsonify({"error":"word khali hai"})
 try:
  data=session.get("https://api.dictionaryapi.dev/api/v2/entries/en/"+urllib.parse.quote(word),timeout=8).json()
  entry=data[0];meanings=[]
  for m in entry.get("meanings",[])[:3]:
   defs=m.get("definitions",[])
   if defs:meanings.append({"type":m.get("partOfSpeech",""),"meaning":defs[0].get("definition",""),"example":defs[0].get("example","")})
  return jsonify({"word":word,"phonetic":entry.get("phonetic",""),"meanings":meanings})
 except:return jsonify({"word":word,"error":"matlab nahi mila"})
@app.route('/api/wiki')
def api_wiki():
 q=(request.args.get('q') or '').strip();lang=(request.args.get('lang') or 'en').strip()
 if not q:return jsonify({"error":"query khali hai"})
 try:
  data=session.get(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/"+urllib.parse.quote(q.replace(" ","_")),timeout=8).json()
  return jsonify({"title":data.get("title",q),"description":data.get("description",""),"extract":data.get("extract",""),"image":(data.get("thumbnail") or {}).get("source",""),"url":(data.get("content_urls",{}).get("desktop") or {}).get("page","")})
 except:return jsonify({"query":q,"error":"wikipedia pe nahi mila"})
@app.route('/api/stats')
def api_stats():
 conn=get_db()
 try:
  data={"pages":conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0],"words":conn.execute("SELECT COUNT(*) FROM index_table").fetchone()[0],"searches":conn.execute("SELECT COUNT(*) FROM search_log").fetchone()[0],"clicks":conn.execute("SELECT COUNT(*) FROM click_log").fetchone()[0],"frontier":len(frontier),"link_total":stats_live["link_total"],"visited":len(visited),"sites":len(known_domains),"sitemaps":len(visited_sitemaps),"robots":ROBOTS,"crawler_running":crawler_running,"robot_abhi":stats_live["robot_abhi"],"last_active":stats_live["last_active"],"padha_total":stats_live["padha_total"],"error_total":stats_live["error_total"],"mara_page":stats_live["dead_total"],"engine":"ROBBER BRAHMASTRA","founder":"Abhishek Pal"}
 finally:conn.close()
 return jsonify(data)
@app.route('/health')
def health():return jsonify({"status":"ok","engine":"ROBBER BRAHMASTRA","crawler_running":crawler_running,"time":datetime.now().isoformat()})
@app.route('/ping')
def ping():return "pong"
@app.route('/robots.txt')
def robots_txt():return Response("User-agent: *\nAllow: /\nSitemap: /sitemap.xml\n",mimetype="text/plain")
@app.route('/sitemap.xml')
def sitemap_xml():
 conn=get_db();rows=conn.execute("SELECT url,created_at FROM pages ORDER BY id DESC LIMIT 5000").fetchall();conn.close()
 xml=['<?xml version="1.0" encoding="UTF-8"?>','<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
 for url,created in rows:xml.append(f"<url><loc>{url}</loc><lastmod>{str(created)[:10]}</lastmod></url>")
 xml.append('</urlset>');return Response("\n".join(xml),mimetype="application/xml")
@app.errorhandler(404)
def not_found(e):
 if request.path.startswith('/api/'):return jsonify({"error":"ye page nahi hai"}),404
 return redirect('/')
@app.route('/')
def home():
 idx=os.path.join(BASE,'index.html')
 if os.path.exists(idx):return send_file(idx)
 return '<html><body style="text-align:center;padding-top:120px;font-family:Arial"><h1><span style="color:#FF2D2D">ROB</span>BER</h1><p>Engine chal gaya dost. Ab index.html lagao.</p></body></html>'
if __name__=='__main__':
 app.run(host='0.0.0.0',port=int(os.environ.get('PORT',5000)))