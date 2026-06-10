<%@ page contentType="text/event-stream;charset=UTF-8" language="java" %>
<%@ page import="java.net.*,java.io.*" %>
<%@ page import="java.util.regex.*" %>
<%
    response.setHeader("Cache-Control", "no-cache");
    response.setHeader("X-Accel-Buffering", "no");
    response.setHeader("Access-Control-Allow-Origin", "*");
    response.setCharacterEncoding("UTF-8");

    // POST body 읽기
    StringBuilder reqBody = new StringBuilder();
    BufferedReader reqReader = request.getReader();
    String reqLine;
    while ((reqLine = reqReader.readLine()) != null) reqBody.append(reqLine);

    String bodyStr = reqBody.toString();

    // ── repeat_penalty 안전장치 (RAG 항목 누락 방지) ────────────────────
    bodyStr = bodyStr.replaceAll("\"repeat_penalty\"\\s*:\\s*[0-9]+(?:\\.[0-9]+)?",
                                 "\"repeat_penalty\":1.0");

    PrintWriter pw = response.getWriter();

    // ── vLLM(OpenAI 포맷) 호출 후 ollama 포맷으로 변환해 프런트에 전달 ──
    // 모델명을 vLLM served-model-name 으로 교체, max_tokens 주입(출력 공간 확보)
    String vllmBody = bodyStr.replaceFirst(
        "\"model\"\\s*:\\s*\"[^\"]*\"",
        "\"model\":\"gemma4\",\"max_tokens\":2048"
    );

    try {
        URL url = new URL("http://localhost:8000/v1/chat/completions");
        HttpURLConnection conn = (HttpURLConnection) url.openConnection();
        conn.setRequestMethod("POST");
        conn.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
        conn.setDoOutput(true);
        conn.setConnectTimeout(5000);
        conn.setReadTimeout(300000);

        try (OutputStream os = conn.getOutputStream()) {
            os.write(vllmBody.getBytes("UTF-8"));
        }

        // OpenAI SSE → ollama SSE 변환
        // OpenAI: data: {"choices":[{"delta":{"content":"..."},"finish_reason":null}]}
        // ollama: {"message":{"content":"..."},"done":false}
        BufferedReader br = new BufferedReader(new InputStreamReader(conn.getInputStream(), "UTF-8"));
        String line2;
        Pattern contentPat = Pattern.compile("\"content\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");
        Pattern finishPat  = Pattern.compile("\"finish_reason\"\\s*:\\s*\"stop\"");

        while ((line2 = br.readLine()) != null) {
            if (!line2.startsWith("data: ")) continue;
            String payload = line2.substring(6).trim();
            if ("[DONE]".equals(payload)) {
                pw.print("data: {\"done\":true}\n\n");
                pw.flush();
                break;
            }
            // finish_reason: stop → done
            if (finishPat.matcher(payload).find()) {
                pw.print("data: {\"message\":{\"content\":\"\"},\"done\":true}\n\n");
                pw.flush();
                continue;
            }
            // delta content 추출
            Matcher m = contentPat.matcher(payload);
            if (m.find()) {
                // 이미 JSON 이스케이프된 문자열이므로 그대로 사용
                String escaped = m.group(1);
                pw.print("data: {\"message\":{\"content\":\"" + escaped + "\"},\"done\":false}\n\n");
                pw.flush();
            }
        }
        br.close();

    } catch (Exception e) {
        // vLLM 불가 시 ollama 폴백
        try {
            URL fallbackUrl = new URL("http://localhost:11434/api/chat");
            HttpURLConnection fb = (HttpURLConnection) fallbackUrl.openConnection();
            fb.setRequestMethod("POST");
            fb.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
            fb.setDoOutput(true);
            fb.setConnectTimeout(3000);
            fb.setReadTimeout(300000);
            try (OutputStream os = fb.getOutputStream()) {
                os.write(bodyStr.getBytes("UTF-8"));
            }
            BufferedReader br2 = new BufferedReader(new InputStreamReader(fb.getInputStream(), "UTF-8"));
            String l2;
            while ((l2 = br2.readLine()) != null) {
                pw.print("data: " + l2 + "\n\n");
                pw.flush();
            }
            br2.close();
            pw.print("data: [DONE]\n\n");
            pw.flush();
        } catch (Exception e2) {
            pw.print("data: {\"error\":\"vLLM: " + e.getMessage().replace("\"","'") +
                     " / ollama fallback: " + e2.getMessage().replace("\"","'") + "\"}\n\n");
            pw.flush();
        }
    }
%>
