#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
筑境 HomeRealm - 本地离线设计工作台
用法: python3 server.py [端口]   (默认 8787)
浏览器打开 http://127.0.0.1:8787
"""
import os, sys, json, mimetypes, urllib.parse, urllib.request, uuid, threading, glob, copy
import datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

BASE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(BASE, "site")
DATA = os.path.join(BASE, "data")
API = os.path.join(DATA, "api")

_JSON_CACHE = {}

# ---------------------------------------------------------------------------
# 本地工程状态（离线快照原本没有写接口，这里补一个轻量的“内存 + 本地文件”
# 项目/方案存储，让“查看方案”等需要新建项目的入口可以在本机点开）
# ---------------------------------------------------------------------------
STATE_FILE = os.path.join(DATA, "local-projects.json")
_STATE_LOCK = threading.RLock()
_STATE = {"groups": []}


def _now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _new_id(prefix=""):
    return (prefix if prefix else "") + str(uuid.uuid4())


def _load_state():
    global _STATE
    if os.path.isfile(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("groups"), list):
                _STATE = d
                return
        except Exception:
            pass
    _STATE = {"groups": []}


def _save_state():
    try:
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_STATE, f, ensure_ascii=False)
        os.replace(tmp, STATE_FILE)
    except Exception:
        pass


def _find_group(gid):
    for g in _STATE.get("groups", []):
        if g.get("id") == gid:
            return g
    return None


def _find_scheme(sid):
    for g in _STATE.get("groups", []):
        for s in g.get("schemes", []):
            if s.get("id") == sid:
                return g, s
    return None, None


def _scheme_preview_fallback(s):
    """Use the chosen layout's own render when a project has no generated cover yet."""
    brief = s.get("brief") or {}
    tpl = brief.get("template") or (s.get("config") or {}).get("layoutId")
    if not tpl:
        return None
    detail_path = os.path.join(DATA, "layouts", "details", "%s.json" % os.path.basename(str(tpl)))
    if not os.path.isfile(detail_path):
        return None
    try:
        with open(detail_path, "r", encoding="utf-8") as f:
            detail = json.load(f)
    except Exception:
        return None
    image = detail.get("image")
    if isinstance(image, dict) and image.get("url"):
        return image["url"]
    rendered = detail.get("templateJson")
    if isinstance(rendered, str):
        try:
            thumbs = json.loads(rendered).get("meta", {}).get("thumbnails") or []
        except Exception:
            thumbs = []
        if thumbs and isinstance(thumbs[0], str):
            return thumbs[0]
    return None


def _group_summary(g):
    schemes = g.get("schemes", [])
    d = {k: v for k, v in g.items() if k != "schemes"}
    d["schemeCount"] = len(schemes)
    if not d.get("latestSchemeId") and schemes:
        d["latestSchemeId"] = schemes[-1].get("id")
    latest = next((s for s in schemes if s.get("id") == d.get("latestSchemeId")), schemes[-1] if schemes else None)
    if latest and not d.get("previewUrl"):
        d["previewUrl"] = latest.get("previewUrl") or ("/api/projects/%s/preview" % latest.get("id"))
    return d


def _build_scheme(gid, body, customer, now=None):
    now = now or _now_iso()
    return {
        "id": body.get("id") or _new_id(),
        "projectGroupId": gid,
        "name": body.get("name") or "方案1",
        "brief": body.get("brief"),
        "config": body.get("config"),
        "structureType": body.get("structureType"),
        "customer": customer,
        "configVersion": 1,
        "renders": [],
        "createdAt": now,
        "updatedAt": now,
        "permissions": {"canEdit": True},
    }


def _create_group(body):
    first = body.get("firstScheme") or {}
    customer = body.get("customer")
    user = _session_user()
    now = _now_iso()
    gid = _new_id()
    scheme = _build_scheme(gid, first, customer, now)
    group = {
        "id": gid,
        "name": body.get("name") or first.get("name") or "未命名项目",
        "customer": customer,
        "storeId": None,
        "storeName": None,
        "createdBy": {
            "id": user.get("id"),
            "name": user.get("name") or user.get("phone"),
            "phone": user.get("phone"),
        },
        "createdAt": now,
        "updatedAt": now,
        "schemes": [scheme],
        "latestSchemeId": scheme["id"],
        "permissions": {
            "canEdit": True,
            "canAddScheme": True,
            "canCreateSchemeFromLayoutId": True,
            "canManage": True,
        },
    }
    return group, scheme


