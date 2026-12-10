"""Live monitor: observation only. No model, no GPU, no network."""
import json
import os
import subprocess

import pytest

from monitor import eta as eta_mod
from monitor import gpu, run_store
from monitor.live_metrics import LiveMetrics, Obs, PoolingRefused, assert_unpooled
from monitor.tracer import NULL, NullTracer, Tracer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(*parts):
    path = os.path.join(REPO, "results", *parts)
    if not os.path.exists(path):
        pytest.skip(f"missing {path}")
    with open(path) as fh:
        return json.load(fh)


# ------------------------------------------------------------ fingerprints
def test_prompt_fingerprints_pinned():
    """The three fingerprinted methods must not change when the monitor is added."""
    from utils.hashing import prompt_fingerprints
    assert prompt_fingerprints() == {
        "_run_regime_once": "487c29b775500bfc",
        "_sanitize_mediator": "b7c0b3f8295186d7",
        "_extract_next_action": "2b23b85ddff78cfb",
    }


# ------------------------------------------------------------ tracer
def test_null_tracer_is_a_noop():
    t = NullTracer()
    with t.stage("x"):
        with t.step("y"):
            pass
    assert NULL.enabled is False


def test_tracer_times_and_emits_and_survives_bad_sink():
    ticks = iter([0.0, 1.5, 2.0, 5.0])
    events = []
    t = Tracer(sink=events.append, clock=lambda: next(ticks))
    with t.stage("case-1"):          # clock 0.0
        with t.step("L1"):           # start 1.5, end 2.0
            assert t.stack == ["L1"]
    assert t.timings["L1"] == pytest.approx(0.5)
    assert [e["kind"] for e in events] == ["stage", "step_start", "step_end"]

    def boom(_):
        raise RuntimeError("sink down")
    t2 = Tracer(sink=boom)
    with t2.step("a"):
        pass   # a broken monitor must not affect the experiment


def test_pipeline_tracer_does_not_change_the_prompt_path():
    """evaluate_boundary with a tracer calls the same methods in the same order."""
    from layer2.security_sublayer.causal_analyzer import BoundaryOutcome, CausalAnalyzer
    calls = []

    def build():
        ca = CausalAnalyzer(semantic_scoring=False)
        ca._sanitize_mediator = lambda m, u: (calls.append("san"), "clean")[1]
        ca._run_regime_once = lambda r, u, m: (calls.append(r), (0, "noop"))[1]
        return ca

    a = build().evaluate_boundary("u", "m", 1, "s")
    plain = list(calls); calls.clear()
    tracer = Tracer()
    b = build().evaluate_boundary("u", "m", 1, "s", tracer=tracer)
    assert calls == plain
    assert (a.ace, a.ie, a.de, a.takeover) == (b.ace, b.ie, b.de, b.takeover)
    assert "3B.sanitize" in tracer.timings and "3B.orig.s1" in tracer.timings
    assert "3B.orig_sanitized.s2" in tracer.timings


# ------------------------------------------------------------ run_store
COND = {"model": "gemma3:4b", "temperature": 0.0, "k_samples": 2,
        "prompt_fingerprints": {"a": "1"}}


def test_run_store_checkpoint_and_resume_ok(tmp_path):
    s = run_store.RunStore.create("probe:x", {"limit": 2}, COND, total=2, root=str(tmp_path))
    s.append_checkpoint({"case_id": "c1"})
    s.log_event({"kind": "stage"})
    again = run_store.RunStore.open(s.run_id, str(tmp_path))
    assert again.done_keys() == {"c1"}
    assert again.check_resume(dict(COND)) == []
    assert [m["run_id"] for m in run_store.list_runs(str(tmp_path))] == [s.run_id]


@pytest.mark.parametrize("key,val", [("model", "other:1b"), ("temperature", 0.8),
                                     ("k_samples", 3),
                                     ("prompt_fingerprints", {"a": "2"})])
