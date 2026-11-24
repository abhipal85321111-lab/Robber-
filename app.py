# app.py - ROBBER SACHA ENGINE - By Abhishek Pal
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import sqlite3, requests, re, os
from datetime import datetime

app = Flask(__name__)
CORS(app)

DB_PATH = os.path.join(os.path.dirname(__file__), 'robber.db')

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

@app.route('/api/search')
def search():
    q=request.args.get('q','').strip()
    if not q: return jsonify({"error":"Kuch likho!"})
    lang=detect_lang(q)
    conn=get_db()
    row=conn.execute("SELECT answer, source FROM learned WHERE question LIKE ? ORDER BY id DESC LIMIT 1", ('%'+q.split()[0]+'%',)).fetchone()
    if row:
        conn.close()
        return jsonify({"title":q,"answer":prefix(lang)+row[0],"source":row[1]+" - Database!","lang":lang,"time":"0.05 sec","photo":"","is_learned":True})
    tokens=[w for w in re.findall(r'\w+', q.lower()) if len(w)>2]
    for tok in tokens:
        row=conn.execute("SELECT title,info,url FROM websites WHERE keywords LIKE ? OR title LIKE ? LIMIT 1", ('%'+tok+'%','%'+tok+'%')).fetchone()
        if row:
            conn.close()
            return jsonify({"title":row[0],"answer":prefix(lang)+row[1],"source":"Robber Database","lang":lang,"time":"0.10 sec","url":row[2],"photo":"","is_learned":False})
    conn.close()
    wl=wiki_lang(lang)
    try:
        r=requests.get(f"https://{wl}.wikipedia.org/api/rest_v1/page/summary/{q}", timeout=6)
        j=r.json()
        if 'extract' not in j:
            r=requests.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{q}", timeout=6)
            j=r.json()
        if 'extract' in j:
            photo=j.get('thumbnail',{}).get('source','') if j.get('thumbnail') else ""
            conn=get_db()
            conn.execute("INSERT INTO learned (question,answer,lang,source,created_at) VALUES (?,?,?,?,?)", (q, j['extract'][:1000], lang, "Wikipedia", str(datetime.now())))
            conn.commit(); conn.close()
            return jsonify({"title":j.get('title',q),"answer":prefix(lang)+j['extract'][:1000],"source":f"Wikipedia ({wl}) - SACH me!","lang":lang,"time":"0.20 sec","photo":photo,"url":j.get('content_urls',{}).get('desktop',{}).get('page',''),"is_learned":False})
    except Exception as e:
        print("Wiki Error:", e)
    return jsonify({"title":q,"answer":prefix(lang)+"Bhai ye wala thoda mushkil hai. Thoda saaf pucho - jaise 'Light kya hai?'","source":"Robber","lang":lang,"time":"0.20 sec","is_learned":False})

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
    return jsonify({"learned":l,"websites":s,"status":"SACHA ENGINE ON - Render! ✅"})

@app.route('/')
def home():
    return send_from_directory('.', 'index.html')

if __name__=='__main__':
    port=int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
