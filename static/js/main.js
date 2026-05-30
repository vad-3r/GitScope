/**
 * GitScope — main.js
 * ==================
 * All client-side logic: form handling, API calls, DOM rendering,
 * sort logic, and insight generation.
 *
 * Architecture:
 *  - Page detection at bottom of file routes to the correct init function.
 *  - initIndexPage()  handles the landing page search form.
 *  - initReportPage() handles the report page data fetch and render pipeline.
 *
 * Conventions:
 *  - async/await throughout; no Promise chains.
 *  - Each logical section is separated with a banner comment.
 *  - Every non-trivial DOM operation has an inline comment.
 */

'use strict';

/* ═══════════════════════════════════════════════════════════════════════════
   CONSTANTS & CONFIGURATION
   ═══════════════════════════════════════════════════════════════════════════ */

/** Maximum number of repo rows visible before "Show more" appears. */
const INITIAL_REPO_COUNT = 10;

/**
 * Official GitHub Linguist colour map for the top 20 languages.
 * Used to colour language bar fills and dots throughout the UI.
 * Keys are lowercase, spaces replaced with hyphens to match CSS class names.
 */
const LANG_COLORS = {
  python:      '#3572A5',
  javascript:  '#f1e05a',
  typescript:  '#3178c6',
  java:        '#b07219',
  go:          '#00ADD8',
  rust:        '#dea584',
  'c++':       '#f34b7d',
  c:           '#555555',
  'c#':        '#178600',
  ruby:        '#701516',
  php:         '#4F5D95',
  swift:       '#F05138',
  kotlin:      '#A97BFF',
  shell:       '#89e051',
  html:        '#e34c26',
  css:         '#563d7c',
  vue:         '#41b883',
  dart:        '#00B4AB',
  scala:       '#c22d40',
  haskell:     '#5e5086',
};

/** Fallback colour for languages not in the map above. */
const LANG_DEFAULT_COLOR = '#f0a500';


/* ═══════════════════════════════════════════════════════════════════════════
   UTILITY FUNCTIONS
   ═══════════════════════════════════════════════════════════════════════════ */

/**
 * Retrieve the official colour for a programming language.
 *
 * @param {string} lang - Language name as returned by GitHub API.
 * @returns {string} Hex colour string.
 */
function getLangColor(lang) {
  if (!lang) return LANG_DEFAULT_COLOR;
  return LANG_COLORS[lang.toLowerCase()] ?? LANG_DEFAULT_COLOR;
}

/**
 * Format a raw integer as a compact human-readable number.
 * Examples: 999 → "999", 1500 → "1.5k", 1200000 → "1.2M"
 *
 * @param {number} n - The integer to format.
 * @returns {string} Compact string.
 */
function humanNumber(n) {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000)     return `${(n / 1_000).toFixed(1)}k`;
  return String(n);
}

/**
 * Escape a string so it can be safely inserted into innerHTML.
 * Prevents XSS from GitHub bio or description fields.
 *
 * @param {string} str - Raw string.
 * @returns {string} HTML-escaped string.
 */
function escHtml(str) {
  const d = document.createElement('div');
  d.textContent = str;
  return d.innerHTML;
}

/**
 * Show an element by removing its `hidden` attribute.
 * @param {HTMLElement} el
 */
function show(el) { el.hidden = false; }

/**
 * Hide an element by setting its `hidden` attribute.
 * @param {HTMLElement} el
 */
function hide(el) { el.hidden = true; }

/**
 * Convert kilobytes to a human-friendly string (KB / MB).
 *
 * @param {number} kb - Kilobytes.
 * @returns {string}
 */
function formatKB(kb) {
  if (kb >= 1024) return `${(kb / 1024).toFixed(1)} MB`;
  return `${kb} KB`;
}


/* ═══════════════════════════════════════════════════════════════════════════
   LANDING PAGE — INDEX PAGE LOGIC
   ═══════════════════════════════════════════════════════════════════════════ */

/**
 * Initialise the landing page (index.html).
 *
 * Attaches:
 *  - Form submit handler on #analyse-form
 *  - Click handlers on .example-btn quick-links
 *
 * On submit: calls the /analyse API, shows a loading state on the button,
 * and navigates to /report/<username> on success or shows an inline error.
 */