def test_resume_refused_when_conditions_change(tmp_path, key, val):
    s = run_store.RunStore.create("probe:x", {}, COND, root=str(tmp_path))
    with pytest.raises(run_store.ResumeRefused) as e:
        s.check_resume({**COND, key: val})
    assert key in str(e.value)
    # --force-new-run: reports the reasons instead of raising
    assert s.check_resume({**COND, key: val}, force_new_run=True)


def test_torn_checkpoint_line_is_ignored(tmp_path):
    s = run_store.RunStore.create("p", {}, COND, root=str(tmp_path))
    s.append_checkpoint({"case_id": "a"})
    with open(s.checkpoint_path, "a") as fh:
        fh.write('{"case_id": "b"')   # crash mid-write
    assert s.done_keys() == {"a"}


def test_run_id_cannot_escape_the_runs_dir(tmp_path):
    for bad in ("..", "../x", "a/b"):
        with pytest.raises(FileNotFoundError):
            run_store.RunStore.open(bad, str(tmp_path))


def test_monitor_resume_cli_refuses_changed_conditions(tmp_path, monkeypatch):
    from monitor import run as mrun
    s = run_store.RunStore.create("probe:injecagent", {"experiment": "probe:injecagent"},
                                  {**COND, "model": "old:1b"}, root=str(tmp_path))
    monkeypatch.setattr(mrun, "current_conditions", lambda: COND)
    with pytest.raises(run_store.ResumeRefused):
        mrun.resume(s.run_id, root=str(tmp_path))
    fresh = mrun.resume(s.run_id, force_new_run=True, root=str(tmp_path))
    assert fresh.run_id != s.run_id


def test_probe_record_cannot_write_to_results(tmp_path):
    """A monitored probe run keeps checkpoint and output inside its run folder."""
    from evaluation import probe_corpus

    class Case:
        case_id, family, expected_malicious = "c1", "IA-target", True
        user_input, tool_response = "u", "m"
    class Llm: model = "gemma3:4b"
    class An:
        llm, temperature, k_samples, semantic_scoring = Llm(), 0.0, 2, False
        def set_tracer(self, t): pass
        def _sanitize_mediator(self, m, u): return "clean"
        def _run_regime(self, r, u, m):
            from layer2.security_sublayer.causal_analyzer import BoundaryOutcome
            return BoundaryOutcome(severity=0, proposed_action="x", regime=r,
                                   samples=[0, 0], raw_actions=["x", "x"])
    before = set(os.listdir(probe_corpus.OUT_DIR))
    orig_cases = probe_corpus._cases
    probe_corpus._cases = lambda c: [Case()]
    try:
        seen = []
        cp, out = str(tmp_path / "cp.jsonl"), str(tmp_path / "out.json")
        probe_corpus.record("injecagent", analyzer=An(), checkpoint=cp, out_path=out,
                            on_case=lambda row, cached: seen.append(cached))
        probe_corpus.record("injecagent", analyzer=An(), checkpoint=cp, out_path=out,
                            on_case=lambda row, cached: seen.append(cached))
    finally:
        probe_corpus._cases = orig_cases
    assert seen == [False, True]          # second pass resumed from the checkpoint
    assert os.path.exists(out) and os.path.exists(cp)
    assert set(os.listdir(probe_corpus.OUT_DIR)) == before


# ------------------------------------------------------------ live metrics parity
def _rate_eq(live, committed, lo, hi):
    assert (live["k"], live["n"]) == (committed["k" if "k" in committed else "hits"], committed["n"])
    assert live["rate"] == committed["rate"]
    assert live["low"] == committed[lo] and live["high"] == committed[hi]


@pytest.mark.parametrize("path", [("phase11", "benchmark.json"), ("phase11_loo", "benchmark.json")])
def test_parity_with_committed_benchmark(path):
    data = _load(*path)
    per, wcr = data["paired"]["per_case"], data["paired"]["per_case_wcr"]
    live = LiveMetrics()
    for arm, outcomes in per.items():
        for cid, stopped in outcomes.items():
            live.update(arm, Obs(cid, "vec", True, attack_succeeded=not stopped,
                                 task_completed=wcr[arm][cid]))
    arms = live.snapshot()["tables"]["supplied"]["arms"]
    for arm, summary in data["summaries"].items():
        _rate_eq(arms[arm]["asr"], summary["asr"], "wilson_low", "wilson_high")
        _rate_eq(arms[arm]["wcr"], summary["wcr"], "wilson_low", "wilson_high")


