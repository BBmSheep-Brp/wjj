# -*- coding: utf-8 -*-
"""
考研智能择校推荐系统 —— 后端服务

仅使用 Python 标准库，运行阶段不依赖第三方包。
流程：报考专业 -> 性格取向测评 -> 地区偏好 -> 基础与获奖背景
     -> 院校层次与学位倾向 -> 预估分数 -> 按专业过滤并多维匹配打分与分层推荐。

匹配维度：分数差距、背景实力、地区偏好、研究/工程方向、院校层次，
按配置权重加权得到综合匹配度，并归入冲刺 / 稳妥 / 保底三档。

接口：
  GET  /               前端页面
  GET  /static/...     静态资源
  GET  /api/meta       问卷、地区、层次与学位选项、院校概览
  POST /api/recommend  提交五步作答，返回画像、背景评估与分层推荐

运行：python app.py，浏览器访问 http://127.0.0.1:5003
"""

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
DATA_DIR = os.path.join(BASE_DIR, "data")
CONFIG_PATH = os.path.join(BASE_DIR, "model", "config.json")
PORT = 5003


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


SCHOOLS = load_json(os.path.join(DATA_DIR, "schools.json"))
QUESTIONS = load_json(os.path.join(DATA_DIR, "questions.json"))
CONFIG = load_json(CONFIG_PATH)

SCHOOL_BY_ID = {s["id"]: s for s in SCHOOLS}
PERSONA_BY_ID = {p["id"]: p for p in QUESTIONS["persona"]}
BG_BY_ID = {b["id"]: b for b in QUESTIONS["background"]}


# ----------------------------- 作答解析 ----------------------------- #

def build_persona(persona_answers):
    """聚合性格取向维度，persona_answers: {题id: 选项索引}。"""
    agg = {"research": 0.0, "engineering": 0.0, "independent": 0.0, "team": 0.0}
    risk, degree = 1.0, 0.5
    for pid, opt_idx in persona_answers.items():
        q = PERSONA_BY_ID.get(pid)
        if not q or not isinstance(opt_idx, int) or opt_idx >= len(q["options"]):
            continue
        score = q["options"][opt_idx].get("score", {})
        for key in ("research", "engineering", "independent", "team"):
            agg[key] += score.get(key, 0.0)
        if pid == "p2":
            risk = score.get("risk", 1.0)
        if pid == "p4":
            degree = score.get("degree", 0.5)
    agg["risk"] = risk
    agg["degree"] = degree
    agg["risk_label"] = {0: "保守求稳", 1: "稳妥匹配", 2: "敢于冲刺"}.get(round(risk), "稳妥匹配")
    if degree < 0.25:
        agg["degree_label"] = "学术 / 学硕倾向"
    elif degree > 0.75:
        agg["degree_label"] = "专硕 / 就业倾向"
    else:
        agg["degree_label"] = "学硕专硕未定"
    return agg


def build_background(bg_answers):
    """解析背景表单，返回归一化背景分与亮点清单。"""
    raw = 0
    highlights = []
    for bid, value in bg_answers.items():
        field = BG_BY_ID.get(bid)
        if not field:
            continue
        for opt in field["options"]:
            if opt["value"] == value:
                raw += opt["weight"]
                if opt["weight"] >= 2:
                    highlights.append(f"{field['label']}：{opt['text']}")
                break
    score = round(raw / CONFIG["background_max"] * 100, 1)
    return {"raw": raw, "score": score, "highlights": highlights}


# ----------------------------- 院校匹配 ----------------------------- #

