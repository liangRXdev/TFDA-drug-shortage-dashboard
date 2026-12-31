# TFDA-drug-shortage-dashboard — 專案規則

本檔只寫從程式碼看不出、做錯會壞的事。

## dsms 補抓（增量 S，2026-10-26 上線）

opendata 104／105／106 停更期間，本機工作排程 `TFDA-shortage-supplement`（每日 09:10、登入後及解鎖後 10 分鐘，接在 recall 的 09:00／5 分鐘之後；帶 `--once-per-day`，今天 exit 0 過就跳過）跑 `scripts/update_supplement.py`：抓 dsms 完整快照算差異，只寫 `public/data/supply_supplement.json` 並 push。

- **本機 checkout 必須停在 main**：包裝程式 push 到「目前分支」的 upstream。開功能分支後沒切回 main，隔天的資料 commit 會推到功能分支、看板不更新（前端 3 天後轉紅才看得出來）。改這個 repo 用 `git worktree`，不要切本機 checkout 的分支。
- **排程中途被砍會卡死後續所有排程**（2026-11-18）：scraper 已寫檔、未 commit 就結束 → 之後每天 `git pull --rebase` FATAL「unstaged changes」，log 只有「作業開始」一行。PR #6 讓包裝程式自動還原「只有補抓檔」的殘留；其他已追蹤檔 dirty 仍會中止（log：「補抓檔以外的未提交變動」）——刻意的，不要放寬。
- 空證號的 4 筆核醫套組（證照逾期）依使用者決策刻意排除，opendata 也不收；不是 bug。
- dsms 每頁 13 筆、詳情頁歷次表新→舊；opendata 的 `編號` 跨更新不穩定，不能當身分。
- D9 熔斷 r6 的總量上限 `CAP_TOTAL_RATIO = 0.10`（全部 supersedes ≤ 10% 主檔）**2026-11-04 使用者確認保留**：擋系統性解析錯誤造成整批「改版」替換；觸發時該類退回主檔（舊但不錯）。勿再提議移除。
- **s3 熔斷的處理方式**（2026-12-14，Issue #8）：先看 log 逐筆明細，確認是食藥署撤下公告（s2／s4 無對應新增）後，把該筆（證號, 公告日）加進 `scripts/supplement_scraper.py` 的 `CONFIRMED_ORPHANS`，**不要調 `CAP_*`**。log 列為「未使用」的項目代表主檔已不含，可刪。
- 隱藏 opendata 舊列需三類同次成功＋新鮮＋版本相容（D10）；任一類 error 時新舊並列是設計，不是 bug。
- **退場**：連續 7 天三類 ok 且差異皆 0（規格 §8）才可移除整套；屆時記得刪工作排程。