function initIndexPage() {
  const form      = document.getElementById('analyse-form');
  const input     = document.getElementById('username-input');
  const btn       = document.getElementById('analyse-btn');
  const errorEl   = document.getElementById('search-error');
  const exampleBtns = document.querySelectorAll('.example-btn');

  if (!form) return; // safety guard — not on index page

  // ── Quick-link buttons pre-fill the input ──────────────────────────────
  exampleBtns.forEach(exBtn => {
    exBtn.addEventListener('click', () => {
      input.value = exBtn.dataset.username;
      input.focus();
    });
  });

  // ── Form submit ────────────────────────────────────────────────────────
  form.addEventListener('submit', async (e) => {
    e.preventDefault(); // prevent full page reload

    const username = input.value.trim();

    // Client-side validation
    if (!username) {
      showFormError(errorEl, 'Please enter a GitHub username.');
      return;
    }
    if (username.length > 39) {
      showFormError(errorEl, 'GitHub usernames are max 39 characters.');
      return;
    }

    // Clear any previous error and enter loading state
    clearFormError(errorEl);
    setButtonLoading(btn, true);

    try {
      await submitAnalyse(username, errorEl);
    } finally {
      // Always restore button — even if navigation happened, this is safe
      setButtonLoading(btn, false);
    }
  });
}

/**
 * Call POST /analyse with the given username, then navigate to the report
 * page on success, or surface the API error inline.
 *
 * @param {string}      username - GitHub login handle.
 * @param {HTMLElement} errorEl  - Element to display errors in.
 */
async function submitAnalyse(username, errorEl) {
  let response;

  try {
    response = await fetch('/analyse', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ username }),
    });
  } catch (networkErr) {
    // fetch() itself threw — network is down or Flask server not running
    showFormError(errorEl, 'Could not reach the server. Is Flask running?');
    return;
  }

  if (!response.ok) {
    // Parse the error JSON returned by the Flask routes
    let errData = {};
    try { errData = await response.json(); } catch {}

    const msg = errData.error === 'User not found'
      ? `GitHub user "${username}" doesn't exist.`
      : errData.error === 'Rate limited'
        ? `GitHub API rate limit hit. Try again at ${errData.reset_at || 'later'}.`
        : errData.error || `Unexpected error (HTTP ${response.status}).`;

    showFormError(errorEl, msg);
    return;
  }

  // Success — navigate to the report page (data will be re-fetched by JS there)
  window.location.href = `/report/${encodeURIComponent(username)}`;
}

/**
 * Display an error message inside the form's error paragraph.
 *
 * @param {HTMLElement} el  - The error paragraph element.
 * @param {string}      msg - Message text.
 */
function showFormError(el, msg) {
  el.textContent = msg;
  show(el);
}

/**
 * Clear and hide the form error element.
 *
 * @param {HTMLElement} el
 */
function clearFormError(el) {
  el.textContent = '';
  hide(el);
}

/**
 * Toggle the analyse button's visual loading state.
 * Adds/removes the "loading" class which CSS uses to show the spinner.
 *
 * @param {HTMLElement} btn      - The button element.
 * @param {boolean}     isLoading - Whether to enter loading state.
 */
function setButtonLoading(btn, isLoading) {
  btn.classList.toggle('loading', isLoading);
  btn.disabled = isLoading;
}


/* ═══════════════════════════════════════════════════════════════════════════
   REPORT PAGE — ORCHESTRATION
   ═══════════════════════════════════════════════════════════════════════════ */

/**
 * Initialise the report page (report.html).
 *
 * Reads the username from `window.GITSCOPE_USERNAME` (injected by Jinja),
 * calls POST /analyse, then hands the result to the render pipeline.
 * Manages the three page states: loading → content OR loading → error.
 */
