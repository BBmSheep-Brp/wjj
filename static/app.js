// 升学与就业路径智能评估助手 —— 前端交互
const OPTION_KEYS = ["A", "B", "C", "D"];

const state = {
  meta: null,
  questions: [],
  answers: {},
  index: 0,
  prefs: { score: null, region: "不限", risk: "稳妥" },
  report: null,
};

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

function show(view) {
  ["view-home", "view-quiz", "view-result"].forEach((v) => $(v).classList.add("hidden"));
  $(view).classList.remove("hidden");
}

function trackLabel(key) {
  const t = state.meta && state.meta.tracks.find((x) => x.key === key);
  return t ? t.label : key;
}

// ----------------------------- 首页：路线与院校概览 ----------------------------- //

async function loadMeta() {
  const data = await getJSON("/api/meta");
  state.meta = data;
  state.questions = data.questions;

  const trackBox = $("track-cards");
  trackBox.innerHTML = "";
  data.tracks.forEach((t) => {
    const item = document.createElement("div");
    item.className = "track-item";
    item.innerHTML = `<div class="t-label"></div><div class="t-desc"></div>`;
    item.querySelector(".t-label").textContent = t.label;
    item.querySelector(".t-desc").textContent = t.desc;
    trackBox.appendChild(item);
  });

  const tagBox = $("school-tags");
  tagBox.innerHTML = "";
  data.schools.forEach((s) => {
    const span = document.createElement("span");
    span.textContent = `${s.name}（${s.level_label}）`;
    tagBox.appendChild(span);
  });
}

function readPrefs() {
  const scoreRaw = $("pref-score").value.trim();
  const region = document.querySelector('input[name="region"]:checked');
  const risk = document.querySelector('input[name="risk"]:checked');
  state.prefs = {
    score: scoreRaw === "" ? null : Number(scoreRaw),
    region: region ? region.value : "不限",
    risk: risk ? risk.value : "稳妥",
  };
}

// ----------------------------- 问卷流程 ----------------------------- //

function startQuiz() {
  readPrefs();
  state.answers = {};
  state.index = 0;
  state.report = null;
  renderQuestion();
  show("view-quiz");
}

function renderQuestion() {
  const q = state.questions[state.index];
  $("quiz-progress").textContent = `第 ${state.index + 1} / ${state.questions.length} 题`;
  $("quiz-dim").textContent = q.dim;
  $("quiz-question").textContent = q.text;

  const list = $("options-list");
  list.innerHTML = "";
  q.options.forEach((optData, i) => {
    const opt = document.createElement("div");
    opt.className = "option" + (state.answers[q.id] === i ? " selected" : "");
    opt.innerHTML = `<div class="opt-key"></div><div class="opt-text"></div>`;
    opt.querySelector(".opt-key").textContent = OPTION_KEYS[i];
    opt.querySelector(".opt-text").textContent = optData.text;
    opt.addEventListener("click", () => {
      state.answers[q.id] = i;
      renderQuestion();
    });
    list.appendChild(opt);
  });

  $("btn-prev").disabled = state.index === 0;
  const isLast = state.index === state.questions.length - 1;
  $("btn-next").classList.toggle("hidden", isLast);
  $("btn-submit").classList.toggle("hidden", !isLast);
}

function nextQuestion() {
  if (state.index < state.questions.length - 1) {
    state.index += 1;
    renderQuestion();
  }
}

function prevQuestion() {
  if (state.index > 0) {
    state.index -= 1;
    renderQuestion();
  }
}

async function submitQuiz() {
  const answers = state.questions.map((q) => ({
    qid: q.id,
    option: state.answers[q.id] ?? -1,
  }));
  const report = await postJSON("/api/evaluate", {
    answers,
    score: state.prefs.score,
    region_pref: state.prefs.region,
    risk: state.prefs.risk,
  });
  state.report = report;
  renderReport(report);
  show("view-result");
}

// ----------------------------- 结果报告 ----------------------------- //