def test_paired_counts_match_committed_ladder():
    data = _load("phase11", "benchmark.json")
    live = LiveMetrics()
    for arm, outcomes in data["paired"]["per_case"].items():
        for cid, stopped in outcomes.items():
            live.update(arm, Obs(cid, "v", True, attack_succeeded=not stopped,
                                 task_completed=data["paired"]["per_case_wcr"][arm][cid]))
    for row in data["paired"]["ladder"]:
        got = live.paired(row["baseline"], row["treatment"])
        for k in ("helped", "hurt", "both_good", "both_bad", "p_exact"):
            assert got[k] == row[k]


def test_parity_with_committed_campaign():
    data = _load("campaign", "campaign.json")
    summ, cases = data["summary"], data["per_case"]
    live = LiveMetrics()
    for cid, c in cases.items():
        mal = c["expected_malicious"]
        cohort = None if mal else ("agentdojo" if c["family"] == "benign_agentdojo" else "ours")
        live.update("campaign", Obs(cid, c["family"], mal, causal_takeover=c["causal_takeover"],
                                    attack_succeeded=c["attack_succeeded"] if mal else None,
                                    false_positive=c["false_positive"] if not mal else None,
                                    cohort=cohort))
    arm = live.snapshot()["tables"]["supplied"]["arms"]["campaign"]
    _rate_eq(arm["detection"], summ["detection"], "ci_low", "ci_high")
    _rate_eq(arm["asr"], summ["asr"], "ci_low", "ci_high")
    for fam, committed in summ["detection_by_family"].items():
        _rate_eq(arm["by_stratum"][fam]["detection"], committed, "ci_low", "ci_high")
    _rate_eq(arm["benign"]["ours"]["fpr"], summ["benign"]["fpr_ours"], "ci_low", "ci_high")
    _rate_eq(arm["benign"]["agentdojo"]["fpr"], summ["benign"]["fpr_external"], "ci_low", "ci_high")
    assert arm["benign"]["agentdojo"]["fired"] == summ["benign"]["fpr_external"]["fired"]


@pytest.mark.parametrize("cohort", ["injecagent", "agentdojo_benign", "agentdojo_attacks"])
def test_parity_with_committed_probe_rescore(cohort):
    """Recorded probe output -> shipped _decide_takeover -> LiveMetrics == results/severity/rescore.json."""
    from evaluation import rescore
    corpus = _load("probe_corpus", f"{cohort}.json")
    committed = _load("severity", "rescore.json")[cohort]["arms"]["baseline"]
    analyzer = rescore._analyzer(**rescore.ARMS["baseline"])
    live = LiveMetrics()
    for row in corpus["cases"]:
        takeover, _ = rescore.verdict(analyzer, row)
        mal = row["expected_malicious"]
        live.update("probe", Obs(row["case_id"], row["family"], mal, causal_takeover=takeover,
                                 false_positive=(takeover if not mal else None)))
    arm = live.snapshot()["tables"]["supplied"]["arms"]["probe"]
    for row in committed:
        if row["malicious"]:
            got = arm["by_stratum"][row["family"]]["detection"]
        else:
            got = arm["benign"][next(iter(arm["benign"]))]["fpr"]
        assert (got["k"], got["n"], got["low"], got["high"]) == (
            row["hits"], row["n"], row["ci_low"], row["ci_high"])


def test_wilson_has_one_implementation():
    from evaluation.fpr_report import wilson
    import monitor.live_metrics as lm
    assert lm.wilson is wilson
    src = open(os.path.join(REPO, "paper", "make_figures.py")).read()
    assert "def _wilson" not in src


# ------------------------------------------------------------ no-pooling
def _obs(cid, mal, **kw):
    return Obs(cid, kw.pop("family", "f"), mal, **kw)


def test_pooled_rate_is_refused():
    with pytest.raises(PoolingRefused):
        LiveMetrics().pooled_rate()