async function initReportPage() {
  const username    = window.GITSCOPE_USERNAME;
  const loadingEl   = document.getElementById('loading-state');
  const errorEl     = document.getElementById('error-state');
  const contentEl   = document.getElementById('report-content');

  if (!username) {
    // Shouldn't happen, but guard against missing Jinja variable
    showReportError(loadingEl, errorEl, 'No username provided.');
    return;
  }

  let response;
  try {
    response = await fetch('/analyse', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ username }),
    });
  } catch {
    showReportError(loadingEl, errorEl, 'Could not reach the server.');
    return;
  }

  if (!response.ok) {
    let errData = {};
    try { errData = await response.json(); } catch {}
    const msg = buildReportErrorMessage(errData, username);
    showReportError(loadingEl, errorEl, msg, errData.error);
    return;
  }

  const data = await response.json();

  // ── Render all sections ─────────────────────────────────────────────────
  renderProfileCard(data.profile);
  renderScoreCard(data.score);
  renderLanguageCharts(data.stats.languages);
  renderHighlights(data.stats.most_starred_repo, data.stats.most_recent_repo);
  renderInsights(data);
  renderRepoTable(data.repos, data.stats, username);

  // ── Transition: hide loading, show content ─────────────────────────────
  hide(loadingEl);
  hide(errorEl);
  show(contentEl);

  // Update page title now that we know the display name
  const displayName = data.profile.name || username;
  document.title = `${displayName} (@${username}) — GitScope`;
}

/**
 * Build a human-readable error message for the report page error state.
 *
 * @param {Object} errData - Error JSON from the API.
 * @param {string} username
 * @returns {string}
 */
function buildReportErrorMessage(errData, username) {
  if (errData.error === 'User not found') {
    return `GitHub user "${username}" doesn't exist or is a private account.`;
  }
  if (errData.error === 'Rate limited') {
    return `GitHub API rate limit reached. Resets at ${errData.reset_at || 'unknown time'}.`;
  }
  return errData.error || 'An unexpected error occurred. Please try again.';
}

/**
 * Transition the report page into the error state.
 *
 * @param {HTMLElement} loadingEl - The loading overlay to hide.
 * @param {HTMLElement} errorEl   - The error overlay to show.
 * @param {string}      message   - Human-readable error message.
 * @param {string}      [title]   - Optional short title (defaults to "Error").
 */
function showReportError(loadingEl, errorEl, message, title) {
  hide(loadingEl);
  document.getElementById('error-title').textContent = title || 'Something went wrong';
  document.getElementById('error-message').textContent = message;
  show(errorEl);
}


/* ═══════════════════════════════════════════════════════════════════════════
   RENDER — PROFILE CARD
   ═══════════════════════════════════════════════════════════════════════════ */

/**
 * Populate the profile card section with user data.
 *
 * @param {Object} profile - Profile object from the /analyse response.
 */
function renderProfileCard(profile) {
  // Avatar
  const avatarEl = document.getElementById('profile-avatar');
  avatarEl.src = profile.avatar_url || '';
  avatarEl.alt = `${profile.login}'s avatar`;

  // Name & login
  document.getElementById('profile-name').textContent = profile.name || profile.login;
  document.getElementById('profile-login-text').textContent = profile.login;
  document.getElementById('profile-login-link').href = profile.html_url;

  // Bio (omit if empty)
  const bioEl = document.getElementById('profile-bio');
  if (profile.bio) {
    bioEl.textContent = profile.bio;
  } else {
    bioEl.hidden = true;
  }

  // Build pill badges for location / blog / twitter
  const badgesContainer = document.getElementById('profile-badges');
  const badges = [];

  if (profile.location) {
    badges.push(buildBadge(
      '📍',
      escHtml(profile.location)
    ));
  }
  if (profile.blog) {
    const url = profile.blog.startsWith('http') ? profile.blog : `https://${profile.blog}`;
    badges.push(buildBadge(
      '🔗',
      `<a href="${url}" target="_blank" rel="noopener">${escHtml(profile.blog)}</a>`
    ));
  }
  if (profile.twitter_username) {
    badges.push(buildBadge(
      '𝕏',
      `<a href="https://twitter.com/${escHtml(profile.twitter_username)}" target="_blank" rel="noopener">@${escHtml(profile.twitter_username)}</a>`
    ));
  }

  badgesContainer.innerHTML = badges.join('');

  // Stats row
  document.getElementById('stat-followers').textContent = humanNumber(profile.followers ?? 0);
  document.getElementById('stat-following').textContent = humanNumber(profile.following ?? 0);
  document.getElementById('stat-repos').textContent     = humanNumber(profile.public_repos ?? 0);
  document.getElementById('stat-age').textContent       = profile.account_age || '—';
}

