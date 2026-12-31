"""dsms 補抓排程包裝（增量 S，D11）：同步遠端 → 抓取 → 有變動就 commit/push → 全程留 log。

為什麼是本機排程而非 GitHub Actions：同機關的 consumer.fda.gov.tw 已證實封鎖境外 IP，
dsms 的 CI 可達性未驗證（plan-supplement.md D3）。只能在台灣網路環境的這台機器跑。

行為：
  0. 上次執行若在「寫檔後、commit 前」被中斷（排程逾時、睡眠、關機），會留下未提交的
     補抓檔，之後每次 pull --rebase 都失敗、整套停擺（2026-11-18 實例，停了 6 天）。
     工作目錄**只有**補抓檔變動時，還原成 HEAD 版本再繼續：它是本程式的產出、本次
     會重新產生，未發布的內容丟掉無損。有其他已追蹤檔的變動（人為修改、功能分支殘留）一律
     不碰（未追蹤檔照舊忽略），中止並在 log 列出路徑。
  1. 先 `git pull --rebase`——每週 CI 會自動 commit 主檔，不先同步必定 push 失敗。
  2. 跑 supplement_scraper.py。exit 0（全 ok）與 2（部分類別 error）都照常發布：
     **error 快照也要發布**，前端才看得到紅色警示；只發布成功快照的話，失敗要等
     3 天過期才被看見。exit 1（主檔不可用）＝未寫檔，不 commit。
  3. supply_supplement.json 有變動才 commit + push。push 被拒時 `pull --rebase`
     重試一次；仍失敗就結束，**不 force push**。rebase 只會帶進 CI 改的主檔，
     不改寫補抓檔內各類的 base（那是計算當時的主檔，必須如實保留）。
  4. 全程寫入 scripts/update_supplement.log。
  5. 帶 `--once-per-day`（排程用）時，今天已成功過（exit 0）就直接結束；成功日期記在
     scripts/update_supplement.last_success。失敗與部分 error 不記，下次觸發會再試。

exit 碼：0 = 全 ok 且已發布（或無變動）；2 = 部分 error 且已發布；
         3 = 發布失敗（commit 留在本機，下次一併推出）；1 = 同步失敗或主檔不可用，未發布。

手動執行（會顯示輸出）：
    uv run --with requests==2.34.2 python scripts/update_supplement.py

排程註冊見 scripts/register_supplement_task.ps1（一律用 venv 的 pythonw.exe，且須
先換掉 uv 產生的那個，否則仍會閃主控台視窗；步驟與參數理由寫在該檔）。

注意排程「執行成功」不等於「資料有更新」。真正的護欄是前端按類別的
「N 天未更新」紅色橫幅，它看的是結果。
"""
import os
import subprocess
import sys
from datetime import datetime

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(SCRIPTS)
LOG_PATH = os.path.join(SCRIPTS, "update_supplement.log")
STAMP_PATH = os.path.join(SCRIPTS, "update_supplement.last_success")
ONCE_PER_DAY = "--once-per-day"
SUPPLEMENT_REL = "public/data/supply_supplement.json"
COMMIT_MESSAGE = "chore(data): 更新 dsms 公告頁補抓資料"

EXIT_OK, EXIT_ABORT, EXIT_PARTIAL, EXIT_PUBLISH_FAILED = 0, 1, 2, 3


def log(msg):
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line)
    # 首次建檔寫 BOM：Windows PowerShell 5.1 的 Get-Content 預設以 ANSI 讀取，
    # 無 BOM 的 UTF-8 中文會顯示成亂碼。
    encoding = "utf-8" if os.path.exists(LOG_PATH) else "utf-8-sig"
    with open(LOG_PATH, "a", encoding=encoding) as f:
        f.write(line + "\n")


# 排程以 pythonw.exe 執行（無主控台）。git 是主控台程式，由無主控台的父行程啟動時，
# Windows 會替每個子行程另開主控台視窗；CREATE_NO_WINDOW 才真正壓住閃窗。
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_cmd(cmd, **kwargs):
    """執行外部指令，回傳 CompletedProcess（不自動拋例外，由呼叫端判斷）。"""
    return subprocess.run(cmd, cwd=REPO, capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
                          creationflags=_NO_WINDOW, **kwargs)


def push_with_retry(run, logger):
    """push；被拒時 pull --rebase 後重試一次。永不 --force。回傳是否成功。"""
    r = run(["git", "push"])
    if r.returncode == 0:
        return True
    logger(f"push 被拒，pull --rebase 後重試一次：{r.stderr.strip()}")
    r = run(["git", "pull", "--rebase"])
    if r.returncode != 0:
        logger(f"FATAL: 重試前 pull --rebase 失敗：{r.stderr.strip()}")
        return False
    r = run(["git", "push"])
    if r.returncode != 0:
        logger(f"FATAL: 重試 push 仍失敗（先查 gh auth status）：{r.stderr.strip()}")
        return False
    return True


