<%@ page contentType="text/html;charset=UTF-8" language="java" isELIgnored="true" %>
<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Agent WebUI</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        <%@ include file="/WEB-INF/views/shared/sidebar-css.jspf" %>

        .main { flex: 1; display: flex; flex-direction: column; height: 100dvh; overflow: hidden; }

        /* ── 헤더: chat.jsp와 동일 (좌측 정렬) ── */
        .main-header { height: 52px; display: flex; align-items: center; justify-content: flex-start; padding: 0 20px; border-bottom: 1px solid #f0f0f0; flex-shrink: 0; position: relative; }
        .model-selector-wrap { position: relative; }
        .model-selector { display: flex; align-items: center; gap: 6px; padding: 6px 14px; border-radius: 10px; border: 1px solid #e5e5e5; background: #fff; cursor: pointer; font-size: 16px; font-weight: 500; color: #111; transition: background 0.15s; min-width: 220px; justify-content: space-between; }
        .model-selector:hover { background: #f5f5f5; }
        .model-dropdown { position: absolute; top: calc(100% + 6px); left: 0; background: #fff; border: 1px solid #e5e5e5; border-radius: 12px; box-shadow: 0 4px 20px rgba(0,0,0,0.1); z-index: 100; overflow: hidden; min-width: 300px; max-height: 320px; overflow-y: auto; display: none; }
        .model-dropdown.open { display: block; }
        .model-option { padding: 10px 14px; font-size: 16px; color: #222; cursor: pointer; display: flex; align-items: center; gap: 8px; transition: background 0.12s; }
        .model-option:hover { background: #f5f5f5; }
        .model-option.selected { background: #f0f0f0; font-weight: 500; }
        .model-tag { font-size: 10px; color: #999; background: #f0f0f0; border-radius: 4px; padding: 1px 6px; margin-left: auto; flex-shrink: 0; }
        .model-check { width: 14px; height: 14px; flex-shrink: 0; color: #6366f1; display: none; }
        .model-option.selected .model-check { display: block; }

        /* ── 바디 ── */
        .chat-body { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 32px 16px; }
        .greeting h1 { font-size: 26px; font-weight: 600; color: #111; margin: 0 0 6px; text-align: center; }
        .greeting p  { font-size: 16px; color: #999; margin: 0 0 28px; text-align: center; }

        /* ── 입력창: chat.jsp와 동일 ── */
        .input-wrap { width: 100%; max-width: 860px; }
        .input-box { border: 1px solid #e0e0e0; border-radius: 16px; background: #fff; box-shadow: 0 2px 12px rgba(0,0,0,0.06); transition: box-shadow 0.2s, border-color 0.2s; }
        .input-box:focus-within { border-color: #bbb; box-shadow: 0 4px 20px rgba(0,0,0,0.1); }
        .input-textarea { width: 100%; min-height: 56px; max-height: 200px; resize: none; border: none; outline: none; padding: 16px 16px 4px; font-size: 15px; color: #111; background: transparent; font-family: inherit; line-height: 1.5; display: block; }
        .input-textarea::placeholder { color: #bbb; }
        .input-actions { display: flex; align-items: center; justify-content: space-between; padding: 6px 10px 10px; }
        .input-left-actions { display: flex; gap: 2px; }
        .action-btn { width: 32px; height: 32px; border-radius: 8px; border: none; background: transparent; cursor: pointer; display: flex; align-items: center; justify-content: center; color: #aaa; transition: background 0.15s, color 0.15s; }
        .action-btn:hover { background: #f0f0f0; color: #555; }
        .websearch-btn { display: flex; align-items: center; gap: 4px; height: 32px; padding: 0 10px; border-radius: 8px; border: 1px solid #e5e5e5; background: transparent; cursor: pointer; color: #999; font-size: 12px; transition: background 0.15s, color 0.15s, border-color 0.15s; }
        .websearch-btn:hover { background: #f4f4f8; color: #555; }
        .websearch-btn.active { background: #eaf0ff; border-color: #b9ccff; color: #2563eb; }
        .websearch-btn.active svg { stroke: #2563eb; }
        .send-btn { width: 34px; height: 34px; border-radius: 9px; border: none; background: #000; cursor: pointer; display: flex; align-items: center; justify-content: center; color: #fff; transition: background 0.15s; }
        .send-btn:hover { background: #333; }
        .send-btn:disabled { background: #e0e0e0; cursor: not-allowed; }
        .input-footer { text-align: center; font-size: 13px; color: #ccc; margin-top: 8px; }

        ::-webkit-scrollbar { width: 4px; }
        ::-webkit-scrollbar-track { background: transparent; }
        ::-webkit-scrollbar-thumb { background: #e0e0e0; border-radius: 2px; }
    </style>
</head>
<body style="display:flex; height:100dvh; overflow:hidden; background:#fff;">

<%@ include file="/WEB-INF/views/shared/sidebar.jspf" %>

<div class="main">
    <header class="main-header">
        <div class="model-selector-wrap">
            <button class="model-selector" id="modelBtn" onclick="toggleDropdown()">
                <div style="display:flex;align-items:center;gap:6px;">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/></svg>
                    <span id="selectedModelName">모델 불러오는 중...</span>
                </div>
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="m6 9 6 6 6-6"/></svg>
            </button>
            <div class="model-dropdown" id="modelDropdown"></div>
        </div>
    </header>

    <div class="chat-body">
        <div class="greeting">
            <h1>무엇을 도와드릴까요?</h1>
            <p>모델을 선택하고 대화를 시작하세요</p>
        </div>
        <div class="input-wrap">
            <div class="input-box">
                <textarea class="input-textarea" id="msgInput"
                    placeholder="Agent WebUI에게 메시지 보내기"
                    onInput="this.style.height='auto';this.style.height=Math.min(this.scrollHeight,200)+'px';toggleSend()"
                    onKeyDown="if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();sendMessage();}"></textarea>
                <div class="input-actions">
                    <div class="input-left-actions">
                        <button class="action-btn" title="파일 첨부">
                            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg>
                        </button>
                        <button class="action-btn" title="음성 입력">
                            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/></svg>
                        </button>
                        <button class="websearch-btn" id="webSearchBtn" title="웹검색 포함" onclick="toggleWebSearch()">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>
                            웹검색
                        </button>
                    </div>
                    <button class="send-btn" id="sendBtn" onclick="sendMessage()" disabled>
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M2 21L23 12 2 3v7l15 2-15 2v7z"/></svg>
                    </button>
                </div>
            </div>
            <div class="input-footer">Agent WebUI는 실수를 할 수 있습니다. 중요한 정보는 확인하세요.</div>
        </div>
    </div>
</div>

<script>
    var selectedModel = '';
    var selectedPresetId = '';
    var webSearchOn = false;
    var customModels = [];

    // ── 프리셋 서버 로드 ──────────────────────────────────────
    async function loadPresetsFromServer() {
        try {
            var res = await fetch('/chat/api/presets?action=list', { cache: 'no-store' });
            var data = await res.json();
            customModels = data.presets || [];
        } catch(e) { customModels = []; }
    }

    // ── 웹검색 토글 (모델별 기억) ─────────────────────────────
    function currentModelKey() {
        return selectedPresetId ? ('preset:' + selectedPresetId) : ('base:' + selectedModel);
    }
    function getWebSearchMap() {
        try { return JSON.parse(localStorage.getItem('webSearchByModel') || '{}'); } catch(e) { return {}; }
    }
    function updateWebSearchBtn() {
        webSearchOn = !!getWebSearchMap()[currentModelKey()];
        document.getElementById('webSearchBtn').classList.toggle('active', webSearchOn);
    }
    function toggleWebSearch() {
        webSearchOn = !webSearchOn;
        var map = getWebSearchMap();
        map[currentModelKey()] = webSearchOn;
        localStorage.setItem('webSearchByModel', JSON.stringify(map));
        updateWebSearchBtn();
    }

    // ── 드롭다운 ────────────────────────────────────────────
    function makeCheck() {
        var c = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        c.setAttribute('class', 'model-check'); c.setAttribute('viewBox', '0 0 24 24');
        c.setAttribute('fill', 'none'); c.setAttribute('stroke', 'currentColor'); c.setAttribute('stroke-width', '2.5');
        c.innerHTML = '<path d="M20 6L9 17l-5-5"/>'; return c;
    }
    function groupLabel(text) {
        var d = document.createElement('div'); d.textContent = text;
        d.style.cssText = 'font-size:10px;font-weight:600;color:#bbb;padding:8px 14px 4px;text-transform:uppercase;letter-spacing:0.05em;';
        return d;
    }

    async function loadModels() {
        try {
            var dropdown = document.getElementById('modelDropdown');
            dropdown.innerHTML = '';
            var firstAction = null;

            if (customModels.length > 0) {
                customModels.forEach(function(p) {
                    var div = document.createElement('div'); div.className = 'model-option';
                    div.appendChild(makeCheck());
                    var s = document.createElement('span'); s.style.flex='1'; s.textContent=p.name; div.appendChild(s);
                    div.onclick = (function(preset, el){ return function(){ selectPreset(preset, el); }; })(p, div);
                    dropdown.appendChild(div);
                    if (!firstAction) firstAction = (function(preset, el){ return function(){ selectPreset(preset, el, true); }; })(p, div);
                });
            }
            if (!firstAction) { document.getElementById('selectedModelName').textContent = '커스텀 모델이 없습니다'; return; }
            firstAction();
        } catch(e) { document.getElementById('selectedModelName').textContent = '모델 로드 실패'; }
    }

    function markSel(el) {
        document.querySelectorAll('.model-option').forEach(function(o){ o.classList.remove('selected'); });
        if (el) el.classList.add('selected');
    }
    function selectBase(name, el, silent) {
        selectedModel = name; selectedPresetId = '';
        document.getElementById('selectedModelName').textContent = name;
        markSel(el); updateWebSearchBtn();
        if (!silent) toggleDropdown();
    }
    function selectPreset(preset, el, silent) {
        selectedModel = preset.base; selectedPresetId = preset.id;
        document.getElementById('selectedModelName').textContent = preset.name;
        markSel(el); updateWebSearchBtn();
        if (!silent) toggleDropdown();
    }

    function toggleDropdown() { document.getElementById('modelDropdown').classList.toggle('open'); }
    document.addEventListener('click', function(e) {
        if (!e.target.closest('.model-selector-wrap')) document.getElementById('modelDropdown').classList.remove('open');
    });

    function toggleSend() { document.getElementById('sendBtn').disabled = !document.getElementById('msgInput').value.trim(); }

    function sendMessage() {
        var text = document.getElementById('msgInput').value.trim();
        if (!text || !selectedModel) return;
        sessionStorage.setItem('pendingMsg', text);
        if (selectedPresetId) sessionStorage.setItem('selectedPreset', selectedPresetId);
        else sessionStorage.setItem('selectedModel', selectedModel);
        if (webSearchOn) sessionStorage.setItem('webSearchPending', currentModelKey());
        location.href = '/chat/chat';
    }

    (async function(){ await loadPresetsFromServer(); await loadModels(); })();
    initSidebar();
</script>
</body>
</html>
