import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";

export default function 桥盘台() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  const 刷新 = async () => {
    set错("");
    try { setRows(await 取("/桥盘台")); } catch (e) { set错(String(e.message || e)); }
  };
  useEffect(() => { 刷新(); }, []);
  return (
    <div className="卡">
      <h2>桥盘台</h2>
      <p>在指定网域建桥；封印后不可再挂缆。</p>
      <div className="钮行">
        <button className="主" onClick={async () => { try { await 发("/演示建桥", { 域号: "域甲" }); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>演示建桥</button>
        <button onClick={刷新}>刷新</button>
      </div>
      {错 && <p className="错">{错}</p>}
      <Table rows={rows} />
    </div>
  );
}
