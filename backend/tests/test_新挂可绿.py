# -*- coding: utf-8 -*-
"""题面指定：新挂可绿。

覆盖：
  * 先作废 → 旧缆续挂红 → 再新挂（同口空出、新缆新号）仍绿；
  * 续挂键 / 新挂键分键分色（后端键表 + 前端类名/样式/路由可点验）；
  * 过期票（残回袋）再挂回包固定携带「作废回执空」文案；
  * 负袋残回不挡新挂口。
"""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "backend") not in sys.path:
    sys.path.insert(0, str(REPO / "backend"))

from app import seed  # noqa: E402
import app.db as dbmod  # noqa: E402
from app.main import app  # noqa: E402
from app.modules import 挂缆超时作废 as zf  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("数据目录", str(tmp_path))
    dbmod.数据目录 = Path(tmp_path)
    dbmod.库路径 = Path(tmp_path) / "桥纽.db"
    seed.初始化库()
    return TestClient(app)


def _主链(client):
    client.post("/演示清台")
    client.post("/演示成对")
    client.post("/演示建桥", json={"域号": "域甲"})


def test_先作废续挂红再新挂绿(client):
    _主链(client)
    旧 = client.post("/超时作废/起票", json={"袋": "attach_void_ok"}).json()
    旧缆 = 旧["缆号"]
    assert 旧["超时毫秒"] == 80

    import time
    time.sleep(0.15)
    client.post("/超时作废/扫描一轮")

    红 = client.post("/超时作废/续挂", json={"缆号": 旧缆})
    assert 红.status_code == 200
    rj = 红.json()
    assert rj["灯"] == "红" and rj["可续挂"] is False
    废回号 = rj["回执号"]
    assert zf.是合法废回号(废回号)

    # 新挂键：同口因旧缆已卸而空出，新缆立即绿
    绿 = client.post("/超时作废/新挂", json={})
    assert 绿.status_code == 200
    gj = 绿.json()
    assert gj["灯"] == "绿"
    assert gj["可新挂"] is True
    assert gj["缆号"] and gj["缆号"] != 旧缆
    assert gj["超时毫秒"] == 80

    # 旧缆续挂依旧红，回执号不变
    再红 = client.post("/超时作废/续挂", json={"缆号": 旧缆}).json()
    assert 再红["灯"] == "红"
    assert 再红["回执号"] == 废回号

    缆单 = {r["缆号"]: r for r in client.get("/挂缆单").json()}
    assert 缆单[旧缆]["态"] == "卸"
    assert 缆单[gj["缆号"]]["态"] == "挂"
    assert 缆单[gj["缆号"]]["占用态"] == "占"

    核 = client.get("/桥纽核").json()
    assert 核["核对位"] == "通过"
    旧核 = next(x for x in 核["作废核"] if x["缆号"] == 旧缆)
    assert 旧核["回执有无"] is True and 旧核["占用态"] == "清"


def test_续挂键新挂键分色分键(client):
    键表 = client.get("/超时作废/键表").json()
    assert set(键表) == {"续挂", "新挂"}
    assert 键表["续挂"]["键"] == "续挂"
    assert 键表["新挂"]["键"] == "新挂"
    assert 键表["续挂"]["类名"] == "键-续挂"
    assert 键表["新挂"]["类名"] == "键-新挂"
    assert 键表["续挂"]["色"] != 键表["新挂"]["色"]
    assert 键表["续挂"]["色"] == "#c0392b"
    assert 键表["新挂"]["色"] == "#1a7a4c"

    页 = (REPO / "frontend" / "src" / "pages" / "超时作废.jsx").read_text(encoding="utf-8")
    assert 'data-键="续挂"' in 页
    assert 'data-键="新挂"' in 页
    assert "键-续挂" in 页 and "键-新挂" in 页
    assert "作废列" in 页 and "占用列" in 页

    css = (REPO / "frontend" / "src" / "styles.css").read_text(encoding="utf-8")
    assert ".键-续挂" in css and ".键-新挂" in css
    assert "#c0392b" in css and "#1a7a4c" in css
    assert ".废列-有" in css and ".占列-清" in css  # 作废列/占用列分色可点验

    app = (REPO / "frontend" / "src" / "App.jsx").read_text(encoding="utf-8")
    assert "超时作废" in app


def test_过期票再挂回包固定作废回执空文案(client):
    # 把负袋（半截空回 + 帧号冒充）播种到本测试库
    c = dbmod.连接()
    try:
        zf.初始化作废(c)
        zf.播种袋(c, "attach_void_leak")
    finally:
        c.close()

    for 缆, 残因 in (
        ("缆-leak-half01", "回执号空"),
        ("缆-leak-frame01", "倒计时帧-0042"),
    ):
        r = client.post("/超时作废/续挂", json={"缆号": 缆})
        assert r.status_code == 200
        j = r.json()
        assert j["灯"] == "红"
        assert j["错码"] == "作废回执空"
        assert j["回执号"] == ""
        assert "作废回执空" in j["文案"]
        assert 残因 in j["文案"] or 残因 in j.get("残因", "")

    # 未知缆号 → 400，不伪装
    bad = client.post("/超时作废/续挂", json={"缆号": "缆-不存在"})
    assert bad.status_code == 400


def test_负袋残回不挡新挂绿(client):
    c = dbmod.连接()
    try:
        zf.初始化作废(c)
        zf.播种袋(c, "attach_void_leak")
    finally:
        c.close()
    r = client.post("/超时作废/新挂", json={"桥号": "桥-leakbag01", "口名": "veth-leak-a"})
    assert r.status_code == 200
    j = r.json()
    assert j["灯"] == "绿" and j["缆号"]
    # 负袋两缆续挂仍红
    h = client.post("/超时作废/续挂", json={"缆号": "缆-leak-half01"}).json()
    assert h["灯"] == "红" and h["错码"] == "作废回执空"
