"""空桩挂缆超时作废 — 实装。

一条作废回执只跟一条线：
  * 扫描器侧：``扫描一轮`` 扫到归零拍，CAS 抢入 ``待挂→已废`` 并出 ``废回`` 回执；
  * 挂缆到期侧：``续挂判定`` 遇到到期未废票，由续挂口自身完成作废并出回执。

两条线对撞时靠 SQLite 行级 CAS（``UPDATE ... WHERE 态='待挂'`` + 同一事务落回执/清占用/落拆账）
保证每缆恰一张有效回执；败方只读到赢家的回执，绝不允许无回执续绿。

铁律：
  * 超时作废对外生效时，缆号 / 作废时 / 回执号 三齐，占用列同步清；
  * 半截残回执、倒计时帧号、邻缆回执一律不得判为有效；
  * ``废回-`` 与 ``续凭-`` 号段严格分离，禁止混用；
  * 扫描时钟用服务端真实毫秒（``time.time``），不读页面倒计时像素。
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.modules import 桥纽栈

# ---- 词表 / 常量（勿与其它夹具的忙点拆账、冻窗令牌词串名） ----
回执前缀 = "废回"
续凭前缀 = "续凭"
挂票前缀 = "挂票"
错码_回执空 = "作废回执空"
错码_超时作废 = "挂缆超时作废"
来源_扫描器 = "扫描器"
来源_到期侧 = "到期侧"
键_续挂 = "续挂"
键_新挂 = "新挂"

默认短超时毫秒 = 80  # 料头写明 80ms：短窗，便于对撞与断言

_废回号式 = re.compile(r"^废回-[0-9a-f]{10}$")
_续凭号式 = re.compile(r"^续凭-[0-9a-f]{10}$")


class 作废异常(Exception):
    """超时作废链路的业务拒绝（路由层映射 400）。"""

    def __init__(self, 消息: str, 错码: str = ""):
        super().__init__(消息)
        self.错码 = 错码


# ---- 时钟与号段 ----
def 当前毫秒() -> int:
    return int(time.time() * 1000)


def 戳从毫秒(ms: int) -> str:
    return datetime.fromtimestamp(max(ms, 0) / 1000, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def 新废回号() -> str:
    return f"{回执前缀}-{uuid.uuid4().hex[:10]}"


def 新续凭号() -> str:
    return f"{续凭前缀}-{uuid.uuid4().hex[:10]}"


def 新挂票号() -> str:
    return f"{挂票前缀}-{uuid.uuid4().hex[:10]}"


def 是合法废回号(号: str) -> bool:
    return bool(号) and bool(_废回号式.match(号 or ""))


def 是合法续凭号(号: str) -> bool:
    return bool(号) and bool(_续凭号式.match(号 or ""))


def 号段不混(废回号: str, 续凭号: str = "") -> bool:
    """废回号不得落在续凭段，反之亦然；两段各自成式。"""
    if not 是合法废回号(废回号):
        return False
    if 废回号.startswith(续凭前缀 + "-"):
        return False
    if 续凭号:
        if not 是合法续凭号(续凭号):
            return False
        if 续凭号.startswith(回执前缀 + "-"):
            return False
        if 废回号[-10:] == 续凭号[-10:]:
            return False
    return True


# ---- 料袋（料头 / 场景 / 样张，按缆号回翻） ----
def 仓库根() -> Path:
    return Path(__file__).resolve().parents[4]


def 料袋路径(袋名: str) -> Path | None:
    候选 = []
    预置 = os.environ.get("预置目录")
    if 预置:
        候选.append(Path(预置) / 袋名)
    候选.append(仓库根() / "fixtures" / 袋名)
    候选.append(仓库根() / 袋名)  # 仓根真实料袋或同名软链
    for p in 候选:
        try:
            if p.is_dir() and (p / "料头.json").is_file():
                return p
        except OSError:
            continue
    return None


def 内置料头(袋名: str = "attach_void_ok") -> dict:
    return {
        "袋号": 袋名,
        "短超时": "80ms",
        "短超时毫秒": 默认短超时毫秒,
        "超时阈毫秒": 默认短超时毫秒,
        "回执前缀": 回执前缀,
        "续凭前缀": 续凭前缀,
        "错码_回执空": 错码_回执空,
        "键": {键_续挂: 键_续挂, 键_新挂: 键_新挂},
        "分色": {
            键_续挂: "#c0392b",
            键_新挂: "#1a7a4c",
            "占用列": "#b7791f",
            "作废列": "#d6408f",
        },
    }


def 读料头(袋名: str = "attach_void_ok") -> dict:
    p = 料袋路径(袋名)
    if p is None:
        return 内置料头(袋名)
    with (p / "料头.json").open("r", encoding="utf-8") as f:
        return json.load(f)


def 料头原文(袋名: str) -> str:
    p = 料袋路径(袋名)
    if p is None:
        return json.dumps(内置料头(袋名), ensure_ascii=False)
    return (p / "料头.json").read_text(encoding="utf-8")


def 短超时毫秒(袋名: str = "attach_void_ok", 显式: int | None = None) -> int:
    if 显式 is not None:
        return int(显式)
    h = 读料头(袋名)
    return int(h.get("短超时毫秒") or h.get("超时阈毫秒") or 默认短超时毫秒)


def 读场景(袋名: str) -> dict:
    p = 料袋路径(袋名)
    if p is None:
        raise 作废异常(f"料袋缺失：{袋名}", 错码_回执空)
    with (p / "场景.json").open("r", encoding="utf-8") as f:
        return json.load(f)


def 读样张(袋名: str) -> list[dict]:
    p = 料袋路径(袋名)
    if p is None:
        return []
    f = p / "样张.json"
    if not f.is_file():
        return []
    with f.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return data.get("回翻", []) if isinstance(data, dict) else data


def 样张回翻(缆号: str, 袋名: str = "attach_void_ok") -> dict:
    for 样 in 读样张(袋名):
        if 样.get("缆号") == 缆号:
            return {"袋": 袋名, "缆号": 缆号, "样张": 样}
    return {"袋": 袋名, "缆号": 缆号, "样张": None, "说明": "料袋样张无此缆号"}


# ---- 建表 / 迁移 ----
def 初始化作废(c: sqlite3.Connection) -> None:
    c.executescript(
        """
