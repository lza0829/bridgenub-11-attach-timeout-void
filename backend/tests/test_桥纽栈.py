import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["数据目录"] = str(Path(__file__).resolve().parent / "_testdata")

from app.main import app  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("数据目录", str(tmp_path))
    from app import seed
    import app.db as dbmod

    dbmod.数据目录 = Path(tmp_path)
    dbmod.库路径 = Path(tmp_path) / "桥纽.db"
    seed.初始化库()
    return TestClient(app)


def test_健康(client):
    r = client.get("/健康")
    assert r.status_code == 200
    assert r.json()["服务"] == "桥纽"


def test_主链成对挂缆忙拆(client):
    assert client.post("/演示清台").status_code == 200
    pair = client.post("/演示成对").json()
    assert pair["对号"]
    br = client.post("/演示建桥", json={"域号": "域甲"}).json()
    assert br["桥号"]
    cable = client.post("/挂缆入桥", json={}).json()
    assert cable["缆号"]
    busy = client.post("/占忙点", json={"缆号": cable["缆号"]}).json()
    assert busy["态"] == "忙"
    bad = client.post("/强拆挂缆", json={"缆号": cable["缆号"]}).json()
    assert bad["ok"] is False
    assert bad["错码"] == "忙点拆缆拒"
    rows = client.get("/拆缆账").json()
    assert len(rows) >= 1
    trial = client.post("/通断一试", json={}).json()
    assert trial["试号"]
    核 = client.get("/桥纽核").json()
    assert 核["核对位"] == "通过"


def test_空桩数量(client):
    rows = client.get("/空桩").json()
    assert len(rows) >= 22
