// ranker.cpp - C++ - ROBBER Ranker BM25 + TF-IDF + PageRank
// By Abhishek Pal - Elexara Labs
// Compile: clang++ -O2 ranker.cpp -lsqlite3 -o ranker
// Run: ./ranker pagerank robber.db
//      ./ranker "cricket" robber.db
//      ./ranker "cricket" robber.db json
#include <sqlite3.h>
#include <iostream>
#include <string>
#include <vector>
#include <map>
#include <set>
#include <algorithm>
#include <cmath>
#include <cctype>
#include <iomanip>
using namespace std;

sqlite3* db;
string esc(string s){ string o; for(char ch:s){ if(ch=='\'') o+="''"; else o+=ch; } return o; }
string low(string s){ for(char &c:s) c=tolower((unsigned char)c); return s; }

vector<string> cols(string table){
    vector<string> v; sqlite3_stmt* st;
    string q="PRAGMA table_info("+table+")";
    if(sqlite3_prepare_v2(db,q.c_str(),-1,&st,nullptr)==SQLITE_OK)
        while(sqlite3_step(st)==SQLITE_ROW) v.push_back((const char*)sqlite3_column_text(st,1));
    sqlite3_finalize(st); return v;
}
bool hasCol(string t,string c){ for(auto &x:cols(t)) if(x==c) return true; return false; }
void execSQL(string q){ char* e=nullptr; sqlite3_exec(db,q.c_str(),nullptr,nullptr,&e); if(e) sqlite3_free(e); }

map<string,vector<string>> SYN = {
 {"suraj",{"sun"}},{"chand",{"moon"}},{"paani",{"water"}},
 {"bijli",{"electricity","power"}},{"roshni",{"light"}},{"prakash",{"light"}},
 {"ped",{"plant","tree"}},{"prithvi",{"earth"}},{"sona",{"gold"}},
 {"khabar",{"news"}},{"malik",{"owner","founder"}},
 {"abhishek",{"owner","founder"}},{"sun",{"suraj"}},{"moon",{"chand"}}
};
set<string> STOP = {"the","is","are","and","or","a","an","in","on","at","to","of","for","with","by","from","as","it","this","that","be","has","have","will","can","what","when","where","who","why","how","tell","me","about","please","explain","ka","ki","ke","me","mai","ko","se","par","aur","hai","hain","tha","thi","kya","batao","mujhe","bhai","kaise","kab","kahan","kaun","kyu","kyun"};

vector<string> tokenize(string s){
    vector<string> out; string cur;
    for(unsigned char c: low(s)){
        if(isalnum(c) || c>=128) cur+=c;
        else { if(cur.size()>2 && !STOP.count(cur)) out.push_back(cur); cur=""; }
    }
    if(cur.size()>2 && !STOP.count(cur)) out.push_back(cur);
    return out;
}

int doPagerank(){
    if(!hasCol("pages","pagerank")) execSQL("ALTER TABLE pages ADD COLUMN pagerank REAL DEFAULT 0");
    vector<int> ids; map<int,int> idx; map<string,int> urlIdx;
    sqlite3_stmt* st;
    sqlite3_prepare_v2(db,"SELECT id,url FROM pages",-1,&st,nullptr);
    while(sqlite3_step(st)==SQLITE_ROW){
        int id=sqlite3_column_int(st,0);
        auto u=sqlite3_column_text(st,1);
        idx[id]=ids.size(); ids.push_back(id);
        if(u) urlIdx[(const char*)u]=idx[id];
    }
    sqlite3_finalize(st);
    int N=ids.size(); if(!N){ cout<<"Page khali hai\n"; return 0; }
    vector<set<int>> outSet(N);
    if(hasCol("links","from_url") && hasCol("links","to_url")){
        sqlite3_prepare_v2(db,"SELECT DISTINCT from_url,to_url FROM links",-1,&st,nullptr);
        while(sqlite3_step(st)==SQLITE_ROW){
            auto a=sqlite3_column_text(st,0); auto b=sqlite3_column_text(st,1);
            if(!a||!b) continue;
            auto ia=urlIdx.find((const char*)a), ib=urlIdx.find((const char*)b);
            if(ia!=urlIdx.end() && ib!=urlIdx.end() && ia->second!=ib->second)
                outSet[ia->second].insert(ib->second);
        }
        sqlite3_finalize(st);
    }
    vector<vector<int>> out(N);
    long long linkTotal=0;
    for(int i=0;i<N;i++){ out[i].assign(outSet[i].begin(),outSet[i].end()); linkTotal+=out[i].size(); }
    vector<double> pr(N,1.0/N), np(N);
    double d=0.85;
    for(int it=0;it<50;it++){
        fill(np.begin(),np.end(),(1-d)/N);
        double dangling=0;
        for(int i=0;i<N;i++) if(out[i].empty()) dangling+=pr[i];
        for(int i=0;i<N;i++) np[i]+=d*dangling/N;
        for(int i=0;i<N;i++) if(!out[i].empty()){
            double share=d*pr[i]/out[i].size();
            for(int j:out[i]) np[j]+=share;
        }
        pr=np;
    }
    execSQL("BEGIN");
    sqlite3_prepare_v2(db,"UPDATE pages SET pagerank=? WHERE id=?",-1,&st,nullptr);
    for(int i=0;i<N;i++){
        sqlite3_bind_double(st,1,pr[i]*N);
        sqlite3_bind_int(st,2,ids[i]);
        sqlite3_step(st); sqlite3_reset(st);
    }
    sqlite3_finalize(st); execSQL("COMMIT");
    cout<<"PageRank ho gaya, page: "<<N<<" | link: "<<linkTotal<<"\n";
    return 0;
}

