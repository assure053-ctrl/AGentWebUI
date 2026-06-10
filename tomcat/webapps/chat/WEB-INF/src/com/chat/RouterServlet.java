package com.chat;

import jakarta.servlet.*;
import jakarta.servlet.http.*;
import java.io.IOException;

public class RouterServlet extends HttpServlet {

    @Override
    protected void doGet(HttpServletRequest req, HttpServletResponse res)
            throws ServletException, IOException {

        String path = req.getPathInfo();  // /home, /settings, /chat 등

        if (path == null || path.equals("/")) {
            path = "/home";
        }

        String jspPath = "/WEB-INF/views" + path + ".jsp";

        // JSP 파일 존재 여부 확인
        if (getServletContext().getResource(jspPath) != null) {
            req.getRequestDispatcher(jspPath).forward(req, res);
        } else {
            res.sendError(HttpServletResponse.SC_NOT_FOUND, "페이지를 찾을 수 없습니다: " + path);
        }
    }
}
