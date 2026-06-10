<%@ page contentType="text/html;charset=UTF-8" language="java" %>
<%
    // 요청 URI에서 페이지 이름 추출
    String uri = request.getRequestURI();
    String ctx = request.getContextPath();
    String viewName = uri.substring(ctx.length());
    if (viewName.startsWith("/")) viewName = viewName.substring(1);

    String jspPath = "/WEB-INF/views/" + viewName + ".jsp";

    java.net.URL res = application.getResource(jspPath);
    if (res != null) {
        request.getRequestDispatcher(jspPath).forward(request, response);
    } else {
        response.sendError(404, "페이지 없음: " + viewName);
    }
%>
