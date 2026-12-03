// Indexer.java - JAVA - ROBBER Asli Indexer - GOOGLE WALA V2
// Compile: javac -cp sqlite-jdbc.jar Indexer.java
// Run: java -cp .:sqlite-jdbc.jar Indexer robber.db
import java.sql.*;
import java.util.*;
import java.util.regex.*;

public class Indexer {
    public static void main(String[] args) throws Exception {
        String dbPath = args.length > 0 ? args[0] : "robber.db";
        Class.forName("org.sqlite.JDBC");
        Connection c = DriverManager.getConnection("jdbc:sqlite:" + dbPath);
        c.setAutoCommit(false);

        // GOOGLE JESA - 500 page ek baar me, pehle 100 tha
        Statement st = c.createStatement();
        ResultSet rs = st.executeQuery(
            "SELECT id, title, text FROM pages WHERE id NOT IN (SELECT DISTINCT page_id FROM index_table) LIMIT 500"
        );

        // Hinglish + English Stop Words - Zyada Wala
        Set<String> stop = new HashSet<>(Arrays.asList(
            "the","is","are","was","were","and","or","a","an","in","on","at","to","of","for","with","by","from","as","it","its","this","that","these","those","be","been","has","have","had","will","would","can","could","should","what","when","where","who","why","how","tell","me","about","please","explain",
            "ka","ki","ke","me","mai","ko","se","par","aur","hai","hain","tha","thi","kya","batao","mujhe","bhai","kaisa","kaise","kab","kahan","kaun","kyu","kyun"
        ));

        // Hinglish Synonym - Google jesa samjhega
        Map<String,String> synonym = new HashMap<>();
        synonym.put("suraj","sun"); synonym.put("chand","moon"); synonym.put("paani","water");
        synonym.put("bijli","electricity"); synonym.put("roshni","light"); synonym.put("prakash","light");
        synonym.put("ped","plant"); synonym.put("prithvi","earth"); synonym.put("sona","gold");
        synonym.put("khabar","news"); synonym.put("malik","owner"); synonym.put("abhishek","owner");

        Pattern p = Pattern.compile("\\w+");
        PreparedStatement ps = c.prepareStatement(
            "INSERT INTO index_table (word, page_id, count, in_title, tf_score) VALUES (?,?,?,?,?)"
        );
        PreparedStatement del = c.prepareStatement("DELETE FROM index_table WHERE page_id=?");
        PreparedStatement upd = c.prepareStatement("UPDATE pages SET word_count=?, rank_score=? WHERE id=?");

        int totalDone = 0;
        long startTime = System.currentTimeMillis();
        while (rs.next()) {
            int id = rs.getInt(1);
            String title = rs.getString(2) == null ? "" : rs.getString(2);
            String text = rs.getString(3) == null ? "" : rs.getString(3);
            String all = (title + " " + text).toLowerCase();

            Matcher m = p.matcher(all);
            Map<String,Integer> counts = new HashMap<>();
            List<String> allWords = new ArrayList<>();
            // Position weight ke liye - shuru ke words important
            Map<String,Integer> firstPos = new HashMap<>();
            int pos = 0;
            while (m.find()) {
                String w = m.group();
                pos++;
                if (w.length() <= 2 || stop.contains(w)) continue;
                // Synonym bhi index karo - Google jesa
                if (synonym.containsKey(w)) {
                    String syn = synonym.get(w);
                    counts.put(syn, counts.getOrDefault(syn, 0) + 1);
                    allWords.add(syn);
                    if (!firstPos.containsKey(syn)) firstPos.put(syn, pos);
                }
                counts.put(w, counts.getOrDefault(w, 0) + 1);
                allWords.add(w);
                if (!firstPos.containsKey(w)) firstPos.put(w, pos);
            }
            if (allWords.isEmpty()) continue;

            del.setInt(1, id);
            del.executeUpdate();

            String titleLow = title.toLowerCase();
            double totalScore = 0;
            for (Map.Entry<String,Integer> e : counts.entrySet()) {
                String word = e.getKey();
                int cnt = e.getValue();
                int inTitle = titleLow.contains(word) ? 1 : 0;
                // GOOGLE JESA TF - Title me ho to double
                double tf = (double)cnt / allWords.size();
                if (inTitle == 1) tf = tf * 2.0;
                // Position bonus - shuru me aaya to zyada
                int fPos = firstPos.getOrDefault(word, 1000);
                if (fPos < 20) tf = tf * 1.5;
                else if (fPos < 100) tf = tf * 1.2;

                ps.setString(1, word);
                ps.setInt(2, id);
                ps.setInt(3, cnt);
                ps.setInt(4, inTitle);
                ps.setDouble(5, tf);
                ps.addBatch();
                totalScore += tf;
            }
            ps.executeBatch();

            // Page ka rank_score update - Google jesa PageRank halka wala
            upd.setInt(1, allWords.size());
            upd.setDouble(2, totalScore);
            upd.setInt(3, id);
            upd.executeUpdate();

            System.out.println("JAVA GOOGLE: Page " + id + " Index Ho Gaya - " + counts.size() + " words | Title: " + (title.length() > 50 ? title.substring(0,50) : title));
            totalDone++;
            if (totalDone % 100 == 0) {
                c.commit();
                System.out.println("JAVA: 100 Done - Commit Ho Gaya! Total: " + totalDone);
            }
        }
        c.commit();
        c.close();
        long secs = (System.currentTimeMillis() - startTime) / 1000;
        System.out.println("========================================");
        System.out.println("JAVA GOOGLE: DONE! Total " + totalDone + " pages indexed!");
        System.out.println("JAVA GOOGLE: Time: " + secs + " sec | Speed: " + (secs>0? totalDone/secs : totalDone) + " pages/sec");
        System.out.println("========================================");
    }
}
