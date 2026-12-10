// 考研智能择校推荐系统 —— 前端交互
const state = {
  meta: null,
  step: 1,
  major: null,
  persona: {},
  background: {},
  regions: [],
  tier_pref: "main211",
  degree_pref: "both",
  score: null,
  result: null,
};

const TOTAL_STEPS = 6;
const $ = (id) => document.getElementById(id);

async function getJSON(url) {
  const resp = await fetch(url);
  if (!resp.ok) throw new Error("请求失败");
  return resp.json();
}

async function postJSON(url, payload) {
  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!resp.ok) throw new Error("请求失败");
  return resp.json();
}

// ----------------------------- 初始化渲染 ----------------------------- //

async function loadMeta() {
  const data = await getJSON("/api/meta");
  state.meta = data;
  renderMajors();
  renderPersona();
  renderRegions();
  renderBackground();
  renderOptions();
  renderStepper();
}

function renderMajors() {
  const box = $("major-list");
  box.innerHTML = "";
  state.meta.majors.forEach((m) => {
    const el = document.createElement("div");
    el.className = "option" + (state.major === m.id ? " selected" : "");
    el.innerHTML = `<div class="opt-text"></div><div class="opt-sub"></div>`;
    el.querySelector(".opt-text").textContent = m.name;
    el.querySelector(".opt-sub").textContent = m.desc;
    el.addEventListener("click", () => {
      state.major = m.id;
      renderMajors();
    });
    box.appendChild(el);
  });
}

function renderPersona() {
  const box = $("persona-list");
  box.innerHTML = "";
  state.meta.persona.forEach((q, qi) => {
    const block = document.createElement("div");
    block.className = "option-group";
    const title = document.createElement("div");
    title.className = "option-title";
    title.textContent = `${qi + 1}. ${q.text}`;
    block.appendChild(title);

    const list = document.createElement("div");
    list.className = "options";
    q.options.forEach((opt, idx) => {
      const el = document.createElement("div");
      el.className = "option" + (state.persona[q.id] === idx ? " selected" : "");
      el.innerHTML = `<div class="opt-key"></div><div class="opt-text"></div>`;
      el.querySelector(".opt-key").textContent = "ABC"[idx];
      el.querySelector(".opt-text").textContent = opt.text;
      el.addEventListener("click", () => {
        state.persona[q.id] = idx;
        renderPersona();
      });
      list.appendChild(el);
    });
    block.appendChild(list);
    box.appendChild(block);
  });
}

function renderRegions() {
  const box = $("region-chips");
  box.innerHTML = "";
  state.meta.regions.forEach((r) => {
    const btn = document.createElement("button");
    btn.textContent = r.name;
    btn.classList.toggle("active", state.regions.includes(r.id));
    btn.addEventListener("click", () => {
      if (r.id === "any") {
        state.regions = ["any"];
      } else {
        state.regions = state.regions.filter((x) => x !== "any");
        state.regions = state.regions.includes(r.id)
          ? state.regions.filter((x) => x !== r.id)
          : [...state.regions, r.id];
      }
      renderRegions();
    });
    box.appendChild(btn);
  });
}

function renderBackground() {
  const box = $("bg-list");
  box.innerHTML = "";
  state.meta.background.forEach((field) => {
    if (!(field.id in state.background)) {
      state.background[field.id] = field.options[0].value;
    }
    const item = document.createElement("div");
    item.className = "bg-item";
    item.innerHTML = `<label></label><select></select>`;
    item.querySelector("label").textContent = field.label;
    const sel = item.querySelector("select");
    field.options.forEach((opt) => {
      const o = document.createElement("option");
      o.value = opt.value;
      o.textContent = opt.text;
      sel.appendChild(o);
    });
    sel.value = state.background[field.id];
    sel.addEventListener("change", () => { state.background[field.id] = sel.value; });
    box.appendChild(item);
  });
}

