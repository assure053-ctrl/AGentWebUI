<%@ page contentType="application/octet-stream" language="java" %>
<%@ page import="java.io.*,java.nio.file.*,java.net.URLEncoder" %>
<%
    // GET /api/kb/file?kb=<kbName>&file=<파일명>
    // 지식기반 디렉토리의 파일을 브라우저로 직접 서빙 (다운로드 또는 인라인)
    String kbParam  = request.getParameter("kb");   // KB 이름 (skb-add 와 동일한 safeName)
    String kbId     = request.getParameter("kbId"); // legacy knowledge 경로용 kbId
    String fileName = request.getParameter("file");

    if ((kbParam == null && kbId == null) ||
        fileName == null || fileName.contains("..") || fileName.contains("/") || fileName.contains("\\")) {
        response.setStatus(400);
        response.setContentType("text/plain;charset=UTF-8");
        out.print("잘못된 요청");
        return;
    }

    File f = null;
    if (kbParam != null && !kbParam.isEmpty()) {
        String safeName = kbParam.replaceAll("[^A-Za-z0-9가-힣_\\-]", "_");
        f = new File(application.getRealPath("/WEB-INF/data/skb/" + safeName + "/files"), fileName);
    }
    if ((f == null || !f.exists()) && kbId != null && kbId.matches("[A-Za-z0-9_-]+")) {
        f = new File(application.getRealPath("/WEB-INF/data/knowledge/" + kbId), fileName);
    }

    if (!f.exists() || !f.isFile()) {
        response.setStatus(404);
        response.setContentType("text/plain;charset=UTF-8");
        out.print("파일을 찾을 수 없습니다: " + fileName);
        return;
    }

    // MIME 타입 결정
    String lower = fileName.toLowerCase();
    String mime;
    if (lower.endsWith(".pdf"))       mime = "application/pdf";
    else if (lower.endsWith(".docx")) mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
    else if (lower.endsWith(".xlsx")) mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
    else if (lower.endsWith(".pptx")) mime = "application/vnd.openxmlformats-officedocument.presentationml.presentation";
    else if (lower.endsWith(".hwp"))  mime = "application/x-hwp";
    else if (lower.endsWith(".txt") || lower.endsWith(".md") || lower.endsWith(".csv"))
                                      mime = "text/plain;charset=UTF-8";
    else                              mime = "application/octet-stream";

    // PDF/텍스트는 인라인 표시, 나머지는 다운로드
    boolean inline = mime.startsWith("application/pdf") || mime.startsWith("text/");
    String disposition = inline ? "inline" : "attachment";
    String encodedName = URLEncoder.encode(fileName, "UTF-8").replace("+", "%20");

    response.reset();
    response.setContentType(mime);
    response.setHeader("Content-Disposition", disposition + "; filename*=UTF-8''" + encodedName);
    response.setContentLengthLong(f.length());
    response.setHeader("Cache-Control", "private, max-age=3600");

    byte[] buf = new byte[16384];
    int n;
    try (InputStream is = new FileInputStream(f);
         OutputStream os = response.getOutputStream()) {
        while ((n = is.read(buf)) != -1) os.write(buf, 0, n);
    }
%>
