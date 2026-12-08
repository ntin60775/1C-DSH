# Реестр зацепок юнита tree-base-isolation

Открытые ишью по триажу P3 ревью-панелей (правка вне рамок тикета):

- [#30](https://github.com/ntin60775/1C-DSH/issues/30) — `DSH_1C_STATE_DIR=~user`:
  `state.ts` и `contour_paths.py` раскрывают по-разному (Т1, reviewer-code P3;
  bash совпадает с `state.ts`, расходится только python-зеркало на форме `~user`).- [#31](https://github.com/ntin60775/1C-DSH/issues/31) — тесты стартера
  оставляют Xvfb: `test_fast_restart`, `test_stale_lock_orphans`,
  `test_zombie_proxy` (Т1a, названо воркером; уборка есть только
  в `test_start_1c_db.py`).
