#!/usr/bin/env python3
"""扫描续挂对撞 —— 挂缆超时作废的同窗线程对撞夹具。

跑法（仓根）：
    python3 scripts/扫描续挂对撞.py
    python3 -I scripts/扫描续挂对撞.py        # 隔离模式亦可，仅用标准库 + 后端实装

两袋：
  fixtures/attach_void_ok/   正袋：80ms 窗、全齐废回；扫描线程 vs 续挂线程同窗 CAS 对撞
  fixtures/attach_void_leak/ 负袋：半截/帧号残回；拉起核验 + 并发续挂必须红（作废回执空）

退出码 0 = 全部不变量通过；非 0 = 有假绿 / 缺回执 / 串线 / 号段混用。
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

仓根 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(仓根 / "backend"))

from app.modules import 桥纽栈  # noqa: E402
from app.modules import 挂缆超时作废 as zf  # noqa: E402

废回式 = re.compile(r"^废回-[0-9a-f]{10}$")
通过 = 0
失败 = []


def 记(ok: bool, 名: str, 详情: str = "") -> None:
    global 通过
    if ok:
        通过 += 1
        print(f"  [PASS] {名}" + (f" — {详情}" if 详情 else ""))
    else:
        失败.append((名, 详情))
        print(f"  [FAIL] {名} — {详情}")


def 开库(path: Path) -> sqlite3.Connection:
    c = sqlite3.connect(str(path), timeout=10.0)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=10000")
    c.execute("PRAGMA foreign_keys=ON")
    return c


def 初始化播种(path: Path, 袋名: str):
    c = 开库(path)
    桥纽栈.初始化(c)
    zf.初始化作废(c)
    info = zf.播种袋(c, 袋名)
    c.close()
    return info


# ---------------------------------------------------------------- 正袋对撞
def 跑正袋() -> None:
    print("\n=== 正袋 attach_void_ok：扫描器 × 续挂口 同窗对撞 ===")
    h = zf.读料头("attach_void_ok")
    记(int(h.get("短超时毫秒")) == 80 and "80ms" in zf.料头原文("attach_void_ok"),
       "料头短超时阈写入且可断言", f"短超时毫秒={h.get('短超时毫秒')}（料头原文含 80ms）")

    tmp = Path(tempfile.mkdtemp(prefix="duizhuang-ok-"))
    db = tmp / "桥纽.db"
    info = 初始化播种(db, "attach_void_ok")
    缆表 = [t["缆号"] for t in info["票"]]
    到期 = {t["缆号"]: int(t["到期毫秒"]) for t in info["票"]}
    print(f"  临时库：{db}；缆 {len(缆表)} 条；播种时钟 {info['起播毫秒']}")

    裁决记录: list[dict] = []
    记录锁 = threading.Lock()
    停止 = threading.Event()

    def 记裁决(缆号: str, v: dict, 来源: str, 过窗: bool = False) -> None:
        with 记录锁:
            裁决记录.append({"缆号": 缆号, "来源": 来源, "灯": v.get("灯"),
                            "错码": v.get("错码", ""), "回执号": v.get("回执号", ""),
                            "过窗": 过窗})

    def 扫描工(名: str) -> None:
        conn = 开库(db)
        try:
            while not 停止.is_set():
                r = zf.扫描一轮(conn)
                if r["作废"]:
                    with 记录锁:
                        裁决记录.append({"缆号": "<扫描>", "来源": "扫描器",
                                        "灯": "扫描", "错码": "",
                                        "回执号": ",".join(r["出回号"]), "过窗": True})
                time.sleep(0.001)
        finally:
            conn.close()

    def 续挂工(缆号: str, 工号: int) -> None:
        conn = 开库(db)
        try:
            while not 停止.is_set():
                v = zf.续挂判定(conn, 缆号)
                过窗 = zf.当前毫秒() >= 到期[缆]
                记裁决(缆号, v, f"续挂-{工号}", 过窗)
                time.sleep(0.001)
        except Exception as e:  # 线程内异常必须上浮为失败
            with 记录锁:
                裁决记录.append({"缆号": 缆号, "来源": f"续挂-{工号}", "灯": "异常",
                                "错码": repr(e), "回执号": "", "过窗": True})
        finally:
            conn.close()

    线程 = [threading.Thread(target=扫描工, args=("scan",), name="扫描线程")]
    for 缆 in 缆表:
        for 工 in range(3):
            线程.append(threading.Thread(target=续挂工, args=(缆, 工), name=f"续挂-{缆}-{工}"))

    for t in 线程:
        t.start()
    # 让 80ms 归零窗在密集对撞中过去，再持续对撞 400ms
    time.sleep(0.55)
    停止.set()
    for t in 线程:
        t.join(timeout=10)
    记(not any(t.is_alive() for t in 线程), "全部对撞线程收口")

    # 聚焦双线程 CAS 决斗：另插一条专属决斗票（120ms 后到期），
    # 同一缆由扫描器线与到期侧线在归零拍同时单笔作废。
    决斗缆 = "缆-okbag-duel01"
    mc = 开库(db)
    now = zf.当前毫秒()
    mc.execute(
        "INSERT OR REPLACE INTO 挂缆单(缆号,口名,桥号,域号,态,挂时,占用态) VALUES(?,?,?,?,?,?,?)",
        (决斗缆, "veth-okbag-a", "桥-okbag0001", "域甲", "挂", zf.戳从毫秒(now), "占"),
    )
    mc.execute(
        "INSERT OR REPLACE INTO 超时挂票 "
        "(票号,缆号,口名,桥号,域号,键别,态,挂时,挂毫秒,超时毫秒,到期毫秒,占用态) "
        "VALUES(?,?,?,?,?,?, '待挂', ?,?,?,?, '占')",
        (f"挂票-duel-{决斗缆}", 决斗缆, "veth-okbag-a", "桥-okbag0001", "域甲", "新挂",
         zf.戳从毫秒(now), now, 120, now + 120),
    )
    mc.commit()
    mc.close()
    time.sleep(0.14)  # 等过 120ms 归零拍

    决斗结果: list[dict] = []
    决斗锁 = threading.Lock()
    门 = threading.Barrier(2)

    def 决斗(来源: str) -> None:
        conn = 开库(db)
        try:
            门.wait(timeout=5)
            r = zf.作废到期票(conn, 决斗缆, 来源)
            with 决斗锁:
                决斗结果.append(r)
        finally:
            conn.close()

    dt = [threading.Thread(target=决斗, args=(zf.来源_扫描器,)),
          threading.Thread(target=决斗, args=(zf.来源_到期侧,))]
    for t in dt:
        t.start()
    for t in dt:
        t.join(timeout=10)
    新出 = [r for r in 决斗结果 if r.get("新出回执")]
    败 = [r for r in 决斗结果 if (not r.get("新出回执"))]
    同号 = len({r.get("回执号") for r in 决斗结果 if r.get("回执号")}) == 1
    记(len(新出) == 1 and len(决斗结果) == 2, "CAS 决斗恰一方出回执",
       f"出回方线={[r.get('胜者线') for r in 新出]}；结果数={len(决斗结果)}")
    记(len(败) == 1 and 败[0].get("回执号") == 新出[0]["回执号"], "败方闭窗且读赢家回执、不无回执续绿",
       f"败方核验={败[0].get('核验') if 败 else ''}")
    记(同号, "决斗双方回执照同号（一条线）", 新出[0]["回执号"] if 新出 else "")

    # ---- 主连接终态核验 ----
    c = 开库(db)
    try:
        for 缆 in 缆表 + [决斗缆]:
            t = c.execute("SELECT * FROM 超时挂票 WHERE 缆号=?", (缆,)).fetchone()
            r = c.execute("SELECT * FROM 作废回执 WHERE 缆号=?", (缆,)).fetchone()
            单 = c.execute("SELECT * FROM 挂缆单 WHERE 缆号=?", (缆,)).fetchone()
            n = c.execute("SELECT COUNT(*) FROM 作废回执 WHERE 缆号=?", (缆,)).fetchone()[0]
            有效, 原因 = zf.回执是否有效(r, t)
            规范 = bool(r and 废回式.match(r["回执号"] or ""))
            记(n == 1, f"{缆} 每缆恰一张回执行", f"n={n}")
            记(t["态"] == "已废" and t["占用态"] == "清", f"{缆} 票已废且占用列清",
               f"态={t['态']} 占用={t['占用态']}")
            记(单 is not None and 单["占用态"] == "清" and 单["态"] == "卸",
               f"{缆} 挂缆单占用清/态卸（占用也得清）", f"单态={单['态'] if 单 else '?'}")
            记(有效 and 规范 and t["回执号"] == r["回执号"] and t["作废时"] == r["作废时"],
               f"{缆} 三齐且行戳一致", f"号={t['回执号']} 戳={t['作废时']} 线={t['来源线']}（{原因}）")

        # 所有续挂裁决：无绿；过归零窗后的裁决必须全红；有号必为该缆 canonical
        续裁 = [x for x in 裁决记录 if x["来源"].startswith("续挂-")]
        过窗裁 = [x for x in 续裁 if x.get("过窗")]
        绿裁 = [x for x in 续裁 if x["灯"] == "绿"]
        红裁 = [x for x in 过窗裁 if x["灯"] == "红"]
        黄裁 = [x for x in 续裁 if x["灯"] == "黄"]
        异常裁 = [x for x in 续裁 if x["灯"] == "异常"]
        记(len(续裁) > 0 and len(过窗裁) > 0 and len(红裁) == len(过窗裁),
           "对撞过零拍后全部续挂裁决皆红",
           f"续挂调用 {len(续裁)} 次（窗内黄 {len(黄裁)}），过窗 {len(过窗裁)} 次全红，绿 {len(绿裁)}，异常 {len(异常裁)}")
        记(not 绿裁 and not 异常裁, "败方/竞态下无一次无回执续绿",
           f"绿={len(绿裁)} 异常={len(异常裁)}")
        串号 = []
        for x in 续裁:
            canon = c.execute("SELECT 回执号 FROM 超时挂票 WHERE 缆号=?", (x["缆号"],)).fetchone()
            if x["回执号"] and canon and x["回执号"] != canon["回执号"]:
                串号.append((x["缆号"], x["回执号"], canon["回执号"]))
        记(not 串号, "续挂回包回执号恒为本缆 canonical（邻缆抬不动）", f"串号 {len(串号)} 处")

        # 号段分离
        样续 = zf.新续凭号()
        canon_all = [r["回执号"] for r in c.execute("SELECT 回执号 FROM 作废回执").fetchall()]
        混段 = [x for x in canon_all if x.startswith(zf.续凭前缀 + "-")]
        记(zf.号段不混(canon_all[0], 样续) and not 混段 and re.match(r"^续凭-[0-9a-f]{10}$", 样续),
           "废回号段与续凭号段分离不混用", f"废回示例={canon_all[0]}；续凭示例={样续}")

        # 先作废后续挂红（终态再点一次）
        终红 = zf.续挂判定(c, 缆表[0])
        记(终红["灯"] == "红" and 终红["错码"] == zf.错码_超时作废 and bool(终红["回执号"]),
           "归零后废回有号：旧缆续挂终判红", f"回执={终红['回执号']}")

        # 再新挂绿（同口空出，新缆新号）
        新 = zf.新挂入桥(c, 桥号="桥-okbag0001", 口名="veth-okbag-a")
        旧缆集 = set(缆表 + [决斗缆])
        记(新["灯"] == "绿" and 新["可新挂"] is True and 新["缆号"] not in 旧缆集,
           "新挂键另起新缆仍可绿", f"新缆={新['缆号']} 窗={新['超时毫秒']}ms")
        再红 = zf.续挂判定(c, 缆表[0])
        记(再红["灯"] == "红" and 再红["回执号"] == 终红["回执号"],
           "新挂之后旧缆续挂仍红且回执照旧", 再红["回执号"])
    finally:
        c.close()
    print("  >> 正袋对撞结束")


# ---------------------------------------------------------------- 负袋残回
def 跑负袋() -> None:
    print("\n=== 负袋 attach_void_leak：半写/帧号残回拉起 + 并发续挂 ===")
    tmp = Path(tempfile.mkdtemp(prefix="duizhuang-leak-"))
    db = tmp / "桥纽.db"
    info = 初始化播种(db, "attach_void_leak")
    缆表 = [t["缆号"] for t in info["票"]]
    print(f"  临时库：{db}；残缆 {缆表}")

    # 模拟进程拉起：丢弃播种连接，新开连接做启动核验
    c = 开库(db)
    try:
        报 = zf.拉起核验(c)
        for 条 in 报["报告"]:
            记(条["占用态"] == "清", f"拉起后 {条['缆号']} 占用列已清", f"占用={条['占用态']}")
            记(条["回执有效"] is False, f"拉起核验不认残回为有效",
               "；".join(条["问题"]) or "残回无效")
        记(报["核验位"] == "残回待拒", "拉起核验位=残回待拒（禁假有效）", 报["核验位"])
    finally:
        c.close()

    裁决: list[dict] = []
    lock = threading.Lock()
    停止 = threading.Event()

    def 工(缆号: str, 工号: int) -> None:
        conn = 开库(db)
        try:
            while not 停止.is_set():
                v = zf.续挂判定(conn, 缆号)
                with lock:
                    裁决.append({"缆号": 缆号, "工": 工号, "灯": v.get("灯"),
                                "错码": v.get("错码", ""), "回执号": v.get("回执号", ""),
                                "文案": v.get("文案", "")})
                time.sleep(0.001)
        except Exception as e:
            with lock:
                裁决.append({"缆号": 缆号, "工": 工号, "灯": "异常",
                            "错码": repr(e), "回执号": "", "文案": ""})
        finally:
            conn.close()

    ts = [threading.Thread(target=工, args=(缆, i)) for 缆 in 缆表 for i in range(4)]
    for t in ts:
        t.start()
    time.sleep(0.35)
    停止.set()
    for t in ts:
        t.join(timeout=10)
    记(not any(t.is_alive() for t in ts), "负袋并发续挂线程收口")

    坏绿 = [v for v in 裁决 if v["灯"] == "绿"]
    坏码 = [v for v in 裁决 if v["错码"] != zf.错码_回执空 or v["灯"] != "红"]
    坏文 = [v for v in 裁决 if zf.错码_回执空 not in (v.get("文案") or "")]
    异常 = [v for v in 裁决 if v["灯"] == "异常"]
    记(len(裁决) > 0 and not 坏绿 and not 坏码 and not 异常,
       f"负袋 {len(裁决)} 次并发续挂全部红且错码=作废回执空",
       f"绿={len(坏绿)} 错码异常={len(坏码)} 异常={len(异常)}")
    记(not 坏文, "过期票再挂回包固定携带「作废回执空」文案", f"缺文案 {len(坏文)} 条")
    记(all(v["回执号"] == "" for v in 裁决), "残回场景回包不回吐任何有效废回号")

    c = 开库(db)
    try:
        回行 = c.execute("SELECT 回执号 FROM 作废回执").fetchall()
        总行 = len(回行)
        有效行 = sum(1 for r in 回行 if zf.是合法废回号(r["回执号"] or ""))
        帧存 = sum(1 for r in 回行 if (r["回执号"] or "").startswith("倒计时帧"))
        记(总行 == 2 and 有效行 == 0 and 帧存 == 1,
           "残回未被补成假有效：仍仅两条残行、零合法废回、帧号留证",
           f"总行={总行} 合法废回={有效行} 帧号残行={帧存}")
        sr = zf.扫描一轮(c)
        记(sr["到期数"] == 0, "扫描器不重开已废残票（一条线不串）", f"到期数={sr['到期数']}")
        # 负袋不挡新挂
        新 = zf.新挂入桥(c, 桥号="桥-leakbag01", 口名="veth-leak-a")
        记(新["灯"] == "绿", "负袋占用清后新挂口仍可绿", f"新缆={新['缆号']}")
    finally:
        c.close()
    print("  >> 负袋对撞结束")


def main() -> int:
    print("桥纽 · 挂缆超时作废 · 扫描/续挂对撞")
    print(f"仓根={仓根}；Python={sys.version.split()[0]}")
    for 袋跑 in (跑正袋, 跑负袋):
        try:
            袋跑()
        except Exception:
            print(f"\n[FATAL] {袋跑.__name__} 异常：")
            traceback.print_exc()
            失败.append((袋跑.__name__, "脚本异常中断（见 traceback）"))
    print(f"\n断言通过 {通过} 项；失败 {len(失败)} 项。")
    if 失败:
        print("失败清单：")
        for 名, 详情 in 失败:
            print(f"  - {名}: {详情}")
        print("\n扫描续挂对撞：未通过 ✗")
        return 1
    print("扫描续挂对撞：正袋 attach_void_ok / 负袋 attach_void_leak 全部通过 ✓")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
