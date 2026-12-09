"""Real-model tests (use the cached 'small' model). Run: pytest -m slow"""
import time, pytest, pathlib
from fastapi.testclient import TestClient
from app.api.server import app
from app.core import models_mgr

S = pathlib.Path(__file__).resolve().parent.parent / "samples"
pytestmark = pytest.mark.slow
need = pytest.mark.skipif(models_mgr.local_path("small") is None, reason="small model not installed")


def wait(c, pid, t=240):
    end = time.time() + t
    while time.time() < end:
        p = c.get(f"/api/projects/{pid}").json()
        if p["status"] in ("done", "error"): return p
        time.sleep(1)
    raise TimeoutError


@need
def test_end_to_end_api_wordlist_and_passage_with_manual(tmp_path):
    with TestClient(app) as c:
        r = c.post("/api/projects/paths", json={"paths": [str(S / "english_word_item1.wav")],
                                                "language": "en", "model": "small"}).json()
        p = wait(c, r[0]["id"])
        assert p["status"] == "done" and p["detected_type"] == "word_list" and len(p["segments"]) == 6
        # edit + autosave round trip
        p["segments"][0]["text"] = "EDITED"
        assert c.put(f"/api/projects/{p['id']}", json={"segments": p["segments"]}).status_code == 200
        assert c.get(f"/api/projects/{p['id']}").json()["segments"][0]["text"] == "EDITED"
        # exports
        for k in ("txt", "docx", "csv", "srt", "json"):
            assert c.post(f"/api/projects/{p['id']}/export", json={"kind": k}).status_code == 200
        # audio served
        assert c.get(f"/api/projects/{p['id']}/audio").headers["content-type"] == "audio/wav"

        # passage + manual transcript regroup
        txt = tmp_path / "m.txt"
        txt.write_text("00:00:00:000 - 00:00:01:000  The weather is very\n"
                       "00:00:01:000 - 00:00:02:200  nice today. We are going <pause>\n"
                       "00:00:03:000 - 00:00:05:900  to the market after {lunch}.\n"
                       "00:00:07:000 - 00:00:09:700  Please bring your books tomorrow morning.\n", encoding="utf-8")
        m = c.post("/api/manuals", files=[("files", ("m.txt", txt.read_bytes()))]).json()[0]
        r = c.post("/api/projects/paths", json={"paths": [str(S / "english_para_item1.wav")], "language": "en",
                                                "model": "small", "start": False}).json()[0]
        c.post(f"/api/projects/{r['id']}/pair", json={"manual_id": m["id"]})
        p = wait(c, r["id"])
        assert p["status"] == "done", p.get("error")
        assert p["manual_report"]["text_unchanged"] and p["manual_report"]["tags_unchanged"]
        texts = [s["text"] for s in p["segments"]]
        assert texts == ["The weather is very nice today.", "We are going <pause> to the market after {lunch}.",
                         "Please bring your books tomorrow morning."], texts
