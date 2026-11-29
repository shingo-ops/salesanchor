/**
 * アイコン一元管理モジュール
 *
 * 全コンポーネントはここからインポートすること。
 *
 * - solid  (@heroicons/react/24/solid)  : ダッシュボード・ステータス・アクション等
 * - outline(@heroicons/react/24/outline): サイドバーナビゲーション（NAV_ICONS）
 * - size prop は hi() ラッパーで width/height に変換
 * - weight prop は受け取るが無視（バリアントは import 元で固定）
 * - lp/（Astro）はスコープ外
 * - BadgesPage の icon フィールドはユーザー入力値のためスコープ外
 */

import "./platform-icon.css";
import type { ComponentType, SVGProps } from "react";
import {
  hi, ArrowUp, ArrowDown, X, ArrowTopRight, TABLE_ICONS,
  ArrowLeft as ArrowLeftBase, ChevronRight as ChevronRightBase,
} from "./icons-base";
import type { Icon, IconProps, LucideIcon } from "./icons-base";
export type { Icon, IconProps, LucideIcon };
export { TABLE_ICONS };
// 便2（viewer 絞り込み副画面）: icons-base.tsx が定義。ここは再 export だけ（design.md 4-3・icons-base.tsx:2-3）
export { ArrowLeftBase as ArrowLeft, ChevronRightBase as ChevronRight };

// ============================================================
// アイコン型定義（@phosphor-icons/react 依存を排除した独自定義）
// ============================================================


// ── solid: ダッシュボード・ステータス・アクション・カテゴリ等 ──────────────
import {
  MoonIcon, SunIcon, GlobeAltIcon,
  CheckIcon, ExclamationTriangleIcon,
  ChartBarIcon, UserIcon, SignalIcon, BriefcaseIcon, CubeIcon,
  UsersIcon, KeyIcon, Cog6ToothIcon, Cog8ToothIcon, FolderIcon,
  WrenchScrewdriverIcon, ChatBubbleLeftIcon, ChatBubbleOvalLeftIcon, ClipboardDocumentListIcon,
  DocumentTextIcon,
  EllipsisHorizontalIcon,
  ArrowLeftIcon,
  ArrowPathIcon,
  TrashIcon, EnvelopeIcon, EnvelopeOpenIcon,
  EyeIcon,
  ArrowTrendingUpIcon, BellIcon, CalendarDaysIcon, ArrowRightIcon, FlagIcon,
  ReceiptPercentIcon,
  UserCircleIcon, LockClosedIcon, PhoneIcon,
  ArchiveBoxIcon,
  ArrowUturnLeftIcon,
  LanguageIcon,
  PaperAirplaneIcon,
  PaperClipIcon,
  PlusIcon,
  HeartIcon,
  MicrophoneIcon,
} from "@heroicons/react/24/solid";

// ── outline: サイドバーナビゲーション専用 ────────────────────────────────
import {
  Squares2X2Icon,
  UsersIcon as UsersOutlineIcon,
  CubeIcon as CubeOutlineIcon,
  DocumentTextIcon as DocumentTextOutlineIcon,
  ChartBarIcon as ChartBarOutlineIcon,
  CalendarIcon,
  VideoCameraIcon as VideoCameraOutlineIcon,
  QuestionMarkCircleIcon,
  ShieldCheckIcon,
  Cog6ToothIcon as Cog6ToothOutlineIcon,
  EllipsisHorizontalIcon as EllipsisHorizontalOutlineIcon,
  ChevronDownIcon,
  ArrowRightOnRectangleIcon,
  AdjustmentsHorizontalIcon,
  MagnifyingGlassIcon,
  BellIcon as BellOutlineIcon,
  XMarkIcon as XMarkOutlineIcon,
  ChatBubbleOvalLeftIcon as ChatBubbleOvalLeftOutlineIcon,
  TruckIcon as TruckOutlineIcon,
  EyeIcon as EyeOutlineIcon,
  EyeSlashIcon as EyeSlashOutlineIcon,
  Cog8ToothIcon as Cog8ToothOutlineIcon,
  PencilSquareIcon as PencilSquareOutlineIcon,
  TrashIcon as TrashOutlineIcon,
  CommandLineIcon,
  BanknotesIcon as BanknotesOutlineIcon,
  Bars3Icon as Bars3OutlineIcon,
  PlusIcon as PlusOutlineIcon,
  HeartIcon as HeartOutlineIcon,
  CheckCircleIcon as CheckCircleOutlineIcon,
  SlashIcon as SlashOutlineIcon,
  ClockIcon as ClockOutlineIcon,
  MapPinIcon as MapPinOutlineIcon,
  Bars3BottomLeftIcon as Bars3BottomLeftOutlineIcon,
  SwatchIcon as SwatchOutlineIcon,
} from "@heroicons/react/24/outline";


