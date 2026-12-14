"""End-to-end verification covering Part 12 Scenarios 1-6 (YOLO Ready, Missing, 3 Sites, Dynamic Counts, Partial Analysis, Voice & Ask PARI)."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.agents.yolo_detector as yd  # noqa: E402
from app.main import app  # noqa: E402


def run_all_scenarios() -> None:
    closeup = PROJECT_DIR / "public" / "assets" / "lunar-surface-closeup.png"
    dem_img = PROJECT_DIR / "public" / "assets" / "lunar-crater-boulder-dem.png"
    assert closeup.exists() and dem_img.exists()

    with TestClient(app) as client:
        # ------------------------------------------------------------------
        # TEST 1: YOLO Installed & Loaded at Startup + Real Inference + PARI
        # ------------------------------------------------------------------
        st = client.get("/api/a1/status").json()
        assert st["yolo_model"]["model_available"] is True
        assert st["yolo_model"]["lunar_trained"] is True
        assert st["yolo_model"]["lifecycle_status"] == "MODEL_READY"
        assert st["yolo_model"]["warmup_inference_ran"] is True
        assert st["service_statuses"]["yolo_detector"] == "Ready"
        print(
            f"[PASS Test 1a] Startup YOLO Ready: {st['yolo_model']['model_name']} "
            f"({st['yolo_model']['architecture']}, classes={st['yolo_model']['detected_classes']})"
        )

        # Standard combined run on closeup image
        r1 = client.post(
            "/api/a1/analyze",
            files={"file": (closeup.name, closeup.read_bytes(), "image/png")},
            data={"ai_provider": "gemini", "mode": "standard"},
        )
        assert r1.status_code == 200, r1.text
        d1 = r1.json()
        aid1 = d1["analysis_id"]
        assert d1["yolo_inference_ran"] is True
        assert d1["summary"]["total_yolo_detections"] > 0
        assert d1["models"]["yolo"]["status"] == "ready"
        print(
            f"[PASS Test 1b] A1 {aid1}: yolo={d1['summary']['total_yolo_detections']}, "
            f"gemini_obs={d1['summary']['total_gemini_observations']}, "
            f"sites={len(d1['candidate_sites'])}, combined={d1['service_statuses']['combined_analysis']}"
        )

        # PARI Explain Results on aid1
        p1 = client.post(
            "/api/pari/explain-results",
            json={"agent_id": "A1", "analysis_id": aid1, "site_id": "alpha"},
        ).json()
        assert p1["has_results"] is True and p1["analysis_id"] == aid1
        assert "yolo" in p1["explanation"].lower()
        assert str(d1["summary"]["total_yolo_detections"]) in p1["explanation"]
        print(f"[PASS Test 1c] PARI explains live YOLO results for {aid1}")

        # ------------------------------------------------------------------
        # TEST 3: Candidate Sites Schema + Dynamic Site-by-Site Narration
        # Verify on closeup (either valid preliminary sites OR rejected_candidates) AND on Figure-3 (which has a clearing Site Alpha)
        # ------------------------------------------------------------------
        cands_resp = client.get(f"/api/a1/results/{aid1}/candidates").json()
        sites1 = cands_resp["candidate_sites"]
        rejected1 = cands_resp.get("rejected_candidates", d1.get("rejected_candidates", []))
        assert len(sites1) >= 1 or len(rejected1) >= 1, (
            "Expected either valid preliminary candidates or explicit rejected_candidates records"
        )

        fig3 = BACKEND_DIR / "data" / "uploads" / "images" / "IMG-9243E2B95E.jpg"
        if fig3.exists():
            r_fig3 = client.post(
                "/api/a1/analyze",
                files={"file": (fig3.name, fig3.read_bytes(), "image/jpeg")},
                data={"ai_provider": "gemini", "mode": "standard", "min_separation_px": "24"},
            )
            assert r_fig3.status_code == 200, r_fig3.text
            d_fig3 = r_fig3.json()
            cands_fig3 = client.get(f"/api/a1/results/{d_fig3['analysis_id']}/candidates").json()
            sites_check = cands_fig3["candidate_sites"]
            p_check = client.post(
                "/api/pari/explain-results",
                json={"agent_id": "A1", "analysis_id": d_fig3["analysis_id"], "site_id": "alpha"},
            ).json()
        else:
            sites_check = sites1
            p_check = p1

        assert len(sites_check) >= 1, "Expected at least one cleared preliminary candidate site"
        for sc in sites_check:
            assert sc["candidate_id"].startswith("SITE-")
            assert sc["display_name"] in {"Site Alpha", "Site Bravo", "Site Charlie"}
            assert sc["suitability_status"] in {"preliminary", "preliminary_candidate", "requires_human_review"}
            assert isinstance(sc["nearby_hazards"], list)
            assert isinstance(sc["advantages"], list)
            assert isinstance(sc["concerns"], list)
        assert len(p_check["site_explanations"]) == len(sites_check)
        for se in p_check["site_explanations"]:
            assert se["display_name"] in p_check["explanation"]
            assert se["spoken_summary"]
        print(
            f"[PASS Test 3] closeup(cands={len(sites1)}, rejected={len(rejected1)}), "
            f"validated schema on {len(sites_check)} candidate site(s) & individual PARI site explanations",
            flush=True,
        )

        # ------------------------------------------------------------------
        # TEST 4 & TEST 5: Different Image Counts + Partial Analysis (YOLO-only / Gemini disabled)
        # ------------------------------------------------------------------
        r2 = client.post(
            "/api/a1/analyze",
            files={"file": (dem_img.name, dem_img.read_bytes(), "image/png")},
            data={"ai_provider": "yolo", "mode": "high_recall"},
        )
        assert r2.status_code == 200, r2.text
        d2 = r2.json()
        aid2 = d2["analysis_id"]
        assert aid2 != aid1
        assert d2["service_statuses"]["combined_analysis"] == "PARTIAL"
        assert d2["summary"]["total_yolo_detections"] != d1["summary"]["total_yolo_detections"]

        p2 = client.post(
            "/api/pari/explain-results",
            json={"agent_id": "A1", "analysis_id": aid2},
        ).json()
        assert p2["analysis_id"] == aid2
        assert str(d2["summary"]["total_yolo_detections"]) in p2["explanation"]
        assert "gemini vision is unavailable" in p2["explanation"].lower()
        print(
            f"[PASS Tests 4&5] Different image ({aid2}) counts={d2['summary']['total_yolo_detections']} "
            f"(vs {d1['summary']['total_yolo_detections']}), PARTIAL status & PARI update verified"
        )

        # ------------------------------------------------------------------
        # TEST 6: Grounded Ask PARI & TTS Voice Endpoint
        # ------------------------------------------------------------------
        q1 = client.post(
            "/api/pari/ask",
            json={"agent_id": "A1", "analysis_id": aid1, "question": "How many hazards did you detect?"},
        ).json()
        assert str(d1["summary"]["total_detections"]) in q1["answer"]

        q2 = client.post(
            "/api/pari/ask",
            json={"agent_id": "A1", "analysis_id": aid1, "question": "Compare Alpha and Beta"},
        ).json()
        assert "alpha" in q2["answer"].lower() or "no candidate" in q2["answer"].lower()

        spk = client.post("/api/pari/speak", json={"text": p1["explanation"][:400]})
        assert spk.status_code == 200 and spk.content[:4] == b"RIFF"
        print(f"[PASS Test 6] Grounded Ask PARI & TTS voice verified ({len(spk.content)} bytes WAV)")

        # ------------------------------------------------------------------
        # TEST 2: Simulated YOLO Missing (without deleting local .pt weights)
        # ------------------------------------------------------------------
        orig_discover = yd.discover_project_yolo_weights
        try:
            yd.discover_project_yolo_weights = lambda: []  # type: ignore[assignment]
            yd._RUNTIME_LIFECYCLE["lifecycle_status"] = "MODEL_MISSING"
            yd._RUNTIME_LIFECYCLE["warmup_inference_ran"] = False

            st_miss = client.get("/api/a1/status").json()
            assert st_miss["service_statuses"]["yolo_detector"] == "Model Missing"
            assert st_miss["yolo_model"]["lifecycle_status"] == "MODEL_MISSING"

            r_miss = client.post(
                "/api/a1/analyze",
                files={"file": (closeup.name, closeup.read_bytes(), "image/png")},
                data={"ai_provider": "gemini", "mode": "standard"},
            )
            assert r_miss.status_code == 200, r_miss.text
            d_miss = r_miss.json()
            assert d_miss["yolo_inference_ran"] is False
            assert d_miss["summary"]["total_yolo_detections"] == 0

            p_miss = client.post(
                "/api/pari/explain-results",
                json={"agent_id": "A1", "analysis_id": d_miss["analysis_id"]},
            ).json()
            assert "unavailable" in p_miss["explanation"].lower()
            print("[PASS Test 2] YOLO Missing state -> 0 fake YOLO boxes & honest PARI warning verified")
        finally:
            yd.discover_project_yolo_weights = orig_discover
            yd.initialize_lunar_yolo_model(run_warmup_test=True)


if __name__ == "__main__":
    run_all_scenarios()
