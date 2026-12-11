"""Start the lab's Temporal ReleaseWorkflow for test-broker and wait for COMPLETED. Usage: temporal.py <ca.pem> <image-tag> <workflow-id>.
Stdlib only; talks to the Temporal Web API over the tailnet with the internal CA. Starting is not success: only COMPLETED passes."""
import base64
import http.cookiejar
import json
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://temporal-ui.trantor.internal"
DONE, RUNNING = "WORKFLOW_EXECUTION_STATUS_COMPLETED", "WORKFLOW_EXECUTION_STATUS_RUNNING"


def main(ca, tag, wid, deadline=1800):
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=ca)),
                                     urllib.request.HTTPCookieProcessor(jar))

    def call(url, body=None, headers=None):
        req = urllib.request.Request(url, method="GET" if body is None else "POST", headers={"content-type": "application/json", **(headers or {})},
                                     data=None if body is None else json.dumps(body).encode())
        try:
            with op.open(req, timeout=20) as r:
                raw = r.read()  # the UI front page (fetched for the CSRF cookie) is HTML, not JSON
                return r.status, json.loads(raw) if "json" in r.headers.get("content-type", "") and raw else {}
        except urllib.error.HTTPError as e:
            return e.code, {}

    call(BASE + "/")
    csrf = next((c.value for c in jar if c.name == "_csrf"), "")
    if not csrf:
        sys.exit("Temporal UI issued no CSRF cookie")
    url = f"{BASE}/api/v1/namespaces/default/workflows/{urllib.parse.quote(wid, safe='')}"
    inp = {"ServiceName": "test-broker", "Environment": "prod", "ProvisionDB": False, "ImageTag": tag}
    code, out = call(url, {
        "workflowType": {"name": "ReleaseWorkflow"}, "taskQueue": {"name": "terminus-platform"},
        "input": {"payloads": [{"metadata": {"encoding": base64.b64encode(b"json/plain").decode()},
                                "data": base64.b64encode(json.dumps(inp, separators=(",", ":")).encode()).decode()}]},
        "workflowIdReusePolicy": "WORKFLOW_ID_REUSE_POLICY_REJECT_DUPLICATE", "workflowExecutionTimeout": f"{deadline}s"}, {"X-CSRF-Token": csrf})
    if code == 409:  # an earlier attempt of this same run started it: follow that execution
        code, out = call(url)
        out = {"runId": (out.get("workflowExecutionInfo", {}).get("execution") or {}).get("runId")}
    elif code != 200:
        sys.exit(f"ReleaseWorkflow start returned HTTP {code}")
    run = out.get("runId") or sys.exit("no runId; starting is not success")
    end, state = time.monotonic() + deadline, None
    while time.monotonic() < end:
        _, d = call(url + "?" + urllib.parse.urlencode({"execution.runId": run}))
        state = d.get("workflowExecutionInfo", {}).get("status")
        if state == DONE:
            print(json.dumps({"workflow_id": wid, "run_id": run, "status": "COMPLETED"}))
            return
        if state != RUNNING:
            sys.exit(f"ReleaseWorkflow {wid}/{run} ended {state}")
        time.sleep(15)
    sys.exit(f"ReleaseWorkflow {wid}/{run} not terminal within {deadline}s")


if __name__ == "__main__":
    main(*sys.argv[1:4])
