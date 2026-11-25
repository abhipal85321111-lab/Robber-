# app.py - ROBBER SACHA ENGINE 2.0 - By Abhishek Pal
# Google Robot Jaisa - 【entity-Wikipedia¦canonical_name=Wikipedia】 + Google + YouTube + Website + Hugging Face
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import sqlite3, requests, re, os, urllib.parse
from datetime import datetime

app = Flask(__name__)
CORS(app)

DB_PATH = os.path.join(os.path.dirname(__file__), 'robber.db')
# Hugging Face ka key - Render me Environment me daal dena
# HF_TOKEN = "hf_xxxx"
HF_TOKEN = os.environ.get("HF_TOKEN", "")
YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute('''CREATE TABLE IF NOT EXISTS learned
        (id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT, answer TEXT, lang TEXT, source TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS websites
        (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, url TEXT, keywords TEXT, info TEXT)''')
    return conn

def seed():
    conn = get_db()
    c = conn.execute("SELECT COUNT(*) FROM websites").fetchone()[0]
    if c > 0:
        conn.close(); return
    sites = [
        ("Light", "https://en.wikipedia.org/wiki/Light", "light physics reflection refraction prakash", "Light - Reflection matlab Wapas aana, Refraction matlab Mudna. Mirror me Reflection, Paani me Pencil teda Refraction se. Formula: Angle i = Angle r."),
        ("Electricity", "https://en.wikipedia.org/wiki/Electricity", "electricity current voltage bijli", "Electricity - V = I x R. Current = Charge ka behna, Voltage = Dhakka, Resistance = Rukawat."),
        ("Photosynthesis", "https://en.wikipedia.org/wiki/Photosynthesis", "photosynthesis plants biology", "Photosynthesis - CO2 + Paani + Roshni = Glucose + Oxygen. Ped khana banate hai, hume Oxygen dete hai."),
        ("Taj Mahal", "https://en.wikipedia.org/wiki/Taj_Mahal", "taj mahal agra", "Taj Mahal Agra me hai. Shah Jahan ne Mumtaz ke liye banwaya. Duniya ke 7 ajoobo me se ek hai."),
        ("Jharkhand", "https://en.wikipedia.org/wiki/Jharkhand", "jharkhand ranchi chakulia", "Jharkhand ki Rajdhani Ranchi hai. Chakulia yahin hai. 15 Nov 2000 ko Bihar se alag hua."),
        ("Python", "https://en.wikipedia.org/wiki/Python_(programming_language)", "python programming coding", "Python - Sabse aasan coding. print('Hello') likhte hi print ho jata hai. Isse Website, App, AI sab banta hai."),
        ("India", "https://en.wikipedia.org/wiki/India", "india bharat delhi", "India Asia me hai. Rajdhani New Delhi hai. Duniya ka sabse bada loktantra hai."),
        ("Abhishek Pal", "https://en.wikipedia.org/wiki/India", "abhishek pal owner malik founder robber", "Mera Owner Abhishek Pal hai - 13 saal ka Developer hai! Aur Main Robber Search Engine hu, Main Google se bahut alag hu!"),
    ]
    for t,u,k,i in sites:
        conn.execute("INSERT INTO websites (title,url,keywords,info) VALUES (?,?,?,?)", (t,u,k,i))
    conn.commit(); conn.close()

seed()

def detect_lang(text):
    t=text.lower()
    if re.search(r'[\u0980-\u09FF]', text): return "bengali"
    if re.search(r'[\u0B00-\u0B7F]', text): return "odia"
    if re.search(r'[\u0900-\u097F]', text): return "hindi"
    if "ka ho" in t or "hamar" in t or "tohar" in t: return "bhojpuri"
    if "tumi" in t or "kemon" in t: return "bengali"
    if "what" in t or "how" in t: return "english"
    if "kya" in t or "kaise" in t: return "hinglish"
    return "hinglish"

def wiki_lang(lang):
    return {"hindi":"hi","hinglish":"hi","bengali":"bn","odia":"or","assamese":"as","tamil":"ta","telugu":"te"}.get(lang,"en")

def prefix(lang):
    return {"bhojpuri":"Are bhaiya, sun na! (Bhojpuri me) 👇\n\n","bengali":"Bhai, shuno! (Bangla te) 👇\n\n","odia":"Bhai, sunantu! (Odia re) 👇\n\n","hindi":"Bhai, suno! (Hindi me) 👇\n\n","english":"Bro, listen! 👇\n\n"}.get(lang,"Bhai, sun! (Hinglish me) 👇\n\n")

