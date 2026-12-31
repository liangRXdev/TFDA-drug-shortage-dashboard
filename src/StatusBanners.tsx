import type { SupplementResult } from './lib/supplement'

// ----------------------------------------------------------------------
// 頁首狀態橫幅：資料過期（CR-06）、上游停更疑似訊號（增量 F）、公告頁補抓（增量 S）。
// 三者各自獨立判斷、可同時出現；唯一例外：補抓可信時清單已對齊官網，不再顯示停更訊號。抽成獨立元件以便測試實際渲染文字（B4）。
// ----------------------------------------------------------------------
export interface StatusBannersProps {
  dataStale: boolean;
  dataAgeDays: number | null;
  upstreamFrozen: boolean;
  frozenRuns?: number;
  upstreamMaxDate?: string | null;
  supplement: SupplementResult | null;
}

const RED_STYLE = {
  background: '#fef2f2',
  borderBottom: '2px solid #fca5a5',
  color: '#991b1b',
  padding: '10px 16px',
  fontSize: '0.875rem',
  fontWeight: 600,
} as const;

const AMBER_STYLE = {
  background: '#fffbeb',
  borderBottom: '2px solid #fcd34d',
  color: '#92400e',
  padding: '10px 16px',
  fontSize: '0.875rem',
  fontWeight: 600,
} as const;

export default function StatusBanners({
  dataStale, dataAgeDays, upstreamFrozen, frozenRuns, upstreamMaxDate, supplement,
}: StatusBannersProps) {
  return (
    <>
      {/* 資料過期警示（CR-06）：逾每週更新週期時醒目提示，避免誤把陳舊資料當現況 */}
      {dataStale && (
        <div role="alert" style={{ ...RED_STYLE, display: 'flex', alignItems: 'center', gap: '8px' }}>
          <span>⚠️ 資料已超過預定更新週期（每週更新），目前為 {dataAgeDays} 天前。實際供應狀態請以 TFDA 官方公告為準。</span>
        </div>
      )}
      {/* 上游停更疑似訊號（增量 F）：排程照跑但上游公告日期未前進。
          文案刻意不寫「上游已停更」——同日修訂與局部停更不會觸發，這是疑似訊號。
          補抓可信（三類同次成功且新鮮）時清單已與官網一致，再說「時效需留意」會誤導；
          補抓失敗、過期或未載入時照常顯示。 */}
      {upstreamFrozen && !supplement?.trusted && (
        <div role="status" style={{ ...AMBER_STYLE, display: 'flex', alignItems: 'center', gap: '8px' }}>
          <span>
            ⚠️ 已連續 {frozenRuns} 次觀測未見政府開放資料公告日期前進
            （最新公告：{upstreamMaxDate}），清單時效需留意。
          </span>
        </div>
      )}
      {/* 公告頁補抓狀態（增量 S）：預設收合成一行結論（手機版面），展開後逐條列出、互不遮蔽。
          收合時仍須看得到「可能缺新公告／新舊並列」與「以官網為準」，不能只剩「有問題」。 */}
      {supplement && supplement.warnings.length > 0 && (
        <div role="alert" data-banner="supplement-warning" style={RED_STYLE}>
          <details>
            <summary style={{ cursor: 'pointer' }}>
              ⚠️ 官網補抓異常：可能缺新公告或新舊版本並列，請以食藥署官網為準
              <span style={{ fontWeight: 400, textDecoration: 'underline' }}>（展開 {supplement.warnings.length} 則）</span>
            </summary>
            <ul style={{ margin: '6px 0 0', paddingLeft: '1.5em', fontWeight: 400 }}>
              {supplement.warnings.map(w => <li key={w}>{w}</li>)}
            </ul>
            <div style={{ marginTop: '6px' }}>
              🔗 <a href="https://dsms.fda.gov.tw/" target="_blank" rel="noopener noreferrer" style={{ color: 'inherit' }}>
                食藥署西藥供應資訊網站
              </a>
            </div>
          </details>
        </div>
      )}
      {supplement && supplement.info && (
        <div role="status" data-banner="supplement-info" style={AMBER_STYLE}>
          <span>ℹ️ {supplement.info}</span>
        </div>
      )}
    </>
  );
}