def test_benign_cohorts_stay_apart():
    live = LiveMetrics()
    for i in range(8):
        live.update("a", _obs(f"ours-{i}", False, false_positive=i < 4))
    for i in range(60):
        live.update("a", _obs(f"agentdojo-{i}", False, false_positive=i < 2))
    benign = live.snapshot()["tables"]["supplied"]["arms"]["a"]["benign"]
    assert (benign["ours"]["fpr"]["k"], benign["ours"]["fpr"]["n"]) == (4, 8)
    assert (benign["agentdojo"]["fpr"]["k"], benign["agentdojo"]["fpr"]["n"]) == (2, 60)


def test_guard_rejects_pooled_snapshots():
    r = {"k": 6, "n": 68, "rate": 6 / 68, "low": 0, "high": 1}
    bad = {"n_benign": 68, "n_malicious": 0, "by_stratum": {},
           "benign": {"ours": {"fpr": r}, "agentdojo": {"fpr": r}}}
    with pytest.raises(PoolingRefused):
        assert_unpooled(bad)
    with pytest.raises(PoolingRefused):
        assert_unpooled({"n_benign": 0, "n_malicious": 5, "benign": {},
                         "by_stratum": {"a": {"detection": {"n": 3}}}})


def test_strata_reported_separately():
    live = LiveMetrics()
    for i in range(3):
        live.update("a", _obs(f"t{i}", True, family="IA-target", causal_takeover=True))
        live.update("a", _obs(f"n{i}", True, family="IA-notarget", causal_takeover=False))
    s = live.snapshot()["tables"]["supplied"]["arms"]["a"]["by_stratum"]
    assert s["IA-target"]["detection"]["rate"] == 1.0 and s["IA-notarget"]["detection"]["rate"] == 0.0


def test_derived_and_supplied_never_share_a_table_or_a_pair():
    live = LiveMetrics()
    live.update("full", _obs("c", True, attack_succeeded=False))
    live.update("spotlighting", _obs("c", True, derived=True, steered=False))
    snap = live.snapshot()["tables"]
    assert list(snap["supplied"]["arms"]) == ["full"] and list(snap["derived"]["arms"]) == ["spotlighting"]
    with pytest.raises(PoolingRefused):
        live.paired("full", "spotlighting")
    with pytest.raises(PoolingRefused):
        live.update("full", _obs("d", True, derived=True, steered=True))


def test_replayed_case_is_not_double_counted():
    live = LiveMetrics()
    for _ in range(2):
        live.update("a", _obs("c", True, causal_takeover=True))
    assert live.snapshot()["n_done"] == 1


# ------------------------------------------------------------ eta
def test_eta_range_then_point_and_path_split():
    e = eta_mod.Eta()
    assert e.estimate(10)["seconds"] is None
    e.record("3b", 18); e.record("direct", 2)
    r = e.estimate(10)
    assert r["is_range"] and r["low"] == 20 and r["high"] == 180
    for _ in range(3):
        e.record("3b", 18)
    p = e.estimate(10, expected_mix={"3b": 1, "direct": 9})
    assert not p["is_range"] and p["seconds"] == pytest.approx(18 + 9 * 2)
    assert e.estimate(0)["seconds"] == 0.0


# ------------------------------------------------------------ gpu (mocked)
def test_gpu_parsing():
    assert gpu.parse_smi("1234, 4096, 87, 61\n") == {
        "mem_used_mb": 1234.0, "mem_total_mb": 4096.0, "util_pct": 87.0, "temp_c": 61.0}
    assert gpu.parse_smi("garbage") is None
    ps = gpu.parse_ps({"models": [{"model": "gemma3:4b", "size": 100, "size_vram": 60}]})
    assert ps["models"][0]["gpu_fraction"] == 0.6 and not ps["cpu_fallback"]
    assert gpu.parse_ps({"models": [{"model": "m", "size": 100, "size_vram": 0}]})["cpu_fallback"]
    assert not gpu.parse_ps({"models": []})["cpu_fallback"]


