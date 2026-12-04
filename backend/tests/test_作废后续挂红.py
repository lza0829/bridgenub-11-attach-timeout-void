# -*- coding: utf-8 -*-
"""题面指定：作废后续挂红。

覆盖：
  * 料头短超时 80ms 写入且可断言；
  * 归零扫描作废后，缆号/作废时/回执号三齐、占用清、拆缆账同批；
  * 废回有号 → 旧缆续挂必须红；样张按缆号回翻；
  * 邻缆回执抬不动本缆（跨缆串号即红，绝不假绿）；
  * 废回半写 + 拉起后占用已清，并发续挂仍红、错码 作废回执空；
  * 扫描线程与续挂线程同窗对撞：每缆恰一张有效回执，败方不无回执续绿。
"""
import sqlite3
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "backend") not in sys.path:
    sys.path.insert(0, str(REPO / "backend"))

from app import seed  # noqa: E402
import app.db as dbmod  # noqa: E402
from app.main import app  # noqa: E402
from app.modules import 桥纽栈  # noqa: E402
from app.modules import 挂缆超时作废 as zf  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("数据目录", str(tmp_path))
    dbmod.数据目录 = Path(tmp_path)
    dbmod.库路径 = Path(tmp_path) / "桥纽.db"
    seed.初始化库()
    return TestClient(app)


def _备主链(client):
    assert client.post("/演示清台").status_code == 200
    assert client.post("/演示成对").json()["对号"]
    assert client.post("/演示建桥", json={"域号": "域甲"}).json()["桥号"]


# ---------------------------------------------------------------- 料头
def test_料头短超时80写入可断言():
    for 袋 in ("attach_void_ok", "attach_void_leak"):
        料头文件 = REPO / "fixtures" / 袋 / "料头.json"
        assert 料头文件.is_file(), f"{袋} 料头缺失"
        原文 = 料头文件.read_text(encoding="utf-8")
        assert "80ms" in 原文
        assert '"短超时毫秒": 80' in 原文
        h = zf.读料头(袋)
        assert h["短超时毫秒"] == 80
        assert h["回执前缀"] == "废回"
        assert h["续凭前缀"] == "续凭"
        assert h["错码_回执空"] == "作废回执空"
    # 仓根同名料袋软链可按字面路径点验
    assert (REPO / "attach_void_ok" / "料头.json").is_file()
    assert zf.默认短超时毫秒 == 80
    assert zf.短超时毫秒("attach_void_ok") == 80


# ---------------------------------------------------------------- 主序列
def test_作废三齐后续挂必红_and_样张回翻(client):
    _备主链(client)
    t0 = client.post("/超时作废/起票", json={"袋": "attach_void_ok"}).json()
    缆号 = t0["缆号"]
    assert t0["超时毫秒"] == 80
    assert t0["态"] == "待挂" and t0["占用态"] == "占"

    time.sleep(0.15)  # 真实服务端时钟越过 80ms 短窗

    scan = client.post("/超时作废/扫描一轮").json()
    assert scan["到期数"] >= 1
    assert any(x["缆号"] == 缆号 and x["新出回执"] for x in scan["作废"])

    台账 = client.get("/超时作废/台账").json()
    票 = next(x for x in 台账["票"] if x["缆号"] == 缆号)
    assert 票["态"] == "已废"
    assert 票["占用态"] == "清"
    assert zf.是合法废回号(票["回执号"])
    assert 票["作废时"]  # 作废时齐
    回执号 = 票["回执号"]

    回 = client.get(f"/超时作废/回执?缆号={缆号}").json()
    assert 回["有效"] is True
    assert 回["回执行"]["回执号"] == 回执号
    assert 回["票行"]["作废时"] == 回["回执行"]["作废时"]

    缆单行 = next(r for r in client.get("/挂缆单").json() if r["缆号"] == 缆号)
    assert 缆单行["态"] == "卸"
    assert 缆单行["占用态"] == "清"
    assert 缆单行["作废回执号"] == 回执号

    拆账 = next(r for r in client.get("/拆缆账").json() if r["缆号"] == 缆号)
    assert 拆账["错码"] == "挂缆超时作废"  # 挂缆单、拆缆账同批旁听

    红 = client.post("/超时作废/续挂", json={"缆号": 缆号})
    assert red_status_ok(红)
    j = 红.json()
    assert j["灯"] == "红"
    assert j["可续挂"] is False
    assert j["错码"] == "挂缆超时作废"
    assert j["回执号"] == 回执号
    assert "废回" in j["文案"] and "红" in j["文案"]

    样 = client.get(f"/超时作废/样张?缆号={缆号}").json()
    assert 样["样张"] and 样["样张"]["缆号"] == 缆号
    assert 样["样张"]["回执号前缀"] == "废回-"

    核 = client.get("/桥纽核").json()
    核条 = next(x for x in 核["作废核"] if x["缆号"] == 缆号)
    assert 核条["回执有无"] is True
    assert 核条["回执有效"] is True
    assert 核条["占用态"] == "清"
    assert 核["核对位"] == "通过"

    续凭 = zf.新续凭号()
    assert zf.号段不混(回执号, 续凭)
    assert not 回执号.startswith("续凭-") and not 续凭.startswith("废回-")


