/**
 * Jasoos — vanilla ES-module SPA
 * Routes: / → search, /result/:id → result, /about → about
 */

const WAIT_MESSAGES = [
  "The true computer hackers follow a certain set of ethics that forbids them to profit or cause harm from their activities.",
  "If you think technology can solve your security problems, then you don't understand the problems and you don't understand the technology.",
  "Passwords are like underwear: you don't let people see it, you should change it very often, and you shouldn't share it with strangers.",
  "If you spend more on coffee than on IT security, you will be hacked. What's more, you deserve to be hacked.",
  "If you give a hacker a new toy, the first thing he'll do is take it apart to figure out how it works.",
  "Social engineering has become about 75% of an average hacker's toolkit.",
  "Talk is cheap. Show me the code.",
  "Then you'll see, that it is not the spoon that bends, it is only yourself.",
  "You have to let it all go. Fear, doubt, and disbelief. Free your mind.",
  "Hasta la vista, baby.",
];

const app = document.getElementById("app");

// ─── Router ──────────────────────────────────────────────────────────────────

function route() {
  const path = window.location.pathname;
  if (path === "/" || path === "/wait") return renderSearch();
  if (path === "/about") return renderAbout();
  const resultMatch = path.match(/^\/result\/([^/]+)$/);
  if (resultMatch) return renderResult(resultMatch[1]);
  renderSearch();
}

window.addEventListener("popstate", route);

function navigate(path) {
  window.history.pushState({}, "", path);
  route();
}

// Intercept same-origin <a> clicks so they go through the SPA router
document.addEventListener("click", (e) => {
  const anchor = e.target.closest("a[href]");
  if (!anchor) return;
  const url = new URL(anchor.href, window.location.origin);
  if (url.origin !== window.location.origin) return;
  e.preventDefault();
  navigate(url.pathname);
});

// ─── Views ───────────────────────────────────────────────────────────────────

function renderSearch() {
  app.innerHTML = `
    <div class="row justify-content-center mt-5">
      <div class="col-lg-7 col-md-9">
        <h2 class="mb-4 text-center">Analyse a GitHub Repository</h2>
        <div class="input-group mb-3">
          <input id="repo-url" type="url" class="form-control form-control-lg"
            placeholder="https://github.com/owner/repo" autocomplete="off" required>
          <button id="analyze-btn" class="btn btn-primary btn-lg" type="button">
            <i class="bi bi-search"></i> Analyse
          </button>
        </div>
        <div class="form-check mb-3">
          <input class="form-check-input" type="checkbox" id="prev-commits">
          <label class="form-check-label" for="prev-commits">
            Also scan previous commits for leaked credentials
          </label>
        </div>
        <div id="search-error" class="alert alert-danger d-none" role="alert"></div>
      </div>
    </div>`;

  const btn = document.getElementById("analyze-btn");
  const input = document.getElementById("repo-url");
  const errorBox = document.getElementById("search-error");

  async function submit() {
    const url = input.value.trim();
    const previous = document.getElementById("prev-commits").checked ? "True" : "False";

    if (!url || !url.match(/^https?:\/\/(www\.)?github\.com\/.+/)) {
      showError(errorBox, "Please enter a valid GitHub repository URL.");
      return;
    }
    hideError(errorBox);
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Submitting…';

    try {
      const res = await fetch("/api/analyzer/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url, previous }),
      });
      const data = await res.json();
      if (data.id) {
        navigate(`/result/${data.id}`);
      } else {
        showError(errorBox, data.error || "Unexpected error. Please try again.");
        btn.disabled = false;
        btn.innerHTML = '<i class="bi bi-search"></i> Analyse';
      }
    } catch {
      showError(errorBox, "Network error. Is the server running?");
      btn.disabled = false;
      btn.innerHTML = '<i class="bi bi-search"></i> Analyse';
    }
  }

  btn.addEventListener("click", submit);
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") submit(); });
}

// ─── Result view ─────────────────────────────────────────────────────────────

function renderResult(jobId) {
  app.innerHTML = `<div id="result-root"></div>`;
  let pollTimer = null;

  async function poll() {
    try {
      const res = await fetch(`/api/result/${jobId}`);
      const data = await res.json();
      renderResultState(data, jobId);
      if (data.status === "processing" || data.status === "queued") {
        pollTimer = setTimeout(poll, 2500);
      }
    } catch {
      document.getElementById("result-root").innerHTML =
        `<div class="alert alert-danger mt-4">Network error while polling. <a href="/">Try again</a></div>`;
    }
  }

  // Cancel polling when we navigate away
  window.addEventListener("popstate", () => clearTimeout(pollTimer), { once: true });
  poll();
}

