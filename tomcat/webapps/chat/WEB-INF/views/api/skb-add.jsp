<%@ page contentType="application/json;charset=UTF-8" language="java" %>
<%@ page import="java.io.*,javax.servlet.http.Part" %>
<%@ include file="/WEB-INF/views/api/kbrun.jspf" %>
<%
    response.setHeader("Access-Control-Allow-Origin", "*");
    File tmp = null;
    try {
        String name = request.getParameter("name");
        if (name == null || name.isEmpty()) {
            response.setStatus(400);
            out.print("{\"ok\":false,\"error\":\"missing kb name\"}");
            return;
        }

        Part part = null;
        for (Part pt : request.getParts()) {
            if (pt.getSubmittedFileName() != null && !pt.getSubmittedFileName().isEmpty()) { part = pt; break; }
        }
        if (part == null) {
            response.setStatus(400);
            out.print("{\"ok\":false,\"error\":\"no file\"}");
            return;
        }

        String origName = new File(part.getSubmittedFileName()).getName();
        // 원본 파일명 유지(확장자/소스명 보존) — 임시 디렉토리에 저장
        File dir = new File("/home/cngone1/embed2/tomcat/webapps/chat/WEB-INF/data/upload");
        if (!dir.exists()) dir.mkdirs();
        tmp = new File(dir, System.currentTimeMillis() + "_" + origName);
        try (InputStream is = part.getInputStream(); FileOutputStream fos = new FileOutputStream(tmp)) {
            byte[] buf = new byte[8192]; int n;
            while ((n = is.read(buf)) != -1) fos.write(buf, 0, n);
        }

        // kb_api.py add <name> <tmpfile>  → 청킹+임베딩+pgvector 삽입
        // (소스명을 원본명으로 보이게 하려면 원본명 파일로 복사 후 전달)
        File named = new File(dir, origName);
        if (tmp.renameTo(named)) tmp = named; else named = tmp;

        String result = runKb(new String[]{"add", name, named.getAbsolutePath()});
        out.print(result);
    } catch (Exception e) {
        response.setStatus(500);
        out.print("{\"ok\":false,\"error\":\"" + (e.getMessage()==null?"err":e.getMessage().replace("\"","'")) + "\"}");
    } finally {
        if (tmp != null && tmp.exists()) tmp.delete();
    }
%>
