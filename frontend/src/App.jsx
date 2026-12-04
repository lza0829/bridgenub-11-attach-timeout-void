import React from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import 联通屏 from "./pages/联通屏.jsx";
import 对端口 from "./pages/对端口.jsx";
import 桥盘台 from "./pages/桥盘台.jsx";
import 挂缆单 from "./pages/挂缆单.jsx";
import 超时作废 from "./pages/超时作废.jsx";
import 网域袋 from "./pages/网域袋.jsx";
import 通断试 from "./pages/通断试.jsx";
import 拆缆账 from "./pages/拆缆账.jsx";
import 桥纽核 from "./pages/桥纽核.jsx";

const 链 = [
  ["/", "联通屏"],
  ["/对端口", "对端口"],
  ["/桥盘台", "桥盘台"],
  ["/挂缆单", "挂缆单"],
  ["/超时作废", "超时作废"],
  ["/网域袋", "网域袋"],
  ["/通断试", "通断试"],
  ["/拆缆账", "拆缆账"],
  ["/桥纽核", "桥纽核"],
];

export default function App() {
  return (
    <div className="壳">
      <aside className="右坞">
        <div className="坞顶">
          <div className="英标">Bridgenub</div>
          <div className="中标">桥纽</div>
          <div className="坞脚">VIRT · :7700</div>
        </div>
        <nav className="坞导">
          {链.map(([to, l]) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "亮" : "")}>
              {l}
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="左区">
        <header className="斜切">
          <h1>桥纽</h1>
          <p>虚口成对跨域；桥盘挂缆；忙点拆缆落拆缆账；通断试与桥纽核同票。</p>
        </header>
        <main className="主">
          <Routes>
            <Route path="/" element={<联通屏 />} />
            <Route path="/对端口" element={<对端口 />} />
            <Route path="/桥盘台" element={<桥盘台 />} />
            <Route path="/挂缆单" element={<挂缆单 />} />
            <Route path="/超时作废" element={<超时作废 />} />
            <Route path="/网域袋" element={<网域袋 />} />
            <Route path="/通断试" element={<通断试 />} />
            <Route path="/拆缆账" element={<拆缆账 />} />
            <Route path="/桥纽核" element={<桥纽核 />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