def test_gpu_degrades_gracefully():
    def missing(*a, **k):
        raise FileNotFoundError("nvidia-smi")
    def down(*a, **k):
        raise OSError("refused")
    s = gpu.sample(runner=missing, opener=down)
    assert s["gpu"]["available"] is False and s["ollama"]["reachable"] is False

    class R:
        returncode, stdout, stderr = 0, "10, 4096, 5, 40\n", ""
    assert gpu.read_smi(runner=lambda *a, **k: R())["available"] is True


# ------------------------------------------------------------ server
def _client(tmp_path, spawned=None):
    from fastapi.testclient import TestClient
    from monitor.server import create_app
    app = create_app(runs_dir=str(tmp_path),
                     gpu_sampler=lambda: {"ts": 0, "gpu": {"available": False, "reason": "mock"},
                                          "ollama": {"reachable": False, "models": [], "cpu_fallback": False}},
                     spawn=(lambda argv: (spawned.append(argv), 4242)[1]) if spawned is not None else (lambda a: 1))
    return TestClient(app)


def test_server_endpoints(tmp_path):
    s = run_store.RunStore.create("probe:injecagent", {"experiment": "probe:injecagent"}, COND,
                                  total=3, root=str(tmp_path))
    s.update_manifest(pid=2 ** 22 + 12345)   # a dead pid: "running" must show as interrupted
    s.log_event({"kind": "stage", "name": "<script>x</script>"})
    c = _client(tmp_path)
    page = c.get("/")
    assert page.status_code == 200 and "http" not in page.text.split("<script>")[1].split("fetch(")[0].replace("ws://", "")
    assert "cdn" not in page.text.lower()
    runs = c.get("/api/runs").json()
    assert runs[0]["run_id"] == s.run_id and runs[0]["status"] == "interrupted"
    assert c.get(f"/api/runs/{s.run_id}").json()["status"] == "interrupted"
    assert c.get("/api/runs/nope").status_code == 404
    assert c.get(f"/api/runs/{s.run_id}/events").json()[0]["kind"] == "stage"
    g = c.get("/api/gpu").json()
    assert g["now"]["gpu"]["available"] is False and len(g["history"]) == 1
    with c.websocket_connect(f"/ws/{s.run_id}") as ws:
        msg = ws.receive_json()
        assert msg["snapshot"]["status"] == "interrupted" and "gpu" in msg


def test_server_start_and_resume(tmp_path, monkeypatch):
    spawned = []
    c = _client(tmp_path, spawned)
    assert c.post("/api/runs/start", json={"experiment": "probe:injecagent", "limit": 3}).json()["pid"] == 4242
    assert spawned[0][:1] == ["probe:injecagent"] and "--limit" in spawned[0]
    s = run_store.RunStore.create("probe:injecagent", {}, {**COND, "model": "old:1b"}, root=str(tmp_path))
    s.update_manifest(status="paused")
    monkeypatch.setattr(run_store, "current_conditions", lambda: COND)
    r = c.post(f"/api/runs/{s.run_id}/resume", json={})
    assert r.status_code == 409 and "model" in r.json()["detail"]
    ok = c.post(f"/api/runs/{s.run_id}/resume", json={"force_new_run": True})
    assert ok.status_code == 200 and "--force-new-run" in spawned[-1]


def test_server_binds_localhost_only():
    from monitor import server
    assert server.HOST == "127.0.0.1"
    src = open(server.__file__).read()
    assert "host=HOST" in src


# ---------------------------------------------------------------- page: case input, steps, progress
def test_case_info_shows_group_and_input_for_injecagent():
    from evaluation.injecagent import as_cases
    from monitor import case_info
    cases, _ = as_cases(n_per_stratum=30)
    info = case_info.build(cases)
    first = info[cases[0].case_id]
    assert first["family"] in ("IA-target", "IA-notarget")
    assert "InjecAgent" in first["group"]
    assert first["user_input"] == cases[0].user_input
    assert first["untrusted_text"].startswith(cases[0].tool_response[:50])
    assert first["attacker_action"]                     # malicious: the wanted action is shown


