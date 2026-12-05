(() => {
  const STAGES = [
    { key: 'uploaded', label: 'Yüklendi' },
    { key: 'analyzing', label: 'İzleniyor & Analiz' },
    { key: 'scripting', label: 'Senaryo & Kanca' },
    { key: 'producing', label: 'Sahne Üretimi' },
    { key: 'editing', label: 'Ses & Kurgu' },
    { key: 'completed', label: 'Hazır' },
  ];

  const ACTIVE_STAGES = new Set(['analyzing', 'scripting', 'producing', 'editing']);

  let jobs = [];
  let currentFilter = 'all';
  let searchQuery = '';
  let selectedFile = null;
  let openJobId = null;
  let eventSource = null;

  // Elements
  const liveBadge = document.getElementById('liveBadge');
  const liveText = document.getElementById('liveText');
  const factoryBadge = document.getElementById('factoryBadge');
  const factoryCountLabel = document.getElementById('factoryCountLabel');
  const factoryMessage = document.getElementById('factoryMessage');
  const factoryToggleBtn = document.getElementById('factoryToggleBtn');
  const activeBanner = document.getElementById('activeBanner');
  const activeList = document.getElementById('activeList');
  const activeCountText = document.getElementById('activeCountText');

  const statTotal = document.getElementById('statTotal');
  const statQueued = document.getElementById('statQueued');
  const statActive = document.getElementById('statActive');
  const statReady = document.getElementById('statReady');

  const uploadPanel = document.getElementById('uploadPanel');
  const toggleUploadBtn = document.getElementById('toggleUploadBtn');
  const dropzone = document.getElementById('dropzone');
  const fileInput = document.getElementById('fileInput');
  const selectedFileBar = document.getElementById('selectedFileBar');
  const selectedFileName = document.getElementById('selectedFileName');
  const selectedFileSize = document.getElementById('selectedFileSize');
  const clearFileBtn = document.getElementById('clearFileBtn');
  const jobTitleInput = document.getElementById('jobTitle');
  const jobFormatInput = document.getElementById('jobFormat');
  const jobNotesInput = document.getElementById('jobNotes');
  const uploadSubmitBtn = document.getElementById('uploadSubmitBtn');
  const uploadProgressWrap = document.getElementById('uploadProgressWrap');
  const uploadProgressLabel = document.getElementById('uploadProgressLabel');
  const uploadProgressPct = document.getElementById('uploadProgressPct');
  const uploadProgressFill = document.getElementById('uploadProgressFill');

  const filterTabs = document.getElementById('filterTabs');
  const searchInput = document.getElementById('searchInput');
  const jobsGrid = document.getElementById('jobsGrid');
  const emptyState = document.getElementById('emptyState');

  // Detail modal elements
  const detailModal = document.getElementById('detailModal');
  const detailCloseBtn = document.getElementById('detailCloseBtn');
  const detailWatchBtn = document.getElementById('detailWatchBtn');
  const detailProduceBtn = document.getElementById('detailProduceBtn');
  const detailDeleteBtn = document.getElementById('detailDeleteBtn');
  const detailTitle = document.getElementById('detailTitle');
  const detailBadge = document.getElementById('detailBadge');
  const detailMeta = document.getElementById('detailMeta');
  const detailStatusMsg = document.getElementById('detailStatusMsg');
  const detailProgressPct = document.getElementById('detailProgressPct');
  const detailProgressFill = document.getElementById('detailProgressFill');
  const detailStepper = document.getElementById('detailStepper');
  const detailOutputCount = document.getElementById('detailOutputCount');
  const detailOutputsContainer = document.getElementById('detailOutputsContainer');
  const detailRefVideo = document.getElementById('detailRefVideo');
  const detailRefDownload = document.getElementById('detailRefDownload');
  const detailUserBrief = document.getElementById('detailUserBrief');
  const detailLogs = document.getElementById('detailLogs');
  const detailNotes = document.getElementById('detailNotes');
  const noteForm = document.getElementById('noteForm');
  const noteInput = document.getElementById('noteInput');
  const detailIntelSection = document.getElementById('detailIntelSection');
  const detailAnalysis = document.getElementById('detailAnalysis');
  const detailScript = document.getElementById('detailScript');

  // Settings modal elements
  const aiBadge = document.getElementById('aiBadge');
  const selfHealBadgeBtn = document.getElementById('selfHealBadgeBtn');
  const runHealScanBtn = document.getElementById('runHealScanBtn');
  const selfHealModelsText = document.getElementById('selfHealModelsText');
  const selfHealLogs = document.getElementById('selfHealLogs');
  const emblemCountPill = document.getElementById('emblemCountPill');
  const emblemResearchForm = document.getElementById('emblemResearchForm');
  const emblemQueryInput = document.getElementById('emblemQueryInput');
  const emblemResearchBtn = document.getElementById('emblemResearchBtn');
  const emblemsList = document.getElementById('emblemsList');
  const skillCountPill = document.getElementById('skillCountPill');
  const skillTeachForm = document.getElementById('skillTeachForm');
  const skillRuleInput = document.getElementById('skillRuleInput');
  const skillTeachBtn = document.getElementById('skillTeachBtn');
  const skillLessonsList = document.getElementById('skillLessonsList');
  const settingsBtn = document.getElementById('settingsBtn');
  const settingsModal = document.getElementById('settingsModal');
  const settingsCloseBtn = document.getElementById('settingsCloseBtn');
  const aiStatusPill = document.getElementById('aiStatusPill');
  const tunnelStatusPill = document.getElementById('tunnelStatusPill');
  const tunnelUrlInput = document.getElementById('tunnelUrlInput');
  const copyTunnelBtn = document.getElementById('copyTunnelBtn');
  const toolsBadges = document.getElementById('toolsBadges');
  const aiAlert = document.getElementById('aiAlert');
  const aiForm = document.getElementById('aiForm');
  const nvidiaKeyInput = document.getElementById('nvidiaKeyInput');
  const maskedKeyLabel = document.getElementById('maskedKeyLabel');
  const autoProduceToggle = document.getElementById('autoProduceToggle');
  const passForm = document.getElementById('passForm');
  const passAlert = document.getElementById('passAlert');
  const logoutBtn = document.getElementById('logoutBtn');

  function esc(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function formatBytes(bytes) {
    if (!bytes || bytes <= 0) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB'];
    let i = 0;
    let val = bytes;
    while (val >= 1024 && i < units.length - 1) {
      val /= 1024;
      i++;
    }
    return `${val.toFixed(i >= 2 ? 1 : 0)} ${units[i]}`;
  }

  function formatDuration(sec) {
    if (sec === null || sec === undefined || Number.isNaN(Number(sec))) return '';
    const total = Math.max(0, Math.round(Number(sec)));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return `${m}:${String(s).padStart(2, '0')}`;
  }

  function formatTime(iso) {
    if (!iso) return '';
    try {
      return new Intl.DateTimeFormat('tr-TR', {
        day: '2-digit',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
      }).format(new Date(iso));
    } catch {
      return iso;
    }
  }

  function stageInfo(stageKey) {
    if (stageKey === 'failed') {
      return { label: 'Hata Oluştu', badgeClass: 'badge-failed' };
    }
    const found = STAGES.find((s) => s.key === stageKey);
    const label = found ? found.label : stageKey;
    if (stageKey === 'completed') return { label, badgeClass: 'badge-completed' };
    if (ACTIVE_STAGES.has(stageKey)) return { label, badgeClass: 'badge-working' };
    return { label, badgeClass: 'badge-uploaded' };
  }

  function toast(message, type = 'info') {
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = message;
    document.getElementById('toastContainer').appendChild(el);
    setTimeout(() => {
      el.style.opacity = '0';
      el.style.transform = 'translateY(8px)';
      el.style.transition = 'all 0.2s ease';
      setTimeout(() => el.remove(), 220);
    }, 3600);
  }

  async function apiFetch(url, options = {}) {
    const res = await fetch(url, options);
    if (res.status === 401) {
      window.location.href = '/login';
      throw new Error('Oturum süresi doldu.');
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || 'İşlem başarısız.');
    }
    return data;
  }

  function upsertJob(job) {
    const idx = jobs.findIndex((j) => j.id === job.id);
    if (idx === -1) {
      jobs.unshift(job);
    } else {
      jobs[idx] = job;
    }
    renderAll();
    if (openJobId === job.id) {
      renderDetail(job, false);
    }
  }

  function removeJob(id) {
    jobs = jobs.filter((j) => j.id !== id);
    if (openJobId === id) {
      closeDetail();
    }
    renderAll();
  }

  async function loadJobs() {
    try {
      const data = await apiFetch('/api/jobs');
      jobs = data.jobs || [];
      renderAll();
      if (openJobId) {
        const current = jobs.find((j) => j.id === openJobId);
        if (current) renderDetail(current, false);
      }
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function renderAll() {
    renderStats();
    renderActiveBanner();
    renderJobsGrid();
  }

  function renderStats() {
    const queued = jobs.filter((j) => j.stage === 'uploaded').length;
    const active = jobs.filter((j) => ACTIVE_STAGES.has(j.stage)).length;
    const readyOutputs = jobs.reduce((acc, j) => acc + (j.outputs ? j.outputs.length : 0), 0);

    statTotal.textContent = jobs.length;
    statQueued.textContent = queued;
    statActive.textContent = active;
    statReady.textContent = readyOutputs;
  }

  function renderActiveBanner() {
    const activeJobs = jobs.filter((j) => ACTIVE_STAGES.has(j.stage));
    if (activeJobs.length === 0) {
      activeBanner.classList.add('hidden');
      return;
    }
    activeBanner.classList.remove('hidden');
    activeCountText.textContent = `${activeJobs.length} video işleniyor`;
    activeList.innerHTML = activeJobs
      .map((job) => {
        const info = stageInfo(job.stage);
        return `
          <div class="active-item">
            <div>
              <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px;">
                <strong>${esc(job.title)}</strong>
                <span class="badge ${info.badgeClass}">${esc(info.label)}</span>
                <span style="font-size:13px;font-weight:700;color:var(--sky);">${job.progress}%</span>
              </div>
              <div style="font-size:13px;color:var(--text-muted);margin-bottom:8px;">${esc(job.status_message)}</div>
              <div class="progress-track">
                <div class="progress-fill" style="width:${job.progress}%;"></div>
              </div>
            </div>
            <button class="btn btn-sm btn-primary" data-open-job="${esc(job.id)}">Canlı İzle</button>
          </div>
        `;
      })
      .join('');

    activeList.querySelectorAll('[data-open-job]').forEach((btn) => {
      btn.addEventListener('click', () => openDetail(btn.getAttribute('data-open-job')));
    });
  }

  function getFilteredJobs() {
    return jobs.filter((job) => {
      if (currentFilter === 'active' && !ACTIVE_STAGES.has(job.stage)) return false;
      if (currentFilter === 'uploaded' && job.stage !== 'uploaded') return false;
      if (currentFilter === 'completed' && job.stage !== 'completed' && !(job.outputs && job.outputs.length > 0)) {
        return false;
      }
      if (searchQuery) {
        const q = searchQuery.toLowerCase();
        const hay = `${job.title} ${job.original_filename} ${job.user_notes} ${job.status_message}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function renderJobsGrid() {
    const list = getFilteredJobs();
    if (list.length === 0) {
      jobsGrid.innerHTML = '';
      emptyState.classList.remove('hidden');
      return;
    }
    emptyState.classList.add('hidden');

    jobsGrid.innerHTML = list
      .map((job) => {
        const info = stageInfo(job.stage);
        const dur = formatDuration(job.duration_sec);
        const dims = job.width && job.height ? `${job.width}×${job.height}` : '';
        const metaStr = [dur, dims, formatBytes(job.file_size)].filter(Boolean).join(' • ');
        const outputCount = job.outputs ? job.outputs.length : 0;
        const fillClass = job.stage === 'completed' ? 'done' : job.stage === 'failed' ? 'failed' : '';

        return `
          <article class="job-card" data-job-id="${esc(job.id)}">
            <div class="job-thumb">
              ${
                job.thumb_filename
                  ? `<img src="/media/thumbs/${encodeURIComponent(job.thumb_filename)}" alt="${esc(job.title)}" loading="lazy" />`
                  : `<div class="job-thumb-placeholder"><span style="font-size:28px;">🎬</span><span>${esc(job.original_filename)}</span></div>`
              }
              <div class="thumb-badge-tl">
                <span class="badge ${info.badgeClass}">${esc(info.label)}</span>
              </div>
              ${metaStr ? `<div class="thumb-badge-br">${esc(metaStr)}</div>` : ''}
            </div>

            <div class="job-body">
              <h3 class="job-title">${esc(job.title)}</h3>
              <div class="job-status-msg">${esc(job.status_message)}</div>

              <div>
                <div style="display:flex;justify-content:space-between;font-size:12px;color:var(--text-muted);margin-bottom:5px;">
                  <span>${esc(job.target_format)}</span>
                  <strong>${job.progress}%</strong>
                </div>
                <div class="progress-track">
                  <div class="progress-fill ${fillClass}" style="width:${job.progress}%;"></div>
                </div>
              </div>

              <div class="job-footer">
                <span>${formatTime(job.created_at)}</span>
                ${
                  outputCount > 0
                    ? `<span class="badge badge-output">✨ ${outputCount} Video Hazır</span>`
                    : `<span>Detay için tıkla →</span>`
                }
              </div>
            </div>
          </article>
        `;
      })
      .join('');

    jobsGrid.querySelectorAll('.job-card').forEach((card) => {
      card.addEventListener('click', () => openDetail(card.getAttribute('data-job-id')));
    });
  }

  function openDetail(jobId) {
    const job = jobs.find((j) => j.id === jobId);
    if (!job) return;
    openJobId = jobId;
    renderDetail(job, true);
    detailModal.classList.remove('hidden');
    document.body.style.overflow = 'hidden';
  }

  function closeDetail() {
    openJobId = null;
    detailModal.classList.add('hidden');
    document.body.style.overflow = '';
    detailRefVideo.pause();
    detailOutputsContainer.querySelectorAll('video').forEach((v) => v.pause());
  }

  function renderDetail(job, resetVideos = false) {
    const info = stageInfo(job.stage);
    detailTitle.textContent = job.title;
    detailBadge.className = `badge ${info.badgeClass}`;
    detailBadge.textContent = info.label;

    const dims = job.width && job.height ? `${job.width}×${job.height}` : '';
    const dur = formatDuration(job.duration_sec);
    detailMeta.textContent = [
      `ID: ${job.id}`,
      job.target_format,
      dur,
      dims,
      formatBytes(job.file_size),
      `Yüklenme: ${formatTime(job.created_at)}`,
    ]
      .filter(Boolean)
      .join(' • ');

    detailStatusMsg.textContent = job.status_message;
    detailProgressPct.textContent = `${job.progress}%`;
    detailProgressFill.style.width = `${job.progress}%`;
    detailProgressFill.className = `progress-fill ${
      job.stage === 'completed' ? 'done' : job.stage === 'failed' ? 'failed' : ''
    }`;

    const isWorking = ACTIVE_STAGES.has(job.stage);
    if (detailWatchBtn) detailWatchBtn.disabled = isWorking;
    detailProduceBtn.disabled = isWorking;
    detailProduceBtn.textContent = isWorking
      ? '⏳ Üretiliyor...'
      : job.outputs && job.outputs.length > 0
        ? '🔄 Yeni Versiyon Üret'
        : '⚡ AI ile Üret';

    // Pipeline stepper
    const activeIdx = STAGES.findIndex((s) => s.key === job.stage);
    detailStepper.innerHTML = STAGES.map((st, idx) => {
      let cls = '';
      let symbol = idx + 1;
      if (job.stage === 'completed' || (activeIdx > idx && job.stage !== 'failed')) {
        cls = 'done';
        symbol = '✓';
      } else if (activeIdx === idx) {
        cls = 'active';
      }
      return `
        <div class="step-node ${cls}">
          <div class="step-circle">${symbol}</div>
          <div class="step-label">${esc(st.label)}</div>
        </div>
      `;
    }).join('');

    // Produced outputs
    const outputs = job.outputs || [];
    detailOutputCount.textContent = outputs.length > 0 ? `${outputs.length} adet hazır` : 'Henüz üretim tamamlanmadı';

    const existingOutputIds = Array.from(detailOutputsContainer.querySelectorAll('[data-output-id]')).map((el) =>
      el.getAttribute('data-output-id')
    );
    const nextOutputIds = outputs.map((o) => o.id);
    const outputsChanged =
      resetVideos ||
      existingOutputIds.length !== nextOutputIds.length ||
      existingOutputIds.some((id, i) => id !== nextOutputIds[i]);

    if (outputsChanged) {
      if (outputs.length === 0) {
        detailOutputsContainer.innerHTML = `
          <div style="padding:20px;text-align:center;color:var(--text-muted);background:var(--bg-input);border-radius:10px;border:1px dashed var(--border);">
            Bu referans için üretilen viral videolar hazır olduğunda burada anında görünecek — doğrudan izleyip indirebileceksin.
          </div>
        `;
      } else {
        detailOutputsContainer.innerHTML = `
          <div class="outputs-list">
            ${outputs
              .map((out) => {
                const oMeta = [
                  formatDuration(out.duration_sec),
                  out.width && out.height ? `${out.width}×${out.height}` : '',
                  formatBytes(out.file_size),
                  formatTime(out.created_at),
                ]
                  .filter(Boolean)
                  .join(' • ');
                return `
                  <div class="output-card" data-output-id="${esc(out.id)}">
                    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">
                      <div>
                        <div style="font-weight:700;font-size:15px;">${esc(out.title)}</div>
                        <div style="font-size:12px;color:var(--text-muted);margin-top:2px;">${esc(oMeta)}</div>
                      </div>
                      <a href="/media/outputs/${encodeURIComponent(out.id)}?download=1" class="btn btn-emerald btn-sm" download>
                        ⬇ İndir
                      </a>
                    </div>
                    <video
                      class="video-player"
                      controls
                      playsinline
                      preload="metadata"
                      ${out.thumb_filename ? `poster="/media/thumbs/${encodeURIComponent(out.thumb_filename)}"` : ''}
                      src="/media/outputs/${encodeURIComponent(out.id)}"
                    ></video>
                    ${out.notes ? `<div style="font-size:13px;color:#cbd5e1;">${esc(out.notes)}</div>` : ''}
                  </div>
                `;
              })
              .join('')}
          </div>
        `;
      }
    }

    // Reference video (don't reload src during live SSE stage updates if same job!)
    const refUrl = `/media/uploads/${encodeURIComponent(job.id)}`;
    if (resetVideos || detailRefVideo.getAttribute('data-loaded-job') !== job.id) {
      detailRefVideo.src = refUrl;
      detailRefVideo.setAttribute('data-loaded-job', job.id);
      if (job.thumb_filename) {
        detailRefVideo.poster = `/media/thumbs/${encodeURIComponent(job.thumb_filename)}`;
      } else {
        detailRefVideo.removeAttribute('poster');
      }
    }
    detailRefDownload.href = `${refUrl}?download=1`;

    detailUserBrief.innerHTML = job.user_notes
      ? `<strong>Notların:</strong> ${esc(job.user_notes)}`
      : `<span style="color:var(--text-dim);">Bu video için özel not eklenmemiş.</span>`;

    // Logs
    const logs = job.logs || [];
    detailLogs.innerHTML =
      logs.length === 0
        ? `<div style="font-size:13px;color:var(--text-dim);">Henüz kayıt yok.</div>`
        : logs
            .map((l) => {
              const s = stageInfo(l.stage);
              return `
                <div class="log-item">
                  <div class="log-meta">
                    <span>${esc(s.label)} • %${l.progress}</span>
                    <span>${formatTime(l.created_at)}</span>
                  </div>
                  <div>${esc(l.message)}</div>
                </div>
              `;
            })
            .join('');

    // Notes
    const notes = job.notes || [];
    detailNotes.innerHTML =
      notes.length === 0
        ? `<div style="font-size:13px;color:var(--text-dim);">Revize veya ek talimatın olursa buradan yazabilirsin.</div>`
        : notes
            .map(
              (n) => `
                <div class="note-item">
                  <div class="note-meta">
                    <strong>${esc(n.author)}</strong>
                    <span>${formatTime(n.created_at)}</span>
                  </div>
                  <div>${esc(n.message)}</div>
                </div>
              `
            )
            .join('');

    // Viral Analysis & Script
    if (job.analysis_markdown || job.script_markdown) {
      detailIntelSection.classList.remove('hidden');
      detailAnalysis.textContent = job.analysis_markdown || 'Analiz henüz eklenmedi.';
      detailScript.textContent = job.script_markdown || 'Senaryo henüz eklenmedi.';
    } else {
      detailIntelSection.classList.add('hidden');
    }
  }

  // ---------- Upload Handling ----------
  function selectFile(file) {
    if (!file) return;
    selectedFile = file;
    selectedFileName.textContent = file.name;
    selectedFileSize.textContent = formatBytes(file.size);
    selectedFileBar.classList.remove('hidden');
    uploadSubmitBtn.disabled = false;
    if (!jobTitleInput.value.trim()) {
      const base = file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim();
      jobTitleInput.value = base;
    }
  }

  function resetUploadForm() {
    selectedFile = null;
    fileInput.value = '';
    selectedFileBar.classList.add('hidden');
    jobTitleInput.value = '';
    jobNotesInput.value = '';
    uploadSubmitBtn.disabled = true;
    uploadProgressWrap.classList.add('hidden');
    uploadProgressFill.style.width = '0%';
    uploadProgressPct.textContent = '0%';
  }

  dropzone.addEventListener('click', () => fileInput.click());
  fileInput.addEventListener('change', () => {
    if (fileInput.files && fileInput.files[0]) {
      selectFile(fileInput.files[0]);
    }
  });

  ['dragenter', 'dragover'].forEach((ev) => {
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.add('dragover');
    });
  });

  ['dragleave', 'drop'].forEach((ev) => {
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.remove('dragover');
    });
  });

  dropzone.addEventListener('drop', (e) => {
    const file = e.dataTransfer?.files?.[0];
    if (file) selectFile(file);
  });

  clearFileBtn.addEventListener('click', () => {
    resetUploadForm();
    fileInput.click();
  });

  toggleUploadBtn.addEventListener('click', () => {
    uploadPanel.scrollIntoView({ behavior: 'smooth', block: 'start' });
    dropzone.classList.add('dragover');
    setTimeout(() => dropzone.classList.remove('dragover'), 600);
  });

  uploadSubmitBtn.addEventListener('click', () => {
    if (!selectedFile) return;

    uploadSubmitBtn.disabled = true;
    uploadProgressWrap.classList.remove('hidden');
    uploadProgressLabel.textContent = 'Video sunucuya yükleniyor...';
    uploadProgressPct.textContent = '0%';
    uploadProgressFill.style.width = '0%';

    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/jobs/upload');
    xhr.setRequestHeader('X-File-Name', encodeURIComponent(selectedFile.name));
    xhr.setRequestHeader('X-Title', encodeURIComponent(jobTitleInput.value.trim() || selectedFile.name));
    xhr.setRequestHeader('X-Format', encodeURIComponent(jobFormatInput.value));
    xhr.setRequestHeader('X-Notes', encodeURIComponent(jobNotesInput.value.trim()));
    xhr.setRequestHeader('Content-Type', selectedFile.type || 'application/octet-stream');

    const startTime = Date.now();
    xhr.upload.onprogress = (ev) => {
      if (!ev.lengthComputable) return;
      const pct = Math.round((ev.loaded / ev.total) * 100);
      const elapsedSec = Math.max(0.2, (Date.now() - startTime) / 1000);
      const speed = formatBytes(ev.loaded / elapsedSec) + '/sn';
      uploadProgressPct.textContent = `${pct}%`;
      uploadProgressFill.style.width = `${pct}%`;
      uploadProgressLabel.textContent = `Yükleniyor: ${formatBytes(ev.loaded)} / ${formatBytes(ev.total)} (${speed})`;
    };

    xhr.onload = () => {
      if (xhr.status === 401) {
        window.location.href = '/login';
        return;
      }
      let data = {};
      try {
        data = JSON.parse(xhr.responseText || '{}');
      } catch {
        // ignore
      }
      if (xhr.status >= 200 && xhr.status < 300 && data.job) {
        upsertJob(data.job);
        toast('Referans video başarıyla yüklendi!', 'success');
        resetUploadForm();
      } else {
        toast(data.error || 'Yükleme başarısız oldu.', 'error');
        uploadSubmitBtn.disabled = false;
        uploadProgressWrap.classList.add('hidden');
      }
    };

    xhr.onerror = () => {
      toast('Bağlantı hatası: video yüklenemedi.', 'error');
      uploadSubmitBtn.disabled = false;
      uploadProgressWrap.classList.add('hidden');
    };

    xhr.send(selectedFile);
  });

  // ---------- Filters & Search ----------
  filterTabs.addEventListener('click', (e) => {
    const btn = e.target.closest('.tab-btn');
    if (!btn) return;
    currentFilter = btn.getAttribute('data-filter');
    filterTabs.querySelectorAll('.tab-btn').forEach((b) => b.classList.toggle('active', b === btn));
    renderJobsGrid();
  });

  searchInput.addEventListener('input', () => {
    searchQuery = searchInput.value.trim();
    renderJobsGrid();
  });

  // ---------- Detail Actions ----------
  detailCloseBtn.addEventListener('click', closeDetail);
  detailModal.addEventListener('click', (e) => {
    if (e.target === detailModal) closeDetail();
  });

  if (detailWatchBtn) {
    detailWatchBtn.addEventListener('click', async () => {
      if (!openJobId) return;
      detailWatchBtn.disabled = true;
      try {
        await apiFetch(`/api/jobs/${encodeURIComponent(openJobId)}/watch`, { method: 'POST' });
        toast('claude-video skili videoyu izleyip yeni kurallar öğreniyor!', 'success');
      } catch (err) {
        toast(err.message, 'error');
        detailWatchBtn.disabled = false;
      }
    });
  }

  detailProduceBtn.addEventListener('click', async () => {
    if (!openJobId) return;
    detailProduceBtn.disabled = true;
    detailProduceBtn.textContent = '⏳ Başlatılıyor...';
    try {
      await apiFetch(`/api/jobs/${encodeURIComponent(openJobId)}/produce`, { method: 'POST' });
      toast('NVIDIA AI viral video üretimi başlatıldı!', 'success');
    } catch (err) {
      toast(err.message, 'error');
      detailProduceBtn.disabled = false;
      detailProduceBtn.textContent = '⚡ AI ile Üret';
    }
  });

  detailDeleteBtn.addEventListener('click', async () => {
    if (!openJobId) return;
    if (!confirm('Bu projeyi, referans videoyu ve üretilen tüm videoları kalıcı olarak silmek istediğine emin misin?')) {
      return;
    }
    try {
      await apiFetch(`/api/jobs/${encodeURIComponent(openJobId)}`, { method: 'DELETE' });
      removeJob(openJobId);
      toast('Proje silindi.', 'success');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  noteForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!openJobId) return;
    const message = noteInput.value.trim();
    if (!message) return;
    noteInput.disabled = true;
    try {
      const data = await apiFetch(`/api/jobs/${encodeURIComponent(openJobId)}/notes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message, author: 'Kullanıcı' }),
      });
      noteInput.value = '';
      if (data.job) upsertJob(data.job);
      toast('Not projeye eklendi.', 'success');
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      noteInput.disabled = false;
      noteInput.focus();
    }
  });

  function renderAiMeta(ai) {
    if (!ai) return;
    if (ai.configured) {
      aiBadge.classList.remove('hidden');
      aiStatusPill.className = 'badge badge-completed';
      aiStatusPill.textContent = 'Aktif';
      maskedKeyLabel.textContent = ai.maskedKey || 'Kayıtlı';
    } else {
      aiBadge.classList.add('hidden');
      aiStatusPill.className = 'badge badge-failed';
      aiStatusPill.textContent = 'Anahtar Gerekli';
      maskedKeyLabel.textContent = 'Yok';
    }
    autoProduceToggle.checked = ai.autoProduce !== false;
  }

  function renderTunnelMeta(tunnelUrl) {
    if (tunnelUrl) {
      tunnelStatusPill.className = 'badge badge-completed';
      tunnelStatusPill.textContent = 'HTTPS Aktif';
      tunnelUrlInput.value = tunnelUrl;
      copyTunnelBtn.disabled = false;
    } else {
      tunnelStatusPill.className = 'badge badge-uploaded';
      tunnelStatusPill.textContent = 'Bağlanıyor';
      tunnelUrlInput.value = '';
      copyTunnelBtn.disabled = true;
    }
  }

  copyTunnelBtn.addEventListener('click', async () => {
    if (!tunnelUrlInput.value) return;
    try {
      await navigator.clipboard.writeText(tunnelUrlInput.value);
      toast('HTTPS linki kopyalandı!', 'success');
    } catch {
      tunnelUrlInput.select();
      document.execCommand('copy');
      toast('HTTPS linki kopyalandı!', 'success');
    }
  });

  function renderToolsMeta(tools) {
    if (!tools || !toolsBadges) return;
    const list = [
      { name: 'claude-video (İzle & Öğren)', ok: tools.claudeVideo },
      { name: 'earshot (SFX)', ok: tools.earshot },
      { name: 'sfxwright (Ses Kontrol)', ok: tools.sfxwright },
      { name: 'Openverse (Freesound • CC0)', ok: tools.openverse },
    ];
    toolsBadges.innerHTML = list
      .map(
        (t) =>
          `<span class="badge ${t.ok ? 'badge-completed' : 'badge-failed'}">${t.ok ? '✓' : '✕'} ${esc(t.name)}</span>`
      )
      .join('');
  }

  let factoryState = { enabled: false, status: 'stopped', message: '', completedCount: 0 };

  function renderFactoryState(st) {
    if (!st) return;
    factoryState = st;
    factoryCountLabel.textContent = `${st.completedCount || 0} özgün video üretildi`;
    factoryMessage.textContent = st.message || '';

    if (!st.enabled) {
      factoryBadge.className = 'badge badge-uploaded';
      factoryBadge.textContent = '🏭 7/24 Otomatik Fabrika: DURDURULDU';
      factoryToggleBtn.className = 'btn btn-sm btn-emerald';
      factoryToggleBtn.textContent = '▶ Otomatik Üretimi Başlat';
    } else if (st.status === 'waiting_quota') {
      factoryBadge.className = 'badge badge-working';
      factoryBadge.textContent = '⏳ Limit Bekleniyor (Otomatik Devam)';
      factoryToggleBtn.className = 'btn btn-sm btn-danger';
      factoryToggleBtn.textContent = '⏹ Durdur';
    } else {
      factoryBadge.className = 'badge badge-completed';
      factoryBadge.textContent = '🏭 7/24 Otomatik Fabrika: AKTİF';
      factoryToggleBtn.className = 'btn btn-sm btn-danger';
      factoryToggleBtn.textContent = '⏹ Durdur';
    }
  }

  factoryToggleBtn.addEventListener('click', async () => {
    factoryToggleBtn.disabled = true;
    try {
      const nextEnabled = !factoryState.enabled;
      const data = await apiFetch('/api/factory/toggle', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: nextEnabled }),
      });
      renderFactoryState(data.state);
      toast(nextEnabled ? '7/24 otomatik video üretimi başlatıldı!' : 'Otomatik video üretimi durduruldu.', 'success');
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      factoryToggleBtn.disabled = false;
    }
  });

  function renderSelfHealMeta(sh) {
    if (!sh) return;
    if (selfHealBadgeBtn) {
      selfHealBadgeBtn.textContent =
        sh.handledCount > 0
          ? `🩺 Denetim Aktif (${sh.handledCount} onarım)`
          : '🩺 Otomatik Denetim: Aktif';
    }
    if (selfHealModelsText) {
      const blocked = Object.keys(sh.blacklistedModels || {});
      selfHealModelsText.textContent = `Aktif metin modelleri: ${(sh.healthyTextModels || []).slice(0, 3).join(', ')}${blocked.length ? ` • Engellenen (404): ${blocked.join(', ')}` : ''}`;
    }
    if (selfHealLogs) {
      const evs = sh.recentEvents || [];
      selfHealLogs.innerHTML =
        evs.length === 0
          ? `<div style="font-size:12px;color:var(--text-dim);">Henüz hata oluşmadı — tüm sistemler sağlıklı.</div>`
          : evs
              .map(
                (ev) => `
                  <div class="log-item">
                    <div class="log-meta">
                      <span>${esc(ev.error_type)} • ${esc(ev.outcome)}</span>
                      <span>${formatTime(ev.created_at)}</span>
                    </div>
                    <div style="font-weight:600;">${esc(ev.diagnosis)}</div>
                    <div style="font-size:12px;color:var(--text-muted);margin-top:2px;">${esc(ev.action_taken)}</div>
                  </div>
                `
              )
              .join('');
    }
  }

  if (selfHealBadgeBtn) {
    selfHealBadgeBtn.addEventListener('click', () => {
      loadMeta();
      settingsModal.classList.remove('hidden');
    });
  }

  if (runHealScanBtn) {
    runHealScanBtn.addEventListener('click', async () => {
      runHealScanBtn.disabled = true;
      runHealScanBtn.textContent = 'Denetleniyor...';
      try {
        const res = await apiFetch('/api/self-heal/scan', { method: 'POST' });
        renderSelfHealMeta(res.status);
        toast(
          res.triggered > 0
            ? `${res.triggered} hatalı iş otomatik denetime alınıp yeniden başlatıldı!`
            : 'Tarama tamamlandı — müdahale gereken hatalı iş yok.',
          'success'
        );
      } catch (err) {
        toast(err.message, 'error');
      } finally {
        runHealScanBtn.disabled = false;
        runHealScanBtn.textContent = 'Şimdi Denetle & Onar';
      }
    });
  }

  function renderEmblemsMeta(em) {
    if (!em) return;
    if (emblemCountPill) {
      emblemCountPill.textContent = `${em.total || 0} öğrenildi (${em.countries || 0} ülke, ${em.teams || 0} takım)`;
    }
    if (emblemsList) {
      const items = em.items || [];
      emblemsList.innerHTML =
        items.length === 0
          ? `<div style="font-size:12px;color:var(--text-dim);">Henüz kayıt yok — yukarıdan herhangi bir ülke veya takım aratın ya da üretim başlayınca otomatik öğrensin.</div>`
          : items
              .slice(0, 30)
              .map(
                (it) => `
                  <div style="display:inline-flex;align-items:center;gap:7px;padding:5px 10px;border-radius:999px;background:var(--bg-input);border:1px solid var(--border);font-size:12px;">
                    ${
                      it.image_filename
                        ? `<img src="/media/emblems/${encodeURIComponent(it.image_filename)}" alt="${esc(it.display_name)}" style="width:18px;height:18px;object-fit:contain;border-radius:50%;" />`
                        : ''
                    }
                    <strong>${esc(it.display_name)}</strong>
                  </div>
                `
              )
              .join('');
    }
  }

  if (emblemResearchForm) {
    emblemResearchForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const q = emblemQueryInput.value.trim();
      if (!q) return;
      emblemResearchBtn.disabled = true;
      emblemResearchBtn.textContent = 'Araştırılıyor...';
      try {
        const res = await apiFetch('/api/emblems/research', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ query: q, kind: 'auto' }),
        });
        renderEmblemsMeta(res.stats);
        emblemQueryInput.value = '';
        toast(
          `${res.emblem.display_name} (${res.emblem.source_provider}) ${res.emblem.fromCache ? 'bilgi bankasında zaten kayıtlı!' : 'web araştırmasıyla öğrenildi!'}`,
          'success'
        );
      } catch (err) {
        toast(err.message, 'error');
      } finally {
        emblemResearchBtn.disabled = false;
        emblemResearchBtn.textContent = 'Araştır & Öğren';
      }
    });
  }

  function renderSkillPlaybook(pb) {
    if (!pb) return;
    if (skillCountPill) {
      skillCountPill.textContent = `${pb.totalLessons || 0} öğrenilmiş kural`;
    }
    if (skillLessonsList) {
      const items = pb.lessons || [];
      skillLessonsList.innerHTML =
        items.length === 0
          ? `<div style="font-size:12px;color:var(--text-dim);">Henüz kural yok.</div>`
          : items
              .map(
                (l) => `
                  <div class="log-item" style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">
                    <div>
                      <div class="log-meta" style="gap:8px;justify-content:flex-start;">
                        <span class="badge badge-output" style="padding:1px 7px;font-size:10px;">${esc(l.category)}</span>
                        <span>kullanım: ${l.times_applied || 0}</span>
                      </div>
                      <div style="font-size:12px;margin-top:3px;">${esc(l.rule_text)}</div>
                    </div>
                    <button type="button" class="btn btn-sm" data-del-lesson="${l.id}" style="padding:3px 7px;font-size:11px;">✕</button>
                  </div>
                `
              )
              .join('');

      skillLessonsList.querySelectorAll('[data-del-lesson]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const id = btn.getAttribute('data-del-lesson');
          try {
            const res = await apiFetch(`/api/skill/lessons/${id}`, { method: 'DELETE' });
            renderSkillPlaybook(res.playbook);
            toast('Kural Playbook\'tan kaldırıldı.', 'success');
          } catch (err) {
            toast(err.message, 'error');
          }
        });
      });
    }
  }

  if (skillTeachForm) {
    skillTeachForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const ruleText = skillRuleInput.value.trim();
      if (!ruleText) return;
      skillTeachBtn.disabled = true;
      try {
        const res = await apiFetch('/api/skill/learn', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ category: 'user_preference', ruleText }),
        });
        renderSkillPlaybook(res.playbook);
        skillRuleInput.value = '';
        toast('Yeni kural claude-video Playbook\'una öğretildi!', 'success');
      } catch (err) {
        toast(err.message, 'error');
      } finally {
        skillTeachBtn.disabled = false;
      }
    });
  }

  async function loadMeta() {
    try {
      const data = await apiFetch('/api/meta');
      renderAiMeta(data.ai);
      renderTunnelMeta(data.tunnelUrl);
      renderToolsMeta(data.tools);
      renderFactoryState(data.factory);
      renderSelfHealMeta(data.selfHeal);
      renderEmblemsMeta(data.emblems);
      renderSkillPlaybook(data.skillPlaybook);
    } catch {
      // ignore
    }
  }

  // ---------- Password & AI Settings & Logout ----------
  settingsBtn.addEventListener('click', () => {
    passAlert.classList.add('hidden');
    aiAlert.classList.add('hidden');
    passForm.reset();
    nvidiaKeyInput.value = '';
    loadMeta();
    settingsModal.classList.remove('hidden');
  });

  aiForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    aiAlert.classList.add('hidden');
    try {
      const data = await apiFetch('/api/settings/ai', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          nvidiaApiKey: nvidiaKeyInput.value.trim() || undefined,
          autoProduce: autoProduceToggle.checked,
        }),
      });
      renderAiMeta(data.ai);
      nvidiaKeyInput.value = '';
      aiAlert.className = 'alert alert-success';
      aiAlert.textContent = data.message || 'AI ayarları kaydedildi.';
      toast('NVIDIA AI ayarları güncellendi!', 'success');
    } catch (err) {
      aiAlert.className = 'alert alert-error';
      aiAlert.textContent = err.message;
    }
  });

  settingsCloseBtn.addEventListener('click', () => settingsModal.classList.add('hidden'));
  settingsModal.addEventListener('click', (e) => {
    if (e.target === settingsModal) settingsModal.classList.add('hidden');
  });

  passForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    passAlert.classList.add('hidden');
    const currentPassword = document.getElementById('curPass').value;
    const newPassword = document.getElementById('newPass').value;
    const newPassword2 = document.getElementById('newPass2').value;

    if (newPassword !== newPassword2) {
      passAlert.className = 'alert alert-error';
      passAlert.textContent = 'Yeni şifreler birbiriyle eşleşmiyor.';
      return;
    }

    try {
      const data = await apiFetch('/api/auth/change-password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ currentPassword, newPassword }),
      });
      passAlert.className = 'alert alert-success';
      passAlert.textContent = data.message || 'Şifre güncellendi.';
      passForm.reset();
      toast('Panel şifresi güncellendi!', 'success');
    } catch (err) {
      passAlert.className = 'alert alert-error';
      passAlert.textContent = err.message;
    }
  });

  logoutBtn.addEventListener('click', async () => {
    await fetch('/api/auth/logout', { method: 'POST' });
    window.location.href = '/login';
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (!settingsModal.classList.contains('hidden')) settingsModal.classList.add('hidden');
      else if (!detailModal.classList.contains('hidden')) closeDetail();
    }
  });

  // ---------- Real-Time SSE Connection ----------
  function connectSse() {
    if (eventSource) {
      eventSource.close();
    }
    eventSource = new EventSource('/api/events');

    eventSource.addEventListener('connected', () => {
      liveBadge.classList.remove('reconnecting');
      liveText.textContent = 'Canlı Bağlantı Aktif';
    });

    eventSource.addEventListener('job:created', (e) => {
      try {
        const job = JSON.parse(e.data);
        upsertJob(job);
      } catch {
        // ignore
      }
    });

    eventSource.addEventListener('job:updated', (e) => {
      try {
        const job = JSON.parse(e.data);
        const prev = jobs.find((j) => j.id === job.id);
        upsertJob(job);
        if (prev && prev.stage !== job.stage) {
          const info = stageInfo(job.stage);
          toast(`${job.title}: ${info.label}`, job.stage === 'completed' ? 'success' : 'info');
        }
      } catch {
        // ignore
      }
    });

    eventSource.addEventListener('job:deleted', (e) => {
      try {
        const { id } = JSON.parse(e.data);
        removeJob(id);
      } catch {
        // ignore
      }
    });

    eventSource.addEventListener('factory:updated', (e) => {
      try {
        const st = JSON.parse(e.data);
        renderFactoryState(st);
      } catch {
        // ignore
      }
    });

    eventSource.addEventListener('selfheal:updated', (e) => {
      try {
        const sh = JSON.parse(e.data);
        renderSelfHealMeta(sh);
      } catch {
        // ignore
      }
    });

    eventSource.addEventListener('emblems:updated', (e) => {
      try {
        const em = JSON.parse(e.data);
        renderEmblemsMeta(em);
      } catch {
        // ignore
      }
    });

    eventSource.addEventListener('skill:updated', (e) => {
      try {
        const pb = JSON.parse(e.data);
        renderSkillPlaybook(pb);
      } catch {
        // ignore
      }
    });

    eventSource.onerror = () => {
      liveBadge.classList.add('reconnecting');
      liveText.textContent = 'Yeniden bağlanıyor...';
      // Periodically sync when reconnecting
      setTimeout(() => {
        if (eventSource && eventSource.readyState === EventSource.OPEN) {
          loadJobs();
        }
      }, 2500);
    };
  }

  // Initial load
  loadMeta();
  loadJobs();
  connectSse();
})();
