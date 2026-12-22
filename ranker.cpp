// ranker.cpp - C++ - ROBBER Ranker + PageRank - By Abhishek Pal - Elexara Labs
// Compile: clang++ -O2 ranker.cpp -o ranker -lsqlite3
// Run: ./ranker "prakash kya hai" robber.db
// Python ke liye: ./ranker "cricket" robber.db json
// PageRank: ./ranker pagerank robber.db
#include <iostream>
#include <string>
#include <vector>
#include <map>
#include <set>
#include <algorithm>
#include <sstream>
#include <cmath>
#include <cctype>
#include <ctime>
#include <iomanip>
#include <utility>
#include <sqlite3.h>
using namespace std;
string toLower(string s){ for(char &c: s) c=tolower((unsigned char)c); return s; }
string cleanQuery(string q){
  q=toLower(q);
  for(char &c: q) if(!isalnum((unsigned char)c) && (unsigned char)c<128) c=' ';
  map<string,string> mp={{"kaise","how"},{"kab","when"},{"kahan","where"},{"kaun","who"},{"kyu","why"},{"kyun","why"},{"prakash","light"},{"roshni","light"},{"bijli","electricity"},{"paani","water"},{"suraj","sun"},{"chand","moon"},{"ped","plant"},{"prithvi","earth"},{"sona","gold"},{"khabar","news"},{"malik","owner"},{"abhishek","owner"},{"kya",""},{"batao",""},{"matlab",""},{"hai",""},{"ka",""},{"ki",""},{"ke",""},{"ko",""},{"se",""},{"par",""},{"aur","and"},{"mujhe",""},{"bhai",""},{"please",""}};
  stringstream ss(q); string w, out="";
  set<string> stop={"what","is","the","a","an","tell","me","about","please","explain"};
  while(ss>>w){
    auto it=mp.find(w);
    if(it!=mp.end()) w=it->second;
    if(w.empty()||stop.count(w)) continue;
    out+=w+" ";
  }
  return out;
}
int daysOld(string created){
  if(created.size()<10) return 9999;
  try{
    int y=stoi(created.substr(0,4)), mo=stoi(created.substr(5,2)), d=stoi(created.substr(8,2));
    time_t now=time(0); tm *t=localtime(&now);
    int y2=t->tm_year+1900, mo2=t->tm_mon+1, d2=t->tm_mday;
    return (y2-y)*365 + (mo2-mo)*30 + (d2-d);
  }catch(...){ return 9999; }
}
int pagerankMode(sqlite3*db){
  map<string,int>id; vector<int>ids; sqlite3_stmt*st;
  sqlite3_prepare_v2(db,"SELECT id,url FROM pages",-1,&st,0);
  while(sqlite3_step(st)==SQLITE_ROW){
    int i=sqlite3_column_int(st,0);
    if(sqlite3_column_text(st,1)){ id[(char*)sqlite3_column_text(st,1)]=i; ids.push_back(i); }
  }
  sqlite3_finalize(st);
  map<int,vector<int>>out;
  sqlite3_prepare_v2(db,"SELECT from_url,to_url FROM links",-1,&st,0);
  while(sqlite3_step(st)==SQLITE_ROW){
    if(!sqlite3_column_text(st,0)||!sqlite3_column_text(st,1)) continue;
    auto x=id.find((char*)sqlite3_column_text(st,0));
    auto y=id.find((char*)sqlite3_column_text(st,1));
    if(x!=id.end()&&y!=id.end()&&x->second!=y->second) out[x->second].push_back(y->second);
  }
  sqlite3_finalize(st);
  int n=ids.size(); if(!n){ cout<<"0 page\n"; return 0; }
  map<int,double>pr,nx;
  for(int i:ids) pr[i]=1.0/n;
  for(int it=0;it<20;it++){
    double dang=0; for(int i:ids) if(out[i].empty()) dang+=pr[i];
    for(int i:ids) nx[i]=0.15/n+0.85*dang/n;
    for(auto &p:out) for(int to:p.second) nx[to]+=0.85*pr[p.first]/p.second.size();
    pr=nx;
  }
  sqlite3_exec(db,"BEGIN",0,0,0);
  sqlite3_prepare_v2(db,"UPDATE pages SET pagerank=? WHERE id=?",-1,&st,0);
  for(int i:ids){
    sqlite3_bind_double(st,1,pr[i]*n);
    sqlite3_bind_int(st,2,i);
    sqlite3_step(st); sqlite3_reset(st);
  }
  sqlite3_finalize(st);
  sqlite3_exec(db,"COMMIT",0,0,0);
  cout<<"PageRank ho gaya, page: "<<n<<"\n";
  return 0;
}
int main(int argc, char* argv[]){
  if(argc<3){ cout<<"Use: ./ranker \"prakash kya hai\" robber.db"<<endl; return 0; }
  string dbPath=argv[2];
  if(string(argv[1])=="pagerank"){
    sqlite3*db2;
    if(sqlite3_open(dbPath.c_str(),&db2)!=SQLITE_OK){ cout<<"DB nahi khula!\n"; return 0; }
    sqlite3_exec(db2,"PRAGMA busy_timeout=30000;",0,0,0);
    int r=pagerankMode(db2); sqlite3_close(db2); return r;
  }
  string query=cleanQuery(argv[1]);
  bool jsonMode = (argc>3 && string(argv[3])=="json");
  vector<string> words; stringstream ss(query); string w;
  while(ss>>w) if(w.size()>2) words.push_back(w);
  sort(words.begin(),words.end());
  words.erase(unique(words.begin(),words.end()),words.end());
  if(words.empty()){ cout<<(jsonMode?"[]":"Kuch likho!")<<endl; return 0; }
  sqlite3* db;
  if(sqlite3_open_v2(dbPath.c_str(),&db,SQLITE_OPEN_READONLY,0)){ cout<<(jsonMode?"[]":"DB nahi khula!")<<endl; return 0; }
  sqlite3_exec(db,"PRAGMA busy_timeout=30000;",0,0,0);
  int totalPages=1; sqlite3_stmt* stmt;
  sqlite3_prepare_v2(db,"SELECT COUNT(*) FROM pages",-1,&stmt,0);
  if(sqlite3_step(stmt)==SQLITE_ROW) totalPages=max(1,sqlite3_column_int(stmt,0));
  sqlite3_finalize(stmt);
  map<int,double> scores; map<int,int> matched;
  sqlite3_stmt *dfStmt, *rowStmt;
  sqlite3_prepare_v2(db,"SELECT COUNT(DISTINCT page_id) FROM index_table WHERE word=?",-1,&dfStmt,0);
  sqlite3_prepare_v2(db,"SELECT page_id, MAX(count), MAX(in_title) FROM index_table WHERE word=? GROUP BY page_id",-1,&rowStmt,0);
  for(string word: words){
    sqlite3_reset(dfStmt); sqlite3_clear_bindings(dfStmt);
    sqlite3_bind_text(dfStmt,1,word.c_str(),-1,SQLITE_TRANSIENT);
    int df=1; if(sqlite3_step(dfStmt)==SQLITE_ROW) df=max(1,sqlite3_column_int(dfStmt,0));
    double idf = log(1 + (totalPages - df + 0.5)/(df + 0.5));
    if(idf<0) idf=0;
    sqlite3_reset(rowStmt); sqlite3_clear_bindings(rowStmt);
    sqlite3_bind_text(rowStmt,1,word.c_str(),-1,SQLITE_TRANSIENT);
    while(sqlite3_step(rowStmt)==SQLITE_ROW){
      int pid=sqlite3_column_int(rowStmt,0);
      int cnt=sqlite3_column_int(rowStmt,1);
      int inTitle=sqlite3_column_int(rowStmt,2);
      double k1=1.5;
      double bm25 = idf * ((cnt*(k1+1))/(cnt+k1));
      double total = bm25*100 + (inTitle?200:0) + min(cnt*2,20);
      scores[pid]+=total; matched[pid]++;
    }
  }
  sqlite3_finalize(dfStmt); sqlite3_finalize(rowStmt);
  vector<pair<double,int>> sorted;
  sqlite3_prepare_v2(db,"SELECT title, url, created_at, pagerank FROM pages WHERE id=?",-1,&stmt,0);
  for(auto &pr: scores){
    int pid=pr.first; double s=pr.second;
    if(matched[pid]==(int)words.size()) s+=500;
    sqlite3_reset(stmt); sqlite3_clear_bindings(stmt); sqlite3_bind_int(stmt,1,pid);
    string title="",url="",created=""; double pagerank=0.15;
    if(sqlite3_step(stmt)==SQLITE_ROW){
      if(sqlite3_column_text(stmt,0)) title=(char*)sqlite3_column_text(stmt,0);
      if(sqlite3_column_text(stmt,1)) url=(char*)sqlite3_column_text(stmt,1);
      if(sqlite3_column_text(stmt,2)) created=(char*)sqlite3_column_text(stmt,2);
      pagerank=sqlite3_column_double(stmt,3);
    }
    string urlLow=toLower(url);
    if(urlLow.find("wikipedia.org")!=string::npos) s+=80;
    else if(urlLow.find("bbc.com")!=string::npos) s+=80;
    else if(urlLow.find("nasa.gov")!=string::npos) s+=80;
    else if(urlLow.find("ndtv.com")!=string::npos) s+=60;
    else if(urlLow.find(".gov.in")!=string::npos) s+=80;
    s += pagerank*500;
    int dOld=daysOld(created);
    if(dOld<=1) s+=300; else if(dOld<=7) s+=100; else if(dOld<=30) s+=30;
    string qtrim=query;
    while(!qtrim.empty() && qtrim.back()==' ') qtrim.pop_back();
    if(!qtrim.empty() && toLower(title).find(qtrim)!=string::npos) s+=1000;
    sorted.push_back({s,pid});
  }
  sqlite3_finalize(stmt);
  sort(sorted.rbegin(), sorted.rend());
  if(jsonMode){
    cout<<"[";
    for(int i=0;i<min(30,(int)sorted.size());i++){
      if(i) cout<<",";
      cout<<"{\"id\":"<<sorted[i].second<<",\"score\":"<<fixed<<setprecision(2)<<sorted[i].first<<"}";
    }
    cout<<"]"<<endl;
    sqlite3_close(db); return 0;
  }
  cout<<"C++ Ranker - Query: "<<query<<" | Total: "<<sorted.size()<<endl;
  cout<<"----------------------------------------"<<endl;
  sqlite3_prepare_v2(db,"SELECT title, url FROM pages WHERE id=?",-1,&stmt,0);
  for(int i=0;i<min(10,(int)sorted.size());i++){
    cout<<(i+1)<<". ID "<<sorted[i].second<<" | Score: "<<fixed<<setprecision(2)<<sorted[i].first<<endl;
    sqlite3_reset(stmt); sqlite3_clear_bindings(stmt); sqlite3_bind_int(stmt,1,sorted[i].second);
    if(sqlite3_step(stmt)==SQLITE_ROW){
      cout<<"   Title: "<<(sqlite3_column_text(stmt,0)?(char*)sqlite3_column_text(stmt,0):"")<<endl;
      cout<<"   URL: "<<(sqlite3_column_text(stmt,1)?(char*)sqlite3_column_text(stmt,1):"")<<endl;
    }
  }
  sqlite3_finalize(stmt); sqlite3_close(db); return 0;
}