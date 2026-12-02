import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";

export default function 通断试() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  const 刷新 = async () => {
    set错("");
    try { setRows(await 取("/通断试")); } catch (e) { set错(String(e.message || e)); }
  };
  useEffect(() => { 刷新(); }, []);
  return (
    <div className="卡">
      <h2>通断试</h2>
      <p>按最新活对端两端试通；源口已挂则记通。</p>
      <div className="钮行">
        <button className="主" onClick={async () => { try { await 发("/通断一试", {}); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>通断一试</button>
        <button onClick={刷新}>刷新</button>
      </div>
      {错 && <p className="错">{错}</p>}
      <Table rows={rows} />
    </div>
  );
}