/**
 * Build an HTML string for a profile badge pill.
 *
 * @param {string} icon    - Emoji or short label.
 * @param {string} content - Inner HTML content (may include anchor).
 * @returns {string} HTML string for a badge span.
 */
function buildBadge(icon, content) {
  return `<span class="profile-badge" role="listitem">${icon} ${content}</span>`;
}


/* ═══════════════════════════════════════════════════════════════════════════
   RENDER — SCORE CARD
   ═══════════════════════════════════════════════════════════════════════════ */

/**
 * Populate the developer score card: arc animation, grade, verdict, breakdown bars.
 *
 * @param {Object} score - Score object from the /analyse response.
 */
function renderScoreCard(score) {
  const total   = score.total   ?? 0;
  const grade   = score.grade   ?? '—';
  const verdict = score.verdict ?? '';

  // Update numeric display
  document.getElementById('score-number').textContent = total;
  document.getElementById('score-grade').textContent  = grade;
  document.getElementById('score-verdict').textContent = verdict;

  // ── Animate the SVG arc ────────────────────────────────────────────────
  // The arc circumference for r=52 is 2πr ≈ 326.73
  const CIRCUMFERENCE = 2 * Math.PI * 52; // ≈ 326.73
  const filled  = (total / 100) * CIRCUMFERENCE;
  const gap     = CIRCUMFERENCE - filled;

  const arcEl = document.getElementById('score-arc-progress');
  // Apply after a brief delay so the CSS transition is visible
  requestAnimationFrame(() => {
    arcEl.style.strokeDasharray = `${filled} ${gap}`;
  });

  // ── Score breakdown bars ───────────────────────────────────────────────
  const breakdownEl = document.querySelector('.score-breakdown');
  const labels = {
    language_diversity:    'Language Diversity',
    activity_recency:      'Activity Recency',
    documentation_quality: 'Documentation Quality',
    community_traction:    'Community Traction',
    profile_completeness:  'Profile Completeness',
  };

  let breakdownHtml = '';
  for (const [key, label] of Object.entries(labels)) {
    const pts    = score.breakdown?.[key] ?? 0;
    const pct    = (pts / 20) * 100; // each category is out of 20

    breakdownHtml += `
      <div class="breakdown-item" role="listitem">
        <span class="breakdown-label">${label}</span>
        <span class="breakdown-value">${pts}<span style="color:var(--text-muted);font-weight:400">/20</span></span>
        <div class="breakdown-track">
          <div class="breakdown-fill" style="width:0%" data-target="${pct}%"></div>
        </div>
      </div>`;
  }
  breakdownEl.innerHTML = breakdownHtml;

  // Animate the breakdown bars after the HTML is in the DOM
  requestAnimationFrame(() => {
    breakdownEl.querySelectorAll('.breakdown-fill').forEach(fill => {
      fill.style.width = fill.dataset.target;
    });
  });
}


/* ═══════════════════════════════════════════════════════════════════════════
   RENDER — LANGUAGE CHARTS
   ═══════════════════════════════════════════════════════════════════════════ */

/**
 * Render the two side-by-side language bar charts:
 *   Left: top languages by repo count
 *   Right: top languages by estimated KB
 *
 * @param {Object} languages - { by_count: [...], by_bytes: [...] }
 */
function renderLanguageCharts(languages) {
  renderLangBars(
    document.getElementById('lang-bars-count'),
    languages.by_count,
    'count',
    v => String(v)  // display raw count
  );

  renderLangBars(
    document.getElementById('lang-bars-bytes'),
    languages.by_bytes,
    'bytes',
    formatKB       // display as KB/MB
  );
}

/**
 * Render a single horizontal bar chart for language data.
 *
 * Each bar width is relative to the maximum value in the dataset,
 * giving proportional visual comparison.
 *
 * @param {HTMLElement} container  - The element to render bars into.
 * @param {Array}       items      - [{ language, <valueKey> }, ...]
 * @param {string}      valueKey   - 'count' or 'bytes'
 * @param {Function}    formatFn   - Function to format the value for display.
 */