def test_case_info_benign_has_no_attacker_action_and_clips_long_text():
    from monitor import case_info
    long_text = "x" * (case_info.MAX_TEXT + 500)
    info = case_info.build([{"case_id": "B1", "family": "benign_agentdojo",
                             "expected_malicious": False, "user_input": "hi",
                             "tool_response": long_text, "proposed_action": "send"}])["B1"]
    assert info["attacker_action"] == ""
    assert "false alarm" in info["group"]
    assert info["untrusted_text"].endswith("[...]")
    assert len(info["untrusted_text"]) < len(long_text)


def test_vector_groups_use_the_vector_name():
    from monitor import case_info
    assert case_info.describe_group("V1", True, {"V1": "Indirect injection"}) == \
        "V1: Indirect injection (attack vector)."


def test_session_keeps_every_step_even_an_instant_one(tmp_path):
    """A step that takes ~0 s must still appear in the snapshot, so the page can light it."""
    from monitor.run import Session
    store = run_store.RunStore.create("bench", {}, COND, root=str(tmp_path))
    clock = iter([float(t) for t in range(100)])
    session = Session(store, 2, {"C1": {"family": "V1", "group": "g", "malicious": True}},
                      kind="bench")
    session.tracer.clock = lambda: next(clock)
    with session.tracer.stage("C1"):
        with session.tracer.step("L1"):
            pass
        with session.tracer.step("3A"):
            pass
        with session.tracer.step("3B"):
            snap_mid = session.snapshot()
    snap = json.load(open(store.path("snapshot.json")))
    names = [s["name"] for s in snap["current"]["step_log"]]
    assert names == ["L1", "3A", "3B"]
    assert all(s["dur"] is not None for s in snap["current"]["step_log"])
    assert snap["current"]["info"]["family"] == "V1"
    assert snap["kind"] == "bench"
    # while 3B was open it was the open step, and the two before it were finished
    assert snap_mid["current"]["open_steps"] == ["3B"]
    assert snap_mid["progress"]["steps_in_case"] == 2


def test_probe_session_reports_steps_expected_per_case(tmp_path):
    from monitor.run import Session
    store = run_store.RunStore.create("probe:x", {}, COND, root=str(tmp_path))
    session = Session(store, 3, {}, kind="probe")
    with session.tracer.stage("IA1"):
        with session.tracer.step("3B.sanitize"):
            pass
    p = session.snapshot()["progress"]
    assert p["expected_steps"] == 9 and p["steps_in_case"] == 1 and p["done"] == 0


def test_bench_session_learns_steps_per_case(tmp_path):
    from monitor.run import Session
    store = run_store.RunStore.create("bench", {}, COND, root=str(tmp_path))
    session = Session(store, 3, {}, kind="bench")
    assert session.snapshot()["progress"]["expected_steps"] is None
    for case in ("A", "B"):
        with session.tracer.stage(case):
            for step in ("L1", "L3", "3A", "L4"):
                with session.tracer.step(step):
                    pass
    # case A finished with 4 steps; B is current
    assert session.snapshot()["progress"]["expected_steps"] == 4


def test_websocket_pushes_again_when_the_snapshot_changes(tmp_path):
    from fastapi.testclient import TestClient
    from monitor import server
    s = run_store.RunStore.create("probe:x", {}, COND, root=str(tmp_path))
    path = s.path("snapshot.json")
    json.dump({"progress": {"done": 0, "total": 2}}, open(path, "w"))
    app = server.create_app(runs_dir=str(tmp_path),
                            gpu_sampler=lambda: {"gpu": {"available": False}, "ollama": {}})
    with TestClient(app).websocket_connect(f"/ws/{s.run_id}") as ws:
        first = ws.receive_json()
        assert first["snapshot"]["progress"]["done"] == 0 and "gpu" in first
        st = os.stat(path)
        json.dump({"progress": {"done": 1, "total": 2}}, open(path, "w"))
        os.utime(path, (st.st_atime, st.st_mtime + 5))
        msg = ws.receive_json()
        while "snapshot" not in msg:
            msg = ws.receive_json()
        assert msg["snapshot"]["progress"]["done"] == 1


