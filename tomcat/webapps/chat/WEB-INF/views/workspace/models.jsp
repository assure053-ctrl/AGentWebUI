<%@ page contentType="text/html;charset=UTF-8" language="java" isELIgnored="true" %>
<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>모델 - Agent WebUI</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        <%@ include file="/WEB-INF/views/shared/sidebar-css.jspf" %>
        .main { flex: 1; display: flex; flex-direction: column; height: 100vh; overflow: hidden; background: #fff; }
        .page-header { padding: 28px 32px 0; border-bottom: 1px solid #f0f0f0; }
        .page-header-top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
        .page-header h1 { font-size: 20px; font-weight: 600; color: #111; margin: 0; }
        .page-tabs { display: flex; gap: 0; }
        .tab { padding: 8px 16px; font-size: 15px; font-weight: 500; color: #999; cursor: pointer; border-bottom: 2px solid transparent; transition: color 0.15s, border-color 0.15s; }
        .tab.active { color: #111; border-bottom-color: #111; }
        .tab:hover { color: #555; }
        .page-content { flex: 1; overflow-y: auto; padding: 24px 32px; }

        .toolbar { display: flex; align-items: center; gap: 10px; margin-bottom: 20px; flex-wrap: wrap; }
        .search-field-wrap { position: relative; flex: 1; min-width: 180px; }
        .search-field { width: 100%; height: 38px; border: 1px solid #e5e5e5; border-radius: 10px; padding: 0 12px 0 36px; font-size: 15px; color: #333; outline: none; }
        .search-field:focus { border-color: #ccc; }
        .search-field-icon { position: absolute; left: 11px; top: 50%; transform: translateY(-50%); color: #bbb; }
        .create-btn { display: flex; align-items: center; gap: 6px; padding: 9px 16px; border-radius: 10px; border: none; background: #111; color: #fff; font-size: 15px; font-weight: 500; cursor: pointer; transition: background 0.15s; white-space: nowrap; }
        .create-btn:hover { background: #333; }

        .section-title { font-size: 15px; font-weight: 600; color: #888; margin: 4px 0 12px; }
        .model-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; margin-bottom: 28px; }
        .model-card { border: 1px solid #e5e5e5; border-radius: 14px; padding: 18px; background: #fff; transition: border-color 0.15s, box-shadow 0.15s; position: relative; }
        .model-card:hover { border-color: #ccc; box-shadow: 0 2px 12px rgba(0,0,0,0.06); }
        .model-card-header { display: flex; align-items: flex-start; gap: 12px; margin-bottom: 10px; }
        .model-icon { width: 42px; height: 42px; border-radius: 11px; background: linear-gradient(135deg, #6366f1, #8b5cf6); display: flex; align-items: center; justify-content: center; color: #fff; font-size: 18px; flex-shrink: 0; }
        .model-name { font-size: 16px; font-weight: 600; color: #111; line-height: 1.3; word-break: break-all; }
        .model-base { font-size: 14px; color: #999; margin-top: 2px; }
        .model-desc { font-size: 14px; color: #777; line-height: 1.5; margin: 8px 0; min-height: 18px; }
        .model-badges { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 8px; }
        .badge { font-size: 13px; padding: 2px 8px; border-radius: 20px; background: #f0f0f0; color: #666; font-weight: 500; }
        .badge.blue { background: #dbeafe; color: #1e40af; }
        .badge.purple { background: #ede9fe; color: #5b21b6; }
        .badge.green { background: #d1fae5; color: #065f46; }
        .model-card-footer { margin-top: 12px; padding-top: 12px; border-top: 1px solid #f5f5f5; display: flex; justify-content: space-between; align-items: center; gap: 8px; }
        .card-actions { display: flex; gap: 4px; }
        .card-act-btn { width: 30px; height: 30px; border-radius: 8px; border: 1px solid #eee; background: #fff; cursor: pointer; display: flex; align-items: center; justify-content: center; color: #888; transition: all 0.15s; }
        .card-act-btn:hover { background: #f5f5f5; color: #333; }
        .card-act-btn.danger:hover { background: #fef2f2; color: #dc2626; border-color: #fca5a5; }
        .use-btn { padding: 6px 14px; border-radius: 8px; border: none; background: #f0f0f0; font-size: 14px; font-weight: 500; color: #333; cursor: pointer; transition: background 0.15s; }
        .use-btn:hover { background: #e5e5e5; }
        .adv-toggle { font-size: 14px; color: #6366f1; cursor: pointer; margin: 4px 0 14px; display: inline-flex; align-items: center; gap: 4px; user-select: none; }
        .adv-section { display: none; }
        .adv-section.open { display: block; }
        .empty-hint { color: #bbb; font-size: 15px; padding: 16px 0; grid-column: 1/-1; }

        .loading-dots { display: flex; gap: 5px; align-items: center; padding: 16px 0; grid-column: 1/-1; }
        .loading-dots .dot { width: 7px; height: 7px; border-radius: 50%; background: #ccc; animation: dotBounce 1.2s infinite; }
        .loading-dots .dot:nth-child(2) { animation-delay: 0.2s; }
        .loading-dots .dot:nth-child(3) { animation-delay: 0.4s; }
        @keyframes dotBounce { 0%,60%,100%{ transform:translateY(0); } 30%{ transform:translateY(-6px); } }
    </style>
</head>
<body style="display:flex; height:100vh; overflow:hidden;">

<%@ include file="/WEB-INF/views/shared/sidebar.jspf" %>

<div class="main">
    <div class="page-header">
        <div class="page-header-top">
            <h1>모델</h1>
        </div>
        <div class="page-tabs">
            <div class="tab active">전체</div>
        </div>
    </div>
    <div class="page-content">
        <div class="toolbar">
            <div class="search-field-wrap">
                <svg class="search-field-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/>
                </svg>
                <input class="search-field" id="modelSearch" type="text" placeholder="모델 검색..." onInput="filterAll(this.value)"/>
            </div>
            <button class="create-btn" onclick="openCreate()">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M12 5v14M5 12h14"/></svg>
                모델 생성
            </button>
        </div>

        <!-- 커스텀 모델 -->
        <div class="section-title">내 모델 (커스텀)</div>
        <div class="model-grid" id="customGrid">
            <div class="loading-dots"><div class="dot"></div><div class="dot"></div><div class="dot"></div></div>
        </div>

        <!-- 베이스 모델 -->
        <div class="section-title">베이스 모델 (Ollama)</div>
        <div class="model-grid" id="baseGrid">
            <div class="loading-dots"><div class="dot"></div><div class="dot"></div><div class="dot"></div></div>
        </div>
    </div>
</div>

<!-- 모델 생성/편집 모달 -->
<div class="modal-overlay" id="modelModal">
    <div class="modal">
        <div class="modal-head">
            <h2 id="modalTitle">모델 생성</h2>
            <button class="modal-close" onclick="closeModal()">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6 6 18M6 6l12 12"/></svg>
            </button>
        </div>
        <div class="modal-body">
            <input type="hidden" id="editId"/>
            <div class="form-group">
                <label class="form-label">모델 이름 *</label>
                <input class="form-input" id="fName" type="text" placeholder="예: 나의 비서"/>
            </div>
            <div class="form-group">
                <label class="form-label">베이스 모델 *</label>
                <select class="form-select" id="fBase"></select>
                <div class="form-hint">이 모델을 기반으로 동작합니다.</div>
            </div>
            <div class="form-group">
                <label class="form-label">설명</label>
                <input class="form-input" id="fDesc" type="text" placeholder="이 모델에 대한 간단한 설명"/>
            </div>
            <div class="form-group">
                <label class="form-label">시스템 프롬프트</label>
                <textarea class="form-textarea" id="fSystem"
                    style="min-height:200px; resize:vertical;"
                    placeholder="모델의 역할과 행동을 지정하세요.&#10;예: 당신은 친절한 한국어 비서입니다. 항상 존댓말을 사용하세요."></textarea>
                <div class="form-hint">모델이 항상 따르는 기본 지침입니다. 역할·말투·제한사항 등을 지정하세요.</div>
            </div>
            <div class="form-group">
                <label class="form-label">지식기반 연결</label>
                <div class="chip-select" id="fKnowledge"></div>
                <div class="form-hint">선택한 지식기반의 문서가 대화 컨텍스트에 포함됩니다.</div>
            </div>

            <div class="adv-toggle" onclick="toggleAdv()">
                <svg id="advArrow" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="m9 18 6-6-6-6"/></svg>
                고급 파라미터
            </div>
            <div class="adv-section" id="advSection">
                <div class="form-group">
                    <label class="form-label">Temperature <span class="form-hint" style="margin:0;">(창의성)</span></label>
                    <div class="range-row">
                        <input type="range" id="fTemp" min="0" max="2" step="0.1" value="0.8" oninput="document.getElementById('vTemp').textContent=this.value"/>
                        <span class="range-val" id="vTemp">0.8</span>
                    </div>
                </div>
                <div class="form-group">
                    <label class="form-label">Top P</label>
                    <div class="range-row">
                        <input type="range" id="fTopP" min="0" max="1" step="0.05" value="0.9" oninput="document.getElementById('vTopP').textContent=this.value"/>
                        <span class="range-val" id="vTopP">0.9</span>
                    </div>
                </div>
                <div class="form-group">
                    <label class="form-label">Top K</label>
                    <div class="range-row">
                        <input type="range" id="fTopK" min="0" max="100" step="1" value="40" oninput="document.getElementById('vTopK').textContent=this.value"/>
                        <span class="range-val" id="vTopK">40</span>
                    </div>
                </div>
                <div class="form-group">
                    <label class="form-label">Repeat Penalty</label>
                    <div class="range-row">
                        <input type="range" id="fRepeat" min="0.5" max="2" step="0.05" value="1.1" oninput="document.getElementById('vRepeat').textContent=this.value"/>
                        <span class="range-val" id="vRepeat">1.1</span>
                    </div>
                </div>
                <div class="form-group">
                    <label class="form-label">컨텍스트 길이 (num_ctx)</label>
                    <input class="form-input" id="fNumCtx" type="number" min="512" max="131072" step="512" value="4096"/>
                </div>
            </div>
        </div>
        <div class="modal-foot">
            <button class="btn-ghost" onclick="closeModal()">취소</button>
            <button class="btn-primary" onclick="saveModel()">저장</button>
        </div>
    </div>
</div>

<script>
    var baseModels = [];
    var customModels = [];
    var kbList = [];  // smart_embed 컬렉션 (서버에서 로드)

    async function loadPresetsFromServer() {
        try {
            var res = await fetch('/chat/api/presets?action=list', { cache: 'no-store' });
            var data = await res.json();
            customModels = data.presets || [];
        } catch(e) { customModels = []; }
    }

    async function savePresetsToServer() {
        await fetch('/chat/api/presets?action=save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(customModels)
        });
    }

    async function loadKbList() {
        try {
            var res = await fetch('/chat/api/skb?action=list');
            var data = await res.json();
            kbList = (data.collections || []).map(function(c){ return { id: c.name, name: c.name }; });
        } catch(e) { kbList = []; }
    }
    var familyEmoji = { llama:'🦙', gemma:'💎', qwen:'🔷', qwen2:'🔷', qwen3:'🔷', gptoss:'⭐', minicpm:'🔬', llava:'👁', bert:'🔡', 'default':'🤖' };

    function emojiFor(name, family) {
        family = (family||'').toLowerCase();
        for (var k in familyEmoji) { if (family.indexOf(k) === 0) return familyEmoji[k]; }
        for (var k2 in familyEmoji) { if (name.toLowerCase().indexOf(k2) === 0) return familyEmoji[k2]; }
        return familyEmoji['default'];
    }

    async function loadBase() {
        showLoading();
        try {
            var res = await fetch('/chat/api/models');
            var data = await res.json();
            baseModels = data.models || [];
            renderBase();
            renderCustom();
        } catch(e) {
            document.getElementById('baseGrid').innerHTML = '<div class="empty-hint">Ollama 연결 실패: ' + e.message + '</div>';
        } finally {
            hideLoading();
        }
    }

    function renderBase() {
        var grid = document.getElementById('baseGrid');
        if (baseModels.length === 0) { grid.innerHTML = '<div class="empty-hint">모델이 없습니다.</div>'; return; }
        grid.innerHTML = '';
        baseModels.forEach(function(m) {
            var family = (m.details && m.details.family) ? m.details.family : '';
            var size = (m.details && m.details.parameter_size) ? m.details.parameter_size : '';
            var quant = (m.details && m.details.quantization_level) ? m.details.quantization_level : '';
            var isEmbed = m.name.indexOf('embed') >= 0 || m.name.indexOf('bert') >= 0;
            var sizeGB = m.size ? (m.size/1073741824).toFixed(1) + ' GB' : '';
            var card = document.createElement('div');
            card.className = 'model-card';
            card.setAttribute('data-name', m.name.toLowerCase());
            var html = '<div class="model-card-header">' +
                '<div class="model-icon">' + emojiFor(m.name, family) + '</div>' +
                '<div style="flex:1;min-width:0;"><div class="model-name">' + m.name + '</div>' +
                '<div class="model-base">' + (family||'') + '</div></div></div>' +
                '<div class="model-badges">' +
                (size ? '<span class="badge blue">' + size + '</span>' : '') +
                (quant ? '<span class="badge purple">' + quant + '</span>' : '') +
                (isEmbed ? '<span class="badge green">임베딩</span>' : '') + '</div>' +
                '<div class="model-card-footer">' +
                '<span style="font-size:12px;color:#bbb;">' + sizeGB + '</span>' +
                (!isEmbed ? '<button class="use-btn" onclick="useModel(\'' + m.name + '\')">채팅에 사용</button>' : '') +
                '</div>';
            card.innerHTML = html;
            grid.appendChild(card);
        });
    }

    function renderCustom() {
        var grid = document.getElementById('customGrid');
        if (customModels.length === 0) {
            grid.innerHTML = '<div class="empty-hint">아직 커스텀 모델이 없습니다. "모델 생성"으로 나만의 모델을 만들어보세요.</div>';
            return;
        }
        grid.innerHTML = '';
        customModels.forEach(function(m) {
            var card = document.createElement('div');
            card.className = 'model-card';
            card.setAttribute('data-name', (m.name + ' ' + m.base).toLowerCase());
            var kbNames = (m.knowledge||[]).map(function(id){ var k=kbList.find(function(x){return x.id===id;}); return k?k.name:null; }).filter(Boolean);
            var html = '<div class="model-card-header">' +
                '<div class="model-icon">' + emojiFor(m.name, '') + '</div>' +
                '<div style="flex:1;min-width:0;"><div class="model-name">' + m.name + '</div>' +
                '<div class="model-base">기반: ' + m.base + '</div></div></div>' +
                '<div class="model-desc">' + (m.desc || '<span style="color:#ccc;">설명 없음</span>') + '</div>' +
                '<div class="model-badges">' +
                '<span class="badge purple">temp ' + m.temperature + '</span>' +
                (m.system ? '<span class="badge blue">시스템 프롬프트</span>' : '') +
                kbNames.map(function(n){ return '<span class="badge green">📚 ' + n + '</span>'; }).join('') +
                '</div>' +
                '<div class="model-card-footer">' +
                '<div class="card-actions">' +
                '<button class="card-act-btn" title="편집" onclick="openEdit(\'' + m.id + '\')"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z"/></svg></button>' +
                '<button class="card-act-btn" title="복제" onclick="cloneModel(\'' + m.id + '\')"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg></button>' +
                '<button class="card-act-btn danger" title="삭제" onclick="deleteModel(\'' + m.id + '\')"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg></button>' +
                '</div>' +
                '<button class="use-btn" onclick="usePreset(\'' + m.id + '\')">채팅에 사용</button>' +
                '</div>';
            card.innerHTML = html;
            grid.appendChild(card);
        });
    }

    function filterAll(q) {
        q = (q||'').toLowerCase();
        document.querySelectorAll('.model-card').forEach(function(c) {
            c.style.display = (!q || c.getAttribute('data-name').indexOf(q) >= 0) ? '' : 'none';
        });
    }

    // ===== 모달 =====
    function fillBaseSelect() {
        var sel = document.getElementById('fBase');
        sel.innerHTML = '';
        baseModels.filter(function(m){ return m.name.indexOf('embed')<0 && m.name.indexOf('bert')<0; })
            .forEach(function(m) {
                var o = document.createElement('option');
                o.value = m.name; o.textContent = m.name;
                sel.appendChild(o);
            });
    }
    function fillKnowledgeChips(selected) {
        selected = selected || [];
        var wrap = document.getElementById('fKnowledge');
        if (kbList.length === 0) { wrap.innerHTML = '<span style="font-size:12px;color:#ccc;">생성된 지식기반이 없습니다.</span>'; return; }
        wrap.innerHTML = '';
        kbList.forEach(function(kb) {
            var chip = document.createElement('div');
            chip.className = 'chip-opt' + (selected.indexOf(kb.id) >= 0 ? ' selected' : '');
            chip.setAttribute('data-id', kb.id);
            chip.innerHTML = '📚 ' + kb.name;
            chip.onclick = function() { chip.classList.toggle('selected'); };
            wrap.appendChild(chip);
        });
    }
    function getSelectedKnowledge() {
        var ids = [];
        document.querySelectorAll('#fKnowledge .chip-opt.selected').forEach(function(c){ ids.push(c.getAttribute('data-id')); });
        return ids;
    }

    function openCreate() {
        document.getElementById('modalTitle').textContent = '모델 생성';
        document.getElementById('editId').value = '';
        document.getElementById('fName').value = '';
        document.getElementById('fDesc').value = '';
        document.getElementById('fSystem').value = '';
        fillBaseSelect();
        fillKnowledgeChips([]);
        setParams(0.8, 0.9, 40, 1.1, 4096);
        document.getElementById('modelModal').classList.add('open');
    }

    function openEdit(id) {
        var m = customModels.find(function(x){ return x.id === id; });
        if (!m) return;
        document.getElementById('modalTitle').textContent = '모델 편집';
        document.getElementById('editId').value = m.id;
        document.getElementById('fName').value = m.name;
        document.getElementById('fDesc').value = m.desc || '';
        document.getElementById('fSystem').value = m.system || '';
        fillBaseSelect();
        document.getElementById('fBase').value = m.base;
        fillKnowledgeChips(m.knowledge || []);
        setParams(m.temperature, m.topP, m.topK, m.repeat, m.numCtx);
        document.getElementById('modelModal').classList.add('open');
    }

    function setParams(t, p, k, r, c) {
        document.getElementById('fTemp').value = t; document.getElementById('vTemp').textContent = t;
        document.getElementById('fTopP').value = p; document.getElementById('vTopP').textContent = p;
        document.getElementById('fTopK').value = k; document.getElementById('vTopK').textContent = k;
        document.getElementById('fRepeat').value = r; document.getElementById('vRepeat').textContent = r;
        document.getElementById('fNumCtx').value = c;
    }

    function closeModal() { document.getElementById('modelModal').classList.remove('open'); }
    function toggleAdv() {
        document.getElementById('advSection').classList.toggle('open');
        document.getElementById('advArrow').classList.toggle('open');
        document.getElementById('advArrow').style.transform = document.getElementById('advSection').classList.contains('open') ? 'rotate(90deg)' : '';
    }

    async function saveModel() {
        var name = document.getElementById('fName').value.trim();
        var base = document.getElementById('fBase').value;
        if (!name) { alert('모델 이름을 입력하세요.'); return; }
        if (!base) { alert('베이스 모델을 선택하세요.'); return; }
        var id = document.getElementById('editId').value || ('m' + Date.now());
        var obj = {
            id: id, name: name, base: base,
            desc: document.getElementById('fDesc').value.trim(),
            system: document.getElementById('fSystem').value.trim(),
            knowledge: getSelectedKnowledge(),
            temperature: parseFloat(document.getElementById('fTemp').value),
            topP: parseFloat(document.getElementById('fTopP').value),
            topK: parseInt(document.getElementById('fTopK').value),
            repeat: parseFloat(document.getElementById('fRepeat').value),
            numCtx: parseInt(document.getElementById('fNumCtx').value)
        };
        var idx = customModels.findIndex(function(x){ return x.id === id; });
        if (idx >= 0) customModels[idx] = obj; else customModels.push(obj);
        await savePresetsToServer();
        closeModal();
        renderCustom();
    }

    async function cloneModel(id) {
        var m = customModels.find(function(x){ return x.id === id; });
        if (!m) return;
        var copy = JSON.parse(JSON.stringify(m));
        copy.id = 'm' + Date.now();
        copy.name = m.name + ' (복사본)';
        customModels.push(copy);
        await savePresetsToServer();
        renderCustom();
    }

    async function deleteModel(id) {
        if (!confirm('이 모델을 삭제할까요?')) return;
        customModels = customModels.filter(function(x){ return x.id !== id; });
        await savePresetsToServer();
        renderCustom();
    }

    function useModel(name) {
        sessionStorage.setItem('selectedModel', name);
        sessionStorage.removeItem('selectedPreset');
        location.href = '/chat/chat';
    }
    function usePreset(id) {
        sessionStorage.setItem('selectedPreset', id);
        location.href = '/chat/chat';
    }

    document.getElementById('modelModal').addEventListener('click', function(e){ if (e.target === this) closeModal(); });

    (async function(){ await loadPresetsFromServer(); await loadKbList(); await loadBase(); })();
    initSidebar();
</script>
</body>
</html>
