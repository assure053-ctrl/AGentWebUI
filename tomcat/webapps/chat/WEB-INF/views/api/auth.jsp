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

    // 사용자 파일: WEB-INF/data/users/{userId}.txt → userId:hashedPw:displayName
    String getUserFile(String dir, String userId) { return dir + "/" + userId + ".txt"; }

    String[] loadUser(String dir, String userId) throws Exception {
        File f = new File(getUserFile(dir, userId));
        if (!f.exists()) return null;
        String line = new String(Files.readAllBytes(f.toPath()), "UTF-8").trim();
        return line.split(":", 3);
    }

    boolean saveUser(String dir, String userId, String hashedPw, String displayName) throws Exception {
        File d = new File(dir);
        if (!d.exists()) d.mkdirs();
        File f = new File(getUserFile(dir, userId));
        if (f.exists()) return false;
        Files.write(f.toPath(), (userId + ":" + hashedPw + ":" + displayName).getBytes("UTF-8"));
        return true;
    }

    void overwriteUser(String dir, String userId, String hashedPw, String displayName) throws Exception {
        File f = new File(getUserFile(dir, userId));
        Files.write(f.toPath(), (userId + ":" + hashedPw + ":" + displayName).getBytes("UTF-8"));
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
        sess.setAttribute("displayName", user.length > 2 ? user[2] : userId);
        int timeoutMin = getSessionTimeoutMin(application);
        sess.setMaxInactiveInterval(timeoutMin * 60);
        out.print("{\"ok\":true,\"userId\":\"" + userId + "\",\"displayName\":\"" + (user.length > 2 ? user[2] : userId) + "\"}");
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
        boolean ok = saveUser(dataDir, userId, hashed, display);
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
            boolean isAdmin = "admin".equals(uid);
            out.print("{\"ok\":true,\"loggedIn\":true,\"userId\":\"" + uid + "\",\"displayName\":\"" + disp + "\",\"isAdmin\":" + isAdmin + "}");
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
        String hashed = sha256(chgUid + ":" + newPw);
        // 파일 덮어쓰기
        java.io.File f = new java.io.File(getUserFile(dataDir, chgUid));
        java.nio.file.Files.write(f.toPath(), (chgUid + ":" + hashed + ":" + display).getBytes("UTF-8"));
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
                    if (!first) userArr.append(",");
                    userArr.append("{\"userId\":\"").append(jsonEscAuth(uid2)).append("\",\"displayName\":\"").append(jsonEscAuth(disp2)).append("\"}");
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
        boolean ok = saveUser(dataDir, newId, hashed, newDisp);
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
        String disp2 = existing.length > 2 ? existing[2] : targetId;
        overwriteUser(dataDir, targetId, sha256(targetId + ":" + newPw), disp2);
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

    out.print("{\"ok\":false,\"error\":\"unknown action\"}");
%>
