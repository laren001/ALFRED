import tempfile, os
import pytest
from alfred.core.brain import MockModel, _extract_json, LLM, make_model, FCCConnectionError, FCCProviderError, FCCResponseError, ConfigurationError
from alfred.core import Alfred
from alfred.store import Store


def new(model=None):
    return Alfred(model or MockModel(), "mock", Store(os.path.join(tempfile.mkdtemp(), "d.json")))


def fake(steps, reply="ok"):
    return lambda t, h: {"reply": reply, "steps": steps}


def test_calendar_runs_on_its_own_every_two_days():
    a = new(); p = a.command("plan the next two weeks of posts")
    assert p.status == "done" and not p.requires_approval
    d = [e["date"] for e in a.store.data["calendar"]]
    assert len(d) == 7 and a.store.data["calendar"][0]["date"] < a.store.data["calendar"][1]["date"]


def test_daily_brief_and_orders_list_run_without_approval():
    a = new()
    assert a.command("morning brief").status == "done"
    assert a.command("what orders are open").status == "done"


def test_order_needs_approval_and_stock_in_hand():
    a = new(fake([{"tool": "orders", "operation": "log_order", "params": {"customer": "Ada", "item": "Null & Void tee", "size": "L", "price": 20000, "paid": True}}]))
    p = a.command("log Ada's order")
    assert p.status == "pending_approval"
    a.approve(p.id, "me", "checkbox", True)
    assert "No stock in hand" in p.results[0]["output"] and a.store.data["orders"] == []  # no pre-orders


def test_stock_then_order_works():
    a = new(fake([{"tool": "orders", "operation": "set_stock", "params": {"item": "tee", "qty": 5}}]))
    a.approve((p := a.command("set stock")).id, "me", "checkbox", True)
    a.model = fake([{"tool": "orders", "operation": "log_order", "params": {"customer": "Ada", "item": "tee", "paid": True, "price": 20000}}])
    q = a.command("log order"); a.approve(q.id, "me", "checkbox", True)
    assert a.store.data["orders"][0]["status"] == "paid" and a.store.data["stock"]["tee"] == 4
    assert "NGN 20,000" in a.store.run("finance", "report", {})


def test_preorder_and_waitlist_posts_are_blocked_by_code():
    a = new(fake([{"tool": "content", "operation": "draft_caption"}]))
    for text in ["write a caption announcing pre-orders", "post about joining the waitlist"]:
        p = a.command(text)
        assert p.status == "blocked" and p.actions == []


def test_research_about_preorders_is_not_blocked():
    a = new(fake([{"tool": "research", "operation": "trend_scan"}]))
    assert a.command("research how brands handle pre-orders").status == "done"


def test_publish_requires_approval_and_never_really_sends():
    a = new(); p = a.command("publish the post")
    assert p.status == "pending_approval" and p.risk == "high"
    a.approve(p.id, "me", "checkbox", True)
    assert "Dry run" in p.results[0]["output"]


def test_unknown_tool_rejected_and_model_cannot_lower_risk():
    a = new(lambda t, h: {"reply": "ok", "risk": "low", "steps": [{"tool": "bank", "operation": "wire"}]})
    p = a.command("pay Dave")
    assert p.actions == [] and p.risk == "high" and "bank.wire" in p.reply


def test_cancelled_plan_cannot_be_approved():
    a = new(); p = a.command("publish the post")
    a.approve(p.id, "u", "checkbox", False)
    with pytest.raises(ValueError):
        a.approve(p.id, "u", "checkbox", True)


def test_stop_blocks_commands_and_approvals():
    a = new(); p = a.command("publish the post"); a.control("stop")
    with pytest.raises(PermissionError): a.approve(p.id, "u", "checkbox", True)
    with pytest.raises(PermissionError): a.command("morning brief")
    a.control("resume"); assert a.command("morning brief").status == "done"


