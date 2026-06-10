<%@ page contentType="application/json;charset=UTF-8" language="java" isELIgnored="true" %>
<%@ page import="java.io.*,java.nio.file.*,java.util.regex.*" %>
<%
    response.setHeader("Cache-Control", "no-store");
    response.setHeader("Access-Control-Allow-Origin", "*");
    response.setCharacterEncoding("UTF-8");

    String query = request.getParameter("q");
    if (query == null || query.trim().isEmpty()) {
        out.print("{\"ok\":false,\"error\":\"query required\"}"); return;
    }

    // settings.json 읽기
    String settingsPath = application.getRealPath("/WEB-INF/data/settings.json");
    String cfg = "{}";
    try { cfg = new String(Files.readAllBytes(Paths.get(settingsPath)), "UTF-8"); } catch(Exception e) {}

    java.util.function.BiFunction<String,String,String> getStr = (json, key) -> {
        try {
            Pattern p = Pattern.compile("\"" + Pattern.quote(key) + "\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");
            Matcher m = p.matcher(json);
            if (m.find()) return m.group(1).replace("\\n","\n").replace("\\\"","\"").replace("\\\\","\\");
        } catch(Exception ex) {}
        return "";
    };

    String engine    = getStr.apply(cfg, "webSearchEngine");
    String apiKey    = getStr.apply(cfg, "webSearchApiKey");
    String engineUrl = getStr.apply(cfg, "webSearchEngineUrl");

    if (engine == null || engine.trim().isEmpty()) {
        out.print("{\"ok\":false,\"error\":\"no engine configured\"}"); return;
    }

    // Python venv 경로
    String pyExec  = "/home/cngone1/embed2/venv/bin/python";
    String pyScript = "/home/cngone1/embed2/websearch.py";

    try {
        java.util.List<String> cmd = new java.util.ArrayList<>();
        cmd.add(pyExec);
        cmd.add(pyScript);
        cmd.add(engine);
        cmd.add(query);
        cmd.add("5");
        cmd.add(apiKey    != null ? apiKey    : "");
        cmd.add(engineUrl != null ? engineUrl : "");

        ProcessBuilder pb = new ProcessBuilder(cmd);
        pb.environment().put("PYTHONIOENCODING","utf-8");
        pb.redirectErrorStream(false);
        Process proc = pb.start();

        BufferedReader br = new BufferedReader(new InputStreamReader(proc.getInputStream(),"UTF-8"));
        StringBuilder sb = new StringBuilder(); String line;
        while ((line = br.readLine()) != null) sb.append(line);
        br.close();
        proc.waitFor();

        String output = sb.toString().trim();
        if (output.isEmpty()) {
            out.print("{\"ok\":false,\"error\":\"no output from search script\"}");
        } else {
            out.print(output);
        }
    } catch(Exception e) {
        out.print("{\"ok\":false,\"error\":\"" + e.getMessage().replace("\"","'") + "\"}");
    }
%>