function renderOptions() {
  const tierBox = $("tier-group");
  tierBox.innerHTML = "";
  state.meta.tier_pref.forEach((t) => {
    const el = document.createElement("div");
    el.className = "option" + (state.tier_pref === t.id ? " selected" : "");
    el.innerHTML = `<div class="opt-text"></div>`;
    el.querySelector(".opt-text").textContent = t.text;
    el.addEventListener("click", () => { state.tier_pref = t.id; renderOptions(); });
    tierBox.appendChild(el);
  });

  const degBox = $("degree-group");
  degBox.innerHTML = "";
  state.meta.degree_pref.forEach((d) => {
    const el = document.createElement("div");
    el.className = "option" + (state.degree_pref === d.id ? " selected" : "");
    el.innerHTML = `<div class="opt-text"></div>`;
    el.querySelector(".opt-text").textContent = d.text;
    el.addEventListener("click", () => { state.degree_pref = d.id; renderOptions(); });
    degBox.appendChild(el);
  });
}

// ----------------------------- 步骤导航 ----------------------------- //

function renderStepper() {
  const box = $("stepper");
  box.innerHTML = "";
  const names = ["报考专业", "性格取向", "地区偏好", "基础背景", "层次学位", "预估分数"];
  names.forEach((name, i) => {
    const node = document.createElement("div");
    node.className = "step-node" +
      (i + 1 === state.step ? " active" : "") +
      (i + 1 < state.step ? " done" : "");
    node.textContent = `${i + 1}. ${name}`;
    box.appendChild(node);
  });

  for (let i = 1; i <= TOTAL_STEPS; i++) {
    $(`step-${i}`).classList.toggle("hidden", i !== state.step);
  }
  $("btn-prev").classList.toggle("hidden", state.step === 1);
  $("btn-next").classList.toggle("hidden", state.step === TOTAL_STEPS);
  $("btn-submit").classList.toggle("hidden", state.step !== TOTAL_STEPS);

  if (state.step === TOTAL_STEPS) renderReview();
}

function stepValid() {
  if (state.step === 1) return state.major !== null;
  if (state.step === 2) return Object.keys(state.persona).length === state.meta.persona.length;
  if (state.step === 3) return state.regions.length > 0;
  return true;
}

function nextStep() {
  if (!stepValid()) {
    alert("请先完成本步作答再继续。");
    return;
  }
  if (state.step < TOTAL_STEPS) {
    state.step += 1;
    renderStepper();
  }
}

function prevStep() {
  if (state.step > 1) {
    state.step -= 1;
    renderStepper();
  }
}

function renderReview() {
  const majorName = state.meta.majors.find((m) => m.id === state.major)?.name || "未选择";
  const personaTexts = state.meta.persona.map((q) => {
    const idx = state.persona[q.id];
    return idx === undefined ? "未答" : q.options[idx].text;
  });
  const regionNames = state.meta.regions
    .filter((r) => state.regions.includes(r.id))
    .map((r) => r.name);
  const tierText = state.meta.tier_pref.find((t) => t.id === state.tier_pref)?.text || "";
  const degText = state.meta.degree_pref.find((d) => d.id === state.degree_pref)?.text || "";
  $("review-box").innerHTML = `
    <div>报考专业：${majorName}</div>
    <div>性格取向：${personaTexts.join("；")}</div>
    <div>意向地区：${regionNames.length ? regionNames.join("、") : "未选择"}</div>
    <div>层次倾向：${tierText}；学位倾向：${degText}</div>
    <div>预估总分：${state.score === null ? "未填写（按中性参考）" : state.score}</div>`;
}

// ----------------------------- 提交与结果 ----------------------------- //

async function submit() {
  if (!stepValid()) { alert("请先完成本步作答。"); return; }
  const payload = {
    major: state.major,
    persona: state.persona,
    background: state.background,
    regions: state.regions,
    tier_pref: state.tier_pref,
    degree_pref: state.degree_pref,
    score: state.score,
  };
  const result = await postJSON("/api/recommend", payload);
  state.result = result;
  renderResult(result);
  $("view-wizard").classList.add("hidden");
  $("view-result").classList.remove("hidden");
}

