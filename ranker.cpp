// ranker.cpp - C++ - Robber Ranker
// g++ ranker.cpp -o ranker -lsqlite3
#include <bits/stdc++.h>
using namespace std;
int main(int argc, char* argv[]){
    if(argc < 2){ cout << "Usage: ./ranker \"query\"" << endl; return 0; }
    string q = argv[1];
    for(char &c: q) c = tolower(c);
    cout << "C++ Ranker ON - Query: " << q << " - Score = tf*idf*100 + title 50 + full match 30" << endl;
    return 0;
}