// ── solid wrapped（ダッシュボード・ステータス・アクション等）────────────
const Moon      = hi(MoonIcon);
const Sun       = hi(SunIcon);
const Globe     = hi(GlobeAltIcon);
const Check     = hi(CheckIcon);
const Warning   = hi(ExclamationTriangleIcon);
const ChartBar  = hi(ChartBarIcon);
const User      = hi(UserIcon);
const Target    = hi(SignalIcon);
const Briefcase = hi(BriefcaseIcon);
const Package   = hi(CubeIcon);
const Users     = hi(UsersIcon);
const Key       = hi(KeyIcon);
const GearSix   = hi(Cog6ToothIcon);
const GearEight        = hi(Cog8ToothIcon);
const Folder    = hi(FolderIcon);
const HardHat   = hi(WrenchScrewdriverIcon);
const Chat      = hi(ChatBubbleLeftIcon);
const ChatCircle    = hi(ChatBubbleOvalLeftIcon);
const ClipboardText = hi(ClipboardDocumentListIcon);
const FileText      = hi(DocumentTextIcon);
const DotsThree     = hi(EllipsisHorizontalIcon);
const Trash         = hi(TrashIcon);
const Envelope      = hi(EnvelopeOpenIcon);  // markRead = 開封済み封筒
const EnvelopeClosed = hi(EnvelopeIcon);     // markUnread = 未開封封筒（完全ソリッド）
const TrendUp       = hi(ArrowTrendingUpIcon);
const Bell          = hi(BellIcon);
const CalendarCheck = hi(CalendarDaysIcon);
const ArrowRight    = hi(ArrowRightIcon);
const Flag          = hi(FlagIcon);
const Receipt       = hi(ReceiptPercentIcon);
const UserCircle    = hi(UserCircleIcon);
const Lock          = hi(LockClosedIcon);
const Phone         = hi(PhoneIcon);
const ArchiveBox    = hi(ArchiveBoxIcon);
const ArrowUturnLeft = hi(ArrowUturnLeftIcon);
const Languages     = hi(LanguageIcon);
const PaperAirplane = hi(PaperAirplaneIcon);
const Paperclip     = hi(PaperClipIcon);

// ── outline wrapped（サイドバーナビゲーション専用）────────────────────────
const SquaresFour       = hi(Squares2X2Icon);
const Heart             = hi(HeartIcon);
const HeartOutline      = hi(HeartOutlineIcon);
const CheckCircleOutline = hi(CheckCircleOutlineIcon);
const UsersOutline      = hi(UsersOutlineIcon);
const PackageOutline    = hi(CubeOutlineIcon);
const FileTextOutline   = hi(DocumentTextOutlineIcon);
const TruckOutline      = hi(TruckOutlineIcon);
const ChartBarOutline   = hi(ChartBarOutlineIcon);
const CalendarBlank     = hi(CalendarIcon);
const VideoCameraOutline = hi(VideoCameraOutlineIcon);
const QuestionOutline   = hi(QuestionMarkCircleIcon);
const ShieldCheckOutline = hi(ShieldCheckIcon);
const GearSixOutline    = hi(Cog6ToothOutlineIcon);
const DotsThreeOutline  = hi(EllipsisHorizontalOutlineIcon);
const CaretDown         = hi(ChevronDownIcon);
const SignOut           = hi(ArrowRightOnRectangleIcon);
const SlidersHorizontal = hi(AdjustmentsHorizontalIcon);
const MagnifyingGlass   = hi(MagnifyingGlassIcon);
const XOutline          = hi(XMarkOutlineIcon);
const GearEightOutline    = hi(Cog8ToothOutlineIcon);
const PencilSquareOutline = hi(PencilSquareOutlineIcon);
const TrashOutline        = hi(TrashOutlineIcon);
const ClockOutline        = hi(ClockOutlineIcon);
const MapPinOutline       = hi(MapPinOutlineIcon);
const Bars3BottomLeftOutline = hi(Bars3BottomLeftOutlineIcon);
const SwatchOutline       = hi(SwatchOutlineIcon);
const CommandLine         = hi(CommandLineIcon);
const BanknotesOutline    = hi(BanknotesOutlineIcon);
const EyeOutline          = hi(EyeOutlineIcon);
const EyeSlashOutline     = hi(EyeSlashOutlineIcon);
const ArrowPathOutline    = hi(ArrowPathIcon);
const ArrowLeft           = hi(ArrowLeftIcon);
const BellOutline         = hi(BellOutlineIcon);
const ChatBubbleOutline   = hi(ChatBubbleOvalLeftOutlineIcon); /* 空状態 outline 版 */
const Bars3Outline        = hi(Bars3OutlineIcon);              /* mobile menu button */
const PlusOutline         = hi(PlusOutlineIcon);
const SlashOutline        = hi(SlashOutlineIcon);              /* 斜め線（3択切替の「表示のみ」） */

