(() => {
  'use strict';

  const get = id => document.getElementById(id);
  const source = get('ledger-source');
  if (!source?.textContent.trim()) return;

  const status = message => { get('ledger-status').textContent = message; };
  const intakeStatus = message => { get('ledger-intake-status').textContent = message; };
  const stable = value => JSON.stringify(value, (_key, item) => {
    if (!item || typeof item !== 'object' || Array.isArray(item)) return item;
    return Object.fromEntries(Object.keys(item).sort().map(name => [name, item[name]]));
  });
  const baseline = data => {
    const { ledgerEntries, ...catalog } = data;
    return stable(catalog);
  };
  const valid = data => {
    if (!data || data.schema !== 'eam-operations-1' || !Array.isArray(data.ledgerEntries)) {
      throw new Error('運用台帳JSONの形式を確認してください');
    }
    const rowIds = new Set();
    for (const row of data.ledgerEntries) {
      if (data.mode !== 'synthetic' || row.caseId !== 'gpg15-intake-practice'
          || !/^[0-9a-f]{64}$/.test(row.sha256) || row.id !== row.sha256
          || rowIds.has(row.id) || !Number.isSafeInteger(row.size) || row.size < 1) {
        throw new Error('受付記録の種別または重複を確認してください');
      }
      rowIds.add(row.id);
    }
    return data;
  };

  const seed = JSON.parse(source.textContent);
  const seedBaseline = baseline(seed);
  let active = valid(seed);
  let staged = null;
  let inputRevision = 0;
  let servedFile = null;
  const text = new TextEncoder();
  const sample = text.encode('EAM 15 synthetic intake sample\n');

  function render() {
    get('ledger-entries').textContent = active.ledgerEntries.length
      ? active.ledgerEntries.map(row => row.size + ' B ／ SHA-256 ' + row.sha256).join('\n')
      : '受付記録はありません。';
  }

  function download(filename, bytes, type) {
    const url = URL.createObjectURL(new Blob([bytes], { type }));
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  }

  function beginInput() {
    staged = null;
    get('ledger-commit').disabled = true;
    return ++inputRevision;
  }

  function stage(candidate, checkedActive) {
    valid(candidate);
    if (baseline(candidate) !== seedBaseline) {
      throw new Error('出力元の台帳には別の固定記録があります。別台帳として復元してください');
    }
    if (candidate.ledgerEntries.length < active.ledgerEntries.length
        || active.ledgerEntries.some((row, index) => stable(row) !== stable(candidate.ledgerEntries[index]))) {
      throw new Error('過去版または別の操作履歴です。別台帳として保管してください');
    }
    staged = { candidate, checkedActive };
    get('ledger-commit').disabled = false;
    status(candidate.ledgerEntries.length + '件の受付記録を候補として確認しました。');
  }

  get('ledger-section').hidden = false;
  get('ledger-export').addEventListener('click', () => {
    const stamp = new Date().toISOString().replaceAll(/[-:.]/g, '');
    download('EAM-15-' + active.mode + '-backup-' + stamp + '.json',
      JSON.stringify(active, null, 2) + '\n', 'application/json');
    status('書き出しを開始しました。保存後のJSONは読み込み確認で照合できます。');
  });

  const input = get('ledger-import');
  input.addEventListener('change', async () => {
    const file = input.files[0];
    if (!file) return;
    const checkedActive = stable(active);
    const inputAtStart = beginInput();
    input.value = '';
    try {
      if (file.size > 4 * 1024 * 1024) throw new Error('台帳JSONが4 MiBを超えています');
      const raw = await file.text();
      if (inputAtStart !== inputRevision) return;
      const candidate = valid(JSON.parse(raw));
      if (baseline(candidate) !== seedBaseline) {
        throw new Error('別の固定記録です。別台帳として復元してください');
      }
      if (stable(candidate) === stable(active)) {
        status('再読込み一致 ／ 現在表示の台帳と一致しました。');
        return;
      }
      stage(candidate, checkedActive);
    } catch (error) {
      if (inputAtStart === inputRevision) status(error.message);
    }
  });

  get('ledger-commit').addEventListener('click', () => {
    if (!staged) return;
    if (staged.checkedActive !== stable(active)) {
      status('確認後に台帳が変更されました。候補ファイルを保管し、読み込みから再開してください。');
    } else {
      active = staged.candidate;
      render();
      status('セッションの台帳を更新しました。保持する場合はバックアップJSONを書き出してください。');
    }
    staged = null;
    get('ledger-commit').disabled = true;
  });

  if (active.mode === 'synthetic') {
    get('ledger-practice').hidden = false;
    get('ledger-sample').addEventListener('click', () => {
      if (!globalThis.crypto?.subtle) {
        intakeStatus('このブラウザーの開き方ではSHA-256を利用できません。');
        return;
      }
      servedFile = sample;
      download('EAM-15-Synthetic-Sample.txt', sample, 'text/plain');
      intakeStatus('書き出した合成原本を下の欄で選び、再取得を照合してください。');
    });
    const sampleInput = get('ledger-readback');
    sampleInput.addEventListener('change', async () => {
      const file = sampleInput.files[0];
      if (!file) return;
      const checkedActive = stable(active);
      const inputAtStart = beginInput();
      sampleInput.value = '';
      try {
        if (!servedFile || file.size !== servedFile.length) {
          throw new Error('最初に書き出した合成原本を選んでください');
        }
        const retrieved = new Uint8Array(await file.arrayBuffer());
        if (inputAtStart !== inputRevision) return;
        if (!retrieved.every((byte, index) => byte === servedFile[index])) {
          throw new Error('再取得したバイト列が合成原本と一致しません');
        }
        const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', retrieved));
        if (inputAtStart !== inputRevision) return;
        const sha256 = Array.from(digest, byte => byte.toString(16).padStart(2, '0')).join('');
        if (active.ledgerEntries.some(row => row.id === sha256)) {
          intakeStatus('同じ合成原本は受付済みです。');
          return;
        }
        stage({
          ...active,
          ledgerEntries: [...active.ledgerEntries, { id: sha256, caseId: 'gpg15-intake-practice', sha256, size: retrieved.length }],
        }, checkedActive);
        intakeStatus('再取得した全バイト・サイズ・SHA-256を確認しました。台帳の候補を確定できます。');
      } catch (error) {
        if (inputAtStart === inputRevision) intakeStatus(error.message);
      }
    });
  }
  render();
})();
