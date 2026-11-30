// ranker.cpp - C++ - ROBBER Asli Ranker
// Compile: g++ ranker.cpp -o ranker -lsqlite3
#include <bits/stdc++.h>
#include <sqlite3.h>
using namespace std;

string toLower(string s){
  for(char &c: s) c = tolower(c);
  return s;
}

int main(int argc, char* argv[]){
    if(argc < 3){
      cout << "Use: ./ranker \"prakash kya hai\" robber.db" << endl;
      return 0;
    }
    string query = toLower(argv[1]);
    string dbPath = argv[2];

    // Query ko word me todo
    vector<string> words;
    string cur = "";
    for(char c: query){
      if(isalnum(c)) cur += c;
      else if(!cur.empty()){ if(cur.size()>2) words.push_back(cur); cur=""; }
    }
    if(!cur.empty() && cur.size()>2) words.push_back(cur);

    sqlite3* db;
    if(sqlite3_open(dbPath.c_str(), &db)){
      cout << "DB nahi khula!" << endl; return 0;
    }

    // Total pages
    int totalPages = 1;
    sqlite3_stmt* stmt;
    sqlite3_prepare_v2(db, "SELECT COUNT(*) FROM pages", -1, &stmt, 0);
    if(sqlite3_step(stmt)==SQLITE_ROW) totalPages = sqlite3_column_int(stmt,0);
    sqlite3_finalize(stmt);

    map<int, double> scores;
    map<int, int> matched;

    for(string w: words){
      // DF nikalo
      sqlite3_prepare_v2(db, "SELECT COUNT(DISTINCT page_id) FROM index_table WHERE word=?", -1, &stmt, 0);
      sqlite3_bind_text(stmt, 1, w.c_str(), -1, SQLITE_TRANSIENT);
      int df = 1;
      if(sqlite3_step(stmt)==SQLITE_ROW) df = max(1, sqlite3_column_int(stmt,0));
      sqlite3_finalize(stmt);
      double idf = log((double)totalPages / df) + 1;

      // Har page ka score
      sqlite3_prepare_v2(db, "SELECT page_id, count, in_title, tf_score FROM index_table WHERE word=?", -1, &stmt, 0);
      sqlite3_bind_text(stmt, 1, w.c_str(), -1, SQLITE_TRANSIENT);
      while(sqlite3_step(stmt)==SQLITE_ROW){
        int pid = sqlite3_column_int(stmt,0);
        int cnt = sqlite3_column_int(stmt,1);
        int inTitle = sqlite3_column_int(stmt,2);
        double tf = sqlite3_column_double(stmt,3);
        double total = tf * idf * 100 + (inTitle ? 50 : 0) + min(cnt*2, 20);
        scores[pid] += total;
        matched[pid]++;
      }
      sqlite3_finalize(stmt);
    }

    vector<pair<double,int>> sorted;
    for(auto &p: scores){
      double s = p.second;
      if(matched[p.first]==(int)words.size()) s += 30; // Full Match Bonus
      sorted.push_back({s, p.first});
    }
    sort(sorted.rbegin(), sorted.rend());

    cout << "C++ Ranker Result:" << endl;
    for(int i=0;i<min(5,(int)sorted.size());i++){
      cout << sorted[i].second << " | Score: " << sorted[i].first << endl;
      // Page ka title bhi dikhao
      sqlite3_prepare_v2(db, "SELECT title FROM pages WHERE id=?", -1, &stmt, 0);
      sqlite3_bind_int(stmt, 1, sorted[i].second);
      if(sqlite3_step(stmt)==SQLITE_ROW){
        cout << "Title: " << sqlite3_column_text(stmt,0) << endl;
      }
      sqlite3_finalize(stmt);
    }
    sqlite3_close(db);
    return 0;
}