// ステータス（✓ ⚠ ✕ の代替）
export const STATUS_ICONS = {
  check:   Check,
  warning: Warning,
  error:   X,
} satisfies Record<string, Icon>;

// 個別エクスポート（StatusBar 等で直接参照）
export { Check, Warning, X };
export { BellOutline };
export { SlashOutline };

// カテゴリ（RolesPage の CATEGORY_META 用）
// "_default" はフォールバック用
/* eslint-disable local/no-japanese-literal -- DB 定義のカテゴリキー（backend permission prefix と一致・変更不可） */
export const CATEGORY_ICONS: Record<string, Icon> = {
  "レポート": ChartBar,
  "顧客":     User,
  "リード":   Target,
  "案件":     Briefcase,
  "注文":     Package,
  "チーム":   Users,
  "ロール":   Key,
  "システム": GearSix,
  "_default": Folder,
};
/* eslint-enable local/no-japanese-literal */

// ページ用（🚧 💬 の代替）
export const PAGE_ICONS = {
  comingSoon:         HardHat,
  inboxEmpty:         Chat,             // solid — InboxMessageThread アクティブ表示用
  inboxEmptyOutline:  ChatBubbleOutline, // outline — 空状態プレビュー等の既定
  kartePanel:         ClipboardText,    // 受信箱モバイルドロワー「カルテ」ボタン用
  // 受信箱・会話ヘッダー（スマホ専用 InboxThreadHeaderMobile.tsx）の
  // 顧客情報ボタン専用（第7便・PO 指示で人型に変更）。PC 側の kartePanel は
  // 変更しないため別キーで公開する。
  kartePanelMobile:   User,             // 受信箱スマホ会話ヘッダー「顧客情報」ボタン用
  settingsSolid:      GearEight,        // 受信箱ヘッダー設定ボタン（solid）
  rawText:            FileText,         // 在庫表スマホカード「原文」ボタン用（便1）
} satisfies Record<string, Icon>;


// テーマ切り替え（Layout.tsx）
// light: ライトモード時 → ダークへ切り替えるボタンに表示
// dark:  ダークモード時 → ライトへ切り替えるボタンに表示
export const THEME_ICONS = {
  light: Moon,
  dark:  Sun,
} satisfies Record<string, Icon>;

// 言語切り替え（Layout.tsx 🌐 の代替）
export const GlobeIcon: Icon = Globe;

// ナビゲーション（Layout.tsx サイドバー・トップバー）
// outline バリアント使用（塗りつぶしなし・サイドバーデザイン要件）
export const NAV_ICONS = {
  dashboard:   SquaresFour,        // outline
  leads:       UsersOutline,       // outline
  inventory:   PackageOutline,     // outline
  fileText:    FileTextOutline,    // outline
  orders:      TruckOutline,       // outline
  sales:       ChartBarOutline,    // outline — 売上管理
  commissions: BanknotesOutline,   // outline — 報酬管理
  report:      ChartBarOutline,    // outline
  schedule:    CalendarBlank,      // outline
  help:        QuestionOutline,    // outline
  admin:       ShieldCheckOutline, // outline
  settings:    GearEightOutline,    // outline
  more:        DotsThreeOutline,   // outline
  chevronDown: CaretDown,          // outline
  logout:      SignOut,            // outline
  filter:      SlidersHorizontal,  // outline
  search:      MagnifyingGlass,    // outline
  close:       XOutline,           // outline
  saasAdmin:   CommandLine,        // outline — SaaS管理者専用ナビ
  menu:        Bars3Outline,       // outline — mobile menu button（ハンバーガー）
  add:         PlusOutline,        // outline — 作成ボタン
} satisfies Record<string, Icon>;

