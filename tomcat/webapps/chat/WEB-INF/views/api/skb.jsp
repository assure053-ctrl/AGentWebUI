<%@ page contentType="application/json;charset=UTF-8" language="java" %>
<%@ include file="/WEB-INF/views/api/kbrun.jspf" %>
<%
    response.setHeader("Access-Control-Allow-Origin", "*");
    response.setHeader("Cache-Control", "no-store, no-cache, must-revalidate");
    response.setHeader("Pragma", "no-cache");
    response.setHeader("Expires", "0");
    try {
        String action = request.getParameter("action");
        if (action == null) action = "list";
        String name = request.getParameter("name");
        String desc = request.getParameter("desc");
        String source = request.getParameter("source");

        String result;
        if ("list".equals(action)) {
            result = runKb(new String[]{"list"});
        } else if ("create".equals(action)) {
            result = runKb(new String[]{"create", name == null ? "" : name, desc == null ? "" : desc});
            // 생성 성공 시 모든 프리셋의 knowledge에 자동 추가
            if (result != null && result.contains("\"ok\":true") && name != null && !name.trim().isEmpty()) {
                try {
                    String safe = (request.getSession(false) != null &&
                                   request.getSession(false).getAttribute("userId") != null)
                                  ? ((String)request.getSession(false).getAttribute("userId")).replaceAll("[^A-Za-z0-9가-힣\\-_]","_")
                                  : null;
                    if (safe != null) {
                        java.io.File pf = new java.io.File(application.getRealPath("/WEB-INF/data/presets/" + safe + ".json"));
                        if (pf.exists()) {
                            String pJson = new String(java.nio.file.Files.readAllBytes(pf.toPath()), "UTF-8").trim();
                            final String kbName = name.trim().replace("\\","\\\\").replace("\"","\\\"");
                            // knowledge 배열에 이미 없으면 추가
                            if (!pJson.contains("\"" + kbName + "\"")) {
                                pJson = pJson.replaceAll(
                                    "\"knowledge\"\\s*:\\s*\\[",
                                    "\"knowledge\":[\"" + kbName + "\","
                                );
                                java.nio.file.Files.write(pf.toPath(), pJson.getBytes("UTF-8"));
                            }
                        }
                    }
                } catch (Exception ignored) {}
            }
        } else if ("delete".equals(action)) {
            result = runKb(new String[]{"delete-kb", name});
        } else if ("files".equals(action)) {
            result = runKb(new String[]{"files", name});
        } else if ("delete-file".equals(action)) {
            result = runKb(new String[]{"delete-file", name, source});
        } else if ("search".equals(action)) {
            String query = request.getParameter("query");
            String top = request.getParameter("top");
            if (top == null || top.isEmpty()) top = "5";
            String raw = request.getParameter("raw");
            if (raw == null) raw = "0";
            // name 비어있으면 전체 KB 검색
            String searchName = (name == null || name.trim().isEmpty()) ? "*" : name;
            result = runKb(new String[]{"search", searchName, query == null ? "" : query, top, raw});
        } else {
            result = "{\"ok\":false,\"error\":\"unknown action\"}";
        }
        out.print(result);
    } catch (Exception e) {
        response.setStatus(500);
        out.print("{\"ok\":false,\"error\":\"" + (e.getMessage()==null?"err":e.getMessage().replace("\"","'")) + "\"}");
    }
%>