def _studio_project(group, scheme):
    p = dict(scheme)
    p["projectGroupId"] = group.get("id")
    p["projectGroupName"] = group.get("name")
    p["customer"] = scheme.get("customer", group.get("customer"))
    p["configVersion"] = scheme.get("configVersion", 1)
    p["renders"] = scheme.get("renders", [])
    p["permissions"] = {"canEdit": True, "canAddScheme": True, "canManage": True}
    p.setdefault("createdAt", scheme.get("createdAt") or _now_iso())
    p.setdefault("updatedAt", scheme.get("updatedAt") or _now_iso())
    return p


def _session_user():
    s = load_api("session.json", {}) or {}
    return s.get("user") or {}


# ---------------------------------------------------------------------------
# 本地“解锁编辑”：把快照账号的免费体验版（无 features）在服务端伪装成专业版，
# 使平面布局与立面装饰都能进入编辑并保存。仅影响本机这份还原包。
# ---------------------------------------------------------------------------
UNLOCK_EDITING = True
UNLOCKED_FEATURES = ["advanced"]  # advanced = “编辑并保存设计”；其余渲染/报价/施工图仍保持锁状态


def _unlocked_service(svc):
    d = dict(svc or {})
    feats = list(d.get("features") or [])
    for f in UNLOCKED_FEATURES:
        if f not in feats:
            feats.append(f)
    d["tier"] = "pro"
    d["features"] = feats
    d["projectLimit"] = max(int(d.get("projectLimit") or 0), 9999)
    d["seats"] = max(int(d.get("seats") or 1), 1)
    d["needsPassword"] = False
    d["online"] = True
    d["expiresAt"] = None
    return d


def _unlocked_session(d):
    out = copy.deepcopy(d) if isinstance(d, dict) else d
    if UNLOCK_EDITING and isinstance(out, dict):
        user = out.get("user")
        if isinstance(user, dict) and isinstance(user.get("service"), dict):
            user["service"] = _unlocked_service(user["service"])
    return out


def _unlocked_me_service(d):
    out = copy.deepcopy(d) if isinstance(d, dict) else d
    if UNLOCK_EDITING and isinstance(out, dict) and isinstance(out.get("access"), dict):
        out["access"] = _unlocked_service(out["access"])
    return out


def _apply_scheme_update(group, scheme, body):
    """应用 PATCH 到方案；返回 (数据, HTTP 状态码)。"""
    cv_in = body.get("configVersion")
    cur = int(scheme.get("configVersion", 1))
    if cv_in is not None:
        try:
            cv_in = int(cv_in)
        except Exception:
            cv_in = None
    if cv_in is not None and cv_in != cur:
        return {
            "error": "方案已更新，请刷新后重试",
            "code": "CONFIG_VERSION_CONFLICT",
            "currentConfigVersion": cur,
        }, 409
    if "name" in body and body["name"]:
        scheme["name"] = body["name"]
    if "customer" in body:
        scheme["customer"] = body["customer"]
    if "structureType" in body:
        scheme["structureType"] = body["structureType"]
    if "brief" in body:
        scheme["brief"] = body["brief"]
    if "config" in body and body["config"] is not None:
        scheme["config"] = body["config"]
        scheme["configVersion"] = cur + 1
    now = _now_iso()
    scheme["updatedAt"] = now
    group["updatedAt"] = now
    return None, 200


def _next_scheme_name(group, base=None):
    schemes = group.get("schemes", [])
    if base:
        return base
    mx = len(schemes)
    for s in schemes:
        name = (s.get("name") or "").strip()
        try:
            if name.startswith("方案") and name[2:].isdigit():
                mx = max(mx, int(name[2:]))
        except Exception:
            pass
    return "方案%d" % (mx + 1)


def _filter_groups(items, qs):
    status = (qs.get("customerStatus") or ["all"])[0]
    scope = (qs.get("scope") or [""])[0]
    q = (qs.get("q") or [""])[0].strip().lower()
    out = []
    for g in items:
        c = g.get("customer")
        if status == "anonymous" and c:
            continue
        if status == "registered" and not c:
            continue
        if scope == "personal" and g.get("storeId"):
            continue
        if scope == "store" and not g.get("storeId"):
            continue
        if q and q not in (g.get("name") or "").lower():
            continue
        out.append(g)
    out.sort(key=lambda g: g.get("updatedAt") or "", reverse=True)
    return out


def _find_effect_for_layout(lid):
    for p in glob.glob(os.path.join(DATA, "effects", "layouts", "*.json")):
        d = load_data(os.path.relpath(p, DATA))
        if not isinstance(d, dict):
            continue
        for it in d.get("items", []) or []:
            if it.get("id") == lid:
                return it.get("effectId")
    return None


