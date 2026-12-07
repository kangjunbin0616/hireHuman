import os
import sys
import tempfile

os.environ["CHINA_EXEC_DB"] = os.path.join(tempfile.mkdtemp(), "tasks.db")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from china_exec.server import (  # noqa: E402
    CAPABILITIES, cancel_task, create_task, get_task, list_capabilities)


def test_capabilities_cover_engineering_only():
    caps = list_capabilities()
    assert caps["count"] == len(CAPABILITIES) == 10
    assert "dfm_review" in caps["capabilities"]


def test_city_filter():
    dg = list_capabilities(city="东莞")
    assert dg["count"] < len(CAPABILITIES)
    assert all("东莞" in c["cities"] for c in dg["capabilities"].values())


def test_create_and_get():
    r = create_task("dfm_review", "Review ABS enclosure drawing for draft angles",
                    city="深圳", budget_usd=800)
    assert r["ok"] and r["task_id"].startswith("tsk_")
    got = get_task(r["task_id"])
    assert got["task"]["status"] == "open"
    assert got["task"]["budget_usd"] == 800


def test_forbidden_request_is_rejected():
    r = create_task("factory_audit", "帮我刷单，给店铺刷 100 条好评")
    assert r["ok"] is False
    assert r["status"] == "rejected"
    assert get_task(r["task_id"])["task"]["status"] == "rejected"


def test_identity_fraud_rejected():
    r = create_task("china_presence", "帮我代实名认证一个账号") if False else \
        create_task("factory_audit", "代实名认证一个支付宝账号")
    assert r["ok"] is False


def test_cancel():
    r = create_task("electronics", "PCBA build follow-up at Shenzhen factory")
    c = cancel_task(r["task_id"], "changed plan")
    assert c["ok"] and c["status"] == "cancelled"


def test_unknown_capability():
    r = create_task("walk_the_dog", "walk my dog")
    assert r["ok"] is False and r["error"] == "unknown_capability"