# 補抓檔可接受的殘留狀態：未暫存修改、已暫存修改、兩者皆有（中斷在 add 與 commit 之間）
_STALE_CODES = {" M", "M ", "MM"}


def discard_stale_supplement(run, logger):
    """清除上次中斷留下的未提交補抓檔。回傳 False 表示工作目錄有其他變動，應中止。"""
    r = run(["git", "status", "--porcelain"])
    if r.returncode != 0:
        logger(f"FATAL: git status 失敗：{r.stderr.strip()}")
        return False
    # 未追蹤檔（??）本來就不會讓 pull --rebase 失敗，不納入判斷，以免多一個中止理由
    lines = [line for line in r.stdout.splitlines() if line.strip() and not line.startswith("??")]
    if not lines:
        return True
    others = [line for line in lines if not (line[:2] in _STALE_CODES and line[3:] == SUPPLEMENT_REL)]
    if others:
        logger("FATAL: 工作目錄有補抓檔以外的未提交變動，不自動清除；中止：" + "；".join(others))
        return False
    r = run(["git", "checkout", "HEAD", "--", SUPPLEMENT_REL])
    if r.returncode != 0:
        logger(f"FATAL: 還原上次中斷留下的補抓檔失敗：{r.stderr.strip()}")
        return False
    logger("偵測到上次執行中斷留下的未提交補抓檔，已還原為 HEAD 版本（本次會重新產生）。")
    return True


def main(run=run_cmd, logger=log, python=sys.executable):
    logger("=== dsms 補抓作業開始 ===")

    if not discard_stale_supplement(run, logger):
        return EXIT_ABORT

    r = run(["git", "pull", "--rebase"])
    if r.returncode != 0:
        logger(f"FATAL: git pull --rebase 失敗，可能有未提交變更或衝突；中止：{r.stderr.strip()}")
        return EXIT_ABORT

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = run([python, os.path.join("scripts", "supplement_scraper.py")], env=env)
    for line in (r.stdout + r.stderr).splitlines():
        if line.strip():
            logger(f"  {line}")
    if r.returncode not in (EXIT_OK, EXIT_PARTIAL):
        logger(f"FATAL: supplement_scraper.py exit {r.returncode}，未寫檔，不 commit。")
        return EXIT_ABORT
    scrape_code = r.returncode

    r = run(["git", "status", "--porcelain", "--", SUPPLEMENT_REL])
    if not r.stdout.strip():
        logger("補抓檔無變動，不 commit。")
        return scrape_code

    if run(["git", "add", "--", SUPPLEMENT_REL]).returncode != 0:
        logger("FATAL: git add 失敗")
        return EXIT_PUBLISH_FAILED
    r = run(["git", "commit", "-m", COMMIT_MESSAGE, "--", SUPPLEMENT_REL])
    if r.returncode != 0:
        logger(f"FATAL: git commit 失敗：{r.stderr.strip()}")
        return EXIT_PUBLISH_FAILED
    if not push_with_retry(run, logger):
        logger("commit 已留在本機，下次執行會一併推出。")
        return EXIT_PUBLISH_FAILED

    logger("已 commit 並 push" + ("（含 error 快照）。" if scrape_code == EXIT_PARTIAL else "。"))
    logger("=== dsms 補抓作業結束 ===")
    return scrape_code


def succeeded_today(today):
    """今天是否已有一次成功。標記不存在或讀不到一律當作沒有：寧可多跑，不可漏跑。"""
    try:
        with open(STAMP_PATH, encoding="utf-8") as f:
            return f.read().strip() == today
    except (OSError, UnicodeDecodeError):
        return False


def cli(argv, job=None, logger=log, today=None):
    """排程帶 --once-per-day：今天成功過就跳過。手動執行不帶旗標，一律會跑。

    只有 exit 0 才寫標記；失敗與部分 error（exit 2）不寫，下次觸發會再試。
    """
    today = today or f"{datetime.now():%Y-%m-%d}"
    if ONCE_PER_DAY in argv and succeeded_today(today):
        logger("今天已成功執行過，跳過。")
        return 0
    code = (job or main)()
    if code == 0:
        try:
            with open(STAMP_PATH, "w", encoding="utf-8") as f:
                f.write(today)
        except OSError as e:
            logger(f"WARN: 無法寫入成功標記，今天的下次觸發會重跑：{e}")
    return code


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:]))
