'use strict';
const ppro = require('premierepro');
const {storage} = require('uxp');
const {HandoffError, saveActiveCuts} = require('./cuts.js');

const save = document.getElementById('save');
const status = document.getElementById('status');
save.addEventListener('click', async () => {
  if (save.disabled) return;
  save.disabled = true;
  try {
    status.textContent = await saveActiveCuts(ppro, storage.localFileSystem) ? '컷 정보 JSON을 저장했습니다.' : '저장을 취소했습니다.';
  } catch (error) {
    status.textContent = error instanceof HandoffError ? error.message : 'Premiere에서 컷 정보를 읽거나 JSON을 저장하지 못했습니다.';
  } finally {
    save.disabled = false;
  }
});
