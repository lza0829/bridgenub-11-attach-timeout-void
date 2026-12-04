from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import 连接
from app.modules import 桥纽栈
from app.modules import 挂缆超时作废 as 作废

api = APIRouter()


def 行(r):
    return dict(r) if r is not None else None


@api.get("/健康")
def 健康():
    return {"ok": True, "服务": "桥纽"}


@api.get("/总览")
def 总览():
    c = 连接()
    try:
        return 桥纽栈.总览(c)
    finally:
        c.close()


@api.get("/空桩")
def 空桩列表():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 空桩 ORDER BY 名").fetchall()]
    c.close()
    return rows


@api.get("/网域袋")
def 列域():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 网域袋 ORDER BY 入册时, 域号").fetchall()]
    c.close()
    return rows


@api.get("/对端口")
def 列对():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 对端口 ORDER BY 成对时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/桥盘台")
def 列桥():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 桥盘台 ORDER BY 建时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/挂缆单")
def 列缆():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 挂缆单 ORDER BY 挂时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/通断试")
def 列试():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 通断试 ORDER BY 记时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/拆缆账")
def 列拆():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 拆缆账 ORDER BY 记时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/桥纽核")
def 核():
    c = 连接()
    try:
        核报 = 桥纽栈.桥纽核(c)
        作废报 = 作废.作废核对(c)
        核报["问题"] = list(核报.get("问题", [])) + 作废报["问题"]
        核报["作废核"] = 作废报["作废核"]
        if 作废报["问题"] and 核报["核对位"] == "通过":
            核报["核对位"] = "漂移"
        return 核报
    finally:
        c.close()


@api.post("/演示清台")
def 清台():
    c = 连接()
    try:
        return 桥纽栈.演示清台(c)
    finally:
        c.close()


@api.post("/演示成对")
def 成对():
    c = 连接()
    try:
        return 桥纽栈.演示成对(c)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 建桥体(BaseModel):
    域号: str = "域甲"


@api.post("/演示建桥")
def 建桥(body: 建桥体):
    c = 连接()
    try:
        return 桥纽栈.演示建桥(c, body.域号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 挂缆体(BaseModel):
    桥号: str = ""
    口名: str = ""


@api.post("/挂缆入桥")
def 挂缆(body: 挂缆体):
    c = 连接()
    try:
        return 桥纽栈.挂缆入桥(c, body.桥号, body.口名)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 忙体(BaseModel):
    缆号: str = ""


@api.post("/占忙点")
def 占忙(body: 忙体):
    c = 连接()
    try:
        return 桥纽栈.占忙点(c, body.缆号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 拆体(BaseModel):
    缆号: str


@api.post("/强拆挂缆")
def 强拆(body: 拆体):
    c = 连接()
    try:
        return 桥纽栈.强拆挂缆(c, body.缆号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 试体(BaseModel):
    源口: str = ""
    目标口: str = ""


@api.post("/通断一试")
def 一试(body: 试体):
    c = 连接()
    try:
        return 桥纽栈.通断一试(c, body.源口, body.目标口)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


# ===== 挂缆超时作废（80ms 短窗 / 废回三齐 / 续挂红新挂绿） =====
class 起票体(BaseModel):
    桥号: str = ""
    口名: str = ""
    袋: str = "attach_void_ok"
    超时毫秒: int | None = None


class 续挂体(BaseModel):
    缆号: str = ""


class 新挂体(BaseModel):
    桥号: str = ""
    口名: str = ""


@api.get("/超时作废/料头")
def 作废料头(袋: str = "attach_void_ok"):
    return {"料头": 作废.读料头(袋), "原文": 作废.料头原文(袋), "键表": 作废.键表(袋)}


@api.get("/超时作废/键表")
def 作废键表():
    return 作废.键表()


@api.get("/超时作废/台账")
def 作废台账():
    c = 连接()
    try:
        作废.初始化作废(c)
        return 作废.台账(c)
    finally:
        c.close()


@api.get("/超时作废/回执")
def 作废回执查询(缆号: str):
    c = 连接()
    try:
        r = 作废.取回执(c, 缆号)
        t = 作废.取票(c, 缆号)
        有效, 原因 = 作废.回执是否有效(r, t)
        return {
            "缆号": 缆号,
            "回执行": 行(r),
            "票行": 行(t),
            "有效": 有效,
            "核验": 原因,
            "样张": 作废.样张回翻(缆号).get("样张"),
        }
    finally:
        c.close()


@api.get("/超时作废/样张")
def 作废样张(缆号: str, 袋: str = "attach_void_ok"):
    c = 连接()
    try:
        回 = 作废.样张回翻(缆号, 袋)
        if not 回.get("样张"):
            录 = 作废.取回执(c, 缆号)
            if 录 is not None:
                d = dict(录)
                回["样张"] = {
                    "缆号": 缆号,
                    "回执号前缀": "废回-",
                    "回执号": d.get("回执号", ""),
                    "必齐": ["缆号", "作废时", "回执号"],
                    "线": d.get("来源线", ""),
                    "来源": "实库作废回执行（按缆号回翻）",
                }
        return 回
    finally:
        c.close()


@api.post("/超时作废/起票")
def 作废起票(body: 起票体):
    c = 连接()
    try:
        return 作废.起超时票(c, body.口名, body.桥号, body.袋, body.超时毫秒)
    except (桥纽栈.桥纽异常, 作废.作废异常) as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


@api.post("/超时作废/扫描一轮")
def 作废扫描一轮():
    c = 连接()
    try:
        作废.初始化作废(c)
        return 作废.扫描一轮(c)
    finally:
        c.close()


@api.post("/超时作废/续挂")
def 作废续挂(body: 续挂体):
    c = 连接()
    try:
        return 作废.续挂判定(c, body.缆号)
    except 作废.作废异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


@api.post("/超时作废/新挂")
def 作废新挂(body: 新挂体):
    c = 连接()
    try:
        return 作废.新挂入桥(c, body.桥号, body.口名)
    except (桥纽栈.桥纽异常, 作废.作废异常) as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


@api.post("/超时作废/拉起核验")
def 作废拉起核验():
    c = 连接()
    try:
        return 作废.拉起核验(c)
    finally:
        c.close()