def _effect_layout_detail(eid, lid):
    """把效果关联布局的元数据与布局详情（templateJson）合并后返回。"""
    ld = load_data(os.path.join("effects", "layouts", eid + ".json"))
    item = None
    if isinstance(ld, dict):
        for it in ld.get("items", []) or []:
            if it.get("id") == lid:
                item = it
                break
    detail = load_data(os.path.join("layouts", "details", lid + ".json"))
    if detail is None:
        # 两个效果使用的布局没有在快照里抓到详情；退而用同类模板拼一个可查看的配置
        detail = _synthesize_layout_detail(lid, item, eid)
    if detail is None:
        return None
    d = dict(detail)
    if item:
        d["effectId"] = eid
        for k in ("name", "image", "structureTypes", "depthMm", "createdAt", "updatedAt"):
            if k not in d and k in item:
                d[k] = item[k]
        if "name" not in d:
            d["name"] = item.get("name")
    return d


def _synthesize_layout_detail(lid, item, eid):
    """快照缺失个别布局详情时的兜底：从同类模板复制一份能够打开的最小 View 数据。"""
    try:
        eff = load_data(os.path.join("effects", "details", eid + ".json"), {}) or {}
        style = eff.get("style") or "new_chinese"
        floors = int(eff.get("floors") or 2)
        bay = str(eff.get("bayType") or "3")
        building_type = eff.get("buildingType") or "single"
        depth = int((item or {}).get("depthMm") or 10000)
        candidates = []
        for p in glob.glob(os.path.join(DATA, "layouts", "details", "*.json")):
            try:
                d = json.load(open(p, "r", encoding="utf-8"))
            except Exception:
                continue
            t = d.get("templateJson")
            if isinstance(t, str):
                try:
                    t = json.loads(t)
                except Exception:
                    continue
            if not isinstance(t, dict) or not isinstance(t.get("config"), dict):
                continue
            cfg = t["config"]
            b = cfg.get("building") or {}
            score = 0
            if int(d.get("floors") or 0) == floors:
                score += 4
            if str(d.get("bayType") or "") == bay:
                score += 3
            if d.get("defaultStyle") == style:
                score += 2
            if d.get("buildingType") == building_type:
                score += 1
            candidates.append((score, d, t))
        if not candidates:
            return None
        candidates.sort(key=lambda x: -x[0])
        _, d, t = candidates[0]
        d = dict(d)
        # 直接用同类模板（不改尺寸/坐标），保证平面与三维几何自洽
        t = dict(t)
        if isinstance(t.get("meta"), dict):
            t["meta"] = dict(t["meta"])
            t["meta"]["title"] = (item or {}).get("name") or t["meta"].get("title")
        d["templateJson"] = json.dumps(t, ensure_ascii=False)
        d["id"] = lid
        if item:
            d["name"] = item.get("name") or d.get("name")
            if item.get("image"):
                d["image"] = item["image"]
    except Exception:
        return None
    return d


_load_state()

def load_data(rel, default=None):
    """加载 data/ 下的 JSON 文件（相对 DATA 目录）"""
    if rel in _JSON_CACHE:
        return _JSON_CACHE[rel]
    p = os.path.join(DATA, rel)
    try:
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        _JSON_CACHE[rel] = d
        return d
    except Exception:
        return default

def load_api(name, default=None):
    return load_data(os.path.join("api", name), default)

def json_bytes(obj):
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")

def _mime_for_bytes(p):
    try:
        with open(p, "rb") as f:
            head = f.read(16)
    except Exception:
        return "application/octet-stream"
    if head.startswith(b"\x89PNG"):
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head[:2] == b"\xff\xd8":
        return "image/jpeg"
    if head[:4] == b"GIF8":
        return "image/gif"
    if head[:4] == b"wOF2":
        return "font/woff2"
    return mimetypes.guess_type(p)[1] or "application/octet-stream"

# ---------------------------------------------------------------------------
# 简单过滤：本地快照里按 风格 / 层数 / 建筑类型 过滤；
# 尺寸(widthMm/depthMm) 仅做“相近优先”排序，不强制裁剪（真实后端的尺寸匹配规则未能完全复刻）
# ---------------------------------------------------------------------------
def filter_layouts(items, qs):
    style = (qs.get("style") or [None])[0]
    bt = (qs.get("buildingType") or [None])[0]
    try:
        fl = int((qs.get("floors") or [None])[0])
    except Exception:
        fl = None
    out = []
    for it in items:
        if bt and it.get("buildingType") != bt:
            continue
        if fl is not None and it.get("floors") != fl:
            continue
        if style:
            pub = it.get("publishedStyles")
            if isinstance(pub, list) and pub and style not in pub:
                if it.get("defaultStyle") != style:
                    continue
            elif isinstance(pub, list) and not pub and it.get("defaultStyle") != style:
                continue
        out.append(it)
    return out

