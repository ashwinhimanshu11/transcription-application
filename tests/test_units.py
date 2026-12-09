import io, zipfile, docx, pytest
from app.core import timestamps, filters, sentences, manual, classify
from app.core.schema import Project, Segment, Word
from app import exporters


def test_timestamp_formats():
    assert timestamps.fmt(3661.5, "HH:MM:SS:mmm") == "01:01:01:500"
    assert timestamps.fmt(3661.5, "HH:MM:SS.mmm") == "01:01:01.500"
    assert timestamps.fmt(3661.5, "H:MM:SS.mmm") == "1:01:01.500"
    assert timestamps.fmt(1.2345, "seconds") == "1.234" or timestamps.fmt(1.2345, "seconds") == "1.235"
    for f in ("HH:MM:SS:mmm", "HH:MM:SS.mmm", "H:MM:SS.mmm"):
        assert abs(timestamps.parse(timestamps.fmt(75.25, f)) - 75.25) < 1e-6


def test_filters():
    base = {"text": "hello", "avg_logprob": -0.3, "no_speech": 0.1, "compression": 1.0}
    assert filters.judge(base, -10, "word_list")[0] == "keep"
    assert filters.judge({**base, "text": "Thanks for watching"}, -10, "word_list")[0] == "drop"
    assert filters.judge({**base, "text": "la la la la la la"}, -10, "word_list")[0] == "drop"
    assert filters.judge(base, -60, "word_list")[0] == "drop"             # too quiet
    assert filters.judge({**base, "avg_logprob": -1.2}, -10, "word_list") == ("keep", ["uncertain"])
    assert filters.judge({**base, "avg_logprob": -2.2}, -10, "word_list")[0] == "unclear"


def W(t, s, e): return {"text": t, "start": s, "end": e, "prob": 1, "seg_lp": -0.2}


def test_sentence_grouping_punct_and_pause():
    ws = [W("Hello", 0, .4), W("there.", .45, .9), W("How", 1.0, 1.3), W("are", 1.35, 1.6), W("you", 1.65, 1.9),
          W("fine", 3.0, 3.3)]
    g = sentences.group_words(ws, "en")
    assert [" ".join(w["text"] for w in x) for x in g] == ["Hello there.", "How are you", "fine"]
    hi = [W("यह", 0, .3), W("घर", .35, .6), W("है।", .65, .9), W("वह", 1.0, 1.2), W("नहीं", 1.25, 1.5)]
    assert len(sentences.group_words(hi, "hi")) == 2


def test_tokenizer_preserves_tags():
    t = manual.tokenize("hello <NOISE>cough cough</NOISE> world <pause> {sorry} ok{fix}")
    assert t == ["hello", "<NOISE>cough cough</NOISE>", "world", "<pause>", "{sorry}", "ok", "{fix}"]


def test_merge_regroups_and_keeps_text():
    rows = [{"start": 0, "end": .5, "text": "The cat"}, {"start": .5, "end": 1, "text": "sat <pause> down."},
            {"start": 1, "end": 1.5, "text": "It {was} <NOISE>cough</NOISE> happy."}]
    words = [W(w, i * .3, i * .3 + .25) for i, w in enumerate("The cat sat down. It was happy.".split())]
    for w in words[4:]: w["start"] += 1.0; w["end"] += 1.0     # a pause before 'It'
    segs, rep = manual.merge_with_asr(rows, words, [(0, 1.2), (2.2, 3.2)], "en", "passage")
    assert rep["text_unchanged"] and rep["tags_unchanged"]
    assert [s["text"] for s in segs] == ["The cat sat <pause> down.", "It {was} <NOISE>cough</NOISE> happy."]
    assert segs[0]["end"] <= segs[1]["start"]


def test_verify_detects_change():
    rows = [{"text": "a b c"}]
    assert not manual.verify(rows, [{"text": "a b d"}])["text_unchanged"]


def test_wordlist_merge_pairs_with_regions():
    rows = [{"start": None, "end": None, "text": "पानी"}, {"start": None, "end": None, "text": "घर <pause>"}]
    segs, rep = manual.merge_with_asr(rows, [], [(0.1, .5), (2.0, 2.4)], "hi", "word_list")
    assert [s["text"] for s in segs] == ["पानी", "घर <pause>"] and not rep["count_mismatch"]
    assert segs[1]["start"] == 2.0


def test_pair_suggestion_by_duration():
    s = manual.suggest_pairs([{"id": "a1", "duration": 10}, {"id": "a2", "duration": 30}],
                             [{"id": "t1", "duration": 29.5}, {"id": "t2", "duration": 10.4}])
    assert {(x["audio"], x["transcript"]) for x in s} == {("a1", "t2"), ("a2", "t1")}


