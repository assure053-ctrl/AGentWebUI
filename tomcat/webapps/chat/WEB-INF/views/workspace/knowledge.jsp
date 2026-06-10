<%@ page contentType="text/html;charset=UTF-8" language="java" isELIgnored="true" %>
<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>지식기반 - Agent WebUI</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        <%@ include file="/WEB-INF/views/shared/sidebar-css.jspf" %>
        .main { flex: 1; display: flex; flex-direction: column; height: 100vh; overflow: hidden; background: #fff; }
        .page-header { padding: 28px 32px 0; border-bottom: 1px solid #f0f0f0; }
        .page-header-top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
        .page-header h1 { font-size: 20px; font-weight: 600; color: #111; margin: 0; }
        .page-tabs { display: flex; }
        .tab { padding: 8px 16px; font-size: 15px; font-weight: 500; color: #999; cursor: pointer; border-bottom: 2px solid transparent; }
        .tab.active { color: #111; border-bottom-color: #111; }
        .page-content { flex: 1; overflow-y: auto; padding: 24px 32px; }

        .toolbar { display: flex; align-items: center; gap: 10px; margin-bottom: 20px; flex-wrap: wrap; }
        .search-field-wrap { position: relative; flex: 1; min-width: 180px; }
        .search-field { width: 100%; height: 38px; border: 1px solid #e5e5e5; border-radius: 10px; padding: 0 12px 0 36px; font-size: 15px; color: #333; outline: none; }
        .search-field:focus { border-color: #ccc; }
        .search-field-icon { position: absolute; left: 11px; top: 50%; transform: translateY(-50%); color: #bbb; }
        .create-btn { display: flex; align-items: center; gap: 6px; padding: 9px 16px; border-radius: 10px; border: none; background: #111; color: #fff; font-size: 15px; font-weight: 500; cursor: pointer; white-space: nowrap; }
        .create-btn:hover { background: #333; }

        .kb-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px; }
        .kb-card { border: 1px solid #e5e5e5; border-radius: 14px; padding: 18px; background: #fff; transition: border-color 0.15s, box-shadow 0.15s; cursor: pointer; position: relative; }
        .kb-card:hover { border-color: #ccc; box-shadow: 0 2px 12px rgba(0,0,0,0.06); }
        .kb-icon { width: 42px; height: 42px; border-radius: 11px; background: linear-gradient(135deg, #10b981, #059669); display: flex; align-items: center; justify-content: center; margin-bottom: 12px; }
        .kb-name { font-size: 16px; font-weight: 600; color: #111; margin-bottom: 4px; word-break: break-all; }
        .kb-desc { font-size: 14px; color: #888; line-height: 1.5; min-height: 18px; }
        .kb-footer { margin-top: 12px; padding-top: 12px; border-top: 1px solid #f5f5f5; display: flex; justify-content: space-between; align-items: center; }
        .badges { display: flex; gap: 6px; }
        .badge { font-size: 13px; padding: 2px 8px; border-radius: 20px; background: #f0f0f0; color: #666; }
        .badge.green { background: #d1fae5; color: #065f46; }
        .kb-del { width: 28px; height: 28px; border-radius: 7px; border: 1px solid #eee; background: #fff; cursor: pointer; display: flex; align-items: center; justify-content: center; color: #999; }
        .kb-del:hover { background: #fef2f2; color: #dc2626; border-color: #fca5a5; }

        .empty-state { display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 70px 0; }
        .empty-icon { width: 60px; height: 60px; border-radius: 16px; background: #f5f5f5; display: flex; align-items: center; justify-content: center; margin-bottom: 16px; }
        .empty-title { font-size: 15px; font-weight: 500; color: #999; margin-bottom: 6px; }
        .empty-desc { font-size: 15px; color: #bbb; text-align: center; max-width: 320px; line-height: 1.6; }
        .loading { color: #bbb; font-size: 15px; padding: 30px 0; text-align: center; }
        .reindex-guide { display: flex; gap: 0; background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 12px; padding: 16px 20px; margin-bottom: 20px; }
        .guide-col { flex: 1; }
        .guide-divider { width: 1px; background: #e5e7eb; margin: 0 20px; }
        .guide-title { display: flex; align-items: center; gap: 6px; font-size: 14px; font-weight: 600; color: #374151; margin-bottom: 8px; }
        .guide-title.warn { color: #b45309; }
        .guide-list { margin: 0; padding: 0; list-style: none; }
        .guide-list li { font-size: 14px; color: #6b7280; padding: 2px 0 2px 14px; position: relative; }
        .guide-list li::before { content: "•"; position: absolute; left: 4px; color: #9ca3af; }
    </style>
</head>
<body style="display:flex; height:100vh; overflow:hidden;">

<%@ include file="/WEB-INF/views/shared/sidebar.jspf" %>

<div class="main">
    <div class="page-header">
        <div class="page-header-top">
            <h1>지식기반</h1>
        </div>
        <div class="page-tabs"><div class="tab active">전체</div></div>
    </div>
    <div class="page-content">
        <div class="toolbar">
            <div class="search-field-wrap">
                <svg class="search-field-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/>
                </svg>
                <input class="search-field" id="kbSearch" type="text" placeholder="지식기반 검색..." onInput="filterKB(this.value)"/>
            </div>
            <button class="create-btn" onclick="openCreate()">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M12 5v14M5 12h14"/></svg>
                지식기반 생성
            </button>
        </div>

        <div class="reindex-guide">
            <div class="guide-col">
                <div class="guide-title">
                    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
                    파일 재업로드로 가능
                </div>
                <ul class="guide-list">
                    <li>파일 내용이 바뀌었을 때</li>
                    <li>파싱 로직이 바뀌었을 때</li>
                    <li>재업로드 시 기존 청크 자동 삭제 후 재삽입</li>
                </ul>
            </div>
            <div class="guide-divider"></div>
            <div class="guide-col">
                <div class="guide-title warn">
                    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
                    별도 재색인 필요
                </div>
                <ul class="guide-list">
                    <li>임베딩 모델이 바뀌었을 때</li>
                    <li>청킹 방식이 크게 바뀌었을 때</li>
                    <li>벡터 테이블 차원이 바뀌었을 때</li>
                </ul>
            </div>
        </div>

        <div class="loading" id="loading">불러오는 중...</div>

        <div class="empty-state" id="emptyState" style="display:none;">
            <div class="empty-icon">
                <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#ccc" stroke-width="2">
                    <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>
                </svg>
            </div>
            <div class="empty-title">지식기반이 없습니다</div>
            <div class="empty-desc">문서를 업로드하면 KURE-v1 임베딩 모델로 벡터화되어 AI가 검색·참고할 수 있습니다.</div>
        </div>

        <div class="kb-grid" id="kbGrid"></div>
    </div>
</div>

<!-- 생성 모달 -->
<div class="modal-overlay" id="kbModal">
    <div class="modal">
        <div class="modal-head">
            <h2>지식기반 생성</h2>
            <button class="modal-close" onclick="closeModal()">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6 6 18M6 6l12 12"/></svg>
            </button>
        </div>
        <div class="modal-body">
            <div class="form-group">
                <label class="form-label">이름 *</label>
                <input class="form-input" id="kbName" type="text" placeholder="예: 회사규정"/>
                <div class="form-hint">컬렉션 이름으로 사용됩니다. (영문/숫자/한글)</div>
            </div>
            <div class="form-group">
                <label class="form-label">설명</label>
                <textarea class="form-textarea" id="kbDesc" placeholder="이 지식기반에 대한 설명"></textarea>
            </div>
        </div>
        <div class="modal-foot">
            <button class="btn-ghost" onclick="closeModal()">취소</button>
            <button class="btn-primary" id="createSubmit" onclick="createKB()">생성</button>
        </div>
    </div>
</div>

<script>
    var kbs = [];

    async function load() {
        showLoading();
        try {
            var res = await fetch('/chat/api/skb?action=list');
            var data = await res.json();
            kbs = data.collections || [];
            render();
        } catch(e) {
            document.getElementById('loading').textContent = '목록 로드 실패: ' + e.message;
        } finally {
            hideLoading();
        }
    }

    function render() {
        document.getElementById('loading').style.display = 'none';
        var grid = document.getElementById('kbGrid');
        var empty = document.getElementById('emptyState');
        if (kbs.length === 0) { empty.style.display = 'flex'; grid.style.display = 'none'; return; }
        empty.style.display = 'none'; grid.style.display = 'grid';
        grid.innerHTML = '';
        kbs.forEach(function(kb) {
            var card = document.createElement('div');
            card.className = 'kb-card';
            card.setAttribute('data-name', (kb.name + ' ' + (kb.desc||'')).toLowerCase());
            card.onclick = function(e) {
                if (e.target.closest('.kb-del')) return;
                location.href = '/chat/workspace/knowledge-detail?name=' + encodeURIComponent(kb.name);
            };
            card.innerHTML =
                '<div class="kb-icon"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg></div>' +
                '<div class="kb-name">' + kb.name + '</div>' +
                '<div class="kb-desc">' + (kb.desc || '<span style="color:#ccc;">설명 없음</span>') + '</div>' +
                '<div class="kb-footer"><div class="badges">' +
                '<span class="badge green">📄 ' + kb.files + '개 문서</span>' +
                '<span class="badge">' + kb.chunks + ' 청크</span>' +
                '</div>' +
                '<button class="kb-del" title="삭제" onclick="deleteKB(\'' + encodeURIComponent(kb.name) + '\')"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg></button>' +
                '</div>';
            grid.appendChild(card);
        });
    }

    function filterKB(q) {
        q = (q||'').toLowerCase();
        document.querySelectorAll('.kb-card').forEach(function(c){
            c.style.display = (!q || c.getAttribute('data-name').indexOf(q) >= 0) ? '' : 'none';
        });
    }

    function openCreate() { document.getElementById('kbModal').classList.add('open'); }
    function closeModal() { document.getElementById('kbModal').classList.remove('open'); }

    async function createKB() {
        var name = document.getElementById('kbName').value.trim();
        if (!name) { alert('이름을 입력하세요.'); return; }
        var desc = document.getElementById('kbDesc').value.trim();
        var btn = document.getElementById('createSubmit');
        btn.disabled = true; btn.textContent = '생성 중...';
        try {
            var url = '/chat/api/skb?action=create&name=' + encodeURIComponent(name) + '&desc=' + encodeURIComponent(desc);
            var res = await fetch(url);
            var data = await res.json();
            if (!data.ok) { alert('생성 실패: ' + (data.error||'')); btn.disabled=false; btn.textContent='생성'; return; }
            location.href = '/chat/workspace/knowledge-detail?name=' + encodeURIComponent(name);
        } catch(e) {
            alert('생성 실패: ' + e.message); btn.disabled=false; btn.textContent='생성';
        }
    }

    async function deleteKB(encName) {
        var name = decodeURIComponent(encName);
        if (!confirm('"' + name + '" 지식기반과 임베딩된 모든 청크를 삭제할까요?')) return;
        await fetch('/chat/api/skb?action=delete&name=' + encName);
        load();
    }

    document.getElementById('kbModal').addEventListener('click', function(e){ if (e.target === this) closeModal(); });

    load();
    initSidebar();
</script>
</body>
</html>