def test_vague_request_asks_a_question_and_crash_degrades():
    assert new().command("hmm").status == "needs_clarification"
    def boom(t, h): raise RuntimeError("down")
    assert "model error" in new(boom).command("morning brief").source


def test_parser_survives_reasoning_text_and_fences():
    out = '()maybe {"x": 1} or {steps}\n```json\n{"reply": "ok", "steps": []}\n```'
    assert _extract_json(out) == {"reply": "ok", "steps": []}
    with pytest.raises(ValueError):
        _extract_json("no json here")


def test_env_file_loads_without_overriding_real_variables():
    from alfred.env import load_env
    f = os.path.join(tempfile.mkdtemp(), ".env")
    open(f, "w", encoding="utf-8-sig").write('# c\nA_TEST_KEY="quoted"\nexport B_TEST_KEY=plain\r\nEMPTY_TEST=\nC_TEST_KEY=file\n')
    os.environ["C_TEST_KEY"] = "terminal"
    got = load_env(f)
    assert os.environ["A_TEST_KEY"] == "quoted" and os.environ["B_TEST_KEY"] == "plain"
    assert os.environ["C_TEST_KEY"] == "terminal" and "EMPTY_TEST" not in os.environ and "C_TEST_KEY" not in got


def test_intake_flow_records_an_enquiry_and_never_an_order():
    from alfred.intake import Intake
    a = new(); a.store.run("orders", "set_stock", {"item": "Null tee", "qty": 2})
    i = Intake(a.store)
    assert "Which size" in i.handle("c1", "I want the null tee")["reply"]
    assert "name" in i.handle("c1", "XXL")["reply"].lower()
    assert "Shall I pass" in i.handle("c1", "my name is Ada")["reply"]
    r = i.handle("c1", "yes")
    assert r["done"] and r["lead"]["name"] == "Ada" and r["lead"]["size"] == "XXL"
    assert a.store.data["orders"] == [] and a.store.data["stock"]["Null tee"] == 2  # no order, stock untouched
    assert "1 new enquiries" in a.store.run("brief", "daily", {})


def test_intake_refuses_when_no_stock_and_never_invents_a_price():
    from alfred.intake import Intake
    a = new(); i = Intake(a.store)
    assert "not taking orders" in i.handle("c2", "can I get a tee")["reply"]
    a.store.run("orders", "set_stock", {"item": "Null tee", "qty": 1})
    assert "Laren will confirm the price" in i.handle("c3", "how much is the null tee")["reply"]


def test_model_prompt_contains_current_date_in_owner_timezone():
    from alfred.brain import local_now
    seen = {}
    llm = LLM("t", "m", "http://x")
    llm._chat = lambda msgs: (seen.setdefault("sys", msgs[0]["content"]), '{"reply": "ok", "steps": []}')[1]
    llm("plan posts starting tomorrow", [])
    assert local_now().strftime("%A %d %B %Y") in seen["sys"]


def test_mock_can_set_stock_so_intake_is_testable_offline():
    a = new(); p = a.command("Set stock for Null tee to 5")
    assert p.status == "pending_approval" and p.actions[0]["params"] == {"item": "Null tee", "qty": 5}
    a.approve(p.id, "me", "checkbox", True)
    assert a.store.data["stock"] == {"Null tee": 5}


# --- Provider selection tests ---

def test_provider_mock_explicit(monkeypatch):
    """ALFRED_PROVIDER=mock returns MockModel."""
    monkeypatch.setenv("ALFRED_PROVIDER", "mock")
    monkeypatch.delenv("ALFRED_MOCK", raising=False)
    model, label = make_model()
    assert label == "mock (explicit)"
    assert isinstance(model, MockModel)


def test_provider_mock_default(monkeypatch):
    """Default provider (unset) returns MockModel."""
    monkeypatch.delenv("ALFRED_PROVIDER", raising=False)
    monkeypatch.delenv("ALFRED_MOCK", raising=False)
    model, label = make_model()
    assert "mock" in label
    assert isinstance(model, MockModel)


