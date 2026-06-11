<%@ page contentType="application/json;charset=UTF-8" language="java" isELIgnored="true" %>
<%@ page import="java.io.*,java.nio.file.*,java.security.*,java.util.*,java.util.regex.*" %>
<%!
    private static final String DATA_DIR = null;

    String getDataDir(ServletContext ctx) {
        return ctx.getRealPath("/WEB-INF/data/users");
    }

    String sha256(String input) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        byte[] hash = md.digest(input.getBytes("UTF-8"));
        StringBuilder sb = new StringBuilder();
        for (byte b : hash) sb.append(String.format("%02x", b));
        return sb.toString();
    }

    // 사용자 파일: WEB-INF/data/users/{userId}.txt → userId:hashedPw:displayName:role
    String getUserFile(String dir, String userId) { return dir + "/" + userId + ".txt"; }

    // parts[0]=userId, parts[1]=hashedPw, parts[2]=displayName, parts[3]=role(admin|user)
    String[] loadUser(String dir, String userId) throws Exception {
        File f = new File(getUserFile(dir, userId));
        if (!f.exists()) return null;
        String line = new String(Files.readAllBytes(f.toPath()), "UTF-8").trim();
        String[] parts = line.split(":", 4);
        if (parts.length < 4) {
            // 기존 3필드 파일: admin 계정은 admin, 나머지는 user
            String[] ext = new String[4];
            for (int i = 0; i < parts.length; i++) ext[i] = parts[i];
            ext[3] = "admin".equals(userId) ? "admin" : "user";
            return ext;
        }
        return parts;
    }

    boolean saveUser(String dir, String userId, String hashedPw, String displayName, String role) throws Exception {
        File d = new File(dir);
        if (!d.exists()) d.mkdirs();
        File f = new File(getUserFile(dir, userId));
        if (f.exists()) return false;
        if (role == null || role.isEmpty()) role = "user";
        Files.write(f.toPath(), (userId + ":" + hashedPw + ":" + displayName + ":" + role).getBytes("UTF-8"));
        return true;
    }

    void overwriteUser(String dir, String userId, String hashedPw, String displayName, String role) throws Exception {
        File f = new File(getUserFile(dir, userId));
        if (role == null || role.isEmpty()) role = "user";
        Files.write(f.toPath(), (userId + ":" + hashedPw + ":" + displayName + ":" + role).getBytes("UTF-8"));
    }

    String sanitize(String s) {
        if (s == null) return "";
        return s.replaceAll("[^A-Za-z0-9가-힣\\-_@.]", "").substring(0, Math.min(s.length(), 40));
    }

    String jsonEscAuth(String s) {
        if (s == null) return "";
        return s.replace("\\","\\\\").replace("\"","\\\"");
    }

    // settings.json에서 sessionTimeoutMin 읽기 (없으면 60)
    int getSessionTimeoutMin(ServletContext ctx) {
        try {
            String path = ctx.getRealPath("/WEB-INF/data/settings.json");
            String json = new String(Files.readAllBytes(Paths.get(path)), "UTF-8");
            Pattern p = Pattern.compile("\"sessionTimeoutMin\"\\s*:\\s*(\\d+)");
            Matcher m = p.matcher(json);
            if (m.find()) return Integer.parseInt(m.group(1));
        } catch(Exception e) {}
        return 60;
    }
