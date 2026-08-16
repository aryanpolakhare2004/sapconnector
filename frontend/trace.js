/*
 * Structured rendering of the per-turn MCP "tools used" trace, replacing a
 * raw JSON dump with a compact, tool-aware summary + expandable detail.
 * Depends on escapeHtml() and renderMarkdown() from markdown.js.
 */
const TOOL_META = {
  search_sap_code: { icon: "\u{1F50D}", label: "Searched repo" },
  read_source_file: { icon: "\u{1F4C4}", label: "Read file" },
  list_repo_files: { icon: "\u{1F4C1}", label: "Listed files" },
  lookup_clean_abap_rule: { icon: "\u{1F4D8}", label: "Guideline lookup" },
  sap_read_only_query: { icon: "\u{1F50C}", label: "Live SAP query" },
  search_web: { icon: "\u{1F310}", label: "Web search" },
};

function scoreBadge(score) {
  return `<span class="score-badge">${(score * 100).toFixed(0)}%</span>`;
}

function summarizeToolCall(tool, args, result) {
  switch (tool) {
    case "search_sap_code": {
      const n = result?.results?.length ?? 0;
      return `"${args.query}" → ${n} result${n === 1 ? "" : "s"} (${result?.method ?? "?"})`;
    }
    case "read_source_file":
      return result?.error ? `${args.path} — ${result.error}` : args.path;
    case "list_repo_files": {
      const n = result?.files?.length ?? 0;
      return `"${args.pattern}" → ${n} file${n === 1 ? "" : "s"}`;
    }
    case "lookup_clean_abap_rule":
      return result?.found ? `${args.topic} → "${result.title}"` : `${args.topic} → not found`;
    case "sap_read_only_query":
      return result?.configured ? args.entity_set : `${args.entity_set} — not configured`;
    case "search_web":
      return result?.configured
        ? `"${args.query}"`
        : `"${args.query}" — not configured`;
    default:
      return JSON.stringify(args);
  }
}

function renderToolBody(tool, args, result) {
  switch (tool) {
    case "search_sap_code": {
      if (!result?.results?.length) return "<p class='trace-empty'>No results.</p>";
      return result.results
        .map(
          (r) => `
        <div class="result-item">
          <div class="result-path">${escapeHtml(r.path)} ${scoreBadge(r.score)}</div>
          <pre class="code-block small"><code>${escapeHtml(r.snippet)}</code></pre>
        </div>`
        )
        .join("");
    }

    case "read_source_file": {
      if (result?.error) return `<p class="trace-error">${escapeHtml(result.error)}</p>`;
      return `<pre class="code-block small"><code>${escapeHtml(result?.content ?? "")}</code></pre>`;
    }

    case "list_repo_files": {
      if (!result?.files?.length) return "<p class='trace-empty'>No files matched.</p>";
      return `<ul class="file-list">${result.files
        .map((f) => `<li><code>${escapeHtml(f)}</code></li>`)
        .join("")}</ul>`;
    }

    case "lookup_clean_abap_rule": {
      if (!result?.found) {
        const topics = (result?.available_topics ?? []).map(escapeHtml).join(", ");
        return `<p class="trace-empty">No matching topic. Available: ${topics}</p>`;
      }
      const rules = (result.rules ?? [])
        .map((r) => `<li>${escapeHtml(r)}</li>`)
        .join("");
      return `<p class="trace-source">${escapeHtml(result.source ?? "")}</p><ul>${rules}</ul>`;
    }

    case "sap_read_only_query": {
      if (!result?.configured) {
        return `<p class="trace-empty">${escapeHtml(result?.message ?? "Not configured.")}</p>`;
      }
      if (result.error) return `<p class="trace-error">${escapeHtml(result.error)}</p>`;
      return `<pre class="code-block small"><code>${escapeHtml(JSON.stringify(result.data ?? {}, null, 2))}</code></pre>`;
    }

    case "search_web": {
      if (!result?.configured) {
        return `<p class="trace-empty">${escapeHtml(result?.message ?? "Not configured.")}</p>`;
      }
      if (result.error) return `<p class="trace-error">${escapeHtml(result.error)}</p>`;
      let html = renderMarkdown(result.answer ?? "");
      if (result.sources?.length) {
        const urlRe = /URL:\s*(\S+)/;
        html += '<div class="web-sources"><span class="trace-source">Sources fetched:</span><ul>';
        for (const s of result.sources) {
          const match = urlRe.exec(s.output_excerpt ?? "");
          html += match
            ? `<li><a href="${match[1]}" target="_blank" rel="noopener noreferrer">${escapeHtml(match[1])}</a></li>`
            : `<li>${escapeHtml(s.tool ?? "tool")} call</li>`;
        }
        html += "</ul></div>";
      }
      return html;
    }

    default:
      return `<pre class="code-block small"><code>${escapeHtml(JSON.stringify(result, null, 2))}</code></pre>`;
  }
}

function renderTrace(trace) {
  const items = trace
    .map(({ tool, arguments: args, result }) => {
      const meta = TOOL_META[tool] || { icon: "\u{1F527}", label: tool };
      const summary = summarizeToolCall(tool, args, result);
      const body = renderToolBody(tool, args, result);
      return `
        <details class="tool-call">
          <summary>
            <span class="tool-icon">${meta.icon}</span>
            <span class="tool-label">${escapeHtml(meta.label)}</span>
            <span class="tool-summary">${escapeHtml(summary)}</span>
          </summary>
          <div class="tool-call-body">${body}</div>
        </details>`;
    })
    .join("");

  return `<details class="trace"><summary>Tools used (${trace.length})</summary><div class="trace-list">${items}</div></details>`;
}
