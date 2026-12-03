// server.go - GO - Fast Gate - Port 8080 - GOOGLE WALA V2
package main

import (
	"fmt"
	"io"
	"net/http"
	"net/url"
	"sync"
	"time"
)

var cache = make(map[string][]byte)
var cacheTime = make(map[string]time.Time)
var mu sync.Mutex

func getCached(key string) ([]byte, bool) {
	mu.Lock()
	defer mu.Unlock()
	b, ok := cache[key]
	if !ok {
		return nil, false
	}
	// 5 minute cache - Google jesa fast
	if time.Since(cacheTime[key]) > 5*time.Minute {
		delete(cache, key)
		delete(cacheTime, key)
		return nil, false
	}
	return b, true
}

func setCache(key string, body []byte) {
	mu.Lock()
	defer mu.Unlock()
	cache[key] = body
	cacheTime[key] = time.Now()
	// Cache bada na ho - 500 se zyada to saaf karo
	if len(cache) > 500 {
		for k := range cache {
			delete(cache, k)
			delete(cacheTime, k)
			break
		}
	}
}

func proxyToPython(w http.ResponseWriter, r *http.Request, pyPath string) {
	q := r.URL.Query().Get("q")
	page := r.URL.Query().Get("page")
	if page == "" {
		page = "1"
	}
	cacheKey := pyPath + "?q=" + q + "&page=" + page
	if b, ok := getCached(cacheKey); ok {
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("X-Cache", "HIT - GO Fast")
		w.Write(b)
		fmt.Println("GO CACHE HIT:", q)
		return
	}

	// Timeout wala client - Python atke to GO nahi atkega
	client := &http.Client{Timeout: 8 * time.Second}
	pyURL := "http://localhost:5000" + pyPath + "?q=" + url.QueryEscape(q) + "&page=" + page
	resp, err := client.Get(pyURL)
	if err != nil {
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"error":"Python busy hai, thodi der baad try karo!"}`)
		fmt.Println("GO ERROR: Python busy -", q)
		return
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(resp.Body)
	setCache(cacheKey, body)
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("X-Cache", "MISS")
	w.Header().Set("Access-Control-Allow-Origin", "*")
	w.Write(body)
	fmt.Println("GO: Search diya -", q, "| Page:", page)
}

func searchHandler(w http.ResponseWriter, r *http.Request) {
	proxyToPython(w, r, "/api/search")
}

func suggestHandler(w http.ResponseWriter, r *http.Request) {
	proxyToPython(w, r, "/api/suggest")
}

func trendingHandler(w http.ResponseWriter, r *http.Request) {
	// Trending cache nahi - hamesha fresh
	client := &http.Client{Timeout: 5 * time.Second}
	resp, err := client.Get("http://localhost:5000/api/trending")
	if err != nil {
		fmt.Fprint(w, `{"trending":["Cricket","Gold Price","Weather","News","Bijli"]}`)
		return
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(resp.Body)
	w.Header().Set("Content-Type", "application/json")
	w.Write(body)
}

func healthHandler(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	fmt.Fprint(w, `{"status":"GO Gate ON - GOOGLE JESA","port":8080,"cache_size":`+fmt.Sprint(len(cache))+`}`)
}

func main() {
	http.HandleFunc("/go-search", searchHandler)
	http.HandleFunc("/go-suggest", suggestHandler)
	http.HandleFunc("/go-trending", trendingHandler)
	http.HandleFunc("/health", healthHandler)
	http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, `ROBBER GO Gate - Use /go-search?q=suraj`)
	})
	fmt.Println("GO: Server Chal Gaya - Port 8080 - GOOGLE WALA V2 - Cache ON!")
	http.ListenAndServe(":8080", nil)
}