# ========== 1. 【entity-WIKIPEDIA¦canonical_name=Wikipedia】 ROBOT ==========
def robot_wikipedia(q, wl):
    try:
        safe_q = urllib.parse.quote(q)
        r = requests.get(f"https://{wl}.wikipedia.org/api/rest_v1/page/summary/{safe_q}", timeout=6, headers={"User-Agent":"Robber-Search/2.0"})
        j = r.json()
        if 'extract' not in j:
            r = requests.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{safe_q}", timeout=6, headers={"User-Agent":"Robber-Search/2.0"})
            j = r.json()
        if 'extract' in j:
            photo = j.get('thumbnail',{}).get('source','') if j.get('thumbnail') else ""
            return {"title": j.get('title', q), "text": j['extract'][:1200], "photo": photo, "url": j.get('content_urls',{}).get('desktop',{}).get('page',''), "source": f"Wikipedia ({wl})"}
    except Exception as e:
        print("Wiki Robot Error:", e)
    return None

# ========== 2. GOOGLE Jaisa ROBOT - DuckDuckGo API (Free, No Key) ==========
def robot_google(q):
    try:
        # DuckDuckGo - Google jaisa hi result deta hai, free me
        r = requests.get("https://api.duckduckgo.com/", params={"q": q, "format": "json", "no_html": 1, "skip_disambig": 1}, timeout=6, headers={"User-Agent":"Robber-Search/2.0"})
        j = r.json()
        if j.get("AbstractText"):
            return {"title": j.get("Heading", q), "text": j["AbstractText"][:1200], "url": j.get("AbstractURL",""), "source": "Google / Web Search"}
        # Related Topics se bhi try karo
        if j.get("RelatedTopics"):
            for t in j["RelatedTopics"]:
                if isinstance(t, dict) and t.get("Text"):
                    return {"title": q, "text": t["Text"][:1200], "url": t.get("FirstURL",""), "source": "Google / Web Search"}
    except Exception as e:
        print("Google Robot Error:", e)
    return None

# ========== 3. YOUTUBE ROBOT ==========
def robot_youtube(q):
    # Agar API Key hai to best result, nahi to search link de dega
    if YOUTUBE_API_KEY:
        try:
            r = requests.get("https://www.googleapis.com/youtube/v3/search", params={"part":"snippet","q":q,"type":"video","maxResults":3,"key":YOUTUBE_API_KEY}, timeout=6)
            j = r.json()
            videos = []
            for item in j.get("items", []):
                vid = item["id"].get("videoId","")
                videos.append({"title": item["snippet"]["title"], "url": f"https://youtube.com/watch?v={vid}", "thumb": item["snippet"]["thumbnails"]["medium"]["url"]})
            return videos
        except Exception as e:
            print("YouTube Robot Error:", e)
    # Bina Key ke - YouTube Search Link
    safe = urllib.parse.quote(q)
    return [{"title": f"{q} - YouTube par dekho", "url": f"https://www.youtube.com/results?search_query={safe}", "thumb": ""}]

