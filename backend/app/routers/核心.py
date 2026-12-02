from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import 连接
from app.modules import 桥纽栈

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
        return 桥纽栈.桥纽核(c)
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
