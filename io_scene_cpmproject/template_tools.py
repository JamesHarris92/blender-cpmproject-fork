"""CPM template loading and typed argument editing.

External data is fetched off Blender's main thread. Blender datablocks and scene
properties are only touched by the timer callback on the main thread.
"""
import bpy
import json
import hashlib
import os
import queue
import threading
import time
import urllib.request
import urllib.parse
import re
from bpy.types import Operator, Panel
from bpy.props import StringProperty

_MAX_BYTES = 4 * 1024 * 1024
_TIMEOUT = 12
_CACHE_TTL = 24 * 60 * 60
_CACHE = {}
_RESULTS = queue.Queue()
_ACTIVE = {}
_ALLOWED = {"COLOR", "TEX", "FLOAT1", "FLOAT2", "ANGLE", "BOOL"}


def _resolve_template_link(value):
    """Resolve CPM 0.6.28 link protocols using the upstream loader URL rules."""
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("Enter a CPM template link")
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme in {"git", "gh", "p", "pb", "ms"}:
        loader, path = parsed.scheme, raw.split(":", 1)[1].lstrip("/")
        if any(ch in path for ch in ("?", "#", "\\", "%")) or any(ord(ch)<32 for ch in path):
            raise ValueError("Malformed CPM template resource path")
        parts = path.split("/")
        if not path or any(part in {"", ".", ".."} for part in parts):
            raise ValueError("Malformed CPM template resource path")
        if loader == "git":
            if len(parts) != 2 or not re.fullmatch(r"[A-Za-z0-9_-]+",parts[0]) or not re.fullmatch(r"[A-Za-z0-9_]+",parts[1]):
                raise ValueError("git: links require a valid GitHub username and Gist ID")
            return "https://gist.githubusercontent.com/{}/raw".format(path)
        if loader == "gh":
            if len(parts) < 4 or not re.fullmatch(r"[A-Za-z0-9_-]+",parts[0]) or not re.fullmatch(r"[A-Za-z0-9_-]+",parts[1]):
                raise ValueError("gh: links require owner/repository/branch/path")
            if not re.fullmatch(r"[A-Za-z0-9_/-]+",parts[2]) or not all(re.fullmatch(r"[A-Za-z0-9_./-]+",p) for p in parts[3:]):
                raise ValueError("Malformed GitHub repository template path")
            return "https://raw.githubusercontent.com/" + path
        if loader == "p":
            if len(parts) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]+",parts[0]):
                raise ValueError("p: links require a valid CPM Paste ID")
            return "https://paste.tom5454.com/raw/" + parts[0]
        if loader == "pb":
            if len(parts) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]+",parts[0]):
                raise ValueError("pb: links require a valid Pastebin ID")
            return "https://pastebin.com/raw/" + parts[0]
        if not all(re.fullmatch(r"[A-Za-z0-9._/-]+",p) for p in parts):
            raise ValueError("Malformed CPM Models CDN path")
        return "https://cdn-cpmmodels.tom5454.com/content/" + path
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Template links must use HTTPS or a CPM git:/gh:/p:/pb:/ms: link")
    if parsed.port not in (None, 443):
        raise ValueError("Template links may not specify a non-standard HTTPS port")
    return urllib.parse.urlunsplit(parsed)

def _url(value):
    return _resolve_template_link(value)


def _validate_template(data):
    if not isinstance(data, dict):
        raise ValueError("Template root must be a JSON object")
    if not isinstance(data.get("cubes"), list):
        raise ValueError("Template must contain a cubes list")
    args = data.get("args", [])
    if not isinstance(args, list):
        raise ValueError("Template args must be a list")
    seen = set()
    for arg in args:
        if not isinstance(arg, dict):
            raise ValueError("Template arguments must be objects")
        name = arg.get("name")
        kind = str(arg.get("type", "")).upper()
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError("Template argument names must be unique non-empty strings")
        if kind not in _ALLOWED:
            raise ValueError("Unsupported CPM template argument type: " + kind)
        if not isinstance(arg.get("data", {}), dict):
            raise ValueError("Template argument data must be an object")
        seen.add(name)
    for cube in data["cubes"]:
        if not isinstance(cube, dict):
            raise ValueError("Template cube entries must be objects")
    roots = data.get("roots", {})
    if roots is not None and not isinstance(roots, dict):
        raise ValueError("Template roots must be an object")
    return data


