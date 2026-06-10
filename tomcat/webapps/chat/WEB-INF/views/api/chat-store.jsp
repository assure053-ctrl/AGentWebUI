<%@ page contentType="application/json;charset=UTF-8" language="java" isELIgnored="true" %>
<%@ page import="java.io.*,java.nio.file.*,java.util.*" %>
<%!
    File userChatDir(ServletContext ctx, String userId) {
        String base = ctx.getRealPath("/WEB-INF/data/chats");
        // userId를 안전하게 파일명으로
        String safe = userId.replaceAll("[^A-Za-z0-9가-힣\\-_]", "_");
        return new File(base + "/" + safe);
    }
    String escapeJson(String s) {
        if (s == null) return "";
        return s.replace("\\","\\\\").replace("\"","\\\"")
                .replace("\n","\\n").replace("\r","\\r").replace("\t","\\t");
    }
%>
<%
    response.setHeader("Cache-Control", "no-store");
    response.setHeader("Access-Control-Allow-Origin", "*");

    HttpSession sess = request.getSession(false);
    String userId = (sess != null) ? (String) sess.getAttribute("userId") : null;
    if (userId == null) {
        response.setStatus(401);
        out.print("{\"ok\":false,\"error\":\"인증 필요\"}");
        return;
    }

    File chatDir = userChatDir(application, userId);
    if (!chatDir.exists()) chatDir.mkdirs();
    String action = request.getParameter("action");
    if (action == null) action = "list";

    // ─── 목록 ──────────────────────────────────────────────
    if ("list".equals(action)) {
        File[] files = chatDir.listFiles(new FilenameFilter() {
            public boolean accept(File d, String n) { return n.endsWith(".json"); }
        });
        if (files == null) files = new File[0];
        Arrays.sort(files, new Comparator<File>() {
            public int compare(File a, File b) { return Long.compare(b.lastModified(), a.lastModified()); }
        });
        StringBuilder sb = new StringBuilder("[");
        boolean first = true;
        for (File f : files) {
            String raw = new String(Files.readAllBytes(f.toPath()), "UTF-8").trim();
            if (!first) sb.append(",");
            sb.append(raw);
            first = false;
        }
        sb.append("]");
        out.print("{\"ok\":true,\"chats\":" + sb + "}");
        return;
    }

    // ─── 저장 (POST body = JSON) ───────────────────────────
    if ("save".equals(action)) {
        BufferedReader br = request.getReader();
        StringBuilder body = new StringBuilder();
        String line;
        while ((line = br.readLine()) != null) body.append(line);
        String json = body.toString().trim();
        if (json.isEmpty()) {
            out.print("{\"ok\":false,\"error\":\"empty body\"}");
            return;
        }
        // chatId를 JSON에서 추출 (간단 파싱)
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("\"id\"\\s*:\\s*\"([^\"]+)\"").matcher(json);
        if (!m.find()) {
            out.print("{\"ok\":false,\"error\":\"id 없음\"}");
            return;
        }
        String chatId = m.group(1).replaceAll("[^A-Za-z0-9\\-_]","");
        File f = new File(chatDir, chatId + ".json");
        Files.write(f.toPath(), json.getBytes("UTF-8"));
        out.print("{\"ok\":true,\"chatId\":\"" + chatId + "\"}");
        return;
    }

    // ─── 삭제 ──────────────────────────────────────────────
    if ("delete".equals(action)) {
        String chatId = request.getParameter("chatId");
        if (chatId != null) {
            chatId = chatId.replaceAll("[^A-Za-z0-9\\-_]","");
            File f = new File(chatDir, chatId + ".json");
            if (f.exists()) f.delete();
        }
        out.print("{\"ok\":true}");
        return;
    }

    out.print("{\"ok\":false,\"error\":\"unknown action\"}");
%>