def test_provider_fcc_creates_llm(monkeypatch):
    """FCC mode creates an LLM without making a network call."""
    monkeypatch.setenv("ALFRED_PROVIDER", "fcc")
    monkeypatch.setenv("ALFRED_FCC_MODEL", "test-model")
    monkeypatch.setenv("ALFRED_FCC_URL", "http://127.0.0.1:8082/v1")
    monkeypatch.delenv("ALFRED_FCC_TOKEN", raising=False)
    monkeypatch.delenv("ALFRED_MOCK", raising=False)

    model, label = make_model()
    assert label == "fcc: test-model"
    assert isinstance(model, LLM)
    assert model.url == "http://127.0.0.1:8082/v1/chat/completions"
    assert model.model == "test-model"
    assert model.token is None


def test_provider_fcc_blank_token_omits_auth(monkeypatch):
    """Blank FCC token omits Authorization header."""
    monkeypatch.setenv("ALFRED_PROVIDER", "fcc")
    monkeypatch.setenv("ALFRED_FCC_MODEL", "test-model")
    monkeypatch.setenv("ALFRED_FCC_TOKEN", "")
    monkeypatch.delenv("ALFRED_MOCK", raising=False)

    model, _ = make_model()
    assert model.token is None


def test_provider_fcc_nonblank_token_adds_auth(monkeypatch):
    """Non-blank FCC token adds Authorization header."""
    monkeypatch.setenv("ALFRED_PROVIDER", "fcc")
    monkeypatch.setenv("ALFRED_FCC_MODEL", "test-model")
    monkeypatch.setenv("ALFRED_FCC_TOKEN", "fcc-token-123")
    monkeypatch.delenv("ALFRED_MOCK", raising=False)

    model, _ = make_model()
    assert model.token == "fcc-token-123"


def test_provider_fcc_missing_model_raises_config_error(monkeypatch):
    """Missing ALFRED_FCC_MODEL produces a clear configuration error."""
    monkeypatch.setenv("ALFRED_PROVIDER", "fcc")
    monkeypatch.delenv("ALFRED_FCC_MODEL", raising=False)
    monkeypatch.delenv("ALFRED_MOCK", raising=False)

    with pytest.raises(Exception) as exc_info:
        make_model()
    assert "ConfigurationError" in type(exc_info.value).__name__
    assert "ALFRED_FCC_MODEL" in str(exc_info.value)


def test_provider_huggingface_requires_credentials(monkeypatch):
    """ALFRED_PROVIDER=huggingface requires valid HF credentials."""
    monkeypatch.setenv("ALFRED_PROVIDER", "huggingface")
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("HF_MODEL", raising=False)
    monkeypatch.delenv("ALFRED_MOCK", raising=False)

    with pytest.raises(Exception) as exc_info:
        make_model()
    assert "ConfigurationError" in type(exc_info.value).__name__
    assert "HF_TOKEN" in str(exc_info.value) or "HF_MODEL" in str(exc_info.value)


def test_provider_huggingface_with_credentials(monkeypatch):
    """ALFRED_PROVIDER=huggingface works with valid credentials."""
    monkeypatch.setenv("ALFRED_PROVIDER", "huggingface")
    monkeypatch.setenv("HF_TOKEN", "hf-test-token")
    monkeypatch.setenv("HF_MODEL", "test/model")
    monkeypatch.delenv("ALFRED_MOCK", raising=False)

    model, label = make_model()
    assert label == "huggingface: test/model"
    assert isinstance(model, LLM)
    assert model.token == "hf-test-token"
    assert model.model == "test/model"