def red_status_ok(r):
    return r.status_code == 200


# ---------------------------------------------------------------- 邻缆不串
def test_邻缆回执抬不动本缆(client):
    _备主链(client)
    pairs = client.get("/对端口").json()  # ORDER BY 成对时 DESC
    assert len(pairs) >= 1
    client.post("/演示成对")  # 再造一对，拿到第二个域甲口
    pairs = client.get("/对端口").json()
    口A = pairs[0]["甲端"]  # 最新对
    口B = pairs[1]["甲端"]
    assert 口A != 口B

    缆A = client.post("/超时作废/起票", json={"口名": 口A, "袋": "attach_void_ok"}).json()["缆号"]
    缆B = client.post("/超时作废/起票", json={"口名": 口B, "袋": "attach_void_ok"}).json()["缆号"]
    time.sleep(0.15)
    client.post("/超时作废/扫描一轮")

    回A = client.get(f"/超时作废/回执?缆号={缆A}").json()
    回B = client.get(f"/超时作废/回执?缆号={缆B}").json()
    assert 回A["有效"] and 回B["有效"]
    号A, 号B = 回A["回执行"]["回执号"], 回B["回执行"]["回执号"]
    assert 号A != 号B

    assert client.post("/超时作废/续挂", json={"缆号": 缆A}).json()["回执号"] == 号A
    assert client.post("/超时作废/续挂", json={"缆号": 缆B}).json()["回执号"] == 号B

    # 篡改 A 的票栏，把 B 的回执号挪过来（行与戳各说各话 / 邻缆抬本缆）
    c = dbmod.连接()
    try:
        c.execute("UPDATE 超时挂票 SET 回执号=? WHERE 缆号=?", (号B, 缆A))
        c.commit()
    finally:
        c.close()

    串 = client.post("/超时作废/续挂", json={"缆号": 缆A}).json()
    assert 串["灯"] == "红"            # 绝不假绿
    assert 串["错码"] == "作废回执空"  # 行戳不一致 → 残回待遇
    assert 串["回执号"] == ""

    核 = client.get("/桥纽核").json()
    assert 核["核对位"] == "漂移"
    assert any(
        缆A in p and ("各说各话" in p or "不一致" in p or "不全" in p)
        for p in 核["问题"]
    )


