/*
 * HomeRealm static edition — browser-local API bridge.
 * The Python server is not available on GitHub Pages. This script intercepts
 * /api/* and serves the catalog snapshots plus IndexedDB-backed project CRUD.
 * It is injected only into the generated static site.
 */
(() => {
  "use strict";

  const nativeFetch = window.fetch.bind(window);
  const DB_NAME = "home-realm-pages";
  const DB_STORE = "kv";
  const LOCAL_KEY = "home-realm-pages:state";
  const JSON_HEADERS = { "Content-Type": "application/json; charset=utf-8" };

  const nowIso = () => new Date().toISOString();
  const uid = () => {
    if (window.crypto && typeof window.crypto.randomUUID === "function") return window.crypto.randomUUID();
    return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
      const r = (Math.random() * 16) | 0;
      return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
    });
  };
  const clone = (value) => (value == null ? value : JSON.parse(JSON.stringify(value)));
  const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: JSON_HEADERS });
  const error = (status, message, code) => json({ error: message, code: code || "NOT_FOUND" }, status);
  const fail = (status, message, code) => {
    const e = new Error(message);
    e.httpStatus = status;
    e.code = code;
    throw e;
  };

  const staticCache = new Map();
  const getStatic = (path) => {
    if (!staticCache.has(path)) {
      const p = nativeFetch(path, { cache: "no-store" }).then((res) => {
        if (!res.ok) throw new Error("static asset " + path + " " + res.status);
        return res.json();
      }).catch((err) => {
        staticCache.delete(path);
        throw err;
      });
      staticCache.set(path, p);
    }
    return staticCache.get(path);
  };

  let bootstrapPromise = null;
  const boot = () => {
    if (!bootstrapPromise) {
      bootstrapPromise = Promise.all([
        getStatic("/static-api/catalog/layout-image-map.json").catch(() => ({})),
        getStatic("/static-api/image-ext.json").catch(() => ({})),
        getStatic("/static-api/api/session.json").catch(() => ({}))
      ]).then(([images, exts, session]) => ({ images, exts, session }));
    }
    return bootstrapPromise;
  };

  // ---------- tiny IndexedDB state layer --------------------------------
  let dbPromise = null;
  const openDb = () => {
    if (!window.indexedDB) return Promise.reject(new Error("IndexedDB unavailable"));
    if (!dbPromise) {
      dbPromise = new Promise((resolve, reject) => {
        const request = window.indexedDB.open(DB_NAME, 1);
        request.onupgradeneeded = () => {
          const db = request.result;
          if (!db.objectStoreNames.contains(DB_STORE)) db.createObjectStore(DB_STORE);
        };
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error || new Error("IndexedDB open failed"));
      });
    }
    return dbPromise;
  };
  const idbRead = async () => {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(DB_STORE, "readonly");
      const request = tx.objectStore(DB_STORE).get("state");
      request.onsuccess = () => resolve(request.result || null);
      request.onerror = () => reject(request.error);
    });
  };
  const idbWrite = async (value) => {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(DB_STORE, "readwrite");
      tx.objectStore(DB_STORE).put(value, "state");
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  };

  let state = null;
  let statePromise = null;
  const loadState = async () => {
    if (state) return state;
    if (!statePromise) {
      statePromise = (async () => {
        let loaded = null;
        try {
          loaded = await idbRead();
        } catch (err) {
          try {
            const raw = window.localStorage.getItem(LOCAL_KEY);
            if (raw) loaded = JSON.parse(raw);
          } catch (err2) { /* ignore */ }
        }
        if (!loaded || !Array.isArray(loaded.groups)) loaded = { groups: [] };
        state = loaded;
        return state;
      })();
    }
    return statePromise;
  };
  const persist = async () => {
    await loadState();
    try {
      await idbWrite(state);
    } catch (err) {
      try { window.localStorage.setItem(LOCAL_KEY, JSON.stringify(state)); } catch (err2) { /* ignore */ }
    }
  };

  // ---------- shared helpers -------------------------------------------
  const filterLayouts = (items, params) => {
    const style = params.get("style");
    const bt = params.get("buildingType");
    const flRaw = params.get("floors");
    const fl = flRaw !== null && flRaw !== "" ? Number(flRaw) : null;
    return items.filter((it) => {
      if (bt && it.buildingType !== bt) return false;
      if (fl !== null && !Number.isNaN(fl) && it.floors !== fl) return false;
      if (style) {
        const pub = it.publishedStyles;
        if (Array.isArray(pub) && pub.length) {
          if (!pub.includes(style) && it.defaultStyle !== style) return false;
        } else if (it.defaultStyle !== style) {
          return false;
        }
      }
      return true;
    });
  };
  const filterEffects = (items, params) => {
    const style = params.get("style");
    const bt = params.get("buildingType");
    const flRaw = params.get("floors");
    const fl = flRaw !== null && flRaw !== "" ? Number(flRaw) : null;
    return items.filter((it) => {
      if (style && it.style !== style) return false;
      if (bt && it.buildingType !== bt) return false;
      if (fl !== null && !Number.isNaN(fl) && it.floors !== fl) return false;
      return true;
    });
  };
  const paginate = (items, params) => {
    let page = 1;
    let pageSize = 20;
    const p = Number(params.get("page"));
    const s = Number(params.get("pageSize"));
    if (Number.isFinite(p) && p >= 1) page = Math.floor(p);
    if (Number.isFinite(s) && s >= 1) pageSize = Math.min(100, Math.floor(s));
    const total = items.length;
    const start = (page - 1) * pageSize;
    return { items: items.slice(start, start + pageSize), total, page, pageSize };
  };
  const filterGroups = (items, params) => {
    const status = params.get("customerStatus") || "all";
    const scope = params.get("scope") || "";
    const q = (params.get("q") || "").trim().toLowerCase();
    const out = [];
    for (const g of items) {
      const c = g.customer;
      if (status === "anonymous" && c) continue;
      if (status === "registered" && !c) continue;
      if (scope === "personal" && g.storeId) continue;
      if (scope === "store" && !g.storeId) continue;
      if (q && !(g.name || "").toLowerCase().includes(q)) continue;
      out.push(g);
    }
    out.sort((a, b) => String(b.updatedAt || "").localeCompare(String(a.updatedAt || "")));
    return out;
  };

  const findGroup = (s, gid) => s.groups.find((g) => g.id === gid) || null;
  const findScheme = (s, sid) => {
    for (const g of s.groups) {
      const sc = (g.schemes || []).find((x) => x.id === sid);
      if (sc) return { group: g, scheme: sc };
    }
    return { group: null, scheme: null };
  };
  const nextSchemeName = (group) => {
    const schemes = group.schemes || [];
    let max = schemes.length;
    for (const sc of schemes) {
      const name = String(sc.name || "").trim();
      const m = /^方案(\d+)$/.exec(name);
      if (m) max = Math.max(max, Number(m[1]));
    }
    return "方案" + (max + 1);
  };
  const layoutFallbackPreview = (s, ctx) => {
    const brief = s.brief || {};
    const template = brief.template || s.template || (s.config && s.config.layoutId);
    const map = ctx && ctx.images ? ctx.images : {};
    return (template && map[template]) || "/assets/brand-og.webp";
  };
  const attachPreview = (s, ctx) => {
    if (!s.previewUrl) s.previewUrl = layoutFallbackPreview(s, ctx);
    return s;
  };
  const groupSummary = (g, ctx) => {
    const out = {};
    for (const k of Object.keys(g)) if (k !== "schemes") out[k] = g[k];
    out.schemeCount = (g.schemes || []).length;
    if (!out.latestSchemeId && (g.schemes || []).length) out.latestSchemeId = g.schemes[g.schemes.length - 1].id;
    const latest = (g.schemes || []).find((x) => x.id === out.latestSchemeId) || (g.schemes || [])[(g.schemes || []).length - 1];
    if (latest && !out.previewUrl) out.previewUrl = attachPreview(latest, ctx).previewUrl;
    return out;
  };
  const studioProject = (group, scheme, ctx) => {
    const p = clone(scheme);
    p.projectGroupId = group.id;
    p.projectGroupName = group.name;
    p.customer = scheme.customer !== undefined ? scheme.customer : group.customer;
    p.configVersion = scheme.configVersion || 1;
    p.renders = scheme.renders || [];
    p.permissions = { canEdit: true, canAddScheme: true, canManage: true };
    if (!p.createdAt) p.createdAt = nowIso();
    if (!p.updatedAt) p.updatedAt = nowIso();
    attachPreview(p, ctx);
    return p;
  };
  const buildScheme = (gid, body, customer, now, ctx) => {
    const stamp = now || nowIso();
    const scheme = {
      id: body.id || uid(),
      projectGroupId: gid,
      name: body.name || "方案1",
      brief: body.brief,
      config: body.config,
      structureType: body.structureType,
      customer,
      configVersion: 1,
      renders: [],
      createdAt: stamp,
      updatedAt: stamp,
      permissions: { canEdit: true }
    };
    return attachPreview(scheme, ctx);
  };
  const createGroup = (body, ctx) => {
    const first = body.firstScheme || {};
    const customer = body.customer;
    const user = (ctx.session && ctx.session.user) || {};
    const now = nowIso();
    const gid = uid();
    const scheme = buildScheme(gid, first, customer, now, ctx);
    const group = {
      id: gid,
      name: body.name || first.name || "未命名项目",
      customer,
      storeId: null,
      storeName: null,
      createdBy: { id: user.id, name: user.name || user.phone, phone: user.phone },
      createdAt: now,
      updatedAt: now,
      schemes: [scheme],
      latestSchemeId: scheme.id,
      permissions: { canEdit: true, canAddScheme: true, canCreateSchemeFromLayoutId: true, canManage: true }
    };
    return { group, scheme };
  };
  const applySchemeUpdate = (group, scheme, body) => {
    const cur = Number(scheme.configVersion || 1);
    let incoming = body.configVersion;
    if (incoming !== undefined && incoming !== null) {
      incoming = Number(incoming);
      if (!Number.isFinite(incoming)) incoming = undefined;
    }
    if (incoming !== undefined && incoming !== cur) {
      const err = new Error("方案已更新，请刷新后重试");
      err.httpStatus = 409;
      err.code = "CONFIG_VERSION_CONFLICT";
      err.payload = { error: err.message, code: err.code, currentConfigVersion: cur };
      throw err;
    }
    if (body.name) scheme.name = body.name;
    if ("customer" in body) scheme.customer = body.customer;
    if ("structureType" in body) scheme.structureType = body.structureType;
    if ("brief" in body) scheme.brief = body.brief;
    if ("config" in body && body.config != null) {
      scheme.config = body.config;
      scheme.configVersion = cur + 1;
    }
    const now = nowIso();
    scheme.updatedAt = now;
    group.updatedAt = now;
    return null;
  };

  const readJsonBody = async (input, init) => {
    try {
      if (init && init.body != null) {
        if (typeof init.body === "string") return JSON.parse(init.body || "{}");
        if (input instanceof Request) {
          return await input.clone().json();
        }
        if (init.body instanceof Blob) return JSON.parse((await init.body.text()) || "{}");
      }
      if (input instanceof Request) return await input.clone().json();
    } catch (err) { /* ignore */ }
    return {};
  };
  const readBlobBody = async (input, init) => {
    try {
      if (init && init.body instanceof Blob) return init.body;
      if (input instanceof Request) return await input.clone().blob();
    } catch (err) { /* ignore */ }
    return null;
  };
  const blobToDataUrl = (blob) => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => resolve(typeof reader.result === "string" ? reader.result : "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });

  // ---------- static catalog -------------------------------------------
  const catalog = {
    layouts: () => getStatic("/static-api/catalog/facade-layouts.json"),
    effects: () => getStatic("/static-api/catalog/facade-effects.json"),
    layoutDetail: (id) => getStatic("/static-api/catalog/facade-layout-details/" + encodeURIComponent(id) + ".json"),
    effectDetail: (id) => getStatic("/static-api/catalog/facade-effects/" + encodeURIComponent(id) + ".json"),
    effectLayouts: (id) => getStatic("/static-api/catalog/effect-layouts/" + encodeURIComponent(id) + ".json"),
    effectLayoutDetail: (eid, lid) => getStatic("/static-api/catalog/effect-layout-details/" + encodeURIComponent(eid) + "/" + encodeURIComponent(lid) + ".json")
  };

  const notFoundError = async (path) => error(404, "接口不存在", "NOT_FOUND");

  const api = async (request, init, url, method) => {
    const path = decodeURIComponent(url.pathname);
    const methodName = method.toUpperCase();
    const ctx = await boot();
    const params = url.searchParams;

    // ---- simple read-only API snapshots ----
    const simple = {
      "/api/site-seo": "/static-api/api/site-seo.json",
      "/api/site-settings": "/static-api/api/site-settings.json",
      "/api/home-recommendations": "/static-api/api/home-recommendations.json",
      "/api/regions": "/static-api/api/regions.json",
      "/api/auth/get-session": "/static-api/api/session.json",
      "/api/me/service": "/static-api/api/me-service.json",
      "/api/me/credits": "/static-api/api/me-credits.json",
      "/api/me/credits/ledger": "/static-api/api/credits-ledger.json",
      "/api/me/service/export": "/static-api/api/me-service-export.json"
    };
    if (methodName === "GET" && simple[path]) {
      return json(await getStatic(simple[path]));
    }

    if (path.startsWith("/api/agreements/") && methodName === "GET") {
      const type = path.split("/api/agreements/")[1].split("/")[0];
      const name = type === "privacy" ? "agreement-privacy.json" : type === "user" ? "agreement-user.json" : "agreement-" + type + ".json";
      try { return json(await getStatic("/static-api/api/" + name)); } catch (err) { return notFoundError(path); }
    }

    // ---- static images (if requested through fetch) ----
    if (path.startsWith("/api/facade-effect-images/") && methodName === "GET") {
      const id = path.split("/api/facade-effect-images/")[1].split("/")[0];
      const ext = ctx.exts[id];
      if (!ext) return error(404, "not found", "NOT_FOUND");
      return nativeFetch("/facade-images/" + encodeURIComponent(id) + "." + ext);
    }

    // ---- catalog ----
    if (methodName === "GET" && path === "/api/facade-layouts") {
      const items = filterLayouts(await catalog.layouts(), params);
      return json(paginate(items, params));
    }
    if (methodName === "GET" && path.startsWith("/api/facade-layouts/")) {
      const id = path.split("/api/facade-layouts/")[1].split("/")[0];
      try { return json(await catalog.layoutDetail(id)); } catch (err) { return error(404, "布局已不存在", "NOT_FOUND"); }
    }
    if (methodName === "GET" && path === "/api/facade-effects") {
      const items = filterEffects(await catalog.effects(), params);
      return json(paginate(items, params));
    }
    if (methodName === "GET" && path.startsWith("/api/facade-effects/")) {
      const rest = path.split("/api/facade-effects/")[1].split("/").filter(Boolean);
      const eid = rest[0];
      if (rest[1] === "layouts") {
        if (rest[2]) {
          try { return json(await catalog.effectLayoutDetail(eid, rest[2])); } catch (err) { return error(404, "布局已不存在", "NOT_FOUND"); }
        }
        try {
          const file = await catalog.effectLayouts(eid);
          const items = Array.isArray(file.items) ? file.items : [];
          return json(paginate(items, params));
        } catch (err) { return error(404, "not found", "NOT_FOUND"); }
      }
      if (rest.length === 1) {
        try { return json(await catalog.effectDetail(eid)); } catch (err) { return error(404, "not found", "NOT_FOUND"); }
      }
      return notFoundError(path);
    }

    // ---- project/scheme state ----
    if (path === "/api/projects" && methodName === "GET") {
      try { return json(await getStatic("/static-api/api/projects.json")); } catch (err) { return json([]); }
    }
    if (path === "/api/project-groups" && methodName === "GET") {
      const s = await loadState();
      const items = filterGroups(s.groups, params);
      return json(paginate(items.map((g) => groupSummary(g, ctx)), params));
    }
    if (path.startsWith("/api/project-groups/")) {
      const rest = path.split("/api/project-groups/")[1].split("/").filter(Boolean);
      const gid = rest[0];
      const s = await loadState();
      const group = findGroup(s, gid);
      if (!group) return error(404, "项目不存在", "NOT_FOUND");
      if (methodName === "GET") {
        if (rest.length === 1) return json(groupSummary(group, ctx));
        if (rest[1] === "schemes") {
          if (rest.length === 2) return json(paginate(group.schemes || [], params));
          const scheme = (group.schemes || []).find((x) => x.id === rest[2]);
          if (!scheme) return error(404, "方案不存在", "NOT_FOUND");
          return json(attachPreview(clone(scheme), ctx));
        }
        return notFoundError(path);
      }
      if (methodName === "POST") {
        const body = await readJsonBody(request, init);
        if (rest.length === 2 && rest[1] === "schemes") {
          const now = nowIso();
          const scheme = buildScheme(gid, body, group.customer, now, ctx);
          group.schemes = group.schemes || [];
          group.schemes.push(scheme);
          group.latestSchemeId = scheme.id;
          group.updatedAt = now;
          await persist();
          return json(attachPreview(clone(scheme), ctx));
        }
        if (rest.length === 3 && rest[1] === "schemes" && rest[2] === "from-layout") {
          const lid = body.layoutId;
          let detail = null;
          try { detail = await catalog.layoutDetail(lid); } catch (err) { /* missing */ }
          if (!detail) return error(404, "布局不存在", "FACADE_LAYOUT_NOT_FOUND");
          let template = detail.templateJson;
          if (typeof template === "string") {
            try { template = JSON.parse(template); } catch (err) { template = null; }
          }
          const cfg = (template && template.config) || {};
          const st = body.structureType || (detail.structureTypes || ["brick_concrete"])[0];
          const now = nowIso();
          const scheme = buildScheme(gid, { name: nextSchemeName(group), brief: cfg.brief, config: cfg, structureType: st }, group.customer, now, ctx);
          scheme.template = lid;
          scheme.previewUrl = layoutFallbackPreview(scheme, ctx);
          group.schemes = group.schemes || [];
          group.schemes.push(scheme);
          group.latestSchemeId = scheme.id;
          group.updatedAt = now;
          await persist();
          return json(attachPreview(clone(scheme), ctx));
        }
        if (rest.length >= 4 && rest[1] === "schemes" && rest[3] === "duplicate") {
          const scheme = (group.schemes || []).find((x) => x.id === rest[2]);
          if (!scheme) return error(404, "方案不存在", "NOT_FOUND");
          const now = nowIso();
          const dup = buildScheme(gid, {
            name: body.name || nextSchemeName(group),
            brief: clone(scheme.brief),
            config: clone(scheme.config),
            structureType: scheme.structureType
          }, group.customer, now, ctx);
          group.schemes.push(dup);
          group.latestSchemeId = dup.id;
          group.updatedAt = now;
          await persist();
          return json(dup);
        }
        if (rest.length >= 4 && rest[1] === "schemes" && rest[3] === "assign") {
          const scheme = (group.schemes || []).find((x) => x.id === rest[2]);
          if (!scheme) return error(404, "方案不存在", "NOT_FOUND");
          let customer = body.customer;
          if (!customer && body.newProject && typeof body.newProject === "object") customer = body.newProject.customer;
          group.customer = customer;
          scheme.customer = customer;
          const now = nowIso();
          group.updatedAt = now;
          scheme.updatedAt = now;
          await persist();
          return json({ project: groupSummary(group, ctx) });
        }
        return notFoundError(path);
      }
      if (methodName === "PATCH") {
        const body = await readJsonBody(request, init);
        if (rest.length === 1) {
          if (body.name) group.name = body.name;
          if ("customer" in body) group.customer = body.customer;
          group.updatedAt = nowIso();
          await persist();
          return json(groupSummary(group, ctx));
        }
        if (rest.length >= 3 && rest[1] === "schemes") {
          const scheme = (group.schemes || []).find((x) => x.id === rest[2]);
          if (!scheme) return error(404, "方案不存在", "NOT_FOUND");
          try {
            applySchemeUpdate(group, scheme, body);
          } catch (err) {
            return json(err.payload || { error: err.message, code: err.code || "ERROR" }, err.httpStatus || 400);
          }
          await persist();
          return json(studioProject(group, scheme, ctx));
        }
        return notFoundError(path);
      }
      if (methodName === "DELETE") {
        if (rest.length === 1) {
          s.groups = s.groups.filter((g) => g.id !== gid);
          await persist();
          return json({ ok: true });
        }
        if (rest.length >= 3 && rest[1] === "schemes") {
          const sid = rest[2];
          group.schemes = (group.schemes || []).filter((x) => x.id !== sid);
          if (group.schemes.length) {
            if (group.latestSchemeId === sid) group.latestSchemeId = group.schemes[group.schemes.length - 1].id;
            group.updatedAt = nowIso();
          } else {
            s.groups = s.groups.filter((g) => g.id !== gid);
          }
          await persist();
          return json({ ok: true });
        }
        return notFoundError(path);
      }
      return notFoundError(path);
    }
    if (path === "/api/project-groups" && methodName === "POST") {
      const body = await readJsonBody(request, init);
      const s = await loadState();
      const { group, scheme } = createGroup(body, ctx);
      s.groups.unshift(group);
      await persist();
      const summary = groupSummary(group, ctx);
      return json({ scheme, project: summary, projectGroup: summary });
    }
    if (path === "/api/projects" && methodName === "POST") {
      const body = await readJsonBody(request, init);
      const s = await loadState();
      const payload = Object.assign({}, body);
      payload.firstScheme = {
        name: payload.name || "方案1",
        brief: payload.brief,
        config: payload.config,
        structureType: payload.structureType
      };
      payload.customer = body.customer;
      const { group, scheme } = createGroup(payload, ctx);
      if (body.name && !body.customer) group.name = body.name;
      s.groups.unshift(group);
      await persist();
      return json(studioProject(group, scheme, ctx));
    }
    if (path.startsWith("/api/projects/")) {
      const rest = path.split("/api/projects/")[1].split("/").filter(Boolean);
      const sid = rest[0];
      const s = await loadState();
      const { group, scheme } = findScheme(s, sid);
      if (!scheme) return error(404, "项目不存在", "NOT_FOUND");
      if (methodName === "GET") {
        if (rest[1] === "preview") {
          const preview = await previewResponse(scheme, group, ctx);
          if (preview) return preview;
          return error(404, "封面不存在", "NOT_FOUND");
        }
        return json(studioProject(group, scheme, ctx));
      }
      if (methodName === "PUT" && rest[1] === "preview") {
        const blob = await readBlobBody(request, init);
        if (blob) {
          try {
            scheme.previewUrl = await blobToDataUrl(blob);
          } catch (err) { /* keep fallback */ }
        }
        scheme.updatedAt = nowIso();
        group.updatedAt = scheme.updatedAt;
        await persist();
        return json({ ok: true, url: scheme.previewUrl });
      }
      if (methodName === "PATCH") {
        const body = await readJsonBody(request, init);
        try {
          applySchemeUpdate(group, scheme, body);
        } catch (err) {
          return json(err.payload || { error: err.message, code: err.code || "ERROR" }, err.httpStatus || 400);
        }
        await persist();
        return json(studioProject(group, scheme, ctx));
      }
      if (methodName === "DELETE") {
        group.schemes = (group.schemes || []).filter((x) => x.id !== sid);
        if (group.schemes.length) {
          if (group.latestSchemeId === sid) group.latestSchemeId = group.schemes[group.schemes.length - 1].id;
          group.updatedAt = nowIso();
        } else {
          s.groups = s.groups.filter((g) => g.id !== group.id);
        }
        await persist();
        return json({ ok: true });
      }
      if (methodName === "POST" && rest[1] === "duplicate") {
        const body = await readJsonBody(request, init);
        const now = nowIso();
        const dup = buildScheme(group.id, {
          name: body.name || nextSchemeName(group),
          brief: clone(body.brief !== undefined ? body.brief : scheme.brief),
          config: clone(body.config !== undefined ? body.config : scheme.config),
          structureType: body.structureType || scheme.structureType
        }, body.customer !== undefined ? body.customer : (scheme.customer !== undefined ? scheme.customer : group.customer), now, ctx);
        group.schemes.push(dup);
        group.latestSchemeId = dup.id;
        group.updatedAt = now;
        await persist();
        return json(studioProject(group, dup, ctx));
      }
      return notFoundError(path);
    }
    if (path.startsWith("/api/studio/projects/") && methodName === "GET") {
      const sid = path.split("/api/studio/projects/")[1].split("/")[0];
      const s = await loadState();
      const { group, scheme } = findScheme(s, sid);
      if (!scheme) return error(404, "项目不存在", "NOT_FOUND");
      return json(studioProject(group, scheme, ctx));
    }
    if (path === "/api/me/service/event" && methodName === "POST") return json({ ok: true });

    return notFoundError(path);
  };

  const previewResponse = async (scheme, group, ctx) => {
    let url = scheme.previewUrl;
    if (!url) url = layoutFallbackPreview(scheme, ctx);
    if (url.startsWith("data:")) {
      const [meta, data] = url.split(",", 2);
      const mime = /data:([^;]+)/.exec(meta);
      const binary = atob(data || "");
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      return new Response(bytes, { status: 200, headers: { "Content-Type": (mime && mime[1]) || "image/png" } });
    }
    return nativeFetch(url, { cache: "no-store" });
  };

  const originalFetch = window.fetch;
  window.fetch = async function realmFetch(input, init) {
    let url;
    try {
      if (input instanceof Request) url = new URL(input.url, window.location.href);
      else url = new URL(String(input), window.location.href);
    } catch (err) {
      return originalFetch(input, init);
    }
    const method = (init && init.method) || (input instanceof Request ? input.method : "GET") || "GET";
    if (url.origin !== window.location.origin || !url.pathname.startsWith("/api/")) {
      return originalFetch(input, init);
    }
    try {
      return await api(input, init, url, method);
    } catch (err) {
      console.error("[HomeRealm static API]", err);
      return json({ error: err && err.message ? err.message : "本地数据服务异常", code: err && err.code ? err.code : "STATIC_API_ERROR" }, err && err.httpStatus ? err.httpStatus : 500);
    }
  };

  // Expose a small diagnostics surface for the open-source build.
  window.HomeRealmStatic = {
    version: "1.0",
    resetLocalData: async () => {
      state = { groups: [] };
      statePromise = null;
      try { await idbWrite(state); } catch (err) { /* ignore */ }
      try { window.localStorage.removeItem(LOCAL_KEY); } catch (err) { /* ignore */ }
    }
  };
})();
