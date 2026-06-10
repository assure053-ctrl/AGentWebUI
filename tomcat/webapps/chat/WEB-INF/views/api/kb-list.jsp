<%@ page contentType="application/json;charset=UTF-8" language="java" %>
<%@ page import="java.io.*,java.util.*" %>
<%
    response.setHeader("Access-Control-Allow-Origin", "*");
    try {
        String kbId = request.getParameter("kbId");
        if (kbId == null || !kbId.matches("[A-Za-z0-9_-]+")) {
            out.print("{\"files\":[]}");
            return;
        }
        File dir = new File(application.getRealPath("/WEB-INF/data/knowledge/" + kbId));
        StringBuilder sb = new StringBuilder("{\"files\":[");
        if (dir.exists() && dir.isDirectory()) {
            File[] files = dir.listFiles();
            if (files != null) {
                boolean first = true;
                for (File f : files) {
                    if (!f.isFile()) continue;
                    if (!first) sb.append(",");
                    sb.append("{\"name\":\"").append(f.getName().replace("\"","'")).append("\",")
                      .append("\"size\":").append(f.length()).append("}");
                    first = false;
                }
            }
        }
        sb.append("]}");
        out.print(sb.toString());
    } catch (Exception e) {
        response.setStatus(500);
        out.print("{\"error\":\"" + e.getMessage().replace("\"","'") + "\"}");
    }
%>
