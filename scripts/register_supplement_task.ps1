# 註冊 dsms 補抓的每日排程（增量 S，plan-supplement.md D11）。只需執行一次。
#
# 前置（只需一次）：在 repo 根目錄建立 venv 並安裝 requests（鎖定版本，與 README 手動執行指令一致）
#     uv venv
#     uv pip install requests==2.34.2
#     $base = & .venv\Scripts\python.exe -c "import sys; print(sys.base_prefix)"
#     Copy-Item "$base\Lib\venv\scripts\nt\pythonw.exe" .venv\Scripts\pythonw.exe -Force
#   後兩行不可省：uv venv 產生的 pythonw.exe 是主控台程式（uv 0.11.8 實測：與 python.exe
#   同一個檔），每次觸發都會閃黑窗；要換成標準庫的 GUI launcher。重建 venv 後要重做。
#
# 每個參數都是修掉一個實際會咬人的預設值，別省：
# - -StartWhenAvailable：關機錯過的排程在下次開機補跑。這台不是全天開，少了它會靜默漏跑。
# - -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries：預設是筆電沒插電就整天不跑、
#   跑到一半拔電源就中斷。
# - -MultipleInstances IgnoreNew：防重入。兩個實例讀同一份前檔，較晚完成者會發布較舊的觀測。
# - -ExecutionTimeLimit 20 分鐘：正常約 3～5 分鐘（兩輪列表＋s3/s4 全部詳情），
#   含一次重試約 10 分鐘；卡住不該拖到預設的 72 小時。
# - 09:10：接在 recall-dashboard 的 09:00 之後，避免兩支同時對同一機關網站送請求。
# - -AtLogOn ＋延遲 10 分鐘：-StartWhenAvailable 不可靠，2026-12-25 與 12-28 兩次登入後
#   都沒補跑，資料停更 4 天。recall-dashboard 是登入後 5 分鐘，同樣要錯開。
# - 解鎖觸發＋延遲 10 分鐘：從睡眠恢復只有解鎖、沒有登入事件，登入觸發不會動（2026-12-31
#   09:16 恢復，每日觸發已錯過，13 分鐘後仍未補跑）。每次解鎖都會觸發，所以必須帶
#   --once-per-day（今天已成功就跳過），否則會整天重抓。
#
# 註冊後務必核對，別信預設（Triggers 應有每日＋登入＋解鎖三個）：
#     (Get-ScheduledTask -TaskName 'TFDA-shortage-supplement').Settings
#     (Get-ScheduledTask -TaskName 'TFDA-shortage-supplement').Triggers

$repo = Split-Path -Parent $PSScriptRoot
$a = New-ScheduledTaskAction -Execute "$repo\.venv\Scripts\pythonw.exe" `
       -Argument 'scripts\update_supplement.py --once-per-day' -WorkingDirectory $repo
$daily = New-ScheduledTaskTrigger -Daily -At 09:10
$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$logon.Delay = 'PT10M'
$unlock = New-CimInstance -ClientOnly -CimClass (Get-CimClass `
       -Namespace ROOT\Microsoft\Windows\TaskScheduler -ClassName MSFT_TaskSessionStateChangeTrigger) `
       -Property @{ StateChange = [uint32]8; Enabled = $true; Delay = 'PT10M'
                    UserId = "$env:USERDOMAIN\$env:USERNAME" }   # 8 = TASK_SESSION_UNLOCK
$t = @($daily, $logon, $unlock)
$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable `
       -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
       -MultipleInstances IgnoreNew `
       -ExecutionTimeLimit (New-TimeSpan -Minutes 20) `
       -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName 'TFDA-shortage-supplement' -Action $a -Trigger $t -Settings $s
