import com.sun.net.httpserver.HttpServer;
import com.sun.net.httpserver.HttpExchange;
import java.net.InetSocketAddress;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.Executors;

public class TrialRunner {
    static String compare(String expected, String actual) {
        return expected.equals(actual) ? "PASS" : "FAIL";
    }
    static Map<String,String> parse(String body) {
        Map<String,String> values = new HashMap<>();
        for (String part : body.split("&", -1)) {
            String[] pair = part.split("=", 2);
            if (pair.length != 2) throw new IllegalArgumentException();
            String name = URLDecoder.decode(pair[0], StandardCharsets.UTF_8);
            if (values.putIfAbsent(name, URLDecoder.decode(pair[1], StandardCharsets.UTF_8)) != null)
                throw new IllegalArgumentException();
        }
        return values;
    }
    static void respond(HttpExchange exchange, int code, String body) throws java.io.IOException {
        byte[] data = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "text/plain; charset=utf-8");
        exchange.sendResponseHeaders(code, data.length);
        try (var out = exchange.getResponseBody()) { out.write(data); }
        exchange.close();
    }
    static int tests() {
        int n = 0;
        for (String[] c : new String[][]{{"42","42","PASS"},{"true","false","FAIL"},
                {"","", "PASS"},{"a","A","FAIL"},{"a ","a","FAIL"},{"€","€","PASS"}}) {
            if (!compare(c[0],c[1]).equals(c[2])) throw new AssertionError("Comparison failed");
            n++;
        }
        if (!parse("expected=x%26y&actual=x%26y").get("actual").equals("x&y"))
            throw new AssertionError("Decode failed");
        n++;
        try {parse("actual=a&actual=b"); throw new AssertionError("Duplicate accepted");}
        catch (IllegalArgumentException expected) {n++;}
        return n;
    }
    public static void main(String[] args) throws Exception {
        if (args.length>0 && args[0].equals("--test")) {
            System.out.println(tests()+" Java unit checks passed"); return;
        }
        String key=System.getenv("DEVTRACK_INTERNAL_KEY");
        if (key==null || key.isBlank()) throw new IllegalStateException("Missing internal key");
        int port=Integer.parseInt(System.getenv().getOrDefault("DEVTRACK_JAVA_PORT","8091"));
        var server=HttpServer.create(new InetSocketAddress("127.0.0.1",port),0);
        server.createContext("/health", e -> respond(e,200,"ok"));
        server.createContext("/compare", e -> {
            if (!e.getRequestMethod().equals("POST")) {respond(e,405,"POST required");return;}
            String presented=e.getRequestHeaders().getFirst("X-Internal-Key");
            if (presented==null || !MessageDigest.isEqual(key.getBytes(StandardCharsets.UTF_8),presented.getBytes(StandardCharsets.UTF_8))) {
                respond(e,403,"Forbidden"); return;
            }
            try {
                byte[] bytes=e.getRequestBody().readNBytes(16385);
                if(bytes.length>16384){respond(e,413,"Too large");return;}
                var values=parse(new String(bytes,StandardCharsets.UTF_8));
                if (values.size()!=2 || !values.containsKey("expected") || !values.containsKey("actual")) {
                    respond(e,400,"Expected and actual required");return;
                }
                respond(e,200,compare(values.get("expected"),values.get("actual")));
            } catch (IllegalArgumentException ex) {respond(e,400,"Invalid form");}
        });
        server.setExecutor(Executors.newFixedThreadPool(4));
        server.start();
        System.out.println("Trial runner listening on "+port);
    }
}
