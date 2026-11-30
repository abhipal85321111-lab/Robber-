// Indexer.java - JAVA - ROBBER Asli Indexer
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

        Statement st = c.createStatement();
        ResultSet rs = st.executeQuery(
            "SELECT id, title, text FROM pages WHERE id NOT IN (SELECT DISTINCT page_id FROM index_table) LIMIT 100"
        );

        Set<String> stop = new HashSet<>(Arrays.asList(
            "the","is","are","was","were","and","or","a","an","in","on","at","to","of","for","with","by","from","as","it","its","this","that","these","those","be","been","has","have","had","will","would","can","could","should",
            "ka","ki","ke","me","mai","ko","se","par","aur","hai","hain","tha","thi"
        ));

        Pattern p = Pattern.compile("\\w+");
        PreparedStatement ps = c.prepareStatement(
            "INSERT INTO index_table (word, page_id, count, in_title, tf_score) VALUES (?,?,?,?,?)"
        );
        PreparedStatement del = c.prepareStatement("DELETE FROM index_table WHERE page_id=?");

        int totalDone = 0;
        while (rs.next()) {
            int id = rs.getInt(1);
            String title = rs.getString(2) == null ? "" : rs.getString(2);
            String text = rs.getString(3) == null ? "" : rs.getString(3);
            String all = (title + " " + text).toLowerCase();

            Matcher m = p.matcher(all);
            Map<String,Integer> counts = new HashMap<>();
            List<String> allWords = new ArrayList<>();
            while (m.find()) {
                String w = m.group();
                if (w.length() <= 2 || stop.contains(w)) continue;
                counts.put(w, counts.getOrDefault(w, 0) + 1);
                allWords.add(w);
            }
            if (allWords.isEmpty()) continue;

            del.setInt(1, id);
            del.executeUpdate();

            String titleLow = title.toLowerCase();
            for (Map.Entry<String,Integer> e : counts.entrySet()) {
                int inTitle = titleLow.contains(e.getKey()) ? 1 : 0;
                double tf = (double)e.getValue() / allWords.size();
                ps.setString(1, e.getKey());
                ps.setInt(2, id);
                ps.setInt(3, e.getValue());
                ps.setInt(4, inTitle);
                ps.setDouble(5, tf);
                ps.addBatch();
            }
            ps.executeBatch();
            System.out.println("JAVA: Page " + id + " Index Ho Gaya - " + counts.size() + " words");
            totalDone++;
        }
        c.commit();
        c.close();
        System.out.println("JAVA: DONE! Total " + totalDone + " pages indexed!");
    }
}
