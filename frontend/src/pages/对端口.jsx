import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";

export default function 对端口() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  const 刷新 = async () => {
    set错("");
    try { setRows(await 取("/对端口")); } catch (e) { set错(String(e.message || e)); }
  };
  useEffect(() => { 刷新(); }, []);
  return (
    <div className="卡">
      <h2>对端口</h2>
      <p>虚接口两端分挂两网域；演示成对写入甲端/乙端。</p>
      <div className="钮行">
        <button className="主" onClick={async () => { try { await 发("/演示成对"); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>演示成对</button>
        <button onClick={刷新}>刷新</button>
      </div>
      {错 && <p className="错">{错}</p>}
      <Table rows={rows} />
    </div>
  );
}
