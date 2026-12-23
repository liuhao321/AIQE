// apps/aiqe-web-record/aiqe_web_record/assets/snap_button.js
// v5: 面板 = 录制控制台（采集 / 授权 AI 采集 / 结束录制）
//
// v4 的事件模型保留：被测系统普遍有「点击弹窗以外的地方 → 关闭弹窗」的逻辑
// （document 级监听器）。我们的采集面板挂在页面顶层，点它 = 点弹窗外 →
// 弹窗先被关掉，等截图时页面已经变了。所以仍然在 window 的**捕获阶段**
// 拦下面板内的事件：
//   - stopImmediatePropagation：被测系统根本收不到这次点击 → 弹窗保持打开
//   - 手动做被截断的动作（聚焦输入框 / 拖面板 / 触发 SNAP / 授权 / 结束）
//
// v5 新增：
//   - 「授权 AI 采集」：用户点一下，外部命令（AI 的 snapshot / web-cli start）
//     才被允许采集。没授权时 AI 的采集会被 CLI 层拒绝（reason=not authorized）。
//   - 「结束录制」：点一下就关浏览器、结束录制进程、回收会话。
(function () {
  var PANEL_ID = "__aiqe_panel__";
  var BTN_ID = "__aiqe_snap_btn__";
  var AUTH_BTN_ID = "__aiqe_auth_btn__";
  var STOP_BTN_ID = "__aiqe_stop_btn__";
  var AUTH_STATE_ID = "__aiqe_auth_state__";
  var INPUT_MODULE = "__aiqe_inp_module__";
  var INPUT_FUNC = "__aiqe_inp_func__";
  var INPUT_DESC = "__aiqe_inp_desc__";
  var HANDLE_ID = "__aiqe_handle__";

  function build() {
    if (document.getElementById(PANEL_ID)) {
      return; // already present
    }
    if (!document.documentElement) {
      return false; // not ready yet; retry on DOMContentLoaded
    }

    var style = document.createElement("style");
    style.textContent =
      "#" + PANEL_ID + "{" +
        "position:fixed;right:18px;bottom:18px;z-index:2147483647;" +
        "background:#1f1f1f;color:#fff;border-radius:10px;" +
        "box-shadow:0 8px 24px rgba(0,0,0,.35);padding:0;" +
        "font:13px/1.4 -apple-system,Segoe UI,sans-serif;" +
        "min-width:280px;user-select:none;" +
      "}" +
      "#" + HANDLE_ID + "{" +
        "cursor:move;background:#2a2a2a;padding:6px 10px;" +
        "border-top-left-radius:10px;border-top-right-radius:10px;" +
        "font-size:11px;letter-spacing:.5px;color:#aaa;" +
        "display:flex;align-items:center;justify-content:space-between;" +
      "}" +
      "#" + PANEL_ID + " .aiqe-row{" +
        "display:flex;align-items:center;gap:6px;padding:6px 10px;" +
      "}" +
      "#" + PANEL_ID + " label{" +
        "width:36px;color:#aaa;font-size:11px;" +
      "}" +
      "#" + PANEL_ID + " input{" +
        "flex:1;background:#2a2a2a;color:#fff;border:1px solid #3a3a3a;" +
        "border-radius:4px;padding:4px 6px;font:inherit;" +
        "outline:none;" +
      "}" +
      "#" + PANEL_ID + " input:focus{" +
        "border-color:#ff4d4f;" +
      "}" +
      "#" + BTN_ID + "{" +
        "margin:6px 10px 10px;width:calc(100% - 20px);" +
        "padding:8px 12px;border:none;border-radius:6px;cursor:pointer;" +
        "background:#ff4d4f;color:#fff;font:600 14px/1 inherit;" +
        "display:block;text-align:center;" +
      "}" +
      "#" + BTN_ID + ":disabled{" +
        "background:#555;cursor:not-allowed;" +
      "}" +
      "#" + BTN_ID + "[data-state=\"done\"]" +
        "{background:#52c41a;}" +
      "#" + BTN_ID + "[data-state=\"err\"]" +
        "{background:#faad14;}" +
      "#" + PANEL_ID + " .aiqe-sep{" +
        "height:1px;background:#3a3a3a;margin:0 10px;" +
      "}" +
      "#" + AUTH_STATE_ID + "{" +
        "padding:8px 10px 4px;font-size:11px;color:#aaa;line-height:1.5;" +
      "}" +
      "#" + AUTH_STATE_ID + "[data-auth=\"on\"]{color:#7ee787;}" +
      "#" + AUTH_BTN_ID + "{" +
        "margin:4px 10px 8px;width:calc(100% - 20px);" +
        "padding:6px 12px;border:1px solid #3a3a3a;border-radius:6px;" +
        "cursor:pointer;background:#2a2a2a;color:#fff;font:500 12px/1 inherit;" +
        "display:block;text-align:center;" +
      "}" +
      "#" + AUTH_BTN_ID + "[data-auth=\"on\"]{" +
        "border-color:#237804;background:#0f2f0f;color:#7ee787;}" +
      "#" + STOP_BTN_ID + "{" +
        "margin:0 10px 10px;width:calc(100% - 20px);" +
        "padding:6px 12px;border:1px solid #5c2b2b;border-radius:6px;" +
        "cursor:pointer;background:#2a1a1a;color:#ff7875;font:500 12px/1 inherit;" +
        "display:block;text-align:center;" +
      "}" +
      "#" + STOP_BTN_ID + ":disabled{opacity:.6;cursor:not-allowed;}" +
      "#" + PANEL_ID + ".aiqe-hidden{display:none !important;}";

    document.documentElement.appendChild(style);

    var panel = document.createElement("div");
    panel.id = PANEL_ID;

    var handle = document.createElement("div");
    handle.id = HANDLE_ID;
    handle.innerHTML = '<span>● ● ●</span><span>SNAP</span>';
    panel.appendChild(handle);

    function row(labelText, inputId) {
      var rowEl = document.createElement("div");
      rowEl.className = "aiqe-row";
      var label = document.createElement("label");
      label.textContent = labelText;
      var input = document.createElement("input");
      input.id = inputId;
      input.type = "text";
      input.autocomplete = "off";
      rowEl.appendChild(label);
      rowEl.appendChild(input);
      return { row: rowEl, input: input };
    }

    var r1 = row("模块", INPUT_MODULE);
    r1.input.placeholder = "如 系统管理/用户管理";
    r1.input.title = "用 / 分隔多级模块";
    var r2 = row("功能", INPUT_FUNC);
    var r3 = row("描述", INPUT_DESC);
    panel.appendChild(r1.row);
    panel.appendChild(r2.row);
    panel.appendChild(r3.row);

    var btn = document.createElement("button");
    btn.id = BTN_ID;
    btn.type = "button";
    btn.textContent = "SNAP";
    panel.appendChild(btn);

    // ---- 授权区（决定 AI 能不能自动采集）----
    var sep1 = document.createElement("div");
    sep1.className = "aiqe-sep";
    panel.appendChild(sep1);

    var authState = document.createElement("div");
    authState.id = AUTH_STATE_ID;
    authState.textContent = "授权状态加载中…";
    panel.appendChild(authState);

    var authBtn = document.createElement("button");
    authBtn.id = AUTH_BTN_ID;
    authBtn.type = "button";
    authBtn.textContent = "授权 AI 采集";
    panel.appendChild(authBtn);

    // ---- 终止区 ----
    var sep2 = document.createElement("div");
    sep2.className = "aiqe-sep";
    panel.appendChild(sep2);

    var stopBtn = document.createElement("button");
    stopBtn.id = STOP_BTN_ID;
    stopBtn.type = "button";
    stopBtn.textContent = "结束录制并关闭浏览器";
    panel.appendChild(stopBtn);

    document.documentElement.appendChild(panel);

    // ---- 拖拽逻辑（抽成函数，便于从捕获阶段直接调用）----
    var dragging = false;
    var dragOffsetX = 0;
    var dragOffsetY = 0;

    function startDrag(e) {
      dragging = true;
      var rect = panel.getBoundingClientRect();
      dragOffsetX = e.clientX - rect.left;
      dragOffsetY = e.clientY - rect.top;
      // Switch to absolute positioning anchored at current spot.
      panel.style.left = rect.left + "px";
      panel.style.top = rect.top + "px";
      panel.style.right = "auto";
      panel.style.bottom = "auto";
      e.preventDefault();
    }

    function onDragMove(e) {
      if (!dragging) return;
      var x = Math.max(0, Math.min(window.innerWidth - panel.offsetWidth, e.clientX - dragOffsetX));
      var y = Math.max(0, Math.min(window.innerHeight - panel.offsetHeight, e.clientY - dragOffsetY));
      panel.style.left = x + "px";
      panel.style.top = y + "px";
    }

    function endDrag() {
      dragging = false;
    }

    document.addEventListener("mousemove", onDragMove);
    document.addEventListener("mouseup", endDrag);

    // ---- 采集（真正截图在 Python 侧做）----
    var capturing = false;

    function doSnap() {
      if (capturing) return;
      var payload = {
        module: (document.getElementById(INPUT_MODULE) || {}).value || "",
        func: (document.getElementById(INPUT_FUNC) || {}).value || "",
        desc: (document.getElementById(INPUT_DESC) || {}).value || "",
      };
      payload.module = payload.module.trim();
      payload.func = payload.func.trim();
      payload.desc = payload.desc.trim();

      if (!window.__aiqe_snap__) {
        setState("err", "NOT READY", 1500);
        return;
      }
      capturing = true;
      Promise.resolve(window.__aiqe_snap__(payload))
        .then(function (r) {
          if (r && r.ok) {
            setState("done", "✓ " + r.seq, 1500);
          } else {
            setState("err", "⚠ " + (r && r.error ? r.error : "ERR"), 2000);
          }
        })
        .catch(function (e) {
          setState("err", "⚠ ERR", 2000);
        })
        .finally(function () {
          setTimeout(function () { capturing = false; }, 800);
        });
    }

    function setState(state, text, ms) {
      btn.setAttribute("data-state", state);
      btn.textContent = text;
      if (ms) {
        setTimeout(function () {
          btn.removeAttribute("data-state");
          btn.textContent = "SNAP";
        }, ms);
      }
    }

    // ---- 授权 ----
    function applyAuthState(r) {
      var on = !!(r && r.authorized);
      var text;
      if (on) {
        text = "已授权 AI 采集" +
          (r.expiresAt ? "（到期 " + String(r.expiresAt).replace("T", " ").slice(5, 16) + "）" : "");
      } else {
        text = "未授权 · AI 的自动采集会被拦截";
      }
      authState.textContent = text;
      authState.setAttribute("data-auth", on ? "on" : "off");
      authBtn.textContent = on ? "取消授权" : "授权 AI 采集";
      authBtn.setAttribute("data-auth", on ? "on" : "off");
    }

    function refreshAuthState() {
      if (!window.__aiqe_auth_state__) {
        authState.textContent = "授权状态不可用";
        return;
      }
      Promise.resolve(window.__aiqe_auth_state__())
        .then(applyAuthState)
        .catch(function () {
          authState.textContent = "授权状态读取失败";
        });
    }

    function doAuthorize() {
      if (!window.__aiqe_authorize__) {
        authState.textContent = "授权通道不可用";
        return;
      }
      var wantGrant = authBtn.getAttribute("data-auth") !== "on";
      authBtn.textContent = wantGrant ? "授权中…" : "取消中…";
      Promise.resolve(window.__aiqe_authorize__({ grant: wantGrant }))
        .then(applyAuthState)
        .catch(function () {
          authState.textContent = "授权失败";
        });
    }

    // ---- 结束录制 ----
    function doStop() {
      if (!window.__aiqe_stop__) {
        stopBtn.textContent = "结束通道不可用";
        return;
      }
      stopBtn.disabled = true;
      stopBtn.textContent = "正在结束…";
      Promise.resolve(window.__aiqe_stop__()).catch(function () {});
    }

    refreshAuthState();

    // ================================================================
    // 关键：在 window 的**捕获阶段**拦下面板内的事件
    //
    // 被测系统普遍有「点击弹窗以外的地方 → 关闭弹窗」（document 级监听器）。
    // 我们的面板挂在页面顶层，点它 = 点弹窗外 → 弹窗先被关，截图就拍不到。
    //
    // 这里把事件截断在 window：
    //   - stopImmediatePropagation → 被测系统收不到这次点击 → 弹窗保持打开
    //   - 手动补做被截断的动作（聚焦输入框 / 开始拖拽 / 触发 SNAP / 授权 / 结束）
    //
    // 只拦**面板内**的事件，页面其它地方完全不受影响。
    // ================================================================
    function focusInputAt(x, y) {
      var inputs = panel.querySelectorAll("input");
      for (var i = 0; i < inputs.length; i++) {
        var inp = inputs[i];
        var r = inp.getBoundingClientRect();
        if (x >= r.left && x <= r.right && y >= r.top && y <= r.bottom) {
          inp.focus();
          try { inp.setSelectionRange(inp.value.length, inp.value.length); } catch (e) {}
          return true;
        }
      }
      return false;
    }

    ["pointerdown", "mousedown"].forEach(function (evt) {
      window.addEventListener(evt, function (e) {
        if (!panel.contains(e.target)) return;
        // 截断：被测系统看不到这次点击（它的「点空白关弹窗」就不会触发）
        e.stopImmediatePropagation();
        if (handle.contains(e.target)) {
          // 拖拽手柄：阻止默认行为（避免选中文本），手动开始拖拽
          e.preventDefault();
          startDrag(e);
        }
        // 输入框：**不** preventDefault —— 保留浏览器原生聚焦行为，
        // 否则点了也打不了字（被截断后目标收不到 mousedown 的默认聚焦）。
      }, true);
    });

    window.addEventListener("click", function (e) {
      if (!panel.contains(e.target)) return;
      e.stopImmediatePropagation();
      e.preventDefault();
      if (btn.contains(e.target)) {
        doSnap();
      } else if (authBtn.contains(e.target)) {
        doAuthorize();
      } else if (stopBtn.contains(e.target)) {
        doStop();
      }
    }, true);

    // 被测系统的弹窗常有「焦点陷阱」：焦点一旦跑到弹窗外就被拉回去。
    // 我们的面板就在弹窗外 → 把 focusin 也截断，否则输入框刚获得焦点又被抢走。
    window.addEventListener("focusin", function (e) {
      if (!panel.contains(e.target)) return;
      e.stopImmediatePropagation();
    }, true);

    return true;
  }

  if (!build()) {
    // 兜底：DOMContentLoaded 后再试；还不成就定时重试（最多 ~10 秒）
    var tries = 0;
    var timer = setInterval(function () {
      tries += 1;
      if (build() || tries > 40) {
        clearInterval(timer);
      }
    }, 250);
    document.addEventListener("DOMContentLoaded", function () { build(); }, { once: true });
  }
})();
