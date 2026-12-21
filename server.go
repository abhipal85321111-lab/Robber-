// server.go - GO - Fast Gate - ROBBER - By Abhishek Pal - Elexara Labs
// Run: PY_URL=http://localhost:5000 PORT=8080 go run server.go
package main

import (
	"fmt"
	"io"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"
)

var pyBase = "http://localhost:5000"
var client = &http.Client{Timeout: 15 * time.Second}

func init() {
	if v := os.Getenv("PY_URL"); v != "" {
		pyBase = strings.TrimRight(v, "/")
	}
	if v := os.Getenv("PYTHON_URL"); v != "" {
		pyBase = strings.TrimRight(v, "/")
	}
}

var cache = make(map[string][]byte)
var cacheTime = make(map[string]time.Time)
var mu sync.RWMutex

func getCached(key string) ([]byte, bool) {
	mu.RLock()
	defer mu.RUnlock()
	b, ok := cache[key]
	if !ok {
		return nil, false
	}
	if time.Since(cacheTime[key]) > 5*time.Minute {
		return nil, false
	}
	return b, true
}

func setCache(key string, body []byte) {
	mu.Lock()
	defer mu.Unlock()
	if len(body) == 0 {
		return
	}
	if len(body) > 20 && string(body[:20]) == "{\"error\"" {
		return
	}
	if len(cache) > 500 {
		now := time.Now()
		for k, t := range cacheTime {
			if now.Sub(t) > 5*time.Minute {
				delete(cache, k)
				delete(cacheTime, k)
			}
		}
		if len(cache) > 500 {
			cache = make(map[string][]byte)
			cacheTime = make(map[string]time.Time)
		}
	}
	cache[key] = body
	cacheTime[key] = time.Now()
}

func cacheWala(path string) bool {
	return path == "/api/search" || path == "/api/suggest" || path == "/api/trending" || path == "/api/discover" || path == "/api/news"
}

func proxy(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Access-Control-Allow-Origin", "*")
	w.Header().Set("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
	w.Header().Set("Access-Control-Allow-Headers", "Content-Type")
	if r.Method == "OPTIONS" {
		w.WriteHeader(200)
		return
	}
	if r.URL.Path == "/go-health" {
		mu.RLock()
		n := len(cache)
		mu.RUnlock()
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"status":"GO Gate ON","cache_size":`+fmt.Sprint(n)+`}`)
		return
	}
	path := r.URL.Path
	if strings.HasPrefix(path, "/go-") {
		path = "/api/" + strings.TrimPrefix(path, "/go-")
	}
	useCache := cacheWala(path) && r.Method == "GET"
	cacheKey := path + "?" + r.URL.RawQuery
	if useCache {
		if b, ok := getCached(cacheKey); ok {
			w.Header().Set("Content-Type", "application/json")
			w.Header().Set("X-Cache", "HIT - GO Fast")
			w.Write(b)
			return
		}
	}
	pyURL := pyBase + path
	if r.URL.RawQuery != "" {
		pyURL += "?" + r.URL.RawQuery
	}
	req, err := http.NewRequest(r.Method, pyURL, r.Body)
	if err != nil {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusBadGateway)
		fmt.Fprint(w, `{"error":"Python busy hai, thodi der baad try karo!"}`)
		return
	}
	if ct := r.Header.Get("Content-Type"); ct != "" {
		req.Header.Set("Content-Type", ct)
	}
	resp, err := client.Do(req)
	if err != nil {
		if path == "/api/trending" {
			w.Header().Set("Content-Type", "application/json")
			fmt.Fprint(w, `{"trending":["Cricket","Gold Price","Weather","News","Bijli"]}`)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusBadGateway)
		fmt.Fprint(w, `{"error":"Python busy hai, thodi der baad try karo!"}`)
		return
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(resp.Body)
	if useCache && resp.StatusCode == 200 {
		setCache(cacheKey, body)
	}
	if ct := resp.Header.Get("Content-Type"); ct != "" {
		w.Header().Set("Content-Type", ct)
	}
	w.Header().Set("X-Cache", "MISS")
	w.WriteHeader(resp.StatusCode)
	w.Write(body)
}

func main() {
	http.HandleFunc("/", proxy)
	port := os.Getenv("PORT")
	if port == "" {
		port = "8080"
	}
	fmt.Println("GO: Server Chal Gaya - Port", port, "- Cache ON! PY:", pyBase)
	err := http.ListenAndServe(":"+port, nil)
	if err != nil {
		fmt.Println("GO Error:", err)
	}
}