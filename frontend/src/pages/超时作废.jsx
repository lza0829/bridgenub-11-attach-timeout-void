import React, { useEffect, useRef, useState } from "react";
import { 取, 发 } from "../api.js";

export default function 超时作废() {
  const [料头, set料头] = useState(null);
  const [键表, set键表] = useState(null);
  const [台账, set台账] = useState({ 票: [], 回执: [] });
  const [选中, set选中] = useState("");
  const [样张, set样张] = useState(null);
  const [判, set判] = useState(null);
  const [核验, set核验] = useState(null);
  const [错, set错] = useState("");
  const [自动, set自动] = useState(false);
  const 忙 = useRef(false);

  const 刷新 = async () => {
    try {
      const [h, k, t] = await Promise.all([
        取("/超时作废/料头?袋=attach_void_ok"),
        取("/超时作废/键表"),
        取("/超时作废/台账"),
      ]);
      set料头(h.料头);
      set键表(k);
      set台账(t);
    } catch (e) {
      set错(String(e.message || e));
    }
  };

  useEffect(() => { 刷新(); }, []);

  const 扫描并刷 = async () => {
    if (忙.current) return;
    忙.current = true;
    try {
      await 发("/超时作废/扫描一轮", {});
      await 刷新();
    } catch (e) {
      set错(String(e.message || e));
    } finally {
      忙.current = false;
    }
  };

  useEffect(() => {
    if (!自动) return;
    const id = setInterval(扫描并刷, 100); // 仅触发服务端真实时钟扫描；倒计时像素不作数
    return () => clearInterval(id);
  }, [自动]);

  const 点缆 = async (缆号) => {
    set选中(缆号);
    set样张(null);
    try {
      const r = await 取(`/超时作废/回执?缆号=${encodeURIComponent(缆号)}`);
      set样张(r);
    } catch (e) {
      set错(String(e.message || e));
    }
  };

  const 起票 = async () => {
    set错(""); set判(null);
    try {
      const t = await 发("/超时作废/起票", { 袋: "attach_void_ok" });
      set选中(t.缆号);
      await 刷新();
    } catch (e) { set错(String(e.message || e)); }
  };

  const 续挂 = async () => {
    if (!选中) { set错("先点选一条缆号再按续挂键"); return; }
    set错("");
    try {
      const r = await 发("/超时作废/续挂", { 缆号: 选中 });
      set判(r);
      await 刷新();
    } catch (e) { set错(String(e.message || e)); }
  };

  const 新挂 = async () => {
    set错(""); set判(null);
    try {
      const r = await 发("/超时作废/新挂", {});
      set判(r);
      set选中(r.缆号);
      await 刷新();
    } catch (e) { set错(String(e.message || e)); }
  };

  const 拉起 = async () => {
    set错("");
    try {
      set核验(await 发("/超时作废/拉起核验", {}));
      await 刷新();
    } catch (e) { set错(String(e.message || e)); }
  };

  const 灯类 = 判?.灯 === "红" ? "灯-红" : 判?.灯 === "绿" ? "灯-绿" : "灯-黄";
  const 色 = 料头?.分色 || {};

  return (
    <div className="卡">
      <h2>挂缆超时作废</h2>
      <p>
        空桩挂缆 {料头 ? <b style={{ color: 色["占用列"] || "#b7791f" }}>{料头["短超时"]}</b> : "80ms"}
        短窗；扫到零拍原子作废，「废回」号三齐（缆号/作废时/回执号）并清占用。
        归零后旧缆<b className="红文">续挂必红</b>，<b className="绿文">新挂口仍可绿</b>。
        扫描时钟以服务端毫秒为准，不看页面倒计时像素。
      </p>

      <div className="钮行 键行">
        <button
          className="键 键-新挂"
          data-键="新挂"
          onClick={新挂}
          title="新挂键：空口另起新缆，判绿（与续挂分色分键）"
        >
          新挂键（绿）
        </button>
        <button
          className="键 键-续挂"
          data-键="续挂"
          onClick={续挂}
          disabled={!选中}
          title="续挂键：对选中旧缆回挂；作废后必红，残回按 作废回执空 红拒"
        >
          续挂键（红）
        </button>
        <button onClick={起票}>起超时票(80ms)</button>
        <button className="次主" onClick={扫描并刷}>扫描一轮</button>
        <button onClick={() => set自动((v) => !v)} className={自动 ? "主" : ""}>
          {自动 ? "停自动扫描" : "开自动扫描"}
        </button>
        <button onClick={拉起}>拉起核验</button>
        <button onClick={刷新}>刷新</button>
      </div>

      {错 && <p className="错">{错}</p>}

      {判 && (
        <div className={`灯牌 ${灯类}`} data-灯={判.灯}>
          <div className="灯字">{判.灯} · {判.判定}</div>
          <div className="灯文">{判.文案}</div>
          <div className="灯细">
            {判.缆号 && <span>缆号：{判.缆号}</span>}
            {判.回执号 && <span>废回号：{判.回执号}</span>}
            {判.错码 && <span>错码：{判.错码}</span>}
            {判.来源线 && <span>出回线：{判.来源线}</span>}
          </div>
        </div>
      )}

      {核验 && (
        <div className="核验框">
          <b>拉起核验：{核验.核验位}</b>
          <ul>
            {核验.报告.map((r) => (
              <li key={r.缆号}>
                {r.缆号}｜票态 {r.票态}｜占用列
                <span className={r.占用态 === "清" ? "占列-清" : "占列-占"}>{r.占用态}</span>
                ｜回执
                <span className={r.回执有效 ? "废列-有" : "废列-空"}>
                  {r.回执有无 ? (r.回执号 || "有号") : "空"}（有效={String(r.回执有效)}）
                </span>
                {r.问题.length > 0 && <>｜{r.问题.join("；")}</>}
              </li>
            ))}
          </ul>
        </div>
      )}

      <h3 className="表题">超时挂票台账（作废列 / 占用列分色，点缆号回翻样张）</h3>
      <div className="表壳">
        <table className="作废表">
          <thead>
            <tr>
              <th data-col="缆号">缆号（点验）</th>
              <th>口名</th>
              <th>票态</th>
              <th data-col="占用列">占用列</th>
              <th data-col="作废列">作废列（废回）</th>
              <th>作废时</th>
              <th>出回线</th>
              <th>超时</th>
            </tr>
          </thead>
          <tbody>
            {台账.票.length === 0 && (
              <tr><td colSpan={8} className="空">暂无超时挂票：先「起超时票」或「新挂键」</td></tr>
            )}
            {台账.票.map((r) => {
              const 有效废回 = /^废回-[0-9a-f]{10}$/.test(r.回执号 || "");
              const 选中行 = r.缆号 === 选中;
              return (
                <tr key={r.票号} className={选中行 ? "选中行" : ""} onClick={() => 点缆(r.缆号)}>
                  <td className="缆点"><a>{r.缆号}</a></td>
                  <td>{r.口名}</td>
                  <td>{r.态}</td>
                  <td data-col="占用列">
                    <span className={r.占用态 === "清" ? "占列-清" : "占列-占"}>
                      {r.占用态 === "清" ? "清（占用已放）" : "占"}
                    </span>
                  </td>
                  <td data-col="作废列">
                    {有效废回 ? (
                      <span className="废列-有" title="三齐废回，按缆号可回翻">{r.回执号}</span>
                    ) : r.态 === "已废" ? (
                      <span className="废列-空" title="残回/空回/帧号：禁假有效，续挂红拒">
                        {r.回执号 || "作废回执空（残）"}
                      </span>
                    ) : (
                      <span className="废列-待">— 未作废 —</span>
                    )}
                  </td>
                  <td>{r.作废时 || "—"}</td>
                  <td>{r.来源线 || "—"}</td>
                  <td>{r.超时毫秒}ms</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {样张 && (
        <div className="样张框">
          <b>样张回翻：{样张.缆号}</b>
          {样张.有效 ? (
            <div className="样张行">
              <span className="废列-有">{样张.回执行?.回执号}</span>
              <span>作废时：{样张.票行?.作废时 || 样张.回执行?.作废时}</span>
              <span>核验：{样张.核验}</span>
              {样张.样张?.来源 && <span>来源：{样张.样张.来源}</span>}
            </div>
          ) : (
            <div className="样张行">
              <span className="废列-空">回执无效：{样张.核验}</span>
            </div>
          )}
        </div>
      )}

      <div className="图例">
        <span className="图例项"><i className="点 点续"></i>续挂键＝红（旧缆作废后必红）</span>
        <span className="图例项"><i className="点 点新"></i>新挂键＝绿（新缆可绿）</span>
        <span className="图例项"><i className="点 点占"></i>占用列：占=琥珀 / 清=绿</span>
        <span className="图例项"><i className="点 点废"></i>作废列：废回号=洋红 / 残空=红</span>
      </div>
    </div>
  );
}