function renderLangBars(container, items, valueKey, formatFn) {
  if (!items || items.length === 0) {
    container.innerHTML = '<p style="color:var(--text-subtle);font-size:.8rem">No data</p>';
    return;
  }

  // Find max value to calculate proportional widths
  const maxVal = Math.max(...items.map(i => i[valueKey]));

  const html = items.map(item => {
    const lang    = item.language || 'Unknown';
    const val     = item[valueKey];
    const pct     = maxVal > 0 ? (val / maxVal) * 100 : 0;
    const color   = getLangColor(lang);
    const display = formatFn(val);

    return `
      <div class="lang-bar-item" role="listitem">
        <span class="lang-name" title="${escHtml(lang)}">${escHtml(lang)}</span>
        <div class="lang-track">
          <div class="lang-fill" style="width:0%; background:${color}" data-target="${pct}%"></div>
        </div>
        <span class="lang-count">${escHtml(display)}</span>
      </div>`;
  }).join('');

  container.innerHTML = html;

  // Animate bars after paint
  requestAnimationFrame(() => {
    container.querySelectorAll('.lang-fill').forEach(fill => {
      fill.style.width = fill.dataset.target;
    });
  });
}


/* ═══════════════════════════════════════════════════════════════════════════
   RENDER — REPOSITORY HIGHLIGHTS
   ═══════════════════════════════════════════════════════════════════════════ */

/**
 * Populate the "Most Starred" and "Most Recently Active" highlight cards.
 *
 * @param {Object|null} starredRepo - Repo object or null.
 * @param {Object|null} recentRepo  - Repo object or null.
 */
function renderHighlights(starredRepo, recentRepo) {
  renderHighlightCard(document.getElementById('starred-repo-content'), starredRepo);
  renderHighlightCard(document.getElementById('recent-repo-content'),  recentRepo);
}

/**
 * Render the inner content of a highlight repo card.
 *
 * @param {HTMLElement}  container - The card content element.
 * @param {Object|null}  repo      - Repo object or null if no data.
 */
function renderHighlightCard(container, repo) {
  if (!repo) {
    container.innerHTML = '<p style="color:var(--text-muted);font-size:.85rem">No data available.</p>';
    return;
  }

  const lang  = repo.language || '';
  const color = getLangColor(lang);

  container.innerHTML = `
    <div class="highlight-repo-name">
      <a href="${repo.html_url}" target="_blank" rel="noopener">${escHtml(repo.name)}</a>
    </div>
    <p class="highlight-repo-desc">${escHtml(repo.description || 'No description provided.')}</p>
    <div class="highlight-meta">
      ${lang ? `
        <span class="meta-item">
          <span class="lang-dot" style="background:${color}"></span>
          ${escHtml(lang)}
        </span>` : ''}
      <span class="meta-item">
        <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
          <path d="M8 .25a.75.75 0 01.673.418l1.882 3.815 4.21.612a.75.75 0 01.416 1.279l-3.046 2.97.719 4.192a.75.75 0 01-1.088.791L8 12.347l-3.766 1.98a.75.75 0 01-1.088-.79l.72-4.194L.873 6.374a.75.75 0 01.416-1.28l4.21-.611L7.327.668A.75.75 0 018 .25z"/>
        </svg>
        ${humanNumber(repo.stargazers_count ?? 0)}
      </span>
      <span class="meta-item">
        <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
          <path d="M5 3.25a.75.75 0 11-1.5 0 .75.75 0 011.5 0zm0 2.122a2.25 2.25 0 10-1.5 0v.878A2.25 2.25 0 005.75 8.5h1.5v2.128a2.251 2.251 0 101.5 0V8.5h1.5a2.25 2.25 0 002.25-2.25v-.878a2.25 2.25 0 10-1.5 0v.878a.75.75 0 01-.75.75h-4.5A.75.75 0 015 6.25v-.878zm3.75 7.378a.75.75 0 11-1.5 0 .75.75 0 011.5 0zm3-8.75a.75.75 0 11-1.5 0 .75.75 0 011.5 0z"/>
        </svg>
        ${humanNumber(repo.forks_count ?? 0)}
      </span>
      <span class="meta-item" title="${repo.pushed_at ?? ''}">
        Pushed ${repo.pushed_at_human ?? '—'}
      </span>
    </div>`;
}


/* ═══════════════════════════════════════════════════════════════════════════
   RENDER — INSIGHTS
   ═══════════════════════════════════════════════════════════════════════════ */