// ダッシュボード強化用
export const DashboardIcons = {
  forecast:  TrendUp,
  reminder:  Bell,
  goalDone:  CalendarCheck,
  arrowRight: ArrowRight,
  goalFlag:  Flag,
  trendUp:   ArrowUp,
  trendDown: ArrowDown,
} satisfies Record<string, Icon>;

// ============================================================
// プラットフォームアイコン（InboxPage 会話バッジ用）
// アセット: 各社公式ブランドリソースセンターより取得（/public/brand-icons/）
//   Messenger: meta.com/brand/resources/facebook/messenger-icon/
//   Instagram:  meta.com/brand/resources/instagram/instagram-brand/
//   WhatsApp:   meta.com/brand/resources/whatsapp/whatsapp-brand/
//   Discord:    discord.com/branding
//   Telegram:   telegram.org/img/t_logo.svg
// ブランド商標: 各社所有。API 連携アプリでのプラットフォーム識別表示は
//              各社 Platform Policy で許可済み。
// ============================================================

/** 公式アセットファイル名（/public/brand-icons/ 配下） */
const PLATFORM_IMG: Record<string, string> = {
  messenger: "/brand-icons/messenger.svg",
  instagram: "/brand-icons/instagram.png",  // 公式SVGは印刷用高解像度のためPNG(96px)使用
  whatsapp:  "/brand-icons/whatsapp.svg",
  discord:   "/brand-icons/discord.svg",
  telegram:  "/brand-icons/telegram.svg",
};

/** 真円のブランドロゴ（SVG） → circular バッジで表示 */
const FULL_CIRCLE_ICONS = new Set(["messenger", "whatsapp", "telegram"]);

/**
 * スクワークル（角丸四角形）形状のロゴ（PNG）→ squircle バッジで表示
 * Instagram の公式アセットは真円ではなく squircle のため、
 * Meta Business Suite 同様にバッジも squircle 形状で表示する。
 */
export const SQUIRCLE_ICONS = new Set(["instagram"]);

/**
 * プラットフォームバッジアイコン（会話リスト アバター右下表示用）
 * size はアイコン本体サイズ。外側のボーダー・位置は conv-platform-dot CSS が担う。
 */
export function PlatformIcon({ platform, size = 16 }: { platform: string | null; size?: number }) {
  if (!platform) return null;

  // Mail / Email
  if (platform === "mail" || platform === "email") {
    const iconSize = Math.round(size * 0.7);
    return (
      <span className="platform-icon-wrap platform-icon-wrap--mail" style={{ width: size, height: size }}>
        <EnvelopeIcon width={iconSize} height={iconSize} aria-hidden="true" />
      </span>
    );
  }

  const src = PLATFORM_IMG[platform];
  if (!src) {
    // 未知プラットフォーム: グレー丸
    return (
      <span className="platform-icon-wrap--unknown" style={{ width: size, height: size }} />
    );
  }

  // squircle(Instagram) → 70%(14px) / 真円SVG(Messenger等) → 80%(16px) / シンボルのみ(Discord等) → 72%
  const isSquircle = SQUIRCLE_ICONS.has(platform);
  const imgSize = isSquircle
    ? Math.round(size * 0.70)
    : FULL_CIRCLE_ICONS.has(platform)
      ? Math.round(size * 0.80)
      : Math.round(size * 0.72);
  const wrapClass = isSquircle ? "platform-icon-wrap platform-icon-wrap--squircle" : "platform-icon-wrap";

  return (
    <span className={wrapClass} style={{ width: size, height: size }}>
      <img
        src={src}
        width={imgSize}
        height={imgSize}
        alt=""
        aria-hidden="true"
        draggable={false}
      />
    </span>
  );
}

// アカウント設定（AccountSettingsPage）
export const ACCOUNT_ICONS = {
  profile:      UserCircle,
  security:     Lock,
  phone:        Phone,
  preferences:  GearSix,
  language:     Globe,
} satisfies Record<string, Icon>;

