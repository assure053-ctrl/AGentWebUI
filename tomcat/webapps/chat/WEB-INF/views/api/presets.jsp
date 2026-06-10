<%@ page contentType="application/json;charset=UTF-8" language="java" isELIgnored="true" %>
<%@ page import="java.io.*,java.nio.file.*" %>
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

    String safe = userId.replaceAll("[^A-Za-z0-9가-힣\\-_]", "_");
    File dataDir = new File(application.getRealPath("/WEB-INF/data/presets"));
    if (!dataDir.exists()) dataDir.mkdirs();
    File presetsFile = new File(dataDir, safe + ".json");

    String action = request.getParameter("action");
    if (action == null) action = "list";

    // ── GET: 프리셋 목록 반환 ─────────────────────────────────
    if ("list".equals(action)) {
        String json = "[]";
        if (presetsFile.exists()) {
            json = new String(Files.readAllBytes(presetsFile.toPath()), "UTF-8").trim();
        } else {
            // 신규 유저: admin 프리셋을 기본으로 복사
            File adminFile = new File(dataDir, "admin.json");
            if (adminFile.exists()) {
                json = new String(Files.readAllBytes(adminFile.toPath()), "UTF-8").trim();
                Files.write(presetsFile.toPath(), json.getBytes("UTF-8"));
            }
        }
        out.print("{\"ok\":true,\"presets\":" + json + "}");
        return;
    }

    // ── SAVE: 프리셋 배열 전체 저장 (POST body = JSON array) ──
    if ("save".equals(action)) {
        BufferedReader br = request.getReader();
        StringBuilder body = new StringBuilder();
        String line;
        while ((line = br.readLine()) != null) body.append(line);
        String json = body.toString().trim();
        if (json.isEmpty()) json = "[]";
        Files.write(presetsFile.toPath(), json.getBytes("UTF-8"));
        out.print("{\"ok\":true}");
        return;
    }

    out.print("{\"ok\":false,\"error\":\"unknown action\"}");
%>