%>
<%
    response.setHeader("Cache-Control", "no-store");
    String dataDir = getDataDir(application);
    String action = request.getParameter("action");
    if (action == null) action = "";

    // ─── 로그인 ────────────────────────────────────────────
    if ("login".equals(action)) {
        String userId = sanitize(request.getParameter("userId"));
        String pw     = request.getParameter("pw");
        if (userId.isEmpty() || pw == null || pw.isEmpty()) {
            out.print("{\"ok\":false,\"error\":\"아이디 또는 비밀번호를 입력하세요.\"}");
            return;
        }
        String[] user = loadUser(dataDir, userId);
        if (user == null) {
            out.print("{\"ok\":false,\"error\":\"존재하지 않는 계정입니다.\"}");
            return;
        }
        String hashed = sha256(userId + ":" + pw);
        if (!hashed.equals(user[1])) {
            out.print("{\"ok\":false,\"error\":\"비밀번호가 틀렸습니다.\"}");
            return;
        }
        HttpSession sess = request.getSession(true);
        sess.setAttribute("userId", userId);
        String loginDisp = user.length > 2 ? user[2] : userId;
        String loginRole = user.length > 3 ? user[3] : ("admin".equals(userId) ? "admin" : "user");
        sess.setAttribute("displayName", loginDisp);
        sess.setAttribute("role", loginRole);
        int timeoutMin = getSessionTimeoutMin(application);
        sess.setMaxInactiveInterval(timeoutMin * 60);
        out.print("{\"ok\":true,\"userId\":\"" + userId + "\",\"displayName\":\"" + loginDisp + "\",\"role\":\"" + loginRole + "\"}");
        return;
    }

    // ─── 회원가입 ──────────────────────────────────────────
    if ("register".equals(action)) {
        String userId  = sanitize(request.getParameter("userId"));
        String pw      = request.getParameter("pw");
        String display = request.getParameter("displayName");
        if (display == null || display.trim().isEmpty()) display = userId;
        display = sanitize(display);
        if (userId.isEmpty() || pw == null || pw.length() < 4) {
            out.print("{\"ok\":false,\"error\":\"아이디 또는 비밀번호가 너무 짧습니다.\"}");
            return;
        }
        String hashed = sha256(userId + ":" + pw);
        boolean ok = saveUser(dataDir, userId, hashed, display, "user");
        if (!ok) {
            out.print("{\"ok\":false,\"error\":\"이미 사용 중인 아이디입니다.\"}");
            return;
        }
        out.print("{\"ok\":true}");
        return;
    }

    // ─── 로그아웃 ──────────────────────────────────────────
    if ("logout".equals(action)) {
        HttpSession sess = request.getSession(false);
        if (sess != null) sess.invalidate();
        out.print("{\"ok\":true}");
        return;
    }

    // ─── 현재 세션 정보 ────────────────────────────────────
    if ("me".equals(action)) {
        HttpSession sess = request.getSession(false);
        if (sess == null || sess.getAttribute("userId") == null) {
            out.print("{\"ok\":false,\"loggedIn\":false}");
        } else {
            String uid  = (String) sess.getAttribute("userId");
            String disp = (String) sess.getAttribute("displayName");
            String role = (String) sess.getAttribute("role");
            if (role == null) role = "admin".equals(uid) ? "admin" : "user";
            boolean isAdmin = "admin".equals(role);
            out.print("{\"ok\":true,\"loggedIn\":true,\"userId\":\"" + uid + "\",\"displayName\":\"" + disp + "\",\"role\":\"" + role + "\",\"isAdmin\":" + isAdmin + "}");
        }
        return;
    }

    // ─── 비밀번호 변경 ────────────────────────────────────────
    if ("change-pw".equals(action)) {
        HttpSession chgSess = request.getSession(false);
        String chgUid = (chgSess != null) ? (String) chgSess.getAttribute("userId") : null;
        if (chgUid == null) { out.print("{\"ok\":false,\"error\":\"인증 필요\"}"); return; }
        String newPw = request.getParameter("newPw");
        if (newPw == null || newPw.length() < 4) {
            out.print("{\"ok\":false,\"error\":\"비밀번호는 4자 이상이어야 합니다.\"}");
            return;
        }
        String[] existing = loadUser(dataDir, chgUid);
        if (existing == null) { out.print("{\"ok\":false,\"error\":\"사용자 없음\"}"); return; }
        String display = existing.length > 2 ? existing[2] : chgUid;
        String existRole = existing.length > 3 ? existing[3] : ("admin".equals(chgUid) ? "admin" : "user");
        String hashed = sha256(chgUid + ":" + newPw);
        overwriteUser(dataDir, chgUid, hashed, display, existRole);
        out.print("{\"ok\":true}");
        return;
    }

    // ─── 어드민: 사용자 목록 ───────────────────────────────
    if ("list-users".equals(action)) {
        HttpSession aSess = request.getSession(false);
        String aUid = (aSess != null) ? (String) aSess.getAttribute("userId") : null;
        if (!"admin".equals(aUid)) { out.print("{\"ok\":false,\"error\":\"권한 없음\"}"); return; }
        File dir = new File(dataDir);
        StringBuilder userArr = new StringBuilder("[");
        boolean first = true;
        if (dir.exists()) {
            File[] files = dir.listFiles(new java.io.FilenameFilter() {
                public boolean accept(File d, String name) { return name.endsWith(".txt"); }
            });
            if (files != null) {
                java.util.Arrays.sort(files);
                for (File f : files) {
                    String uid2 = f.getName().replace(".txt","");
                    String[] parts = loadUser(dataDir, uid2);
                    if (parts == null) continue;
                    String disp2 = parts.length > 2 ? parts[2] : uid2;
                    String role2 = parts.length > 3 ? parts[3] : ("admin".equals(uid2) ? "admin" : "user");
                    if (!first) userArr.append(",");
                    userArr.append("{\"userId\":\"").append(jsonEscAuth(uid2))
                           .append("\",\"displayName\":\"").append(jsonEscAuth(disp2))
                           .append("\",\"role\":\"").append(jsonEscAuth(role2)).append("\"}");
                    first = false;
                }
            }
        }
        userArr.append("]");
        out.print("{\"ok\":true,\"users\":" + userArr + "}");
        return;
    }

    // ─── 어드민: 사용자 추가 ───────────────────────────────
    if ("add-user".equals(action)) {
        HttpSession aSess = request.getSession(false);
        String aUid = (aSess != null) ? (String) aSess.getAttribute("userId") : null;
        if (!"admin".equals(aUid)) { out.print("{\"ok\":false,\"error\":\"권한 없음\"}"); return; }
        String newId   = sanitize(request.getParameter("userId"));
        String newPw   = request.getParameter("pw");
        String newDisp = request.getParameter("displayName");
        if (newDisp == null || newDisp.trim().isEmpty()) newDisp = newId;
        newDisp = sanitize(newDisp);
        if (newId.isEmpty() || newPw == null || newPw.length() < 4) {
            out.print("{\"ok\":false,\"error\":\"아이디 또는 비밀번호가 너무 짧습니다.\"}"); return;
        }
        String hashed = sha256(newId + ":" + newPw);
        boolean ok = saveUser(dataDir, newId, hashed, newDisp, "user");
        out.print(ok ? "{\"ok\":true}" : "{\"ok\":false,\"error\":\"이미 사용 중인 아이디입니다.\"}");
        return;
    }

    // ─── 어드민: 타 사용자 비밀번호 변경 ─────────────────────
    if ("admin-change-pw".equals(action)) {
        HttpSession aSess = request.getSession(false);
        String aUid = (aSess != null) ? (String) aSess.getAttribute("userId") : null;
        if (!"admin".equals(aUid)) { out.print("{\"ok\":false,\"error\":\"권한 없음\"}"); return; }
        String targetId = sanitize(request.getParameter("userId"));
        String newPw    = request.getParameter("newPw");
        if (newPw == null || newPw.length() < 4) {
            out.print("{\"ok\":false,\"error\":\"비밀번호는 4자 이상이어야 합니다.\"}"); return;
        }
        String[] existing = loadUser(dataDir, targetId);
        if (existing == null) { out.print("{\"ok\":false,\"error\":\"사용자 없음\"}"); return; }
        String disp2  = existing.length > 2 ? existing[2] : targetId;
        String role2  = existing.length > 3 ? existing[3] : ("admin".equals(targetId) ? "admin" : "user");
        overwriteUser(dataDir, targetId, sha256(targetId + ":" + newPw), disp2, role2);
        out.print("{\"ok\":true}");
        return;
    }

    // ─── 어드민: 사용자 삭제 ───────────────────────────────
    if ("delete-user".equals(action)) {
        HttpSession aSess = request.getSession(false);
        String aUid = (aSess != null) ? (String) aSess.getAttribute("userId") : null;
        if (!"admin".equals(aUid)) { out.print("{\"ok\":false,\"error\":\"권한 없음\"}"); return; }
        String delId = sanitize(request.getParameter("userId"));
        if ("admin".equals(delId)) { out.print("{\"ok\":false,\"error\":\"관리자 계정은 삭제할 수 없습니다.\"}"); return; }
        File f = new File(getUserFile(dataDir, delId));
        if (!f.exists()) { out.print("{\"ok\":false,\"error\":\"사용자 없음\"}"); return; }
        f.delete();
        out.print("{\"ok\":true}");
        return;
    }

    // ─── 어드민: 사용자 등급 변경 ─────────────────────────────
    if ("update-role".equals(action)) {
        HttpSession aSess = request.getSession(false);
        String aUid = (aSess != null) ? (String) aSess.getAttribute("userId") : null;
        if (!"admin".equals(aUid)) { out.print("{\"ok\":false,\"error\":\"권한 없음\"}"); return; }
        String targetId  = sanitize(request.getParameter("userId"));
        String newRole   = request.getParameter("role");
        if (!"admin".equals(newRole) && !"user".equals(newRole)) {
            out.print("{\"ok\":false,\"error\":\"등급은 admin 또는 user 만 허용됩니다.\"}"); return;
        }
        if ("admin".equals(targetId)) {
            out.print("{\"ok\":false,\"error\":\"관리자 계정의 등급은 변경할 수 없습니다.\"}"); return;
        }
        String[] ex = loadUser(dataDir, targetId);
        if (ex == null) { out.print("{\"ok\":false,\"error\":\"사용자 없음\"}"); return; }
        String exDisp = ex.length > 2 ? ex[2] : targetId;
        overwriteUser(dataDir, targetId, ex[1], exDisp, newRole);
        out.print("{\"ok\":true}");
        return;
    }

    out.print("{\"ok\":false,\"error\":\"unknown action\"}");
%>