function renderResult(result) {
  $("result-summary").textContent = result.summary;

  const p = result.persona;
  const tags = [
    `报考方向：${result.preferences.major_name}`,
    `风险偏好：${p.risk_label}`,
    `学位倾向：${p.degree_label}`,
    `背景评分：${result.background.score}`,
  ];
  $("result-tags").innerHTML = tags.map((t) => `<span>${t}</span>`).join("");

  const overview = [
    ["背景评分", result.background.score, "满分 100"],
    ["科研倾向", Math.round(p.research * 20), "偏向研究"],
    ["工程倾向", Math.round(p.engineering * 20), "偏向实践"],
    ["预估总分", result.preferences.score ?? "未填", "对照参考区间"],
  ];
  const ovBox = $("result-overview");
  ovBox.innerHTML = "";
  overview.forEach(([label, num, sub]) => {
    const item = document.createElement("div");
    item.className = "metric-item";
    item.innerHTML = `<div class="metric-num"></div><div class="metric-label"></div><div class="metric-sub"></div>`;
    item.querySelector(".metric-num").textContent = num;
    item.querySelector(".metric-label").textContent = label;
    item.querySelector(".metric-sub").textContent = sub;
    ovBox.appendChild(item);
  });

  const groupBox = $("result-groups");
  groupBox.innerHTML = "";
  ["冲刺", "稳妥", "保底"].forEach((group) => {
    const items = result.groups[group] || [];
    const block = document.createElement("div");
    block.className = "group-block";
    const h3 = document.createElement("h3");
    h3.textContent = `${group}档（${items.length} 所）`;
    block.appendChild(h3);

    const grid = document.createElement("div");
    grid.className = "school-grid";
    if (!items.length) {
      const empty = document.createElement("div");
      empty.className = "reason-empty";
      empty.textContent = "当前条件下暂未列出该档院校。";
      grid.appendChild(empty);
    }
    items.forEach((s) => {
      const card = document.createElement("div");
      card.className = "school-item";
      const focusCn = { research: "科研导向", engineering: "工程导向", balanced: "均衡" }[s.focus];
      card.innerHTML = `
        <div class="school-top">
          <div class="school-name"></div>
          <div class="school-fit"></div>
        </div>
        <div class="school-meta"></div>
        <div class="school-range"></div>
        <div class="fit-bar"><i style="width:${s.fit.overall}%"></i></div>
        <span class="confidence"></span>
        <ul class="school-reasons"></ul>
        <div class="school-note"></div>`;
      card.querySelector(".school-name").textContent = s.name;
      card.querySelector(".school-fit").textContent = `匹配 ${s.fit.overall}`;
      card.querySelector(".school-meta").textContent =
        `${s.tier} · ${s.city} · ${s.program} · ${focusCn}`;
      card.querySelector(".school-range").textContent =
        `参考分数区间：${s.score_low}—${s.score_high}`;
      card.querySelector(".confidence").textContent = s.confidence;
      const ul = card.querySelector(".school-reasons");
      s.reasons.forEach((r) => {
        const li = document.createElement("li");
        li.textContent = r;
        ul.appendChild(li);
      });
      card.querySelector(".school-note").textContent = s.note;
      grid.appendChild(card);
    });
    block.appendChild(grid);
    groupBox.appendChild(block);
  });
}

// ----------------------------- 事件 ----------------------------- //

$("btn-next").addEventListener("click", nextStep);
$("btn-prev").addEventListener("click", prevStep);
$("btn-submit").addEventListener("click", submit);
$("btn-edit").addEventListener("click", () => {
  $("view-result").classList.add("hidden");
  $("view-wizard").classList.remove("hidden");
});
$("score-input").addEventListener("change", (e) => {
  state.score = e.target.value === "" ? null : Number(e.target.value);
});

// 演示入口：?demo=result 自动填写一份示例并生成结果
async function autoFillAndSubmit() {
  state.major = "ei";
  state.persona = { p1: 1, p2: 1, p3: 2, p4: 1 };
  state.background = { tier: "211", rank: "top30", english: "cet4", research_exp: "project", award: "school", project: "course" };
  state.regions = ["beijing", "home"];
  state.tier_pref = "main211";
  state.degree_pref = "professional";
  state.score = 320;
  $("score-input").value = "320";
  renderMajors();
  renderPersona();
  renderRegions();
  renderBackground();
  renderOptions();
  await submit();
}

(async function init() {
  await loadMeta();
  const demo = new URLSearchParams(location.search).get("demo");
  if (demo === "result") await autoFillAndSubmit();
  else if (demo === "step3") {
    state.major = "ei";
    state.background = { tier: "211", rank: "top30", english: "cet4", research_exp: "project", award: "school", project: "course" };
    state.step = 4;
    renderMajors();
    renderBackground();
    renderStepper();
  }
})();
