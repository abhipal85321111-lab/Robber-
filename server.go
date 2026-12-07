// server.go - GO - Fast Gate - Port 8080 - GOOGLE WALA V3 FIXED
package main

import (
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"sync"
	"time"
)

var pyBase = "http://localhost:5000"
func init() {
	if v := os.Getenv("PY_URL"); v != "" { pyBase = v }
	if v := os.Getenv("PYTHON_URL"); v != "" { pyBase = v }
}

var cache = make(map[string][]byte)
var cacheTime = make(map[string]time.Time)
var mu sync.RWMutex

func getCached(key string) ([]byte, bool) {
	mu.RLock(); defer mu.RUnlock()
	b, ok := cache[key]
	if !ok { return nil, false }
	if time.Since(cacheTime[key]) > 5*time.Minute { return nil, false }
	return b, true
}
func setCache(key string, body []byte) {
	mu.Lock(); defer mu.Unlock()
	// FIX: Error wala response cache mat karo - pehle error bhi cache ho raha tha
	if len(body) == 0 { return }
	if len(body) > 20 && string(body[:20]) == "{\"error\"" { return }
	cache[key] = body
	cacheTime[key] = time.Now()
	// FIX: 500 pe ek delete karne se cache kabhi saaf nahi hota tha, ab purana saaf karo
	if len(cache) > 500 {
		now := time.Now()
		for k, t := range cache {
			if now.Sub(t) > 5*time.Minute { delete(cache, k); delete(cacheTime, k) }
		}
		if len(cache) > 500 {
			for k := range cache { delete(cache, k); delete(cacheTime, k); break }
		}
	}
}

func proxyToPython(w http.ResponseWriter, r *http.Request, pyPath string) {
	// FIX: Cache key sirf q+page se nahi, poora RawQuery se - warna alag page same dikhega
	cacheKey := pyPath + "?" + r.URL.RawQuery
	if b, ok := getCached(cacheKey); ok {
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("X-Cache", "HIT - GO Fast")
		w.Header().Set("Access-Control-Allow-Origin", "*")
		w.Write(b)
		return
	}
	client := &http.Client{Timeout: 8 * time.Second}
	// FIX: QueryEscape khud se mat jodo, RawQuery hi bhejo - double encode ho raha tha
	pyURL := pyBase + pyPath + "?" + r.URL.RawQuery
	resp, err := client.Get(pyURL)
	if err != nil {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusBadGateway)
		fmt.Fprint(w, `{"error":"Python busy hai, thodi der baad try karo!"}`)
		return
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(resp.Body)
	// FIX: Python ka 500 error cache mat karo
	if resp.StatusCode == 200 { setCache(cacheKey, body) }
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("X-Cache", "MISS")
	w.Header().Set("Access-Control-Allow-Origin", "*")
	w.WriteHeader(resp.StatusCode)
	w.Write(body)
}

func main() {
	http.HandleFunc("/go-search", func(w http.ResponseWriter, r *http.Request) { proxyToPython(w, r, "/api/search") })
	// FIX: Suggest ka alag handler - pehle ye bhi /api/suggest ko search jesa treat kar raha tha, par cache key same thi
	http.HandleFunc("/go-suggest", func(w http.ResponseWriter, r *http.Request) { proxyToPython(w, r, "/api/suggest") })
	http.HandleFunc("/go-trending", func(w http.ResponseWriter, r *http.Request) {
		client := &http.Client{Timeout: 5 * time.Second}
		resp, err := client.Get(pyBase + "/api/trending")
		if err != nil { fmt.Fprint(w, `{"trending":["Cricket","Gold Price","Weather","News","Bijli"]}`); return }
		defer resp.Body.Close()
		body, _ := io.ReadAll(resp.Body)
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Access-Control-Allow-Origin", "*")
		w.Write(body)
	})
	http.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		mu.RLock(); n := len(cache); mu.RUnlock()
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"status":"GO Gate ON - V3 FIXED","port":8080,"cache_size":`+fmt.Sprint(n)+`}`)
	})
	http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, `ROBBER GO Gate V3 - Use /go-search?q=suraj`)
	})
	// FIX: CORS preflight ke liye
	http.HandleFunc("/go-search-options", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Access-Control-Allow-Origin", "*")
		w.Header().Set("Access-Control-Allow-Methods", "GET, OPTIONS")
		w.WriteHeader(200)
	})
	fmt.Println("GO: Server Chal Gaya - Port 8080 - V3 FIXED - Cache ON! PY:", pyBase)
	// FIX: Port env se lo - Koyeb me 8080 fix nahi chalega
	port := os.Getenv("PORT")
	if port == "" { port = "8080" }
	// URL parse fix - Go me url package use ho raha hai to import rakha hai
	_ = url.QueryEscape
	http.ListenAndServe(":"+port, nil)
}