function renderReport(report) {
  $("result-top").textContent = trackLabel(report.top_track);
  $("result-summary").textContent = report.summary;

  // 路线匹配度条形图
  const scoreBox = $("result-scores");
  scoreBox.innerHTML = "";
  report.ranking.forEach((key) => {
    const s = report.scores[key];
    const row = document.createElement("div");
    row.className = "mastery-row";
    row.innerHTML = `
      <div class="mastery-label"></div>
      <div class="mastery-bar"><i style="width:${s.score}%"></i></div>
      <div class="mastery-score"></div>`;
    row.querySelector(".mastery-label").textContent = `${trackLabel(key)} · ${s.status}`;
    row.querySelector(".mastery-score").textContent = `${s.score}`;
    scoreBox.appendChild(row);
  });

  // 支撑要点
  const reasonBox = $("result-reason");
  reasonBox.innerHTML = "";
  report.ranking.forEach((key) => {
    const item = document.createElement("div");
    item.className = "reason-item";
    const points = report.support[key] || [];
    item.innerHTML = `
      <div class="reason-top">
        <div class="reason-name"></div>
        <div class="reason-state"></div>
      </div>
      <div class="reason-points"></div>`;
    item.querySelector(".reason-name").textContent = trackLabel(key);
    item.querySelector(".reason-state").textContent = `匹配度 ${report.scores[key].score}`;
    const ul = item.querySelector(".reason-points");
    if (points.length) {
      points.forEach((p) => {
        const li = document.createElement("li");
        li.textContent = p;
        ul.appendChild(li);
      });
    } else {
      const empty = document.createElement("div");
      empty.className = "reason-empty";
      empty.textContent = "本问卷中暂无明显加分项。";
      ul.appendChild(empty);
    }
    reasonBox.appendChild(item);
  });

  // 院校分层
  const schoolBox = $("result-schools");
  schoolBox.innerHTML = "";
  ["冲刺", "稳妥", "保底"].forEach((group) => {
    const schools = report.schools[group] || [];
    const wrap = document.createElement("div");
    wrap.className = "school-group";
    const h4 = document.createElement("h4");
    h4.textContent = `${group}档（${schools.length} 所）`;
    wrap.appendChild(h4);

    const grid = document.createElement("div");
    grid.className = "school-items";
    if (!schools.length) {
      const empty = document.createElement("div");
      empty.className = "reason-empty";
      empty.textContent = "当前偏好下暂未列出该档院校。";
      grid.appendChild(empty);
    }
    schools.forEach((s) => {
      const card = document.createElement("div");
      card.className = "school-item";
      card.innerHTML = `
        <div class="school-top">
          <div class="school-name"></div>
          <div class="school-meta"></div>
        </div>
        <div class="school-meta"></div>
        <div class="school-note"></div>
        <div class="school-tags"></div>`;
      card.querySelector(".school-name").textContent = s.name;
      card.querySelector(".school-meta").textContent =
        `${s.tier} · ${s.region} · ${s.program}`;
      card.querySelectorAll(".school-meta")[1].textContent = `层次：${s.level_label}`;
      card.querySelector(".school-note").textContent = s.note;
      const tags = card.querySelector(".school-tags");
      (s.keywords || []).forEach((t) => {
        const span = document.createElement("span");
        span.textContent = t;
        tags.appendChild(span);
      });
      grid.appendChild(card);
    });
    wrap.appendChild(grid);
    schoolBox.appendChild(wrap);
  });
}

// ----------------------------- 事件绑定 ----------------------------- //

$("btn-start").addEventListener("click", startQuiz);
$("btn-next").addEventListener("click", nextQuestion);
$("btn-prev").addEventListener("click", prevQuestion);
$("btn-submit").addEventListener("click", submitQuiz);
$("btn-retry").addEventListener("click", startQuiz);
$("btn-back-home").addEventListener("click", () => show("view-home"));

// 演示入口：?demo=quiz 进入问卷；?demo=result 自动作答并生成报告
function autoAnswerAndSubmit() {
  state.questions.forEach((q, i) => {
    state.answers[q.id] = i % 3 === 0 ? 0 : (i % 3 === 1 ? 1 : 2);
  });
  submitQuiz();
}

const demoParam = new URLSearchParams(location.search).get("demo");
if (demoParam === "quiz") {
  loadMeta().then(startQuiz).catch((e) => console.error(e));
} else if (demoParam === "result") {
  loadMeta()
    .then(startQuiz)
    .then(autoAnswerAndSubmit)
    .catch((e) => console.error(e));
} else {
  loadMeta().catch((e) => console.error(e));
}