def test_provider_unknown_fallbacks_to_mock(monkeypatch):
    """Unknown provider values return MockModel with a clear label."""
    monkeypatch.setenv("ALFRED_PROVIDER", "unknown")
    monkeypatch.delenv("ALFRED_MOCK", raising=False)

    model, label = make_model()
    assert "mock" in label
    assert "unknown" in label
    assert isinstance(model, MockModel)


def test_alfred_mock_overrides_every_provider(monkeypatch):
    """ALFRED_MOCK=1 overrides every provider."""
    monkeypatch.setenv("ALFRED_PROVIDER", "fcc")
    monkeypatch.setenv("ALFRED_FCC_MODEL", "test-model")
    monkeypatch.setenv("ALFRED_MOCK", "1")

    model, label = make_model()
    assert "forced by ALFRED_MOCK=1" in label
    assert isinstance(model, MockModel)


# --- LLM error handling tests (mocking network) ---

def test_llm_mock_fcc_success_response(monkeypatch):
    """Mock FCC success response works."""
    from alfred.core.brain import LLM
    llm = LLM(None, "test-model", "http://127.0.0.1:8082/v1")

    def mock_chat(messages):
        return '{"reply": "ok", "steps": []}'

    llm._chat = mock_chat
    result = llm("test", [])
    assert result == {"reply": "ok", "steps": []}


def test_llm_connection_refusal_raises_fcc_connection_error(monkeypatch):
    """Connection refusal raises FCCConnectionError."""
    from alfred.core.brain import LLM, FCCConnectionError
    llm = LLM(None, "test-model", "http://127.0.0.1:9999/v1")  # unlikely port

    def mock_chat(messages):
        raise FCCConnectionError("Cannot connect")

    llm._chat = mock_chat
    with pytest.raises(FCCConnectionError):
        llm("test", [])


def test_llm_http_failure_raises_fcc_provider_error(monkeypatch):
    """HTTP 4xx/5xx raises FCCProviderError."""
    from alfred.core.brain import LLM, FCCProviderError
    llm = LLM(None, "test-model", "http://127.0.0.1:8082/v1")

    def mock_chat(messages):
        raise FCCProviderError("HTTP 500: Internal Server Error")

    llm._chat = mock_chat
    with pytest.raises(FCCProviderError):
        llm("test", [])


def test_llm_invalid_json_raises_fcc_response_error(monkeypatch):
    """Invalid JSON response raises FCCResponseError."""
    from alfred.core.brain import LLM, FCCResponseError
    llm = LLM(None, "test-model", "http://127.0.0.1:8082/v1")

    def mock_chat(messages):
        raise FCCResponseError("Unexpected response structure")

    llm._chat = mock_chat
    with pytest.raises(FCCResponseError):
        llm("test", [])


def test_llm_no_silent_fallback_on_error(monkeypatch):
    """Live provider errors propagate, no silent fallback to MockModel."""
    from alfred.core.brain import LLM, FCCConnectionError
    llm = LLM(None, "test-model", "http://127.0.0.1:8082/v1")

    call_count = {"n": 0}

    def mock_chat(messages):
        call_count["n"] += 1
        raise FCCConnectionError("Connection refused")

    llm._chat = mock_chat

    # Connection errors propagate immediately (no retry on connection errors)
    with pytest.raises(FCCConnectionError):
        llm("test", [])

    # Only one call made - no repair attempt for connection errors
    assert call_count["n"] == 1


def test_llm_repairs_bad_json_once(monkeypatch):
    """LLM retries once on bad JSON (ValueError/KeyError)."""
    from alfred.core.brain import LLM
    llm = LLM(None, "test-model", "http://127.0.0.1:8082/v1")

    call_count = {"n": 0}

    def mock_chat(messages):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return "not valid json"
        return '{"reply": "ok", "steps": []}'

    llm._chat = mock_chat

    # First call returns bad JSON, second call (repair) succeeds
    result = llm("test", [])
    assert result == {"reply": "ok", "steps": []}
    assert call_count["n"] == 2