def score_fit(school, ctx):
    """返回各维度得分（0-100）与综合匹配度。"""
    score = ctx.get("score")
    regions = set(ctx.get("regions", []))
    tier_pref = ctx.get("tier_pref", "main211")
    persona = ctx.get("persona", {})
    bg_score = ctx.get("background_score", 50)

    # 1. 分数匹配
    if score is None:
        score_match = 50.0
        gap = None
        gap_dir = "unknown"
    else:
        gap = 0
        if score > school["score_high"]:
            score_match = min(100.0, 90 + (score - school["score_high"]) / 5)
            gap = score - school["score_high"]
            gap_dir = "above"
        elif score >= school["score_low"]:
            ratio = (score - school["score_low"]) / (school["score_high"] - school["score_low"])
            score_match = 70 + 30 * ratio
            gap_dir = "in"
        else:
            gap = school["score_low"] - score
            score_match = max(0.0, 60 - gap * 4)
            gap_dir = "below"

    # 2. 背景匹配直接采用背景分
    bg_match = float(bg_score)

    # 3. 地区匹配
    if "any" in regions or not regions:
        region_match = 100.0
    elif school["region"] in regions:
        region_match = 100.0
    else:
        region_match = 40.0

    # 4. 方向匹配（科研 / 工程 / 均衡）
    r = persona.get("research", 0.0)
    e = persona.get("engineering", 0.0)
    total = r + e
    r_ratio = r / total if total > 0 else 0.5
    if school["focus"] == "research":
        focus_match = 100 * r_ratio + 40 * (1 - r_ratio)
    elif school["focus"] == "engineering":
        focus_match = 100 * (1 - r_ratio) + 40 * r_ratio
    else:
        focus_match = 70.0

    # 5. 层次匹配
    tier = school["tier"]
    if tier_pref == "elite":
        tier_match = {"985": 100, "211": 70, "双非": 40}[tier]
    elif tier_pref == "open":
        tier_match = {"985": 70, "211": 80, "双非": 90}[tier]
    else:
        tier_match = {"985": 80, "211": 100, "双非": 60}[tier]

    w = CONFIG
    overall = (
        w["score_weight"] * score_match
        + w["background_weight"] * bg_match
        + w["region_weight"] * region_match
        + w["focus_weight"] * focus_match
        + w["tier_weight"] * tier_match
    )
    return {
        "overall": round(overall, 1),
        "score_match": round(score_match, 1),
        "bg_match": round(bg_match, 1),
        "region_match": round(region_match, 1),
        "focus_match": round(focus_match, 1),
        "tier_match": round(tier_match, 1),
        "gap": gap,
        "gap_dir": gap_dir,
    }


def confidence(overall, gap):
    if overall >= 75 and (gap is None or gap >= 0):
        return "较有把握"
    if overall >= 60:
        return "存在一定风险"
    return "差距较大，需谨慎"


def build_reasons(school, ctx, fit):
    reasons = []
    if "any" in ctx.get("regions", []) or not ctx.get("regions"):
        reasons.append("地区不限，可优先考虑院校层次与方向")
    elif school["region"] in set(ctx["regions"]):
        reasons.append(f"位于意向地区（{school['city']}）")
    else:
        reasons.append("不在首选地区，需权衡地域意愿")

    focus_cn = {"research": "科研导向", "engineering": "工程实践导向", "balanced": "均衡发展"}[school["focus"]]
    reasons.append(f"院校风格：{focus_cn}")

    if ctx.get("score") is None:
        reasons.append("未填写预估分数，分数匹配仅作中性参考")
    elif fit["gap_dir"] == "above":
        reasons.append(f"预估分数高于参考上限 {fit['gap']} 分")
    elif fit["gap_dir"] == "in":
        reasons.append("预估分数落在参考区间内")
    else:
        reasons.append(f"参考下限仍有 {fit['gap']} 分差距")

    if fit["bg_match"] >= 70:
        reasons.append("背景条件对该档位院校有一定支撑")
    elif fit["bg_match"] < 40:
        reasons.append("背景偏弱，建议补强科研或竞赛经历")
    return reasons


def major_name(major_id):
    for m in QUESTIONS["majors"]:
        if m["id"] == major_id:
            return m["name"]
    return "未指定专业"


