# -*- coding: utf-8 -*-
"""
升学与就业路径智能评估助手 —— 后端服务

仅使用 Python 标准库：
- GET  /                 返回前端网页 static/index.html
- GET  /static/...      返回静态资源（css / js / 图片）
- GET  /api/meta         返回问卷题目、路线说明与院校概览
- POST /api/evaluate     根据问卷作答与偏好，评估考研 / 考公 / 就业匹配度，给出择校推荐

本地模型：多维加权线性评分、规则化路线匹配、地区与风险偏好加权的院校分层推荐。
运行阶段不依赖第三方包。

运行：python app.py ，浏览器访问 http://127.0.0.1:5001
"""

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
QUESTIONS_PATH = os.path.join(BASE_DIR, "data", "questions.json")
SCHOOLS_PATH = os.path.join(BASE_DIR, "data", "universities.json")
CONFIG_PATH = os.path.join(BASE_DIR, "model", "config.json")
PORT = 5001


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


QUESTIONS = load_json(QUESTIONS_PATH)
SCHOOLS = load_json(SCHOOLS_PATH)
CONFIG = load_json(CONFIG_PATH)
TRACKS = CONFIG["tracks"]
STRATEGY = CONFIG["strategy"]

Q_BY_ID = {q["id"]: q for q in QUESTIONS}
TRACK_ORDER = ["postgrad", "civil", "job"]


# ----------------------------- 路线匹配评分 ----------------------------- #

def _clamp(value):
    return round(min(STRATEGY["score_max"], max(STRATEGY["score_min"], value)), 1)


def _status(score):
    if score >= STRATEGY["fit_strong"]:
        return "较契合"
    if score >= STRATEGY["fit_moderate"]:
        return "一般"
    return "偏弱"


def evaluate(answers, score=None, region_pref="不限", risk="稳妥"):
    """根据问卷作答计算三条路线的匹配度与支撑要点。

    answers: [{qid, option}]  option 为选项索引
    score: 考研预估分（可选，仅作参考注释）
    region_pref: 北京 / 家乡 / 不限
    risk: 敢冲 / 稳妥 / 求稳
    """
    # 每条路线累加各选项的倾向分
    acc = {t: 0 for t in TRACK_ORDER}
    support = {t: [] for t in TRACK_ORDER}
    concern = {t: [] for t in TRACK_ORDER}

    for a in answers:
        q = Q_BY_ID.get(a.get("qid"))
        if not q:
            continue
        idx = a.get("option")
        if not isinstance(idx, int) or idx < 0 or idx >= len(q["options"]):
            continue
        opt = q["options"][idx]
        for ti, track in enumerate(TRACK_ORDER):
            val = opt["scores"][ti]
            acc[track] += val
            if val > 0:
                support[track].append(f"{q['dim']}：{opt['text']}")
            elif val < 0:
                concern[track].append(f"{q['dim']}：{opt['text']}")

    base = STRATEGY["base_score"]
    scores = {
        t: {"score": _clamp(base + acc[t]), "status": _status(base + acc[t])}
        for t in TRACK_ORDER
    }

    ranking = sorted(TRACK_ORDER, key=lambda t: scores[t]["score"], reverse=True)
    top = ranking[0]

    schools = recommend_schools(region_pref, risk, score)

    # 汇总结论
    top_label = TRACKS[top]["label"]
    summary = (
        f"综合你的作答，{top_label}与当前情况最为契合"
        f"（{scores[top]['score']} 分，{scores[top]['status']}）；"
        f"其次为{TRACKS[ranking[1]]['label']}（{scores[ranking[1]]['score']} 分）"
        f"与{TRACKS[ranking[2]]['label']}（{scores[ranking[2]]['score']} 分）。"
    )

    return {
        "scores": scores,
        "ranking": ranking,
        "top_track": top,
        "support": support,
        "concern": concern,
        "schools": schools,
        "summary": summary,
        "score_note": ("预估分仅作参考，院校分层主要依据地区、难度与风险偏好，不替代官方分数线。"
                       if score is not None else ""),
    }


# ----------------------------- 院校分层推荐 ----------------------------- #

def recommend_schools(region_pref="不限", risk="稳妥", score=None):
    """按地区偏好与风险偏好给院校打分，并按冲刺 / 稳妥 / 保底分组。"""
    region_match = {
        "北京": {"北京": 2.0},
        "家乡": {"内蒙古": 2.0},
        "不限": {},
    }.get(region_pref, {})

    # 风险偏好影响难度倾向：求稳偏 level 1-2，敢冲可接受 level 3
    level_pref = {"求稳": 1, "稳妥": 2, "敢冲": 3}.get(risk, 2)

    scored = []
    for s in SCHOOLS:
        region_bonus = region_match.get(s["region"], 0.0)
        # 难度越贴合偏好分越高
        if s["level"] == level_pref:
            level_bonus = 2.0
        elif abs(s["level"] - level_pref) == 1:
            level_bonus = 1.0
        else:
            level_bonus = 0.0
        # 有预估分时，分数越高越允许冲刺档
        score_bonus = 0.0
        if score is not None:
            try:
                score = float(score)
                if score >= 340 and s["level"] == 3:
                    score_bonus = 1.0
                elif score < 300 and s["level"] == 1:
                    score_bonus = 1.0
            except (TypeError, ValueError):
                score = None
        total = round(region_bonus + level_bonus + score_bonus, 2)
        scored.append((total, s))

    scored.sort(key=lambda x: x[0], reverse=True)

    groups = {"冲刺": [], "稳妥": [], "保底": []}
    level_label = STRATEGY["school_level"]
    for total, s in scored:
        label = level_label[str(s["level"])]
        groups[label].append({
            "id": s["id"],
            "name": s["name"],
            "tier": s["tier"],
            "region": s["region"],
            "city": s["city"],
            "program": s["program"],
            "level": s["level"],
            "level_label": label,
            "keywords": s["keywords"],
            "note": s["note"],
            "match": total,
        })
    return groups


# ----------------------------- 下发数据（剥离权重） ----------------------------- #

def public_question(q):
    return {
        "id": q["id"],
        "dim": q["dim"],
        "text": q["text"],
        "options": [{"text": o["text"]} for o in q["options"]],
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
                "questions": [public_question(q) for q in QUESTIONS],
                "tracks": [{"key": t, **TRACKS[t]} for t in TRACK_ORDER],
                "schools": [{
                    "id": s["id"], "name": s["name"], "tier": s["tier"],
                    "region": s["region"], "program": s["program"],
                    "level_label": STRATEGY["school_level"][str(s["level"])],
                    "keywords": s["keywords"],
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
            if route == "/api/evaluate":
                answers = data.get("answers", [])
                score = data.get("score")
                region_pref = data.get("region_pref", "不限")
                risk = data.get("risk", "稳妥")
                report = evaluate(answers, score, region_pref, risk)
                self._send_json(report)
            else:
                self._send_json({"error": "接口不存在"}, 404)
        except Exception as e:  # 兜底，避免服务异常退出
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
