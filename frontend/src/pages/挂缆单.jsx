import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";

export default function 挂缆单() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  const 刷新 = async () => {
    set错("");
    try { setRows(await 取("/挂缆单")); } catch (e) { set错(String(e.message || e)); }
  };
  useEffect(() => { 刷新(); }, []);
  const 最新 = rows.find((r) => r.态 === "挂" || r.态 === "忙");
  return (
    <div className="卡">
      <h2>挂缆单</h2>
      <p>口挂入桥；占忙后再强拆应落拆缆账。</p>
      <div className="钮行">
        <button className="主" onClick={async () => { try { await 发("/挂缆入桥", {}); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>挂缆入桥</button>
        <button className="次主" disabled={!最新} onClick={async () => { try { await 发("/占忙点", { 缆号: 最新.缆号 }); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>占忙点</button>
        <button disabled={!最新} onClick={async () => { try { await 发("/强拆挂缆", { 缆号: 最新.缆号 }); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>强拆</button>
        <button onClick={刷新}>刷新</button>
      </div>
      {错 && <p className="错">{错}</p>}
      <Table rows={rows} />
    </div>
  );
}