def recommend(payload):
    persona = build_persona(payload.get("persona", {}))
    background = build_background(payload.get("background", {}))
    regions = payload.get("regions", [])
    tier_pref = payload.get("tier_pref", "main211")
    degree_pref = payload.get("degree_pref", "both")
    major = payload.get("major") or None
    score = payload.get("score")
    try:
        score = int(score) if score not in (None, "") else None
    except (TypeError, ValueError):
        score = None

    ctx = {
        "regions": regions,
        "tier_pref": tier_pref,
        "persona": persona,
        "background_score": background["score"],
        "score": score,
        "degree_pref": degree_pref,
        "major": major,
    }

    groups = {"冲刺": [], "稳妥": [], "保底": []}
    for school in SCHOOLS:
        if major and major not in school.get("majors", []):
            continue
        fit = score_fit(school, ctx)
        item = {
            "id": school["id"],
            "name": school["name"],
            "tier": school["tier"],
            "city": school["city"],
            "program": school["program"],
            "focus": school["focus"],
            "score_low": school["score_low"],
            "score_high": school["score_high"],
            "keywords": school["keywords"],
            "note": school["note"],
            "fit": fit,
            "confidence": confidence(fit["overall"], fit["gap"]),
            "reasons": build_reasons(school, ctx, fit),
        }
        groups[CONFIG["level_label"][str(school["level"])]].append(item)

    for group in groups.values():
        group.sort(key=lambda x: x["fit"]["overall"], reverse=True)

    best = next((g[0] for g in groups.values() if g), None)
    summary = (
        f"报考方向：{major_name(major)}。结合你的性格取向、背景条件与预估分数，"
        f"{'首推 ' + best['name'] if best else '该方向暂无可推荐院校'}；"
        f"背景评分 {background['score']} 分，风险偏好为{persona['risk_label']}，"
        f"学位倾向：{persona['degree_label']}。"
    )

    return {
        "persona": persona,
        "background": background,
        "preferences": {
            "regions": regions,
            "tier_pref": tier_pref,
            "degree_pref": degree_pref,
            "score": score,
            "major": major,
            "major_name": major_name(major),
        },
        "groups": groups,
        "summary": summary,
    }


# ----------------------------- HTTP 服务 ----------------------------- #

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
}


def safe_static_path(path):
    rel = path.lstrip("/")
    if rel.startswith("static/"):
        rel = rel[len("static/"):]
    full = os.path.normpath(os.path.join(STATIC_DIR, rel))
    if not full.startswith(STATIC_DIR):
        return None
    return full


class Handler(BaseHTTPRequestHandler):

    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            full = os.path.join(STATIC_DIR, "index.html")
        elif path == "/api/meta":
            self._send_json({
                "majors": QUESTIONS["majors"],
                "persona": QUESTIONS["persona"],
                "background": QUESTIONS["background"],
                "regions": QUESTIONS["regions"],
                "tier_pref": QUESTIONS["tier_pref"],
                "degree_pref": QUESTIONS["degree_pref"],
                "schools": [{
                    "id": s["id"], "name": s["name"], "tier": s["tier"],
                    "city": s["city"], "program": s["program"],
                    "focus": s["focus"], "level": s["level"],
                    "score_low": s["score_low"], "score_high": s["score_high"],
                } for s in SCHOOLS],
            })
            return
        else:
            full = safe_static_path(path)

        if not full or not os.path.isfile(full):
            self._send_json({"error": "页面不存在"}, 404)
            return
        ext = os.path.splitext(full)[1]
        with open(full, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        route = urlparse(self.path).path
        try:
            data = self._read_body()
        except (ValueError, json.JSONDecodeError):
            self._send_json({"error": "请求体不是合法 JSON"}, 400)
            return
        try:
            if route == "/api/recommend":
                self._send_json(recommend(data))
            else:
                self._send_json({"error": "接口不存在"}, 404)
        except Exception as e:
            self._send_json({"error": f"计算失败：{e}"}, 500)

    def log_message(self, fmt, *args):
        print("[server] " + fmt % args)


def main():
    server = HTTPServer(("127.0.0.1", PORT), Handler)
    print(f"服务已启动：http://127.0.0.1:{PORT}")
    print("按 Ctrl+C 停止服务。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
