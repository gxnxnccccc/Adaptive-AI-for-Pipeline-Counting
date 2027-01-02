import { useSyncExternalStore } from 'react'

// All UI strings, Thai first with English second. Keep it a plain object (no i18n library yet).
export type Pair = { th: string; en: string }

// UI language (Thai by default), saved in localStorage so a reload keeps it.
// Re-render on switch relies on the App root calling useLang() and on no React.memo in the tree:
// a memoized component, or a bi()/tx() call at module level, would keep the old language.
// So never call bi/tx at module level; call them while rendering.
export type Lang = 'th' | 'en'
const LANG_KEY = 'spds.lang'

function readSavedLang(): Lang {
  try {
    return localStorage.getItem(LANG_KEY) === 'en' ? 'en' : 'th'
  } catch {
    return 'th'
  }
}

let lang: Lang = readSavedLang()
const listeners = new Set<() => void>()
if (typeof document !== 'undefined') document.documentElement.lang = lang

export const getLang = (): Lang => lang

export function setLang(next: Lang) {
  lang = next
  try {
    localStorage.setItem(LANG_KEY, next)
  } catch {
    // Private mode or storage full: the switch still works for this visit.
  }
  document.documentElement.lang = next
  listeners.forEach((l) => l())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export const useLang = (): Lang => useSyncExternalStore(subscribe, getLang, getLang)

// Text in the current language; a plain string (data, ids) comes back unchanged.
export const tx = (p: Pair | string): string => (typeof p === 'string' ? p : p[lang])

// Old name for tx, kept so the ~95 call sites (buttons, aria-labels) don't change. Current language only.
export const bi = (p: Pair): string => tx(p)

// Locale for toLocaleString: Thai month names but the same (CE) year as English, not the Buddhist year.
export const dateLocale = () => (lang === 'th' ? 'th-TH-u-ca-gregory' : 'en-GB')

export const t = {
  step1: { th: 'ถ่าย / อัปโหลดรูป', en: 'Capture / Upload' },
  // Processing page, copied from docs/design/preview/capture-upload.html
  takePhoto: { th: 'ถ่ายรูปด้วยกล้อง', en: 'Take photo' },
  orWord: { th: 'หรือ', en: 'or' },
  tapToChoose: { th: 'แตะเพื่อเลือกรูป (เลือกได้หลายรูปพร้อมกัน)', en: 'Tap to choose photos (several at once), or drag and drop' },
  limitLine: (n: number, max: number, mb: number): Pair => ({
    th: `สูงสุด ${max} รูป รูปละไม่เกิน ${mb} MB (${n}/${max})`,
    en: `Max ${max} photos, ${mb} MB each (${n}/${max})`,
  }),
  stWaiting: { th: 'รอส่ง', en: 'Queued' },
  stSending: { th: 'กำลังส่ง…', en: 'Uploading…' },
  darkNote: { th: 'ภาพมืดเกินไป ถ่ายใหม่ในที่สว่างขึ้น', en: 'Too dark, retake with more light' },
  uploadN: (n: number): Pair => ({ th: `อัปโหลด ${n} รูป`, en: `Upload ${n}` }),
  uploadingAll: { th: 'กำลังอัปโหลด…', en: 'Uploading…' },
  reviewResults: { th: 'ตรวจผลลัพธ์', en: 'Review results' },
  failed: { th: 'ไม่สำเร็จ', en: 'Failed' },
  count: (n: number): Pair => ({ th: `พบ ${n} ท่อ`, en: `${n} pipes` }),
  remove: (name: string): Pair => ({ th: `ลบ ${name}`, en: `Remove ${name}` }),
  tooMany: (max: number): Pair => ({
    th: `เพิ่มได้สูงสุด ${max} รูป รูปที่เกินไม่ถูกเพิ่ม`,
    en: `Max ${max} photos, the extra ones were not added`,
  }),
  tooBig: (name: string, mb: number): Pair => ({
    th: `${name} ใหญ่เกิน ${mb} MB`,
    en: `${name} is over ${mb} MB`,
  }),
  photoNofM: (i: number, n: number): Pair => ({ th: `รูปที่ ${i}/${n}`, en: `Photo ${i} of ${n}` }),
  dupSkipped: (n: number): Pair => ({
    th: `ข้าม ${n} รูปที่อยู่ในรายการแล้ว`,
    en: `Skipped ${n} photo${n === 1 ? '' : 's'} already in the list`,
  }),
  notImage: (name: string): Pair => ({ th: `${name} ไม่ใช่ไฟล์รูป`, en: `${name} is not an image` }),
  noResult: { th: 'ไม่มีผลจากเซิร์ฟเวอร์', en: 'No result from server' },

  // Shell + login (task 4)
  login: { th: 'เข้าสู่ระบบ', en: 'Sign in' },
  welcome: { th: 'ยินดีต้อนรับ', en: 'Welcome' },
  operatorId: { th: 'รหัสพนักงาน', en: 'Operator ID' },
  password: { th: 'รหัสผ่าน', en: 'Password' },
  showPw: { th: 'แสดงรหัสผ่าน', en: 'Show password' },
  hidePw: { th: 'ซ่อนรหัสผ่าน', en: 'Hide password' },
  keepSignedIn: { th: 'จดจำการเข้าสู่ระบบ', en: 'Keep me signed in' },
  forgot: { th: 'ลืมรหัสผ่าน? ติดต่อผู้ดูแลระบบ', en: 'Forgot it? Ask your admin.' },
  loginRequired: { th: 'กรอกรหัสพนักงานและรหัสผ่าน', en: 'Enter Operator ID and password' },
  demoLogin: {
    th: 'ระบบเดโม ใช้รหัสพนักงานใดก็ได้',
    en: 'Demo login, not real security. Any Operator ID works.',
  },
  demoPw: { th: 'รหัสผ่าน', en: 'Password' },
  photoTools: { th: 'บันทึกหรือลบรูปนี้', en: 'Save or remove this photo' },
  wrongPw: { th: 'รหัสผ่านไม่ถูกต้อง', en: 'Wrong password' },
  wrongPwHint: { th: 'รหัสผ่านเดโมคือ', en: 'The demo password is' },
  crewLabel: {
    th: 'ภาพประกอบ: ทีม RAI ห้าคน Tang, Opor, Hymm, Game และ Guy',
    en: 'Illustration: the RAI team, Tang, Opor, Hymm, Game and Guy',
  },
  // Login v2 (ui-v2 task 4)
  opRequired: { th: 'กรอกรหัสพนักงาน', en: 'Operator ID is required' },
  pwRequired: { th: 'กรอกรหัสผ่าน', en: 'Password is required' },
  opPlaceholder: { th: 'เช่น OP-07', en: 'e.g. OP-07' },
  apiDownTitle: { th: 'เชื่อมต่อ API ไม่ได้', en: "Can't reach the API." },
  apiDownHint: { th: 'เชื่อมต่อ API ไม่ได้ ตรวจว่าเซิร์ฟเวอร์ทำงานอยู่', en: "Can't reach the API. Check the server, then try again." },
  apiDownLogin: {
    th: 'เข้าสู่ระบบได้ แต่จะตรวจนับไม่ได้จนกว่า API จะกลับมา',
    en: "You can sign in, but detection won't work until the API is back.",
  },
  checkAgain: { th: 'ตรวจสอบอีกครั้ง', en: 'Check again' },
  // Login headline (Tang 2026-11-24): English only, the project name.
  headline: 'Adaptive AI for Pipeline Counting',
  loginFoot: { th: 'SPDS', en: 'Capstone prototype' },
  navNew: { th: 'ตรวจนับใหม่', en: 'New detection' },
  navProcessing: { th: 'ตรวจนับใหม่', en: 'Processing · New detection' },
  navDashboard: { th: 'แดชบอร์ด', en: 'Dashboard' },
  logout: { th: 'ออกจากระบบ', en: 'Logout' },
  apiOnline: { th: 'API ออนไลน์', en: 'API online' },
  apiOffline: { th: 'API ออฟไลน์', en: 'API offline' },
  apiChecking: { th: 'กำลังตรวจสอบ API', en: 'Checking API' },
  // Shell v2 (ui-v2 task 3)
  brandSub: { th: 'ตัวนับท่อเหล็ก', en: 'Steel Pipe Detector' },
  home: { th: 'SPDS หน้าแรก', en: 'home' },
  mainMenu: { th: 'เมนูหลัก', en: 'Main menu' },
  menu: { th: 'เมนู', en: 'Menu' },
  operator: { th: 'พนักงาน', en: 'Operator' },
  // Header chip on Result: "Batch 3f9c…a21e · draft".
  chipBatch: { th: 'ชุด', en: 'Batch' },
  chipDraft: { th: 'ฉบับร่าง', en: 'draft' },
  resultTitle: { th: 'ตรวจผลและยืนยัน', en: 'Review & confirm' },
  // mono = the part the toast sets in JetBrains Mono (the DO number).
  savedDo: (doNumber: string): Pair & { mono: string } => ({
    th: `บันทึก DO ${doNumber} แล้ว`,
    en: `Saved DO ${doNumber}. Ready for the next batch.`,
    mono: doNumber,
  }),
  close: { th: 'ปิด', en: 'Close' },
  // New Detection (task 5)
  stepper: { th: 'ขั้นตอน', en: 'Steps' },
  meanConf: { th: 'ความมั่นใจเฉลี่ย', en: 'Mean confidence' },
  noPhotosLeft: { th: 'ไม่เหลือรูปในผลตรวจนับ', en: 'No photos left in the result' },
  // Confirm + success (task 6)
  doNumber: { th: 'เลข DO', en: 'DO number' },
  actualAmount: { th: 'จำนวนจริง', en: 'Actual Amount' },
  notes: { th: 'หมายเหตุ', en: 'Notes' },
  doRequired: { th: 'กรอกเลข DO (ไม่เกิน 64 ตัวอักษร)', en: 'DO number is required (max 64 characters)' },
  actualInvalid: { th: 'จำนวนต้องเป็นจำนวนเต็ม 0 ขึ้นไป', en: 'Whole number, 0 or more' },
  notesRequired: { th: 'กรอกหมายเหตุ (ไม่เกิน 2000 ตัวอักษร)', en: 'Notes are required (max 2000 characters)' },
  submit: { th: 'ส่งผลการตรวจนับ', en: 'Submit Detection' },
  submitting: { th: 'กำลังส่ง…', en: 'Submitting…' },
  cancelAsk: { th: 'ยกเลิกการตรวจนับนี้และเริ่มใหม่?', en: 'Cancel this detection and start over?' },
  cancelYes: { th: 'ใช่ ยกเลิก', en: 'Yes, cancel' },
  cancelNo: { th: 'ไม่ ทำต่อ', en: 'No, keep going' },
  varianceLabel: { th: 'ผลต่าง', en: 'Variance' },
  // Record rows (Dashboard Recent 10)
  statusConfirmed: { th: 'ยืนยันแล้ว', en: 'Confirmed' },
  statusDraft: { th: 'ฉบับร่าง', en: 'Draft' },
  statusFlagged: { th: 'ต้องตรวจสอบ', en: 'Flagged' },
  colTime: { th: 'เวลา', en: 'Time' },
  colOperator: { th: 'พนักงาน', en: 'Operator' },
  colPhotos: { th: 'รูป', en: 'Photos' },
  colActual: { th: 'จริง', en: 'Actual' },
  colStatus: { th: 'สถานะ', en: 'Status' },
  noRecords: { th: 'ยังไม่มีรายการ', en: 'No records yet' },
  loading: { th: 'กำลังโหลด…', en: 'Loading…' },
  retry: { th: 'ลองใหม่', en: 'Retry' },
  // Dashboard (task 8)
  kpiToday: { th: 'ตรวจนับวันนี้', en: 'Detections today' },
  kpiConfirmed: { th: 'ยืนยันแล้วทั้งหมด', en: 'Confirmed total' },
  kpiCorrection: { th: 'อัตราการแก้ไข', en: 'Correction rate' },
  kpiFailed: { th: 'รูปที่ล้มเหลววันนี้', en: 'Failed images today' },
  updatedAt: (hhmm: string): Pair => ({ th: `อัปเดต ${hhmm}`, en: `Updated ${hhmm}` }),
  refresh: { th: 'รีเฟรช', en: 'Refresh' },
  dashEmpty: { th: 'ยังไม่มีข้อมูล เริ่มตรวจนับครั้งแรกได้เลย', en: 'No data yet. Start your first detection.' },
  // Dashboard v2 (ui-v2 task 10a)
  keyNumbers: { th: 'ตัวชี้วัด', en: 'Key numbers' },
  kpiTodayFoot: { th: 'ชุดที่สร้างวันนี้ (เวลาไทย)', en: 'Batches created today, Bangkok time' },
  kpiConfirmedFoot: { th: 'ทุกวันที่ผ่านมา', en: 'All time' },
  kpiCorrectionFoot: { th: 'ชุดที่ยืนยันแล้วซึ่งจำนวนจริง ≠ โมเดล', en: 'Confirmed batches where actual ≠ model' },
  nothingConfirmed: { th: 'ยังไม่มีชุดที่ยืนยัน', en: 'Nothing confirmed yet' },
  kpiFailedFoot: { th: 'รูปที่ตรวจจับไม่สำเร็จ', en: 'Photos with a detection error' },
  notUpdated: { th: 'อัปเดตล่าสุด —', en: 'Not updated' },
  dashLoadFailed: { th: 'โหลดข้อมูลแดชบอร์ดไม่สำเร็จ', en: 'Could not load the dashboard.' },
  chartsAfterFirst: {
    th: 'กราฟจะแสดงเมื่อมีการตรวจนับและยืนยันผลอย่างน้อย 1 ครั้ง',
    en: 'Charts appear after the first confirmed detection.',
  },
  recent10: { th: 'รายการล่าสุด 10 รายการ', en: 'Recent 10' },
  exportCsv: { th: 'ดาวน์โหลด CSV', en: 'Export CSV' },
  exportCsvHint: { th: 'สูงสุด 100 รายการล่าสุด', en: 'Up to the latest 100 batches' },
  exportCsvFailed: { th: 'ดาวน์โหลด CSV ไม่สำเร็จ', en: 'CSV export failed' },
  capsLockOn: { th: 'Caps Lock เปิดอยู่', en: 'Caps Lock is on' },
  onlyToCheck: { th: 'ดูเฉพาะ', en: 'show only' },
  showNumbers: { th: 'แสดงหมายเลขท่อ', en: 'Show pipe numbers' },
  zoom: { th: 'ซูม', en: 'Zoom' },
  zoomIn: { th: 'ซูมเข้า', en: 'Zoom in' },
  zoomOut: { th: 'ซูมออก', en: 'Zoom out' },
  zoomReset: { th: 'ดูทั้งภาพ (รีเซ็ตซูม)', en: 'Reset zoom' },
  dragToMove: { th: 'ลากเพื่อเลื่อนรูป', en: 'Drag to move' },
  shortcuts: { th: 'แป้นลัด', en: 'Shortcuts' },
  keyUndo: { th: 'เลิกทำ', en: 'undo' },
  keyNext: { th: 'กล่องที่ควรตรวจถัดไป', en: 'next box to check' },
  boxPos: (i: number, n: number): Pair => ({ th: `กล่องที่ควรตรวจ ${i}/${n}`, en: `Box to check ${i} of ${n}` }),
  colModel: { th: 'โมเดล', en: 'Model' },
  batchDetails: { th: 'รายละเอียดชุดตรวจนับ', en: 'Batch details' },
  notConfirmedYet: { th: 'ยังไม่ยืนยัน', en: 'Not confirmed yet' },
  createdAt: { th: 'สร้างเมื่อ', en: 'Created' },
  confirmedAt: { th: 'ยืนยันเมื่อ', en: 'Confirmed' },
  batchId: { th: 'รหัสชุด', en: 'Batch ID' },
  openBatch: (label: string): Pair => ({ th: `ดูรายละเอียด ${label}`, en: `Open batch ${label}` }),
  // Processing v2 (ui-v2 task 6a)
  dropHint: { th: 'ลากรูปมาวาง หรือแตะเพื่อเลือกรูป', en: 'Drag photos here or tap to choose (several at once)' },
  openCamera: { th: 'เปิดกล้อง', en: 'Open camera' },
  choosePhotos: { th: 'เลือกรูป', en: 'Choose photos' },
  limitsNote: (max: number, mb: number): Pair => ({
    th: `สูงสุด ${max} รูป รูปละไม่เกิน ${mb} MB ระบบจะบีบอัดให้ก่อนส่ง`,
    en: `Max ${max} photos, ${mb} MB each. Photos are compressed before upload.`,
  }),
  tips: { th: 'เคล็ดลับ', en: 'Tips' },
  tipList: [
    { th: 'ถ่ายตรงหน้าปลายท่อ', en: 'Shoot the pipe ends straight on' },
    { th: 'ให้กองท่อเต็มกรอบภาพ', en: 'Fill the frame with the stack' },
    { th: 'แสงพอ ไม่ย้อนแสง ถือกล้องนิ่ง', en: 'Good light, no backlight, hold steady' },
  ] as Pair[],
  queueTitle: { th: 'รูปที่เลือก', en: 'Photos' },
  uploadSize: { th: 'ขนาดที่ส่ง', en: 'Upload size' },
  queueEmpty: { th: 'ยังไม่มีรูป', en: 'No photos yet' },
  queueEmptyHint: { th: 'เพิ่มรูป หรือเปิดกล้องเพื่อเริ่ม', en: 'Add photos or open the camera to start' },
  stQueued: { th: 'รอคิว', en: 'Queued' },
  stChecking: { th: 'กำลังตรวจคุณภาพภาพ…', en: 'Checking quality…' },
  stCompressing: { th: 'กำลังบีบอัด…', en: 'Compressing…' },
  stReady: { th: 'พร้อมตรวจ', en: 'Ready' },
  stRunning: { th: 'กำลังอัปโหลดและตรวจจับ…', en: 'Uploading & detecting…' },
  cantRead: { th: 'อ่านรูปไม่ได้', en: "Can't read this photo" },
  tipsTitle: { th: 'วิธีถ่ายให้นับแม่น', en: 'How to take a good photo' },
  tipDo: { th: 'ควรทำ', en: 'Do' },
  tipDont: { th: 'ไม่ควร', en: "Don't" },
  tipGood: { th: 'ถ่ายตรงหน้าปลายท่อ เห็นครบทั้งกอง', en: 'Face-on, whole stack in frame' },
  tipAngle: { th: 'ถ่ายเฉียง ปลายท่อเป็นวงรี', en: 'At an angle: ends look oval' },
  tipDark: { th: 'มืดเกินไป', en: 'Too dark' },
  tipBlocked: { th: 'มีของบัง หรือกองท่อหลุดเฟรม', en: 'Blocked or cut off' },
  tipRuleFrame: { th: 'ถอยให้เห็นปลายท่อทุกท่อในรูป', en: 'Step back until every pipe end is in the frame.' },
  tipRuleFace: { th: 'ยืนตรงหน้ากอง ถือกล้องให้ขนานกับปลายท่อ', en: 'Stand in front of the stack, phone parallel to the ends.' },
  tipRuleSteady: { th: 'แสงพอ ถือนิ่ง ๆ แล้วค่อยกด', en: 'Good light, hold still, then shoot.' },
  photoOk: { th: 'รูปใช้ได้', en: 'Photo OK' },
  qDark: { th: 'ภาพมืดเกินไป', en: 'Too dark' },
  qDarkHint: { th: 'เพิ่มแสงหรือเปิดแฟลช แล้วถ่ายใหม่', en: 'Add light or use flash, then retake' },
  qBright: { th: 'ภาพสว่างเกินไป', en: 'Too bright' },
  qBrightHint: { th: 'หลบแสงจ้า เปลี่ยนมุมถ่าย', en: 'Avoid glare, change the angle' },
  qBlurry: { th: 'ภาพเบลอ', en: 'Blurry' },
  qBlurryHint: { th: 'ถือกล้องให้นิ่ง ขยับเข้าใกล้ขึ้น', en: 'Hold steady and move closer' },
  detect: { th: 'ตรวจจับท่อ', en: 'Detect pipes' },
  detectN: (n: number): Pair => ({ th: `ตรวจจับท่อ ${n} รูป`, en: `Detect pipes (${n})` }),
  addOne: { th: 'เพิ่มรูปอย่างน้อย 1 รูป', en: 'Add at least 1 photo' },
  preparing: { th: 'กำลังเตรียมรูป…', en: 'Preparing photos…' },
  preparingHelp: { th: 'รอตรวจคุณภาพและบีบอัดให้เสร็จ', en: 'Waiting for quality check and compression' },
  keepOpen: { th: 'อย่าปิดหน้านี้', en: 'Keep this page open' },
  openingReview: { th: 'กำลังเปิดหน้าตรวจผล…', en: 'Opening review…' },
  tryAgain: { th: 'ลองใหม่', en: 'Try again' },
  warnHelp: (n: number): Pair => ({
    th: `${n} รูปมีคำเตือน ยังตรวจได้ แต่ผลอาจคลาดเคลื่อน`,
    en: `${n} photos have warnings; you can still detect, results may be off`,
  }),
  uploadFailed: { th: 'ส่งรูปไม่สำเร็จ', en: 'Upload failed' },
  photosKept: { th: 'รูปยังอยู่ครบ กดลองใหม่ได้เลย', en: 'Your photos are kept. Press Try again.' },
  doneTitle: (pipes: number): Pair => ({
    th: `ตรวจจับเสร็จ: พบ ${pipes} ท่อ`,
    en: `Detection complete: counted ${pipes} pipes.`,
  }),
  doneFailed: (n: number): Pair => ({ th: `${n} รูปไม่สำเร็จ ดูได้ในหน้าถัดไป`, en: `${n} failed, you can check it on the next page.` }),
  review: { th: 'ไปตรวจผล', en: 'Review' },
  reviewFirst: { th: 'ตรวจผลชุดนี้ก่อน แล้วค่อยเริ่มชุดใหม่', en: 'Review these results first, then start a new batch.' },
  sizeTitle: { th: 'ต้นฉบับ → หลังบีบอัด', en: 'original → compressed' },
  // Thai around the bold count: "พบ <b>44</b> ท่อ"
  foundPre: 'พบ',
  foundPost: 'ท่อ',

  // Camera (ui-v2 task 6b)
  camTitle: { th: 'ถ่ายรูปด้วยกล้อง', en: 'Camera' },
  camClose: { th: 'ปิดกล้อง', en: 'Close camera' },
  camAsking: { th: 'กำลังขอสิทธิ์ใช้กล้อง…', en: 'Asking for camera permission…' },
  camAskingHint: { th: 'กด "อนุญาต" ที่หน้าต่างของเบราว์เซอร์', en: 'Click "Allow" in the browser prompt.' },
  camDenied: { th: 'ไม่ได้รับอนุญาตให้ใช้กล้อง', en: 'Camera permission denied' },
  camDeniedHint: {
    th: 'เปิดสิทธิ์กล้องในการตั้งค่าเบราว์เซอร์ (ไอคอนแม่กุญแจข้างที่อยู่เว็บ) แล้วลองใหม่',
    en: 'Allow the camera in browser settings (lock icon next to the address), then try again.',
  },
  camNone: { th: 'ไม่พบกล้อง', en: 'No camera found' },
  camNoneHint: { th: 'ต่อกล้องกับเครื่องนี้ หรือเลือกรูปจากเครื่องแทน', en: 'Connect a camera, or choose photos from this device instead.' },
  camLive: { th: 'สด', en: 'Live' },
  camHint: { th: 'จัดปลายท่อให้อยู่ในกรอบ', en: 'Fit the pipe ends inside the frame' },
  camCapture: { th: 'ถ่ายรูป', en: 'Capture' },
  camDone: { th: 'เสร็จ', en: 'Done' },
  camTaken: (n: number): Pair => ({ th: `ถ่ายแล้ว ${n} รูป`, en: `${n} taken` }),
  camNoneYet: { th: 'ยังไม่ได้ถ่าย', en: 'none yet' },
  camPickInstead: { th: 'เลือกรูปแทน', en: 'Choose photos instead' },
  // Result viewer card (ui-v2 task 8b)
  vwLegend: { th: 'คำอธิบายสี', en: 'Legend' },
  vwDetected: { th: 'ตรวจพบ', en: 'Detected' },
  vwLowConf: { th: 'ความมั่นใจต่ำ ควรตรวจ', en: 'Low confidence, check' },
  vwRemoved: { th: 'ลบแล้ว', en: 'Removed' },
  vwAdded: { th: 'เพิ่มเอง', en: 'Added by you' },
  flowCapture: { th: 'ถ่าย / อัปโหลด', en: 'Capture' },
  backToProcessing: { th: 'กลับไปหน้าตรวจนับ', en: 'Back to processing' },
  photoPos: (i: number, n: number): Pair => ({ th: `รูป ${i}/${n}`, en: `Photo ${i} of ${n}` }),
  pipesUnit: { th: 'ท่อ', en: 'pipes' },
  // Same word on the chip (this photo) and in Totals (all photos), so 9 vs 19 is not a contradiction.
  toCheck: { th: 'ควรตรวจ', en: 'to check, this photo' },
  photoView: { th: 'มุมมองภาพ', en: 'Photo view' },
  viewCrop: { th: 'พื้นที่ท่อ', en: 'Pipe area' },
  viewFull: { th: 'ทั้งภาพ', en: 'Full photo' },
  tapHelp: {
    th: 'แตะกรอบเพื่อลบ · แตะที่ว่างเพื่อเพิ่ม',
    en: 'Tap a box to remove it, tap empty space to add a pipe',
  },
  undo: { th: 'เลิกทำ', en: 'Undo' },
  vwSaveOriginal: { th: 'บันทึกรูปต้นฉบับ', en: 'Save original' },
  vwSaveResult: { th: 'บันทึกรูปผลตรวจ', en: 'Save result PNG' },
  vwRemovePhoto: { th: 'ลบรูปนี้', en: 'Remove photo' },
  downloaded: (name: string): Pair => ({ th: `ดาวน์โหลด ${name}`, en: `Downloaded ${name}` }),
  photoRemoved: { th: 'ลบรูปออกจากชุดแล้ว', en: 'Photo removed from this batch' },
  allPhotos: { th: 'รูปทั้งหมด', en: 'All photos' },
  failedShort: { th: 'ล้มเหลว', en: 'failed' },
  edited: { th: 'แก้ไขแล้ว', en: 'edited' },
  failTitle: { th: 'ตรวจจับรูปนี้ไม่สำเร็จ', en: 'Detection failed for this photo' },
  notCounted: { th: 'รูปนี้ไม่ถูกนับรวมในยอด', en: 'Not counted in the totals.' },
  failHint: { th: 'ลบรูปนี้ออก หรือกลับไปถ่ายใหม่', en: 'Remove it, or go back and retake it.' },
  // Result count + confirm panel (ui-v2 task 8c)
  totalsTitle: { th: 'สรุปจำนวน', en: 'Totals' },
  modelCount: { th: 'โมเดลนับได้', en: 'Model count' },
  correctedTotal: { th: 'หลังแก้ไข', en: 'Corrected count' },
  removedChip: { th: 'ลบ', en: 'removed' },
  addedChip: { th: 'เพิ่ม', en: 'added' },
  noCorrections: { th: 'ยังไม่มีการแก้ไข', en: 'No corrections yet' },
  lowConfBoxes: { th: 'ควรตรวจ ทุกรูป', en: 'To check, all photos' },
  photosCounted: { th: 'รูปที่นับได้', en: 'Photos counted' },
  nFailed: (n: number): Pair => ({ th: `${n} ล้มเหลว`, en: `${n} failed` }),
  perPhoto: { th: 'แยกตามรูป', en: 'Per photo' },
  confirmTitle: { th: 'ยืนยันผลการตรวจนับ', en: 'Confirm & submit' },
  doPlaceholder: { th: 'เช่น DX26030043', en: 'e.g. DX26030043' },
  notesPlaceholder: { th: 'เช่น มีท่อซ่อนด้านหลัง 2 ท่อ', en: 'e.g. 2 pipes hidden at the back' },
  matchesModel: { th: 'ตรงกับโมเดล', en: 'matches model' },
  vsModel: { th: 'เทียบกับโมเดล', en: 'vs model' },
  actualDefault: (n: number): Pair => ({ th: `ค่าเริ่มต้น = ยอดหลังแก้ไข (${n})`, en: `Defaults to the corrected total (${n})` }),
  actualDiffers: (n: number): Pair => ({ th: `ต่างจากยอดหลังแก้ไข (${n})`, en: `Differs from the corrected total (${n})` }),
  flagNote: {
    th: 'จำนวนจริงไม่ตรงกับโมเดล รายการนี้จะถูกติดธง "ต้องตรวจสอบ"',
    en: 'Actual differs from the model, this batch will be flagged.',
  },
  minusOne: { th: 'ลด 1', en: 'Minus 1' },
  plusOne: { th: 'เพิ่ม 1', en: 'Plus 1' },
  missing: (th: string, en: string): Pair => ({ th: `กรอก${th} เพื่อส่ง`, en: `Fill in ${en} to submit` }),
  submitAgain: { th: 'ลองส่งใหม่', en: 'Try again' },
  submitFailed: { th: 'ส่งไม่สำเร็จ', en: 'Submit failed' },
  correctionsKept: { th: 'การแก้ไขของคุณยังอยู่ กดลองใหม่ได้', en: 'Your corrections are kept. Try again.' },
  cancelDetection: { th: 'ยกเลิกการตรวจนับนี้', en: 'Cancel this detection' },
  cancelBody: {
    th: 'รูปและการแก้ไขในหน้านี้จะหายไป ชุดนี้จะค้างเป็น "ฉบับร่าง" ในรายการล่าสุด',
    en: 'Photos and corrections on this page are discarded. The batch stays as a draft in Recent.',
  },
  // Processing: open detection session (8c leftovers)
  sessionOpen: { th: 'มีผลตรวจที่ยังไม่ได้ส่ง', en: 'You have a review that is not submitted yet.' },
  backToReview: { th: 'กลับไปตรวจ', en: 'Back to review' },
  newDetectAsk: { th: 'เริ่มตรวจจับใหม่?', en: 'Start a new detection?' },
  newDetectBody: {
    th: 'ผลตรวจเดิมและการแก้ไขที่ยังไม่ได้ส่งจะหายไป',
    en: 'The unsent review and its corrections will be discarded.',
  },
  newDetectYes: { th: 'ใช่ ตรวจจับใหม่', en: 'Yes, detect' },
  newDetectNo: { th: 'ไม่ กลับไปตรวจ', en: 'No, keep it' },
  // Dashboard charts (10b)
  charts: { th: 'กราฟ', en: 'Charts' },
  chartDetections: { th: 'การตรวจนับต่อวัน', en: 'Detections per day · last 7 days' },
  chartPipes: { th: 'ท่อที่นับได้ต่อวัน', en: 'Pipes counted per day · confirmed actual amount' },
  chartRate: { th: 'แนวโน้มอัตราการแก้ไข', en: 'Correction rate trend · % of confirmed batches where actual ≠ model' },
  chartMva: { th: 'โมเดล เทียบ จำนวนจริง', en: 'Model vs actual · last 10 confirmed batches, difference on the right' },
  total7: { th: 'รวม 7 วัน', en: '7-day total' },
  rateGapNote: { th: 'วันที่ไม่มีการยืนยันจะเว้นว่าง', en: 'Days with nothing confirmed are left blank' },
  viewTable: { th: 'ดูเป็นตาราง', en: 'View as table' },
  today: { th: 'วันนี้', en: 'Today' },
  legend: { th: 'คำอธิบาย', en: 'Legend' },
  colDate: { th: 'วันที่', en: 'Date' },
  colBatches: { th: 'ชุด', en: 'Batches' },
  colPipes: { th: 'ท่อ', en: 'Pipes' },
  colRate: { th: 'อัตรา', en: 'Rate' },
  colConfirmedN: { th: 'ยืนยัน', en: 'Confirmed' },
  colDiff: { th: 'ผลต่าง', en: 'Diff.' },
  dayNothingConfirmed: { th: 'ไม่มีการยืนยัน', en: 'nothing confirmed' },
  rateOf: (corrected: number, confirmed: number): Pair => ({
    th: `แก้ไข ${corrected} จาก ${confirmed} ชุด`,
    en: `${corrected} of ${confirmed} confirmed corrected`,
  }),
  rateFew: (pct: string, corrected: number, confirmed: number): Pair => ({
    th: `ตอนนี้แก้ไข ${pct} (${corrected} จาก ${confirmed} ชุด) ต้องยืนยันอย่างน้อย 3 ชุดก่อนจึงจะเห็นแนวโน้ม`,
    en: `So far ${pct} corrected (${corrected} of ${confirmed} batches). The trend shows from 3 confirmed batches.`,
  }),
  kpiFew: (n: number): Pair => ({ th: `จากแค่ ${n} ชุด ยังน้อยเกินจะสรุป`, en: `From only ${n} batch${n === 1 ? '' : 'es'}, too few to judge` }),
  doTaken: (when: string, op: string): Pair => ({
    th: `เลข DO นี้บันทึกไปแล้ว (${when}, ${op}) ตรวจเลขอีกครั้ง หรือกดส่งอีกครั้งเพื่อบันทึกซ้ำ`,
    en: `This DO was already saved (${when}, ${op}). Check the number, or press Submit again to save it anyway.`,
  }),
  chartsLoadFailed: { th: 'โหลดกราฟไม่สำเร็จ', en: 'Could not load the charts.' },
}
