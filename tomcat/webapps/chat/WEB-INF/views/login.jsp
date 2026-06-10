<%@ page contentType="text/html;charset=UTF-8" language="java" isELIgnored="true" %>
<%
    // 이미 로그인된 경우 홈으로
    HttpSession existSess = request.getSession(false);
    if (existSess != null && existSess.getAttribute("userId") != null) {
        response.sendRedirect(request.getContextPath() + "/home");
        return;
    }
%>
<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Agent WebUI - 로그인</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body { margin:0; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif; background:#f5f5f5; }
        .card { background:#fff; border-radius:16px; box-shadow:0 4px 24px rgba(0,0,0,0.08); padding:40px; width:100%; max-width:400px; }
        .logo-wrap { display:flex; align-items:center; gap:10px; justify-content:center; margin-bottom:28px; }
        .logo-icon { width:40px; height:40px; background:linear-gradient(135deg,#6366f1,#8b5cf6); border-radius:11px; display:flex; align-items:center; justify-content:center; color:#fff; font-size:18px; font-weight:700; }
        .logo-text { font-size:18px; font-weight:700; color:#111; }
        .form-group { margin-bottom:16px; }
        .form-label { display:block; font-size:13px; font-weight:500; color:#444; margin-bottom:6px; }
        .form-input { width:100%; height:44px; border:1px solid #e5e5e5; border-radius:10px; padding:0 14px; font-size:14px; color:#111; outline:none; box-sizing:border-box; transition:border-color 0.15s; }
        .form-input:focus { border-color:#6366f1; }
        .btn-main { width:100%; height:44px; border:none; border-radius:10px; background:#111; color:#fff; font-size:14px; font-weight:600; cursor:pointer; transition:background 0.15s; }
        .btn-main:hover { background:#333; }
        .btn-main:disabled { background:#ccc; cursor:not-allowed; }
        .err-msg { background:#fef2f2; border:1px solid #fca5a5; color:#dc2626; border-radius:8px; padding:10px 14px; font-size:13px; margin-bottom:16px; display:none; }
        .tab-row { display:flex; gap:0; margin-bottom:28px; border-bottom:1px solid #f0f0f0; }
        .tab { flex:1; padding:10px 0; text-align:center; font-size:14px; font-weight:500; color:#bbb; cursor:pointer; border-bottom:2px solid transparent; transition:all 0.15s; }
        .tab.active { color:#111; border-bottom-color:#111; }
        .divider { text-align:center; color:#ccc; font-size:12px; margin:16px 0; }
    </style>
</head>
<body style="display:flex; align-items:center; justify-content:center; min-height:100vh;">
<div class="card">
    <div class="logo-wrap">
        <div class="logo-icon">A</div>
        <div class="logo-text">Agent WebUI</div>
    </div>

    <div class="tab-row">
        <div class="tab active" id="tabLogin" onclick="switchTab('login')">로그인</div>
        <div class="tab" id="tabRegister" onclick="switchTab('register')">회원가입</div>
    </div>

    <div id="errMsg" class="err-msg"></div>

    <!-- 로그인 폼 -->
    <div id="formLogin">
        <div class="form-group">
            <label class="form-label">아이디</label>
            <input class="form-input" id="loginId" type="text" placeholder="아이디 입력"
                onKeyDown="if(event.key==='Enter') login()"/>
        </div>
        <div class="form-group">
            <label class="form-label">비밀번호</label>
            <input class="form-input" id="loginPw" type="password" placeholder="비밀번호 입력"
                onKeyDown="if(event.key==='Enter') login()"/>
        </div>
        <button class="btn-main" id="loginBtn" onclick="login()">로그인</button>
    </div>

    <!-- 회원가입 폼 -->
    <div id="formRegister" style="display:none;">
        <div class="form-group">
            <label class="form-label">아이디</label>
            <input class="form-input" id="regId" type="text" placeholder="영문/숫자/한글 (4자 이상)"/>
        </div>
        <div class="form-group">
            <label class="form-label">표시 이름</label>
            <input class="form-input" id="regName" type="text" placeholder="화면에 표시될 이름"/>
        </div>
        <div class="form-group">
            <label class="form-label">비밀번호</label>
            <input class="form-input" id="regPw" type="password" placeholder="4자 이상"
                onKeyDown="if(event.key==='Enter') register()"/>
        </div>
        <button class="btn-main" id="regBtn" onclick="register()">가입하기</button>
    </div>
</div>

<script>
    function switchTab(t) {
        document.getElementById('tabLogin').className = 'tab' + (t==='login' ? ' active':'');
        document.getElementById('tabRegister').className = 'tab' + (t==='register' ? ' active':'');
        document.getElementById('formLogin').style.display = t==='login' ? '' : 'none';
        document.getElementById('formRegister').style.display = t==='register' ? '' : 'none';
        hideErr();
    }
    function showErr(msg) {
        var e = document.getElementById('errMsg');
        e.textContent = msg; e.style.display = 'block';
    }
    function hideErr() { document.getElementById('errMsg').style.display = 'none'; }

    async function login() {
        var uid = document.getElementById('loginId').value.trim();
        var pw  = document.getElementById('loginPw').value;
        if (!uid || !pw) { showErr('아이디와 비밀번호를 입력하세요.'); return; }
        var btn = document.getElementById('loginBtn');
        btn.disabled = true; btn.textContent = '로그인 중...';
        try {
            var res = await fetch('/chat/api/auth?action=login', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'userId=' + encodeURIComponent(uid) + '&pw=' + encodeURIComponent(pw)
            });
            var data = await res.json();
            if (data.ok) { location.href = '/chat/home'; }
            else { showErr(data.error || '로그인 실패'); }
        } catch(e) { showErr('서버 오류: ' + e.message); }
        btn.disabled = false; btn.textContent = '로그인';
    }

    async function register() {
        var uid  = document.getElementById('regId').value.trim();
        var name = document.getElementById('regName').value.trim();
        var pw   = document.getElementById('regPw').value;
        if (!uid || uid.length < 4) { showErr('아이디는 4자 이상이어야 합니다.'); return; }
        if (!pw || pw.length < 4)   { showErr('비밀번호는 4자 이상이어야 합니다.'); return; }
        var btn = document.getElementById('regBtn');
        btn.disabled = true; btn.textContent = '가입 중...';
        try {
            var res = await fetch('/chat/api/auth?action=register', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'userId=' + encodeURIComponent(uid)
                    + '&pw=' + encodeURIComponent(pw)
                    + '&displayName=' + encodeURIComponent(name || uid)
            });
            var data = await res.json();
            if (data.ok) {
                // 가입 완료 → 자동 로그인
                document.getElementById('loginId').value = uid;
                document.getElementById('loginPw').value = pw;
                switchTab('login');
                await login();
            } else { showErr(data.error || '가입 실패'); }
        } catch(e) { showErr('서버 오류: ' + e.message); }
        btn.disabled = false; btn.textContent = '가입하기';
    }
</script>
</body>
</html>
