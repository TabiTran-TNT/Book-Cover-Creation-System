const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const state = {
  books: [],
  book: null,
  project: null,
  brand: null,
  projects: [],
  editor: "details",
  job: null,
};
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
async function api(path, options = {}) {
  const res = await fetch("/api" + path, {
    ...options,
    headers: { "Content-Type": "application/json", ...options.headers },
  });
  if (!res.ok) {
    let detail;
    try {
      detail = (await res.json()).detail;
    } catch {
      detail = res.statusText;
    }
    throw Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.json();
}
function toast(message, error = false) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.remove("hidden");
  el.classList.toggle("error", error);
  clearTimeout(toast.timer);
  toast.timer = setTimeout(
    () => el.classList.add("hidden"),
    error ? 12000 : 5000,
  );
}
function busy(button, task) {
  return async () => {
    button.disabled = true;
    try {
      await task();
    } catch (e) {
      toast(e.message, true);
    } finally {
      button.disabled = false;
    }
  };
}
function goto(page) {
  $$(".page").forEach((el) => el.classList.add("hidden"));
  $("#page-" + page).classList.remove("hidden");
  $$(".nav").forEach((b) =>
    b.classList.toggle("active", b.dataset.page === page),
  );
  $("#page-title").textContent = {
    studio: "Xưởng bìa sách",
    brand: "Bộ nhận diện",
    library: "Thư viện & lịch sử",
    guide: "Hướng dẫn",
  }[page];
  if (page === "library") loadLibrary();
  window.scrollTo({ top: 0, behavior: "smooth" });
}
$$("[data-page]").forEach((b) => (b.onclick = () => goto(b.dataset.page)));
$$("[data-goto]").forEach((b) => (b.onclick = () => goto(b.dataset.goto)));
function setFlow(step) {
  $$(".flow-step").forEach((el) => {
    let n = Number(el.dataset.step);
    el.classList.toggle("active", n === step);
    el.classList.toggle("done", n < step);
  });
}
async function chooseBook(id) {
  const book = state.books.find((b) => b.id === id);
  if (!book) return;
  state.book = structuredClone(book);
  $("#book-title").value = book.title;
  $("#book-subtitle").value = book.subtitle;
  $("#book-edition").value = book.edition;
  $("#book-category").value = book.category;
  $("#book-text").value = book.text || "";
  $("#source-link").href = book.url;
  $("#cover-excluded").checked = true;
  $("#source-info").textContent = book.source_loaded
    ? `Đã lấy ${book.source_pages - 1} trang nội dung · Đã loại trang 1 (bìa).`
    : "Đang tải bản đọc thử từ ZIM và loại trang bìa…";
  updateCount();
  if (!book.source_loaded) {
    $("#generate").disabled = true;
    try {
      const loaded = await api("/source/book/" + id, { method: "POST" });
      Object.assign(book, loaded);
      if (state.book.id === id) await chooseBook(id);
    } catch (e) {
      $("#source-info").textContent =
        "Không tải được nguồn. Tải PDF bằng nút bên trên hoặc mở kết quả đã lưu.";
      toast(e.message, true);
    } finally {
      if (!state.job) $("#generate").disabled = false;
    }
  }
}
function updateCount() {
  $("#text-count").textContent =
    $("#book-text").value.length.toLocaleString("vi") + " ký tự";
}
$("#sample-select").onchange = (e) => chooseBook(e.target.value);
$("#book-text").oninput = updateCount;
function currentBook() {
  return {
    ...state.book,
    title: $("#book-title").value,
    subtitle: $("#book-subtitle").value,
    edition: $("#book-edition").value,
    category: $("#book-category").value,
    text: $("#book-text").value,
    excluded_pages: $("#cover-excluded").checked ? [1] : [],
  };
}
$("#pdf-upload").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  try {
    toast("Đang đọc PDF và loại trang bìa…");
    const out = await api("/source/pdf", {
      method: "POST",
      headers: { "Content-Type": "application/pdf" },
      body: file,
    });
    state.book = {
      ...currentBook(),
      ...out,
      id: "custom",
      url: "PDF do người dùng tải lên",
      source_url: file.name,
    };
    $("#book-text").value = out.text;
    $("#cover-excluded").checked = true;
    $("#source-info").textContent =
      `${file.name} · Đã bỏ trang 1 · ${out.source_pages - 1} trang nội dung`;
    updateCount();
    toast("Đã đọc nội dung. Kiểm tra tên sách và kỳ phát hành trước khi tạo.");
  } catch (e) {
    toast(e.message, true);
  }
};
function showEditor(which) {
  state.editor = which;
  $$("[data-editor]").forEach((b) =>
    b.classList.toggle("active", b.dataset.editor === which),
  );
  $("#editor-details").classList.toggle(
    "hidden",
    !state.project || which !== "details",
  );
  $("#editor-quality").classList.toggle(
    "hidden",
    !state.project || which !== "quality",
  );
  $("#editor-empty").classList.toggle("hidden", !!state.project);
  if (state.project && which === "quality") renderOCR();
}
function renderOCR() {
  let el = $("#ocr-check");
  if (!el) {
    el = document.createElement("div");
    el.id = "ocr-check";
    $("#qa-checks").prepend(el);
  }
  const o = state.project.ocr;
  el.className = "qa-check " + (o?.pass ? "" : "fail");
  el.innerHTML = `<span>${o?.pass ? "✓" : "!"}</span><div><strong>OCR độc lập đối chiếu chữ trong PNG</strong><small>${esc(o?.observed_text || "Chưa kiểm tra bằng OCR CPU. Bấm kiểm tra lại.")}<br>${o?.minimum_confidence ? "Độ tin cậy thấp nhất: " + Math.round(o.minimum_confidence * 100) + "% · ngưỡng 85%" : ""}</small></div>`;
}
$$("[data-editor]").forEach(
  (b) => (b.onclick = () => showEditor(b.dataset.editor)),
);
function fillEdit() {
  if (state.project)
    $("#edit-value").value = state.project.book[$("#edit-field").value];
}
$("#edit-field").onchange = fillEdit;
function showProject(p) {
  state.project = p;
  if (
    state.book?.id !== p.book.id &&
    state.books.some((book) => book.id === p.book.id)
  ) {
    $("#sample-select").value = p.book.id;
    chooseBook(p.book.id);
  }
  $("#empty-canvas").classList.add("hidden");
  $("#cover-workspace").classList.remove("hidden");
  $("#cover-image").src = `/api/projects/${p.id}/image?revision=${p.revision}`;
  $("#preview-tag").textContent =
    `${p.mode === "cached" ? "Kết quả đã lưu" : "AI tạo mới"} · v${p.revision}`;
  $("#canvas-label").textContent = p.concept.name.toUpperCase();
  $("#cover-dimensions").textContent =
    p.render.width + " × " + p.render.height + " px";
  $("#concept-name").textContent = p.concept.name;
  $("#concept-idea").textContent = p.concept.idea;
  $("#concept-rationale").textContent = p.concept.rationale;
  $("#concept-evidence").innerHTML = (p.concept.evidence || [])
    .map(
      (e) =>
        `<div class="evidence">Trang ${esc(e.page)}: “${esc(e.quote)}”</div>`,
    )
    .join("");
  fillEdit();
  $("#title-position").value = p.layout.title_y ?? 258;
  $("#art-position").value = p.layout.art_y ?? state.brand.art_y;
  updateRange();
  $("#audit-download").href = `/api/projects/${p.id}/bundle`;
  if (p.change) {
    $("#layer-proof").classList.remove("hidden");
    const names = {
      background: "Nền",
      illustration: "Minh họa",
      typography: "Chữ",
    };
    $("#layer-proof").textContent =
      "✓ Giữ nguyên chính xác: " +
      p.change.unchanged_layers.map((k) => names[k] || k).join(", ") +
      ". Kiểm chứng bằng SHA-256 từng lớp.";
  } else $("#layer-proof").classList.add("hidden");
  renderQA();
  showEditor(state.editor);
  setFlow(p.qa.release_allowed ? 3 : 2);
  localStorage.setItem("zim-project", p.id);
}
function renderQA() {
  const p = state.project,
    q = p.qa,
    v = p.vision || {};
  $("#qa-summary").innerHTML =
    `<div class="qa-summary ${q.release_allowed ? "pass" : ""}"><b>${q.release_allowed ? "✓ Đạt cổng kiểm tra" : "Chưa sẵn sàng xuất bản"}</b><small>${esc(q.reason)}</small></div>`;
  let rows = q.checks
    .map(
      (c) =>
        `<div class="qa-check ${c.passed ? "" : "fail"}"><span>${c.passed ? "✓" : "!"}</span><div><strong>${esc(c.label)}</strong><small>Đo: ${esc(typeof c.measured === "object" ? JSON.stringify(c.measured) : c.measured)} · Ngưỡng: ${esc(c.threshold)}</small></div></div>`,
    )
    .join("");
  rows += `<div class="qa-check ${q.evidence_verified ? "" : "fail"}"><span>${q.evidence_verified ? "✓" : "!"}</span><div><strong>Dẫn chứng ý tưởng có trong nội dung</strong><small>${q.evidence_verified ? "Đã đối chiếu trích đoạn với bản đọc thử" : "Chưa xác minh đầy đủ dẫn chứng"}</small></div></div><div class="qa-check ${v.pass ? "" : "fail"}"><span>${v.pass ? "✓" : "!"}</span><div><strong>Kiểm tra hình ảnh độc lập</strong><small>${esc(v.status || "not_run")} ${v.confidence ? "· tin cậy " + Math.round(v.confidence * 100) + "%" : ""}<br>${esc((v.issues || []).join(" · ") || "Không phát hiện lỗi theo tiêu chí đã kiểm tra.")}</small></div></div>`;
  $("#qa-checks").innerHTML = rows;
  $("#release-download").disabled = !q.release_allowed;
}
$("#generate").onclick = busy($("#generate"), async () => {
  if (!$("#cover-excluded").checked)
    throw Error("Xác nhận đã loại bìa hiện có trước khi tạo.");
  const job = await api("/jobs", {
    method: "POST",
    body: JSON.stringify({
      book: currentBook(),
      variants: Number($("#variants").value),
      request_key: crypto.randomUUID(),
    }),
  });
  state.job = job.id;
  localStorage.setItem("zim-job", job.id);
  pollJob(job.id);
});
async function pollJob(id) {
  $("#job-progress").classList.remove("hidden");
  $("#generate").disabled = true;
  setFlow(1);
  try {
    const job = await api("/jobs/" + id);
    $("#job-step").textContent = job.step;
    if (["queued", "running"].includes(job.state)) {
      setTimeout(() => pollJob(id), 1500);
      return;
    }
    localStorage.removeItem("zim-job");
    $("#job-progress").classList.add("hidden");
    $("#generate").disabled = false;
    state.job = null;
    if (job.result?.projects?.length) {
      const ids = job.result.projects;
      showProject(await api("/projects/" + ids[0]));
      $("#variants-strip").innerHTML = ids
        .map(
          (pid, i) =>
            `<button class="variant ${i === 0 ? "active" : ""}" data-id="${esc(pid)}">Phương án ${i + 1}</button>`,
        )
        .join("");
      $$(".variant").forEach(
        (b) =>
          (b.onclick = async () => {
            showProject(await api("/projects/" + b.dataset.id));
            $$(".variant").forEach((el) =>
              el.classList.toggle("active", el === b),
            );
          }),
      );
    }
    if (job.state === "failed") toast(job.error, true);
    else toast("Đã tạo bìa và lưu kết quả kiểm tra.");
  } catch (e) {
    toast(e.message, true);
    $("#generate").disabled = false;
    $("#job-progress").classList.add("hidden");
  }
}
$("#cached-demo").onclick = busy($("#cached-demo"), async () => {
  const p = await api("/demo/" + $("#sample-select").value, { method: "POST" });
  showProject(p);
  toast("Đã mở kết quả AI lưu sẵn. Lần này không gọi model.");
  $("#variants-strip").innerHTML = "";
});
$("#save-edit").onclick = busy($("#save-edit"), async () => {
  if (!state.project) throw Error("Tạo hoặc chọn bìa trước.");
  showProject(
    await api("/projects/" + state.project.id, {
      method: "PATCH",
      body: JSON.stringify({
        field: $("#edit-field").value,
        value: $("#edit-value").value,
        expected_revision: state.project.revision,
      }),
    }),
  );
  toast("Đã lưu thành phiên bản mới. Minh họa được giữ nguyên.");
});
function updateRange() {
  $("#title-position-value").value = $("#title-position").value + " px";
  $("#art-position-value").value = $("#art-position").value + " px";
}
$("#title-position").oninput = updateRange;
$("#art-position").oninput = updateRange;
$("#save-layout").onclick = busy($("#save-layout"), async () => {
  showProject(
    await api("/projects/" + state.project.id, {
      method: "PATCH",
      body: JSON.stringify({
        field: "layout",
        value: {
          title_y: Number($("#title-position").value),
          art_y: Number($("#art-position").value),
        },
        expected_revision: state.project.revision,
      }),
    }),
  );
  toast("Đã lưu bố cục. Xem tab Kiểm tra để kiểm tra vùng chữ.");
});
$("#apply-brand").onclick = busy($("#apply-brand"), async () => {
  state.brand = await api("/brand");
  showProject(
    await api("/projects/" + state.project.id, {
      method: "PATCH",
      body: JSON.stringify({
        field: "apply_brand",
        expected_revision: state.project.revision,
      }),
    }),
  );
  toast(
    "Đã áp dụng bộ nhận diện v" + state.brand.version + " vào phiên bản mới.",
  );
});
$("#run-qa").onclick = busy($("#run-qa"), async () => {
  toast("Đang kiểm tra hình ảnh và đối chiếu chữ…");
  showProject(
    await api("/projects/" + state.project.id + "/qa", { method: "POST" }),
  );
  toast(
    state.project.qa.release_allowed
      ? "Đã đạt các kiểm tra được triển khai."
      : "Có tiêu chí chưa đạt. Xem chi tiết kết quả.",
    !state.project.qa.release_allowed,
  );
});
$("#toggle-guides").onclick = () =>
  $(".safe-guides").classList.toggle("hidden");
