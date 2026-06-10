<%@ page contentType="application/json;charset=UTF-8" language="java" isELIgnored="true" %>
<%@ include file="/WEB-INF/views/api/kbrun.jspf" %>
<%@ page import="java.io.*,java.nio.file.*,java.util.regex.*" %>
<%!
    // settings.json 에서 특정 키의 문자열 값 추출 (간단 파서)
    private String jsonGetStr(String json, String key) {
        try {
            Pattern p = Pattern.compile("\"" + Pattern.quote(key) + "\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");
            Matcher m = p.matcher(json);
            if (m.find()) {
                return m.group(1).replace("\\n","\n").replace("\\\"","\"").replace("\\\\","\\");
            }
        } catch(Exception e) {}
        return null;
    }
    // JSON 문자열 이스케이프
    private String jsonEsc(String s) {
        if (s == null) return "";
        return s.replace("\\","\\\\").replace("\"","\\\"").replace("\n","\\n").replace("\r","").replace("\t","\\t");
    }
%>
<%
    response.setHeader("Cache-Control", "no-store");
    response.setHeader("Access-Control-Allow-Origin", "*");

    String settingsPath = application.getRealPath("/WEB-INF/data/settings.json");
    String action = request.getParameter("action");
    if (action == null) action = "get";

    // ─── GET: 현재 설정 + 임베딩 모델 정보 ───────────────────
    if ("get".equals(action)) {
        String cfg = "{}";
        try { cfg = new String(Files.readAllBytes(Paths.get(settingsPath)), "UTF-8"); } catch(Exception e) {}
        // info(KB 통계): kb_server 상주 시에만 조회. CLI 폴백은 6초+ 대기를 유발하므로 생략.
        String info = "{}";
        try {
            String r = runKbHttp(new String[]{"info"});   // HTTP 전용 — 실패 시 빈 값
            if (r != null && r.trim().startsWith("{")) info = r.trim();
        } catch(Exception e) {}
        out.print("{\"ok\":true,\"settings\":" + cfg + ",\"info\":" + info + "}");
        return;
    }

    // ─── SAVE: 설정 저장 (embedModel, ragTemplate 각각 또는 함께) ──
    if ("save".equals(action)) {
        // 기존 설정 읽기
        String existing = "{}";
        try { existing = new String(Files.readAllBytes(Paths.get(settingsPath)), "UTF-8"); } catch(Exception e) {}

        String model        = request.getParameter("embedModel");
        String ragTmpl      = request.getParameter("ragTemplate");
        String cacheThres   = request.getParameter("cacheThreshold");
        String webEngine    = request.getParameter("webSearchEngine");
        String webApiKey    = request.getParameter("webSearchApiKey");
        String webEngineUrl = request.getParameter("webSearchEngineUrl");
        String sessionMin   = request.getParameter("sessionTimeoutMin");

        String curModel      = jsonGetStr(existing, "embedModel");
        String curRagTmpl    = jsonGetStr(existing, "ragTemplate");
        String curWebEngine  = jsonGetStr(existing, "webSearchEngine");
        String curWebApiKey  = jsonGetStr(existing, "webSearchApiKey");
        String curWebEngUrl  = jsonGetStr(existing, "webSearchEngineUrl");
        String curDim     = "1024";
        String curCache   = "0.93";
        String curSessMin = "60";
        try {
            Pattern dp = Pattern.compile("\"embedDim\"\\s*:\\s*(\\d+)");
            java.util.regex.Matcher dm = dp.matcher(existing);
            if (dm.find()) curDim = dm.group(1);
        } catch(Exception e) {}
        try {
            Pattern sp = Pattern.compile("\"sessionTimeoutMin\"\\s*:\\s*(\\d+)");
            java.util.regex.Matcher sm = sp.matcher(existing);
            if (sm.find()) curSessMin = sm.group(1);
        } catch(Exception e) {}

        if (model      != null && !model.trim().isEmpty())      curModel      = model.trim();
        if (ragTmpl    != null)                                  curRagTmpl    = ragTmpl;
        if (cacheThres != null && !cacheThres.trim().isEmpty())  curCache      = cacheThres.trim();
        if (webEngine  != null)                                  curWebEngine  = webEngine.trim();
        if (webApiKey  != null)                                  curWebApiKey  = webApiKey.trim();
        if (webEngineUrl != null)                                curWebEngUrl  = webEngineUrl.trim();
        if (sessionMin != null && !sessionMin.trim().isEmpty())  curSessMin    = sessionMin.trim();

        if (curModel == null || curModel.isEmpty()) curModel = "nlpai-lab/KURE-v1";
        if (curWebEngine == null)  curWebEngine  = "";
        if (curWebApiKey == null)  curWebApiKey  = "";
        if (curWebEngUrl == null)  curWebEngUrl  = "";

        StringBuilder sb = new StringBuilder();
        sb.append("{");
        sb.append("\"embedModel\":\"").append(jsonEsc(curModel)).append("\"");
        sb.append(",\"embedDim\":").append(curDim);
        sb.append(",\"cacheThreshold\":").append(curCache);
        sb.append(",\"sessionTimeoutMin\":").append(curSessMin);
        sb.append(",\"webSearchEngine\":\"").append(jsonEsc(curWebEngine)).append("\"");
        sb.append(",\"webSearchApiKey\":\"").append(jsonEsc(curWebApiKey)).append("\"");
        sb.append(",\"webSearchEngineUrl\":\"").append(jsonEsc(curWebEngUrl)).append("\"");
        if (curRagTmpl != null) {
            sb.append(",\"ragTemplate\":\"").append(jsonEsc(curRagTmpl)).append("\"");
        }
        sb.append("}");

        Files.write(Paths.get(settingsPath), sb.toString().getBytes("UTF-8"));
        out.print("{\"ok\":true}");
        return;
    }

    // ─── REINDEX: 전체 또는 특정 KB 재색인 ──────────────────
    if ("reindex".equals(action)) {
        String kb = request.getParameter("kb");
        String result;
        if (kb != null && !kb.trim().isEmpty()) {
            result = runKb(new String[]{"reindex", kb.trim()});
        } else {
            result = runKb(new String[]{"reindex"});
        }
        out.print(result);
        return;
    }

    out.print("{\"ok\":false,\"error\":\"unknown action\"}");
%>