# ---------------------------------------------------------------- 半写拉起
def test_废回半写拉起后占用清续挂不假绿(tmp_path):
    db = tmp_path / "leak.db"
    c = sqlite3.connect(str(db))
    c.row_factory = sqlite3.Row
    桥纽栈.初始化(c)
    zf.初始化作废(c)
    zf.播种袋(c, "attach_void_leak")
    c.close()

    # 模拟进程拉起：新连接 + 启动核验
    c2 = sqlite3.connect(str(db))
    c2.row_factory = sqlite3.Row
    报 = zf.拉起核验(c2)
    assert 报["核验位"] == "残回待拒"
    for 条 in 报["报告"]:
        assert 条["占用态"] == "清"
        assert 条["回执有效"] is False

    for 缆 in ("缆-leak-half01", "缆-leak-frame01"):
        v = zf.续挂判定(c2, 缆)
        assert v["灯"] == "红"
        assert v["错码"] == zf.错码_回执空
        assert v["回执号"] == ""
        assert zf.错码_回执空 in v["文案"]
    c2.close()

    # 拉起后多线程并发续挂，全部红、无新假回执
    def 一次(缆):
        cc = sqlite3.connect(str(db), timeout=10)
        cc.row_factory = sqlite3.Row
        try:
            return zf.续挂判定(cc, 缆)
        finally:
            cc.close()

    with ThreadPoolExecutor(max_workers=16) as ex:
        结果 = list(ex.map(lambda i: 一次("缆-leak-half01" if i % 2 else "缆-leak-frame01"), range(16)))
    assert all(v["灯"] == "红" and v["错码"] == "作废回执空" and v["回执号"] == "" for v in 结果)

    c3 = sqlite3.connect(str(db))
    try:
        assert c3.execute("SELECT COUNT(*) FROM 作废回执").fetchone()[0] == 2
        合法 = c3.execute("SELECT 回执号 FROM 作废回执").fetchall()
        assert not any(zf.是合法废回号(r[0] or "") for r in 合法)
    finally:
        c3.close()


# ---------------------------------------------------------------- 线程对撞
def test_扫描续挂同窗对撞每缆一回执(tmp_path):
    db = tmp_path / "duizhuang.db"
    c = sqlite3.connect(str(db))
    c.row_factory = sqlite3.Row
    桥纽栈.初始化(c)
    zf.初始化作废(c)
    info = zf.播种袋(c, "attach_void_ok")
    缆表 = [t["缆号"] for t in info["票"]][:4]
    到期 = {t["缆号"]: t["到期毫秒"] for t in info["票"] if t["缆号"] in 缆表}
    c.close()

    停止 = threading.Event()
    裁决 = []
    lock = threading.Lock()

    def 扫描():
        cc = sqlite3.connect(str(db), timeout=10)
        cc.row_factory = sqlite3.Row
        try:
            while not 停止.is_set():
                zf.扫描一轮(cc)
                time.sleep(0.001)
        finally:
            cc.close()

    def 续挂(缆):
        cc = sqlite3.connect(str(db), timeout=10)
        cc.row_factory = sqlite3.Row
        try:
            while not 停止.is_set():
                v = zf.续挂判定(cc, 缆)
                with lock:
                    裁决.append((缆, v.get("灯"), v.get("回执号", ""),
                                zf.当前毫秒() >= 到期[缆]))
                time.sleep(0.001)
        finally:
            cc.close()

    线程 = [threading.Thread(target=扫描)] + [threading.Thread(target=续挂, args=(x,)) for x in 缆表 for _ in range(2)]
    for t in 线程:
        t.start()
    time.sleep(0.4)
    停止.set()
    for t in 线程:
        t.join(timeout=10)
    assert not any(t.is_alive() for t in 线程)

    assert 裁决 and all(灯 != "绿" for _, 灯, _, _ in 裁决)
    过窗 = [r for r in 裁决 if r[3]]
    assert 过窗 and all(灯 == "红" for _, 灯, _, _ in 过窗)

    cc = sqlite3.connect(str(db))
    cc.row_factory = sqlite3.Row
    try:
        for 缆 in 缆表:
            n = cc.execute("SELECT COUNT(*) FROM 作废回执 WHERE 缆号=?", (缆,)).fetchone()[0]
            assert n == 1
            t = cc.execute("SELECT * FROM 超时挂票 WHERE 缆号=?", (缆,)).fetchone()
            r = cc.execute("SELECT * FROM 作废回执 WHERE 缆号=?", (缆,)).fetchone()
            有效, _ = zf.回执是否有效(r, t)
            assert 有效 and t["态"] == "已废" and t["占用态"] == "清"
            终判 = zf.续挂判定(cc, 缆)
            assert 终判["灯"] == "红" and 终判["回执号"] == r["回执号"]
    finally:
        cc.close()
