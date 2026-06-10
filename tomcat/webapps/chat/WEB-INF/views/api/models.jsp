<%@ page contentType="application/json;charset=UTF-8" language="java" %>
<%@ page import="java.net.*,java.io.*,java.util.*" %>
<%
    response.setHeader("Access-Control-Allow-Origin", "*");

    // vLLM 모델 조회 (OpenAI /v1/models 포맷)
    List<String> vllmModels = new ArrayList<String>();
    try {
        URL vurl = new URL("http://localhost:8000/v1/models");
        HttpURLConnection vc = (HttpURLConnection) vurl.openConnection();
        vc.setRequestMethod("GET");
        vc.setConnectTimeout(2000);
        vc.setReadTimeout(3000);
        BufferedReader vbr = new BufferedReader(new InputStreamReader(vc.getInputStream(), "UTF-8"));
        StringBuilder vsb = new StringBuilder();
        String vl;
        while ((vl = vbr.readLine()) != null) vsb.append(vl);
        vbr.close();
        String vresp = vsb.toString();
        // id 필드 파싱 (간단 파싱)
        int idx = 0;
        while ((idx = vresp.indexOf("\"id\"", idx)) >= 0) {
            idx += 4;
            int colon = vresp.indexOf(":", idx);
            int q1 = vresp.indexOf("\"", colon);
            int q2 = vresp.indexOf("\"", q1 + 1);
            if (q1 >= 0 && q2 > q1) {
                String id = vresp.substring(q1 + 1, q2);
                if (!id.startsWith("modelperm")) vllmModels.add(id);
            }
        }
    } catch (Exception ve) { /* vLLM 미응답 시 무시 */ }

    // Ollama 모델 조회
    String ollamaJson = "{\"models\":[]}";
    try {
        URL ourl = new URL("http://localhost:11434/api/tags");
        HttpURLConnection oc = (HttpURLConnection) ourl.openConnection();
        oc.setRequestMethod("GET");
        oc.setConnectTimeout(2000);
        oc.setReadTimeout(4000);
        BufferedReader obr = new BufferedReader(new InputStreamReader(oc.getInputStream(), "UTF-8"));
        StringBuilder osb = new StringBuilder();
        String ol;
        while ((ol = obr.readLine()) != null) osb.append(ol);
        obr.close();
        ollamaJson = osb.toString();
    } catch (Exception oe) { /* Ollama 미응답 시 무시 */ }

    // vLLM 모델을 ollama 포맷으로 변환해 앞에 추가
    if (!vllmModels.isEmpty()) {
        StringBuilder extra = new StringBuilder();
        for (String mid : vllmModels) {
            String displayName = "vLLM_" + mid + "_NVFP4";
            extra.append("{\"name\":\"").append(displayName)
                 .append("\",\"details\":{\"family\":\"vllm\",\"parameter_size\":\"31B\",\"quantization_level\":\"NVFP4\"},\"size\":0},");
        }
        // ollamaJson의 models 배열 앞에 삽입
        int arrStart = ollamaJson.indexOf("[");
        int arrEnd   = ollamaJson.lastIndexOf("]");
        String inner = (arrStart >= 0 && arrEnd > arrStart) ? ollamaJson.substring(arrStart + 1, arrEnd).trim() : "";
        String merged = "{\"models\":[" + extra.toString() + (inner.isEmpty() ? "" : inner) + "]}";
        out.print(merged);
    } else {
        out.print(ollamaJson);
    }
%>