def _fetch_worker(token, link, cache_dir):
    try:
        url = _url(link)
        now = time.time()
        cached = _CACHE.get(link)
        if cached and now - cached[0] < _CACHE_TTL:
            _RESULTS.put((token, url, cached[1], None))
            return
        digest = hashlib.sha256(link.encode("utf-8")).hexdigest()
        cache_path = os.path.join(cache_dir, digest + ".json") if cache_dir else ""
        if cache_path and os.path.isfile(cache_path):
            try:
                if now - os.path.getmtime(cache_path) < _CACHE_TTL:
                    with open(cache_path, "r", encoding="utf-8") as handle:
                        payload = handle.read()
                    data = _validate_template(json.loads(payload))
                    _CACHE[link] = (now, data)
                    _RESULTS.put((token, link, data, None))
                    return
            except (OSError, ValueError, TypeError):
                pass
        request = urllib.request.Request(url, headers={"User-Agent": "Blender-CPMProject/Batch10"})
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
            final_url = response.geturl()
            if urllib.parse.urlparse(final_url).scheme != "https":
                raise ValueError("Template redirect left HTTPS; request blocked")
            payload = response.read(_MAX_BYTES + 1)
        if len(payload) > _MAX_BYTES:
            raise ValueError("Template exceeds the 4 MiB download limit")
        data = _validate_template(json.loads(payload.decode("utf-8")))
        _CACHE[link] = (now, data)
        if cache_path:
            try:
                os.makedirs(cache_dir, exist_ok=True)
                temp_path = cache_path + ".tmp"
                with open(temp_path, "w", encoding="utf-8") as handle:
                    json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
                os.replace(temp_path, cache_path)
            except OSError:
                pass
        _RESULTS.put((token, link, data, None))
    except Exception as exc:
        _RESULTS.put((token, link, None, str(exc)))


def _arg_key(url, name):
    return "cpm_tplarg_" + hashlib.sha256((url + "\0" + name).encode("utf-8")).hexdigest()[:20]


def _arg_default(arg):
    kind = str(arg.get("type", "")).upper()
    data = arg.get("data", {})
    if kind == "BOOL":
        return bool(data.get("default", data.get("value", False)))
    if kind in {"FLOAT1", "FLOAT2", "ANGLE"}:
        value = data.get("default", data.get("value", 0.0))
        return float(value) if isinstance(value, (int, float)) else 0.0
    if kind == "COLOR":
        value = data.get("default", data.get("value", "ffffff"))
        return str(value).lstrip("#")
    if kind == "TEX":
        return {"u": int(data.get("u", 0)), "v": int(data.get("v", 0)),
                "ts": int(data.get("ts", 0))}
    return None


def _arg_storage_default(arg):
    value = _arg_default(arg)
    return value if str(arg.get("type", "")).upper() == "TEX" else {"value": value}


def _store_loaded(scene, url, data):
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    text_name = "CPM_TEMPLATE_" + digest
    block = bpy.data.texts.get(text_name) or bpy.data.texts.new(text_name)
    block.clear()
    block.write(json.dumps(data, ensure_ascii=False, indent=2))
    mapping = json.loads(scene.get("cpm_template_loaded", "{}"))
    mapping[url] = text_name
    scene["cpm_template_loaded"] = json.dumps(mapping, separators=(",", ":"))
    scene["cpm_template_selected"] = url
    values = json.loads(scene.get("cpm_template_argument_values", "{}"))
    url_values = values.setdefault(url, {})
    for arg in data.get("args", []):
        url_values.setdefault(arg["name"], _arg_storage_default(arg))
    if data.get("texture"):
        url_values.setdefault("__tex", {"u": 0, "v": 0, "ts": 0})
    scene["cpm_template_argument_values"] = json.dumps(values, separators=(",", ":"))
    templates = json.loads(scene.get("cpm_templates", "[]"))
    if not any(isinstance(item, dict) and item.get("link") == url for item in templates):
        templates.append({"link": url, "data": url_values})
    scene["cpm_templates"] = json.dumps(templates, separators=(",", ":"))
    scene["cpm_template_status"] = "Loaded " + str(data.get("name", url))