function renderResultState(data, jobId) {
  const root = document.getElementById("result-root");
  if (!root) return;

  if (data.status === "processing") {
    const quote = WAIT_MESSAGES[Math.floor(Math.random() * WAIT_MESSAGES.length)];
    root.innerHTML = `
      <div class="text-center mt-5">
        <div class="spinner-border text-primary mb-3" role="status">
          <span class="visually-hidden">Loading…</span>
        </div>
        <p class="fs-5 fst-italic text-muted">"${escapeHtml(quote)}"</p>
        <p class="text-secondary">Currently processing: <code>${escapeHtml(data.current_file || "…")}</code></p>
      </div>`;
    return;
  }

  if (data.status === "queued") {
    root.innerHTML = `
      <div class="text-center mt-5">
        <h4>Your request has been queued.</h4>
        <p class="text-muted">Please wait — analysis will start shortly.</p>
        <div class="spinner-grow text-secondary" role="status"></div>
      </div>`;
    return;
  }

  if (data.status === "error") {
    root.innerHTML = `
      <div class="alert alert-danger mt-4">
        <strong>Error:</strong> ${escapeHtml(data.error || "Unknown error")}
        <hr>
        <a href="/" class="btn btn-sm btn-outline-danger">Try another URL</a>
      </div>`;
    return;
  }

  if (data.status === "success") {
    const report = data.report || {};
    const fileCount = Object.keys(report).length;

    if (fileCount === 0) {
      root.innerHTML = `
        <div class="alert alert-success mt-4">
          <i class="bi bi-shield-check me-2"></i>
          No security issues found.
          <hr>
          <a href="/" class="btn btn-sm btn-outline-success">Analyse another repo</a>
        </div>`;
      return;
    }

    // Count total issues
    let totalIssues = 0;
    for (const fileReport of Object.values(report)) {
      for (const issues of Object.values(fileReport.commits || {})) {
        totalIssues += issues.length;
      }
    }

    let html = `
      <div class="d-flex align-items-center justify-content-between mt-3 mb-4">
        <h4 class="mb-0">
          <i class="bi bi-bug me-2 text-warning"></i>
          ${totalIssues} issue${totalIssues !== 1 ? "s" : ""} found across ${fileCount} file${fileCount !== 1 ? "s" : ""}
        </h4>
        <a href="/" class="btn btn-outline-secondary btn-sm">Analyse another</a>
      </div>`;

    for (const [filename, fileReport] of Object.entries(report)) {
      html += `
        <div class="card mb-4 shadow-sm">
          <div class="card-header bg-light">
            <code class="fw-semibold">${escapeHtml(filename)}</code>
          </div>
          <div class="card-body p-0">`;

      if (fileReport.error) {
        html += `
          <div class="alert alert-warning m-3 mb-0">
            Parse error: ${escapeHtml(fileReport.error)}
            ${fileReport.commit ? `<br><small class="text-muted">Commit: ${escapeHtml(fileReport.commit)}</small>` : ""}
          </div>`;
      }

      for (const [commitId, issues] of Object.entries(fileReport.commits || {})) {
        const commitLabel = commitId === "HEAD" ? "HEAD" : commitId.slice(0, 10);
        html += `
          <div class="p-3 pb-0">
            <small class="text-muted"><i class="bi bi-git me-1"></i>Commit: <code>${escapeHtml(commitLabel)}</code></small>
          </div>
          <div class="table-responsive">
            <table class="table table-sm table-hover mb-0">
              <thead class="table-dark">
                <tr>
                  <th>Issue</th>
                  <th>Severity</th>
                  <th>Confidence</th>
                  <th>Location</th>
                  <th>Description</th>
                </tr>
              </thead>
              <tbody>`;

        for (const issue of issues) {
          const severityClass = severityBadge(issue.severity);
          html += `
                <tr>
                  <td><code>${escapeHtml(issue.issue || "")}</code></td>
                  <td><span class="badge ${severityClass}">${escapeHtml(issue.severity || "")}</span></td>
                  <td>${escapeHtml(issue.confidence || "")}</td>
                  <td><small class="text-muted">${escapeHtml(issue.location || "")}</small></td>
                  <td>${escapeHtml(issue.text || "")}</td>
                </tr>`;
        }

        html += `</tbody></table></div>`;
      }

      html += `</div></div>`;
    }

    root.innerHTML = html;
  }
}

// ─── About view ──────────────────────────────────────────────────────────────

function renderAbout() {
  app.innerHTML = `
    <div class="row justify-content-center mt-5">
      <div class="col-lg-7">
        <h3>About Jasoos</h3>
        <p>
          Jasoos (Hindi for <em>Detective</em>) is a static security code analyser for Python.
          It clones a GitHub repository, walks all <code>.py</code> files, and runs AST-based
          checks for common vulnerabilities: SQL injection, exposed credentials, dangerous imports,
          debug mode enabled, CSRF exemptions, shell injection, and more.
        </p>
        <p>
          Optionally, it also scans the git commit history to detect credentials that were committed
          in the past but later removed.
        </p>
        <p>
          You can read more at <a href="https://gyani.net" target="_blank" rel="noopener">gyani.net</a>.
        </p>
        <a href="/" class="btn btn-primary">Analyse a repository</a>
      </div>
    </div>`;
}

// ─── Helpers ─────────────────────────────────────────────────────────────────

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function severityBadge(severity) {
  switch ((severity || "").toLowerCase()) {
    case "high":   return "bg-danger";
    case "medium": return "bg-warning text-dark";
    case "low":    return "bg-info text-dark";
    default:       return "bg-secondary";
  }
}

function showError(el, msg) {
  el.textContent = msg;
  el.classList.remove("d-none");
}

function hideError(el) {
  el.classList.add("d-none");
}

// ─── Boot ────────────────────────────────────────────────────────────────────

route();