def test_parse_docx_and_txt(tmp_path):
    d = docx.Document(); t = d.add_table(rows=1, cols=3)
    for c, h in zip(t.rows[0].cells, ["Start", "End", "Transcript"]): c.text = h
    r = t.add_row().cells; r[0].text, r[1].text, r[2].text = "00:00:01:000", "00:00:02:500", "नमस्ते <pause> दुनिया"
    p = tmp_path / "m.docx"; d.save(p)
    rows = manual.parse_manual(str(p))
    assert rows == [{"start": 1.0, "end": 2.5, "text": "नमस्ते <pause> दुनिया"}]
    q = tmp_path / "m.txt"; q.write_text("00:00:00:000 - 00:00:01:000  hello {x}\nplain line\n", encoding="utf-8")
    assert manual.parse_manual(str(q))[0] == {"start": 0.0, "end": 1.0, "text": "hello {x}"}
    assert manual.parse_manual(str(q))[1]["start"] is None


def proj(ctype="passage"):
    return Project(audio_path="/x/a.wav", name="a.wav", detected_type=ctype, detected_language="hi",
                   segments=[Segment(start=0, end=1, text="नमस्ते", flags=["uncertain"],
                                     words=[Word(start=0, end=1, text="नमस्ते")]),
                             Segment(start=2, end=3, text="દૂધ")])


def test_exports_unicode_everywhere():
    p = proj()
    txt = exporters.render("txt", p, {}).decode("utf-8")
    assert txt.splitlines()[0] == "00:00:00:000 - 00:00:01:000  नमस्ते [?]"
    assert "દૂધ" in exporters.render("csv", p, {}).decode("utf-8")
    assert "નમસ્તે" not in exporters.render("srt", p, {}).decode() and "-->" in exporters.render("srt", p, {}).decode()
    assert "દૂધ" in exporters.render("json", p, {}).decode("utf-8")
    d = docx.Document(io.BytesIO(exporters.render("docx", p, {})))
    cells = [[c.text for c in r.cells] for r in d.tables[0].rows]
    assert cells[0] == ["Start", "End", "Transcript"] and cells[1][2] == "नमस्ते [?]" and cells[2][2] == "દૂધ"


def test_export_modes():
    p = proj("word_list")
    assert exporters.render("txt", p, {"wordlist_mode": "per_clip", "mark_uncertain": False}).decode().strip() == \
        "00:00:00:000 - 00:00:03:000  नमस्ते, દૂધ"
    assert exporters.render("txt", p, {"layout": "start_only", "timestamp_format": "seconds"}).decode().startswith("0.000  ")
    pp = proj("passage")
    assert len(exporters.render("txt", pp, {"passage_mode": "word"}).decode().splitlines()) == 2


def test_never_overwrite_silently(tmp_path):
    a = tmp_path / "clip.wav"; a.write_bytes(b"x")
    p = proj(); p.audio_path = str(a)
    path, st = exporters.save_next_to_audio(p, "txt", {})
    assert st == "saved" and path.endswith("clip.txt")
    (tmp_path / "clip.txt").write_text("KEEP")
    path, st = exporters.save_next_to_audio(p, "txt", {})
    assert st == "exists" and (tmp_path / "clip.txt").read_text() == "KEEP"
    assert exporters.save_next_to_audio(p, "txt", {}, overwrite=True)[1] == "saved"


def test_classify():
    wl = [(i * 2.0, i * 2.0 + .5) for i in range(6)]
    assert classify.classify(wl, 12, "x.wav")[0] == "word_list"
    para = [(0, 4), (4.3, 9), (9.2, 14)]
    assert classify.classify(para, 14, "x.wav")[0] == "passage"


def test_memory_preflight_refuses_instead_of_oom(monkeypatch):
    from app.core import transcribe as T, models_mgr
    monkeypatch.setattr(models_mgr, "memory", lambda: {"available_mb": 1500, "total_mb": 8000})
    monkeypatch.setattr(models_mgr, "local_path", lambda n: "/x")
    monkeypatch.delenv("GTS_SKIP_MEMCHECK", raising=False)
    T._cache.clear()
    with pytest.raises(T.NotEnoughMemory) as e:
        T.get_model("large-v3")
    assert "small" in str(e.value) and "1.5 GB" in str(e.value)


def test_crashed_running_job_becomes_error_not_requeue(tmp_path, monkeypatch):
    from app.jobs import store
    p = Project(audio_path="/x/a.wav", name="a.wav", status="running"); store.save(p)
    q = store.Queue()
    got = store.load(p.id)
    assert got.status == "error" and "memory" in got.error and q.q.empty()
