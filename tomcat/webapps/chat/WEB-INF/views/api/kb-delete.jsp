<%@ page contentType="application/json;charset=UTF-8" language="java" %>
<%@ page import="java.io.*" %>
<%
    response.setHeader("Access-Control-Allow-Origin", "*");
    try {
        String kbId = request.getParameter("kbId");
        String name = request.getParameter("name");  // 비우면 KB 전체 삭제
        if (kbId == null || !kbId.matches("[A-Za-z0-9_-]+")) {
            response.setStatus(400);
            out.print("{\"error\":\"invalid kbId\"}");
            return;
        }
        File dir = new File(application.getRealPath("/WEB-INF/data/knowledge/" + kbId));
        if (name != null && !name.isEmpty()) {
            File f = new File(dir, new File(name).getName());
            if (f.exists()) f.delete();
        } else {
            // KB 전체 삭제
            File[] files = dir.listFiles();
            if (files != null) for (File f : files) f.delete();
            dir.delete();
        }
        out.print("{\"ok\":true}");
    } catch (Exception e) {
        response.setStatus(500);
        out.print("{\"error\":\"" + e.getMessage().replace("\"","'") + "\"}");
    }
%>
