<%@ page contentType="text/html;charset=UTF-8" language="java" isELIgnored="true" %>
<%
    // 브라우저가 옛 화면/JS 를 캐싱해 수정이 반영 안 되는 문제 방지 (항상 최신 제공)
    response.setHeader("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0");
    response.setHeader("Pragma", "no-cache");
    response.setDateHeader("Expires", 0);

    // 세션에서 사용자 정보 읽기
    String _chatUserId   = (session.getAttribute("userId")      != null) ? (String)session.getAttribute("userId")      : "";
    String _chatUserDisp = (session.getAttribute("displayName") != null) ? (String)session.getAttribute("displayName") : _chatUserId;
    boolean _isAdmin = "admin".equals(_chatUserId);
%>
<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Agent WebUI</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        <%@ include file="/WEB-INF/views/shared/sidebar-css.jspf" %>

        .main { flex: 1; display: flex; flex-direction: column; height: 100dvh; overflow: hidden; background: #fff; }
        .main-header { height: 52px; display: flex; align-items: center; justify-content: flex-start; padding: 0 20px; border-bottom: 1px solid #f0f0f0; flex-shrink: 0; position: relative; }

        .model-selector-wrap { position: relative; }
        .model-selector { display: flex; align-items: center; gap: 6px; padding: 6px 14px; border-radius: 10px; border: 1px solid #e5e5e5; background: #fff; cursor: pointer; font-size: 16px; font-weight: 500; color: #111; transition: background 0.15s; min-width: 220px; justify-content: space-between; }
        .model-selector:hover { background: #f5f5f5; }
        .model-dropdown { position: absolute; top: calc(100% + 6px); left: 0; background: #fff; border: 1px solid #e5e5e5; border-radius: 12px; box-shadow: 0 4px 20px rgba(0,0,0,0.1); z-index: 100; overflow: hidden; min-width: 300px; max-height: 320px; overflow-y: auto; display: none; }
        .model-default-btn { width: 16px; height: 16px; flex-shrink: 0; border: 1.5px solid #ccc; border-radius: 3px; background: #fff; cursor: pointer; display: flex; align-items: center; justify-content: center; transition: border-color 0.15s, background 0.15s; margin-left: 4px; }
        .model-default-btn.active { border-color: #6366f1; background: #6366f1; }
        .model-default-btn svg { display: none; }
        .model-default-btn.active svg { display: block; }
        .model-dropdown.open { display: block; }
        .model-option { padding: 10px 14px; font-size: 16px; color: #222; cursor: pointer; display: flex; align-items: center; gap: 8px; transition: background 0.12s; }
        .model-option:hover { background: #f5f5f5; }
        .model-option.selected { background: #f0f0f0; font-weight: 500; }
        .model-tag { font-size: 10px; color: #999; background: #f0f0f0; border-radius: 4px; padding: 1px 6px; margin-left: auto; flex-shrink: 0; }
        .model-check { width: 14px; height: 14px; flex-shrink: 0; color: #6366f1; display: none; }
        .model-option.selected .model-check { display: block; }

        .messages-area { flex: 1; overflow-y: auto; padding: 28px 0; display: flex; flex-direction: column; gap: 0; align-items: center; }
        .message-row { width: 100%; max-width: 1100px; padding: 12px 32px; display: flex; gap: 14px; }
        .message-row.user { flex-direction: row-reverse; }
        .message-row:hover { background: #fafafa; }
        .avatar { width: 32px; height: 32px; border-radius: 50%; flex-shrink: 0; display: flex; align-items: center; justify-content: center; font-size: 13px; font-weight: 700; }
        .avatar.ai { background: linear-gradient(135deg, #6366f1, #8b5cf6); color: #fff; }
        .avatar.user { background: #111; color: #fff; }
        .bubble-wrap { flex: 1; min-width: 0; }
        .bubble-name { font-size: 15px; color: #999; margin-bottom: 5px; font-weight: 500; }
        .bubble.ai { font-size: 15px; color: #111; line-height: 1.8; }
        .bubble.user { background: #f3f3f3; border-radius: 16px 16px 4px 16px; padding: 11px 18px; font-size: 15px; color: #111; line-height: 1.65; display: inline-block; max-width: 100%; }
        .thinking { display: flex; gap: 4px; align-items: center; padding: 6px 0; }
        .dot { width: 7px; height: 7px; border-radius: 50%; background: #ccc; animation: bounce 1.2s infinite; }
        .dot:nth-child(2) { animation-delay: 0.2s; }
        .dot:nth-child(3) { animation-delay: 0.4s; }
        @keyframes bounce { 0%,60%,100%{transform:translateY(0)} 30%{transform:translateY(-5px)} }

        .input-section { flex-shrink: 0; padding: 0 24px 20px; display: flex; justify-content: center; }
        .input-wrap { width: 100%; max-width: 1100px; }
        .infer-time { font-size: 11px; color: #bbb; margin-top: 5px; font-family: monospace; }
        .kb-origin { margin: 4px 0 10px; border: 1px solid #e6e9f0; background: #f8f9fc; border-radius: 8px; padding: 8px 12px; }
        .kb-origin-label { font-size: 11px; font-weight: 600; color: #7a86a8; margin-bottom: 5px; display: flex; align-items: center; gap: 4px; }
        .kb-origin-body { font-size: 13px; color: #3a3a3a; white-space: pre-wrap; word-break: break-word; line-height: 1.55; }
        .source-bar { font-size: 11px; color: #999; margin-top: 6px; display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
        .source-chip { background: #f5f5f5; border: 1px solid #e8e8e8; border-radius: 4px; padding: 1px 7px; color: #888; font-size: 11px; }
        .suggest-area { margin-top: 10px; display: flex; flex-direction: column; gap: 4px; border-top: 1px solid #f0f0f0; padding-top: 8px; }
        .suggest-label { font-size: 11px; color: #aaa; margin-bottom: 2px; }
        .suggest-btn { text-align: left; background: #fafafa; border: 1px solid #ebebeb; border-radius: 8px; padding: 6px 12px; font-size: 13px; color: #555; cursor: pointer; transition: background 0.15s, border-color 0.15s; }
        .suggest-btn:hover { background: #f0f0ff; border-color: #c7c7f5; color: #333; }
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
        .input-footer { text-align: center; font-size: 14px; color: #ccc; margin-top: 8px; }

        pre { background: #f6f6f6; border: 1px solid #ebebeb; border-radius: 8px; padding: 14px; overflow-x: auto; font-size: 15px; line-height: 1.5; margin: 8px 0; }
        code { font-family: 'Menlo', 'Monaco', 'Courier New', monospace; }

        ::-webkit-scrollbar { width: 4px; }
        ::-webkit-scrollbar-track { background: transparent; }
        ::-webkit-scrollbar-thumb { background: #e0e0e0; border-radius: 2px; }
    </style>
</head>
<body style="display:flex; height:100dvh; overflow:hidden;">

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

    <div class="messages-area" id="messages"></div>

    <div class="input-section">
        <div class="input-wrap">
            <div class="input-box">
                <!-- 첨부파일 칩 영역 -->
                <div id="attachChips" style="display:none;flex-wrap:wrap;gap:6px;padding:8px 4px 4px;"></div>
                <input type="file" id="fileInput" multiple style="display:none;"
                       accept=".txt,.md,.csv,.json,.log,.xml,.html,.htm,.js,.ts,.py,.java,.c,.cpp,.h,.css,.yml,.yaml,.ini,.sh,.sql,.tsv"
                       onchange="handleFileSelect(this.files)"/>
                <textarea class="input-textarea" id="msgInput"
                    placeholder="Agent WebUI에게 메시지 보내기"
                    onInput="this.style.height='auto';this.style.height=Math.min(this.scrollHeight,200)+'px';toggleSend()"
                    onKeyDown="if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();sendMessage();}"></textarea>
                <div class="input-actions">
                    <div class="input-left-actions">
                        <button class="action-btn" title="파일 첨부 (텍스트 파일)" onclick="document.getElementById('fileInput').click()">
                            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg>
                        </button>
                        <button class="action-btn" title="음성 입력">
                            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/></svg>
                        </button>
                        <button class="websearch-btn" id="webSearchBtn" title="이 모델에서 웹검색 포함 (켜면 지식기반 다음 우선순위로 웹 검색 결과를 참조)" onclick="toggleWebSearch()">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>
                            웹검색
                        </button>
                    </div>
                    <button class="send-btn" id="sendBtn" onclick="sendMessage()" disabled>
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M2 21L23 12 2 3v7l15 2-15 2v7z"/></svg>
                    </button>
                    <style>
                        .send-btn { transition: background 0.15s, transform 0.1s; }
                        .send-btn:active { transform: scale(0.92); }
                        .send-btn.stop { background: #e55 !important; }
                    </style>
                </div>
            </div>
            <div class="input-footer">Agent WebUI는 실수를 할 수 있습니다. 중요한 정보는 확인하세요.</div>
        </div>
    </div>
</div>

<script>
    var chatHistory = [];
    var selectedModel = '';          // 실제 Ollama 베이스 모델명
    var activePreset = null;         // 선택된 커스텀 프리셋 (없으면 null)
    var presetKbContent = '';        // 프리셋에 연결된 지식기반 텍스트 (캐시)
    var isStreaming = false;
    var currentAbortController = null; // 스트리밍 중단용
    var webSearchOn = false;          // 현재 모델의 웹검색 토글 상태
    var currentChatId = '';          // 현재 대화 id
    var SESSION_USER_ID = '<%= _chatUserId %>';  // 서버 세션에서 주입
    var IS_ADMIN = <%= _isAdmin %>;

    // ── 파일 첨부 ──────────────────────────────────────────────
    var pendingAttachments = [];        // {name, content}
    var ATTACH_MAX_CHARS = 100000;      // 파일당 최대 글자수 (프롬프트 과대 방지)

    function handleFileSelect(files) {
        if (!files || !files.length) return;
        Array.prototype.forEach.call(files, function(file) {
            var reader = new FileReader();
            reader.onload = function(e) {
                var content = String(e.target.result || '');
                var truncated = false;
                if (content.length > ATTACH_MAX_CHARS) {
                    content = content.slice(0, ATTACH_MAX_CHARS);
                    truncated = true;
                }
                pendingAttachments.push({ name: file.name, content: content, truncated: truncated });
                renderAttachChips();
                toggleSend();
            };
            reader.onerror = function() {
                alert('파일을 읽을 수 없습니다: ' + file.name);
            };
            reader.readAsText(file);
        });
        // 같은 파일 다시 선택 가능하도록 초기화
        document.getElementById('fileInput').value = '';
    }

    function renderAttachChips() {
        var box = document.getElementById('attachChips');
        if (!pendingAttachments.length) { box.style.display = 'none'; box.innerHTML = ''; return; }
        box.style.display = 'flex';
        box.innerHTML = '';
        pendingAttachments.forEach(function(att, idx) {
            var chip = document.createElement('div');
            chip.style.cssText = 'display:flex;align-items:center;gap:6px;background:#eef2ff;border:1px solid #c7d2fe;'
                + 'border-radius:8px;padding:4px 8px;font-size:12px;color:#3730a3;max-width:240px;';
            var label = document.createElement('span');
            label.style.cssText = 'overflow:hidden;text-overflow:ellipsis;white-space:nowrap;';
            label.textContent = '📎 ' + att.name + (att.truncated ? ' (일부)' : '');
            var rm = document.createElement('span');
            rm.textContent = '×';
            rm.style.cssText = 'cursor:pointer;font-weight:700;flex-shrink:0;';
            rm.onclick = function() { pendingAttachments.splice(idx, 1); renderAttachChips(); toggleSend(); };
            chip.appendChild(label); chip.appendChild(rm);
            box.appendChild(chip);
        });
    }

    // 기본 모델 저장/로드 (localStorage)
    var DEFAULT_MODEL_KEY = 'defaultModel';
    var DEFAULT_PRESET_KEY = 'defaultPreset';
    function getDefaultModel() { return localStorage.getItem(DEFAULT_MODEL_KEY) || ''; }
    function getDefaultPreset() { return localStorage.getItem(DEFAULT_PRESET_KEY) || ''; }
    function setDefaultModel(name) { localStorage.setItem(DEFAULT_MODEL_KEY, name); localStorage.removeItem(DEFAULT_PRESET_KEY); }
    function setDefaultPreset(id) { localStorage.setItem(DEFAULT_PRESET_KEY, id); localStorage.removeItem(DEFAULT_MODEL_KEY); }
    function clearDefault() { localStorage.removeItem(DEFAULT_MODEL_KEY); localStorage.removeItem(DEFAULT_PRESET_KEY); }

    // 새 채팅: 현재 모델을 sessionStorage에 저장 후 이동
    function newChatKeepModel() {
        if (activePreset) sessionStorage.setItem('selectedPreset', activePreset.id);
        else if (selectedModel) sessionStorage.setItem('selectedModel', selectedModel);
        location.href = '/chat/chat?new=1';
    }
    var RAG_DEFAULT_TEMPLATE = '아래 [참고 문서]들을 빠짐없이 모두 읽고, 질문에서 요청한 모든 항목에 대해 답하세요.\n'
        + '참고 문서에 해당 내용이 있으면 반드시 포함해야 합니다. "관련 내용이 없습니다"는 문서를 전부 확인한 후에만 사용하세요.\n\n'
        + '[참고 문서]\n{{context}}';

    // ─── 메모리 + 캐시 ────────────────────────────────────────────
    async function memoryGetContext(query) {
        try {
            var res = await fetch('/chat/api/memory?action=context&userId='
                + encodeURIComponent(SESSION_USER_ID)
                + '&query=' + encodeURIComponent(query), { cache: 'no-store' });
            var data = await res.json();
            return (data.ok && data.context) ? data.context : '';
        } catch(e) { return ''; }
    }

    async function cacheCheck(question) {
        try {
            var res = await fetch('/chat/api/memory?action=cache-check&userId='
                + encodeURIComponent(SESSION_USER_ID)
                + '&question=' + encodeURIComponent(question), { cache: 'no-store' });
            var data = await res.json();
            return (data.ok && data.hit) ? data : null;
        } catch(e) { return null; }
    }

    function cacheSave(question, answer) {
        fetch('/chat/api/memory?action=cache-save&userId=' + encodeURIComponent(SESSION_USER_ID), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'cache-save', question: question, answer: answer })
        }).catch(function(){});
    }

    function memoryUpdate(messages) {
        if (!messages || messages.length < 2) return;
        fetch('/chat/api/memory?action=update&userId=' + encodeURIComponent(SESSION_USER_ID), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'update', messages: messages })
        }).catch(function(){});
    }
    var ragTemplate = RAG_DEFAULT_TEMPLATE;  // 서버 설정에서 로드됨
    var webSearchEngine = '';  // 웹검색 엔진 (설정에서 로드)

    // ─── 채팅 내역: 서버 저장/조회 ─────────────────────────
    async function serverGetChats() {
        try {
            var res = await fetch('/chat/api/chat-store?action=list', { cache: 'no-store' });
            var data = await res.json();
            return data.chats || [];
        } catch(e) { return []; }
    }

    async function serverSaveChat(obj) {
        try {
            await fetch('/chat/api/chat-store?action=save', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(obj)
            });
        } catch(e) {}
    }

    async function serverDeleteChat(chatId) {
        try {
            await fetch('/chat/api/chat-store?action=delete&chatId=' + encodeURIComponent(chatId),
                { method: 'POST', cache: 'no-store' });
        } catch(e) {}
    }

    // 현재 대화를 서버에 저장
    async function persistChat() {
        if (!chatHistory || chatHistory.length === 0) return;
        var title = '새 채팅';
        for (var i = 0; i < chatHistory.length; i++) {
            if (chatHistory[i].role === 'user') { title = chatHistory[i].content.slice(0, 40); break; }
        }
        var obj = {
            id: currentChatId,
            title: title,
            messages: chatHistory,
            presetId: activePreset ? activePreset.id : '',
            modelName: selectedModel,
            updated: Date.now()
        };
        await serverSaveChat(obj);
        if (typeof renderHistory === 'function') renderHistory();
    }

    // 저장된 대화 복원. 반환값: 마지막 메시지가 user이면 해당 텍스트, 아니면 null
    function restoreChat(chat) {
        currentChatId = chat.id;
        chatHistory = (chat.messages || []).slice();
        if (chat.presetId && applyPresetById(chat.presetId)) { /* preset 적용됨 */ }
        else if (chat.modelName) applyModelByName(chat.modelName);
        var area = document.getElementById('messages');
        area.innerHTML = '';
        chatHistory.forEach(function(m) {
            if (m.role === 'user') addMessage(m.content, 'user');
            else if (m.role === 'assistant') renderAiMessage(m);
        });
        scrollBottom();
        // 페이지 이탈로 AI 응답이 중단된 경우 자동 재개
        var last = chatHistory[chatHistory.length - 1];
        return (last && last.role === 'user') ? last.content : null;
    }

    // 환영 메시지 표시 (빈 대화)
    function showWelcome() {
        var area = document.getElementById('messages');
        area.innerHTML =
            '<div class="message-row"><div class="avatar ai">AI</div>' +
            '<div class="bubble-wrap"><div class="bubble-name">Agent WebUI</div>' +
            '<div class="bubble ai">안녕하세요! 모델을 선택하고 대화를 시작하세요.</div></div></div>';
    }

    // 완성된 AI 메시지 렌더 (복원용 + 스트리밍 후 재렌더 공용)
    function renderAiMessage(msgOrText) {
        var text, kb, srcs;
        if (typeof msgOrText === 'object' && msgOrText !== null) {
            text = msgOrText.content || '';
            kb   = msgOrText.kbContent || '';
            srcs = msgOrText.sources   || [];
        } else {
            text = msgOrText || '';
            kb   = '';
            srcs = [];
        }
        var area = document.getElementById('messages');
        var row = document.createElement('div');
        row.className = 'message-row';
        var av = document.createElement('div');
        av.className = 'avatar ai';
        av.textContent = 'AI';
        var wrap = document.createElement('div');
        wrap.className = 'bubble-wrap';
        var nm = document.createElement('div');
        nm.className = 'bubble-name';
        nm.textContent = activePreset ? activePreset.name : (selectedModel || 'AI');
        wrap.appendChild(nm);
        // 지식기반 원문 복원 (비활성화)
        /*
        if (kb) {
            var kbBox = document.createElement('div');
            kbBox.className = 'kb-origin';
            var kbLabel = document.createElement('div');
            kbLabel.className = 'kb-origin-label';
            kbLabel.textContent = '📄 지식기반 원문';
            var kbBody = document.createElement('div');
            kbBody.className = 'kb-origin-body';
            kbBody.textContent = kb;
            kbBox.appendChild(kbLabel);
            kbBox.appendChild(kbBody);
            wrap.appendChild(kbBox);
        }
        */
        // 추천질문 파싱 후 본문과 분리
        var parsed = parseSuggests(text);
        var bub = document.createElement('div');
        bub.className = 'bubble ai';
        bub.style.whiteSpace = 'pre-wrap';
        bub.style.wordBreak = 'break-word';
        bub.textContent = parsed.displayText;
        wrap.appendChild(bub);
        // 출처
        if (srcs && srcs.length > 0) {
            var srcBar = document.createElement('div');
            srcBar.className = 'source-bar';
            var srcLabel = document.createElement('span');
            srcLabel.style.cssText = 'color:#bbb;margin-right:2px;';
            srcLabel.textContent = '출처:';
            srcBar.appendChild(srcLabel);
            srcs.forEach(function(s) {
                var chip = document.createElement('span');
                chip.className = 'source-chip';
                chip.textContent = s;
                srcBar.appendChild(chip);
            });
            wrap.appendChild(srcBar);
        }
        // 추천질문 버튼
        renderSuggestBox(wrap, parsed.suggests);
        row.appendChild(av);
        row.appendChild(wrap);
        area.appendChild(row);
    }

    var customModels = [];
    var kbList = [];
    async function loadPresetsFromServer() {
        try {
            var res = await fetch('/chat/api/presets?action=list', { cache: 'no-store' });
            var data = await res.json();
            customModels = data.presets || [];
        } catch(e) { customModels = []; }
    }

    function makeCheck() {
        var check = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        check.setAttribute('class', 'model-check');
        check.setAttribute('viewBox', '0 0 24 24');
        check.setAttribute('fill', 'none');
        check.setAttribute('stroke', 'currentColor');
        check.setAttribute('stroke-width', '2.5');
        check.innerHTML = '<path d="M20 6L9 17l-5-5"/>';
        return check;
    }
    function groupLabel(text) {
        var d = document.createElement('div');
        d.textContent = text;
        d.style.cssText = 'font-size:10px;font-weight:600;color:#bbb;padding:8px 14px 4px;text-transform:uppercase;letter-spacing:0.05em;';
        return d;
    }
    function makeDefaultBtn(isPreset, id) {
        var btn = document.createElement('button');
        btn.className = 'model-default-btn' + ((isPreset ? getDefaultPreset() === id : getDefaultModel() === id) ? ' active' : '');
        btn.title = '기본 모델로 설정';
        var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svg.setAttribute('width', '10'); svg.setAttribute('height', '10');
        svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('fill', 'none');
        svg.setAttribute('stroke', '#fff'); svg.setAttribute('stroke-width', '3');
        svg.innerHTML = '<path d="M20 6L9 17l-5-5"/>';
        btn.appendChild(svg);
        btn.onclick = function(e) {
            e.stopPropagation();
            var isActive = btn.classList.contains('active');
            document.querySelectorAll('.model-default-btn').forEach(function(b){ b.classList.remove('active'); });
            if (isActive) { clearDefault(); }
            else { btn.classList.add('active'); isPreset ? setDefaultPreset(id) : setDefaultModel(id); }
        };
        return btn;
    }

    async function loadModels() {
        try {
            var dropdown = document.getElementById('modelDropdown');
            dropdown.innerHTML = '';
            var firstEl = null, firstAction = null;

            if (customModels.length > 0) {
                customModels.forEach(function(p) {
                    var div = document.createElement('div');
                    div.className = 'model-option';
                    div.appendChild(makeCheck());
                    var nameSpan = document.createElement('span');
                    nameSpan.style.flex = '1';
                    nameSpan.textContent = p.name;
                    div.appendChild(nameSpan);
                    div.appendChild(makeDefaultBtn(true, p.id));
                    div.onclick = (function(preset, el){ return function(){ selectPreset(preset, el); }; })(p, div);
                    dropdown.appendChild(div);
                    if (!firstEl) { firstEl = div; firstAction = (function(preset, el){ return function(){ selectPreset(preset, el, true); }; })(p, div); }
                });
            }

            if (!firstEl) { document.getElementById('selectedModelName').textContent = '커스텀 모델이 없습니다'; return; }
            var defPreset = getDefaultPreset();
            if (defPreset && applyPresetById(defPreset)) { /* 기본 프리셋 적용 */ }
            else firstAction();
        } catch(e) {
            document.getElementById('selectedModelName').textContent = '모델 로드 실패';
        }
    }

    function markSelected(el) {
        document.querySelectorAll('.model-option').forEach(function(o){ o.classList.remove('selected'); });
        if (el) el.classList.add('selected');
    }

    function setDisplayName(name) {
        document.getElementById('selectedModelName').textContent = name;
        var aiName = document.getElementById('aiName');
        if (aiName) aiName.textContent = name;
    }

    // ── 웹검색 토글 (모델별로 on/off 기억) ──────────────────────
    function currentModelKey() {
        return activePreset ? ('preset:' + (activePreset.id || activePreset.name))
                            : ('base:' + (selectedModel || ''));
    }
    function getWebSearchMap() {
        try { return JSON.parse(localStorage.getItem('webSearchByModel') || '{}'); }
        catch(e) { return {}; }
    }
    function updateWebSearchBtn() {
        var map = getWebSearchMap();
        webSearchOn = !!map[currentModelKey()];
        var btn = document.getElementById('webSearchBtn');
        if (btn) btn.classList.toggle('active', webSearchOn);
    }
    function toggleWebSearch() {
        webSearchOn = !webSearchOn;
        var map = getWebSearchMap();
        map[currentModelKey()] = webSearchOn;
        localStorage.setItem('webSearchByModel', JSON.stringify(map));
        updateWebSearchBtn();
    }

    // ── 추천질문 파싱/렌더 (스트리밍·캐시 양쪽에서 공용) ──────────
    function parseSuggests(text) {
        var suggests = [];
        var displayText = text;

        // 💡 이모지 위치를 직접 찾는다 (정규식 포맷 의존 제거)
        var emojiIdx = text.indexOf('💡');
        if (emojiIdx === -1) return { displayText: displayText, suggests: suggests };

        // 💡 앞의 구분선(---) 또는 빈줄까지 포함해서 잘라낼 위치 계산
        var cutIdx = emojiIdx;
        var before = text.slice(0, emojiIdx);
        // 바로 앞에 ---나 공백 줄이 있으면 그 시작 위치부터 제거
        var sepMatch = before.match(/\n[ \t]*[-─—*]{2,}[ \t]*\n?$|\n{2,}$/);
        if (sepMatch) cutIdx = emojiIdx - sepMatch[0].length;

        displayText = text.slice(0, cutIdx).trimEnd();

        // 💡 줄의 첫 줄바꿈 이후 내용을 질문 목록으로 파싱
        var afterEmoji = text.slice(emojiIdx);
        var firstNL = afterEmoji.indexOf('\n');
        if (firstNL === -1) return { displayText: displayText, suggests: suggests };

        afterEmoji.slice(firstNL + 1).split('\n').forEach(function(line) {
            var trimmed = line.trim();
            if (!trimmed) return;
            // 번호(1. 1)) · 대시(-) · 별표(*) · 불릿(•·)
            var m = trimmed.match(/^(?:\d+[.)\-]|[-*•·])\s*(.+)/);
            if (m && m[1].trim()) {
                suggests.push(m[1].trim());
            } else if (trimmed.length > 4 && !trimmed.startsWith('💡') && !trimmed.startsWith('[')) {
                // 불릿 없는 평문 줄도 수용
                suggests.push(trimmed);
            }
        });

        return { displayText: displayText, suggests: suggests };
    }
    function renderSuggestBox(wrap, suggests) {
        if (!wrap || !suggests || suggests.length === 0) return;
        var sa = document.createElement('div');
        sa.className = 'suggest-area';
        var sl = document.createElement('div');
        sl.className = 'suggest-label';
        sl.textContent = '💡 추천질문';
        sa.appendChild(sl);
        suggests.forEach(function(q) {
            var btn = document.createElement('button');
            btn.className = 'suggest-btn';
            btn.type = 'button';
            btn.textContent = q;
            // dispatchEvent 방식 제거 → 직접 sendMessage(q) 호출
            btn.addEventListener('click', function(e) {
                e.preventDefault();
                e.stopPropagation();
                sendMessage(q);  // q를 직접 전달
            });
            sa.appendChild(btn);
        });
        wrap.appendChild(sa);
    }

    // 베이스 모델 선택 (프리셋 없음)
    function selectBase(name, el, silent) {
        selectedModel = name;
        activePreset = null;
        presetKbContent = '';
        setDisplayName(name);
        markSelected(el);
        updateWebSearchBtn();
        if (!silent) toggleDropdown();
    }

    // 커스텀 프리셋 선택 (지식기반은 메시지 전송 시 벡터 검색으로 주입)
    function selectPreset(preset, el, silent) {
        selectedModel = preset.base;
        activePreset = preset;
        presetKbContent = '';
        setDisplayName(preset.name);
        markSelected(el);
        updateWebSearchBtn();
        if (!silent) toggleDropdown();
    }

    // 외부(워크스페이스)에서 넘어온 프리셋 적용
    function applyPresetById(id) {
        var p = customModels.find(function(x){ return x.id === id; });
        if (!p) return false;
        var opts = document.querySelectorAll('.model-option');
        // 프리셋은 항상 첫 그룹에 순서대로 → 인덱스로 매칭
        var idx = customModels.findIndex(function(x){ return x.id === id; });
        selectPreset(p, opts[idx], true);
        return true;
    }
    function applyModelByName(name) {
        var opts = document.querySelectorAll('.model-option');
        for (var i = 0; i < opts.length; i++) {
            var span = opts[i].querySelector('span');
            if (span && span.textContent === name && opts[i].querySelector('.model-tag') &&
                opts[i].querySelector('.model-tag').textContent !== '커스텀') {
                selectBase(name, opts[i], true);
                return true;
            }
        }
        return false;
    }

    function toggleDropdown() { document.getElementById('modelDropdown').classList.toggle('open'); }
    document.addEventListener('click', function(e) {
        if (!e.target.closest('.model-selector-wrap')) document.getElementById('modelDropdown').classList.remove('open');
    });

    var SEND_ICON = '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M2 21L23 12 2 3v7l15 2-15 2v7z"/></svg>';
    var STOP_ICON = '<svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor"><rect x="4" y="4" width="16" height="16" rx="2"/></svg>';
    function toggleSend() {
        var btn = document.getElementById('sendBtn');
        if (isStreaming) {
            // 스트리밍 중: 정지 버튼으로 변경 (항상 활성)
            btn.innerHTML = STOP_ICON;
            btn.style.background = '#e55';
            btn.disabled = false;
            btn.onclick = stopStreaming;
        } else {
            // 대기 중: 전송 버튼으로 복원
            btn.innerHTML = SEND_ICON;
            btn.style.background = '';
            // 텍스트가 있거나 첨부파일이 있으면 전송 가능
            btn.disabled = !document.getElementById('msgInput').value.trim()
                           && pendingAttachments.length === 0;
            btn.onclick = function(){ sendMessage(); };
        }
    }
    function stopStreaming() {
        if (currentAbortController) {
            currentAbortController.abort();
            currentAbortController = null;
        }
    }

    // AI 스트리밍 응답을 처리하는 핵심 함수 (sendMessage와 재개 모두에서 사용)
    async function callAI(userText, skipCache) {
        isStreaming = true;
        var _aiStartTime = Date.now();
        toggleSend();
        try {

        // ── 1) 캐시 체크 ──────────────────────────────────────────
        if (!skipCache) {
            var cached = await cacheCheck(userText);
            if (cached) {
                // 캐시 히트: 즉시 표시
                var area = document.getElementById('messages');
                var row = document.createElement('div');
                row.className = 'message-row';
                var av = document.createElement('div');
                av.className = 'avatar ai'; av.textContent = 'AI';
                var wrap = document.createElement('div');
                wrap.className = 'bubble-wrap';
                var nm = document.createElement('div');
                nm.className = 'bubble-name';
                nm.textContent = (activePreset ? activePreset.name : (selectedModel || 'AI'))
                    + ' · 🗂 캐시';
                var bub = document.createElement('div');
                bub.className = 'bubble ai';
                bub.style.whiteSpace = 'pre-wrap';
                bub.style.wordBreak = 'break-word';
                // 캐시 답변도 추천질문을 파싱해 본문에서 분리하고 버튼으로 렌더
                var cparsed = parseSuggests(cached.answer || '');
                bub.textContent = cparsed.displayText;
                wrap.appendChild(nm); wrap.appendChild(bub);
                renderSuggestBox(wrap, cparsed.suggests);
                row.appendChild(av); row.appendChild(wrap);
                area.appendChild(row);
                scrollBottom();
                chatHistory.push({ role: 'assistant', content: cached.answer });
                isStreaming = false; toggleSend();
                persistChat();
                return;
            }
        }

        var area = document.getElementById('messages');
        var aiRow = document.createElement('div');
        aiRow.className = 'message-row';
        var aiAv = document.createElement('div');
        aiAv.className = 'avatar ai';
        aiAv.textContent = 'AI';
        var wrap = document.createElement('div');
        wrap.className = 'bubble-wrap';
        var nm = document.createElement('div');
        nm.className = 'bubble-name';
        nm.textContent = activePreset ? activePreset.name : (selectedModel || 'AI');
        var thinking = document.createElement('div');
        thinking.className = 'thinking';
        thinking.innerHTML = '<div class="dot"></div><div class="dot"></div><div class="dot"></div>';
        wrap.appendChild(nm);
        wrap.appendChild(thinking);
        aiRow.appendChild(aiAv);
        aiRow.appendChild(wrap);
        area.appendChild(aiRow);
        scrollBottom();

        var fullText = '';
        var textDiv = null;

        // ── 2) 병렬로 메모리 + 지식기반(UI표시용+모델주입용) + 웹검색 ──
        var ragSources = [];
        var ragDisplayContext = '';   // 📄 원문 박스 표시용 (top=2, 필터 적용)
        var ragModelContext   = '';   // 모델 시스템 프롬프트 주입용 (top=10, raw)

        var [memContext, ragPair, webContext] = await Promise.all([
            memoryGetContext(userText),
            (async function() {
                if (activePreset && activePreset.knowledge && activePreset.knowledge.length > 0) {
                    var kbName = encodeURIComponent(activePreset.knowledge.join(','));
                    var kbQuery = encodeURIComponent(userText);
                    try {
                        // 표시용: top=2, 필터 적용(점수/갭/정확일치) → 화면에 1~2개 깔끔하게
                        // 모델용: top=10, raw(순수 코사인 유사도, 필터 없음) → 풍부한 컨텍스트
                        var [dres, mres] = await Promise.all([
                            fetch('/chat/api/skb?action=search&name=' + kbName + '&query=' + kbQuery + '&top=2'),
                            fetch('/chat/api/skb?action=search&name=' + kbName + '&query=' + kbQuery + '&top=5&raw=1')
                        ]);
                        var [ddata, mdata] = await Promise.all([dres.json(), mres.json()]);
                        // 출처: 실제 모델이 사용한 context(top=10) 기준으로 표시 (답변-출처 일치)
                        if (mdata.ok && mdata.sources) ragSources = mdata.sources;
                        else if (ddata.ok && ddata.sources) ragSources = ddata.sources;
                        var displayCtx = (ddata.ok && ddata.context) ? ddata.context : '';
                        var modelCtx   = (mdata.ok && mdata.context) ? mdata.context : '';
                        // 표시용 필터가 전부 탈락시켰으면 모델용 1위 청크를 표시로 폴백
                        if (!displayCtx && modelCtx) {
                            displayCtx = modelCtx.split('\n\n')[0] || '';
                        }
                        return { display: displayCtx, model: modelCtx };
                    } catch(e) { return { display: '', model: '' }; }
                }
                return { display: '', model: '' };
            })(),
            (async function() {
                if (!webSearchOn) return '';
                try {
                    var wres = await fetch('/chat/api/websearch?q=' + encodeURIComponent(userText));
                    var wdata = await wres.json();
                    return (wdata.ok && wdata.result) ? wdata.result : '';
                } catch(e) { return ''; }
            })()
        ]);
        ragDisplayContext = ragPair.display;
        ragModelContext   = ragPair.model;

        // ── 디버그 로그 (브라우저 콘솔 F12에서 확인) ──────────────────
        console.group('[RAG DEBUG] 질의: ' + userText.slice(0, 40));
        console.log('preset:', activePreset ? activePreset.name : '없음(베이스모델)');
        console.log('KB 지정:', activePreset && activePreset.knowledge ? activePreset.knowledge : '없음');
        console.log('표시용(display) 길이:', ragDisplayContext.length, ragDisplayContext ? '✅ 있음' : '❌ 없음');
        console.log('모델주입용(model) 길이:', ragModelContext.length, ragModelContext ? '✅ 있음' : '❌ 없음');
        console.groupEnd();

        // ── 📄 지식기반 원문 박스: UI 표시용(top=2 필터) (비활성화) ──────────────
        /*
        if (ragDisplayContext) {
            var kbBox = document.createElement('div');
            kbBox.className = 'kb-origin';
            var kbLabel = document.createElement('div');
            kbLabel.className = 'kb-origin-label';
            kbLabel.textContent = '📄 지식기반 원문';
            var kbBody = document.createElement('div');
            kbBody.className = 'kb-origin-body';
            kbBody.textContent = ragDisplayContext;
            kbBox.appendChild(kbLabel);
            kbBox.appendChild(kbBody);
            wrap.insertBefore(kbBox, thinking);
            scrollBottom();
        }
        */

        // ── 3) 시스템 프롬프트 구성 ──────────────────────────────
        var msgs = [];
        var systemContent = '';
        if (activePreset && activePreset.system) systemContent += activePreset.system;

        // 메모리 컨텍스트 주입 (요약 + 관련 과거 발화)
        if (memContext) {
            systemContent += (systemContent ? '\n\n' : '')
                + '[사용자 기억]\n' + memContext;
        }

        // ── 지식기반(RAG) + 웹검색 통합 주입 ──────────────────────────────────
        var ragContext = ragModelContext || ragDisplayContext;
        if (ragContext && webContext) {
            // 두 소스 모두 있을 때: 통합 지시문으로 묶어 모델이 둘 다 참조하도록
            systemContent += (systemContent ? '\n\n' : '')
                + '아래 [참고 문서]와 [웹 검색 결과]를 함께 참고해 답변하세요.\n'
                + '[참고 문서]는 내부 지식기반 문서이고, [웹 검색 결과]는 방금 수행한 실시간 검색입니다.\n'
                + '[참고 문서]에 원하는 정보가 없으면 반드시 [웹 검색 결과]를 활용하세요.\n'
                + '두 소스 모두에 없을 때만 "정보 없음"이라고 하세요.\n'
                + '"실시간 검색은 할 수 없다" 같은 거절은 절대 하지 마세요.\n\n'
                + '[참고 문서]\n' + ragContext + '\n\n'
                + '[웹 검색 결과]\n' + webContext;
        } else if (ragContext) {
            var tmpl = ragTemplate || RAG_DEFAULT_TEMPLATE;
            var ragPrompt = tmpl.includes('{{context}}')
                ? tmpl.replace('{{context}}', ragContext)
                : tmpl + '\n\n' + ragContext;
            systemContent += (systemContent ? '\n\n' : '') + ragPrompt;
        } else if (webContext) {
            systemContent += (systemContent ? '\n\n' : '')
                + '아래는 방금 수행한 실시간 웹 검색 결과입니다. '
                + '이 내용을 사실로 신뢰해 답변에 활용하세요. '
                + '"실시간 검색은 할 수 없다" 같은 거절은 하지 마세요.\n'
                + '[웹 검색 결과]\n' + webContext;
        }
        // ── 추천질문 지시: RAG 유무와 무관하게 항상 추가 ──────────
        // (ragTemplate 안에 이미 있으면 중복 방지)
        if (!systemContent.includes('💡')) {
            systemContent += (systemContent ? '\n\n' : '')
                + '답변 마지막에 반드시 아래 형식으로 관련 추천질문 3개를 추가하세요.\n'
                + '💡 추천질문\n- 추천질문1\n- 추천질문2\n- 추천질문3';
        }
        if (systemContent) msgs.push({ role: 'system', content: systemContent });
        for (var h = 0; h < chatHistory.length; h++) msgs.push(chatHistory[h]);

        var body = { model: selectedModel, messages: msgs, stream: true };
        if (activePreset) {
            body.options = {
                temperature: activePreset.temperature,
                top_p: activePreset.topP,
                top_k: activePreset.topK,
                repeat_penalty: activePreset.repeat,
                num_ctx: activePreset.numCtx
            };
        }

        currentAbortController = new AbortController();
        try {
            var res = await fetch('/chat/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
                signal: currentAbortController.signal
            });
            var reader = res.body.getReader();
            var decoder = new TextDecoder();

            while (true) {
                var chunk = await reader.read();
                if (chunk.done) break;
                var lines = decoder.decode(chunk.value, { stream: true }).split('\n');
                for (var i = 0; i < lines.length; i++) {
                    var line = lines[i];
                    if (!line.startsWith('data: ')) continue;
                    var raw = line.slice(6).trim();
                    if (raw === '[DONE]') break;
                    try {
                        var json = JSON.parse(raw);
                        var delta = (json.message && json.message.content) ? json.message.content : '';
                        if (delta) {
                            if (thinking.parentNode) {
                                thinking.remove();
                                textDiv = document.createElement('div');
                                textDiv.className = 'bubble ai';
                                textDiv.style.whiteSpace = 'pre-wrap';
                                textDiv.style.wordBreak = 'break-word';
                                wrap.appendChild(textDiv);
                            }
                            fullText += delta;
                            textDiv.textContent = fullText;
                            scrollBottom();
                        }
                        if (json.done) chatHistory.push({ role: 'assistant', content: fullText, kbContent: ragDisplayContext, sources: ragSources });
                    } catch(e) {}
                }
            }
        } catch(e) {
            if (e.name === 'AbortError') {
                // 사용자가 중단한 경우 — 지금까지 생성된 내용 그대로 유지
                if (thinking.parentNode) thinking.remove();
                if (fullText && textDiv) {
                    var stopMark = document.createElement('span');
                    stopMark.style.cssText = 'font-size:11px;color:#bbb;margin-left:6px;';
                    stopMark.textContent = '■ 중단됨';
                    textDiv.appendChild(stopMark);
                }
            } else {
                if (thinking.parentNode) thinking.remove();
                var errDiv = document.createElement('div');
                errDiv.className = 'bubble ai';
                errDiv.style.color = '#e55';
                errDiv.textContent = '오류: ' + e.message;
                wrap.appendChild(errDiv);
            }
        } finally {
            currentAbortController = null;
        }

        if (thinking.parentNode) {
            thinking.remove();
            var emptyDiv = document.createElement('div');
            emptyDiv.className = 'bubble ai';
            emptyDiv.style.color = '#aaa';
            emptyDiv.textContent = '응답이 없습니다.';
            wrap.appendChild(emptyDiv);
        }

        scrollBottom();

        // 응답을 대화 기록에 반영 (done 플래그 누락 대비)
        var lastMsg = chatHistory[chatHistory.length - 1];
        if (fullText && (!lastMsg || lastMsg.role !== 'assistant')) {
            chatHistory.push({ role: 'assistant', content: fullText, kbContent: ragDisplayContext, sources: ragSources });
        }
        persistChat();

        // ── 추천질문 블록 파싱 & 본문에서 제거 (공용 함수) ──────────
        var parsed = parseSuggests(fullText);
        var displayText = parsed.displayText;
        var suggests = parsed.suggests;
        console.group('[SUGGEST DEBUG]');
        console.log('fullText 끝 100자:', fullText.slice(-100));
        console.log('💡 포함 여부:', fullText.includes('💡'));
        console.log('파싱된 추천질문:', suggests);
        console.groupEnd();
        if (textDiv && displayText !== fullText) textDiv.textContent = displayText;

        // ── 출처 + 추천질문 렌더링 ────────────────────────────────
        if (fullText && wrap) {
            // 관리자: 추론 소요 시간 표시
            if (IS_ADMIN) {
                var elapsed = ((Date.now() - _aiStartTime) / 1000).toFixed(2);
                var timeDiv = document.createElement('div');
                timeDiv.className = 'infer-time';
                timeDiv.textContent = '⏱ ' + elapsed + 's';
                wrap.appendChild(timeDiv);
            }
            // 출처 표시
            if (ragSources && ragSources.length > 0) {
                var srcBar = document.createElement('div');
                srcBar.className = 'source-bar';
                var srcLabel = document.createElement('span');
                srcLabel.style.cssText = 'color:#bbb;margin-right:2px;';
                srcLabel.textContent = '출처:';
                srcBar.appendChild(srcLabel);
                ragSources.forEach(function(s) {
                    var chip = document.createElement('span');
                    chip.className = 'source-chip';
                    chip.textContent = s;
                    srcBar.appendChild(chip);
                });
                wrap.appendChild(srcBar);
            }
            // 추천질문 버튼 렌더링 (공용 함수)
            renderSuggestBox(wrap, suggests);
        }

        // ── 4) 백그라운드: 캐시 저장 + 메모리 업데이트 ──────────
        if (fullText) {
            cacheSave(userText, fullText);
            memoryUpdate(chatHistory.slice(-10)); // 최근 10개 메시지로 요약
        }
        } finally {
            // 정상/return/예외 어떤 경로로 끝나도 입력 잠금을 반드시 해제
            // (이게 안 풀리면 이후 추천질문 클릭·타이핑이 모두 막힘)
            isStreaming = false;
            toggleSend();
        }
    }

    // forceText: 추천질문 버튼 등에서 직접 텍스트를 넘길 때 사용
    async function sendMessage(forceText) {
        var input = document.getElementById('msgInput');
        var text = (typeof forceText === 'string' ? forceText : input.value).trim();
        var atts = pendingAttachments.slice();
        // 텍스트도 첨부도 없으면 무시
        if ((!text && atts.length === 0) || isStreaming || !selectedModel) return;

        if (!currentChatId) currentChatId = 'c' + Date.now();
        // 환영 메시지 제거 (첫 메시지 시)
        if (chatHistory.length === 0) document.getElementById('messages').innerHTML = '';

        // 화면 표시용: 타이핑한 텍스트 + 첨부 파일명
        var displayText = text;
        if (atts.length) {
            var names = atts.map(function(a){ return '📎 ' + a.name; }).join('\n');
            displayText = text ? (text + '\n' + names) : names;
        }
        // 모델 주입용: 텍스트 + 첨부 파일 내용 (chatHistory 에 저장되어 모델이 참조)
        var modelText = text;
        if (atts.length) {
            var attBlock = atts.map(function(a){
                return '[첨부파일: ' + a.name + ']\n```\n' + a.content + '\n```';
            }).join('\n\n');
            modelText = text ? (text + '\n\n' + attBlock) : attBlock;
        }

        addMessage(displayText, 'user');
        chatHistory.push({ role: 'user', content: modelText });
        persistChat();
        input.value = '';
        input.style.height = 'auto';
        // 첨부 비우기
        pendingAttachments = [];
        renderAttachChips();
        toggleSend();

        // 검색/캐시/메모리 쿼리는 타이핑한 텍스트만 사용 (파일 내용 제외).
        // 텍스트가 없으면 첫 첨부 파일명을 쿼리로 사용.
        await callAI(text || (atts.length ? atts[0].name : ''));
    }

    function addMessage(text, role) {
        var area = document.getElementById('messages');
        var row = document.createElement('div');
        row.className = 'message-row' + (role === 'user' ? ' user' : '');
        var av = document.createElement('div');
        av.className = 'avatar ' + role;
        av.textContent = role === 'user' ? '나' : 'AI';
        var wrap = document.createElement('div');
        wrap.className = 'bubble-wrap';
        var bub = document.createElement('div');
        bub.className = 'bubble ' + role;
        bub.style.whiteSpace = 'pre-wrap';
        bub.style.wordBreak = 'break-word';
        bub.textContent = text;
        wrap.appendChild(bub);
        row.appendChild(av);
        row.appendChild(wrap);
        area.appendChild(row);
        scrollBottom();
    }

    function scrollBottom() {
        var area = document.getElementById('messages');
        area.scrollTop = area.scrollHeight;
    }

    async function loadRagTemplate() {
        try {
            var res = await fetch('/chat/api/settings?action=get&_=' + Date.now());
            var data = await res.json();
            if (data.settings && data.settings.ragTemplate) {
                ragTemplate = data.settings.ragTemplate;
            }
            if (data.settings && data.settings.webSearchEngine) {
                webSearchEngine = data.settings.webSearchEngine;
            }
        } catch(e) {}
    }

    async function init() {
        await Promise.all([loadPresetsFromServer(), loadRagTemplate()]);
        await loadModels();

        var params = new URLSearchParams(location.search);
        var pendingMsg = sessionStorage.getItem('pendingMsg');
        var forceNew = params.get('new') === '1' || !!pendingMsg;
        var loadId = params.get('id');

        // 홈/워크스페이스에서 넘어온 모델·프리셋 선택 적용
        var savedPreset = sessionStorage.getItem('selectedPreset');
        var savedModel = sessionStorage.getItem('selectedModel');
        if (savedPreset) { applyPresetById(savedPreset); sessionStorage.removeItem('selectedPreset'); }
        else if (savedModel) { applyModelByName(savedModel); sessionStorage.removeItem('selectedModel'); }

        // 서버에서 채팅 목록 로드
        var serverChats = await serverGetChats();

        var resumeText = null;
        if (forceNew) {
            currentChatId = 'c' + SESSION_USER_ID + '_' + Date.now();
            chatHistory = [];
            showWelcome();
        } else if (loadId) {
            var chat = serverChats.find(function(c){ return c.id === loadId; });
            if (chat) resumeText = restoreChat(chat);
            else { currentChatId = 'c' + SESSION_USER_ID + '_' + Date.now(); chatHistory = []; showWelcome(); }
        } else {
            // 기본: 가장 최근 대화 복원
            var recent = serverChats.filter(function(c){ return c.messages && c.messages.length > 0; })
                                    .sort(function(a,b){ return (b.updated||0) - (a.updated||0); });
            if (recent.length > 0) resumeText = restoreChat(recent[0]);
            else { currentChatId = 'c' + SESSION_USER_ID + '_' + Date.now(); chatHistory = []; showWelcome(); }
        }

        if (pendingMsg) {
            sessionStorage.removeItem('pendingMsg');
            document.getElementById('msgInput').value = pendingMsg;
            setTimeout(function(){ sendMessage(); }, 300);
        } else if (resumeText) {
            // 이전에 페이지를 벗어나 AI 응답이 끊긴 경우 자동 재개
            setTimeout(function(){ callAI(resumeText); }, 300);
        }
    }

    init();
    initSidebar();
</script>
</body>
</html>