def _poll_results():
    try:
        while True:
            token, url, data, error = _RESULTS.get_nowait()
            if token not in _ACTIVE:
                continue
            scene = bpy.context.scene
            _ACTIVE.pop(token, None)
            if error:
                scene["cpm_template_status"] = "Load failed: " + error[:400]
            else:
                try:
                    _store_loaded(scene, url, data)
                except Exception as exc:
                    scene["cpm_template_status"] = "Template rejected: " + str(exc)[:400]
    except queue.Empty:
        pass
    return 0.25 if _ACTIVE else None


class CPMTemplateLoad(Operator):
    bl_idname = "minecraft.load_cpm_template"
    bl_label = "Load External Template"
    bl_options = {"REGISTER"}

    url: StringProperty(name="CPM link or HTTPS URL", maxlen=2048)

    def invoke(self, context, event):
        self.url = context.scene.get("cpm_template_url", "")
        return context.window_manager.invoke_props_dialog(self, width=520)

    def draw(self, context):
        self.layout.prop(self, "url")

    def execute(self, context):
        try:
            link = str(self.url or "").strip()
            _url(link)
            cache_dir = bpy.utils.user_resource("CONFIG", path="cpmproject/template-cache", create=True)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        context.scene["cpm_template_url"] = link
        context.scene["cpm_template_status"] = "Loading template…"
        token = hashlib.sha256((link + str(time.time_ns())).encode("utf-8")).hexdigest()
        _ACTIVE[token] = link
        threading.Thread(target=_fetch_worker, args=(token, link, cache_dir), daemon=True).start()
        if not bpy.app.timers.is_registered(_poll_results):
            bpy.app.timers.register(_poll_results, first_interval=0.25)
        return {"FINISHED"}


class CPMTemplateCancelLoad(Operator):
    bl_idname = "minecraft.cancel_cpm_template_load"
    bl_label = "Cancel Template Load"

    def execute(self, context):
        _ACTIVE.clear()
        context.scene["cpm_template_status"] = "Load cancelled"
        return {"FINISHED"}