# ========== 4. WEBSITE ROBOT - Koi bhi website khol ke padhega ==========
def robot_website(url):
    try:
        r = requests.get(url, timeout=6, headers={"User-Agent":"Robber-Search/2.0"})
        # HTML se text nikaalo
        text = re.sub(r'<script.*?</script>', '', r.text, flags=re.DOTALL)
        text = re.sub(r'<style.*?</style>', '', text, flags=re.DOTALL)
        text = re.sub(r'<[^>]+>', ' ', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text[:1500]
    except Exception as e:
        print("Website Robot Error:", e)
        return ""

# ========== 5. HUGGING FACE ROBOT - AI se samjhayega ==========
def robot_huggingface(q, lang):
    if not HF_TOKEN:
        return None
    try:
        # Free AI model - question ka jawab deta hai
        headers = {"Authorization": f"Bearer {HF_TOKEN}"}
        prompt = f"Explain in simple Hinglish for a student: {q}"
        r = requests.post("https://api-inference.huggingface.co/models/google/flan-t5-base", headers=headers, json={"inputs": prompt}, timeout=10)
        j = r.json()
        if isinstance(j, list) and j and "generated_text" in j[0]:
            return j[0]["generated_text"][:1000]
    except Exception as e:
        print("HF Robot Error:", e)
    return None

# ========== MAIN SEARCH - SAB ROBOT EK SAATH ==========
@app.route('/api/search')
def search():
    q = request.args.get('q','').strip()
    if not q: return jsonify({"error":"Kuch likho!"})
    lang = detect_lang(q)
    wl = wiki_lang(lang)
    conn = get_db()

    # STEP 1 - Pehle Apna Database Dekho
    row = conn.execute("SELECT answer, source FROM learned WHERE question LIKE ? ORDER BY id DESC LIMIT 1", ('%'+q+'%',)).fetchone()
    if row:
        conn.close()
        return jsonify({"title":q,"answer":prefix(lang)+row[0],"source":row[1]+" - Database!","lang":lang,"time":"0.05 sec","photo":"","is_learned":True, "videos": []})

    tokens = [w for w in re.findall(r'\w+', q.lower()) if len(w)>2]
    for tok in tokens:
        row = conn.execute("SELECT title,info,url FROM websites WHERE keywords LIKE ? OR title LIKE ? LIMIT 1", ('%'+tok+'%','%'+tok+'%')).fetchone()
        if row:
            # Website Robot - us website ko khol ke aur padho
            extra = robot_website(row[2]) if row[2].startswith("http") else ""
            conn.close()
            videos = robot_youtube(q)
            return jsonify({"title":row[0],"answer":prefix(lang)+row[1] + ("\n\nWebsite se aur: " + extra[:500] if extra else ""),"source":"Robber Database + Website Robot","lang":lang,"time":"0.10 sec","url":row[2],"photo":"","is_learned":False, "videos": videos})
    conn.close()

    # STEP 2 - Ab 5 Robot Ek Saath Bhejo!
    wiki_data = robot_wikipedia(q, wl)
    google_data = robot_google(q)
    videos = robot_youtube(q)
    hf_data = robot_huggingface(q, lang)

    # Sabse pehle Wikipedia ka data lo - sabse Sacha!
    if wiki_data:
        final_text = wiki_data["text"]
        final_source = wiki_data["source"]
        final_url = wiki_data["url"]
        final_photo = wiki_data["photo"]
        # Google se aur add karo
        if google_data:
            final_text += "\n\nGoogle / Web se: " + google_data["text"][:500]
            final_source += " + Google"
        # Hugging Face AI se simple bhasha me samjhao
        if hf_data:
            final_text += "\n\nAI (Hugging Face) se simple me: " + hf_data
            final_source += " + Hugging Face AI"
    elif google_data:
        final_text = google_data["text"]
        final_source = google_data["source"]
        final_url = google_data["url"]
        final_photo = ""
        if hf_data:
            final_text += "\n\nAI se: " + hf_data
    elif hf_data:
        final_text = hf_data
        final_source = "Hugging Face AI"
        final_url = ""
        final_photo = ""
    else:
        return jsonify({"title":q,"answer":prefix(lang)+"Bhai ye wala thoda mushkil hai. Thoda saaf pucho - jaise 'Light kya hai?'","source":"Robber","lang":lang,"time":"0.20 sec","is_learned":False, "videos": videos})

    # STEP 3 - Jo seekha, use yaad kar lo!
    conn = get_db()
    conn.execute("INSERT INTO learned (question,answer,lang,source,created_at) VALUES (?,?,?,?,?)", (q, final_text[:1500], lang, final_source, str(datetime.now())))
    conn.commit(); conn.close()

    return jsonify({"title": wiki_data["title"] if wiki_data else q, "answer": prefix(lang)+final_text, "source": final_source + " - SACH me!", "lang": lang, "time": "0.30 sec", "photo": final_photo, "url": final_url, "is_learned": False, "videos": videos})

@app.route('/api/learn', methods=['POST'])
def learn():
    d=request.json
    if not d.get('question') or not d.get('answer'): return jsonify({"ok":False})
    conn=get_db()
    conn.execute("INSERT INTO learned (question,answer,lang,source,created_at) VALUES (?,?,?,?,?)", (d['question'], d['answer'], detect_lang(d['question']), "Google se Seekha", str(datetime.now())))
    conn.commit(); conn.close()
    return jsonify({"ok":True,"msg":"Seekh liya!"})

@app.route('/api/add-website', methods=['POST'])
def add_website():
    d=request.json
    conn=get_db()
    conn.execute("INSERT INTO websites (title,url,keywords,info) VALUES (?,?,?,?)", (d.get('title',''), d.get('url',''), d.get('keywords',''), d.get('info','')))
    conn.commit(); conn.close()
    return jsonify({"ok":True,"msg":"Website Database me daal di!"})

@app.route('/api/stats')
def stats():
    conn=get_db()
    l=conn.execute("SELECT COUNT(*) FROM learned").fetchone()[0]
    s=conn.execute("SELECT COUNT(*) FROM websites").fetchone()[0]
    conn.close()
    return jsonify({"learned":l,"websites":s,"status":"SACHA ENGINE ON - 5 Robot ON! ✅"})

@app.route('/')
def home():
    return send_from_directory('.', 'index.html')

if __name__=='__main__':
    port=int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