CREATE TABLE IF NOT EXISTS 超时挂票 (
  票号 TEXT PRIMARY KEY,
  缆号 TEXT NOT NULL UNIQUE,
  口名 TEXT NOT NULL,
  桥号 TEXT NOT NULL,
  域号 TEXT NOT NULL DEFAULT '域甲',
  键别 TEXT NOT NULL DEFAULT '新挂',
  态 TEXT NOT NULL DEFAULT '待挂',
  挂时 TEXT NOT NULL,
  挂毫秒 INTEGER NOT NULL,
  超时毫秒 INTEGER NOT NULL DEFAULT 80,
  到期毫秒 INTEGER NOT NULL,
  占用态 TEXT NOT NULL DEFAULT '占',
  作废时 TEXT NOT NULL DEFAULT '',
  作废毫秒 INTEGER NOT NULL DEFAULT 0,
  回执号 TEXT NOT NULL DEFAULT '',
  来源线 TEXT NOT NULL DEFAULT '',
  核验态 TEXT NOT NULL DEFAULT '正常'
);
CREATE TABLE IF NOT EXISTS 作废回执 (
  回执号 TEXT PRIMARY KEY,
  缆号 TEXT NOT NULL UNIQUE,
  票号 TEXT NOT NULL DEFAULT '',
  作废时 TEXT NOT NULL,
  作废毫秒 INTEGER NOT NULL DEFAULT 0,
  来源线 TEXT NOT NULL,
  写全 INTEGER NOT NULL DEFAULT 1,
  落库批 TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_超时票_态到期 ON 超时挂票(态, 到期毫秒);
CREATE INDEX IF NOT EXISTS idx_废回_缆 ON 作废回执(缆号);
"""
    )
    # 旧库迁移：挂缆单补 占用列 / 作废列（分色点验用）
    列 = {r["name"] for r in c.execute("PRAGMA table_info(挂缆单)").fetchall()}
    if 列:
        if "占用态" not in 列:
            c.execute("ALTER TABLE 挂缆单 ADD COLUMN 占用态 TEXT NOT NULL DEFAULT '占'")
        if "作废回执号" not in 列:
            c.execute("ALTER TABLE 挂缆单 ADD COLUMN 作废回执号 TEXT NOT NULL DEFAULT ''")
        if "作废时" not in 列:
            c.execute("ALTER TABLE 挂缆单 ADD COLUMN 作废时 TEXT NOT NULL DEFAULT ''")
    c.commit()


def 确保就绪(c: sqlite3.Connection) -> None:
    """入口兜底：表在则只做一次轻量探测；缺表才跑完整建表/迁移。"""
    有 = c.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='超时挂票'"
    ).fetchone()
    if not 有:
        初始化作废(c)


# ---- 读取 ----
def 取票(c: sqlite3.Connection, 缆号: str) -> sqlite3.Row | None:
    return c.execute("SELECT * FROM 超时挂票 WHERE 缆号=?", (缆号,)).fetchone()


def 取回执(c: sqlite3.Connection, 缆号: str) -> sqlite3.Row | None:
    return c.execute("SELECT * FROM 作废回执 WHERE 缆号=?", (缆号,)).fetchone()


def 台账(c: sqlite3.Connection) -> dict:
    确保就绪(c)
    票 = [dict(r) for r in c.execute("SELECT * FROM 超时挂票 ORDER BY 挂毫秒, 缆号").fetchall()]
    回执 = [dict(r) for r in c.execute("SELECT * FROM 作废回执 ORDER BY 作废毫秒, 回执号").fetchall()]
    return {"票": 票, "回执": 回执, "键表": 键表()}


def 键表(袋名: str = "attach_void_ok") -> dict:
    h = 读料头(袋名)
    色 = h.get("分色", {})
    return {
        键_续挂: {
            "键": 键_续挂,
            "色": 色.get(键_续挂, "#c0392b"),
            "类名": "键-续挂",
            "动作": "续挂判定",
            "含义": "旧缆超时作废后回挂本缆：有号或残号皆红，绝不假绿",
        },
        键_新挂: {
            "键": 键_新挂,
            "色": 色.get(键_新挂, "#1a7a4c"),
            "类名": "键-新挂",
            "动作": "新挂入桥",
            "含义": "空口另起新缆：可绿，与旧缆作废互不牵连",
        },
    }


# ---- 回执核验：三齐 + 行戳一致 + 号段 + 邻缆不串 ----
def 回执是否有效(
    回执行: sqlite3.Row | dict | None, 票行: sqlite3.Row | dict | None = None
) -> tuple[bool, str]:
    if 回执行 is None:
        return False, "无作废回执行"
    r = dict(回执行)
    t = dict(票行) if 票行 is not None else None
    号 = str(r.get("回执号") or "")
    if not 号:
        return False, "回执号空（半截落库）"
    if not 是合法废回号(号):
        return False, f"回执号非废回号段或为帧号/残号：{号}"
    if str(r.get("缆号") or "") != str(t.get("缆号") if t else r.get("缆号")):
        return False, "回执缆号与票缆号不一致（邻缆回执串线）"
    if not str(r.get("作废时") or ""):
        return False, "作废时缺戳"
    if str(r.get("来源线") or "") not in (来源_扫描器, 来源_到期侧):
        return False, "回执来源线不明"
    if int(r.get("写全") or 0) != 1:
        return False, "回执半截落库（写全=0）"
    if t is not None:
        if t.get("回执号") and t["回执号"] != 号:
            return False, "票栏回执号与回执行各说各话"
        if t.get("作废时") and t["作废时"] != str(r.get("作废时")):
            return False, "票栏作废时与回执戳不一致"
        if t.get("来源线") and t["来源线"] != str(r.get("来源线")):
            return False, "票与回执来源线不一致"
    return True, "齐"


def 固定空回文案(缆号: str, 原因: str = "") -> str:
    return (
        f"{错码_回执空}：缆{缆号}的超时作废回执须缆号、作废时、回执号三齐；"
        f"当前{原因 or '回执栏空/半截'}，残回与帧号不得假有效，"
        f"占用已清但旧缆续挂一律红拒，请走新挂键另起新缆。"
    )


# ---- 起票 / 新挂 ----
def 起超时票(
    c: sqlite3.Connection,
    口名: str = "",
    桥号: str = "",
    袋名: str = "attach_void_ok",
    超时毫秒: int | None = None,
    时刻毫秒: int | None = None,
) -> dict:
    """空桩挂缆进入 80ms 超时窗：先经主链挂出真实缆单，再立超时挂票。"""
    确保就绪(c)
    阈 = 短超时毫秒(袋名, 超时毫秒)
    缆 = 桥纽栈.挂缆入桥(c, 桥号 or "", 口名 or "")
    now = 当前毫秒() if 时刻毫秒 is None else 时刻毫秒
    缆号 = 缆["缆号"]
    单 = c.execute("SELECT * FROM 挂缆单 WHERE 缆号=?", (缆号,)).fetchone()
    票号 = 新挂票号()
    c.execute(
        """INSERT INTO 超时挂票
           (票号,缆号,口名,桥号,域号,键别,态,挂时,挂毫秒,超时毫秒,到期毫秒,占用态)
           VALUES(?,?,?,?,?,?, '待挂', ?,?,?,?, '占')""",
        (
            票号,
            缆号,
            缆["口名"],
            缆["桥号"],
            单["域号"] if 单 else "",
            键_新挂,
            戳从毫秒(now),
            now,
            阈,
            now + 阈,
        ),
    )
    c.execute("UPDATE 挂缆单 SET 占用态='占' WHERE 缆号=?", (缆号,))
    c.commit()
    return dict(取票(c, 缆号))


def 新挂入桥(c: sqlite3.Connection, 桥号: str = "", 口名: str = "") -> dict:
    """新挂键：空口另起新缆，立即绿；同样立 80ms 窗票但不影响本次绿灯判定。"""
    票 = 起超时票(c, 口名=口名, 桥号=桥号, 袋名="attach_void_ok")
    return {
        "灯": "绿",
        "判定": "新挂可绿",
        "可新挂": True,
        "缆号": 票["缆号"],
        "口名": 票["口名"],
        "桥号": 票["桥号"],
        "票号": 票["票号"],
        "超时毫秒": 票["超时毫秒"],
        "到期毫秒": 票["到期毫秒"],
        "文案": f"新挂键分键另起新缆 {票['缆号']}，空口可挂，判绿；旧缆作废不牵连本口。",
    }


# ---- 核心：原子作废（一条线出回执） ----
def 作废到期票(
    c: sqlite3.Connection,
    缆号: str,
    来源线: str,
    时刻毫秒: int | None = None,
) -> dict:
    now = 当前毫秒() if 时刻毫秒 is None else 时刻毫秒
    t = 取票(c, 缆号)
    if t is None:
        raise 作废异常(f"无此超时挂票：{缆号}", "无挂票")
    t = dict(t)
    if t["态"] == "已废":
        r = 取回执(c, 缆号)
        有效, 原因 = 回执是否有效(r, t)
        return {
            "缆号": 缆号,
            "新出回执": False,
            "胜者线": t["来源线"],
            "回执号": t["回执号"] or (dict(r)["回执号"] if r else ""),
            "作废时": t["作废时"],
            "来源线": t["来源线"],
            "回执有效": 有效,
            "核验": 原因,
        }
    if now < int(t["到期毫秒"]):
        return {
            "缆号": 缆号,
            "新出回执": False,
            "胜者线": "",
            "回执号": "",
            "作废时": "",
            "来源线": "",
            "回执有效": False,
            "核验": f"未到零（余 {int(t['到期毫秒']) - now}ms）",
            "未到期": True,
        }

    # CAS：只有仍为 待挂 的一行能翻成 已废；与回执/占用/拆账同一事务。
    回执号 = 新废回号()
    ts = 戳从毫秒(now)
    cur = c.execute(
        "UPDATE 超时挂票 SET 态='已废', 作废时=?, 作废毫秒=?, 回执号=?, 来源线=?, "
        "占用态='清', 核验态='正常' WHERE 缆号=? AND 态='待挂'",
        (ts, now, 回执号, 来源线, 缆号),
    )
    if cur.rowcount != 1:
        c.rollback()
        旧 = 取票(c, 缆号)
        r = 取回执(c, 缆号)
        return {
            "缆号": 缆号,
            "新出回执": False,
            "胜者线": (dict(旧)["来源线"] if 旧 else ""),
            "回执号": (dict(旧)["回执号"] if 旧 else "") or (dict(r)["回执号"] if r else ""),
            "作废时": (dict(旧)["作废时"] if 旧 else "") or (dict(r)["作废时"] if r else ""),
            "来源线": (dict(旧)["来源线"] if 旧 else ""),
            "回执有效": True,
            "核验": "CAS 落败，读赢家回执",
            "落败": True,
        }
    c.execute(
        "INSERT INTO 作废回执(回执号,缆号,票号,作废时,作废毫秒,来源线,写全,落库批) "
        "VALUES(?,?,?,?,?,?,1,?)",
        (回执号, 缆号, t["票号"], ts, now, 来源线, f"批-{now}"),
    )
    c.execute(
        "UPDATE 挂缆单 SET 态='卸', 占用态='清', 作废回执号=?, 作废时=? WHERE 缆号=?",
        (回执号, ts, 缆号),
    )
    账号 = 桥纽栈.新号("拆")
    c.execute(
        "INSERT INTO 拆缆账(账号,缆号,仍忙因,错码,记时) VALUES(?,?,?,?,?)",
        (账号, 缆号, "超时窗到，占用清", 错码_超时作废, ts),
    )
    c.commit()
    return {
        "缆号": 缆号,
        "新出回执": True,
        "胜者线": 来源线,
        "回执号": 回执号,
        "作废时": ts,
        "来源线": 来源线,
        "回执有效": True,
        "账号": 账号,
        "核验": "三齐落库，占用已清，拆账同批",
    }


def 扫描一轮(c: sqlite3.Connection, 时刻毫秒: int | None = None) -> dict:
    """扫描器侧：扫所有到零待挂票，逐缆 CAS 作废出回执。"""
    确保就绪(c)
    now = 当前毫秒() if 时刻毫秒 is None else 时刻毫秒
    到期 = c.execute(
        "SELECT 缆号 FROM 超时挂票 WHERE 态='待挂' AND 到期毫秒<=? ORDER BY 到期毫秒, 缆号",
        (now,),
    ).fetchall()
    作废 = []
    for row in 到期:
        作废.append(作废到期票(c, row["缆号"], 来源_扫描器, 时刻毫秒=now))
    return {
        "扫描时": 戳从毫秒(now),
        "扫描毫秒": now,
        "到期数": len(到期),
        "作废": 作废,
        "出回号": [x["回执号"] for x in 作废 if x.get("新出回执")],
    }


# ---- 续挂口：旧缆回挂判定（对撞的另一端） ----
def 续挂判定(c: sqlite3.Connection, 缆号: str, 时刻毫秒: int | None = None) -> dict:
    确保就绪(c)
    t = 取票(c, 缆号)
    if t is None:
        raise 作废异常(f"无此缆号超时挂票：{缆号}", "无挂票")
    t = dict(t)
    now = 当前毫秒() if 时刻毫秒 is None else 时刻毫秒

    # 挂窗未到零：占用仍在，不给红也不给绿的续挂成立。
    if t["态"] == "待挂" and now < int(t["到期毫秒"]):
        return {
            "缆号": 缆号,
            "灯": "黄",
            "判定": "挂窗内",
            "可续挂": False,
            "错码": "",
            "回执号": "",
            "作废时": "",
            "来源线": "",
            "剩余毫秒": int(t["到期毫秒"]) - now,
            "文案": f"缆{缆号} 80ms 超时窗未到零（余 {int(t['到期毫秒']) - now}ms），占用仍在。",
        }

    # 到零仍待挂：续挂口作为“挂缆到期侧”抢先作废并出回执（与扫描器同窗对撞由 CAS 定胜负）。
    if t["态"] == "待挂":
        闭 = 作废到期票(c, 缆号, 来源_到期侧, 时刻毫秒=now)
        if 闭.get("未到期"):
            return {
                "缆号": 缆号, "灯": "黄", "判定": "挂窗内", "可续挂": False,
                "错码": "", "回执号": "", "作废时": "", "来源线": "",
                "剩余毫秒": int(t["到期毫秒"]) - now,
                "文案": f"缆{缆号} 超时窗未到零。",
            }
        return _红回包(缆号, 闭["回执号"], 闭["作废时"], 闭["来源线"], 闭.get("回执有效", True))

    # 已废：只认本缆那条有效回执；残回 / 空回 / 帧号 / 串线一律 作废回执空 红拒。
    r = 取回执(c, 缆号)
    有效, 原因 = 回执是否有效(r, t)
    if 有效:
        return _红回包(缆号, t["回执号"] or dict(r)["回执号"], t["作废时"] or dict(r)["作废时"],
                      t["来源线"] or dict(r)["来源线"], True)
    return {
        "缆号": 缆号,
        "灯": "红",
        "判定": "续挂红拒",
        "可续挂": False,
        "错码": 错码_回执空,
        "回执号": "",
        "作废时": t.get("作废时", ""),
        "来源线": t.get("来源线", ""),
        "残因": 原因,
        "文案": 固定空回文案(缆号, 原因),
    }


def _红回包(缆号: str, 回执号: str, 作废时: str, 来源线: str, 有效: bool) -> dict:
    return {
        "缆号": 缆号,
        "灯": "红",
        "判定": "作废后续挂红",
        "可续挂": False,
        "错码": 错码_超时作废,
        "回执号": 回执号,
        "作废时": 作废时,
        "来源线": 来源线,
        "回执有效": 有效,
        "文案": (
            f"缆{缆号}已超时作废，{回执前缀}回执 {回执号}（{来源线}线）三齐；"
            f"归零后旧缆续挂必须红，拒绝续绿。如需挂缆请用新挂键另起新缆（可绿）。"
        ),
    }


# ---- 拉起核验（半写残回 + 重启） ----
def 拉起核验(c: sqlite3.Connection) -> dict:
    初始化作废(c)
    报告 = []
    for t in c.execute("SELECT * FROM 超时挂票 ORDER BY 挂毫秒, 缆号").fetchall():
        t = dict(t)
        问题 = []
        r = 取回执(c, t["缆号"])
        有效, 原因 = 回执是否有效(r, t)
        if t["态"] == "已废":
            if not 有效:
                问题.append(f"回执禁假有效：{原因}")
            # 作废对外生效的另一半：占用列必须已清；半写拉起时若未清则补清并留痕。
            if t.get("占用态") != "清":
                c.execute("UPDATE 超时挂票 SET 占用态='清' WHERE 缆号=?", (t["缆号"],))
                c.execute("UPDATE 挂缆单 SET 占用态='清' WHERE 缆号=?", (t["缆号"],))
                问题.append("占用列未清，拉起已补清")
            单 = c.execute("SELECT 占用态 FROM 挂缆单 WHERE 缆号=?", (t["缆号"],)).fetchone()
            单占用 = dict(单)["占用态"] if 单 else ""
            if 单占用 and 单占用 != "清":
                c.execute("UPDATE 挂缆单 SET 占用态='清' WHERE 缆号=?", (t["缆号"],))
                问题.append("挂缆单占用列拉起补清")
        报告.append(
            {
                "缆号": t["缆号"],
                "票态": t["态"],
                "占用态": "清" if t["态"] == "已废" else t["占用态"],
                "回执有无": bool(r is not None and str(dict(r).get("回执号") or "")),
                "回执有效": 有效,
                "回执号": t.get("回执号", ""),
                "来源线": t.get("来源线", ""),
                "问题": 问题,
            }
        )
    c.commit()
    硬伤 = [x for x in 报告 if any("禁假有效" in q for q in x["问题"])]
    return {
        "核验位": "通过" if not 硬伤 else "残回待拒",
        "报告": 报告,
        "说明": "残回只判废不补号；续挂一律按 作废回执空 红拒。",
    }


# ---- 桥纽核并入：交缆号 / 作废回执有无 / 占用态 ----
def 作废核对(c: sqlite3.Connection) -> dict:
    确保就绪(c)
    项 = []
    问题 = []
    for t in c.execute("SELECT * FROM 超时挂票 ORDER BY 挂毫秒, 缆号").fetchall():
        t = dict(t)
        r = 取回执(c, t["缆号"])
        有效, 原因 = 回执是否有效(r, t)
        条 = {
            "缆号": t["缆号"],
            "口名": t["口名"],
            "票态": t["态"],
            "占用态": t["占用态"],
            "回执有无": bool(r is not None and str(dict(r).get("回执号") or "")),
            "回执有效": 有效 if t["态"] == "已废" else None,
            "回执号": t.get("回执号", ""),
            "作废时": t.get("作废时", ""),
            "来源线": t.get("来源线", ""),
        }
        项.append(条)
        if t["态"] == "已废":
            if not 有效:
                问题.append(f"缆{t['缆号']}作废回执不全（{原因}），续挂须红拒")
            if t["占用态"] != "清":
                问题.append(f"缆{t['缆号']}已作废但占用列未清")
            if 有效 and t.get("回执号") and not 是合法废回号(t["回执号"]):
                问题.append(f"缆{t['缆号']}废回号段非法：{t['回执号']}")
    return {"作废核": 项, "问题": 问题}


# ---- 料袋播种（正负两袋供脚本 / 测试同批跑） ----
def 播种袋(c: sqlite3.Connection, 袋名: str, 时刻毫秒: int | None = None) -> dict:
    确保就绪(c)
    h = 读料头(袋名)
    场 = 读场景(袋名)
    now = 当前毫秒() if 时刻毫秒 is None else 时刻毫秒
    ts = 戳从毫秒(now)
    阈默认 = int(h.get("短超时毫秒") or h.get("超时阈毫秒") or 默认短超时毫秒)

    c.execute("INSERT OR IGNORE INTO 网域袋(域号,名,态,入册时) VALUES(?,?,?,?)",
               ("域甲", "业务域甲", "活", ts))
    c.execute("INSERT OR IGNORE INTO 网域袋(域号,名,态,入册时) VALUES(?,?,?,?)",
               ("域乙", "旁路域乙", "活", ts))
    对 = 场.get("对端", {})
    if 对:
        c.execute(
            "INSERT OR IGNORE INTO 对端口(对号,甲端,乙端,甲域,乙域,态,成对时) VALUES(?,?,?,?,?,?,?)",
            (对.get("对号", f"对-{袋名}"), 对.get("甲端", "veth-bag-a"),
             对.get("乙端", "veth-bag-b"), 对.get("甲域", "域甲"), 对.get("乙域", "域乙"),
             "活", ts),
        )
    桥 = 场.get("桥", {})
    if 桥:
        c.execute(
            "INSERT OR IGNORE INTO 桥盘台(桥号,名,所属域,态,建时) VALUES(?,?,?,?,?)",
            (桥.get("桥号", f"桥-{袋名}"), f"桥-{袋名}", 桥.get("所属域", "域甲"), "开", ts),
        )

    票信息 = []
    for i, t in enumerate(场.get("票", [])):
        缆号 = t["缆号"]
        口名 = t.get("口名", 对.get("甲端", "veth-bag-a"))
        桥号 = t.get("桥号", 桥.get("桥号", f"桥-{袋名}"))
        域号 = t.get("域号", 桥.get("所属域", "域甲"))
        挂毫秒 = now - int(t.get("挂前毫秒", 0))
        超时 = int(t.get("超时毫秒", 阈默认))
        if "到期毫秒" in t:
            到期 = int(t["到期毫秒"])
        else:
            偏移 = int(t.get("到期偏移毫秒", 超时))
            到期 = now + 偏移
        票态 = t.get("态", "待挂")
        占用 = t.get("占用态", "占" if 票态 == "待挂" else "清")
        作废时 = t.get("作废时", "")
        作废毫秒 = int(t.get("作废毫秒", 0)) or (到期 if 票态 == "已废" else 0)
        回执号 = t.get("回执号", "")
        来源线 = t.get("来源线", "")
        c.execute(
            "INSERT OR REPLACE INTO 挂缆单(缆号,口名,桥号,域号,态,挂时,占用态,作废回执号,作废时) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (缆号, 口名, 桥号, 域号, t.get("缆态", "挂" if 票态 == "待挂" else "卸"),
             戳从毫秒(挂毫秒), 占用, 回执号, 作废时),
        )
        c.execute(
            "INSERT OR REPLACE INTO 超时挂票 "
            "(票号,缆号,口名,桥号,域号,键别,态,挂时,挂毫秒,超时毫秒,到期毫秒,占用态,作废时,"
            "作废毫秒,回执号,来源线,核验态) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (t.get("票号", f"挂票-{袋名}-{i:02d}"), 缆号, 口名, 桥号, 域号,
             t.get("键别", 键_新挂), 票态, 戳从毫秒(挂毫秒), 挂毫秒, 超时, 到期, 占用,
             作废时, 作废毫秒, 回执号, 来源线, t.get("核验态", "正常")),
        )
        残 = t.get("残回执")
        if 残 is not None:
            c.execute(
                "INSERT OR REPLACE INTO 作废回执(回执号,缆号,票号,作废时,作废毫秒,来源线,写全,落库批) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (str(残.get("回执号", "")), 缆号, t.get("票号", f"挂票-{袋名}-{i:02d}"),
                 str(残.get("作废时", "")), int(残.get("作废毫秒", 0)),
                 str(残.get("来源线", 来源_扫描器)), int(残.get("写全", 0)), f"残批-{袋名}"),
            )
        票信息.append({"缆号": 缆号, "到期毫秒": 到期, "票态": 票态, "占用态": 占用})
    c.commit()
    return {"袋": 袋名, "料头": h, "票": 票信息, "起播毫秒": now}