def filter_effects(items, qs):
    style = (qs.get("style") or [None])[0]
    bt = (qs.get("buildingType") or [None])[0]
    try:
        fl = int((qs.get("floors") or [None])[0])
    except Exception:
        fl = None
    out = []
    for it in items:
        if style and it.get("style") != style:
            continue
        if bt and it.get("buildingType") != bt:
            continue
        if fl is not None and it.get("floors") != fl:
            continue
        out.append(it)
    return out

def paginate(items, qs):
    try:
        page = max(1, int((qs.get("page") or ["1"])[0]))
    except Exception:
        page = 1
    try:
        ps = int((qs.get("pageSize") or ["20"])[0])
    except Exception:
        ps = 20
    ps = max(1, min(ps, 100))
    total = len(items)
    start = (page - 1) * ps
    return {"items": items[start:start + ps], "total": total, "page": page, "pageSize": ps}

SIMPLE = {
    "/api/auth/get-session": "session.json",
    "/api/site-seo": "site-seo.json",
    "/api/site-settings": "site-settings.json",
    "/api/regions": "regions.json",
    "/api/home-recommendations": "home-recommendations.json",
    "/api/me/service": "me-service.json",
    "/api/me/credits": "me-credits.json",
    "/api/me/credits/ledger": "credits-ledger.json",
    "/api/me/service/export": "me-service-export.json",
    "/api/projects": "projects.json",
    "/api/project-groups": "project-groups.json",
}

ERROR_JSON = {
    "/api/me/store/credits": (403, {"error": "当前账号未加入门店", "code": "STORE_MEMBERSHIP_REQUIRED"}),
    "/api/me/store/credits/ledger": (403, {"error": "当前账号未加入门店", "code": "STORE_MEMBERSHIP_REQUIRED"}),
    "/api/store/quotation-rule-sets": (403, {"error": "仅本店管理员可维护门店报价", "code": "STORE_QUOTE_ADMIN_REQUIRED"}),
    "/api/store/quotation-settings": (403, {"error": "仅本店管理员可维护门店报价", "code": "STORE_QUOTE_ADMIN_REQUIRED"}),
    "/api/tokens": (404, {"error": "接口不存在", "code": "NOT_FOUND"}),
    "/api/tokens/purchase": (404, {"error": "接口不存在", "code": "NOT_FOUND"}),
    "/api/tokens/spend": (404, {"error": "接口不存在", "code": "NOT_FOUND"}),
    "/api/me/credit-recharge": (404, {"error": "接口不存在", "code": "NOT_FOUND"}),
}

