// Indexer.java - JAVA - ROBBER Indexer - By Abhishek Pal - Elexara Labs
// Compile: javac -cp sqlite-jdbc.jar Indexer.java
// Run: java -cp .:sqlite-jdbc.jar Indexer robber.db
import java.sql.*;
import java.util.*;
import java.util.regex.*;

public class Indexer {
    static void addColumn(Connection c, String sql) {
        try (Statement st = c.createStatement()) { st.execute(sql); }
        catch (SQLException ignored) {}
    }
    public static void main(String[] args) throws Exception {
        String dbPath = args.length > 0 ? args[0] : "robber.db";
        Class.forName("org.sqlite.JDBC");
        Connection c = DriverManager.getConnection("jdbc:sqlite:" + dbPath);
        try (Statement pr = c.createStatement()) {
            pr.execute("PRAGMA journal_mode=WAL;");
            pr.execute("PRAGMA synchronous=NORMAL;");
            pr.execute("PRAGMA busy_timeout=60000;");
        }
        c.setAutoCommit(false);
        addColumn(c, "ALTER TABLE index_table ADD COLUMN source TEXT DEFAULT 'python'");
        addColumn(c, "ALTER TABLE index_table ADD COLUMN tf_score REAL DEFAULT 0");
        addColumn(c, "ALTER TABLE pages ADD COLUMN word_count INTEGER DEFAULT 0");
        addColumn(c, "ALTER TABLE pages ADD COLUMN rank_score REAL DEFAULT 0");
        addColumn(c, "ALTER TABLE pages ADD COLUMN indexed_at TEXT DEFAULT ''");
        c.commit();
        System.out.println("JAVA Indexer chalu, ghumta rahega...");

        String sql = "SELECT id, title, text, created_at FROM pages p WHERE "
            + "COALESCE(p.indexed_at,'')='' OR p.indexed_at < COALESCE(p.created_at,'') "
            + "ORDER BY p.id ASC LIMIT 500";
        Set<String> stop = new HashSet<>(Arrays.asList(
            "the","is","are","was","were","and","or","a","an","in","on","at","to","of","for","with","by","from","as","it","its","this","that","these","those","be","been","has","have","had","will","would","can","could","should","what","when","where","who","why","how","tell","me","about","please","explain",
            "ka","ki","ke","me","mai","ko","se","par","aur","hai","hain","tha","thi","kya","batao","mujhe","bhai","kaisa","kaise","kab","kahan","kaun","kyu","kyun"
        ));
        Map<String,List<String>> synonym = new HashMap<>();
        synonym.put("suraj", Arrays.asList("sun")); synonym.put("chand", Arrays.asList("moon"));
        synonym.put("paani", Arrays.asList("water")); synonym.put("bijli", Arrays.asList("electricity","power"));
        synonym.put("roshni", Arrays.asList("light")); synonym.put("prakash", Arrays.asList("light"));
        synonym.put("ped", Arrays.asList("plant","tree")); synonym.put("prithvi", Arrays.asList("earth"));
        synonym.put("sona", Arrays.asList("gold")); synonym.put("khabar", Arrays.asList("news"));
        synonym.put("malik", Arrays.asList("owner","founder")); synonym.put("abhishek", Arrays.asList("owner","founder"));
        Pattern p = Pattern.compile("[\\p{L}0-9]+");

        while (true) {
            List<Integer> ids = new ArrayList<>(); List<String> titles = new ArrayList<>();
            List<String> texts = new ArrayList<>(); List<String> created = new ArrayList<>();
            try (Statement st = c.createStatement(); ResultSet rs = st.executeQuery(sql)) {
                while (rs.next()) {
                    ids.add(rs.getInt(1));
                    titles.add(rs.getString(2) == null ? "" : rs.getString(2));
                    texts.add(rs.getString(3) == null ? "" : rs.getString(3));
                    created.add(rs.getString(4) == null ? "" : rs.getString(4));
                }
            } catch (SQLException e) {
                System.out.println("JAVA Godam Error: " + e.getMessage());
                c.rollback(); Thread.sleep(5000); continue;
            }
            if (ids.isEmpty()) {
                System.out.println("JAVA: Koi naya page nahi, 5 second ruka...");
                c.commit(); Thread.sleep(5000); continue;
            }
            PreparedStatement ps = c.prepareStatement("INSERT INTO index_table (word, page_id, count, in_title, tf_score, source) VALUES (?,?,?,?,?,'java')");
            PreparedStatement del = c.prepareStatement("DELETE FROM index_table WHERE page_id=?");
            PreparedStatement upd = c.prepareStatement("UPDATE pages SET word_count=?, rank_score=?, indexed_at=? WHERE id=?");
            int totalDone = 0; long start = System.currentTimeMillis();
            for (int idx = 0; idx < ids.size(); idx++) {
                int id = ids.get(idx); String title = titles.get(idx); String text = texts.get(idx);
                String all = (title + " " + text).toLowerCase();
                Set<String> titleWords = new HashSet<>(); Matcher tm = p.matcher(title.toLowerCase());
                while (tm.find()) { String tw = tm.group(); if (tw.length() > 2 && !stop.contains(tw)) titleWords.add(tw); }
                Map<String,Integer> counts = new HashMap<>();
                Map<String,Integer> firstPos = new HashMap<>(); int pos = 0, realCount = 0;
                Matcher m = p.matcher(all);
                while (m.find()) {
                    String w = m.group(); pos++;
                    if (w.length() <= 2 || stop.contains(w) || w.length() > 40) continue;
                    realCount++;
                    if (!firstPos.containsKey(w)) firstPos.put(w, pos);
                    if (synonym.containsKey(w)) for (String syn : synonym.get(w)) {
                        counts.put(syn, counts.getOrDefault(syn, 0) + 1);
                        if (!firstPos.containsKey(syn)) firstPos.put(syn, pos);
                    }
                    counts.put(w, counts.getOrDefault(w, 0) + 1);
                }
                if (counts.isEmpty()) counts.put("__khali__", 1);
                del.setInt(1, id); del.executeUpdate();
                double totalScore = 0;
                for (Map.Entry<String,Integer> e : counts.entrySet()) {
                    String word = e.getKey(); int cnt = e.getValue();
                    int inTitle = titleWords.contains(word) ? 1 : 0;
                    double tf = (double) cnt / Math.max(1, realCount);
                    if (inTitle == 1) tf *= 2.0;
                    int fPos = firstPos.getOrDefault(word, 1000);
                    if (fPos < 20) tf *= 1.5; else if (fPos < 100) tf *= 1.2;
                    ps.setString(1, word); ps.setInt(2, id); ps.setInt(3, cnt);
                    ps.setInt(4, inTitle); ps.setDouble(5, tf); ps.addBatch(); totalScore += tf;
                }
                ps.executeBatch(); ps.clearBatch();
                upd.setInt(1, realCount); upd.setDouble(2, totalScore);
                upd.setString(3, created.get(idx)); upd.setInt(4, id); upd.executeUpdate();
                totalDone++;
                if (totalDone % 20 == 0) { c.commit(); System.out.println("JAVA: Index ho gaya " + totalDone + " page"); }
            }
            c.commit(); ps.close(); del.close(); upd.close();
            long secs = (System.currentTimeMillis() - start) / 1000;
            System.out.println("JAVA: " + totalDone + " page index, " + secs + " second. Fir ghum raha hu...");
        }
    }
}