/* IPO·매크로 데스크 — 정적 JSON 렌더러 (프레임워크 없음) */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (v, d = 2) => v == null || isNaN(v) ? "–" : Number(v).toLocaleString("ko-KR", { maximumFractionDigits: d, minimumFractionDigits: 0 });
  const sign = (v) => v == null ? "flat" : v > 0 ? "up" : v < 0 ? "down" : "flat";
  const arrow = (v) => v == null ? "" : v > 0 ? "▲" : v < 0 ? "▼" : "–";
  const won = (v) => v == null ? "–" : fmt(v, 0) + "원";
  const eok = (v) => v == null ? "–" : fmt(v / 1e8, 1) + "억원";
  const DATA = {};
  const NA = '<span class="na">수집값 없음</span>';

  async function load(name) {
    try {
      const r = await fetch(`data/${name}.json?ts=${Date.now()}`, { cache: "no-store" });
      if (!r.ok) throw new Error(r.status);
      return await r.json();
    } catch (e) { return null; }
  }

  /* ---------------- 라우팅 ---------------- */
  const VIEWS = ["home", "ipo", "brief", "reg", "status"];
  function route() {
    const v = (location.hash || "#home").slice(1).split("/")[0];
    const view = VIEWS.includes(v) ? v : "home";
    window.scrollTo(0, 0);
    VIEWS.forEach((x) => { $(`#view-${x}`).hidden = x !== view; });
    document.querySelectorAll(".rail nav a").forEach((a) => a.classList.toggle("on", a.dataset.view === view));
    const id = decodeURIComponent((location.hash.split("/")[1] || ""));
    if (view === "ipo" && id && DATA.ipo) openDetail(id); else closeDrawer(false);
  }
  window.addEventListener("hashchange", route);

  /* ---------------- IPO ---------------- */
  const STAGES = ["상장완료", "상장예정", "공모진행", "스팩합병", "예심승인", "예심청구", "예심미승인", "예심철회"];
  let stageFilter = "";

  function renderIPO() {
    const d = DATA.ipo;
    if (!d) { $("#ipo-alert").innerHTML = `<div class="alert"><b>IPO 데이터 없음</b> — 첫 자동 수집 전이거나 수집 실패. '데이터 출처·상태' 메뉴 확인.</div>`; return; }
    $("#ipo-stamp").innerHTML = `파이프라인 <b>${esc(d.updated)}</b>${d.price_updated ? `<br>시세 <b>${esc(d.price_updated)}</b>` : ""}`;
    const al = [];
    if (!d.dart) al.push("<b>OpenDART API 키 미설정</b> — 주요제품·재무·주요고객·자금용처는 DART 원문 링크로만 제공됩니다. 저장소 Settings → Secrets 에 <code>DART_API_KEY</code> 추가 시 자동 반영.");
    if (d.fetch_failed_at) al.push(`<b>${esc(d.fetch_failed_at)} 수집 실패</b> — 소스 접속이 차단되어 ${esc(d.updated)} 기준 데이터를 유지 중입니다.`);
    if (d.kind_stale && Object.keys(d.kind_stale).length) al.push(`<b>KIND 일시 차단</b> — 이번 회차에 거래소 서버가 접속을 거부해 직전 성공 수집분을 표시합니다 (${Object.values(d.kind_stale).map(esc).join(", ")} 기준). 다음 회차에 자동 재시도합니다.`);
    if (!d.kind_ok) al.push("<b>KIND 화면 수집 실패</b> — 거래소 측 차단 또는 화면 구조 변경 가능. 상장법인 목록 기반 대체값만 표시됩니다.");
    $("#ipo-alert").innerHTML = al.map((a) => `<div class="alert">${a}</div>`).join("");

    const counts = {};
    d.items.forEach((e) => { counts[e.stage] = (counts[e.stage] || 0) + 1; });
    $("#stage-strip").innerHTML = [`<button class="stage ${stageFilter ? "" : "on"}" data-s=""><div class="n">${d.items.length}</div><div class="l">전체</div></button>`]
      .concat(STAGES.filter((s) => counts[s]).map((s) => `<button class="stage ${stageFilter === s ? "on" : ""}" data-s="${s}"><div class="n">${counts[s]}</div><div class="l">${s}</div></button>`)).join("");
    document.querySelectorAll("#stage-strip .stage").forEach((b) => b.onclick = () => { stageFilter = b.dataset.s; renderIPO(); });
    renderRows();
  }

  function renderRows() {
    const d = DATA.ipo; if (!d) return;
    const q = $("#q").value.trim().toLowerCase();
    const hideSpac = $("#hide-spac").checked;
    let rows = d.items.filter((e) => (!stageFilter || e.stage === stageFilter)
      && (!hideSpac || !(e.tags || []).includes("스팩") || (e.tags || []).includes("스팩합병"))
      && (!q || [e.name, e.underwriter, uwList(e.underwriter).join(" "), e.industry, e.market].join(" ").toLowerCase().includes(q)));
    const s = $("#sort").value;
    if (s === "name") rows.sort((a, b) => a.name.localeCompare(b.name, "ko"));
    else if (s === "vs") rows.sort((a, b) => (b.price?.vs_offer ?? -1e9) - (a.price?.vs_offer ?? -1e9));
    else rows.sort((a, b) => (b.key_date || "").localeCompare(a.key_date || ""));
    $("#ipo-table tbody").innerHTML = rows.map((e) => {
      const offer = e.offer?.price ?? e.offer?.price_dart;
      const p = e.price;
      const prod = e.products?.text || e.industry || "";
      return `<tr data-id="${esc(e.name)}">
        <td class="co">${esc(e.name)}${(e.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join("")}<small>${esc(prod)}</small></td>
        <td><span class="pill p-${esc(e.stage)}">${esc(e.stage)}</span></td>
        <td>${esc(e.market || "–")}</td>
        <td>${esc(e.underwriter || "–")}</td>
        <td>${esc(e.key_date || "–")}</td>
        <td class="num">${esc(snapVal(e, "매출"))}</td>
        <td class="num ${snapSign(e)}">${esc(snapVal(e, "순이익"))}</td>
        <td class="num">${offer ? won(offer) : "–"}</td>
        <td class="num">${p?.close ? won(p.close) : "–"}</td>
        <td class="num ${sign(p?.vs_offer)}">${p?.vs_offer != null ? `${arrow(p.vs_offer)} ${fmt(Math.abs(p.vs_offer))}%` : "–"}</td>
      </tr>`;
    }).join("") || `<tr><td colspan="10" class="na">조건에 맞는 종목이 없습니다.</td></tr>`;
    document.querySelectorAll("#ipo-table tbody tr[data-id]").forEach((tr) => tr.onclick = () => { location.hash = "ipo/" + encodeURIComponent(tr.dataset.id); });
  }
  ["input", "change"].forEach((ev) => { document.addEventListener(ev, (e) => { if (["q", "hide-spac", "sort"].includes(e.target.id)) renderRows(); }); });

  const snapVal = (e, k) => {
    const it = e.filing_snapshot?.items || {};
    const key = Object.keys(it).find((x) => x.includes(k));
    if (!key) return "–";
    const n = Number(String(it[key]).replace(/[^0-9.-]/g, ""));
    return isNaN(n) ? it[key] : fmt(n / 100, 1) + "억";
  };
  const snapSign = (e) => { const v = snapVal(e, "순이익"); return v.startsWith("-") ? "down" : ""; };
  function miniTable(rows) {
    if (!rows || !rows.length) return "";
    return `<div class="scroll-x"><table class="mini">${rows.map((r, i) => `<tr>${r.map((c) => i === 0 ? `<th>${esc(c)}</th>` : `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</table></div>`;
  }
  function docBlock(title, obj, emptyMsg, pre = "") {
    if (!obj) return `<div class="blk"><h3>${title}</h3><div class="empty">${emptyMsg}</div></div>`;
    const tables = (obj.tables || []).map(miniTable).join("");
    const text = (obj.text || []).map((t) => `<p>${esc(t)}</p>`).join("");
    return `<div class="blk"><h3>${title}<span class="src">${esc(obj.source || "")}${obj.date ? " · " + esc(obj.date) : ""} ${obj.url ? `<a href="${esc(obj.url)}" target="_blank" rel="noopener">원문</a>` : ""}</span></h3>
      ${pre}${obj.title ? `<p class="meta">신고서 목차: ${esc(obj.title)}</p>` : ""}${text}${tables || (!text ? '<div class="empty">표/본문 추출 실패 — 원문 확인</div>' : "")}</div>`;
  }

  function openDetail(id) {
    const e = DATA.ipo.items.find((x) => x.name === id);
    if (!e) return;
    const offer = e.offer || {};
    const p = e.price;
    const dartSearch = `https://dart.fss.or.kr/dsab007/main.do?option=corp&textCrpNm=${encodeURIComponent(e.name)}`;
    const noDart = DATA.ipo.dart ? "증권신고서 미제출 또는 원문에서 해당 목차를 찾지 못함" : "DART API 키 미설정";
    let html = `<div class="d-head"><span class="pill p-${esc(e.stage)}">${esc(e.stage)}</span>
      <h2>${esc(e.name)}</h2>
      <div class="sub">${esc([e.market, e.industry, e.underwriter && "주관 " + e.underwriter].filter(Boolean).join(" · "))}</div></div>`;

    html += `<div class="kv">
      <div><span>예심 청구일</span><b>${esc(e.review_filed || "–")}</b></div>
      <div><span>예심 결과</span><b>${esc(e.review_result || "–")}</b></div>
      <div><span>상장(예정)일</span><b>${esc(e.listing_date || "–")}</b></div>
      <div><span>희망공모가</span><b>${esc(offer.band || "–")}</b></div>
      <div><span>확정공모가</span><b>${offer.price ? won(offer.price) : offer.price_dart ? won(offer.price_dart) + " (신고서)" : "–"}</b></div>
      <div><span>공모규모</span><b>${esc(offer.amount || "–")}</b></div>
      <div><span>수요예측</span><b>${esc(offer.bookbuilding || "–")}</b></div>
      <div><span>청약일</span><b>${esc(offer.subscription || "–")}</b></div>
      <div><span>종목코드</span><b>${esc(e.stock_code || "–")}</b></div></div>`;

    if (e.notes?.length) html += `<ul class="notes">${e.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>`;

    if (e.deal) {
      const x = e.deal;
      html += `<div class="blk"><h3>공모 개요<span class="src">${x.src_kind ? `<a href="${esc(x.src_kind)}" target="_blank" rel="noopener">KIND</a>` : ""} ${x.src_38 ? `<a href="${esc(x.src_38)}" target="_blank" rel="noopener">38커뮤니케이션</a>` : ""}</span></h3>
        <div class="kv"><div><span>업종</span><b>${esc(x.industry || "–")}</b></div><div><span>주요제품</span><b>${esc(x.products || "–")}</b></div>
        <div><span>공모가</span><b>${x.final ? fmt(x.final, 0) + "원 (확정)" : x.band ? "희망 " + fmt(x.band[0], 0) + "~" + fmt(x.band[1], 0) + "원" : "미정"}</b></div>
        <div><span>공모금액</span><b>${x.amt_final ? eokTxt(x.amt_final) : x.amt_band ? "희망 " + eokTxt(x.amt_band[0]) + "~" + eokTxt(x.amt_band[1]) : "–"}</b></div>
        <div><span>공모 시총</span><b>${x.mcap_final ? eokTxt(x.mcap_final) : x.mcap_band ? "희망 " + eokTxt(x.mcap_band[0]) + "~" + eokTxt(x.mcap_band[1]) : "–"}</b></div>
        <div><span>기관 경쟁률</span><b>${esc(x.inst_comp || "미정")}</b></div><div><span>청약 경쟁률</span><b>${esc(x.sub_comp || "미정")}</b></div><div><span>의무보유확약</span><b>${esc(x.lockup || "–")}</b></div></div>
        ${x.fin ? `<p class="meta">연도별 실적 (억원, ${esc(x.fin.basis)})</p>` + finSvg(x.fin) + miniTable([["구분", ...x.fin.periods], ["매출액", ...x.fin.sales.map((v) => fmt(v, 1))], ["영업이익", ...x.fin.op.map((v) => fmt(v, 1))], ["순이익", ...x.fin.ni.map((v) => fmt(v, 1))]]) : ""}</div>`;
    }

    if (e.news?.length) html += `<div class="blk"><h3>관련 기사<span class="src">네이버 뉴스 · 최신순</span></h3><ul class="dc-news" style="border:0">${e.news.map((n) => `<li><a href="${esc(n.link)}" target="_blank" rel="noopener">${esc(n.title)}</a> <span class="meta">${esc(n.press)} ${esc(n.at)}</span>${n.summary ? `<p>${esc(n.summary)}</p>` : ""}</li>`).join("")}</ul></div>`;

    // KIND 상세
    const kd = (obj, title) => {
      if (!obj || (!Object.keys(obj.fields || {}).length && !(obj.tables || []).length)) return "";
      const kvs = Object.entries(obj.fields || {});
      return `<div class="blk"><h3>${title}<span class="src">KIND 상세 화면 · <a href="${esc(obj.url)}" target="_blank" rel="noopener">원문</a></span></h3>
        ${kvs.length ? `<div class="kv">${kvs.map(([k, v]) => `<div><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div>` : ""}
        ${(obj.tables || []).map(miniTable).join("")}</div>`;
    };
    html += kd(e.kind_review_detail, "예비심사 청구 기업 개요 (KIND)");
    html += kd(e.kind_listing_detail, "신규상장 기업 개요");

    // 시세
    if (p) {
      html += `<div class="blk"><h3>공모가 대비 현재 주가<span class="src">${esc(p.source)} · ${esc(p.asof)} <a href="${esc(p.url)}" target="_blank" rel="noopener">네이버</a></span></h3>
        <div class="kv"><div><span>현재가</span><b>${won(p.close)}</b></div>
        <div><span>전일 대비</span><b class="${sign(p.pct_day)}">${arrow(p.pct_day)} ${fmt(Math.abs(p.pct_day ?? 0))}%</b></div>
        <div><span>공모가 대비</span><b class="${sign(p.vs_offer)}">${p.vs_offer != null ? arrow(p.vs_offer) + " " + fmt(Math.abs(p.vs_offer)) + "%" : "공모가 미확인"}</b></div>
        <div><span>공모가 기준</span><b>${esc(p.offer_basis || "–")}</b></div></div>
        <p class="meta">갱신 주기(장중 30분) 기준 값이며 실시간 호가와 차이가 있을 수 있습니다.</p></div>`;
    }

    // 주요 제품
    const prodKind = e.products ? `<p><b>${esc(e.products.text)}</b> <span class="meta">(${esc(e.products.source)})</span></p>` : "";
    if (e.products_doc) html += docBlock("주요 제품·서비스", e.products_doc, "", prodKind);
    else html += `<div class="blk"><h3>주요 제품·서비스</h3>${prodKind || `<div class="empty">${noDart}</div>`}</div>`;

    // 실적
    if (e.filing_snapshot) {
      const fs = e.filing_snapshot;
      html += `<div class="blk"><h3>예비심사 청구 당시 실적<span class="src">${esc(fs.source)} · 청구일 ${esc(fs.date)} <a href="${esc(fs.url)}" target="_blank" rel="noopener">원문</a></span></h3>
        <div class="kv">${Object.entries(fs.items).map(([k, v]) => `<div><span>${esc(k)}</span><b class="${String(v).trim().startsWith("-") ? "down" : ""}">${esc(v)}</b></div>`).join("")}</div></div>`;
    }
    html += docBlock("신고서 제출 당시 실적 (요약재무정보)", e.fin_filing, `${noDart}. 예비심사신청서는 비공개이므로 증권신고서 제출 후 반영됩니다.`);
    if (e.fin_latest_filing) html += docBlock("최신 정정 신고서 기준 실적", e.fin_latest_filing, "");
    if (e.fin_3y) {
      const f = e.fin_3y;
      html += `<div class="blk"><h3>최근 3개년 주요계정<span class="src">${esc(f.source)} · ${esc(f.basis)} <a href="${esc(f.url)}" target="_blank" rel="noopener">원문</a></span></h3>
        <table class="mini"><tr><th>계정 (억원)</th>${f.years.map((y) => `<th>${y}</th>`).join("")}</tr>
        ${f.rows.map((r) => `<tr><td>${esc(r.account)}</td>${r.values.map((v) => `<td>${v == null ? "–" : fmt(v / 1e8, 1)}</td>`).join("")}</tr>`).join("")}</table></div>`;
    } else {
      html += `<div class="blk"><h3>최근 3개년 주요계정</h3><div class="empty">상장 후 사업보고서(XBRL) 미제출 또는 ${DATA.ipo.dart ? "조회 실패" : "DART API 키 미설정"} — 신고서 요약재무정보(위) 참조</div></div>`;
    }

    // 고객
    if (e.customers?.items?.length) {
      html += `<div class="blk"><h3>주요 고객·매출처<span class="src">${esc(e.customers.source)} <a href="${esc(e.customers.url)}" target="_blank" rel="noopener">원문</a></span></h3>${e.customers.items.map((t) => `<p>“${esc(t)}”</p>`).join("")}</div>`;
    } else html += `<div class="blk"><h3>주요 고객·매출처</h3><div class="empty">${noDart} — 원문에 고객명이 비공개(A사 등)로 기재된 경우도 많습니다.</div></div>`;
    if (e.sales_doc) html += docBlock("매출 구성", e.sales_doc, "");

    // 용처
    if (e.proceeds?.items?.length) {
      const items = e.proceeds.items.filter((x) => x.금액);
      const max = Math.max(...items.map((x) => x.금액), 1);
      const tot = items.reduce((a, x) => a + x.금액, 0);
      html += `<div class="blk"><h3>공모자금 사용목적<span class="src">${esc(e.proceeds.source)} <a href="${esc(e.proceeds.url)}" target="_blank" rel="noopener">원문</a></span></h3>
        ${items.map((x) => `<div class="bar-row" title="${esc(x.구분)} ${eok(x.금액)}"><span>${esc(x.구분)}</span><div class="bar" style="width:${(x.금액 / max) * 100}%"></div><span class="num">${eok(x.금액)} (${fmt((x.금액 / tot) * 100, 1)}%)</span></div>`).join("")}</div>`;
    }
    if (e.proceeds_doc) html += docBlock("자금 사용 계획 (원문)", e.proceeds_doc, "");
    if (!e.proceeds && !e.proceeds_doc) html += `<div class="blk"><h3>공모자금 사용목적</h3><div class="empty">${noDart}</div></div>`;

    // 인수단 등
    if (e.estk) {
      for (const [g, rows] of Object.entries(e.estk)) {
        if (!rows.length) continue;
        const keys = Object.keys(rows[0]);
        html += `<div class="blk"><h3>${esc(g)}<span class="src">OpenDART 증권신고서 주요정보</span></h3>${miniTable([keys, ...rows.map((r) => keys.map((k) => r[k]))])}</div>`;
      }
    }

    // 공시 목록 & KIND 원자료
    if (e.dart_filings?.length) html += `<div class="blk"><h3>DART 증권신고서 이력</h3>${e.dart_filings.slice().reverse().map((f) => `<p><a href="https://dart.fss.or.kr/dsaf001/main.do?rcpNo=${esc(f.rcept_no)}" target="_blank" rel="noopener">${esc(f.title)}</a> <span class="meta">${esc(f.date)}</span></p>`).join("")}</div>`;
    for (const [k, row] of Object.entries(e.kind || {})) {
      html += `<details class="raw blk"><summary>KIND ${esc(k)} 원자료</summary>${miniTable(Object.entries(row).map(([a, b]) => [a, b]))}</details>`;
    }
    html += `<p class="srcs">출처: ${(e.sources || []).map((s) => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.label)}</a>`).join("")} <a href="${dartSearch}" target="_blank" rel="noopener">DART 회사 검색</a></p>
      <p class="fine">원문 발췌는 자동 추출로 표 구조가 일부 깨질 수 있으며, 수치는 반드시 원문으로 확인하십시오. 투자 권유가 아닙니다.</p>`;

    $("#drawer-body").innerHTML = html;
    $("#drawer").classList.add("open");
    $("#drawer").setAttribute("aria-hidden", "false");
    $("#scrim").hidden = false;
    $("#drawer").scrollTop = 0;
    $("#drawer").focus();
  }
  function closeDrawer(nav = true) {
    $("#drawer").classList.remove("open");
    $("#drawer").setAttribute("aria-hidden", "true");
    $("#scrim").hidden = true;
    if (nav && location.hash.startsWith("#ipo/")) history.pushState(null, "", "#ipo");
  }
  $("#drawer-close").onclick = () => closeDrawer();
  $("#scrim").onclick = () => closeDrawer();
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

  /* ---------------- 브리핑 ---------------- */
  function spark(vals) {
    if (!vals || vals.length < 2) return "";
    const w = 180, h = 28, mn = Math.min(...vals), mx = Math.max(...vals), rg = mx - mn || 1;
    const pts = vals.map((v, i) => `${(i / (vals.length - 1)) * w},${h - 2 - ((v - mn) / rg) * (h - 4)}`).join(" ");
    const dir = vals[vals.length - 1] >= vals[0] ? "var(--up)" : "var(--down)";
    return `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="최근 ${vals.length}개 관측치 추이, 최저 ${fmt(mn)} 최고 ${fmt(mx)}"><title>최근 ${vals.length}개 관측치 · 최저 ${fmt(mn)} / 최고 ${fmt(mx)}</title><polyline fill="none" stroke="${dir}" stroke-width="1.6" points="${pts}"/></svg>`;
  }
  const GROUP_ORDER = ["국내 증시", "국내 금리", "환율", "해외 증시", "금리", "원자재", "변동성", "가상자산"];
  function renderBrief() {
    const m = DATA.market, n = DATA.news;
    $("#brief-stamp").innerHTML = [m && `시세 <b>${esc(m.updated)}</b>`, n && `뉴스 <b>${esc(n.updated)}</b>`].filter(Boolean).join("<br>") || "데이터 없음";
    if (m) {
      const groups = {};
      m.items.forEach((it) => (groups[it.group] ||= []).push(it));
      $("#tiles").innerHTML = GROUP_ORDER.filter((g) => groups[g]).map((g) => `<div class="tile-group"><h3>${g === "금리" ? "미국 금리" : g}</h3><div class="tiles">${groups[g].map((it) => {
        const isBp = it.chg_unit === "bp";
        const chg = isBp ? `${arrow(it.chg)} ${fmt(Math.abs(it.chg ?? 0), 1)}bp` : it.pct != null ? `${arrow(it.pct)} ${fmt(Math.abs(it.pct))}%` : "";
        const c = isBp ? it.chg : it.pct;
        return `<a class="tile" href="${esc(it.url)}" target="_blank" rel="noopener"><span class="nm">${esc(it.name)}</span>
          <span class="v">${fmt(it.value, it.unit === "%" ? 3 : 2)}${it.unit === "%" ? "%" : ""}</span><span class="c ${sign(c)}">${chg}</span>
          ${spark(it.spark)}<span class="src">${esc(it.source)} · ${esc(it.asof)}</span></a>`;
      }).join("")}</div></div>`).join("");
    } else $("#tiles").innerHTML = `<div class="alert">시세 데이터가 아직 없습니다.</div>`;
    if (n) {
      $("#brief-news").innerHTML = Object.entries(n.brief).map(([k, sec]) => newsCard(sec, n.brief_digest?.[k])).join("");
    }
  }
  function newsCard(sec, digest) {
    return `<div class="ncard"><h3>${esc(sec.label)}</h3>
      ${digest?.length ? `<div class="digest"><b>AI 요약 · 헤드라인 기반, 원문 확인 필요</b><ul>${digest.map((d) => `<li>${esc(d)}</li>`).join("")}</ul></div>` : ""}
      <ul class="nlist">${sec.items.map((it) => `<li><a href="${esc(it.link)}" target="_blank" rel="noopener">${esc(it.title)}</a><div class="meta">${esc(it.press)} · ${esc(it.at)}</div></li>`).join("") || '<li class="na">수집된 기사 없음</li>'}</ul></div>`;
  }

  /* ---------------- 규제 ---------------- */
  function renderReg() {
    const r = DATA.reg;
    if (!r) { $("#reg-sections").innerHTML = `<div class="alert">규제 뉴스 데이터가 아직 없습니다.</div>`; return; }
    $("#reg-stamp").innerHTML = `최종 갱신 <b>${esc(r.updated)}</b><br><span class="meta">뉴스 검색 범위 최근 45일</span>`;
    $("#official").innerHTML = (r.official || []).map((o) => `<li><span class="who">${esc(o.press)}</span> <span class="meta">${esc(o.at)}</span><br><a href="${esc(o.link)}" target="_blank" rel="noopener">${esc(o.title)}</a>${o.snippet ? `<div class="meta">${esc(o.snippet)}</div>` : ""}</li>`).join("")
      || `<li class="na">키워드에 해당하는 최근 보도자료가 없거나 수집 실패 (상태 메뉴 참조)</li>`;
    $("#reg-sections").innerHTML = Object.entries(r.sections).map(([k, sec]) => newsCard(sec, r.digest?.[k])).join("");
  }

  /* ---------------- 상태 ---------------- */
  function renderStatus() {
    const s = DATA.status;
    if (!s) { $("#status-body").innerHTML = `<div class="alert">상태 정보 없음</div>`; return; }
    const AREA = { ipo: "IPO 파이프라인", price: "장중 시세(신규상장)", market: "시세", news: "뉴스·규제" };
    $("#status-body").innerHTML = Object.entries(s).map(([k, v]) => `<h2 class="sec">${AREA[k] || k} <span class="meta">· ${esc(v.updated)}</span></h2>
      <div class="table-wrap"><table class="grid st-table"><thead><tr><th>결과</th><th>소스</th><th>내용</th><th>시각</th></tr></thead><tbody>
      ${v.items.map((i) => `<tr style="cursor:default"><td>${i.ok ? '<span class="ok-dot">● 정상</span>' : '<span class="bad-dot">✕ 실패</span>'}</td><td>${i.url ? `<a href="${esc(i.url)}" target="_blank" rel="noopener">${esc(i.source)}</a>` : esc(i.source)}</td><td>${esc(i.note)}</td><td class="meta">${esc(i.at)}</td></tr>`).join("")}
      </tbody></table></div>`).join("");
  }


  /* ---------------- 홈 ---------------- */
  const TICK = ["코스피", "코스닥", "USD/KRW", "국고채 3년", "미 국채 10년", "S&P 500", "나스닥 종합", "WTI"];
  const chgText = (it) => it.chg_unit === "bp"
    ? { v: it.chg, t: `${arrow(it.chg)} ${fmt(Math.abs(it.chg ?? 0), 1)}bp` }
    : { v: it.pct, t: it.pct != null ? `${arrow(it.pct)} ${fmt(Math.abs(it.pct))}%` : "" };
  const findM = (name) => (DATA.market?.items || []).find((x) => x.name === name);
  const hhmm = (at) => (at || "").slice(11, 16);
  const isToday = (at) => (at || "").slice(0, 10) === new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
  const minsAgo = (ts) => ts ? Math.round((Date.now() / 1000 - ts) / 60) : null;

  function marketSentence() {
    const parts = [];
    const p = (nm, label = nm) => { const it = findM(nm); if (!it || it.value == null) return; const c = chgText(it); parts.push(`${label} ${fmt(it.value, it.unit === "%" ? 3 : 2)}${it.unit === "%" ? "%" : ""}(<span class="${sign(c.v)}">${c.t}</span>)`); };
    p("코스피"); p("코스닥"); p("USD/KRW", "원/달러"); p("국고채 3년", "국고 3년"); p("미 국채 10년", "미 10년");
    return parts.join(" · ");
  }

  function issueCard(key, sec, ai, kws, label) {
    const items = sec?.items || [];
    let body = "";
    if (ai?.length) {
      body += ai.map((line) => `<li class="ai-line">${esc(line)}</li>`).join("");
    }
    body += (kws || []).slice(0, 3).map((k) => `<li><details><summary><span class="kw">${esc(k.kw)} ${k.count}건</span><span class="ttl">${esc(k.title)}</span></summary>
        <div class="rel"><div class="meta">${esc(k.press)} · ${esc(k.at)} · <a href="${esc(k.link)}" target="_blank" rel="noopener">원문 보기</a></div>
        ${(k.related || []).length ? `<div class="meta" style="margin-top:6px">관련 기사</div><ul>${k.related.map((r) => `<li><a href="${esc(r.link)}" target="_blank" rel="noopener">${esc(r.title)}</a> <span class="meta">${esc(r.press)} · ${esc(hhmm(r.at) || r.at)}</span></li>`).join("")}</ul>` : ""}</div></details></li>`).join("");
    if (!body) body = items.slice(0, 3).map((n) => `<li><a href="${esc(n.link)}" target="_blank" rel="noopener">${esc(n.title)}</a> <span class="meta">${esc(n.press)}</span></li>`).join("") || '<li class="na">수집된 기사 없음</li>';
    return `<div class="issue"><h3>${esc(label || sec?.label || key)}<a href="#${label ? "reg" : "brief"}">기사 ${items.length}건 →</a></h3><ul>${body}</ul></div>`;
  }

  const hm = (at) => (at || "").slice(11, 16);
  function renderTopNews() {
    const t = DATA.top;
    const set = (q, html) => { const el = $(q); if (el) el.innerHTML = html; };
    if (!t) return;
    const NZ = (a) => (a || []).filter((n) => !/^\s*[\[〔(](알립니다|게시판|인사|부고|모집|공지|포토|사진|영상)[\]〕)]/.test(n.title));
    $("#stock-src").textContent = `네이버 증권 · ${t.updated}`;
    const st = t.stock || {};
    set("#stock-main", NZ(st.main?.items).slice(0, 14).map((n, i) => i < 3
      ? `<li class="lead"><a href="${esc(n.link)}" target="_blank" rel="noopener">${esc(n.title)}</a><span class="m">${esc(n.press)} ${esc(hm(n.at))}</span>${n.lead ? `<p>${esc(n.lead)}…</p>` : ""}</li>`
      : `<li><a href="${esc(n.link)}" target="_blank" rel="noopener">${esc(n.title)}</a><span class="m">${esc(n.press)} ${esc(hm(n.at))}</span></li>`).join("") || '<li class="na">없음</li>');
    $("#stock-rank").innerHTML = NZ(st.rank?.items).slice(0, 10).map((n) => `<li><span><a href="${esc(n.link)}" target="_blank" rel="noopener" title="${esc(n.lead)}">${esc(n.title)}</a><span class="m">${esc(n.press)}</span></span></li>`).join("") || '<li class="na">없음</li>';
    $("#stock-flash").innerHTML = NZ(st.flash?.items).slice(0, 8).map((n) => `<li><span class="tm">${esc(hm(n.at))}</span><span><a href="${esc(n.link)}" target="_blank" rel="noopener" title="${esc(n.lead)}">${esc(n.title)}</a><span class="m">${esc(n.press)}</span></span></li>`).join("") || '<li class="na">없음</li>';
    const NOISE = /^\s*[\[〔(](알립니다|게시판|인사|부고|모집|공지|포토|사진|영상)[\]〕)]/;
    const biz = (t.biz?.items || []).filter((n) => !NOISE.test(n.title)).slice(0, 16);
    set("#biz-top", biz.map((n) => `<li><details><summary>${n.cluster > 1 ? `<span class="cl">관련 ${n.cluster - 1}</span>` : ""}<span class="ttl">${esc(n.title)}</span></summary>
        <div class="rel"><div><a href="${esc(n.link)}" target="_blank" rel="noopener">원문: ${esc(n.press)} →</a></div>
        ${(n.related || []).map((r) => `<div>· <a href="${esc(r.link)}" target="_blank" rel="noopener">${esc(r.title)}</a> <span class="meta">${esc(r.press)}</span></div>`).join("")}</div></details>
        <span class="m">${esc(n.press)} ${esc(hm(n.at))}</span></li>`).join("") || '<li class="na">없음</li>');
  }

  /* 섹터별 주요 뉴스 */
  function renderSectorNews() {
    const el = $("#sec-news"); if (!el) return;
    const NOISE = /^\s*[\[〔(](알립니다|게시판|인사|부고|모집|공지|포토|사진|영상)[\]〕)]/;
    const b = DATA.news?.brief || {}, t = DATA.top || {};
    const dedupe = (arr) => { const seen = new Set(); return arr.filter((n) => { if (!n?.title || NOISE.test(n.title)) return false; const k = n.title.replace(/[^가-힣A-Za-z0-9]/g, "").slice(0, 18); if (seen.has(k)) return false; seen.add(k); return true; }); };
    const byTime = (arr) => arr.slice().sort((a, c) => (c.at || "").localeCompare(a.at || ""));
    const ipoCo = (DATA.ipo?.items || []).flatMap((e) => (e.news || []).map((n) => ({ ...n, tag: e.name, href: `#ipo/${encodeURIComponent(e.name)}` })));
    const secs = [
      { k: "증시", c: "#1F7A63", items: dedupe([...(t.stock?.main?.items || []), ...byTime(b.market?.items || [])]), more: "#brief", src: "네이버 증권 편집 + Google 뉴스" },
      { k: "IPO·공모", c: "#B08A3E", items: dedupe(byTime([...ipoCo, ...(b.capital?.items || []).filter((n) => /IPO|공모|상장|수요예측|청약|스팩/.test(n.title))])), more: "#ipo", src: "기업별 네이버 뉴스 + Google 뉴스" },
      { k: "경제·매크로", c: "#1F4E8C", items: dedupe([...byTime(b.macro?.items || []).slice(0, 4), ...(t.biz?.items || [])]), more: "#brief", src: "Google 뉴스(금리·환율·물가 + 비즈니스 톱)" },
      { k: "부동산", c: "#8A4B3A", items: dedupe(byTime(b.realestate?.items || [])), more: "#brief", src: "Google 뉴스" },
      { k: "자본시장·IB", c: "#5B3A7E", items: dedupe(byTime((b.capital?.items || []).filter((n) => !/IPO|공모|상장|청약|스팩/.test(n.title)))), more: "#brief", src: "회사채·증자·블록딜" },
    ];
    el.innerHTML = secs.map((s) => `<div class="sc" style="--c:${s.c}"><h3>${esc(s.k)}<a href="${s.more}">더보기 →</a></h3><ol>${s.items.slice(0, 6).map((n, i) =>
      `<li${i === 0 ? ' class="lead"' : ""}>${n.tag ? `<a class="cot" href="${n.href}">${esc(n.tag)}</a> ` : ""}<a href="${esc(n.link)}" target="_blank" rel="noopener">${esc(n.title)}</a> <span class="m">${esc(n.press || "")} ${esc((n.at || "").slice(5, 16).replace("-", "/"))}</span>${i === 0 && (n.lead || n.summary) ? `<p>${esc((n.lead || n.summary).slice(0, 120))}…</p>` : ""}</li>`).join("") || '<li class="na">기사 없음</li>'}</ol><div class="src">${esc(s.src)}</div></div>`).join("");
  }

  /* 이번 주 IPO */
  function renderWeek() {
    const el = $("#home-week"), d = DATA.ipo; if (!el || !d) return;
    const kst = new Date(Date.now() + 9 * 3600e3), dow = (kst.getUTCDay() + 6) % 7;
    const day = (off) => new Date(kst.getTime() + off * 864e5).toISOString().slice(0, 10);
    const mon = day(-dow), sun = day(6 - dow), nmon = day(7 - dow), nsun = day(13 - dow);
    $("#week-range").textContent = `${mon.slice(5).replace("-", "/")}~${sun.slice(5).replace("-", "/")} · 다음 주 ${nmon.slice(5).replace("-", "/")}~${nsun.slice(5).replace("-", "/")}`;
    const ds = (raw) => (String(raw || "").match(/\d{4}-\d{2}-\d{2}/g) || []);
    const hit = (raw, a, z) => { const m = ds(raw); if (!m.length) return null; const s = m[0], e = m[m.length - 1]; return s <= z && e >= a ? (s < a ? a : s) : null; };
    const uw1 = (e) => (uwList(e.underwriter)[0] || "");
    const groups = (a, z) => {
      const g = { "예심 청구": [], "예심 승인": [], "수요예측": [], "청약": [], "상장": [] };
      d.items.forEach((e) => {
        const x = e.deal || {}; let v;
        if (e.stage === "예심청구" && (v = hit(e.review_filed || e.key_date, a, z))) g["예심 청구"].push([v, e]);
        if (e.stage === "예심승인" && (v = hit(e.review_result_date || e.key_date, a, z))) g["예심 승인"].push([v, e]);
        if ((v = hit(x.bookbuilding || e.offer?.bookbuilding, a, z))) g["수요예측"].push([v, e]);
        if ((v = hit(x.subscription || e.offer?.subscription, a, z))) g["청약"].push([v, e]);
        if ((v = hit(e.listing_date || x.listing, a, z))) g["상장"].push([v, e]);
      });
      Object.values(g).forEach((l) => l.sort((p, q) => p[0].localeCompare(q[0])));
      return g;
    };
    const today = day(0);
    const chip = ([v, e]) => `<a class="wc${v === today ? " today" : ""}" href="#ipo/${encodeURIComponent(e.name)}"><b>${esc(e.name)}</b><span>${v.slice(5).replace("-", "/")}${uw1(e) ? " · " + esc(uw1(e)) : ""}</span></a>`;
    const block = (title, g, keys) => `<div class="wk-b"><h3>${title}</h3>${keys.map((k) => `<div class="wk-r"><span class="wk-k k-${k.replace(" ", "")}">${k} <em>${g[k].length}</em></span><div class="wk-c">${g[k].map(chip).join("") || '<span class="tbd">없음</span>'}</div></div>`).join("")}</div>`;
    el.innerHTML = block("이번 주", groups(mon, sun), ["예심 청구", "예심 승인", "수요예측", "청약", "상장"]) + block("다음 주 예정", groups(nmon, nsun), ["수요예측", "청약", "상장"]);
  }

  let tlFilter = "";
  function renderTimeline() {
    const tl = DATA.news?.timeline || [];
    const secs = [...new Set(tl.map((n) => n.section))];
    $("#tl-filter").innerHTML = ["", ...secs].map((x) => `<button class="${tlFilter === x ? "on" : ""}" data-x="${esc(x)}">${esc(x || "전체")}</button>`).join("");
    document.querySelectorAll("#tl-filter button").forEach((b) => b.onclick = () => { tlFilter = b.dataset.x; renderTimeline(); });
    $("#home-timeline").innerHTML = tl.filter((n) => !tlFilter || n.section === tlFilter).map((n) => {
      const m = minsAgo(n.ts);
      return `<li><div class="t"><b>${esc(hhmm(n.at))}</b>${isToday(n.at) ? "오늘" : esc((n.at || "").slice(5, 10))}</div>
        <div><span class="sec-tag">${esc(n.section)}</span><a href="${esc(n.link)}" target="_blank" rel="noopener">${esc(n.title)}</a>${m != null && m < 90 ? '<span class="new">NEW</span>' : ""}
        <div class="meta">${esc(n.press)}${m != null ? ` · ${m < 60 ? m + "분 전" : m < 1440 ? Math.round(m / 60) + "시간 전" : Math.round(m / 1440) + "일 전"}` : ""}</div></div></li>`;
    }).join("") || '<li class="na">뉴스 데이터 없음</li>';
  }

  function renderHome() {
    const kst = new Date(Date.now() + 9 * 3600e3);
    $("#home-date").textContent = `${kst.getUTCFullYear()}.${kst.getUTCMonth() + 1}.${kst.getUTCDate()} (${"일월화수목금토"[kst.getUTCDay()]}) · 시황 한눈에 보기`;
    $("#home-stamp").innerHTML = [DATA.market && `시세 <b>${esc(DATA.market.updated)}</b>`, DATA.news && `뉴스 <b>${esc(DATA.news.updated)}</b>`, DATA.ipo && `IPO <b>${esc(DATA.ipo.price_updated || DATA.ipo.updated)}</b>`].filter(Boolean).join("<br>");

    // 티커
    $("#home-ticker").innerHTML = TICK.map(findM).filter(Boolean).map((it) => { const c = chgText(it);
      return `<a class="tk" href="${esc(it.url)}" target="_blank" rel="noopener" title="${esc(it.source)} · ${esc(it.asof)}"><span class="nm">${esc(it.name)}</span><span class="v">${fmt(it.value, it.unit === "%" ? 3 : 2)}${it.unit === "%" ? "%" : ""}</span><span class="c ${sign(c.v)}">${c.t}</span></a>`; }).join("")
      || '<div class="tk na">시세 데이터 없음</div>';

    // 이슈
    const n = DATA.news, r = DATA.reg;
    const hasAI = n && Object.keys(n.brief_digest || {}).length;
    $("#digest-basis").textContent = hasAI ? "AI 요약(헤드라인 기반) + 반복 키워드 · 원문 확인 필요" : "최근 3일 헤드라인에서 반복 등장한 키워드 순 · 항목을 누르면 원문·관련 기사";
    let issues = "";
    const ms = marketSentence();
    if (ms) issues += `<div class="issue" style="grid-column:1/-1;border-top-color:var(--amber)"><h3>시장 스냅샷<a href="#brief">지표 전체 →</a></h3><ul><li class="ai-line">${ms}</li></ul></div>`;
    if (n) for (const [k, sec] of Object.entries(n.brief)) issues += issueCard(k, sec, n.brief_digest?.[k], n.brief_keywords?.[k]);
    if (r) {
      const merged = { items: Object.values(r.sections).flatMap((x) => x.items) };
      const kws = Object.values(r.keywords || {}).flat().sort((a, b) => b.count - a.count).filter((k, i, arr) => arr.findIndex((x) => x.link === k.link) === i).slice(0, 4);
      const ai = Object.values(r.digest || {}).flat().slice(0, 3);
      issues += issueCard("reg", merged, ai, kws, "규제·상장 제도").replace('<div class="issue"', '<div class="issue" style="grid-column:1/-1;border-top-color:#5B3A7E"');
    }
    $("#home-issues").innerHTML = issues || '<div class="alert">뉴스 데이터가 아직 없습니다.</div>';
    renderTimeline();
    renderTopNews();
    renderSectorNews();
    renderWeek();

    // IPO
    const d = DATA.ipo;
    if (d) {
      const cnt = {}; d.items.forEach((e) => { cnt[e.stage] = (cnt[e.stage] || 0) + 1; });
      $("#home-stages").innerHTML = ["공모진행", "예심승인", "예심청구", "상장완료", "스팩합병", "예심철회"].filter((x) => cnt[x]).map((x) => `<a href="#ipo" data-stage="${x}"><b>${cnt[x]}</b><span>${x}</span></a>`).join("");
      document.querySelectorAll("#home-stages a").forEach((a) => a.onclick = () => { stageFilter = a.dataset.stage; setTimeout(renderIPO, 0); });
      const today = kst.toISOString().slice(0, 10), lim = new Date(kst.getTime() + 14 * 864e5).toISOString().slice(0, 10);
      const ev = [];
      d.items.forEach((e) => {
        const add = (type, raw) => { const m = (raw || "").match(/\d{4}-\d{2}-\d{2}/); if (m && m[0] >= today && m[0] <= lim) ev.push({ d: m[0], type, e }); };
        add("수요예측", e.offer?.bookbuilding); add("청약", e.offer?.subscription);
        if (e.stage !== "상장완료") add("상장", e.listing_date);
      });
      ev.sort((a, b) => a.d.localeCompare(b.d));
      $("#home-cal").innerHTML = ev.slice(0, 10).map((x) => `<li><span><span class="ev ev-${x.type}">${x.type}</span><a href="#ipo/${encodeURIComponent(x.e.name)}">${esc(x.e.name)}</a></span><span class="d">${x.d.slice(5).replace("-", "/")}</span></li>`).join("") || '<li class="na">14일 내 예정 일정 없음</li>';
      const recent = d.items.filter((e) => e.stage === "상장완료" && e.price?.vs_offer != null && !(e.tags || []).includes("스팩")).sort((a, b) => (b.listing_date || "").localeCompare(a.listing_date || "")).slice(0, 6);
      $("#home-recent").innerHTML = recent.map((e) => `<li><span><a href="#ipo/${encodeURIComponent(e.name)}">${esc(e.name)}</a> <span class="meta">${esc((e.listing_date || "").slice(5))}</span></span><span class="r ${sign(e.price.vs_offer)}">${arrow(e.price.vs_offer)} ${fmt(Math.abs(e.price.vs_offer), 1)}%</span></li>`).join("") || '<li class="na">데이터 없음</li>';
      const rv = d.items.filter((e) => e.review_filed && ["예심청구", "예심승인"].includes(e.stage)).sort((a, b) => b.review_filed.localeCompare(a.review_filed)).slice(0, 5);
      $("#home-review").innerHTML = rv.map((e) => `<li><span><a href="#ipo/${encodeURIComponent(e.name)}">${esc(e.name)}</a> <span class="meta">${esc((e.underwriter || "").split(",")[0].replace(/\(주\)|주식회사/g, "").trim())}</span></span><span class="d">${esc(e.review_filed.slice(5).replace("-", "/"))}</span></li>`).join("");
    }

    // 규제
    if (r) {
      const off = (r.official || []).slice(0, 4).map((o) => ({ ...o, tag: o.press }));
      const news = (r.timeline || []).slice(0, 5).map((o) => ({ ...o, tag: o.section }));
      $("#home-reg").innerHTML = [...off, ...news].map((o) => `<li><span><span class="meta" style="font-weight:700;color:var(--amber)">${esc(o.tag)}</span><br><a href="${esc(o.link)}" target="_blank" rel="noopener">${esc(String(o.title).replace(/\.?\s*금일 등록된 게시글/, ""))}</a></span><span class="d meta">${esc((o.at || "").slice(5, 10))}</span></li>`).join("");
    }

    // 상태
    const st = DATA.status;
    if (st) {
      const all = Object.values(st).flatMap((v) => v.items);
      const bad = all.filter((i) => !i.ok);
      $("#home-status").innerHTML = `<div class="st-sum"><span class="ok-dot">● 정상 ${all.length - bad.length}</span><span class="bad-dot">✕ 실패·미설정 ${bad.length}</span></div>${bad.length ? `<div class="meta" style="margin-top:4px">${bad.slice(0, 3).map((b) => esc(b.source)).join(", ")}${bad.length > 3 ? " 외" : ""}</div>` : ""}`;
    }
  }


  /* ---------------- 공모 딜 비교 ---------------- */
  const TBD = '<span class="tbd">미정</span>';
  const eokTxt = (v) => v == null ? "–" : v >= 10000 ? fmt(v / 10000, 2) + "조" : fmt(v, 0) + "억";
  function finSvg(f) {
    if (!f || !f.periods?.length) return '<span class="tbd">실적 미수집</span>';
    const W = 150, H = 46, n = f.periods.length, gw = W / n, bw = Math.min(9, (gw - 6) / 3);
    const vals = [...f.sales, ...f.op, ...f.ni].filter((v) => v != null);
    const mx = Math.max(...vals.map(Math.abs), 1), hasNeg = vals.some((v) => v < 0);
    const base = hasNeg ? H * 0.62 : H - 10, sc = (hasNeg ? H * 0.58 : H - 12) / mx;
    let g = `<line x1="0" x2="${W}" y1="${base}" y2="${base}" stroke="#CFC8B8" stroke-width="1"/>`;
    f.periods.forEach((p, i) => {
      [["sales", "var(--s1)"], ["op", "var(--s2)"], ["ni", "var(--s3)"]].forEach(([k, c], j) => {
        const v = f[k][i]; if (v == null) return;
        const h = Math.max(1, Math.abs(v) * sc), x = i * gw + 3 + j * (bw + 1);
        g += `<rect x="${x}" y="${v >= 0 ? base - h : base}" width="${bw}" height="${Math.min(h, H - 1)}" rx="1.5" fill="${c}"><title>${esc(p)} ${k === "sales" ? "매출액" : k === "op" ? "영업이익" : "순이익"} ${fmt(v, 1)}억원</title></rect>`;
      });
      g += `<text x="${i * gw + gw / 2}" y="${H + 9}" font-size="8.5" text-anchor="middle" fill="#7B827E">${esc(String(p).slice(2, 7).replace(".", "."))}</text>`;
    });
    const last = f.periods.length - 1;
    const tip = f.periods.map((p, i) => `${p}: 매출 ${fmt(f.sales[i], 0)} / 영업 ${fmt(f.op[i], 0)} / 순익 ${fmt(f.ni[i], 0)}억`).join("\n");
    return `<div class="fin" title="${esc(tip)}\n(${esc(f.basis)})"><svg width="${W}" height="${H + 11}" role="img" aria-label="연도별 실적">${g}</svg>
      <span class="sub">${esc(f.periods[last])} 매출 ${fmt(f.sales[last], 0)}억 · 영업 <b class="${sign(f.op[last])}">${fmt(f.op[last], 0)}</b> · 순익 <b class="${sign(f.ni[last])}">${fmt(f.ni[last], 0)}</b></span></div>`;
  }
  function dealRows() {
    const d = DATA.ipo; if (!d) return [];
    const cut = new Date(Date.now() - 75 * 864e5).toISOString().slice(0, 10);
    return d.items.filter((e) => e.deal && (e.stage !== "상장완료" || (e.listing_date || "") >= cut))
      .sort((a, b) => (b.deal.listing || b.key_date || "").localeCompare(a.deal.listing || a.key_date || ""));
  }
  function bar(final, band, max) {
    const pct = (v) => Math.max(0.5, (v / max) * 82);
    if (final) return `<div class="b" style="width:${pct(final)}%"></div><span class="v" style="left:${pct(final) + 1.5}%">${eokTxt(final)}</span>`;
    if (band && band[0]) return `<div class="bd" style="left:${pct(band[0])}%;width:${Math.max(0.8, pct(band[1]) - pct(band[0]))}%"></div><span class="v" style="left:${pct(band[1]) + 1.5}%">${eokTxt(band[0])}~${eokTxt(band[1])}</span>`;
    return `<span class="v tbd" style="left:0">미정</span>`;
  }
  function renderDeals() {
    const rows = dealRows();
    if (!rows.length) { $("#deal-charts").innerHTML = '<div class="na">공모 딜 데이터 수집 전</div>'; $("#deal-table tbody").innerHTML = ""; return; }
    const top = rows.slice(0, 22);
    const mA = Math.max(...top.map((e) => e.deal.amt_final || e.deal.amt_band?.[1] || 0), 1);
    const mM = Math.max(...top.map((e) => e.deal.mcap_final || e.deal.mcap_band?.[1] || 0), 1);
    $("#deal-charts").innerHTML = `<div class="hd">회사 (상장일)</div><div class="hd">공모금액</div><div class="hd">공모 시가총액</div>` +
      top.map((e) => `<div class="nm"><a href="#ipo/${encodeURIComponent(e.name)}">${esc(e.name)}</a> <span class="meta">${esc((e.deal.listing || "").slice(5))}</span></div>
        <div class="trk" title="${esc(e.name)} 공모금액">${bar(e.deal.amt_final, e.deal.amt_band, mA)}</div>
        <div class="trk" title="${esc(e.name)} 공모 시총">${bar(e.deal.mcap_final, e.deal.mcap_band, mM)}</div>`).join("");
    $("#deal-table tbody").innerHTML = rows.map((e) => {
      const x = e.deal;
      const price = x.final ? `<b>${fmt(x.final, 0)}원</b>${x.band ? `<span class="sub">밴드 ${fmt(x.band[0], 0)}~${fmt(x.band[1], 0)}</span>` : ""}` : x.band ? `<span class="band-t">희망</span>${fmt(x.band[0], 0)}~${fmt(x.band[1], 0)}원` : TBD;
      const rng = (f, b) => f ? eokTxt(f) : b ? `<span class="band-t">희망</span>${eokTxt(b[0])}~${eokTxt(b[1])}` : "–";
      return `<tr data-id="${esc(e.name)}"><td><b>${esc(e.name)}</b> <span class="pill p-${esc(e.stage)}">${esc(e.stage)}</span><span class="sub">${esc(x.industry)}</span><span class="sub">${esc(x.products)}</span></td>
        <td>${finSvg(x.fin)}</td>
        <td><span class="sub">수요예측 ${esc(x.bookbuilding || "–")}</span><span class="sub">청약 ${esc(x.subscription || "–")}</span><span class="sub">상장 ${esc(x.listing || "–")}</span></td>
        <td class="num">${price}</td><td class="num">${rng(x.amt_final, x.amt_band)}</td><td class="num">${rng(x.mcap_final, x.mcap_band)}</td>
        <td class="num">${x.inst_comp ? esc(x.inst_comp) : TBD}</td><td class="num">${x.sub_comp ? esc(x.sub_comp) : TBD}</td><td class="num">${x.inst_comp && x.lockup ? esc(x.lockup) : TBD}</td></tr>`;
    }).join("");
    document.querySelectorAll("#deal-table tbody tr").forEach((tr) => tr.onclick = () => { location.hash = "ipo/" + encodeURIComponent(tr.dataset.id); });
  }



  /* ---------------- 홈: IPO 딜 카드 / 주관사 리그테이블 ---------------- */
  const shortUW = (u) => (u || "").replace(/주식회사|\(주\)|㈜|\s/g, "").replace(/증권$/, "증권");
  const uwList = (u) => (u || "").split(/[,·\/]/).map(shortUW).filter(Boolean);
  const offerAmt = (e) => e.deal?.amt_final ?? (e.offer?.amount ? Number(String(e.offer.amount).replace(/[^\d.]/g, "")) : null);
  function snapLine(e) {
    const it = e.filing_snapshot?.items || {};
    const g = (k) => { const key = Object.keys(it).find((x) => x.includes(k)); if (!key) return null; const n = Number(String(it[key]).replace(/[^0-9.-]/g, "")); return isNaN(n) ? null : n / 100; };
    const sv = g("매출"), nv = g("순이익");
    return sv == null ? "" : `청구 당시 매출 ${fmt(sv, 0)}억 · 순이익 <b class="${sign(nv)}">${fmt(nv, 0)}억</b>`;
  }
  function renderHomeDeals() {
    const d = DATA.ipo; if (!d) return;
    const today = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
    const act = d.items.filter((e) => ["공모진행", "상장예정"].includes(e.stage) || (e.stage === "상장완료" && (e.listing_date || "") >= new Date(Date.now() - 10 * 864e5).toISOString().slice(0, 10)))
      .sort((a, b) => ((a.stage === "상장완료") - (b.stage === "상장완료")) || (a.stage === "상장완료" ? (b.listing_date || "").localeCompare(a.listing_date || "") : (a.listing_date || "9999").localeCompare(b.listing_date || "9999"))).slice(0, 12);
    const V = (e) => { const x = e.deal || {};
      const mc = x.mcap_final ?? (x.mcap_band ? x.mcap_band[1] : null), am = x.amt_final ?? (x.amt_band ? x.amt_band[1] : null);
      return { mc, am, fixed: x.mcap_final != null };
    };
    const comp = (s) => { const n = parseFloat(String(s || "").replace(/,/g, "")); return isNaN(n) ? null : n; };
    const maxMc = Math.max(1, ...act.map((e) => V(e).mc || 0));
    const lg = (v) => v == null ? 0 : Math.min(1, Math.log10(Math.max(1, v)) / Math.log10(3000));
    const cbar = (v, cls) => v == null ? '<span class="tbd">미정</span>' : `<span class="cb"><i class="${cls}" style="width:${(lg(v) * 100).toFixed(1)}%"></i></span><b>${fmt(v, v >= 100 ? 0 : 1)}:1</b>`;
    act.sort((a, b) => (V(b).mc != null) - (V(a).mc != null));
    const rows = act.map((e) => {
      const x = e.deal || {}, v = V(e);
      const price = x.final ? `${fmt(x.final, 0)}` : x.band ? `<span class="tbd">${fmt(x.band[0], 0)}~<br>${fmt(x.band[1], 0)}</span>` : e.offer?.price ? fmt(e.offer.price, 0) : '<span class="tbd">미정</span>';
      const next = [["예측", x.bookbuilding || e.offer?.bookbuilding], ["청약", x.subscription || e.offer?.subscription], ["상장", x.listing || e.listing_date]]
        .map(([k, d]) => [k, ((d || "").match(/\d{4}-\d{2}-\d{2}/g) || []).pop()]).find(([, d]) => d && d >= today);
      const when = next ? `${next[0]} ${next[1].slice(5).replace("-", "/")}` : e.stage === "상장완료" ? `상장 ${(e.listing_date || "").slice(5).replace("-", "/")}` : "";
      const perf = e.price?.vs_offer != null ? `<b class="${sign(e.price.vs_offer)}">${arrow(e.price.vs_offer)}${fmt(Math.abs(e.price.vs_offer), 1)}%</b>` : '<span class="tbd">–</span>';
      const uws = uwList(e.underwriter), ind = x.industry || e.industry || "", prod = (x.products || e.products?.text || "").replace(/\s+/g, " ").trim();
      const meta = `${uws.length ? `<span class="uw">${uws.map(esc).join(" · ")}</span>` : '<span class="uw none">주관 미정</span>'}${ind ? `<span class="ind">${esc(ind)}</span>` : ""}${prod ? `<span class="prd">${esc(prod.length > 90 ? prod.slice(0, 90) + "…" : prod)}</span>` : ""}`;
      const mcW = v.mc ? v.mc / maxMc * 100 : 0, amW = v.am ? v.am / maxMc * 100 : 0;
      const nn = (e.news || []).length;
      return `<a class="dr" href="#ipo/${encodeURIComponent(e.name)}" title="${esc(e.name)} 상세 · 기사 ${nn}건">
        <span class="dr-n"><span class="l1"><b>${esc(e.name)}</b> <span class="pill p-${esc(e.stage)}">${esc(e.stage === "상장완료" ? "상장" : e.stage === "공모진행" ? "공모" : e.stage)}</span>${when ? ` <span class="w">${esc(when)}</span>` : ""}${nn ? ` <span class="nw" title="관련 기사 ${nn}건">📰${nn}</span>` : ""}</span><em>${meta}</em></span>
        <span class="dr-p num">${price}</span>
        <span class="dr-m">${v.mc ? `<span class="mb${v.fixed ? "" : " band"}"><i class="mc" style="width:${mcW.toFixed(1)}%"></i><i class="am" style="width:${amW.toFixed(1)}%"></i></span><small>${v.fixed ? "" : "희망 "}${eokTxt(v.mc)} / ${eokTxt(v.am)}</small>` : '<span class="tbd">미정</span>'}</span>
        <span class="dr-c">${cbar(comp(x.inst_comp), "ci")}</span>
        <span class="dr-c">${cbar(comp(x.sub_comp), "cs")}</span>
        <span class="dr-r num">${perf}</span></a>`;
    }).join("");
    $("#home-deals").innerHTML = rows ? `<div class="dr dr-h"><span class="dr-n">회사 · 다음 일정 / <span class="uw">주관사</span> 업종 · 제품</span><span class="dr-p">공모가(원)</span>
        <span class="dr-m"><i class="lg mc"></i>시총 <i class="lg am"></i>공모액</span><span class="dr-c">기관 경쟁률</span><span class="dr-c">청약 경쟁률</span><span class="dr-r">공모가 대비</span></div>${rows}
      <p class="dr-note">막대: 시총·공모금액은 같은 축(최대 ${eokTxt(maxMc)}), 경쟁률은 로그 축(1~3,000:1). 확정 전 값은 희망밴드 상단, 점선 막대. 행을 누르면 실적 그래프·관련 기사·KIND 상세가 열립니다. 출처: KIND·38커뮤니케이션·네이버증권</p>`
      : '<div class="na">진행 중 딜 없음</div>';
  }
  let uwFilter = "";
  function renderLeague() {
    const d = DATA.ipo; if (!d) return;
    const cut = new Date(Date.now() - 365 * 864e5).toISOString().slice(0, 10);
    const m = {};
    d.items.forEach((e) => uwList(e.underwriter).forEach((u) => {
      const r = (m[u] ||= { n: 0, amt: 0, rets: [], act: 0, deals: [] });
      if (e.stage === "상장완료" && (e.listing_date || "") >= cut) {
        r.n++; r.amt += offerAmt(e) || 0; r.deals.push(e);
        if (e.price?.vs_offer != null && !(e.tags || []).includes("스팩")) r.rets.push(e.price.vs_offer);
      }
      if (["공모진행", "예심승인", "예심청구"].includes(e.stage)) { r.act++; r.deals.push(e); }
    }));
    const rows = Object.entries(m).filter(([, r]) => r.n + r.act > 0).sort((a, b) => b[1].amt - a[1].amt || b[1].n - a[1].n);
    $("#league tbody").innerHTML = rows.slice(0, 15).map(([u, r]) => {
      const avg = r.rets.length ? r.rets.reduce((a, b) => a + b, 0) / r.rets.length : null;
      const up = r.rets.filter((v) => v > 0).length;
      const recent = r.deals.sort((a, b) => (b.key_date || "").localeCompare(a.key_date || "")).slice(0, 3).map((e) => `<a href="#ipo/${encodeURIComponent(e.name)}">${esc(e.name)}</a>`).join(", ");
      return `<tr data-uw="${esc(u)}" class="${uwFilter === u ? "on" : ""}"><td><b>${esc(u)}</b></td><td class="num">${r.n}</td><td class="num">${r.amt ? eokTxt(r.amt) : "–"}</td>
        <td class="num ${sign(avg)}">${avg == null ? "–" : `${arrow(avg)} ${fmt(Math.abs(avg), 1)}%`}</td><td class="num">${r.rets.length ? `${up} / ${r.rets.length - up}` : "–"}</td><td class="num">${r.act || "–"}</td><td>${recent}</td></tr>`;
    }).join("");
    document.querySelectorAll("#league tbody tr").forEach((tr) => tr.onclick = (ev) => {
      if (ev.target.tagName === "A") return;
      uwFilter = uwFilter === tr.dataset.uw ? "" : tr.dataset.uw;
      $("#q").value = uwFilter; renderRows(); renderLeague();
      if (uwFilter) $("#ipo-table").scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  /* ---------------- 접속 시 갱신 ---------------- */
  const REPO = "lgj5205-code/ipo-macro-desk";
  const TK = "ipodesk_gh_token", LAST = "ipodesk_last_dispatch";
  const STALE_MKT = 30 * 60e3, STALE_IPO = 6 * 3600e3;
  const kstDate = (t) => { const m = (t || "").match(/(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})/); return m ? new Date(`${m[1]}-${m[2]}-${m[3]}T${m[4]}:${m[5]}:00+09:00`) : null; };
  const ageMin = (t) => { const d = kstDate(t); return d ? Math.round((Date.now() - d) / 60e3) : 1e9; };
  const ageTxt = (m) => m >= 1e9 ? "기록 없음" : m < 60 ? `${m}분 전` : m < 1440 ? `${Math.round(m / 60)}시간 전` : `${Math.round(m / 1440)}일 전`;
  const rbar = (html, warn = false) => { const b = $("#refresh-bar"); b.hidden = !html; b.className = "refresh-bar" + (warn ? " warn" : ""); b.innerHTML = html || ""; };
  async function dispatch(target) {
    const tok = localStorage.getItem(TK);
    const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/update-data.yml/dispatches`, {
      method: "POST", headers: { Authorization: `Bearer ${tok}`, Accept: "application/vnd.github+json" },
      body: JSON.stringify({ ref: "main", inputs: { target } }) });
    if (r.status !== 204) throw new Error(`GitHub ${r.status}`);
    localStorage.setItem(LAST, JSON.stringify({ at: Date.now(), target }));
  }
  async function reloadAll() {
    const [ipo, market, news, reg, status, top] = await Promise.all(["ipo", "market", "news", "regulation", "status", "topnews"].map(load));
    Object.assign(DATA, { ipo: ipo || DATA.ipo, market: market || DATA.market, news: news || DATA.news, reg: reg || DATA.reg, status: status || DATA.status, top: top || DATA.top });
    renderIPO(); renderDeals(); renderLeague(); renderBrief(); renderReg(); renderStatus(); renderHome(); renderHomeDeals();
  }
  function poll(before, target, startedAt) {
    const t0 = Date.now();
    const iv = setInterval(async () => {
      const m = await load("market"), i = await load("ipo");
      const doneM = m && m.updated !== before.m && ageMin(m.updated) < 20;
      const doneI = target !== "all" || (i && i.updated !== before.i);
      const el = Math.round((Date.now() - startedAt) / 60e3);
      if (doneM && doneI) { clearInterval(iv); await reloadAll(); rbar(`✓ 최신 데이터로 갱신했습니다 (${esc(m.updated)})`); setTimeout(() => rbar(""), 8000); return; }
      if (Date.now() - t0 > (target === "all" ? 35 : 12) * 60e3) { clearInterval(iv); rbar(`갱신이 예상보다 오래 걸립니다. <a href="https://github.com/${REPO}/actions" target="_blank" rel="noopener">Actions 실행 상태 보기</a>`, true); return; }
      rbar(`<span class="spin"></span> 최신 데이터 수집 중… ${el}분 경과 (${target === "all" ? "시세·뉴스·IPO, 약 10~25분" : "시세·뉴스, 약 2~4분"}). 완료되면 자동으로 반영됩니다.`);
    }, 30e3);
  }
  async function refreshOnOpen() {
    const mAge = ageMin(DATA.market?.updated), iAge = ageMin(DATA.ipo?.updated);
    if (mAge * 60e3 < STALE_MKT && iAge * 60e3 < STALE_IPO) return;
    const target = iAge * 60e3 >= STALE_IPO ? "all" : "market";
    const tok = localStorage.getItem(TK);
    if (!tok) {
      rbar(`데이터 기준: 시세·뉴스 ${ageTxt(mAge)}, IPO ${ageTxt(iAge)}. 링크를 열 때 자동 갱신하려면 <button id="go-set">갱신 설정</button>에서 토큰을 한 번 등록하세요. <a href="https://github.com/${REPO}/actions/workflows/update-data.yml" target="_blank" rel="noopener">수동 실행</a>`, true);
      $("#go-set").onclick = () => $("#settings").showModal();
      return;
    }
    const before = { m: DATA.market?.updated, i: DATA.ipo?.updated };
    const last = JSON.parse(localStorage.getItem(LAST) || "null");
    let startedAt = Date.now();
    if (last && Date.now() - last.at < 15 * 60e3 && (last.target === target || last.target === "all")) {
      startedAt = last.at;   // 직전에 실행한 수집이 아직 진행 중
    } else {
      try { await dispatch(target); }
      catch (e) { rbar(`자동 갱신 실행 실패 (${esc(e.message)}). 토큰 권한(Actions 읽기·쓰기)과 만료일을 확인하세요. <button id="go-set">갱신 설정</button>`, true); $("#go-set").onclick = () => $("#settings").showModal(); return; }
    }
    rbar(`<span class="spin"></span> 데이터가 ${ageTxt(mAge)} 기준이라 최신 데이터를 수집하고 있습니다. 완료되면 자동 반영됩니다.`);
    poll(before, target, startedAt);
  }
  $("#open-settings").onclick = (ev) => { ev.preventDefault(); $("#gh-token").value = localStorage.getItem(TK) ? "••••••••(저장됨)" : ""; $("#token-msg").textContent = ""; $("#settings").showModal(); };
  $("#save-token").onclick = async () => {
    const v = $("#gh-token").value.trim();
    if (!v || v.startsWith("••")) { $("#token-msg").textContent = "토큰을 붙여넣어 주세요."; return; }
    const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows`, { headers: { Authorization: `Bearer ${v}` } }).catch(() => null);
    if (r && r.ok) { localStorage.setItem(TK, v); $("#token-msg").textContent = "✓ 저장했습니다. 이제 페이지를 열 때 데이터가 오래됐으면 자동으로 갱신합니다."; refreshOnOpen(); }
    else $("#token-msg").textContent = `확인 실패 (${r ? r.status : "네트워크"}) — 저장소 선택과 Actions 권한을 확인하세요.`;
  };
  $("#del-token").onclick = () => { localStorage.removeItem(TK); $("#gh-token").value = ""; $("#token-msg").textContent = "삭제했습니다."; };

  /* ---------------- 부트 ---------------- */
  (async () => {
    const [ipo, market, news, reg, status, top] = await Promise.all(["ipo", "market", "news", "regulation", "status", "topnews"].map(load));
    Object.assign(DATA, { ipo, market, news, reg, status, top });
    const ups = [ipo?.updated, market?.updated, news?.updated].filter(Boolean).sort();
    $("#rail-updated").textContent = ups.length ? `최근 갱신 ${ups[ups.length - 1]}` : "아직 수집 전";
    renderIPO(); renderDeals(); renderLeague(); renderBrief(); renderReg(); renderStatus(); renderHome(); renderHomeDeals();
    refreshOnOpen();
    route();
  })();
})();