class Handler(BaseHTTPRequestHandler):
    server_version = "HomeRealmLocal/1.0"

    def log_message(self, fmt, *args):
        pass

    # ---------------- 基础发送 ----------------
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, code, obj):
        self._send(code, json_bytes(obj), "application/json; charset=utf-8")

    # ---------------- HTTP ----------------
    def do_GET(self):
        p = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(p.path)
        qs = urllib.parse.parse_qs(p.query)
        if path.startswith("/api/"):
            return self._api_get(path, qs)
        return self._static(path)

    def do_HEAD(self):
        p = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(p.path)
        if path.startswith("/api/"):
            self.send_response(200); self.end_headers(); return
        self._static(path, head_only=True)

    def do_POST(self):
        p = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(p.path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            body = {}
        # ---- 新建项目（收集“查看方案”提交的 firstScheme 并落盘） ----
        if path == "/api/project-groups":
            with _STATE_LOCK:
                g, s = _create_group(body)
                _STATE.setdefault("groups", []).insert(0, g)
                _save_state()
                summary = _group_summary(g)
            return self._json(200, {"scheme": s, "project": summary, "projectGroup": summary})

        if path.startswith("/api/project-groups/") and path.endswith("/schemes"):
            gid = path.split("/api/project-groups/", 1)[1].strip("/").split("/")[0]
            with _STATE_LOCK:
                g = _find_group(gid)
                if g is None:
                    return self._json(404, {"error": "项目不存在", "code": "NOT_FOUND"})
                now = _now_iso()
                s = _build_scheme(gid, body, g.get("customer"), now)
                g.setdefault("schemes", []).append(s)
                g["latestSchemeId"] = s["id"]
                g["updatedAt"] = now
                _save_state()
            return self._json(200, s)

        if path == "/api/projects":
            # 老式项目创建（返回项目对象，id 即方案 id）
            with _STATE_LOCK:
                payload = dict(body)
                first = {
                    "name": payload.get("name") or "方案1",
                    "brief": payload.get("brief"),
                    "config": payload.get("config"),
                    "structureType": payload.get("structureType"),
                }
                payload["firstScheme"] = first
                payload["customer"] = body.get("customer")
                g, s = _create_group(payload)
                if body.get("name") and not body.get("customer"):
                    g["name"] = body.get("name")
                _STATE.setdefault("groups", []).insert(0, g)
                _save_state()
                proj = _studio_project(g, s)
            return self._json(200, proj)

        # ---- 方案复制 / 按布局新建 / 归属调整 ----
        if path.startswith("/api/project-groups/") and path.endswith("/duplicate"):
            rest = path.split("/api/project-groups/", 1)[1].strip("/")
            parts = rest.split("/")
            if len(parts) >= 4 and parts[1] == "schemes":
                gid, sid = parts[0], parts[2]
                with _STATE_LOCK:
                    g = _find_group(gid)
                    s = next((x for x in (g or {}).get("schemes", []) if x.get("id") == sid), None)
                    if not g or not s:
                        return self._json(404, {"error": "方案不存在", "code": "NOT_FOUND"})
                    now = _now_iso()
                    dup = _build_scheme(gid, {
                        "name": (body or {}).get("name") or _next_scheme_name(g),
                        "brief": copy.deepcopy(s.get("brief")),
                        "config": copy.deepcopy(s.get("config")),
                        "structureType": s.get("structureType"),
                    }, g.get("customer"), now)
                    g.setdefault("schemes", []).append(dup)
                    g["latestSchemeId"] = dup["id"]
                    g["updatedAt"] = now
                    _save_state()
                return self._json(200, dup)

        if path.startswith("/api/project-groups/") and path.endswith("/schemes/from-layout"):
            gid = path.split("/api/project-groups/", 1)[1].strip("/").split("/")[0]
            lid = (body or {}).get("layoutId")
            detail = None
            if lid:
                detail = load_data(os.path.join("layouts", "details", lid + ".json"))
                if detail is None:
                    eid = _find_effect_for_layout(lid)
                    if eid:
                        detail = _effect_layout_detail(eid, lid)
            if not detail:
                return self._json(404, {"error": "布局不存在", "code": "FACADE_LAYOUT_NOT_FOUND"})
            with _STATE_LOCK:
                g = _find_group(gid)
                if g is None:
                    return self._json(404, {"error": "项目不存在", "code": "PROJECT_GROUP_NOT_FOUND"})
                t = detail.get("templateJson")
                if isinstance(t, str):
                    t = json.loads(t)
                cfg = (t or {}).get("config") or {}
                st = body.get("structureType") or (detail.get("structureTypes") or ["brick_concrete"])[0]
                now = _now_iso()
                s = _build_scheme(gid, {
                    "name": _next_scheme_name(g),
                    "brief": cfg.get("brief"),
                    "config": cfg,
                    "structureType": st,
                }, g.get("customer"), now)
                s["template"] = lid
                g.setdefault("schemes", []).append(s)
                g["latestSchemeId"] = s["id"]
                g["updatedAt"] = now
                _save_state()
            return self._json(200, s)

        if path.startswith("/api/project-groups/") and path.endswith("/assign"):
            rest = path.split("/api/project-groups/", 1)[1].strip("/")
            parts = rest.split("/")
            if len(parts) >= 4 and parts[1] == "schemes":
                gid, sid = parts[0], parts[2]
                with _STATE_LOCK:
                    g = _find_group(gid)
                    s = next((x for x in (g or {}).get("schemes", []) if x.get("id") == sid), None)
                    if not g or not s:
                        return self._json(404, {"error": "方案不存在", "code": "NOT_FOUND"})
                    cust = (body or {}).get("customer")
                    if not cust and isinstance((body or {}).get("newProject"), dict):
                        cust = body["newProject"].get("customer")
                    g["customer"] = cust
                    s["customer"] = cust
                    now = _now_iso()
                    g["updatedAt"] = now
                    s["updatedAt"] = now
                    _save_state()
                    proj = _group_summary(g)
                return self._json(200, {"project": proj})

        if path.startswith("/api/projects/") and path.endswith("/duplicate"):
            sid = path.split("/api/projects/", 1)[1].strip("/").split("/")[0]
            with _STATE_LOCK:
                g, s = _find_scheme(sid)
                if not s:
                    return self._json(404, {"error": "项目不存在", "code": "NOT_FOUND"})
                now = _now_iso()
                b = body or {}
                dup = _build_scheme(g["id"], {
                    "name": b.get("name") or _next_scheme_name(g),
                    "brief": copy.deepcopy(b.get("brief", s.get("brief"))),
                    "config": copy.deepcopy(b.get("config", s.get("config"))),
                    "structureType": b.get("structureType") or s.get("structureType"),
                }, b.get("customer", s.get("customer", g.get("customer"))), now)
                g.setdefault("schemes", []).append(dup)
                g["latestSchemeId"] = dup["id"]
                g["updatedAt"] = now
                _save_state()
                proj = _studio_project(g, dup)
            return self._json(200, proj)

        if path == "/api/me/service/event":
            return self._json(200, {"ok": True})
        return self._json(404, {"error": "接口不存在", "code": "NOT_FOUND"})

    def _json_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}") if n else {}
        except Exception:
            return {}

    def do_PATCH(self):
        p = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(p.path)
        body = self._json_body()

        # 方案保存（编辑器自动保存 / 重命名 / 改结构等）
        if path.startswith("/api/projects/"):
            parts = path.split("/api/projects/", 1)[1].strip("/").split("/")
            if len(parts) != 1:
                return self._json(404, {"error": "接口不存在", "code": "NOT_FOUND"})
            sid = parts[0]
            with _STATE_LOCK:
                g, s = _find_scheme(sid)
                if not s:
                    return self._json(404, {"error": "项目不存在", "code": "NOT_FOUND"})
                err, code = _apply_scheme_update(g, s, body)
                if err:
                    return self._json(code, err)
                _save_state()
                proj = _studio_project(g, s)
            return self._json(200, proj)

        if path.startswith("/api/project-groups/"):
            parts = path.split("/api/project-groups/", 1)[1].strip("/").split("/")
            gid = parts[0]
            with _STATE_LOCK:
                g = _find_group(gid)
                if g is None:
                    return self._json(404, {"error": "项目不存在", "code": "NOT_FOUND"})
                if len(parts) == 1:
                    if "name" in body and body["name"]:
                        g["name"] = body["name"]
                    if "customer" in body:
                        g["customer"] = body["customer"]
                    g["updatedAt"] = _now_iso()
                    _save_state()
                    return self._json(200, _group_summary(g))
                if len(parts) >= 3 and parts[1] == "schemes":
                    sid = parts[2]
                    s = next((x for x in g.get("schemes", []) if x.get("id") == sid), None)
                    if s is None:
                        return self._json(404, {"error": "方案不存在", "code": "NOT_FOUND"})
                    err, code = _apply_scheme_update(g, s, body)
                    if err:
                        return self._json(code, err)
                    _save_state()
                    return self._json(200, _studio_project(g, s))
        return self._json(404, {"error": "接口不存在", "code": "NOT_FOUND"})

    def do_PUT(self):
        p = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(p.path)
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        # 方案封面图上传（编辑版创建方案后会自动上传），保存到本地目录
        if path.startswith("/api/projects/") and path.endswith("/preview"):
            sid = path.split("/api/projects/", 1)[1].strip("/").split("/")[0]
            with _STATE_LOCK:
                g, s = _find_scheme(sid)
                if not s:
                    return self._json(404, {"error": "项目不存在", "code": "NOT_FOUND"})
                d = os.path.join(DATA, "previews")
                os.makedirs(d, exist_ok=True)
                ext = ".png"
                ctype = (self.headers.get("Content-Type") or "").lower()
                if "jpeg" in ctype or "jpg" in ctype:
                    ext = ".jpg"
                elif "webp" in ctype:
                    ext = ".webp"
                fp = os.path.join(d, sid + ext)
                try:
                    with open(fp, "wb") as f:
                        f.write(raw)
                    s["previewUrl"] = "/api/projects/%s/preview" % sid
                    s["previewFile"] = os.path.basename(fp)
                    s["updatedAt"] = _now_iso()
                    _save_state()
                except Exception:
                    pass
            return self._json(200, {"ok": True, "url": "/api/projects/%s/preview" % sid})
        return self._json(404, {"error": "接口不存在", "code": "NOT_FOUND"})

    def do_DELETE(self):
        p = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(p.path)
        if path.startswith("/api/projects/"):
            sid = path.split("/api/projects/", 1)[1].strip("/").split("/")[0]
            with _STATE_LOCK:
                g, s = _find_scheme(sid)
                if not s:
                    return self._json(404, {"error": "项目不存在", "code": "NOT_FOUND"})
                g["schemes"] = [x for x in g.get("schemes", []) if x.get("id") != sid]
                if g["schemes"]:
                    if g.get("latestSchemeId") == sid:
                        g["latestSchemeId"] = g["schemes"][-1]["id"]
                    g["updatedAt"] = _now_iso()
                else:
                    _STATE["groups"] = [x for x in _STATE.get("groups", []) if x.get("id") != g.get("id")]
                _save_state()
            return self._json(200, {"ok": True})

        if path.startswith("/api/project-groups/"):
            parts = path.split("/api/project-groups/", 1)[1].strip("/").split("/")
            gid = parts[0]
            with _STATE_LOCK:
                g = _find_group(gid)
                if g is None:
                    return self._json(404, {"error": "项目不存在", "code": "NOT_FOUND"})
                if len(parts) == 1:
                    _STATE["groups"] = [x for x in _STATE.get("groups", []) if x.get("id") != gid]
                elif len(parts) >= 3 and parts[1] == "schemes":
                    sid = parts[2]
                    g["schemes"] = [x for x in g.get("schemes", []) if x.get("id") != sid]
                    if g["schemes"]:
                        if g.get("latestSchemeId") == sid:
                            g["latestSchemeId"] = g["schemes"][-1]["id"]
                        g["updatedAt"] = _now_iso()
                    else:
                        _STATE["groups"] = [x for x in _STATE.get("groups", []) if x.get("id") != gid]
                _save_state()
            return self._json(200, {"ok": True})
        return self._json(404, {"error": "接口不存在", "code": "NOT_FOUND"})

    # ---------------- 静态站点 ----------------
    def _static(self, path, head_only=False):
        rel = path.lstrip("/")
        fp = os.path.normpath(os.path.join(SITE, rel))
        if not fp.startswith(SITE):
            return self._send(403, b"forbidden", "text/plain")
        if os.path.isdir(fp):
            fp = os.path.join(fp, "index.html")
        if not os.path.isfile(fp):
            # SPA 兜底
            if "." in os.path.basename(rel) and rel not in ("", "index.html"):
                return self._send(404, b"not found", "text/plain")
            fp = os.path.join(SITE, "index.html")
            if not os.path.isfile(fp):
                return self._send(404, b"not found", "text/plain")
        with open(fp, "rb") as f:
            data = f.read()
        ctype = mimetypes.guess_type(fp)[1] or "application/octet-stream"
        if fp.endswith(".js") or fp.endswith(".mjs"):
            ctype = "text/javascript; charset=utf-8"
        elif fp.endswith(".css"):
            ctype = "text/css; charset=utf-8"
        elif fp.endswith(".html"):
            ctype = "text/html; charset=utf-8"
        elif fp.endswith(".json"):
            ctype = "application/json; charset=utf-8"
        elif fp.endswith(".svg"):
            ctype = "image/svg+xml"
        elif fp.endswith(".webp"):
            ctype = "image/webp"
        elif fp.endswith(".woff2"):
            ctype = "font/woff2"
        if head_only:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return
        self._send(200, data, ctype)

    # ---------------- API ----------------
    def _api_get(self, path, qs):
        # ---- 本地项目 / 方案（查看方案所需） ----
        if path == "/api/project-groups":
            with _STATE_LOCK:
                items = _filter_groups(_STATE.get("groups", []), qs)
                return self._json(200, paginate([_group_summary(g) for g in items], qs))

        if path.startswith("/api/project-groups/"):
            rest = path.split("/api/project-groups/", 1)[1].strip("/")
            parts = rest.split("/")
            with _STATE_LOCK:
                g = _find_group(parts[0])
                if g is None:
                    return self._json(404, {"error": "项目不存在", "code": "NOT_FOUND"})
                if len(parts) == 1:
                    d = _group_summary(g)
                    return self._json(200, d)
                if parts[1] == "schemes":
                    schemes = g.get("schemes", [])
                    if len(parts) == 2:
                        return self._json(200, paginate(schemes, qs))
                    s = next((x for x in schemes if x.get("id") == parts[2]), None)
                    if s is None:
                        return self._json(404, {"error": "方案不存在", "code": "NOT_FOUND"})
                    return self._json(200, s)
            return self._json(404, {"error": "接口不存在", "code": "NOT_FOUND"})

        if path.startswith("/api/studio/projects/"):
            sid = path.split("/api/studio/projects/", 1)[1].strip("/").split("/")[0]
            with _STATE_LOCK:
                g, s = _find_scheme(sid)
                if s is None:
                    return self._json(404, {"error": "项目不存在", "code": "NOT_FOUND"})
                return self._json(200, _studio_project(g, s))

        # 查看方案生成的项目对象（老接口路径，部分入口仍会读这里）
        if path.startswith("/api/projects/") and not path.endswith(("/duplicate", "/preview", "/underlay", "/render-jobs")):
            sid = path.split("/api/projects/", 1)[1].strip("/").split("/")[0]
            with _STATE_LOCK:
                g, s = _find_scheme(sid)
                if s is not None:
                    return self._json(200, _studio_project(g, s))

        # 方案封面图
        if path.startswith("/api/projects/") and path.endswith("/preview"):
            sid = path.split("/api/projects/", 1)[1].strip("/").split("/")[0]
            with _STATE_LOCK:
                g, s = _find_scheme(sid)
                fname = (s or {}).get("previewFile")
            if fname:
                fp = os.path.join(DATA, "previews", fname)
                if os.path.isfile(fp):
                    with open(fp, "rb") as f:
                        data = f.read()
                    return self._send(200, data, _mime_for_bytes(fp))
            fallback = _scheme_preview_fallback(s) if s else None
            if fallback:
                self.send_response(302)
                self.send_header("Location", fallback)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            return self._json(404, {"error": "封面不存在", "code": "NOT_FOUND"})

        # 会话 / 会员服务：本地解锁“编辑并保存设计”
        if path == "/api/auth/get-session":
            return self._json(200, _unlocked_session(load_api("session.json", {})))
        if path == "/api/me/service":
            return self._json(200, _unlocked_me_service(load_api("me-service.json", {})))

        # 精确匹配
        if path in SIMPLE:
            name = SIMPLE[path]
            if path in ("/api/projects",):
                return self._json(200, load_api(name, []))
            d = load_api(name)
            if d is None:
                return self._json(404, {"error": "not captured", "code": "NOT_FOUND"})
            return self._json(200, d)

        if path in ERROR_JSON:
            code, obj = ERROR_JSON[path]
            return self._json(code, obj)

        # 协议
        if path.startswith("/api/agreements/"):
            typ = path.split("/api/agreements/", 1)[1].strip("/")
            d = load_api("agreement-%s.json" % typ)
            if d is not None:
                return self._json(200, d)
            return self._json(404, {"error": "not captured", "code": "NOT_FOUND"})

        # 方案列表
        if path == "/api/facade-layouts":
            items = load_data("layouts/list.json", [])
            items = filter_layouts(items, qs)
            return self._json(200, paginate(items, qs))

        # 方案详情 /api/facade-layouts/<id>
        if path.startswith("/api/facade-layouts/"):
            lid = path.split("/api/facade-layouts/", 1)[1].strip("/").split("/")[0]
            d = load_data(os.path.join("layouts", "details", lid + ".json"))
            if d is None:
                eid = _find_effect_for_layout(lid)
                if eid:
                    d = _effect_layout_detail(eid, lid)
            if d is not None:
                return self._json(200, d)
            return self._json(404, {"error": "布局已不存在", "code": "NOT_FOUND"})

        # 效果列表
        if path == "/api/facade-effects":
            items = load_data("effects/list.json", [])
            items = filter_effects(items, qs)
            return self._json(200, paginate(items, qs))

        # 效果关联布局 /api/facade-effects/<id>/layouts
        if path.startswith("/api/facade-effects/"):
            rest = path.split("/api/facade-effects/", 1)[1].strip("/")
            parts = rest.split("/")
            eid = parts[0]
            if len(parts) >= 2 and parts[1] == "layouts":
                d = load_data(os.path.join("effects", "layouts", eid + ".json"))
                if d is None:
                    return self._json(404, {"error": "not found", "code": "NOT_FOUND"})
                if len(parts) >= 3:
                    # 单个布局详情（前端“查看方案”读取 templateJson）
                    detail = _effect_layout_detail(eid, parts[2])
                    if detail is None:
                        return self._json(404, {"error": "布局已不存在", "code": "NOT_FOUND"})
                    return self._json(200, detail)
                # 列表：支持分页
                items = d.get("items", []) if isinstance(d, dict) else d
                return self._json(200, paginate(items, qs))
            d = load_data(os.path.join("effects", "details", eid + ".json"))
            if d is not None:
                return self._json(200, d)
            return self._json(404, {"error": "not found", "code": "NOT_FOUND"})

        # 效果图图片
        if path.startswith("/api/facade-effect-images/"):
            iid = path.split("/api/facade-effect-images/", 1)[1].strip("/").split("/")[0]
            fp = os.path.join(DATA, "images", iid)
            if os.path.isfile(fp):
                with open(fp, "rb") as f:
                    data = f.read()
                return self._send(200, data, _mime_for_bytes(fp))
            return self._json(404, {"error": "not found", "code": "NOT_FOUND"})

        # SEO 图片
        if path.startswith("/api/site-seo/images/"):
            name = path.rsplit("/", 1)[1]
            fp = os.path.join(DATA, "seo-images", name)
            if os.path.isfile(fp):
                with open(fp, "rb") as f:
                    data = f.read()
                return self._send(200, data, _mime_for_bytes(fp))
            return self._json(404, {"error": "not found", "code": "NOT_FOUND"})

        # 其它未抓取的接口：给一个安全的空返回，避免前端报错
        if path.startswith("/api/"):
            return self._json(404, {"error": "接口不存在", "code": "NOT_FOUND"})
        return self._json(404, {"error": "not found", "code": "NOT_FOUND"})

def main():
    port = 8787
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except Exception:
            pass
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print("筑境 HomeRealm 本地离线设计工作台")
    print("  http://127.0.0.1:%d" % port)
    print("  本地快照账号: data/api/session.json")
    print("  Ctrl+C 停止")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")

if __name__ == "__main__":
    main()
