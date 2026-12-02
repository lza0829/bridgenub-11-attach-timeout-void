import React, { useEffect, useState } from "react";
import { 取 } from "../api.js";
import Table from "../Table.jsx";

export default function 拆缆账() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  useEffect(() => {
    取("/拆缆账").then(setRows).catch((e) => set错(String(e.message || e)));
  }, []);
  return (
    <div className="卡">
      <h2>拆缆账</h2>
      <p>忙点强拆失败闭在此落行，缆仍保持挂/忙。</p>
      {错 && <p className="错">{错}</p>}
      <Table rows={rows} />
    </div>
  );
}