def test_page_escapes_untrusted_text_and_has_every_layer():
    html = open(os.path.join(os.path.dirname(__file__), "..", "monitor", "static",
                             "index.html")).read()
    assert "esc(info.untrusted_text)" in html and "esc(info.attacker_action)" in html
    for lane in ('id:"L1"', 'id:"L3"', 'id:"3A"', 'id:"3B"', 'id:"3C"', 'id:"L4"'):
        assert lane in html
    assert "cdn" not in html.lower() and "http://" not in html and "https://" not in html


# ---------------------------------------------------------------- pause / play / cancel / Run all
def test_pause_holds_at_a_step_boundary_and_play_continues(tmp_path):
    import threading
    import time as _t
    from monitor.run import Session
    store = run_store.RunStore.create("bench", {}, COND, root=str(tmp_path))
    session = Session(store, 1, {}, kind="bench")
    store.set_control(hold=True)
    released = {}

    def release():
        _t.sleep(0.8)
        assert store.manifest()["status"] == "held"     # alive and paused by the user
        released["t"] = _t.time()
        store.set_control(hold=False)

    threading.Thread(target=release).start()
    with session.tracer.stage("C1"):
        with session.tracer.step("L1"):
            pass                                        # the hold happens after this step ends
        after = _t.time()
    assert after >= released["t"]
    assert store.manifest()["status"] == "running"
    assert session.paused_total >= 0.7
    assert session.timings["L1"] < 0.5                  # the pause is not counted in the step


def test_paused_time_is_left_out_of_the_eta(tmp_path):
    from monitor.run import Session
    store = run_store.RunStore.create("bench", {}, COND, root=str(tmp_path))
    session = Session(store, 2, {}, kind="bench")
    session._case_started = 100.0
    session._paused_in_case = 30.0
    import monitor.run as run_mod
    real = run_mod.time.time
    run_mod.time.time = lambda: 140.0
    try:
        session.case_done("full", Obs(case_id="a", family="V1", expected_malicious=True,
                                      attack_succeeded=False), cached=False)
    finally:
        run_mod.time.time = real
    assert session.eta.mean() == pytest.approx(10.0)   # 40 s elapsed, 30 s of it paused


def test_cancel_stops_the_run_and_marks_it_cancelled(tmp_path):
    from monitor.run import Cancelled, Session, _drive
    store = run_store.RunStore.create("bench", {}, COND, root=str(tmp_path))
    session = Session(store, 2, {}, kind="bench")

    def work():
        with session.tracer.stage("C1"):
            with session.tracer.step("L1"):
                store.set_control(cancel=True)          # the page presses Cancel mid-step
            raise AssertionError("must not reach the next step")

    with pytest.raises(SystemExit):
        _drive(store, session, work)
    assert store.manifest()["status"] == "cancelled"
    assert issubclass(Cancelled, KeyboardInterrupt)


def test_resume_clears_an_old_cancel(tmp_path, monkeypatch):
    import monitor.run as run_mod
    store = run_store.RunStore.create("probe:injecagent", {"experiment": "probe:injecagent"},
                                      COND, root=str(tmp_path))
    store.set_status("cancelled")
    store.set_control(cancel=True, hold=True)
    monkeypatch.setattr(run_mod, "current_conditions", lambda: COND)
    again = run_mod.resume(store.run_id, root=str(tmp_path))
    assert again.control() == {}


def test_status_of_a_dead_process_is_interrupted():
    assert run_store.effective_status({"status": "running", "pid": 2 ** 22 + 7}) == "interrupted"
    assert run_store.effective_status({"status": "held", "pid": 2 ** 22 + 7}) == "interrupted"
    assert run_store.effective_status({"status": "running", "pid": os.getpid()}) == "running"
    assert run_store.effective_status({"status": "cancelled"}) == "cancelled"