// 受信箱ヘッダーアクションアイコン（既読 / 未読にする / 対象外 / 削除）
export const INBOX_ACTION_ICONS = {
  markRead:   Envelope,        // EnvelopeOpenIcon  — 開封済み封筒
  markUnread: EnvelopeClosed,  // EnvelopeIcon      — 未開封封筒（完全ソリッド）
  exclude:    ArchiveBox,      // ArchiveBoxIcon    — アーカイブ
  restore:    ArrowUturnLeft,  // ArrowUturnLeftIcon — 対象外から戻す
  delete:     Trash,           // TrashIcon         — 削除
  translate:  Languages,       // LanguageIcon      — AI翻訳（ADR-088）
  send:       PaperAirplane,   // PaperAirplaneIcon — 送信ボタン（solid）
  attach:     Paperclip,       // PaperClipIcon     — 画像添付ボタン
  heart:       HeartOutline,   // HeartIcon outline — リアクション（未押下・ホバー時の型枠）
  heartFilled: Heart,          // HeartIcon solid   — リアクション（押下済み）
  // 一覧の「管理」＝選択モードに入るボタン。2026-10-13 に filter から差し替えた。
  // 同じ行に「絞り込み」(NAV_ICONS.filter) が並び、同じアイコンが2つ出て
  // 区別できなかったため（PO 指摘）。選択モードは丸いチェックが通例。
  // outline を使うのは、未選択の状態で「すでに選び終わった」ように見せないため
  // （heart / heartFilled と同じ使い分け）。
  select:     CheckCircleOutline, // CheckCircleIcon outline — 選択モード
} satisfies Record<string, Icon>;

// スケジュールポップオーバー用（outline バリアント — Google Calendar 準拠）
export const SCHEDULE_POPOVER_ICONS = {
  edit:   PencilSquareOutline,  // PencilSquareIcon outline
  delete: TrashOutline,         // TrashIcon outline
  close:  XOutline,             // XMarkIcon outline
  clock:       ClockOutline,           // ClockIcon outline — 日時の 1 行
  location:    MapPinOutline,          // MapPinIcon outline — 場所の 1 行
  description: Bars3BottomLeftOutline, // Bars3BottomLeftIcon outline — 説明の 1 行
  category:    CalendarBlank,          // CalendarIcon outline — 種類の行（便12）
  meet:        VideoCameraOutline,     // VideoCameraIcon outline — Google Meet の行（便12）
  share:       UsersOutline,           // UsersIcon outline — 社員にも見せるの行（便12）
  color:       SwatchOutline,          // SwatchIcon outline — 予定の色の行（ADR-1081）
} satisfies Record<string, Icon>;

export const PASSWORD_FIELD_ICONS = {
  show: EyeOutline,       // 隠れているとき（押すと見える）
  hide: EyeSlashOutline,  // 見えているとき（押すと隠れる）
} satisfies Record<string, Icon>;

export const SCHEDULE_SETTINGS_ICONS = {
  back:      ArrowLeft,
  display:   EyeOutline,
  sync:      ArrowPathOutline,
  calendar:  CalendarBlank,
  automation: BellOutline,
  edit:      PencilSquareOutline,
  close:     XOutline,
} satisfies Record<string, Icon>;

// SaaS 管理者ハブ ボトムタブ用
export const ADMIN_HUB_ICONS = {
  tenantProfile:       Briefcase,        // BriefcaseIcon solid — 発行者情報
  tenantPolicy:        GearSix,          // Cog6ToothIcon solid — テナントポリシー
  discordConfig:       GearEightOutline, // Cog8ToothIcon outline — Discord設定
  discordAnnounce:     PaperAirplane,    // PaperAirplaneIcon solid — アナウンス投稿
  inventoryVisibility: PackageOutline,   // CubeIcon outline — 在庫表示権限
  channelMasters:      SlidersHorizontal, // AdjustmentsHorizontalIcon outline — チャネル管理
} satisfies Record<string, Icon>;

// Drawer フルページ展開ボタン用
export { ArrowTopRight };

// 秘書の窓の印（声の聞き取り）
export const SECRETARY_ICONS = { listen: hi(MicrophoneIcon) } satisfies Record<string, Icon>;

// Layout.tsx の /lead-chat ナビアイテム用（outline バリアント — サイドバー統一仕様）
export function LeadChatIcon({ size = 20, className }: { size?: number; className?: string }) {
  return <ChatBubbleOvalLeftOutlineIcon width={size} height={size} className={className} aria-hidden="true" />;
}
