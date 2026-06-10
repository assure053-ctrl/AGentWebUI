<%@ page contentType="text/html;charset=UTF-8" language="java" isELIgnored="true" %>
<%
    HttpSession s = request.getSession(false);
    if (s != null) s.invalidate();
    response.sendRedirect(request.getContextPath() + "/login");
%>