class CPMTemplateSaveArguments(Operator):
    bl_idname = "minecraft.save_cpm_template_arguments"
    bl_label = "Save Template Arguments"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        url = scene.get("cpm_template_selected", "")
        try:
            mapping = json.loads(scene.get("cpm_template_loaded", "{}"))
            block = bpy.data.texts.get(mapping.get(url, ""))
            if block is None:
                raise ValueError("Select a loaded template first")
            data = json.loads(block.as_string())
            values = json.loads(scene.get("cpm_template_argument_values", "{}"))
            target = values.setdefault(url, {})
            for arg in data.get("args", []):
                name, kind = arg["name"], str(arg["type"]).upper()
                key = _arg_key(url, name)
                if kind == "TEX":
                    target[name] = {axis: int(scene.get(key + "_" + axis, 0))
                                    for axis in ("u", "v", "ts")}
                elif kind == "BOOL":
                    target[name] = {"value": bool(scene.get(key, False))}
                elif kind in {"FLOAT1", "FLOAT2", "ANGLE"}:
                    target[name] = {"value": float(scene.get(key, 0.0))}
                elif kind == "COLOR":
                    target[name] = {"value": str(scene.get(key, "ffffff")).lstrip("#")}
            if data.get("texture"):
                key = _arg_key(url, "__tex")
                target["__tex"] = {axis: int(scene.get(key + "_" + axis, 0)) for axis in ("u", "v", "ts")}
            scene["cpm_template_argument_values"] = json.dumps(values, separators=(",", ":"))
            templates = json.loads(scene.get("cpm_templates", "[]"))
            entry = next((item for item in templates if isinstance(item, dict) and item.get("link") == url), None)
            if entry is None:
                entry = {"link": url, "data": {}}
                templates.append(entry)
            entry["data"] = target
            scene["cpm_templates"] = json.dumps(templates, separators=(",", ":"))
            scene["cpm_template_status"] = "Argument values saved"
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class CPMTemplatePanel(Panel):
    bl_label = "Templates"
    bl_idname = "VIEW3D_PT_cpmproject_templates"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_model"

    def draw(self, context):
        layout, scene = self.layout, context.scene
        if "cpm_template_url" not in scene:
            scene["cpm_template_url"] = ""
        layout.prop(scene, '["cpm_template_url"]', text="Template URL")
        layout.operator(CPMTemplateLoad.bl_idname, icon="IMPORT")
        layout.operator("minecraft.new_cpm_template", icon="ADD")
        layout.operator("minecraft.convert_cpm_selection_to_template", icon="FILE_NEW")
        layout.operator("minecraft.convert_cpm_template_to_model", icon="OUTLINER_OB_MESH")
        layout.operator(CPMTemplateCancelLoad.bl_idname, text="Cancel Load", icon="CANCEL")
        status = scene.get("cpm_template_status", "No template loaded")
        layout.label(text=str(status)[:90])
        try:
            mapping = json.loads(scene.get("cpm_template_loaded", "{}"))
            url = scene.get("cpm_template_selected", "")
            block = bpy.data.texts.get(mapping.get(url, ""))
            if block is None:
                return
            data = json.loads(block.as_string())
            layout.label(text=str(data.get("name", "Unnamed template")))
            layout.label(text="Source: " + url[:70])
            values = json.loads(scene.get("cpm_template_argument_values", "{}")).get(url, {})
            for arg in data.get("args", []):
                name, kind = arg["name"], str(arg["type"]).upper()
                key = _arg_key(url, name)
                default = _arg_default(arg)
                stored = values.get(name, _arg_storage_default(arg))
                value = stored if kind == "TEX" else (
                    stored.get("value", default) if isinstance(stored, dict) else default)
                if kind == "TEX":
                    layout.label(text=name + " (texture region)")
                    for axis in ("u", "v", "ts"):
                        prop = key + "_" + axis
                        if prop not in scene:
                            scene[prop] = int(value.get(axis, 0))
                        layout.prop(scene, '["' + prop + '"]', text=axis.upper())
                else:
                    if key not in scene:
                        scene[key] = value
                    layout.prop(scene, '["' + key + '"]', text=name)
            if data.get("texture"):
                layout.label(text="Template texture mapping")
                key = _arg_key(url, "__tex")
                value = values.get("__tex", {"u": 0, "v": 0, "ts": 0})
                for axis in ("u", "v", "ts"):
                    prop = key + "_" + axis
                    if prop not in scene:
                        scene[prop] = int(value.get(axis, 0))
                    layout.prop(scene, '["' + prop + '"]', text=axis.upper())
            layout.operator(CPMTemplateSaveArguments.bl_idname, icon="FILE_TICK")
            layout.label(text="Typed values are stored with the project template entry.")
        except (TypeError, ValueError, KeyError) as exc:
            layout.label(text="Template data error: " + str(exc)[:80], icon="ERROR")


_CLASSES = (CPMTemplateLoad, CPMTemplateCancelLoad, CPMTemplateSaveArguments, CPMTemplatePanel)


def register():
    # Blender invokes add-on registration with restricted data access. Scene
    # defaults are initialized lazily by the panel/operators, not by iterating
    # bpy.data.scenes during registration.
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    _ACTIVE.clear()
    if bpy.app.timers.is_registered(_poll_results):
        bpy.app.timers.unregister(_poll_results)
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
