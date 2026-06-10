<%@ page contentType="application/json;charset=UTF-8" language="java" %>
<%@ page import="java.io.*,java.util.*,javax.servlet.http.Part" %>
<%
    response.setHeader("Access-Control-Allow-Origin", "*");
    try {
        String kbId = request.getParameter("kbId");
        if (kbId == null || !kbId.matches("[A-Za-z0-9_-]+")) {
            response.setStatus(400);
            out.print("{\"error\":\"invalid kbId\"}");
            return;
        }

        String baseDir = application.getRealPath("/WEB-INF/data/knowledge/" + kbId);
        File dir = new File(baseDir);
        if (!dir.exists()) dir.mkdirs();

        int count = 0;
        StringBuilder names = new StringBuilder();
        for (Part part : request.getParts()) {
            String fn = part.getSubmittedFileName();
            if (fn == null || fn.isEmpty()) continue;
            // 경로 제거 + 안전한 파일명
            fn = new File(fn).getName();
            File target = new File(dir, fn);
            try (InputStream is = part.getInputStream();
                 FileOutputStream fos = new FileOutputStream(target)) {
                byte[] buf = new byte[8192];
                int n;
                while ((n = is.read(buf)) != -1) fos.write(buf, 0, n);
            }
            if (count > 0) names.append(",");
            names.append("\"").append(fn.replace("\"","'")).append("\"");
            count++;
        }
        out.print("{\"ok\":true,\"count\":" + count + ",\"files\":[" + names + "]}");
    } catch (Exception e) {
        response.setStatus(500);
        out.print("{\"error\":\"" + e.getMessage().replace("\"","'") + "\"}");
    }
%>