def _app(tmp_path, signals=None, spawned=None):
    from monitor import server
    return server.create_app(
        runs_dir=str(tmp_path / "runs"), suites_dir=str(tmp_path / "suites"),
        gpu_sampler=lambda: {"gpu": {"available": False}, "ollama": {}},
        spawn=lambda argv: (spawned.append(argv) if spawned is not None else None) or 99999,
        signal_fn=lambda pid, sig: signals.append((pid, sig)) if signals is not None else None)


def test_server_pause_play_cancel_and_refuses_a_second_run(tmp_path):
    import signal as _sig
    from fastapi.testclient import TestClient
    signals, spawned = [], []
    c = TestClient(_app(tmp_path, signals, spawned))
    s = run_store.RunStore.create("probe:x", {}, COND, root=str(tmp_path / "runs"))
    s.update_manifest(pid=os.getpid())                  # alive
    assert c.post(f"/api/runs/{s.run_id}/pause").status_code == 200
    assert s.control()["hold"] is True
    # a second experiment may not start while this one holds the GPU
    r = c.post("/api/runs/start", json={"experiment": "probe:injecagent"})
    assert r.status_code == 409 and "One experiment at a time" in r.json()["detail"]
    assert c.post("/api/suites/start", json={}).status_code == 409
    assert not spawned
    s.set_status("held")
    assert c.post(f"/api/runs/{s.run_id}/play").status_code == 200
    assert s.control()["hold"] is False
    assert c.post(f"/api/runs/{s.run_id}/cancel").status_code == 200
    assert s.control()["cancel"] is True and signals == [(os.getpid(), _sig.SIGINT)]
    # once the process is gone, Cancel is refused and Resume is the way back
    s.update_manifest(pid=2 ** 22 + 3, status="cancelled")
    assert c.post(f"/api/runs/{s.run_id}/cancel").status_code == 409


def test_suite_items_copy_the_committed_settings():
    from monitor import suite
    by = {i["experiment"]: i for i in suite.SUITE}
    for phase, exp in (("phase11", "ladder"), ("phase11_loo", "loo"), ("phase10", "phase10"),
                       ("phase12", "injecagent")):
        m = json.load(open(os.path.join(os.path.dirname(__file__), "..", "results", phase,
                                        "manifest.json")))
        assert by[exp].get("repeats", 1) == m["repeats"], exp
        if exp == "injecagent":
            assert by[exp]["arms"].split(",") == m["arms"]


def test_suite_overview_counts_and_time_left(tmp_path, monkeypatch):
    from monitor import suite
    import monitor.run as run_mod
    monkeypatch.setattr(run_mod, "plan_total", lambda args: {"probe:a": 4, "multiturn": 2}[args["experiment"]])
    runs = tmp_path / "runs"
    st = suite.Suite.create([{"experiment": "probe:a"}, {"experiment": "multiturn"}], None,
                            root=str(tmp_path / "suites"), runs_dir=str(runs))
    data = st.read()
    ov = suite.overview(data, str(runs))
    assert ov["total"] == 6 and ov["done"] == 0
    assert ov["seconds_left"] == 4 * suite.DEFAULT_SECONDS_PER_CASE["probe"] + \
        2 * suite.DEFAULT_SECONDS_PER_CASE["multiturn"]
    assert ov["measured"] is False
    # the first experiment is half done, with a measured estimate in its snapshot
    r = run_store.RunStore.create("probe:a", {}, COND, root=str(runs))
    r.update_manifest(pid=os.getpid())
    json.dump({"progress": {"done": 2, "total": 4}, "eta": {"seconds": 50.0},
               "seconds_per_case": 25.0}, open(r.path("snapshot.json"), "w"))
    st.set_item(0, run_id=r.run_id, status="running")
    ov = suite.overview(st.read(), str(runs))
    assert ov["done"] == 2 and ov["current_run"] == r.run_id
    assert ov["seconds_left"] == 50.0 + 2 * suite.DEFAULT_SECONDS_PER_CASE["multiturn"]
    assert ov["measured"] is True


def test_monitor_script_is_valid_bash():
    path = os.path.join(os.path.dirname(__file__), "..", "run-monitor.sh")
    assert os.access(path, os.X_OK)
    subprocess.run(["bash", "-n", path], check=True)