$("#download-draft").onclick = () => {
  if (state.project)
    window.location.href = `/api/projects/${state.project.id}/download?draft=true`;
};
$("#release-download").onclick = () => {
  if (state.project?.qa.release_allowed)
    window.location.href = `/api/projects/${state.project.id}/download`;
};
function fillBrand() {
  const b = state.brand;
  $("#brand-wordmark").value = b.wordmark;
  $("#brand-text-color").value = b.text_color;
  $("#brand-version").textContent = "Nhận diện v" + b.version;
  $("#brand-form-version").textContent = "v" + b.version;
  $("#logo-current").textContent = b.logo_asset
    ? "Logo: " + b.logo_asset
    : "Đang dùng wordmark bằng chữ.";
  for (const kind of ["regular", "bold"]) {
    const el = $("#brand-font-" + kind);
    const files = [
      ...new Set([
        "BeVietnamPro-Regular.ttf",
        "BeVietnamPro-Bold.ttf",
        b.font_regular,
        b.font_bold,
      ]),
    ];
    el.innerHTML = files
      .map(
        (f) =>
          `<option ${b["font_" + kind] === f ? "selected" : ""}>${esc(f)}</option>`,
      )
      .join("");
  }
  $("#palette-editor").innerHTML = Object.entries(b.palettes)
    .map(
      ([key, pal]) =>
        `<div class="palette-row"><div class="palette-title"><span class="palette-swatch" style="background:${esc(pal.top)}"></span>${esc(pal.label)}</div><div class="palette-inputs">${[
          ["top", "Nền trên"],
          ["bottom", "Nền dưới"],
          ["accent", "Điểm nhấn"],
        ]
          .map(
            ([field, label]) =>
              `<div><label for="palette-${key}-${field}">${label}</label><input id="palette-${key}-${field}" data-category="${key}" data-color="${field}" type="color" value="${esc(pal[field])}"></div>`,
          )
          .join("")}</div></div>`,
    )
    .join("");
}
$("#save-brand").onclick = busy($("#save-brand"), async () => {
  const b = structuredClone(state.brand);
  b.wordmark = $("#brand-wordmark").value;
  b.text_color = $("#brand-text-color").value;
  b.font_regular = $("#brand-font-regular").value;
  b.font_bold = $("#brand-font-bold").value;
  $$("[data-color]").forEach(
    (el) => (b.palettes[el.dataset.category][el.dataset.color] = el.value),
  );
  state.brand = await api("/brand", { method: "PUT", body: JSON.stringify(b) });
  fillBrand();
  toast(
    "Đã lưu nhận diện v" + state.brand.version + ". Bìa tạo mới sẽ tự áp dụng.",
  );
});
$("#brand-logo").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  try {
    const r = await api("/brand/assets/logo", {
      method: "POST",
      headers: { "Content-Type": f.type },
      body: f,
    });
    state.brand.logo_asset = r.asset;
    $("#logo-current").textContent =
      "Logo mới: " + r.asset + " · Bấm Lưu bộ nhận diện.";
  } catch (e) {
    toast(e.message, true);
  }
};
$("#brand-font-upload").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  try {
    const r = await api("/brand/assets/font", {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: f,
    });
    for (const el of [$("#brand-font-regular"), $("#brand-font-bold")]) {
      const op = document.createElement("option");
      op.value = r.asset;
      op.textContent = f.name + " (" + r.asset + ")";
      el.appendChild(op);
    }
    toast("Đã tải font. Chọn ở hai trường font rồi lưu bộ nhận diện.");
  } catch (e) {
    toast(e.message, true);
  }
};
async function loadLibrary() {
  try {
    state.projects = await api("/projects");
    $("#library-grid").innerHTML = state.projects.length
      ? state.projects
          .map(
            (p) =>
              `<article class="library-card" data-project="${esc(p.id)}"><div class="library-image"><img loading="lazy" src="/api/projects/${esc(p.id)}/image?revision=${p.revision}" alt="${esc(p.book.subtitle)}"></div><div class="library-meta"><h3>${esc(p.book.subtitle.replaceAll("\n", " "))}</h3><p>${esc(p.book.edition)} · Phiên bản ${p.revision}<br>${p.mode === "cached" ? "Kết quả AI lưu sẵn" : "AI tạo mới"} · ${p.qa.release_allowed ? "Đạt kiểm tra" : "Bản nháp"}</p></div></article>`,
          )
          .join("")
      : '<div class="library-empty">Chưa có bìa nào. Tạo bìa đầu tiên trong Xưởng bìa sách.</div>';
    $$("[data-project]").forEach(
      (el) =>
        (el.onclick = async () => {
          showProject(await api("/projects/" + el.dataset.project));
          goto("studio");
        }),
    );
  } catch (e) {
    toast(e.message, true);
  }
}
$("#refresh-library").onclick = loadLibrary;
async function initialize() {
  try {
    const [status, books, brand, refs] = await Promise.all([
      api("/status"),
      api("/books"),
      api("/brand"),
      api("/references"),
    ]);
    state.books = books;
    state.brand = brand;
    $("#api-status").textContent = status.api_configured
      ? "API đã sẵn sàng"
      : "Chưa cấu hình API key";
    $(".status-dot").classList.toggle("off", !status.api_configured);
    $("#sample-select").innerHTML = books
      .map(
        (b) =>
          `<option value="${esc(b.id)}">${esc(b.subtitle.replaceAll("\n", " "))} · ${esc(b.edition)}</option>`,
      )
      .join("");
    chooseBook(books[0]?.id);
    fillBrand();
    $("#references").innerHTML = refs
      .map(
        (r, i) =>
          `<a class="reference-item" target="_blank" rel="noreferrer" href="${esc(r.url)}"><img src="/assets/${esc(r.asset)}" alt="Bìa tham chiếu ${i + 1}"><span>${["Writing Task 1", "Writing Task 1", "Writing Task 2", "Speaking"][i] || "ZIM"}<br>${["06–2026", "05–2026", "04–2026", "05–2026"][i] || ""}</span></a>`,
      )
      .join("");
    const last = localStorage.getItem("zim-project");
    if (last) {
      try {
        showProject(await api("/projects/" + last));
      } catch {
        localStorage.removeItem("zim-project");
      }
    }
    const job = localStorage.getItem("zim-job");
    if (job) pollJob(job);
  } catch (e) {
    toast("Không kết nối được máy chủ: " + e.message, true);
  }
}
initialize();
