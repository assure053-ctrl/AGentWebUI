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
            result = runKb(new String[]{"search", name == null ? "" : name, query == null ? "" : query, top, raw});
        } else {
            result = "{\"ok\":false,\"error\":\"unknown action\"}";
        }
        out.print(result);
    } catch (Exception e) {
        response.setStatus(500);
        out.print("{\"ok\":false,\"error\":\"" + (e.getMessage()==null?"err":e.getMessage().replace("\"","'")) + "\"}");
    }
%>
