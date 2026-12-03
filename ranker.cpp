// ranker.cpp - C++ - ROBBER Asli Ranker - GOOGLE WALA V2
// Compile: g++ ranker.cpp -o ranker -lsqlite3
// Run: ./ranker "prakash kya hai" robber.db
#include <bits/stdc++.h>
#include <sqlite3.h>
using namespace std;

string toLower(string s){
  for(char &c: s) c = tolower(c);
  return s;
}

// Hinglish clean - Google jesa
string cleanQuery(string q){
  q = toLower(q);
  vector<pair<string,string>> mp = {
    {"kaise","how"},{"kab","when"},{"kahan","where"},{"kaun","who"},
    {"kyu","why"},{"kyun","why"},{"prakash","light"},{"roshni","light"},
    {"bijli","electricity"},{"paani","water"},{"suraj","sun"},{"chand","moon"},
    {"kya","what"},{"batao",""},{"matlab","meaning"},{"hai",""},
    {"ka",""},{"ki",""},{"ke",""},{"ko",""},{"se",""},{"par",""},{"aur","and"}
  };
  for(auto &p: mp){
    string from = " "+p.first+" ";
    string to = " "+p.second+" ";
    size_t pos=0;
    while((pos=q.find(from,pos))!=string::npos){ q.replace(pos,from.length(),to); }
  }
  return q;
}

int main(int argc, char* argv[]){
    if(argc < 3){
      cout << "Use: ./ranker \"prakash kya hai\" robber.db" << endl;
      return 0;
    }
    string query = cleanQuery(argv[1]);
    string dbPath = argv[2];

    vector<string> words;
    string cur = "";
    for(char c: query){
      if(isalnum(c)) cur += c;
      else if(!cur.empty()){ if(cur.size()>2) words.push_back(cur); cur=""; }
    }
    if(!cur.empty() && cur.size()>2) words.push_back(cur);
    if(words.empty()){ cout << "Kuch likho!" << endl; return 0; }

    sqlite3* db;
    if(sqlite3_open(dbPath.c_str(), &db)){
      cout << "DB nahi khula!" << endl; return 0;
    }

    int totalPages = 1;
    sqlite3_stmt* stmt;
    sqlite3_prepare_v2(db, "SELECT COUNT(*) FROM pages", -1, &stmt, 0);
    if(sqlite3_step(stmt)==SQLITE_ROW) totalPages = sqlite3_column_int(stmt,0);
    sqlite3_finalize(stmt);

    map<int, double> scores;
    map<int, int> matched;
    map<int, double> vecBonus;

    for(string w: words){
      sqlite3_prepare_v2(db, "SELECT COUNT(DISTINCT page_id) FROM index_table WHERE word=?", -1, &stmt, 0);
      sqlite3_bind_text(stmt, 1, w.c_str(), -1, SQLITE_TRANSIENT);
      int df = 1;
      if(sqlite3_step(stmt)==SQLITE_ROW) df = max(1, sqlite3_column_int(stmt,0));
      sqlite3_finalize(stmt);
      double idf = log((double)totalPages / df) + 1;

      sqlite3_prepare_v2(db, "SELECT page_id, count, in_title, tf_score FROM index_table WHERE word=?", -1, &stmt, 0);
      sqlite3_bind_text(stmt, 1, w.c_str(), -1, SQLITE_TRANSIENT);
      while(sqlite3_step(stmt)==SQLITE_ROW){
        int pid = sqlite3_column_int(stmt,0);
        int cnt = sqlite3_column_int(stmt,1);
        int inTitle = sqlite3_column_int(stmt,2);
        double tf = sqlite3_column_double(stmt,3);
        // GOOGLE JESA - Title me ho to 150, nahi to 0
        double total = tf * idf * 100 + (inTitle ? 150 : 0) + min(cnt*2, 20);
        // Title me 2 baar aaya to aur bonus
        if(inTitle) total += 50;
        scores[pid] += total;
        matched[pid]++;
      }
      sqlite3_finalize(stmt);
    }

    vector<pair<double,int>> sorted;
    for(auto &p: scores){
      int pid = p.first;
      double s = p.second;
      if(matched[pid]==(int)words.size()) s += 500; // Full Match - Google jesa
      else if(matched[pid]>= (int)words.size()-1) s += 100;

      // Page ka detail nikalo - Fresh + Domain ke liye
      sqlite3_prepare_v2(db, "SELECT title, url, created_at FROM pages WHERE id=?", -1, &stmt, 0);
      sqlite3_bind_int(stmt, 1, pid);
      string title="", url="", created="";
      if(sqlite3_step(stmt)==SQLITE_ROW){
        if(sqlite3_column_text(stmt,0)) title = (char*)sqlite3_column_text(stmt,0);
        if(sqlite3_column_text(stmt,1)) url = (char*)sqlite3_column_text(stmt,1);
        if(sqlite3_column_text(stmt,2)) created = (char*)sqlite3_column_text(stmt,2);
      }
      sqlite3_finalize(stmt);

      string urlLow = toLower(url);
      // Domain Authority - Google jesa
      if(urlLow.find("wikipedia.org")!=string::npos) s += 80;
      else if(urlLow.find("【entity-bbc¦canonical_name=BBC】.com")!=string::npos) s += 80;
      else if(urlLow.find("【entity-nasa¦canonical_name=NASA】.gov")!=string::npos) s += 80;
      else if(urlLow.find("ndtv.com")!=string::npos) s += 60;
      else if(urlLow.find("indiatimes.com")!=string::npos) s += 60;

      // Fresh Boost - Aaj ka upar
      if(created.size()>=10){
        string d = created.substr(0,10);
        // Simple: 2026-12-03 jesa - aaj ke paas ho to bonus
        // Yaha hum date compare nahi kar rahe, bas naya ID upar
        // Kyuki ID bada = naya page
        s += min(pid/100.0, 50.0);
      }
      // Exact query title me ho to 1000 bonus
      string qLow = toLower(query);
      string tLow = toLower(title);
      if(tLow.find(qLow)!=string::npos) s += 1000;

      sorted.push_back({s, pid});
    }
    sort(sorted.rbegin(), sorted.rend());

    cout << "C++ Ranker Result - GOOGLE WALA:" << endl;
    cout << "Query: " << query << " | Total Found: " << sorted.size() << endl;
    cout << "----------------------------------------" << endl;
    for(int i=0;i<min(10,(int)sorted.size());i++){
      cout << (i+1) << ". ID " << sorted[i].second << " | Score: " << fixed << setprecision(2) << sorted[i].first << endl;
      sqlite3_prepare_v2(db, "SELECT title, url FROM pages WHERE id=?", -1, &stmt, 0);
      sqlite3_bind_int(stmt, 1, sorted[i].second);
      if(sqlite3_step(stmt)==SQLITE_ROW){
        cout << "   Title: " << (sqlite3_column_text(stmt,0)?(char*)sqlite3_column_text(stmt,0):"") << endl;
        cout << "   URL: " << (sqlite3_column_text(stmt,1)?(char*)sqlite3_column_text(stmt,1):"") << endl;
      }
      sqlite3_finalize(stmt);
    }
    sqlite3_close(db);
    return 0;
}
