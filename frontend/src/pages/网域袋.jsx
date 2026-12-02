import React, { useEffect, useState } from "react";
import { 取 } from "../api.js";
import Table from "../Table.jsx";

export default function 网域袋() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  useEffect(() => {
    取("/网域袋").then(setRows).catch((e) => set错(String(e.message || e)));
  }, []);
  return (
    <div className="卡">
      <h2>网域袋</h2>
      <p>网络命名空间入册；冻域不可建桥成对。</p>
      {错 && <p className="错">{错}</p>}
      <Table rows={rows} />
    </div>
  );
}