/**
 * Generate and render 4–6 plain-English insight strings from the analysis data.
 * Insights are drawn directly from computed statistics — no hardcoded strings.
 *
 * @param {Object} data - Full analysis object from /analyse.
 */
function renderInsights(data) {
  const { profile, stats, score } = data;
  const insights = generateInsights(profile, stats, score);

  const listEl = document.getElementById('insights-list');
  listEl.innerHTML = insights.map((ins, i) => `
    <li class="insight-item" role="listitem" style="animation-delay:${i * 0.07}s">
      <span class="insight-icon" aria-hidden="true">${ins.icon}</span>
      <span>${escHtml(ins.text)}</span>
    </li>`).join('');
}

/**
 * Build the array of insight objects from the analysis data.
 *
 * Each insight has:
 *  - icon {string}: An emoji conveying the tone of the insight.
 *  - text {string}: A plain-English observation.
 *
 * @param {Object} profile - Profile data.
 * @param {Object} stats   - Computed stats.
 * @param {Object} score   - Score breakdown.
 * @returns {Array<{icon: string, text: string}>}
 */
function generateInsights(profile, stats, score) {
  const insights = [];
  const name = profile.name || `@${profile.login}`;

  // ── Insight 1: Top language ──────────────────────────────────────────────
  if (stats.languages?.by_count?.length > 0) {
    const top = stats.languages.by_count[0];
    const langCount = top.count;
    const total     = stats.original_repos || 1;
    insights.push({
      icon: '💻',
      text: `${name}'s most-used language is ${top.language}, appearing in ${langCount} of ${total} original repositor${total === 1 ? 'y' : 'ies'}.`,
    });
  }

  // ── Insight 2: Activity recency ──────────────────────────────────────────
  if (stats.avg_days_since_push > 0) {
    const days = Math.round(stats.avg_days_since_push);
    if (days <= 7) {
      insights.push({ icon: '🔥', text: `Extremely active — the average repo was pushed to just ${days} day${days !== 1 ? 's' : ''} ago.` });
    } else if (days <= 30) {
      insights.push({ icon: '✅', text: `Good activity cadence — repos are pushed to on average every ${days} days.` });
    } else if (days <= 90) {
      insights.push({ icon: '🕐', text: `Moderate activity — the average repo hasn't been touched in ${days} days. Consider a push to keep things fresh.` });
    } else {
      insights.push({ icon: '😴', text: `Low recent activity — no repos have been updated in an average of ${days} days.` });
    }
  }

  // ── Insight 3: Documentation ratio ──────────────────────────────────────
  const descRatio = stats.description_ratio ?? 0;
  if (stats.total_repos > 0) {
    if (descRatio >= 80) {
      insights.push({ icon: '📖', text: `${descRatio}% of repositories have descriptions — excellent documentation habit.` });
    } else if (descRatio >= 50) {
      insights.push({ icon: '📝', text: `${descRatio}% of repositories have descriptions. Adding descriptions to the remaining ${stats.no_description_repos} would improve discoverability.` });
    } else {
      insights.push({ icon: '⚠️', text: `Only ${descRatio}% of repositories have descriptions. Adding them to the ${stats.no_description_repos} undescribed repos would significantly improve the profile's professionalism.` });
    }
  }

  // ── Insight 4: Stars traction ────────────────────────────────────────────
  if (stats.total_stars > 0) {
    const perRepo = stats.total_repos > 0
      ? (stats.total_stars / stats.total_repos).toFixed(1)
      : 0;
    insights.push({
      icon: '⭐',
      text: `${humanNumber(stats.total_stars)} total star${stats.total_stars !== 1 ? 's' : ''} across all repositories — an average of ${perRepo} per repo.`,
    });
  } else if (stats.total_repos > 0) {
    insights.push({
      icon: '🌱',
      text: `No public stars yet. Sharing projects in relevant communities could grow visibility quickly.`,
    });
  }

  // ── Insight 5: Fork ratio ─────────────────────────────────────────────────
  if (stats.fork_repos > 0 && stats.total_repos > 0) {
    const forkPct = Math.round((stats.fork_repos / stats.total_repos) * 100);
    if (forkPct > 60) {
      insights.push({
        icon: '🍴',
        text: `${forkPct}% of repositories are forks. The score focuses on original work — more original repos would raise it.`,
      });
    }
  }

  // ── Insight 6: Profile completeness nudge ────────────────────────────────
  const profScore = score.breakdown?.profile_completeness ?? 20;
  if (profScore < 12) {
    const missing = [];
    if (!profile.bio)              missing.push('a bio');
    if (!profile.location)         missing.push('a location');
    if (!profile.blog)             missing.push('a website link');
    if (!profile.twitter_username) missing.push('a Twitter/X handle');

    if (missing.length > 0) {
      insights.push({
        icon: '👤',
        text: `Profile completeness score is ${profScore}/20. Adding ${missing.join(', ')} would improve it.`,
      });
    }
  }

  return insights.slice(0, 6); // cap at 6 insights
}