struct Res{int id; double score;};
int doSearch(string query,bool json=false){
    if(!hasCol("pages","pagerank")) doPagerank();
    if(!hasCol("pages","word_count")) execSQL("ALTER TABLE pages ADD COLUMN word_count INTEGER DEFAULT 0");
    vector<string> words = tokenize(query);
    map<string,double> qwords;
    for(auto &w:words){
        qwords[w]=1.0;
        if(SYN.count(w)) for(auto &s:SYN[w]) if(!qwords.count(s)) qwords[s]=0.6;
    }
    if(qwords.empty()){ cout<<(json?"[]\n":"Kuch khojne ko nahi mila\n"); return 0; }
    if(!json){
        cout<<"C++ Ranker - Query: "<<query<<"  | Khoj raha hu:";
        for(auto &kv:qwords) cout<<" "<<kv.first;
        cout<<"\n";
    }
    long long N=0; double avgdl=500;
    sqlite3_stmt* st;
    sqlite3_prepare_v2(db,"SELECT COUNT(*), AVG(NULLIF(word_count,0)) FROM pages",-1,&st,nullptr);
    if(sqlite3_step(st)==SQLITE_ROW){ N=sqlite3_column_int64(st,0); if(sqlite3_column_type(st,1)!=SQLITE_NULL) avgdl=sqlite3_column_double(st,1); }
    sqlite3_finalize(st);
    if(avgdl<10) avgdl=500;

    map<int,double> score; map<int,int> matched;
    double k1=1.2, b=0.75;
    for(auto &kv:qwords){
        string w=kv.first; double qw=kv.second;
        long long df=0;
        string q1="SELECT COUNT(DISTINCT page_id) FROM index_table WHERE word='"+esc(w)+"'";
        sqlite3_prepare_v2(db,q1.c_str(),-1,&st,nullptr);
        if(sqlite3_step(st)==SQLITE_ROW) df=sqlite3_column_int64(st,0);
        sqlite3_finalize(st);
        if(!df) continue;
        double idf=log(1.0 + (N-df+0.5)/(df+0.5));
        if(idf<0.01) idf=0.01;
        string q="SELECT i.page_id,MAX(i.count),MAX(i.in_title),COALESCE(NULLIF(p.word_count,0),500),COALESCE(p.pagerank,1) "
                 "FROM index_table i JOIN pages p ON p.id=i.page_id WHERE i.word='"+esc(w)+"' GROUP BY i.page_id";
        sqlite3_prepare_v2(db,q.c_str(),-1,&st,nullptr);
        while(sqlite3_step(st)==SQLITE_ROW){
            int id=sqlite3_column_int(st,0);
            double tf=sqlite3_column_double(st,1);
            int inTitle=sqlite3_column_int(st,2);
            double dl=sqlite3_column_double(st,3);
            double pr=sqlite3_column_double(st,4);
            double bm25 = idf * (tf*(k1+1)) / (tf + k1*(1-b + b*dl/avgdl));
            double s = bm25 * qw;
            if(inTitle) s *= 2.5;
            s *= (1.0 + 0.3*log1p(max(0.0,pr)));
            score[id]+=s;
            if(qw==1.0) matched[id]++;
        }
        sqlite3_finalize(st);
    }
    vector<Res> res;
    for(auto &kv:score){
        double s=kv.second;
        if((int)words.size()>1 && matched[kv.first]==(int)words.size()) s*=1.5;
        res.push_back({kv.first,s});
    }
    sort(res.begin(),res.end(),[](const Res& a,const Res& b){return a.score>b.score;});
    if(json){
        cout<<"[";
        for(int i=0;i<min((int)res.size(),30);i++){
            if(i) cout<<",";
            cout<<"{\"id\":"<<res[i].id<<",\"score\":"<<fixed<<setprecision(2)<<res[i].score<<"}";
        }
        cout<<"]\n"; return 0;
    }
    cout<<"Total: "<<res.size()<<"\n----------------------------------------\n";
    int lim=min((int)res.size(),10);
    for(int i=0;i<lim;i++){
        string q="SELECT title,url FROM pages WHERE id="+to_string(res[i].id);
        sqlite3_prepare_v2(db,q.c_str(),-1,&st,nullptr);
        string title,url;
        if(sqlite3_step(st)==SQLITE_ROW){
            auto t=sqlite3_column_text(st,0); auto u=sqlite3_column_text(st,1);
            title=t?(const char*)t:""; url=u?(const char*)u:"";
        }
        sqlite3_finalize(st);
        cout<<fixed<<setprecision(2)<<i+1<<". ID "<<res[i].id<<" | Score: "<<res[i].score<<"\n";
        cout<<"   Title: "<<title<<"\n   URL: "<<url<<"\n";
    }
    return 0;
}

int main(int argc,char**argv){
    if(argc<2){ cout<<"Use: ./ranker \"cricket\" robber.db\n"; return 1; }
    string dbpath = argc>2?argv[2]:"robber.db";
    if(sqlite3_open(dbpath.c_str(),&db)){ cout<<"Godam nahi khula\n"; return 1; }
    execSQL("PRAGMA journal_mode=WAL; PRAGMA busy_timeout=60000;");
    string arg=argv[1];
    bool json = argc>3 && string(argv[3])=="json";
    int r = (arg=="pagerank") ? doPagerank() : doSearch(arg,json);
    sqlite3_close(db); return r;
}