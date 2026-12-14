import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402
from app.pari_guide import AGENT_GUIDE_PROFILES, WELCOME_GREETING  # noqa: E402


def run_tests() -> None:
    client = TestClient(app)

    # 1-7: Test all seven agents A1..A7 + mission-control
    for agent_id in ["mission-control", "A1", "A2", "A3", "A4", "A5", "A6", "A7"]:
        resp = client.get(f"/api/pari/guide/{agent_id}?site_id=alpha")
        assert resp.status_code == 200, f"Guide failed for {agent_id}: {resp.text}"
        data = resp.json()
        assert data["welcome_greeting"] == WELCOME_GREETING
        assert data["agent_id"] == agent_id
        assert data["initial_explanation"] == AGENT_GUIDE_PROFILES[agent_id]["initial_explanation"]
        assert data["what_it_does"]
        assert data["input_info"]
        assert data["expected_output"]
        assert data["next_step"]
        assert isinstance(data["missing_data"], list)
        print(f"[PASS] GET /api/pari/guide/{agent_id} -> status={data['status']}")

    # 8: Test context-aware status awareness (running & failed client_status)
    running_resp = client.get("/api/pari/guide/A2?site_id=alpha&client_status=running")
    assert running_resp.status_code == 200
    running_data = running_resp.json()
    assert running_data["status"] == "Running"
    assert "building the terrain model" in running_data["live_status_note"].lower()
    print("[PASS] A2 running state context awareness")

    failed_resp = client.get("/api/pari/guide/A2?site_id=alpha&client_status=failed")
    assert failed_resp.status_code == 200
    failed_data = failed_resp.json()
    assert failed_data["status"] == "Failed"
    assert "could not be completed" in failed_data["live_status_note"].lower()
    print("[PASS] A2 failed state context awareness")

    # 9: Test Ask PARI endpoints (purpose, glossary, next step, blank validation)
    q_purpose = client.post(
        "/api/pari/guide/ask",
        json={"agent_id": "A2", "question": "What is the purpose of this agent?", "site_id": "alpha"},
    )
    assert q_purpose.status_code == 200, q_purpose.text
    assert q_purpose.json()["answer"]
    print(f"[PASS] Ask PARI purpose (engine={q_purpose.json()['source_engine']})")

    q_dem = client.post(
        "/api/pari/guide/ask",
        json={"agent_id": "A2", "question": "What is a DEM?", "site_id": "alpha"},
    )
    assert q_dem.status_code == 200, q_dem.text
    assert "elevation" in q_dem.json()["answer"].lower()
    print(f"[PASS] Ask PARI DEM glossary (engine={q_dem.json()['source_engine']})")

    q_next = client.post(
        "/api/pari/guide/ask",
        json={"agent_id": "A1", "question": "What should I do next?", "site_id": "alpha"},
    )
    assert q_next.status_code == 200, q_next.text
    assert q_next.json()["answer"]
    print(f"[PASS] Ask PARI next step (engine={q_next.json()['source_engine']})")

    q_open = client.post(
        "/api/pari/guide/ask",
        json={
            "agent_id": "A5",
            "question": "Why might a candidate landing site be risky here?",
            "site_id": "alpha",
        },
    )
    assert q_open.status_code == 200, q_open.text
    assert q_open.json()["answer"]
    print(f"[PASS] Ask PARI open question on A5 (engine={q_open.json()['source_engine']})")

    q_empty = client.post(
        "/api/pari/guide/ask",
        json={"agent_id": "A1", "question": "   ", "site_id": "alpha"},
    )
    assert q_empty.status_code == 400
    print("[PASS] Ask PARI rejects blank question with HTTP 400")

    # 10: Test TTS Speak endpoint produces valid WAV header
    tts_resp = client.post(
        "/api/pari/speak",
        json={"text": "Welcome to Agent 1. Let's inspect the lunar surface hazards."},
    )
    assert tts_resp.status_code == 200, tts_resp.text
    assert tts_resp.content[:4] == b"RIFF", f"Expected WAV RIFF header, got {tts_resp.content[:16]!r}"
    engine_hdr = tts_resp.headers.get("X-TTS-Engine", "unknown")
    print(f"[PASS] POST /api/pari/speak returned {len(tts_resp.content)} bytes WAV (engine={engine_hdr})")


if __name__ == "__main__":
    run_tests()