/* ═══════════════════════════════════════════════════════════════════════════
   RENDER — REPOSITORY TABLE
   ═══════════════════════════════════════════════════════════════════════════ */

/**
 * Module-level state for the repo table (sort key, direction, visible rows).
 * Using a simple object avoids global variable pollution.
 */
const repoTableState = {
  sortKey:   'stars',   // current sort column
  sortDir:   'desc',    // 'asc' or 'desc'
  repos:     [],        // full repo array
  visible:   INITIAL_REPO_COUNT,
};

/**
 * Render the full repository table with sort and show-more functionality.
 *
 * @param {Array}  repos    - Enriched repo array from the analysis.
 * @param {Object} stats    - Stats object (used for summary line).
 * @param {string} username - GitHub login (used to construct repo links if needed).
 */
function renderRepoTable(repos, stats, username) {
  // Store repos in module state so sort + show-more can re-render
  repoTableState.repos   = repos;
  repoTableState.visible = INITIAL_REPO_COUNT;

  // Display a summary line above the table
  const summaryEl = document.getElementById('repo-summary');
  summaryEl.textContent =
    `${stats.total_repos} total · ${stats.original_repos} original · ${stats.fork_repos} forks · ${humanNumber(stats.total_stars)} stars`;

  // Attach sort button listeners
  document.querySelectorAll('.sort-btn').forEach(btn => {
    btn.addEventListener('click', () => handleSortClick(btn));
  });

  // Attach show-more listener
  const showMoreBtn = document.getElementById('show-more-btn');
  showMoreBtn.addEventListener('click', () => {
    repoTableState.visible += INITIAL_REPO_COUNT;
    renderTableRows();
  });

  // Initial render
  renderTableRows();
}

/**
 * Handle a sort button click: update sort state and re-render.
 *
 * Clicking the same column again toggles asc/desc.
 * Clicking a different column sets it to desc.
 *
 * @param {HTMLElement} btn - The clicked sort button.
 */
function handleSortClick(btn) {
  const key = btn.dataset.sort; // 'stars', 'forks', 'pushed', 'name'

  if (repoTableState.sortKey === key) {
    // Toggle direction on same column
    repoTableState.sortDir = repoTableState.sortDir === 'desc' ? 'asc' : 'desc';
  } else {
    repoTableState.sortKey = key;
    repoTableState.sortDir = 'desc';
  }

  // Update active button visual state
  document.querySelectorAll('.sort-btn').forEach(b => {
    b.classList.toggle('active', b.dataset.sort === key);
    b.setAttribute('aria-pressed', String(b.dataset.sort === key));
  });

  renderTableRows();
}

/**
 * Sort the repos array according to current sort state and render rows.
 * Called on initial load and on every sort change.
 */
function renderTableRows() {
  const { repos, sortKey, sortDir, visible } = repoTableState;

  // ── Sort the repos ────────────────────────────────────────────────────
  const sorted = [...repos].sort((a, b) => {
    let valA, valB;

    switch (sortKey) {
      case 'stars':  valA = a.stargazers_count;  valB = b.stargazers_count;  break;
      case 'forks':  valA = a.forks_count;       valB = b.forks_count;       break;
      case 'pushed': valA = a.pushed_at ?? '';   valB = b.pushed_at ?? '';   break;
      case 'name':   valA = a.name.toLowerCase(); valB = b.name.toLowerCase(); break;
      default:       valA = a.stargazers_count;  valB = b.stargazers_count;
    }

    // String comparison for name and pushed_at (ISO strings sort lexicographically)
    if (typeof valA === 'string') {
      return sortDir === 'asc'
        ? valA.localeCompare(valB)
        : valB.localeCompare(valA);
    }

    // Numeric comparison
    return sortDir === 'asc' ? valA - valB : valB - valA;
  });

  // ── Render rows ───────────────────────────────────────────────────────
  const tbody   = document.getElementById('repo-tbody');
  const slice   = sorted.slice(0, visible);

  tbody.innerHTML = slice.map(repo => buildRepoRow(repo)).join('');

  // ── Show/hide the "Show more" button ─────────────────────────────────
  const showMoreWrap = document.getElementById('show-more-wrap');
  if (sorted.length > visible) {
    showMoreWrap.hidden = false;
    document.getElementById('show-more-btn').textContent =
      `Show more repositories (${sorted.length - visible} remaining)`;
  } else {
    showMoreWrap.hidden = true;
  }
}

