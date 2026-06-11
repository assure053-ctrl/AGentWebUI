<%@ page contentType="text/html;charset=UTF-8" language="java" isELIgnored="true" %>
<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>설정 - Agent WebUI</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        <%@ include file="/WEB-INF/views/shared/sidebar-css.jspf" %>
        .main { flex:1; display:flex; flex-direction:column; height:100vh; overflow:hidden; background:#fff; }
        .page-header { padding:28px 32px 0; border-bottom:1px solid #f0f0f0; }
        .page-header h1 { font-size:20px; font-weight:600; color:#111; margin:0 0 16px; }
        .page-tabs { display:flex; gap:0; }
        .stab { padding:9px 18px; font-size:14px; font-weight:500; color:#999; cursor:pointer;
                border-bottom:2px solid transparent; transition:all 0.15s; white-space:nowrap; }
        .stab:hover { color:#555; }
        .stab.active { color:#111; border-bottom-color:#111; }
        .page-content { flex:1; overflow-y:auto; padding:28px 32px; max-width:720px; }

        /* 설정 섹션 */
        .setting-section { margin-bottom:32px; }
        .setting-section-title { font-size:13px; font-weight:600; color:#999; text-transform:uppercase;
                                  letter-spacing:0.06em; margin-bottom:14px; }
        .setting-row { display:flex; align-items:flex-start; justify-content:space-between;
                       gap:24px; padding:14px 0; border-bottom:1px solid #f5f5f5; }
        .setting-row:last-child { border-bottom:none; }
        .setting-label { font-size:14px; font-weight:500; color:#111; flex-shrink:0; }
        .setting-desc { font-size:12px; color:#aaa; margin-top:3px; line-height:1.5; }
        .setting-control { display:flex; align-items:center; gap:8px; flex-shrink:0; }
        .setting-input { height:38px; border:1px solid #e5e5e5; border-radius:10px; padding:0 12px;
                         font-size:14px; color:#111; outline:none; min-width:240px; }
        .setting-input:focus { border-color:#aaa; }
        .setting-input.wide { min-width:320px; }

        .btn-save { padding:9px 22px; border-radius:9px; border:none; background:#111;
                    color:#fff; font-size:14px; font-weight:600; cursor:pointer; transition:background 0.15s; }
        .btn-save:hover { background:#333; }
        .btn-save:disabled { background:#ccc; cursor:not-allowed; }
        .btn-action { padding:8px 18px; border-radius:9px; border:1px solid #e5e5e5;
                      background:#fff; color:#444; font-size:13px; font-weight:500;
                      cursor:pointer; transition:all 0.15s; display:flex; align-items:center; gap:6px; }
        .btn-action:hover { background:#f5f5f5; border-color:#ccc; }
        .btn-action:disabled { color:#bbb; cursor:not-allowed; }
        .btn-danger { border-color:#fca5a5; color:#dc2626; }
        .btn-danger:hover { background:#fef2f2; }

        /* 상태 뱃지 */
        .badge-ok { background:#d1fae5; color:#065f46; font-size:12px; padding:2px 10px;
                    border-radius:20px; font-weight:500; }
        .badge-info { background:#dbeafe; color:#1e40af; font-size:12px; padding:2px 10px;
                      border-radius:20px; font-weight:500; }

        /* 결과 패널 */
        .result-panel { background:#f8f8f8; border:1px solid #e5e5e5; border-radius:12px;
                        padding:14px 16px; margin-top:12px; font-size:13px; color:#444;
                        line-height:1.6; display:none; white-space:pre-wrap; max-height:200px;
                        overflow-y:auto; font-family:'Menlo','Monaco',monospace; }
        .result-panel.show { display:block; }
        .result-panel.err { background:#fef2f2; color:#dc2626; border-color:#fca5a5; }

        /* 스피너 */
        .spinner { width:14px; height:14px; border:2px solid #e5e5e5;
                   border-top-color:#6366f1; border-radius:50%;
                   animation:spin 0.7s linear infinite; display:inline-block; }
        @keyframes spin { to { transform:rotate(360deg); } }

        /* 탭 패널 */
        .tab-panel { display:none; }
        .tab-panel.active { display:block; }

        .stat-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(140px,1fr)); gap:12px;
                     margin-bottom:20px; }
        .stat-card { background:#f9f9f9; border:1px solid #f0f0f0; border-radius:12px; padding:14px;
                     text-align:center; }
        .stat-val { font-size:22px; font-weight:700; color:#111; }
        .stat-lbl { font-size:12px; color:#999; margin-top:4px; }

        ::-webkit-scrollbar { width:6px; }
        ::-webkit-scrollbar-thumb { background:#e0e0e0; border-radius:3px; }

        /* 저장 토스트 */
        .toast { position:fixed; top:28px; left:50%; transform:translateX(-50%) translateY(-20px);
                 background:#d1faf4; border:1px solid #6ee7d8; color:#0d5a50;
                 padding:12px 28px; border-radius:12px; font-size:15px; font-weight:600;
                 box-shadow:0 4px 20px rgba(0,0,0,0.10); opacity:0; pointer-events:none;
                 transition:opacity 0.22s, transform 0.22s; z-index:9999; white-space:nowrap; }
        .toast.show { opacity:1; transform:translateX(-50%) translateY(0); }
    </style>
</head>
<body style="display:flex; height:100vh; overflow:hidden;">
<div class="toast" id="saveToast">저장되었습니다.</div>

<%@ include file="/WEB-INF/views/shared/sidebar.jspf" %>

<div class="main">
    <div class="page-header">
        <h1>설정</h1>
        <div class="page-tabs" id="pageTabs">
            <!-- 탭은 JS에서 권한에 따라 동적으로 렌더링 -->
        </div>
    </div>

    <div class="page-content">

        <!-- ═══ 일반 탭 (어드민 전용) ═══ -->
        <div class="tab-panel" id="tab-general">
            <div class="setting-section">
                <div class="setting-section-title">연결</div>
                <div class="setting-row">
                    <div>
                        <div class="setting-label">Ollama 주소</div>
                        <div class="setting-desc">Ollama API 서버 호스트 및 포트</div>
                    </div>
                    <div class="setting-control">
                        <span class="badge-ok">연결됨</span>
                        <span style="font-size:13px;color:#999;">localhost:11435</span>
                    </div>
                </div>
                <div class="setting-row">
                    <div>
                        <div class="setting-label">Vector DB</div>
                        <div class="setting-desc">pgvector 데이터베이스 연결 상태</div>
                    </div>
                    <div class="setting-control" id="dbStatus">
                        <span style="font-size:13px;color:#bbb;">확인 중...</span>
                    </div>
                </div>
            </div>

            <div class="setting-section">
                <div class="setting-section-title">외관</div>
                <div class="setting-row">
                    <div>
                        <div class="setting-label">언어</div>
                    </div>
                    <div class="setting-control">
                        <select class="setting-input" style="min-width:140px;">
                            <option>한국어</option>
                            <option>English</option>
                        </select>
                    </div>
                </div>
            </div>

            <div class="setting-section">
                <div class="setting-section-title">웹 검색</div>
                <div class="setting-row">
                    <div>
                        <div class="setting-label">검색 엔진</div>
                        <div class="setting-desc">지식기반 검색 후 웹 검색 결과도 함께 참조합니다.</div>
                    </div>
                    <div class="setting-control">
                        <select class="setting-input" id="webEngineSelect" style="min-width:160px;" onchange="onWebEngineChange()">
                            <option value="">-없음-</option>
                            <option value="searxng">SearXNG (자체호스팅·무료)</option>
                            <option value="google">Google</option>
                        </select>
                    </div>
                </div>

                <!-- Google 전용: API 키 + 검색엔진 ID(cx) -->
                <div class="setting-row" id="googleKeyRow" style="display:none;flex-direction:column;align-items:flex-start;gap:8px;">
                    <div>
                        <div class="setting-label">Google API 키</div>
                        <div class="setting-desc">
                            Google Cloud Console에서 'Custom Search API' 활성화 후 발급한 API 키.
                            무료 100회/일.
                        </div>
                    </div>
                    <input class="setting-input wide" id="webApiKeyInput" type="text"
                           placeholder="AIza..." autocomplete="off" style="width:100%;"/>
                    <div style="margin-top:6px;">
                        <div class="setting-label">검색엔진 ID (cx)</div>
                        <div class="setting-desc">
                            programmablesearchengine.google.com 에서 만든 검색엔진의 ID.
                            '전체 웹 검색'을 켜두세요.
                        </div>
                    </div>
                    <input class="setting-input wide" id="webEngineUrlInput" type="text"
                           placeholder="예: 012345678901234567890:abcdefghij" style="width:100%;"/>
                </div>
            </div>

            <div class="setting-section">
                <div class="setting-section-title">세션</div>
                <div class="setting-row">
                    <div>
                        <div class="setting-label">세션 유지 시간</div>
                        <div class="setting-desc">로그인 후 아무 활동이 없을 때 자동 로그아웃까지의 시간 (분). 변경 후 다음 로그인부터 적용됩니다.</div>
                    </div>
                    <div class="setting-control">
                        <input class="setting-input" id="sessionTimeoutInput" type="number"
                               min="5" max="1440" step="5" value="60"
                               style="min-width:100px;text-align:center;"/>
                        <span style="font-size:13px;color:#999;">분</span>
                    </div>
                </div>
            </div>

            <div style="display:flex;justify-content:flex-end;padding-top:8px;">
                <button class="btn-save" onclick="saveGeneral()">저장</button>
            </div>
        </div>

        <!-- ═══ Documents 탭 (어드민 전용) ═══ -->
        <div class="tab-panel" id="tab-documents">

            <!-- 통계 -->
            <div class="stat-grid" id="statsGrid">
                <div class="stat-card"><div class="stat-val" id="statKbs">-</div><div class="stat-lbl">지식기반</div></div>
                <div class="stat-card"><div class="stat-val" id="statChunks">-</div><div class="stat-lbl">총 청크</div></div>
                <div class="stat-card"><div class="stat-val" id="statDim">-</div><div class="stat-lbl">벡터 차원</div></div>
            </div>

            <div class="setting-section">
                <div class="setting-section-title">임베딩 모델</div>
                <div class="setting-row" style="flex-direction:column;align-items:flex-start;gap:10px;">
                    <div>
                        <div class="setting-label">임베딩 모델</div>
                        <div class="setting-desc">
                            임베딩 모델을 업데이트하거나 변경 후 변경 사항을 적용하려면 지식 베이스를 다시 인덱싱해야 합니다.<br>
                            아래의 "재색인" 버튼을 사용하여 수행할 수 있습니다.
                        </div>
                    </div>
                    <div style="display:flex;align-items:center;gap:10px;width:100%;">
                        <input class="setting-input wide" id="embedModelInput" type="text"
                               placeholder="예: nlpai-lab/KURE-v1"
                               value="nlpai-lab/KURE-v1"/>
                        <button class="btn-action" id="saveModelBtn" onclick="saveEmbedModel()">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></svg>
                            저장
                        </button>
                    </div>
                    <div class="result-panel" id="modelSaveResult"></div>
                </div>
            </div>

            <div class="setting-section">
                <div class="setting-section-title">전체 지식 베이스 재색인</div>
                <div class="setting-row" style="flex-direction:column;align-items:flex-start;gap:12px;">
                    <div>
                        <div class="setting-label">재색인</div>
                        <div class="setting-desc">
                            모든 지식기반의 문서를 현재 임베딩 모델로 다시 처리합니다.<br>
                            임베딩 모델 변경 후 반드시 실행하세요. 시간이 걸릴 수 있습니다.
                        </div>
                    </div>

                    <!-- KB 선택 -->
                    <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                        <select class="setting-input" id="reindexKbSelect" style="min-width:200px;">
                            <option value="">전체 지식기반</option>
                        </select>
                        <button class="btn-action" id="reindexBtn" onclick="doReindex()">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/></svg>
                            재색인
                        </button>
                    </div>

                    <div class="result-panel" id="reindexResult"></div>
                </div>
            </div>

            <div class="setting-section">
                <div class="setting-section-title">대화 기억 · 캐시</div>
                <div class="setting-row">
                    <div>
                        <div class="setting-label">캐시 유사도 임계값</div>
                        <div class="setting-desc">
                            이전 질문과 새 질문의 유사도가 이 값 이상이면 저장된 답변을 즉시 반환합니다 (LLM 호출 없음).<br>
                            <strong>0.98</strong> — 거의 동일한 질문만 캐시 (보수적)<br>
                            <strong>0.93</strong> — 비슷한 질문도 캐시 (기본값, 권장)<br>
                            <strong>0.85</strong> — 관련 질문 전체 캐시 (오답 위험 증가)
                        </div>
                    </div>
                    <div class="setting-control" style="flex-direction:column;align-items:flex-end;gap:6px;">
                        <div style="display:flex;align-items:center;gap:8px;">
                            <input class="setting-input" id="cacheThresholdInput" type="number"
                                   min="0.5" max="1.0" step="0.01" value="0.93"
                                   style="min-width:100px;text-align:center;"/>
                            <button class="btn-action" id="saveCacheBtn" onclick="saveCacheThreshold()">
                                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></svg>
                                저장
                            </button>
                        </div>
                        <div style="font-size:13px;color:#bbb;">0.5 ~ 1.0</div>
                    </div>
                </div>
                <div class="result-panel" id="cacheResult"></div>
            </div>

            <div class="setting-section">
                <div class="setting-section-title">RAG 템플릿</div>
                <div class="setting-row" style="flex-direction:column;align-items:flex-start;gap:10px;">
                    <div>
                        <div class="setting-label">RAG 프롬프트 템플릿</div>
                        <div class="setting-desc">
                            지식기반 검색 결과를 AI에게 전달할 때 사용하는 프롬프트입니다.<br>
                            <code style="background:#f0f0f0;border-radius:4px;padding:1px 6px;font-size:12px;">{{context}}</code> 위치에 검색된 문서 내용이 삽입됩니다.
                        </div>
                    </div>
                    <textarea id="ragTemplateInput"
                        style="width:100%;min-height:120px;border:1px solid #e5e5e5;border-radius:10px;padding:12px;font-size:13px;color:#111;outline:none;resize:vertical;font-family:inherit;line-height:1.6;"
                        placeholder="예: 아래는 질문과 관련된 지식기반 문서 발췌입니다. 이 내용을 근거로 답변하세요:&#10;&#10;{{context}}"></textarea>
                    <div style="display:flex;align-items:center;gap:10px;">
                        <button class="btn-action" id="saveRagBtn" onclick="saveRagTemplate()">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></svg>
                            저장
                        </button>
                        <button class="btn-action" onclick="resetRagTemplate()" title="기본값으로 복원">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-4.95"/></svg>
                            기본값
                        </button>
                    </div>
                    <div class="result-panel" id="ragSaveResult"></div>
                </div>
            </div>

            <div style="display:flex;justify-content:flex-end;padding-top:8px;">
                <button class="btn-save" onclick="saveAll()">저장</button>
            </div>
        </div>

        <!-- ═══ 계정 탭 ═══ -->
        <div class="tab-panel" id="tab-account">
            <div class="setting-section">
                <div class="setting-section-title">내 계정 정보</div>
                <div class="setting-row">
                    <div><div class="setting-label">아이디</div></div>
                    <div class="setting-control">
                        <span id="myUserId" style="font-size:14px;color:#555;">-</span>
                    </div>
                </div>
                <div class="setting-row">
                    <div><div class="setting-label">표시 이름</div></div>
                    <div class="setting-control">
                        <span id="myDisplayName" style="font-size:14px;color:#555;">-</span>
                    </div>
                </div>
            </div>
            <div class="setting-section">
                <div class="setting-section-title">비밀번호 변경</div>
                <div class="setting-row" style="flex-direction:column;align-items:flex-start;gap:10px;">
                    <div class="setting-label">현재 비밀번호</div>
                    <input class="setting-input wide" id="pwCurrent" type="password" placeholder="현재 비밀번호"/>
                    <div class="setting-label">새 비밀번호</div>
                    <input class="setting-input wide" id="pwNew" type="password" placeholder="새 비밀번호 (4자 이상)"/>
                    <div class="setting-label">새 비밀번호 확인</div>
                    <input class="setting-input wide" id="pwConfirm" type="password" placeholder="새 비밀번호 재입력"/>
                    <div class="result-panel" id="pwResult"></div>
                </div>
            </div>
            <div style="display:flex;justify-content:flex-end;padding-top:8px;">
                <button class="btn-save" onclick="changePw()">비밀번호 변경</button>
            </div>
        </div>

        <!-- ═══ 회원관리 탭 (어드민 전용) ═══ -->
        <div class="tab-panel" id="tab-users">
            <div class="setting-section">
                <div class="setting-section-title">회원 목록</div>
                <div id="userListWrap">
                    <span style="font-size:13px;color:#bbb;">불러오는 중...</span>
                </div>
            </div>

            <div class="setting-section" style="margin-top:24px;">
                <div class="setting-section-title">새 계정 추가</div>
                <div class="setting-row" style="flex-direction:column;align-items:flex-start;gap:10px;">
                    <div style="display:flex;gap:10px;flex-wrap:wrap;width:100%;">
                        <input class="setting-input" id="newUserId" type="text" placeholder="아이디" style="min-width:160px;"/>
                        <input class="setting-input" id="newDisplayName" type="text" placeholder="표시 이름"/>
                        <input class="setting-input" id="newUserPw" type="password" placeholder="비밀번호 (4자 이상)"/>
                        <button class="btn-action" onclick="addUser()">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><line x1="19" y1="8" x2="19" y2="14"/><line x1="22" y1="11" x2="16" y2="11"/></svg>
                            추가
                        </button>
                    </div>
                    <div class="result-panel" id="addUserResult"></div>
                </div>
            </div>
        </div>

    </div><!-- page-content -->
</div>

<script>
var _isAdmin = false;

// ─── 탭 전환 ───────────────────────────────────────────────
function switchTab(name) {
    document.querySelectorAll('.stab').forEach(function(t){ t.classList.remove('active'); });
    document.querySelectorAll('.tab-panel').forEach(function(p){ p.classList.remove('active'); });
    document.querySelectorAll('.stab[data-tab="' + name + '"]').forEach(function(t){ t.classList.add('active'); });
    document.getElementById('tab-' + name).classList.add('active');
    if (name === 'documents') loadDocInfo();
    if (name === 'users') loadUserList();
    if (name === 'account') loadMyInfo();
}

// ─── 권한에 따라 탭 렌더링 ──────────────────────────────────
function renderTabs(isAdmin) {
    var container = document.getElementById('pageTabs');
    var tabs = isAdmin
        ? [['general','일반'],['documents','Documents'],['account','계정'],['users','회원관리']]
        : [['account','계정']];
    container.innerHTML = '';
    tabs.forEach(function(t, i) {
        var el = document.createElement('div');
        el.className = 'stab' + (i === 0 ? ' active' : '');
        el.setAttribute('data-tab', t[0]);
        el.textContent = t[1];
        el.onclick = function(){ switchTab(t[0]); };
        container.appendChild(el);
    });
    // 첫 탭 패널 활성화
    document.getElementById('tab-' + tabs[0][0]).classList.add('active');
    if (tabs[0][0] === 'account') loadMyInfo();
    if (tabs[0][0] === 'general') { checkDbStatus(); loadGeneral(); }
}

// ─── Documents 탭 초기화 ────────────────────────────────────
async function loadDocInfo() {
    showLoading();
    try {
        var res = await fetch('/chat/api/settings?action=get&_=' + Date.now());
        var data = await res.json();
        var info = data.info || {};
        var cfg  = data.settings || {};

        document.getElementById('embedModelInput').value = cfg.embedModel || 'nlpai-lab/KURE-v1';
        document.getElementById('ragTemplateInput').value = cfg.ragTemplate || RAG_DEFAULT_TEMPLATE;
        document.getElementById('cacheThresholdInput').value = cfg.cacheThreshold != null ? cfg.cacheThreshold : 0.93;
        document.getElementById('statKbs').textContent    = info.totalKbs    != null ? info.totalKbs    : '-';
        document.getElementById('statChunks').textContent = info.totalChunks != null ? info.totalChunks : '-';
        document.getElementById('statDim').textContent    = info.dim         != null ? info.dim         : '-';

        // KB 목록 드롭다운
        var sel = document.getElementById('reindexKbSelect');
        sel.innerHTML = '<option value="">전체 지식기반</option>';
        var kbRes = await fetch('/chat/api/skb?action=list&_=' + Date.now());
        var kbData = await kbRes.json();
        (kbData.collections || []).forEach(function(kb) {
            var opt = document.createElement('option');
            opt.value = kb.name;
            opt.textContent = kb.name + ' (' + kb.chunks + '청크)';
            sel.appendChild(opt);
        });
    } catch(e) {
        document.getElementById('statKbs').textContent = '오류';
    } finally {
        hideLoading();
    }
}

var RAG_DEFAULT_TEMPLATE = '아래는 질문과 관련된 지식기반 문서 발췌입니다. 이 내용을 근거로 답변하세요:\n\n{{context}}';

// ─── 임베딩 모델 저장 ──────────────────────────────────────
async function saveEmbedModel() {
    var model = document.getElementById('embedModelInput').value.trim();
    if (!model) { showResult('modelSaveResult', '모델명을 입력하세요.', true); return; }
    var btn = document.getElementById('saveModelBtn');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> 저장 중...';
    try {
        var res = await fetch('/chat/api/settings?action=save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: 'embedModel=' + encodeURIComponent(model)
        });
        var data = await res.json();
        if (data.ok) {
            showResult('modelSaveResult', '✓ 저장되었습니다. 임베딩 모델이 변경된 경우 재색인이 필요합니다.', false);
        } else {
            showResult('modelSaveResult', '저장 실패: ' + (data.error||''), true);
        }
    } catch(e) {
        showResult('modelSaveResult', '오류: ' + e.message, true);
    }
    btn.disabled = false;
    btn.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></svg> 저장';
}

// ─── RAG 템플릿 저장 ────────────────────────────────────────
async function saveRagTemplate() {
    var tmpl = document.getElementById('ragTemplateInput').value;
    if (!tmpl.trim()) { showResult('ragSaveResult', '템플릿 내용을 입력하세요.', true); return; }
    if (!tmpl.includes('{{context}}')) {
        showResult('ragSaveResult', '⚠ 템플릿에 {{context}} 가 없으면 검색된 문서가 삽입되지 않습니다.', true);
    }
    var btn = document.getElementById('saveRagBtn');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> 저장 중...';
    try {
        var res = await fetch('/chat/api/settings?action=save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: 'ragTemplate=' + encodeURIComponent(tmpl)
        });
        var data = await res.json();
        if (data.ok) {
            showResult('ragSaveResult', '✓ RAG 템플릿이 저장되었습니다.', false);
        } else {
            showResult('ragSaveResult', '저장 실패: ' + (data.error||''), true);
        }
    } catch(e) {
        showResult('ragSaveResult', '오류: ' + e.message, true);
    }
    btn.disabled = false;
    btn.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></svg> 저장';
}

function resetRagTemplate() {
    document.getElementById('ragTemplateInput').value = RAG_DEFAULT_TEMPLATE;
}

// ─── 전체 저장 (Documents 탭 하단 버튼) ──────────────────────
async function saveAll() {
    await saveEmbedModel();
    await saveRagTemplate();
    showToast('저장되었습니다.');
}

// ─── 재색인 ────────────────────────────────────────────────
async function doReindex() {
    var kb = document.getElementById('reindexKbSelect').value;
    var btn = document.getElementById('reindexBtn');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> 재색인 중...';
    showResult('reindexResult', '재색인을 시작합니다. 문서 수에 따라 시간이 걸릴 수 있습니다...', false);

    try {
        var url = '/chat/api/settings?action=reindex';
        if (kb) url += '&kb=' + encodeURIComponent(kb);
        var res = await fetch(url, { cache: 'no-store' });
        var data = await res.json();
        if (data.ok) {
            var lines = [];
            (data.results || []).forEach(function(r) {
                var sk = r.skipped && r.skipped.length ? ' | 건너뜀: ' + r.skipped.join(', ') : '';
                lines.push('✓ [' + r.kb + '] ' + r.reindexed + '개 파일 재색인' + sk);
            });
            showResult('reindexResult',
                lines.length ? lines.join('\n') : '재색인할 원본 파일이 없습니다.\n(원본 파일이 업로드 폴더에 있어야 합니다.)',
                false);
            loadDocInfo();
        } else {
            showResult('reindexResult', '실패: ' + (data.error||''), true);
        }
    } catch(e) {
        showResult('reindexResult', '오류: ' + e.message, true);
    }
    btn.disabled = false;
    btn.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/></svg> 재색인';
}

// Google 선택 시에만 API 키 / 검색엔진 ID 입력칸 표시
function onWebEngineChange() {
    var eng = document.getElementById('webEngineSelect').value;
    document.getElementById('googleKeyRow').style.display =
        (eng === 'google') ? 'flex' : 'none';
}

// ─── 일반 탭 설정 로드 ─────────────────────────────────────
async function loadGeneral() {
    showLoading();
    try {
        var res = await fetch('/chat/api/settings?action=get&_=' + Date.now());
        var data = await res.json();
        var cfg = data.settings || {};
        document.getElementById('webEngineSelect').value = cfg.webSearchEngine || '';
        document.getElementById('webApiKeyInput').value = cfg.webSearchApiKey || '';
        document.getElementById('webEngineUrlInput').value = cfg.webSearchEngineUrl || '';
        document.getElementById('sessionTimeoutInput').value = cfg.sessionTimeoutMin != null ? cfg.sessionTimeoutMin : 60;
        onWebEngineChange();
    } catch(e) {} finally {
        hideLoading();
    }
}

// ─── 일반 저장 ─────────────────────────────────────────────
async function saveGeneral() {
    var eng = document.getElementById('webEngineSelect').value;
    var apiKey = document.getElementById('webApiKeyInput').value.trim();
    var cx     = document.getElementById('webEngineUrlInput').value.trim();
    var sessMin = parseInt(document.getElementById('sessionTimeoutInput').value) || 60;
    if (sessMin < 5) sessMin = 5;
    if (sessMin > 1440) sessMin = 1440;
    try {
        await fetch('/chat/api/settings?action=save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: 'webSearchEngine=' + encodeURIComponent(eng)
                + '&webSearchApiKey=' + encodeURIComponent(apiKey)
                + '&webSearchEngineUrl=' + encodeURIComponent(cx)
                + '&sessionTimeoutMin=' + sessMin
        });
    } catch(e) {}
    showToast('저장되었습니다.');
}

// ─── 비밀번호 변경 ─────────────────────────────────────────
async function changePw() {
    var cur     = document.getElementById('pwCurrent').value;
    var nw      = document.getElementById('pwNew').value;
    var confirm = document.getElementById('pwConfirm').value;
    if (!cur || !nw || !confirm) { showResult('pwResult','모든 항목을 입력하세요.',true); return; }
    if (nw.length < 4)           { showResult('pwResult','새 비밀번호는 4자 이상이어야 합니다.',true); return; }
    if (nw !== confirm)          { showResult('pwResult','새 비밀번호가 일치하지 않습니다.',true); return; }
    try {
        // 현재 로그인 확인
        var meRes = await fetch('/chat/api/auth?action=me');
        var me = await meRes.json();
        if (!me.loggedIn) { location.href='/chat/login'; return; }
        // 현재 비밀번호 검증 (로그인 시도로 확인)
        var chkRes = await fetch('/chat/api/auth?action=login', {
            method:'POST',
            headers:{'Content-Type':'application/x-www-form-urlencoded'},
            body:'userId='+encodeURIComponent(me.userId)+'&pw='+encodeURIComponent(cur)
        });
        var chk = await chkRes.json();
        if (!chk.ok) { showResult('pwResult','현재 비밀번호가 틀렸습니다.',true); return; }
        // 비밀번호 변경 (re-register로 덮어쓰기)
        var regRes = await fetch('/chat/api/auth?action=change-pw', {
            method:'POST',
            headers:{'Content-Type':'application/x-www-form-urlencoded'},
            body:'userId='+encodeURIComponent(me.userId)+'&newPw='+encodeURIComponent(nw)
        });
        var reg = await regRes.json();
        if (reg.ok) {
            showResult('pwResult','✓ 비밀번호가 변경되었습니다.',false);
            document.getElementById('pwCurrent').value='';
            document.getElementById('pwNew').value='';
            document.getElementById('pwConfirm').value='';
        } else {
            showResult('pwResult','변경 실패: '+(reg.error||''),true);
        }
    } catch(e) {
        showResult('pwResult','오류: '+e.message,true);
    }
}

// ─── 캐시 임계값 저장/로드 ──────────────────────────────────
async function saveCacheThreshold() {
    var val = parseFloat(document.getElementById('cacheThresholdInput').value);
    if (isNaN(val) || val < 0.5 || val > 1.0) {
        showResult('cacheResult', '0.5 ~ 1.0 사이 값을 입력하세요.', true); return;
    }
    var btn = document.getElementById('saveCacheBtn');
    btn.disabled = true;
    try {
        var res = await fetch('/chat/api/settings?action=save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: 'cacheThreshold=' + val
        });
        var data = await res.json();
        if (data.ok) showResult('cacheResult', '✓ 저장되었습니다. (현재값: ' + val + ')', false);
        else showResult('cacheResult', '저장 실패: ' + (data.error||''), true);
    } catch(e) { showResult('cacheResult', '오류: ' + e.message, true); }
    btn.disabled = false;
}

// ─── 일반 탭: DB 상태 ────────────────────────────────────────
async function checkDbStatus() {
    try {
        var res = await fetch('/chat/api/skb?action=list&_=' + Date.now());
        var data = await res.json();
        document.getElementById('dbStatus').innerHTML =
            data.ok ? '<span class="badge-ok">연결됨</span><span style="font-size:13px;color:#999;">localhost:5433</span>'
                    : '<span style="font-size:13px;color:#dc2626;">연결 실패</span>';
    } catch(e) {
        document.getElementById('dbStatus').innerHTML = '<span style="font-size:13px;color:#dc2626;">연결 실패</span>';
    }
}

// ─── 저장 토스트 ────────────────────────────────────────────
var _toastTimer = null;
function showToast(msg) {
    var t = document.getElementById('saveToast');
    t.textContent = msg || '저장되었습니다.';
    t.classList.add('show');
    if (_toastTimer) clearTimeout(_toastTimer);
    _toastTimer = setTimeout(function(){ t.classList.remove('show'); }, 2200);
}

// ─── 결과 패널 표시 ─────────────────────────────────────────
function showResult(id, msg, isErr) {
    var el = document.getElementById(id);
    el.textContent = msg;
    el.className = 'result-panel show' + (isErr ? ' err' : '');
}

// ─── 내 계정 정보 표시 ─────────────────────────────────────
async function loadMyInfo() {
    try {
        var res = await fetch('/chat/api/auth?action=me');
        var data = await res.json();
        if (data.loggedIn) {
            document.getElementById('myUserId').textContent = data.userId;
            document.getElementById('myDisplayName').textContent = data.displayName;
        }
    } catch(e) {}
}

// ─── 회원 목록 로드 ────────────────────────────────────────
async function loadUserList() {
    var wrap = document.getElementById('userListWrap');
    wrap.innerHTML = '<span style="font-size:13px;color:#bbb;">불러오는 중...</span>';
    try {
        var res = await fetch('/chat/api/auth?action=list-users');
        var data = await res.json();
        if (!data.ok) { wrap.innerHTML = '<span style="color:#dc2626;">오류: ' + (data.error||'') + '</span>'; return; }
        var users = data.users || [];
        if (users.length === 0) { wrap.innerHTML = '<span style="font-size:13px;color:#bbb;">사용자 없음</span>'; return; }
        var table = '<table style="width:100%;border-collapse:collapse;font-size:14px;">'
            + '<thead><tr style="border-bottom:1px solid #e5e5e5;">'
            + '<th style="text-align:left;padding:8px 12px;color:#999;font-weight:500;">아이디</th>'
            + '<th style="text-align:left;padding:8px 12px;color:#999;font-weight:500;">표시 이름</th>'
            + '<th style="padding:8px 12px;color:#999;font-weight:500;">등급</th>'
            + '<th style="padding:8px 12px;color:#999;font-weight:500;">비밀번호 변경</th>'
            + '<th style="padding:8px 12px;color:#999;font-weight:500;">삭제</th>'
            + '</tr></thead><tbody>';
        users.forEach(function(u) {
            var isAdminUser = (u.userId === 'admin');
            var currentRole = u.role || (isAdminUser ? 'admin' : 'user');
            var roleCell;
            if (isAdminUser) {
                roleCell = '<span class="badge-ok">관리자</span>';
            } else {
                roleCell = '<select class="setting-input" style="min-width:110px;height:32px;font-size:13px;" '
                    + 'onchange="updateRole(\'' + escHtml(u.userId) + '\', this.value)">'
                    + '<option value="user"' + (currentRole === 'user' ? ' selected' : '') + '>일반회원</option>'
                    + '<option value="admin"' + (currentRole === 'admin' ? ' selected' : '') + '>관리자</option>'
                    + '</select>';
            }
            table += '<tr style="border-bottom:1px solid #f5f5f5;" id="urow-' + escHtml(u.userId) + '">'
                + '<td style="padding:8px 12px;">' + escHtml(u.userId) + '</td>'
                + '<td style="padding:8px 12px;">' + escHtml(u.displayName) + '</td>'
                + '<td style="padding:8px 12px;text-align:center;">' + roleCell + '</td>'
                + '<td style="padding:8px 12px;text-align:center;">'
                + '<button class="btn-action" onclick="promptChangePw(\'' + escHtml(u.userId) + '\')">변경</button>'
                + '</td>'
                + '<td style="padding:8px 12px;text-align:center;">'
                + (isAdminUser ? '-' : '<button class="btn-action btn-danger" onclick="deleteUser(\'' + escHtml(u.userId) + '\')">삭제</button>')
                + '</td>'
                + '</tr>';
        });
        table += '</tbody></table>';
        wrap.innerHTML = table;
    } catch(e) {
        wrap.innerHTML = '<span style="color:#dc2626;">로드 오류</span>';
    }
}

function escHtml(s) {
    return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
}

async function promptChangePw(userId) {
    var newPw = prompt('[' + userId + '] 새 비밀번호를 입력하세요 (4자 이상):');
    if (!newPw) return;
    if (newPw.length < 4) { alert('비밀번호는 4자 이상이어야 합니다.'); return; }
    try {
        var res = await fetch('/chat/api/auth?action=admin-change-pw', {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: 'userId=' + encodeURIComponent(userId) + '&newPw=' + encodeURIComponent(newPw)
        });
        var data = await res.json();
        if (data.ok) showToast('[' + userId + '] 비밀번호 변경 완료');
        else alert('실패: ' + (data.error||''));
    } catch(e) { alert('오류: ' + e.message); }
}

async function deleteUser(userId) {
    if (!confirm('[' + userId + '] 계정을 삭제하시겠습니까?')) return;
    try {
        var res = await fetch('/chat/api/auth?action=delete-user', {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: 'userId=' + encodeURIComponent(userId)
        });
        var data = await res.json();
        if (data.ok) { showToast('[' + userId + '] 삭제 완료'); loadUserList(); }
        else alert('실패: ' + (data.error||''));
    } catch(e) { alert('오류: ' + e.message); }
}

async function updateRole(userId, newRole) {
    try {
        var res = await fetch('/chat/api/auth?action=update-role', {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: 'userId=' + encodeURIComponent(userId) + '&role=' + encodeURIComponent(newRole)
        });
        var data = await res.json();
        if (data.ok) {
            var label = newRole === 'admin' ? '관리자' : '일반회원';
            showToast('[' + userId + '] 등급이 ' + label + '(으)로 변경되었습니다.');
        } else {
            alert('실패: ' + (data.error||''));
            loadUserList(); // 실패 시 원상복구
        }
    } catch(e) { alert('오류: ' + e.message); loadUserList(); }
}

async function addUser() {
    var uid  = document.getElementById('newUserId').value.trim();
    var disp = document.getElementById('newDisplayName').value.trim();
    var pw   = document.getElementById('newUserPw').value;
    if (!uid) { showResult('addUserResult','아이디를 입력하세요.',true); return; }
    if (!pw || pw.length < 4) { showResult('addUserResult','비밀번호는 4자 이상이어야 합니다.',true); return; }
    try {
        var res = await fetch('/chat/api/auth?action=add-user', {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: 'userId=' + encodeURIComponent(uid)
                + '&displayName=' + encodeURIComponent(disp)
                + '&pw=' + encodeURIComponent(pw)
        });
        var data = await res.json();
        if (data.ok) {
            showResult('addUserResult', '✓ [' + uid + '] 계정이 추가되었습니다.', false);
            document.getElementById('newUserId').value = '';
            document.getElementById('newDisplayName').value = '';
            document.getElementById('newUserPw').value = '';
            loadUserList();
        } else {
            showResult('addUserResult', '실패: ' + (data.error||''), true);
        }
    } catch(e) { showResult('addUserResult','오류: '+e.message,true); }
}

// ─── 초기화: 권한 확인 후 탭 렌더링 ──────────────────────────
(async function init() {
    initSidebar();
    try {
        var res = await fetch('/chat/api/auth?action=me');
        var me = await res.json();
        if (!me.loggedIn) { location.href = '/chat/login'; return; }
        _isAdmin = !!me.isAdmin;
        renderTabs(_isAdmin);
        if (_isAdmin) { checkDbStatus(); loadGeneral(); }
    } catch(e) {
        renderTabs(false);
    }
})();
</script>
</body>
</html>
