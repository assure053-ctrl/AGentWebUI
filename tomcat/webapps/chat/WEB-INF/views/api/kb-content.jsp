<%@ page contentType="application/json;charset=UTF-8" language="java" %>
<%@ page import="java.io.*,java.util.*,java.nio.file.*,java.nio.charset.StandardCharsets" %>
<%!
    // 간단 JSON 문자열 이스케이프
    String esc(String s) {
        StringBuilder b = new StringBuilder();
        for (char c : s.toCharArray()) {
            switch (c) {
                case '"': b.append("\\\""); break;
                case '\\': b.append("\\\\"); break;
                case '\n': b.append("\\n"); break;
                case '\r': b.append("\\r"); break;
                case '\t': b.append("\\t"); break;
                default:
                    if (c < 0x20) b.append(String.format("\\u%04x", (int)c));
                    else b.append(c);
            }
        }
        return b.toString();
    }
%>
<%
    response.setHeader("Access-Control-Allow-Origin", "*");
    try {
        String ids = request.getParameter("kbIds");  // 콤마구분 다중 KB
        if (ids == null) ids = request.getParameter("kbId");
        if (ids == null || ids.isEmpty()) { out.print("{\"content\":\"\"}"); return; }

        // 텍스트 추출 가능한 확장자
        Set<String> textExt = new HashSet<>(Arrays.asList(
            "txt","md","csv","json","log","xml","html","htm","yaml","yml",
            "java","py","js","ts","c","cpp","h","go","rs","sql","sh","properties","ini","conf"));

        int maxTotal = 24000;  // 컨텍스트 폭주 방지 (문자 수 제한)
        StringBuilder content = new StringBuilder();

        for (String kbId : ids.split(",")) {
            kbId = kbId.trim();
            if (!kbId.matches("[A-Za-z0-9_-]+")) continue;
            File dir = new File(application.getRealPath("/WEB-INF/data/knowledge/" + kbId));
            if (!dir.exists()) continue;
            File[] files = dir.listFiles();
            if (files == null) continue;
            for (File f : files) {
                if (!f.isFile()) continue;
                String nm = f.getName();
                int dot = nm.lastIndexOf('.');
                String ext = dot >= 0 ? nm.substring(dot+1).toLowerCase() : "";
                content.append("\n=== 문서: ").append(nm).append(" ===\n");
                if (textExt.contains(ext)) {
                    byte[] bytes = Files.readAllBytes(f.toPath());
                    String text = new String(bytes, StandardCharsets.UTF_8);
                    content.append(text);
                } else {
                    content.append("(바이너리 파일 - 텍스트 추출 미지원: ").append(ext).append(")");
                }
                content.append("\n");
                if (content.length() > maxTotal) {
                    content.setLength(maxTotal);
                    content.append("\n...(이하 생략)");
                    break;
                }
            }
            if (content.length() >= maxTotal) break;
        }
        out.print("{\"content\":\"" + esc(content.toString()) + "\"}");
    } catch (Exception e) {
        response.setStatus(500);
        out.print("{\"error\":\"" + (e.getMessage()==null?"err":e.getMessage().replace("\"","'")) + "\"}");
    }
%>