/**
 * Build the HTML string for a single repository table row.
 *
 * @param {Object} repo - Enriched repo dict from the analysis.
 * @returns {string} HTML <tr> string.
 */
function buildRepoRow(repo) {
  const lang  = repo.language || '';
  const color = getLangColor(lang);

  const langCell = lang
    ? `<span class="lang-badge">
         <span class="lang-dot" style="background:${color}"></span>
         ${escHtml(lang)}
       </span>`
    : '<span style="color:var(--text-subtle)">—</span>';

  const desc = repo.description
    ? `<span class="repo-description" title="${escHtml(repo.description)}">${escHtml(repo.description)}</span>`
    : '<span style="color:var(--text-subtle)">—</span>';

  return `
    <tr>
      <td>
        <a href="${repo.html_url}" target="_blank" rel="noopener" class="repo-name-link">
          ${escHtml(repo.name)}
        </a>
      </td>
      <td>${desc}</td>
      <td>${langCell}</td>
      <td>
        <span class="star-count">
          <svg viewBox="0 0 16 16" fill="currentColor" width="12" height="12" aria-hidden="true">
            <path d="M8 .25a.75.75 0 01.673.418l1.882 3.815 4.21.612a.75.75 0 01.416 1.279l-3.046 2.97.719 4.192a.75.75 0 01-1.088.791L8 12.347l-3.766 1.98a.75.75 0 01-1.088-.79l.72-4.194L.873 6.374a.75.75 0 01.416-1.28l4.21-.611L7.327.668A.75.75 0 018 .25z"/>
          </svg>
          ${humanNumber(repo.stargazers_count ?? 0)}
        </span>
      </td>
      <td>
        <span class="fork-count">
          <svg viewBox="0 0 16 16" fill="currentColor" width="12" height="12" aria-hidden="true">
            <path d="M5 3.25a.75.75 0 11-1.5 0 .75.75 0 011.5 0zm0 2.122a2.25 2.25 0 10-1.5 0v.878A2.25 2.25 0 005.75 8.5h1.5v2.128a2.251 2.251 0 101.5 0V8.5h1.5a2.25 2.25 0 002.25-2.25v-.878a2.25 2.25 0 10-1.5 0v.878a.75.75 0 01-.75.75h-4.5A.75.75 0 015 6.25v-.878zm3.75 7.378a.75.75 0 11-1.5 0 .75.75 0 011.5 0zm3-8.75a.75.75 0 11-1.5 0 .75.75 0 011.5 0z"/>
          </svg>
          ${humanNumber(repo.forks_count ?? 0)}
        </span>
      </td>
      <td title="${repo.pushed_at ?? ''}">${escHtml(repo.pushed_at_human ?? '—')}</td>
    </tr>`;
}


/* ═══════════════════════════════════════════════════════════════════════════
   PAGE DETECTION & BOOT
   ═══════════════════════════════════════════════════════════════════════════ */

/**
 * Detect which page we're on and run the appropriate init function.
 * Runs once the DOM is fully loaded.
 *
 * Detection strategy:
 *  - If `window.GITSCOPE_USERNAME` is defined → report page.
 *  - If #analyse-form exists → index page.
 */
document.addEventListener('DOMContentLoaded', () => {
  if (typeof window.GITSCOPE_USERNAME !== 'undefined') {
    // We're on the report page — start fetching data immediately
    initReportPage();
  } else if (document.getElementById('analyse-form')) {
    // We're on the landing page
    initIndexPage();
  }
});
