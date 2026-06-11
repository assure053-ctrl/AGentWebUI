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
        .page-header { padding: 22px 32px; border-bottom: 1px solid #f0f0f0; }
        .breadcrumb { display: flex; align-items: center; gap: 6px; font-size: 14px; color: #999; margin-bottom: 10px; }
        .breadcrumb a { color: #999; text-decoration: none; }
        .breadcrumb a:hover { color: #555; }
        .kb-title-row { display: flex; align-items: center; gap: 12px; }
        .kb-title-icon { width: 44px; height: 44px; border-radius: 11px; background: linear-gradient(135deg, #10b981, #059669); display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
        .kb-title { font-size: 19px; font-weight: 600; color: #111; word-break: break-all; }
        .kb-subtitle { font-size: 15px; color: #999; margin-top: 2px; }
        .page-content { flex: 1; overflow-y: auto; padding: 24px 32px; }

        .dropzone { border: 2px dashed #ddd; border-radius: 14px; padding: 36px 20px; text-align: center; cursor: pointer; transition: all 0.15s; margin-bottom: 24px; background: #fafafa; }
        .dropzone:hover, .dropzone.drag { border-color: #10b981; background: #f0fdf4; }
        .dz-icon { color: #bbb; margin-bottom: 12px; }
        .dz-title { font-size: 16px; color: #555; font-weight: 500; margin-bottom: 4px; }
        .dz-desc { font-size: 14px; color: #aaa; }
        .dz-warn { font-size: 13px; color: #d97706; margin-top: 6px; }

        .files-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
        .files-head h3 { font-size: 16px; font-weight: 600; color: #333; margin: 0; }
        .file-list { display: flex; flex-direction: column; gap: 8px; }
        .file-item { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border: 1px solid #eee; border-radius: 12px; transition: border-color 0.15s; }
        .file-item:hover { border-color: #ddd; }
        .file-ic { width: 36px; height: 36px; border-radius: 9px; background: #f0f0f0; display: flex; align-items: center; justify-content: center; flex-shrink: 0; font-size: 16px; }
        .file-info { flex: 1; min-width: 0; }
        .file-name { font-size: 15px; color: #111; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .file-meta { font-size: 13px; color: #aaa; margin-top: 2px; }
        .file-del { width: 30px; height: 30px; border-radius: 8px; border: none; background: transparent; cursor: pointer; color: #bbb; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
        .file-del:hover { background: #fef2f2; color: #dc2626; }
        .files-empty { color: #bbb; font-size: 15px; text-align: center; padding: 30px 0; }
        .uploading { font-size: 16px; color: #10b981; margin-bottom: 16px; display: none; align-items: center; gap: 12px; background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 12px; padding: 14px 18px; }
        .uploading.show { display: flex; }
        .spinner { width: 22px; height: 22px; border: 3px solid #bbf7d0; border-top-color: #10b981; border-radius: 50%; animation: spin 0.7s linear infinite; flex-shrink: 0; }
        @keyframes spin { to { transform: rotate(360deg); } }
    </style>
</head>
<body style="display:flex; height:100vh; overflow:hidden;">

<%@ include file="/WEB-INF/views/shared/sidebar.jspf" %>

<div class="main">
    <div class="page-header">
        <div class="breadcrumb">
            <a href="/chat/workspace/knowledge">지식기반</a>
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m9 18 6-6-6-6"/></svg>
            <span id="bcName">...</span>
        </div>
        <div class="kb-title-row">
            <div class="kb-title-icon">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>
            </div>
            <div style="flex:1;">
                <div class="kb-title" id="kbTitle">...</div>
                <div class="kb-subtitle" id="kbSubtitle">KURE-v1 임베딩 · pgvector (smart_embed)</div>
            </div>
        </div>
    </div>

    <div class="page-content">
        <div class="dropzone" id="dropzone" onclick="document.getElementById('fileInput').click()">
            <div class="dz-icon">
                <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                    <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" x2="12" y1="3" y2="15"/>
                </svg>
            </div>
            <div class="dz-title">파일을 드래그하거나 클릭하여 추가</div>
            <div class="dz-desc">PDF, DOCX, PPTX, XLSX, TXT, MD, CSV, JPG, PNG, GIF, WEBP 등 — 업로드 시 자동으로 청킹·임베딩됩니다</div>
            <div class="dz-warn">이미지·차트가 포함된 문서는 비전 모델 처리로 인해 오래 걸릴 수 있습니다</div>
            <input type="file" id="fileInput" multiple style="display:none;" onchange="handleFiles(this.files)"/>
        </div>

        <div class="uploading" id="uploading"><span class="spinner"></span><span id="uploadingText">임베딩 중...</span></div>

        <div class="files-head">
            <h3>문서 (<span id="fileCount">0</span>)</h3>
        </div>
        <div class="file-list" id="fileList">
            <div class="files-empty">불러오는 중...</div>
        </div>
    </div>
</div>

<script>
    var kbName = new URLSearchParams(location.search).get('name') || '';
    document.getElementById('kbTitle').textContent = kbName;
    document.getElementById('bcName').textContent = kbName;
    document.title = kbName + ' - Agent WebUI';

    var extEmoji = { pdf:'📕', txt:'📄', md:'📝', csv:'📊', json:'🔧', xlsx:'📗', xls:'📗', doc:'📘', docx:'📘' };
    function emojiForFile(name) {
        var dot = name.lastIndexOf('.'); var ext = dot>=0 ? name.slice(dot+1).toLowerCase() : '';
        return extEmoji[ext] || '📄';
    }

    async function loadFiles() {
        showLoading();
        try {
            var res = await fetch('/chat/api/skb?action=files&name=' + encodeURIComponent(kbName)
                + '&_=' + Date.now(), { cache: 'no-store' });
            var data = await res.json();
            renderFiles(data.files || []);
        } catch(e) {
            document.getElementById('fileList').innerHTML = '<div class="files-empty">목록 로드 실패</div>';
        } finally {
            hideLoading();
        }
    }

    function renderFiles(files) {
        document.getElementById('fileCount').textContent = files.length;
        var list = document.getElementById('fileList');
        if (files.length === 0) { list.innerHTML = '<div class="files-empty">아직 추가된 문서가 없습니다.</div>'; return; }
        list.innerHTML = '';
        files.forEach(function(f) {
            var fileUrl = '/chat/api/kb/file?kb=' + encodeURIComponent(kbName) + '&file=' + encodeURIComponent(f.name);
            var item = document.createElement('div');
            item.className = 'file-item';
            item.innerHTML =
                '<div class="file-ic">' + emojiForFile(f.name) + '</div>' +
                '<div class="file-info">' +
                  '<div class="file-name"><a href="' + fileUrl + '" target="_blank" title="파일 열기" ' +
                    'style="color:inherit;text-decoration:none;" ' +
                    'onmouseover="this.style.color=\'#10b981\'" onmouseout="this.style.color=\'inherit\'">' +
                    f.name + '</a></div>' +
                  '<div class="file-meta">' + f.chunks + '개 청크 · ' + (f.chars||0).toLocaleString() + '자 임베딩됨</div>' +
                '</div>' +
                '<a href="' + fileUrl + '" target="_blank" title="파일 열기" style="display:flex;align-items:center;justify-content:center;width:30px;height:30px;border-radius:8px;color:#aaa;flex-shrink:0;text-decoration:none;" ' +
                  'onmouseover="this.style.background=\'#f0fdf4\';this.style.color=\'#10b981\'" onmouseout="this.style.background=\'transparent\';this.style.color=\'#aaa\'">' +
                  '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>' +
                '</a>' +
                '<button class="file-del" title="삭제"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg></button>';
            item.querySelector('.file-del').onclick = function(){ deleteFile(f.name); };
            list.appendChild(item);
        });
    }

    var ZIP_EXTS = ['.zip', '.gz', '.tar', '.7z', '.rar', '.bz2', '.xz'];
    async function handleFiles(files) {
        if (!kbName || !files || files.length === 0) return;
        var box = document.getElementById('uploading');
        var txt = document.getElementById('uploadingText');
        box.classList.add('show');
        for (var i = 0; i < files.length; i++) {
            var lname = files[i].name.toLowerCase();
            if (ZIP_EXTS.some(function(ext){ return lname.endsWith(ext); })) {
                alert('압축 파일(' + files[i].name + ')은 지식기반에 추가할 수 없습니다.\n파일 내용을 직접 업로드해 주세요.');
                continue;
            }
            txt.textContent = '"' + files[i].name + '" 임베딩 중... (' + (i+1) + '/' + files.length + ')';
            var fd = new FormData();
            fd.append('name', kbName);
            fd.append('file', files[i]);
            try {
                var res = await fetch('/chat/api/skb/add', { method: 'POST', body: fd });
                var data = await res.json();
                if (!data.ok) alert('"' + files[i].name + '" 실패: ' + (data.error||''));
            } catch(e) {
                alert('"' + files[i].name + '" 업로드 실패: ' + e.message);
            }
        }
        box.classList.remove('show');
        document.getElementById('fileInput').value = '';
        loadFiles();
    }

    async function deleteFile(name) {
        if (!confirm('"' + name + '" 문서의 임베딩을 삭제할까요?')) return;
        await fetch('/chat/api/skb?action=delete-file&name=' + encodeURIComponent(kbName)
            + '&source=' + encodeURIComponent(name) + '&_=' + Date.now(), { cache: 'no-store' });
        await loadFiles();
    }

    var dz = document.getElementById('dropzone');
    ['dragenter','dragover'].forEach(function(ev){ dz.addEventListener(ev, function(e){ e.preventDefault(); dz.classList.add('drag'); }); });
    ['dragleave','drop'].forEach(function(ev){ dz.addEventListener(ev, function(e){ e.preventDefault(); dz.classList.remove('drag'); }); });
    dz.addEventListener('drop', function(e){ handleFiles(e.dataTransfer.files); });

    loadFiles();
    initSidebar();
</script>
</body>
</html>
