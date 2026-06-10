<%@ page contentType="application/json;charset=UTF-8" language="java" %>
<%@ page import="java.io.*,java.util.*" %>
<%!
    static final String MEM_KB_SERVER = "http://127.0.0.1:8078/";

    String memJsonEsc(String s) {
        if (s == null) return "";
        return s.replace("\\", "\\\\").replace("\"", "\\\"")
                .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t");
    }

    // 우선 상주 서버(kb_server 8078)에 위임 → 이미 로딩된 KURE-v1 모델 재사용(빠름).
    // 서버 미기동/오류면 null 반환 → CLI 폴백.
    String runMemoryHttp(String[] cmd) {
        try {
            StringBuilder body = new StringBuilder("{\"args\":[");
            for (int i = 0; i < cmd.length; i++) {
                if (i > 0) body.append(",");
                body.append("\"").append(memJsonEsc(cmd[i])).append("\"");
            }
            body.append("]}");

            java.net.URL url = new java.net.URL(MEM_KB_SERVER);
            java.net.HttpURLConnection c = (java.net.HttpURLConnection) url.openConnection();
            c.setRequestMethod("POST");
            c.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
            c.setDoOutput(true);
            c.setConnectTimeout(1000);   // 미기동이면 빠르게 폴백
            c.setReadTimeout(120000);
            try (java.io.OutputStream os = c.getOutputStream()) {
                os.write(body.toString().getBytes("UTF-8"));
            }
            int code = c.getResponseCode();
            java.io.InputStream is = (code >= 200 && code < 300) ? c.getInputStream() : c.getErrorStream();
            java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[8192]; int n;
            while (is != null && (n = is.read(buf)) != -1) bo.write(buf, 0, n);
            String resp = new String(bo.toByteArray(), "UTF-8").trim();
            if (resp.startsWith("{")) return resp;
            return null;
        } catch (Exception e) {
            return null;
        }
    }

    // CLI 폴백: 상주 서버가 없을 때만 python 을 새로 띄운다 (모델 재로딩 → 느림).
    String runMemoryCli(String[] cmd) throws Exception {
        java.util.List<String> full = new java.util.ArrayList<String>();
        full.add("/home/cngone1/embed2/venv/bin/python");
        full.add("/home/cngone1/embed2/memory_api.py");
        for (String a : cmd) full.add(a);
        ProcessBuilder pb = new ProcessBuilder(full);
        pb.directory(new java.io.File("/home/cngone1/embed2"));
        pb.redirectErrorStream(false);
        Process p = pb.start();
        java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
        byte[] buf = new byte[8192]; int n;
        java.io.InputStream is = p.getInputStream();
        while ((n = is.read(buf)) != -1) bo.write(buf, 0, n);
        p.waitFor();
        String all = new String(bo.toByteArray(), "UTF-8");
        String[] lines = all.split("\\r?\\n");
        for (int i = lines.length - 1; i >= 0; i--) {
            String ln = lines[i].trim();
            if (ln.startsWith("{")) return ln;
        }
        return "{\"ok\":false,\"error\":\"no json output\"}";
    }

    String runMemory(String[] cmd) throws Exception {
        String r = runMemoryHttp(cmd);
        if (r != null) return r;
        return runMemoryCli(cmd);
    }
%>
<%
    response.setHeader("Access-Control-Allow-Origin", "*");
    response.setHeader("Cache-Control", "no-store");

    // POST body 읽기
    StringBuilder body = new StringBuilder();
    BufferedReader br = request.getReader();
    String line;
    while ((line = br.readLine()) != null) body.append(line);

    String action = request.getParameter("action");
    if (action == null || action.isEmpty()) {
        // POST body에서 action 파싱 (간단 추출)
        String b = body.toString();
        java.util.regex.Matcher m = java.util.regex.Pattern
            .compile("\"action\"\\s*:\\s*\"([^\"]+)\"").matcher(b);
        action = m.find() ? m.group(1) : "";
    }

    try {
        String userId = request.getParameter("userId");
        if (userId == null || userId.isEmpty()) userId = "guest";

        String result;

        if ("context".equals(action)) {
            String query = request.getParameter("query");
            if (query == null) query = "";
            result = runMemory(new String[]{"context", userId, query});

        } else if ("cache-check".equals(action)) {
            String question = request.getParameter("question");
            if (question == null) question = "";
            result = runMemory(new String[]{"cache-check", userId, question});

        } else if ("cache-save".equals(action)) {
            // POST body JSON 파싱
            String b = body.toString();
            java.util.regex.Pattern qp = java.util.regex.Pattern
                .compile("\"question\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");
            java.util.regex.Pattern ap = java.util.regex.Pattern
                .compile("\"answer\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");
            java.util.regex.Matcher qm = qp.matcher(b);
            java.util.regex.Matcher am = ap.matcher(b);
            String question = qm.find() ? qm.group(1).replace("\\n","\n").replace("\\\"","\"") : "";
            String answer   = am.find() ? am.group(1).replace("\\n","\n").replace("\\\"","\"") : "";
            result = runMemory(new String[]{"cache-save", userId, question, answer});

        } else if ("update".equals(action)) {
            // POST body에서 messages JSON 추출
            String b = body.toString();
            java.util.regex.Matcher mm = java.util.regex.Pattern
                .compile("\"messages\"\\s*:\\s*(\\[.*\\])", java.util.regex.Pattern.DOTALL)
                .matcher(b);
            String msgs = mm.find() ? mm.group(1) : "[]";
            result = runMemory(new String[]{"update", userId, msgs});

        } else {
            result = "{\"ok\":false,\"error\":\"unknown action: " + action + "\"}";
        }

        out.print(result);
    } catch (Exception e) {
        response.setStatus(500);
        out.print("{\"ok\":false,\"error\":\"" +
            (e.getMessage()==null?"err":e.getMessage().replace("\"","'")) + "\"}");
    }
%>
