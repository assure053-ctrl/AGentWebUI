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
        String lowerName = origName.toLowerCase();

        // zip 업로드 차단
        if (lowerName.endsWith(".zip") || lowerName.endsWith(".gz") ||
            lowerName.endsWith(".tar") || lowerName.endsWith(".7z") || lowerName.endsWith(".rar")) {
            response.setStatus(400);
            out.print("{\"ok\":false,\"error\":\"압축 파일(" + origName + ")은 지식기반에 추가할 수 없습니다. 파일 내용을 직접 업로드해 주세요.\"}");
            return;
        }

        // 임시 저장 (임베딩용)
        File uploadDir = new File("/home/cngone1/embed2/tomcat/webapps/chat/WEB-INF/data/upload");
        if (!uploadDir.exists()) uploadDir.mkdirs();
        tmp = new File(uploadDir, origName);
        try (InputStream is = part.getInputStream(); FileOutputStream fos = new FileOutputStream(tmp)) {
            byte[] buf = new byte[8192]; int n;
            while ((n = is.read(buf)) != -1) fos.write(buf, 0, n);
        }

        // 원본 파일을 KB 파일 저장소에 복사 (다운로드용)
        String safeName = name.replaceAll("[^A-Za-z0-9가-힣_\\-]", "_");
        File filesDir = new File("/home/cngone1/embed2/tomcat/webapps/chat/WEB-INF/data/skb/" + safeName + "/files");
        if (!filesDir.exists()) filesDir.mkdirs();
        File stored = new File(filesDir, origName);
        try (InputStream is = new java.io.FileInputStream(tmp);
             FileOutputStream fos = new FileOutputStream(stored)) {
            byte[] buf = new byte[8192]; int n;
            while ((n = is.read(buf)) != -1) fos.write(buf, 0, n);
        }

        // kb_api.py add <name> <tmpfile>  → 청킹+임베딩+pgvector 삽입
        String result = runKb(new String[]{"add", name, tmp.getAbsolutePath()});
        out.print(result);
    } catch (Exception e) {
        response.setStatus(500);
        out.print("{\"ok\":false,\"error\":\"" + (e.getMessage()==null?"err":e.getMessage().replace("\"","'")) + "\"}");
    } finally {
        if (tmp != null && tmp.exists()) tmp.delete();
    }
%>
