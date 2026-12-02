import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";

export default function 联通屏() {
  const [概, set概] = useState(null);
  const [空桩, set空桩] = useState([]);
  const [错, set错] = useState("");
  const 刷新 = async () => {
    set错("");
    try {
      set概(await 取("/总览"));
      set空桩(await 取("/空桩"));
    } catch (e) {
      set错(String(e.message || e));
    }
  };
  useEffect(() => { 刷新(); }, []);
  const 跑 = async (fn) => {
    set错("");
    try {
      await fn();
      await 刷新();
    } catch (e) {
      set错(String(e.message || e));
    }
  };
  return (
    <div className="卡">
      <h2>联通屏</h2>
      <p>清台后成对、建桥、挂缆，再占忙强拆看拆缆账；空桩供邻题扩展。</p>
      <div className="钮行">
        <button className="主" onClick={() => 跑(() => 发("/演示清台"))}>演示清台</button>
        <button className="次主" onClick={() => 跑(() => 发("/演示成对"))}>演示成对</button>
        <button onClick={() => 刷新()}>刷新</button>
      </div>
      {错 && <p className="错">{错}</p>}
      {概 && (
        <div className="格">
          {Object.entries(概).map(([k, v]) => (
            <div className="项" key={k}><span>{k}</span><b>{v}</b></div>
          ))}
        </div>
      )}
      <h2 style={{ marginTop: 18 }}>空桩 ({空桩.length})</h2>
      <div className="表壳">
        <table>
          <thead><tr><th>名</th><th>说明</th><th>态</th></tr></thead>
          <tbody>
            {空桩.map((r) => (
              <tr key={r.名}><td>{r.名}</td><td>{r.说明}</td><td>{r.态}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
