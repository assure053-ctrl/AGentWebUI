package com.chat;

import javax.servlet.*;
import javax.servlet.http.*;
import java.io.IOException;

public class AuthFilter implements Filter {

    @Override
    public void init(FilterConfig fc) {}

    @Override
    public void doFilter(ServletRequest req, ServletResponse res, FilterChain chain)
            throws IOException, ServletException {

        HttpServletRequest  request  = (HttpServletRequest)  req;
        HttpServletResponse response = (HttpServletResponse) res;

        String uri  = request.getRequestURI();
        String ctx  = request.getContextPath();  // /chat
        String path = uri.substring(ctx.length()); // /login, /home 등

        // 인증 없이 접근 허용
        if (path.startsWith("/login")
         || path.startsWith("/logout")
         || path.startsWith("/register")
         || path.startsWith("/static/")
         || path.startsWith("/api/auth")) {
            chain.doFilter(req, res);
            return;
        }

        // 세션 확인
        HttpSession session = request.getSession(false);
        boolean loggedIn = (session != null && session.getAttribute("userId") != null);

        if (!loggedIn) {
            response.sendRedirect(ctx + "/login");
            return;
        }

        chain.doFilter(req, res);
    }

    @Override
    public void destroy() {}
}
