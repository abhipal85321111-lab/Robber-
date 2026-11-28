// server.go - GO - Fast Gate - Port 8080
package main
import ("fmt"; "net/http"; "io")
func searchHandler(w http.ResponseWriter, r *http.Request){
    q := r.URL.Query().Get("q")
    resp, err := http.Get("http://localhost:5000/api/search?q=" + q)
    if err != nil { fmt.Fprint(w, `{"error":"Python busy hai"}`); return }
    defer resp.Body.Close()
    body, _ := io.ReadAll(resp.Body)
    w.Header().Set("Content-Type", "application/json")
    w.Write(body)
    fmt.Println("GO: Search diya -", q)
}
func main(){
    http.HandleFunc("/go-search", searchHandler)
    fmt.Println("GO: Server Chal Gaya - Port 8080")
    http.ListenAndServe(":8080", nil)
}
