const form = document.querySelector('#upload');
const input = document.querySelector('#srt');
const button = form.querySelector('button');
const token = document.querySelector('meta[name="localtts-token"]').content;
const status = document.querySelector('#status');
const progress = document.querySelector('#progress');
const download = document.querySelector('#download');
const issues = document.querySelector('#issues');

function update(job) {
  document.querySelector('#processed').textContent = job.processed ?? 0;
  document.querySelector('#total').textContent = job.total ?? 0;
  document.querySelector('#overflows').textContent = job.overflow_count ?? 0;
  progress.max = Math.max(job.total ?? 0, 1);
  progress.value = job.processed ?? 0;
  issues.replaceChildren();
  for (const item of job.overflows ?? []) {
    const row = document.createElement('li');
    row.textContent = `第 ${item.number} 段超出 ${item.excess_ms.toFixed(1)} 毫秒`;
    issues.append(row);
  }
  for (const item of job.errors ?? []) {
    const row = document.createElement('li');
    row.textContent = `${item.number ? `第 ${item.number} 段：` : ''}${item.reason}`;
    issues.append(row);
  }
  status.textContent = {running: '生成中', done: '已完成', failed: '生成失敗'}[job.state] ?? '尚未開始';
  download.hidden = job.state !== 'done';
  button.disabled = job.state === 'running';
}

async function poll() {
  const response = await fetch('/status', {cache: 'no-store'});
  if (!response.ok) throw new Error('無法讀取處理狀態');
  const job = await response.json();
  update(job);
  if (job.state === 'running') setTimeout(() => poll().catch(showError), 500);
}

function showError(error) {
  status.textContent = error.message;
  button.disabled = false;
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  if (!input.files.length) {
    input.setCustomValidity('請先選擇 SRT 字幕檔');
    input.reportValidity();
    input.focus();
    return;
  }
  input.setCustomValidity('');
  button.disabled = true;
  download.hidden = true;
  issues.replaceChildren();
  status.textContent = '正在讀取字幕';
  try {
    const response = await fetch('/jobs', {method: 'POST', headers: {
      'Content-Type': 'application/octet-stream', 'X-LocalTTS-Token': token
    }, body: await input.files[0].arrayBuffer()});
    const body = await response.json();
    if (!response.ok) throw new Error(body.error ?? '無法開始生成');
    await poll();
  } catch (error) { showError(error); }
});
input.addEventListener('change', () => input.setCustomValidity(''));
input.addEventListener('invalid', () => {
  if (!input.files.length) input.setCustomValidity('請先選擇 SRT 字幕檔');
});
